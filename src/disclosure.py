"""个人贷款综合融资成本测算与明示表。

依据《个人贷款业务明示综合融资成本规定》（2026 年 8 月 1 日起施行）的要素设计：
列明本金、各息费项目的收取方式/标准/主体、正常履约年化综合融资成本，以及违约情形的或有成本。
年化采用内部收益率（IRR）法折算，以单利口径展示（月 IRR × 12）。

这是教学演示，格式不等同于监管样表，也不能替代银行正式文件。
"""

from __future__ import annotations

from typing import Any

from src.risk_engine import calc_equal_installment_payment


def annualized_irr_pct(net_received: float, monthly_payments: list[float]) -> float:
    """求使现金流现值等于实际到手金额的月利率，乘 12 得到单利年化（%）。"""
    if net_received <= 0:
        raise ValueError("实际到手金额必须大于 0")
    if sum(monthly_payments) <= net_received:
        return 0.0

    def present_value(rate: float) -> float:
        return sum(p / (1 + rate) ** i for i, p in enumerate(monthly_payments, start=1))

    low, high = 0.0, 1.0
    while present_value(high) > net_received:
        high *= 2
    for _ in range(100):
        mid = (low + high) / 2
        if present_value(mid) > net_received:
            low = mid
        else:
            high = mid
    return (low + high) / 2 * 12 * 100


def build_cost_disclosure(
    *, principal: float, annual_rate_pct: float, term_months: int,
    guarantee_rate_pct: float = 0.0, upfront_fee: float = 0.0,
    overdue_markup_pct: float = 50.0, misuse_markup_pct: float = 100.0,
) -> dict[str, Any]:
    """生成明示表数据（等额本息）。

    guarantee_rate_pct：增信服务费，按初始本金的年费率计算、按月收取。
    upfront_fee：放款时一次性收取的费用（元）。
    """
    if upfront_fee >= principal:
        raise ValueError("一次性费用不能达到或超过贷款本金")

    emi = calc_equal_installment_payment(principal, annual_rate_pct, term_months)
    monthly_fee = principal * guarantee_rate_pct / 100 / 12
    base = annualized_irr_pct(principal, [emi] * term_months)
    with_fee = annualized_irr_pct(principal, [emi + monthly_fee] * term_months)
    total = annualized_irr_pct(principal - upfront_fee, [emi + monthly_fee] * term_months)

    interest_total = emi * term_months - principal
    items = [{
        "息费项目": "贷款利息", "收取方式": "按月，随本金等额偿还", "折算年化": base,
        "累计金额": interest_total, "收取主体": "贷款银行",
    }]
    if guarantee_rate_pct > 0:
        items.append({
            "息费项目": "增信服务费", "收取方式": "按月收取", "折算年化": with_fee - base,
            "累计金额": monthly_fee * term_months, "收取主体": "合作增信机构",
        })
    if upfront_fee > 0:
        items.append({
            "息费项目": "一次性费用", "收取方式": "放款时一次性收取", "折算年化": total - with_fee,
            "累计金额": upfront_fee, "收取主体": "按合同约定",
        })
    return {
        "principal": principal, "term_months": term_months, "items": items,
        "total_annual_pct": total,
        "total_cost": sum(i["累计金额"] for i in items),
        "monthly_payment": emi + monthly_fee,
        "contingent": [
            {"情形": "贷款逾期", "收取标准": f"逾期部分按年化 {annual_rate_pct * (1 + overdue_markup_pct / 100):.2f}% 计收罚息"
                                       f"（合同利率上浮 {overdue_markup_pct:.0f}%）", "收取主体": "贷款银行"},
            {"情形": "挪用贷款", "收取标准": f"挪用部分按年化 {annual_rate_pct * (1 + misuse_markup_pct / 100):.2f}% 计收罚息"
                                       f"（合同利率上浮 {misuse_markup_pct:.0f}%）", "收取主体": "贷款银行"},
        ],
        "statement": "除以上已明示的项目外，贷款人及其合作机构不再收取其他与贷款相关的息费。",
    }
