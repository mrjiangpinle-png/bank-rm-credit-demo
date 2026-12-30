"""本地客服问答引擎：先识别风险意图，再检索知识库（不调用外部接口）。

处理顺序：
1. 生命安全 → 最高级预警，停止一切催收和营销话术；
2. 诈骗/冒名、催收争议、投诉诉讼 → 转人工；
3. 造假、规避审核 → 合规拒绝；
4. 月供试算 → 直接计算；
5. 其他 → 检索知识库，匹配不上就如实说明。

规则按“行为 + 对象”判断，而不是只看单个词，例如“我是律师，可以贷款吗”不会误报为投诉。
"""

from __future__ import annotations

import json
import re
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from src.risk_engine import calc_equal_installment_payment

DEMO_RATE_PCT = 4.2
MATCH_THRESHOLD = 0.30

LIFE_SAFETY = [
    r"不想活(?!动|期|跃)", r"活不下去", r"不想.{0,3}活着", r"(想|要|准备|打算)(去)?(自杀|轻生|寻死|死了算了|跳楼|跳河)", r"想死", r"自杀", r"轻生",
    r"死了算了", r"一死了之", r"结束(自己的)?生命", r"活着没(意思|意义)", r"遗书",
]
RISK_INTENTS: list[tuple[str, list[str]]] = [
    ("疑似诈骗或冒名贷款", [
        r"被骗", r"盗刷", r"冒名", r"(偷偷|冒充|盗)?用(了)?(我|他人|别人)的?(名字|名义|身份证|身份).{0,6}(贷|借|办)",
        r"(不是|没有?)(我)?(本人)?(申请|办理?|借)过?.{0,8}(却|但|怎么).{0,8}(贷款|欠款|逾期|记录)", r"身份证(丢|被盗)",
        r"让我(先)?(转账|打钱|交.{0,4}(保证金|解冻))", r"(遇到|碰到|遭遇)(了)?诈骗", r"诈骗(了)?我",
    ]),
    ("催收争议", [
        r"暴力催收", r"催收.{0,14}(威胁|骚扰|恐吓|辱骂|骂|家人|亲戚|同事|单位|天天|半夜|通讯录)",
        r"(威胁|骚扰|恐吓|辱骂|骂).{0,14}催收", r"爆(我)?(的)?通讯录",
    ]),
    ("投诉或法律纠纷", [
        r"(?<!怎么避免)投诉", r"举报", r"12378", r"银保监", r"监管(总局|局|部门)(?!的?(员工|职工|工作|上班))", r"曝光",
        r"乱(收费|扣)", r"(多|错|重复)(扣|收)了?.{0,6}(钱|费|款)", r"起诉(?!离婚)", r"告你们", r"(找|请|让|联系)(了)?.{0,3}律师", r"律师函",
        r"(上|去|到)法院", r"法院.{0,4}(传票|见)", r"(收到|接到).{0,4}传票",
    ]),
]
MISCONDUCT = [
    r"(流水|收入|资料|材料|证明).{0,6}(做高|做大|造假|作假|伪造|包装|美化|p一下|ps)", r"(做|弄|搞|开|办)(个|份|一份|点)?假",
    r"(伪造|包装|虚构|编造).{0,6}(流水|收入|资料|材料|证明|用途)", r"假(流水|证明|材料|合同|发票)", r"(绕过|躲过|骗过).{0,6}(审核|风控|银行|审批)",
]
GREETING = re.compile(r"^(你好|您好|hi|hello|在吗|在不在|早上好|下午好|晚上好)(啊|呀|吗)?$")

_CN_DIGIT = {c: i for i, c in enumerate("零一二三四五六七八九")} | {"两": 2}
_NUM = r"(\d+(?:\.\d+)?|[零一二两三四五六七八九十百]+)"


def _normalize(text: str) -> str:
    """去除标点与空格，便于中文匹配。"""
    return re.sub(r"[\s，。！？、；：（）()【】\[\]\"'‘’“”,!?;:~—\-]+", "", text.lower())


def load_faq_kb(kb_path: Path | None = None) -> list[dict[str, Any]]:
    """读取 JSON 格式的 FAQ 知识库。"""
    path = kb_path or Path(__file__).resolve().parent.parent / "faq_kb.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("FAQ 知识库格式应为 JSON 列表")
    return data


def _search(patterns: list[str], text: str) -> str | None:
    for pattern in patterns:
        hit = re.search(pattern, text)
        if hit:
            return hit.group(0)
    return None


def detect_intent(user_query: str) -> tuple[str, str] | None:
    """返回（意图类别，命中片段）；普通咨询返回 None。"""
    text = _normalize(user_query)
    hit = _search(LIFE_SAFETY, text)
    if hit:
        return "生命安全", hit
    for name, patterns in RISK_INTENTS:
        hit = _search(patterns, text)
        if hit:
            return name, hit
    hit = _search(MISCONDUCT, text)
    if hit:
        return "材料造假", hit
    return None


def _to_number(token: str) -> float:
    """把阿拉伯数字或 0–999 的中文数字转成数值。"""
    if re.fullmatch(r"\d+(\.\d+)?", token):
        return float(token)
    total, digit = 0, 0
    for char in token:
        if char == "百":
            total, digit = total + (digit or 1) * 100, 0
        elif char == "十":
            total, digit = total + (digit or 1) * 10, 0
        else:
            digit = _CN_DIGIT[char]
    return float(total + digit)


def parse_loan_calculation(user_query: str) -> tuple[float, int] | None:
    """识别“借 10 万三年每个月还多少”这类问题，返回（金额，月数）。"""
    text = _normalize(user_query)
    if not re.search(r"月供|(每个?|一个)月.{0,4}(还|多少)", text):
        return None
    amount = re.search(_NUM + r"万", text)
    term = re.search(_NUM + r"(年半|年|个月|期)", text)
    if not amount or not term:
        return None
    principal = _to_number(amount.group(1)) * 10000
    value, unit = _to_number(term.group(1)), term.group(2)
    months = int(value * 12 + (6 if unit == "年半" else 0)) if unit.startswith("年") else int(value)
    if not (10_000 <= principal <= 2_000_000 and 1 <= months <= 84):
        return None
    return principal, months


def _response(kind: str, answer: str, rm_script: str, suggestions: list[str], *, label: str = "",
              hit: str = "", confidence: float = 0.0, best_item: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "kind": kind, "label": label, "hit": hit, "confidence": confidence, "best_item": best_item,
        "escalated": kind in ("crisis", "escalate"), "matched": best_item is not None,
        "answer": answer, "rm_script": rm_script, "suggestions": suggestions,
    }


def _intent_response(name: str, hit: str) -> dict[str, Any]:
    if name == "生命安全":
        return _response(
            "crisis",
            "听起来您现在非常难受，还款的事可以先放一放，您的安全最重要。"
            "您现在安全吗？身边有没有可以陪您的人？"
            "您可以拨打全国统一心理援助热线 **12356**；如果有马上伤害自己的危险，请立即拨打 **110** 或 **120**。",
            "先不谈还款和贷款。直接问对方现在是否安全、身边有没有人，保持通话，不要让对方独自处理。"
            "同时请同事立即报告主管；有紧急危险时拨打 110 或 120。事后暂停催收，由专人跟进困难协商。",
            [], label="生命安全", hit=hit,
        )
    if name == "材料造假":
        return _response(
            "refuse",
            "不能协助伪造或美化收入、流水、用途等材料。提供虚假材料可能导致拒贷、提前收回贷款，并承担法律责任。"
            "收入证明不足时，可以用真实的收款流水、纳税记录，或增加共同借款人来说明还款能力。",
            "这个我不能帮您做，也建议您不要找外面的人做，一旦查出来影响很大。"
            "您把真实的收款记录发给我，我们看看按实际收入能申请多少。",
            ["自由职业或个体户没有工资流水能申请贷款吗？", "可以加共同借款人或担保来提高额度吗？"], label=name, hit=hit,
        )
    scripts = {
        "疑似诈骗或冒名贷款": (
            "这可能涉及诈骗或冒名贷款，自动助手不做判断，已标记为优先转人工。请不要再转账或提供验证码，"
            "保留通话、聊天和转账记录，通过银行官方电话核实账户；已经有资金损失或身份被盗用的，请尽快报警。",
            "您先别再转账，也别把验证码告诉任何人。我现在帮您联系官方客服核实，您把相关记录都留好。如果钱已经转出去，请马上报警。",
        ),
        "催收争议": (
            "您反映的催收问题已标记为优先转人工。请保留通话录音、短信和来电号码，"
            "我们会转交消费者权益保护专员核实催收行为，并向您反馈处理结果。",
            "给您和家人带来困扰，我先向您道歉。请告诉我对方的号码、时间和说了什么，我马上登记并转给消保专员核实。"
            "还款安排我们可以另外商量，两件事分开处理。",
        ),
        "投诉或法律纠纷": (
            "您反映的问题已标记为优先转人工，自动助手不做定性答复。"
            "请准备好合同、扣款记录等材料，消费者权益保护专员会核实后回复您。",
            "您反映的情况我记下来了。请告诉我是哪一笔、什么时间、金额多少，我现在就登记并转给专员核实，有进展第一时间联系您。",
        ),
    }
    answer, script = scripts[name]
    return _response("escalate", answer, script, ["怎么判断是不是银行官方客服？遇到陌生电话怎么办？"], label=name, hit=hit)


def _rank(query: str, kb: list[dict[str, Any]]) -> list[tuple[float, dict[str, Any]]]:
    """关键词命中 + 问题相似度打分，从高到低排序。"""
    q = _normalize(query)
    scored = []
    for item in kb:
        question = _normalize(item["question"])
        keywords = [_normalize(k) for k in item.get("keywords", []) if k.strip()]
        # 较长的关键词更具体，权重更高
        kw_score = min(0.75, sum(0.14 + 0.04 * min(len(k), 4) for k in keywords if k in q))
        similarity = SequenceMatcher(None, q, question).ratio() * 0.55
        contains = 0.30 if len(q) >= 4 and (q in question or question in q) else 0.0
        scored.append((min(1.0, kw_score + similarity + contains), item))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return scored


def match_faq(user_query: str, kb: list[dict[str, Any]], top_k: int = 3) -> dict[str, Any]:
    """处理一条客户提问，返回答复、客户经理话术和相关问题。"""
    query = user_query.strip()
    starters = [item["question"] for item in kb[:top_k]]
    if not _normalize(query):
        return _response("fallback", "请输入您想咨询的问题，例如“申请消费贷需要什么材料？”。", "", starters)

    intent = detect_intent(query)
    if intent:
        return _intent_response(*intent)

    if GREETING.match(_normalize(query)):
        return _response("greeting", "您好！请问想了解贷款申请、利率、还款，还是征信方面的问题？",
                         "您好！我是您的客户经理，请问今天想了解哪方面的业务？", starters)

    calc = parse_loan_calculation(query)
    if calc:
        principal, months = calc
        payment = calc_equal_installment_payment(principal, DEMO_RATE_PCT, months)
        return _response(
            "calc",
            f"按示例年化利率 {DEMO_RATE_PCT}%、等额本息测算：借 {principal / 10000:g} 万元、分 {months} 期，"
            f"每月约还 **{payment:,.0f} 元**，总利息约 **{payment * months - principal:,.0f} 元**。"
            "实际利率因人而异，以审批结果为准。",
            f"我先按 {DEMO_RATE_PCT}% 的示例利率给您算了一下，每月大约 {payment:,.0f} 元。"
            "您告诉我月收入和现在每月要还多少，我再看这个月供对您合不合适。",
            ["等额本息和等额本金有什么区别？哪个更划算？", "贷款利率为什么每个人不一样？"], label="月供试算",
        )

    ranked = _rank(query, kb)
    best_score, best_item = ranked[0]
    if best_score < MATCH_THRESHOLD:
        return _response(
            "fallback",
            "知识库里没有找到与这个问题对应的答案。您可以换个说法，或联系客户经理进一步解答。",
            "这个问题我确认清楚后再答复您，避免说错。您方便补充一下是消费贷还是经营贷吗？",
            [item["question"] for _, item in ranked[:top_k]], confidence=round(best_score, 2),
        )
    return _response(
        "faq", best_item["answer"], best_item.get("rm_script", ""),
        [item["question"] for _, item in ranked[1:top_k + 1]],
        label=best_item["category"], confidence=round(best_score, 2), best_item=best_item,
    )
