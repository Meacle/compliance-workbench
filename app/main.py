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
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import __version__, batch_checker, db, llm, parsers, prompts, report, updater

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
    text_only: bool = False


class ModelIn(BaseModel):
    model: str


def _mask(k):
    return f"{k[:4]}****{k[-4:]}" if len(k) > 10 else ("****" if k else "")


def _cfg_out(r):
    r = dict(r)
    r["models"] = json.loads(r["models"] or "[]")
    r["api_key_masked"] = _mask(r.pop("api_key") or "")
    r["is_active"] = bool(r["is_active"])
    r["text_only"] = bool(r.get("text_only"))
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
    cid = db.execute(
        "INSERT INTO api_configs(name,base_url,api_key,text_only,is_active,created_at) VALUES(?,?,?,?,?,?)",
        (body.name.strip(), body.base_url.strip(), body.api_key.strip(), 1 if body.text_only else 0, 0 if has_active else 1, db.now()))
    return _cfg_out(_get_cfg(cid))


@app.put("/api/configs/{cid}")
def update_config(cid: int, body: ConfigIn):
    _get_cfg(cid)
    if not body.name.strip() or not body.base_url.strip():
        raise HTTPException(400, "配置名称和 Base URL 不能为空")
    db.execute(
        "UPDATE api_configs SET name=?, base_url=?, text_only=? WHERE id=?",
        (body.name.strip(), body.base_url.strip(), 1 if body.text_only else 0, cid))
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


class Import8001ClauseIn(BaseModel):
    clause_no: str = ""
    title: str = ""
    content: str = ""
    notes: list[dict] = []


class Import8001CommitIn(BaseModel):
    category: str
    code: str
    note: str = ""
    mode: str = "new"  # new | overwrite
    include_notes: bool = True
    clauses: list[Import8001ClauseIn]


@app.post("/api/standards/import-8001/preview")
async def preview_8001_snapshot(file: UploadFile = File(...)):
    name = Path(file.filename or "snapshot.zip").name
    raw = await file.read()
    if not raw:
        raise HTTPException(400, "上传的文件为空")
    if len(raw) > 80 * 1024 * 1024:
        raise HTTPException(400, "快照文件过大（上限 80 MB）")
    try:
        return parsers.parse_8001_snapshot_bytes(name, raw)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/standards/import-8001/commit")
def commit_8001_snapshot(body: Import8001CommitIn):
    _check_cat(body.category)
    code = (body.code or "").strip()
    if not code:
        raise HTTPException(400, "目标标准名称/编号不能为空")
    if not body.clauses:
        raise HTTPException(400, "请至少勾选一条要导入的条款")
    content = parsers.format_imported_8001_clauses(
        [c.model_dump() for c in body.clauses], include_notes=bool(body.include_notes)
    )
    if not content.strip():
        raise HTTPException(400, "所选条款内容均为空，无法导入")
    note = (body.note or "").strip() or f"自 8001 标准库快照导入（{len(body.clauses)} 条）"
    ts = db.now()
    if body.mode == "overwrite":
        existing = db.one(
            "SELECT id FROM standards WHERE code=? COLLATE NOCASE AND category=? ORDER BY id DESC LIMIT 1",
            (code, body.category),
        )
        if existing:
            db.execute(
                "UPDATE standards SET code=?, content=?, note=?, updated_at=? WHERE id=?",
                (code, content, note, ts, existing["id"]),
            )
            return {**_get_std(existing["id"]), "mode_used": "overwrite", "clause_count": len(body.clauses)}
    sid = db.execute(
        "INSERT INTO standards(code,category,content,note,created_at,updated_at) VALUES(?,?,?,?,?,?)",
        (code, body.category, content, note, ts, ts),
    )
    return {**_get_std(sid), "mode_used": "new", "clause_count": len(body.clauses)}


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
    incremental_recheck: bool = True
    unlock_clauses: list[str] = []
    red_flag_check: bool = True
    product_context: str = ""


def _eff_status(item):
    return item.get("manual_status") or item["status"]


def plan_incremental_recheck(prev: dict, new_pages: list[dict], unlock_clauses: list[str] | None = None) -> dict:
    """代码层锁定上一轮未改动页的已 PASS 条款，仅将 FAIL/PARTIAL/改动页波及/无页码/手动解锁条款送入大模型重审。"""
    old_pages = db.get_doc_pages(prev["id"])
    if not old_pages:
        return {
            "enabled": False,
            "locked_items": [],
            "recheck_clauses": [],
            "diff": None,
            "meta": {"enabled": False, "reason": "上一轮未缓存页级文本（旧版记录），已自动回退全量复查"},
            "prompt_block": "",
        }
    if not new_pages:
        return {
            "enabled": False,
            "locked_items": [],
            "recheck_clauses": [],
            "diff": None,
            "meta": {"enabled": False, "reason": "新版文件未提取到页级文本（可能为纯扫描件），已自动回退全量复查"},
            "prompt_block": "",
        }
    prev_items = ((prev.get("result") or {}).get("items")) or []
    if not prev_items:
        return {
            "enabled": False,
            "locked_items": [],
            "recheck_clauses": [],
            "diff": None,
            "meta": {"enabled": False, "reason": "上一轮无结构化条款结果，已自动回退全量复查"},
            "prompt_block": "",
        }

    diff = parsers.diff_pdf_pages(old_pages, new_pages)
    changed_set = set(diff["changed_pages"])
    unchanged_set = set(diff["unchanged_pages"])
    unlock_list = [str(c).strip() for c in (unlock_clauses or []) if str(c).strip()]
    unlock_set = {llm._clause_key(c) for c in unlock_list}

    locked_items: list[dict] = []
    recheck_clauses: list[str] = []

    for x in prev_items:
        clause = str(x.get("clause") or "").strip()
        ckey = llm._clause_key(clause)
        eff = _eff_status(x)
        ev_pages = llm.extract_evidence_pages(x.get("location", ""))
        can_lock = (
            eff == "PASS"
            and ckey not in unlock_set
            and bool(ev_pages)
            and all((p in unchanged_set and p not in changed_set) for p in ev_pages)
        )
        if can_lock:
            cp = dict(x)
            cp["status"] = "PASS"
            if x.get("manual_status") == "PASS":
                cp["manual_status"] = "PASS"
            else:
                cp.pop("manual_status", None)
            cp["inherited_from_prev"] = True
            cp["lock_reason"] = "上轮已通过且原页未改动"
            locked_items.append(cp)
        else:
            recheck_clauses.append(clause or x.get("requirement_cn", "")[:20])

    meta = {
        "enabled": True,
        "prev_id": prev["id"],
        "prev_round": prev.get("round") or 1,
        "locked_count": len(locked_items),
        "recheck_count": len(recheck_clauses),
        "locked_clauses": [x.get("clause") for x in locked_items],
        "recheck_clauses": recheck_clauses,
        "unlocked_clauses": unlock_list,
        "changed_pages": diff["changed_pages"],
        "unchanged_pages": diff["unchanged_pages"],
        "added_pages": diff["added_pages"],
        "removed_pages": diff["removed_pages"],
        "diff_summary": diff["summary"],
    }
    chg_str = "、".join(f"P.{p}" for p in diff["changed_pages"]) or "无"
    tgt_str = "、".join(recheck_clauses) or "无（全部已通过条款均未改动）"
    prompt_block = (
        f"\n\n## ⚡ 增量复核说明（已锁定 {len(locked_items)} 项未改动已 PASS 条款）\n"
        f"- 改动/新增页码：{chg_str}\n"
        f"- 页级差异摘要：{diff['summary']}\n"
        f"- 本次待重审条款清单：{tgt_str}\n"
        f"（已锁定的未改动 PASS 条款由代码层直接沿用，不必重复判定；请集中精力复核上述待重审条款及改动页波及条款。）"
    )
    return {
        "enabled": True,
        "locked_items": locked_items,
        "recheck_clauses": recheck_clauses,
        "diff": diff,
        "meta": meta,
        "prompt_block": prompt_block,
    }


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
    r["file_refs"] = json.loads(r.get("file_refs") or "[]")
    r["page_ranges"] = json.loads(r.get("page_ranges") or "{}")
    r["reasoning"] = r.get("reasoning") or ""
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


def _prepare_check_context(body: CheckIn):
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

    vision = body.mode != "text"
    if vision and llm.is_text_only_model(cfg.get("base_url", ""), cfg.get("model", ""), cfg):
        raise HTTPException(
            400,
            "当前选用的是纯文本模型（或已勾选纯文本/无视觉开关，不支持图片输入），请先切换为【纯文本】模式后再核查；若文件为纯图片或扫描件，请改用支持视觉的模型。",
        )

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

    files = []
    file_refs = []
    ranges = {}
    for f in body.files:
        p = _upload_path(f.id)
        info = parsers.file_info(p)
        if info["type"] == "pdf":
            try:
                parsers.parse_page_range(f.range, info["pages"])
            except ValueError as e:
                raise HTTPException(400, str(e))
            ranges[p.name] = (f.range or "").strip() or f"全部（1-{info['pages']}）"
        files.append({"id": f.id, "path": p, "name": p.name, "range": f.range})
        file_refs.append({"id": f.id, "name": p.name, "type": info["type"], "pages": info["pages"]})

    prev_block = ("\n\n" + _build_prev_context(prev)) if prev else ""
    multi_hint = ("\n（注意：本次同时依据多个标准进行核查，请在每个条目的 clause 字段前注明所属标准号，例如“20957-1 5.16 j)”或“20957-6 6.1 a)”，以便清晰区分。）"
                  if len(stds) > 1 else "")
    sys_prompt = db.get_prompt(body.category)
    if prev:
        sys_prompt += prompts.RECHECK_ADDON
    if body.spellcheck:
        sys_prompt += prompts.SPELLCHECK_ADDON
    if body.red_flag_check:
        sys_prompt += prompts.RED_FLAG_ADDON
    matched_rules = db.match_feedback_rules(std_name, body.category, max_rules=12)
    feedback_rule_ids = [int(r["id"]) for r in matched_rules if r.get("id")]
    if matched_rules:
        sys_prompt += prompts.format_feedback_rules_addon(matched_rules)

    proj = body.project.strip() or (prev.get("project") if prev else "")
    try:
        page_cache = parsers.extract_page_cache(files)
    except Exception:
        page_cache = []

    inc = {"enabled": False, "locked_items": [], "recheck_clauses": [], "diff": None, "meta": None, "prompt_block": ""}
    if prev:
        if body.incremental_recheck:
            inc = plan_incremental_recheck(prev, page_cache, body.unlock_clauses)
        else:
            inc["meta"] = {"enabled": False, "reason": "已选择全量重审模式"}

    return {
        "order_no": order_no, "round_no": round_no, "prev": prev, "project": proj,
        "cfg": cfg, "sids": sids, "stds": stds, "std_name": std_name, "std_content": std_content,
        "vision": vision, "files": files, "file_refs": file_refs, "ranges": ranges,
        "prev_block": prev_block, "multi_hint": multi_hint, "sys_prompt": sys_prompt,
        "page_cache": page_cache, "product_context": (body.product_context or "").strip(),
        "red_flag_check": bool(body.red_flag_check), "inc": inc,
        "feedback_rules_count": len(feedback_rule_ids), "feedback_rule_ids": feedback_rule_ids,
    }


@app.post("/api/check")
def run_check(body: CheckIn):
    """同步核查接口（向后兼容 V1，支持 v2.2 增量复核/红旗扫雷/产品配置上下文与 v2.3 先例注入）。"""
    ctx = _prepare_check_context(body)
    files, vision, cfg = ctx["files"], ctx["vision"], ctx["cfg"]
    prev = ctx["prev"]
    inc = ctx["inc"]

    ctx_block = (
        f"\n\n## 产品配置与适用性上下文（工程师确认）\n{ctx['product_context']}"
        if ctx["product_context"] else ""
    )

    t0 = time.time()
    all_locked_zero_llm = inc["enabled"] and bool(inc["locked_items"]) and not inc["recheck_clauses"]
    if all_locked_zero_llm:
        raw, reasoning = "", ""
        ranges = ctx["ranges"]
        result = {
            "summary": {
                "overall_comment": "增量复核完成：上一轮全部已通过条款所涉原页均未变动，已全部自动锁定沿用（未调用大模型重审）。",
                "total": 0, "pass": 0, "partial": 0, "fail": 0, "na": 0,
            },
            "items": [],
            "recheck": {
                "overall_diff": "本次改动未波及任何待整改或已通过条款，已直接沿用上一轮 PASS 结果。",
                "rectifications": [],
                "other_changes": [],
            },
        }
        if ctx["red_flag_check"]:
            result["red_flags"] = []
    else:
        try:
            parts, n_img, ranges = parsers.build_content(files, vision)
        except ValueError as e:
            raise HTTPException(400, str(e))

        header = (
            f"# 依据标准：{ctx['std_name']}{ctx['multi_hint']}\n\n"
            f"## 标准条款原文（唯一核查依据）\n{ctx['std_content']}{ctx_block}{ctx['prev_block']}{inc['prompt_block']}\n\n"
            f"# {'客户整改后的新版' if prev else '待核查'}文件（{CATS[body.category]}，单号：{ctx['order_no']}，第 {ctx['round_no']} 轮）\n"
            f"共 {len(files)} 个文件：{'、'.join(f['name'] for f in files)}。" + (f"共发送图片 {n_img} 张。" if vision else "")
        )
        extra = []
        if prev:
            extra.append("重点逐条对比上一轮待整改项是否已修改到位并输出 recheck 字段")
        if body.spellcheck:
            extra.append("同时检查文档拼写与语法并输出 language_issues 字段")
        if ctx["red_flag_check"]:
            extra.append("同时执行红旗风险扫雷并输出 red_flags 字段")
        tail = "\n\n请严格依据上述标准原文逐条核查" + ("，" + "，".join(extra) if extra else "") + "，并只输出系统提示要求的 JSON。"
        if vision:
            content = [{"type": "text", "text": header}] + parts + [{"type": "text", "text": tail}]
        else:
            content = "\n\n".join([header] + [p["text"] for p in parts] + [tail])

        try:
            raw, reasoning = llm.chat_with_reasoning(
                cfg, cfg["model"], [{"role": "system", "content": ctx["sys_prompt"]}, {"role": "user", "content": content}]
            )
        except openai.OpenAIError as e:
            raise HTTPException(502, llm.friendly_error(e))
        if not raw.strip():
            raise HTTPException(502, "模型返回了空内容，请更换模型或缩小页码范围后重试")
        result = llm.extract_json(raw)
        if result and body.spellcheck and "language_issues" not in result:
            result["language_issues"] = []
        if result and prev and "recheck" not in result:
            result["recheck"] = {"overall_diff": "模型未返回结构化整改对比摘要，请查看下方全量条款对照。", "rectifications": [], "other_changes": []}
        if result and ctx["red_flag_check"] and "red_flags" not in result:
            result["red_flags"] = []

    if result and (inc["locked_items"] or inc["meta"]):
        dummy_job = batch_checker.CheckJob(
            job_id="", category=body.category, order_no=ctx["order_no"], round_no=ctx["round_no"],
            parent_id=prev["id"] if prev else None, project=ctx["project"], sids=ctx["sids"],
            std_id=ctx["stds"][0]["id"], std_name=ctx["std_name"], std_content=ctx["std_content"],
            files=files, file_refs=ctx["file_refs"], ranges=ranges, vision=vision,
            spellcheck=bool(body.spellcheck), cfg=cfg, model=cfg["model"], sys_prompt=ctx["sys_prompt"],
            prev_block=ctx["prev_block"], multi_hint=ctx["multi_hint"], page_cache=ctx["page_cache"],
            batches=[], red_flag_check=ctx["red_flag_check"], product_context=ctx["product_context"],
            locked_items=inc["locked_items"], incremental_meta=inc["meta"],
            recheck_target_clauses=inc["recheck_clauses"],
        )
        result = batch_checker._merge_locked_items(result, dummy_job)
    if result and ctx["feedback_rules_count"] > 0:
        result["feedback_rules_count"] = ctx["feedback_rules_count"]
        result["feedback_rule_ids"] = ctx["feedback_rule_ids"]

    s = result["summary"] if result else {}
    hid = db.execute(
        """INSERT INTO history(order_no,round,parent_id,project,category,standard_id,standard_ids,standard_name,standard_content,
           files,file_refs,page_ranges,mode,model,config_name,result,raw,reasoning,fail_count,partial_count,total,duration,created_at)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (ctx["order_no"], ctx["round_no"], prev["id"] if prev else None, ctx["project"], body.category, ctx["stds"][0]["id"],
         json.dumps(ctx["sids"]), ctx["std_name"], ctx["std_content"],
         json.dumps([f["name"] for f in files], ensure_ascii=False),
         json.dumps(ctx["file_refs"], ensure_ascii=False),
         json.dumps(ranges, ensure_ascii=False),
         "vision" if vision else "text", cfg["model"], cfg["name"],
         json.dumps(result, ensure_ascii=False) if result else None, raw, reasoning,
         s.get("fail", 0), s.get("partial", 0), s.get("total", 0), round(time.time() - t0, 1), db.now()))
    if ctx["page_cache"]:
        db.save_doc_pages(hid, ctx["page_cache"])
    if ctx["feedback_rule_ids"]:
        db.increment_feedback_hits(ctx["feedback_rule_ids"])
    return _hist_out(db.one("SELECT * FROM history WHERE id=?", (hid,)))


@app.post("/api/check/stream")
def run_check_stream(body: CheckIn):
    """V2 SSE 流式分批核查接口：实时逐页进度、心跳防超时、中止与断点重试。"""
    ctx = _prepare_check_context(body)
    inc = ctx["inc"]
    all_locked_zero_llm = inc["enabled"] and bool(inc["locked_items"]) and not inc["recheck_clauses"]
    if all_locked_zero_llm:
        batches = []
    else:
        try:
            batches = batch_checker.build_batches(ctx["files"])
        except ValueError as e:
            raise HTTPException(400, str(e))
    job = batch_checker.CheckJob(
        job_id=uuid.uuid4().hex,
        category=body.category,
        order_no=ctx["order_no"],
        round_no=ctx["round_no"],
        parent_id=ctx["prev"]["id"] if ctx["prev"] else None,
        project=ctx["project"],
        sids=ctx["sids"],
        std_id=ctx["stds"][0]["id"],
        std_name=ctx["std_name"],
        std_content=ctx["std_content"],
        files=ctx["files"],
        file_refs=ctx["file_refs"],
        ranges=ctx["ranges"],
        vision=ctx["vision"],
        spellcheck=bool(body.spellcheck),
        cfg=ctx["cfg"],
        model=ctx["cfg"]["model"],
        sys_prompt=ctx["sys_prompt"],
        prev_block=ctx["prev_block"],
        multi_hint=ctx["multi_hint"],
        page_cache=ctx["page_cache"],
        batches=batches,
        red_flag_check=ctx["red_flag_check"],
        product_context=ctx["product_context"],
        locked_items=inc["locked_items"],
        incremental_meta=inc["meta"],
        recheck_target_clauses=inc["recheck_clauses"],
        feedback_rules_count=ctx["feedback_rules_count"],
        feedback_rule_ids=ctx["feedback_rule_ids"],
    )
    batch_checker.register_job(job)
    return StreamingResponse(
        batch_checker.run_job_stream(job, _hist_out, only_failed=False),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/check/{job_id}/abort")
def abort_check_job(job_id: str):
    job = batch_checker.get_job(job_id)
    if not job:
        raise HTTPException(404, "核查任务不存在或已结束")
    job.cancel_event.set()
    return {"ok": True, "job_id": job_id}


@app.post("/api/check/{job_id}/retry")
def retry_check_job(job_id: str):
    job = batch_checker.get_job(job_id)
    if not job:
        raise HTTPException(404, "核查任务已过期，请重新发起核查")
    latest_cfg = db.one("SELECT * FROM api_configs WHERE id=?", (job.cfg.get("id"),)) if job.cfg.get("id") else None
    cfg = latest_cfg or job.cfg
    if job.vision and llm.is_text_only_model(cfg.get("base_url", ""), job.model or cfg.get("model", ""), cfg):
        raise HTTPException(
            400,
            "当前配置已切换为纯文本模型（或勾选了纯文本/无视觉开关），无法继续以视觉模式重试该批次；请取消该开关或切换支持视觉的模型后重试。",
        )
    job.cfg = cfg
    return StreamingResponse(
        batch_checker.run_job_stream(job, _hist_out, only_failed=True),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ---------------- 产品配置智能画像 ----------------

class ProfileIn(BaseModel):
    files: list[FileSel]
    mode: str = "text"


def _format_profile_context(profile: dict, suggested_na: list[dict]) -> str:
    labels = [
        ("category", "产品大类"), ("frame_material", "主体/车架材质"), ("brake_type", "制动方式"),
        ("foldable", "折叠结构"), ("quick_release", "快拆结构"), ("is_epac", "电助力/带电池电机"),
        ("fitness_class", "使用等级/骑行分类"), ("target_user", "适用人群"),
    ]
    lines = []
    for k, lbl in labels:
        v = str(profile.get(k) or "").strip()
        if v and v != "未提及":
            lines.append(f"- {lbl}：{v}")
    if profile.get("summary"):
        lines.append(f"- 配置摘要：{profile['summary']}")
    if suggested_na:
        lines.append("- 建议预判为 N/A 的条款类别：" + "；".join(
            f"{x.get('category')}（{x.get('reason')}）" for x in suggested_na if x.get("category")
        ))
    return "\n".join(lines)


@app.post("/api/profile")
def detect_product_profile(body: ProfileIn):
    cfg = db.one("SELECT * FROM api_configs WHERE is_active=1")
    if not cfg or not cfg.get("model"):
        raise HTTPException(400, "请先在【API 设置】中配置接口并选择模型")
    if not body.files:
        raise HTTPException(400, "请先上传说明书文件")
    vision = body.mode != "text"
    if vision and llm.is_text_only_model(cfg.get("base_url", ""), cfg.get("model", ""), cfg):
        raise HTTPException(400, "当前选用的是纯文本模型，产品配置快速识别请使用【纯文本】模式或切换支持视觉的模型。")

    files = []
    for f in body.files:
        p = _upload_path(f.id)
        files.append({"id": f.id, "path": p, "name": p.name, "range": f.range})

    if vision:
        try:
            parts, n_img, _ = parsers.build_content(
                [{**f, "pages": parsers.parse_page_range(f.get("range"), parsers.file_info(f["path"])["pages"])[:4]}
                 if parsers.kind_of(f["path"]) == "pdf" else f for f in files],
                vision=True,
            )
        except ValueError as e:
            raise HTTPException(400, str(e))
        user_content = [{"type": "text", "text": f"请识别以下文档封面与前几页规格表中的产品配置（共 {n_img} 张图）："}] + parts
    else:
        sample = parsers.extract_profile_sample_text(files, max_pages=6, max_chars=16000)
        if not sample.strip():
            raise HTTPException(400, "未能提取到可用于配置识别的文本（可能为纯图片/扫描封面），请手工填写产品配置上下文或切换视觉模式。")
        user_content = f"以下是说明书封面、目录及前几页规格表提取文本，请识别产品配置并给出建议标为 N/A 的条款类别：\n\n{sample}"

    try:
        raw, reasoning = llm.chat_with_reasoning(
            cfg, cfg["model"],
            [{"role": "system", "content": prompts.PRODUCT_PROFILE_PROMPT}, {"role": "user", "content": user_content}],
        )
    except openai.OpenAIError as e:
        raise HTTPException(502, llm.friendly_error(e))

    parsed = llm.extract_generic_json(raw) or {}
    profile = parsed.get("profile") if isinstance(parsed.get("profile"), dict) else {}
    suggested_na = [
        {"category": str(x.get("category") or "").strip(), "reason": str(x.get("reason") or "").strip()}
        for x in (parsed.get("suggested_na_clauses") or [])
        if isinstance(x, dict) and str(x.get("category") or "").strip()
    ]
    return {
        "profile": profile,
        "suggested_na_clauses": suggested_na,
        "context_text": _format_profile_context(profile, suggested_na),
        "reasoning": reasoning,
        "raw": raw,
    }


# ---------------- 跨载体“参数打架”一致性稽核 ----------------

CARRIER_ROLE_LABEL = {
    "manual": "说明书",
    "label": "铭牌/警告标签",
    "packaging": "彩盒/外箱展开图",
    "spec": "测试申请单/规格表",
}


class CarrierIn(BaseModel):
    file_id: str = ""
    role: str = "manual"
    range: str = ""
    manual_text: str = ""


class ConsistencyAuditIn(BaseModel):
    order_no: str = ""
    project: str = ""
    carriers: list[CarrierIn]
    custom_fields: list[str] = []
    mode: str = "auto"


def _audit_out(r):
    if not r:
        return None
    d = dict(r)
    d["carriers"] = json.loads(d.get("carriers") or "[]")
    d["custom_fields"] = json.loads(d.get("custom_fields") or "[]")
    d["result"] = json.loads(d["result"]) if d.get("result") else None
    d["reasoning"] = d.get("reasoning") or ""
    return d


@app.post("/api/consistency/audit")
def run_consistency_audit(body: ConsistencyAuditIn):
    if not (2 <= len(body.carriers) <= 4):
        raise HTTPException(400, "跨载体一致性稽核需提供 2 到 4 份载体（如说明书 + 铭牌 + 彩盒 + 规格表）")
    cfg = db.one("SELECT * FROM api_configs WHERE is_active=1")
    if not cfg or not cfg.get("model"):
        raise HTTPException(400, "请先在【API 设置】中添加并启用 API 配置并选择模型")

    is_text_only = llm.is_text_only_model(cfg.get("base_url", ""), cfg.get("model", ""), cfg)
    if body.mode == "vision" and is_text_only:
        raise HTTPException(
            400,
            "当前选用的是纯文本模型（或已勾选纯文本/无视觉开关），无法使用视觉识图模式；请切换支持视觉的模型，或改用纯文本模式并粘贴铭牌文字后再比对。",
        )

    resolved = []
    has_visual_file = False
    for idx, c in enumerate(body.carriers, 1):
        role = c.role if c.role in CARRIER_ROLE_LABEL else "manual"
        mtext = (c.manual_text or "").strip()
        if not c.file_id and not mtext:
            raise HTTPException(400, f"第 {idx} 份载体（{CARRIER_ROLE_LABEL[role]}）既未上传文件也未填写人工核对文字")
        entry = {"role": role, "file_id": c.file_id, "range": c.range, "manual_text": mtext, "path": None, "name": "", "kind": "text", "pages": 0}
        if c.file_id:
            p = _upload_path(c.file_id)
            info = parsers.file_info(p)
            kind = parsers.kind_of(p)
            entry.update({"path": p, "name": p.name, "kind": kind, "pages": info.get("pages", 0)})
            if kind == "image":
                has_visual_file = True
                if not mtext:
                    if is_text_only:
                        raise HTTPException(
                            400,
                            f"当前为纯文本模型，无法直接识图（载体“{p.name}”为纯图片）；请切换支持视觉的模型，或先在该载体文本框粘贴铭牌文字后再比对。",
                        )
                    if body.mode == "text":
                        raise HTTPException(
                            400,
                            f"当前选择的是纯文本模式，无法直接读取纯图片载体“{p.name}”；请切换为自动/视觉模式，或在该载体文本框粘贴文字后再比对。",
                        )
            elif kind == "pdf":
                has_visual_file = True
                if c.range:
                    try:
                        parsers.parse_page_range(c.range, info["pages"])
                    except ValueError as e:
                        raise HTTPException(400, str(e))
        resolved.append(entry)

    use_vision = (body.mode == "vision") or (body.mode == "auto" and not is_text_only and has_visual_file)
    parts = []
    n_img = 0
    carrier_meta = []
    for idx, e in enumerate(resolved, 1):
        role_cn = CARRIER_ROLE_LABEL[e["role"]]
        fname = e["name"] or f"人工录入文本_{idx}"
        carrier_meta.append({
            "role": e["role"],
            "role_label": role_cn,
            "file_id": e["file_id"],
            "file_name": fname,
            "range": e["range"],
            "has_manual_text": bool(e["manual_text"]),
            "kind": e["kind"],
        })
        parts.append({"type": "text", "text": f"\n\n===== 载体 {idx}：{role_cn}（role={e['role']}，文件名：{fname}） ====="})
        if e["manual_text"]:
            parts.append({"type": "text", "text": f"【工程师补充/核对文字】\n{e['manual_text']}"})
        if e["path"] is not None:
            file_use_vision = use_vision and (e["kind"] == "image" or (e["kind"] == "pdf" and e["pages"] <= 10))
            if e["kind"] == "image" and not use_vision:
                parts.append({"type": "text", "text": "（注：图片载体未启用视觉识图，以上仅参考工程师补充/核对文字。）"})
            else:
                try:
                    c_parts, c_nimg, _ = parsers.build_content(
                        [{"id": e["file_id"], "path": e["path"], "name": e["name"], "range": e["range"]}],
                        vision=file_use_vision,
                    )
                    parts.extend(c_parts)
                    n_img += c_nimg
                    if use_vision and e["kind"] == "pdf" and e["pages"] > 10:
                        parts.append({"type": "text", "text": "（注：该 PDF 超过 10 页，为避免上下文超限已自动切换为矢量文本提取比对。）"})
                except ValueError as err:
                    raise HTTPException(400, str(err))

    custom_fields = [x.strip() for x in (body.custom_fields or []) if str(x).strip()]
    custom_block = ""
    if custom_fields:
        custom_block = "\n\n【用户自定义增补比对维度（请一并加入 rows 输出）】\n" + "\n".join(f"- {f}" for f in custom_fields)
    header = (
        f"# 跨载体参数一致性稽核任务\n"
        f"- 单号：{body.order_no.strip() or '未填写'}\n"
        f"- 样品/项目：{body.project.strip() or '未填写'}\n"
        f"- 参比载体数量：{len(resolved)} 份" + (f"（含图片 {n_img} 张）" if use_vision else "（纯文本提取比对）")
        + custom_block
    )
    tail = "\n\n请逐一提取各载体在 8 大必查维度（及自定义增补维度）上的参数值，执行合理单位换算后判定 CONFLICT / PARTIAL / MATCH / NA，并只输出系统提示要求的 JSON。"

    if use_vision:
        user_content = [{"type": "text", "text": header}] + parts + [{"type": "text", "text": tail}]
    else:
        user_content = "\n\n".join([header] + [p["text"] for p in parts if p.get("type") == "text"] + [tail])

    t0 = time.time()
    try:
        raw, reasoning = llm.chat_with_reasoning(
            cfg, cfg["model"],
            [{"role": "system", "content": prompts.CONSISTENCY_AUDIT_PROMPT}, {"role": "user", "content": user_content}],
        )
    except openai.OpenAIError as e:
        raise HTTPException(502, llm.friendly_error(e))
    if not raw.strip():
        raise HTTPException(502, "模型返回了空内容，请重试或更换模型")

    parsed = llm.extract_generic_json(raw)
    result = llm.normalize_consistency_result(parsed)
    s = (result or {}).get("summary") or {}
    aid = db.execute(
        """INSERT INTO consistency_audits(order_no,project,carriers,custom_fields,model,config_name,mode,result,raw,reasoning,
           conflict_count,partial_count,match_count,duration,created_at)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            body.order_no.strip(), body.project.strip(),
            json.dumps(carrier_meta, ensure_ascii=False),
            json.dumps(custom_fields, ensure_ascii=False),
            cfg["model"], cfg["name"], "vision" if use_vision else "text",
            json.dumps(result, ensure_ascii=False) if result else None,
            raw, reasoning,
            s.get("conflict_count", 0), s.get("partial_count", 0), s.get("match_count", 0),
            round(time.time() - t0, 1), db.now(),
        ),
    )
    return _audit_out(db.one("SELECT * FROM consistency_audits WHERE id=?", (aid,)))


@app.get("/api/consistency/audits")
def list_consistency_audits(q: str = ""):
    like = f"%{q.strip()}%"
    rows = db.query(
        """SELECT id,order_no,project,carriers,custom_fields,model,config_name,mode,
           conflict_count,partial_count,match_count,duration,created_at,
           (result IS NULL) AS unstructured
           FROM consistency_audits
           WHERE order_no LIKE ? OR project LIKE ? OR carriers LIKE ?
           ORDER BY id DESC LIMIT 100""",
        (like, like, like),
    )
    for r in rows:
        r["carriers"] = json.loads(r.get("carriers") or "[]")
        r["custom_fields"] = json.loads(r.get("custom_fields") or "[]")
    return rows


@app.get("/api/consistency/audits/{aid}")
def get_consistency_audit(aid: int):
    r = db.one("SELECT * FROM consistency_audits WHERE id=?", (aid,))
    if not r:
        raise HTTPException(404, "一致性稽核记录不存在")
    return _audit_out(r)


@app.delete("/api/consistency/audits/{aid}")
def delete_consistency_audit(aid: int):
    db.execute("DELETE FROM consistency_audits WHERE id=?", (aid,))
    return {"ok": True}


@app.get("/api/consistency/audits/{aid}/export")
def export_consistency_audit(aid: int):
    r = db.one("SELECT * FROM consistency_audits WHERE id=?", (aid,))
    if not r:
        raise HTTPException(404, "一致性稽核记录不存在")
    audit = _audit_out(r)
    data = report.build_consistency_report(audit)
    fname = quote(report.consistency_report_filename(audit))
    return Response(
        data,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f"attachment; filename=consistency_audit.docx; filename*=UTF-8''{fname}"},
    )


# ---------------- VLM 视觉专项审图 ----------------

VISUAL_DIM_LABEL = {
    "nameplate": "铭牌/警告贴纸实图识读",
    "pictogram": "必备安全象形图核查",
    "mark_geometry": "法规标志几何外观初筛",
    "figure_ref": "图文编号一致性核查",
}


class VisualAuditIn(BaseModel):
    order_no: str = ""
    project: str = ""
    files: list[FileSel]
    dimensions: list[str] = ["nameplate", "pictogram", "mark_geometry", "figure_ref"]
    reference_text: str = ""


def _visual_out(r):
    if not r:
        return None
    d = dict(r)
    d["files"] = json.loads(d.get("files") or "[]")
    d["dimensions"] = json.loads(d.get("dimensions") or "[]")
    d["result"] = json.loads(d["result"]) if d.get("result") else None
    d["reasoning"] = d.get("reasoning") or ""
    return d


@app.post("/api/visual/audit")
def run_visual_audit(body: VisualAuditIn):
    cfg = db.one("SELECT * FROM api_configs WHERE is_active=1")
    if not cfg or not cfg.get("model"):
        raise HTTPException(400, "请先在【API 设置】中添加并启用 API 配置并选择模型")
    if llm.is_text_only_model(cfg.get("base_url", ""), cfg.get("model", ""), cfg):
        raise HTTPException(
            400,
            "VLM 视觉审图需要多模态视觉模型，请先在顶栏切换支持视觉的模型（如通过 Magpie 路由的 Gemini / GPT-4o / Claude）",
        )
    if not body.files:
        raise HTTPException(400, "请先上传铭牌/贴纸图片或包含图解/图标的 PDF 文件")
    dims = [d for d in (body.dimensions or []) if d in VISUAL_DIM_LABEL] or list(VISUAL_DIM_LABEL.keys())

    files = []
    file_meta = []
    for f in body.files:
        p = _upload_path(f.id)
        info = parsers.file_info(p)
        files.append({"id": f.id, "path": p, "name": p.name, "range": f.range})
        file_meta.append({"id": f.id, "name": p.name, "type": info["type"], "range": (f.range or "").strip()})

    try:
        parts, n_img = parsers.build_highres_visual_parts(files, dpi=190, max_side=2048, max_pages=8)
    except ValueError as e:
        raise HTTPException(400, str(e))

    dim_lines = "\n".join(f"- {d}：{VISUAL_DIM_LABEL[d]}" for d in dims)
    ref_txt = (body.reference_text or "").strip()
    ref_block = f"\n\n【待核对正文步骤/引用编号（工程师提供）】\n{ref_txt}" if ref_txt else ""
    header = (
        f"# VLM 专项视觉合规审图任务\n"
        f"- 单号：{body.order_no.strip() or '未填写'}\n"
        f"- 样品/项目：{body.project.strip() or '未填写'}\n"
        f"- 高清图像数量：{n_img} 张（长边 ≤ 2048px）\n"
        f"- 本次勾选核查维度：\n{dim_lines}"
        + ref_block
    )
    tail = (
        "\n\n请严格按勾选的维度逐项检查上述高清图像；涉及毫米级物理尺寸要求且无物理标尺时必须标为 MANUAL_VERIFY 并写明 "
        "“⚠️ 物理尺寸需实物卡尺或矢量源文件复核”，严禁编造尺寸数值。只输出系统提示要求的 JSON。"
    )
    user_content = [{"type": "text", "text": header}] + parts + [{"type": "text", "text": tail}]

    t0 = time.time()
    try:
        raw, reasoning = llm.chat_with_reasoning(
            cfg, cfg["model"],
            [{"role": "system", "content": prompts.VLM_VISUAL_AUDIT_PROMPT}, {"role": "user", "content": user_content}],
        )
    except openai.OpenAIError as e:
        raise HTTPException(502, llm.friendly_error(e))
    if not raw.strip():
        raise HTTPException(502, "模型返回了空内容，请重试或更换视觉模型")

    parsed = llm.extract_generic_json(raw)
    result = llm.normalize_visual_audit_result(parsed)
    s = (result or {}).get("summary") or {}
    aid = db.execute(
        """INSERT INTO visual_audits(order_no,project,files,dimensions,reference_text,model,config_name,result,raw,reasoning,
           pass_count,fail_count,warning_count,manual_verify_count,duration,created_at)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            body.order_no.strip(), body.project.strip(),
            json.dumps(file_meta, ensure_ascii=False),
            json.dumps(dims, ensure_ascii=False),
            ref_txt, cfg["model"], cfg["name"],
            json.dumps(result, ensure_ascii=False) if result else None,
            raw, reasoning,
            s.get("pass_count", 0), s.get("fail_count", 0),
            s.get("warning_count", 0), s.get("manual_verify_count", 0),
            round(time.time() - t0, 1), db.now(),
        ),
    )
    return _visual_out(db.one("SELECT * FROM visual_audits WHERE id=?", (aid,)))


@app.get("/api/visual/audits")
def list_visual_audits(q: str = ""):
    like = f"%{q.strip()}%"
    rows = db.query(
        """SELECT id,order_no,project,files,dimensions,model,config_name,
           pass_count,fail_count,warning_count,manual_verify_count,duration,created_at,
           (result IS NULL) AS unstructured
           FROM visual_audits
           WHERE order_no LIKE ? OR project LIKE ? OR files LIKE ?
           ORDER BY id DESC LIMIT 100""",
        (like, like, like),
    )
    for r in rows:
        r["files"] = json.loads(r.get("files") or "[]")
        r["dimensions"] = json.loads(r.get("dimensions") or "[]")
    return rows


@app.get("/api/visual/audits/{aid}")
def get_visual_audit(aid: int):
    r = db.one("SELECT * FROM visual_audits WHERE id=?", (aid,))
    if not r:
        raise HTTPException(404, "视觉审图记录不存在")
    return _visual_out(r)


@app.delete("/api/visual/audits/{aid}")
def delete_visual_audit(aid: int):
    db.execute("DELETE FROM visual_audits WHERE id=?", (aid,))
    return {"ok": True}


@app.get("/api/visual/audits/{aid}/export")
def export_visual_audit(aid: int):
    r = db.one("SELECT * FROM visual_audits WHERE id=?", (aid,))
    if not r:
        raise HTTPException(404, "视觉审图记录不存在")
    audit = _visual_out(r)
    data = report.build_visual_report(audit)
    fname = quote(report.visual_report_filename(audit))
    return Response(
        data,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f"attachment; filename=visual_audit.docx; filename*=UTF-8''{fname}"},
    )


# ---------------- 实验室尺度“人工纠偏 Few-Shot 记忆库” ----------------

class FeedbackRuleIn(BaseModel):
    standard_name: str = "*"
    category: str = "all"
    clause_pattern: str = ""
    ai_misjudgment: str = ""
    lab_rule: str
    expected_tendency: str = "GUIDANCE"
    enabled: bool = True


class FeedbackImportIn(BaseModel):
    rules: list[FeedbackRuleIn] = []


def _rule_out(r):
    if not r:
        return None
    d = dict(r)
    d["enabled"] = bool(d.get("enabled", 1))
    d["hit_count"] = int(d.get("hit_count") or 0)
    return d


def _norm_rule_fields(body: FeedbackRuleIn) -> tuple:
    cat = (body.category or "all").strip().lower()
    if cat not in ("manual", "label", "all"):
        raise HTTPException(400, "先例适用类别必须是 manual / label / all")
    std_name = (body.standard_name or "*").strip() or "*"
    lab_rule = (body.lab_rule or "").strip()
    if not lab_rule:
        raise HTTPException(400, "实验室判标尺度与理由不能为空")
    tend = (body.expected_tendency or "GUIDANCE").strip().upper()
    if tend not in ("PASS", "FAIL", "PARTIAL", "NA", "GUIDANCE"):
        tend = "GUIDANCE"
    return (
        std_name, cat, (body.clause_pattern or "").strip(),
        (body.ai_misjudgment or "").strip(), lab_rule, tend, 1 if body.enabled else 0,
    )


@app.get("/api/feedback-rules")
def list_feedback_rules(q: str = "", standard_name: str = "", category: str = "", enabled: str = ""):
    where = ["1=1"]
    args: list = []
    if q.strip():
        like = f"%{q.strip()}%"
        where.append("(standard_name LIKE ? OR clause_pattern LIKE ? OR ai_misjudgment LIKE ? OR lab_rule LIKE ?)")
        args.extend([like, like, like, like])
    if standard_name.strip():
        where.append("standard_name LIKE ?")
        args.append(f"%{standard_name.strip()}%")
    if category.strip() in ("manual", "label", "all"):
        where.append("category=?")
        args.append(category.strip())
    if enabled in ("0", "1"):
        where.append("enabled=?")
        args.append(int(enabled))
    rows = db.query(
        f"SELECT * FROM feedback_rules WHERE {' AND '.join(where)} ORDER BY enabled DESC, hit_count DESC, id DESC",
        tuple(args),
    )
    return [_rule_out(r) for r in rows]


@app.get("/api/feedback-rules/export")
def export_feedback_rules():
    rows = db.query("SELECT standard_name,category,clause_pattern,ai_misjudgment,lab_rule,expected_tendency,enabled FROM feedback_rules ORDER BY id ASC")
    payload = {
        "schema": "cw-feedback-rules-v1",
        "exported_at": db.now(),
        "rules": [{**r, "enabled": bool(r.get("enabled", 1))} for r in rows],
    }
    return JSONResponse(
        content=payload,
        headers={"Content-Disposition": 'attachment; filename="feedback_rules_export.json"'},
    )


@app.post("/api/feedback-rules/import")
def import_feedback_rules(body: FeedbackImportIn):
    existing_rows = db.query("SELECT standard_name, category, clause_pattern, lab_rule FROM feedback_rules")
    seen = {
        (
            (r["standard_name"] or "").strip().lower(),
            (r["category"] or "all").strip().lower(),
            (r["clause_pattern"] or "").strip().lower(),
            (r["lab_rule"] or "").strip(),
        )
        for r in existing_rows
    }
    added = 0
    skipped = 0
    ts = db.now()
    for item in body.rules or []:
        if not (item.lab_rule or "").strip():
            skipped += 1
            continue
        vals = _norm_rule_fields(item)
        key = (vals[0].lower(), vals[1], vals[2].lower(), vals[4])
        if key in seen:
            skipped += 1
            continue
        db.execute(
            """INSERT INTO feedback_rules(standard_name,category,clause_pattern,ai_misjudgment,lab_rule,expected_tendency,enabled,hit_count,created_at,updated_at)
               VALUES(?,?,?,?,?,?,?,0,?,?)""",
            (*vals, ts, ts),
        )
        seen.add(key)
        added += 1
    return {"added": added, "skipped": skipped, "total": len(seen)}


@app.post("/api/feedback-rules")
def create_feedback_rule(body: FeedbackRuleIn):
    vals = _norm_rule_fields(body)
    ts = db.now()
    rid = db.execute(
        """INSERT INTO feedback_rules(standard_name,category,clause_pattern,ai_misjudgment,lab_rule,expected_tendency,enabled,hit_count,created_at,updated_at)
           VALUES(?,?,?,?,?,?,?,0,?,?)""",
        (*vals, ts, ts),
    )
    return _rule_out(db.one("SELECT * FROM feedback_rules WHERE id=?", (rid,)))


@app.put("/api/feedback-rules/{rid}")
def update_feedback_rule(rid: int, body: FeedbackRuleIn):
    if not db.one("SELECT 1 FROM feedback_rules WHERE id=?", (rid,)):
        raise HTTPException(404, "判标先例不存在")
    vals = _norm_rule_fields(body)
    db.execute(
        """UPDATE feedback_rules SET standard_name=?,category=?,clause_pattern=?,ai_misjudgment=?,lab_rule=?,expected_tendency=?,enabled=?,updated_at=?
           WHERE id=?""",
        (*vals, db.now(), rid),
    )
    return _rule_out(db.one("SELECT * FROM feedback_rules WHERE id=?", (rid,)))


@app.patch("/api/feedback-rules/{rid}/toggle")
def toggle_feedback_rule(rid: int):
    row = db.one("SELECT * FROM feedback_rules WHERE id=?", (rid,))
    if not row:
        raise HTTPException(404, "判标先例不存在")
    new_val = 0 if row.get("enabled") else 1
    db.execute("UPDATE feedback_rules SET enabled=?, updated_at=? WHERE id=?", (new_val, db.now(), rid))
    return _rule_out(db.one("SELECT * FROM feedback_rules WHERE id=?", (rid,)))


@app.delete("/api/feedback-rules/{rid}")
def delete_feedback_rule(rid: int):
    db.execute("DELETE FROM feedback_rules WHERE id=?", (rid,))
    return {"ok": True}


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
    db.execute("DELETE FROM doc_pages WHERE history_id=?", (hid,))
    db.execute("DELETE FROM chat_messages WHERE history_id=?", (hid,))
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


# ---------------- 模块 3：检查后“询问 AI”文档对话助手 ----------------

CHAT_SYSTEM_PROMPT = """你是一名严谨的轻工产品合规检测文档问答助手。
规则（必须严格遵守）：
1. 只能依据下方【已缓存的文档原文】回答用户问题，严禁凭记忆补充、猜测或编造任何数值、参数或结论。
2. 回答中提取出的每一条信息、数值、警示语或事实，都必须紧跟页码溯源标签 `[P.X]`（例如 `最大载重为 120 kg [P.5]` 或 `轮胎气压 45-65 PSI [P.12]`）。如果信息跨页，标注多个标签如 `[P.5][P.6]`。
3. 如果文档中确实没有提到用户询问的内容，请直接回答“文档中未提及”，严禁编造。
4. 回答简洁、准确、条理清晰，优先列出原文数值与关键句。"""


class ChatIn(BaseModel):
    question: str


def _build_doc_context_text(pages: list[dict], max_chars: int = 120000) -> str:
    blocks = []
    used = 0
    for p in pages:
        blk = f"--- [P.{p['page_no']}] ({p['file_name']}) ---\n{p['text']}"
        if used + len(blk) > max_chars:
            blocks.append("...（后续页面超出上下文上限已截断）")
            break
        blocks.append(blk)
        used += len(blk)
    return "\n\n".join(blocks)


@app.get("/api/history/{hid}/chat")
def get_history_chat(hid: int):
    rec = _get_hist(hid)
    pages = db.get_doc_pages(hid)
    return {
        "messages": db.get_chat_messages(hid),
        "page_count": len(pages),
        "files": rec.get("file_refs") or [],
    }


@app.delete("/api/history/{hid}/chat")
def clear_history_chat(hid: int):
    _get_hist(hid)
    db.clear_chat_messages(hid)
    return {"ok": True}


@app.post("/api/history/{hid}/chat")
def ask_history_chat(hid: int, body: ChatIn):
    rec = _get_hist(hid)
    question = (body.question or "").strip()
    if not question:
        raise HTTPException(400, "请输入您想咨询的问题")
    cfg = db.one("SELECT * FROM api_configs WHERE is_active=1")
    if not cfg or not cfg.get("model"):
        raise HTTPException(400, "请先在【API 设置】中配置接口并选择模型")

    pages = db.get_doc_pages(hid)
    if not pages:
        raise HTTPException(400, "该历史记录暂无缓存的文档页面文本（V1 旧记录或纯图片记录），请重新核查后使用文档问答。")

    doc_text = _build_doc_context_text(pages)
    prev_msgs = db.get_chat_messages(hid)[-12:]
    messages = [
        {"role": "system", "content": CHAT_SYSTEM_PROMPT + f"\n\n【文档信息】单号：{rec.get('order_no') or '-'}，依据标准：{rec.get('standard_name') or '-'}\n\n【已缓存的文档原文】\n{doc_text}"},
    ]
    for m in prev_msgs:
        if m["role"] in ("user", "assistant"):
            messages.append({"role": m["role"], "content": m["content"]})
    messages.append({"role": "user", "content": question})

    db.add_chat_message(hid, "user", question)

    def _gen():
        content_buf = []
        reasoning_buf = []
        try:
            for ev in llm.chat_stream(cfg, cfg["model"], messages, stall_timeout=llm.BATCH_STALL_TIMEOUT):
                if ev["type"] == "reasoning":
                    reasoning_buf.append(ev["delta"])
                    yield batch_checker.sse_format("reasoning", {"delta": ev["delta"]})
                else:
                    content_buf.append(ev["delta"])
                    yield batch_checker.sse_format("delta", {"delta": ev["delta"]})
            full_content = "".join(content_buf).strip() or "（模型未返回内容）"
            full_reasoning = "".join(reasoning_buf)
            msg_id = db.add_chat_message(hid, "assistant", full_content, full_reasoning)
            yield batch_checker.sse_format("done", {
                "id": msg_id, "role": "assistant", "content": full_content,
                "reasoning": full_reasoning, "created_at": db.now(),
            })
        except Exception as e:
            err = llm.friendly_error(e)
            yield batch_checker.sse_format("error", {"error": err})

    return StreamingResponse(
        _gen(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ---------------- 模块 4：PDF 语种识别 & 原页按需高清渲染（支持证据红框高亮） ----------------

@app.get("/api/files/{fid}/languages")
def get_uploaded_pdf_languages(fid: str):
    path = _upload_path(fid)
    if parsers.kind_of(path) != "pdf":
        raise HTTPException(400, "该文件不是 PDF，无法进行页级语种识别")
    try:
        return parsers.detect_pdf_page_languages(path)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/files/{fid}/page/{page_no}")
def render_uploaded_pdf_page(fid: str, page_no: int, dpi: int = 160, highlight_query: str = ""):
    path = _upload_path(fid)
    if parsers.kind_of(path) != "pdf":
        raise HTTPException(400, "该文件不是 PDF，无法按页渲染")
    try:
        png = parsers.render_pdf_page(path, page_no, dpi=dpi, highlight_query=highlight_query)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return Response(png, media_type="image/png", headers={"Cache-Control": "private, max-age=300"})


@app.get("/api/history/{hid}/page/{page_no}")
def render_history_pdf_page(
    hid: int, page_no: int, file_id: str = "", file_name: str = "", dpi: int = 160, highlight_query: str = ""
):
    rec = _get_hist(hid)
    refs = rec.get("file_refs") or []
    pdfs = [r for r in refs if r.get("type") == "pdf" and r.get("id")]
    if not pdfs:
        raise HTTPException(404, "该核查记录未关联可预览的 PDF 原文件（可能为旧版记录或原文件已过期）")
    target = None
    if file_id:
        target = next((r for r in pdfs if r["id"] == file_id), None)
    if not target and file_name:
        target = next((r for r in pdfs if r["name"] == file_name), None)
    if not target:
        target = pdfs[0]
    path = _upload_path(target["id"])
    try:
        png = parsers.render_pdf_page(path, page_no, dpi=dpi, highlight_query=highlight_query)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return Response(png, media_type="image/png", headers={"Cache-Control": "private, max-age=300"})


# ---------------- 模块 6：健康检查与 GitHub 零 Git 热更新 ----------------

class UpdateConfigIn(BaseModel):
    repo: str = ""
    branch: str = ""
    auto_check: bool | None = None


@app.get("/api/health")
def health():
    return {"ok": True, "version": updater.get_version()}


@app.get("/api/update/status")
def update_status():
    return updater.get_status()


@app.post("/api/update/check")
def update_check():
    return updater.check_update()


@app.put("/api/update/config")
def update_config(body: UpdateConfigIn):
    payload = {}
    if body.repo:
        payload["repo"] = body.repo
    if body.branch:
        payload["branch"] = body.branch
    if body.auto_check is not None:
        payload["auto_check"] = body.auto_check
    try:
        return updater.save_config(payload)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/update/apply")
def update_apply():
    try:
        return updater.apply_update()
    except Exception as e:
        raise HTTPException(502, f"热更新失败：{e}")


# ---------------- 前端 ----------------

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-cache"})
