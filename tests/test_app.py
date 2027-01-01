"""运行：python -m pytest"""

from io import BytesIO
from pathlib import Path

import pandas as pd
import pytest
from docx import Document
from streamlit.testing.v1 import AppTest

from src.disclosure import annualized_irr_pct, build_cost_disclosure
from src.faq_assistant import load_faq_kb, match_faq, parse_loan_calculation
from src.risk_engine import (
    BUSINESS_PURPOSE,
    PROHIBITED_PURPOSES,
    assess_customer_risk,
    build_repayment_schedule,
    calc_affordable_principal,
    calc_equal_installment_payment,
    compare_loan_plans,
    run_stress_test,
)
from src.validation import cutoff_curve, cutoff_metrics, ks_auc, score_curve, segment_validation_table

ROOT = Path(__file__).resolve().parent.parent
GOOD = dict(age=35, occupation="国企/机关/事业单位", work_years=10, monthly_income=10000.0, existing_monthly_debt=0.0,
            credit_score=780, overdue_12m=0, bank_aum_wan=30.0)


def assess(amount=100_000, term=36, rate=4.2, **override):
    return assess_customer_risk(**{**GOOD, **override}, loan_amount=amount, loan_term_months=term, annual_rate_pct=rate)


# ---- 评分、红线与用途合规 ----
def test_high_dti_cannot_be_offset_by_other_scores():
    result = assess(existing_monthly_debt=9000.0)
    assert result["total_score"] >= 60 and result["status"] == "decline" and result["suggested_max_amount"] == 0


def test_suggested_amount_does_not_depend_on_requested_amount():
    assert len({assess(amount=a)["suggested_max_amount"] for a in (10_000, 100_000, 300_000, 2_000_000)}) == 1


def test_guarantee_fee_links_payment_dti_and_limit():
    no_fee = assess(amount=150_000, term=36, rate=4.2, guarantee_rate_pct=0.0)
    with_fee = assess(amount=150_000, term=36, rate=4.2, guarantee_rate_pct=2.0)
    assert with_fee["monthly_guarantee_fee"] == pytest.approx(250.0)
    assert with_fee["new_monthly_payment"] > no_fee["new_monthly_payment"]
    assert with_fee["combined_dti"] > no_fee["combined_dti"]
    assert with_fee["suggested_max_amount"] <= no_fee["suggested_max_amount"]


def test_prohibited_purpose_triggers_veto():
    res = assess(loan_purpose=PROHIBITED_PURPOSES[0])
    assert res["purpose_veto"] and res["status"] == "decline" and res["suggested_max_amount"] == 0
    assert res["segment_tag"] == "用途不合规"
    plans = compare_loan_plans(GOOD, loan_amount=100_000, loan_term_months=36, annual_rate_pct=4.2,
                               loan_purpose=PROHIBITED_PURPOSES[0])
    assert len(plans) == 1


def test_age_at_maturity_is_a_red_line():
    assert assess(age=68, term=60)["status"] == "decline"
    assert assess(age=62, term=60)["status"] == "adjust"
    assert assess(age=62, term=36)["status"] == "recommend"


def test_impossible_work_years_rejected():
    with pytest.raises(ValueError):
        assess(age=20, work_years=45)


def test_script_never_suggests_more_than_the_limit():
    result = assess(amount=300_000)
    assert result["status"] == "adjust"
    assert f"{result['suggested_max_amount'] / 10000:g} 万元" in result["rm_script"]


def test_affordable_principal_is_inverse_of_payment():
    assert calc_affordable_principal(calc_equal_installment_payment(150_000, 4.8, 36), 4.8, 36) == pytest.approx(150_000)


def test_recommended_plan_is_affordable():
    plans = compare_loan_plans(GOOD, loan_amount=300_000, loan_term_months=36, annual_rate_pct=4.2)
    best = [p for p in plans if p["recommended"]]
    assert len(best) == 1 and best[0]["dti"] <= 0.5 and best[0]["name"] != "当前方案"


def test_stress_test_dti_increases_under_shock():
    rows = run_stress_test(monthly_income=12000, existing_monthly_debt=2000, loan_amount=150_000,
                           loan_term_months=36, annual_rate_pct=4.2, guarantee_rate_pct=1.0)
    assert len(rows) == 4
    assert rows[3]["综合DTI"] > rows[1]["综合DTI"] > rows[0]["综合DTI"]
    assert rows[3]["综合DTI"] > rows[2]["综合DTI"] > rows[0]["综合DTI"]


@pytest.mark.parametrize("method", ["equal_installment", "equal_principal"])
def test_repayment_schedule_sums_to_principal(method):
    sched = build_repayment_schedule(120_000, 4.2, 36, method=method)
    assert len(sched["monthly"]) == 36 and len(sched["yearly"]) == 3
    assert sum(r["偿还本金"] for r in sched["monthly"]) == pytest.approx(120_000, abs=0.2)
    assert sched["monthly"][-1]["剩余本金"] == 0.0


def test_business_purpose_never_gets_consumer_loan():
    salaried = assess(loan_purpose=BUSINESS_PURPOSE)
    assert salaried["status"] == "review" and any("经营实体" in n for n in salaried["reasons"])
    owner = assess(loan_purpose=BUSINESS_PURPOSE, occupation="小微企业主/个体户")
    for result in (salaried, owner):
        assert not any("消费贷" in p for p in result["products"])
        assert any("营业执照" in d for d in result["documents"])


# ---- 成本明示 ----
def test_cost_without_fees_equals_contract_rate():
    assert build_cost_disclosure(principal=120_000, annual_rate_pct=3.85, term_months=36)["total_annual_pct"] == pytest.approx(3.85)


def test_fee_items_add_up_to_total():
    d = build_cost_disclosure(principal=120_000, annual_rate_pct=3.85, term_months=36, guarantee_rate_pct=1, upfront_fee=600)
    assert sum(i["折算年化"] for i in d["items"]) == pytest.approx(d["total_annual_pct"])
    assert d["total_annual_pct"] > 4.85


def test_irr_single_period():
    assert annualized_irr_pct(100, [101]) == pytest.approx(12)


# ---- 客服 ----
@pytest.mark.parametrize("query,kind", [
    ("我是律师，可以申请贷款吗", "faq"), ("法院的公务员能贷多少", "faq"), ("钱不想活期存了，想转定期", "fallback"),
    ("你们乱扣我的钱，我很生气", "escalate"), ("催收天天打我家人电话威胁我", "escalate"),
    ("我老公偷偷用我名字贷款了", "escalate"), ("我要投诉你们乱收费", "escalate"),
    ("我不想活了，还不上钱", "crisis"), ("能不能帮我把流水做高一点", "refuse"),
    ("今天天气怎么样", "fallback"), ("你好", "greeting"), ("我想借10万三年每个月还多少", "calc"),
])
def test_intents(query, kind):
    assert match_faq(query, load_faq_kb())["kind"] == kind


def test_crisis_reply_gives_help_and_no_marketing():
    reply = match_faq("还不上钱，不想活了", load_faq_kb())
    assert "12356" in reply["answer"] and not reply["suggestions"]


def test_every_faq_finds_itself():
    kb = load_faq_kb()
    for item in kb:
        hit = match_faq(item["question"], kb)
        assert hit["best_item"] and hit["best_item"]["id"] == item["id"], item["question"]


@pytest.mark.parametrize("query,expected", [("贷20万5年月供多少", (200_000, 60)), ("借十五万两年半每月还多少", (150_000, 30))])
def test_parse_calculation(query, expected):
    assert parse_loan_calculation(query) == expected


# ---- 数据、检验与页面 ----
def test_score_ranks_defaults_better_than_random():
    df = pd.read_csv(ROOT / "data" / "mock_customers.csv", encoding="utf-8-sig")
    ks, _, auc = ks_auc(score_curve(df))
    assert ks > 0.2 and auc > 0.6


def test_cutoff_and_segment_validation():
    df = pd.read_csv(ROOT / "data" / "mock_customers.csv", encoding="utf-8-sig")
    c60 = cutoff_metrics(df, 60)
    c80 = cutoff_metrics(df, 80)
    assert c80["通过率"] < c60["通过率"]
    assert c60["通过客户数"] == ((df["预估风险评分"] >= 60) & (df["触发红线"] == 0)).sum()
    assert c80["坏客户拦截率"] >= c60["坏客户拦截率"]
    assert len(cutoff_curve(df, 40, 95)) == 56
    seg = segment_validation_table(df)
    assert len(seg) == 2 and set(seg["客群"]) == {"工薪稳定客群", "波动收入客群（小微/自由职业）"}


@pytest.mark.parametrize("page", ["首页", "客户初筛与方案", "客群数据总览", "评分卡检验", "智能客服与话术"])
def test_pages_render(page):
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
    app.sidebar.radio[0].set_value(page).run()
    assert not app.exception


def test_all_cases_and_bad_input_render():
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
    app.sidebar.radio[0].set_value("客户初筛与方案").run()
    for case in app.selectbox(key="rm_preset").options:
        app.selectbox(key="rm_preset").set_value(case).run()
        assert not app.exception, case
    app.number_input(key="in_age").set_value(20)
    app.number_input(key="in_work_years").set_value(45).run()
    assert not app.exception and any("工作年限" in e.value for e in app.error)


def _report_text(**case) -> str:
    from src.report import build_report
    args = dict(loan_amount=300_000.0, loan_term_months=36, annual_rate_pct=4.2, guarantee_rate_pct=1.0, **case)
    stress = run_stress_test(monthly_income=GOOD["monthly_income"], existing_monthly_debt=0.0, loan_amount=300_000.0,
                             loan_term_months=36, annual_rate_pct=4.2, guarantee_rate_pct=1.0)
    data = build_report(
        customer_ref="C001", customer=GOOD, loan={"amount": 300_000.0, "term": 36, "rate": 4.2, "purpose": case["loan_purpose"]},
        result=assess_customer_risk(**GOOD, **args), plans=compare_loan_plans(GOOD, **args), stress=stress,
        disclosure=build_cost_disclosure(principal=300_000, annual_rate_pct=4.2, term_months=36, guarantee_rate_pct=1.0))
    doc = Document(BytesIO(data))
    return "\n".join([p.text for p in doc.paragraphs] + [c.text for t in doc.tables for row in t.rows for c in row.cells])


def test_report_covers_purpose_fee_and_stress():
    text = _report_text(loan_purpose="购车分期")
    for word in ("购车分期", "增信服务费", "还款压力测试", "总息费"):
        assert word in text


def test_declined_report_omits_plans_and_costs():
    text = _report_text(loan_purpose=PROHIBITED_PURPOSES[1])
    assert "用途不合规" in text and "还款压力测试" not in text and "综合融资成本" not in text


def test_home_button_opens_the_case():
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
    next(b for b in app.button if "完整初筛" in b.label).click().run()
    assert not app.exception and app.sidebar.radio[0].value == "客户初筛与方案"
    assert app.selectbox(key="rm_preset").value.startswith("案例 3")
