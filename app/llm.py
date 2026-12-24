"""OpenAI 兼容 API 调用、中文错误提示、JSON 提取与清洗。"""
import json
import re
import time

import openai
from openai import OpenAI

import httpx

LLM_TIMEOUT = 600  # 秒：多页视觉核查可能很慢
BATCH_STALL_TIMEOUT = 45.0  # 秒：单批连续无新数据超时阈值
FIELDS = ("clause", "requirement_cn", "location", "manual_quote", "gap_analysis", "standard_text", "suggested_copy")
LANG_FIELDS = ("location", "type", "original", "suggestion", "reason")
RECTIFY_FIELDS = ("clause", "prev_status", "prev_gap", "new_location", "new_quote", "diff_analysis")
RED_FLAG_FIELDS = ("category", "severity", "location", "title", "detail", "quote")


class CheckAbortedError(Exception):
    """用户主动中止核查任务。"""


class BatchStallTimeoutError(Exception):
    """单批超过指定秒数无新数据返回。"""


def normalize_model_name(model: str) -> str:
    """标准化网关模型名，剥离 provider/ 或 group/provider/ 等前缀。

    示例：
      - "deepseek/deepseek-chat" -> "deepseek-chat"
      - "openai/gpt-4o" -> "gpt-4o"
      - "group/ds/deepseek-reasoner" -> "deepseek-reasoner"
    """
    m = (model or "").strip().lower()
    if not m:
        return ""
    if "/" in m:
        m = m.rsplit("/", 1)[-1].strip()
    return m


def is_text_only_model(base_url: str = "", model: str = "", config_flags: dict | None = None) -> bool:
    """判断当前配置/模型是否为纯文本（无视觉）模型。

    命中任一条件即返回 True：
      1. config_flags 中显式勾选 text_only=True；
      2. Base URL 命中官方 DeepSeek (api.deepseek.com)；
      3. 剥离前缀后的模型名命中 deepseek-chat / deepseek-reasoner / deepseek-r1（含版本后缀）。
    """
    if isinstance(config_flags, dict) and config_flags.get("text_only"):
        return True
    base = (base_url or (config_flags or {}).get("base_url") or "").strip().lower()
    if "api.deepseek.com" in base:
        return True
    raw_m = (model or (config_flags or {}).get("model") or "").strip().lower()
    m = normalize_model_name(raw_m)
    if not m:
        return False
    if m in ("deepseek-chat", "deepseek-reasoner", "deepseek-r1"):
        return True
    if m.startswith(("deepseek-chat-", "deepseek-reasoner-", "deepseek-r1-")):
        return True
    return False


def is_deepseek_official(cfg: dict | None, model: str = "") -> bool:
    """向后兼容别名：判定是否为官方 DeepSeek 或剥离前缀后的纯文本 DeepSeek / text_only 配置。"""
    return is_text_only_model((cfg or {}).get("base_url", ""), model or (cfg or {}).get("model", ""), cfg)


def is_reasoner_model(model: str) -> bool:
    """判断是否为推理模型（如 deepseek-reasoner / deepseek/deepseek-reasoner / r1 / o1 / o3）。"""
    m = normalize_model_name(model)
    if not m:
        return False
    return (
        "reasoner" in m
        or "deepseek-r1" in m
        or m in ("o1", "o3", "o4-mini")
        or m.startswith(("o1-", "o3-", "o4-"))
    )


def build_chat_kwargs(cfg: dict, model: str, messages: list, stream: bool = False) -> dict:
    """构造 OpenAI 兼容请求参数，对 deepseek-reasoner 等推理模型自动省略受限参数。"""
    kw = {"model": model, "messages": messages, "stream": stream}
    if not is_reasoner_model(model):
        kw["temperature"] = 0.1
    return kw


def extract_delta_parts(delta) -> tuple[str, str]:
    """从流式 delta 对象或 dict 中同时提取 (content, reasoning_content)。"""
    if delta is None:
        return "", ""
    if isinstance(delta, dict):
        content = delta.get("content") or ""
        reasoning = delta.get("reasoning_content") or delta.get("reasoning") or ""
        return str(content), str(reasoning)
    content = getattr(delta, "content", None) or ""
    reasoning = getattr(delta, "reasoning_content", None) or getattr(delta, "reasoning", None) or ""
    if not reasoning:
        extra = getattr(delta, "model_extra", None) or {}
        if isinstance(extra, dict):
            reasoning = extra.get("reasoning_content") or extra.get("reasoning") or ""
    return str(content), str(reasoning)


def extract_message_parts(message) -> tuple[str, str]:
    """从非流式 message 对象或 dict 中同时提取 (content, reasoning_content)。"""
    return extract_delta_parts(message)


def make_client(cfg, timeout=LLM_TIMEOUT):
    return OpenAI(base_url=cfg["base_url"].strip().rstrip("/"), api_key=cfg.get("api_key") or "sk-no-key",
                  timeout=timeout, max_retries=1)


def friendly_error(e: Exception) -> str:
    msg = str(e)[:600]
    if isinstance(e, BatchStallTimeoutError):
        return str(e)
    if isinstance(e, _timeout_error_types()):
        return "请求超时：模型长时间未返回新数据。建议重试失败批次或缩小页码范围。"
    if isinstance(e, openai.APIConnectionError):
        return "无法连接到 API 服务：请检查 Base URL 是否正确、网络/代理是否正常，本地模型服务是否已启动。"
    if isinstance(e, openai.AuthenticationError):
        return "API Key 无效或已过期（401），请到【API 设置】中检查。"
    if isinstance(e, openai.PermissionDeniedError):
        return f"无权限访问（403）：该 Key 可能无权使用此模型。原始信息：{msg}"
    if isinstance(e, openai.NotFoundError):
        return f"地址或模型不存在（404）：Base URL 通常需以 /v1 结尾（DeepSeek 官方为 https://api.deepseek.com），并确认模型 ID 正确。原始信息：{msg}"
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


def chat_with_reasoning(cfg, model, messages) -> tuple[str, str]:
    client = make_client(cfg)
    kw = build_chat_kwargs(cfg, model, messages, stream=False)
    try:
        r = client.chat.completions.create(**kw)
    except openai.BadRequestError as e:
        if "temperature" not in str(e).lower() and "response_format" not in str(e).lower():
            raise
        kw.pop("temperature", None)
        kw.pop("response_format", None)
        r = client.chat.completions.create(**kw)
    if not r.choices:
        return "", ""
    return extract_message_parts(r.choices[0].message)


def chat(cfg, model, system, user_content) -> str:
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user_content}]
    content, _ = chat_with_reasoning(cfg, model, messages)
    return content


def _http_timeout(stall_timeout: float):
    """构造与当前 openai SDK 内部 HTTP 客户端匹配的 Timeout 对象。

    openai >= 2.x/3.x 起内部改用 httpx2，直接传 httpx.Timeout 会被拒绝（TypeError）。
    这里按 openai 实际加载的客户端模块自适应，旧版 openai 回退到数字超时。
    """
    try:
        import openai._base_client as _bc
        mod = getattr(_bc, "httpx2", None) or getattr(_bc, "httpx", None)
        if mod is not None:
            return mod.Timeout(connect=20.0, read=float(stall_timeout), write=30.0, pool=10.0)
    except Exception:
        pass
    return float(stall_timeout)


def _timeout_error_types() -> tuple:
    types = [openai.APITimeoutError, httpx.ReadTimeout, httpx.TimeoutException]
    try:
        import httpx2
        types += [httpx2.ReadTimeout, httpx2.TimeoutException]
    except Exception:
        pass
    return tuple(types)


def chat_stream(cfg, model, messages, stall_timeout: float = BATCH_STALL_TIMEOUT, cancel_event=None):
    """流式调用 LLM，支持 45 秒无新数据超时判定、reasoning_content 解析与实时中止。"""
    timeout = _http_timeout(stall_timeout)
    timeout_errors = _timeout_error_types()
    client = OpenAI(
        base_url=cfg["base_url"].strip().rstrip("/"),
        api_key=cfg.get("api_key") or "sk-no-key",
        timeout=timeout,
        max_retries=0,
    )
    kw = build_chat_kwargs(cfg, model, messages, stream=True)
    try:
        stream = client.chat.completions.create(**kw)
    except openai.BadRequestError as e:
        if "temperature" not in str(e).lower() and "response_format" not in str(e).lower():
            raise
        kw.pop("temperature", None)
        kw.pop("response_format", None)
        stream = client.chat.completions.create(**kw)
    except timeout_errors as e:
        raise BatchStallTimeoutError(f"单批连续 {int(stall_timeout)} 秒无响应，已自动判定超时") from e

    last_data_at = time.monotonic()
    try:
        for chunk in stream:
            if cancel_event is not None and cancel_event.is_set():
                raise CheckAbortedError("用户已中止核查")
            now_t = time.monotonic()
            if now_t - last_data_at > stall_timeout:
                raise BatchStallTimeoutError(f"单批连续 {int(stall_timeout)} 秒无新数据返回，已判定超时")
            if not getattr(chunk, "choices", None):
                continue
            delta = chunk.choices[0].delta
            content, reasoning = extract_delta_parts(delta)
            if reasoning:
                last_data_at = now_t
                yield {"type": "reasoning", "delta": reasoning}
            if content:
                last_data_at = now_t
                yield {"type": "content", "delta": content}
    except timeout_errors as e:
        raise BatchStallTimeoutError(f"单批连续 {int(stall_timeout)} 秒无新数据返回，已判定超时") from e
    finally:
        try:
            stream.close()
        except Exception:
            pass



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
    if isinstance(obj.get("red_flags"), list):
        rfs = []
        for rf in obj["red_flags"]:
            if not isinstance(rf, dict) or not (_s(rf.get("title")) or _s(rf.get("detail"))):
                continue
            item = {k: _s(rf.get(k)) for k in RED_FLAG_FIELDS}
            item["severity"] = "HIGH" if item["severity"].upper() in ("HIGH", "高", "严重") else "MEDIUM"
            rfs.append(item)
        out["red_flags"] = rfs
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


def extract_generic_json(text: str) -> dict | None:
    """从模型输出中提取任意 JSON 对象（剥离 <think> 与围栏，兼容尾随逗号）。"""
    if not text:
        return None
    t = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    cands = [m.group(1) for m in re.finditer(r"```(?:json|JSON)?\s*(.*?)```", t, re.S)]
    i, j = t.find("{"), t.rfind("}")
    if i != -1 and j > i:
        cands.append(t[i:j + 1])
    cands.append(t)
    for c in cands:
        for s in (c, re.sub(r",\s*([}\]])", r"\1", c)):
            try:
                parsed = json.loads(s)
            except Exception:
                continue
            if isinstance(parsed, dict):
                return parsed
    return None


def normalize_consistency_status(s) -> str:
    v = str(s or "").strip().upper()
    if v in ("CONFLICT", "PARTIAL", "MATCH", "NA"):
        return v
    if any(k in v for k in ("CONFLICT", "冲突", "不一致", "打架")):
        return "CONFLICT"
    if any(k in v for k in ("PARTIAL", "缺失", "单方", "部分")):
        return "PARTIAL"
    if any(k in v for k in ("MATCH", "一致", "等价", "相符")):
        return "MATCH"
    return "NA"


def normalize_consistency_result(obj: dict | None) -> dict | None:
    if not isinstance(obj, dict) or not isinstance(obj.get("rows"), list):
        return None
    rows = []
    for r in obj["rows"]:
        if not isinstance(r, dict) or not _s(r.get("dimension")):
            continue
        vals = []
        for v in (r.get("values") or []):
            if not isinstance(v, dict):
                continue
            vals.append({
                "role": _s(v.get("role")),
                "file_name": _s(v.get("file_name")),
                "value": _s(v.get("value")) or "未提及",
                "quote": _s(v.get("quote")),
                "location": _s(v.get("location")),
            })
        rows.append({
            "dimension": _s(r.get("dimension")),
            "status": normalize_consistency_status(r.get("status")),
            "values": vals,
            "analysis": _s(r.get("analysis")),
        })
    if not rows:
        return None
    counts = {
        "conflict_count": sum(1 for x in rows if x["status"] == "CONFLICT"),
        "partial_count": sum(1 for x in rows if x["status"] == "PARTIAL"),
        "match_count": sum(1 for x in rows if x["status"] == "MATCH"),
        "na_count": sum(1 for x in rows if x["status"] == "NA"),
    }
    summary_in = obj.get("summary") if isinstance(obj.get("summary"), dict) else {}
    return {
        "summary": {
            "overall_comment": _s(summary_in.get("overall_comment") or summary_in.get("comment") or ""),
            "total": len(rows),
            **counts,
        },
        "rows": rows,
    }


def extract_evidence_pages(location: str) -> list[int]:
    """从定位文本中提取证据物理页码（供增量复核判定是否波及已 PASS 条款）。"""
    s = str(location or "")
    if not s or "未找到" in s:
        return []
    found: set[int] = set()
    for m in re.finditer(r"第\s*(\d{1,4})\s*(?:[-~–—至]\s*(\d{1,4})\s*)?页", s):
        a = int(m.group(1))
        if 1 <= a <= 2000:
            found.add(a)
        if m.group(2):
            b = int(m.group(2))
            if 1 <= b <= 2000 and abs(b - a) <= 20:
                found.update(range(min(a, b), max(a, b) + 1))
    for m in re.finditer(r"\[?\b[Pp]\.?\s*(\d{1,4})(?:\s*[-~–—]\s*[Pp]?\.?\s*(\d{1,4}))?\b\]?", s):
        a = int(m.group(1))
        if 1 <= a <= 2000:
            found.add(a)
        if m.group(2):
            b = int(m.group(2))
            if 1 <= b <= 2000 and abs(b - a) <= 20:
                found.update(range(min(a, b), max(a, b) + 1))
    for m in re.finditer(r"\b[Pp]age\s*\.?\s*(\d{1,4})\b", s):
        a = int(m.group(1))
        if 1 <= a <= 2000:
            found.add(a)
    return sorted(found)


def normalize_visual_audit_result(obj: dict | None) -> dict | None:
    if not isinstance(obj, dict) or not isinstance(obj.get("findings"), list):
        return None
    valid_dims = {"nameplate", "pictogram", "mark_geometry", "figure_ref"}
    dim_aliases = {
        "铭牌": "nameplate", "标签": "nameplate", "nameplate": "nameplate",
        "象形图": "pictogram", "图标": "pictogram", "iso": "pictogram", "pictogram": "pictogram",
        "标志": "mark_geometry", "几何": "mark_geometry", "ce": "mark_geometry", "ukca": "mark_geometry", "mark_geometry": "mark_geometry",
        "图文": "figure_ref", "编号": "figure_ref", "fig": "figure_ref", "figure_ref": "figure_ref",
    }
    caveat = "⚠️ 物理尺寸需实物卡尺或矢量源文件复核"
    findings = []
    for f in obj["findings"]:
        if not isinstance(f, dict) or not (_s(f.get("item")) or _s(f.get("detail"))):
            continue
        raw_dim = _s(f.get("dimension")).lower()
        dim = raw_dim if raw_dim in valid_dims else "nameplate"
        for k, v in dim_aliases.items():
            if k in raw_dim:
                dim = v
                break
        raw_st = _s(f.get("status")).upper()
        if raw_st in ("PASS", "FAIL", "WARNING", "MANUAL_VERIFY"):
            st = raw_st
        elif any(k in raw_st for k in ("MANUAL", "复核", "卡尺", "尺寸")):
            st = "MANUAL_VERIFY"
        elif any(k in raw_st for k in ("FAIL", "缺失", "不符", "错误")):
            st = "FAIL"
        elif any(k in raw_st for k in ("WARN", "风险", "疑似", "注意", "模糊")):
            st = "WARNING"
        else:
            st = "PASS"
        pnote = _s(f.get("physical_size_note"))
        detail = _s(f.get("detail"))
        if st == "MANUAL_VERIFY" and "卡尺" not in pnote and "物理尺寸" not in pnote:
            pnote = (pnote + " " + caveat).strip()
        elif not pnote and any(k in (detail + _s(f.get("item"))).lower() for k in ("5 mm", "5mm", "2.4 mm", "2.4mm", "物理尺寸", "毫米")):
            st = "MANUAL_VERIFY"
            pnote = caveat
        findings.append({
            "dimension": dim,
            "item": _s(f.get("item")),
            "status": st,
            "location": _s(f.get("location")),
            "detail": detail,
            "physical_size_note": pnote,
            "suggestion": _s(f.get("suggestion")),
        })
    if not findings:
        return None
    counts = {
        "pass_count": sum(1 for x in findings if x["status"] == "PASS"),
        "fail_count": sum(1 for x in findings if x["status"] == "FAIL"),
        "warning_count": sum(1 for x in findings if x["status"] == "WARNING"),
        "manual_verify_count": sum(1 for x in findings if x["status"] == "MANUAL_VERIFY"),
    }
    summary_in = obj.get("summary") if isinstance(obj.get("summary"), dict) else {}
    return {
        "summary": {
            "overall_comment": _s(summary_in.get("overall_comment") or summary_in.get("comment") or ""),
            "total": len(findings),
            **counts,
        },
        "findings": findings,
    }


_STATUS_RANK = {"FAIL": 1, "NA": 2, "PARTIAL": 3, "PASS": 4}
_RECTIFY_RANK = {"NOT_FIXED": 1, "PARTIALLY_FIXED": 2, "FIXED": 3}


def _clause_key(c: str) -> str:
    return re.sub(r"\s+", " ", (c or "").strip()).lower()


def merge_batch_results(
    results: list[dict], spellcheck: bool = False, is_recheck: bool = False, red_flag_check: bool = False
) -> dict | None:
    """将多个分批核查的结构化结果合并为单一结果（按条款取最优证据：PASS > PARTIAL > NA > FAIL）。"""
    valid = [r for r in results if isinstance(r, dict) and isinstance(r.get("items"), list)]
    if not valid:
        return None
    if len(valid) == 1:
        out = json.loads(json.dumps(valid[0], ensure_ascii=False))
        if spellcheck and "language_issues" not in out:
            out["language_issues"] = []
        if is_recheck and "recheck" not in out:
            out["recheck"] = {"overall_diff": "模型未返回结构化整改对比摘要，请查看下方全量条款对照。", "rectifications": [], "other_changes": []}
        if red_flag_check and "red_flags" not in out:
            out["red_flags"] = []
        return out

    merged_items: dict[str, dict] = {}
    order: list[str] = []
    comments: list[str] = []
    lang_seen: set[tuple[str, str]] = set()
    lang_issues: list[dict] = []
    rf_seen: set[tuple[str, str, str]] = set()
    red_flags: list[dict] = []
    rect_map: dict[str, dict] = {}
    rect_order: list[str] = []
    other_changes: list[dict] = []
    other_seen: set[tuple[str, str]] = set()
    rc_diffs: list[str] = []

    for idx, res in enumerate(valid, 1):
        c = _s((res.get("summary") or {}).get("overall_comment"))
        if c and c not in comments:
            comments.append(c)
        for it in res.get("items") or []:
            key = _clause_key(it.get("clause")) or f"__item_{len(order)}_{idx}"
            if key not in merged_items:
                merged_items[key] = dict(it)
                order.append(key)
            else:
                prev = merged_items[key]
                r_prev = _STATUS_RANK.get(prev.get("status"), 0)
                r_new = _STATUS_RANK.get(it.get("status"), 0)
                if r_new > r_prev:
                    cand = dict(it)
                    if not cand.get("standard_text") and prev.get("standard_text"):
                        cand["standard_text"] = prev["standard_text"]
                    if cand.get("status") in ("FAIL", "PARTIAL") and not cand.get("suggested_copy") and prev.get("suggested_copy"):
                        cand["suggested_copy"] = prev["suggested_copy"]
                    merged_items[key] = cand
                elif r_new == r_prev and it.get("status") in ("PASS", "PARTIAL"):
                    if it.get("location") and it["location"] not in (prev.get("location") or "") and it["location"] != "未找到":
                        prev["location"] = "；".join(filter(None, [prev.get("location"), it["location"]]))
                    if it.get("manual_quote") and len(it["manual_quote"]) > len(prev.get("manual_quote") or ""):
                        prev["manual_quote"] = it["manual_quote"]
                    if it.get("suggested_copy") and len(it["suggested_copy"]) > len(prev.get("suggested_copy") or ""):
                        prev["suggested_copy"] = it["suggested_copy"]
                elif r_new == r_prev and it.get("status") == "FAIL":
                    if it.get("suggested_copy") and len(it["suggested_copy"]) > len(prev.get("suggested_copy") or ""):
                        prev["suggested_copy"] = it["suggested_copy"]

        for li in (res.get("language_issues") or []):
            lk = (_s(li.get("location")), _s(li.get("original")))
            if lk not in lang_seen:
                lang_seen.add(lk)
                lang_issues.append(dict(li))

        for rf in (res.get("red_flags") or []):
            rk = (_s(rf.get("category")), _s(rf.get("location")), _s(rf.get("title")))
            if rk not in rf_seen:
                rf_seen.add(rk)
                red_flags.append(dict(rf))

        rc = res.get("recheck")
        if isinstance(rc, dict):
            od = _s(rc.get("overall_diff"))
            if od and od not in rc_diffs:
                rc_diffs.append(od)
            for rx in (rc.get("rectifications") or []):
                rk = _clause_key(rx.get("clause")) or f"__rc_{len(rect_order)}"
                if rk not in rect_map:
                    rect_map[rk] = dict(rx)
                    rect_order.append(rk)
                elif _RECTIFY_RANK.get(rx.get("rectify_status"), 0) > _RECTIFY_RANK.get(rect_map[rk].get("rectify_status"), 0):
                    rect_map[rk] = dict(rx)
            for oc in (rc.get("other_changes") or []):
                ok = (_s(oc.get("location")), _s(oc.get("description")))
                if ok not in other_seen:
                    other_seen.add(ok)
                    other_changes.append(dict(oc))

    items = [merged_items[k] for k in order]
    counts = {k.lower(): sum(1 for x in items if x["status"] == k) for k in ("PASS", "PARTIAL", "FAIL", "NA")}
    out = {
        "summary": {
            "total": len(items),
            **counts,
            "overall_comment": " ".join(comments[:3]),
        },
        "items": items,
    }
    if spellcheck or lang_issues:
        out["language_issues"] = lang_issues
    if red_flag_check or red_flags:
        out["red_flags"] = red_flags
    if is_recheck or rect_order or other_changes or rc_diffs:
        out["recheck"] = {
            "overall_diff": " ".join(rc_diffs[:3]) or "已完成多批次整改复查对比，请查看下方逐条整改结果。",
            "rectifications": [rect_map[k] for k in rect_order],
            "other_changes": other_changes,
        }
    return out


if __name__ == "__main__":  # 简易自检：python -m app.llm
    raw = '思考中...\n```json\n{"summary":{"overall_comment":"ok"},"items":[{"clause":"4.2 a)","status":"已包含"},{"clause":"b","status":"FAIL",}]}\n```'
    r = extract_json(raw)
    assert r and r["summary"]["pass"] == 1 and r["summary"]["fail"] == 1, r
    assert extract_json("这不是 JSON") is None
    assert normalize_status("不符合") == "FAIL" and normalize_status("n/a") == "NA"
    print("llm self-check OK")
