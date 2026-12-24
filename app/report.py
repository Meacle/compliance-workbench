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


_NORM_TRANS = str.maketrans({
    "\u2018": "'", "\u2019": "'",
    "\u201c": '"', "\u201d": '"',
    "\u2013": "-", "\u2014": "-",
    "\u00a0": " ",
})


def _find_span(text: str, needle: str):
    needle = (needle or "").strip()
    if not needle:
        return None

    def _search(hay: str, nd: str):
        i = hay.find(nd)
        if i != -1:
            return i, i + len(nd)
        i = hay.lower().find(nd.lower())
        if i != -1:
            return i, i + len(nd)
        tokens = nd.split()
        candidates = (tokens, tokens[1:]) if len(tokens) >= 5 else (tokens,)
        for toks in candidates:
            if not toks:
                continue
            m = re.search(r"\s+".join(re.escape(t) for t in toks), hay, re.I)
            if m:
                return m.start(), m.end()
        for toks in candidates:
            if not toks:
                continue
            last = re.sub(r"[.;:,]+$", "", toks[-1])
            if last and last != toks[-1]:
                stripped = [*toks[:-1], last]
                m = re.search(r"\s+".join(re.escape(t) for t in stripped) + r"[.;:,]?", hay, re.I)
                if m:
                    return m.start(), m.end()
        return None

    return _search(text, needle) or _search(text.translate(_NORM_TRANS), needle.translate(_NORM_TRANS))


def _issue_note(item: dict) -> tuple[str, str, str, str]:
    st = _eff_status(item)
    label = "不符合" if st == "FAIL" else "不完整"
    gap = _ILLEGAL.sub("", (item.get("gap_analysis") or "").strip())
    if not gap or (item.get("status") in ("PASS", "NA") and re.fullmatch(r"(满足要求|符合要求|符合|适用性待确认)[。.]?", gap)):
        req = _ILLEGAL.sub("", (item.get("requirement_cn") or "").strip())
        gap = f"人工复核判定为{label}（要求：{req}）" if req else f"人工复核判定为{label}，请核查补充"
    suggested = _ILLEGAL.sub("", (item.get("suggested_copy") or "").strip())
    return st, label, gap, suggested


def _append_note_para(doc, st: str, label: str, gap: str, suggested: str = ""):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.6)
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(2 if suggested else 4)
    _font(p.add_run(f"→ 【{label}】差异/缺失说明："), 9, bold=True, color=STATUS_COLOR[st])
    _font(p.add_run(gap), 9, bold=False, color=STATUS_COLOR[st])
    if suggested:
        p2 = doc.add_paragraph()
        p2.paragraph_format.left_indent = Cm(0.6)
        p2.paragraph_format.space_before = Pt(0)
        p2.paragraph_format.space_after = Pt(4)
        _font(p2.add_run("→ 推荐合规英文参考措辞："), 9, bold=True, color="1F3864")
        _font(p2.add_run(suggested), 9, bold=False, color="1E40AF")


def _append_highlighted_standard(doc, rec, items, title=None, show_desc=True):
    issues = [x for x in items if _eff_status(x) in ("FAIL", "PARTIAL")]
    full_text = _ILLEGAL.sub("", (rec.get("standard_content") or "").replace("\r\n", "\n").replace("\r", "\n")).strip()
    _heading(doc, title or "附录：标准原文要求（缺失/不完整项已高亮并附差异说明，可直接复制粘贴发邮件）", 12 if title else 13)
    if show_desc:
        _para(doc, "说明：以下为纯文字标准原文，黄底红字为不符合项，黄底橙字为不完整项，每条高亮条款下方附差异/缺失说明，可直接选中复制粘贴至邮件发送客户。", 9, color="5D6D7E")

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
            if st in ("FAIL", "PARTIAL"):
                nst, label, gap, suggested = _issue_note(x)
                _append_note_para(doc, nst, label, gap, suggested)
        return

    raw_lines = full_text.split("\n")
    line_meta = []
    offset = 0
    for body in raw_lines:
        line_meta.append({"start": offset, "end": offset + len(body), "body": body, "notes": []})
        offset += len(body) + 1

    def _line_index_at(char_idx: int) -> int:
        for idx, lm in enumerate(line_meta):
            if char_idx <= lm["end"]:
                return idx
        return len(line_meta) - 1

    marks = [None] * len(full_text)
    matched = []
    unmatched = []
    for idx, x in enumerate(issues):
        st = _eff_status(x)
        span = _find_span(full_text, x.get("standard_text"))
        if span:
            matched.append((span, x, st, idx))
        else:
            unmatched.append(x)

    for st in ("PARTIAL", "FAIL"):  # FAIL 优先级高于 PARTIAL
        for span, _x, mst, _idx in matched:
            if mst != st:
                continue
            for k in range(span[0], span[1]):
                marks[k] = st

    matched.sort(key=lambda t: (t[0][0], t[3]))
    for span, x, _st, _idx in matched:
        end_line = _line_index_at(max(span[0], span[1] - 1))
        note = _issue_note(x)
        if note not in line_meta[end_line]["notes"]:
            line_meta[end_line]["notes"].append(note)

    for lm in line_meta:
        body = lm["body"]
        pos = lm["start"]
        notes = lm["notes"]
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(1 if notes else 2)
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
        for nst, label, gap, suggested in notes:
            _append_note_para(doc, nst, label, gap, suggested)

    if unmatched:
        _para(doc, "（以下不符合/不完整条款未能自动匹配到上方原文，附列于此：）", 9, True, "5D6D7E")
        for x in unmatched:
            st, label, gap, suggested = _issue_note(x)
            t = _ILLEGAL.sub("", (x.get("standard_text") or x.get("requirement_cn") or "").strip())
            clause_prefix = f"[{x['clause']}] " if x.get("clause") else ""
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(1)
            _font(p.add_run(f"{clause_prefix}{t}"), 9.5, True, STATUS_COLOR[st], WD_COLOR_INDEX.YELLOW)
            _append_note_para(doc, st, label, gap, suggested)


def _init_doc():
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
    return doc


def _append_record_body(doc, rec: dict, section_prefix: str = "", include_appendix: bool = True):
    def h(cn_num: str, sub_num: str, text: str):
        return f"{section_prefix}{sub_num} {text}" if section_prefix else f"{cn_num}、{text}"

    # 1. 抬头信息表
    _heading(doc, h("一", "1", "报告信息"))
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
        _heading(doc, h("二", "2", "模型原始输出（模型未按结构化格式返回，以下为原文）"))
        for line in (rec.get("raw") or "").splitlines():
            _para(doc, line, 9.5)
        return

    s, items = result["summary"], result["items"]
    reviewed = bool(result.get("reviewed"))
    counts = {k: sum(1 for x in items if _eff_status(x) == k) for k in ("PASS", "PARTIAL", "FAIL", "NA")}
    # 2. 汇总统计
    _heading(doc, h("二", "2", "核查结果汇总" + ("（人工复核后）" if reviewed else "")))
    hdrs = ["总条款数", "✅ 符合", "⚠️ 不完整", "❌ 不符合", "➖ 不适用"] if reviewed else ["总条款数", "✅ 已包含", "⚠️ 部分包含/存疑", "❌ 未包含", "➖ 待确认适用性"]
    t = _table(doc, hdrs, [5.2] * 5)
    c = _add_row(t)
    for cell, val, color in zip(c, [len(items), counts["PASS"], counts["PARTIAL"], counts["FAIL"], counts["NA"]],
                                ["1F3864", "1E8449", "B7950B", "C0392B", "5D6D7E"]):
        _write(cell, val, 14, True, color, center=True)
    _fix_widths(t)
    if s.get("overall_comment"):
        _para(doc, "总体评述：" + s["overall_comment"], 10)
    inc = result.get("incremental")
    if isinstance(inc, dict) and inc.get("enabled"):
        _para(
            doc,
            f"⚡ 增量复核：已自动锁定沿用上一轮未改动已 PASS 条款 {inc.get('locked_count', 0)} 项（节省大模型重审），仅重审待整改/改动页波及条款 {inc.get('recheck_count', 0)} 项。页级差异：{inc.get('diff_summary') or ''}",
            9, color="1E40AF",
        )

    # 2.2 红旗风险警示（如开启且检出）
    red_flags = result.get("red_flags") or []
    if red_flags:
        _heading(doc, h("二（附）", "2（附）", f"红旗风险警示（共 {len(red_flags)} 项 · 低标高宣/前后矛盾/危险机翻）"))
        t = _table(doc, ["序号", "风险类别", "级别", "页码定位", "风险标题", "说明与原文摘录"],
                   [1.0, 3.6, 1.8, 2.6, 4.5, 12.5])
        for i, rf in enumerate(red_flags, 1):
            c = _add_row(t)
            sev = (rf.get("severity") or "MEDIUM").upper()
            _write(c[0], i, center=True)
            _write(c[1], rf.get("category"), 8.5, True, "C0392B")
            _write(c[2], "高危" if sev == "HIGH" else "提示", 8.5, True, "C0392B" if sev == "HIGH" else "B7950B", center=True)
            _write(c[3], rf.get("location"), 8.5, center=True)
            _write(c[4], rf.get("title"), 9, True)
            desc = " / ".join(filter(None, [rf.get("detail"), f"原文：{rf.get('quote')}" if rf.get("quote") else ""]))
            _write(c[5], desc, 8.5)
            for cell in c:
                _shade(cell, "FADBD8" if sev == "HIGH" else "FCF3CF")
        _fix_widths(t)

    # 2.5 整改复查对比（如本次为复查）
    rc = result.get("recheck")
    if isinstance(rc, dict):
        rects = rc.get("rectifications") or []
        others = rc.get("other_changes") or []
        _heading(doc, h("二（续）", "2（续）", f"整改复查异同对比（共追踪 {len(rects)} 项待整改项）"))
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
    _heading(doc, h("三", "3", f"表一：不符合与不完整项整改清单（共 {len(issues)} 项）"))
    if issues:
        has_suggested = any((x.get("suggested_copy") or "").strip() for x in issues)
        if has_suggested:
            t = _table(doc, ["序号", "条款号", "标准原文", "要求简述", "判定", "缺失点说明", "推荐合规英文参考措辞"],
                       [1.0, 1.8, 5.8, 3.2, 2.2, 5.4, 6.6])
        else:
            t = _table(doc, ["序号", "条款号", "标准原文", "要求简述", "判定", "缺失点说明"],
                       [1.2, 2.2, 8.5, 4.3, 2.8, 7.0])
        for i, x in enumerate(issues, 1):
            c = _add_row(t)
            st = _eff_status(x)
            fail = st == "FAIL"
            _write(c[0], i, center=True)
            _write(c[1], x["clause"])
            _write(c[2], x["standard_text"], 8.5)
            _write(c[3], x["requirement_cn"])
            _status_cell(c[4], st, manual=reviewed)
            _write(c[5], x["gap_analysis"], highlight=WD_COLOR_INDEX.YELLOW if fail else None)
            if has_suggested:
                _write(c[6], x.get("suggested_copy") or "-", 8.5, color="1E40AF")
            for cell in c:
                _shade(cell, ROW_FILL[st])
        _fix_widths(t)
    else:
        _para(doc, "无不符合或不完整项。", 10, True, "1E8449")

    # 4. 表二：全量对照
    _heading(doc, h("四", "4", f"表二：全量条款逐条核查对照表（共 {len(items)} 项）"))
    t = _table(doc, ["序号", "条款号", "要求简述", "AI判定", "人工判定", "定位", "文件原文摘录", "差异/缺失说明"],
               [1.0, 1.8, 3.6, 2.2, 2.2, 2.8, 5.6, 6.8])
    for i, x in enumerate(items, 1):
        c = _add_row(t)
        st = _eff_status(x)
        _write(c[0], i, center=True)
        _write(c[1], x["clause"])
        _write(c[2], x["requirement_cn"])
        if x.get("inherited_from_prev"):
            _write(c[3], "🔒 沿用上轮\nPASS", 8.5, True, "1E8449", center=True)
        else:
            _status_cell(c[3], x["status"])
        _status_cell(c[4], st, manual=True)
        _write(c[5], x["location"])
        _write(c[6], x["manual_quote"], 8.5)
        gap_txt = x["gap_analysis"]
        if x.get("inherited_from_prev"):
            reason = x.get("lock_reason") or "上轮已通过且原页未改动"
            gap_txt = f"【{reason}】{gap_txt}" if gap_txt else f"【{reason}】"
        _write(c[7], gap_txt, highlight=WD_COLOR_INDEX.YELLOW if st == "FAIL" else None)
        if st in ROW_FILL:
            for cell in c:
                _shade(cell, ROW_FILL[st])
        elif x.get("inherited_from_prev"):
            for cell in c:
                _shade(cell, "EAFAF1")
    _fix_widths(t)

    # 5. 表三：拼写与语法检查（开启时）
    if has_spell:
        lang_issues = result.get("language_issues") or []
        _heading(doc, h("五", "5", f"表三：拼写与语法检查清单（共 {len(lang_issues)} 处）"))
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
    if include_appendix:
        _append_highlighted_standard(doc, rec, items)


def build_report(rec: dict) -> bytes:
    doc = _init_doc()
    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _font(title.add_run(f"产品{'说明书' if rec['category'] == 'manual' else '标签'}标准合规核查报告"), 18, True, TITLE_COLOR)

    _append_record_body(doc, rec, section_prefix="", include_appendix=True)

    doc.add_paragraph()
    _para(doc, "注：本报告由 AI 辅助生成，核查结论须由测试工程师结合标准原文及实物复核确认后方可使用。", 9, color="7F8C8D")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def build_order_report(order: dict, manual_rec: dict | None = None, label_rec: dict | None = None) -> bytes:
    parts = [(cat, name, rec) for cat, name, rec in (
        ("manual", "产品说明书", manual_rec),
        ("label", "产品标签", label_rec),
    ) if rec]
    if not parts:
        raise ValueError("该单号暂无可导出的核查记录")

    doc = _init_doc()
    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_text = "产品说明书与标签标准合规综合核查报告" if len(parts) == 2 else f"{parts[0][1]}标准合规核查报告"
    _font(title.add_run(title_text), 18, True, TITLE_COLOR)

    # 总览一：单号基本信息
    _heading(doc, "一、单号综合信息")
    project = (order.get("project") or "").strip() or next((r.get("project") for _, _, r in parts if r.get("project")), "未填写")
    scope_text = "；".join(
        f"{name}（第 {r.get('round') or 1} 轮 · {'整改复查' if r.get('parent_id') else '初次核查'}）"
        for _, name, r in parts
    )
    std_text = "\n".join(f"{name}：{r.get('standard_name') or '未填写'}" for _, name, r in parts)
    info = [
        ("单号", order.get("order_no") or "未填写"),
        ("样品型号 / 项目名称", project),
        ("备注", (order.get("note") or "").strip() or "无"),
        ("包含核查范围", scope_text),
        ("依据标准", std_text),
        ("报告导出时间", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
    ]
    t = _table(doc, ["项目", "内容"], [6, 20])
    for k, v in info:
        c = _add_row(t)
        _write(c[0], k, 10, True)
        _shade(c[0], LABEL_FILL)
        _write(c[1], v, 10)
    _fix_widths(t)

    # 总览二：综合核查结果汇总
    _heading(doc, "二、综合核查结果汇总")
    t = _table(doc, ["核查类别", "轮次 / 复核状态", "总条款数", "✅ 符合", "⚠️ 不完整", "❌ 不符合", "➖ 不适用"],
               [3.6, 5.4, 3.0, 3.5, 3.5, 3.5, 3.5])
    totals = {"total": 0, "PASS": 0, "PARTIAL": 0, "FAIL": 0, "NA": 0}
    for _cat, name, rec in parts:
        c = _add_row(t)
        res = rec.get("result")
        rno = rec.get("round") or 1
        _write(c[0], name, 9.5, True)
        if res and isinstance(res.get("items"), list):
            items = res["items"]
            reviewed = bool(res.get("reviewed"))
            counts = {k: sum(1 for x in items if _eff_status(x) == k) for k in ("PASS", "PARTIAL", "FAIL", "NA")}
            totals["total"] += len(items)
            for k in ("PASS", "PARTIAL", "FAIL", "NA"):
                totals[k] += counts[k]
            _write(c[1], f"第 {rno} 轮 · {'已人工复核' if reviewed else 'AI 初判（待复核）'}", 9, center=True)
            for cell, val, color in zip(c[2:], [len(items), counts["PASS"], counts["PARTIAL"], counts["FAIL"], counts["NA"]],
                                        ["1F3864", "1E8449", "B7950B", "C0392B", "5D6D7E"]):
                _write(cell, val, 11, True, color, center=True)
        else:
            _write(c[1], f"第 {rno} 轮 · 非结构化输出", 9, color="B7950B", center=True)
            for cell in c[2:]:
                _write(cell, "-", 9.5, color="5D6D7E", center=True)
    if len(parts) > 1:
        c = _add_row(t)
        _write(c[0], "合计", 9.5, True, TITLE_COLOR)
        _write(c[1], "说明书 + 标签", 9, True, TITLE_COLOR, center=True)
        for cell, val, color in zip(c[2:], [totals["total"], totals["PASS"], totals["PARTIAL"], totals["FAIL"], totals["NA"]],
                                    ["1F3864", "1E8449", "B7950B", "C0392B", "5D6D7E"]):
            _write(cell, val, 11, True, color, center=True)
        for cell in c:
            _shade(cell, LABEL_FILL)
    _fix_widths(t)

    # 各部分详细核查内容
    cn_parts = ["一", "二"]
    for idx, (_cat, name, rec) in enumerate(parts, 1):
        doc.add_page_break()
        _heading(doc, f"第{cn_parts[idx - 1]}部分：{name}合规核查（第 {rec.get('round') or 1} 轮）", 15)
        _append_record_body(doc, rec, section_prefix=f"{idx}.", include_appendix=False)

    # 合并附录：纯文字标准原文（高亮缺失/不完整项并附差异说明）
    structured_parts = [(name, rec) for _, name, rec in parts if rec.get("result") and isinstance(rec["result"].get("items"), list)]
    if structured_parts:
        doc.add_page_break()
        _heading(doc, "附录：邮件通知用标准原文要求（缺失/不完整项已高亮并附差异说明，可直接复制粘贴发邮件）", 14)
        for idx, (name, rec) in enumerate(structured_parts, 1):
            sub_title = f"附录 {idx}：{name}标准原文（{rec.get('standard_name') or ''} · 第 {rec.get('round') or 1} 轮）"
            _append_highlighted_standard(doc, rec, rec["result"]["items"], title=sub_title, show_desc=(idx == 1))

    doc.add_paragraph()
    _para(doc, "注：本报告由 AI 辅助生成，核查结论须由测试工程师结合标准原文及实物复核确认后方可使用。", 9, color="7F8C8D")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _clean_fname(s) -> str:
    return re.sub(r'[\\/:*?"<>|\s]+', "_", str(s or "")).strip("_")[:60]


def report_filename(rec: dict) -> str:
    date = (rec.get("created_at") or datetime.now().strftime("%Y-%m-%d"))[:10].replace("-", "")
    parts = ["合规核查报告"]
    if rec.get("order_no"):
        parts.append(_clean_fname(rec["order_no"]))
        if (rec.get("round") or 1) > 1:
            parts.append(f"第{rec['round']}轮复查")
    parts.append(_clean_fname(rec.get("project")) or "未命名样品")
    parts.append(_clean_fname(rec.get("standard_name")))
    parts.append(date)
    return "_".join(filter(None, parts)) + ".docx"


def order_report_filename(order: dict, manual_rec: dict | None = None, label_rec: dict | None = None) -> str:
    date = datetime.now().strftime("%Y%m%d")
    prefix = "综合合规核查报告" if (manual_rec and label_rec) else "合规核查报告"
    project = (order.get("project") or "").strip() or (manual_rec or label_rec or {}).get("project") or "未命名样品"
    parts = [prefix, _clean_fname(order.get("order_no")), _clean_fname(project)]
    tags = []
    if manual_rec:
        tags.append(f"说明书R{manual_rec.get('round') or 1}")
    if label_rec:
        tags.append(f"标签R{label_rec.get('round') or 1}")
    if tags:
        parts.append("+".join(tags))
    parts.append(date)
    return "_".join(filter(None, parts)) + ".docx"


CONSISTENCY_LABEL = {"CONFLICT": "🔴 冲突", "PARTIAL": "🟡 缺失/单方", "MATCH": "🟢 一致", "NA": "⚪ 均未提及"}
CONSISTENCY_COLOR = {"CONFLICT": "C0392B", "PARTIAL": "B7950B", "MATCH": "1E8449", "NA": "5D6D7E"}
CONSISTENCY_FILL = {"CONFLICT": "FADBD8", "PARTIAL": "FCF3CF", "MATCH": "EAFAF1"}
CARRIER_ROLE_LABEL = {
    "manual": "说明书",
    "label": "铭牌/警告标签",
    "packaging": "彩盒/外箱展开图",
    "spec": "测试申请单/规格表",
}


def build_consistency_report(audit: dict) -> bytes:
    """生成跨载体一致性稽核摘要 Word 报告。"""
    doc = _init_doc()
    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _font(title.add_run("跨载体参数一致性稽核报告"), 18, True, TITLE_COLOR)

    carriers = audit.get("carriers") or []
    result = audit.get("result") or {}
    summary = result.get("summary") or {}
    rows = result.get("rows") or []

    _heading(doc, "一、稽核任务信息")
    carrier_lines = "\n".join(
        f"{CARRIER_ROLE_LABEL.get(c.get('role'), c.get('role'))}：{c.get('file_name') or c.get('name') or '（人工补充文本）'}"
        + ("（含人工补充文本）" if c.get("has_manual_text") else "")
        for c in carriers
    )
    info = [
        ("单号", audit.get("order_no") or "未填写"),
        ("样品型号 / 项目名称", audit.get("project") or "未填写"),
        ("参比载体", carrier_lines or "无"),
        ("自定义增补维度", "、".join(audit.get("custom_fields") or []) or "无"),
        ("稽核时间", audit.get("created_at") or datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        ("使用模型 / 模式", f"{audit.get('model') or ''}（{'视觉识图' if audit.get('mode') == 'vision' else '纯文本'}）"),
    ]
    t = _table(doc, ["项目", "内容"], [6, 20])
    for k, v in info:
        c = _add_row(t)
        _write(c[0], k, 10, True)
        _shade(c[0], LABEL_FILL)
        _write(c[1], v, 10)
    _fix_widths(t)

    _heading(doc, "二、一致性汇总")
    t = _table(doc, ["总维度数", "🔴 冲突", "🟡 缺失/仅单方", "🟢 一致", "⚪ 均未提及"], [5.2] * 5)
    c = _add_row(t)
    vals = [
        len(rows),
        sum(1 for r in rows if r.get("status") == "CONFLICT"),
        sum(1 for r in rows if r.get("status") == "PARTIAL"),
        sum(1 for r in rows if r.get("status") == "MATCH"),
        sum(1 for r in rows if r.get("status") == "NA"),
    ]
    for cell, val, color in zip(c, vals, ["1F3864", "C0392B", "B7950B", "1E8449", "5D6D7E"]):
        _write(cell, val, 14, True, color, center=True)
    _fix_widths(t)
    if summary.get("overall_comment"):
        _para(doc, "总体评述：" + summary["overall_comment"], 10)

    _heading(doc, "三、跨载体参数对齐矩阵")
    if rows:
        t = _table(doc, ["序号", "比对维度", "状态", "各载体抽取参数与原文位置", "比对分析与统一建议"],
                   [1.0, 4.2, 2.8, 10.2, 7.8])
        for i, r in enumerate(rows, 1):
            c = _add_row(t)
            st = r.get("status") or "NA"
            _write(c[0], i, center=True)
            _write(c[1], r.get("dimension"), 9, True)
            _write(c[2], CONSISTENCY_LABEL.get(st, st), 9, True, CONSISTENCY_COLOR.get(st), center=True)
            val_lines = []
            for v in (r.get("values") or []):
                rl = CARRIER_ROLE_LABEL.get(v.get("role"), v.get("role") or "载体")
                fn = f"({v.get('file_name')})" if v.get("file_name") else ""
                loc = f" [{v.get('location')}]" if v.get("location") else ""
                q = f"\n  原文：{v.get('quote')}" if v.get("quote") else ""
                val_lines.append(f"• {rl}{fn}{loc}：{v.get('value') or '未提及'}{q}")
            _write(c[3], "\n".join(val_lines) or "无明细", 8.5)
            _write(c[4], r.get("analysis"), 8.5)
            if st in CONSISTENCY_FILL:
                for cell in c:
                    _shade(cell, CONSISTENCY_FILL[st])
        _fix_widths(t)
    else:
        _para(doc, "未生成结构化对照行。", 10, color="5D6D7E")

    doc.add_paragraph()
    _para(doc, "注：本报告由 AI 辅助生成，涉及数值换算与冲突结论请测试工程师结合原文件及实物复核确认。", 9, color="7F8C8D")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def consistency_report_filename(audit: dict) -> str:
    date = (audit.get("created_at") or datetime.now().strftime("%Y-%m-%d"))[:10].replace("-", "")
    parts = ["跨载体一致性稽核报告"]
    if audit.get("order_no"):
        parts.append(_clean_fname(audit["order_no"]))
    parts.append(_clean_fname(audit.get("project")) or "未命名样品")
    parts.append(date)
    return "_".join(filter(None, parts)) + ".docx"


VISUAL_DIM_LABEL = {
    "nameplate": "铭牌/警告贴纸实图识读",
    "pictogram": "必备安全象形图核查",
    "mark_geometry": "法规标志几何外观初筛",
    "figure_ref": "图文编号一致性核查",
}
VISUAL_STATUS_LABEL = {
    "PASS": "✅ 符合",
    "FAIL": "❌ 缺失/不符",
    "WARNING": "⚠️ 风险提示",
    "MANUAL_VERIFY": "📏 需人工实测",
}
VISUAL_STATUS_COLOR = {
    "PASS": "1E8449",
    "FAIL": "C0392B",
    "WARNING": "B7950B",
    "MANUAL_VERIFY": "1E40AF",
}
VISUAL_STATUS_FILL = {
    "FAIL": "FADBD8",
    "WARNING": "FCF3CF",
    "MANUAL_VERIFY": "DBEAFE",
    "PASS": "EAFAF1",
}


def build_visual_report(audit: dict) -> bytes:
    """生成 VLM 专项视觉审图记录 Word 报告。"""
    doc = _init_doc()
    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _font(title.add_run("VLM 专项视觉合规审图记录"), 18, True, TITLE_COLOR)

    files = audit.get("files") or []
    dims = audit.get("dimensions") or []
    result = audit.get("result") or {}
    summary = result.get("summary") or {}
    findings = result.get("findings") or []

    _heading(doc, "一、审图任务信息")
    info = [
        ("单号", audit.get("order_no") or "未填写"),
        ("样品型号 / 项目名称", audit.get("project") or "未填写"),
        ("审图文件", "\n".join(f.get("name", "") + (f"（页码：{f.get('range')}）" if f.get("range") else "") for f in files) or "无"),
        ("核查维度", "、".join(VISUAL_DIM_LABEL.get(d, d) for d in dims) or "全部 4 项"),
        ("审图时间", audit.get("created_at") or datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        ("使用模型", f"{audit.get('model') or ''}（{audit.get('config_name') or ''}）"),
    ]
    t = _table(doc, ["项目", "内容"], [6, 20])
    for k, v in info:
        c = _add_row(t)
        _write(c[0], k, 10, True)
        _shade(c[0], LABEL_FILL)
        _write(c[1], v, 10)
    _fix_widths(t)

    _heading(doc, "二、视觉核查汇总")
    t = _table(doc, ["总检查项", "✅ 符合", "❌ 缺失/不符", "⚠️ 风险提示", "📏 需人工实测"], [5.2] * 5)
    c = _add_row(t)
    vals = [
        len(findings),
        sum(1 for x in findings if x.get("status") == "PASS"),
        sum(1 for x in findings if x.get("status") == "FAIL"),
        sum(1 for x in findings if x.get("status") == "WARNING"),
        sum(1 for x in findings if x.get("status") == "MANUAL_VERIFY"),
    ]
    for cell, val, color in zip(c, vals, ["1F3864", "1E8449", "C0392B", "B7950B", "1E40AF"]):
        _write(cell, val, 14, True, color, center=True)
    _fix_widths(t)
    if summary.get("overall_comment"):
        _para(doc, "总体评述：" + summary["overall_comment"], 10)

    _heading(doc, "三、视觉审图发现明细")
    if findings:
        t = _table(doc, ["序号", "核查维度", "检查项", "判定", "位置", "视觉观察与物理尺寸提示", "整改/复核建议"],
                   [1.0, 3.2, 3.5, 2.5, 2.6, 7.6, 5.6])
        for i, f in enumerate(findings, 1):
            c = _add_row(t)
            st = f.get("status") or "WARNING"
            _write(c[0], i, center=True)
            _write(c[1], VISUAL_DIM_LABEL.get(f.get("dimension"), f.get("dimension")), 8.5, True)
            _write(c[2], f.get("item"), 8.5, True)
            _write(c[3], VISUAL_STATUS_LABEL.get(st, st), 8.5, True, VISUAL_STATUS_COLOR.get(st), center=True)
            _write(c[4], f.get("location"), 8.5)
            detail = f.get("detail") or ""
            if f.get("physical_size_note"):
                detail = (detail + "\n" + f["physical_size_note"]).strip()
            _write(c[5], detail, 8.5)
            _write(c[6], f.get("suggestion"), 8.5)
            if st in VISUAL_STATUS_FILL:
                for cell in c:
                    _shade(cell, VISUAL_STATUS_FILL[st])
        _fix_widths(t)
    else:
        _para(doc, "未生成结构化视觉审图发现项。", 10, color="5D6D7E")

    doc.add_paragraph()
    _para(doc, "注：⚠️ 无物理标尺照片严禁估算毫米级尺寸，凡涉及 CE 高度 ≥ 5 mm、字高 ≥ 2.4 mm 等硬性物理尺寸要求均须由工程师使用实物卡尺或矢量源文件复核确认。", 9, color="7F8C8D")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def visual_report_filename(audit: dict) -> str:
    date = (audit.get("created_at") or datetime.now().strftime("%Y-%m-%d"))[:10].replace("-", "")
    parts = ["VLM视觉审图记录"]
    if audit.get("order_no"):
        parts.append(_clean_fname(audit["order_no"]))
    parts.append(_clean_fname(audit.get("project")) or "未命名样品")
    parts.append(date)
    return "_".join(filter(None, parts)) + ".docx"


