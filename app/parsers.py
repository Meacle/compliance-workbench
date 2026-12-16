"""文件解析：PDF(PyMuPDF) / Word(python-docx) / Excel(openpyxl) / 图片(Pillow)。"""
import base64
import io
import re
from pathlib import Path

import pymupdf as fitz  # PyMuPDF（新版推荐的导入名）
import openpyxl
from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph
from PIL import Image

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


def file_info(path: Path) -> dict:
    """上传后立即返回的信息：类型、PDF 总页数、Word/Excel 内嵌图片数。"""
    kind = kind_of(path)
    if kind == "pdf":
        with open_pdf(path) as d:
            return {"type": "pdf", "pages": d.page_count, "images": 0}
    if kind == "image":
        with Image.open(path) as im:
            im.verify()
        return {"type": "image", "pages": 1, "images": 1}
    _, imgs = docx_extract(path) if kind == "docx" else xlsx_extract(path)
    return {"type": kind, "pages": 0, "images": len(imgs)}


def render_pdf_page(path: Path, page_no: int, dpi: int = 160) -> bytes:
    """按需将 PDF 指定页码（1 基）渲染为高清 PNG 字节流，供前端原页预览抽屉使用。"""
    dpi = max(72, min(int(dpi or 160), 300))
    with open_pdf(path) as d:
        if page_no < 1 or page_no > d.page_count:
            raise ValueError(f"页码 {page_no} 超出范围（该 PDF 共 {d.page_count} 页）")
        pix = d[page_no - 1].get_pixmap(dpi=dpi, alpha=False)
        return pix.tobytes("png")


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
                add_text(f"##### 文件：{name}（PDF，以下图片按 PDF 物理页码标注）")
                with open_pdf(path) as d:
                    for p in pages:
                        done_units += 1
                        if on_progress:
                            on_progress(done_units, total_units, f"正在渲染第 {done_units} / {total_units} 页（{name} P.{p}）")
                        pix = d[p - 1].get_pixmap(dpi=DPI, alpha=False)
                        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                        add_img(f"{name} 第 {p} 页（PDF 物理页码）", to_jpeg_b64(img))
            else:
                text_parts = []
                with open_pdf(path) as d:
                    for p in pages:
                        done_units += 1
                        if on_progress:
                            on_progress(done_units, total_units, f"正在提取第 {done_units} / {total_units} 页文本（{name} P.{p}）")
                        t = d[p - 1].get_text().strip() or "（本页无可提取文本，可能为扫描图片，建议使用视觉识图模式）"
                        text_parts.append(f"=== 第 {p} 页 ===\n{t}")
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

