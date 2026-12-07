"""FastAPI 入口：API 路由 + 托管前端静态页面。"""
import json
import os
import re
import shutil
import threading
import time
import uuid
import webbrowser
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote

import openai
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import __version__, db, llm, parsers, prompts, report

STATIC_DIR = db.BASE_DIR / "static"
CATS = {"manual": "说明书", "label": "标签"}
UPLOAD_KEEP_DAYS = 7


def _cleanup_uploads():
    cutoff = time.time() - UPLOAD_KEEP_DAYS * 86400
    for d in db.UPLOAD_DIR.iterdir():
        if d.is_dir() and d.stat().st_mtime < cutoff:
            shutil.rmtree(d, ignore_errors=True)


@asynccontextmanager
async def lifespan(_app):
    db.init()
    _cleanup_uploads()
    url = os.environ.get("OPEN_BROWSER")
    if url:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    yield


app = FastAPI(title="轻工产品说明书与标签标准合规检查工作台", version=__version__, lifespan=lifespan)


@app.exception_handler(Exception)
async def _any_error(_req: Request, exc: Exception):
    return JSONResponse(status_code=500, content={"detail": f"服务器内部错误：{exc}"})


def _check_cat(cat):
    if cat not in CATS:
        raise HTTPException(400, "类别必须是 manual（说明书）或 label（标签）")


# ---------------- API 配置 ----------------

class ConfigIn(BaseModel):
    name: str
    base_url: str
    api_key: str = ""


class ModelIn(BaseModel):
    model: str


def _mask(k):
    return f"{k[:4]}****{k[-4:]}" if len(k) > 10 else ("****" if k else "")


def _cfg_out(r):
    r = dict(r)
    r["models"] = json.loads(r["models"] or "[]")
    r["api_key_masked"] = _mask(r.pop("api_key") or "")
    r["is_active"] = bool(r["is_active"])
    return r


def _get_cfg(cid):
    r = db.one("SELECT * FROM api_configs WHERE id=?", (cid,))
    if not r:
        raise HTTPException(404, "API 配置不存在")
    return r


@app.get("/api/configs")
def list_configs():
    return [_cfg_out(r) for r in db.query("SELECT * FROM api_configs ORDER BY id")]


@app.post("/api/configs")
def create_config(body: ConfigIn):
    if not body.name.strip() or not body.base_url.strip():
        raise HTTPException(400, "配置名称和 Base URL 不能为空")
    has_active = db.one("SELECT 1 FROM api_configs WHERE is_active=1")
    cid = db.execute("INSERT INTO api_configs(name,base_url,api_key,is_active,created_at) VALUES(?,?,?,?,?)",
                     (body.name.strip(), body.base_url.strip(), body.api_key.strip(), 0 if has_active else 1, db.now()))
    return _cfg_out(_get_cfg(cid))


@app.put("/api/configs/{cid}")
def update_config(cid: int, body: ConfigIn):
    _get_cfg(cid)
    if not body.name.strip() or not body.base_url.strip():
        raise HTTPException(400, "配置名称和 Base URL 不能为空")
    db.execute("UPDATE api_configs SET name=?, base_url=? WHERE id=?", (body.name.strip(), body.base_url.strip(), cid))
    if body.api_key.strip():  # 留空表示不修改原 Key
        db.execute("UPDATE api_configs SET api_key=? WHERE id=?", (body.api_key.strip(), cid))
    return _cfg_out(_get_cfg(cid))


@app.delete("/api/configs/{cid}")
def delete_config(cid: int):
    was_active = _get_cfg(cid)["is_active"]
    db.execute("DELETE FROM api_configs WHERE id=?", (cid,))
    if was_active:
        db.execute("UPDATE api_configs SET is_active=1 WHERE id=(SELECT MIN(id) FROM api_configs)")
    return {"ok": True}


@app.post("/api/configs/{cid}/activate")
def activate_config(cid: int):
    _get_cfg(cid)
    db.execute("UPDATE api_configs SET is_active=(id=?)", (cid,))
    return {"ok": True}


@app.post("/api/configs/{cid}/models")
def refresh_models(cid: int):
    cfg = _get_cfg(cid)
    try:
        models = llm.list_models(cfg)
    except Exception as e:
        raise HTTPException(502, "获取模型列表失败：" + llm.friendly_error(e))
    db.execute("UPDATE api_configs SET models=? WHERE id=?", (json.dumps(models, ensure_ascii=False), cid))
    return models


@app.post("/api/configs/{cid}/test")
def test_config(cid: int):
    return llm.test_connection(_get_cfg(cid))


@app.put("/api/configs/{cid}/model")
def set_model(cid: int, body: ModelIn):
    _get_cfg(cid)
    db.execute("UPDATE api_configs SET model=? WHERE id=?", (body.model.strip(), cid))
    return {"ok": True}


# ---------------- 标准库 ----------------

class StandardIn(BaseModel):
    code: str
    category: str
    content: str
    note: str = ""


def _get_std(sid):
    r = db.one("SELECT * FROM standards WHERE id=?", (sid,))
    if not r:
        raise HTTPException(404, "标准不存在，可能已被删除")
    return r


def _validate_std(body):
    _check_cat(body.category)
    if not body.code.strip() or not body.content.strip():
        raise HTTPException(400, "标准名称/编号和条款原文不能为空")


@app.get("/api/standards")
def list_standards():
    return db.query("SELECT * FROM standards ORDER BY updated_at DESC, id DESC")


@app.post("/api/standards")
def create_standard(body: StandardIn):
    _validate_std(body)
    sid = db.execute("INSERT INTO standards(code,category,content,note,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                     (body.code.strip(), body.category, body.content, body.note, db.now(), db.now()))
    return _get_std(sid)


@app.put("/api/standards/{sid}")
def update_standard(sid: int, body: StandardIn):
    _get_std(sid)
    _validate_std(body)
    db.execute("UPDATE standards SET code=?,category=?,content=?,note=?,updated_at=? WHERE id=?",
               (body.code.strip(), body.category, body.content, body.note, db.now(), sid))
    return _get_std(sid)


@app.post("/api/standards/{sid}/copy")
def copy_standard(sid: int):
    s = _get_std(sid)
    new = db.execute("INSERT INTO standards(code,category,content,note,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                     (s["code"] + "（副本）", s["category"], s["content"], s["note"], db.now(), db.now()))
    return _get_std(new)


@app.delete("/api/standards/{sid}")
def delete_standard(sid: int):
    db.execute("DELETE FROM standards WHERE id=?", (sid,))
    return {"ok": True}


# ---------------- 提示词 ----------------

class PromptIn(BaseModel):
    content: str


@app.get("/api/prompts/{cat}")
def get_prompt(cat: str):
    _check_cat(cat)
    custom = db.one("SELECT 1 FROM prompts WHERE category=?", (cat,))
    return {"content": db.get_prompt(cat), "is_default": not custom}


@app.put("/api/prompts/{cat}")
def save_prompt(cat: str, body: PromptIn):
    _check_cat(cat)
    if not body.content.strip():
        raise HTTPException(400, "提示词不能为空")
    db.execute("INSERT OR REPLACE INTO prompts(category,content,updated_at) VALUES(?,?,?)", (cat, body.content, db.now()))
    return get_prompt(cat)


@app.post("/api/prompts/{cat}/reset")
def reset_prompt(cat: str):
    _check_cat(cat)
    db.execute("DELETE FROM prompts WHERE category=?", (cat,))
    return get_prompt(cat)


# ---------------- 上传与核查 ----------------

def _upload_path(fid: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}", fid or ""):
        raise HTTPException(400, "文件标识无效")
    d = db.UPLOAD_DIR / fid
    files = list(d.iterdir()) if d.is_dir() else []
    if not files:
        raise HTTPException(404, "上传的文件已过期或不存在，请重新上传")
    return files[0]


@app.post("/api/upload")
def upload(files: list[UploadFile] = File(...)):
    out = []
    for f in files:
        name = Path(f.filename or "file").name
        if Path(name).suffix.lower() not in parsers.ALLOWED_EXT:
            raise HTTPException(400, f"不支持的文件格式：{name}（仅支持 PDF、Word .docx、Excel .xlsx、PNG/JPG/WEBP 图片）")
        fid = uuid.uuid4().hex
        d = db.UPLOAD_DIR / fid
        d.mkdir(parents=True)
        path = d / name
        with open(path, "wb") as w:
            shutil.copyfileobj(f.file, w)
        try:
            info = parsers.file_info(path)
        except Exception as e:
            shutil.rmtree(d, ignore_errors=True)
            raise HTTPException(400, f"文件“{name}”无法解析，可能已损坏或格式不正确：{e}")
        out.append({"id": fid, "name": name, "size": path.stat().st_size, **info})
    return out


class FileSel(BaseModel):
    id: str
    range: str = ""


class CheckIn(BaseModel):
    category: str
    standard_id: int | None = None
    standard_ids: list[int] = []
    files: list[FileSel]
    mode: str = "vision"
    order_no: str
    project: str = ""
    spellcheck: bool = False
    parent_id: int | None = None


def _eff_status(item):
    return item.get("manual_status") or item["status"]


def _build_prev_context(prev: dict) -> str:
    res = prev.get("result") or {}
    items = res.get("items") or []
    fails = [x for x in items if _eff_status(x) in ("FAIL", "PARTIAL")]
    passed = [x for x in items if _eff_status(x) == "PASS"]
    lines = [
        f"# 上一轮核查对比基准（第 {prev.get('round') or 1} 轮，核查时间：{prev.get('created_at')}，文件：{'、'.join(prev.get('files') or [])}）",
        "## 一、上一轮通知客户整改的不符合（FAIL）/ 不完整（PARTIAL）项清单（本次必须逐条验证是否修改到位）：",
    ]
    if fails:
        for i, x in enumerate(fails, 1):
            st = _eff_status(x)
            lines.append(
                f"{i}. 条款 {x.get('clause')} | 上轮判定：{st}\n"
                f"   - 要求简述：{x.get('requirement_cn')}\n"
                f"   - 上轮指出缺失点：{x.get('gap_analysis')}\n"
                f"   - 上轮文件原文：{x.get('manual_quote') or '（未找到）'}\n"
                f"   - 标准原文：{x.get('standard_text')}"
            )
    else:
        lines.append("（上一轮无不符合或不完整项；请重点对比新版文件与上一轮的异同点，确认未误删原有合格内容。）")
    if passed:
        lines.append("\n## 二、上一轮已符合（PASS）条款摘要（供核查新版是否有误删或改动回归）：")
        for x in passed:
            lines.append(f"- {x.get('clause')}（{x.get('location')}）：{(x.get('manual_quote') or x.get('requirement_cn') or '')[:160]}")
    return "\n".join(lines)


def _hist_out(r):
    r = dict(r)
    r["result"] = json.loads(r["result"]) if r.get("result") else None
    r["files"] = json.loads(r["files"] or "[]")
    r["page_ranges"] = json.loads(r["page_ranges"] or "{}")
    sids = json.loads(r.get("standard_ids") or "[]")
    if not sids and r.get("standard_id"):
        sids = [r["standard_id"]]
    r["standard_ids"] = sids
    if not r.get("standard_content") and sids:
        stds = [db.one("SELECT code,content FROM standards WHERE id=?", (sid,)) for sid in sids]
        stds = [s for s in stds if s]
        if len(stds) == 1:
            r["standard_content"] = stds[0]["content"]
        elif len(stds) > 1:
            r["standard_content"] = "\n\n".join(f"=== 标准：{s['code']} ===\n{s['content'].strip()}" for s in stds)
        else:
            r["standard_content"] = ""
    return r


@app.post("/api/check")
def run_check(body: CheckIn):
    """同步函数：FastAPI 会放到线程池执行，长时间 LLM 调用不阻塞其他请求。"""
    _check_cat(body.category)
    order_no = (body.order_no or "").strip()
    if not order_no:
        raise HTTPException(400, "请输入单号（例如：CZHL2611019425SP）")
    cfg = db.one("SELECT * FROM api_configs WHERE is_active=1")
    if not cfg:
        raise HTTPException(400, "请先在【API 设置】中添加并启用一个 API 配置")
    if not cfg["model"]:
        raise HTTPException(400, "请先在页面顶部选择要使用的模型")
    sids = list(dict.fromkeys([sid for sid in (body.standard_ids or []) if sid] + ([body.standard_id] if body.standard_id else [])))
    if not sids:
        raise HTTPException(400, "请至少选择一个核查依据标准")
    stds = [_get_std(sid) for sid in sids]
    std_name = " + ".join(s["code"] for s in stds)
    std_content = (stds[0]["content"] if len(stds) == 1
                   else "\n\n".join(f"=== 标准：{s['code']} ===\n{s['content'].strip()}" for s in stds))
    if not body.files:
        raise HTTPException(400, "请先上传待核查文件")

    prev = None
    if body.parent_id is not None:
        prev = _get_hist(body.parent_id)
        if prev["category"] != body.category:
            raise HTTPException(400, "复查类别与基准记录不一致")
        if prev.get("order_no"):
            order_no = prev["order_no"]

    order_no = db.upsert_order(order_no, body.project)
    max_r = db.one("SELECT COALESCE(MAX(round), 0) AS r FROM history WHERE order_no=? COLLATE NOCASE AND category=?",
                   (order_no, body.category))
    round_no = (max_r["r"] if max_r else 0) + 1

    vision = body.mode != "text"
    files = [{"path": _upload_path(f.id), "name": _upload_path(f.id).name, "range": f.range} for f in body.files]

    try:
        parts, n_img, ranges = parsers.build_content(files, vision)
    except ValueError as e:
        raise HTTPException(400, str(e))

    prev_block = ("\n\n" + _build_prev_context(prev)) if prev else ""
    multi_hint = ("\n（注意：本次同时依据多个标准进行核查，请在每个条目的 clause 字段前注明所属标准号，例如“20957-1 5.16 j)”或“20957-6 6.1 a)”，以便清晰区分。）"
                  if len(stds) > 1 else "")
    header = (f"# 依据标准：{std_name}{multi_hint}\n\n## 标准条款原文（唯一核查依据）\n{std_content}{prev_block}\n\n"
              f"# {'客户整改后的新版' if prev else '待核查'}文件（{CATS[body.category]}，单号：{order_no}，第 {round_no} 轮）\n"
              f"共 {len(files)} 个文件：{'、'.join(f['name'] for f in files)}。" + (f"共发送图片 {n_img} 张。" if vision else ""))
    extra = []
    if prev:
        extra.append("重点逐条对比上一轮待整改项是否已修改到位并输出 recheck 字段")
    if body.spellcheck:
        extra.append("同时检查文档拼写与语法并输出 language_issues 字段")
    tail = "\n\n请严格依据上述标准原文逐条核查" + ("，" + "，".join(extra) if extra else "") + "，并只输出系统提示要求的 JSON。"
    if vision:
        content = [{"type": "text", "text": header}] + parts + [{"type": "text", "text": tail}]
    else:
        content = "\n\n".join([header] + [p["text"] for p in parts] + [tail])

    sys_prompt = db.get_prompt(body.category)
    if prev:
        sys_prompt += prompts.RECHECK_ADDON
    if body.spellcheck:
        sys_prompt += prompts.SPELLCHECK_ADDON
    t0 = time.time()
    try:
        raw = llm.chat(cfg, cfg["model"], sys_prompt, content)
    except openai.OpenAIError as e:
        raise HTTPException(502, llm.friendly_error(e))
    if not raw.strip():
        raise HTTPException(502, "模型返回了空内容，请更换模型或缩小页码范围后重试")
    result = llm.extract_json(raw)
    if result and body.spellcheck and "language_issues" not in result:
        result["language_issues"] = []
    if result and prev and "recheck" not in result:
        result["recheck"] = {"overall_diff": "模型未返回结构化整改对比摘要，请查看下方全量条款对照。", "rectifications": [], "other_changes": []}
    s = result["summary"] if result else {}
    proj = body.project.strip() or (prev.get("project") if prev else "")
    hid = db.execute(
        """INSERT INTO history(order_no,round,parent_id,project,category,standard_id,standard_ids,standard_name,standard_content,files,page_ranges,mode,model,config_name,
           result,raw,fail_count,partial_count,total,duration,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (order_no, round_no, prev["id"] if prev else None, proj, body.category, stds[0]["id"],
         json.dumps(sids), std_name, std_content,
         json.dumps([f["name"] for f in files], ensure_ascii=False), json.dumps(ranges, ensure_ascii=False),
         "vision" if vision else "text", cfg["model"], cfg["name"],
         json.dumps(result, ensure_ascii=False) if result else None, raw,
         s.get("fail", 0), s.get("partial", 0), s.get("total", 0), round(time.time() - t0, 1), db.now()))
    return _hist_out(db.one("SELECT * FROM history WHERE id=?", (hid,)))


# ---------------- 单号管理 ----------------

class OrderUpdateIn(BaseModel):
    project: str = ""
    note: str = ""


@app.get("/api/orders")
def list_orders(q: str = ""):
    like = f"%{q.strip()}%"
    orders = db.query(
        "SELECT * FROM orders WHERE order_no LIKE ? OR project LIKE ? OR note LIKE ? ORDER BY updated_at DESC, id DESC",
        (like, like, like))
    if not orders:
        return []
    recs = db.query(
        """SELECT id,order_no,round,parent_id,category,standard_id,standard_name,fail_count,partial_count,total,created_at,
           (result IS NULL) AS unstructured, (result LIKE '%"reviewed": true%') AS reviewed
           FROM history WHERE order_no != '' ORDER BY round DESC, id DESC""")
    by_order = {}
    for r in recs:
        key = (r["order_no"] or "").lower()
        by_order.setdefault(key, {"manual": [], "label": []})
        if r["category"] in ("manual", "label"):
            by_order[key][r["category"]].append(r)
    for o in orders:
        grp = by_order.get(o["order_no"].lower(), {"manual": [], "label": []})
        o["manual_count"] = len(grp["manual"])
        o["label_count"] = len(grp["label"])
        o["manual_latest"] = grp["manual"][0] if grp["manual"] else None
        o["label_latest"] = grp["label"][0] if grp["label"] else None
    return orders


@app.get("/api/orders/{order_no}")
def get_order(order_no: str):
    o = db.one("SELECT * FROM orders WHERE order_no=?", (order_no.strip(),))
    if not o:
        raise HTTPException(404, "单号不存在")
    recs = db.query(
        "SELECT * FROM history WHERE order_no=? COLLATE NOCASE ORDER BY round DESC, id DESC", (o["order_no"],))
    o["manual"] = [_hist_out(r) for r in recs if r["category"] == "manual"]
    o["label"] = [_hist_out(r) for r in recs if r["category"] == "label"]
    return o


@app.put("/api/orders/{order_no}")
def update_order(order_no: str, body: OrderUpdateIn):
    o = db.one("SELECT * FROM orders WHERE order_no=?", (order_no.strip(),))
    if not o:
        raise HTTPException(404, "单号不存在")
    db.execute("UPDATE orders SET project=?, note=?, updated_at=? WHERE id=?",
               (body.project.strip(), body.note.strip(), db.now(), o["id"]))
    return db.one("SELECT * FROM orders WHERE id=?", (o["id"],))


@app.delete("/api/orders/{order_no}")
def delete_order(order_no: str):
    o = db.one("SELECT * FROM orders WHERE order_no=?", (order_no.strip(),))
    if not o:
        raise HTTPException(404, "单号不存在")
    db.execute("DELETE FROM history WHERE order_no=? COLLATE NOCASE", (o["order_no"],))
    db.execute("DELETE FROM orders WHERE id=?", (o["id"],))
    return {"ok": True}


@app.get("/api/orders/{order_no}/export")
def export_order(order_no: str, manual_id: int | None = None, label_id: int | None = None):
    o = db.one("SELECT * FROM orders WHERE order_no=? COLLATE NOCASE", (order_no.strip(),))
    if not o:
        raise HTTPException(404, "单号不存在")
    recs = db.query(
        "SELECT * FROM history WHERE order_no=? COLLATE NOCASE ORDER BY round DESC, id DESC", (o["order_no"],))
    manuals = [_hist_out(r) for r in recs if r["category"] == "manual"]
    labels = [_hist_out(r) for r in recs if r["category"] == "label"]

    def _pick(pool, req_id, label_name):
        if req_id == 0:
            return None
        if req_id is not None:
            hit = next((r for r in pool if r["id"] == req_id), None)
            if not hit:
                raise HTTPException(404, f"该单号下未找到指定的{label_name}核查记录")
            return hit
        return pool[0] if pool else None

    manual_rec = _pick(manuals, manual_id, "说明书")
    label_rec = _pick(labels, label_id, "标签")
    if not manual_rec and not label_rec:
        raise HTTPException(400, "该单号暂无可导出的核查记录")

    data = report.build_order_report(o, manual_rec, label_rec)
    fname = quote(report.order_report_filename(o, manual_rec, label_rec))
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": f"attachment; filename=order_report.docx; filename*=UTF-8''{fname}"})


# ---------------- 历史记录 ----------------

@app.get("/api/history")
def list_history(q: str = ""):
    like = f"%{q.strip()}%"
    return db.query(
        """SELECT id,order_no,round,parent_id,project,category,standard_name,model,fail_count,partial_count,total,created_at,
           (result IS NULL) AS unstructured FROM history
           WHERE order_no LIKE ? OR project LIKE ? OR standard_name LIKE ? OR model LIKE ? OR files LIKE ?
           ORDER BY id DESC""", (like, like, like, like, like))


def _get_hist(hid):
    r = db.one("SELECT * FROM history WHERE id=?", (hid,))
    if not r:
        raise HTTPException(404, "历史记录不存在")
    return _hist_out(r)


@app.get("/api/history/{hid}")
def get_history(hid: int):
    return _get_hist(hid)


@app.delete("/api/history/{hid}")
def delete_history(hid: int):
    db.execute("DELETE FROM history WHERE id=?", (hid,))
    return {"ok": True}


class ReviewIn(BaseModel):
    statuses: list[str]


@app.put("/api/history/{hid}/review")
def save_review(hid: int, body: ReviewIn):
    rec = _get_hist(hid)
    result = rec.get("result")
    if not result or not isinstance(result.get("items"), list):
        raise HTTPException(400, "该记录为非结构化结果，无需人工逐条判定")
    items = result["items"]
    if len(body.statuses) != len(items):
        raise HTTPException(400, "判定数量与条款数量不一致")
    valid = {"PASS", "PARTIAL", "FAIL", "NA"}
    for item, st in zip(items, body.statuses):
        if st not in valid:
            raise HTTPException(400, f"无效的判定状态：{st}")
        item["manual_status"] = st
    counts = {k.lower(): sum(1 for x in items if x["manual_status"] == k) for k in ("PASS", "PARTIAL", "FAIL", "NA")}
    result["summary"] = {**result.get("summary", {}), "total": len(items), **counts}
    result["reviewed"] = True
    db.execute(
        "UPDATE history SET result=?, fail_count=?, partial_count=?, total=? WHERE id=?",
        (json.dumps(result, ensure_ascii=False), counts["fail"], counts["partial"], len(items), hid))
    return _get_hist(hid)


@app.get("/api/history/{hid}/export")
def export_history(hid: int):
    rec = _get_hist(hid)
    data = report.build_report(rec)
    fname = quote(report.report_filename(rec))
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": f"attachment; filename=report.docx; filename*=UTF-8''{fname}"})


# ---------------- 前端 ----------------

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-cache"})
