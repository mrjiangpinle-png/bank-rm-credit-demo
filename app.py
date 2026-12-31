"""银行客户经理信贷初筛工作台（Streamlit 主程序）。

启动：streamlit run app.py
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.disclosure import build_cost_disclosure
from src.faq_assistant import load_faq_kb, match_faq
from src.report import build_report
from src.risk_engine import (
    LOAN_PURPOSES,
    OCCUPATIONS,
    POLICY,
    TERM_OPTIONS,
    assess_customer_risk,
    build_repayment_schedule,
    compare_loan_plans,
    compare_repayment_methods,
    run_stress_test,
    validate_inputs,
)
from src.validation import (
    cutoff_curve,
    cutoff_metrics,
    ks_auc,
    score_band_table,
    score_curve,
    segment_validation_table,
)

APP_DIR = Path(__file__).resolve().parent
DATA_PATH = APP_DIR / "data" / "mock_customers.csv"
FAQ_PATH = APP_DIR / "faq_kb.json"

RISK_ORDER = ["低风险", "中风险", "高风险"]
RISK_COLORS = {"低风险": "#1F8A5B", "中风险": "#B86E00", "高风险": "#C93B3B"}
NAVY, INK, MUTED, GRID, TRACK = "#24528A", "#1F2A37", "#6B7280", "#E5E9EF", "#EDF1F7"

CUSTOM = "自定义填写"
PRESET_CASES = {
    "案例 1：资质较好的工薪客户": {
        "age": 29, "occupation": "国企/机关/事业单位", "work_years": 5, "monthly_income": 16000,
        "existing_monthly_debt": 2200, "credit_score": 745, "overdue_12m": 0, "bank_aum_wan": 18.0,
        "loan_amount_wan": 12.0, "loan_term_months": 36, "annual_rate_pct": 3.85,
        "loan_purpose": "个人消费装修",
    },
    "案例 2：有一次逾期的小微业主": {
        "age": 36, "occupation": "小微企业主/个体户", "work_years": 4, "monthly_income": 20000,
        "existing_monthly_debt": 4200, "credit_score": 680, "overdue_12m": 1, "bank_aum_wan": 6.5,
        "loan_amount_wan": 15.0, "loan_term_months": 36, "annual_rate_pct": 4.80,
        "loan_purpose": "经营资金周转",
    },
    "案例 3：资质好但借得太多": {
        "age": 35, "occupation": "国企/机关/事业单位", "work_years": 10, "monthly_income": 12000,
        "existing_monthly_debt": 1500, "credit_score": 765, "overdue_12m": 0, "bank_aum_wan": 25.0,
        "loan_amount_wan": 30.0, "loan_term_months": 36, "annual_rate_pct": 4.20,
        "loan_purpose": "购车分期",
    },
    "案例 4：高负债且多次逾期": {
        "age": 26, "occupation": "普通民企职员", "work_years": 1, "monthly_income": 7500,
        "existing_monthly_debt": 4600, "credit_score": 575, "overdue_12m": 3, "bank_aum_wan": 0.2,
        "loan_amount_wan": 10.0, "loan_term_months": 12, "annual_rate_pct": 5.90,
        "loan_purpose": "日常周转消费",
    },
    "案例 5：申报用途违规（禁入红线）": {
        "age": 31, "occupation": "上市/大型民企职员", "work_years": 6, "monthly_income": 18000,
        "existing_monthly_debt": 2000, "credit_score": 740, "overdue_12m": 0, "bank_aum_wan": 15.0,
        "loan_amount_wan": 10.0, "loan_term_months": 36, "annual_rate_pct": 3.90,
        "loan_purpose": "股票/基金/理财投资（禁入）",
    },
}
FIRST_CASE = next(iter(PRESET_CASES))


@st.cache_data
def get_customer_data() -> pd.DataFrame:
    return pd.read_csv(DATA_PATH, encoding="utf-8-sig")


@st.cache_data
def get_faq_data() -> list[dict]:
    return load_faq_kb(FAQ_PATH)


def inject_custom_style() -> None:
    st.markdown(
        """
        <style>
        .block-container {padding-top: 3.2rem; max-width: 1240px;}
        h1 {font-size: 1.75rem !important;} h2 {font-size: 1.3rem !important;} h3 {font-size: 1.08rem !important;}
        [data-testid="stMetricValue"] {font-size: 1.45rem;}
        [data-testid="stMetricValue"] > div {white-space: normal; overflow: visible;}
        .banner {background: #16325C; padding: 1.3rem 1.6rem; border-radius: 10px; margin-bottom: 1rem;}
        .banner .t {color: #fff; font-size: 1.45rem; font-weight: 700;}
        .banner .s {color: #D6E2F2; margin-top: .3rem;}
        .note {background: #FFF7E8; border: 1px solid #F0D9AE; padding: .65rem 1rem; border-radius: 8px;
               font-size: .9rem; margin-bottom: 1rem; color: #4A3A17;}
        .script {background: #EEF3FA; padding: .8rem 1rem; border-radius: 8px; line-height: 1.7; color: #1F2A37; margin-top: .4rem;}
        .badge {display: inline-block; padding: .2rem .75rem; border-radius: 999px; color: #fff; font-weight: 600;}
        </style>
        """,
        unsafe_allow_html=True,
    )


def show_table(rows: list[dict]) -> None:
    """静态表格：窄屏时自动换行，不会截断文字。"""
    frame = pd.DataFrame(rows)
    st.table(frame.set_index(frame.columns[0]))


def script_box(text: str, title: str = "") -> None:
    head = f"<strong>{title}</strong><br>" if title else ""
    st.markdown(f'<div class="script">{head}{text}</div>', unsafe_allow_html=True)


def style_figure(fig: go.Figure, title: str, height: int = 300) -> go.Figure:
    fig.update_layout(
        title=dict(text=title, font=dict(size=15, color=INK), x=0, xanchor="left"), height=height,
        margin=dict(t=48, b=10, l=10, r=24), plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
        font=dict(color=INK), bargap=0.45,
    )
    fig.update_xaxes(gridcolor=GRID, zeroline=False)
    fig.update_yaxes(gridcolor=GRID, zeroline=False)
    return fig


def bar_figure(
    labels: list, values: list, texts: list, title: str,
    colors: str | list = NAVY, track_max: float | None = None,
) -> go.Figure:
    """单系列横向条形图：支持浅灰满分底槽，零分项也不会显得空白。"""
    fig = go.Figure()
    if track_max is not None:
        fig.add_trace(go.Bar(
            x=[track_max] * len(labels), y=labels, orientation="h",
            marker=dict(color=TRACK, cornerradius=4), hoverinfo="skip", showlegend=False,
        ))
    fig.add_trace(go.Bar(
        x=values, y=labels, orientation="h", text=texts, textposition="outside", cliponaxis=False,
        marker=dict(color=colors, cornerradius=4), textfont=dict(color=INK),
        hovertemplate="%{y}：%{text}<extra></extra>", showlegend=False,
    ))
    style_figure(fig, title, height=max(200, 90 + 42 * len(labels)))
    x_upper = max(max(values) if values else 1, track_max or 0) * (1.28 if track_max else 1.35)
    fig.update_layout(barmode="overlay")
    fig.update_xaxes(visible=False, range=[0, x_upper or 1])
    fig.update_yaxes(autorange="reversed", showgrid=False)
    return fig


# --------------------------------------------------------------------------- #
# 首页
# --------------------------------------------------------------------------- #
def render_home_page(df: pd.DataFrame, faq_kb: list[dict]) -> None:
    st.markdown(
        '<div class="banner"><div class="t">银行客户经理 · 信贷初筛工作台</div>'
        '<div class="s">从客户信息、用途合规、压力测试到备选方案、成本明示和书面报告，一次走完。</div></div>'
        '<div class="note"><strong>数据声明：</strong>全部客户均为程序生成的模拟数据，评分规则和阈值为演示参数，'
        "不代表任何真实银行的审批标准，也不构成金融建议。</div>",
        unsafe_allow_html=True,
    )
    _, _, auc = ks_auc(score_curve(df))
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("模拟客户", f"{len(df):,} 户")
    c2.metric("可优先跟进", f"{(df['初筛结论'] == '优先跟进').mean() * 100:.0f}%")
    c3.metric("评分卡 AUC（模拟）", f"{auc:.2f}")
    c4.metric("客服知识库", f"{len(faq_kb)} 条")

    modules = [
        ("客户初筛与方案", "用途合规 + 准入红线 + 五维评分卡；联动增信费测算月供与 DTI；提供压力测试、方案对比、还款计划与 Word 报告。"),
        ("客群数据总览", "按职业、风险等级和贷款用途筛选，查看客户构成和违约率差异。"),
        ("评分卡检验", "KS、AUC、分数段违约率，新增准入分数线（Cut-off）模拟与分客群区分度对比。"),
        ("智能客服与话术", "回答常见问题与月供试算；遇到生命安全、诈骗、催收争议和投诉时停止自动答复，转人工。"),
    ]
    st.header("功能模块")
    for row in (modules[:2], modules[2:]):
        for col, (title, text) in zip(st.columns(2), row):
            with col, st.container(border=True):
                st.markdown(f"**{title}**")
                st.write(text)

    st.header("建议体验路径")
    st.markdown(
        "1. 打开「客户初筛与方案」，先看**案例 3**（评分 75 分但月供超红线）与**案例 5**（用途禁入拦截），再切到「压力测试」查看收入/利率冲击；\n"
        "2. 在「成本明示」中添加增信服务费，观察顶部综合月供与负债收入比如何联动更新，并展开查看还款计划表；\n"
        "3. 在「评分卡检验」中拖动准入分数线滑块，观察业务通过率与违约率的权衡，并查看工薪 vs 波动收入客群差异；\n"
        "4. 在「智能客服与话术」中分别输入“我是律师，可以申请贷款吗”和“你们乱扣我的钱”，比较两种处理方式。"
    )


# --------------------------------------------------------------------------- #
# 客群数据
# --------------------------------------------------------------------------- #
def render_dashboard_page(df: pd.DataFrame) -> None:
    st.title("客群数据总览")
    st.caption("模拟数据。不选即为全部。")

    f1, f2, f3 = st.columns(3)
    occ = f1.multiselect("职业类型", OCCUPATIONS, placeholder="全部职业")
    risk = f2.multiselect("风险等级", RISK_ORDER, placeholder="全部等级")
    purpose = f3.multiselect("贷款用途", sorted(df["贷款用途"].unique()), placeholder="全部用途")
    data = df
    for col, chosen in (("职业类型", occ), ("风险等级", risk), ("贷款用途", purpose)):
        if chosen:
            data = data[data[col].isin(chosen)]
    if data.empty:
        st.warning("当前条件下没有客户，请放宽筛选。")
        return

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("客户数", f"{len(data):,} 户")
    k2.metric("模拟违约率", f"{data['是否违约'].mean() * 100:.1f}%")
    k3.metric("平均申请金额", f"{data['申请金额_元'].mean() / 10000:.1f} 万")
    k4.metric("平均负债收入比", f"{data['综合负债收入比_%'].mean():.0f}%")
    if len(data) < 200:
        st.info(f"当前只有 {len(data)} 户，违约率受个别客户影响较大，请谨慎比较。")

    def rate_bar(key: pd.Series, title: str, colors: str | list = NAVY) -> go.Figure:
        table = data.groupby(key, observed=True)["是否违约"].agg(["mean", "count"])
        palette = [RISK_COLORS[i] for i in table.index] if colors == "risk" else colors
        return bar_figure(
            list(table.index.astype(str)), list(table["mean"] * 100),
            [f"{m * 100:.1f}%（{c} 户）" for m, c in table.itertuples(index=False)], title, palette,
        )

    grade = pd.Series(pd.Categorical(data["风险等级"], RISK_ORDER, ordered=True), index=data.index)
    counts = grade.value_counts().reindex(RISK_ORDER, fill_value=0)
    left, right = st.columns(2)
    left.plotly_chart(bar_figure(
        RISK_ORDER, list(counts), [f"{c} 户（{c / len(data) * 100:.0f}%）" for c in counts],
        "各风险等级客户数", [RISK_COLORS[r] for r in RISK_ORDER],
    ), width="stretch")
    right.plotly_chart(rate_bar(grade, "各风险等级违约率", "risk"), width="stretch")

    left, right = st.columns(2)
    dti = pd.cut(data["综合负债收入比_%"], [0, 35, 50, 65, 1000], labels=["35% 及以下", "35%–50%", "50%–65%", "65% 以上"])
    left.plotly_chart(rate_bar(dti, "不同负债收入比的违约率"), width="stretch")
    right.plotly_chart(rate_bar(data["职业类型"], "不同职业的违约率"), width="stretch")

    with st.expander("查看和下载客户明细"):
        st.dataframe(data.head(100), width="stretch", hide_index=True)
        st.caption("页面显示前 100 条，下载包含当前筛选的全部客户。")
        st.download_button("下载筛选结果（CSV）", data.to_csv(index=False).encode("utf-8-sig"), "模拟客户筛选结果.csv", "text/csv")


# --------------------------------------------------------------------------- #
# 客户初筛
# --------------------------------------------------------------------------- #
def _reset_aux_inputs() -> None:
    """切换典型案例时清空共同借款人与费用参数，防止跨案例串数据。"""
    st.session_state["in_co_income"] = 0
    st.session_state["in_co_debt"] = 0
    st.session_state["in_guarantee"] = 0.0
    st.session_state["in_upfront"] = 0


def _apply_preset() -> None:
    preset = PRESET_CASES.get(st.session_state["rm_preset"])
    if preset:
        for key, value in preset.items():
            st.session_state[f"in_{key}"] = value
        _reset_aux_inputs()


def _mark_custom() -> None:
    st.session_state["rm_preset"] = CUSTOM


def _keep_inputs() -> None:
    """Streamlit 会清理未显示控件的状态；重新赋值可避免切换页面后丢失已填信息。"""
    st.session_state.setdefault("rm_preset", FIRST_CASE)
    for key, value in PRESET_CASES[FIRST_CASE].items():
        st.session_state.setdefault(f"in_{key}", value)
    st.session_state.setdefault("in_ref", "")
    for key, value in (("in_co_income", 0), ("in_co_debt", 0), ("in_guarantee", 0.0), ("in_upfront", 0)):
        st.session_state.setdefault(key, value)
    for key in list(st.session_state):
        if str(key).startswith("in_") or key == "rm_preset":
            st.session_state[key] = st.session_state[key]


def _customer_form() -> tuple[dict, dict, str]:
    with st.container(border=True):
        st.subheader("客户信息")
        st.selectbox("典型案例", [*PRESET_CASES, CUSTOM], key="rm_preset", on_change=_apply_preset)
        ref = st.text_input("客户编号（可选，请勿填写真实姓名或证件号）", key="in_ref", max_chars=20)
        a, b = st.columns(2)
        age = a.number_input("年龄", 18, 70, step=1, key="in_age", on_change=_mark_custom)
        years = b.number_input("工作/经营年限", 0, 50, step=1, key="in_work_years", on_change=_mark_custom)
        occupation = st.selectbox("职业类型", OCCUPATIONS, key="in_occupation", on_change=_mark_custom)
        a, b = st.columns(2)
        income = a.number_input("税后月收入（元）", 1000, 200000, step=500, key="in_monthly_income", on_change=_mark_custom)
        debt = b.number_input("现有月负债（元）", 0, 150000, step=100, key="in_existing_monthly_debt", on_change=_mark_custom)
        a, b = st.columns(2)
        score = a.number_input("模拟信用分", 400, 850, step=5, key="in_credit_score", on_change=_mark_custom)
        overdue = b.number_input("近 12 个月逾期次数", 0, 12, step=1, key="in_overdue_12m", on_change=_mark_custom)
        aum = st.number_input("本行存款/理财（万元）", 0.0, 500.0, step=0.5, key="in_bank_aum_wan", on_change=_mark_custom)

        st.subheader("申请方案")
        purpose = st.selectbox("贷款用途（合规前置校验）", LOAN_PURPOSES, key="in_loan_purpose", on_change=_mark_custom)
        a, b = st.columns(2)
        amount_wan = a.number_input("申请金额（万元）", 1.0, 200.0, step=1.0, key="in_loan_amount_wan", on_change=_mark_custom)
        term = b.selectbox("期限（月）", TERM_OPTIONS, key="in_loan_term_months", on_change=_mark_custom)
        rate = st.slider("参考年化利率（%）", 2.8, 12.0, step=0.05, key="in_annual_rate_pct", on_change=_mark_custom)

    customer = {
        "age": int(age), "occupation": occupation, "work_years": int(years), "monthly_income": float(income),
        "existing_monthly_debt": float(debt), "credit_score": int(score), "overdue_12m": int(overdue), "bank_aum_wan": float(aum),
    }
    return customer, {"amount": float(amount_wan) * 10000, "term": int(term), "rate": float(rate), "purpose": purpose}, ref


def _result_card(result: dict) -> None:
    with st.container(border=True):
        st.subheader("初筛结论")
        st.markdown(
            f'<span class="badge" style="background:{RISK_COLORS[result["risk_level"]]}">'
            f'{result["risk_level"]} · {result["segment_tag"]}</span>', unsafe_allow_html=True,
        )
        st.write(result["decision"])
        for veto in result["vetoes"]:
            st.error(f"准入红线：{veto}")

        a, b = st.columns(2)
        a.metric("综合评分", f"{result['total_score']} / 100")
        b.metric("负债收入比", f"{result['combined_dti'] * 100:.1f}%",
                 help="（现有月负债 + 本次综合月供）÷ 税后月收入")
        a, b = st.columns(2)
        pay_help = "按等额本息计算" + (
            f"（已含增信服务费 ¥{result['monthly_guarantee_fee']:,.0f}/月）"
            if result["monthly_guarantee_fee"] > 0 else "。"
        )
        a.metric("预计月供", f"¥{result['new_monthly_payment']:,.0f}", help=pay_help)
        suggested = result["suggested_max_amount"]
        b.metric("参考额度", f"{suggested / 10000:g} 万" if suggested else "暂无",
                 help=f"按负债收入比不超过 {POLICY['comfort_dti'] * 100:.0f}% 反推（含增信费率），再乘资质系数；与申请金额无关。")
        if result["monthly_guarantee_fee"] > 0:
            st.caption(f"已联动计入增信服务费约 ¥{result['monthly_guarantee_fee']:,.0f}/月（本息月供 ¥{result['base_monthly_payment']:,.0f}）。")
        if result["vetoes"] and result["total_score"] >= 60:
            st.caption("评分不低，但红线优先于评分：其他维度的高分不能抵消红线。")

        parts = result["score_breakdown"]
        st.plotly_chart(bar_figure(
            [p["维度"] for p in parts],
            [p["得分"] / p["满分"] * 100 for p in parts],
            [f"{p['得分']} / {p['满分']}" for p in parts],
            "评分明细（条形长度为得分率，灰底为满分参考）",
            track_max=100.0,
        ), width="stretch")
        if result["reasons"]:
            st.markdown("**需要关注（内部提示，不直接发给客户）**")
            st.markdown("\n".join(f"- {r}" for r in result["reasons"]))


def _plans_tab(customer: dict, loan: dict, result: dict, guarantee_rate_pct: float) -> list[dict]:
    if result["customer_vetoes"]:
        reason_tip = "申报用途违规" if result["purpose_veto"] else "客户本身触发准入红线"
        st.info(f"{reason_tip}，调整金额或期限不能解决，因此不提供备选方案。")
        return compare_loan_plans(
            customer, loan_amount=loan["amount"], loan_term_months=loan["term"],
            annual_rate_pct=loan["rate"], guarantee_rate_pct=guarantee_rate_pct, loan_purpose=loan["purpose"],
        )
    a, b = st.columns(2)
    co_income = a.number_input("共同借款人月收入（元，没有填 0）", 0, 200000, step=500, key="in_co_income")
    co_debt = b.number_input("共同借款人月负债（元）", 0, 150000, step=100, key="in_co_debt")
    plans = compare_loan_plans(
        customer, loan_amount=loan["amount"], loan_term_months=loan["term"],
        annual_rate_pct=loan["rate"], co_income=float(co_income), co_debt=float(co_debt),
        guarantee_rate_pct=guarantee_rate_pct, loan_purpose=loan["purpose"],
    )
    show_table([{
        "方案": ("★ " if p["recommended"] else "") + p["name"], "金额": f"{p['amount'] / 10000:g} 万", "期限": f"{p['term']} 个月",
        "综合月供": f"{p['payment']:,.0f}", "总息费": f"{p['interest']:,.0f}", "负债收入比": f"{p['dti'] * 100:.0f}%",
        "结论": p["segment_tag"], "说明": p["note"],
    } for p in plans])
    if any(p["recommended"] for p in plans):
        st.caption("★ 为规则推荐：先看结论等级，再看能否满足原金额，最后比总息费。")
    else:
        st.caption("以上方案的负债收入比都偏高，建议先降低现有负债，或增加共同借款人。")
    st.caption("抵押物能降低银行的损失，但不能代替还款能力，所以没有把“加抵押”算作降低负债收入比的办法。")
    return plans


def _stress_tab(customer: dict, loan: dict, guarantee_rate_pct: float) -> None:
    rows = run_stress_test(
        monthly_income=customer["monthly_income"],
        existing_monthly_debt=customer["existing_monthly_debt"],
        loan_amount=loan["amount"],
        loan_term_months=loan["term"],
        annual_rate_pct=loan["rate"],
        guarantee_rate_pct=guarantee_rate_pct,
    )
    show_table([{
        "情形": r["情形"],
        "压力月收入": f"¥{r['压力月收入']:,.0f}",
        "年化利率": f"{r['执行年化利率']:.2f}%",
        "预计月供": f"¥{r['预计月供']:,.0f}",
        "综合 DTI": f"{r['综合DTI'] * 100:.1f}%",
        "较基准": "—" if abs(r["DTI变化"]) < 1e-6 else f"+{r['DTI变化'] * 100:.1f}%",
        "状态": r["风险状态"],
    } for r in rows])

    status_colors = {"舒适": RISK_COLORS["低风险"], "关注": RISK_COLORS["中风险"], "超红线": RISK_COLORS["高风险"]}
    fig = go.Figure(go.Bar(
        x=[r["综合DTI"] * 100 for r in rows],
        y=[r["情形"] for r in rows],
        orientation="h",
        marker=dict(color=[status_colors[r["风险状态"]] for r in rows], cornerradius=4),
        text=[f"{r['综合DTI'] * 100:.1f}%（{r['风险状态']}）" for r in rows],
        textposition="outside",
        cliponaxis=False,
    ))
    style_figure(fig, "不同冲击情形下的综合负债收入比（DTI）", height=260)
    max_x = max(80.0, max(r["综合DTI"] * 100 for r in rows) * 1.25)
    fig.add_vline(x=50, line_dash="dash", line_color=RISK_COLORS["中风险"], annotation_text="50% 舒适线", annotation_position="top")
    fig.add_vline(x=65, line_dash="dash", line_color=RISK_COLORS["高风险"], annotation_text="65% 红线", annotation_position="top")
    fig.update_xaxes(range=[0, max_x], ticksuffix="%")
    fig.update_yaxes(autorange="reversed", showgrid=False)
    st.plotly_chart(fig, width="stretch")
    st.caption("用于评估客户在收入波动（如降薪、淡季）或续贷利率上行时的抗风险缓冲；小微/自由职业客群建议重点关注“叠加冲击”情形。")


def _cost_tab(loan: dict) -> dict:
    a, b = st.columns(2)
    guarantee = a.number_input("增信服务费（年费率 %，按初始本金；同步计入月供与 DTI）", 0.0, 10.0, step=0.1, key="in_guarantee")
    upfront = b.number_input("放款时一次性费用（元）", 0, 5000, step=100, key="in_upfront")
    d = build_cost_disclosure(
        principal=loan["amount"], annual_rate_pct=loan["rate"], term_months=loan["term"],
        guarantee_rate_pct=float(guarantee), upfront_fee=float(upfront),
    )
    a, b = st.columns(2)
    a.metric("年化综合融资成本（单利）", f"{d['total_annual_pct']:.2f}%")
    b.metric("息费合计", f"¥{d['total_cost']:,.0f}")
    show_table([{**i, "折算年化": f"{i['折算年化']:.2f}%", "累计金额": f"¥{i['累计金额']:,.0f}"} for i in d["items"]])
    st.markdown("**违约情形的或有成本**")
    show_table(d["contingent"])
    st.caption(d["statement"])
    st.caption("要素参照《个人贷款业务明示综合融资成本规定》（2026 年 8 月 1 日起施行），年化按内部收益率法折算。"
               "罚息上浮比例为演示值，格式不等同于监管样表。")

    with st.expander("比较等额本息 / 等额本金与还款计划表"):
        r = compare_repayment_methods(loan["amount"], loan["rate"], loan["term"])
        emi, ep = r["equal_installment"], r["equal_principal"]
        show_table([
            {"还款方式": emi["name"], "首月": f"{emi['monthly_payment']:,.0f}", "末月": f"{emi['monthly_payment']:,.0f}", "总利息": f"{emi['total_interest']:,.0f}", "适合": emi["feature"]},
            {"还款方式": ep["name"], "首月": f"{ep['first_month_payment']:,.0f}", "末月": f"{ep['last_month_payment']:,.0f}", "总利息": f"{ep['total_interest']:,.0f}", "适合": ep["feature"]},
        ])
        st.caption(f"等额本金可少付利息约 {r['interest_saved_by_ep']:,.0f} 元，但首月多还 {ep['first_month_payment'] - emi['monthly_payment']:,.0f} 元。")

        st.divider()
        method_label = st.radio("查看还款计划（不含增信服务费）", ["等额本息", "等额本金"], horizontal=True, key="schedule_method")
        method_key = "equal_installment" if method_label == "等额本息" else "equal_principal"
        schedule = build_repayment_schedule(loan["amount"], loan["rate"], loan["term"], method=method_key)
        st.markdown("**按年汇总**")
        show_table([{
            "年份": y["年份"], "覆盖期数": y["覆盖期数"],
            "当年还本": f"¥{y['当年还本']:,.0f}", "当年付息": f"¥{y['当年付息']:,.0f}",
            "当年合计": f"¥{y['当年合计']:,.0f}", "期末剩余本金": f"¥{y['期末剩余本金']:,.0f}",
        } for y in schedule["yearly"]])
        st.markdown("**前 12 期明细**")
        st.dataframe(pd.DataFrame(schedule["monthly"][:12]), width="stretch", hide_index=True)
        sched_csv = pd.DataFrame(schedule["monthly"]).to_csv(index=False).encode("utf-8-sig")
        st.download_button(f"下载完整还款计划（{method_label} CSV）", data=sched_csv, file_name=f"还款计划_{method_label}.csv", mime="text/csv")
    return d


def render_risk_page() -> None:
    st.title("客户初筛与方案")
    st.caption("先查用途合规与准入红线，再打分，最后比较方案与压力测试。")
    guarantee_rate_pct = float(st.session_state.get("in_guarantee", 0.0))

    left, right = st.columns([1, 1.45], gap="medium")
    with left:
        customer, loan, ref = _customer_form()
    errors = validate_inputs(
        **{k: v for k, v in customer.items() if k != "occupation"},
        loan_amount=loan["amount"], loan_term_months=loan["term"], guarantee_rate_pct=guarantee_rate_pct,
    )
    with right:
        if errors:
            for message in errors:
                st.error(message)
            return
        result = assess_customer_risk(
            **customer, loan_amount=loan["amount"], loan_term_months=loan["term"],
            annual_rate_pct=loan["rate"], guarantee_rate_pct=guarantee_rate_pct, loan_purpose=loan["purpose"],
        )
        _result_card(result)

    tab_plan, tab_stress, tab_cost, tab_script, tab_docs = st.tabs(
        ["方案对比", "压力测试", "成本明示", "沟通话术", "产品与材料"]
    )
    with tab_plan:
        plans = _plans_tab(customer, loan, result, guarantee_rate_pct)
    with tab_stress:
        _stress_tab(customer, loan, guarantee_rate_pct)
    with tab_cost:
        disclosure = _cost_tab(loan)
    with tab_script:
        script_box(result["rm_script"])
        st.caption("不得承诺“包通过”。额度与利率以正式审批和借款合同为准。")
    with tab_docs:
        a, b = st.columns(2)
        a.markdown("**可考虑的产品**\n" + "\n".join(f"- {p}" for p in result["products"]))
        b.markdown("**材料清单**\n" + "\n".join(f"- {d}" for d in result["documents"]))

    st.download_button(
        "导出初筛报告（Word）",
        data=build_report(customer_ref=ref, customer=customer, loan=loan, result=result, plans=plans, disclosure=disclosure),
        file_name="个人信贷初筛报告.docx", type="primary",
        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


# --------------------------------------------------------------------------- #
# 评分卡检验
# --------------------------------------------------------------------------- #
def render_validation_page(df: pd.DataFrame) -> None:
    st.title("评分卡检验")
    st.caption("检查评分卡能否把会违约和不会违约的客户分开，并模拟不同准入分数线下的业务/风险平衡。")
    curve = score_curve(df)
    ks, ks_score, auc = ks_auc(curve)
    a, b, c, d = st.columns(4)
    a.metric("KS", f"{ks:.2f}", help="两条累计曲线的最大差距，越大区分越明显。")
    b.metric("AUC", f"{auc:.2f}", help="随机抽一位违约和一位正常客户，违约客户得分更低的概率。0.5 等于随机。")
    c.metric("样本", f"{len(df):,} 户")
    d.metric("违约客户", f"{int(df['是否违约'].sum())} 户")

    left, right = st.columns([1.3, 1], gap="medium")
    fig = go.Figure()
    for column, color, name in (("累计违约占比", RISK_COLORS["高风险"], "违约客户"), ("累计正常占比", NAVY, "正常客户")):
        fig.add_trace(go.Scatter(
            x=curve["评分"], y=curve[column], name=name, mode="lines", line=dict(color=color, width=2),
            hovertemplate="%{y:.0%}",
        ))
    point = curve[curve["评分"] == ks_score].iloc[0]
    fig.add_shape(type="line", x0=ks_score, x1=ks_score, y0=point["累计正常占比"], y1=point["累计违约占比"],
                  line=dict(color=MUTED, dash="dot", width=2))
    fig.add_annotation(x=ks_score, y=point["累计违约占比"], text=f"KS = {ks:.2f}",
                       showarrow=False, xanchor="right", xshift=-6, yshift=16, font=dict(color=INK))
    style_figure(fig, "得分不高于某分数的客户占比", 340)
    fig.update_layout(hovermode="x unified", legend=dict(orientation="h", y=-0.22, x=0), margin=dict(b=50))
    fig.update_yaxes(tickformat=".0%")
    fig.update_xaxes(title="评分")
    left.plotly_chart(fig, width="stretch")

    bands = score_band_table(df)
    right.plotly_chart(bar_figure(
        list(bands["分数段"].astype(str)), list(bands["违约率"] * 100),
        [f"{r:.1%}（{b}/{n}）" for r, b, n in zip(bands["违约率"], bands["违约数"], bands["客户数"])],
        "各分数段违约率（违约数/客户数）",
    ), width="stretch")

    # ---- B5: 准入分数线 Cut-off 模拟器 ----
    st.header("准入分数线（Cut-off）模拟器")
    st.caption("拖动最低准入分，直观对比“业务通过规模”与“风险拦截效果”的权衡。")
    threshold = st.slider("最低准入分数线（≥ 该分数视为通过）", min_value=40, max_value=95, value=65, step=1)
    cm = cutoff_metrics(df, threshold)
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("预估通过率", f"{cm['通过率'] * 100:.1f}%", help=f"通过 {cm['通过客户数']} 户 / 拒绝 {cm['拒绝客户数']} 户")
    m2.metric("通过客群违约率", f"{cm['通过客群违约率'] * 100:.2f}%", help=f"通过客群中含 {cm['通过客群违约数']} 户违约")
    m3.metric("坏客户拦截率", f"{cm['坏客户拦截率'] * 100:.1f}%", help=f"共拦截 {cm['拦截坏客户数']} 户违约客户")
    m4.metric("误伤好客户率", f"{cm['误伤好客户率'] * 100:.1f}%", help=f"拒绝了 {cm['误伤好客户数']} 户正常客户")

    cc_df = cutoff_curve(df, start=40, end=95)
    fig_cut = go.Figure()
    fig_cut.add_trace(go.Scatter(
        x=cc_df["准入分数线"], y=cc_df["通过率"] * 100, name="通过率 (%)",
        mode="lines", line=dict(color=NAVY, width=2.4), yaxis="y",
    ))
    fig_cut.add_trace(go.Scatter(
        x=cc_df["准入分数线"], y=cc_df["通过客群违约率"] * 100, name="通过客群违约率 (%)",
        mode="lines", line=dict(color=RISK_COLORS["高风险"], width=2.4), yaxis="y2",
    ))
    fig_cut.add_vline(x=threshold, line_dash="dash", line_color=MUTED, annotation_text=f"当前线 {threshold}", annotation_position="top")
    fig_cut.update_layout(
        title=dict(text="不同准入分数线下的通过率 vs 通过客群违约率", font=dict(size=15, color=INK), x=0),
        height=320, hovermode="x unified",
        plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)", font=dict(color=INK),
        margin=dict(t=48, b=50, l=20, r=20),
        legend=dict(orientation="h", y=-0.22, x=0),
        xaxis=dict(title="准入分数线", gridcolor=GRID),
        yaxis=dict(title="通过率 (%)", ticksuffix="%", gridcolor=GRID),
        yaxis2=dict(title="通过客群违约率 (%)", ticksuffix="%", overlaying="y", side="right", showgrid=False),
    )
    st.plotly_chart(fig_cut, width="stretch")

    # ---- B6.1: 分客群区分度对比 ----
    st.header("分客群评分效果对比")
    seg_df = segment_validation_table(df)
    show_table([{
        "客群": r["客群"], "客户数": f"{int(r['客户数']):,} 户", "违约数": f"{int(r['违约数'])} 户",
        "违约率": f"{r['违约率'] * 100:.2f}%", "平均评分": f"{r['平均评分']:.1f}",
        "KS": f"{r['KS']:.2f}", "AUC": f"{r['AUC']:.2f}",
    } for _, r in seg_df.iterrows()])
    st.caption("波动收入客群（小微/自由职业）现金流更不稳定，人工尽调时需重点核验近 6–12 个月经营与收款流水。")

    st.header("怎样理解这个结果")
    st.markdown(
        "- **数据怎么来的：** 违约由隐藏的还款意愿、收入冲击、未披露负债和实际偿债压力决定，生成时不读取评分或风险等级，避免用评分证明评分。\n"
        "- **能说明什么：** 在这份模拟数据上，低分客户违约更多，评分卡有一定排序能力。\n"
        "- **不能说明什么：** 数据是模拟的，KS 和 AUC 不代表真实业务表现；高分段违约客户很少，相邻分数段的小差异可能只是偶然。\n"
        "- **真实上线还需要：** 真实历史样本、跨时间验证、被拒客户的偏差处理、稳定性监控和公平性检查。"
    )


# --------------------------------------------------------------------------- #
# 智能客服
# --------------------------------------------------------------------------- #
def _ask(query: str, faq_kb: list[dict]) -> None:
    st.session_state["faq_messages"] += [
        {"role": "user", "content": query}, {"role": "assistant", "payload": match_faq(query, faq_kb)},
    ]


def _show_answer(payload: dict, show_script: bool) -> None:
    if payload["escalated"]:
        st.error(f"**{payload['label']} · 已转人工**\n\n{payload['answer']}")
    elif payload["kind"] == "refuse":
        st.warning(f"**合规提醒 · {payload['label']}**\n\n{payload['answer']}")
    else:
        if payload["kind"] == "faq":
            st.caption(f"{payload['label']} · 匹配问题：{payload['best_item']['question']}（{payload['confidence'] * 100:.0f}%）")
        st.write(payload["answer"])
    if show_script and payload["rm_script"]:
        script_box(payload["rm_script"], "客户经理处理要点" if payload["kind"] == "crisis" else "客户经理话术")


def render_faq_page(faq_kb: list[dict]) -> None:
    st.title("智能客服与话术")
    st.caption("先判断是否需要人工处理，再查知识库。全部在本地规则中完成，不调用外部 AI 接口。")
    st.session_state.setdefault("faq_messages", [])

    side, chat = st.columns([1, 2.1], gap="medium")
    with side, st.container(border=True):
        st.markdown("**常见问题**")
        for i, q in enumerate(["办理贷款一般需要准备哪些材料？", "借 10 万三年每个月还多少？", "征信逾期记录多久能消除？", "可以用消费贷还信用卡吗？"]):
            if st.button(q, key=f"quick_{i}", width="stretch"):
                _ask(q, faq_kb)
        st.markdown("**风险识别**")
        for i, q in enumerate(["我是律师，可以申请贷款吗？", "你们乱扣我的钱", "催收天天打我家人电话", "能不能帮我把流水做高一点"]):
            if st.button(q, key=f"risk_{i}", width="stretch"):
                _ask(q, faq_kb)
        show_script = st.toggle("显示客户经理话术", value=True)
        if st.button("清空对话", width="stretch"):
            st.session_state["faq_messages"] = []

    with chat:
        messages = st.session_state["faq_messages"]
        if not messages:
            st.info("从左侧选一个问题，或在下方输入框中输入客户原话。")
        for msg in messages:
            with st.chat_message(msg["role"]):
                if msg["role"] == "user":
                    st.write(msg["content"])
                else:
                    _show_answer(msg["payload"], show_script)
        if messages and messages[-1]["payload"]["suggestions"]:
            st.caption("相关问题")
            for i, q in enumerate(messages[-1]["payload"]["suggestions"][:3]):
                st.button(q, key=f"sugg_{len(messages)}_{i}", on_click=_ask, args=(q, faq_kb))

        user_input = st.chat_input("输入客户的问题，例如：贷款被拒了怎么办？")
        if user_input:
            _ask(user_input, faq_kb)
            st.rerun()


def main() -> None:
    st.set_page_config(page_title="银行客户经理 · 信贷初筛工作台", page_icon="🏦", layout="wide")
    inject_custom_style()
    _keep_inputs()
    df, faq_kb = get_customer_data(), get_faq_data()
    pages = {
        "首页": lambda: render_home_page(df, faq_kb),
        "客户初筛与方案": render_risk_page,
        "客群数据总览": lambda: render_dashboard_page(df),
        "评分卡检验": lambda: render_validation_page(df),
        "智能客服与话术": lambda: render_faq_page(faq_kb),
    }
    with st.sidebar:
        st.markdown("### 信贷初筛工作台")
        page = st.radio("功能", list(pages), label_visibility="collapsed")
        st.divider()
        st.caption("全部为模拟数据，请勿输入真实客户信息。")
    pages[page]()


if __name__ == "__main__":
    main()
