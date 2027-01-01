"""界面样式与 HTML 组件。

视觉主线是“红线刻度尺”：用同一把尺子表示负债收入比离红线有多远。
红色只用于红线和不通过，其余界面保持墨蓝与白色。
"""

from __future__ import annotations

from html import escape
from typing import Any

import streamlit as st

PRIMARY, INK, TEXT, MUTED = "#1F5C99", "#14304F", "#22303F", "#5B6877"
PAPER, LINE, TRACK = "#F4F6F9", "#D8DFE7", "#E6EBF1"
RISK_COLORS = {"低风险": "#1D7F5A", "中风险": "#A86200", "高风险": "#C4302B"}
RISK_TINTS = {"低风险": "#E7F4EE", "中风险": "#FCF1DF", "高风险": "#FBE9E8"}
SCALE_MAX = 1.2  # 刻度尺量程：负债收入比 0–120%

THEME = {
    "theme.primaryColor": PRIMARY,
    "theme.backgroundColor": PAPER,
    "theme.secondaryBackgroundColor": "#FFFFFF",
    "theme.textColor": TEXT,
    "theme.borderColor": LINE,
    "theme.showWidgetBorder": True,
    "theme.baseRadius": "6px",
}

CSS = """
<style>
html, body, .stApp, .stApp button, .stApp input, .stApp textarea {
  font-family: "Source Sans", "Source Sans 3", "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif;}
[data-testid="stIconMaterial"] {font-family: "Material Symbols Rounded" !important;}
.stApp {font-variant-numeric: tabular-nums;}
.block-container {padding-top: 3.4rem; padding-bottom: 4rem; max-width: 1180px;}
h1 {font-size: 1.9rem !important; font-weight: 700 !important; color: #14304F !important; letter-spacing: 0 !important;}
h2 {font-size: 1.3rem !important; font-weight: 700 !important; color: #14304F !important; padding-top: 1.6rem !important;}
h3 {font-size: 1.08rem !important; font-weight: 700 !important; color: #14304F !important;}

/* 侧栏导航 */
[data-testid="stSidebar"] {background: #14304F; border-right: 0;}
[data-testid="stSidebar"] * {color: #DCE6F0;}
.brand {font-size: 1.15rem; font-weight: 700; line-height: 1.45; padding: 0 .75rem .6rem;}
.stApp .brand {color: #fff;}
[data-testid="stSidebar"] [role="radiogroup"] {gap: .2rem; width: 100%;}
[data-testid="stSidebar"] [data-testid="stRadio"], [data-testid="stSidebar"] [data-testid="stRadio"] > div {width: 100%;}
[data-testid="stSidebar"] [role="radiogroup"] label {width: 100%; padding: .6rem .75rem; margin: 0; border-radius: 6px; cursor: pointer;}
[data-testid="stSidebar"] [role="radiogroup"] > div {width: 100%;}
[data-testid="stSidebar"] [data-testid="stElementContainer"]:has([role="radiogroup"]) {width: 100% !important;}
[data-testid="stSidebar"] [role="radiogroup"] label > div:first-child:not(:has(p)),
[data-testid="stSidebar"] [role="radiogroup"] label div:has(+ [data-testid="stMarkdownContainer"]) {display: none;}
[data-testid="stSidebar"] [role="radiogroup"] label:hover {background: rgba(255,255,255,.08);}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {background: #fff;}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) * {color: #14304F; font-weight: 600;}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:focus-visible) {outline: 2px solid #8FC1F0; outline-offset: 2px;}
.side-note {font-size: .85rem !important; line-height: 1.65; padding: .8rem .75rem 0;}
.stApp .side-note {color: #A9BBCD;}

/* 白色面板 */
[class*="st-key-panel"] {background: #fff; border-color: #D8DFE7 !important;}
[data-testid="stMetricValue"] {font-size: 1.5rem; font-weight: 600; color: #14304F;}
[data-testid="stMetricValue"] > div {white-space: normal; overflow: visible;}
[data-testid="stTabs"] [role="tab"] p {font-size: 1rem;}

/* 首页 */
.hero h1 {font-size: clamp(1.9rem, 4vw, 2.9rem) !important; line-height: 1.25 !important; text-wrap: balance; word-break: keep-all; margin: 0 0 1rem; padding: 0 !important; max-width: 15em;}
.hero p {font-size: 1.08rem; line-height: 1.8; max-width: 40em; margin: 0 0 1.4rem;}
.hero .what {color: #5B6877; margin-bottom: .9rem;}
.feature b {display: block; font-size: 1.05rem; color: #14304F; margin-bottom: .3rem;}
.feature {line-height: 1.7; border-top: 2px solid #14304F; padding: .8rem 0 1rem;}

/* 红线刻度尺 */
.ruler {position: relative; padding: 2.3rem 0 1.75rem;}
.verdict + .ruler {margin: .9rem 0 1.3rem;}
.ruler .band {position: relative; height: 18px; border-radius: 3px;
  background: linear-gradient(90deg, #CFE8DC 0 41.667%, #F8E0B8 41.667% 54.167%, #F4CFCD 54.167% 100%);}
.ruler .red {position: absolute; left: 54.167%; top: -7px; bottom: -7px; width: 3px; margin-left: -1.5px; background: #C4302B;}
.ruler .pin {position: absolute; top: -5px; width: 14px; height: 28px; margin-left: -7px; border-radius: 4px; border: 2px solid #fff;}
.ruler .val {position: absolute; top: 0; white-space: nowrap; font-weight: 700; font-size: .98rem;}
.ruler .tick {position: absolute; bottom: 0; font-size: .82rem; white-space: nowrap; color: #5B6877;}
.stApp .ruler .tick.r {color: #C4302B; font-weight: 600;}
.hero-ruler .band {height: 30px;} .hero-ruler .pin {height: 42px; width: 18px; margin-left: -9px; top: -6px;}
.hero-ruler {padding-bottom: 1.6rem;} .hero-ruler .val {font-size: 1.15rem;} .hero-ruler .ruler {padding-top: 2.7rem;}
@media (max-width: 640px) {.ruler.two {padding-top: 3.9rem !important;} .ruler.two .val.m0 {top: 1.5rem;} .hero-ruler .val {font-size: 1rem;}}

/* 结论 */
.verdict {border-radius: 6px; padding: 1rem 1.15rem; line-height: 1.65;}
.verdict .t {font-size: 1.5rem; font-weight: 700; line-height: 1.35;}
.verdict ul {margin: .5rem 0 0; padding-left: 1.15rem;} .verdict li {margin: .15rem 0;}

/* 条形与表格 */
.bars {margin: .2rem 0 1rem;} .bars .h {font-weight: 700; color: #14304F; margin-bottom: .55rem;}
.bars .rows {display: grid; grid-template-columns: var(--label) minmax(24px, 1fr) max-content; column-gap: .8rem; row-gap: .6rem; align-items: center; font-size: .93rem;}
.bars .r {display: contents;}
.bars .k {background: #E6EBF1; height: 12px; border-radius: 3px;} .bars .k i {display: block; height: 100%; border-radius: 3px;}
.bars .n {color: #5B6877; font-size: .85rem;}
.scroll {overflow-x: auto; margin-bottom: .6rem;}
.grid {width: 100%; border-collapse: collapse; font-size: .94rem; line-height: 1.5; background: #fff;}
.grid th {text-align: left; font-weight: 600; color: #5B6877; font-size: .86rem; border-bottom: 1.5px solid #14304F; padding: .5rem .7rem; white-space: nowrap;}
.grid td {border-bottom: 1px solid #D8DFE7; padding: .65rem .7rem; vertical-align: middle;}
.grid .num {text-align: right; white-space: nowrap;} .grid .nb {white-space: nowrap;}
.grid tr.pick td {background: #EAF2FA; font-weight: 600;}
.grid .sub {display: block; font-weight: 400; font-size: .84rem; color: #5B6877;}
.pickmark {background: #1F5C99; border-radius: 3px; padding: .05rem .4rem; font-size: .78rem; margin-left: .4rem; font-weight: 600;}
.stApp .pickmark {color: #fff;}
.mini {position: relative; display: inline-block; vertical-align: middle; width: 110px; height: 10px; background: #E6EBF1; border-radius: 3px; margin-right: .5rem;}
.mini i {position: absolute; left: 0; top: 0; bottom: 0; border-radius: 3px;} .mini u {position: absolute; left: 54.167%; top: -4px; bottom: -4px; width: 2px; background: #C4302B; box-shadow: 0 0 0 1.5px #fff;}
.script {background: #fff; border: 1px solid #D8DFE7; padding: 1rem 1.15rem; border-radius: 6px; line-height: 1.8; margin: .3rem 0;}
.script b {display: block; color: #14304F; margin-bottom: .2rem;}
@media (max-width: 1100px) {
  .bars .n {display: block; line-height: 1.2;} .mini {width: 64px;} .grid td, .grid th {padding-left: .45rem; padding-right: .45rem;}
  [data-testid="stMetricValue"] {font-size: 1.25rem;}
}
</style>
"""


def apply_theme() -> None:
    """应用主题。即使仓库里缺少 .streamlit/config.toml，颜色也保持一致。"""
    try:
        from streamlit import config

        if config.get_option("theme.backgroundColor") != PAPER:
            for key, value in THEME.items():
                config.set_option(key, value)
            changed = True
        else:
            changed = False
    except Exception:  # 主题只影响外观，设置失败时沿用默认主题
        changed = False
    if changed:
        st.rerun()
    st.markdown(CSS, unsafe_allow_html=True)


def _pos(dti: float) -> float:
    return min(max(dti, 0.0), SCALE_MAX) / SCALE_MAX * 100


def dti_color(dti: float) -> str:
    return RISK_COLORS["低风险" if dti <= 0.50 else "中风险" if dti <= 0.65 else "高风险"]


def ruler_html(marks: list[tuple[str, float]]) -> str:
    """红线刻度尺。marks 为（说明，负债收入比），最多两个。"""
    values, pins = "", ""
    for i, (label, dti) in enumerate(marks):
        p = _pos(dti)
        text = escape(f"{label} {dti * 100:.0f}%".strip())
        values += f'<span class="val m{i}" style="left:{p:.2f}%;transform:translateX(-{p:.0f}%);color:{dti_color(dti)}">{text}</span>'
        pins += f'<span class="pin" style="left:{p:.2f}%;background:{dti_color(dti)}"></span>'
    return (
        f'<div class="ruler {"two" if len(marks) > 1 else ""}">{values}<div class="band"><span class="red"></span>{pins}</div>'
        '<span class="tick" style="left:0">0</span>'
        '<span class="tick" style="left:41.667%;transform:translateX(-100%)">50% 舒适线</span>'
        '<span class="tick r" style="left:54.167%">65% 红线</span>'
        '<span class="tick" style="right:0">120%</span></div>'
    )


def mini_ruler(dti: float) -> str:
    return (
        f'<span class="mini"><i style="width:{_pos(dti):.1f}%;background:{dti_color(dti)}"></i><u></u></span>{dti * 100:.0f}%'
    )


def verdict_html(risk_level: str, tag: str, decision: str, vetoes: list[str]) -> str:
    items = "".join(f"<li>{escape(v)}</li>" for v in vetoes)
    return (
        f'<div class="verdict" style="background:{RISK_TINTS[risk_level]}">'
        f'<div class="t" style="color:{RISK_COLORS[risk_level]}">{escape(tag)}（{risk_level}）</div>'
        f"{escape(decision)}{f'<ul>{items}</ul>' if items else ''}</div>"
    )


def bars(title: str, rows: list[tuple[str, float, str, str]], color: str | dict[str, str] = PRIMARY,
         full: float | None = None, label_width: str = "6.5em") -> None:
    """横向条形。rows 为（名称，数值，主标注，次标注）；数值文字独立成列，不会被截断。"""
    top = full or max((r[1] for r in rows), default=0) or 1
    body = ""
    for name, value, main, extra in rows:
        fill = color.get(name, PRIMARY) if isinstance(color, dict) else color
        body += (
            f'<div class="r"><span>{escape(name)}</span><span class="k"><i style="width:{value / top * 100:.1f}%;background:{fill}"></i></span>'
            f'<span>{escape(main)} <span class="n">{escape(extra)}</span></span></div>'
        )
    st.markdown(f'<div class="bars" style="--label:{label_width}"><div class="h">{escape(title)}</div><div class="rows">{body}</div></div>', unsafe_allow_html=True)


def table(header: list[str], rows: list[list[Any]], numeric: tuple[int, ...] = (), pick: int | None = None) -> None:
    """静态表格；单元格内容由程序生成，可包含 HTML。"""
    head = "".join(f'<th class="{"num" if i in numeric else ""}">{h}</th>' for i, h in enumerate(header))
    body = "".join(
        f'<tr class="{"pick" if n == pick else ""}">'
        + "".join(f'<td class="{"num" if i in numeric else ""}">{c}</td>' for i, c in enumerate(r)) + "</tr>"
        for n, r in enumerate(rows)
    )
    st.markdown(f'<div class="scroll"><table class="grid"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>', unsafe_allow_html=True)


def script_box(text: str, title: str = "") -> None:
    st.markdown(f'<div class="script">{f"<b>{title}</b>" if title else ""}{escape(text)}</div>', unsafe_allow_html=True)
