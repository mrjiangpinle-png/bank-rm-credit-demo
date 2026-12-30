"""模拟脱敏个人信贷客户数据生成器。

仅使用 Python 标准库生成教学与简历演示用数据，不包含任何真实银行客户信息。
运行方式：
    python src/data_generator.py
"""

from __future__ import annotations

import csv
import random
from pathlib import Path
from typing import Any

from risk_engine import assess_customer_risk

OCCUPATION_TYPES = [
    ("国企/机关/事业单位", 0.24),
    ("上市/大型民企职员", 0.28),
    ("普通民企职员", 0.25),
    ("小微企业主/个体户", 0.15),
    ("自由职业/灵活就业", 0.08),
]

LOAN_PURPOSES = [
    ("个人消费装修", 0.28),
    ("购车分期", 0.20),
    ("日常周转消费", 0.22),
    ("经营资金周转", 0.18),
    ("教育/医疗备付", 0.12),
]

CITIES = ["一线城市", "新一线城市", "二线城市", "三四线城市"]


def _weighted_choice(rng: random.Random, options: list[tuple[str, float]]) -> str:
    labels = [item[0] for item in options]
    weights = [item[1] for item in options]
    return rng.choices(labels, weights=weights, k=1)[0]


def generate_mock_customers(num_records: int = 600, seed: int = 2026) -> list[dict[str, Any]]:
    """生成指定数量的模拟脱敏个人信贷客户记录。"""
    rng = random.Random(seed)
    rows: list[dict[str, Any]] = []

    for idx in range(1, num_records + 1):
        customer_id = f"C{idx:05d}"
        age = rng.randint(22, 58)
        occupation = _weighted_choice(rng, OCCUPATION_TYPES)
        city_tier = rng.choices(CITIES, weights=[0.22, 0.30, 0.28, 0.20], k=1)[0]
        purpose = _weighted_choice(rng, LOAN_PURPOSES)

        if occupation == "国企/机关/事业单位":
            monthly_income = int(rng.gauss(14500, 4200))
            work_years = min(max(age - 22, 1), rng.randint(2, 20))
            credit_score = int(rng.gauss(715, 48))
        elif occupation == "上市/大型民企职员":
            monthly_income = int(rng.gauss(18000, 6200))
            work_years = min(max(age - 22, 1), rng.randint(1, 16))
            credit_score = int(rng.gauss(695, 55))
        elif occupation == "普通民企职员":
            monthly_income = int(rng.gauss(10500, 3500))
            work_years = min(max(age - 22, 0), rng.randint(1, 12))
            credit_score = int(rng.gauss(660, 62))
        elif occupation == "小微企业主/个体户":
            monthly_income = int(rng.gauss(22000, 9500))
            work_years = min(max(age - 22, 1), rng.randint(1, 18))
            credit_score = int(rng.gauss(655, 68))
        else:
            monthly_income = int(rng.gauss(9500, 4800))
            work_years = min(max(age - 22, 0), rng.randint(0, 10))
            credit_score = int(rng.gauss(635, 72))

        monthly_income = max(4000, min(65000, round(monthly_income / 500) * 500))
        credit_score = max(450, min(850, credit_score))

        debt_ratio_raw = max(0.0, min(0.65, rng.gauss(0.20, 0.14)))
        existing_monthly_debt = round((monthly_income * debt_ratio_raw) / 100) * 100

        if credit_score >= 720:
            overdue_12m = rng.choices([0, 1, 2], weights=[0.93, 0.06, 0.01], k=1)[0]
        elif credit_score >= 650:
            overdue_12m = rng.choices([0, 1, 2, 3], weights=[0.80, 0.14, 0.04, 0.02], k=1)[0]
        else:
            overdue_12m = rng.choices([0, 1, 2, 3, 4], weights=[0.50, 0.24, 0.15, 0.08, 0.03], k=1)[0]

        if purpose == "经营资金周转":
            loan_amount = rng.choice([8, 10, 15, 20, 25, 30]) * 10000
            loan_term_months = rng.choice([24, 36])
            annual_rate = round(rng.uniform(3.65, 5.20), 2)
        elif purpose == "购车分期":
            loan_amount = rng.choice([6, 8, 10, 12, 15, 20]) * 10000
            loan_term_months = rng.choice([36, 48, 60])
            annual_rate = round(rng.uniform(3.80, 5.80), 2)
        else:
            loan_amount = rng.choice([3, 5, 6, 8, 10, 12, 15]) * 10000
            loan_term_months = rng.choice([24, 36])
            annual_rate = round(rng.uniform(3.45, 6.00), 2)

        aum_wan = round(max(0.0, rng.expovariate(1 / 16.0)), 1)
        if occupation in ("国企/机关/事业单位", "上市/大型民企职员"):
            aum_wan = round(aum_wan * rng.uniform(1.0, 2.0), 1)
        aum_wan = min(200.0, aum_wan)

        result = assess_customer_risk(
            age=age,
            occupation=occupation,
            work_years=work_years,
            monthly_income=monthly_income,
            existing_monthly_debt=existing_monthly_debt,
            credit_score=credit_score,
            overdue_12m=overdue_12m,
            loan_amount=loan_amount,
            loan_term_months=loan_term_months,
            annual_rate_pct=annual_rate,
            bank_aum_wan=aum_wan,
        )

        # 基于风险等级生成更贴近零售银行实际的模拟违约概率（呈现明显单调区分度）
        risk_level = result["risk_level"]
        if risk_level == "低风险":
            default_prob = 0.022
        elif risk_level == "中风险":
            default_prob = 0.075
        else:
            default_prob = 0.215
        is_default = 1 if rng.random() < default_prob else 0

        rows.append(
            {
                "客户编号": customer_id,
                "年龄": age,
                "城市层级": city_tier,
                "职业类型": occupation,
                "工作年限": work_years,
                "月收入_元": monthly_income,
                "现有月负债_元": existing_monthly_debt,
                "模拟信用分": credit_score,
                "近12个月逾期次数": overdue_12m,
                "本行资产AUM_万元": aum_wan,
                "贷款用途": purpose,
                "申请金额_元": loan_amount,
                "贷款期限_月": loan_term_months,
                "参考年化利率_%": annual_rate,
                "综合负债收入比_%": round(result["combined_dti"] * 100, 1),
                "预估风险评分": result["total_score"],
                "风险等级": risk_level,
                "是否历史违约": is_default,
            }
        )

    return rows


def save_csv(rows: list[dict[str, Any]], output_path: Path) -> None:
    """将模拟客户数据写入 UTF-8-SIG 编码 CSV，方便 Excel 直接打开不乱码。"""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        return
    fieldnames = list(rows[0].keys())
    with output_path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    project_root = Path(__file__).resolve().parent.parent
    out_file = project_root / "data" / "mock_customers.csv"
    data = generate_mock_customers(num_records=600, seed=2026)
    save_csv(data, out_file)
    default_cnt = sum(row["是否历史违约"] for row in data)
    print(f"已生成 {len(data)} 条模拟脱敏客户数据：{out_file}")
    print(f"整体模拟违约率：{default_cnt / len(data) * 100:.2f}%")
