"""LLM 访问层：多服务商统一接口。

所有客户端都实现同一个方法 `call_tool(system, document, prompt, tool_name, tool_description, schema)`，
返回符合 JSON Schema 的 dict；流水线（pipeline.py）完全不关心背后是哪家模型。

- AnthropicClient：Anthropic Messages API，强制 tool_use 产出结构化 JSON，
  并对原文块启用 prompt caching —— 同一份文档会被五个阶次、多轮反身迭代反复读取，缓存能显著降本。
- OpenAIResponsesClient：OpenAI 官方 Responses API（/v1/responses），强制函数调用产出 JSON。
  GPT-6 系列的工具调用只在 Responses API 上可用。原文放在固定前缀，命中 OpenAI 的自动前缀缓存。
- OpenAIChatClient：经典 /chat/completions，适配一切“OpenAI 兼容”服务（DeepSeek、通义千问、Kimi、
  智谱、Ollama、vLLM、OpenRouter……）。不支持强制工具调用时自动降级为 JSON 模式 / 纯提示词 JSON。
- OpenRouter：复用 OpenAIChatClient，额外加 cache_control 缓存断点、session_id 粘性路由、
  require_parameters（只走支持工具调用的上游），并记录 OpenRouter 返回的实际费用。
- GeminiClient：Google Gemini generateContent，使用 responseJsonSchema 结构化输出（隐式缓存自动生效）。
- FakeClient：按 JSON Schema 生成占位数据，用于离线测试整条流水线（LLM_PROVIDER=fake）。
- 命令行后端见 cli_llm.py：订阅 CLI（claude_cli / codex_cli / agy_cli / gemini_cli）调用本机已登录的官方 CLI，
  无需 API 密钥；gemini_api_cli 调用 Google 的 gemini-api，用 GEMINI_API_KEY 按量计费。
"""
from __future__ import annotations

import hashlib
import json
import random
import re
import time
from typing import Any

import httpx

from .config import settings


class Cancelled(Exception):
    """任务被用户主动暂停或取消（已保存断点，可随时继续）。"""


class LLMError(Exception):
    """统一的模型调用错误。status = 上游 HTTP 状态码（如有）；kind = 明确的错误类别
    （取值见 health.STATUSES，如 not_configured / timeout / network / blocked / invalid_output），
    由抛出处在“确知原因”时填写；未填写时由 health.classify 依据状态码与关键词推断。
    detail = 可选的原始诊断输出（CLI stderr/stdout 片段等），供前端折叠查看排错。"""

    def __init__(self, message: str = "", *, status: int | None = None, kind: str | None = None,
                 detail: str | None = None):
        super().__init__(message)
        self.status = status
        self.kind = kind
        self.detail = detail


class _BadRequest(Exception):
    """HTTP 400/422：参数不被接受，子类可据此降级重试。"""

    def __init__(self, status: int, text: str):
        super().__init__(text)
        self.status = status
        self.text = text


RETRY_STATUS = (408, 409, 429, 500, 502, 503, 504, 529)


def short_error(text: str) -> str:
    """把各家冗长的错误 JSON 压缩成一行：message [code/reason]。"""
    try:
        obj = json.loads(text)
        err = obj.get("error", obj) if isinstance(obj, dict) else obj
        if isinstance(err, dict) and err.get("message"):
            tags = [str(err[k]) for k in ("type", "code", "status") if err.get(k)]
            for d in err.get("details") or []:
                if isinstance(d, dict) and d.get("reason"):
                    tags.append(d["reason"])
            return f"{err['message']} [{' / '.join(dict.fromkeys(tags))}]" if tags else str(err["message"])
    except (ValueError, AttributeError, TypeError):
        pass
    return " ".join((text or "").split())[:600]


def _unwrap_dict(obj: Any) -> dict | None:
    if isinstance(obj, dict):
        return obj
    if isinstance(obj, list) and len(obj) == 1 and isinstance(obj[0], dict):
        return obj[0]
    return None


def _scan_json_object(s: str) -> tuple[dict | None, str]:
    """用 JSONDecoder.raw_decode 扫描文本中所有可能的 JSON 对象，取跨度最大的合法 dict。
    容忍前后废话、前言里夹杂的 {变量}、以及字符串值内部嵌套的 ``` 代码块。"""
    dec = json.JSONDecoder()
    best: dict | None = None
    best_span = -1
    last_err = ""
    i = 0
    n = len(s)
    while i < n:
        pos = s.find("{", i)
        if pos < 0:
            break
        try:
            obj, end = dec.raw_decode(s, pos)
            d = _unwrap_dict(obj)
            if d is not None and (end - pos) > best_span:
                best = d
                best_span = end - pos
            i = max(pos + 1, end)
        except json.JSONDecodeError as exc:
            last_err = str(exc)
            i = pos + 1
    return best, last_err


def extract_json(text: str) -> dict:
    """从模型文本中稳健地取出 JSON 对象（容忍 ```json 代码块、前后废话、前言花括号与内嵌代码块）。"""
    s = (text or "").strip()
    if not s:
        raise LLMError("模型未返回内容（输出为空）。", kind="invalid_output")

    # 1. 整体直接解析
    try:
        obj = json.loads(s)
        d = _unwrap_dict(obj)
        if d is not None:
            return d
        raise LLMError("模型输出的 JSON 不是对象。", kind="invalid_output")
    except json.JSONDecodeError:
        pass

    # 2. 尝试所有 ```json / ``` 代码块（倒序优先，避免前面的说明代码块干扰；也兼容贪婪外层围栏）
    candidates: list[str] = []
    fenced = list(re.finditer(r"```(?:json|JSON)?\s*(.*?)```", s, re.S))
    for m in reversed(fenced):
        blk = m.group(1).strip()
        if blk:
            candidates.append(blk)
    greedy = re.search(r"```(?:json|JSON)?\s*(\{.*\})\s*```", s, re.S)
    if greedy:
        candidates.append(greedy.group(1).strip())
    for cand in candidates:
        try:
            d = _unwrap_dict(json.loads(cand))
            if d is not None:
                return d
        except json.JSONDecodeError:
            d, _ = _scan_json_object(cand)
            if d is not None:
                return d

    # 3. 全文扫描合法 JSON 对象（解决前后废话、前言里的 {x} 花括号、以及未闭合 ``` 的情况）
    best, last_err = _scan_json_object(s)
    if best is not None:
        return best

    # 4. 区分“无 JSON 起始符”与“有 JSON 起始符但语法错误/被截断”
    if "{" not in s:
        raise LLMError(f"模型输出不是 JSON：{s[:300]}", kind="invalid_output")
    trunc = "（可能被截断）" if s.count("{") > s.count("}") else ""
    raise LLMError(f"模型输出的 JSON 无法解析{trunc}：{last_err or '格式错误'}；片段：{s[:300]}",
                   kind="invalid_output")


def _err_code(err: Any) -> int | None:
    """OpenRouter 等在 200 响应体里携带的 error.code（常为 HTTP 状态码数字）。"""
    code = err.get("code") if isinstance(err, dict) else None
    try:
        code = int(code)
    except (TypeError, ValueError):
        return None
    return code if 100 <= code <= 599 else None


def schema_instruction(schema: dict) -> str:
    """当服务不支持原生结构化输出时，把 Schema 写进提示词。"""
    return ("\n\n【输出格式要求】只输出一个 JSON 对象，不要输出任何解释、Markdown 或代码块标记。"
            "该对象必须符合以下 JSON Schema（字段名保持英文原样，字段内容使用要求的输出语言）：\n"
            + json.dumps(schema, ensure_ascii=False, separators=(",", ":")))


def is_error_payload(out: Any, schema: dict | None = None) -> tuple[bool, str, str]:
    """检测模型是否返回了自报错误 JSON（如 {"error": "input_truncated", "message": "..."}），
    而非符合目标 Schema 的分析结果。返回 (是否错误对象, 归类 kind, 错误描述)。"""
    if not isinstance(out, dict):
        return False, "", ""
    props = (schema or {}).get("properties") if isinstance(schema, dict) else {}
    props = props if isinstance(props, dict) else {}
    # 情况 1：显式带有 error / error_code / status=error 键（且该键不在目标 Schema 中）
    err_val = None
    if "error" in out and "error" not in props and out.get("error") not in (None, False, ""):
        err_val = out.get("error")
    elif "error_code" in out and "error_code" not in props and out.get("error_code") not in (None, False, ""):
        err_val = out.get("error_code")
    elif ("status" in out and "status" not in props
          and str(out.get("status") or "").lower() in ("error", "failed", "truncated")):
        err_val = out.get("status")
    if err_val is not None:
        code_str = str(err_val)
        msg = str(out.get("message") or out.get("detail") or out.get("reason") or code_str)
        low = (code_str + " " + msg).lower()
        if any(k in low for k in ("truncat", "截断", "too_long", "too long", "context", "overflow", "too_large")):
            return True, "input_too_large", f"{code_str}：{msg}" if msg != code_str else msg
        return True, "invalid_output", f"{code_str}：{msg}" if msg != code_str else msg
    # 情况 2：正式分析 Schema（>=4 个属性且声明了 required）与输出字段完全零交集（避免误伤 1 字段连通性探针）
    req = (schema or {}).get("required") if isinstance(schema, dict) else None
    if len(props) >= 4 and req and not (set(out.keys()) & set(props.keys())):
        return True, "invalid_output", f"输出字段（{', '.join(list(out.keys())[:6])}）与目标结构完全不匹配"
    return False, "", ""


def validate_tool_output(out: Any, schema: dict | None, label: str = "") -> dict:
    """校验结构化输出，阻止错误 JSON 对象被静默保存为正式报告结果。"""
    if not isinstance(out, dict):
        raise LLMError(f"{label or '模型'}输出的 JSON 不是对象。", kind="invalid_output")
    bad, kind, reason = is_error_payload(out, schema)
    if bad:
        prefix = f"{label} " if label else ""
        if kind == "input_too_large":
            msg = f"{prefix}输入过长被截断，模型拒绝编造：{reason[:450]}"
        else:
            msg = f"{prefix}返回了非预期错误对象而非分析结果：{reason[:450]}"
        raise LLMError(msg, kind=kind, detail=json.dumps(out, ensure_ascii=False, indent=1)[:2500])
    return out


class _BaseClient:
    provider = ""
    label = ""
    max_attempts = 6  # 自检时会调小，避免长时间等待
    max_input_bytes = 0      # 单条消息传输层 UTF-8 字节上限（如 agy 单行 128 KiB 限制）
    prompt_budget_bytes = 0  # 流水线级单次调用预算（0 = 不做语义卡片压缩，如 API 或支持多轮无损流式的 agy）

    def __init__(self, model: str | None = None):
        # 配置检查在 make_client 中完成；这里只确定模型（未指定时用该服务商在 .env 中的默认模型）
        self.model = (model or settings.model_for(self.provider)).strip()
        self.usage = {"input_tokens": 0, "output_tokens": 0, "cache_read_input_tokens": 0,
                      "cache_creation_input_tokens": 0, "calls": 0}
        self.cancel_check = None  # 可选回调 () -> bool：运行中随时感知用户暂停/取消
        self.on_event = None      # 可选回调 (msg: str, level: str) -> None：汇报瞬态重试等日志
        self.transient_hits = 0   # 记录临时限流/过载/断流重试次数，供流水线自适应节流

    def _is_cancelled(self) -> bool:
        return bool(self.cancel_check and self.cancel_check())

    def _emit(self, msg: str, level: str = "warn") -> None:
        if self.on_event:
            try:
                self.on_event(msg, level)
            except Exception:  # noqa: BLE001
                pass

    def _sleep(self, seconds: float) -> None:
        """可中断的退避等待：等待重试期间若用户暂停/取消，立刻退出。"""
        if seconds <= 0:
            if self._is_cancelled():
                raise Cancelled()
            return
        if not self.cancel_check:
            time.sleep(seconds)
            return
        end = time.monotonic() + seconds
        while True:
            if self._is_cancelled():
                raise Cancelled()
            rem = end - time.monotonic()
            if rem <= 0:
                return
            time.sleep(min(0.25, rem))

    def _track(self, inp: int = 0, out: int = 0, cache_read: int = 0, cache_write: int = 0) -> None:
        self.usage["calls"] += 1
        self.usage["input_tokens"] += int(inp or 0)
        self.usage["output_tokens"] += int(out or 0)
        self.usage["cache_read_input_tokens"] += int(cache_read or 0)
        self.usage["cache_creation_input_tokens"] += int(cache_write or 0)

    def _post(self, url: str, headers: dict, body: dict) -> dict:
        """POST + 指数退避重试（429/5xx/网络错误）。400/422 抛 _BadRequest 供降级；其余 4xx 抛 LLMError。"""
        last_err = ""
        last_status: int | None = None
        last_kind: str | None = None
        for attempt in range(self.max_attempts):
            if self._is_cancelled():
                raise Cancelled()
            try:
                with httpx.Client(timeout=settings.request_timeout) as client:
                    resp = client.post(url, headers=headers, json=body)
            except httpx.InvalidURL as exc:
                raise LLMError(f"网络错误：接口地址或代理环境变量无效（{exc}）。"
                               "检查 .env 中的 *_BASE_URL 以及系统的 HTTPS_PROXY / NO_PROXY。", kind="network") from None
            except httpx.HTTPError as exc:
                timeout = isinstance(exc, httpx.TimeoutException)
                last_err = f"{'请求超时' if timeout else '网络错误'}：{type(exc).__name__} {exc}"
                last_status, last_kind = None, ("timeout" if timeout else "network")
                self.transient_hits += 1
                if attempt + 1 < self.max_attempts:
                    wait = min(60, 2 ** attempt + random.random())
                    self._emit(f"{self.label} {last_err[:120]}，{wait:.0f} 秒后自动重试（第 {attempt + 2}/{self.max_attempts} 次）…")
                    self._sleep(wait)
                continue
            if resp.status_code in RETRY_STATUS:
                short = short_error(resp.text)[:300]
                last_err = f"HTTP {resp.status_code}: {short}"
                last_status, last_kind = resp.status_code, None
                # 429 明确是账户余额/配额耗尽（而非每分钟限流）：立刻停下保存断点，不再白白等待重试
                low = short.lower()
                if resp.status_code == 429 and any(
                    k in low for k in ("insufficient_quota", "exceeded your current quota", "insufficient credits",
                                       "insufficient balance", "billing")
                ) and not any(k in low for k in ("per minute", "per_minute", "rpm", "tpm", "rate limit")):
                    raise LLMError(f"{self.label} 额度耗尽：{last_err}", status=429, kind="quota_exhausted")
                self.transient_hits += 1
                retry_after = resp.headers.get("retry-after")
                wait = float(retry_after) if retry_after and retry_after.isdigit() else 2 ** attempt + random.random()
                if attempt + 1 < self.max_attempts:
                    wait = min(90, wait)
                    self._emit(f"{self.label} 触发临时错误（HTTP {resp.status_code}），{wait:.0f} 秒后自动重试（第 {attempt + 2}/{self.max_attempts} 次）…")
                    self._sleep(wait)
                continue
            if resp.status_code in (400, 422) or (resp.status_code == 404 and "parameter" in resp.text.lower()):
                raise _BadRequest(resp.status_code, resp.text[:4000])
            if resp.status_code >= 400:
                raise LLMError(f"{self.label} 返回错误 HTTP {resp.status_code}: {short_error(resp.text)}",
                               status=resp.status_code)
            try:
                return resp.json()
            except ValueError as exc:
                raise LLMError(f"{self.label} 返回的不是 JSON：{resp.text[:300]}",
                               status=resp.status_code, kind="invalid_output") from exc
        raise LLMError(f"{self.label} 多次重试后仍失败：{last_err}", status=last_status, kind=last_kind)

    def _bad(self, err: _BadRequest) -> LLMError:
        return LLMError(f"{self.label} 拒绝了请求 HTTP {err.status}: {short_error(err.text)}", status=err.status)


# ---------------------------------------------------------------- Anthropic
class AnthropicClient(_BaseClient):
    provider = "anthropic"
    label = "Anthropic"

    def call_tool(
        self,
        *,
        system: str,
        document: str | None,
        prompt: str,
        tool_name: str,
        tool_description: str,
        schema: dict,
        max_tokens: int | None = None,
    ) -> dict:
        system_blocks: list[dict] = [{"type": "text", "text": system}]
        if document:
            system_blocks.append({
                "type": "text",
                "text": document,
                "cache_control": {"type": "ephemeral"},
            })
        body = {
            "model": self.model,
            "max_tokens": max_tokens or settings.max_output_tokens,
            "system": system_blocks,
            "messages": [{"role": "user", "content": prompt}],
            "tools": [{"name": tool_name, "description": tool_description, "input_schema": schema}],
            "tool_choice": {"type": "tool", "name": tool_name},
        }
        headers = {
            "x-api-key": settings.anthropic_api_key,
            "anthropic-version": settings.anthropic_version,
            "content-type": "application/json",
        }
        try:
            data = self._post(f"{settings.anthropic_base_url}/v1/messages", headers, body)
        except _BadRequest as err:
            raise self._bad(err) from None
        u = data.get("usage", {})
        self._track(u.get("input_tokens"), u.get("output_tokens"),
                    u.get("cache_read_input_tokens"), u.get("cache_creation_input_tokens"))
        for block in data.get("content", []):
            if block.get("type") == "tool_use" and block.get("name") == tool_name:
                result = validate_tool_output(block.get("input") or {}, schema, self.label)
                if data.get("stop_reason") == "max_tokens":
                    result.setdefault("_warnings", []).append("输出触达 max_tokens 上限，内容可能不完整。")
                return result
        raise LLMError(f"模型未返回结构化结果（stop_reason={data.get('stop_reason')}）。",
                       kind="blocked" if data.get("stop_reason") == "refusal" else "invalid_output")


# ---------------------------------------------------------------- OpenAI
def _openai_headers() -> dict:
    headers = {"content-type": "application/json"}
    if settings.openai_api_key:
        headers["authorization"] = f"Bearer {settings.openai_api_key}"
    if settings.openai_organization:
        headers["openai-organization"] = settings.openai_organization
    return headers


class OpenAIResponsesClient(_BaseClient):
    """OpenAI 官方 Responses API。"""

    provider = "openai"
    label = "OpenAI"

    def call_tool(self, *, system: str, document: str | None, prompt: str, tool_name: str,
                  tool_description: str, schema: dict, max_tokens: int | None = None) -> dict:
        # 固定前缀（instructions + 原文）在前、变化的阶次提示在后，便于命中自动前缀缓存
        inputs: list[dict] = []
        if document:
            inputs.append({"role": "user", "content": [{"type": "input_text", "text": document}]})
        inputs.append({"role": "user", "content": [{"type": "input_text", "text": prompt}]})
        body: dict[str, Any] = {
            "model": self.model,
            "instructions": system,
            "input": inputs,
            "tools": [{"type": "function", "name": tool_name, "description": tool_description,
                       "parameters": schema, "strict": False}],
            "tool_choice": {"type": "function", "name": tool_name},
            "max_output_tokens": max(max_tokens or 0, settings.reasoning_output_tokens),
            "store": False,
        }
        if document:
            body["prompt_cache_key"] = "rr-" + hashlib.sha256(document.encode("utf-8")).hexdigest()[:32]
        if settings.openai_reasoning_effort:
            body["reasoning"] = {"effort": settings.openai_reasoning_effort}
        url = f"{settings.openai_base_url}/responses"
        try:
            data = self._post(url, _openai_headers(), body)
        except _BadRequest as err:
            # 个别网关不认识 prompt_cache_key / store：去掉后再试一次
            if any(k in err.text for k in ("prompt_cache_key", "store")):
                body.pop("prompt_cache_key", None)
                body.pop("store", None)
                try:
                    data = self._post(url, _openai_headers(), body)
                except _BadRequest as err2:
                    raise self._bad(err2) from None
            else:
                raise self._bad(err) from None
        u = data.get("usage") or {}
        self._track(u.get("input_tokens"), u.get("output_tokens"),
                    (u.get("input_tokens_details") or {}).get("cached_tokens"))
        if data.get("error"):
            raise LLMError(f"OpenAI 返回错误：{data['error']}")
        truncated = data.get("status") == "incomplete"
        texts: list[str] = []
        for item in data.get("output", []):
            if item.get("type") == "function_call" and item.get("name") == tool_name:
                try:
                    result = json.loads(item.get("arguments") or "{}")
                except json.JSONDecodeError:
                    result = extract_json(item.get("arguments") or "")
                result = validate_tool_output(result, schema, self.label)
                if truncated:
                    result.setdefault("_warnings", []).append("输出触达 max_output_tokens 上限，内容可能不完整。")
                return result
            if item.get("type") == "message":
                for c in item.get("content", []):
                    if c.get("type") == "output_text":
                        texts.append(c.get("text", ""))
        if texts:
            return validate_tool_output(extract_json("".join(texts)), schema, self.label)
        reason = (data.get("incomplete_details") or {}).get("reason", data.get("status"))
        hint = "（思考耗尽了输出额度，可调大 REASONING_MAX_OUTPUT_TOKENS 或调低 OPENAI_REASONING_EFFORT）" \
            if reason == "max_output_tokens" else ""
        raise LLMError(f"模型未返回结构化结果（{reason}）{hint}",
                       kind="blocked" if reason == "content_filter" else "invalid_output")


class OpenAIChatClient(_BaseClient):
    """经典 Chat Completions，兼容各家 OpenAI 兼容接口（含 OpenRouter）。按需逐级降级：
    0 = 强制工具调用；1 = JSON 模式 + 提示词内 Schema；2 = 纯提示词 JSON。"""

    provider = "openai"
    label = "OpenAI 兼容接口"

    def __init__(self, model: str | None = None, *, base_url: str | None = None, api_key: str | None = None):
        super().__init__(model)
        self.base_url = (base_url or settings.openai_base_url).rstrip("/")
        self.api_key = settings.openai_api_key if api_key is None else api_key
        self.level = 0
        self.official = "api.openai.com" in self.base_url
        self.openrouter = "openrouter.ai" in self.base_url
        if self.openrouter:
            self.label = "OpenRouter"
        self.max_tokens_cap: int | None = None

    def _headers(self) -> dict:
        headers = {"content-type": "application/json"}
        if self.api_key:
            headers["authorization"] = f"Bearer {self.api_key}"
        if self.official and settings.openai_organization:
            headers["openai-organization"] = settings.openai_organization
        if self.openrouter:
            headers["x-title"] = "Reflexive Reader"  # OpenRouter 应用署名（可选，仅用于其后台统计）
        return headers

    def _system_message(self, system: str, document: str | None) -> dict:
        if self.openrouter and document:
            # OpenRouter 上 Claude / Gemini 的提示缓存需要显式 cache_control 断点；
            # 原文在 5 个阶次 × 多轮迭代中被反复读取，缓存命中后按约 0.1 倍输入价计费。
            return {"role": "system", "content": [
                {"type": "text", "text": system},
                {"type": "text", "text": document, "cache_control": {"type": "ephemeral"}},
            ]}
        return {"role": "system", "content": system + (f"\n\n{document}" if document else "")}

    def call_tool(self, *, system: str, document: str | None, prompt: str, tool_name: str,
                  tool_description: str, schema: dict, max_tokens: int | None = None) -> dict:
        tokens = max_tokens or settings.max_output_tokens
        if self.openrouter:  # 推理型模型的思考也计入输出上限
            tokens = max(tokens, settings.reasoning_output_tokens)
        last: _BadRequest | None = None
        while self.level <= 2:
            if self.max_tokens_cap:
                tokens = min(tokens, self.max_tokens_cap)
            user = prompt if self.level == 0 else prompt + schema_instruction(schema)
            body: dict[str, Any] = {
                "model": self.model,
                "messages": [self._system_message(system, document), {"role": "user", "content": user}],
                ("max_completion_tokens" if self.official else "max_tokens"): tokens,
            }
            if self.level == 0:
                body["tools"] = [{"type": "function", "function": {
                    "name": tool_name, "description": tool_description, "parameters": schema}}]
                body["tool_choice"] = {"type": "function", "function": {"name": tool_name}}
            elif self.level == 1:
                body["response_format"] = {"type": "json_object"}
            if self.official and settings.openai_reasoning_effort:
                body["reasoning_effort"] = settings.openai_reasoning_effort
            if self.openrouter:
                # 只路由到支持本次全部参数（工具调用等）的上游；同一文档的请求粘在同一上游以保持缓存
                prov: dict[str, Any] = {"require_parameters": True}
                order = [x.strip() for x in settings.openrouter_provider_order.split(",") if x.strip()]
                if order:
                    prov["order"] = order
                body["provider"] = prov
                if document:
                    body["session_id"] = "rr-" + hashlib.sha256(document.encode("utf-8")).hexdigest()[:32]
                if settings.openrouter_reasoning_effort:
                    body["reasoning"] = {"effort": settings.openrouter_reasoning_effort}
            try:
                data = self._post(f"{self.base_url}/chat/completions", self._headers(), body)
            except _BadRequest as err:
                last = err
                low = err.text.lower()
                if "max_tokens" in low and not self.max_tokens_cap and tokens > 8192:
                    self.max_tokens_cap = 8192  # 许多兼容服务的输出上限是 8K
                    continue
                if any(k in low for k in ("model_not_found", "does not exist", "invalid api key",
                                          "context_length", "maximum context", "not a valid model")):
                    break
                self.level += 1
                continue
            return self._parse(data, tool_name, schema)
        raise self._bad(last) if last else LLMError("请求失败")

    def _parse(self, data: dict, tool_name: str, schema: dict | None = None) -> dict:
        if data.get("error") and not data.get("choices"):
            raise LLMError(f"{self.label} 返回错误：{short_error(json.dumps(data))}", status=_err_code(data["error"]))
        u = data.get("usage") or {}
        details = u.get("prompt_tokens_details") or {}
        cached = details.get("cached_tokens") or u.get("prompt_cache_hit_tokens")
        self._track(u.get("prompt_tokens"), u.get("completion_tokens"), cached, details.get("cache_write_tokens"))
        if u.get("cost") is not None:  # OpenRouter 在 usage 中直接给出本次费用（美元）
            self.usage["cost_usd"] = round(self.usage.get("cost_usd", 0.0) + float(u["cost"]), 6)
        choices = data.get("choices") or []
        if not choices:
            raise LLMError(f"接口未返回 choices：{str(data)[:300]}", kind="invalid_output")
        choice = choices[0]
        if choice.get("error"):
            raise LLMError(f"{self.label} 上游错误：{short_error(json.dumps(choice['error']))}",
                           status=_err_code(choice["error"]))
        msg = choice.get("message") or {}
        result: dict | None = None
        for tc in msg.get("tool_calls") or []:
            fn = tc.get("function") or {}
            if fn.get("name") in (tool_name, None, ""):
                args = fn.get("arguments") or "{}"
                result = args if isinstance(args, dict) else extract_json(args)
                break
        if result is None:
            content = msg.get("content")
            if isinstance(content, list):  # 少数服务返回分段内容
                content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
            if not content:
                raise LLMError(f"模型未返回内容（finish_reason={choice.get('finish_reason')}）。",
                               kind="blocked" if choice.get("finish_reason") == "content_filter" else "invalid_output")
            result = extract_json(content)
        result = validate_tool_output(result, schema, self.label)
        if choice.get("finish_reason") == "length":
            result.setdefault("_warnings", []).append("输出触达 max_tokens 上限，内容可能不完整。")
        return result


# ---------------------------------------------------------------- Gemini
class GeminiClient(_BaseClient):
    provider = "gemini"
    label = "Gemini"

    def __init__(self, model: str | None = None):
        super().__init__(model)
        self.model = self.model.removeprefix("models/")
        self.native_schema = True

    def call_tool(self, *, system: str, document: str | None, prompt: str, tool_name: str,
                  tool_description: str, schema: dict, max_tokens: int | None = None) -> dict:
        parts = [{"text": system}]
        if document:
            parts.append({"text": document})
        gen: dict[str, Any] = {
            "responseMimeType": "application/json",
            "maxOutputTokens": max(max_tokens or 0, settings.reasoning_output_tokens),
        }
        if settings.gemini_thinking_level:
            gen["thinkingConfig"] = {"thinkingLevel": settings.gemini_thinking_level}
        task = f"{prompt}\n\n（本次输出对应结构：{tool_name} —— {tool_description}）"
        url = f"{settings.gemini_base_url}/models/{self.model}:generateContent"
        headers = {"x-goog-api-key": settings.gemini_api_key, "content-type": "application/json"}
        while True:
            body = {
                "systemInstruction": {"parts": parts},
                "contents": [{"role": "user", "parts": [{"text": task if self.native_schema
                                                         else task + schema_instruction(schema)}]}],
                "generationConfig": dict(gen, **({"responseJsonSchema": schema} if self.native_schema else {})),
            }
            try:
                data = self._post(url, headers, body)
                break
            except _BadRequest as err:
                # 旧模型不支持 responseJsonSchema / thinkingLevel 时降级
                if "thinkingConfig" in gen and "thinking" in err.text.lower():
                    gen.pop("thinkingConfig")
                    continue
                if self.native_schema and ("schema" in err.text.lower() or "responseJsonSchema" in err.text):
                    self.native_schema = False
                    continue
                raise self._bad(err) from None
        u = data.get("usageMetadata") or {}
        self._track(u.get("promptTokenCount"),
                    int(u.get("candidatesTokenCount") or 0) + int(u.get("thoughtsTokenCount") or 0),
                    u.get("cachedContentTokenCount"))
        block = (data.get("promptFeedback") or {}).get("blockReason")
        if block:
            raise LLMError(f"Gemini 拒绝处理该内容（blockReason={block}）。", kind="blocked")
        cands = data.get("candidates") or []
        if not cands:
            raise LLMError(f"Gemini 未返回候选结果：{str(data)[:300]}", kind="invalid_output")
        cand = cands[0]
        finish = cand.get("finishReason", "")
        text = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", [])
                       if not p.get("thought"))
        if not text.strip():
            hint = "（思考耗尽了输出额度，可调大 REASONING_MAX_OUTPUT_TOKENS 或设 GEMINI_THINKING_LEVEL=LOW）" \
                if finish == "MAX_TOKENS" else ""
            raise LLMError(f"Gemini 未返回内容（finishReason={finish}）{hint}",
                           kind="blocked" if finish in ("SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII",
                                                        "RECITATION") else "invalid_output")
        result = validate_tool_output(extract_json(text), schema, self.label)
        if finish == "MAX_TOKENS":
            result.setdefault("_warnings", []).append("输出触达 maxOutputTokens 上限，内容可能不完整。")
        return result


class FakeClient:
    """离线假模型：按 schema 生成数据。第四阶在第一轮给出修订指令，第二轮宣布收敛。"""

    def __init__(self, model: str | None = None):
        self.model = (model or "").strip() or "fake"
        self.usage = {"calls": 0}
        self._reflex_round = 0

    def call_tool(self, *, tool_name: str, schema: dict, prompt: str = "", document: str | None = None, **_: Any) -> dict:
        self.usage["calls"] += 1
        if self.model.startswith("sim-"):
            _simulate_failure(self, self.model[4:])
        out = _fake_from_schema(schema, tool_name)
        if tool_name == "order_0_genre" and isinstance(out.get("order_profile"), dict):
            # 短/中篇文本默认归为“学术论文”，超长书稿（>80,000 字符）归为“书籍”
            out["medium"] = "书籍" if len(document or "") > 80_000 else "学术论文"
            # 模拟“原文没有那么多阶”：第三阶缺席（覆盖严格分阶的跳过路径），第二阶隐性
            o3 = out["order_profile"].get("o3") or {}
            o3.update(presence="缺席", score=0.0, quotes=[], rationale="原文没有讨论按误差修订规则的机制。")
            o2 = out["order_profile"].get("o2") or {}
            o2.update(presence="隐性", score=0.4)
            out["dominant_orders"] = [1]
            out["order_structure"] = "一阶显性为主；二阶隐性；三阶原文缺席；四阶显性"
        if tool_name == "order_4_reflexive":
            self._reflex_round += 1
            if self._reflex_round == 1:
                out["revision_directives"] = [
                    {"target_order": 1, "directive": "补充被忽略的反例证据", "reason": "测试", "severity": "major"},
                    {"target_order": 2, "directive": "加入目标改变后的反馈回路", "reason": "测试", "severity": "major"},
                ]
                out["converged"] = False
            else:
                out["revision_directives"] = []
                out["converged"] = True
        if tool_name == "order_2_generative":
            out["causal_links"] = [
                {"from": "道路容量", "to": "出行成本", "polarity": "-", "delay": "short", "note": ""},
                {"from": "出行成本", "to": "交通需求", "polarity": "-", "delay": "long", "note": ""},
                {"from": "交通需求", "to": "拥堵", "polarity": "+", "delay": "none", "note": ""},
                {"from": "拥堵", "to": "出行成本", "polarity": "+", "delay": "none", "note": ""},
            ]
        if tool_name == "volume_five_order_audit":
            m_sp = re.search(r"\[(S\d{3})\s*\|", (document or "") + "\n" + (prompt or ""))
            sp0 = m_sp.group(1) if m_sp else "S001"
            out["volume_summary"] = f"本卷无损五阶精读完成（锚点 {sp0}），完整保留原始推导、机制与反身线索。"
            out["section_highlights"] = [
                {"span_id": sp0, "heading": "本卷核心章节", "key_points": "保留原文完整论证链、关键机制与边界条件。"}
            ]
            out["cross_volume_hooks"] = ["跨卷核心概念界定与动态反馈机制衔接"]
        if tool_name == "retrieve_verbatim_evidence":
            found_ids = re.findall(r"\bS\d{3}\b", prompt or "")
            picked = list(dict.fromkeys(found_ids))[:3] or ["S001"]
            out.update(
                span_ids=picked,
                queries=["feedback", "volatility", "诱导需求", "目标函数"],
                rationale="直接核验原书关键推导、动态反馈与隐含前提的逐字原文。",
            )
        if tool_name == "rewrite_blueprint":
            is_multi = "<multi_model_audit>" in (prompt or "")
            found_ids = list(dict.fromkeys(re.findall(r"\bS\d{3}\b", prompt or "")))
            out.update(
                rewritten_title="当指标开始反噬现实：拥堵、诱发需求与城市可达性的重塑",
                rewritten_subtitle="走出道路扩容幻觉之后的动态治理坐标" if is_multi else "从通行速度崇拜到可达性韧性",
                transcendence_thesis=(
                    "新作跳出“修路与否”的二元供给之争，将原稿默认固定的通行速度指标解放为可被公共讨论修订的变量；"
                    "在不编造任何外部数据的前提下，把动态诱发需求、制度时滞与治理者位置暗中化入流畅的独立论述之中。"
                ),
                multi_model_reconciliation=[
                    {
                        "topic": "高阶机制在场与边界判定",
                        "kind": "跨模型分歧",
                        "models_positions": "各参与模型对高阶隐性/显性边界存在权重差异",
                        "resolution": "回归原文引文核验，将原文明示的局部因果与补全的动态反馈机制在幕后厘清，并熔铸为连贯正文。",
                    }
                ] if is_multi else [],
                source_inventory=[
                    {
                        "original_part": "原文引论与道路扩容直观假设",
                        "core_ideas_and_materials": "扩建车道缓解拥堵的传统供给直觉与短期通畅现象",
                        "assigned_chapter_index": 1,
                        "transformation_strategy": "直击尺子错位与诱发需求的即时反转",
                    },
                    {
                        "original_part": "原文中段供给与需求传导链条",
                        "core_ideas_and_materials": "出行成本下降、通勤方式切换与长期空间外溢",
                        "assigned_chapter_index": 2,
                        "transformation_strategy": "补全动态反馈回路、空间时滞反噬与可修正性调节机制",
                    },
                    {
                        "original_part": "原文结论与城市治理规范指向",
                        "core_ideas_and_materials": "从车流速度转向人的可达性与多群体利益平衡",
                        "assigned_chapter_index": 3,
                        "transformation_strategy": "纳入观察者位置与公共张力，以敞开余韵收束",
                    },
                ],
                chapter_plan=[
                    {
                        "chapter_index": 1,
                        "heading": "一、越宽的路，为何越快被填满",
                        "role": "破题蓄势",
                        "source_coverage": "原文开头关于道路扩容与短期通畅的全部现象与概念基础",
                        "source_span_ids": found_ids[:1],
                        "retrieval_queries": ["道路扩容", "通行速度", "诱发需求"],
                        "audit_constraints": "消除把道路当作静止容器的隐含前提与单向因果幻觉",
                        "core_tension": "短期工程顺畅感与中长期拥堵反弹之间的结构裂口",
                        "key_moves": ["切入扩容反噬现象", "解剖通行速度单一尺度的失真", "揭示潜在出行需求被唤醒的机制"],
                        "target_chars": 1200,
                    },
                    {
                        "chapter_index": 2,
                        "heading": "二、看不见的反弹：供给扩张如何改写城市肌理",
                        "role": "机制深挖",
                        "source_coverage": "原文中段关于通勤成本、出行选择、土地开发与制度反馈的全部论证",
                        "source_span_ids": found_ids[1:2],
                        "retrieval_queries": ["反馈回路", "路径依赖", "治理护栏"],
                        "audit_constraints": "完整织入动态反馈时滞、路径依赖与基于实测误差的规则调校机制",
                        "core_tension": "基础设施供给不仅满足需求，更在长周期里持续制造并锁定新需求",
                        "key_moves": ["剖析行为激励磁场", "追踪土地开发与郊区外溢时滞", "提出价格、公交与动态评估联动的调节骨架"],
                        "target_chars": 1400,
                    },
                    {
                        "chapter_index": 3,
                        "heading": "三、把“路为谁而修”交还给公共生活",
                        "role": "敞开余韵",
                        "source_coverage": "原文后段关于治理目标重塑、公共公平与长远边界的全部论题",
                        "source_span_ids": found_ids[-1:] if len(found_ids) >= 3 else [],
                        "retrieval_queries": ["可达性", "目标函数", "反身审视"],
                        "audit_constraints": "纳入被遮蔽的非机动车/公交群体与治理者自身视角边界，拒绝封闭定论",
                        "core_tension": "可达性、效率、公平与生态承载之间不可一劳永逸消解的公共张力",
                        "key_moves": ["完成从车行速度到人的可达性的坐标转向", "直面制度盲区与分配代价", "留出克制锋利的开放收束"],
                        "target_chars": 1200,
                    },
                ],
            )
        if tool_name == "rewrite_chapter":
            m_idx = re.search(r"##\s*改写阶段：二、深度精写第\s*(\d+)\s*/\s*(\d+)\s*章《([^》]+)》", prompt or "")
            if not m_idx:
                m_idx = re.search(r"第\s*(\d+)\s*/\s*(\d+)\s*章《([^》]+)》", prompt or "")
            ch_no = int(m_idx.group(1)) if m_idx else 1
            ch_hd = m_idx.group(3) if m_idx else f"第 {ch_no} 章"
            presets = {
                1: (
                    "破题蓄势",
                    "城市面对拥堵的本能反应几乎总是扩建车道。短期内，路网通畅带来的快感极具说服力；然而几年之后，高峰期的长龙往往以更大规模卷土重来。\n\n"
                    "这不是工程失算，而是尺子本身出了问题：当治理只盯住“机动车能否开得更快”，每一次扩容都在向潜在出行者发出廉价通行的信号，把原本选择公共交通、错峰出行或就近居住的人群重新拉回主干道。",
                    "已确立通行速度尺度错位与诱发需求的短期反转，为下一章剖析空间外溢与制度时滞蓄势。",
                ),
                2: (
                    "机制深挖",
                    "道路不是静止的容器，而是持续重塑行为激励的磁场。新通车的快速路会延迟改变土地开发格局，推动居住区向更远的郊区外溢，进而固化对私家车的路径依赖。\n\n"
                    "因此，任何脱离需求调节与空间约束的工程方案，都难免在时间差里被自身诱发的新增车流抵消。真正稳固的改善，需要把价格信号、公共交通供给与阶段性评估联动起来，一旦实测通行效果偏离预期便及时调校规则，而非放任单一指标反向扭曲城市运行。",
                    "已展开动态反馈、空间时滞与动态调节机制，准备在终章转向公共价值与开放张力。",
                ),
                3: (
                    "敞开余韵",
                    "从“车行速度”转向“人的可达性”，并不意味着存在一把放之四海而皆准的万能尺子。效率、公平、生态承载与不同通勤群体的切身利益之间，始终存在无法由技术公式一笔勾销的张力。\n\n"
                    "承认每一套治理方案都有自己的盲区与代价，恰恰是城市走向成熟治理的起点：好的制度不宣称终结拥堵，而是让问题在失控之前持续可见、可辩论、可修正。",
                    "全篇以可达性坐标转向与反身克制完成收束。",
                ),
            }
            role, body, summ = presets.get(
                ch_no,
                ("纵深推进", f"围绕《{ch_hd}》展开的完整独立深度论述，承接原文脉络并在幕后兑现全部审计硬约束。", f"已完成《{ch_hd}》的展开。"),
            )
            out.update(heading=ch_hd, role=role, content=body, continuity_summary=summ)
        if tool_name == "rewrite_review":
            out.update(
                abstract=(
                    "扩宽道路往往在数年内重新陷入拥堵，根源并不只是车流量增长，而在于将“通行速度”当作唯一衡量尺度的治理幻觉。"
                    "当供给扩张不断压低出行边际成本、重塑空间布局与通勤选择，道路本身便成为制造新拥堵的引擎。"
                    "唯有把视角从车流效率转向人的可达性，并在制度中嵌入随现实反馈不断修正的调节机制，城市治理才能摆脱越修越堵的循环。"
                ),
                audit_transformations=[
                    {
                        "source_order": "二阶·生成",
                        "audit_finding": "原稿忽视供给扩张诱发的长期需求反弹与空间外溢时滞",
                        "rewrite_action": "以行为激励磁场与土地开发路径依赖重构因果链条，并暗中嵌入动态评估与规则调校机制",
                        "where_in_rewrite": "二、看不见的反弹：供给扩张如何改写城市肌理",
                    },
                    {
                        "source_order": "四阶·反身",
                        "audit_finding": "原稿默认“机动车通行速度”为不可质疑的唯一治理目标，遮蔽非驾车群体与分配代价",
                        "rewrite_action": "将目标坐标上移为“人的可达性”，并保留效率、公平与生态之间的开放公共张力",
                        "where_in_rewrite": "三、把“路为谁而修”交还给公共生活",
                    },
                ],
                epistemic_constraints_check="已严格核查：全稿零伪造原文之外的数据、实验或文献引用；已全量覆盖原文从问题提出、传导机制到治理指向的全部主干论域。",
            )
        if tool_name == "reflexive_rewrite":
            is_multi = "<multi_model_audit>" in (prompt or "")
            out.update(
                rewritten_title="当指标开始反噬现实：拥堵、诱发需求与城市可达性的重塑",
                rewritten_subtitle="走出道路扩容幻觉之后的动态治理坐标" if is_multi else "从通行速度崇拜到可达性韧性",
                abstract=(
                    "扩宽道路往往在数年内重新陷入拥堵，根源并不只是车流量增长，而在于将“通行速度”当作唯一衡量尺度的治理幻觉。"
                    "当供给扩张不断压低出行边际成本、重塑空间布局与通勤选择，道路本身便成为制造新拥堵的引擎。"
                    "唯有把视角从车流效率转向人的可达性，并在制度中嵌入随现实反馈不断修正的调节机制，城市治理才能摆脱越修越堵的循环。"
                ),
                transcendence_thesis=(
                    "新作跳出“修路与否”的二元供给之争，将原稿默认固定的通行速度指标解放为可被公共讨论修订的变量；"
                    "在不编造任何外部数据的前提下，把动态诱发需求、制度时滞与治理者位置暗中化入流畅的独立论述之中。"
                ),
                multi_model_reconciliation=[
                    {
                        "topic": "高阶机制在场与边界判定",
                        "kind": "跨模型分歧",
                        "models_positions": "各参与模型对高阶隐性/显性边界存在权重差异",
                        "resolution": "回归原文引文核验，将原文明示的局部因果与补全的动态反馈机制在幕后厘清，并熔铸为连贯正文。",
                    }
                ] if is_multi else [],
                sections=[
                    {
                        "heading": "一、越宽的路，为何越快被填满",
                        "role": "破题蓄势",
                        "content": "城市面对拥堵的本能反应几乎总是扩建车道。短期内，路网通畅带来的快感极具说服力；然而几年之后，高峰期的长龙往往以更大规模卷土重来。\n\n这不是工程失算，而是尺子本身出了问题：当治理只盯住“机动车能否开得更快”，每一次扩容都在向潜在出行者发出廉价通行的信号，把原本选择公共交通、错峰出行或就近居住的人群重新拉回主干道。",
                    },
                    {
                        "heading": "二、看不见的反弹：供给扩张如何改写城市肌理",
                        "role": "机制深挖",
                        "content": "道路不是静止的容器，而是持续重塑行为激励的磁场。新通车的快速路会延迟改变土地开发格局，推动居住区向更远的郊区外溢，进而固化对私家车的路径依赖。\n\n因此，任何脱离需求调节与空间约束的工程方案，都难免在时间差里被自身诱发的新增车流抵消。真正稳固的改善，需要把价格信号、公共交通供给与阶段性评估联动起来，一旦实测通行效果偏离预期便及时调校规则，而非放任单一指标反向扭曲城市运行。",
                    },
                    {
                        "heading": "三、把“路为谁而修”交还给公共生活",
                        "role": "敞开余韵",
                        "content": "从“车行速度”转向“人的可达性”，并不意味着存在一把放之四海而皆准的万能尺子。效率、公平、生态承载与不同通勤群体的切身利益之间，始终存在无法由技术公式一笔勾销的张力。\n\n承认每一套治理方案都有自己的盲区与代价，恰恰是城市走向成熟治理的起点：好的制度不宣称终结拥堵，而是让问题在失控之前持续可见、可辩论、可修正。",
                    },
                ],
                epistemic_constraints_check="已严格核查：未编造任何原文之外的数据、实验或文献引用；所有机制推演与检验条件均已在幕后台账中如实标注。",
            )
        return out


# 假模型的故障模拟：模型名 sim-<场景>，用于演示与测试“模型状态”标签
_SIMULATIONS: dict[str, tuple[str, int | None, str | None]] = {
    "401": ("Fake 返回错误 HTTP 401: invalid x-api-key [authentication_error]", 401, None),
    "402": ("Fake 返回错误 HTTP 402: Insufficient credits", 402, None),
    "403": ("Fake 返回错误 HTTP 403: User location is not supported [PERMISSION_DENIED]", 403, None),
    "404": ("Fake 返回错误 HTTP 404: model `sim-404` does not exist [not_found_error]", 404, None),
    "429": ("Fake 多次重试后仍失败：HTTP 429: Rate limit reached for requests per minute", 429, None),
    "500": ("Fake 多次重试后仍失败：HTTP 500: Internal server error", 500, None),
    "503": ("Fake 多次重试后仍失败：HTTP 503: The model is overloaded. Please try again later.", 503, None),
    "timeout": ("Fake 多次重试后仍失败：请求超时：ReadTimeout timed out", None, "timeout"),
    "network": ("Fake 多次重试后仍失败：网络错误：ConnectError [Errno -2] Name or service not known",
                None, "network"),
    "blocked": ("Fake 拒绝处理该内容（blockReason=SAFETY）。", None, "blocked"),
    "invalid": ("模型输出不是 JSON：抱歉，我无法按要求输出。", None, "invalid_output"),
}


def _simulate_failure(client: "FakeClient", scenario: str) -> None:
    if scenario == "degraded":
        client.level = 1  # 模拟“工具调用不可用 → JSON 模式”
        return
    if scenario == "slow":
        client.simulated_latency = 999.0
        return
    msg, status, kind = _SIMULATIONS.get(scenario, (f"未知的模拟场景 {scenario}", None, None))
    raise LLMError(msg, status=status, kind=kind)


def _fake_from_schema(schema: dict, key: str = "", depth: int = 0) -> Any:
    t = schema.get("type")
    if "enum" in schema:
        return schema["enum"][0]
    if t == "object":
        props = schema.get("properties", {})
        return {k: _fake_from_schema(v, k, depth + 1) for k, v in props.items()}
    if t == "array":
        n = 2 if depth < 4 else 1
        return [_fake_from_schema(schema.get("items", {"type": "string"}), key, depth + 1) for _ in range(n)]
    if t == "number":
        return round(random.uniform(0.2, 0.9), 2)
    if t == "integer":
        return 1
    if t == "boolean":
        return False
    return f"[{key}] 示例文本"


def make_client(model: str | None = None, provider: str | None = None):
    """按服务商选择客户端。provider 为空 = .env 中的 LLM_PROVIDER；
    model 为空 = 该服务商在 .env 中配置的默认模型。"""
    p = provider or settings.provider
    if p == "fake":
        return FakeClient(model)
    err = settings.config_error_for(p)
    if err:
        raise LLMError(err + "。请在 .env 中设置后重启。", kind="not_configured")
    model = (model or "").strip() or settings.model_for(p)
    if p == "anthropic":
        return AnthropicClient(model)
    if p == "openai":
        return OpenAIResponsesClient(model) if settings.openai_mode == "responses" else OpenAIChatClient(model)
    if p == "gemini":
        return GeminiClient(model)
    if p == "openrouter":
        return OpenAIChatClient(model, base_url=settings.openrouter_base_url, api_key=settings.openrouter_api_key)
    if p in CLI_CLIENT_NAMES:
        from .cli_llm import CLI_CLIENTS  # 延迟导入，避免循环依赖
        return CLI_CLIENTS[p](model)
    raise LLMError(f"未知的 LLM_PROVIDER：{p}", kind="not_configured")


CLI_CLIENT_NAMES = ("claude_cli", "codex_cli", "agy_cli", "gemini_cli", "gemini_api_cli")


def to_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=1)
