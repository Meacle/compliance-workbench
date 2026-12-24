"""文件解析：PDF(PyMuPDF) / Word(python-docx) / Excel(openpyxl) / 图片(Pillow)。"""
import base64
import difflib
import io
import re
from collections import Counter
from pathlib import Path

import pymupdf as fitz  # PyMuPDF（新版推荐的导入名）
import openpyxl
from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph
from PIL import Image, ImageDraw

IMG_EXT = {".png", ".jpg", ".jpeg", ".webp"}
ALLOWED_EXT = IMG_EXT | {".pdf", ".docx", ".xlsx"}
DPI, MAX_SIDE, QUALITY = 150, 1600, 85


def kind_of(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in IMG_EXT:
        return "image"
    return ext.lstrip(".")  # pdf / docx / xlsx


def parse_page_range(text, total):
    """'1-25' / '5, 8-15' -> 排序后的 1 基页码列表；留空 = 全部页。"""
    text = (text or "").strip()
    if not text:
        return list(range(1, total + 1))
    for a, b in (("，", ","), ("、", ","), ("；", ","), (";", ","), ("–", "-"), ("—", "-"), ("~", "-"), ("～", "-"), (" ", "")):
        text = text.replace(a, b)
    pages = set()
    for part in filter(None, text.split(",")):
        m = re.fullmatch(r"(\d+)(?:-(\d+))?", part)
        if not m:
            raise ValueError(f"页码格式无法识别：“{part}”，请使用如 1-25 或 5,8-15 的格式")
        a, b = int(m[1]), int(m[2] or m[1])
        a, b = min(a, b), max(a, b)
        if a < 1 or b > total:
            raise ValueError(f"页码“{part}”超出范围（该 PDF 共 {total} 页）")
        pages.update(range(a, b + 1))
    return sorted(pages)


def to_jpeg_b64(img: Image.Image) -> str:
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        bg = Image.new("RGB", img.size, "white")
        bg.paste(img, mask=img.split()[-1])
        img = bg
    elif img.mode != "RGB":
        img = img.convert("RGB")
    img.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=QUALITY, optimize=True)
    return base64.b64encode(buf.getvalue()).decode()


def blob_to_b64(data: bytes):
    try:
        with Image.open(io.BytesIO(data)) as im:
            im.load()
            return to_jpeg_b64(im)
    except Exception:
        return None  # EMF/WMF 等 Pillow 不支持的内嵌图，跳过


def open_pdf(path):
    doc = fitz.open(path)
    if doc.needs_pass:
        doc.close()
        raise ValueError("PDF 已加密，请先解除密码保护后再上传")
    return doc


def pdf_images(path, pages):
    out = []
    with open_pdf(path) as d:
        for p in pages:
            pix = d[p - 1].get_pixmap(dpi=DPI, alpha=False)
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            out.append((p, to_jpeg_b64(img)))
    return out


def pdf_text(path, pages):
    parts = []
    with open_pdf(path) as d:
        for p in pages:
            t = d[p - 1].get_text().strip() or "（本页无可提取文本，可能为扫描图片，建议使用视觉识图模式）"
            parts.append(f"=== 第 {p} 页 ===\n{t}")
    return "\n\n".join(parts)


def docx_extract(path):
    doc = Document(path)
    lines = []
    for el in doc.element.body.iterchildren():
        tag = el.tag.split("}")[-1]
        if tag == "p":
            t = Paragraph(el, doc).text.strip()
            if t:
                lines.append(t)
        elif tag == "tbl":
            for row in Table(el, doc).rows:
                cells = []
                for c in row.cells:
                    t = c.text.strip().replace("\n", " ")
                    if not cells or cells[-1] != t:  # 合并单元格会重复出现
                        cells.append(t)
                lines.append(" | ".join(cells))
    images = [r.target_part.blob for r in doc.part.rels.values() if not r.is_external and "image" in r.reltype]
    return "\n".join(lines), images


def xlsx_extract(path):
    wb = openpyxl.load_workbook(path, data_only=True)
    lines, images = [], []
    try:
        for ws in wb.worksheets:
            lines.append(f"=== 工作表：{ws.title} ===")
            for row in ws.iter_rows(values_only=True):
                vals = [str(v).strip() for v in row if v is not None and str(v).strip()]
                if vals:
                    lines.append(" | ".join(vals))
            for im in getattr(ws, "_images", []):
                try:
                    images.append(im._data())
                except Exception:
                    pass
    finally:
        wb.close()
    return "\n".join(lines), images


_EU_STOPWORDS = {
    "EN": {
        "the", "and", "for", "with", "that", "this", "from", "are", "not", "before",
        "must", "shall", "should", "warning", "use", "only", "do", "your", "when", "can",
        "will", "have", "may", "read", "instructions", "manual", "safety", "maximum",
    },
    "DE": {
        "und", "der", "die", "das", "ist", "mit", "für", "nicht", "sie", "von", "auf",
        "ein", "eine", "den", "dem", "des", "zu", "bei", "vor", "nur", "nach", "oder",
        "werden", "wird", "bitte", "achtung", "warnung", "anleitung", "lesen", "über",
    },
    "FR": {
        "les", "des", "est", "une", "pour", "dans", "sur", "pas", "avec", "plus", "vous",
        "par", "qui", "que", "aux", "son", "ses", "cette", "cet", "sont", "ne", "ou",
        "être", "avant", "lire", "notice", "attention", "avertissement", "sans", "tout",
    },
    "ES": {
        "los", "las", "del", "una", "por", "para", "con", "que", "como", "más", "sus",
        "este", "esta", "pero", "sin", "antes", "usar", "solo", "sobre", "entre", "puede",
        "debe", "leer", "instrucciones", "advertencia", "precaución", "peligro", "manual",
    },
    "IT": {
        "gli", "delle", "della", "degli", "nel", "nella", "che", "per", "con", "non",
        "una", "sono", "come", "più", "prima", "solo", "senza", "può", "deve", "questo",
        "questa", "leggere", "istruzioni", "avvertenza", "attenzione", "pericolo", "uso",
    },
    "NL": {
        "het", "een", "van", "dat", "niet", "zijn", "voor", "met", "maar", "aan", "door",
        "over", "onder", "geen", "alleen", "voor", "u", "uw", "gebruik", "lees", "deze",
        "dit", "kan", "moet", "worden", "waarschuwing", "let", "op", "handleiding",
    },
    "PL": {
        "jest", "nie", "oraz", "przez", "dla", "lub", "przy", "przed", "tylko", "może",
        "należy", "tego", "tej", "tych", "które", "który", "się", "aby", "jako", "podczas",
        "instrukcja", "uwaga", "ostrzeżenie", "użytkowania", "proszę", "zawsze",
    },
    "PT": {
        "dos", "das", "uma", "por", "para", "com", "que", "não", "mais", "como", "pela",
        "pelo", "esta", "este", "sem", "antes", "usar", "apenas", "sobre", "entre", "pode",
        "deve", "ler", "instruções", "aviso", "atenção", "perigo", "manual", "uso",
    },
}

_SIGNAL_WORD_RE = re.compile(r"\b(WARNING|DANGER|CAUTION|NOTICE)\b|警告|危险|注意", re.I)
_CAP_HEIGHT_MM_FACTOR = 0.71 * 0.3528  # 1 pt = 0.3528 mm; 大写字高经验系数 0.71


def _format_page_ranges(pages: list[int]) -> str:
    if not pages:
        return ""
    s = sorted(set(pages))
    parts = []
    start = prev = s[0]
    for p in s[1:]:
        if p == prev + 1:
            prev = p
        else:
            parts.append(f"{start}-{prev}" if start != prev else str(start))
            start = prev = p
    parts.append(f"{start}-{prev}" if start != prev else str(start))
    return ", ".join(parts)


def detect_page_language(text: str) -> str:
    """轻量级零外部依赖单页语种识别。"""
    t = (text or "").strip()
    compact = re.sub(r"\s+", "", t)
    if len(compact) < 15:
        return "IMG/UNKNOWN"

    # 统计非拉丁文字字符数
    zh = len(re.findall(r"[\u4e00-\u9fff]", compact))
    ja = len(re.findall(r"[\u3040-\u30ff]", compact))
    ko = len(re.findall(r"[\uac00-\ud7af]", compact))
    ru = len(re.findall(r"[\u0400-\u04ff]", compact))

    if ja >= 5:
        return "JA"
    if ko >= 5:
        return "KO"
    if ru >= 8:
        return "RU"
    if zh >= 8 and zh / max(1, len(compact)) >= 0.08:
        return "ZH"

    words = re.findall(r"[a-zA-ZÀ-ÿąęćłńóśźżĄĘĆŁŃÓŚŹŻ]{2,}", t.lower())
    if len(words) < 4:
        return "IMG/UNKNOWN"

    scores = {}
    for lang, sw in _EU_STOPWORDS.items():
        score = sum(1 for w in words if w in sw)
        if score > 0:
            scores[lang] = score

    # 特殊变音字符加权辅助区分德/法/西/意/波/葡
    if re.search(r"[äöüß]", t.lower()):
        scores["DE"] = scores.get("DE", 0) + 2
    if re.search(r"[œçàâêîôûéèëïù]", t.lower()):
        scores["FR"] = scores.get("FR", 0) + 1.5
    if re.search(r"[ñ¿¡]", t.lower()):
        scores["ES"] = scores.get("ES", 0) + 3
    if re.search(r"[ąćęłńóśźż]", t.lower()):
        scores["PL"] = scores.get("PL", 0) + 3
    if re.search(r"[ãõ]", t.lower()):
        scores["PT"] = scores.get("PT", 0) + 3

    if not scores:
        return "EN" if sum(1 for w in words if w.isascii()) / len(words) > 0.8 else "IMG/UNKNOWN"

    best_lang, best_score = max(scores.items(), key=lambda kv: kv[1])
    if best_score < 2 and len(words) < 12:
        return "EN" if sum(1 for w in words if w.isascii()) / len(words) > 0.9 else "IMG/UNKNOWN"
    return best_lang


def detect_pdf_page_languages(pdf_path) -> dict:
    """按页识别 PDF 语种，返回每页主语种、按语种聚合页码区间及连续区间段。"""
    pages_info = []
    by_lang: dict[str, list[int]] = {}
    segments = []

    with open_pdf(pdf_path) as d:
        total = d.page_count
        for i in range(total):
            pno = i + 1
            lang = detect_page_language(d[i].get_text())
            pages_info.append({"page": pno, "lang": lang})
            by_lang.setdefault(lang, []).append(pno)
            if segments and segments[-1]["lang"] == lang:
                segments[-1]["pages"].append(pno)
            else:
                segments.append({"lang": lang, "pages": [pno]})

    for seg in segments:
        seg["range"] = _format_page_ranges(seg["pages"])
        seg["count"] = len(seg["pages"])

    summary = [
        {"lang": lang, "pages": plist, "range": _format_page_ranges(plist), "count": len(plist)}
        for lang, plist in by_lang.items()
    ]
    return {"total_pages": total, "pages": pages_info, "summary": summary, "segments": segments}


def extract_pdf_page_typography(page, page_no: int) -> str:
    """提取 PyMuPDF 矢量排版特征（字号 pt / 估算物理字高 mm / 加粗 / 警示词位置）。

    对无矢量文字层的纯扫描页明确输出 SCAN_PAGE 警示，绝不捏造字号。
    """
    try:
        info = page.get_text("dict")
    except Exception:
        return "[SCAN_PAGE: 无矢量字号信息，物理字高需人工卡尺复核]"

    page_h = float(page.rect.height or 1.0)
    sizes: list[float] = []
    bold_count = 0
    total_spans = 0
    signals: list[str] = []
    seen_sig: set[tuple[str, str]] = set()

    for block in info.get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                txt = (span.get("text") or "").strip()
                if not txt:
                    continue
                size_pt = round(float(span.get("size") or 0.0), 1)
                if size_pt <= 0:
                    continue
                flags = int(span.get("flags") or 0)
                font_name = str(span.get("font") or "")
                is_bold = bool(flags & 16) or any(k in font_name.lower() for k in ("bold", "black", "heavy", "semibold"))
                sizes.append(size_pt)
                total_spans += 1
                if is_bold:
                    bold_count += 1

                if _SIGNAL_WORD_RE.search(txt):
                    bbox = span.get("bbox") or (0, 0, 0, 0)
                    y_ratio = (float(bbox[1]) + float(bbox[3])) / 2.0 / page_h
                    pos = "顶部" if y_ratio < 0.30 else ("底部" if y_ratio > 0.72 else "中部")
                    if page_no == 1:
                        pos = f"首页/封面-{pos}"
                    match = _SIGNAL_WORD_RE.search(txt).group(0).upper()
                    sig_key = (match, pos)
                    if sig_key not in seen_sig and len(signals) < 6:
                        seen_sig.add(sig_key)
                        est_mm = round(size_pt * _CAP_HEIGHT_MM_FACTOR, 2)
                        b_str = "加粗" if is_bold else "常规"
                        signals.append(f"{match}({pos}, {size_pt}pt≈{est_mm}mm, {b_str})")

    if total_spans == 0 or not sizes:
        return "[SCAN_PAGE: 无矢量字号信息，物理字高需人工卡尺复核]"

    max_pt = max(sizes)
    common_pt = Counter(sizes).most_common(1)[0][0]
    max_mm = round(max_pt * _CAP_HEIGHT_MM_FACTOR, 2)
    common_mm = round(common_pt * _CAP_HEIGHT_MM_FACTOR, 2)
    parts = [
        f"常见字号 {common_pt}pt(≈{common_mm}mm)",
        f"最大字号 {max_pt}pt(≈{max_mm}mm)",
        f"加粗片段 {bold_count}/{total_spans}",
    ]
    if page_no == 1:
        parts.append("首页/封面")
    if signals:
        parts.append("警示词: " + "; ".join(signals))
    return "[TYPOGRAPHY(矢量估算): " + " | ".join(parts) + "]"


def _find_highlight_rects(page, query_str: str) -> list:
    """在 PDF 页面上搜索证据短语坐标；整句未命中时降级拆取 4~8 词核心子串匹配。"""
    raw = (query_str or "").strip()
    if not raw:
        return []
    phrases = [p.strip() for p in re.split(r"\s*\|\|\s*|\r?\n+", raw) if p.strip()]
    rects = []
    seen = set()

    def _add_rects(found):
        for r in found:
            key = (round(r.x0, 1), round(r.y0, 1), round(r.x1, 1), round(r.y1, 1))
            if key not in seen:
                seen.add(key)
                rects.append(r)

    for ph in phrases:
        clean = re.sub(r"\s+", " ", ph).strip(" \"'“”‘’.,;:")
        if len(clean) < 3:
            continue
        hits = page.search_for(clean)
        if hits:
            _add_rects(hits)
            continue
        # 降级：拆取 4~8 词核心子串匹配
        words = clean.split()
        if len(words) >= 4:
            matched_sub = False
            for win in (6, 4):
                if len(words) < win:
                    continue
                step = max(1, win // 2)
                for i in range(0, len(words) - win + 1, step):
                    sub = " ".join(words[i:i + win])
                    sub_hits = page.search_for(sub)
                    if sub_hits:
                        _add_rects(sub_hits)
                        matched_sub = True
                if matched_sub:
                    break
        elif len(clean) >= 6:
            # 针对中文或无空格长串，取前/中段尝试
            for sub in (clean[:16], clean[:10]):
                sub_hits = page.search_for(sub)
                if sub_hits:
                    _add_rects(sub_hits)
                    break
    return rects


def file_info(path: Path) -> dict:
    """上传后立即返回的信息：类型、PDF 总页数、PDF 语种摘要、Word/Excel 内嵌图片数。"""
    kind = kind_of(path)
    if kind == "pdf":
        lang_info = detect_pdf_page_languages(path)
        return {
            "type": "pdf",
            "pages": lang_info["total_pages"],
            "images": 0,
            "languages": lang_info["summary"],
            "language_segments": lang_info["segments"],
        }
    if kind == "image":
        with Image.open(path) as im:
            im.verify()
        return {"type": "image", "pages": 1, "images": 1}
    _, imgs = docx_extract(path) if kind == "docx" else xlsx_extract(path)
    return {"type": kind, "pages": 0, "images": len(imgs)}


def render_pdf_page(path: Path, page_no: int, dpi: int = 160, highlight_query: str = "") -> bytes:
    """按需将 PDF 指定页码（1 基）渲染为高清 PNG 字节流；支持 highlight_query 红框高亮定位。"""
    dpi = max(72, min(int(dpi or 160), 300))
    scale = dpi / 72.0
    with open_pdf(path) as d:
        if page_no < 1 or page_no > d.page_count:
            raise ValueError(f"页码 {page_no} 超出范围（该 PDF 共 {d.page_count} 页）")
        page = d[page_no - 1]
        pix = page.get_pixmap(dpi=dpi, alpha=False)
        if not (highlight_query or "").strip():
            return pix.tobytes("png")

        rects = _find_highlight_rects(page, highlight_query)
        if not rects:
            return pix.tobytes("png")

        base_img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples).convert("RGBA")
        overlay = Image.new("RGBA", base_img.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        pad = max(2, int(round(2.5 * scale / 2.2)))
        border_w = max(2, int(round(dpi / 60)))
        for r in rects:
            x0 = max(0, int(round(r.x0 * scale)) - pad)
            y0 = max(0, int(round(r.y0 * scale)) - pad)
            x1 = min(base_img.width - 1, int(round(r.x1 * scale)) + pad)
            y1 = min(base_img.height - 1, int(round(r.y1 * scale)) + pad)
            draw.rectangle([x0, y0, x1, y1], fill=(239, 68, 68, 56), outline=(220, 38, 38, 235), width=border_w)
        out = Image.alpha_composite(base_img, overlay).convert("RGB")
        buf = io.BytesIO()
        out.save(buf, "PNG", optimize=True)
        return buf.getvalue()


def slice_page_batches(pages: list[int], batch_size: int = 5, overlap: int = 1) -> list[list[int]]:
    """将长页码列表切分为每批 4~6 页的批次，相邻批次保留 1 页重叠防跨页截断。"""
    if not pages:
        return []
    batch_size = max(2, int(batch_size))
    overlap = max(0, min(int(overlap), batch_size - 1))
    if len(pages) <= batch_size + 1:
        return [list(pages)]
    step = batch_size - overlap
    batches = []
    idx = 0
    n = len(pages)
    while idx < n:
        chunk = pages[idx:idx + batch_size]
        batches.append(chunk)
        if idx + batch_size >= n:
            break
        idx += step
    return batches


def extract_page_cache(files: list[dict]) -> list[dict]:
    """按页码提取文档纯文本缓存（P.1, P.2...），供检查后“询问 AI”使用。"""
    cached = []
    for f in files:
        path, name, fid = Path(f["path"]), f["name"], f.get("id", "")
        kind = kind_of(path)
        if kind == "pdf":
            with open_pdf(path) as d:
                total = d.page_count
                pages = parse_page_range(f.get("range"), total)
                for p in pages:
                    t = d[p - 1].get_text().strip()
                    cached.append({
                        "file_id": fid, "file_name": name, "file_type": "pdf",
                        "page_no": p, "text": t or "（本页无可提取文本，可能为扫描页）",
                    })
        elif kind == "image":
            cached.append({
                "file_id": fid, "file_name": name, "file_type": "image",
                "page_no": 1, "text": f"（图片文件：{name}，无内嵌文本层）",
            })
        else:
            text, _ = docx_extract(path) if kind == "docx" else xlsx_extract(path)
            cached.append({
                "file_id": fid, "file_name": name, "file_type": kind,
                "page_no": 1, "text": text or "（无可提取文本）",
            })
    return cached


def build_content(files, vision: bool, on_progress=None):
    """files: [{path, name, range, pages?}] -> (OpenAI content parts, 图片张数, {文件名: 页码范围说明})"""
    parts, ranges = [], {}
    n_img = 0

    def add_text(t):
        parts.append({"type": "text", "text": t})

    def add_img(label, b64):
        nonlocal n_img
        n_img += 1
        add_text(f"【图片 {n_img}】来源：{label}")
        parts.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})

    # 计算总步骤用于进度回报
    total_units = 0
    file_pages = []
    for f in files:
        path = Path(f["path"])
        kind = kind_of(path)
        if kind == "pdf":
            with open_pdf(path) as d:
                total = d.page_count
            pages = f.get("pages") if f.get("pages") is not None else parse_page_range(f.get("range"), total)
            file_pages.append((kind, total, pages))
            total_units += len(pages)
        else:
            file_pages.append((kind, 1, [1]))
            total_units += 1

    done_units = 0
    for f, (kind, total, pages) in zip(files, file_pages):
        path, name = Path(f["path"]), f["name"]
        if kind == "pdf":
            ranges[name] = (f.get("range") or "").strip() or f"全部（1-{total}）"
            if vision:
                add_text(f"##### 文件：{name}（PDF，以下图片按 PDF 物理页码标注，并附矢量排版摘要）")
                with open_pdf(path) as d:
                    for p in pages:
                        done_units += 1
                        if on_progress:
                            on_progress(done_units, total_units, f"正在渲染第 {done_units} / {total_units} 页（{name} P.{p}）")
                        page = d[p - 1]
                        typo = extract_pdf_page_typography(page, p)
                        pix = page.get_pixmap(dpi=DPI, alpha=False)
                        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                        add_text(f"第 {p} 页排版：{typo}")
                        add_img(f"{name} 第 {p} 页（PDF 物理页码）", to_jpeg_b64(img))
            else:
                text_parts = []
                with open_pdf(path) as d:
                    for p in pages:
                        done_units += 1
                        if on_progress:
                            on_progress(done_units, total_units, f"正在提取第 {done_units} / {total_units} 页文本（{name} P.{p}）")
                        page = d[p - 1]
                        typo = extract_pdf_page_typography(page, p)
                        t = page.get_text().strip() or "（本页无可提取文本，可能为扫描图片，建议使用视觉识图模式）"
                        text_parts.append(f"=== 第 {p} 页 ===\n{typo}\n{t}")
                add_text(f"##### 文件：{name}（PDF，按物理页码标注）\n" + "\n\n".join(text_parts))
        elif kind == "image":
            done_units += 1
            if on_progress:
                on_progress(done_units, total_units, f"正在读取图片 {name}（{done_units}/{total_units}）")
            if vision:
                with Image.open(path) as im:
                    add_img(f"图片文件 {name}", to_jpeg_b64(im))
            else:
                add_text(f"##### 文件：{name}（图片文件：纯文本模式下无法读取其内容）")
        else:
            done_units += 1
            if on_progress:
                on_progress(done_units, total_units, f"正在提取文档 {name}（{done_units}/{total_units}）")
            text, imgs = docx_extract(path) if kind == "docx" else xlsx_extract(path)
            add_text(f"##### 文件：{name}\n{text or '（无可提取文本）'}")
            if vision:
                for i, blob in enumerate(imgs, 1):
                    b64 = blob_to_b64(blob)
                    if b64:
                        add_img(f"{name} 内嵌图片 {i}", b64)
    return parts, n_img, ranges


def _norm_diff_text(text: str) -> str:
    """标准化页面文本用于差异比对（忽略多余空白、全角空格、页眉换行抖动）。"""
    t = str(text or "").replace("\u3000", " ").replace("\u00a0", " ")
    t = re.sub(r"（本页无可提取文本[^）]*）", "", t)
    t = re.sub(r"\s+", " ", t).strip().lower()
    return t


def diff_pdf_pages(old_pages: list[dict], new_pages: list[dict], sim_threshold: float = 0.985) -> dict:
    """对新旧版本文档按页码做标准化文本差异比对。

    返回 changed_pages / unchanged_pages / added_pages / removed_pages / page_diffs / summary。
    """
    old_map: dict[int, str] = {}
    for p in old_pages or []:
        pno = int(p.get("page_no") or p.get("page") or 1)
        old_map[pno] = (old_map.get(pno, "") + "\n" + str(p.get("text") or "")).strip()

    new_map: dict[int, str] = {}
    for p in new_pages or []:
        pno = int(p.get("page_no") or p.get("page") or 1)
        new_map[pno] = (new_map.get(pno, "") + "\n" + str(p.get("text") or "")).strip()

    all_nums = sorted(set(old_map) | set(new_map))
    changed_pages: list[int] = []
    unchanged_pages: list[int] = []
    added_pages: list[int] = []
    removed_pages: list[int] = []
    page_diffs: list[dict] = []

    for pno in all_nums:
        in_old = pno in old_map
        in_new = pno in new_map
        if in_new and not in_old:
            added_pages.append(pno)
            changed_pages.append(pno)
            page_diffs.append({"page_no": pno, "similarity": 0.0, "status": "added"})
            continue
        if in_old and not in_new:
            removed_pages.append(pno)
            page_diffs.append({"page_no": pno, "similarity": 0.0, "status": "removed"})
            continue
        norm_old = _norm_diff_text(old_map[pno])
        norm_new = _norm_diff_text(new_map[pno])
        if norm_old == norm_new:
            if not norm_new:
                # 双方均无文字层（如纯扫描页），保守视为可能已变动以免漏检
                changed_pages.append(pno)
                page_diffs.append({"page_no": pno, "similarity": 0.0, "status": "scan_unknown"})
            else:
                unchanged_pages.append(pno)
                page_diffs.append({"page_no": pno, "similarity": 1.0, "status": "unchanged"})
            continue
        sim = difflib.SequenceMatcher(None, norm_old, norm_new).ratio()
        if sim >= sim_threshold:
            unchanged_pages.append(pno)
            page_diffs.append({"page_no": pno, "similarity": round(sim, 4), "status": "unchanged"})
        else:
            changed_pages.append(pno)
            page_diffs.append({"page_no": pno, "similarity": round(sim, 4), "status": "changed"})

    parts = []
    if changed_pages:
        parts.append(f"改动/新增 {len(changed_pages)} 页（第 {_format_page_ranges(changed_pages)} 页）")
    else:
        parts.append("无实质改动页")
    if unchanged_pages:
        parts.append(f"未改动 {len(unchanged_pages)} 页")
    if removed_pages:
        parts.append(f"移除 {len(removed_pages)} 页（第 {_format_page_ranges(removed_pages)} 页）")
    return {
        "changed_pages": changed_pages,
        "unchanged_pages": unchanged_pages,
        "added_pages": added_pages,
        "removed_pages": removed_pages,
        "page_diffs": page_diffs,
        "summary": "，".join(parts),
    }


def extract_profile_sample_text(files: list[dict], max_pages: int = 6, max_chars: int = 16000) -> str:
    """快速抽取封面、目录及前几页规格表文本，用于低成本产品配置智能画像。"""
    chunks = []
    used = 0
    for f in files:
        path = Path(f["path"])
        name = f["name"]
        kind = kind_of(path)
        if kind == "pdf":
            with open_pdf(path) as d:
                total = d.page_count
                pages = parse_page_range(f.get("range"), total) if f.get("range") else list(range(1, total + 1))
                picked = pages[:max_pages]
                chunks.append(f"##### 文件：{name}（共 {total} 页，抽取前 {len(picked)} 页：P.{picked[0]}~P.{picked[-1]}）")
                for p in picked:
                    t = d[p - 1].get_text().strip() or "（本页无矢量文本，可能为封面图片或扫描页）"
                    seg = f"--- [P.{p}] ---\n{t}"
                    if used + len(seg) > max_chars:
                        chunks.append(seg[: max(0, max_chars - used)])
                        used = max_chars
                        break
                    chunks.append(seg)
                    used += len(seg)
        elif kind in ("docx", "xlsx"):
            text, _ = docx_extract(path) if kind == "docx" else xlsx_extract(path)
            seg = f"##### 文件：{name}\n{(text or '')[:max_chars - used]}"
            chunks.append(seg)
            used += len(seg)
        if used >= max_chars:
            break
    return "\n\n".join(chunks)


def _to_highres_jpeg_b64(img: Image.Image, max_side: int = 2048, quality: int = 92) -> str:
    if img.mode in ("RGBA", "LA", "P"):
        bg = Image.new("RGB", img.size, (255, 255, 255))
        if img.mode == "P":
            img = img.convert("RGBA")
        mask = img.split()[-1] if img.mode in ("RGBA", "LA") else None
        bg.paste(img, mask=mask)
        img = bg
    elif img.mode != "RGB":
        img = img.convert("RGB")
    w, h = img.size
    if max(w, h) > max_side:
        scale = max_side / float(max(w, h))
        img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def build_highres_visual_parts(
    files: list[dict], dpi: int = 190, max_side: int = 2048, max_pages: int = 8
) -> tuple[list[dict], int]:
    """VLM 专项视觉审图高清载荷构建（180~200 DPI，长边 <= 2048px，单次最多 8 页）。"""
    dpi = max(120, min(220, int(dpi)))
    parts: list[dict] = []
    n_img = 0
    total_visual_units = 0

    for f in files:
        path = Path(f["path"])
        name = f["name"]
        kind = kind_of(path)
        if kind == "pdf":
            with open_pdf(path) as d:
                total = d.page_count
                pages = parse_page_range(f.get("range"), total) if f.get("range") else list(range(1, total + 1))
                total_visual_units += len(pages)
                if total_visual_units > max_pages:
                    raise ValueError(f"VLM 高清视觉审图单次最多支持 {max_pages} 页/张图（当前选择 {total_visual_units} 页），请缩小 PDF 页码范围")
                for p in pages:
                    page = d[p - 1]
                    pix = page.get_pixmap(dpi=dpi, alpha=False)
                    im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                    b64 = _to_highres_jpeg_b64(im, max_side=max_side)
                    n_img += 1
                    txt = (page.get_text() or "").strip()
                    note = f"【高清图片 {n_img}】来源：{name} 第 {p} 页（{dpi} DPI 高清渲染）"
                    if txt:
                        note += f"\n（同页矢量参考文字，供核对图文编号：\n{txt[:2500]}\n）"
                    parts.append({"type": "text", "text": note})
                    parts.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
        elif kind == "image":
            total_visual_units += 1
            if total_visual_units > max_pages:
                raise ValueError(f"VLM 高清视觉审图单次最多支持 {max_pages} 页/张图（当前选择 {total_visual_units}）")
            with Image.open(path) as im:
                b64 = _to_highres_jpeg_b64(im, max_side=max_side)
            n_img += 1
            parts.append({"type": "text", "text": f"【高清图片 {n_img}】来源：铭牌/贴纸图片 {name}"})
            parts.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
        else:
            raise ValueError(f"VLM 视觉审图仅支持图片（PNG/JPG/WEBP）或 PDF 文件，不支持：{name}")
    if n_img == 0:
        raise ValueError("未读取到可用于视觉审图的图片或 PDF 页面")
    return parts, n_img


MANUAL_LABEL_CLAUSE_RE = re.compile(
    r"(marking|label|instruction|manual|warning|caution|packaging|identification|user\s+information"
    r"|标志|标签|铭牌|说明书|使用说明|警示|警告|包装)",
    re.I,
)


def _pick_first(d: dict, keys: tuple[str, ...], default=""):
    for k in keys:
        if k in d and d[k] is not None and str(d[k]).strip() != "":
            return d[k]
    return default


def _validate_zip_member_safe(name: str):
    """严格校验 ZIP 成员名，拦截任何 Zip-Slip 路径穿越攻击。"""
    norm = name.replace("\\", "/")
    if norm.startswith("/") or re.match(r"^[A-Za-z]:", norm):
        raise ValueError(f"快照包包含绝对路径，已拒绝解析（疑似 Zip-Slip）：{name}")
    parts = norm.split("/")
    if ".." in parts:
        raise ValueError(f"快照包包含非法上级目录引用（疑似 Zip-Slip）：{name}")


def parse_8001_snapshot_bytes(filename: str, raw_bytes: bytes) -> dict:
    """宽容解析 8001 (standard-diff-workbench v2.4.0) 导出的 .zip 快照包或 .json 清单。

    仅读取 manifest.json，不落盘大体积 PDF，并严格拦截 Zip-Slip 路径穿越。
    """
    import json
    import zipfile

    ext = Path(filename or "").suffix.lower()
    source_format = "json"
    if ext == ".zip":
        source_format = "zip"
        try:
            zf = zipfile.ZipFile(io.BytesIO(raw_bytes))
        except Exception as e:
            raise ValueError(f"无法打开 ZIP 快照包：{e}")
        with zf:
            manifest_name = None
            for info in zf.infolist():
                _validate_zip_member_safe(info.filename)
                norm = info.filename.replace("\\", "/")
                if norm.startswith("__MACOSX/") or info.is_dir():
                    continue
                if norm == "manifest.json" or (norm.count("/") == 1 and norm.endswith("/manifest.json")):
                    if manifest_name is None or len(norm) < len(manifest_name):
                        manifest_name = info.filename
            if not manifest_name:
                raise ValueError("ZIP 快照包内未找到 manifest.json 清单文件")
            manifest_raw = zf.read(manifest_name).decode("utf-8-sig")
    elif ext == ".json":
        manifest_raw = raw_bytes.decode("utf-8-sig")
    else:
        raise ValueError("仅支持上传 8001 导出的 .zip 快照包或 .json 清单文件")

    try:
        manifest = json.loads(manifest_raw)
    except Exception as e:
        raise ValueError(f"manifest.json 不是合法的 JSON：{e}")
    if not isinstance(manifest, dict):
        raise ValueError("manifest.json 根节点必须是 JSON 对象")

    docs_raw = manifest.get("library_documents")
    if not isinstance(docs_raw, list):
        docs_raw = manifest.get("documents")
    if not isinstance(docs_raw, list):
        docs_raw = []

    flat_clauses_raw = manifest.get("library_clauses")
    if not isinstance(flat_clauses_raw, list):
        flat_clauses_raw = manifest.get("clauses")
    if not isinstance(flat_clauses_raw, list):
        flat_clauses_raw = []

    flat_notes_raw = manifest.get("clause_notes")
    if not isinstance(flat_notes_raw, list):
        flat_notes_raw = manifest.get("notes")
    if not isinstance(flat_notes_raw, list):
        flat_notes_raw = []

    # 按条款归组批注
    notes_by_clause_id: dict[str, list[dict]] = {}
    notes_by_doc_clause: dict[tuple[str, str], list[dict]] = {}
    for n in flat_notes_raw:
        if not isinstance(n, dict):
            continue
        txt = str(_pick_first(n, ("content", "text", "note", "comment"), "")).strip()
        if not txt:
            continue
        ntype = str(_pick_first(n, ("note_type", "type", "category"), "批注")).strip()
        item = {"type": ntype, "content": txt}
        cid = _pick_first(n, ("clause_id", "library_clause_id"), "")
        if cid != "":
            notes_by_clause_id.setdefault(str(cid), []).append(item)
        did = _pick_first(n, ("document_id", "doc_id", "standard_id"), "")
        cno = str(_pick_first(n, ("clause_no", "number", "no"), "")).strip()
        if did != "" and cno:
            notes_by_doc_clause.setdefault((str(did), cno.lower()), []).append(item)

    def _norm_clause(c: dict, doc_id_str: str) -> dict | None:
        if not isinstance(c, dict):
            return None
        cno = str(_pick_first(c, ("clause_no", "number", "no"), "")).strip()
        title = str(_pick_first(c, ("clause_title", "title", "heading"), "")).strip()
        content = str(_pick_first(c, ("content", "text", "body"), "")).strip()
        if not (cno or title or content):
            return None
        raw_cid = str(_pick_first(c, ("id", "clause_id"), ""))
        c_notes = []
        inline_notes = c.get("clause_notes") if isinstance(c.get("clause_notes"), list) else (
            c.get("notes") if isinstance(c.get("notes"), list) else []
        )
        for n in inline_notes:
            if isinstance(n, dict):
                nt = str(_pick_first(n, ("content", "text", "note", "comment"), "")).strip()
                if nt:
                    c_notes.append({"type": str(_pick_first(n, ("note_type", "type", "category"), "批注")).strip(), "content": nt})
            elif isinstance(n, str) and n.strip():
                c_notes.append({"type": "批注", "content": n.strip()})
        if raw_cid and raw_cid in notes_by_clause_id:
            c_notes.extend(notes_by_clause_id[raw_cid])
        if doc_id_str and cno and (doc_id_str, cno.lower()) in notes_by_doc_clause:
            c_notes.extend(notes_by_doc_clause[(doc_id_str, cno.lower())])
        # 去重
        seen_n = set()
        dedup_notes = []
        for n in c_notes:
            k = (n["type"], n["content"])
            if k not in seen_n:
                seen_n.add(k)
                dedup_notes.append(n)
        auto_sel = bool(MANUAL_LABEL_CLAUSE_RE.search(f"{cno} {title} {content}"))
        return {
            "clause_key": f"{doc_id_str}:{raw_cid or cno or title}",
            "clause_no": cno,
            "title": title,
            "content": content,
            "auto_selected": auto_sel,
            "notes": dedup_notes,
        }

    # 若未提供文档列表但有扁平条款列表，自动兜底归为一个默认文档
    if not docs_raw and flat_clauses_raw:
        docs_raw = [{"id": "default", "standard_code": str(_pick_first(manifest, ("standard_code", "code"), "IMPORTED")), "version_label": str(_pick_first(manifest, ("version_label", "version"), "")), "is_default": True}]

    documents = []
    for idx, d in enumerate(docs_raw):
        if not isinstance(d, dict):
            continue
        doc_id = str(_pick_first(d, ("id", "document_id", "doc_id"), f"doc-{idx}"))
        code = str(_pick_first(d, ("standard_code", "code", "name"), f"STANDARD-{idx + 1}")).strip()
        ver = str(_pick_first(d, ("version_label", "version"), "")).strip()
        display_name = f"{code}:{ver}" if ver and ver not in code else code
        is_default = bool(d.get("is_default") or d.get("is_latest") or d.get("default"))

        doc_notes_raw = d.get("clause_notes") if isinstance(d.get("clause_notes"), list) else (
            d.get("notes") if isinstance(d.get("notes"), list) else []
        )
        for n in doc_notes_raw:
            if not isinstance(n, dict):
                continue
            txt = str(_pick_first(n, ("content", "text", "note", "comment"), "")).strip()
            if not txt:
                continue
            ntype = str(_pick_first(n, ("note_type", "type", "category"), "批注")).strip()
            item = {"type": ntype, "content": txt}
            cid = _pick_first(n, ("clause_id", "library_clause_id"), "")
            if cid != "":
                notes_by_clause_id.setdefault(str(cid), []).append(item)
            cno_n = str(_pick_first(n, ("clause_no", "number", "no"), "")).strip()
            if cno_n:
                notes_by_doc_clause.setdefault((doc_id, cno_n.lower()), []).append(item)

        inline_clauses = d.get("library_clauses") if isinstance(d.get("library_clauses"), list) else (
            d.get("clauses") if isinstance(d.get("clauses"), list) else []
        )
        matched_clauses = []
        for c in inline_clauses:
            nc = _norm_clause(c, doc_id)
            if nc:
                matched_clauses.append(nc)
        if not matched_clauses and flat_clauses_raw:
            for c in flat_clauses_raw:
                if not isinstance(c, dict):
                    continue
                ref_id = str(_pick_first(c, ("document_id", "doc_id", "library_document_id", "standard_id"), ""))
                ref_code = str(_pick_first(c, ("standard_code", "code"), "")).strip()
                if (ref_id and ref_id == doc_id) or (not ref_id and ref_code and ref_code.lower() == code.lower()) or (len(docs_raw) == 1 and not ref_id):
                    nc = _norm_clause(c, doc_id)
                    if nc:
                        matched_clauses.append(nc)

        documents.append({
            "doc_key": doc_id,
            "standard_code": code,
            "version_label": ver,
            "display_name": display_name,
            "is_default": is_default,
            "total_clauses": len(matched_clauses),
            "auto_selected_count": sum(1 for x in matched_clauses if x["auto_selected"]),
            "clauses": matched_clauses,
        })

    if not documents:
        raise ValueError("快照清单中未找到可用的标准文档（library_documents / documents 为空）")
    return {"source_format": source_format, "documents": documents}


def format_imported_8001_clauses(clauses: list[dict], include_notes: bool = True) -> str:
    """将筛选后的 8001 条款与可选批注格式化为 8000 标准库原文文本。"""
    blocks = []
    for c in clauses or []:
        cno = str(c.get("clause_no") or "").strip()
        title = str(c.get("title") or "").strip()
        content = str(c.get("content") or "").strip()
        head = " ".join(filter(None, [cno, title])).strip()
        parts = []
        if head:
            parts.append(head)
        if content:
            parts.append(content)
        if include_notes and c.get("notes"):
            note_lines = []
            for n in c["notes"]:
                if isinstance(n, dict) and str(n.get("content") or "").strip():
                    nt = str(n.get("type") or "批注").strip()
                    note_lines.append(f"  - [{nt}] {str(n['content']).strip()}")
            if note_lines:
                parts.append("【8001 实验室批注】\n" + "\n".join(note_lines))
        if parts:
            blocks.append("\n".join(parts))
    return "\n\n".join(blocks)



