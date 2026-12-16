"""V2 增量升级自动化验收测试：DeepSeek 防呆与思考链、SSE 分批与断点重试、PDF 单页渲染、文档问答缓存、热更新数据保护。"""
import io
import json
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pymupdf as fitz
import pytest
from fastapi.testclient import TestClient

from app import batch_checker, db, llm, main, parsers, updater


@pytest.fixture()
def test_env(tmp_path, monkeypatch):
    """隔离临时 SQLite 数据库与上传目录，不影响本地真实数据。"""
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


def _make_pdf_bytes(num_pages: int = 8) -> bytes:
    doc = fitz.open()
    for i in range(1, num_pages + 1):
        page = doc.new_page(width=595, height=842)
        page.insert_text((72, 72), f"Sample Manual Page {i}\nMax user weight: 120 kg\nTire pressure: 55 PSI")
    raw = doc.tobytes()
    doc.close()
    return raw


def _parse_sse(text: str) -> list[tuple[str, dict]]:
    events = []
    for block in text.strip().split("\n\n"):
        ev, data = "message", ""
        for line in block.splitlines():
            if line.startswith("event:"):
                ev = line[6:].strip()
            elif line.startswith("data:"):
                data += line[5:].strip()
        if data:
            events.append((ev, json.loads(data)))
    return events


# ---------------- 1. DeepSeek 官方适配、纯文本防呆与 reasoning_content ----------------

def test_deepseek_detection_and_reasoner_params():
    assert llm.is_deepseek_official({"base_url": "https://api.deepseek.com", "model": "deepseek-chat"})
    assert llm.is_deepseek_official({"base_url": "https://custom.proxy/v1", "model": "deepseek-reasoner"})
    assert not llm.is_deepseek_official({"base_url": "https://api.openai.com/v1", "model": "gpt-4o"})

    assert llm.is_reasoner_model("deepseek-reasoner")
    assert not llm.is_reasoner_model("deepseek-chat")

    kw_r = llm.build_chat_kwargs({}, "deepseek-reasoner", [{"role": "user", "content": "hi"}], stream=True)
    assert "temperature" not in kw_r
    assert "response_format" not in kw_r

    kw_c = llm.build_chat_kwargs({}, "deepseek-chat", [{"role": "user", "content": "hi"}], stream=True)
    assert kw_c["temperature"] == 0.1


def test_reasoning_content_extraction():
    # SDK 风格对象（带 model_extra）
    delta_obj = SimpleNamespace(content="最终答案", reasoning_content=None, model_extra={"reasoning_content": "逐步推理中"})
    c, r = llm.extract_delta_parts(delta_obj)
    assert c == "最终答案"
    assert r == "逐步推理中"

    # 直接属性风格
    delta_direct = SimpleNamespace(content="ok", reasoning_content="think")
    assert llm.extract_delta_parts(delta_direct) == ("ok", "think")

    # dict 风格
    assert llm.extract_message_parts({"content": "a", "reasoning_content": "b"}) == ("a", "b")


def test_deepseek_vision_guardrail_blocks_400(test_env):
    client, _ = test_env
    # 创建 DeepSeek 官方配置并选中 deepseek-reasoner
    r = client.post("/api/configs", json={"name": "DeepSeek 官方", "base_url": "https://api.deepseek.com", "api_key": "sk-test"})
    assert r.status_code == 200
    cid = r.json()["id"]
    client.put(f"/api/configs/{cid}/model", json={"model": "deepseek-reasoner"})

    # 上传 2 页 PDF
    up = client.post("/api/upload", files={"files": ("manual.pdf", _make_pdf_bytes(2), "application/pdf")})
    assert up.status_code == 200
    fid = up.json()[0]["id"]
    sid = client.get("/api/standards").json()[0]["id"]

    # 视觉模式应被守卫拦截，返回 400
    res = client.post("/api/check/stream", json={
        "category": "manual", "standard_ids": [sid], "order_no": "ORD-DS-001",
        "mode": "vision", "files": [{"id": fid, "range": ""}],
    })
    assert res.status_code == 400
    assert "纯文本" in res.json()["detail"]


# ---------------- 2. SSE 分批切片（1 页重叠）、失败批次断点重试与复检兼容 ----------------

def test_slice_page_batches_overlap():
    assert parsers.slice_page_batches(list(range(1, 6)), batch_size=5, overlap=1) == [[1, 2, 3, 4, 5]]
    assert parsers.slice_page_batches(list(range(1, 13)), batch_size=5, overlap=1) == [
        [1, 2, 3, 4, 5],
        [5, 6, 7, 8, 9],
        [9, 10, 11, 12],
    ]


def test_sse_batching_partial_failure_retry_and_recheck_and_word_export(test_env, monkeypatch):
    client, _ = test_env
    r = client.post("/api/configs", json={"name": "DeepSeek 官方", "base_url": "https://api.deepseek.com", "api_key": "sk-test"})
    cid = r.json()["id"]
    client.put(f"/api/configs/{cid}/model", json={"model": "deepseek-reasoner"})

    # 上传 8 页 PDF -> 拆分为 2 批：[1..5] 与 [5..8]
    up = client.post("/api/upload", files={"files": ("long_manual.pdf", _make_pdf_bytes(8), "application/pdf")})
    assert up.status_code == 200
    fid = up.json()[0]["id"]
    sid = [s for s in client.get("/api/standards").json() if s["category"] == "manual"][0]["id"]

    call_count = {"n": 0}

    def fake_stream(cfg, model, messages, stall_timeout=45.0, cancel_event=None):
        call_count["n"] += 1
        if call_count["n"] == 1:
            yield {"type": "reasoning", "delta": "正在检查第 1 批条款..."}
            payload = {
                "summary": {"overall_comment": "第一批完成"},
                "items": [
                    {"clause": "4.1 a)", "requirement_cn": "用途说明", "status": "PASS", "location": "第 2 页", "manual_quote": "Sample Manual Page 2", "gap_analysis": "满足要求", "standard_text": "intended use"},
                    {"clause": "4.1 b)", "requirement_cn": "最大载重", "status": "FAIL", "location": "未找到", "manual_quote": "", "gap_analysis": "本批未找到", "standard_text": "max mass"},
                ],
            }
            yield {"type": "content", "delta": json.dumps(payload, ensure_ascii=False)}
        elif call_count["n"] == 2:
            raise llm.BatchStallTimeoutError("单批连续 45 秒无新数据返回，已判定超时")
        else:
            yield {"type": "reasoning", "delta": "重试第 2 批，找到 4.1 b)..."}
            payload = {
                "summary": {"overall_comment": "第二批重试完成"},
                "items": [
                    {"clause": "4.1 a)", "requirement_cn": "用途说明", "status": "FAIL", "location": "未找到", "manual_quote": "", "gap_analysis": "本批未出现", "standard_text": "intended use"},
                    {"clause": "4.1 b)", "requirement_cn": "最大载重", "status": "PASS", "location": "第 6 页", "manual_quote": "Max user weight: 120 kg", "gap_analysis": "满足要求", "standard_text": "max mass"},
                ],
            }
            yield {"type": "content", "delta": json.dumps(payload, ensure_ascii=False)}

    monkeypatch.setattr(llm, "chat_stream", fake_stream)

    # 1) 初次流式核查：第 1 批成功，第 2 批超时失败
    resp = client.post("/api/check/stream", json={
        "category": "manual", "standard_ids": [sid], "order_no": "SGS-2026-001", "project": "Model X",
        "mode": "text", "files": [{"id": fid, "range": ""}],
    })
    assert resp.status_code == 200
    events = _parse_sse(resp.text)
    ev_names = [e[0] for e in events]
    assert "job_created" in ev_names
    assert "batch_done" in ev_names
    assert "batch_error" in ev_names
    assert "complete" in ev_names

    complete_data = [d for name, d in events if name == "complete"][-1]
    job_id = complete_data["job_id"]
    assert complete_data["failed_batches"] == [1]
    assert complete_data["record"] is not None
    hid = complete_data["record"]["id"]
    assert complete_data["record"]["result"]["summary"]["fail"] == 1
    assert "正在检查第 1 批条款" in complete_data["record"]["reasoning"]

    # 2) 仅重试失败批次：只调用第 3 次（不重跑第 1 批），合并后两条全部 PASS
    retry_resp = client.post(f"/api/check/{job_id}/retry")
    assert retry_resp.status_code == 200
    retry_events = _parse_sse(retry_resp.text)
    retry_complete = [d for name, d in retry_events if name == "complete"][-1]
    assert retry_complete["failed_batches"] == []
    assert call_count["n"] == 3
    merged = retry_complete["record"]["result"]
    assert merged["summary"]["pass"] == 2
    assert merged["summary"]["fail"] == 0
    assert retry_complete["record"]["id"] == hid

    # 3) 验证 Word 导出 100% 完好
    exp = client.get(f"/api/history/{hid}/export")
    assert exp.status_code == 200
    assert exp.content[:2] == b"PK"  # valid docx zip

    # 4) 验证复检模式（parent_id）100% 完好
    def fake_recheck_stream(cfg, model, messages, stall_timeout=45.0, cancel_event=None):
        payload = {
            "summary": {"overall_comment": "复查完成"},
            "items": [{"clause": "4.1 a)", "requirement_cn": "用途说明", "status": "PASS", "location": "第 1 页", "manual_quote": "ok", "gap_analysis": "满足要求", "standard_text": "intended use"}],
            "recheck": {"overall_diff": "全部整改完成", "rectifications": [], "other_changes": []},
        }
        yield {"type": "content", "delta": json.dumps(payload, ensure_ascii=False)}

    monkeypatch.setattr(llm, "chat_stream", fake_recheck_stream)
    rc_resp = client.post("/api/check/stream", json={
        "category": "manual", "standard_ids": [sid], "order_no": "SGS-2026-001", "parent_id": hid,
        "mode": "text", "files": [{"id": fid, "range": "1-2"}],
    })
    assert rc_resp.status_code == 200
    rc_complete = [d for name, d in _parse_sse(rc_resp.text) if name == "complete"][-1]
    assert rc_complete["record"]["round"] == 2
    assert rc_complete["record"]["parent_id"] == hid
    assert rc_complete["record"]["result"]["recheck"]["overall_diff"] == "全部整改完成"


# ---------------- 3. PDF 单页按需渲染 & 文档问答缓存 ----------------

def test_pdf_page_render_and_ask_ai_chat(test_env, monkeypatch):
    client, _ = test_env
    r = client.post("/api/configs", json={"name": "Test", "base_url": "https://api.deepseek.com", "api_key": "sk-test"})
    cid = r.json()["id"]
    client.put(f"/api/configs/{cid}/model", json={"model": "deepseek-chat"})

    up = client.post("/api/upload", files={"files": ("spec.pdf", _make_pdf_bytes(4), "application/pdf")})
    fid = up.json()[0]["id"]
    sid = [s for s in client.get("/api/standards").json() if s["category"] == "manual"][0]["id"]

    # 直接按 file_id 渲染第 2 页 PNG
    png_res = client.get(f"/api/files/{fid}/page/2?dpi=120")
    assert png_res.status_code == 200
    assert png_res.headers["content-type"] == "image/png"
    assert png_res.content[:8] == b"\x89PNG\r\n\x1a\n"

    # 越界页码返回 400
    bad_page = client.get(f"/api/files/{fid}/page/99")
    assert bad_page.status_code == 400

    # 运行一次核查，验证页面文本已缓存并可通过 history_id 渲染原页与问答
    def fake_check_chat(cfg, model, messages):
        return json.dumps({
            "summary": {"overall_comment": "ok"},
            "items": [{"clause": "4.1", "requirement_cn": "载重", "status": "PASS", "location": "第 3 页", "manual_quote": "120 kg", "gap_analysis": "满足要求", "standard_text": "mass"}],
        }), ""

    monkeypatch.setattr(llm, "chat_with_reasoning", fake_check_chat)
    chk = client.post("/api/check", json={
        "category": "manual", "standard_ids": [sid], "order_no": "ORD-PDF-01",
        "mode": "text", "files": [{"id": fid, "range": ""}],
    })
    assert chk.status_code == 200
    hid = chk.json()["id"]

    # 通过 history_id 渲染第 3 页
    h_png = client.get(f"/api/history/{hid}/page/3")
    assert h_png.status_code == 200
    assert h_png.content[:8] == b"\x89PNG\r\n\x1a\n"

    # 验证文档页码已缓存
    chat_meta = client.get(f"/api/history/{hid}/chat").json()
    assert chat_meta["page_count"] == 4

    # 模拟“询问 AI”流式返回带 reasoning 和 [P.2] 页码溯源
    def fake_chat_stream(cfg, model, messages, stall_timeout=45.0, cancel_event=None):
        assert "[P.2]" in messages[0]["content"]
        yield {"type": "reasoning", "delta": "定位到第 2 页载重参数"}
        yield {"type": "content", "delta": "最大载重为 120 kg [P.2]，轮胎气压为 55 PSI [P.2]。"}

    monkeypatch.setattr(llm, "chat_stream", fake_chat_stream)
    ask = client.post(f"/api/history/{hid}/chat", json={"question": "最大载重和轮胎气压是多少？"})
    assert ask.status_code == 200
    evs = _parse_sse(ask.text)
    done_ev = [d for name, d in evs if name == "done"][-1]
    assert "[P.2]" in done_ev["content"]
    assert "定位到第 2 页" in done_ev["reasoning"]

    # 对话记录已持久化
    msgs = client.get(f"/api/history/{hid}/chat").json()["messages"]
    assert len(msgs) == 2 and msgs[1]["role"] == "assistant"


# ---------------- 4. GitHub 热更新数据保护与 Zip-Slip 防护 ----------------

def test_updater_data_protection_and_zip_slip(tmp_path):
    # 准备模拟安装目录与受保护文件
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "workbench.db").write_text("USER_DB_SECRET", encoding="utf-8")
    (tmp_path / "venv" / "Scripts").mkdir(parents=True)
    (tmp_path / "venv" / "Scripts" / "python.exe").write_text("LOCAL_PYTHON", encoding="utf-8")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "HEAD").write_text("ref: refs/heads/main", encoding="utf-8")
    (tmp_path / "update_config.json").write_text('{"repo":"custom/fork","branch":"dev"}', encoding="utf-8")
    (tmp_path / "requirements.txt").write_text("fastapi>=0.110\n", encoding="utf-8")
    (tmp_path / "VERSION").write_text("2.0.0\n", encoding="utf-8")

    # 构造包含正常代码 + 试图覆盖受保护文件的更新 ZIP
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("compliance-workbench-main/VERSION", "2.1.0\n")
        zf.writestr("compliance-workbench-main/app/new_mod.py", "X = 1\n")
        zf.writestr("compliance-workbench-main/requirements.txt", "fastapi>=0.115\n")
        zf.writestr("compliance-workbench-main/data/workbench.db", "WIPED")
        zf.writestr("compliance-workbench-main/venv/Scripts/python.exe", "WIPED")
        zf.writestr("compliance-workbench-main/.git/HEAD", "WIPED")
        zf.writestr("compliance-workbench-main/update_config.json", '{"repo":"overwritten/bad"}')

    res = updater.safe_extract_zip(buf.getvalue(), tmp_path)
    assert res["new_version"] == "2.1.0"
    assert res["requirements_changed"] is True
    assert "app/new_mod.py" in res["updated_files"]
    assert (tmp_path / "app" / "new_mod.py").read_text(encoding="utf-8") == "X = 1\n"

    # 绝对保护黑名单文件必须 100% 完好无损
    assert (tmp_path / "data" / "workbench.db").read_text(encoding="utf-8") == "USER_DB_SECRET"
    assert (tmp_path / "venv" / "Scripts" / "python.exe").read_text(encoding="utf-8") == "LOCAL_PYTHON"
    assert (tmp_path / ".git" / "HEAD").read_text(encoding="utf-8") == "ref: refs/heads/main"
    assert (tmp_path / "update_config.json").read_text(encoding="utf-8") == '{"repo":"custom/fork","branch":"dev"}'

    # Zip-Slip 路径穿越攻击必须被拦截
    evil_buf = io.BytesIO()
    with zipfile.ZipFile(evil_buf, "w") as zf:
        zf.writestr("repo-main/../../outside.txt", "pwned")
    with pytest.raises(ValueError, match="Zip-Slip"):
        updater.safe_extract_zip(evil_buf.getvalue(), tmp_path)


def test_health_and_update_config_api(test_env):
    client, _ = test_env
    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.json()["ok"] is True
    assert h.json()["version"] == updater.get_version()

    st = client.get("/api/update/status")
    assert st.status_code == 200
    assert st.json()["branch"] == "main"
