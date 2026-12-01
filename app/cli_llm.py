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
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from .config import CLI_STRIP_ENV, settings
from .llm import LLMError, _BaseClient, extract_json, schema_instruction

NO_TOOLS_NOTE = ("【执行约束】你现在只是一个文本分析器：不要运行任何命令、不要读写或搜索任何文件、不要联网，"
                 "所需材料已全部包含在本消息中，直接作答。")

# 常见失败信号 → 中文提示（按顺序匹配，命中第一个即用）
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
      "oauth"),
     "CLI 未登录或登录已过期：请以运行本程序的同一个系统用户，在终端执行一次 claude / codex login / agy 完成登录"),
    (("usage limit", "rate limit", "quota", "limit reached", "too many requests", "429", "resource_exhausted",
      "exceeded"),
     "订阅额度或速率已达上限：等待额度重置后再试，或换用更轻的模型（*_CLI_MODEL），或减少反身迭代轮数"),
    (("prompt is too long", "context length", "context window", "too many tokens", "maximum context"),
     "原文超出该模型上下文：在 .env 中调小 MAX_DIRECT_CHARS（如 120000）让程序先分块摘要"),
)


def failure_hint(text: str) -> str:
    low = (text or "").lower()
    for keys, hint in FAILURE_HINTS:
        if any(k in low for k in keys):
            return hint
    return ""


def strict_schema(schema: dict) -> dict:
    """转换为 OpenAI Structured Outputs 严格模式要求的形式（Codex 的 --output-schema 需要）：
    每个 object 都写 additionalProperties:false，且所有属性都列入 required。"""
    s = copy.deepcopy(schema)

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


class _CLIClient(_BaseClient):
    """CLI 后端公共部分：子进程执行、环境变量清理、超时、错误提示、JSON 修复重试。"""

    command = ""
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
        self.native_schema = True

    def __del__(self):
        workdir = getattr(self, "workdir", None)
        if workdir:
            shutil.rmtree(workdir, ignore_errors=True)

    # ------------------------------------------------------------ process
    def _env(self) -> dict:
        return cli_env(self.provider)

    def _run(self, args: list[str], stdin: str) -> subprocess.CompletedProcess:
        try:
            return subprocess.run([self.exe, *args], input=stdin, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", cwd=self.workdir, env=self._env(),
                                  timeout=settings.cli_timeout)
        except FileNotFoundError:
            raise LLMError(f"无法启动 {self.exe}：文件不存在或没有执行权限", kind="not_configured") from None
        except subprocess.TimeoutExpired:
            raise LLMError(f"{self.label} 超过 {settings.cli_timeout} 秒未完成：可在 .env 调大 CLI_TIMEOUT，"
                           "或调小 MAX_DIRECT_CHARS 减少每次送入的原文", kind="timeout") from None

    def _fail(self, proc: subprocess.CompletedProcess, detail: str = "") -> LLMError:
        tail = " ".join(((detail or "") + " " + (proc.stderr or "")[-1500:] + " " + (proc.stdout or "")[-800:])
                        .split())[:900]
        hint = failure_hint(tail)
        return LLMError(f"{self.label} 调用失败（退出码 {proc.returncode}）{('：' + hint) if hint else ''}。"
                        f"输出：{tail or '（无）'}")

    @staticmethod
    def compose(system: str, document: str | None, prompt: str, extra: str = "") -> str:
        """把系统设定、原文、阶次任务拼成一条消息（经 stdin 传入）。"""
        parts = [f"<system_instructions>\n{system}\n</system_instructions>"] if system else []
        if document:
            parts.append(document)
        parts.append(f"<task>\n{prompt}{extra}\n</task>")
        parts.append(NO_TOOLS_NOTE)
        return "\n\n".join(parts)

    def call_tool(self, *, system: str, document: str | None, prompt: str, tool_name: str,
                  tool_description: str, schema: dict, max_tokens: int | None = None) -> dict:
        task = f"{prompt}\n\n（本次输出对应结构：{tool_name} —— {tool_description}）"
        if self.native_schema:
            try:
                return self._call_native(system, document, task, schema)
            except _SchemaUnsupported:
                self.native_schema = False  # 本 CLI 版本/模型不支持原生 Schema：之后都用提示词 JSON
        try:
            return self._call_text(system, document, task + schema_instruction(schema))
        except _NotJSON as exc:
            # 修复重试一次：明确告知上次输出不是合法 JSON
            fix = (f"{task}{schema_instruction(schema)}\n\n【注意】你上一次的输出无法解析为 JSON（{exc}）。"
                   "这一次只输出一个完整、合法的 JSON 对象。")
            self.repaired = getattr(self, "repaired", 0) + 1  # 供健康检测标记“降级可用”
            try:
                return self._call_text(system, document, fix)
            except _NotJSON as exc2:
                raise LLMError(f"{self.label} 两次输出都不是合法 JSON：{exc2}", kind="invalid_output") from None

    # 子类实现
    def _call_native(self, system: str, document: str | None, task: str, schema: dict) -> dict:
        raise _SchemaUnsupported()

    def _call_text(self, system: str, document: str | None, task: str) -> dict:
        raise NotImplementedError

    def _parse_text(self, text: str) -> dict:
        try:
            return extract_json(text)
        except LLMError as exc:
            raise _NotJSON(str(exc)[:300]) from None


class _SchemaUnsupported(Exception):
    pass


class _NotJSON(Exception):
    pass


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
            args += ["--json-schema", json.dumps(schema, ensure_ascii=False)]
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
        # 没有 structured_output：尝试从文本结果中提取，否则退回提示词模式
        try:
            return extract_json(str(data.get("result") or ""))
        except LLMError:
            raise _SchemaUnsupported() from None

    def _call_text(self, system, document, task):
        data = self._invoke(system, document, task, None)
        return self._parse_text(str(data.get("result") or ""))


# ---------------------------------------------------------------- Codex CLI
class CodexCLIClient(_CLIClient):
    provider = "codex_cli"
    label = "Codex CLI"
    command = "codex"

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
        self._track()
        if proc.returncode != 0 or not text:
            err = self._fail(proc)
            if schema is not None and any(k in str(err).lower() for k in ("schema", "response_format")):
                raise _SchemaUnsupported()
            raise err
        return text

    def _call_native(self, system, document, task, schema):
        text = self._invoke(system, document, task, schema)
        try:
            return extract_json(text)
        except LLMError:
            raise _SchemaUnsupported() from None

    def _call_text(self, system, document, task):
        return self._parse_text(self._invoke(system, document, task, None))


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
class AgyCLIClient(_CLIClient):
    """Antigravity CLI（agy）：Google AI Pro / Ultra 个人订阅在命令行中的官方入口。

    `agy -p` 只接受命令行参数里的提示（单个参数在 Linux 上限约 128KB，装不下整本书），
    因此改用官方的 `--input-format stream-json`：把整条消息作为一行 JSON 写进 stdin，
    关闭 stdin 后 agy 完成这一轮即退出；从 `--output-format stream-json` 的 result 事件取结果。
    结构化输出用 `--json-schema <文件路径>`，结果在 result.structured_output。
    """

    provider = "agy_cli"
    label = "Antigravity CLI"
    command = "agy"

    def _invoke(self, system: str, document: str | None, task: str, schema: dict | None) -> dict:
        args = ["--input-format", "stream-json", "--output-format", "stream-json"]
        if schema is not None:
            schema_path = self.workdir / f"schema-{next(self._seq)}.json"
            schema_path.write_text(json.dumps(schema, ensure_ascii=False), encoding="utf-8")
            args += ["--json-schema", str(schema_path)]
        if self.model:
            args += ["--model", self.model]
        args += self.extra
        message = {"event": "user", "message": {"content": self.compose(system, document, task)}}
        proc = self._run(args, json.dumps(message, ensure_ascii=False) + "\n")
        result = None
        for line in (proc.stdout or "").splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(ev, dict) and ev.get("event") == "result":
                result = ev.get("result") or {}
            elif isinstance(ev, dict) and "status" in ev and "response" in ev:
                result = ev  # 兼容：某些版本/参数下直接输出 json 信封
        # 只用 stderr 与 error 字段判断“是否不支持 Schema”（stdout 的 init 事件本身就含 json_schema 字样）
        self._last_detail = ((proc.stderr or "") + " " + str((result or {}).get("error") or "")).lower()
        if result is None:
            raise self._fail(proc, "未收到 result 事件")
        u = result.get("usage") or {}
        self._track(u.get("input_tokens"),
                    int(u.get("output_tokens") or 0) + int(u.get("thinking_tokens") or 0),
                    u.get("cache_read_tokens"))
        if str(result.get("status") or "SUCCESS").upper() != "SUCCESS" or proc.returncode != 0:
            raise self._fail(proc, str(result.get("error") or result.get("status") or ""))
        return result

    def _call_native(self, system, document, task, schema):
        try:
            data = self._invoke(system, document, task, schema)
        except LLMError:
            low = getattr(self, "_last_detail", "")
            if "json-schema" in low or "json schema" in low or "json_schema" in low:
                raise _SchemaUnsupported() from None
            raise
        out = data.get("structured_output")
        if isinstance(out, dict):
            return out
        try:
            return extract_json(str(data.get("response") or ""))
        except LLMError:
            raise _SchemaUnsupported() from None

    def _call_text(self, system, document, task):
        return self._parse_text(str(self._invoke(system, document, task, None).get("response") or ""))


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
