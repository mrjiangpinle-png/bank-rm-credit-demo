"""纯本地银行客服 FAQ 知识库匹配引擎（零费用、无需 API Key）。

特性：
1. 关键词权重 + 中文字符相似度（SequenceMatcher）混合匹配。
2. 自动识别投诉、消保、疑似诈骗、催收争议等敏感词，触发“转人工坐席与合规预警”。
3. 同时返回标准回答、客户经理推荐沟通话术与相关问题推荐。
"""

from __future__ import annotations

import json
import re
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

ESCALATION_KEYWORDS = [
    "投诉",
    "银保监",
    "金融监管",
    "12378",
    "起诉",
    "法院",
    "律师",
    "暴力催收",
    "骚扰",
    "诈骗",
    "被骗",
    "盗刷",
    "冒名",
    "身份证丢了",
    "媒体曝光",
    "举报",
]


def _normalize(text: str) -> str:
    """去除常见标点与空格，便于中文匹配。"""
    cleaned = re.sub(r"[\s，。！？、；：（）()【】\[\]\"'‘’“”.,!?;:-]+", "", text.lower())
    return cleaned


def load_faq_kb(kb_path: Path | None = None) -> list[dict[str, Any]]:
    """读取 JSON 格式的银行 FAQ 知识库。"""
    if kb_path is None:
        kb_path = Path(__file__).resolve().parent.parent / "faq_kb.json"
    with kb_path.open("r", encoding="utf-8") as file:
        data = json.load(file)
    if not isinstance(data, list):
        raise ValueError("FAQ 知识库格式应为 JSON 列表")
    return data


def detect_escalation(user_query: str) -> list[str]:
    """检测用户提问是否包含需要升级转人工或合规介入的敏感词。"""
    normalized = _normalize(user_query)
    hits = [kw for kw in ESCALATION_KEYWORDS if kw in normalized]
    return hits


def match_faq(user_query: str, kb: list[dict[str, Any]], top_k: int = 3) -> dict[str, Any]:
    """根据用户提问返回最佳匹配答案、敏感词升级提醒与相关问题。"""
    query = user_query.strip()
    if not query:
        return {
            "escalated": False,
            "escalation_hits": [],
            "matched": False,
            "confidence": 0.0,
            "best_item": None,
            "answer": "请输入您想咨询的问题，例如：“申请消费贷需要什么材料？”或“等额本息和等额本金有什么区别？”。",
            "rm_script": "可以先引导客户简要说明贷款用途、金额以及最关心的问题点。",
            "suggestions": [item["question"] for item in kb[:3]],
        }

    escalation_hits = detect_escalation(query)
    if escalation_hits:
        return {
            "escalated": True,
            "escalation_hits": escalation_hits,
            "matched": False,
            "confidence": 1.0,
            "best_item": None,
            "answer": (
                "检测到当前咨询涉及【" + "、".join(escalation_hits) + "】等高敏感/风险事项。"
                "为保障客户权益与合规要求，本自动助手不做定性答复，已为您标记【优先转接人工客服 / 消保合规专员】。"
            ),
            "rm_script": (
                "“非常理解您的心情，您反馈的问题我们高度重视。为了能更准确、及时地为您核实处理，"
                "我先帮您记录具体情况并立即联系我们的专属客服/合规同事跟进，请您保持电话畅通；"
                "若涉及账户异常或疑似诈骗，请第一时间挂断可疑来电并通过官方 App 或网点核实。”"
            ),
            "suggestions": [
                "怎么判断是不是银行官方客服？遇到陌生电话怎么办？",
                "人工客服和线下网点客户经理一般什么时候联系最合适？",
            ],
        }

    q_norm = _normalize(query)
    scored_items: list[tuple[float, dict[str, Any]]] = []

    for item in kb:
        question_norm = _normalize(item["question"])
        keywords = [_normalize(k) for k in item.get("keywords", []) if k.strip()]

        # 1. 问题整句相似度
        sim_q = SequenceMatcher(None, q_norm, question_norm).ratio()

        # 2. 关键词命中率 + 子串加分
        hit_count = 0
        exact_keyword_score = 0.0
        for kw in keywords:
            if kw and (kw in q_norm or q_norm in kw):
                hit_count += 1
                exact_keyword_score += 0.22
        kw_score = min(0.75, exact_keyword_score)

        # 3. 与分类名/答案摘要的轻量重合度
        answer_snippet = _normalize(item.get("answer", "")[:80])
        sim_ans = SequenceMatcher(None, q_norm, answer_snippet).ratio() * 0.25

        # 4. 如果直接包含整段问题关键部分则高置信度
        contains_bonus = 0.30 if (len(q_norm) >= 4 and (q_norm in question_norm or question_norm in q_norm)) else 0.0

        total_score = min(1.0, sim_q * 0.55 + kw_score + sim_ans + contains_bonus)
        scored_items.append((total_score, item))

    scored_items.sort(key=lambda pair: pair[0], reverse=True)
    best_score, best_item = scored_items[0]

    suggestions = [item["question"] for _, item in scored_items[1 : top_k + 1]]

    if best_score < 0.30:
        return {
            "escalated": False,
            "escalation_hits": [],
            "matched": False,
            "confidence": round(best_score, 2),
            "best_item": None,
            "answer": (
                "抱歉，本地知识库暂时没有找到与您问题高度匹配的答案。"
                "您可以换一种问法（如使用“利率、材料、逾期、提前还款、额度”等关键词），"
                "或点击下方推荐问题，必要时可联系人工客户经理进一步解答。"
            ),
            "rm_script": (
                "“您这个问题我帮您确认清楚后再给您准确答复，避免误导您。方便的话可以简单补充一下您的具体业务场景（例如是消费贷还是经营贷）吗？”"
            ),
            "suggestions": [item["question"] for _, item in scored_items[:top_k]],
        }

    return {
        "escalated": False,
        "escalation_hits": [],
        "matched": True,
        "confidence": round(best_score, 2),
        "best_item": best_item,
        "answer": best_item["answer"],
        "rm_script": best_item.get("rm_script", ""),
        "suggestions": suggestions,
    }
