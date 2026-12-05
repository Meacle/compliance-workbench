"""python-docx 生成带高亮的合规核查报告。"""
import io
import re
from datetime import datetime

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

CN_FONT, EN_FONT = "微软雅黑", "Calibri"
STATUS_LABEL = {"PASS": "✅ 已包含", "PARTIAL": "⚠️ 部分包含/存疑", "FAIL": "❌ 未包含", "NA": "➖ 待确认适用性"}
STATUS_COLOR = {"PASS": "1E8449", "PARTIAL": "B7950B", "FAIL": "C0392B", "NA": "5D6D7E"}
ROW_FILL = {"FAIL": "FADBD8", "PARTIAL": "FCF3CF"}
HEADER_FILL, LABEL_FILL, TITLE_COLOR = "1F3864", "D6E4F0", "1F3864"
CAT_NAME = {"manual": "说明书合规检查", "label": "标签合规检查"}
_ILLEGAL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _font(run, size=None, bold=None, color=None, highlight=None):
    run.font.name = EN_FONT
    run._element.rPr.rFonts.set(qn("w:eastAsia"), CN_FONT)
    if size:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color:
        run.font.color.rgb = RGBColor.from_string(color)
    if highlight:
        run.font.highlight_color = highlight


def _shade(cell, fill):
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    cell._tc.get_or_add_tcPr().append(shd)


def _write(cell, text, size=9, bold=False, color=None, highlight=None, center=False):
    p = cell.paragraphs[0]
    if center:
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _font(p.add_run(_ILLEGAL.sub("", str(text or ""))), size, bold, color, highlight)


def _row_props(row, header=False):
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))  # 禁止行跨页断开
    if header:
        trPr.append(OxmlElement("w:tblHeader"))  # 跨页重复表头


def _table(doc, headers, widths):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    _row_props(t.rows[0], header=True)
    for c, h in zip(t.rows[0].cells, headers):
        _write(c, h, 9.5, True, "FFFFFF", center=True)
        _shade(c, HEADER_FILL)
    t._widths = widths
    return t


def _add_row(t):
    row = t.add_row()
    _row_props(row)
    return row.cells


def _fix_widths(t):
    for row in t.rows:
        for c, w in zip(row.cells, t._widths):
            c.width = Cm(w)


def _heading(doc, text, size=13):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(12)
    p.paragraph_format.space_after = Pt(6)
    _font(p.add_run(text), size, True, TITLE_COLOR)


def _para(doc, text, size=10, bold=False, color=None):
    p = doc.add_paragraph()
    _font(p.add_run(_ILLEGAL.sub("", str(text or ""))), size, bold, color)
    return p


def _status_cell(cell, status):
    _write(cell, STATUS_LABEL.get(status, status), 9, True, STATUS_COLOR.get(status), center=True)


def build_report(rec: dict) -> bytes:
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = EN_FONT
    st.font.size = Pt(10)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), CN_FONT)

    sec = doc.sections[0]
    sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width, sec.page_height = Cm(29.7), Cm(21)
    for m in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sec, m, Cm(1.8))

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _font(title.add_run(f"产品{'说明书' if rec['category'] == 'manual' else '标签'}标准合规核查报告"), 18, True, TITLE_COLOR)

    # 1. 抬头信息表
    _heading(doc, "一、报告信息")
    files = rec.get("files") or []
    ranges = rec.get("page_ranges") or {}
    info = [
        ("样品型号 / 项目名称", rec.get("project") or "未填写"),
        ("核查类型", CAT_NAME.get(rec["category"], rec["category"])),
        ("依据标准", rec.get("standard_name")),
        ("上传文件", "\n".join(files)),
        ("核查页码范围", "\n".join(f"{k}：{v}" for k, v in ranges.items()) or "不适用（非 PDF 文件）"),
        ("核查时间", rec.get("created_at")),
        ("使用模型", f"{rec.get('model')}（{rec.get('config_name') or ''}）"),
        ("解析模式", "视觉识图模式" if rec.get("mode") == "vision" else "纯文本模式"),
    ]
    t = _table(doc, ["项目", "内容"], [6, 20])
    for k, v in info:
        c = _add_row(t)
        _write(c[0], k, 10, True)
        _shade(c[0], LABEL_FILL)
        _write(c[1], v, 10)
    _fix_widths(t)

    result = rec.get("result")
    if not result:
        _heading(doc, "二、模型原始输出（模型未按结构化格式返回，以下为原文）")
        for line in (rec.get("raw") or "").splitlines():
            _para(doc, line, 9.5)
    else:
        s, items = result["summary"], result["items"]
        # 2. 汇总统计
        _heading(doc, "二、核查结果汇总")
        t = _table(doc, ["总条款数", "✅ 已包含", "⚠️ 部分包含/存疑", "❌ 未包含", "➖ 待确认适用性"], [5.2] * 5)
        c = _add_row(t)
        for cell, val, color in zip(c, [s["total"], s["pass"], s["partial"], s["fail"], s["na"]],
                                    ["1F3864", "1E8449", "B7950B", "C0392B", "5D6D7E"]):
            _write(cell, val, 14, True, color, center=True)
        _fix_widths(t)
        if s.get("overall_comment"):
            _para(doc, "总体评述：" + s["overall_comment"], 10)

        # 3. 表一：整改清单
        issues = [x for x in items if x["status"] in ("FAIL", "PARTIAL")]
        _heading(doc, f"三、表一：缺失项与存疑项整改清单（共 {len(issues)} 项）")
        if issues:
            t = _table(doc, ["序号", "条款号", "状态", "要求简述", "缺失点说明", "标准原文（一字不改）"],
                       [1.2, 2.2, 2.8, 4.3, 7.0, 8.5])
            for i, x in enumerate(issues, 1):
                c = _add_row(t)
                fail = x["status"] == "FAIL"
                _write(c[0], i, center=True)
                _write(c[1], x["clause"])
                _status_cell(c[2], x["status"])
                _write(c[3], x["requirement_cn"])
                _write(c[4], x["gap_analysis"], highlight=WD_COLOR_INDEX.YELLOW if fail else None)
                _write(c[5], x["standard_text"], 8.5)
                for cell in c:
                    _shade(cell, ROW_FILL[x["status"]])
            _fix_widths(t)
        else:
            _para(doc, "无缺失项与存疑项。", 10, True, "1E8449")

        # 4. 表二：全量对照
        _heading(doc, f"四、表二：全量条款逐条核查对照表（共 {len(items)} 项）")
        t = _table(doc, ["序号", "条款号", "要求简述", "状态", "定位", "文件原文摘录", "差异/缺失说明"],
                   [1.2, 2.0, 4.0, 2.6, 3.0, 6.0, 7.2])
        for i, x in enumerate(items, 1):
            c = _add_row(t)
            _write(c[0], i, center=True)
            _write(c[1], x["clause"])
            _write(c[2], x["requirement_cn"])
            _status_cell(c[3], x["status"])
            _write(c[4], x["location"])
            _write(c[5], x["manual_quote"], 8.5)
            _write(c[6], x["gap_analysis"], highlight=WD_COLOR_INDEX.YELLOW if x["status"] == "FAIL" else None)
            if x["status"] in ROW_FILL:
                for cell in c:
                    _shade(cell, ROW_FILL[x["status"]])
        _fix_widths(t)

    doc.add_paragraph()
    _para(doc, "注：本报告由 AI 辅助生成，核查结论须由测试工程师结合标准原文及实物复核确认后方可使用。", 9, color="7F8C8D")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def report_filename(rec: dict) -> str:
    def clean(s):
        return re.sub(r'[\\/:*?"<>|\s]+', "_", str(s or "")).strip("_")[:60]
    date = (rec.get("created_at") or datetime.now().strftime("%Y-%m-%d"))[:10].replace("-", "")
    return f"合规核查报告_{clean(rec.get('project')) or '未命名样品'}_{clean(rec.get('standard_name'))}_{date}.docx"
