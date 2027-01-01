"""个人信贷初筛引擎：准入红线 + 五维评分卡 + 独立额度测算 + 方案对比 + 压力测试 + 还款计划。

判断顺序（先红线、后打分）：
1. 准入红线：包括用途合规红线与客户/方案红线，触发任意一条即不通过，不允许用高分抵消；
2. 五维评分卡：满分 100 分，每一分扣在哪里都能解释；
3. 参考额度：只由客户的收入、负债、费率与资质决定，与客户想借多少无关。

所有阈值集中在 POLICY 中，均为演示参数，不代表任何真实银行的审批标准。
"""

from __future__ import annotations

import math
from typing import Any

POLICY: dict[str, float] = {
    "min_age": 18,
    "max_age_at_maturity": 65,        # 贷款到期时的最高年龄
    "min_working_age": 16,            # 法定最低就业年龄，用于校验工龄
    "comfort_dti": 0.50,              # 额度测算使用的负债收入比上限
    "max_dti": 0.65,                  # 负债收入比红线
    "max_overdue": 3,                 # 近 12 个月逾期次数达到该值即触发红线
    "min_credit_score": 550,          # 模拟信用分红线
    "max_unsecured_amount": 500_000,  # 纯信用产品的演示额度上限
    "min_loan_amount": 10_000,        # 起贷金额
}

TERM_OPTIONS = [6, 12, 24, 36, 48, 60]

OCCUPATIONS = [
    "国企/机关/事业单位",
    "上市/大型民企职员",
    "普通民企职员",
    "小微企业主/个体户",
    "自由职业/灵活就业",
]
SELF_EMPLOYED = ("小微企业主/个体户", "自由职业/灵活就业")

ALLOWED_PURPOSES = [
    "个人消费装修",
    "购车分期",
    "教育/医疗备付",
    "日常周转消费",
    "经营资金周转",
]
PROHIBITED_PURPOSES = [
    "购房首付/偿还房贷（禁入）",
    "股票/基金/理财投资（禁入）",
    "归还信用卡/以贷养贷（禁入）",
]
LOAN_PURPOSES = ALLOWED_PURPOSES + PROHIBITED_PURPOSES
BUSINESS_PURPOSE = "经营资金周转"

# 用途决定产品和用途凭证：消费贷不能用于经营，经营用途必须走经营贷
PURPOSE_RULES: dict[str, tuple[str, str]] = {
    "个人消费装修": ("信用消费贷", "装修合同或报价单"),
    "购车分期": ("汽车分期贷款", "购车合同及首付款凭证"),
    "教育/医疗备付": ("信用消费贷", "缴费通知或费用清单"),
    "日常周转消费": ("信用消费贷", "消费用途说明及后续消费凭证"),
    BUSINESS_PURPOSE: ("个人经营性贷款", "营业执照、近 6 个月经营收款流水及采购或租赁合同"),
}


# --------------------------------------------------------------------------- #
# 还款计算与计划表
# --------------------------------------------------------------------------- #
def calc_equal_installment_payment(principal: float, annual_rate_pct: float, term_months: int) -> float:
    """等额本息每月还款额（不含增信等附加费用）。"""
    if principal <= 0 or term_months <= 0:
        return 0.0
    monthly_rate = annual_rate_pct / 100.0 / 12.0
    if monthly_rate <= 0:
        return principal / term_months
    factor = (1 + monthly_rate) ** term_months
    return principal * monthly_rate * factor / (factor - 1)


def calc_monthly_guarantee_fee(principal: float, guarantee_rate_pct: float) -> float:
    """按初始本金和年费率折算每月增信服务费。"""
    if principal <= 0 or guarantee_rate_pct <= 0:
        return 0.0
    return principal * guarantee_rate_pct / 100.0 / 12.0


def calc_affordable_principal(monthly_payment: float, annual_rate_pct: float, term_months: int) -> float:
    """由可承受月供反推本金（等额本息公式的逆运算）。"""
    if monthly_payment <= 0 or term_months <= 0:
        return 0.0
    return monthly_payment / calc_equal_installment_payment(1.0, annual_rate_pct, term_months)


def compare_repayment_methods(principal: float, annual_rate_pct: float, term_months: int) -> dict[str, Any]:
    """对比等额本息与等额本金两种还款方式。"""
    if principal <= 0 or term_months <= 0:
        raise ValueError("贷款金额和期限必须大于 0")
    monthly_rate = annual_rate_pct / 100.0 / 12.0

    emi = calc_equal_installment_payment(principal, annual_rate_pct, term_months)
    emi_total = emi * term_months
    emi_interest = emi_total - principal

    monthly_principal = principal / term_months
    ep_interest = (term_months + 1) * principal * monthly_rate / 2.0

    return {
        "equal_installment": {
            "name": "等额本息",
            "monthly_payment": round(emi, 2),
            "total_interest": round(emi_interest, 2),
            "total_repayment": round(emi_total, 2),
            "feature": "每月还款额固定，前期压力较小，适合收入稳定的工薪客户。",
        },
        "equal_principal": {
            "name": "等额本金",
            "first_month_payment": round(monthly_principal + principal * monthly_rate, 2),
            "last_month_payment": round(monthly_principal * (1 + monthly_rate), 2),
            "total_interest": round(ep_interest, 2),
            "total_repayment": round(principal + ep_interest, 2),
            "feature": "前期月供较高、逐月递减，总利息更少，适合当前现金流充裕的客户。",
        },
        "interest_saved_by_ep": round(max(0.0, emi_interest - ep_interest), 2),
    }


def build_repayment_schedule(
    principal: float, annual_rate_pct: float, term_months: int, method: str = "equal_installment",
) -> dict[str, list[dict[str, Any]]]:
    """生成逐期还款计划表及按年汇总表。

    method: "equal_installment"（等额本息）或 "equal_principal"（等额本金）。
    """
    if principal <= 0 or term_months <= 0:
        raise ValueError("贷款金额和期限必须大于 0")
    if method not in ("equal_installment", "equal_principal"):
        raise ValueError("method 仅支持 equal_installment 或 equal_principal")

    monthly_rate = annual_rate_pct / 100.0 / 12.0
    remaining = float(principal)
    monthly_rows: list[dict[str, Any]] = []

    emi = calc_equal_installment_payment(principal, annual_rate_pct, term_months)
    fixed_principal = principal / term_months

    for period in range(1, term_months + 1):
        interest = remaining * monthly_rate
        if period == term_months:
            paid_principal = remaining
            payment = paid_principal + interest
            remaining = 0.0
        elif method == "equal_installment":
            paid_principal = emi - interest
            payment = emi
            remaining = max(0.0, remaining - paid_principal)
        else:
            paid_principal = fixed_principal
            payment = paid_principal + interest
            remaining = max(0.0, remaining - paid_principal)

        monthly_rows.append({
            "期次": period,
            "月供": round(payment, 2),
            "偿还本金": round(paid_principal, 2),
            "偿还利息": round(interest, 2),
            "剩余本金": round(remaining, 2),
        })

    yearly_rows: list[dict[str, Any]] = []
    num_years = math.ceil(term_months / 12)
    for year in range(1, num_years + 1):
        chunk = monthly_rows[(year - 1) * 12 : year * 12]
        start_p, end_p = chunk[0]["期次"], chunk[-1]["期次"]
        yearly_principal = sum(r["偿还本金"] for r in chunk)
        yearly_interest = sum(r["偿还利息"] for r in chunk)
        yearly_rows.append({
            "年份": f"第 {year} 年",
            "覆盖期数": f"第 {start_p}–{end_p} 期",
            "当年还本": round(yearly_principal, 2),
            "当年付息": round(yearly_interest, 2),
            "当年合计": round(yearly_principal + yearly_interest, 2),
            "期末剩余本金": chunk[-1]["剩余本金"],
        })

    return {"monthly": monthly_rows, "yearly": yearly_rows}


# --------------------------------------------------------------------------- #
# 五维评分卡：每个函数返回（得分，内部风险提示）
# --------------------------------------------------------------------------- #
def _score_credit(credit_score: int) -> tuple[int, str | None]:
    if credit_score >= 760:
        return 30, None
    if credit_score >= 700:
        return 25, None
    if credit_score >= 650:
        return 20, "信用分处于中等区间，建议重点核查近半年征信查询次数"
    if credit_score >= 600:
        return 12, "信用分偏低，需排查信用卡使用率及多头借贷情况"
    return 5, "信用分过低，历史信用资质较弱"


def _score_overdue(overdue_12m: int) -> tuple[int, str | None]:
    if overdue_12m == 0:
        return 25, None
    if overdue_12m == 1:
        return 16, "近 12 个月有 1 次逾期，需确认原因及是否已结清"
    if overdue_12m == 2:
        return 8, "近 12 个月逾期 2 次，还款稳定性存疑"
    return 0, f"近 12 个月逾期 {overdue_12m} 次"


def _score_dti(combined_dti: float) -> tuple[int, str | None]:
    if combined_dti <= 0.35:
        return 25, None
    if combined_dti <= 0.50:
        return 18, "综合负债收入比处于 35%–50%，月供有一定压力"
    if combined_dti <= 0.65:
        return 10, "综合负债收入比超过 50%，建议降低金额或拉长期限"
    return 0, "综合负债收入比超过 65%，偿债能力不足"


def _score_stability(occupation: str, work_years: int) -> tuple[int, str | None]:
    base_map = {
        "国企/机关/事业单位": 6,
        "上市/大型民企职员": 5,
        "普通民企职员": 4,
        "小微企业主/个体户": 3,
        "自由职业/灵活就业": 2,
    }
    year_bonus = 4 if work_years >= 5 else (3 if work_years >= 3 else (2 if work_years >= 1 else 0))
    total = min(10, base_map.get(occupation, 3) + year_bonus)
    reason = None
    if work_years < 1:
        reason = "当前工作/经营年限不足 1 年，收入稳定性有待观察"
    elif occupation in SELF_EMPLOYED:
        reason = "收入波动相对较大，建议核验近 6–12 个月银行流水"
    return total, reason


def _score_aum(bank_aum_wan: float) -> tuple[int, str | None]:
    if bank_aum_wan >= 20:
        return 10, None
    if bank_aum_wan >= 5:
        return 7, None
    if bank_aum_wan >= 1:
        return 4, "本行资产沉淀一般，可同步沟通代发工资或存款"
    return 1, "尚未在本行沉淀资产，属于新拓展客户"


def _qualification_factor(qualification_score: int) -> float:
    """资质系数：按不含 DTI 的四个维度（满分 75）折算，因此与申请金额无关。"""
    if qualification_score >= 58:
        return 1.0
    if qualification_score >= 45:
        return 0.8
    return 0.5


# --------------------------------------------------------------------------- #
# 输入校验
# --------------------------------------------------------------------------- #
def validate_inputs(
    *, age: int, work_years: int, monthly_income: float, existing_monthly_debt: float,
    credit_score: int, overdue_12m: int, loan_amount: float, loan_term_months: int, bank_aum_wan: float,
    guarantee_rate_pct: float = 0.0,
) -> list[str]:
    """返回输入错误列表；为空表示通过。"""
    errors: list[str] = []
    if age < POLICY["min_age"] or age > 70:
        errors.append("客户年龄需在 18 至 70 岁之间")
    if work_years < 0 or work_years > max(0, age - POLICY["min_working_age"]):
        errors.append(f"{age} 岁客户的工作年限不可能达到 {work_years} 年，请核对年龄或工龄")
    if monthly_income <= 0:
        errors.append("月收入必须大于 0")
    if existing_monthly_debt < 0:
        errors.append("现有月负债不能为负数")
    if loan_amount <= 0 or loan_term_months <= 0:
        errors.append("申请金额和贷款期限必须大于 0")
    if credit_score < 300 or credit_score > 900:
        errors.append("模拟信用分需在 300 至 900 之间")
    if overdue_12m < 0:
        errors.append("逾期次数不能为负数")
    if bank_aum_wan < 0:
        errors.append("本行资产不能为负数")
    if guarantee_rate_pct < 0:
        errors.append("增信服务费率不能为负数")
    return errors


# --------------------------------------------------------------------------- #
# 主评估
# --------------------------------------------------------------------------- #
def assess_customer_risk(
    *,
    age: int,
    occupation: str,
    work_years: int,
    monthly_income: float,
    existing_monthly_debt: float,
    credit_score: int,
    overdue_12m: int,
    loan_amount: float,
    loan_term_months: int,
    annual_rate_pct: float = 4.2,
    bank_aum_wan: float = 0.0,
    guarantee_rate_pct: float = 0.0,
    loan_purpose: str = "个人消费装修",
) -> dict[str, Any]:
    """对个人信贷客户做初筛，输出结论、额度、材料和话术。

    guarantee_rate_pct：增信服务费（按初始本金年费率计、按月收取），计入真实月供与 DTI。
    loan_purpose：贷款用途，命中禁入用途时触发合规红线。
    """
    errors = validate_inputs(
        age=age, work_years=work_years, monthly_income=monthly_income,
        existing_monthly_debt=existing_monthly_debt, credit_score=credit_score, overdue_12m=overdue_12m,
        loan_amount=loan_amount, loan_term_months=loan_term_months, bank_aum_wan=bank_aum_wan,
        guarantee_rate_pct=guarantee_rate_pct,
    )
    if errors:
        raise ValueError("；".join(errors))

    base_payment = calc_equal_installment_payment(loan_amount, annual_rate_pct, loan_term_months)
    monthly_fee = calc_monthly_guarantee_fee(loan_amount, guarantee_rate_pct)
    payment = base_payment + monthly_fee
    existing_dti = existing_monthly_debt / monthly_income
    combined_dti = (existing_monthly_debt + payment) / monthly_income

    credit_pts, credit_note = _score_credit(credit_score)
    overdue_pts, overdue_note = _score_overdue(overdue_12m)
    dti_pts, dti_note = _score_dti(combined_dti)
    stability_pts, stability_note = _score_stability(occupation, work_years)
    aum_pts, aum_note = _score_aum(bank_aum_wan)
    qualification = credit_pts + overdue_pts + stability_pts + aum_pts
    total_score = qualification + dti_pts

    # ---- 准入红线：customer = 客户/合规不满足；plan = 换个方案可能满足 ----
    customer_vetoes: list[str] = []
    plan_vetoes: list[str] = []
    purpose_veto = loan_purpose in PROHIBITED_PURPOSES
    if purpose_veto:
        customer_vetoes.append(f"申报用途【{loan_purpose}】属于个人信贷资金禁入领域，违反合规要求")
    if overdue_12m >= POLICY["max_overdue"]:
        customer_vetoes.append(f"近 12 个月逾期 {overdue_12m} 次，达到 {POLICY['max_overdue']} 次红线")
    if credit_score < POLICY["min_credit_score"]:
        customer_vetoes.append(f"模拟信用分 {credit_score}，低于 {POLICY['min_credit_score']} 分红线")
    if existing_dti >= POLICY["comfort_dti"]:
        customer_vetoes.append(f"现有负债已占收入 {existing_dti * 100:.0f}%，没有新增月供空间")

    max_term = max(0, int((POLICY["max_age_at_maturity"] - age) * 12))
    if max_term < min(TERM_OPTIONS):
        customer_vetoes.append(f"客户 {age} 岁，到期年龄将超过 {POLICY['max_age_at_maturity']} 岁上限")
    elif loan_term_months > max_term:
        plan_vetoes.append(
            f"贷款到期时约 {age + loan_term_months / 12:.0f} 岁，超过 {POLICY['max_age_at_maturity']} 岁上限，"
            f"期限最长 {max_term} 个月"
        )
    if combined_dti > POLICY["max_dti"]:
        fee_hint = "（含增信服务费）" if guarantee_rate_pct > 0 else ""
        plan_vetoes.append(f"加上本次月供{fee_hint}后负债收入比为 {combined_dti * 100:.0f}%，超过 {POLICY['max_dti'] * 100:.0f}% 红线")

    # ---- 参考额度：不使用 loan_amount，保证与申请金额无关（同步考虑增信费率） ----
    unit_payment = (
        calc_equal_installment_payment(1.0, annual_rate_pct, loan_term_months)
        + calc_monthly_guarantee_fee(1.0, guarantee_rate_pct)
    )
    available_monthly = max(0.0, monthly_income * POLICY["comfort_dti"] - existing_monthly_debt)
    capacity = available_monthly / unit_payment if unit_payment > 0 else 0.0
    limit = min(capacity * _qualification_factor(qualification), POLICY["max_unsecured_amount"])
    suggested = int(limit // 1000) * 1000
    if customer_vetoes or loan_term_months > max_term or suggested < POLICY["min_loan_amount"]:
        suggested = 0

    over_limit = loan_amount > suggested
    notes = [n for n in (credit_note, overdue_note, dti_note, stability_note, aum_note) if n]
    if guarantee_rate_pct > 0:
        notes.append(f"已计入增信服务费 {guarantee_rate_pct:.2f}%/年（每月约 {monthly_fee:,.0f} 元）")
    if not (customer_vetoes or plan_vetoes) and over_limit:
        notes.insert(0, f"申请金额高于参考额度 {suggested / 10000:.1f} 万元" if suggested else "测算后的参考额度低于起贷金额")

    # 受薪人员申报经营用途：先核实是否真有经营实体，不能直接推进
    purpose_mismatch = loan_purpose == BUSINESS_PURPOSE and occupation not in SELF_EMPLOYED
    if purpose_mismatch:
        notes.insert(0, "申报经营用途，但职业为受薪人员，需核实是否有真实经营实体")

    if customer_vetoes:
        status = "decline"
    elif plan_vetoes:
        status = "adjust"
    elif total_score < 60:
        status = "decline"
    elif total_score >= 80 and overdue_12m <= 1 and combined_dti <= POLICY["comfort_dti"] and not over_limit and not purpose_mismatch:
        status = "recommend"
    else:
        status = "review"

    profile = _build_profile(
        status=status, occupation=occupation, loan_amount=loan_amount, payment=payment, suggested=suggested,
        overdue_12m=overdue_12m, credit_score=credit_score, combined_dti=combined_dti, over_limit=over_limit,
        term_over=loan_term_months > max_term, max_term=max_term, purpose_veto=purpose_veto, loan_purpose=loan_purpose,
        purpose_mismatch=purpose_mismatch,
    )
    return {
        "status": status,
        "total_score": total_score,
        "combined_dti": combined_dti,
        "existing_dti": existing_dti,
        "base_monthly_payment": round(base_payment, 2),
        "monthly_guarantee_fee": round(monthly_fee, 2),
        "new_monthly_payment": round(payment, 2),
        "suggested_max_amount": float(suggested),
        "max_term_months": max_term,
        "loan_purpose": loan_purpose,
        "purpose_veto": purpose_veto,
        "customer_vetoes": customer_vetoes,
        "plan_vetoes": plan_vetoes,
        "vetoes": customer_vetoes + plan_vetoes,
        "reasons": notes,
        "score_breakdown": [
            {"维度": "信用评分", "得分": credit_pts, "满分": 30},
            {"维度": "历史逾期", "得分": overdue_pts, "满分": 25},
            {"维度": "负债收入比", "得分": dti_pts, "满分": 25},
            {"维度": "收入稳定性", "得分": stability_pts, "满分": 10},
            {"维度": "本行资产", "得分": aum_pts, "满分": 10},
        ],
        **profile,
    }


def _build_profile(
    *, status: str, occupation: str, loan_amount: float, payment: float, suggested: float, overdue_12m: int,
    credit_score: int, combined_dti: float, over_limit: bool, term_over: bool, max_term: int,
    purpose_veto: bool = False, loan_purpose: str = "个人消费装修", purpose_mismatch: bool = False,
) -> dict[str, Any]:
    """根据结论生成标签、产品、材料和对客话术。"""
    amount_wan = f"{loan_amount / 10000:g}"
    suggested_wan = f"{suggested / 10000:g}"
    closing = "最终额度和利率以我行正式审批为准。"
    review_docs = [
        "身份证及婚姻/居住证明",
        "近 12 个月主账户银行流水",
        "现有贷款、信用卡对账单或结清证明",
        "可选增信：共同借款人收入证明、定期存单、房产证等",
    ]
    product, purpose_doc = PURPOSE_RULES.get(loan_purpose, PURPOSE_RULES["日常周转消费"])
    review_docs.append(f"用途凭证：{purpose_doc}")
    if occupation == "小微企业主/个体户" and loan_purpose != BUSINESS_PURPOSE:
        review_docs.append("营业执照及近半年经营收款流水（用于核实收入）")

    if purpose_veto:
        return {
            "risk_level": "高风险",
            "segment_tag": "用途不合规",
            "decision": "当前申报用途属于个人信贷资金禁入范围，不予受理。",
            "products": ["个人消费贷/经营贷不可用于购房首付、证券投资或以贷养贷", "若有合法购房需求，可转介按揭贷款专员"],
            "documents": ["暂不收集贷款申请材料", "如客户确有合法合规用款需求，需按真实用途提供对应合同或发票依据"],
            "rm_script": (
                f"您好！按监管和银行合规要求，个人消费/经营贷款资金不能用于【{loan_purpose.replace('（禁入）', '')}】等场景，"
                "违规使用可能面临提前收回贷款的风险。如果您后续有装修、购车、教育等合法消费需求，"
                "或需要了解住房按揭等正规产品，我可以为您详细介绍。"
            ),
        }

    if status == "recommend":
        return {
            "risk_level": "低风险",
            "segment_tag": "优先跟进",
            "decision": "建议优先跟进，可按当前方案准备申请材料。",
            "products": [f"{product}（主推）", "放款后可维护代发工资、存款等日常业务"],
            "documents": ["身份证原件与实名手机号", "近 6 个月工资或常用账户流水", "公积金、个税或纳税记录", f"用途凭证：{purpose_doc}"],
            "rm_script": (
                f"您好！按您提供的信息初步测算，申请 {amount_wan} 万元，每月大约还 {payment:,.0f} 元，"
                "占收入的比例比较合适。您方便的话，准备一下近半年流水和个税或公积金记录，我帮您整理申请材料。"
                + closing
            ),
        }

    if status == "adjust":
        if term_over:
            years = max_term / 12
            tip = f"按您的年龄，这笔贷款期限最长可以做 {years:g} 年，我们需要先把期限缩短，再重新算月供和金额。"
        elif suggested:
            tip = f"按当前期限，比较稳妥的金额在 {suggested_wan} 万元以内。我们也可以看看延长期限，或增加共同借款人。"
        else:
            tip = "目前每月可用于还款的空间比较小，建议先结清一部分现有借款，或增加共同借款人后再重新测算。"
        return {
            "risk_level": "高风险",
            "segment_tag": "方案需调整",
            "decision": "当前方案触发红线，不建议按此提交；调整金额、期限或借款人后重新测算。",
            "products": [f"降低金额或调整期限后的{product}", "增加共同借款人的联合申请", "有足值抵押物时，转介抵押贷专员评估"],
            "documents": review_docs,
            "rm_script": (
                f"您好！按申请 {amount_wan} 万元测算，每月大约还 {payment:,.0f} 元。" + tip
                + "我把几种方案的月供和总利息列给您，您比较一下。" + closing
            ),
        }

    if status == "review":
        asks = []
        if purpose_mismatch:
            asks.append("营业执照和实际经营情况")
        if overdue_12m:
            asks.append("之前逾期的情况和结清时间")
        if occupation in SELF_EMPLOYED:
            asks.append("近一年的收款流水")
        if credit_score < 700:
            asks.append("近期其他贷款或信用卡的申请情况")
        if combined_dti > 0.35:
            asks.append("现有借款的每月还款明细")
        asks = asks or ["收入和现有借款的证明"]
        if over_limit and suggested:
            tip = f"另外，按目前情况测算，{suggested_wan} 万元以内会更稳妥，您看是否考虑调整金额。"
        else:
            tip = "金额本身在可承受范围内，材料核实清楚后就可以继续往下走。"
        return {
            "risk_level": "中风险",
            "segment_tag": "人工复核",
            "decision": "建议人工尽调复核，核实材料后再决定是否提交。",
            "products": [f"控制额度的{product}", "存单或房产等抵质押类贷款（如有担保物）", "增加共同借款人的联合申请"],
            "documents": review_docs,
            "rm_script": "您好！您的申请可以继续评估，我需要先和您核实一下" + "、".join(asks[:3]) + "。" + tip + closing,
        }

    return {
        "risk_level": "高风险",
        "segment_tag": "暂缓申请",
        "decision": "建议暂缓提交信用贷款申请，说明原因并保持联系。",
        "products": ["暂不推荐新增信用贷款", "可提供储蓄、账户管理等基础服务"],
        "documents": ["暂不收集申请材料", "客户有异议时，可指导其自行查询个人征信报告", "做好沟通记录，不承诺“包通过”，不推荐外部中介"],
        "rm_script": (
            "您好！感谢您联系我们。按目前的情况，现在申请信用贷款不太合适，提交后还会增加一次征信查询记录。"
            "建议您先按时还款，逐步结清小额借款，过 3 到 6 个月我们再重新评估。"
            "如果您现在还款有困难，也请告诉我，我帮您问一下可以申请的协商办法。"
        ),
    }


# --------------------------------------------------------------------------- #
# 方案对比与还款压力测试
# --------------------------------------------------------------------------- #
def compare_loan_plans(
    customer: dict[str, Any], *, loan_amount: float, loan_term_months: int, annual_rate_pct: float,
    co_income: float = 0.0, co_debt: float = 0.0, guarantee_rate_pct: float = 0.0,
    loan_purpose: str = "个人消费装修",
) -> list[dict[str, Any]]:
    """对比当前方案、降低金额、拉长期限、增加共同借款人四种做法。"""

    def evaluate(name: str, amount: float, term: int, note: str, **override: Any) -> dict[str, Any]:
        result = assess_customer_risk(
            **{**customer, **override}, loan_amount=amount, loan_term_months=term,
            annual_rate_pct=annual_rate_pct, guarantee_rate_pct=guarantee_rate_pct, loan_purpose=loan_purpose,
        )
        emi_interest = calc_equal_installment_payment(amount, annual_rate_pct, term) * term - amount
        total_fee = calc_monthly_guarantee_fee(amount, guarantee_rate_pct) * term
        return {
            "name": name, "amount": amount, "term": term, "payment": result["new_monthly_payment"],
            "interest": emi_interest + total_fee, "dti": result["combined_dti"], "status": result["status"],
            "risk_level": result["risk_level"], "segment_tag": result["segment_tag"], "note": note, "recommended": False,
        }

    current = evaluate("当前方案", loan_amount, loan_term_months, "客户原始诉求")
    base = assess_customer_risk(
        **customer, loan_amount=loan_amount, loan_term_months=loan_term_months,
        annual_rate_pct=annual_rate_pct, guarantee_rate_pct=guarantee_rate_pct, loan_purpose=loan_purpose,
    )
    plans = [current]
    if base["customer_vetoes"]:
        return plans

    max_term = base["max_term_months"]
    allowed = [t for t in TERM_OPTIONS if t <= max_term]
    usable_term = loan_term_months if loan_term_months <= max_term else max(allowed)
    at_usable = assess_customer_risk(
        **customer, loan_amount=loan_amount, loan_term_months=usable_term,
        annual_rate_pct=annual_rate_pct, guarantee_rate_pct=guarantee_rate_pct, loan_purpose=loan_purpose,
    )

    if usable_term != loan_term_months:
        plans.append(evaluate("缩短期限", loan_amount, usable_term, "满足到期年龄要求"))

    cap = at_usable["suggested_max_amount"]
    if 0 < cap < loan_amount:
        plans.append(evaluate("降低金额", cap, usable_term, "降到参考额度以内"))

    longer = [t for t in allowed if t > usable_term]
    if longer:
        fits = [
            t for t in longer
            if assess_customer_risk(
                **customer, loan_amount=loan_amount, loan_term_months=t,
                annual_rate_pct=annual_rate_pct, guarantee_rate_pct=guarantee_rate_pct, loan_purpose=loan_purpose,
            )["suggested_max_amount"] >= loan_amount
        ]
        term = fits[0] if fits else longer[-1]
        plans.append(evaluate("拉长期限", loan_amount, term, "月供下降，总息费增加"))

    if co_income > 0:
        plans.append(evaluate(
            "增加共同借款人", loan_amount, usable_term, "需同时核查对方年龄与征信",
            monthly_income=customer["monthly_income"] + co_income,
            existing_monthly_debt=customer["existing_monthly_debt"] + co_debt,
        ))

    rank = {"recommend": 0, "review": 1}
    passable = [p for p in plans if p["status"] in rank and p["dti"] <= POLICY["comfort_dti"]]
    if passable:
        min(passable, key=lambda p: (rank[p["status"]], -p["amount"], p["interest"]))["recommended"] = True
    return plans


def run_stress_test(
    *, monthly_income: float, existing_monthly_debt: float, loan_amount: float,
    loan_term_months: int, annual_rate_pct: float, guarantee_rate_pct: float = 0.0,
) -> list[dict[str, Any]]:
    """对当前方案做收入下滑与利率上浮压力测试。"""
    if monthly_income <= 0 or loan_amount <= 0 or loan_term_months <= 0:
        raise ValueError("月收入、申请金额和期限必须大于 0")

    scenarios = [
        ("基准情形", 1.00, 0.0),
        ("收入下降 15%", 0.85, 0.0),
        ("利率上浮 1.0%", 1.00, 1.0),
        ("叠加冲击（收入 -15% & 利率 +1.0%）", 0.85, 1.0),
    ]
    fee = calc_monthly_guarantee_fee(loan_amount, guarantee_rate_pct)
    base_dti = None
    rows: list[dict[str, Any]] = []

    for name, income_mult, rate_delta in scenarios:
        stressed_income = monthly_income * income_mult
        stressed_rate = annual_rate_pct + rate_delta
        payment = calc_equal_installment_payment(loan_amount, stressed_rate, loan_term_months) + fee
        dti = (existing_monthly_debt + payment) / stressed_income
        if base_dti is None:
            base_dti = dti

        if dti <= POLICY["comfort_dti"]:
            status = "舒适"
        elif dti <= POLICY["max_dti"]:
            status = "关注"
        else:
            status = "超红线"

        rows.append({
            "情形": name,
            "压力月收入": round(stressed_income, 2),
            "执行年化利率": round(stressed_rate, 2),
            "预计月供": round(payment, 2),
            "综合DTI": dti,
            "DTI变化": dti - base_dti,
            "风险状态": status,
        })
    return rows
