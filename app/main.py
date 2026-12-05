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

from . import db, llm, parsers, report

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


app = FastAPI(title="轻工产品说明书与标签标准合规检查工作台", lifespan=lifespan)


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
    standard_id: int
    files: list[FileSel]
    mode: str = "vision"
    project: str = ""


def _hist_out(r):
    r = dict(r)
    r["result"] = json.loads(r["result"]) if r.get("result") else None
    r["files"] = json.loads(r["files"] or "[]")
    r["page_ranges"] = json.loads(r["page_ranges"] or "{}")
    return r


@app.post("/api/check")
def run_check(body: CheckIn):
    """同步函数：FastAPI 会放到线程池执行，长时间 LLM 调用不阻塞其他请求。"""
    _check_cat(body.category)
    cfg = db.one("SELECT * FROM api_configs WHERE is_active=1")
    if not cfg:
        raise HTTPException(400, "请先在【API 设置】中添加并启用一个 API 配置")
    if not cfg["model"]:
        raise HTTPException(400, "请先在页面顶部选择要使用的模型")
    std = _get_std(body.standard_id)
    if not body.files:
        raise HTTPException(400, "请先上传待核查文件")
    vision = body.mode != "text"
    files = [{"path": _upload_path(f.id), "name": _upload_path(f.id).name, "range": f.range} for f in body.files]

    try:
        parts, n_img, ranges = parsers.build_content(files, vision)
    except ValueError as e:
        raise HTTPException(400, str(e))

    header = (f"# 依据标准：{std['code']}\n\n## 标准条款原文（唯一核查依据）\n{std['content']}\n\n"
              f"# 待核查文件（{CATS[body.category]}）\n共 {len(files)} 个文件："
              f"{'、'.join(f['name'] for f in files)}。" + (f"共发送图片 {n_img} 张。" if vision else ""))
    tail = "\n\n请严格依据上述标准原文逐条核查，并只输出系统提示要求的 JSON。"
    if vision:
        content = [{"type": "text", "text": header}] + parts + [{"type": "text", "text": tail}]
    else:
        content = "\n\n".join([header] + [p["text"] for p in parts] + [tail])

    t0 = time.time()
    try:
        raw = llm.chat(cfg, cfg["model"], db.get_prompt(body.category), content)
    except openai.OpenAIError as e:
        raise HTTPException(502, llm.friendly_error(e))
    if not raw.strip():
        raise HTTPException(502, "模型返回了空内容，请更换模型或缩小页码范围后重试")
    result = llm.extract_json(raw)
    s = result["summary"] if result else {}
    hid = db.execute(
        """INSERT INTO history(project,category,standard_id,standard_name,files,page_ranges,mode,model,config_name,
           result,raw,fail_count,partial_count,total,duration,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (body.project.strip(), body.category, std["id"], std["code"],
         json.dumps([f["name"] for f in files], ensure_ascii=False), json.dumps(ranges, ensure_ascii=False),
         "vision" if vision else "text", cfg["model"], cfg["name"],
         json.dumps(result, ensure_ascii=False) if result else None, raw,
         s.get("fail", 0), s.get("partial", 0), s.get("total", 0), round(time.time() - t0, 1), db.now()))
    return _hist_out(db.one("SELECT * FROM history WHERE id=?", (hid,)))


# ---------------- 历史记录 ----------------

@app.get("/api/history")
def list_history(q: str = ""):
    like = f"%{q.strip()}%"
    return db.query(
        """SELECT id,project,category,standard_name,model,fail_count,partial_count,total,created_at,
           (result IS NULL) AS unstructured FROM history
           WHERE project LIKE ? OR standard_name LIKE ? OR model LIKE ? OR files LIKE ?
           ORDER BY id DESC""", (like, like, like, like))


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
