"""把初筛结果导出为 Word 报告。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from io import BytesIO
from typing import Any

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

NAVY = RGBColor(0x14, 0x30, 0x4F)
FONT = "微软雅黑"


def _set_font(style: Any, size: float) -> None:
    style.font.name = FONT
    style.font.size = Pt(size)
    style.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), FONT)


def _shade(cell: Any, color: str) -> None:
    shade = OxmlElement("w:shd")
    shade.set(qn("w:val"), "clear")
    shade.set(qn("w:fill"), color)
    cell._tc.get_or_add_tcPr().append(shade)


def _table(doc: Any, header: list[str], rows: list[list[str]], widths: list[float], numeric: tuple[int, ...] = ()) -> None:
    table = doc.add_table(rows=1, cols=len(header))
    table.style = "Table Grid"
    table.autofit = False
    for column, width in zip(table.columns, widths):
        column.width = Cm(width)
    for values, is_header in [(header, True)] + [(r, False) for r in rows]:
        row = table.rows[0] if is_header else table.add_row()
        no_split = OxmlElement("w:cantSplit")
        row._tr.get_or_add_trPr().append(no_split)
        if is_header:
            row._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
        for i, value in enumerate(values):
            cell = row.cells[i]
            cell.width = Cm(widths[i])
            para = cell.paragraphs[0]
            para.paragraph_format.space_after = Pt(2)
            para.paragraph_format.space_before = Pt(2)
            run = para.add_run(str(value))
            run.font.size = Pt(10)
            if i in numeric:
                para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            if is_header:
                run.bold = True
                _shade(cell, "E4ECF6")
    spacer = doc.add_paragraph().paragraph_format
    spacer.space_after, spacer.line_spacing = Pt(0), Pt(6)


def build_report(
    *, customer_ref: str, customer: dict[str, Any], loan: dict[str, Any], result: dict[str, Any],
    plans: list[dict[str, Any]], disclosure: dict[str, Any], stress: list[dict[str, Any]] | None = None,
) -> bytes:
    """生成 Word 报告并返回文件内容。"""
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.left_margin = section.right_margin = Cm(2.2)
    section.top_margin = section.bottom_margin = Cm(2)
    _set_font(doc.styles["Normal"], 11)
    for name, size in (("Title", 20), ("Heading 1", 14)):
        _set_font(doc.styles[name], size)
        doc.styles[name].font.color.rgb = NAVY

    doc.styles["Normal"].paragraph_format.space_after = Pt(4)
    doc.styles["Heading 1"].paragraph_format.space_before = Pt(10)

    numbers = iter("一二三四五六七八九")

    def heading(text: str) -> None:
        doc.add_heading(f"{next(numbers)}、{text}", 1)

    now = datetime.now(timezone(timedelta(hours=8)))
    doc.add_paragraph("个人信贷初筛报告", style="Title")
    doc.add_paragraph(f"客户编号：{customer_ref or '未填写'}    生成时间：{now:%Y-%m-%d %H:%M}（北京时间）")
    note = doc.add_paragraph().add_run("演示系统生成，仅供学习交流，不构成任何银行的审批结论。")
    note.font.size, note.font.color.rgb = Pt(10), RGBColor(0x6B, 0x72, 0x80)

    heading("初筛结论")
    para = doc.add_paragraph()
    para.add_run(f"{result['risk_level']} · {result['segment_tag']}").bold = True
    para.add_run(f"（评分 {result['total_score']}/100）")
    doc.add_paragraph(result["decision"])
    if result["vetoes"]:
        doc.add_paragraph("触发的准入红线：")
        for item in result["vetoes"]:
            doc.add_paragraph(item, style="List Bullet")
    if result["reasons"]:
        doc.add_paragraph("需要关注：")
        for item in result["reasons"]:
            doc.add_paragraph(item, style="List Bullet")

    heading("客户与申请信息")
    suggested = result["suggested_max_amount"]
    _table(doc, ["项目", "内容", "项目", "内容"], [
        ["年龄", f"{customer['age']} 岁", "职业类型", customer["occupation"]],
        ["工作/经营年限", f"{customer['work_years']} 年", "税后月收入", f"{customer['monthly_income']:,.0f} 元"],
        ["现有月负债", f"{customer['existing_monthly_debt']:,.0f} 元", "模拟信用分", f"{customer['credit_score']}"],
        ["近 12 个月逾期", f"{customer['overdue_12m']} 次", "本行资产", f"{customer['bank_aum_wan']:g} 万元"],
        ["申请金额", f"{loan['amount'] / 10000:g} 万元", "期限/年化利率", f"{loan['term']} 个月 / {loan['rate']:.2f}%"],
        ["贷款用途", loan.get("purpose", result["loan_purpose"]).replace("（禁入）", ""), "增信服务费",
         f"每月 {result['monthly_guarantee_fee']:,.0f} 元" if result["monthly_guarantee_fee"] else "无"],
        ["负债收入比", f"{result['combined_dti'] * 100:.1f}%", "参考额度", f"{suggested / 10000:g} 万元" if suggested else "暂无"],
    ], [3.6, 4.7, 3.6, 4.7])

    heading("评分明细")
    _table(doc, ["维度", "得分", "满分"], [[b["维度"], b["得分"], b["满分"]] for b in result["score_breakdown"]], [8.6, 4, 4], (1, 2))

    # 客户本身不符合条件时，不再展示方案、压力测试和成本，避免误导
    if not result["customer_vetoes"]:
        heading("方案对比")
        _table(doc, ["方案", "金额", "期限", "综合月供", "总息费", "负债收入比", "初筛结论"], [
            [("★ " if p["recommended"] else "") + p["name"], f"{p['amount'] / 10000:g} 万", f"{p['term']} 个月", f"{p['payment']:,.0f}",
             f"{p['interest']:,.0f}", f"{p['dti'] * 100:.0f}%", p["segment_tag"]] for p in plans
        ], [3.6, 1.9, 2.1, 1.9, 2.0, 2.5, 2.6], (1, 2, 3, 4, 5))
        if any(p["recommended"] for p in plans):
            doc.add_paragraph("★ 为规则推荐方案。综合月供和总息费单位为元，按等额本息计算，已含增信服务费。")

        if stress:
            heading("还款压力测试")
            _table(doc, ["情形", "月收入（元）", "年化利率", "综合月供（元）", "负债收入比", "状态"], [
                [r["情形"], f"{r['压力月收入']:,.0f}", f"{r['执行年化利率']:.2f}%", f"{r['预计月供']:,.0f}",
                 f"{r['综合DTI'] * 100:.1f}%", r["风险状态"]] for r in stress
            ], [4.6, 2.5, 2.1, 2.9, 2.4, 2.1], (1, 2, 3, 4))

        heading("综合融资成本")
        doc.add_paragraph(f"贷款本金 {disclosure['principal']:,.0f} 元，期限 {disclosure['term_months']} 个月。正常履约年化综合融资成本（单利）：{disclosure['total_annual_pct']:.2f}%。")
        _table(doc, ["息费项目", "收取方式", "折算年化", "累计金额（元）", "收取主体"], [
            [i["息费项目"], i["收取方式"], f"{i['折算年化']:.2f}%", f"{i['累计金额']:,.0f}", i["收取主体"]] for i in disclosure["items"]
        ], [2.8, 4.8, 2.3, 3.2, 3.5], (2, 3))
        _table(doc, ["违约情形", "收取标准", "收取主体"], [list(c.values()) for c in disclosure["contingent"]], [2.8, 10.3, 3.5])
        doc.add_paragraph(disclosure["statement"])

    heading("材料清单")
    for item in result["documents"]:
        doc.add_paragraph(f"☐ {item}")

    heading("沟通参考")
    doc.add_paragraph(result["rm_script"])
    doc.add_paragraph("客户经理：________________    复核人：________________    日期：________________").paragraph_format.space_before = Pt(18)

    buffer = BytesIO()
    doc.save(buffer)
    return buffer.getvalue()
