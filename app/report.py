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
MANUAL_LABEL = {"PASS": "✅ 符合", "PARTIAL": "⚠️ 不完整", "FAIL": "❌ 不符合", "NA": "➖ 不适用"}
RECTIFY_LABEL = {"FIXED": "✅ 已按要求整改", "PARTIALLY_FIXED": "⚠️ 部分整改/存疑", "NOT_FIXED": "❌ 未整改"}
RECTIFY_COLOR = {"FIXED": "1E8449", "PARTIALLY_FIXED": "B7950B", "NOT_FIXED": "C0392B"}
RECTIFY_FILL = {"NOT_FIXED": "FADBD8", "PARTIALLY_FIXED": "FCF3CF"}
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


def _status_cell(cell, status, manual=False):
    labels = MANUAL_LABEL if manual else STATUS_LABEL
    _write(cell, labels.get(status, status), 9, True, STATUS_COLOR.get(status), center=True)


def _eff_status(item):
    return item.get("manual_status") or item["status"]


def _find_span(text: str, needle: str):
    needle = (needle or "").strip()
    if not needle:
        return None
    i = text.find(needle)
    if i != -1:
        return i, i + len(needle)
    i = text.lower().find(needle.lower())
    if i != -1:
        return i, i + len(needle)
    tokens = needle.split()
    for toks in (tokens, tokens[1:] if len(tokens) >= 5 else ()):
        if not toks:
            continue
        m = re.search(r"\s+".join(re.escape(t) for t in toks), text, re.I)
        if m:
            return m.start(), m.end()
    return None


def _append_highlighted_standard(doc, rec, items):
    issues = [x for x in items if _eff_status(x) in ("FAIL", "PARTIAL")]
    full_text = _ILLEGAL.sub("", (rec.get("standard_content") or "").strip())
    _heading(doc, "附录：标准原文要求（缺失/不完整项已高亮，可直接复制粘贴发邮件）")
    _para(doc, "说明：以下为纯文字标准原文，黄底红字为不符合项，黄底橙字为不完整项，可直接选中复制粘贴至邮件发送客户。", 9, color="5D6D7E")

    if not full_text:
        for x in items:
            t = _ILLEGAL.sub("", (x.get("standard_text") or "").strip())
            if not t:
                continue
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(2)
            st = _eff_status(x)
            _font(p.add_run(t), 9.5, bold=st in ("FAIL", "PARTIAL"),
                  color=STATUS_COLOR[st] if st in ("FAIL", "PARTIAL") else None,
                  highlight=WD_COLOR_INDEX.YELLOW if st in ("FAIL", "PARTIAL") else None)
        return

    marks = [None] * len(full_text)
    unmatched = []
    for st in ("PARTIAL", "FAIL"):  # FAIL 优先级高于 PARTIAL
        for x in issues:
            if _eff_status(x) != st:
                continue
            span = _find_span(full_text, x.get("standard_text"))
            if span:
                for idx in range(span[0], span[1]):
                    marks[idx] = st
            else:
                unmatched.append(x)

    pos = 0
    for line in full_text.splitlines(keepends=True):
        body = line.rstrip("\r\n")
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(2)
        if body:
            i = 0
            n = len(body)
            while i < n:
                m = marks[pos + i]
                j = i + 1
                while j < n and marks[pos + j] == m:
                    j += 1
                _font(p.add_run(body[i:j]), 9.5, bold=m is not None,
                      color=STATUS_COLOR[m] if m else None,
                      highlight=WD_COLOR_INDEX.YELLOW if m else None)
                i = j
        pos += len(line)

    if unmatched:
        _para(doc, "（以下不符合/不完整条款未能自动匹配到上方原文，附列于此：）", 9, True, "5D6D7E")
        for x in unmatched:
            st = _eff_status(x)
            t = _ILLEGAL.sub("", (x.get("standard_text") or x.get("requirement_cn") or "").strip())
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(2)
            _font(p.add_run(f"[{x['clause']}] {t}"), 9.5, True, STATUS_COLOR[st], WD_COLOR_INDEX.YELLOW)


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
    result = rec.get("result")
    has_spell = isinstance(result, dict) and result.get("language_issues") is not None
    mode_text = ("视觉识图模式" if rec.get("mode") == "vision" else "纯文本模式") + ("（含拼写与语法检查）" if has_spell else "")
    round_no = rec.get("round") or 1
    order_text = (f"{rec['order_no']}（第 {round_no} 轮" + (" · 整改复查" if rec.get("parent_id") else " · 初次核查") + "）") if rec.get("order_no") else "未填写"
    info = [
        ("单号 / 轮次", order_text),
        ("样品型号 / 项目名称", rec.get("project") or "未填写"),
        ("核查类型", CAT_NAME.get(rec["category"], rec["category"])),
        ("依据标准", rec.get("standard_name")),
        ("上传文件", "\n".join(files)),
        ("核查页码范围", "\n".join(f"{k}：{v}" for k, v in ranges.items()) or "不适用（非 PDF 文件）"),
        ("核查时间", rec.get("created_at")),
        ("使用模型", f"{rec.get('model')}（{rec.get('config_name') or ''}）"),
        ("解析模式", mode_text),
    ]
    t = _table(doc, ["项目", "内容"], [6, 20])
    for k, v in info:
        c = _add_row(t)
        _write(c[0], k, 10, True)
        _shade(c[0], LABEL_FILL)
        _write(c[1], v, 10)
    _fix_widths(t)

    if not result:
        _heading(doc, "二、模型原始输出（模型未按结构化格式返回，以下为原文）")
        for line in (rec.get("raw") or "").splitlines():
            _para(doc, line, 9.5)
    else:
        s, items = result["summary"], result["items"]
        reviewed = bool(result.get("reviewed"))
        counts = {k: sum(1 for x in items if _eff_status(x) == k) for k in ("PASS", "PARTIAL", "FAIL", "NA")}
        # 2. 汇总统计
        _heading(doc, "二、核查结果汇总" + ("（人工复核后）" if reviewed else ""))
        hdrs = ["总条款数", "✅ 符合", "⚠️ 不完整", "❌ 不符合", "➖ 不适用"] if reviewed else ["总条款数", "✅ 已包含", "⚠️ 部分包含/存疑", "❌ 未包含", "➖ 待确认适用性"]
        t = _table(doc, hdrs, [5.2] * 5)
        c = _add_row(t)
        for cell, val, color in zip(c, [len(items), counts["PASS"], counts["PARTIAL"], counts["FAIL"], counts["NA"]],
                                    ["1F3864", "1E8449", "B7950B", "C0392B", "5D6D7E"]):
            _write(cell, val, 14, True, color, center=True)
        _fix_widths(t)
        if s.get("overall_comment"):
            _para(doc, "总体评述：" + s["overall_comment"], 10)

        # 2.5 整改复查对比（如本次为复查）
        rc = result.get("recheck")
        if isinstance(rc, dict):
            rects = rc.get("rectifications") or []
            others = rc.get("other_changes") or []
            _heading(doc, f"二（续）、整改复查异同对比（共追踪 {len(rects)} 项待整改项）")
            if rc.get("overall_diff"):
                _para(doc, "整体对比总结：" + rc["overall_diff"], 10)
            if rects:
                t = _table(doc, ["序号", "条款号", "上轮判定", "上轮缺失点", "整改结果", "新版定位与原文", "异同与核查说明"],
                           [1.0, 2.0, 2.0, 4.5, 2.8, 6.2, 7.5])
                for i, x in enumerate(rects, 1):
                    c = _add_row(t)
                    rst = x.get("rectify_status") or "PARTIALLY_FIXED"
                    _write(c[0], i, center=True)
                    _write(c[1], x.get("clause"))
                    _write(c[2], x.get("prev_status"), center=True)
                    _write(c[3], x.get("prev_gap"), 8.5)
                    _write(c[4], RECTIFY_LABEL.get(rst, rst), 9, True, RECTIFY_COLOR.get(rst), center=True)
                    loc_q = " / ".join(filter(None, [x.get("new_location"), x.get("new_quote")]))
                    _write(c[5], loc_q, 8.5)
                    _write(c[6], x.get("diff_analysis"), 8.5, highlight=WD_COLOR_INDEX.YELLOW if rst == "NOT_FIXED" else None)
                    if rst in RECTIFY_FILL:
                        for cell in c:
                            _shade(cell, RECTIFY_FILL[rst])
                _fix_widths(t)
            if others:
                _para(doc, "其他变动/回归提示：", 9.5, True, "B7950B")
                for o in others:
                    _para(doc, f"• [{o.get('location') or '未标注位置'}] {o.get('description')}", 9)

        # 3. 表一：整改清单
        issues = [x for x in items if _eff_status(x) in ("FAIL", "PARTIAL")]
        _heading(doc, f"三、表一：不符合与不完整项整改清单（共 {len(issues)} 项）")
        if issues:
            t = _table(doc, ["序号", "条款号", "判定", "要求简述", "缺失点说明", "标准原文（一字不改）"],
                       [1.2, 2.2, 2.8, 4.3, 7.0, 8.5])
            for i, x in enumerate(issues, 1):
                c = _add_row(t)
                st = _eff_status(x)
                fail = st == "FAIL"
                _write(c[0], i, center=True)
                _write(c[1], x["clause"])
                _status_cell(c[2], st, manual=reviewed)
                _write(c[3], x["requirement_cn"])
                _write(c[4], x["gap_analysis"], highlight=WD_COLOR_INDEX.YELLOW if fail else None)
                _write(c[5], x["standard_text"], 8.5)
                for cell in c:
                    _shade(cell, ROW_FILL[st])
            _fix_widths(t)
        else:
            _para(doc, "无不符合或不完整项。", 10, True, "1E8449")

        # 4. 表二：全量对照
        _heading(doc, f"四、表二：全量条款逐条核查对照表（共 {len(items)} 项）")
        t = _table(doc, ["序号", "条款号", "要求简述", "AI判定", "人工判定", "定位", "文件原文摘录", "差异/缺失说明"],
                   [1.0, 1.8, 3.6, 2.2, 2.2, 2.8, 5.6, 6.8])
        for i, x in enumerate(items, 1):
            c = _add_row(t)
            st = _eff_status(x)
            _write(c[0], i, center=True)
            _write(c[1], x["clause"])
            _write(c[2], x["requirement_cn"])
            _status_cell(c[3], x["status"])
            _status_cell(c[4], st, manual=True)
            _write(c[5], x["location"])
            _write(c[6], x["manual_quote"], 8.5)
            _write(c[7], x["gap_analysis"], highlight=WD_COLOR_INDEX.YELLOW if st == "FAIL" else None)
            if st in ROW_FILL:
                for cell in c:
                    _shade(cell, ROW_FILL[st])
        _fix_widths(t)

        # 5. 表三：拼写与语法检查（开启时）
        if has_spell:
            lang_issues = result.get("language_issues") or []
            _heading(doc, f"五、表三：拼写与语法检查清单（共 {len(lang_issues)} 处）")
            if lang_issues:
                t = _table(doc, ["序号", "位置", "问题类型", "原文", "建议修改", "中文说明"],
                           [1.2, 3.2, 2.4, 6.8, 6.8, 5.6])
                for i, x in enumerate(lang_issues, 1):
                    c = _add_row(t)
                    _write(c[0], i, center=True)
                    _write(c[1], x.get("location"))
                    _write(c[2], x.get("type"), bold=True, color="B7950B", center=True)
                    _write(c[3], x.get("original"), 8.5, color="C0392B")
                    _write(c[4], x.get("suggestion"), 8.5, color="1E8449")
                    _write(c[5], x.get("reason"), 8.5)
                _fix_widths(t)
            else:
                _para(doc, "未发现明显拼写或语法错误。", 10, True, "1E8449")

        # 6. 附录：纯文字标准原文（高亮缺失/存疑项，方便直接粘贴发邮件）
        _append_highlighted_standard(doc, rec, items)

    doc.add_paragraph()
    _para(doc, "注：本报告由 AI 辅助生成，核查结论须由测试工程师结合标准原文及实物复核确认后方可使用。", 9, color="7F8C8D")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def report_filename(rec: dict) -> str:
    def clean(s):
        return re.sub(r'[\\/:*?"<>|\s]+', "_", str(s or "")).strip("_")[:60]
    date = (rec.get("created_at") or datetime.now().strftime("%Y-%m-%d"))[:10].replace("-", "")
    parts = ["合规核查报告"]
    if rec.get("order_no"):
        parts.append(clean(rec["order_no"]))
        if (rec.get("round") or 1) > 1:
            parts.append(f"第{rec['round']}轮复查")
    parts.append(clean(rec.get("project")) or "未命名样品")
    parts.append(clean(rec.get("standard_name")))
    parts.append(date)
    return "_".join(filter(None, parts)) + ".docx"
