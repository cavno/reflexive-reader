"""命令行后端：调用本机的官方 CLI。

订阅 CLI（本机已登录，用付费订阅额度代替 API 密钥）：
- ClaudeCLIClient：Claude Code  `claude -p --output-format json --json-schema …`（Claude Pro / Max 登录）
- CodexCLIClient： OpenAI Codex `codex exec --output-schema … -o …`（“Sign in with ChatGPT” 登录）
- AgyCLIClient：   Antigravity CLI `agy --input-format stream-json --json-schema …`（Google AI Pro / Ultra 登录）
- GeminiCLIClient：Gemini CLI   `gemini -p … --output-format json`（自 2026-06-18 起仅支持 API 密钥 / 企业版许可）

API 密钥 CLI（不是订阅，按 API 用量计费）：
- GeminiAPICLIClient：Gemini API CLI `gemini-api generate --body @… --output-format json`（AI Studio 的 GEMINI_API_KEY）

与 llm.py 中的 API 客户端实现同一个 `call_tool(...)` 接口，流水线无需改动。

设计要点：
- 每次调用都在一个空的临时目录中启动 CLI，避免它读取项目文件、CLAUDE.md / GEMINI.md 等上下文；
  并关闭工具、提示模型“不要执行命令”，把 CLI 当成纯问答通道使用。
- 默认从子进程环境中移除 API 密钥（.env 里的 ANTHROPIC_API_KEY 等会被继承），确保走订阅登录而非按量计费。
- 原文、阶次提示一律经 stdin 传入（命令行参数有长度上限）；结构化输出优先用 CLI 原生 Schema 参数，
  失败时自动退回“提示词内 Schema + 从文本中提取 JSON”。

合规提醒：这些 CLI 的订阅登录仅供本人使用。不要把该模式部署成给他人使用的公共服务。
"""
from __future__ import annotations

import copy
import itertools
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable

from .config import CLI_STRIP_ENV, settings
from .ingest import chunk_text, utf8_len
from .llm import Cancelled, LLMError, _BaseClient, extract_json, schema_instruction, validate_tool_output

NO_TOOLS_NOTE = (
    "【执行约束 · 严禁调用任何工具】你现在只是一个纯文本结构化分析器：严禁调用 run_command、"
    "view_file、list_dir、find_by_name、grep_search 或任何终端/文件/浏览器工具；"
    "不要运行任何命令、不要检查工作目录、不要读写或搜索任何文件、不要联网。"
    "本任务没有自定义分析工具可供调用，所需材料已全部包含在本消息中，请直接以纯文本输出一个完整的 JSON 对象。"
)
NO_TOOLS_TOP = "【重要模式声明】纯文本结构化分析模式：严禁调用任何命令行、文件或浏览器工具，直接输出 JSON 文本。"
NO_TOOLS_INGEST_TOP = "【重要模式声明】纯文本分段接收模式：严禁调用任何命令行、文件或浏览器工具，不要总结、不要分析、不要输出 JSON，仅按要求简短确认。"

# 常见失败信号 → 中文提示（按顺序匹配，更具体的错误放前面，避免宽泛词误伤）
FAILURE_HINTS = (
    (("location is not supported", "not available in your location", "not currently available in your",
      "unsupported_country", "eligibility check failed"),
     "所在地区不受支持：Google 的地区名单不含中国大陆、香港、澳门等地。Gemini API / gemini-api 按【发起请求的"
     "这台机器】所在地区判定；Antigravity（agy）还要求 Google 账号本身的归属地区在支持名单内"
     "（见 DEPLOY_UBUNTU.md 1.8 节）"),
    (("unknown option", "unexpected argument", "unrecognized", "unknown argument", "unknown flag"),
     "CLI 版本过旧、不认识某个参数：请先升级（claude update / npm i -g @openai/codex@latest / agy update / "
     "npm i -g @google/gemini-cli@latest / 重跑 gemini-api 安装脚本），或在 .env 的 *_CLI_ARGS 中删掉不支持的参数"),
    (("api key not valid", "api_key_invalid", "api key not found", "api key expired", "api_key_service_blocked"),
     "API 密钥无效：检查 .env 的 GEMINI_API_KEY（在 https://aistudio.google.com/api-keys 创建），"
     "或运行 gemini-api whoami 查看 gemini-api 实际读到的是哪一个密钥"),
    (("not logged in", "please run /login", "login required", "please log in", "auth login",
      "no auth", "set an auth method", "authentication", "unauthorized", "401", "invalid api key",
      "oauth", "refresh_token", "token expired", "token has been revoked"),
     "CLI 未登录或登录已过期：请以运行本程序的同一个系统用户，在终端执行一次 claude / codex login / agy 完成登录"),
    (("prompt is too long", "context length", "context_length", "context window", "too many tokens",
      "maximum context", "exceeds the context", "input is too long", "request too large", "payload too large"),
     "原文超出该模型上下文：在“网页设置”或 .env 中调小 MAX_DIRECT_CHARS（如 100000~120000）让程序先分块摘要"),
    (("unspecified provider stop reason", "response attempt was discarded", "output retries exhausted"),
     "上游模型（常见于 Antigravity 的 Carbon/High 档位在超长上下文或高负载时）连续丢弃响应并耗尽内置重试：已保存断点，"
     "点“继续剖析”将自动避开异常会话（必要时自动切换分卷无损+原文回查模式），也可换用 neon / hydrogen / medium 档位"),
    (("deadline exceeded", "deadline_exceeded", "timed out", "timeout", "etimedout"),
     "请求超时：已保存断点，可直接点“继续剖析”；若频繁超时可在“网页设置”中调大 CLI_TIMEOUT 或调小 MAX_DIRECT_CHARS"),
    (("usage limit", "hit your limit", "rate limit", "rate_limit", "quota", "limit reached",
      "too many requests", "429", "resource_exhausted", "exhausted your capacity", "usage_limit_reached",
      "try again at", "insufficient_quota", "quota exceeded", "limit exceeded"),
     "订阅额度或速率已达上限：已保存断点，等额度重置后点“继续剖析”即可从中断处续跑，或点“换模型继续”切换其他模型接力"),
    (("stream disconnected", "connection reset", "econnreset", "connection closed", "broken pipe",
      "socket hang up", "unexpected eof", "fetch failed", "connection refused", "econnrefused",
      "network is unreachable"),
     "网络连接中断或上游流断开：已保存断点，点“继续剖析”即可从中断处续跑，无需从头开始"),
)

_ERROR_LINE_KEYS = ("error", "exception", "failed", "limit", "quota", "429", "500", "502", "503", "504",
                    "unauthorized", "401", "403", "disconnected", "exceeded", "invalid", "denied",
                    "refused", "resource_exhausted", "timed out", "timeout", "unavailable", "overloaded",
                    "not logged in", "authentication", "try again")

# 仅在短回复里检测“CLI/模型把错误文本写进了普通回复”——避免误伤正常的长篇分析散文
_EMBEDDED_ERROR_KEYS = ("resource_exhausted", "usage limit", "hit your limit", "rate limit", "quota exceeded",
                        "insufficient_quota", "too many requests", "not logged in", "please run /login",
                        "authentication required", "unauthorized", "permission_denied", "location is not supported",
                        "not currently available in your", "eligibility check failed", "context_length_exceeded",
                        "prompt is too long", "maximum context length", "service unavailable", "model is overloaded",
                        "try again at", "exhausted your capacity", "token expired", "invalid api key",
                        "input_truncated", "<truncated ")

_TRANSIENT_KINDS = frozenset({"rate_limited", "overloaded", "server_error", "network"})


def failure_hint(text: str) -> str:
    low = (text or "").lower()
    for keys, hint in FAILURE_HINTS:
        if any(k in low for k in keys):
            return hint
    return ""


def _strip_echoed_prompt(text: str) -> str:
    """Codex CLI（codex exec）会在 stderr 中完整回显 stdin 传入的提示词，
    紧接着才打印 `warning: Codex could not ...` 与真正报错。
    先剥离回显的提示词（到最后一次 NO_TOOLS_NOTE 或 </task> 为止），避免报错被提示词冲掉。"""
    if not text:
        return ""
    for marker in (NO_TOOLS_NOTE, "</task>"):
        idx = text.rfind(marker)
        if idx >= 0:
            after = text[idx + len(marker):].strip()
            if after:
                return after
    return text


def _extract_error_lines(text: str, limit: int = 900) -> str:
    """从冗长的 CLI 日志中优先摘出真正的报错行；剥离回显提示词，并始终保留末尾（而非从头截断）。"""
    clean = _strip_echoed_prompt(text or "")
    if not clean:
        return ""
    lines = [ln.strip() for ln in clean.splitlines() if ln.strip()]
    picked = [ln for ln in lines if any(k in ln.lower() for k in _ERROR_LINE_KEYS)]
    if picked:
        joined = " | ".join(picked[-8:])
        s = " ".join(joined.split())
        return s[-limit:] if len(s) > limit else s
    s = " ".join(clean[-2000:].split())
    return s[-limit:] if len(s) > limit else s


def _detect_embedded_error(label: str, text: str) -> LLMError | None:
    """某些 CLI 在触发额度/地区/认证/上下文限制时仍以退出码 0 把报错写进 response 文本。
    在当成“输出不是 JSON”重试前先识别，避免白白重试或误归为 invalid_output。"""
    s = (text or "").strip()
    if not s or len(s) > 1500:
        return None
    low = s.lower()
    if not any(k in low for k in _EMBEDDED_ERROR_KEYS):
        return None
    from .health import classify
    kind = classify(s)
    if kind in ("unknown", "invalid_output"):
        return None
    hint = failure_hint(s)
    return LLMError(
        f"{label} 调用失败{('：' + hint) if hint else ''}。输出：{s[:600]}",
        kind=kind,
        detail=s[:2000],
    )


def sanitize_json_schema(schema: dict) -> dict:
    """防御性规整 JSON Schema（满足 Draft 2020-12 元校验：required/enum 去重且 required 不含未定义属性）。"""
    s = copy.deepcopy(schema)

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            props = node.get("properties") if isinstance(node.get("properties"), dict) else None
            if isinstance(node.get("required"), list):
                req = list(dict.fromkeys(str(k) for k in node["required"]))
                if props is not None:
                    req = [k for k in req if k in props]
                node["required"] = req
            if isinstance(node.get("enum"), list):
                seen: list[Any] = []
                for item in node["enum"]:
                    if item not in seen:
                        seen.append(item)
                node["enum"] = seen
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(s)
    return s


def strict_schema(schema: dict) -> dict:
    """转换为 OpenAI Structured Outputs 严格模式要求的形式（Codex 的 --output-schema 需要）：
    每个 object 都写 additionalProperties:false，且所有属性都列入 required。"""
    s = sanitize_json_schema(schema)

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            if node.get("type") == "object" or "properties" in node:
                props = node.setdefault("properties", {})
                node["additionalProperties"] = False
                node["required"] = list(props)
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(s)
    return s


def cli_env(provider: str) -> dict:
    """CLI 子进程的环境变量：默认移除 API 密钥，确保走订阅登录而不是按量计费。"""
    env = dict(os.environ)
    if not settings.cli_keep_api_keys:
        for k in CLI_STRIP_ENV.get(provider, ()):
            env.pop(k, None)
    env.setdefault("NO_COLOR", "1")
    return env


def load_json_blob(text: str) -> dict:
    """解析 CLI 的 JSON 输出；容忍前后夹杂的日志行。"""
    s = (text or "").strip()
    try:
        obj = json.loads(s)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass
    for line in reversed(s.splitlines()):  # 有些版本会先打印若干日志行，最后一行才是结果
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            try:
                return json.loads(line)
            except json.JSONDecodeError:
                continue
    start, end = s.find("{"), s.rfind("}")
    if 0 <= start < end:
        try:
            return json.loads(s[start:end + 1])
        except json.JSONDecodeError:
            pass
    raise LLMError(f"CLI 输出无法解析为 JSON：{s[:400]}", kind="invalid_output")


def _terminate_proc(proc: subprocess.Popen) -> None:
    """尽量干净地终止子进程及其整个进程组，避免 node/CLI 子进程残留占锁。"""
    try:
        if os.name == "posix":
            os.killpg(proc.pid, signal.SIGTERM)
        else:
            proc.terminate()
    except OSError:
        try:
            proc.terminate()
        except OSError:
            pass
    try:
        proc.wait(timeout=2.0)
        return
    except subprocess.TimeoutExpired:
        pass
    try:
        if os.name == "posix":
            os.killpg(proc.pid, signal.SIGKILL)
        else:
            proc.kill()
    except OSError:
        try:
            proc.kill()
        except OSError:
            pass
    try:
        proc.wait(timeout=2.0)
    except subprocess.TimeoutExpired:
        pass


class _CLIClient(_BaseClient):
    """CLI 后端公共部分：可中断子进程执行、环境变量清理、超时、瞬态退避重试、错误提示、JSON 修复重试。"""

    command = ""
    cli_retry_attempts = 3  # 仅对瞬态故障（限流/过载/服务端错误/断流）自动重试；额度耗尽立刻失败保存断点
    _seq = itertools.count(1)

    def __init__(self, model: str | None = None):
        super().__init__(model)
        if self.model in ("", "default"):
            self.model = ""  # 空 = 不传 --model，用 CLI 自己的默认模型
        self.exe = settings.cli_resolved_for(self.provider) or ""
        if not self.exe:
            raise LLMError(settings.config_error_for(self.provider) or f"找不到命令行工具 {self.command}",
                           kind="not_configured")
        self.extra = shlex.split(getattr(settings, f"{self.provider}_args") or "")
        base = os.path.expanduser(settings.cli_workdir) if settings.cli_workdir else None
        if base:
            os.makedirs(base, exist_ok=True)
        self.workdir = Path(tempfile.mkdtemp(prefix=f"rr-{self.provider}-", dir=base))
        self._own_workdir = True
        self.native_schema = True
        self._last_raw_detail = ""
        if self.provider == "agy_cli":
            self.max_input_bytes = settings.agy_max_input_bytes
            self.prompt_budget_bytes = 0 if settings.agy_session_mode else settings.agy_max_input_bytes
        elif self.provider == "codex_cli":
            self.max_input_bytes = 0 if settings.codex_session_mode else settings.cli_max_input_bytes
            self.prompt_budget_bytes = 0 if settings.codex_session_mode else settings.cli_max_input_bytes
        elif self.provider == "gemini_api_cli":
            self.max_input_bytes = 0
            self.prompt_budget_bytes = 0
        else:
            self.max_input_bytes = settings.cli_max_input_bytes
            self.prompt_budget_bytes = settings.cli_max_input_bytes

    def bind_session_workdir(self, path: Path) -> None:
        """绑定按任务持久化的隔离工作目录（供 --resume 跨进程/跨重启续接会话），析构时不删除。"""
        old = getattr(self, "workdir", None)
        if old and getattr(self, "_own_workdir", True):
            shutil.rmtree(old, ignore_errors=True)
        p = Path(path)
        p.mkdir(parents=True, exist_ok=True)
        self.workdir = p
        self._own_workdir = False

    def __del__(self):
        if getattr(self, "_own_workdir", True):
            workdir = getattr(self, "workdir", None)
            if workdir:
                shutil.rmtree(workdir, ignore_errors=True)

    # ------------------------------------------------------------ process
    def _env(self) -> dict:
        return cli_env(self.provider)

    def _retry_delay(self, attempt: int) -> float:
        return (3.0, 8.0, 15.0)[min(attempt, 2)]

    def _run(self, args: list[str], stdin: str, *, timeout_seconds: int | None = None) -> subprocess.CompletedProcess:
        if self._is_cancelled():
            raise Cancelled()
        cmd = [self.exe, *args]
        try:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=self.workdir,
                env=self._env(),
                start_new_session=(os.name == "posix"),
            )
        except FileNotFoundError:
            raise LLMError(f"无法启动 {self.exe}：文件不存在或没有执行权限", kind="not_configured") from None

        out_buf: list[bytes] = []
        err_buf: list[bytes] = []
        stdin_bytes = (stdin or "").encode("utf-8", errors="replace")

        def _feed() -> None:
            try:
                if proc.stdin:
                    if stdin_bytes:
                        proc.stdin.write(stdin_bytes)
                    proc.stdin.close()
            except OSError:
                pass

        def _drain(stream, bucket: list[bytes]) -> None:
            try:
                if stream:
                    while True:
                        chunk = stream.read(8192)
                        if not chunk:
                            break
                        bucket.append(chunk)
                    stream.close()
            except OSError:
                pass

        t_in = threading.Thread(target=_feed, daemon=True)
        t_out = threading.Thread(target=_drain, args=(proc.stdout, out_buf), daemon=True)
        t_err = threading.Thread(target=_drain, args=(proc.stderr, err_buf), daemon=True)
        t_in.start()
        t_out.start()
        t_err.start()

        eff_timeout = max(30, int(timeout_seconds)) if timeout_seconds else int(settings.cli_timeout)
        deadline = time.monotonic() + eff_timeout
        timed_out = False
        try:
            while proc.poll() is None:
                if self._is_cancelled():
                    _terminate_proc(proc)
                    raise Cancelled()
                if time.monotonic() > deadline:
                    _terminate_proc(proc)
                    timed_out = True
                    break
                time.sleep(0.15)
        finally:
            t_out.join(timeout=2.0)
            t_err.join(timeout=2.0)
            t_in.join(timeout=1.0)

        stdout = b"".join(out_buf).decode("utf-8", errors="replace")
        stderr = b"".join(err_buf).decode("utf-8", errors="replace")
        if timed_out:
            detail_parts = []
            if stderr.strip():
                detail_parts.append(f"[stderr] {stderr.strip()[-1500:]}")
            if stdout.strip():
                detail_parts.append(f"[stdout] {stdout.strip()[-1000:]}")
            exc = LLMError(
                f"{self.label} 超过 {eff_timeout} 秒未完成：可在“网页设置”或 .env 调大 CLI_TIMEOUT，"
                "或调小 MAX_DIRECT_CHARS 减少每次送入的原文（已保存断点，稍后可点“继续剖析”）",
                kind="timeout",
                detail="\n".join(detail_parts)[:3000] or None,
            )
            exc.partial_stdout = stdout  # type: ignore[attr-defined]
            exc.partial_stderr = stderr  # type: ignore[attr-defined]
            raise exc
        return subprocess.CompletedProcess(cmd, proc.returncode, stdout, stderr)

    def _fail(self, proc: subprocess.CompletedProcess, detail: str = "") -> LLMError:
        clean_err = _strip_echoed_prompt(proc.stderr or "")
        clean_out = _strip_echoed_prompt(proc.stdout or "")
        err_part = _extract_error_lines(clean_err, 750)
        out_part = _extract_error_lines(clean_out, 400)
        pieces = [p for p in (detail.strip(), err_part, out_part) if p]
        merged = " ".join(" ".join(pieces).split())
        # 优先保留 detail + stderr 末尾报错，绝不再把真正报错截在 900 字符之外
        if len(merged) > 900:
            head = detail.strip()[:260]
            tail = f"{head} … {merged[-(900 - len(head) - 3):]}" if head and not merged.endswith(head) else merged[-900:]
        else:
            tail = merged
        hint = failure_hint(tail)
        raw_parts = []
        if detail.strip():
            raw_parts.append(f"[detail] {detail.strip()[:800]}")
        if clean_err.strip():
            raw_parts.append(f"[stderr] {clean_err.strip()[-2000:]}")
        if clean_out.strip():
            raw_parts.append(f"[stdout] {clean_out.strip()[-1000:]}")
        raw_detail = "\n".join(raw_parts)[:3500]
        self._last_raw_detail = raw_detail
        return LLMError(
            f"{self.label} 调用失败（退出码 {proc.returncode}）{('：' + hint) if hint else ''}。"
            f"输出：{tail or '（无）'}",
            detail=raw_detail or None,
        )

    @staticmethod
    def compose(system: str, document: str | None, prompt: str, extra: str = "") -> str:
        """把系统设定、原文、阶次任务拼成一条消息（经 stdin 传入）；首尾夹心声明严禁调用 CLI 工具。"""
        parts = [f"<system_instructions>\n{NO_TOOLS_TOP}\n\n{system}\n</system_instructions>"] if system else []
        if document:
            parts.append(document)
        parts.append(f"<task>\n{prompt}{extra}\n</task>")
        parts.append(NO_TOOLS_NOTE)
        return "\n\n".join(parts)

    @staticmethod
    def _hinted_retry_seconds(msg: str) -> float | None:
        m = re.search(r"(?:retry|try again)\s+(?:after|in)\s+(\d+(?:\.\d+)?)\s*(?:s|sec|seconds?|秒)", msg or "", re.I)
        if m:
            try:
                return max(3.0, min(90.0, float(m.group(1))))
            except ValueError:
                return None
        return None

    def _run_transient(self, fn):
        """对瞬态故障（限流/过载/5xx/网络断流）做有限次指数退避重试；
        对硬性错误（订阅额度耗尽/未登录/地区不支持/上下文超限/不支持 Schema）或 CLI 内部已耗尽重试的丢弃响应立刻抛出。"""
        from .health import classify

        limit = max(1, min(self.max_attempts, self.cli_retry_attempts))
        for attempt in range(limit):
            try:
                return fn()
            except LLMError as exc:
                if isinstance(exc, (SessionExpiredError, ResumeUnsupportedError, ProviderDiscardedError)):
                    raise
                combined = f"{exc} {getattr(exc, 'detail', '') or ''}"
                if _is_non_retryable_exhausted_error(combined):
                    raise
                kind = classify(exc)
                if kind in _TRANSIENT_KINDS:
                    self.transient_hits += 1
                    if attempt + 1 < limit:
                        wait = self._hinted_retry_seconds(str(exc)) or self._retry_delay(attempt)
                        self._emit(f"{self.label} 遇到临时故障（{kind}），{wait:.0f} 秒后自动重试（第 {attempt + 2}/{limit} 次）…")
                        self._sleep(wait)
                        continue
                raise

    def _build_repair_prompt(self, task: str, schema: dict, exc: "_NotJSON") -> str:
        if exc.tool_denied:
            tools_str = "、".join(exc.tool_denied)
            self._emit(f"{self.label} 模型尝试调用内置工具（{tools_str}）被无头模式自动拒绝，正在追加严禁工具约束后重试…")
            warn = (
                f"【严重警告：严禁调用任何工具】你上一次尝试调用了工具（{tools_str}），"
                "在无头模式下所有工具均被自动拒绝并导致空输出！绝对不要运行任何命令、不要检查工作目录、"
                "不要调用任何工具，直接把完整的 JSON 对象作为纯文本回复输出。"
            )
            return f"{warn}\n\n{task}{schema_instruction(schema)}\n\n{warn}"
        return (f"{task}{schema_instruction(schema)}\n\n【注意】你上一次的输出无法解析为 JSON（{exc}）。"
                "请直接输出一个完整、合法的 JSON 对象，不要包含多余说明，也不要调用任何工具。")

    def _final_not_json_error(self, exc1: "_NotJSON", exc2: "_NotJSON") -> LLMError:
        detail = exc2.detail or exc1.detail or self._last_raw_detail or None
        denied = exc2.tool_denied or exc1.tool_denied
        if denied:
            tools_str = "、".join(denied)
            return LLMError(
                f"{self.label} 模型两次尝试调用内置工具（{tools_str}）被无头模式自动拒绝，未产生输出。"
                "已保存断点：可点“换模型继续”切换其他模型接力，或在“网页设置”更换该 CLI 的模型后点“继续剖析”。",
                kind="invalid_output",
                detail=detail,
            )
        return LLMError(f"{self.label} 两次输出都不是合法 JSON：{exc2}", kind="invalid_output", detail=detail)

    def call_tool(self, *, system: str, document: str | None, prompt: str, tool_name: str,
                  tool_description: str, schema: dict, max_tokens: int | None = None) -> dict:
        # CLI 后端没有自定义分析工具（order_* 等），不向模型暴露 snake_case 工具名，避免诱发模型去搜目录或调命令
        task = f"{prompt}\n\n（输出结构说明：{tool_description}；请直接输出符合要求的 JSON 对象。）"
        native_not_json: _NotJSON | None = None
        if self.native_schema:
            try:
                out = self._run_transient(lambda: self._call_native(system, document, task, schema))
                return validate_tool_output(out, schema, self.label)
            except _SchemaUnsupported:
                self.native_schema = False  # 本 CLI 版本/模型不支持原生 Schema：之后都用提示词 JSON
            except _NotJSON as exc:
                # CLI 接受了原生 Schema，但本次输出为空/非 JSON/被截断/违规调工具：
                # 不永久关闭 native_schema，只做一次带显式 Schema 与修复指令的重试（避免 1 次故障烧 3 倍额度）
                native_not_json = exc

        if native_not_json is not None:
            fix = self._build_repair_prompt(task, schema, native_not_json)
            self.repaired = getattr(self, "repaired", 0) + 1
            try:
                out = self._run_transient(lambda: self._call_text(system, document, fix))
                return validate_tool_output(out, schema, self.label)
            except _NotJSON as exc2:
                raise self._final_not_json_error(native_not_json, exc2) from None

        try:
            out = self._run_transient(lambda: self._call_text(system, document, task + schema_instruction(schema)))
            return validate_tool_output(out, schema, self.label)
        except _NotJSON as exc:
            # 修复重试一次：明确告知上次输出不是合法 JSON（或违规调工具）
            fix = self._build_repair_prompt(task, schema, exc)
            self.repaired = getattr(self, "repaired", 0) + 1  # 供健康检测标记“降级可用”
            try:
                out = self._run_transient(lambda: self._call_text(system, document, fix))
                return validate_tool_output(out, schema, self.label)
            except _NotJSON as exc2:
                raise self._final_not_json_error(exc, exc2) from None

    # 子类实现
    def _call_native(self, system: str, document: str | None, task: str, schema: dict) -> dict:
        raise _SchemaUnsupported()

    def _call_text(self, system: str, document: str | None, task: str) -> dict:
        raise NotImplementedError

    def _parse_text(self, text: str, *, detail: str = "") -> dict:
        emb = _detect_embedded_error(self.label, text)
        if emb is not None:
            raise emb
        try:
            return extract_json(text)
        except LLMError as exc:
            low = (text or "").lower()
            if (any(k in low for k in ("<truncated ", "input_truncated", "发生截断", "被截断", "truncated"))
                    and any(m in low for m in ("<task>", "schema", "指令", "输入", "截断", "bytes", "prompt", "input"))):
                raise LLMError(
                    f"{self.label} 输入过长被截断，模型无法生成结果：{(text or '').strip()[:450]}",
                    kind="input_too_large",
                    detail=detail or (text or "")[:2000],
                ) from None
            raise _NotJSON(str(exc)[:300], detail=detail or (text or "")[:2000]) from None


class _SchemaUnsupported(Exception):
    pass


class _NotJSON(Exception):
    def __init__(self, message: str = "", *, detail: str = "", tool_denied: list[str] | None = None):
        super().__init__(message)
        self.detail = detail
        self.tool_denied = list(tool_denied or [])


class SessionExpiredError(LLMError):
    """CLI 持久会话已过期或不存在，调用方可重建无损会话并自动续跑。"""


class SessionCorruptedError(SessionExpiredError):
    """续接的持久会话在服务端已进入异常/损坏状态（如上游连续丢弃响应并耗尽重试），调用方应抛弃旧会话并重建或自动分卷降级。"""


class ProviderDiscardedError(LLMError):
    """上游模型连续丢弃响应并耗尽内置重试（如 Antigravity Carbon/High 在长上下文下触发 unspecified provider stop reason）。"""


class ResumeUnsupportedError(LLMError):
    """当前 CLI 版本不支持 --resume 会话续接，调用方可降级为单进程多行 stream-json 无损模式。"""


def _is_provider_discarded_error(text: str) -> bool:
    """识别 Antigravity/上游模型因未知停止原因连续丢弃响应并耗尽内置重试的错误特征。"""
    low = (text or "").lower()
    return any(k in low for k in (
        "unspecified provider stop reason",
        "response attempt was discarded",
        "output retries exhausted",
    ))


def _is_non_retryable_exhausted_error(text: str) -> bool:
    """判定 CLI 内部已耗尽多轮重试且明确不可重试，避免外层再放大 3 倍等待。"""
    low = (text or "").lower()
    return (
        "output retries exhausted" in low
        or "retries exhausted" in low
        or ('"retryable":false' in low and "agent executor error" in low)
    )


def _parse_agy_partial_progress(stdout: str) -> tuple[str, int]:
    """从 agy stream-json（即便因超时或批内中途失败而被截断）解析出已建立的 conversation_id 与前序成功轮数。"""
    conv_id = ""
    turn_results: list[dict] = []
    for line in (stdout or "").splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(ev, dict):
            continue
        ev_name = str(ev.get("event") or ev.get("type") or "")
        if ev.get("conversation_id") and not conv_id:
            conv_id = str(ev["conversation_id"])
        if ev_name == "init" and isinstance(ev.get("init"), dict):
            cid = ev["init"].get("conversation_id")
            if cid and not conv_id:
                conv_id = str(cid)
        elif ev_name == "step_update" and isinstance(ev.get("step_update"), dict):
            cid = ev["step_update"].get("conversation_id")
            if cid and not conv_id:
                conv_id = str(cid)
        elif ev_name == "result":
            r = ev.get("result")
            r_dict = dict(r) if isinstance(r, dict) else dict(ev)
            if r_dict.get("conversation_id") and not conv_id:
                conv_id = str(r_dict["conversation_id"])
            turn_results.append(r_dict)
    succeeded = 0
    for r in turn_results:
        st = str(r.get("status") or "").strip().upper()
        if r.get("error") or r.get("is_error") or (st and st != "SUCCESS"):
            break
        if st == "SUCCESS" or r.get("response") or r.get("structured_output"):
            succeeded += 1
        else:
            break
    return conv_id, succeeded


# ---------------------------------------------------------------- Claude Code
class ClaudeCLIClient(_CLIClient):
    provider = "claude_cli"
    label = "Claude Code"
    command = "claude"

    def _args(self, system: str, schema: dict | None) -> list[str]:
        args = ["-p", "--output-format", "json", "--no-session-persistence",
                "--tools", "", "--strict-mcp-config", "--disable-slash-commands"]
        if system:
            args += ["--system-prompt", system]  # 替换默认的“编程助手”系统提示
        if schema is not None:
            args += ["--json-schema", json.dumps(sanitize_json_schema(schema), ensure_ascii=False)]
        if self.model:
            args += ["--model", self.model]
        return args + self.extra

    def _invoke(self, system: str, document: str | None, task: str, schema: dict | None) -> dict:
        # 系统提示经 --system-prompt 传入，stdin 只放原文与任务
        stdin = self.compose("", document, task)
        proc = self._run(self._args(system, schema), stdin)
        try:
            data = load_json_blob(proc.stdout)
        except LLMError:
            raise self._fail(proc) from None
        u = data.get("usage") or {}
        self._track(u.get("input_tokens"), u.get("output_tokens"),
                    u.get("cache_read_input_tokens"), u.get("cache_creation_input_tokens"))
        if data.get("total_cost_usd") is not None:  # Claude Code 估算的等价 API 费用；订阅内不另行扣费
            self.usage["equiv_cost_usd"] = round(self.usage.get("equiv_cost_usd", 0.0)
                                                 + float(data["total_cost_usd"]), 6)
        if data.get("is_error") or proc.returncode != 0:
            raise self._fail(proc, str(data.get("result") or data.get("subtype") or ""))
        return data

    def _call_native(self, system, document, task, schema):
        try:
            data = self._invoke(system, document, task, schema)
        except LLMError as exc:
            if "json-schema" in str(exc).lower() or "json schema" in str(exc).lower():
                raise _SchemaUnsupported() from None
            raise
        out = data.get("structured_output")
        if isinstance(out, dict):
            return out
        if isinstance(out, str) and out.strip():
            try:
                return extract_json(out)
            except LLMError:
                pass
        return self._parse_text(str(data.get("result") or ""))

    def _call_text(self, system, document, task):
        data = self._invoke(system, document, task, None)
        return self._parse_text(str(data.get("result") or ""))


# ---------------------------------------------------------------- Codex CLI
def _strip_codex_effort_flag(extra: list[str]) -> list[str]:
    """移除用户 extra 参数中已有的 -c/--config model_reasoning_effort=...，避免灌书轮覆盖冲突。"""
    out: list[str] = []
    i = 0
    n = len(extra)
    while i < n:
        tok = extra[i]
        if tok in ("-c", "--config") and i + 1 < n and "model_reasoning_effort" in extra[i + 1]:
            i += 2
            continue
        if (tok.startswith("--config=") or tok.startswith("-c=")) and "model_reasoning_effort" in tok:
            i += 1
            continue
        out.append(tok)
        i += 1
    return out


def _parse_codex_jsonl(stdout: str) -> dict[str, Any]:
    """解析 `codex exec --json` / `codex exec resume --json` 输出的 JSONL 事件流。"""
    tid = ""
    usage: dict[str, Any] = {}
    events: list[str] = []
    messages: list[str] = []
    errors: list[str] = []
    compacted = False
    for ln in (stdout or "").splitlines():
        s = ln.strip()
        if not s.startswith("{"):
            continue
        try:
            ev = json.loads(s)
        except ValueError:
            continue
        if not isinstance(ev, dict):
            continue
        et = str(ev.get("type") or ev.get("event") or "")
        if et:
            events.append(et)
        et_low = et.lower()
        if "compact" in et_low:
            compacted = True
        if not tid:
            for k in ("thread_id", "session_id", "conversation_id"):
                val = ev.get(k)
                if isinstance(val, str) and val.strip():
                    tid = val.strip()
                    break
        if isinstance(ev.get("usage"), dict):
            usage = ev["usage"]
        item = ev.get("item")
        if isinstance(item, dict):
            itype = str(item.get("type") or "").lower()
            if "compact" in itype:
                compacted = True
            if itype in ("agent_message", "message", "assistant_message") and item.get("text"):
                messages.append(str(item["text"]))
        if et_low in ("error", "turn.failed") or ev.get("error"):
            err_val = ev.get("message") or ev.get("error") or ""
            if isinstance(err_val, dict):
                err_val = err_val.get("message") or json.dumps(err_val, ensure_ascii=False)
            if err_val:
                errors.append(str(err_val))
    return {
        "thread_id": tid,
        "usage": usage,
        "events": events,
        "last_msg": messages[-1].strip() if messages else "",
        "errors": errors,
        "compacted": compacted,
    }


class CodexCLIClient(_CLIClient):
    """Codex CLI（codex）：ChatGPT Plus/Pro 订阅在命令行中的官方入口。

    协议能力（基于 codex-cli 0.172.0 实测）：
    - `codex exec --skip-git-repo-check --sandbox read-only --color never --json -o <file> -`（不带 `--ephemeral`）：
      原生支持 600 KB+ UTF-8 单次大文本直灌（21.6 万中文字符 5.2s，无 128 KiB 截断、无内部 compaction），返回 `thread_id`；
    - `codex exec resume <thread_id> --skip-git-repo-check --json -o <file> --output-schema <schema> -`：
      跨进程无损续接同一线程，自动复用全书原文与完整前序，KV 缓存命中率 ~99.9%，并支持原生 `--output-schema`；
    - `-c model_reasoning_effort="low"`：灌书轮压低推理开销（0 reasoning tokens），分析轮沿用用户配置的思考强度。
    """

    provider = "codex_cli"
    label = "Codex CLI"
    command = "codex"
    # 单段 stdin 安全上限：实测 606 KB UTF-8（21.6 万汉字）单次 5.2s 无损通过；
    # 800 KB（约 28 万汉字）以内一次直灌，仅超大书（30~45 万字）才拆成 2 段逐段持久化断点
    session_segment_bytes = 800_000

    def __init__(self, model: str | None = None):
        super().__init__(model)
        self.last_conversation_id: str = ""
        self.effort_supported: bool = True
        self.resume_supported: bool = True
        self.output_file_on_resume: bool = True
        self._thread_usage: dict[str, tuple[int, int, int]] = {}

    def _track_codex_usage(self, thread_id: str, usage: dict[str, Any] | None) -> None:
        """按线程追踪累计用量增量（`codex exec resume` 的 `turn.completed.usage` 为线程累计值，避免重复计入）。"""
        if not isinstance(usage, dict) or not usage:
            self._track()
            return
        in_tok = int(usage.get("input_tokens") or 0)
        out_tok = int(usage.get("output_tokens") or 0) + int(usage.get("reasoning_output_tokens") or 0)
        cached_tok = int(usage.get("cached_input_tokens") or 0)
        if thread_id and thread_id in self._thread_usage:
            prev_in, prev_out, prev_cached = self._thread_usage[thread_id]
            if in_tok >= prev_in and out_tok >= prev_out:
                self._thread_usage[thread_id] = (in_tok, out_tok, max(cached_tok, prev_cached))
                self._track(in_tok - prev_in, out_tok - prev_out, max(0, cached_tok - prev_cached))
                return
        if thread_id:
            self._thread_usage[thread_id] = (in_tok, out_tok, cached_tok)
        self._track(in_tok, out_tok, cached_tok)

    def get_thread_usage(self, thread_id: str) -> list[int]:
        """返回指定线程的累计用量水位 [in, out, cached]，供断点持久化避免续跑重复计入。"""
        tup = self._thread_usage.get(thread_id or "")
        return [int(tup[0]), int(tup[1]), int(tup[2])] if tup else []

    def restore_thread_usage(self, thread_id: str, watermarks: Any) -> None:
        """从断点恢复指定线程的累计用量水位。"""
        if not thread_id or not isinstance(watermarks, (list, tuple)) or len(watermarks) < 3:
            return
        try:
            self._thread_usage[thread_id] = (int(watermarks[0]), int(watermarks[1]), int(watermarks[2]))
        except (TypeError, ValueError):
            pass

    def _invoke(self, system: str, document: str | None, task: str, schema: dict | None) -> str:
        n = next(self._seq)
        out_path = self.workdir / f"out-{n}.txt"
        args = ["exec", "--skip-git-repo-check", "--sandbox", "read-only", "--ephemeral",
                "--color", "never", "-o", str(out_path)]
        if schema is not None:
            schema_path = self.workdir / f"schema-{n}.json"
            schema_path.write_text(json.dumps(strict_schema(schema), ensure_ascii=False), encoding="utf-8")
            args += ["--output-schema", str(schema_path)]
        if self.model:
            args += ["-m", self.model]
        args += self.extra + ["-"]  # “-” = 从 stdin 读取完整提示
        proc = self._run(args, self.compose(system, document, task))
        text = out_path.read_text(encoding="utf-8", errors="replace").strip() if out_path.exists() else ""
        # 少数版本或异常刷新下 -o 文件为空但 stdout 有完整输出：尝试兜底读取 stdout
        if not text and proc.returncode == 0 and (proc.stdout or "").strip():
            text = (proc.stdout or "").strip()
        self._track()
        if proc.returncode != 0 or not text:
            err = self._fail(proc, "" if proc.returncode != 0 else "输出文件为空")
            low = str(err).lower()
            if (schema is not None
                    and any(k in low for k in ("invalid_json_schema", "output-schema", "output_schema",
                                               "response_format", "invalid schema"))
                    and not any(k in low for k in ("usage limit", "quota", "429", "unauthorized", "context"))):
                raise _SchemaUnsupported()
            raise err
        return text

    def _call_native(self, system, document, task, schema):
        text = self._invoke(system, document, task, schema)
        return self._parse_text(text)

    def _call_text(self, system, document, task):
        return self._parse_text(self._invoke(system, document, task, None))

    def _invoke_session(
        self,
        prompt_text: str,
        schema: dict | None = None,
        *,
        resume_id: str = "",
        effort: str | None = None,
    ) -> str:
        """在持久线程中执行单轮 Codex 调用（新建线程用 `codex exec --json`，续接用 `codex exec resume <tid> --json`）。"""
        n = next(self._seq)
        out_path = self.workdir / f"out-{n}.txt"
        use_effort = effort if (effort and self.effort_supported) else None
        extra_args = _strip_codex_effort_flag(self.extra) if use_effort else list(self.extra)
        use_out_file = (not resume_id) or self.output_file_on_resume
        if resume_id:
            # 实测 codex exec resume 不接受 --sandbox/--color，自动沿用原线程的只读沙盒
            args = ["exec", "resume", resume_id, "--skip-git-repo-check", "--json"]
        else:
            args = ["exec", "--skip-git-repo-check", "--sandbox", "read-only", "--color", "never", "--json"]
        if use_out_file:
            args += ["-o", str(out_path)]
        if schema is not None:
            schema_path = self.workdir / f"schema-{n}.json"
            schema_path.write_text(json.dumps(strict_schema(schema), ensure_ascii=False), encoding="utf-8")
            args += ["--output-schema", str(schema_path)]
        if use_effort:
            args += ["-c", f'model_reasoning_effort="{use_effort}"']
        if self.model:
            args += ["-m", self.model]
        args += extra_args + ["-"]

        proc = self._run(args, prompt_text)
        parsed = _parse_codex_jsonl(proc.stdout or "")
        combined_err = (proc.stderr or "") + "\n" + " ".join(parsed["errors"])
        combined_clean_low = _strip_file_paths(combined_err).lower()

        # 1. 若旧版/模型不支持 -c model_reasoning_effort="low"，自动关闭并重试一次
        if use_effort and (proc.returncode != 0 or parsed["errors"]):
            if _is_effort_unsupported_error(combined_err + "\n" + (proc.stdout or "")):
                self.effort_supported = False
                return self._invoke_session(prompt_text, schema, resume_id=resume_id, effort=None)

        # 2. 若旧版 `codex exec resume` 不支持 -o，自动关闭 -o 并改从 JSONL 读取正文
        if resume_id and use_out_file and proc.returncode != 0:
            if (any(k in combined_clean_low for k in ("output-last-message", "output_last_message", "'-o'", "\"-o\""))
                    and any(k in combined_clean_low for k in ("unexpected", "unknown", "unrecognized"))):
                self.output_file_on_resume = False
                return self._invoke_session(prompt_text, schema, resume_id=resume_id, effort=effort)

        # 3. 探测 `codex exec resume` 子命令本身不被旧版 CLI 支持
        if resume_id and proc.returncode != 0 and not _is_schema_error_text(combined_err):
            if ("resume" in combined_clean_low
                    and any(k in combined_clean_low for k in (
                        "unrecognized subcommand", "unknown subcommand", "unknown command",
                        "invalid subcommand", "unexpected argument 'resume'",
                    ))):
                self.resume_supported = False
                raise ResumeUnsupportedError(
                    f"{self.label} 不支持 exec resume 子命令：{(proc.stderr or '').strip()[:500]}",
                    detail=(proc.stderr or "")[:2000],
                )

        tid = parsed["thread_id"] or resume_id
        if tid:
            self.last_conversation_id = tid
        self._track_codex_usage(tid, parsed["usage"])
        if parsed["compacted"]:
            self._emit(
                "检测到 Codex CLI 触发内部上下文压缩（compaction），建议调小 CODEX_SESSION_MAX_CHARS 以确保 100% 原文无损。",
                "warn",
            )

        text = out_path.read_text(encoding="utf-8", errors="replace").strip() if (use_out_file and out_path.exists()) else ""
        if not text:
            text = parsed["last_msg"]
        if not text and proc.returncode == 0 and not parsed["events"] and (proc.stdout or "").strip():
            text = (proc.stdout or "").strip()

        if proc.returncode != 0 or parsed["errors"] or not text:
            # 4. 旧版 `codex exec resume` 拒绝 --output-schema（如 codex#14343）时，优先判定为 Schema 不支持而非会话过期
            if (schema is not None
                    and _is_schema_error_text(combined_err)
                    and not any(k in combined_clean_low for k in ("usage limit", "quota", "429", "unauthorized", "context"))):
                raise _SchemaUnsupported()
            # 5. 会话/线程已过期或不存在
            if resume_id and _is_session_expired_error(combined_err):
                raise SessionExpiredError(
                    f"{self.label} 线程（{resume_id[:12]}）已过期或不可用：{(proc.stderr or ' '.join(parsed['errors'])).strip()[:500]}",
                    detail=combined_err[:2000],
                )
            err_msg = "；".join(parsed["errors"]) or ("" if proc.returncode != 0 else "输出为空")
            raise self._fail(proc, err_msg)
        return text

    def split_document_segments(self, text: str, system: str = "") -> list[str]:
        """Codex CLI 无 128 KiB 单行限制：800 KB UTF-8（~28 万中文字符）以内整书 1 次直灌；更长才按 ~600 KB 分段无损灌入。"""
        cap = max(200_000, int(self.session_segment_bytes or 800_000))
        if utf8_len(text) <= cap:
            return [text]
        seg_cap = max(160_000, int(cap * 0.75))
        return chunk_text(text, seg_cap, max_bytes=seg_cap)

    def ingest_session_segments(
        self,
        *,
        system: str,
        doc_title: str,
        doc_header: str,
        segments: list[str],
        start_index: int = 0,
        conversation_id: str = "",
        batch_size: int = 1,
        on_batch_done: Callable[[str, int], None] | None = None,
    ) -> str:
        """将全书原文无损灌入同一 Codex 持久线程（-c model_reasoning_effort="low" 仅回复 OK），每段完成后回调持久化断点。"""
        total = len(segments)
        tid = (conversation_id or "").strip()
        idx = max(0, int(start_index))
        while idx < total:
            if self._is_cancelled():
                raise Cancelled()
            seg_no = idx + 1
            seg = segments[idx]
            if total == 1:
                prompt = (
                    f"<system_instructions>\n{NO_TOOLS_TOP}\n\n{system}\n</system_instructions>\n\n"
                    f"以下是即将进行五阶反身剖析的完整原文档（全文一次性无损发送）。\n"
                    f"【接收规则】请完整记入上下文，不要总结、不要分析、不要运行任何命令或调用工具，仅回复 OK。\n\n"
                    f"{doc_header}{seg}\n</document>\n\n{NO_TOOLS_NOTE}"
                )
            elif seg_no == 1 and not tid:
                prompt = (
                    f"<system_instructions>\n{NO_TOOLS_TOP}\n\n{system}\n</system_instructions>\n\n"
                    f"以下是即将进行五阶反身剖析的完整原文档（共 {total} 段，按顺序无损发送）。\n"
                    f"{doc_header}"
                    f"【分段接收规则】每收到一段原文后，请完整记入上下文，不要总结、不要分析、不要调用任何工具，仅回复 OK。\n\n"
                    f"<document_part index=\"1\" of=\"{total}\">\n{seg}\n</document_part>\n\n{NO_TOOLS_NOTE}"
                )
            else:
                tail_hint = (
                    "\n</document>\n（全文已全部发送完毕，请完整保留在上下文中，仅回复 OK 等待后续各阶剖析指令。）"
                    if seg_no == total else ""
                )
                prompt = (
                    f"{NO_TOOLS_TOP}\n继续接收《{doc_title}》第 {seg_no}/{total} 段原文"
                    f"（请完整记入上下文，不要总结、不要分析、不要调用工具，仅回复 OK）：\n\n"
                    f"<document_part index=\"{seg_no}\" of=\"{total}\">\n{seg}\n</document_part>{tail_hint}"
                )
            self._run_transient(
                lambda _p=prompt, _tid=tid: self._invoke_session(_p, schema=None, resume_id=_tid, effort="low")
            )
            new_tid = self.last_conversation_id or tid
            if not new_tid:
                raise ResumeUnsupportedError(
                    f"{self.label} 未返回 thread_id，无法建立持久线程会话。",
                )
            tid = new_tid
            idx += 1
            if on_batch_done:
                on_batch_done(tid, idx)
        return tid

    def call_tool_in_session(
        self,
        *,
        conversation_id: str,
        prompt: str,
        tool_name: str,
        tool_description: str,
        schema: dict,
    ) -> dict:
        """在已有全量无损 Codex 线程中通过 `codex exec resume <thread_id>` 执行当前阶次（原生 --output-schema 优先，自动降级兜底）。"""
        task = f"{prompt}\n\n（输出结构说明：{tool_description}；请直接输出符合要求的 JSON 对象。）"
        _, core_only = AgyCLIClient._split_task_context_and_core(task)
        repair_task = (
            f"（本轮所需的完整原文与前序材料已在上一轮发给你，请直接按本阶要求输出。）\n\n{core_only}"
            if len(task) > 20_000 and core_only else task
        )

        def _wrap(body: str) -> str:
            return f"{NO_TOOLS_TOP}\n\n<task>\n{body}\n</task>\n\n{NO_TOOLS_NOTE}"

        native_not_json: _NotJSON | None = None
        if self.native_schema:
            try:
                out = self._run_transient(
                    lambda: self._parse_text(self._invoke_session(_wrap(task), schema, resume_id=conversation_id))
                )
                return validate_tool_output(out, schema, self.label)
            except _SchemaUnsupported:
                self.native_schema = False
            except _NotJSON as exc:
                native_not_json = exc

        if native_not_json is not None:
            fix = self._build_repair_prompt(repair_task, schema, native_not_json)
            self.repaired = getattr(self, "repaired", 0) + 1
            try:
                out = self._run_transient(
                    lambda: self._parse_text(self._invoke_session(_wrap(fix), None, resume_id=conversation_id))
                )
                return validate_tool_output(out, schema, self.label)
            except _NotJSON as exc2:
                raise self._final_not_json_error(native_not_json, exc2) from None

        try:
            out = self._run_transient(
                lambda: self._parse_text(
                    self._invoke_session(_wrap(task + schema_instruction(schema)), None, resume_id=conversation_id)
                )
            )
            return validate_tool_output(out, schema, self.label)
        except _NotJSON as exc:
            fix = self._build_repair_prompt(repair_task, schema, exc)
            self.repaired = getattr(self, "repaired", 0) + 1
            try:
                out = self._run_transient(
                    lambda: self._parse_text(self._invoke_session(_wrap(fix), None, resume_id=conversation_id))
                )
                return validate_tool_output(out, schema, self.label)
            except _NotJSON as exc2:
                raise self._final_not_json_error(exc, exc2) from None


# ---------------------------------------------------------------- Gemini CLI
class GeminiCLIClient(_CLIClient):
    """Gemini CLI 没有自定义 Schema 参数：始终用提示词内 Schema + 文本提取 JSON。"""

    provider = "gemini_cli"
    label = "Gemini CLI"
    command = "gemini"

    def __init__(self, model: str | None = None):
        super().__init__(model)
        self.native_schema = False

    def _call_text(self, system, document, task):
        # Gemini CLI 会把 stdin 内容放在 -p 提示之前，所以 -p 只放一句收尾指令
        args = ["-p", "请完成上文 <task> 中的任务，严格按要求只输出 JSON 对象。", "--output-format", "json"]
        if self.model:
            args += ["-m", self.model]
        args += self.extra
        proc = self._run(args, self.compose(system, document, task))
        try:
            data = load_json_blob(proc.stdout)
        except LLMError:
            raise self._fail(proc) from None
        inp = out = cached = 0
        for m in ((data.get("stats") or {}).get("models") or {}).values():
            t = (m or {}).get("tokens") or {}
            inp += int(t.get("prompt") or 0)
            out += int(t.get("candidates") or 0) + int(t.get("thoughts") or 0)
            cached += int(t.get("cached") or 0)
        self._track(inp, out, cached)
        err = data.get("error")
        if err or proc.returncode != 0:
            msg = err.get("message") if isinstance(err, dict) else str(err or "")
            raise self._fail(proc, msg)
        return self._parse_text(str(data.get("response") or ""))


# ---------------------------------------------------------------- Antigravity CLI
def _agy_text_value(val: Any) -> str:
    """递归提取字符串、字典（text/content/value）或分段列表（跳过 thought 块）中的纯文本。"""
    if isinstance(val, str):
        return val
    if isinstance(val, list):
        parts = []
        for item in val:
            if isinstance(item, dict):
                t = str(item.get("type") or "").lower()
                if item.get("thought") or "thought" in t or "thinking" in t or "tool" in t:
                    continue
            s = _agy_text_value(item)
            if s:
                parts.append(s)
        return "".join(parts)
    if isinstance(val, dict):
        t = str(val.get("type") or "").lower()
        if val.get("thought") or "thought" in t or "thinking" in t:
            return ""
        for k in ("text_delta", "delta", "text", "content", "value", "response", "output"):
            if k in val:
                s = _agy_text_value(val[k])
                if s:
                    return s
    return ""


def _agy_delta_text(ev: dict) -> str:
    """从 agy stream-json 的增量事件中提取模型正文（忽略思考 thought 片段）。"""
    etype = str(ev.get("event") or ev.get("type") or "").lower()
    if etype == "step_update":
        su = ev.get("step_update")
        if not isinstance(su, dict):
            return ""
        stype = str(su.get("step_type") or "").lower()
        if "thought" in stype or "thinking" in stype or "tool" in stype:
            return ""
        for k in ("text_delta", "delta", "text", "content", "message", "output"):
            if k in su:
                s = _agy_text_value(su[k])
                if s:
                    return s
    elif etype in ("assistant", "message", "content_block_delta", "text", "output"):
        for k in ("text_delta", "delta", "text", "content", "message", "output"):
            if k in ev:
                s = _agy_text_value(ev[k])
                if s:
                    return s
    return ""


def _agy_merge_result(prev: dict | None, nxt: dict) -> dict:
    """合并多次 result 事件，避免尾部空 result 覆盖掉先前已给出的 structured_output / response。"""
    if not prev:
        return dict(nxt)
    merged = dict(prev)
    for k, v in nxt.items():
        if v not in (None, "", {}, []) or k not in merged:
            merged[k] = v
    return merged


def _strip_effort_flag(extra: list[str]) -> list[str]:
    """移除用户 extra 参数里已有的 --effort，避免灌书轮传入 --effort low 时产生重复参数。"""
    out: list[str] = []
    skip_next = False
    for tok in extra:
        if skip_next:
            skip_next = False
            continue
        if tok == "--effort":
            skip_next = True
            continue
        if tok.startswith("--effort="):
            continue
        out.append(tok)
    return out


def _strip_file_paths(text: str) -> str:
    """移除 file:// URI 与本地文件路径，防止目录名（如 cli_sessions）误触发会话/报错关键词匹配。"""
    s = re.sub(r"file://[^\s\"'<>]+", " ", text or "", flags=re.I)
    s = re.sub(r"(?:[a-zA-Z]:\\|/(?:var|home|tmp|opt|usr|etc|Users|root|mnt|srv|data)/)[^\s\"'<>:]+", " ", s)
    return s


def _is_schema_error_text(text: str) -> bool:
    low = _strip_file_paths(text).lower()
    return any(k in low for k in (
        "json-schema", "json schema", "json_schema", "metaschema", "jsonschema",
        "output-schema", "output_schema", "invalid_json_schema", "invalid schema", "response_format",
    ))


def _is_effort_unsupported_error(text: str) -> bool:
    """判定 CLI 或所选模型（如固定档位 / Orchestrator / 档位冲突）是否拒绝 --effort 参数。"""
    low = (text or "").lower()
    if "effort" not in low:
        return False
    return any(
        k in low
        for k in (
            "unknown", "unrecognized", "unexpected", "invalid",
            "mismatch", "conflict", "not supported", "unsupported",
            "not adjustable", "isn't adjustable", "cannot", "can't",
            "incompatible", "fixed",
        )
    )


def _is_session_expired_error(text: str) -> bool:
    """严格判定是否为会话过期/不存在错误：先剥离文件路径并排除 Schema/额度/认证报错，再要求短语邻近匹配。"""
    clean = _strip_file_paths(text).lower()
    if not clean or _is_schema_error_text(clean):
        return False
    if any(k in clean for k in ("quota", "rate limit", "usage limit", "unauthorized", "login", "authentication", "permission")):
        return False
    return bool(
        re.search(r"(?:conversation|session|thread|resume)[^\n]{0,60}(?:not found|expired|does not exist|no such|invalid|cannot find|404|deleted|unknown)", clean)
        or re.search(r"(?:not found|expired|invalid|unknown|no such|cannot find|no recorded)[^\n]{0,40}(?:conversation|session|thread)", clean)
    )


class AgyCLIClient(_CLIClient):
    """Antigravity CLI（agy）：Google AI Pro / Ultra 个人订阅在命令行中的官方入口。

    协议能力（基于 agy 1.5.21 实测）：
    - `--input-format stream-json --output-format stream-json`：每行一条 NDJSON user 消息，每行执行一轮；
      单条 user 消息存在 ~128 KiB（131,072 字节）硬截断上限，但多行连续发送可无损突破 128 KiB 并共享 KV Cache；
    - `--json-schema <文件>`：对 stream-json 仅作用于最后一轮结果（前几轮可无损灌书仅回复 OK）；
    - `--resume <conversation_id>`：跨进程续接同一上下文窗口并保持高 KV Cache 命中率；
    - `--effort low`：灌书轮压低思考开销，分析轮沿用用户配置的思考强度。
    """

    provider = "agy_cli"
    label = "Antigravity CLI"
    command = "agy"
    # agy --input-format stream-json 单条 user 消息存在 ~128 KiB UTF-8 截断上限（超出末尾会被 <truncated N bytes> 切掉）；
    # 预留 JSON 转义开销后，将单条 NDJSON 消息严格控制在 100 KB UTF-8 以内，超出自动无损拆分为多轮 stream-json
    max_input_bytes = 100_000

    def __init__(self, model: str | None = None):
        super().__init__(model)
        self.last_conversation_id: str = ""
        self.effort_supported: bool = True
        self.resume_supported: bool = True

    @staticmethod
    def _ndjson_line(content: str) -> str:
        return json.dumps({"event": "user", "message": {"content": content}}, ensure_ascii=False) + "\n"

    @classmethod
    def _ndjson_bytes(cls, content: str) -> int:
        return utf8_len(cls._ndjson_line(content))

    def _safe_line_budget(self) -> int:
        return max(32_000, int(self.max_input_bytes or settings.agy_max_input_bytes or 100_000))

    def _pack_for_ndjson(self, text: str, overhead_bytes: int = 2_400) -> list[str]:
        """将任意长文本按段落/句末边界无损切分为若干安全片段，确保每段包装成 NDJSON 行后严格 <= max_input_bytes。"""
        limit = self._safe_line_budget()
        raw_cap = max(8_000, min(82_000, int((limit - overhead_bytes) * 0.86)))
        pieces = chunk_text(text, max(2_000, raw_cap), max_bytes=raw_cap)
        safe: list[str] = []
        queue = list(pieces)
        while queue:
            part = queue.pop(0)
            if self._ndjson_bytes(part) + overhead_bytes <= limit or len(part) <= 200:
                safe.append(part)
                continue
            # 密集 JSON 引号导致转义膨胀时，按比例再细分该片段，保证 100% 不超限
            cur_raw = max(1, utf8_len(part))
            est_line = max(1, self._ndjson_bytes(part))
            smaller = max(4_000, int(cur_raw * (limit - overhead_bytes) / est_line * 0.82))
            if smaller >= cur_raw:
                smaller = max(2_000, cur_raw // 2)
            sub = chunk_text(part, max(1_000, smaller), max_bytes=smaller)
            if len(sub) <= 1:
                mid = max(1, len(part) // 2)
                sub = [part[:mid], part[mid:]]
            queue = sub + queue
        return safe

    def split_document_segments(self, text: str, system: str = "") -> list[str]:
        """将整本书原文切分为可安全写入单行 NDJSON 的无损片段（每段包装后严格 <= agy_max_input_bytes << 128 KiB）。"""
        overhead = max(4_800, (self._ndjson_bytes(system) if system else 0) + 2_600)
        return self._pack_for_ndjson(text, overhead_bytes=overhead)

    @staticmethod
    def _split_task_context_and_core(task: str) -> tuple[str, str]:
        """将长 task 拆成「前序材料前缀」与「核心本阶/阶段指令尾部」，确保核心指令与 Schema 永远完整留在最后一轮。"""
        anchors = ("\n## 本阶：", "\n## 改写阶段：", "\n任务：综合", "\n【严格分阶", "\n【核心任务", "\n【输出格式要求】")
        best = -1
        for anc in anchors:
            idx = task.rfind(anc)
            if idx > 0:
                best = idx
                break
        if best > 0:
            return task[:best].strip(), task[best:].strip()
        return "", task

    def _build_messages(self, system: str, document: str | None, task: str, *, resume_id: str = "") -> list[str]:
        """构造一条或多条严格低于单行字节上限的 user 消息列表：
        - 装得进单行时保持 1 行（零额外轮次）；
        - 装不下且启用多轮无损流式模式时，自动无损拆为多行 stream-json（前若干行仅回复 OK，末行执行任务并返回 JSON）。
        """
        limit = self._safe_line_budget()
        if resume_id:
            single = f"{NO_TOOLS_TOP}\n\n<task>\n{task}\n</task>\n\n{NO_TOOLS_NOTE}"
            if self._ndjson_bytes(single) <= limit:
                return [single]
            prefix, core = self._split_task_context_and_core(task)
            msgs: list[str] = []
            if prefix:
                parts = self._pack_for_ndjson(prefix, overhead_bytes=2_600)
                total_p = len(parts)
                for i, p in enumerate(parts, 1):
                    msgs.append(
                        f"{NO_TOOLS_INGEST_TOP}\n下面先发送本轮任务所需的前序材料（第 {i}/{total_p} 部分）。"
                        f"请完整记入上下文，不要总结、不要分析、不要调用工具，仅回复 OK。\n\n"
                        f"<context_part index=\"{i}\" of=\"{total_p}\">\n{p}\n</context_part>"
                    )
            final_body = f"{NO_TOOLS_TOP}\n\n<task>\n{core}\n</task>\n\n{NO_TOOLS_NOTE}"
            if self._ndjson_bytes(final_body) <= limit:
                msgs.append(final_body)
                return msgs
            # 极端情况：连 core 本身也超过单行上限，再安全分段并确保最后一行携带收尾指令
            core_parts = self._pack_for_ndjson(core, overhead_bytes=2_600)
            for i, p in enumerate(core_parts[:-1], 1):
                msgs.append(
                    f"{NO_TOOLS_INGEST_TOP}\n继续发送任务内容（第 {i}/{len(core_parts)} 部分），请完整记住仅回复 OK：\n\n{p}"
                )
            msgs.append(f"{NO_TOOLS_TOP}\n\n<task>\n{core_parts[-1]}\n</task>\n\n{NO_TOOLS_NOTE}")
            return msgs

        composed = self.compose(system, document, task)
        if self._ndjson_bytes(composed) <= limit or not settings.agy_session_mode:
            return [composed]

        # 路线 B1：单进程多行 stream-json 无损发送（整书原文 + 完整前序 + 完整任务指令，绝不压缩削足适履）
        msgs = []
        sys_block = f"<system_instructions>\n{NO_TOOLS_INGEST_TOP}\n\n{system}\n</system_instructions>" if system else NO_TOOLS_INGEST_TOP
        if document:
            doc_parts = self._pack_for_ndjson(document, overhead_bytes=self._ndjson_bytes(sys_block) + 2_600)
            total_d = len(doc_parts)
            for i, part in enumerate(doc_parts, 1):
                lead = (
                    f"{sys_block}\n\n以下是本次分析的完整原文档（共 {total_d} 段，分段无损发送）。"
                    f"每收到一段请完整记入上下文，不要总结、不要分析、不要调用任何工具，仅回复 OK。\n\n"
                    if i == 1 else
                    f"{NO_TOOLS_INGEST_TOP}\n继续接收原文档第 {i}/{total_d} 段（请完整记住，不要总结、不要调用工具，仅回复 OK）：\n\n"
                )
                msgs.append(f"{lead}<document_part index=\"{i}\" of=\"{total_d}\">\n{part}\n</document_part>")
        else:
            msgs.append(
                f"{sys_block}\n\n接下来将分段发送完整分析材料与任务指令，请先记住以上系统规范并仅回复 OK。"
            )

        prefix, core = self._split_task_context_and_core(task)
        if prefix:
            single_task = f"{NO_TOOLS_TOP}\n\n以上原文档已全部发送完毕，请基于完整原文完成以下任务：\n\n<task>\n{task}\n</task>\n\n{NO_TOOLS_NOTE}"
            if self._ndjson_bytes(single_task) <= limit:
                msgs.append(single_task)
                return msgs
            ctx_parts = self._pack_for_ndjson(prefix, overhead_bytes=2_600)
            total_c = len(ctx_parts)
            for i, part in enumerate(ctx_parts, 1):
                msgs.append(
                    f"{NO_TOOLS_INGEST_TOP}\n下面发送完整前序分析材料（第 {i}/{total_c} 部分）。"
                    f"请完整记入上下文，不要总结、不要分析、不要调用工具，仅回复 OK。\n\n"
                    f"<context_part index=\"{i}\" of=\"{total_c}\">\n{part}\n</context_part>"
                )
            final_task = (
                f"{NO_TOOLS_TOP}\n\n以上原文档与完整前序材料已全部发送完毕。请直接基于完整上下文执行本轮任务：\n\n"
                f"<task>\n{core}\n</task>\n\n{NO_TOOLS_NOTE}"
            )
            if self._ndjson_bytes(final_task) <= limit:
                msgs.append(final_task)
                return msgs
            core_parts = self._pack_for_ndjson(core, overhead_bytes=2_600)
            for i, part in enumerate(core_parts[:-1], 1):
                msgs.append(f"{NO_TOOLS_INGEST_TOP}\n继续发送任务指令（第 {i}/{len(core_parts)} 部分），请记住并仅回复 OK：\n\n{part}")
            msgs.append(f"{NO_TOOLS_TOP}\n\n<task>\n{core_parts[-1]}\n</task>\n\n{NO_TOOLS_NOTE}")
            return msgs

        final_task = (
            f"{NO_TOOLS_TOP}\n\n以上材料已全部发送完毕。请直接基于完整上下文执行本轮任务：\n\n"
            f"<task>\n{task}\n</task>\n\n{NO_TOOLS_NOTE}"
        )
        if self._ndjson_bytes(final_task) <= limit:
            msgs.append(final_task)
            return msgs
        t_parts = self._pack_for_ndjson(task, overhead_bytes=2_600)
        for i, part in enumerate(t_parts[:-1], 1):
            msgs.append(f"{NO_TOOLS_INGEST_TOP}\n分段发送任务（第 {i}/{len(t_parts)} 部分），请记住并仅回复 OK：\n\n{part}")
        msgs.append(f"{NO_TOOLS_TOP}\n\n<task>\n{t_parts[-1]}\n</task>\n\n{NO_TOOLS_NOTE}")
        return msgs

    def _invoke_messages(
        self,
        messages: list[str],
        schema: dict | None = None,
        *,
        resume_id: str = "",
        effort: str | None = None,
        timeout_seconds: int | None = None,
    ) -> dict:
        use_effort = effort if (effort and self.effort_supported) else None
        extra_args = _strip_effort_flag(self.extra) if use_effort else list(self.extra)
        args = ["--input-format", "stream-json", "--output-format", "stream-json"]
        if resume_id:
            args += ["--resume", resume_id]
        if use_effort:
            args += ["--effort", use_effort]
        if schema is not None:
            schema_path = self.workdir / f"schema-{next(self._seq)}.json"
            schema_path.write_text(json.dumps(sanitize_json_schema(schema), ensure_ascii=False), encoding="utf-8")
            args += ["--json-schema", str(schema_path)]
        if self.model:
            args += ["--model", self.model]
        args += extra_args

        payload_lines = [self._ndjson_line(m) for m in messages]
        line_sizes = [utf8_len(ln) for ln in payload_lines]
        stdin_text = "".join(payload_lines)
        stdin_bytes = sum(line_sizes)
        total_chars = sum(len(m) for m in messages)

        proc = self._run(args, stdin_text, timeout_seconds=timeout_seconds)

        # 若旧版 agy 不支持 --effort，或所选模型（如固定档位 / Orchestrator / 档位冲突）拒绝 --effort 覆盖，自动关闭并重试一次
        if use_effort and proc.returncode != 0:
            if _is_effort_unsupported_error((proc.stderr or "") + "\n" + (proc.stdout or "")):
                self.effort_supported = False
                return self._invoke_messages(
                    messages, schema, resume_id=resume_id, effort=None, timeout_seconds=timeout_seconds,
                )

        turn_results: list[dict] = []
        turn_stream_texts: list[str] = []
        cur_deltas: list[str] = []
        conv_id = ""
        stream_errors: list[str] = []
        denied_tools: list[str] = []
        events_seen: list[str] = []
        raw_events_tail: list[str] = []
        for line in (proc.stdout or "").splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(ev, dict):
                continue
            ev_name = str(ev.get("event") or ev.get("type") or "")
            if ev_name:
                events_seen.append(ev_name)
            if ev.get("conversation_id") and not conv_id:
                conv_id = str(ev["conversation_id"])
            raw_events_tail.append(line[:280])
            if len(raw_events_tail) > 6:
                raw_events_tail.pop(0)
            if ev_name == "result":
                r = ev.get("result")
                r_dict = dict(r) if isinstance(r, dict) else dict(ev)
                if r_dict.get("conversation_id") and not conv_id:
                    conv_id = str(r_dict["conversation_id"])
                turn_results.append(r_dict)
                turn_stream_texts.append("".join(cur_deltas).strip())
                cur_deltas = []
            elif ev_name == "error" or ev.get("error"):
                err_val = ev.get("error") or ev.get("message") or ""
                if isinstance(err_val, dict):
                    err_val = err_val.get("message") or json.dumps(err_val, ensure_ascii=False)
                if err_val:
                    stream_errors.append(str(err_val))
            elif ("status" in ev or "structured_output" in ev) and any(
                k in ev for k in ("response", "structured_output", "error")
            ):
                turn_results.append(dict(ev))  # 兼容：某些版本/参数下直接输出 json 信封
                turn_stream_texts.append("".join(cur_deltas).strip())
                cur_deltas = []
            else:
                if ev_name == "init" and isinstance(ev.get("init"), dict):
                    cid = ev["init"].get("conversation_id")
                    if cid and not conv_id:
                        conv_id = str(cid)
                if ev_name == "step_update":
                    su = ev.get("step_update")
                    if isinstance(su, dict):
                        cid = su.get("conversation_id")
                        if cid and not conv_id:
                            conv_id = str(cid)
                        if str(su.get("step_type") or "").lower() == "tool":
                            if str(su.get("state") or "").upper() in ("ERROR", "DENIED", "CANCELLED"):
                                tname = str(su.get("tool_name") or (su.get("tool_info") or {}).get("name") or "tool")
                                if tname and tname not in denied_tools:
                                    denied_tools.append(tname)
                delta = _agy_delta_text(ev)
                if delta:
                    cur_deltas.append(delta)

        # 统计本批中前序已经成功落盘的轮数，确保中途失败绝不丢失已提交进度、绝不重复灌入
        succeeded_leading_turns = 0
        failed_turn: dict | None = None
        for r in turn_results:
            st = str(r.get("status") or "").strip().upper()
            if r.get("error") or r.get("is_error") or (st and st != "SUCCESS"):
                failed_turn = r
                break
            if st == "SUCCESS" or r.get("response") or r.get("structured_output"):
                succeeded_leading_turns += 1

        eff_conv_id = conv_id or resume_id

        def _attach_progress(err_obj: LLMError) -> LLMError:
            err_obj.partial_conv_id = eff_conv_id  # type: ignore[attr-defined]
            err_obj.completed_turns = succeeded_leading_turns  # type: ignore[attr-defined]
            return err_obj

        # 探测 --resume 不支持或会话已过期（剥离路径并排除 --json-schema 校验报错，防止 cli_sessions 目录名误判）
        combined_err = (proc.stderr or "") + " " + " ".join(stream_errors)
        combined_clean_low = _strip_file_paths(combined_err).lower()
        if resume_id and proc.returncode != 0 and not _is_schema_error_text(combined_err):
            if (any(k in combined_clean_low for k in ("resume", "conversation"))
                    and any(k in combined_clean_low for k in ("unknown flag", "unrecognized", "unexpected argument", "unknown option"))):
                self.resume_supported = False
                raise _attach_progress(ResumeUnsupportedError(
                    f"{self.label} 不支持 --resume 参数：{(proc.stderr or '').strip()[:500]}",
                    detail=(proc.stderr or "")[:2000],
                ))
            if _is_session_expired_error(combined_err):
                raise _attach_progress(SessionExpiredError(
                    f"{self.label} 会话（{resume_id[:12]}）已过期或不可用：{(proc.stderr or '').strip()[:500]}",
                    detail=(proc.stderr or "")[:2000],
                ))

        result: dict | None = None
        stream_joined = ""
        if failed_turn is not None:
            result = failed_turn
            stream_joined = ""
        elif len(messages) > 1:
            if turn_results:
                result = turn_results[-1]
                stream_joined = turn_stream_texts[-1]
        elif turn_results:
            for r in turn_results:
                result = _agy_merge_result(result, r)
            stream_joined = "".join(t for t in turn_stream_texts if t)
            if cur_deltas:
                stream_joined = (stream_joined + "".join(cur_deltas)).strip()
        else:
            stream_joined = "".join(cur_deltas).strip()

        if conv_id:
            self.last_conversation_id = conv_id
        elif resume_id:
            self.last_conversation_id = resume_id

        # 只用 stderr 与 error 字段判断“是否不支持 Schema”（stdout 的 init 事件本身就含 json_schema 字样）
        self._last_detail = ((proc.stderr or "") + " " + " ".join(stream_errors) + " "
                             + str((result or {}).get("error") or "")).lower()
        if result is None:
            if proc.returncode == 0 and stream_joined and not stream_errors:
                result = {"status": "SUCCESS", "response": stream_joined}
            else:
                err_text = "；".join(stream_errors) or "未收到 result 事件"
                base_err = self._fail(proc, err_text)
                if _is_provider_discarded_error(err_text + "\n" + (proc.stderr or "")):
                    cls = SessionCorruptedError if resume_id else ProviderDiscardedError
                    raise _attach_progress(cls(str(base_err), kind="server_error", detail=base_err.detail))
                raise _attach_progress(base_err)
        u = result.get("usage") or {}
        in_tok = int(u.get("input_tokens") or 0)
        out_tok = int(u.get("output_tokens") or 0)
        think_tok = int(u.get("thinking_tokens") or 0)
        self._track(in_tok, out_tok + think_tok, u.get("cache_read_tokens"))
        raw_status = str(result.get("status") or "").strip().upper()
        stop_reason = str(result.get("stop_reason") or result.get("finish_reason") or "").strip().upper()
        has_err = bool(result.get("error") or result.get("is_error") or stream_errors)
        if proc.returncode != 0 or has_err or (raw_status and raw_status != "SUCCESS"):
            err_msg = str(result.get("error") or "；".join(stream_errors) or raw_status or "")
            if use_effort and _is_effort_unsupported_error(err_msg + "\n" + (proc.stderr or "")):
                self.effort_supported = False
                return self._invoke_messages(
                    messages, schema, resume_id=resume_id, effort=None, timeout_seconds=timeout_seconds,
                )
            if resume_id and _is_session_expired_error(err_msg):
                raise _attach_progress(SessionExpiredError(f"{self.label} 会话已过期：{err_msg[:500]}", detail=err_msg[:2000]))
            base_err = self._fail(proc, err_msg)
            if _is_provider_discarded_error(err_msg + "\n" + (proc.stderr or "")):
                cls = SessionCorruptedError if resume_id else ProviderDiscardedError
                raise _attach_progress(cls(str(base_err), kind="server_error", detail=base_err.detail))
            raise _attach_progress(base_err)
        if len(messages) > 1 and len(turn_results) < len(messages):
            raise _attach_progress(self._fail(
                proc,
                f"多轮流式传输提前终止（仅完成 {len(turn_results)}/{len(messages)} 轮）",
            ))
        if stop_reason in ("SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION", "REFUSAL"):
            raise LLMError(
                f"{self.label} 拒绝处理该内容（stop_reason={stop_reason}）。",
                kind="blocked",
                detail="\n".join(raw_events_tail),
            )
        # 识别无头模式下模型违规调工具导致的自动拒绝（result.denied_actions / stderr auto-denied）
        da = result.get("denied_actions")
        if isinstance(da, list):
            for item in da:
                tname = (item.get("tool_name") or item.get("tool") or item.get("action") or item.get("name")) \
                    if isinstance(item, dict) else str(item or "")
                tname = str(tname or "").strip()
                if tname and tname not in denied_tools:
                    denied_tools.append(tname)
        stderr_low = (proc.stderr or "").lower()
        if not denied_tools and ("auto-denied" in stderr_low or ("no output produced" in stderr_low and "permission" in stderr_low)):
            denied_tools.append("内置工具")
        # 避免空的 result={} 被默认当成 SUCCESS 而误报“模型输出不是 JSON：”
        if not raw_status and not result.get("structured_output") and not result.get("response") and not stream_joined:
            raise self._fail(proc, f"result 事件为空（输入 {total_chars:,} 字符；事件：{','.join(events_seen[-6:]) or '无'}）")
        out_env = dict(result)
        out_env["_stream_text"] = stream_joined
        out_env["_input_chars"] = total_chars
        out_env["_usage_tuple"] = (in_tok, out_tok, think_tok)
        out_env["_stop_reason"] = stop_reason
        out_env["_denied_tools"] = denied_tools
        out_env["_conversation_id"] = self.last_conversation_id
        summary_diag = (
            f"input_chars={total_chars}, stdin_bytes={stdin_bytes}, msg_turns={len(messages)}, "
            f"max_line={max(line_sizes) if line_sizes else 0}, "
            f"tokens(in={in_tok},out={out_tok},think={think_tok}), "
            f"turns={result.get('num_turns')}, status={raw_status or 'missing'}"
            + (f", conv={self.last_conversation_id[:8]}" if self.last_conversation_id else "")
            + (f", denied={','.join(denied_tools)}" if denied_tools else "")
            + (f", stop={stop_reason}" if stop_reason else "")
            + f", events={','.join(events_seen[-8:]) or 'none'}"
        )
        out_env["_diag_short"] = summary_diag
        detail_lines = [summary_diag, f"result_keys={sorted(k for k in result.keys() if not k.startswith('_'))}"]
        if (proc.stderr or "").strip():
            detail_lines.append(f"[stderr] {(proc.stderr or '').strip()[-1200:]}")
        if raw_events_tail:
            detail_lines.append("[stream_tail]\n" + "\n".join(raw_events_tail))
        out_env["_diag"] = "\n".join(detail_lines)[:3000]
        return out_env

    def _invoke(self, system: str, document: str | None, task: str, schema: dict | None,
                *, resume_id: str = "") -> dict:
        messages = self._build_messages(system, document, task, resume_id=resume_id)
        return self._invoke_messages(messages, schema, resume_id=resume_id)

    def _extract_payload(self, data: dict) -> dict:
        out = data.get("structured_output")
        if isinstance(out, dict) and out:
            return out
        if isinstance(out, str) and out.strip():
            try:
                return extract_json(out)
            except LLMError:
                pass
        candidates: list[str] = []
        for k in ("response", "text", "output", "content", "message"):
            v = _agy_text_value(data.get(k)).strip()
            if v and v not in candidates:
                candidates.append(v)
        stream_text = str(data.get("_stream_text") or "").strip()
        if stream_text and stream_text not in candidates:
            candidates.append(stream_text)
        diag = str(data.get("_diag") or "")
        diag_short = str(data.get("_diag_short") or diag[:240])
        for cand in candidates:
            emb = _detect_embedded_error(self.label, cand)
            if emb is not None:
                raise emb
            try:
                return extract_json(cand)
            except LLMError:
                continue
        if not candidates:
            denied_tools = list(data.get("_denied_tools") or [])
            if denied_tools:
                raise _NotJSON(
                    f"模型尝试调用工具（{'、'.join(denied_tools)}）被无头模式自动拒绝，未产生输出",
                    detail=diag,
                    tool_denied=denied_tools,
                )
            in_tok, out_tok, think_tok = data.get("_usage_tuple") or (0, 0, 0)
            stop_reason = str(data.get("_stop_reason") or "")
            if out_tok == 0 and think_tok > 0 or stop_reason == "MAX_TOKENS":
                cause = "思考耗尽了输出额度，可换用更轻的模型或在网页设置调小 MAX_DIRECT_CHARS / CHUNK_CHARS"
            elif in_tok == 0 and out_tok == 0:
                cause = ("CLI 未返回任何生成内容（可能超长单行输入被截断、触发目录信任/权限等待或静默限额；"
                         "请展开下方原始诊断输出排查，或在网页设置调小 AGY_MAX_INPUT_BYTES）")
            else:
                cause = "可能是输入过大、触发安全拦截或 CLI 版本返回字段变化（请展开下方原始诊断输出查看）"
            raise _NotJSON(f"返回空内容（{diag_short}；{cause}）", detail=diag)
        first = candidates[0]
        return self._parse_text(first, detail=f"{diag}\n[response] {first[:1600]}")

    def _call_native(self, system, document, task, schema):
        try:
            data = self._invoke(system, document, task, schema)
        except LLMError as exc:
            if isinstance(exc, (SessionExpiredError, ResumeUnsupportedError)):
                raise
            if _is_schema_error_text(getattr(self, "_last_detail", "")):
                raise _SchemaUnsupported() from None
            raise
        return self._extract_payload(data)

    def _call_text(self, system, document, task):
        data = self._invoke(system, document, task, None)
        return self._extract_payload(data)

    def ingest_session_segments(
        self,
        *,
        system: str,
        doc_title: str,
        doc_header: str,
        segments: list[str],
        start_index: int = 0,
        conversation_id: str = "",
        batch_size: int = 3,
        on_batch_done: Callable[[str, int], None] | None = None,
    ) -> str:
        """路线 B2：按批次将全书原文无损灌入同一 agy 持久会话（--effort low 仅回复 OK），每批完成后回调持久化断点。
        若批内中途失败或超时，自动解析已成功落盘的前序段数并立即持久化，防止续跑时重复灌入导致会话膨胀。"""
        total = len(segments)
        conv_id = (conversation_id or "").strip()
        idx = max(0, int(start_index))
        step = max(1, int(batch_size))
        while idx < total:
            if self._is_cancelled():
                raise Cancelled()
            end = min(total, idx + step)
            batch_msgs: list[str] = []
            for pos in range(idx, end):
                seg_no = pos + 1
                seg = segments[pos]
                tail_hint = (
                    "\n</document>\n（全文已全部发送完毕，请完整保留在上下文中，不要开始分析或输出 JSON，仅回复 OK 等待后续各阶剖析指令。）"
                    if seg_no == total else ""
                )
                if seg_no == 1 and not conv_id:
                    batch_msgs.append(
                        f"<system_instructions>\n{NO_TOOLS_INGEST_TOP}\n\n{system}\n</system_instructions>\n\n"
                        f"以下是即将进行五阶反身剖析的完整原文档（共 {total} 段，按顺序无损发送）。\n"
                        f"{doc_header}"
                        f"【分段接收规则】每收到一段原文后，请完整记入上下文，不要总结、不要分析、不要调用任何工具、不要输出 JSON，仅回复 OK。\n\n"
                        f"<document_part index=\"1\" of=\"{total}\">\n{seg}\n</document_part>{tail_hint}\n\n"
                        f"【再次强调】当前仅为原文分段接收阶段，严禁调用任何工具，也不要输出 JSON，请仅回复 OK。"
                    )
                else:
                    batch_msgs.append(
                        f"{NO_TOOLS_INGEST_TOP}\n继续接收《{doc_title}》第 {seg_no}/{total} 段原文"
                        f"（请完整记入上下文，不要总结、不要分析、不要调用工具、不要输出 JSON，仅回复 OK）：\n\n"
                        f"<document_part index=\"{seg_no}\" of=\"{total}\">\n{seg}\n</document_part>{tail_hint}"
                    )
            # 灌书轮只需回复 OK：单批限时最多 300s（1 段）~ 720s（3 段），避免 Carbon/上游卡死白等 30 分钟
            batch_timeout = min(int(settings.cli_timeout), max(300, 240 * len(batch_msgs)))
            try:
                self._run_transient(
                    lambda _msgs=batch_msgs, _cid=conv_id, _to=batch_timeout: self._invoke_messages(
                        _msgs, schema=None, resume_id=_cid, effort="low", timeout_seconds=_to,
                    )
                )
            except LLMError as exc:
                # 若批内前几段其实已经在服务端成功提交（如第 3/3 段超时或报错），立即保存已完成段数，绝不重复灌入
                partial_cid = str(getattr(exc, "partial_conv_id", "") or "")
                done_in_batch = int(getattr(exc, "completed_turns", 0) or 0)
                if done_in_batch <= 0 and getattr(exc, "partial_stdout", ""):
                    p_cid2, p_done2 = _parse_agy_partial_progress(getattr(exc, "partial_stdout", ""))
                    if p_cid2 and not partial_cid:
                        partial_cid = p_cid2
                    done_in_batch = p_done2
                eff_cid = partial_cid or self.last_conversation_id or conv_id
                if done_in_batch > 0 and eff_cid:
                    conv_id = eff_cid
                    idx = min(end, idx + done_in_batch)
                    if on_batch_done:
                        on_batch_done(conv_id, idx)
                if getattr(exc, "kind", "") == "timeout" and eff_cid:
                    # 被中断的超时轮次可能在服务端已落盘一半，标记会话状态不明确以便下次续跑自动重建干净会话
                    exc.session_ambiguous = True  # type: ignore[attr-defined]
                    exc.partial_conv_id = eff_cid  # type: ignore[attr-defined]
                raise
            new_cid = self.last_conversation_id or conv_id
            if not new_cid:
                raise ResumeUnsupportedError(
                    f"{self.label} 未返回 conversation_id，无法建立持久会话。",
                )
            conv_id = new_cid
            idx = end
            if on_batch_done:
                on_batch_done(conv_id, idx)
        return conv_id

    def call_tool_in_session(
        self,
        *,
        conversation_id: str,
        prompt: str,
        tool_name: str,
        tool_description: str,
        schema: dict,
    ) -> dict:
        """路线 B2：在已有全量无损会话中通过 --resume <conversation_id> + --json-schema 执行当前阶次。"""
        task = f"{prompt}\n\n（输出结构说明：{tool_description}；请直接输出符合要求的 JSON 对象。）"
        # 在持久会话中修复重试时，若首轮已发过大段前序同步材料，重试只需重发本阶核心指令，避免重复膨胀上下文
        _, core_only = self._split_task_context_and_core(task)
        repair_task = (
            f"（本轮所需的完整原文与前序材料已在上一轮发给你，请直接按本阶要求输出。）\n\n{core_only}"
            if len(task) > 20_000 and core_only else task
        )
        native_not_json: _NotJSON | None = None
        if self.native_schema:
            try:
                def _native() -> dict:
                    try:
                        data = self._invoke("", None, task, schema, resume_id=conversation_id)
                    except LLMError as exc:
                        if isinstance(exc, (SessionExpiredError, ResumeUnsupportedError)):
                            raise
                        if _is_schema_error_text(getattr(self, "_last_detail", "")):
                            raise _SchemaUnsupported() from None
                        raise
                    return self._extract_payload(data)

                out = self._run_transient(_native)
                return validate_tool_output(out, schema, self.label)
            except _SchemaUnsupported:
                self.native_schema = False
            except _NotJSON as exc:
                native_not_json = exc

        if native_not_json is not None:
            fix = self._build_repair_prompt(repair_task, schema, native_not_json)
            self.repaired = getattr(self, "repaired", 0) + 1
            try:
                out = self._run_transient(
                    lambda: self._extract_payload(self._invoke("", None, fix, None, resume_id=conversation_id))
                )
                return validate_tool_output(out, schema, self.label)
            except _NotJSON as exc2:
                raise self._final_not_json_error(native_not_json, exc2) from None

        try:
            out = self._run_transient(
                lambda: self._extract_payload(
                    self._invoke("", None, task + schema_instruction(schema), None, resume_id=conversation_id)
                )
            )
            return validate_tool_output(out, schema, self.label)
        except _NotJSON as exc:
            fix = self._build_repair_prompt(repair_task, schema, exc)
            self.repaired = getattr(self, "repaired", 0) + 1
            try:
                out = self._run_transient(
                    lambda: self._extract_payload(self._invoke("", None, fix, None, resume_id=conversation_id))
                )
                return validate_tool_output(out, schema, self.label)
            except _NotJSON as exc2:
                raise self._final_not_json_error(exc, exc2) from None


# ---------------------------------------------------------------- Gemini API CLI
THINKING_LEVELS = ("minimal", "low", "medium", "high", "xhigh")  # Interactions API 的 thinking_level 取值


class GeminiAPICLIClient(_CLIClient):
    """Gemini API CLI（`gemini-api`）：Google 官方的无状态命令行，经 Interactions API 调用 Gemini。

    与上面的订阅 CLI 有三点不同：
    - 认证用 AI Studio 的 API 密钥，不走账号登录、不消耗订阅额度，按 API 用量计费。
      所以这里要【保留】GEMINI_API_KEY（没有时补上 .env 里配置的那个），而不是从子进程环境里移除；
      环境里没有密钥时，gemini-api 会改读 `gemini-api configure` 存下的密钥（钥匙串 / config.yaml）。
    - `generate` 是一次纯模型调用，不带任何工具、不读工作目录，所以不需要“不要运行命令”的约束。
    - 整个请求体写成 JSON 文件用 `--body @文件` 传入（原文再长也不受命令行参数长度限制）：
      stream=false 一次取回完整的 interaction；store=false 不让服务端保存原文与结果（接口默认会保存）；
      结构化输出用 response_format = {type: text, mime_type: application/json, schema: …}。

    失败时 gemini-api 在 stderr 输出 JSON 错误信封（message / status_code / error_reason / hints），
    退出码 1 = 运行或接口错误，2 = 用法或参数校验错误，3 = 认证或权限错误。
    """

    provider = "gemini_api_cli"
    label = "Gemini API CLI"
    command = "gemini-api"
    cli_retry_attempts = 1  # gemini-api CLI 内部已自带 429/5xx 重试，避免重复退避

    def __init__(self, model: str | None = None):
        super().__init__(model)
        self.model = self.model.removeprefix("models/")
        self._gen: dict[str, Any] = {}
        self._rejected: set[str] = set()  # 当前模型不接受的生成参数，之后不再发送
        self._truncated = False

    def _env(self) -> dict:
        # gemini-api 会把一组固定的 GEMINI_* 环境变量当作全局参数读取（API_KEY、ACCESS_TOKEN、API_VERSION、
        # API_REVISION、USER_PROJECT、TIMEOUT、OUTPUT_FORMAT、NO_KEYRING、NO_RETRIES 等，v0.5.0 源码核对过）；
        # 本程序 .env 里的 GEMINI_MODEL / GEMINI_THINKING_LEVEL / GEMINI_BASE_URL / GEMINI_*CLI_* 不在其中，
        # 所以原样继承不会互相干扰。model 等请求参数只从请求体读取。
        env = super()._env()
        if settings.gemini_api_key and not env.get("GEMINI_API_KEY"):
            # .env 里用 GOOGLE_API_KEY 配的也算数，但 gemini-api 只认 GEMINI_ 前缀
            env["GEMINI_API_KEY"] = settings.gemini_api_key
        return env

    def call_tool(self, *, system: str, document: str | None, prompt: str, tool_name: str,
                  tool_description: str, schema: dict, max_tokens: int | None = None) -> dict:
        # 思考也计入输出，所以与 Gemini 直连一样用更宽的 REASONING_MAX_OUTPUT_TOKENS
        gen: dict[str, Any] = {"max_output_tokens": max(max_tokens or 0, settings.reasoning_output_tokens)}
        level = settings.gemini_thinking_level.lower()
        if level in THINKING_LEVELS:
            gen["thinking_level"] = level
        self._gen = {k: v for k, v in gen.items() if k not in self._rejected}
        return super().call_tool(system=system, document=document, prompt=prompt, tool_name=tool_name,
                                 tool_description=tool_description, schema=schema, max_tokens=max_tokens)

    def _body(self, system: str, document: str | None, task: str, schema: dict | None) -> dict:
        # 原文放在最前面：同一份文档被多个阶次反复读取时，前缀不变才能命中隐式缓存
        body: dict[str, Any] = {"input": "\n\n".join(x for x in (document, f"<task>\n{task}\n</task>") if x),
                                "stream": False, "store": False}
        if self.model:
            body["model"] = self.model  # 不写 = gemini-api 的默认模型
        if system:
            body["system_instruction"] = system
        if self._gen:
            body["generation_config"] = dict(self._gen)
        if schema is not None:
            body["response_format"] = {"type": "text", "mime_type": "application/json", "schema": schema}
        return body

    def _invoke(self, system: str, document: str | None, task: str, schema: dict | None) -> str:
        while True:
            body_path = self.workdir / f"body-{next(self._seq)}.json"
            body_path.write_text(json.dumps(self._body(system, document, task, schema), ensure_ascii=False),
                                 encoding="utf-8")
            proc = self._run(["generate", "--body", f"@{body_path}", "--output-format", "json",
                              "--no-interactive", *self.extra], "")
            body_path.unlink(missing_ok=True)  # 里面是原文全文，用完即删
            data: dict = {}
            try:
                data = load_json_blob(proc.stdout)
            except LLMError:
                pass
            status = str(data.get("status") or "").lower()
            if proc.returncode == 0 and data and status not in ("failed", "cancelled"):
                break
            err = self._error(proc, data)
            low = str(err).lower()
            if err.status in (400, None) and not err.kind:
                # 个别模型不认某个生成参数：去掉它重试，而不是让整次剖析失败
                rejected = next((k for k in self._gen
                                 if k in low or (k == "thinking_level" and "thinking" in low)), None)
                if rejected:
                    self._gen.pop(rejected)
                    self._rejected.add(rejected)
                    continue
                if schema is not None and any(k in low for k in ("response_format", "schema", "mime_type")):
                    raise _SchemaUnsupported()
            raise err
        u = data.get("usage") or {}
        self._track(u.get("total_input_tokens"),
                    int(u.get("total_output_tokens") or 0) + int(u.get("total_thought_tokens") or 0),
                    u.get("total_cached_tokens"))
        text = "".join(str(c.get("text") or "") for step in data.get("steps") or []
                       if isinstance(step, dict) and step.get("type") == "model_output"
                       for c in step.get("content") or [] if isinstance(c, dict) and c.get("type") == "text")
        if not text.strip():
            hint = "（思考耗尽了输出额度，可调大 REASONING_MAX_OUTPUT_TOKENS 或把 GEMINI_THINKING_LEVEL 设为 LOW）" \
                if status in ("incomplete", "budget_exceeded") else ""
            raise LLMError(f"{self.label} 未返回内容（status={status or '未知'}）{hint}", kind="invalid_output")
        self._truncated = status in ("incomplete", "budget_exceeded")
        return text

    def _error(self, proc: subprocess.CompletedProcess, data: dict) -> LLMError:
        """把 stderr 的 JSON 错误信封（或 interaction 里的 errors）变成带 HTTP 状态码的 LLMError，
        这样“模型状态”才能准确归类（地区不支持 / 密钥无效 / 限流 …）。"""
        env: dict = {}
        try:
            env = load_json_blob(proc.stderr)
        except LLMError:
            pass
        api = env.get("error") if isinstance(env.get("error"), dict) else {}  # 接口原样返回的 {"error": {code, message, status}}
        message = env.get("message") or api.get("message") or (env.get("error") if isinstance(env.get("error"), str) else "")
        detail = " ".join(str(x) for x in (message, env.get("error_reason") or api.get("status"),
                                           "；".join(map(str, env.get("hints") or [])),
                                           data.get("errors") or "") if x)
        try:
            status = int(env.get("status_code") or api.get("code") or 0)
        except (TypeError, ValueError):
            status = 0
        status = status if 100 <= status <= 599 else None
        if message:
            # 信封已解析：只留要点，不再把整段 JSON 原样贴出来
            hint = failure_hint(detail)
            err = LLMError(f"{self.label} 调用失败（退出码 {proc.returncode}"
                           f"{'，HTTP ' + str(status) if status else ''}）{('：' + hint) if hint else ''}。"
                           f"输出：{detail[:900]}", status=status)
        else:
            err = self._fail(proc, detail)
            err.status = status
        low = str(err).lower()
        if "location is not supported" in low:
            err.kind = "forbidden"    # 地区不受支持（接口返回的是 HTTP 400 FAILED_PRECONDITION）
        elif status is None and proc.returncode == 3:
            err.kind = "auth_failed"  # 退出码 3 = 认证 / 权限，且没有更具体的状态码
        return err

    def _call_native(self, system, document, task, schema):
        text = self._invoke(system, document, task, schema)
        try:
            out = extract_json(text)
        except LLMError:
            if self._truncated:  # 不是“不支持 Schema”，是输出被截断
                raise LLMError(f"{self.label} 的输出在 max_output_tokens 处被截断，JSON 不完整："
                               "调大 REASONING_MAX_OUTPUT_TOKENS，或把 GEMINI_THINKING_LEVEL 设为 LOW",
                               kind="invalid_output") from None
            raise _SchemaUnsupported() from None
        if self._truncated:
            out.setdefault("_warnings", []).append("输出触达 max_output_tokens 上限，内容可能不完整。")
        return out

    def _call_text(self, system, document, task):
        return self._parse_text(self._invoke(system, document, task, None))


CLI_CLIENTS = {"claude_cli": ClaudeCLIClient, "codex_cli": CodexCLIClient, "gemini_cli": GeminiCLIClient,
               "agy_cli": AgyCLIClient, "gemini_api_cli": GeminiAPICLIClient}
