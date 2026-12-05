"""模型状态检测：把任何一次失败精确归入且只归入一个状态（互斥且穷尽，“不重不漏”）。

分类规则按优先级“首次命中即停”：
  1. 抛出处已确知原因（LLMError.kind，如未配置 / 超时 / 网络 / 安全拦截 / 输出不合法）；
  2. 状态码 + 关键词的特例修正（如 HTTP 400 但消息是 API_KEY_INVALID → 认证失败；
     HTTP 429 但消息是余额/账单 → 额度耗尽）；
  3. 纯状态码映射（401/402/403/404/408/413/429/5xx…）；
  4. 无状态码时的关键词（订阅 CLI 的“not logged in / usage limit / timed out / 地区不受支持”等）；
  5. 以上都不命中 → unknown（附原始信息，绝不猜测）。
成功调用再细分为 ok 与 degraded（可用但走了降级路径或明显偏慢），二者也互斥。
另有两个“非结果”状态：unchecked（从未检测）与 checking（检测中），只用于界面显示。
"""
from __future__ import annotations

import json
import re
import threading
import time
from datetime import datetime, timezone
from typing import Any

from .config import CLI_PROVIDERS, settings

# id → 标签 / 分组 / 色调 / 是否可能“稍后自行恢复” / 处理建议
STATUSES: dict[str, dict[str, Any]] = {
    "ok": {"label": "正常", "group": "可用", "tone": "ok", "transient": False,
           "hint": "结构化输出调用成功。"},
    "degraded": {"label": "降级可用", "group": "可用", "tone": "warn", "transient": False,
                 "hint": "能用，但走了降级路径或响应偏慢；结果质量/速度可能不如预期，原因见明细。"},
    "not_configured": {"label": "未配置", "group": "配置", "tone": "muted", "transient": False,
                       "hint": "没有密钥或找不到 CLI，未发出任何网络请求。按提示补全 .env 后重启服务。"},
    "auth_failed": {"label": "认证失败", "group": "配置", "tone": "err", "transient": False,
                    "hint": "密钥无效/已吊销，或订阅 CLI 未登录、登录已过期。"},
    "forbidden": {"label": "无权限", "group": "配置", "tone": "err", "transient": False,
                  "hint": "密钥有效但无权使用：地区不受支持、项目未开通该模型，或密钥被限制了可调用的 API。"},
    "model_not_found": {"label": "模型不存在", "group": "配置", "tone": "err", "transient": False,
                        "hint": "模型名写错、已下线，或当前账户/网关没有该模型。检查 *_MODEL / *_MODELS。"},
    "input_too_large": {"label": "输入超限", "group": "请求", "tone": "err", "transient": False,
                        "hint": "请求超出模型上下文或网关体积上限。调小 MAX_DIRECT_CHARS 让程序先分块摘要。"},
    "bad_request": {"label": "请求被拒", "group": "请求", "tone": "err", "transient": False,
                    "hint": "接口不接受本次参数（如不支持工具调用/结构化输出、CLI 版本过旧）。查看原始信息。"},
    "quota_exhausted": {"label": "额度耗尽", "group": "账户", "tone": "err", "transient": False,
                        "hint": "余额不足、账单未开通，或订阅用量已达上限。充值/等待额度重置后再试。"},
    "rate_limited": {"label": "限流", "group": "账户", "tone": "warn", "transient": True,
                     "hint": "请求过于频繁（每分钟次数/令牌数受限）。稍候再试，或降低并发任务数。"},
    "overloaded": {"label": "服务过载", "group": "服务", "tone": "warn", "transient": True,
                   "hint": "上游暂时过载或不可用（HTTP 503/529）。与你的配置无关，稍后再试或换模型。"},
    "server_error": {"label": "服务端错误", "group": "服务", "tone": "err", "transient": True,
                     "hint": "上游内部错误（HTTP 500/502 等 5xx）。通常是临时故障，稍后再试。"},
    "timeout": {"label": "超时", "group": "网络", "tone": "warn", "transient": True,
                "hint": "在时限内没有得到响应（客户端超时、HTTP 408/504/524、CLI 超时）。"},
    "network": {"label": "网络不通", "group": "网络", "tone": "err", "transient": True,
                "hint": "无法连到接口：DNS、防火墙、代理（HTTPS_PROXY）、TLS 或接口地址有误。"},
    "blocked": {"label": "内容拦截", "group": "输出", "tone": "warn", "transient": False,
                "hint": "模型或平台的安全策略拒绝了这段内容。检测探针内容无害，若在探针中出现说明账户侧策略较严。"},
    "invalid_output": {"label": "输出不合法", "group": "输出", "tone": "err", "transient": False,
                       "hint": "调用成功但输出为空、被截断或不是合法 JSON，该模型不适合结构化剖析。"},
    "unknown": {"label": "未知错误", "group": "其他", "tone": "err", "transient": False,
                "hint": "未能归类的失败，请查看原始信息。"},
}
# 界面用的非结果状态
UI_STATES = {
    "unchecked": {"label": "未检测", "group": "", "tone": "muted", "hint": "尚未检测。检测会真实调用一次模型。"},
    "checking": {"label": "检测中", "group": "", "tone": "muted", "hint": "正在调用…"},
}
FAILURE_STATUSES = tuple(k for k in STATUSES if k not in ("ok", "degraded"))

# ------------------------------------------------------------------ 关键词表（小写匹配）
_KW = {
    "auth": ("api_key_invalid", "invalid api key", "invalid x-api-key", "incorrect api key", "invalid_api_key",
             "authentication", "unauthorized", "unauthenticated", "not logged in", "please run /login",
             "login required", "please log in", "auth login", "no auth", "set an auth method", "oauth",
             "token expired", "token has been revoked", "credentials", "refresh_token", "re-authenticate",
             "session expired", "not authenticated"),
    "forbidden": ("permission_denied", "permission denied", "location is not supported", "region",
                  "country", "not allowed", "forbidden", "access denied"),
    # 地区不受支持的明确说法（Gemini API / gemini-api：“User location is not supported for the API use”；
    # Antigravity：“not eligible … not currently available in your location”）。CLI 报错没有状态码，单独识别
    "region": ("location is not supported", "not available in your location", "not currently available in your",
               "unsupported_country", "eligibility check failed"),
    "model": ("model_not_found", "does not exist", "not a valid model", "no endpoints found", "unknown model",
              "model not found", "invalid model", "no such model", "is not found for api version",
              "not supported for generatecontent"),
    "context": ("context_length", "context length", "maximum context", "context window", "prompt is too long",
                "too many tokens", "request too large", "payload too large", "input is too long",
                "exceeds the maximum", "exceeds the context", "token limit", "max_context",
                "input_truncated", "<truncated ", "输入过长被截断"),
    "quota": ("insufficient_quota", "insufficient credits", "insufficient balance", "billing", "credit",
              "balance", "payment required", "usage limit", "hit your limit", "limit reached", "plan limit",
              "out of quota", "exceeded your current quota", "quota exceeded", "quota_exceeded", "quota",
              "resource_exhausted", "exhausted your capacity", "usage_limit_reached", "try again at",
              "daily limit", "weekly limit", "monthly limit", "spending limit", "out of credits",
              "credits exhausted"),
    "per_minute": ("per minute", "perminute", "per_minute", "requests per", "tokens per", "rpm", "tpm",
                   "rate limit", "rate_limit", "slow down"),
    "too_many": ("too many requests",),
    "overloaded": ("overloaded", "unavailable", "capacity", "try again later", "high demand",
                   "service unavailable", "temporarily unavailable", "bad gateway", "at capacity"),
    "timeout": ("timed out", "timeout", "deadline exceeded", "deadline_exceeded", "etimedout",
                "took too long", "exceeded deadline"),
    "network": ("网络错误", "connecterror", "connection refused", "connection reset", "name or service not known",
                "getaddrinfo", "enotfound", "econnrefused", "econnreset", "proxy", "ssl", "certificate",
                "network is unreachable", "stream disconnected", "connection closed", "broken pipe",
                "socket hang up", "unexpected eof", "fetch failed", "econnaborted", "ehostunreach",
                "reconnecting"),
    "blocked": ("blockreason", "safety", "content_filter", "content policy", "refusal", "prohibited_content",
                "moderation", "blocked by content safety", "copyrighted works", "copyrighted material",
                "recitation"),
    "bad_request": ("unknown option", "unexpected argument", "unrecognized", "unknown argument", "unknown flag",
                    "invalid_request", "invalid argument", "invalid_argument"),
    "server_error": ("unspecified provider stop reason", "response attempt was discarded",
                     "output retries exhausted", "agent executor error", "internal server error",
                     "internal_error", "bad_gateway", '"code_kind":"grpc"'),
    "invalid": ("不是 json", "无法解析", "未返回内容", "未返回结构化结果", "not valid json",
                "返回空内容", "输出为空"),
}


def _has(low: str, group: str) -> bool:
    return any(k in low for k in _KW[group])


def _status_from_text(msg: str) -> int | None:
    m = re.search(r"(?:HTTP|unexpected\s+status|status(?:\s+code)?)\s*[:=]?\s*([45]\d{2})\b", msg, re.I)
    if m:
        return int(m.group(1))
    m = re.search(r"\b(401|402|403|404|408|413|429|500|502|503|504|524|529)\s+"
                  r"(?:unauthorized|payment|forbidden|not found|timeout|payload|too many|internal|bad gateway|"
                  r"service unavailable|gateway timeout)", msg, re.I)
    return int(m.group(1)) if m else None


def classify(exc: BaseException | str, *, status: int | None = None) -> str:
    """把异常（或错误文本）映射为 STATUSES 中的唯一一个失败状态。"""
    msg = str(exc)
    low = msg.lower()
    kind = getattr(exc, "kind", None)
    if kind in STATUSES and kind not in ("ok", "degraded"):
        return kind  # 规则 1
    code = status or getattr(exc, "status", None) or _status_from_text(msg)

    if code:
        # 规则 2：状态码 + 关键词的特例
        if code in (400, 403) and _has(low, "auth") and "permission" not in low:
            return "auth_failed"  # 如 Gemini 400 API_KEY_INVALID
        if code in (400, 403, 404, 422) and _has(low, "model") and not _has(low, "context"):
            return "model_not_found"
        if code in (400, 413, 422) and _has(low, "context"):
            return "input_too_large"
        if code == 400 and _has(low, "forbidden") and ("location" in low or "region" in low):
            return "forbidden"
        if code in (400, 403) and _has(low, "blocked"):
            return "blocked"
        if code == 429:
            if _has(low, "per_minute"):
                return "rate_limited"
            if _has(low, "quota"):
                return "quota_exhausted"
            return "rate_limited"
        if code == 403 and _has(low, "quota") and not _has(low, "per_minute"):
            return "quota_exhausted"
        # 规则 3：纯状态码
        if code == 401:
            return "auth_failed"
        if code == 402:
            return "quota_exhausted"
        if code == 403:
            return "forbidden"
        if code == 404:
            return "model_not_found"
        if code in (408, 504, 524):
            return "timeout"
        if code == 413:
            return "input_too_large"
        if code in (503, 529):
            return "overloaded"
        if 500 <= code <= 599:
            return "server_error"
        if 400 <= code <= 499:
            return "bad_request"

    # 规则 4：无状态码（CLI / 网络层）——按“越具体越先”排序
    if _has(low, "invalid"):
        return "invalid_output"
    if _has(low, "region"):
        return "forbidden"  # 先于认证：agy 的地区资格报错里常带 “account / eligibility” 字样，但重新登录解决不了
    if _has(low, "auth"):
        return "auth_failed"
    if _has(low, "model"):
        return "model_not_found"
    if _has(low, "context"):
        return "input_too_large"
    if _has(low, "per_minute"):
        return "rate_limited"
    if _has(low, "quota"):
        return "quota_exhausted"
    if _has(low, "too_many"):
        return "rate_limited"
    if _has(low, "overloaded"):
        return "overloaded"
    if _has(low, "timeout"):
        return "timeout"
    if _has(low, "network"):
        return "network"
    if _has(low, "blocked"):
        return "blocked"
    if _has(low, "bad_request"):
        return "bad_request"
    if _has(low, "server_error"):
        return "server_error"
    if "未配置" in msg or "找不到命令行工具" in msg:
        return "not_configured"
    return "unknown"  # 规则 5


def status_info(sid: str) -> dict:
    return {"id": sid, **(STATUSES.get(sid) or UI_STATES.get(sid) or STATUSES["unknown"])}


def taxonomy() -> list[dict]:
    return [status_info(k) for k in STATUSES]


# ------------------------------------------------------------------ 探针
PROBE_SCHEMA = {
    "type": "object",
    "properties": {
        "reply": {"type": "string", "description": "固定回复“连通”"},
        "sum": {"type": "integer", "description": "2 加 3 的结果"},
    },
    "required": ["reply", "sum"],
}


def _key(provider: str, model: str) -> str:
    return f"{provider}|{model or ''}"


_lock = threading.Lock()
_cache: dict[str, dict] | None = None


def _path():
    return settings.data_dir / "health.json"


def _load() -> dict[str, dict]:
    global _cache
    if _cache is None:
        try:
            _cache = json.loads(_path().read_text("utf-8"))
            if not isinstance(_cache, dict):
                _cache = {}
        except (OSError, ValueError):
            _cache = {}
    return _cache


def results() -> dict[str, dict]:
    with _lock:
        return dict(_load())


def _save(result: dict) -> None:
    with _lock:
        data = _load()
        data[_key(result["provider"], result["model"])] = result
        tmp = _path().with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")
        tmp.replace(_path())


def degraded_reasons(client: Any, out: dict, latency: float, provider: str) -> list[str]:
    reasons = []
    level = getattr(client, "level", 0) or 0
    if level == 1:
        reasons.append("不支持强制工具调用，已降级为 JSON 模式")
    elif level >= 2:
        reasons.append("不支持工具调用与 JSON 模式，已降级为纯提示词 JSON（易出错）")
    if getattr(client, "native_schema", True) is False:
        reasons.append("不支持原生结构化输出（Schema），改用提示词约束 JSON")
    if getattr(client, "repaired", 0):
        reasons.append("首次输出不是合法 JSON，经修复重试后成功")
    if getattr(client, "max_tokens_cap", None):
        reasons.append(f"输出上限被接口限制为 {client.max_tokens_cap} tokens，长篇剖析可能被截断")
    if out.get("_warnings"):
        reasons.extend(str(w) for w in out["_warnings"])
    slow = settings.health_slow_seconds_cli if provider in CLI_PROVIDERS else settings.health_slow_seconds
    if latency > slow:
        reasons.append(f"响应慢：{latency:.1f} 秒（阈值 {slow} 秒）")
    return reasons


def probe(provider: str, model: str = "", *, save: bool = True) -> dict:
    """真实调用一次（极小的结构化输出任务），返回带状态的检测结果。不重试，以便如实反映当前状态。"""
    from .llm import LLMError, make_client

    model = (model or "").strip()
    started = time.monotonic()
    res: dict[str, Any] = {
        "provider": provider, "provider_label": settings.label_for(provider), "model": model,
        "resolved_model": "", "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "latency_ms": None, "status": "unknown", "http_status": None, "detail": "", "reasons": [],
    }
    try:
        client = make_client(model or None, provider)
        res["resolved_model"] = getattr(client, "model", "") or ""
        client.max_attempts = 1
        out = client.call_tool(system="你是连通性测试助手，只做被要求的事。", document=None,
                               prompt="请在 reply 字段回复“连通”，在 sum 字段填 2 加 3 的结果。",
                               tool_name="health_probe", tool_description="返回连通性测试结果",
                               schema=PROBE_SCHEMA, max_tokens=1000)
        latency = getattr(client, "simulated_latency", None) or (time.monotonic() - started)
        res["latency_ms"] = int(latency * 1000)
        if not isinstance(out, dict) or not str(out.get("reply") or "").strip():
            res.update(status="invalid_output", detail=f"返回结构缺少 reply 字段：{str(out)[:300]}")
        else:
            reasons = degraded_reasons(client, out, latency, provider)
            res.update(status="degraded" if reasons else "ok", reasons=reasons,
                       detail=f"回复：{str(out.get('reply'))[:40]}；2+3={out.get('sum')}")
            usage = getattr(client, "usage", {}) or {}
            if usage.get("cost_usd") is not None:
                res["cost_usd"] = usage["cost_usd"]
    except LLMError as exc:
        res["latency_ms"] = int((time.monotonic() - started) * 1000)
        res["status"] = classify(exc)
        res["http_status"] = getattr(exc, "status", None) or _status_from_text(str(exc))
        res["detail"] = str(exc)[:1200]
    except Exception as exc:  # noqa: BLE001 — 任何意外都要落到一个状态上，不能漏
        res["latency_ms"] = int((time.monotonic() - started) * 1000)
        res["status"] = classify(exc)
        res["detail"] = f"{type(exc).__name__}: {exc}"[:1200]
    res["hint"] = STATUSES[res["status"]]["hint"]
    if save:
        _save(res)
    return res


def overview() -> dict:
    """前端“模型状态”面板：每个可选服务商 × 每个候选模型的最近一次结果。
    未检测过但配置缺失的，直接给出 not_configured（无需调用即可确定）。"""
    saved = results()
    rows = []
    for p in settings.enabled_providers:
        cfg_err = settings.config_error_for(p)
        for m in settings.models_for(p):
            r = saved.get(_key(p, m))
            if cfg_err and (not r or r.get("status") != "not_configured"):
                r = {"provider": p, "model": m, "status": "not_configured", "detail": cfg_err,
                     "hint": STATUSES["not_configured"]["hint"], "checked_at": None, "static": True}
            rows.append({"provider": p, "provider_label": settings.label_for(p), "model": m,
                         "cli": p in CLI_PROVIDERS, "result": r or {"status": "unchecked"}})
    return {"taxonomy": taxonomy(), "ui_states": [{"id": k, **v} for k, v in UI_STATES.items()], "rows": rows}
