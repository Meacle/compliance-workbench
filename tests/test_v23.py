"""V2.3.0 增量升级单元测试：VLM 视觉专项审图、人工纠偏 Few-Shot 记忆库、8001 标准库快照导入。"""
import io
import json
import zipfile

import pymupdf as fitz
import pytest
from docx import Document
from fastapi.testclient import TestClient
from PIL import Image

from app import batch_checker, db, llm, main, parsers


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


def _seed_config(text_only=False, model="openai/gpt-4o", base_url="https://magpie.example/v1"):
    return db.execute(
        "INSERT INTO api_configs(name,base_url,api_key,model,models,is_active,text_only) VALUES(?,?,?,?,?,?,?)",
        ("测试接口", base_url, "sk-test", model, json.dumps([model]), 1, 1 if text_only else 0),
    )


def _make_png_bytes(size=(240, 120), color=(240, 240, 240)) -> bytes:
    im = Image.new("RGB", size, color)
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def _make_pdf_bytes(num_pages: int = 2) -> bytes:
    doc = fitz.open()
    for i in range(1, num_pages + 1):
        p = doc.new_page(width=595, height=842)
        p.insert_text((60, 100), f"Page {i} Fig. {i} Step {i}: Tighten bolt A and bolt B.", fontsize=11, fontname="helv")
    buf = doc.tobytes()
    doc.close()
    return buf


def _make_zip(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, content in entries.items():
            zf.writestr(name, content)
    return buf.getvalue()


def test_feedback_rules_crud_isolation_topk_hit_count_and_json_io(test_env, monkeypatch):
    client, _ = test_env
    _seed_config(text_only=True, model="deepseek/deepseek-chat", base_url="https://magpie.example/v1")
    sid = db.execute(
        "INSERT INTO standards(code,category,content,note,updated_at) VALUES(?,?,?,?,?)",
        ("ISO 4210-2:2023", "manual", "5.7 Warning wording", "", db.now()),
    )

    # CRUD
    r_spec = client.post("/api/feedback-rules", json={
        "standard_name": "ISO 4210-2", "category": "manual", "clause_pattern": "5.7",
        "ai_misjudgment": "要求逐字一致", "lab_rule": "允许等同语义表述，覆盖要素即可判 PASS",
        "expected_tendency": "PASS", "enabled": True,
    })
    assert r_spec.status_code == 200
    rid_spec = r_spec.json()["id"]

    # 其他标准与禁用规则不应命中
    client.post("/api/feedback-rules", json={
        "standard_name": "EN 71-1", "category": "manual", "clause_pattern": "Toys",
        "lab_rule": "玩具规则不应注入自行车", "expected_tendency": "GUIDANCE", "enabled": True,
    })
    r_dis = client.post("/api/feedback-rules", json={
        "standard_name": "*", "category": "all", "clause_pattern": "disabled",
        "lab_rule": "暂停规则不应注入", "expected_tendency": "GUIDANCE", "enabled": False,
    })
    assert r_dis.status_code == 200

    # 添加 14 条通用规则测试 Top-12 截断防膨胀
    for i in range(14):
        client.post("/api/feedback-rules", json={
            "standard_name": "*", "category": "all", "clause_pattern": f"GEN-{i}",
            "lab_rule": f"通用先例尺度 #{i}", "expected_tendency": "GUIDANCE", "enabled": True,
        })

    matched = db.match_feedback_rules("ISO 4210-2:2023", "manual", max_rules=12)
    assert len(matched) == 12
    assert matched[0]["id"] == rid_spec  # 精确匹配/子串匹配优先于通用 '*'
    assert all("玩具规则" not in m["lab_rule"] and "暂停规则" not in m["lab_rule"] for m in matched)

    # 校验实际注入 system prompt 与 hit_count 递增
    captured_sys = {}

    def _fake_chat(cfg, model, messages, **kw):
        captured_sys["text"] = messages[0]["content"]
        return json.dumps({
            "summary": {"overall_comment": "ok"},
            "items": [{"clause": "5.7", "status": "PASS", "requirement_cn": "警示", "gap_analysis": "", "standard_text": "S", "location": "P.1", "manual_quote": "ok"}],
        }, ensure_ascii=False), ""

    monkeypatch.setattr(llm, "chat_with_reasoning", _fake_chat)
    up = client.post("/api/upload", files={"files": ("m.pdf", _make_pdf_bytes(1), "application/pdf")})
    fid = up.json()[0]["id"]
    chk = client.post("/api/check", json={
        "category": "manual", "standard_ids": [sid], "order_no": "FB-001", "mode": "text",
        "files": [{"id": fid, "range": ""}],
    })
    assert chk.status_code == 200
    assert "实验室历史判标先例" in captured_sys["text"]
    assert "允许等同语义表述" in captured_sys["text"]
    assert "玩具规则不应注入" not in captured_sys["text"]
    assert chk.json()["result"]["feedback_rules_count"] == 12

    spec_after = next(r for r in client.get("/api/feedback-rules").json() if r["id"] == rid_spec)
    assert spec_after["hit_count"] == 1

    # 启停 / 编辑 / 删除
    tog = client.patch(f"/api/feedback-rules/{rid_spec}/toggle")
    assert tog.json()["enabled"] is False
    upd = client.put(f"/api/feedback-rules/{rid_spec}", json={
        "standard_name": "ISO 4210-2", "category": "manual", "clause_pattern": "5.7",
        "lab_rule": "已更新尺度", "expected_tendency": "PASS", "enabled": True,
    })
    assert upd.json()["lab_rule"] == "已更新尺度"

    # JSON 导出与去重增量导入
    exp = client.get("/api/feedback-rules/export")
    assert exp.status_code == 200
    exp_rules = exp.json()["rules"]
    imp = client.post("/api/feedback-rules/import", json={
        "rules": exp_rules + [{"standard_name": "EN 15194", "category": "label", "clause_pattern": "CE", "lab_rule": "新导入先例"}]
    })
    assert imp.status_code == 200
    assert imp.json()["added"] == 1
    assert imp.json()["skipped"] == len(exp_rules)

    # 删除
    d = client.delete(f"/api/feedback-rules/{rid_spec}")
    assert d.status_code == 200


def test_import_8001_snapshot_zip_slip_alias_filter_and_commit(test_env):
    client, _ = test_env

    # 1. Zip-Slip 恶意路径拦截
    evil_zip = _make_zip({
        "manifest.json": json.dumps({"documents": []}).encode("utf-8"),
        "../../etc/passwd": b"boom",
    })
    bad = client.post("/api/standards/import-8001/preview", files={"file": ("evil.zip", evil_zip, "application/zip")})
    assert bad.status_code == 400
    assert "Zip-Slip" in bad.json()["detail"]

    # 2. 多别名 manifest.json（documents / clauses / notes / code / version / number / title / text）+ 忽略大 PDF
    alias_manifest = {
        "documents": [
            {
                "id": "d1",
                "code": "EN ISO 20957-1",
                "version": "2024",
                "is_latest": True,
                "clauses": [
                    {
                        "id": "c1",
                        "number": "5.12",
                        "title": "Fatigue strength test",
                        "text": "Subject the frame to 100000 cycles mechanical load.",
                    },
                    {
                        "id": "c2",
                        "number": "7.1",
                        "title": "General marking requirements",
                        "text": "Each machine shall be durably marked with manufacturer name and class H.",
                    },
                    {
                        "id": "c3",
                        "number": "8.2",
                        "title": "使用说明书与警示要求",
                        "text": "Instructions for use shall include maximum user weight warning.",
                    },
                ],
            }
        ],
        "notes": [
            {"clause_id": "c2", "type": "评审备注", "text": "实验室认可激光蚀刻铭牌"},
            {"document_id": "d1", "number": "8.2", "category": "豁免说明", "comment": "电子版 QR 需附纸质简明卡"},
        ],
    }
    snap_zip = _make_zip({
        "snapshot/manifest.json": json.dumps(alias_manifest, ensure_ascii=False).encode("utf-8"),
        "snapshot/raw_big_standard.pdf": b"%PDF-1.4 fake binary ignored",
    })
    prev = client.post("/api/standards/import-8001/preview", files={"file": ("snap.zip", snap_zip, "application/zip")})
    assert prev.status_code == 200
    docs = prev.json()["documents"]
    assert len(docs) == 1
    doc = docs[0]
    assert doc["display_name"] == "EN ISO 20957-1:2024"
    assert doc["is_default"] is True
    assert doc["total_clauses"] == 3
    assert doc["auto_selected_count"] == 2

    by_no = {c["clause_no"]: c for c in doc["clauses"]}
    assert by_no["5.12"]["auto_selected"] is False  # 纯机械疲劳条款默认不勾
    assert by_no["7.1"]["auto_selected"] is True
    assert by_no["8.2"]["auto_selected"] is True
    assert by_no["7.1"]["notes"][0]["content"] == "实验室认可激光蚀刻铭牌"
    assert by_no["8.2"]["notes"][0]["content"] == "电子版 QR 需附纸质简明卡"

    # 3. 落库到 8000 standards 表（新建 + 附带批注）
    selected = [by_no["7.1"], by_no["8.2"]]
    com_new = client.post("/api/standards/import-8001/commit", json={
        "category": "manual",
        "code": "EN ISO 20957-1:2024",
        "mode": "new",
        "include_notes": True,
        "clauses": selected,
    })
    assert com_new.status_code == 200
    saved = com_new.json()
    assert saved["mode_used"] == "new"
    assert "7.1 General marking requirements" in saved["content"]
    assert "【8001 实验室批注】" in saved["content"]
    assert "激光蚀刻铭牌" in saved["content"]
    assert "100000 cycles" not in saved["content"]

    # 4. 覆盖同名标准（不附带批注）
    com_ov = client.post("/api/standards/import-8001/commit", json={
        "category": "manual",
        "code": "EN ISO 20957-1:2024",
        "mode": "overwrite",
        "include_notes": False,
        "clauses": [by_no["7.1"]],
    })
    assert com_ov.status_code == 200
    assert com_ov.json()["id"] == saved["id"]
    assert com_ov.json()["mode_used"] == "overwrite"
    assert "【8001 实验室批注】" not in com_ov.json()["content"]

    # 5. 文档内嵌 notes 数组别名兼容（回归防护）
    doc_notes_manifest = {
        "documents": [
            {
                "id": "d2", "code": "EN 15194", "version": "2023",
                "clauses": [{"id": "c10", "number": "6.1", "title": "Marking", "text": "EPAC label"}],
                "notes": [{"clause_id": "c10", "type": "评审备注", "text": "须含 250 W 标识"}],
            }
        ]
    }
    dn_prev = client.post(
        "/api/standards/import-8001/preview",
        files={"file": ("doc_notes.json", json.dumps(doc_notes_manifest, ensure_ascii=False).encode("utf-8"), "application/json")},
    )
    assert dn_prev.status_code == 200
    assert dn_prev.json()["documents"][0]["clauses"][0]["notes"][0]["content"] == "须含 250 W 标识"
