"""运行配置。全部可由环境变量或项目根目录下的 .env 覆盖。"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv() -> None:
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    values: dict[str, str] = {}
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")  # 重复的键以最后一次为准
    for key, value in values.items():
        os.environ.setdefault(key, value)  # 真实环境变量优先于 .env


_load_dotenv()


def _owner_name(uid: int) -> str:
    try:
        import pwd

        return pwd.getpwuid(uid).pw_name
    except (ImportError, KeyError):
        return str(uid)


def run_user() -> str:
    """运行本程序的系统用户名（订阅 CLI 的安装与登录必须属于这个用户）。"""
    return _owner_name(os.geteuid()) if hasattr(os, "geteuid") else (os.environ.get("USERNAME") or "?")


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def _list(name: str) -> list[str]:
    """逗号分隔的列表变量（去空、去重、保序）。"""
    out: list[str] = []
    for x in _env(name).replace("，", ",").split(","):
        x = x.strip()
        if x and x not in out:
            out.append(x)
    return out


def _default_data_dir() -> Path:
    """剖析记录的存放位置。默认放在程序目录之外（~/.local/share/reflexive-reader），
    这样解压新版本到新目录、或覆盖升级时，历史记录都不会丢失。"""
    if _env("DATA_DIR"):
        return Path(os.path.expanduser(_env("DATA_DIR")))
    base = _env("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return Path(base) / "reflexive-reader"


# 支持的模型服务商。openai 同时覆盖所有“OpenAI 兼容”接口（DeepSeek、通义千问、Kimi、Ollama 等）。
# openrouter = OpenRouter 聚合网关：一个密钥调用 Claude / GPT / Gemini 等，模型名形如 anthropic/claude-sonnet-5.5。
# *_cli = 调用本机已登录的官方命令行工具，消耗你的付费订阅额度而不是 API 余额（仅限本人在自己机器上使用）：
#   claude_cli = Claude Code（Claude Pro/Max 登录）  codex_cli = OpenAI Codex CLI（ChatGPT Plus/Pro 登录）
#   agy_cli = Antigravity CLI（Google AI Pro/Ultra 登录；Google 个人订阅的命令行入口）
#   gemini_cli = Gemini CLI（自 2026-06-18 起不再服务个人 Google 账号登录，仅 API 密钥 / Code Assist 企业版许可可用）
# gemini_api_cli = Gemini API CLI（`gemini-api`，Google 2026-10 发布的无状态命令行）。它**不是订阅入口**：
#   认证用 AI Studio 的 API 密钥（GEMINI_API_KEY），按 API 用量计费，经 Interactions API 调用 Gemini。
#   地区政策与 gemini 直连完全相同（看发起请求的机器所在地区），不检查 Google 账号的订阅资格。
SUBSCRIPTION_CLI_PROVIDERS = ("claude_cli", "codex_cli", "agy_cli", "gemini_cli")
API_KEY_CLI_PROVIDERS = ("gemini_api_cli",)
CLI_PROVIDERS = (*SUBSCRIPTION_CLI_PROVIDERS, *API_KEY_CLI_PROVIDERS)
PROVIDERS = ("anthropic", "openai", "gemini", "openrouter", *CLI_PROVIDERS, "fake")
PROVIDER_LABELS = {"anthropic": "Anthropic Claude", "openai": "OpenAI / 兼容接口",
                   "gemini": "Google Gemini", "openrouter": "OpenRouter",
                   "claude_cli": "Claude Code（订阅）", "codex_cli": "Codex CLI（ChatGPT 订阅）",
                   "agy_cli": "Antigravity CLI（Google AI Pro/Ultra）",
                   "gemini_cli": "Gemini CLI（API 密钥/企业版）",
                   "gemini_api_cli": "Gemini API CLI（API 密钥）", "fake": "离线假模型"}
KEY_ENV = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY", "gemini": "GEMINI_API_KEY",
           "openrouter": "OPENROUTER_API_KEY"}
DEFAULT_MODELS = {"anthropic": "claude-opus-5-5", "openai": "gpt-6.1-sol", "gemini": "gemini-4-argon",
                  "openrouter": "anthropic/claude-sonnet-5.5", "fake": "fake"}
# 前端“模型”下拉菜单的内置候选（可用 <服务商>_MODELS=a,b,c 覆盖；"" 表示 CLI 自己的默认模型）。
# 名称以各家官方文档为准；菜单里始终还有“自定义…”可手动填写。
MODEL_CHOICES = {
    "anthropic": ["claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-1", "claude-haiku-5-5"],
    "openai": ["gpt-6.1-sol", "gpt-6-astra", "gpt-6-luna"],
    "gemini": ["gemini-4-argon", "gemini-4-carbon", "gemini-3.8-flash"],
    "openrouter": ["anthropic/claude-sonnet-5.5", "anthropic/claude-opus-5.5", "google/gemini-4-argon",
                   "google/gemini-3.8-flash", "openai/gpt-6.1-sol", "openai/gpt-6-luna"],
    "claude_cli": ["", "opus", "sonnet", "haiku"],
    "codex_cli": [""],
    # Antigravity CLI（agy）当前全部可用模型（2026-11-30 起个人版已下线 Argon / 3.8 Flash / Claude 4.6 / GPT-OSS 120B）。
    # 若本机已安装并登录 agy，未手动设置 AGY_CLI_MODELS 时会自动调用 `agy models` 动态获取账号实时清单（短缓存），失败时回退至此表。
    "agy_cli": [
        "",
        "gemini-4-neon-xhigh",
        "gemini-4-neon-high",
        "gemini-4-neon-medium",
        "gemini-4-neon-low",
        "gemini-4-carbon-high",
        "gemini-4-carbon-medium",
        "gemini-4-carbon-low",
        "gemini-4-hydrogen-xhigh",
        "gemini-4-hydrogen-high",
        "gemini-4-hydrogen-medium",
        "gemini-4-hydrogen-low",
        "claude-opus-5-5-high",
        "claude-opus-5-5-medium",
        "claude-opus-5-5-low",
        "claude-sonnet-5-5-high",
        "claude-sonnet-5-5-medium",
        "claude-sonnet-5-5-low",
        "gemini-pro-orchestrator-neon",
        "gemini-pro-orchestrator",
    ],
    "gemini_cli": [""],
    # "" = gemini-api 自己的默认模型（当前为 gemini-4-hydrogen）；`gemini-api models` 可查看全部
    "gemini_api_cli": ["", "gemini-4-argon", "gemini-4-carbon", "gemini-4-hydrogen", "gemini-3.8-flash"],
    "fake": ["fake"],
}
# 每个服务商对应的“候选模型列表”环境变量名
MODELS_ENV = {"anthropic": "ANTHROPIC_MODELS", "openai": "OPENAI_MODELS", "gemini": "GEMINI_MODELS",
              "openrouter": "OPENROUTER_MODELS", "claude_cli": "CLAUDE_CLI_MODELS", "codex_cli": "CODEX_CLI_MODELS",
              "agy_cli": "AGY_CLI_MODELS", "gemini_cli": "GEMINI_CLI_MODELS",
              "gemini_api_cli": "GEMINI_API_CLI_MODELS",
              # 离线假模型的候选（演示/测试用）：名为 sim-503、sim-timeout 等的“模型”会模拟对应故障
              "fake": "FAKE_MODELS"}
# 命令行工具的默认可执行文件名；可用 *_CLI_PATH 改成绝对路径（systemd 服务的 PATH 通常不含 ~/.local/bin）
CLI_COMMANDS = {"claude_cli": "claude", "codex_cli": "codex", "agy_cli": "agy", "gemini_cli": "gemini",
                "gemini_api_cli": "gemini-api"}
# 子进程中会被移除的环境变量：否则 CLI 会优先用 API 密钥（按量计费）而不是订阅登录。
# gemini_api_cli 不在其中：它本来就靠 GEMINI_API_KEY 认证，密钥必须保留
CLI_STRIP_ENV = {
    "claude_cli": ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"),
    "codex_cli": ("OPENAI_API_KEY", "CODEX_API_KEY", "OPENAI_BASE_URL"),
    "agy_cli": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    "gemini_cli": ("GEMINI_API_KEY", "GOOGLE_API_KEY", "GOOGLE_GENAI_USE_VERTEXAI"),
}

_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
# agy models 的合法模型 slug（如 gemini-4-neon-high / claude-opus-5-5-high / gemini-pro-orchestrator-neon）
_AGY_SLUG_RE = re.compile(r"^[a-z][a-z0-9]*(?:[.-][a-z0-9]+)+$")
_AGY_MODELS_LOCK = threading.Lock()
_AGY_MODELS_CACHE: dict[tuple[str, bool], tuple[float, list[str]]] = {}
_AGY_MODELS_TTL_OK = 300.0
_AGY_MODELS_TTL_FAIL = 60.0


def clear_agy_models_cache() -> None:
    """清空 `agy models` 动态探测缓存（测试或手动刷新时使用）。"""
    with _AGY_MODELS_LOCK:
        _AGY_MODELS_CACHE.clear()


def parse_agy_models_output(text: str) -> list[str]:
    """解析 `agy models` 输出，提取去重保序的模型 slug 列表。

    兼容：
    - 标准制表/空格分列输出：`<slug>\\t<Display Name>`（如 `gemini-4-neon-high\\tGemini 4 Neon (High)`）
    - 带列表前缀/ANSI 颜色码的行
    - JSON 数组或对象输出（如 `[{"slug": "..."}]` / `{"models": [...]}`）
    """
    raw = _ANSI_RE.sub("", text or "").strip()
    if not raw:
        return []
    out: list[str] = []

    def _add(cand: object) -> None:
        if not isinstance(cand, str):
            return
        s = cand.strip().strip("`'\"").rstrip(",:")
        if _AGY_SLUG_RE.match(s) and s not in out:
            out.append(s)

    if raw[0] in "[{":
        try:
            data = json.loads(raw)
        except ValueError:
            data = None
        if isinstance(data, dict):
            data = data.get("models") or data.get("data") or data.get("items")
        if isinstance(data, list):
            for item in data:
                if isinstance(item, str):
                    _add(item)
                elif isinstance(item, dict):
                    for k in ("slug", "id", "model", "name"):
                        if isinstance(item.get(k), str):
                            _add(item[k])
                            break
            if out:
                return out

    for line in raw.splitlines():
        s = line.strip()
        if not s:
            continue
        s = re.sub(r"^(?:[-*•]+|\d+[.)])\s+", "", s).strip()
        if not s:
            continue
        tok = s.split()[0]
        _add(tok)
    return out


def discover_agy_models(
    cli_path: str,
    *,
    keep_api_keys: bool = False,
    force: bool = False,
    timeout: float = 4.0,
) -> list[str]:
    """向本机已安装的 `agy` 查询当前账号实时可用模型清单（带短 TTL 内存缓存；失败静默返回 []）。"""
    resolved = shutil.which(os.path.expanduser(cli_path or "agy")) or ""
    if not resolved:
        return []
    key = (resolved, bool(keep_api_keys))
    now = time.monotonic()
    if not force:
        with _AGY_MODELS_LOCK:
            hit = _AGY_MODELS_CACHE.get(key)
            if hit is not None and now < hit[0]:
                return list(hit[1])

    env = dict(os.environ)
    if not keep_api_keys:
        for k in CLI_STRIP_ENV["agy_cli"]:
            env.pop(k, None)
    models: list[str] = []
    try:
        proc = subprocess.run(
            [resolved, "models"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=timeout,
            check=False,
        )
        if proc.returncode == 0:
            models = parse_agy_models_output(proc.stdout or "")
    except (OSError, subprocess.SubprocessError):
        models = []

    ttl = _AGY_MODELS_TTL_OK if models else _AGY_MODELS_TTL_FAIL
    with _AGY_MODELS_LOCK:
        _AGY_MODELS_CACHE[key] = (time.monotonic() + ttl, list(models))
    return models


def _normalize_provider(p: str) -> str:
    p = (p or "").strip().lower().replace("-", "_")
    return PROVIDER_ALIASES.get(p, p)


def _detect_provider() -> str:
    """LLM_PROVIDER 未填写时，按“哪个密钥有值就用哪个”自动选择。命令行订阅模式需显式填写。"""
    p = _normalize_provider(_env("LLM_PROVIDER"))
    if p:
        return p
    listed = [_normalize_provider(x) for x in _list("LLM_PROVIDERS")]
    if listed:
        return listed[0]
    for name in ("anthropic", "openai", "gemini", "openrouter"):
        if _env(KEY_ENV[name]):
            return name
    return "anthropic"


PROVIDER_ALIASES = {"claude": "anthropic", "chatgpt": "openai", "google": "gemini",
                    "openai_compat": "openai", "openai_compatible": "openai", "compat": "openai",
                    "claude_code": "claude_cli", "claudecode": "claude_cli", "codex": "codex_cli",
                    "chatgpt_cli": "codex_cli", "geminicli": "gemini_cli",
                    "agy": "agy_cli", "antigravity": "agy_cli", "antigravity_cli": "agy_cli",
                    # “gemini-api” 经 _normalize_provider 变成 gemini_api
                    "gemini_api": "gemini_api_cli", "geminiapi": "gemini_api_cli", "geminiapicli": "gemini_api_cli"}


@dataclass
class Settings:
    # LLM：选择服务商（anthropic / openai / gemini / openrouter / *_cli / fake）
    provider: str = field(default_factory=_detect_provider)

    # —— Anthropic Claude ——
    anthropic_api_key: str = field(default_factory=lambda: _env("ANTHROPIC_API_KEY"))
    anthropic_base_url: str = field(
        default_factory=lambda: _env("ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/")
    )
    anthropic_version: str = field(default_factory=lambda: _env("ANTHROPIC_VERSION", "2023-06-01"))
    anthropic_model: str = field(default_factory=lambda: _env("ANTHROPIC_MODEL", DEFAULT_MODELS["anthropic"]))

    # —— OpenAI（以及任何 OpenAI 兼容接口）——
    openai_api_key: str = field(default_factory=lambda: _env("OPENAI_API_KEY"))
    openai_base_url: str = field(
        default_factory=lambda: _env("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    )
    openai_model: str = field(default_factory=lambda: _env("OPENAI_MODEL", DEFAULT_MODELS["openai"]))
    # responses = OpenAI 官方新版 Responses API（GPT-6 系列调用工具必须用它）；
    # chat = 经典 /chat/completions（第三方兼容接口几乎都只支持它）；auto = 官方地址用 responses，其余用 chat
    openai_api_mode: str = field(default_factory=lambda: _env("OPENAI_API_MODE", "auto").lower())
    openai_reasoning_effort: str = field(default_factory=lambda: _env("OPENAI_REASONING_EFFORT").lower())
    openai_organization: str = field(default_factory=lambda: _env("OPENAI_ORGANIZATION"))

    # —— Google Gemini ——
    gemini_api_key: str = field(default_factory=lambda: _env("GEMINI_API_KEY") or _env("GOOGLE_API_KEY"))
    gemini_base_url: str = field(
        default_factory=lambda: _env("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
    )
    gemini_model: str = field(default_factory=lambda: _env("GEMINI_MODEL", DEFAULT_MODELS["gemini"]))
    gemini_thinking_level: str = field(default_factory=lambda: _env("GEMINI_THINKING_LEVEL").upper())

    # —— OpenRouter（聚合网关，OpenAI 兼容格式）——
    openrouter_api_key: str = field(default_factory=lambda: _env("OPENROUTER_API_KEY"))
    openrouter_base_url: str = field(
        default_factory=lambda: _env("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1").rstrip("/")
    )
    openrouter_model: str = field(default_factory=lambda: _env("OPENROUTER_MODEL", DEFAULT_MODELS["openrouter"]))
    # 统一推理强度（可选）：minimal / low / medium / high；Claude 搭配强制工具调用时建议留空
    openrouter_reasoning_effort: str = field(default_factory=lambda: _env("OPENROUTER_REASONING_EFFORT").lower())
    # 指定上游供应商顺序（可选，逗号分隔），如 anthropic,amazon-bedrock 或 google-ai-studio,google-vertex
    openrouter_provider_order: str = field(default_factory=lambda: _env("OPENROUTER_PROVIDER_ORDER"))

    # —— 订阅命令行工具（claude_cli / codex_cli / agy_cli / gemini_cli）——
    # *_CLI_PATH：可执行文件名或绝对路径；*_CLI_MODEL：留空 = 用该 CLI 自己的默认模型；
    # *_CLI_ARGS：追加的额外参数（按 shell 规则拆分），如 CLAUDE_CLI_ARGS=--effort high
    claude_cli_path: str = field(default_factory=lambda: _env("CLAUDE_CLI_PATH", "claude"))
    claude_cli_model: str = field(default_factory=lambda: _env("CLAUDE_CLI_MODEL"))
    claude_cli_args: str = field(default_factory=lambda: _env("CLAUDE_CLI_ARGS"))
    codex_cli_path: str = field(default_factory=lambda: _env("CODEX_CLI_PATH", "codex"))
    codex_cli_model: str = field(default_factory=lambda: _env("CODEX_CLI_MODEL"))
    codex_cli_args: str = field(default_factory=lambda: _env("CODEX_CLI_ARGS"))
    agy_cli_path: str = field(default_factory=lambda: _env("AGY_CLI_PATH", "agy"))
    agy_cli_model: str = field(default_factory=lambda: _env("AGY_CLI_MODEL"))
    agy_cli_args: str = field(default_factory=lambda: _env("AGY_CLI_ARGS"))
    gemini_cli_path: str = field(default_factory=lambda: _env("GEMINI_CLI_PATH", "gemini"))
    gemini_cli_model: str = field(default_factory=lambda: _env("GEMINI_CLI_MODEL"))
    gemini_cli_args: str = field(default_factory=lambda: _env("GEMINI_CLI_ARGS"))
    # —— Gemini API CLI（gemini-api；API 密钥计费，不是订阅）：密钥用上面的 GEMINI_API_KEY，
    #    或在服务器上执行过 `gemini-api configure --api-key …`（存入钥匙串 / ~/.config/gemini-api/config.yaml）——
    gemini_api_cli_path: str = field(default_factory=lambda: _env("GEMINI_API_CLI_PATH", "gemini-api"))
    gemini_api_cli_model: str = field(default_factory=lambda: _env("GEMINI_API_CLI_MODEL"))
    gemini_api_cli_args: str = field(default_factory=lambda: _env("GEMINI_API_CLI_ARGS"))
    # 单次 CLI 调用超时（秒）。CLI 每次都要冷启动并完整读一遍原文，比直连 API 慢
    cli_timeout: int = field(default_factory=lambda: _int("CLI_TIMEOUT", 1200))
    # CLI 的工作目录根（可选）：每次调用在其下新建空子目录；留空 = 系统临时目录。
    # 某些 CLI 首次在新目录运行时要求“信任此文件夹”，可固定一个目录并预先信任
    cli_workdir: str = field(default_factory=lambda: _env("CLI_WORKDIR"))
    # 默认把 API 密钥从 CLI 子进程环境中移除，确保走订阅登录；设为 1 则保留（改用 API 计费）
    cli_keep_api_keys: bool = field(default_factory=lambda: _env("CLI_KEEP_API_KEYS") in ("1", "true", "yes"))
    # agy stream-json 单条消息硬截断红线在 ~128 KiB（131,072 字节）；默认 100,000 字节留出 JSON 转义安全裕度
    agy_max_input_bytes: int = field(default_factory=lambda: max(32_000, _int("AGY_MAX_INPUT_BYTES", 100_000)))
    # agy 无损全量流式会话模式（默认开启）：利用多行 stream-json + --resume 突破 128 KiB 单条截断，
    # 整书在模型上下文窗口内 100% 原文直读 + 100% 完整前序，绝不压缩为语义卡片；设为 0 退回单条无状态模式
    agy_session_mode: bool = field(default_factory=lambda: _env("AGY_SESSION_MODE", "1") not in ("0", "false", "no"))
    # agy 无损会话整书直读上限：
    # - Antigravity 平台当前实际单会话上下文上限为 512K tokens；默认按 380,000 tokens 留足 0–4 阶、反身轮与思考余量
    #   （等价 ~40 万中文字符或 ~135–145 万英文字符，115 万字符英文原著 ~30.8 万 tokens 仍直接 100% 无损）；
    # - 若平台放宽至 1M/2M，可在网页设置调大 AGY_SESSION_MAX_TOKENS（最高 1,600,000）；同时保留 AGY_SESSION_MAX_CHARS 向下兼容。
    agy_session_max_chars: int = field(default_factory=lambda: max(50_000, _int("AGY_SESSION_MAX_CHARS", 550_000)))
    agy_session_max_tokens: int = field(default_factory=lambda: max(50_000, _int("AGY_SESSION_MAX_TOKENS", 380_000)))
    # codex 无损全量持久会话模式（默认开启）：利用 codex exec --json + codex exec resume <thread_id>
    # 将整书原文以低思考开销一次性（或大段）无损灌入持久线程，跨阶复用全量上下文与 ~99.9% KV 缓存，绝不压语义卡片；设为 0 退回无状态模式
    codex_session_mode: bool = field(default_factory=lambda: _env("CODEX_SESSION_MODE", "1") not in ("0", "false", "no"))
    # codex 无损会话整书直读上限（默认 380,000 tokens ≈ 40–45 万中文或 125–140 万英文字符，避免触发内部 auto-compact）
    codex_session_max_chars: int = field(default_factory=lambda: max(50_000, _int("CODEX_SESSION_MAX_CHARS", 450_000)))
    codex_session_max_tokens: int = field(default_factory=lambda: max(50_000, _int("CODEX_SESSION_MAX_TOKENS", 380_000)))
    # 其他订阅 CLI（claude / gemini，或关闭会话模式时的 codex）单次 stdin 安全字节上限，避免超大书撑爆上下文
    cli_max_input_bytes: int = field(default_factory=lambda: max(64_000, _int("CLI_MAX_INPUT_BYTES", 320_000)))
    # 订阅 CLI 重型调用之间的基础节流冷却（秒）：降低连发长书请求触碰每分钟速率边界的概率（0 = 关闭）
    cli_call_cooldown: int = field(default_factory=lambda: max(0, _int("CLI_CALL_COOLDOWN", 2)))

    # 单次调用的输出上限。推理/思考型模型（OpenAI、Gemini）的“思考”也计入上限，故默认给得更宽。
    max_output_tokens: int = field(default_factory=lambda: _int("MAX_OUTPUT_TOKENS", 16000))
    reasoning_output_tokens: int = field(default_factory=lambda: _int("REASONING_MAX_OUTPUT_TOKENS", 32000))
    request_timeout: int = field(default_factory=lambda: _int("REQUEST_TIMEOUT", 600))

    # 文档处理
    # 原文不超过该 Token/字符上限时整篇无损送入模型（并启用 prompt caching）；超过则触发第二层超窗架构。
    max_direct_chars: int = field(default_factory=lambda: _int("MAX_DIRECT_CHARS", 240_000))
    max_direct_tokens: int = field(default_factory=lambda: max(5_000, _int("MAX_DIRECT_TOKENS", 240_000)))
    chunk_chars: int = field(default_factory=lambda: _int("CHUNK_CHARS", 60_000))
    # 超单窗（> 1M 窗口安全上限）超长文本处理模式：
    # auto = 支持无损会话的后端自动走「分卷无损直读 + 原文按需回查」，无状态后端走「分块摘要 + 原文按需回查」；
    # volumes = 强制分卷无损剖析；retrieval = 强制分块摘要 + 主动原文回查；digest = 传统纯分块摘要。
    ultra_long_mode: str = field(default_factory=lambda: _env("ULTRA_LONG_MODE", "auto").lower())
    # 是否在超单窗剖析与超长文改写中启用本地 100% 原始 verbatim 原文按需回查（默认开启）
    evidence_retrieval: bool = field(default_factory=lambda: _env("EVIDENCE_RETRIEVAL", "1") not in ("0", "false", "no"))
    # 深度改写仅面向论文/文章类文本，不面向书籍；超过该字符/Token 体量按书籍不提供改写（英文按真实 Token 自动换算，学术论文自动放宽）
    rewrite_max_chars: int = field(default_factory=lambda: max(5_000, _int("REWRITE_MAX_CHARS", 80_000)))
    max_upload_mb: int = field(default_factory=lambda: _int("MAX_UPLOAD_MB", 80))
    # 资料库导入（备份 ZIP 可能包含很多本书的原文）的单文件上限
    max_import_mb: int = field(default_factory=lambda: _int("MAX_IMPORT_MB", 1024))

    # —— 音视频 / 播客 / 非文字网址解析 ——
    # Gemini 多模态原生转写模型（用于 YouTube 网址直读与音视频文件转写；留空自动按 gemini-4-hydrogen -> gemini-3.8-flash 选）
    media_transcribe_model: str = field(default_factory=lambda: _env("MEDIA_TRANSCRIBE_MODEL", "gemini-4-hydrogen"))
    # 从网址下载音视频用于云端转写时的单文件体积上限（MB；避免小内存服务器爆盘或爆内存）
    media_max_download_mb: int = field(default_factory=lambda: max(10, min(500, _int("MEDIA_MAX_DOWNLOAD_MB", 120))))
    # 单次音视频抓取/转写超时（秒）
    media_timeout: int = field(default_factory=lambda: max(30, min(1800, _int("MEDIA_TIMEOUT", 600))))
    # 可选：Netscape 格式 cookies.txt 路径（用于 yt-dlp 读取需要登录/地区验证的字幕或音频流；仅限 .env 配置）
    ytdlp_cookies_file: str = field(default_factory=lambda: _env("YTDLP_COOKIES_FILE"))
    # 可选：OpenAI 兼容语音转写接口（如 OpenAI Whisper / Groq / SiliconFlow）；未填时若配了 OPENAI_API_KEY 自动兜底
    asr_api_url: str = field(default_factory=lambda: _env("ASR_API_URL"))
    asr_api_key: str = field(default_factory=lambda: _env("ASR_API_KEY"))
    asr_model: str = field(default_factory=lambda: _env("ASR_MODEL", "whisper-1"))

    # 反身迭代
    default_max_rounds: int = field(default_factory=lambda: _int("DEFAULT_MAX_ROUNDS", 3))
    output_language: str = field(default_factory=lambda: os.environ.get("OUTPUT_LANGUAGE", "简体中文"))

    # 严格分阶：第零阶判定为“缺席”的阶次不调用模型、直接标注“原文缺席”（第四阶的修订指令可推翻并补跑）。
    # 设为 0 则每一阶都分析（缺席的阶次仍会被明确标注，分析者自己的延伸与原文内容分栏呈现）
    strict_orders: bool = field(default_factory=lambda: _env("STRICT_ORDERS", "1") not in ("0", "false", "no"))
    # 同时运行的剖析任务数（多模型对比时会一次提交多个任务）。命令行后端（*_cli）每个服务商始终串行
    max_concurrent_jobs: int = field(default_factory=lambda: max(1, _int("MAX_CONCURRENT_JOBS", 2)))
    # 模型状态检测：响应超过该秒数即标记为“降级可用（响应慢）”；API 与订阅 CLI 分开设置
    health_slow_seconds: int = field(default_factory=lambda: _int("HEALTH_SLOW_SECONDS", 30))
    health_slow_seconds_cli: int = field(default_factory=lambda: _int("HEALTH_SLOW_SECONDS_CLI", 120))
    # PDF 导出引擎：auto = 装了 Playwright+Chromium 就在服务端生成，否则退回浏览器打印；
    # browser = 总是用浏览器“打印 → 另存为 PDF”；playwright = 只用服务端（不可用时报错）
    pdf_engine: str = field(default_factory=lambda: _env("PDF_ENGINE", "auto").lower())

    # —— “探索”书单 / 论文热榜（app/explore.py）——
    # NYT_API_KEY：纽约时报 Books API 密钥（可选，https://developer.nytimes.com 免费申请；未配置时只隐藏 NYT 书单）
    nyt_api_key: str = field(default_factory=lambda: _env("NYT_API_KEY"))
    # OPENALEX_API_KEY：OpenAlex 密钥（可选，免费申请；不填也能用，填了限额更高）
    openalex_api_key: str = field(default_factory=lambda: _env("OPENALEX_API_KEY"))
    # SEMANTIC_SCHOLAR_API_KEY：Semantic Scholar 密钥（可选，免费申请；不填也能用，填了可避免共享 IP 429 限流）
    semantic_scholar_api_key: str = field(default_factory=lambda: _env("SEMANTIC_SCHOLAR_API_KEY"))
    # 榜单缓存分钟数：同一榜单在此时间内只请求一次上游；上游失败时退回上次成功的结果
    explore_cache_minutes: int = field(default_factory=lambda: max(1, _int("EXPLORE_CACHE_MINUTES", 60)))

    data_dir: Path = field(default_factory=_default_data_dir)

    # —— 访问权限（见 app/auth.py）：访客 / 管理员，不开放注册、不用数据库 ——
    # 管理员账号之一：APP_USER / APP_PASSWORD（密码可写明文，或写 python -m app.users hash 生成的 scrypt 哈希）；
    # 其余管理员用 python -m app.users add 名字 添加（scrypt 哈希保存在 <DATA_DIR>/users.json）。
    # 一个管理员都没配置时，只有本机访问（127.0.0.1 / SSH 隧道）拥有管理权限。
    app_user: str = field(default_factory=lambda: os.environ.get("APP_USER", "admin"))
    app_password: str = field(default_factory=lambda: os.environ.get("APP_PASSWORD", ""))
    # 1 = 访客无需登录即可浏览“已完成且访客可见”的记录并导出；0 = 整站私有（必须登录）
    public_access: bool = field(default_factory=lambda: _env("PUBLIC_ACCESS", "1") not in ("0", "false", "no", "off"))
    # 是否向访客公开原文全文（原文标签页、JSON/HTML/PDF 导出时附带原文）。默认 0 = 不公开
    public_source_text: bool = field(default_factory=lambda: _env("PUBLIC_SOURCE_TEXT", "0") in ("1", "true", "yes", "on"))
    # 记录的默认可见性（记录上没有单独设置时）：public = 访客可见；private = 仅管理员可见
    default_visibility: str = field(
        default_factory=lambda: "private" if _env("DEFAULT_VISIBILITY", "public").lower() == "private" else "public")
    # 签名 Cookie 的密钥；留空 = 自动生成并保存在 <DATA_DIR>/secret.key
    secret_key: str = field(default_factory=lambda: _env("SECRET_KEY"))
    # 登录有效期（天）
    session_days: int = field(default_factory=lambda: max(1, _int("SESSION_DAYS", 14)))
    # 同一 IP 在 LOGIN_LOCK_MINUTES 分钟内登录失败达到 LOGIN_MAX_FAILURES 次，暂停登录直到窗口过去
    login_max_failures: int = field(default_factory=lambda: max(1, _int("LOGIN_MAX_FAILURES", 5)))
    login_lock_minutes: int = field(default_factory=lambda: max(1, _int("LOGIN_LOCK_MINUTES", 15)))
    # 访客使用服务端 PDF 排版的次数上限（每个 IP 每小时）；超过后网页自动改用浏览器打印。0 = 访客不能用服务端排版
    guest_pdf_per_hour: int = field(default_factory=lambda: max(0, _int("GUEST_PDF_PER_HOUR", 10)))
    # Cookie 的 Secure 属性：auto = HTTPS 访问时自动加上；1 = 总是；0 = 从不
    cookie_secure: str = field(default_factory=lambda: _env("COOKIE_SECURE", "auto").lower())
    # 只信任这些地址（反向代理）转发来的 X-Real-IP / X-Forwarded-For，用于识别访客真实 IP
    trusted_proxies: list[str] = field(default_factory=lambda: _list("TRUSTED_PROXIES") or ["127.0.0.1", "::1"])

    # —— 多服务商：前端可在已配置的服务商 / 模型之间切换 ——
    # LLM_PROVIDERS：在前端菜单中提供的服务商（逗号分隔，第一个为默认）。留空 = LLM_PROVIDER
    # 加上所有已填写 API 密钥的服务商（订阅 CLI 只有显式列出或设为 LLM_PROVIDER 时才会出现）。
    providers_env: list[str] = field(default_factory=lambda: [_normalize_provider(x) for x in _list("LLM_PROVIDERS")])
    # 各服务商的候选模型（<服务商>_MODELS；空 = 内置候选）。网页“设置”可在线修改（见 app/runtime.py）
    model_lists: dict[str, list[str]] = field(default_factory=lambda: {p: _list(env) for p, env in MODELS_ENV.items()})

    # ------------------------------------------------------------ 按服务商查询
    def label_for(self, p: str) -> str:
        return PROVIDER_LABELS.get(p, p)

    def api_key_for(self, p: str) -> str:
        return {"anthropic": self.anthropic_api_key, "openai": self.openai_api_key,
                "gemini": self.gemini_api_key, "openrouter": self.openrouter_api_key}.get(p, "")

    def model_for(self, p: str) -> str:
        """该服务商在 .env 中配置的默认模型；CLI 留空时为 "default"（= CLI 自己的默认模型）。"""
        if p in CLI_PROVIDERS:
            return getattr(self, f"{p}_model") or "default"
        return {"anthropic": self.anthropic_model, "openai": self.openai_model,
                "gemini": self.gemini_model, "openrouter": self.openrouter_model}.get(p, "fake")

    def models_for(self, p: str) -> list[str]:
        """前端下拉菜单中的候选模型：默认模型排第一，其后为 <服务商>_MODELS 或内置/实时探测候选。"""
        default = self.model_for(p)
        default = "" if default == "default" else default
        custom = list(self.model_lists.get(p) or [])
        if custom:
            choices = custom
        elif p == "openai" and "api.openai.com" not in self.openai_base_url:
            choices = []  # OpenAI 兼容服务（DeepSeek 等）没有通用候选，只列出配置的模型
        elif p == "agy_cli":
            live = discover_agy_models(self.agy_cli_path, keep_api_keys=self.cli_keep_api_keys)
            choices = ["", *live] if live else MODEL_CHOICES.get(p, [])
        else:
            choices = MODEL_CHOICES.get(p, [])
        out = [default]
        for m in choices:
            m = "" if m.lower() in ("default", "默认") else m
            if m not in out:
                out.append(m)
        return out

    def cli_path_for(self, p: str) -> str:
        return getattr(self, f"{p}_path") if p in CLI_PROVIDERS else ""

    def cli_resolved_for(self, p: str) -> str:
        """CLI 可执行文件的完整路径；找不到时为空串。"""
        if p not in CLI_PROVIDERS:
            return ""
        return shutil.which(os.path.expanduser(self.cli_path_for(p))) or ""

    def cli_missing_reason(self, p: str) -> str:
        """CLI 找不到时的具体原因：区分“没装 / 路径写错”和“装在别的用户家目录里、当前用户无权访问”。"""
        raw = os.path.expanduser(self.cli_path_for(p))
        env = f"{p.upper()}_PATH"
        user = run_user()
        head = f"找不到命令行工具 {self.cli_path_for(p)}（{self.label_for(p)}）"
        todo = "请先安装" if p in API_KEY_CLI_PROVIDERS else "请先安装并登录"
        if p in API_KEY_CLI_PROVIDERS:
            # 不依赖登录信息：装到所有用户都能执行的位置即可
            same_user = (f"{CLI_COMMANDS[p]} 用 API 密钥认证、不需要登录，但运行本程序的用户 {user} 必须能执行它："
                         f"请把它装到 /usr/local/bin 这类所有用户都能执行的位置，"
                         f"或用安装它的那个用户运行本服务（详见 DEPLOY_UBUNTU.md 第 5.5 节）")
        else:
            same_user = (f"订阅 CLI 必须由运行本程序的同一个用户安装并登录（登录信息在该用户的家目录里）："
                         f"请以 {user} 身份安装并登录 {CLI_COMMANDS[p]}，或用已登录 CLI 的用户运行本服务"
                         f"（systemd：sudo SVC_USER=该用户 bash deploy/install_ubuntu.sh，详见 DEPLOY_UBUNTU.md 第 5 步）")
        if os.sep in raw:
            try:
                st = os.stat(raw)
            except PermissionError:
                return f"{head}：本程序当前以用户 {user} 运行，无权访问该路径（它位于其他用户的家目录，如 /root）。{same_user}"
            except OSError:
                return f"{head}：该路径不存在。{todo}，或在 .env 中把 {env} 设为 `which {CLI_COMMANDS[p]}` 输出的绝对路径"
            if not os.access(raw, os.X_OK) or not os.path.isfile(raw):
                owner = _owner_name(st.st_uid)
                return f"{head}：文件存在但用户 {user} 无法执行（文件属于 {owner}）。{same_user}"
        return (f"{head}（当前运行用户 {user} 的 PATH 中没有）：{todo}，"
                f"或在 .env 中把 {env} 设为 `which {CLI_COMMANDS[p]}` 输出的绝对路径")

    def config_error_for(self, p: str) -> str:
        """该服务商配置有问题时返回中文说明，正常返回空串。"""
        if p not in PROVIDERS:
            return (f"LLM_PROVIDER={p} 无效，可选：anthropic / openai / gemini / openrouter / "
                    "claude_cli / codex_cli / agy_cli / gemini_cli / gemini_api_cli / fake")
        if p == "fake":
            return ""
        if p in CLI_PROVIDERS:
            if not self.cli_resolved_for(p):
                return self.cli_missing_reason(p)
            return ""
        if p == "openai" and self.openai_key_optional:
            return ""
        if not self.api_key_for(p):
            return f"服务端未配置 {KEY_ENV[p]}（{self.label_for(p)}）"
        return ""

    @property
    def enabled_providers(self) -> list[str]:
        """前端可选择的服务商列表，第一个为默认。"""
        if self.providers_env:
            out = [p for p in self.providers_env if p in PROVIDERS]
        else:
            out = [p for p in ("anthropic", "openai", "gemini", "openrouter") if self.api_key_for(p)]
        if self.provider in out:
            out.remove(self.provider)
        out.insert(0, self.provider)  # 默认服务商总在第一位
        return out or [self.provider]

    def provider_info(self, p: str) -> dict:
        return {
            "id": p, "label": self.label_for(p), "cli": p in CLI_PROVIDERS,
            # 计费方式：subscription = 订阅登录的 CLI；api_key = 其余（含用 API 密钥的 gemini-api）
            "billing": "subscription" if p in SUBSCRIPTION_CLI_PROVIDERS else "api_key",
            "ready": not self.config_error_for(p), "error": self.config_error_for(p),
            "default_model": self.model_for(p), "models": self.models_for(p),
            "api_mode": self.openai_mode if p == "openai" else "",
        }

    # ------------------------------------------------------------ 默认服务商（兼容旧接口）
    @property
    def provider_label(self) -> str:
        return self.label_for(self.provider)

    @property
    def key_env(self) -> str:
        return KEY_ENV.get(self.provider, "")

    @property
    def api_key(self) -> str:
        return self.api_key_for(self.provider)

    @property
    def model(self) -> str:
        return self.model_for(self.provider)

    @property
    def is_cli(self) -> bool:
        return self.provider in CLI_PROVIDERS

    @property
    def cli_path(self) -> str:
        return self.cli_path_for(self.provider)

    @property
    def cli_resolved(self) -> str:
        return self.cli_resolved_for(self.provider)

    @property
    def openai_mode(self) -> str:
        """实际使用的 OpenAI 接口形态：responses 或 chat。"""
        if self.openai_api_mode in ("responses", "chat"):
            return self.openai_api_mode
        return "responses" if "api.openai.com" in self.openai_base_url else "chat"

    @property
    def openai_key_optional(self) -> bool:
        """本地 OpenAI 兼容服务（如 Ollama、vLLM）通常不需要密钥。"""
        return any(h in self.openai_base_url for h in ("localhost", "127.0.0.1", "0.0.0.0", "[::1]"))

    @property
    def config_error(self) -> str:
        return self.config_error_for(self.provider)

    @property
    def llm_ready(self) -> bool:
        return not self.config_error


settings = Settings()
settings.data_dir.mkdir(parents=True, exist_ok=True)

# 叠加管理员在网页“设置”中保存的运行参数（<DATA_DIR>/settings.json，白名单，见 app/runtime.py）
from . import runtime as _runtime  # noqa: E402

_runtime.apply(settings)
