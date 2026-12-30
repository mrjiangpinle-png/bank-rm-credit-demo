"""银行客户经理智能客服与信贷初筛演示系统（Streamlit 主程序）。

启动命令：
    streamlit run app.py
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.faq_assistant import load_faq_kb, match_faq
from src.risk_engine import assess_customer_risk, compare_repayment_methods

APP_DIR = Path(__file__).resolve().parent
DATA_PATH = APP_DIR / "data" / "mock_customers.csv"
FAQ_PATH = APP_DIR / "faq_kb.json"

RISK_COLORS = {
    "低风险": "#1F8A5B",
    "中风险": "#D98A16",
    "高风险": "#C93B3B",
}

PRESET_CASES = {
    "自定义填写": None,
    "示例 1：优质白领（低风险）": {
        "age": 29,
        "occupation": "国企/机关/事业单位",
        "work_years": 5,
        "monthly_income": 16000,
        "existing_monthly_debt": 2200,
        "credit_score": 745,
        "overdue_12m": 0,
        "bank_aum_wan": 18.0,
        "loan_amount_wan": 12.0,
        "loan_term_months": 36,
        "annual_rate_pct": 3.85,
    },
    "示例 2：关注小微业主（中风险）": {
        "age": 36,
        "occupation": "小微企业主/个体户",
        "work_years": 4,
        "monthly_income": 20000,
        "existing_monthly_debt": 4200,
        "credit_score": 680,
        "overdue_12m": 1,
        "bank_aum_wan": 6.5,
        "loan_amount_wan": 15.0,
        "loan_term_months": 36,
        "annual_rate_pct": 4.80,
    },
    "示例 3：高负债逾期客户（高风险）": {
        "age": 26,
        "occupation": "普通民企职员",
        "work_years": 1,
        "monthly_income": 7500,
        "existing_monthly_debt": 4600,
        "credit_score": 575,
        "overdue_12m": 3,
        "bank_aum_wan": 0.2,
        "loan_amount_wan": 10.0,
        "loan_term_months": 12,
        "annual_rate_pct": 5.90,
    },
}


@st.cache_data
def get_customer_data() -> pd.DataFrame:
    """读取模拟脱敏客户数据。"""
    return pd.read_csv(DATA_PATH, encoding="utf-8-sig")


@st.cache_data
def get_faq_data() -> list[dict]:
    """读取银行 FAQ 知识库。"""
    return load_faq_kb(FAQ_PATH)


def inject_custom_style() -> None:
    st.markdown(
        """
        <style>
        .main-banner {
            background: linear-gradient(120deg, #16325C 0%, #24528A 100%);
            padding: 1.4rem 1.8rem;
            border-radius: 12px;
            color: #FFFFFF;
            margin-bottom: 1.2rem;
        }
        .main-banner h2 {
            margin: 0 0 0.35rem 0;
            color: #FFFFFF;
            font-size: 1.55rem;
        }
        .main-banner p {
            margin: 0;
            color: #E2ECF8;
            font-size: 0.95rem;
        }
        .disclaimer-box {
            background-color: rgba(217, 138, 22, 0.12);
            border-left: 4px solid #D98A16;
            padding: 0.7rem 1rem;
            border-radius: 6px;
            font-size: 0.88rem;
            margin-bottom: 1rem;
        }
        .script-box {
            background-color: rgba(36, 82, 138, 0.08);
            border-left: 4px solid #24528A;
            padding: 0.85rem 1rem;
            border-radius: 6px;
            font-size: 0.95rem;
            line-height: 1.6;
        }
        .risk-badge {
            display: inline-block;
            padding: 0.25rem 0.75rem;
            border-radius: 999px;
            color: #FFFFFF;
            font-weight: 600;
            font-size: 0.92rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_home_page(df: pd.DataFrame, faq_kb: list[dict]) -> None:
    st.markdown(
        """
        <div class="main-banner">
            <h2>🏦 银行客户经理 · 信贷初筛与智能客服工作台</h2>
            <p>面向个人信贷营销、尽调初筛与合规沟通场景的轻量级演示系统（Python + Streamlit）</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown(
        """
        <div class="disclaimer-box">
            ⚠️ <strong>合规与数据声明：</strong>本系统全部客户数据均为 Python 脚本生成的<strong>模拟脱敏数据</strong>，
            风险评分卡与客服问答仅用于教学、学习与简历演示，不代表任何真实银行的审批标准或金融建议。
        </div>
        """,
        unsafe_allow_html=True,
    )

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("模拟客群样本", f"{len(df)} 户")
    c2.metric("优质低风险占比", f"{(df['风险等级'] == '低风险').mean() * 100:.1f}%")
    c3.metric("知识库问答条数", f"{len(faq_kb)} 条")
    c4.metric("运行模式", "纯本地零成本")

    st.subheader("📌 三大核心业务模块")
    col1, col2, col3 = st.columns(3)
    with col1:
        with st.container(border=True):
            st.markdown("### 📊 客群数据总览")
            st.write(
                "从客户经理视角看存量模拟客群结构：支持按职业、风险等级、贷款用途筛选，"
                "直观查看违约率、收入负债特征与贷款需求分布。"
            )
    with col2:
        with st.container(border=True):
            st.markdown("### 🧾 客户初筛与风险评估")
            st.write(
                "输入客户基本信息，自动完成 **5 维透明评分卡打分**、计算综合负债收入比（DTI）、"
                "推荐适配产品与尽调材料，并一键生成**客户经理沟通话术**与还款对比。"
            )
    with col3:
        with st.container(border=True):
            st.markdown("### 💬 智能客服与话术助手")
            st.write(
                "内置 20 条个人信贷高频 FAQ（纯本地匹配，无需 API Key），"
                "同步提供标准解答与客户经理回复话术，并能识别**投诉/防诈敏感词**触发人工预警。"
            )

    st.subheader("🧭 推荐演示顺序（面试展示小技巧）")
    st.markdown(
        """
        1. **先看「客群数据总览」**：说明自己如何按风险等级和职业分析客群质量；
        2. **再看「客户初筛与风险评估」**：切换左侧“优质白领 / 小微业主 / 高负债客户”三个示例，展示不同风险层级下的产品匹配和合规沟通话术；
        3. **最后看「智能客服与话术助手」**：演示提问“等额本息和等额本金有什么区别”，再输入“我要投诉你们乱收费”，展示消保转人工预警。
        """
    )


def render_dashboard_page(df: pd.DataFrame) -> None:
    st.title("📊 客群数据总览（模拟脱敏数据）")
    st.caption("帮助客户经理快速了解不同客群的风险分布、违约倾向和授信申请特征。")

    with st.expander("🔍 筛选条件", expanded=True):
        f1, f2, f3 = st.columns(3)
        occupations = sorted(df["职业类型"].unique().tolist())
        selected_occ = f1.multiselect("职业类型", options=occupations, default=occupations)
        risks = ["低风险", "中风险", "高风险"]
        selected_risk = f2.multiselect("风险等级", options=risks, default=risks)
        purposes = sorted(df["贷款用途"].unique().tolist())
        selected_purpose = f3.multiselect("贷款用途", options=purposes, default=purposes)

    filtered = df[
        df["职业类型"].isin(selected_occ)
        & df["风险等级"].isin(selected_risk)
        & df["贷款用途"].isin(selected_purpose)
    ].copy()

    if filtered.empty:
        st.warning("当前筛选条件下没有匹配数据，请放宽筛选范围。")
        return

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("筛选客户数", f"{len(filtered)} 户")
    k2.metric("历史模拟违约率", f"{filtered['是否历史违约'].mean() * 100:.2f}%")
    k3.metric("平均申请金额", f"¥{filtered['申请金额_元'].mean() / 10000:.1f} 万")
    k4.metric("平均综合 DTI", f"{filtered['综合负债收入比_%'].mean():.1f}%")

    left_top, right_top = st.columns(2)
    with left_top:
        risk_counts = (
            filtered["风险等级"]
            .value_counts()
            .reindex(["低风险", "中风险", "高风险"], fill_value=0)
            .reset_index()
        )
        risk_counts.columns = ["风险等级", "客户数"]
        fig_pie = px.pie(
            risk_counts,
            names="风险等级",
            values="客户数",
            title="客户风险等级占比",
            color="风险等级",
            color_discrete_map=RISK_COLORS,
            hole=0.45,
        )
        st.plotly_chart(fig_pie, width="stretch")

    with right_top:
        default_by_risk = (
            filtered.groupby("风险等级")["是否历史违约"]
            .mean()
            .reindex(["低风险", "中风险", "高风险"])
            .dropna()
            .reset_index()
        )
        default_by_risk["违约率_%"] = default_by_risk["是否历史违约"] * 100
        fig_bar = px.bar(
            default_by_risk,
            x="风险等级",
            y="违约率_%",
            title="各风险等级模拟违约率（验证评分区分度）",
            color="风险等级",
            color_discrete_map=RISK_COLORS,
            text_auto=".1f",
        )
        fig_bar.update_layout(yaxis_title="违约率 (%)", showlegend=False)
        st.plotly_chart(fig_bar, width="stretch")

    left_bot, right_bot = st.columns(2)
    with left_bot:
        purpose_df = (
            filtered.groupby("贷款用途")
            .agg(客户数=("客户编号", "count"), 平均金额万=("申请金额_元", lambda s: s.mean() / 10000))
            .reset_index()
            .sort_values("客户数", ascending=True)
        )
        fig_purpose = px.bar(
            purpose_df,
            x="客户数",
            y="贷款用途",
            orientation="h",
            title="不同贷款用途客户分布",
            color="平均金额万",
            color_continuous_scale="Blues",
            text_auto=True,
        )
        st.plotly_chart(fig_purpose, width="stretch")

    with right_bot:
        fig_scatter = px.scatter(
            filtered,
            x="月收入_元",
            y="申请金额_元",
            color="风险等级",
            color_discrete_map=RISK_COLORS,
            opacity=0.65,
            hover_data=["客户编号", "职业类型", "模拟信用分", "综合负债收入比_%"],
            title="月收入与申请金额分布",
        )
        st.plotly_chart(fig_scatter, width="stretch")

    with st.expander("📋 查看脱敏客户样本明细（前 50 条）"):
        st.dataframe(filtered.head(50), width="stretch", hide_index=True)
        csv_bytes = filtered.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig")
        st.download_button(
            label="📥 下载当前筛选结果 (CSV)",
            data=csv_bytes,
            file_name="filtered_mock_customers.csv",
            mime="text/csv",
        )


def _apply_preset() -> None:
    preset_name = st.session_state["rm_preset_choice"]
    preset = PRESET_CASES.get(preset_name)
    if preset:
        for key, value in preset.items():
            st.session_state[f"in_{key}"] = value


def _init_form_defaults() -> None:
    defaults = PRESET_CASES["示例 1：优质白领（低风险）"]
    assert defaults is not None
    if "rm_preset_choice" not in st.session_state:
        st.session_state["rm_preset_choice"] = "示例 1：优质白领（低风险）"
    for key, value in defaults.items():
        state_key = f"in_{key}"
        if state_key not in st.session_state:
            st.session_state[state_key] = value


def render_risk_page() -> None:
    st.title("🧾 客户初筛与风险评估")
    st.caption("辅助客户经理快速完成初步尽调测算、产品匹配、材料清单梳理与合规沟通话术生成。")

    _init_form_defaults()
    occ_options = [
        "国企/机关/事业单位",
        "上市/大型民企职员",
        "普通民企职员",
        "小微企业主/个体户",
        "自由职业/灵活就业",
    ]

    left, right = st.columns([1.05, 1.35], gap="large")

    with left:
        with st.container(border=True):
            st.subheader("1️⃣ 填写客户信息")
            st.selectbox(
                "快速体验典型案例",
                options=list(PRESET_CASES.keys()),
                key="rm_preset_choice",
                on_change=_apply_preset,
            )

            col_a, col_b = st.columns(2)
            age = col_a.number_input("客户年龄（岁）", min_value=18, max_value=70, step=1, key="in_age")
            work_years = col_b.number_input("工作/经营年限（年）", min_value=0, max_value=45, step=1, key="in_work_years")

            occupation = st.selectbox("职业类型", options=occ_options, key="in_occupation")

            col_c, col_d = st.columns(2)
            monthly_income = col_c.number_input(
                "税后月收入（元）", min_value=1000, max_value=200000, step=500, key="in_monthly_income"
            )
            existing_monthly_debt = col_d.number_input(
                "现有月负债（元）", min_value=0, max_value=150000, step=200, key="in_existing_monthly_debt"
            )

            col_e, col_f = st.columns(2)
            credit_score = col_e.slider("模拟信用分", min_value=400, max_value=850, step=5, key="in_credit_score")
            overdue_12m = col_f.number_input("近12个月逾期次数", min_value=0, max_value=12, step=1, key="in_overdue_12m")

            bank_aum_wan = st.number_input(
                "本行存款/理财资产 AUM（万元）", min_value=0.0, max_value=500.0, step=0.5, key="in_bank_aum_wan"
            )

            st.divider()
            st.markdown("**本次申请方案**")
            col_g, col_h = st.columns(2)
            loan_amount_wan = col_g.number_input(
                "申请金额（万元）", min_value=1.0, max_value=200.0, step=1.0, key="in_loan_amount_wan"
            )
            loan_term_months = col_h.selectbox(
                "贷款期限（月）", options=[6, 12, 24, 36, 48, 60], key="in_loan_term_months"
            )
            annual_rate_pct = st.slider(
                "参考年化利率（%）", min_value=2.8, max_value=12.0, step=0.05, key="in_annual_rate_pct"
            )

    result = assess_customer_risk(
        age=int(age),
        occupation=occupation,
        work_years=int(work_years),
        monthly_income=float(monthly_income),
        existing_monthly_debt=float(existing_monthly_debt),
        credit_score=int(credit_score),
        overdue_12m=int(overdue_12m),
        loan_amount=float(loan_amount_wan) * 10000,
        loan_term_months=int(loan_term_months),
        annual_rate_pct=float(annual_rate_pct),
        bank_aum_wan=float(bank_aum_wan),
    )

    repay_compare = compare_repayment_methods(
        principal=float(loan_amount_wan) * 10000,
        annual_rate_pct=float(annual_rate_pct),
        term_months=int(loan_term_months),
    )

    badge_color = RISK_COLORS[result["risk_level"]]

    with right:
        with st.container(border=True):
            st.subheader("2️⃣ 初步评估结果")
            st.markdown(
                f"""
                <span class="risk-badge" style="background-color: {badge_color};">
                    {result['risk_level']} · {result['segment_tag']}
                </span>
                &nbsp;&nbsp;<strong>初筛意见：</strong>{result['decision']}
                """,
                unsafe_allow_html=True,
            )

            st.write("")
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("综合评分", f"{result['total_score']} / 100")
            m2.metric("综合 DTI", f"{result['combined_dti'] * 100:.1f}%")
            m3.metric("预计月供(等额本息)", f"¥{result['new_monthly_payment']:,.0f}")
            m4.metric("舒适参考上限", f"¥{result['suggested_max_amount'] / 10000:.0f} 万")

            bd_df = pd.DataFrame(result["score_breakdown"])
            bd_df["得分率"] = bd_df["得分"] / bd_df["满分"] * 100
            fig_bd = go.Figure()
            fig_bd.add_trace(
                go.Bar(
                    x=bd_df["维度"],
                    y=bd_df["得分"],
                    name="当前得分",
                    marker_color=badge_color,
                    text=[f"{r['得分']}/{r['满分']}" for _, r in bd_df.iterrows()],
                    textposition="outside",
                )
            )
            fig_bd.add_trace(
                go.Bar(
                    x=bd_df["维度"],
                    y=bd_df["满分"],
                    name="满分参考",
                    marker_color="rgba(160,175,195,0.32)",
                )
            )
            fig_bd.update_layout(
                barmode="overlay",
                title="五维评分卡得分拆解",
                height=280,
                margin=dict(t=45, b=20, l=20, r=20),
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                yaxis=dict(range=[0, 36]),
            )
            st.plotly_chart(fig_bd, width="stretch")

            if result["reasons"]:
                st.markdown("**⚠️ 需关注 / 扣分原因**")
                for reason in result["reasons"]:
                    st.markdown(f"- {reason}")
            else:
                st.success("当前各核心指标表现稳健，暂无明显扣分风险项。")

        tab_script, tab_prod, tab_doc, tab_repay = st.tabs(
            ["💬 推荐沟通话术", "🎯 适配产品建议", "📂 尽调材料清单", "🧮 还款方式对比"]
        )
        with tab_script:
            st.markdown(f'<div class="script-box">{result["rm_script"]}</div>', unsafe_allow_html=True)
            st.caption("合规提示：沟通时不得承诺“包通过”，最终授信额度与利率均以正式审批及借款合同为准。")
        with tab_prod:
            for item in result["products"]:
                st.markdown(f"- {item}")
        with tab_doc:
            for item in result["documents"]:
                st.markdown(f"- ☐ {item}")
        with tab_repay:
            emi = repay_compare["equal_installment"]
            ep = repay_compare["equal_principal"]
            c_left, c_right = st.columns(2)
            with c_left:
                with st.container(border=True):
                    st.markdown(f"**{emi['name']}**")
                    st.metric("每月固定还款", f"¥{emi['monthly_payment']:,.2f}")
                    st.write(f"总利息：`¥{emi['total_interest']:,.2f}`")
                    st.write(f"本息合计：`¥{emi['total_repayment']:,.2f}`")
                    st.caption(emi["feature"])
            with c_right:
                with st.container(border=True):
                    st.markdown(f"**{ep['name']}**")
                    st.metric("首月还款额", f"¥{ep['first_month_payment']:,.2f}")
                    st.write(f"末月还款额：`¥{ep['last_month_payment']:,.2f}`")
                    st.write(f"总利息：`¥{ep['total_interest']:,.2f}`")
                    st.caption(ep["feature"])
            st.info(
                f"在当前参数下，选择**等额本金**预计可比等额本息少付总利息 "
                f"**¥{repay_compare['interest_saved_by_ep']:,.2f}**。"
            )


def _handle_faq_query(query: str, faq_kb: list[dict]) -> None:
    st.session_state["faq_messages"].append({"role": "user", "content": query})
    response = match_faq(query, faq_kb)
    st.session_state["faq_messages"].append({"role": "assistant", "payload": response})


def render_faq_page(faq_kb: list[dict]) -> None:
    st.title("💬 智能客服与话术助手（纯本地免费版）")
    st.caption("基于关键词权重 + 中文字符相似度匹配，零费用、无需 API Key；命中投诉/防诈敏感词自动触发转人工提醒。")

    if "faq_messages" not in st.session_state:
        st.session_state["faq_messages"] = [
            {
                "role": "assistant",
                "payload": {
                    "escalated": False,
                    "matched": True,
                    "confidence": 1.0,
                    "best_item": {"category": "欢迎指引", "question": "开场提示"},
                    "answer": (
                        "您好！我是银行信贷智能客服与话术助手。您可以直接输入客户常见问题，"
                        "例如“申请消费贷需要什么材料”“提前还款有违约金吗”“忘记还款怎么办”，"
                        "也可以试着输入“我要投诉你们乱收费”，体验高敏感问题转人工预警。"
                    ),
                    "rm_script": "客户经理可同步查看下方提供的【推荐沟通话术】，直接用于微信或电话答复。",
                    "suggestions": [
                        "办理贷款一般需要准备哪些材料？",
                        "等额本息和等额本金有什么区别？哪个更划算？",
                        "频繁点击网贷测额度会影响银行审批吗？",
                    ],
                },
            }
        ]

    col_side, col_chat = st.columns([0.9, 2.1], gap="large")

    with col_side:
        with st.container(border=True):
            st.subheader("⚡ 高频问题快捷体验")
            quick_questions = [
                "办理贷款一般需要准备哪些材料？",
                "贷款利率为什么每个人不一样？",
                "等额本息和等额本金有什么区别？",
                "提前还款会不会有违约金？",
                "征信逾期记录多久能消除？",
                "消费贷可以拿去买房首付或炒股吗？",
                "我要投诉你们乱收费（测试预警）",
            ]
            for idx, q in enumerate(quick_questions):
                if st.button(q, key=f"quick_btn_{idx}", width="stretch"):
                    _handle_faq_query(q, faq_kb)
                    st.rerun()

            st.divider()
            show_rm_script = st.toggle("显示客户经理沟通话术", value=True)
            if st.button("🧹 清空对话记录", width="stretch"):
                del st.session_state["faq_messages"]
                st.rerun()

    with col_chat:
        for msg_idx, msg in enumerate(st.session_state["faq_messages"]):
            if msg["role"] == "user":
                with st.chat_message("user"):
                    st.write(msg["content"])
            else:
                payload = msg["payload"]
                with st.chat_message("assistant"):
                    if payload.get("escalated"):
                        st.error(payload["answer"], icon="🚨")
                    else:
                        best = payload.get("best_item")
                        if best and best.get("category") != "欢迎指引":
                            st.caption(
                                f"命中分类：**{best['category']}** · 匹配度：`{int(payload['confidence'] * 100)}%`"
                            )
                        st.write(payload["answer"])

                    if show_rm_script and payload.get("rm_script"):
                        st.markdown(
                            f'<div class="script-box"><strong>🗣️ 客户经理推荐话术：</strong>{payload["rm_script"]}</div>',
                            unsafe_allow_html=True,
                        )

                    suggestions = payload.get("suggestions") or []
                    if suggestions and msg_idx == len(st.session_state["faq_messages"]) - 1:
                        st.caption("你可能还想问：")
                        s_cols = st.columns(min(len(suggestions), 3))
                        for s_idx, sugg in enumerate(suggestions[:3]):
                            if s_cols[s_idx].button(sugg, key=f"sugg_{msg_idx}_{s_idx}"):
                                _handle_faq_query(sugg, faq_kb)
                                st.rerun()

        user_input = st.chat_input("请输入客户咨询的问题，例如：贷款审批被拒怎么办？")
        if user_input:
            _handle_faq_query(user_input, faq_kb)
            st.rerun()


def main() -> None:
    st.set_page_config(
        page_title="银行客户经理 · 信贷初筛与智能客服工作台",
        page_icon="🏦",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    inject_custom_style()

    df = get_customer_data()
    faq_kb = get_faq_data()

    with st.sidebar:
        st.markdown("## 🏦 导航菜单")
        page = st.radio(
            "请选择功能模块",
            options=[
                "工作台首页",
                "客群数据总览",
                "客户初筛与风险评估",
                "智能客服与话术助手",
            ],
            label_visibility="collapsed",
        )
        st.divider()
        st.markdown("**项目信息**")
        st.caption(
            "面向岗位：银行客户经理\n\n"
            "技术栈：Python · Streamlit · Plotly\n\n"
            "数据说明：全量模拟脱敏数据"
        )

    if page == "工作台首页":
        render_home_page(df, faq_kb)
    elif page == "客群数据总览":
        render_dashboard_page(df)
    elif page == "客户初筛与风险评估":
        render_risk_page()
    else:
        render_faq_page(faq_kb)


if __name__ == "__main__":
    main()
