"""银行客户经理信贷初筛与风险评分引擎（规则评分卡版）。

说明：
- 本模块采用可解释的透明规则评分卡（满分 100 分），便于业务理解与面试讲解。
- 仅供教学与简历演示使用，不构成真实银行信贷审批标准。
"""

from __future__ import annotations

from typing import Any


def calc_equal_installment_payment(principal: float, annual_rate_pct: float, term_months: int) -> float:
    """计算等额本息每月还款额。"""
    if principal <= 0 or term_months <= 0:
        return 0.0
    monthly_rate = annual_rate_pct / 100.0 / 12.0
    if monthly_rate <= 0:
        return principal / term_months
    factor = (1 + monthly_rate) ** term_months
    return principal * monthly_rate * factor / (factor - 1)


def compare_repayment_methods(principal: float, annual_rate_pct: float, term_months: int) -> dict[str, Any]:
    """对比等额本息与等额本金两种还款方式。"""
    if principal <= 0 or term_months <= 0:
        raise ValueError("贷款金额和期限必须大于 0")
    monthly_rate = annual_rate_pct / 100.0 / 12.0

    # 等额本息
    emi = calc_equal_installment_payment(principal, annual_rate_pct, term_months)
    emi_total = emi * term_months
    emi_interest = emi_total - principal

    # 等额本金
    monthly_principal = principal / term_months
    first_month_ep = monthly_principal + principal * monthly_rate
    last_month_ep = monthly_principal + monthly_principal * monthly_rate
    ep_interest = (term_months + 1) * principal * monthly_rate / 2.0
    ep_total = principal + ep_interest

    return {
        "equal_installment": {
            "name": "等额本息",
            "monthly_payment": round(emi, 2),
            "total_interest": round(emi_interest, 2),
            "total_repayment": round(emi_total, 2),
            "feature": "每月还款额固定，前期月供压力更小，适合收入稳定的工薪客户。",
        },
        "equal_principal": {
            "name": "等额本金",
            "first_month_payment": round(first_month_ep, 2),
            "last_month_payment": round(last_month_ep, 2),
            "total_interest": round(ep_interest, 2),
            "total_repayment": round(ep_total, 2),
            "feature": "前期月供较高但逐月递减，总利息更少，适合当前现金流充裕的客户。",
        },
        "interest_saved_by_ep": round(max(0.0, emi_interest - ep_interest), 2),
    }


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
        return 16, "近 12 个月存在 1 次逾期，需确认是否为短期遗忘及是否已结清"
    if overdue_12m == 2:
        return 8, "近 12 个月逾期达 2 次，还款履约稳定性存疑"
    return 0, f"近 12 个月逾期达 {overdue_12m} 次，触发审慎红线提示"


def _score_dti(combined_dti: float) -> tuple[int, str | None]:
    if combined_dti <= 0.35:
        return 25, None
    if combined_dti <= 0.50:
        return 18, "综合负债收入比处于 35%–50%，月供有一定压力"
    if combined_dti <= 0.65:
        return 10, "综合负债收入比超过 50%，建议降低申请金额或拉长期限"
    return 2, "综合负债收入比高于 65%，偿债覆盖能力不足"


def _score_stability(occupation: str, work_years: int) -> tuple[int, str | None]:
    base_map = {
        "国企/机关/事业单位": 6,
        "上市/大型民企职员": 5,
        "普通民企职员": 4,
        "小微企业主/个体户": 3,
        "自由职业/灵活就业": 2,
    }
    base = base_map.get(occupation, 3)
    year_bonus = 4 if work_years >= 5 else (3 if work_years >= 3 else (2 if work_years >= 1 else 0))
    total = min(10, base + year_bonus)
    reason = None
    if work_years < 1:
        reason = "当前工作/经营年限不足 1 年，收入稳定性有待观察"
    elif occupation in ("小微企业主/个体户", "自由职业/灵活就业"):
        reason = f"{occupation}收入波动相对较大，建议核验近 6–12 个月银行流水"
    return total, reason


def _score_aum(bank_aum_wan: float) -> tuple[int, str | None]:
    if bank_aum_wan >= 20:
        return 10, None
    if bank_aum_wan >= 5:
        return 7, None
    if bank_aum_wan >= 1:
        return 4, "本行金融资产贡献一般，可同步沟通代发工资/理财沉淀"
    return 1, "尚未在本行沉淀资产，属于新拓展客户，交叉营销空间较大"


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
) -> dict[str, Any]:
    """对个人信贷客户执行初步风险评估，并输出客户经理操作指引与沟通话术。"""
    if age < 18 or age > 70:
        raise ValueError("客户年龄需在 18 至 70 岁之间")
    if monthly_income <= 0:
        raise ValueError("月收入必须大于 0")
    if existing_monthly_debt < 0:
        raise ValueError("现有月负债不能为负数")
    if loan_amount <= 0 or loan_term_months <= 0:
        raise ValueError("申请金额和贷款期限必须大于 0")
    if credit_score < 300 or credit_score > 900:
        raise ValueError("模拟信用分需在 300 至 900 之间")
    if overdue_12m < 0:
        raise ValueError("逾期次数不能为负数")
    if bank_aum_wan < 0:
        raise ValueError("本行资产不能为负数")

    new_monthly_payment = calc_equal_installment_payment(loan_amount, annual_rate_pct, loan_term_months)
    existing_dti = existing_monthly_debt / monthly_income
    combined_dti = (existing_monthly_debt + new_monthly_payment) / monthly_income

    credit_pts, credit_note = _score_credit(credit_score)
    overdue_pts, overdue_note = _score_overdue(overdue_12m)
    dti_pts, dti_note = _score_dti(combined_dti)
    stability_pts, stability_note = _score_stability(occupation, work_years)
    aum_pts, aum_note = _score_aum(bank_aum_wan)

    total_score = credit_pts + overdue_pts + dti_pts + stability_pts + aum_pts
    reasons = [note for note in [credit_note, overdue_note, dti_note, stability_note, aum_note] if note]

    # 参考安全额度（以综合 DTI 不超过 50% 反推大致可承受月供）
    safe_extra_payment = max(0.0, monthly_income * 0.50 - existing_monthly_debt)
    if new_monthly_payment > 0:
        suggested_max_amount = round(min(loan_amount * 1.2, loan_amount * (safe_extra_payment / new_monthly_payment)) / 10000) * 10000
    else:
        suggested_max_amount = 0.0
    suggested_max_amount = max(0.0, suggested_max_amount)

    if total_score >= 80 and overdue_12m <= 1 and combined_dti <= 0.55:
        risk_level = "低风险"
        segment_tag = "优质潜力客"
        decision = "建议优先跟进推进，可尝试申请优势利率及快速通道"
        products = [
            "标准信用消费贷 / 公积金快贷（主推）",
            "信用卡分期或备用金（备用补充）",
            "交叉营销：本行理财、定期存款、手机银行活跃绑定",
        ]
        documents = [
            "身份证原件与实名手机号",
            "近 6 个月工资代发或常用银行卡流水",
            "公积金/个税 APP 收入记录截图",
        ]
        rm_script = (
            "您好！根据您目前的收入稳定性和信用情况，初步测算您的资质非常不错，"
            f"本次申请 {loan_amount / 10000:.1f} 万元、预计每月还款约 {new_monthly_payment:,.0f} 元，"
            "整体在比较舒适的承受范围内。如果您方便补充近半年流水和个税/公积金信息，"
            "我这边可以帮您优先准备申请材料并关注近期优惠利率活动。"
            "另外提醒您，最终额度和利率以我行正式审批为准。"
        )
    elif total_score >= 60 and overdue_12m <= 2:
        risk_level = "中风险"
        segment_tag = "审慎关注客"
        decision = "建议人工尽调复核，视情况调整金额、期限或补充增信"
        products = [
            "小额分期消费贷（适当控额）",
            "存单/房产等抵质押类贷款（如有担保物可显著提升通过率）",
            "拉长期限方案（降低月供压力）",
        ]
        documents = [
            "身份证及婚姻/居住证明",
            "近 12 个月主账户银行流水（核验稳定现金流）",
            "现有贷款或信用卡对账单 / 结清证明（如有）",
            "可选增信：房产证、定期存单、保单或共同借款人资料",
        ]
        if occupation in ("小微企业主/个体户",):
            documents.append("营业执照及近半年经营对公/收款流水")
        rm_script = (
            "您好！感谢您的信任。初步测算下来，您的申请有一定机会，不过系统提示在"
            f"【{'、'.join(reasons[:2]) if reasons else '部分风险指标'}】方面还需要进一步核实。"
            "为了帮您提升通过率并减轻还款压力，我建议我们可以先考虑两个方案："
            f"一是适当调整额度到 {max(3.0, suggested_max_amount / 10000):.0f} 万元左右或延长还款期限；"
            "二是补充更完整的收入流水或担保资产。您看哪种方式更适合您？"
        )
    else:
        risk_level = "高风险"
        segment_tag = "暂缓准入客"
        decision = "建议暂缓提交信用贷申请，合规婉拒并做好长期关系维护"
        products = [
            "暂不推荐新增纯信用贷款",
            "可先提供储蓄存款、零钱理财等低风险基础金融服务",
            "若确有紧急资金需求且有足值抵押物，可转介抵押贷专员评估",
        ]
        documents = [
            "暂无需集中收集放款资料；如客户提出异议，可协助指导其自行查询个人征信报告",
            "做好沟通记录，避免向客户承诺“包通过”或推荐外部不明中介",
        ]
        rm_script = (
            "您好！非常感谢您联系我们。根据您目前的初步情况，系统评估现阶段直接申请信用贷款的"
            "通过率可能不太理想，而且强行提交申请还可能增加征信查询记录。"
            "从保护您信用记录和资金安全的角度出发，我更建议您先暂缓办理：接下来 3–6 个月保持按时还款、"
            "适当降低信用卡使用率并结清小额零散负债。后续条件改善后，随时联系我，我再为您重新测算。"
        )

    score_breakdown = [
        {"维度": "信用评分", "得分": credit_pts, "满分": 30},
        {"维度": "历史逾期", "得分": overdue_pts, "满分": 25},
        {"维度": "综合负债比(DTI)", "得分": dti_pts, "满分": 25},
        {"维度": "收入稳定性", "得分": stability_pts, "满分": 10},
        {"维度": "本行资产(AUM)", "得分": aum_pts, "满分": 10},
    ]

    return {
        "total_score": total_score,
        "risk_level": risk_level,
        "segment_tag": segment_tag,
        "decision": decision,
        "existing_dti": existing_dti,
        "combined_dti": combined_dti,
        "new_monthly_payment": round(new_monthly_payment, 2),
        "suggested_max_amount": suggested_max_amount,
        "reasons": reasons,
        "products": products,
        "documents": documents,
        "rm_script": rm_script,
        "score_breakdown": score_breakdown,
    }
