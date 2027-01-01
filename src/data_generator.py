"""模拟个人信贷客户数据生成器（只用标准库，不含任何真实客户信息）。

违约标签的生成原则：
- 先为每位客户生成“隐藏的真实状况”（还款意愿、收入冲击、未披露负债），这些字段不会写进数据表；
- 是否违约由隐藏状况和实际偿债压力决定，生成过程不读取评分卡的得分或风险等级；
- 因此可以用这份数据检验评分卡的排序能力，而不是用评分结果证明评分结果。

注意：数据仍是模拟的，检验结果只说明方法可行，不代表真实业务表现。

运行方式（项目根目录）：python -m src.data_generator
"""

from __future__ import annotations

import csv
import math
import random
from pathlib import Path
from typing import Any

from src.risk_engine import assess_customer_risk, calc_equal_installment_payment

# 职业：占比、收入均值/标准差、信用分均值、收入冲击强度
OCCUPATION_PROFILE = {
    "国企/机关/事业单位": (0.24, 14500, 4200, 718, 0.6),
    "上市/大型民企职员": (0.28, 18000, 6200, 705, 0.9),
    "普通民企职员": (0.25, 10500, 3500, 680, 1.1),
    "小微企业主/个体户": (0.15, 22000, 9500, 672, 1.6),
    "自由职业/灵活就业": (0.08, 9500, 4800, 658, 1.7),
}
LOAN_PURPOSES = [("个人消费装修", 0.28), ("购车分期", 0.20), ("日常周转消费", 0.22), ("经营资金周转", 0.18), ("教育/医疗备付", 0.12)]
CITIES = [("一线城市", 0.22), ("新一线城市", 0.30), ("二线城市", 0.28), ("三四线城市", 0.20)]


def _pick(rng: random.Random, options: list[tuple[str, float]]) -> str:
    return rng.choices([o[0] for o in options], weights=[o[1] for o in options], k=1)[0]


def _clip(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def generate_mock_customers(num_records: int = 3000, seed: int = 2026) -> list[dict[str, Any]]:
    """生成模拟客户记录。"""
    rng = random.Random(seed)
    rows: list[dict[str, Any]] = []

    for idx in range(1, num_records + 1):
        # ---- 隐藏的真实状况（不写入数据表）----
        willingness = rng.gauss(0, 1)          # 还款意愿与习惯，越高越好
        occupation = _pick(rng, [(k, v[0]) for k, v in OCCUPATION_PROFILE.items()])
        _, income_mean, income_sd, score_mean, shock_scale = OCCUPATION_PROFILE[occupation]
        income_shock = abs(rng.gauss(0, 0.20 * shock_scale))   # 未来收入下滑比例
        hidden_debt_ratio = max(0.0, rng.gauss(-0.02, 0.06))   # 未披露负债占收入比例

        # ---- 可观察信息 ----
        age = rng.randint(22, 58)
        work_years = min(age - 21, rng.randint(0 if "民企职员" in occupation or "自由" in occupation else 1, 18))
        monthly_income = round(_clip(rng.gauss(income_mean, income_sd), 4000, 65000) / 500) * 500
        existing_debt = round(monthly_income * _clip(rng.gauss(0.16, 0.12) - 0.02 * willingness, 0, 0.62) / 100) * 100
        credit_score = int(_clip(score_mean + 38 * willingness + rng.gauss(0, 32), 450, 850))
        overdue_rate = math.exp(-1.75 - 0.85 * willingness)
        overdue = min(6, sum(1 for _ in range(12) if rng.random() < overdue_rate / 12 * 1.4))
        aum_wan = round(min(200.0, rng.expovariate(1 / 12) * (monthly_income / 14000)), 1)

        purpose = _pick(rng, LOAN_PURPOSES)
        term = rng.choice([36, 48, 60]) if purpose == "购车分期" else rng.choice([24, 36, 36, 48])
        annual_rate = round(rng.uniform(3.0, 6.0), 2)
        # 多数人按收入量力申请，少数人申请明显偏高
        multiple = _clip(rng.lognormvariate(1.75, 0.50), 1.5, 22)
        amount = int(_clip(round(monthly_income * multiple / 10000) * 10000, 10000, 500000))

        result = assess_customer_risk(
            age=age, occupation=occupation, work_years=work_years, monthly_income=monthly_income,
            existing_monthly_debt=existing_debt, credit_score=credit_score, overdue_12m=overdue,
            loan_amount=amount, loan_term_months=term, annual_rate_pct=annual_rate, bank_aum_wan=aum_wan,
            loan_purpose=purpose,
        )

        # ---- 违约：由真实偿债压力和还款意愿决定，不使用 result ----
        payment = calc_equal_installment_payment(amount, annual_rate, term)
        real_income = monthly_income * (1 - min(0.7, income_shock))
        real_burden = (existing_debt + payment) / real_income + hidden_debt_ratio
        buffer = min(1.0, aum_wan * 10000 / (payment * 12))    # 存款能覆盖一年月供的程度
        logit = -3.05 + 3.0 * (real_burden - 0.35) - 0.75 * willingness - 0.5 * buffer
        is_default = int(rng.random() < 1 / (1 + math.exp(-logit)))

        rows.append({
            "客户编号": f"C{idx:05d}", "年龄": age, "城市层级": _pick(rng, CITIES), "职业类型": occupation,
            "工作年限": work_years, "月收入_元": monthly_income, "现有月负债_元": existing_debt,
            "模拟信用分": credit_score, "近12个月逾期次数": overdue, "本行资产AUM_万元": aum_wan,
            "贷款用途": purpose, "申请金额_元": amount, "贷款期限_月": term, "参考年化利率_%": annual_rate,
            "综合负债收入比_%": round(result["combined_dti"] * 100, 1), "预估风险评分": result["total_score"],
            "风险等级": result["risk_level"], "初筛结论": result["segment_tag"],
            "触发红线": int(bool(result["vetoes"])), "是否违约": is_default,
        })
    return rows


def save_csv(rows: list[dict[str, Any]], output_path: Path) -> None:
    """写入 UTF-8-SIG 编码 CSV，Excel 可直接打开。"""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    out_file = Path(__file__).resolve().parent.parent / "data" / "mock_customers.csv"
    data = generate_mock_customers()
    save_csv(data, out_file)
    print(f"已生成 {len(data)} 条模拟数据：{out_file}")
    print(f"整体模拟违约率：{sum(r['是否违约'] for r in data) / len(data) * 100:.2f}%")
