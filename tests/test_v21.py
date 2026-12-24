"""V2.1.0 增量升级单元测试：Magpie 网关兼容、多语种 PDF 分页识别、矢量排版与红框高亮定位、suggested_copy 合规范文。"""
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


def _make_multilang_pdf_bytes() -> bytes:
    """生成 EN/DE/FR/ZH/空白纯图 混排测试 PDF。"""
    doc = fitz.open()
    # Page 1: EN + WARNING signal word
    p1 = doc.new_page(width=595, height=842)
    p1.insert_text((60, 80), "WARNING", fontsize=18, fontname="hebo")
    p1.insert_text(
        (60, 120),
        "Read the instructions before use. This manual is for your safety and the maximum user weight is 120 kg.",
        fontsize=11,
        fontname="helv",
    )
    # Page 2: EN
    p2 = doc.new_page(width=595, height=842)
    p2.insert_text(
        (60, 100),
        "Before riding, you must check that the brakes and wheels are tightened properly with recommended torque.",
        fontsize=10,
        fontname="helv",
    )
    # Page 3: DE
    p3 = doc.new_page(width=595, height=842)
    p3.insert_text(
        (60, 100),
        "Bitte lesen Sie diese Anleitung vor der Benutzung. Und nicht für Kinder unter 3 Jahren geeignet.",
        fontsize=11,
        fontname="helv",
    )
    # Page 4: FR
    p4 = doc.new_page(width=595, height=842)
    p4.insert_text(
        (60, 100),
        "Veuillez lire cette notice avant utilisation. Les instructions sont pour votre sécurité et avec soin.",
        fontsize=11,
        fontname="helv",
    )
    # Page 5: Scan / empty page (no vector text layer)
    doc.new_page(width=595, height=842)

    raw = doc.tobytes()
    doc.close()
    return raw


# ---------------- 1. Magpie 网关与 provider/model 兼容 ----------------

def test_magpie_model_normalization_and_text_only():
    assert llm.normalize_model_name("deepseek/deepseek-chat") == "deepseek-chat"
    assert llm.normalize_model_name("openai/gpt-4o") == "gpt-4o"
    assert llm.normalize_model_name("group/ds/deepseek-reasoner") == "deepseek-reasoner"

    # 非官方 URL 下的 provider/model 也能命中纯文本与推理分支
    assert llm.is_text_only_model("https://magpie.internal/v1", "deepseek/deepseek-chat")
    assert llm.is_text_only_model("https://magpie.internal/v1", "deepseek/deepseek-reasoner")
    assert llm.is_text_only_model("https://magpie.internal/v1", "group/ds/deepseek-r1-0528")
    assert not llm.is_text_only_model("https://magpie.internal/v1", "openai/gpt-4o")
    assert llm.is_text_only_model("https://magpie.internal/v1", "custom/local-llm", {"text_only": True})

    assert llm.is_reasoner_model("deepseek/deepseek-reasoner")
    assert llm.is_reasoner_model("group/ds/deepseek-r1")
    assert not llm.is_reasoner_model("deepseek/deepseek-chat")


def test_api_config_text_only_flag_guardrail(test_env):
    client, _ = test_env
    # 创建一个非官方网关但勾选 text_only=True 的配置
    r = client.post("/api/configs", json={
        "name": "Magpie 纯文本网关",
        "base_url": "https://magpie.local/v1",
        "api_key": "sk-magpie",
        "text_only": True,
    })
    assert r.status_code == 200
    assert r.json()["text_only"] is True
    cid = r.json()["id"]
    client.put(f"/api/configs/{cid}/model", json={"model": "custom/my-text-model"})

    up = client.post("/api/upload", files={"files": ("manual.pdf", _make_multilang_pdf_bytes(), "application/pdf")})
    assert up.status_code == 200
    fid = up.json()[0]["id"]
    sid = [s for s in client.get("/api/standards").json() if s["category"] == "manual"][0]["id"]

    res = client.post("/api/check/stream", json={
        "category": "manual", "standard_ids": [sid], "order_no": "ORD-MAGPIE-01",
        "mode": "vision", "files": [{"id": fid, "range": "1"}],
    })
    assert res.status_code == 400
    assert "纯文本" in res.json()["detail"]

    # 更新关闭 text_only，验证字段持久化更新
    r2 = client.put(f"/api/configs/{cid}", json={
        "name": "Magpie 视觉网关", "base_url": "https://magpie.local/v1", "text_only": False,
    })
    assert r2.status_code == 200
    assert r2.json()["text_only"] is False


# ---------------- 2. 多语种 PDF 分页识别与隔离 ----------------

def test_multilang_pdf_detection_and_endpoint(test_env):
    client, tmp_path = test_env
    pdf_bytes = _make_multilang_pdf_bytes()
    pdf_path = tmp_path / "multilang.pdf"
    pdf_path.write_bytes(pdf_bytes)

    info = parsers.detect_pdf_page_languages(pdf_path)
    assert info["total_pages"] == 5
    page_map = {p["page"]: p["lang"] for p in info["pages"]}
    assert page_map[1] == "EN"
    assert page_map[2] == "EN"
    assert page_map[3] == "DE"
    assert page_map[4] == "FR"
    assert page_map[5] == "IMG/UNKNOWN"

    summary_map = {s["lang"]: s["range"] for s in info["summary"]}
    assert summary_map["EN"] == "1-2"
    assert summary_map["DE"] == "3"
    assert summary_map["FR"] == "4"
    assert summary_map["IMG/UNKNOWN"] == "5"

    # 测试中文页检测
    assert parsers.detect_page_language("本产品使用说明书适用于成年人骑行，请注意安全并定期检查刹车系统。") == "ZH"

    # 测试上传响应附带 languages 与独立接口
    up = client.post("/api/upload", files={"files": ("multilang.pdf", pdf_bytes, "application/pdf")})
    assert up.status_code == 200
    item = up.json()[0]
    assert item["languages"]
    fid = item["id"]

    lang_res = client.get(f"/api/files/{fid}/languages")
    assert lang_res.status_code == 200
    assert lang_res.json()["total_pages"] == 5


# ---------------- 3. PyMuPDF 矢量排版提取 & 红框高亮渲染 ----------------

def test_vector_typography_scan_page_and_red_box_render(tmp_path):
    pdf_path = tmp_path / "typo.pdf"
    pdf_path.write_bytes(_make_multilang_pdf_bytes())

    with fitz.open(pdf_path) as d:
        typo_p1 = parsers.extract_pdf_page_typography(d[0], 1)
        assert "TYPOGRAPHY(矢量估算)" in typo_p1
        assert "18.0pt" in typo_p1
        assert "WARNING" in typo_p1
        assert "加粗" in typo_p1
        assert "首页/封面" in typo_p1

        typo_scan = parsers.extract_pdf_page_typography(d[4], 5)
        assert "SCAN_PAGE" in typo_scan
        assert "人工卡尺复核" in typo_scan

    plain_png = parsers.render_pdf_page(pdf_path, 1, dpi=120)
    hl_png = parsers.render_pdf_page(pdf_path, 1, dpi=120, highlight_query="maximum user weight is 120 kg")
    assert hl_png[:8] == b"\x89PNG\r\n\x1a\n"
    assert hl_png != plain_png

    # 检查输出图像中确实包含绘制的红色高亮像素
    img = Image.open(io.BytesIO(hl_png)).convert("RGB")
    red_pixels = sum(1 for r, g, b in img.getdata() if r > 180 and g < 110 and b < 110)
    assert red_pixels > 50


# ---------------- 4. suggested_copy 解析、旧记录兼容与 Word 报告渲染 ----------------

def test_suggested_copy_extract_merge_and_word_report():
    raw = json.dumps({
        "summary": {"overall_comment": "缺少警示语"},
        "items": [
            {
                "clause": "4.2 a)",
                "requirement_cn": "警示语",
                "status": "FAIL",
                "location": "未找到",
                "manual_quote": "",
                "gap_analysis": "缺失错误使用警示语",
                "standard_text": "a warning about the hazards of incorrect use",
                "suggested_copy": "WARNING: Incorrect use of this product may cause serious injury. Maximum user weight: [XX kg].",
            },
            {
                "clause": "4.2 b)",
                "requirement_cn": "旧格式条目无 suggested_copy",
                "status": "PASS",
                "location": "第 1 页",
                "manual_quote": "ok",
                "gap_analysis": "满足要求",
                "standard_text": "instructions for use",
            },
        ],
    }, ensure_ascii=False)

    parsed = llm.extract_json(raw)
    assert parsed is not None
    assert "WARNING: Incorrect use" in parsed["items"][0]["suggested_copy"]
    assert parsed["items"][1]["suggested_copy"] == ""

    # 合并保留 suggested_copy
    merged = llm.merge_batch_results([parsed, parsed])
    assert "WARNING: Incorrect use" in merged["items"][0]["suggested_copy"]

    # Word 报告包含“推荐合规英文参考措辞”
    rec = {
        "order_no": "SGS-V21-001",
        "round": 1,
        "project": "Test Bike",
        "category": "manual",
        "standard_name": "ISO 4210-2",
        "standard_content": "a warning about the hazards of incorrect use",
        "files": ["manual.pdf"],
        "page_ranges": {"manual.pdf": "1-2"},
        "mode": "text",
        "model": "deepseek/deepseek-chat",
        "config_name": "Magpie",
        "created_at": "2026-12-24 12:00:00",
        "result": parsed,
    }
    docx_bytes = report.build_report(rec)
    assert docx_bytes[:2] == b"PK"

    doc = Document(io.BytesIO(docx_bytes))
    all_text = "\n".join(p.text for p in doc.paragraphs)
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                all_text += "\n" + cell.text
    assert "推荐合规英文参考措辞" in all_text
    assert "WARNING: Incorrect use of this product" in all_text

    # 兼容旧记录（无 suggested_copy 字段）
    legacy_rec = json.loads(json.dumps(rec))
    for it in legacy_rec["result"]["items"]:
        it.pop("suggested_copy", None)
    legacy_bytes = report.build_report(legacy_rec)
    assert legacy_bytes[:2] == b"PK"
