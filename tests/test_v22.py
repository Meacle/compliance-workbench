"""V2.2.0 增量升级单元测试：页级差异与增量复核锁定、Module 0 重试防呆与 suggested_copy 保留、跨载体一致性稽核、产品配置智能画像与红旗风险扫雷。"""
import io
import json

import pymupdf as fitz
import pytest
from docx import Document
from fastapi.testclient import TestClient
from PIL import Image

from app import batch_checker, db, llm, main, parsers, report


@pytest.fixture()
def test_env(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    upload_dir = data_dir / "uploads"
    db_path = data_dir / "workbench.db"
    monkeypatch.setattr(db, "DATA_DIR", data_dir)
    monkeypatch.setattr(db, "UPLOAD_DIR", upload_dir)
    monkeypatch.setattr(db, "DB_PATH", db_path)
    db.init()
    batch_checker.JOBS.clear()
    with TestClient(main.app) as client:
        yield client, tmp_path


def _make_pdf_bytes(page_texts: list[str]) -> bytes:
    doc = fitz.open()
    for t in page_texts:
        p = doc.new_page(width=595, height=842)
        if t:
            p.insert_text((60, 100), t, fontsize=11, fontname="helv")
    buf = doc.tobytes()
    doc.close()
    return buf


def _make_png_bytes(color=(220, 220, 220)) -> bytes:
    im = Image.new("RGB", (120, 80), color)
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def _parse_sse(text: str) -> list[tuple[str, dict]]:
    events = []
    for block in text.strip().split("\n\n"):
        ev_name, data_str = "", ""
        for line in block.splitlines():
            if line.startswith("event:"):
                ev_name = line[6:].strip()
            elif line.startswith("data:"):
                data_str = line[5:].strip()
        if ev_name and data_str:
            events.append((ev_name, json.loads(data_str)))
    return events


def _seed_config(text_only=False, model="gpt-4o", base_url="https://api.openai.com/v1"):
    cid = db.execute(
        "INSERT INTO api_configs(name,base_url,api_key,model,models,is_active,text_only) VALUES(?,?,?,?,?,?,?)",
        ("测试接口", base_url, "sk-test", model, json.dumps([model]), 1, 1 if text_only else 0),
    )
    return cid


def _seed_standard(code="ISO 4210-2 TEST", content="6.1 Max weight\n6.2 Brake warning\n6.3 Address"):
    return db.execute(
        "INSERT INTO standards(code,category,content,note,updated_at) VALUES(?,?,?,?,?)",
        (code, "manual", content, "", db.now()),
    )


def test_diff_pdf_pages_handles_changed_unchanged_added_removed_and_scan():
    old_pages = [
        {"page_no": 1, "text": "Safety instructions: maximum user weight is 120 kg."},
        {"page_no": 2, "text": "Brake check before every ride. Tighten bolts properly."},
        {"page_no": 3, "text": "Old appendix text removed in v2."},
        {"page_no": 4, "text": ""},  # 扫描页
    ]
    new_pages = [
        {"page_no": 1, "text": "Safety instructions: maximum user weight is 120 kg."},
        {"page_no": 2, "text": "Brake check before every ride. NEW torque value 8 Nm added!"},
        {"page_no": 4, "text": ""},  # 双方无文字层 -> 保守视为变动
        {"page_no": 5, "text": "New warranty page added."},
    ]
    diff = parsers.diff_pdf_pages(old_pages, new_pages)
    assert diff["unchanged_pages"] == [1]
    assert 2 in diff["changed_pages"]
    assert 4 in diff["changed_pages"]
    assert diff["added_pages"] == [5]
    assert 5 in diff["changed_pages"]
    assert diff["removed_pages"] == [3]
    assert "改动/新增" in diff["summary"]


def test_incremental_recheck_locks_unchanged_pass_and_respects_unlock(test_env, monkeypatch):
    client, _ = test_env
    _seed_config(text_only=True, model="deepseek/deepseek-chat", base_url="https://magpie.example/v1")
    sid = _seed_standard()

    # 第 1 轮历史记录（带页级缓存）
    prev_result = {
        "summary": {"total": 4, "pass": 2, "partial": 0, "fail": 1, "na": 1, "overall_comment": "R1"},
        "reviewed": True,
        "items": [
            {"clause": "6.1", "requirement_cn": "最大载重", "status": "PASS", "manual_status": "PASS", "location": "第 1 页", "manual_quote": "max weight 120 kg", "gap_analysis": "符合", "standard_text": "", "suggested_copy": ""},
            {"clause": "6.2", "requirement_cn": "刹车警示", "status": "PASS", "manual_status": "PASS", "location": "P.2", "manual_quote": "check brakes", "gap_analysis": "符合", "standard_text": "", "suggested_copy": ""},
            {"clause": "6.3", "requirement_cn": "制造商地址", "status": "FAIL", "manual_status": "FAIL", "location": "未找到", "manual_quote": "", "gap_analysis": "缺失地址", "standard_text": "", "suggested_copy": "Manufacturer: [Address]"},
            {"clause": "6.4", "requirement_cn": "无页码通过项", "status": "PASS", "manual_status": "PASS", "location": "封面", "manual_quote": "OK", "gap_analysis": "符合", "standard_text": "", "suggested_copy": ""},
        ],
    }
    prev_id = db.execute(
        """INSERT INTO history(order_no,round,parent_id,project,category,standard_id,standard_ids,standard_name,standard_content,
           files,file_refs,page_ranges,mode,model,config_name,result,raw,reasoning,fail_count,partial_count,total,duration,created_at)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        ("ORD-INC-1", 1, None, "Bike X1", "manual", sid, json.dumps([sid]), "ISO 4210-2", "content",
         json.dumps(["v1.pdf"]), "[]", "{}", "text", "deepseek/deepseek-chat", "测试接口",
         json.dumps(prev_result, ensure_ascii=False), "", "", 1, 0, 4, 1.0, db.now()),
    )
    db.save_doc_pages(prev_id, [
        {"page_no": 1, "file_name": "v1.pdf", "text": "Safety guide maximum user weight 120 kg unchanged text"},
        {"page_no": 2, "file_name": "v1.pdf", "text": "Brake inspection warning original text here"},
    ])
    db.upsert_order("ORD-INC-1", "Bike X1")

    # 上传新版 PDF（第 1 页完全未动，第 2 页有改动）
    pdf_v2 = _make_pdf_bytes([
        "Safety guide maximum user weight 120 kg unchanged text",
        "Brake inspection warning UPDATED with hydraulic fluid notice 10 Nm",
    ])
    up = client.post("/api/upload", files={"files": ("v2.pdf", pdf_v2, "application/pdf")})
    assert up.status_code == 200
    fid = up.json()[0]["id"]

    # 直接测试 plan_incremental_recheck（含解锁测试）
    prev_rec = main._get_hist(prev_id)
    new_pages = [
        {"page_no": 1, "file_name": "v2.pdf", "text": "Safety guide maximum user weight 120 kg unchanged text"},
        {"page_no": 2, "file_name": "v2.pdf", "text": "Brake inspection warning UPDATED with hydraulic fluid notice 10 Nm"},
    ]
    plan = main.plan_incremental_recheck(prev_rec, new_pages, unlock_clauses=[])
    assert plan["enabled"] is True
    assert [x["clause"] for x in plan["locked_items"]] == ["6.1"]
    assert plan["locked_items"][0]["inherited_from_prev"] is True
    assert plan["locked_items"][0]["lock_reason"] == "上轮已通过且原页未改动"
    assert set(plan["recheck_clauses"]) == {"6.2", "6.3", "6.4"}

    plan_unlocked = main.plan_incremental_recheck(prev_rec, new_pages, unlock_clauses=["6.1"])
    assert plan_unlocked["locked_items"] == []
    assert "6.1" in plan_unlocked["recheck_clauses"]

    # 模拟 LLM 试图把已锁定的 6.1 改判为 FAIL -> 必须被代码层拦截并保持 PASS 锁定
    fake_llm_json = json.dumps({
        "summary": {"overall_comment": "R2 done"},
        "items": [
            {"clause": "6.1", "requirement_cn": "最大载重", "status": "FAIL", "location": "第 1 页", "manual_quote": "", "gap_analysis": "LLM随机误判", "standard_text": ""},
            {"clause": "6.2", "requirement_cn": "刹车警示", "status": "PASS", "location": "第 2 页", "manual_quote": "10 Nm", "gap_analysis": "符合", "standard_text": ""},
            {"clause": "6.3", "requirement_cn": "制造商地址", "status": "PASS", "location": "第 2 页", "manual_quote": "Addr", "gap_analysis": "已补全", "standard_text": ""},
            {"clause": "6.4", "requirement_cn": "无页码通过项", "status": "PASS", "location": "封面", "manual_quote": "OK", "gap_analysis": "符合", "standard_text": ""},
        ],
        "recheck": {"overall_diff": "6.3已整改", "rectifications": [], "other_changes": []},
        "red_flags": [],
    }, ensure_ascii=False)
    monkeypatch.setattr(llm, "chat_stream", lambda *a, **kw: iter([{"type": "content", "delta": fake_llm_json}]))

    resp = client.post("/api/check/stream", json={
        "category": "manual",
        "standard_ids": [sid],
        "order_no": "ORD-INC-1",
        "mode": "text",
        "parent_id": prev_id,
        "incremental_recheck": True,
        "red_flag_check": True,
        "files": [{"id": fid, "range": ""}],
    })
    assert resp.status_code == 200
    evs = _parse_sse(resp.text)
    comp = next(d for e, d in evs if e == "complete")
    rec = comp["record"]
    items_by_c = {x["clause"]: x for x in rec["result"]["items"]}
    assert items_by_c["6.1"]["status"] == "PASS"
    assert items_by_c["6.1"]["inherited_from_prev"] is True
    assert rec["result"]["incremental"]["locked_count"] == 1
    assert rec["result"]["incremental"]["recheck_count"] == 3

    # 验证导出 Word 报告包含“沿用上轮”
    docx_bytes = report.build_report(rec)
    doc = Document(io.BytesIO(docx_bytes))
    full_txt = "\n".join(c.text for t in doc.tables for row in t.rows for c in row.cells)
    assert "沿用上轮" in full_txt


def test_incremental_all_locked_zero_llm_path(test_env, monkeypatch):
    client, _ = test_env
    _seed_config(text_only=True, model="deepseek/deepseek-chat", base_url="https://magpie.example/v1")
    sid = _seed_standard()

    prev_result = {
        "summary": {"total": 1, "pass": 1, "partial": 0, "fail": 0, "na": 0, "overall_comment": "All pass"},
        "reviewed": True,
        "items": [
            {"clause": "6.1", "requirement_cn": "最大载重", "status": "PASS", "manual_status": "PASS", "location": "第 1 页", "manual_quote": "120 kg", "gap_analysis": "符合", "standard_text": "", "suggested_copy": ""},
        ],
    }
    prev_id = db.execute(
        """INSERT INTO history(order_no,round,parent_id,project,category,standard_id,standard_ids,standard_name,standard_content,
           files,file_refs,page_ranges,mode,model,config_name,result,raw,reasoning,fail_count,partial_count,total,duration,created_at)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        ("ORD-ZERO", 1, None, "Item Z", "manual", sid, json.dumps([sid]), "ISO TEST", "c",
         json.dumps(["z1.pdf"]), "[]", "{}", "text", "deepseek/deepseek-chat", "测试接口",
         json.dumps(prev_result, ensure_ascii=False), "", "", 0, 0, 1, 0.5, db.now()),
    )
    db.save_doc_pages(prev_id, [{"page_no": 1, "file_name": "z1.pdf", "text": "Unchanged content 120 kg"}])

    up = client.post("/api/upload", files={"files": ("z2.pdf", _make_pdf_bytes(["Unchanged content 120 kg"]), "application/pdf")})
    fid = up.json()[0]["id"]

    def _boom(*a, **kw):
        raise AssertionError("All-locked incremental recheck must NOT invoke LLM!")

    monkeypatch.setattr(llm, "chat_stream", _boom)

    resp = client.post("/api/check/stream", json={
        "category": "manual",
        "standard_ids": [sid],
        "order_no": "ORD-ZERO",
        "mode": "text",
        "parent_id": prev_id,
        "incremental_recheck": True,
        "files": [{"id": fid, "range": ""}],
    })
    assert resp.status_code == 200
    evs = _parse_sse(resp.text)
    comp = next(d for e, d in evs if e == "complete")
    assert comp["total_batches"] == 0
    rec = comp["record"]
    assert rec["result"]["items"][0]["inherited_from_prev"] is True
    assert rec["result"]["incremental"]["locked_count"] == 1
    assert rec["result"]["incremental"]["recheck_count"] == 0


def test_module0_retry_text_only_guard_and_suggested_copy_merge(test_env):
    client, _ = test_env
    # 1. merge_batch_results 保留 suggested_copy
    r1 = {
        "summary": {"overall_comment": "b1"},
        "items": [{"clause": "5.1", "status": "FAIL", "requirement_cn": "警示", "gap_analysis": "缺失", "standard_text": "S", "suggested_copy": "WARNING: Keep away [XX]."}],
    }
    r2 = {
        "summary": {"overall_comment": "b2"},
        "items": [{"clause": "5.1", "status": "PARTIAL", "requirement_cn": "警示", "gap_analysis": "不完整", "standard_text": "", "suggested_copy": ""}],
    }
    merged = llm.merge_batch_results([r1, r2], red_flag_check=True)
    assert merged["items"][0]["status"] == "PARTIAL"
    assert merged["items"][0]["suggested_copy"] == "WARNING: Keep away [XX]."
    assert merged["items"][0]["standard_text"] == "S"
    assert merged["red_flags"] == []

    # 2. retry_check_job 复核 text_only 开关
    cid = _seed_config(text_only=False, model="openai/gpt-4o", base_url="https://magpie.example/v1")
    cfg = db.one("SELECT * FROM api_configs WHERE id=?", (cid,))
    job = batch_checker.CheckJob(
        job_id="job-retry-guard", category="manual", order_no="ORD-R", round_no=1, parent_id=None,
        project="P", sids=[1], std_id=1, std_name="STD", std_content="C", files=[], file_refs=[],
        ranges={}, vision=True, spellcheck=False, cfg=cfg, model="openai/gpt-4o",
        sys_prompt="sys", prev_block="", multi_hint="", page_cache=[], batches=[],
    )
    batch_checker.register_job(job)
    # 切换该配置为 text_only=1 后再调用 retry -> 必须 HTTP 400 拦截
    db.execute("UPDATE api_configs SET text_only=1 WHERE id=?", (cid,))
    r = client.post("/api/check/job-retry-guard/retry")
    assert r.status_code == 400
    assert "纯文本" in r.json()["detail"]


def test_consistency_audit_text_only_guard_and_docx_export(test_env, monkeypatch):
    client, _ = test_env
    _seed_config(text_only=True, model="deepseek/deepseek-chat", base_url="https://magpie.example/v1")

    up_pdf = client.post("/api/upload", files={"files": ("manual.pdf", _make_pdf_bytes(["Model X1, Max load 120 kg, 250W EPAC"]), "application/pdf")})
    pdf_id = up_pdf.json()[0]["id"]
    up_img = client.post("/api/upload", files={"files": ("nameplate.png", _make_png_bytes(), "image/png")})
    img_id = up_img.json()[0]["id"]

    # 纯文本模型 + 纯图片无补充文字 -> 必须 HTTP 400 防呆拦截
    bad = client.post("/api/consistency/audit", json={
        "order_no": "CON-001",
        "project": "EPAC X1",
        "mode": "auto",
        "carriers": [
            {"role": "manual", "file_id": pdf_id},
            {"role": "label", "file_id": img_id, "manual_text": ""},
        ],
    })
    assert bad.status_code == 400
    assert "纯文本模型" in bad.json()["detail"] and "粘贴" in bad.json()["detail"]

    # 补充铭牌文字兜底 -> 正常完成、落库并导出 Word 报告
    fake_audit_json = json.dumps({
        "summary": {"overall_comment": "发现最大载重参数冲突（120 kg vs 100 kg）。"},
        "rows": [
            {
                "dimension": "最大载重/用户体重 (Max User Weight / Load)",
                "status": "CONFLICT",
                "values": [
                    {"role": "manual", "file_name": "manual.pdf", "value": "120 kg", "quote": "Max load 120 kg", "location": "P.1"},
                    {"role": "label", "file_name": "nameplate.png", "value": "100 kg", "quote": "MAX LOAD: 100 kg", "location": "人工录入"},
                ],
                "analysis": "说明书写 120 kg，铭牌写 100 kg，不一致，建议统一修正。",
            },
            {
                "dimension": "型号/货号 (Model / Item No.)",
                "status": "MATCH",
                "values": [
                    {"role": "manual", "file_name": "manual.pdf", "value": "X1", "quote": "Model X1", "location": "P.1"},
                    {"role": "label", "file_name": "nameplate.png", "value": "X1", "quote": "MODEL: X1", "location": "人工录入"},
                ],
                "analysis": "型号一致。",
            },
            {
                "dimension": "进口商 / 欧代 / 英代信息",
                "status": "PARTIAL",
                "values": [
                    {"role": "manual", "file_name": "manual.pdf", "value": "未提及", "quote": "", "location": ""},
                    {"role": "label", "file_name": "nameplate.png", "value": "EU Rep GmbH", "quote": "EU Rep GmbH", "location": "人工录入"},
                ],
                "analysis": "说明书缺失欧代信息。",
            },
        ],
    }, ensure_ascii=False)
    monkeypatch.setattr(llm, "chat_with_reasoning", lambda *a, **kw: (fake_audit_json, "thinking..."))

    ok = client.post("/api/consistency/audit", json={
        "order_no": "CON-001",
        "project": "EPAC X1",
        "mode": "auto",
        "custom_fields": ["轮胎气压"],
        "carriers": [
            {"role": "manual", "file_id": pdf_id},
            {"role": "label", "file_id": img_id, "manual_text": "MODEL: X1, MAX LOAD: 100 kg, EU Rep GmbH"},
        ],
    })
    assert ok.status_code == 200
    audit = ok.json()
    assert audit["conflict_count"] == 1
    assert audit["partial_count"] == 1
    assert audit["match_count"] == 1

    lst = client.get("/api/consistency/audits")
    assert lst.status_code == 200 and len(lst.json()) == 1

    exp = client.get(f"/api/consistency/audits/{audit['id']}/export")
    assert exp.status_code == 200
    doc = Document(io.BytesIO(exp.content))
    txt = "\n".join(c.text for t in doc.tables for row in t.rows for c in row.cells)
    assert "CON-001" in txt and "120 kg" in txt and "100 kg" in txt and "冲突" in txt


def test_product_profile_and_red_flags_and_legacy_compat(test_env, monkeypatch):
    client, _ = test_env
    _seed_config(text_only=True, model="deepseek/deepseek-chat", base_url="https://magpie.example/v1")
    up = client.post("/api/upload", files={"files": ("row.pdf", _make_pdf_bytes(["Home Rowing Machine Class H, Aluminum frame, No battery"]), "application/pdf")})
    fid = up.json()[0]["id"]

    fake_profile = json.dumps({
        "profile": {
            "category": "健身器材-划船机",
            "frame_material": "铝合金",
            "brake_type": "磁控阻力",
            "foldable": "是",
            "quick_release": "否",
            "is_epac": "否",
            "fitness_class": "Class H 家用",
            "target_user": "成人",
            "summary": "家用磁控铝合金折叠划船机。",
        },
        "suggested_na_clauses": [
            {"category": "电池与充电器警示", "reason": "非电助力产品，无内置电池"}
        ],
    }, ensure_ascii=False)
    monkeypatch.setattr(llm, "chat_with_reasoning", lambda *a, **kw: (fake_profile, ""))
    prof = client.post("/api/profile", json={"files": [{"id": fid, "range": ""}], "mode": "text"})
    assert prof.status_code == 200
    data = prof.json()
    assert data["profile"]["fitness_class"] == "Class H 家用"
    assert "电池与充电器警示" in data["context_text"]

    # red_flags 解析与跨批去重
    b1 = llm.extract_json(json.dumps({
        "summary": {"overall_comment": "b1"},
        "items": [{"clause": "1", "status": "PASS", "requirement_cn": "r", "gap_analysis": "", "standard_text": "", "location": "P.1", "manual_quote": ""}],
        "red_flags": [
            {"category": "低标高宣/越界用途", "severity": "高", "location": "第 1 页", "title": "家用宣称商用", "detail": "Class H 写 commercial gym", "quote": "for commercial gym"},
        ],
    }, ensure_ascii=False))
    b2 = llm.extract_json(json.dumps({
        "summary": {"overall_comment": "b2"},
        "items": [{"clause": "1", "status": "PASS", "requirement_cn": "r", "gap_analysis": "", "standard_text": "", "location": "P.1", "manual_quote": ""}],
        "red_flags": [
            {"category": "低标高宣/越界用途", "severity": "HIGH", "location": "第 1 页", "title": "家用宣称商用", "detail": "dup", "quote": "for commercial gym"},
            {"category": "危险机翻/语义反转", "severity": "MEDIUM", "location": "第 4 页", "title": "误译过度拧紧", "detail": "Tighten tightly", "quote": "Tighten tightly"},
        ],
    }, ensure_ascii=False))
    merged = llm.merge_batch_results([b1, b2], red_flag_check=True)
    assert len(merged["red_flags"]) == 2
    assert merged["red_flags"][0]["severity"] == "HIGH"

    # 新记录含 red_flags 导出 Word 正常包含红旗警示
    new_rec = {
        "id": 99, "order_no": "RF-1", "project": "Row", "category": "manual",
        "standard_name": "EN ISO 20957", "standard_content": "", "files": ["row.pdf"],
        "page_ranges": {}, "mode": "text", "model": "m", "config_name": "c",
        "created_at": "2026-12-24 12:00:00", "result": merged,
    }
    rf_doc = Document(io.BytesIO(report.build_report(new_rec)))
    rf_txt = "\n".join(p.text for p in rf_doc.paragraphs)
    assert "红旗风险警示" in rf_txt

    # 旧记录无 red_flags / incremental / suggested_copy 向后兼容导出正常
    legacy_rec = {
        "id": 1, "order_no": "LEG-1", "project": "Legacy", "category": "manual",
        "standard_name": "ISO", "standard_content": "Clause 1 test", "files": ["old.pdf"],
        "page_ranges": {}, "mode": "text", "model": "m", "config_name": "c",
        "created_at": "2026-12-01 10:00:00",
        "result": {
            "summary": {"total": 1, "pass": 1, "partial": 0, "fail": 0, "na": 0, "overall_comment": "ok"},
            "items": [{"clause": "1", "status": "PASS", "requirement_cn": "r", "gap_analysis": "", "standard_text": "Clause 1 test", "location": "P.1", "manual_quote": "ok"}],
        },
    }
    leg_doc = Document(io.BytesIO(report.build_report(legacy_rec)))
    assert len(leg_doc.tables) >= 3
