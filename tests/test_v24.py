"""V2.4.0 精简抛光升级单元测试：VLM 下线兼容、单号大一统聚合、PDF 物理测距与裁切、跨载体维度开关与提示词管理。"""
import io
import json
import sqlite3

import pymupdf as fitz
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import batch_checker, db, llm, main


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
        yield client, tmp_path, db_path


def _seed_config(text_only=False, model="openai/gpt-4o", base_url="https://magpie.example/v1"):
    return db.execute(
        "INSERT INTO api_configs(name,base_url,api_key,model,models,is_active,text_only) VALUES(?,?,?,?,?,?,?)",
        ("测试接口", base_url, "sk-test", model, json.dumps([model]), 1, 1 if text_only else 0),
    )


def _make_known_size_pdf(width_mm: float = 210.0, height_mm: float = 297.0) -> bytes:
    """生成精确已知物理尺寸（mm）的矢量 PDF。"""
    w_pt = width_mm * 72.0 / 25.4
    h_pt = height_mm * 72.0 / 25.4
    doc = fitz.open()
    page = doc.new_page(width=w_pt, height=h_pt)
    page.insert_text((36, 72), "WARNING: CE MARK HEIGHT CHECK", fontsize=14, fontname="helv")
    data = doc.tobytes()
    doc.close()
    return data


def test_vlm_routes_removed_and_legacy_visual_table_preserved(test_env):
    client, _, db_path = test_env
    # 1. /api/visual/* 全部干净下线返回 404
    assert client.get("/api/visual/audits").status_code == 404
    assert client.post("/api/visual/audit", json={"files": []}).status_code == 404
    assert client.get("/api/visual/audits/1").status_code == 404
    assert client.delete("/api/visual/audits/1").status_code == 404
    assert client.get("/api/visual/audits/1/export").status_code == 404

    # 2. 旧数据库包含 visual_audits 表及历史行时，db.init() 非破坏性兼容启动，严禁 DROP TABLE
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT INTO visual_audits(order_no, project, created_at) VALUES('OLD-VIS-1', 'Legacy', '2026-01-01')")
    conn.commit()
    conn.close()

    db.init()
    conn = sqlite3.connect(db_path)
    rows = conn.execute("SELECT order_no FROM visual_audits").fetchall()
    conn.close()
    assert rows == [("OLD-VIS-1",)]


def test_consistency_auto_upsert_order_and_orders_aggregation(test_env, monkeypatch):
    client, _, _ = test_env
    _seed_config(text_only=False)

    fake_json = json.dumps({
        "summary": {"conflict_count": 1, "partial_count": 0, "match_count": 1, "na_count": 0, "overall_comment": "载重冲突"},
        "rows": [
            {
                "dimension": "最大载重/用户体重",
                "status": "CONFLICT",
                "values": [
                    {"role": "manual", "value": "120 kg", "location": "P.2"},
                    {"role": "label", "value": "100 kg", "location": "Label"},
                ],
                "analysis": "说明书与铭牌载重数值不一致。",
            },
            {
                "dimension": "型号/货号",
                "status": "MATCH",
                "values": [
                    {"role": "manual", "value": "X20", "location": "P.1"},
                    {"role": "label", "value": "X20", "location": "Label"},
                ],
                "analysis": "一致。",
            },
        ],
    }, ensure_ascii=False)
    monkeypatch.setattr(llm, "chat_with_reasoning", lambda *a, **kw: (fake_json, ""))

    res = client.post("/api/consistency/audit", json={
        "order_no": "UNI-2026-001",
        "project": "Folding Bike X20",
        "mode": "text",
        "carriers": [
            {"role": "manual", "manual_text": "Model: X20, Max Load: 120 kg"},
            {"role": "label", "manual_text": "Model: X20, Max Load: 100 kg"},
        ],
    })
    assert res.status_code == 200, res.text

    # 自动建档并出现在 GET /api/orders 列表
    orders = client.get("/api/orders?q=UNI-2026-001").json()
    assert len(orders) == 1
    assert orders[0]["order_no"] == "UNI-2026-001"
    assert orders[0]["consistency_count"] == 1
    assert orders[0]["consistency_latest"]["conflict_count"] == 1

    # GET /api/orders/{order_no} 同步返回 consistency_audits
    detail = client.get("/api/orders/UNI-2026-001").json()
    assert "consistency_audits" in detail
    assert len(detail["consistency_audits"]) == 1
    assert detail["consistency_audits"][0]["conflict_count"] == 1


def test_pdf_page_meta_accuracy_and_crop_bounds(test_env):
    client, _, _ = test_env
    pdf_bytes = _make_known_size_pdf(width_mm=210.0, height_mm=297.0)
    up = client.post("/api/upload", files={"files": ("a4_caliper.pdf", pdf_bytes, "application/pdf")})
    assert up.status_code == 200
    fid = up.json()[0]["id"]

    # 1. /meta 物理尺寸误差 < 0.05 mm
    meta = client.get(f"/api/files/{fid}/page/1/meta")
    assert meta.status_code == 200, meta.text
    m = meta.json()
    assert abs(m["width_mm"] - 210.0) < 0.05
    assert abs(m["height_mm"] - 297.0) < 0.05
    assert m["is_vector"] is True

    # 2. /crop 局部高清裁切返回合法 PNG 及物理宽高头
    crop = client.get(f"/api/files/{fid}/page/1/crop?x0=0.0&y0=0.0&x1=0.5&y1=0.25&max_edge=1200")
    assert crop.status_code == 200, crop.text
    assert crop.headers["content-type"] == "image/png"
    im = Image.open(io.BytesIO(crop.content))
    assert max(im.size) <= 1200
    assert abs(float(crop.headers["x-crop-width-mm"]) - 105.0) < 0.1
    assert abs(float(crop.headers["x-crop-height-mm"]) - 74.25) < 0.1

    # 3. 越界与无效坐标返回 HTTP 400
    assert client.get(f"/api/files/{fid}/page/1/crop?x0=-0.1&y0=0&x1=0.5&y1=0.5").status_code == 400
    assert client.get(f"/api/files/{fid}/page/1/crop?x0=0.8&y0=0&x1=0.2&y1=0.5").status_code == 400
    assert client.get(f"/api/files/{fid}/page/1/crop?x0=0&y0=0&x1=1.2&y1=0.5").status_code == 400


def test_consistency_partial_dimensions_and_prompt_management(test_env, monkeypatch):
    client, _, _ = test_env
    _seed_config(text_only=False)

    # 1. prompts/consistency 支持读取、自定义保存与恢复默认，且标记 schema_locked=True
    p0 = client.get("/api/prompts/consistency").json()
    assert p0["is_default"] is True
    assert p0["schema_locked"] is True

    custom_rule = "你是专注自行车机械安全的审核专家。\n严格只核对用户勾选维度。"
    p1 = client.put("/api/prompts/consistency", json={"content": custom_rule}).json()
    assert p1["is_default"] is False
    assert p1["content"] == custom_rule
    assert p1["schema_locked"] is True

    # 2. 捕获发送给 LLM 的 system/user prompt：仅含勾选维度（排除 electrical），并包含自定义规则与锁定 JSON Schema
    captured = {}

    def _fake_chat(cfg, model, messages):
        captured["system"] = messages[0]["content"]
        captured["user"] = messages[1]["content"]
        return json.dumps({
            "summary": {"conflict_count": 0, "partial_count": 0, "match_count": 1, "na_count": 0},
            "rows": [{"dimension": "型号/货号", "status": "MATCH", "values": [{"role": "manual", "value": "B1", "location": "Text"}], "analysis": "一致"}],
        }, ensure_ascii=False), ""

    monkeypatch.setattr(llm, "chat_with_reasoning", _fake_chat)

    res = client.post("/api/consistency/audit", json={
        "order_no": "DIM-TEST-1",
        "mode": "text",
        "dimensions": ["model", "max_load"],
        "custom_fields": ["轮胎气压"],
        "carriers": [
            {"role": "manual", "manual_text": "Model: B1, Max Load: 100kg, Tire: 60PSI"},
            {"role": "label", "manual_text": "Model: B1, Max Load: 100kg, Tire: 60PSI"},
        ],
    })
    assert res.status_code == 200, res.text
    assert res.json()["result"]["selected_dimensions"] == ["model", "max_load"]
    assert "专注自行车机械安全" in captured["system"]
    assert "JSON" in captured["system"]
    assert "电气与动力参数" not in captured["system"]
    assert "电气与动力参数" not in captured["user"]
    assert "轮胎气压" in captured["system"]

    # 3. 恢复默认
    p2 = client.post("/api/prompts/consistency/reset").json()
    assert p2["is_default"] is True
    assert p2["schema_locked"] is True
