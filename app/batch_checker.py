"""SSE 分批核查引擎：长文档重叠切片、实时进度推送、45 秒心跳超时、中止与失败批次断点重试。"""
import json
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from . import db, llm, parsers

CATS = {"manual": "说明书", "label": "标签"}
MAX_JOBS = 40
JOBS: dict[str, "CheckJob"] = {}
_JOBS_LOCK = threading.Lock()


def sse_format(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def build_batches(files: list[dict], batch_size: int = 5, overlap: int = 1) -> list[dict]:
    """将待核查文件切分为 4~6 页的批次（相邻批次保留 1 页重叠防跨页截断）。"""
    batches = []
    non_pdfs = []
    pdf_entries = []

    for f in files:
        path = Path(f["path"])
        kind = parsers.kind_of(path)
        if kind == "pdf":
            with parsers.open_pdf(path) as d:
                total = d.page_count
            pages = parsers.parse_page_range(f.get("range"), total)
            pdf_entries.append((f, pages))
        else:
            non_pdfs.append(f)

    for f, pages in pdf_entries:
        page_chunks = parsers.slice_page_batches(pages, batch_size=batch_size, overlap=overlap)
        for chunk in page_chunks:
            subset = [{**f, "pages": chunk}]
            if non_pdfs and not batches:
                subset.extend(non_pdfs)
                non_pdfs = []
            label = (
                f"{f['name']} 第 {chunk[0]}~{chunk[-1]} 页"
                if len(chunk) > 1 else f"{f['name']} 第 {chunk[0]} 页"
            )
            batches.append({
                "index": len(batches),
                "label": label,
                "pages": chunk,
                "files_subset": subset,
                "status": "pending",
                "result": None,
                "raw": "",
                "reasoning": "",
                "error": "",
                "chars": 0,
            })

    if non_pdfs:
        label = "、".join(f["name"] for f in non_pdfs[:2]) + (" 等" if len(non_pdfs) > 2 else "")
        batches.append({
            "index": len(batches),
            "label": label,
            "pages": [],
            "files_subset": non_pdfs,
            "status": "pending",
            "result": None,
            "raw": "",
            "reasoning": "",
            "error": "",
            "chars": 0,
        })

    return batches


@dataclass
class CheckJob:
    job_id: str
    category: str
    order_no: str
    round_no: int
    parent_id: int | None
    project: str
    sids: list[int]
    std_id: int
    std_name: str
    std_content: str
    files: list[dict]
    file_refs: list[dict]
    ranges: dict
    vision: bool
    spellcheck: bool
    cfg: dict
    model: str
    sys_prompt: str
    prev_block: str
    multi_hint: str
    page_cache: list[dict]
    batches: list[dict]
    cancel_event: threading.Event = field(default_factory=threading.Event)
    history_id: int | None = None
    started_at: float = field(default_factory=time.time)
    red_flag_check: bool = False
    product_context: str = ""
    locked_items: list[dict] = field(default_factory=list)
    incremental_meta: dict | None = None
    recheck_target_clauses: list[str] = field(default_factory=list)
    feedback_rules_count: int = 0
    feedback_rule_ids: list[int] = field(default_factory=list)

    def public_batches(self) -> list[dict]:
        return [
            {
                "index": b["index"],
                "label": b["label"],
                "pages": b["pages"],
                "status": b["status"],
                "error": b["error"],
                "chars": b["chars"],
            }
            for b in self.batches
        ]


def register_job(job: CheckJob):
    with _JOBS_LOCK:
        JOBS[job.job_id] = job
        if len(JOBS) > MAX_JOBS:
            oldest = sorted(JOBS.values(), key=lambda j: j.started_at)[: len(JOBS) - MAX_JOBS]
            for j in oldest:
                JOBS.pop(j.job_id, None)


def get_job(job_id: str) -> CheckJob | None:
    with _JOBS_LOCK:
        return JOBS.get(job_id)


def _compose_batch_user_content(job: CheckJob, batch: dict, parts: list, n_img: int):
    total_b = len(job.batches)
    batch_note = ""
    if total_b > 1:
        batch_note = (
            f"\n（分批核查说明：当前为第 {batch['index'] + 1}/{total_b} 批，范围：{batch['label']}。"
            f"请对本批页面中能核查到的条款如实给出 PASS/PARTIAL 及精确物理页码；本批未出现的条款可判 FAIL 或 NA，系统将在全部批次完成后自动合并汇总。）"
        )
    ctx_block = f"\n\n## 产品配置与适用性上下文（工程师确认）\n{job.product_context.strip()}" if (job.product_context or "").strip() else ""
    inc_block = ""
    if isinstance(job.incremental_meta, dict) and job.incremental_meta.get("enabled"):
        chg = job.incremental_meta.get("changed_pages") or []
        chg_str = "、".join(f"P.{p}" for p in chg) if chg else "无"
        tgt_str = "、".join(job.recheck_target_clauses) if job.recheck_target_clauses else "请重点复查待整改条款"
        inc_block = (
            f"\n\n## ⚡ 增量复核说明（已锁定 {job.incremental_meta.get('locked_count', 0)} 项未改动已 PASS 条款）\n"
            f"- 改动/新增页码：{chg_str}\n"
            f"- 本次待重审条款清单：{tgt_str}\n"
            f"（已锁定的未改动 PASS 条款由代码层直接沿用，不必重复判定；请集中精力复核上述待重审条款及改动页波及条款。）"
        )
    header = (
        f"# 依据标准：{job.std_name}{job.multi_hint}{batch_note}\n\n"
        f"## 标准条款原文（唯一核查依据）\n{job.std_content}{ctx_block}{job.prev_block}{inc_block}\n\n"
        f"# {'客户整改后的新版' if job.parent_id else '待核查'}文件（{CATS[job.category]}，单号：{job.order_no}，第 {job.round_no} 轮）\n"
        f"本批范围：{batch['label']}。" + (f"共发送图片 {n_img} 张。" if job.vision else "")
    )
    extra = []
    if job.parent_id:
        extra.append("重点逐条对比上一轮待整改项是否已修改到位并输出 recheck 字段")
    if job.spellcheck:
        extra.append("同时检查文档拼写与语法并输出 language_issues 字段")
    if job.red_flag_check:
        extra.append("同时执行红旗风险扫雷并输出 red_flags 字段")
    tail = "\n\n请严格依据上述标准原文逐条核查" + ("，" + "，".join(extra) if extra else "") + "，并只输出系统提示要求的 JSON。"
    if job.vision:
        return [{"type": "text", "text": header}] + parts + [{"type": "text", "text": tail}]
    return "\n\n".join([header] + [p["text"] for p in parts] + [tail])


def _merge_locked_items(merged: dict | None, job: CheckJob) -> dict | None:
    locked = job.locked_items or []
    if not locked and not job.incremental_meta:
        return merged
    if merged is None:
        if not locked:
            return None
        merged = {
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
        if job.red_flag_check:
            merged["red_flags"] = []

    if locked:
        locked_map = {llm._clause_key(it.get("clause", "")): dict(it) for it in locked}
        new_items = []
        seen_locked: set[str] = set()
        for it in (merged.get("items") or []):
            k = llm._clause_key(it.get("clause", ""))
            if k in locked_map:
                if k not in seen_locked:
                    new_items.append(locked_map[k])
                    seen_locked.add(k)
            else:
                new_items.append(it)
        for it in locked:
            k = llm._clause_key(it.get("clause", ""))
            if k not in seen_locked:
                new_items.append(dict(it))
                seen_locked.add(k)
        merged["items"] = new_items
        counts = {
            "pass": sum(1 for x in new_items if (x.get("manual_status") or x.get("status")) == "PASS"),
            "partial": sum(1 for x in new_items if (x.get("manual_status") or x.get("status")) == "PARTIAL"),
            "fail": sum(1 for x in new_items if (x.get("manual_status") or x.get("status")) == "FAIL"),
            "na": sum(1 for x in new_items if (x.get("manual_status") or x.get("status")) == "NA"),
        }
        merged["summary"] = {**merged.get("summary", {}), "total": len(new_items), **counts}

    if job.incremental_meta is not None:
        merged["incremental"] = job.incremental_meta
    return merged


def _persist_job_result(job: CheckJob, hist_out_fn):
    done_batches = [b for b in job.batches if b["status"] == "done"]
    all_locked_zero_llm = (not done_batches) and bool(job.locked_items) and (not job.batches)
    if not done_batches and not all_locked_zero_llm:
        return None
    structured_list = [b["result"] for b in done_batches if b["result"]]
    merged = llm.merge_batch_results(
        structured_list,
        spellcheck=job.spellcheck,
        is_recheck=job.parent_id is not None,
        red_flag_check=job.red_flag_check,
    ) if done_batches else None
    merged = _merge_locked_items(merged, job)
    if merged is not None and job.feedback_rules_count > 0:
        merged["feedback_rules_count"] = job.feedback_rules_count
        merged["feedback_rule_ids"] = job.feedback_rule_ids
    raw_all = "\n\n".join(
        f"--- 批次 {b['index'] + 1}: {b['label']} ---\n{b['raw']}" if len(job.batches) > 1 else b["raw"]
        for b in done_batches
    )
    reasoning_all = "\n\n".join(
        f"--- 批次 {b['index'] + 1}: {b['label']} ---\n{b['reasoning']}" if len(job.batches) > 1 else b["reasoning"]
        for b in done_batches if b.get("reasoning")
    )
    s = merged["summary"] if merged else {}
    duration = round(time.time() - job.started_at, 1)

    if job.history_id is None:
        hid = db.execute(
            """INSERT INTO history(order_no,round,parent_id,project,category,standard_id,standard_ids,standard_name,standard_content,
               files,file_refs,page_ranges,mode,model,config_name,result,raw,reasoning,fail_count,partial_count,total,duration,created_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                job.order_no, job.round_no, job.parent_id, job.project, job.category, job.std_id,
                json.dumps(job.sids), job.std_name, job.std_content,
                json.dumps([f["name"] for f in job.files], ensure_ascii=False),
                json.dumps(job.file_refs, ensure_ascii=False),
                json.dumps(job.ranges, ensure_ascii=False),
                "vision" if job.vision else "text", job.model, job.cfg["name"],
                json.dumps(merged, ensure_ascii=False) if merged else None,
                raw_all, reasoning_all,
                s.get("fail", 0), s.get("partial", 0), s.get("total", 0), duration, db.now(),
            ),
        )
        job.history_id = hid
        if job.page_cache:
            db.save_doc_pages(hid, job.page_cache)
        if job.feedback_rule_ids:
            db.increment_feedback_hits(job.feedback_rule_ids)
    else:
        db.execute(
            """UPDATE history SET result=?, raw=?, reasoning=?, fail_count=?, partial_count=?, total=?, duration=? WHERE id=?""",
            (
                json.dumps(merged, ensure_ascii=False) if merged else None,
                raw_all, reasoning_all,
                s.get("fail", 0), s.get("partial", 0), s.get("total", 0), duration, job.history_id,
            ),
        )
    return hist_out_fn(db.one("SELECT * FROM history WHERE id=?", (job.history_id,)))


def run_job_stream(job: CheckJob, hist_out_fn, only_failed: bool = False, stall_timeout: float = llm.BATCH_STALL_TIMEOUT):
    """执行（或仅重试失败批次）并实时 yield SSE 事件。"""
    job.cancel_event.clear()
    total_b = len(job.batches)
    target_batches = [
        b for b in job.batches
        if (b["status"] in ("error", "aborted", "pending") if only_failed else b["status"] != "done")
    ]

    yield sse_format("job_created", {
        "job_id": job.job_id,
        "total_batches": total_b,
        "retry_mode": only_failed,
        "batches": job.public_batches(),
        "incremental": job.incremental_meta,
    })

    if not target_batches and job.locked_items and not only_failed:
        record = _persist_job_result(job, hist_out_fn)
        yield sse_format("complete", {
            "job_id": job.job_id,
            "completed_batches": 0,
            "total_batches": 0,
            "failed_batches": [],
            "batches": [],
            "record": record,
        })
        return

    for batch in target_batches:
        if job.cancel_event.is_set():
            break
        batch["status"] = "running"
        batch["error"] = ""
        batch["chars"] = 0

        # 阶段 1：渲染/提取本批页面
        extract_events = []

        def _on_prog(cur, tot, msg):
            extract_events.append({"current": cur, "total": tot, "message": msg, "batch_index": batch["index"]})

        try:
            parts, n_img, _ = parsers.build_content(batch["files_subset"], job.vision, on_progress=_on_prog)
        except Exception as e:
            batch["status"] = "error"
            batch["error"] = str(e)
            yield sse_format("batch_error", {
                "batch_index": batch["index"], "total_batches": total_b,
                "label": batch["label"], "error": batch["error"],
                "batches": job.public_batches(),
            })
            continue

        for ev in extract_events:
            yield sse_format("extract_progress", ev)

        if job.cancel_event.is_set():
            batch["status"] = "aborted"
            break

        # 阶段 2：流式调用 LLM
        yield sse_format("batch_start", {
            "batch_index": batch["index"],
            "total_batches": total_b,
            "label": batch["label"],
            "pages": batch["pages"],
            "message": f"正在核查 {batch['label']}（批次 {batch['index'] + 1}/{total_b}）",
            "batches": job.public_batches(),
        })

        user_content = _compose_batch_user_content(job, batch, parts, n_img)
        messages = [
            {"role": "system", "content": job.sys_prompt},
            {"role": "user", "content": user_content},
        ]

        content_buf = []
        reasoning_buf = []
        last_emit = time.monotonic()
        b_start = time.monotonic()

        try:
            for ev in llm.chat_stream(job.cfg, job.model, messages, stall_timeout=stall_timeout, cancel_event=job.cancel_event):
                if ev["type"] == "reasoning":
                    reasoning_buf.append(ev["delta"])
                else:
                    content_buf.append(ev["delta"])
                now_m = time.monotonic()
                if now_m - last_emit >= 0.25:
                    last_emit = now_m
                    c_len = sum(len(x) for x in content_buf)
                    r_text = "".join(reasoning_buf)
                    batch["chars"] = c_len
                    yield sse_format("batch_delta", {
                        "batch_index": batch["index"],
                        "total_batches": total_b,
                        "chars": c_len,
                        "reasoning_chars": len(r_text),
                        "reasoning_tail": r_text[-240:] if r_text else "",
                        "elapsed": round(now_m - b_start, 1),
                    })

            raw_text = "".join(content_buf)
            reasoning_text = "".join(reasoning_buf)
            if not raw_text.strip():
                raise RuntimeError("模型返回了空内容，请重试该批次或更换模型")

            batch["raw"] = raw_text
            batch["reasoning"] = reasoning_text
            batch["chars"] = len(raw_text)
            batch["result"] = llm.extract_json(raw_text)
            batch["status"] = "done"

            yield sse_format("batch_done", {
                "batch_index": batch["index"],
                "total_batches": total_b,
                "label": batch["label"],
                "chars": len(raw_text),
                "reasoning_chars": len(reasoning_text),
                "item_count": len((batch["result"] or {}).get("items") or []),
                "batches": job.public_batches(),
            })
        except llm.CheckAbortedError:
            batch["status"] = "aborted"
            batch["error"] = "已中止"
            break
        except Exception as e:
            batch["status"] = "error"
            batch["error"] = llm.friendly_error(e)
            yield sse_format("batch_error", {
                "batch_index": batch["index"],
                "total_batches": total_b,
                "label": batch["label"],
                "error": batch["error"],
                "batches": job.public_batches(),
            })

    # 汇总持久化
    record = _persist_job_result(job, hist_out_fn)
    failed = [b["index"] for b in job.batches if b["status"] == "error"]
    done_cnt = sum(1 for b in job.batches if b["status"] == "done")

    if job.cancel_event.is_set():
        yield sse_format("aborted", {
            "job_id": job.job_id,
            "completed_batches": done_cnt,
            "total_batches": total_b,
            "batches": job.public_batches(),
            "record": record,
            "message": f"核查已中止，已保留 {done_cnt}/{total_b} 个已完成批次结果。",
        })
    else:
        yield sse_format("complete", {
            "job_id": job.job_id,
            "completed_batches": done_cnt,
            "total_batches": total_b,
            "failed_batches": failed,
            "batches": job.public_batches(),
            "record": record,
        })
