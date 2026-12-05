"""OpenAI 兼容 API 调用、中文错误提示、JSON 提取与清洗。"""
import json
import re
import time

import openai
from openai import OpenAI

LLM_TIMEOUT = 600  # 秒：多页视觉核查可能很慢
FIELDS = ("clause", "requirement_cn", "location", "manual_quote", "gap_analysis", "standard_text")
LANG_FIELDS = ("location", "type", "original", "suggestion", "reason")
RECTIFY_FIELDS = ("clause", "prev_status", "prev_gap", "new_location", "new_quote", "diff_analysis")


def make_client(cfg, timeout=LLM_TIMEOUT):
    return OpenAI(base_url=cfg["base_url"].strip().rstrip("/"), api_key=cfg.get("api_key") or "sk-no-key",
                  timeout=timeout, max_retries=1)


def friendly_error(e: Exception) -> str:
    msg = str(e)[:600]
    if isinstance(e, openai.APITimeoutError):
        return "请求超时：模型处理时间过长。建议缩小页码范围、减少图片数量后重试。"
    if isinstance(e, openai.APIConnectionError):
        return "无法连接到 API 服务：请检查 Base URL 是否正确、网络/代理是否正常，本地模型服务是否已启动。"
    if isinstance(e, openai.AuthenticationError):
        return "API Key 无效或已过期（401），请到【API 设置】中检查。"
    if isinstance(e, openai.PermissionDeniedError):
        return f"无权限访问（403）：该 Key 可能无权使用此模型。原始信息：{msg}"
    if isinstance(e, openai.NotFoundError):
        return f"地址或模型不存在（404）：Base URL 通常需以 /v1 结尾，并确认模型 ID 正确。原始信息：{msg}"
    if isinstance(e, openai.RateLimitError):
        return f"请求过于频繁或额度不足（429），请稍后重试或检查账户余额。原始信息：{msg}"
    if isinstance(e, openai.BadRequestError):
        return ("请求被模型服务拒绝（400）：可能是模型不支持图片输入（请切换为纯文本模式），"
                f"或内容超出上下文长度（请缩小页码范围）。原始信息：{msg}")
    if isinstance(e, openai.APIStatusError):
        return f"API 服务返回错误（{e.status_code}）：{msg}"
    return f"调用失败：{msg}"


def list_models(cfg):
    return sorted({m.id for m in make_client(cfg, 30).models.list()})


def test_connection(cfg):
    t = time.perf_counter()
    try:
        n = len(list_models(cfg))
        return {"ok": True, "latency_ms": round((time.perf_counter() - t) * 1000), "message": f"连接成功，可用模型 {n} 个"}
    except Exception as e:
        return {"ok": False, "latency_ms": round((time.perf_counter() - t) * 1000), "message": friendly_error(e)}


def chat(cfg, model, system, user_content) -> str:
    client = make_client(cfg)
    kw = dict(model=model, messages=[{"role": "system", "content": system}, {"role": "user", "content": user_content}])
    try:
        r = client.chat.completions.create(temperature=0.1, **kw)
    except openai.BadRequestError as e:
        if "temperature" not in str(e).lower():  # 部分推理模型不允许设置 temperature
            raise
        r = client.chat.completions.create(**kw)
    if not r.choices:
        return ""
    return r.choices[0].message.content or ""


# ---------------- JSON 提取与清洗 ----------------

def normalize_status(s) -> str:
    s = str(s or "").strip().upper()
    if s in ("PASS", "PARTIAL", "FAIL", "NA"):
        return s
    if any(k in s for k in ("PARTIAL", "部分", "存疑", "⚠")):
        return "PARTIAL"
    if any(k in s for k in ("FAIL", "未包含", "不符合", "缺失", "❌")):
        return "FAIL"
    if any(k in s for k in ("N/A", "NA", "待确认", "不适用", "➖")):
        return "NA"
    if any(k in s for k in ("PASS", "已包含", "符合", "✅")):
        return "PASS"
    return "PARTIAL"  # 无法识别的状态按存疑处理，宁严勿松


def normalize_rectify(s) -> str:
    s = str(s or "").strip().upper()
    if s in ("FIXED", "PARTIALLY_FIXED", "NOT_FIXED"):
        return s
    if any(k in s for k in ("PARTIAL", "部分", "存疑", "不完整")):
        return "PARTIALLY_FIXED"
    if any(k in s for k in ("NOT", "UNFIXED", "未整改", "未修改", "仍缺失", "FAIL")):
        return "NOT_FIXED"
    if any(k in s for k in ("FIX", "PASS", "已整改", "已修改", "已解决")):
        return "FIXED"
    return "PARTIALLY_FIXED"


def _s(v):
    if isinstance(v, list):
        return "\n".join(str(x) for x in v)
    return str(v if v is not None else "").strip()


def _normalize(obj):
    if isinstance(obj, list):
        obj = {"items": obj}
    if not isinstance(obj, dict) or not isinstance(obj.get("items"), list):
        return None
    items = [{**{k: _s(it.get(k)) for k in FIELDS}, "status": normalize_status(it.get("status"))}
             for it in obj["items"] if isinstance(it, dict)]
    if not items:
        return None
    summary = obj.get("summary") if isinstance(obj.get("summary"), dict) else {}
    counts = {k.lower(): sum(1 for x in items if x["status"] == k) for k in ("PASS", "PARTIAL", "FAIL", "NA")}
    comment = _s(summary.get("overall_comment") or summary.get("comment") or "")
    out = {"summary": {"total": len(items), **counts, "overall_comment": comment}, "items": items}
    if isinstance(obj.get("language_issues"), list):
        out["language_issues"] = [{k: _s(x.get(k)) for k in LANG_FIELDS}
                                  for x in obj["language_issues"] if isinstance(x, dict) and (x.get("original") or x.get("reason"))]
    if isinstance(obj.get("recheck"), dict):
        rc = obj["recheck"]
        rects = [{**{k: _s(x.get(k)) for k in RECTIFY_FIELDS}, "rectify_status": normalize_rectify(x.get("rectify_status"))}
                 for x in (rc.get("rectifications") or []) if isinstance(x, dict)]
        others = [{"location": _s(x.get("location")), "description": _s(x.get("description"))}
                  for x in (rc.get("other_changes") or []) if isinstance(x, dict) and _s(x.get("description"))]
        out["recheck"] = {"overall_diff": _s(rc.get("overall_diff")), "rectifications": rects, "other_changes": others}
    return out


def extract_json(text: str):
    """从模型输出中提取结构化结果；失败返回 None（前端降级为 Markdown 展示）。"""
    if not text:
        return None
    t = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    cands = [m.group(1) for m in re.finditer(r"```(?:json|JSON)?\s*(.*?)```", t, re.S)]
    i, j = t.find("{"), t.rfind("}")
    if i != -1 and j > i:
        cands.append(t[i:j + 1])
    cands.append(t)
    for c in cands:
        for s in (c, re.sub(r",\s*([}\]])", r"\1", c)):  # 再试一次：去掉尾随逗号
            try:
                res = _normalize(json.loads(s))
            except Exception:
                continue
            if res:
                return res
    return None


if __name__ == "__main__":  # 简易自检：python -m app.llm
    raw = '思考中...\n```json\n{"summary":{"overall_comment":"ok"},"items":[{"clause":"4.2 a)","status":"已包含"},{"clause":"b","status":"FAIL",}]}\n```'
    r = extract_json(raw)
    assert r and r["summary"]["pass"] == 1 and r["summary"]["fail"] == 1, r
    assert extract_json("这不是 JSON") is None
    assert normalize_status("不符合") == "FAIL" and normalize_status("n/a") == "NA"
    print("llm self-check OK")
