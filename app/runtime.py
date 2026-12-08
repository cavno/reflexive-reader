"""网页“设置”：管理员可以在线修改的运行参数（白名单），保存后立即生效、无需重启。

- 保存在 <DATA_DIR>/settings.json（权限 600），叠加在 .env 之上：网页里改过的项以网页为准，
  “恢复 .env 值”即删除该项。它和剖析记录一样放在数据目录里，换新版本代码包不受影响。
- 只开放“改错了也只是效果不好、不会造成安全问题”的参数：默认服务商与模型、候选模型、推理强度、
  反身轮数、输出语言、严格分阶、长文分块、输出上限、超时、模型状态阈值、访客权限、PDF 引擎。
- 刻意不开放（只能改 .env 并重启）：
  · API 密钥：一次配置、很少变动；放进网页意味着管理员登录一旦被盗，密钥就可能被替换或套取；
  · 接口地址 *_BASE_URL：改成别人的地址，密钥就会随请求一起发过去；
  · CLI 可执行文件路径 / 追加参数 / 工作目录：等于允许从网页在服务器上执行任意命令；
  · 数据目录、签名密钥、管理员账号、Cookie / 反向代理、上传上限（需与 Nginx 同步）、并发数（启动时确定）。
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from .config import CLI_PROVIDERS, MODEL_CHOICES, MODELS_ENV, PROVIDERS, _normalize_provider, discover_agy_models

PATH: Path | None = None          # 测试可替换；默认 <DATA_DIR>/settings.json
SECRETS_PATH: Path | None = None  # 测试可替换；默认 <DATA_DIR>/secrets.json（权限 600，仅写不回传明文）
COOKIES_PATH: Path | None = None  # 测试可替换；默认 <DATA_DIR>/media-cookies.txt（权限 600，仅写不回传明文）
_lock = threading.RLock()
_BASE: dict[str, object] = {}      # 启动时来自 .env / 默认值的取值，用于“恢复 .env 值”
_OVERRIDES: dict[str, object] = {}  # 当前生效的网页设置
_META: dict[str, object] = {}
# 允许通过管理员弹窗配置、保存后立即生效的只写密钥（绝不出现在 settings.json 或任何接口明文响应中；
# 同时接口地址 *_BASE_URL 保持 .env 只读，彻底杜绝通过改写上游地址套取已有密钥的隐患）
SECRET_KEYS: dict[str, str] = {
    "GEMINI_API_KEY": "gemini_api_key",
    "OPENAI_API_KEY": "openai_api_key",
    "ANTHROPIC_API_KEY": "anthropic_api_key",
    "OPENROUTER_API_KEY": "openrouter_api_key",
    "ASR_API_KEY": "asr_api_key",
    "NYT_API_KEY": "nyt_api_key",
    "OPENALEX_API_KEY": "openalex_api_key",
    "SEMANTIC_SCHOLAR_API_KEY": "semantic_scholar_api_key",
}
_SECRET_BASE: dict[str, str] = {}
_SECRET_OVERRIDES: dict[str, str] = {}
_SECRET_META: dict[str, dict] = {}

MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/@+\-]{0,99}$")  # 不允许以 - 开头（避免被 CLI 当成参数）


@dataclass(frozen=True)
class Field:
    key: str            # 环境变量名，也是 settings.json 中的键
    attr: str           # settings 属性；"model_lists:gemini" 表示 settings.model_lists["gemini"]
    kind: str           # bool / int / choice / text / model / models / providers / provider
    group: str
    label: str
    help: str = ""
    lo: int = 0
    hi: int = 0
    choices: tuple = ()
    cli: bool = False   # CLI 的模型可以留空（= CLI 自己的默认模型）


_MODEL_ATTR = {"anthropic": "anthropic_model", "openai": "openai_model", "gemini": "gemini_model",
               "openrouter": "openrouter_model", "claude_cli": "claude_cli_model", "codex_cli": "codex_cli_model",
               "agy_cli": "agy_cli_model", "gemini_cli": "gemini_cli_model",
               "gemini_api_cli": "gemini_api_cli_model"}
_MODEL_ENV = {"anthropic": "ANTHROPIC_MODEL", "openai": "OPENAI_MODEL", "gemini": "GEMINI_MODEL",
              "openrouter": "OPENROUTER_MODEL", "claude_cli": "CLAUDE_CLI_MODEL", "codex_cli": "CODEX_CLI_MODEL",
              "agy_cli": "AGY_CLI_MODEL", "gemini_cli": "GEMINI_CLI_MODEL",
              "gemini_api_cli": "GEMINI_API_CLI_MODEL"}
_PNAME = {"anthropic": "Claude", "openai": "OpenAI / 兼容", "gemini": "Gemini", "openrouter": "OpenRouter",
          "claude_cli": "Claude Code", "codex_cli": "Codex CLI", "agy_cli": "Antigravity CLI", "gemini_cli": "Gemini CLI",
          "gemini_api_cli": "Gemini API CLI"}

G_MODEL, G_LIST, G_REASON, G_RUN, G_GUEST = "默认服务商与模型", "候选模型（下拉菜单）", "推理强度", "剖析参数", "访客与导出"

FIELDS: list[Field] = [
    Field("LLM_PROVIDER", "provider", "provider", G_MODEL, "默认服务商",
          "新建剖析时默认选中的服务商。服务商本身（密钥 / CLI 登录）仍需在 .env 中配置好，否则会显示“未就绪”。"),
    Field("LLM_PROVIDERS", "providers_env", "providers", G_MODEL, "菜单中可选的服务商",
          "留空 = 自动列出已填密钥的 API 服务商；命令行后端（claude_cli、gemini_api_cli 等）要写进来才会出现在菜单里。"),
    *[Field(_MODEL_ENV[p], _MODEL_ATTR[p], "model", G_MODEL, f"{_PNAME[p]} 默认模型",
            "留空 = 使用该 CLI 自己的默认模型。" if p in CLI_PROVIDERS else "", cli=p in CLI_PROVIDERS)
      for p in _MODEL_ATTR],
    *[Field(MODELS_ENV[p], f"model_lists:{p}", "models", G_LIST, f"{_PNAME[p]} 候选模型",
            ("下拉菜单里的候选（默认模型总在第一位）；留空 = 自动读取 `agy models` 实时可用清单（失败回退内置最新列表）。写 default 表示 CLI 默认模型。"
             if p == "agy_cli" else
             "下拉菜单里的候选（默认模型总在第一位）；留空 = 内置的常见型号。" + ("写 default 表示 CLI 默认模型。" if p in CLI_PROVIDERS else "")))
      for p in _MODEL_ATTR],
    Field("OPENAI_REASONING_EFFORT", "openai_reasoning_effort", "choice", G_REASON, "OpenAI 推理强度",
          "留空 = 模型默认。", choices=("", "none", "low", "medium", "high")),
    Field("GEMINI_THINKING_LEVEL", "gemini_thinking_level", "choice", G_REASON, "Gemini 思考深度",
          "留空 = 模型默认。对 gemini（直连）与 gemini_api_cli 都生效。", choices=("", "LOW", "MEDIUM", "HIGH")),
    Field("OPENROUTER_REASONING_EFFORT", "openrouter_reasoning_effort", "choice", G_REASON, "OpenRouter 推理强度",
          "Claude 系列建议留空。", choices=("", "minimal", "low", "medium", "high")),
    Field("DEFAULT_MAX_ROUNDS", "default_max_rounds", "int", G_RUN, "反身审计轮数上限（默认）", "1~6，表单里可逐次调整。", 1, 6),
    Field("OUTPUT_LANGUAGE", "output_language", "text", G_RUN, "输出语言", "如 简体中文 / English。"),
    Field("STRICT_ORDERS", "strict_orders", "bool", G_RUN, "严格分阶（默认开启）", "原文缺席的阶次直接标注、不调用模型。"),
    Field("MAX_DIRECT_CHARS", "max_direct_chars", "int", G_RUN, "整篇直读字符上限（旧兼容）",
          "保留默认值 240000 时以 Token 上限为准；调小则会强制收紧直读上限。", 5000, 2_000_000),
    Field("MAX_DIRECT_TOKENS", "max_direct_tokens", "int", G_RUN, "整篇直读 Token 上限（API/无状态）",
          "按中英文混合真实 Token 估算（默认 240000 tokens ≈ 25 万中文或 85 万英文字符）；超出才进入超窗模式。", 5000, 1_600_000),
    Field("CHUNK_CHARS", "chunk_chars", "int", G_RUN, "分块大小（字符）", "", 2000, 500_000),
    Field("ULTRA_LONG_MODE", "ultra_long_mode", "choice", G_RUN, "超 1M 窗口超长文剖析模式",
          "auto = 优先分卷无损直读+原文按需回查（支持无损会话的 CLI）；volumes = 强制分卷无损；retrieval = 分块摘要+主动原文回查；digest = 传统分块摘要。",
          choices=("auto", "volumes", "retrieval", "digest")),
    Field("EVIDENCE_RETRIEVAL", "evidence_retrieval", "bool", G_RUN, "超窗原文按需回查核验",
          "默认开启：超窗口剖析各阶与超长文逐章改写时，自动从本地 100% 原文索引调取原始 verbatim 段落核验，消除二手摘要盲区。"),
    Field("REWRITE_MAX_CHARS", "rewrite_max_chars", "int", G_RUN, "深度改写体量上限（等效中文字符/Token）",
          "深度改写仅针对论文/文章类文本（书籍/教材/小说/EPUB 自动排除）；英文按真实 Token 换算（默认 80000 ≈ 28 万英文字符，学术论文放宽至 120000 ≈ 42 万英文字符）。", 5_000, 300_000),
    Field("MAX_OUTPUT_TOKENS", "max_output_tokens", "int", G_RUN, "单次输出上限（tokens）", "Claude 与 Chat 兼容接口。", 1000, 200_000),
    Field("REASONING_MAX_OUTPUT_TOKENS", "reasoning_output_tokens", "int", G_RUN, "推理模型输出上限（tokens）",
          "OpenAI 官方与 Gemini，“思考”也计入。", 1000, 200_000),
    Field("REQUEST_TIMEOUT", "request_timeout", "int", G_RUN, "API 单次请求超时（秒）", "", 30, 7200),
    Field("CLI_TIMEOUT", "cli_timeout", "int", G_RUN, "CLI 单次调用超时（秒）", "长书建议 1800。", 60, 14400),
    Field("AGY_MAX_INPUT_BYTES", "agy_max_input_bytes", "int", G_RUN, "Antigravity CLI 单条消息字节上限",
          "agy 单条 stream-json 消息存在 128 KiB 截断上限，默认 100000 字节确保每段流式消息绝不被截断。", 32_000, 500_000),
    Field("AGY_SESSION_MODE", "agy_session_mode", "bool", G_RUN, "Antigravity 无损全量流式会话",
          "默认开启：通过多行 stream-json 与 --resume 整书无损灌入并跨阶复用上下文（零摘要、零语义压缩、高 KV 缓存命中）。"),
    Field("AGY_SESSION_MAX_TOKENS", "agy_session_max_tokens", "int", G_RUN, "Antigravity 无损会话整书上限（Token）",
          "按中英文混合真实 Token 估算（默认 380000 tokens ≈ 40 万中文或 135–145 万英文字符，适配 Antigravity 512K 窗口并留足五阶余量；若平台放宽至 1M/2M 可自行调大）；超出自动进入分卷无损模式。", 50_000, 1_600_000),
    Field("AGY_SESSION_MAX_CHARS", "agy_session_max_chars", "int", G_RUN, "Antigravity 无损会话字符上限（旧兼容）",
          "保持默认 550000 时以 Token 上限为准；显式调小可作为保守字符护栏。", 50_000, 3_000_000),
    Field("CODEX_SESSION_MODE", "codex_session_mode", "bool", G_RUN, "Codex CLI 无损全量持久会话",
          "默认开启：通过 codex exec --json 与 codex exec resume 整书无损灌入并跨阶复用持久线程（零摘要、零语义压缩、高 KV 缓存命中）。"),
    Field("CODEX_SESSION_MAX_TOKENS", "codex_session_max_tokens", "int", G_RUN, "Codex 无损会话整书上限（Token）",
          "按中英文混合真实 Token 估算（默认 380000 tokens ≈ 40 万中文或 125–140 万英文字符，避免触发内部压缩）；超出自动进入分卷无损模式。", 50_000, 1_200_000),
    Field("CODEX_SESSION_MAX_CHARS", "codex_session_max_chars", "int", G_RUN, "Codex 无损会话字符上限（旧兼容）",
          "保持默认 450000 时以 Token 上限为准；显式调小可作为保守字符护栏。", 50_000, 3_000_000),
    Field("CLI_MAX_INPUT_BYTES", "cli_max_input_bytes", "int", G_RUN, "其他 CLI 单次输入字节上限",
          "Claude / Gemini CLI（以及关闭会话模式时的 Codex）的单次安全输入体积（UTF-8 字节），超出时自动语义压缩。", 64_000, 2_000_000),
    Field("CLI_CALL_COOLDOWN", "cli_call_cooldown", "int", G_RUN, "订阅 CLI 重型调用冷却（秒）",
          "连续剖析长书时在重型调用之间自动短暂冷却，减少触发限流；遇临时限流会自动拉长。0 = 关闭。", 0, 120),
    Field("HEALTH_SLOW_SECONDS", "health_slow_seconds", "int", G_RUN, "模型状态“响应慢”阈值（秒，API）", "", 1, 600),
    Field("HEALTH_SLOW_SECONDS_CLI", "health_slow_seconds_cli", "int", G_RUN, "模型状态“响应慢”阈值（秒，CLI）", "", 1, 3600),
    Field("MEDIA_TRANSCRIBE_MODEL", "media_transcribe_model", "model", G_RUN, "音视频转写模型（Gemini）",
          "用于 YouTube 网址直读与播客/音视频转写；留空自动选择（推荐 gemini-4-hydrogen 或 gemini-3.8-flash）。", cli=True),
    Field("MEDIA_MAX_DOWNLOAD_MB", "media_max_download_mb", "int", G_RUN, "音视频抓取下载上限（MB）",
          "当播客/视频无原生字幕需下载音轨送云端转写时的体积上限（默认 120 MB）。", 10, 500),
    Field("MEDIA_TIMEOUT", "media_timeout", "int", G_RUN, "音视频解析与转写超时（秒）",
          "长访谈视频或播客转写耗时较长，默认 600 秒。", 30, 1800),
    Field("ASR_MODEL", "asr_model", "model", G_RUN, "备用语音转写模型（OpenAI 兼容 ASR）",
          "未配置 Gemini 时使用 OPENAI_API_KEY 或 ASR_API_KEY 调用的转写模型（默认 whisper-1 / gpt-4o-mini-transcribe）。", cli=True),
    Field("OPENAI_API_MODE", "openai_api_mode", "choice", G_RUN, "OpenAI 接口形态",
          "auto = 官方地址自动用 Responses API、第三方兼容接口用 Chat Completions；也可手动固定。",
          choices=("auto", "responses", "chat")),
    Field("CLI_KEEP_API_KEYS", "cli_keep_api_keys", "bool", G_RUN, "订阅 CLI 子进程保留 API 密钥",
          "默认关闭（确保 claude_cli / codex_cli / agy_cli 走付费订阅登录而非 API 计费）；gemini_api_cli 不受此项影响。"),
    Field("MAX_UPLOAD_MB", "max_upload_mb", "int", G_RUN, "单文件上传上限（MB）",
          "对新建剖析上传生效（10~500 MB）；如前面有 Nginx 反代需确保 client_max_body_size 不低于此值。", 10, 500),
    Field("MAX_IMPORT_MB", "max_import_mb", "int", G_RUN, "资料库备份导入上限（MB）",
          "对资料库 ZIP / JSON 批量导入生效（50~2048 MB）。", 50, 2048),
    Field("PUBLIC_ACCESS", "public_access", "bool", G_GUEST, "允许访客浏览",
          "关闭 = 整站私有，未登录只能看到登录页。"),
    Field("PUBLIC_SOURCE_TEXT", "public_source_text", "bool", G_GUEST, "向访客公开原文", "原文标签页、导出时附带原文。"),
    Field("DEFAULT_VISIBILITY", "default_visibility", "choice", G_GUEST, "记录默认可见性",
          "没单独设置过的记录：public = 访客可见，private = 仅管理员。", choices=("public", "private")),
    Field("GUEST_PDF_PER_HOUR", "guest_pdf_per_hour", "int", G_GUEST, "访客服务端 PDF（每 IP 每小时）",
          "0 = 访客只能用浏览器打印。", 0, 1000),
    Field("PDF_ENGINE", "pdf_engine", "choice", G_GUEST, "PDF 导出引擎",
          "auto = 装了 Chromium 就服务端排版；browser = 总是浏览器打印；playwright = 只用服务端。",
          choices=("auto", "browser", "playwright")),
]
BY_KEY = {f.key: f for f in FIELDS}
_PROV_OF = {**{v: k for k, v in _MODEL_ENV.items()}, **{MODELS_ENV[p]: p for p in _MODEL_ATTR}}


class SettingsError(ValueError):
    pass


def path() -> Path:
    if PATH is not None:
        return PATH
    from .config import settings
    return settings.data_dir / "settings.json"


# ---------------------------------------------------------------- 读写 settings 属性
def _get(s, attr: str):
    if attr.startswith("model_lists:"):
        return list(s.model_lists.get(attr.split(":", 1)[1]) or [])
    v = getattr(s, attr)
    return list(v) if isinstance(v, list) else v


def _set(s, attr: str, value) -> None:
    if attr.startswith("model_lists:"):
        lists = dict(s.model_lists)
        lists[attr.split(":", 1)[1]] = list(value)
        s.model_lists = lists  # 整体替换，读的一方不会看到“改了一半”的字典
    else:
        setattr(s, attr, value)


def _items(value) -> list[str]:
    if isinstance(value, str):
        value = value.replace("，", ",").split(",")
    if not isinstance(value, (list, tuple)):
        raise SettingsError("应为列表或逗号分隔的文字")
    out: list[str] = []
    for x in value:
        x = str(x).strip()
        if x and x not in out:
            out.append(x)
    return out


def validate(f: Field, value):
    """把网页提交的值规整为 settings 属性的类型；不合法时抛 SettingsError（中文说明）。"""
    k = f.kind
    if k == "bool":
        if isinstance(value, bool):
            return value
        s = str(value).strip().lower()
        if s in ("1", "true", "yes", "on"):
            return True
        if s in ("0", "false", "no", "off", ""):
            return False
        raise SettingsError("应为开 / 关")
    if k == "int":
        try:
            n = int(str(value).strip())
        except ValueError:
            raise SettingsError("应为整数") from None
        if not f.lo <= n <= f.hi:
            raise SettingsError(f"应在 {f.lo} ~ {f.hi} 之间")
        return n
    if k == "choice":
        s = str(value or "").strip()
        for c in f.choices:
            if s.lower() == c.lower():
                return c
        raise SettingsError("可选：" + " / ".join(c or "（留空）" for c in f.choices))
    if k == "text":
        s = str(value or "").strip()
        if not 1 <= len(s) <= 40 or any(ord(ch) < 32 for ch in s):
            raise SettingsError("应为 1~40 个字符")
        return s
    if k == "model":
        s = str(value or "").strip()
        if s.lower() in ("default", "默认") and f.cli:
            s = ""
        if not s and f.cli:
            return ""
        if not MODEL_RE.match(s):
            raise SettingsError("模型名只能包含字母、数字和 . _ : / @ + -，且不能以 - 开头")
        return s
    if k == "models":
        items = _items(value)
        if len(items) > 30:
            raise SettingsError("最多 30 个候选")
        for m in items:
            if m.lower() != "default" and not MODEL_RE.match(m):
                raise SettingsError(f"模型名不合法：{m}")
        return items
    if k == "provider":
        p = _normalize_provider(str(value or ""))
        if p not in PROVIDERS:
            raise SettingsError("可选：" + " / ".join(PROVIDERS))
        return p
    if k == "providers":
        items = [_normalize_provider(x) for x in _items(value)]
        bad = [x for x in items if x not in PROVIDERS]
        if bad:
            raise SettingsError(f"未知服务商：{', '.join(bad)}")
        return list(dict.fromkeys(items))[:12]
    raise SettingsError("未知类型")


# ---------------------------------------------------------------- 加载 / 保存
def _read_file() -> dict:
    try:
        raw = json.loads(path().read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_file(data: dict) -> None:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    tmp.replace(p)


def secrets_path() -> Path:
    if SECRETS_PATH is not None:
        return SECRETS_PATH
    from .config import settings
    return settings.data_dir / "secrets.json"


def mask_secret(val: str | None) -> str:
    """返回脱敏后的密钥预览（绝不暴露明文）。"""
    s = str(val or "").strip()
    if not s:
        return ""
    if len(s) >= 10:
        return f"{s[:4]}••••{s[-4:]}"
    return "••••"


def _read_secrets_file() -> dict:
    try:
        raw = json.loads(secrets_path().read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_secrets_file(data: dict) -> None:
    p = secrets_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    tmp.replace(p)


def apply_secrets(s) -> None:
    """启动时叠加 <DATA_DIR>/secrets.json 中管理员通过弹窗保存的只写密钥。"""
    with _lock:
        for key, attr in SECRET_KEYS.items():
            _SECRET_BASE.setdefault(key, str(getattr(s, attr, "") or "").strip())
        data = _read_secrets_file()
        _SECRET_OVERRIDES.clear()
        _SECRET_META.clear()
        vals = data.get("values") if isinstance(data.get("values"), dict) else {}
        metas = data.get("meta") if isinstance(data.get("meta"), dict) else {}
        for key, attr in SECRET_KEYS.items():
            raw_v = vals.get(key)
            if isinstance(raw_v, str) and raw_v.strip():
                clean = raw_v.strip()
                _SECRET_OVERRIDES[key] = clean
                setattr(s, attr, clean)
                if isinstance(metas.get(key), dict):
                    _SECRET_META[key] = dict(metas[key])
            else:
                setattr(s, attr, _SECRET_BASE.get(key, ""))


def update_secret(s, key: str, value: str | None, user: str = "") -> dict:
    """保存或清除只写密钥，写入 <DATA_DIR>/secrets.json（0600）并立即在内存中生效、无需重启。"""
    with _lock:
        if key not in SECRET_KEYS:
            raise SettingsError(f"{key} 不支持在网页弹窗修改。")
        attr = SECRET_KEYS[key]
        _SECRET_BASE.setdefault(key, str(getattr(s, attr, "") or "").strip())
        new_vals = dict(_SECRET_OVERRIDES)
        new_meta = {k: dict(v) for k, v in _SECRET_META.items()}

        if value is None or not str(value).strip():
            new_vals.pop(key, None)
            new_meta.pop(key, None)
            setattr(s, attr, _SECRET_BASE.get(key, ""))
        else:
            clean = str(value).strip().strip('"').strip("'")
            if any(ch.isspace() or ord(ch) < 32 for ch in clean):
                raise SettingsError("密钥不能包含空格、换行或控制字符，请检查是否粘贴了多余内容。")
            if not (10 <= len(clean) <= 256):
                raise SettingsError("密钥长度异常（应为 10~256 个字符），请检查是否完整复制。")
            new_vals[key] = clean
            new_meta[key] = {"updated_at": round(time.time(), 3), "updated_by": user}
            setattr(s, attr, clean)

        _write_secrets_file({"version": 1, "values": new_vals, "meta": new_meta})
        _SECRET_OVERRIDES.clear()
        _SECRET_OVERRIDES.update(new_vals)
        _SECRET_META.clear()
        _SECRET_META.update(new_meta)
        return describe_secrets(s)[key]


def describe_secrets(s) -> dict:
    """返回只写密钥的状态与脱敏预览，绝不返回任何明文。"""
    with _lock:
        out: dict[str, dict] = {}
        for key, attr in SECRET_KEYS.items():
            cur = str(getattr(s, attr, "") or "").strip()
            base = _SECRET_BASE.get(key, "")
            in_web = key in _SECRET_OVERRIDES and bool(_SECRET_OVERRIDES[key])
            source = "web" if in_web else ("env" if cur else "unset")
            meta = _SECRET_META.get(key) or {}
            out[key] = {
                "key": key,
                "set": bool(cur),
                "masked": mask_secret(cur),
                "source": source,
                "has_env": bool(base),
                "updated_at": meta.get("updated_at") if in_web else None,
                "updated_by": meta.get("updated_by") if in_web else None,
            }
        return out


_ALLOWED_COOKIE_HINT_DOMAINS = {
    "bilibili.com": ".bilibili.com",
    ".bilibili.com": ".bilibili.com",
    "youtube.com": ".youtube.com",
    ".youtube.com": ".youtube.com",
}


def cookies_path() -> Path:
    if COOKIES_PATH is not None:
        return COOKIES_PATH
    from .config import settings
    return settings.data_dir / "media-cookies.txt"


def effective_cookies_file(s) -> Path | None:
    """返回当前生效的媒体站点 cookies.txt 路径（网页只写文件优先于 .env YTDLP_COOKIES_FILE）。"""
    wp = cookies_path()
    try:
        if wp.is_file() and wp.stat().st_size > 0:
            return wp
    except OSError:
        pass
    env_raw = str(getattr(s, "ytdlp_cookies_file", "") or "").strip()
    if env_raw:
        ep = Path(os.path.expanduser(env_raw))
        try:
            if ep.is_file() and ep.stat().st_size > 0:
                return ep
        except OSError:
            pass
    return None


def _parse_netscape_lines(text: str) -> list[tuple[str, str, str, str, str, str, str]]:
    rows: list[tuple[str, str, str, str, str, str, str]] = []
    for raw_ln in (text or "").replace("\r\n", "\n").replace("\r", "\n").splitlines():
        ln = raw_ln.strip()
        if not ln:
            continue
        http_only = ln.startswith("#HttpOnly_")
        if ln.startswith("#") and not http_only:
            continue
        body = ln[len("#HttpOnly_"):] if http_only else ln
        parts = body.split("\t")
        if len(parts) < 7:
            continue
        dom = parts[0].strip()
        name = parts[5].strip()
        val = parts[6].strip()
        if (
            not dom
            or not name
            or dom.startswith("#")
            or any(ch.isspace() or ord(ch) < 32 for ch in dom)
            or any(ch.isspace() or ord(ch) < 32 for ch in name)
            or any(ord(ch) < 32 for ch in val)
        ):
            continue
        dom_out = f"#HttpOnly_{dom}" if http_only else dom
        rows.append((dom_out, parts[1].strip() or "TRUE", parts[2].strip() or "/",
                     parts[3].strip() or "TRUE", parts[4].strip() or "0", name, val))
    return rows


def _root_domain_of(raw_dom: str) -> str:
    d = raw_dom.removeprefix("#HttpOnly_").lstrip(".").lower()
    parts = [p for p in d.split(".") if p]
    if len(parts) >= 2:
        return ".".join(parts[-2:])
    return d


def _normalize_cookies_input(raw_text: str, domain_hint: str = "") -> list[tuple[str, str, str, str, str, str, str]]:
    if len(raw_text.encode("utf-8")) > 512 * 1024:
        raise SettingsError("Cookies 文件超过 512 KB 上限，请仅导出所需站点（如 B 站 / YouTube）。")
    rows = _parse_netscape_lines(raw_text)
    if rows:
        return rows

    # 兼容直接粘贴浏览器 DevTools 中的 Cookie 请求头（如 `SESSDATA=...; bili_jct=...; buvid3=...`）
    flat = " ".join((raw_text or "").splitlines()).strip()
    if flat.lower().startswith("cookie:"):
        flat = flat[7:].strip()
    pairs: list[tuple[str, str]] = []
    for seg in flat.split(";"):
        seg = seg.strip()
        if "=" not in seg:
            continue
        k, _, v = seg.partition("=")
        k, v = k.strip(), v.strip()
        if k and v and not any(ch.isspace() or ord(ch) < 32 for ch in k) and not any(ord(ch) < 32 for ch in v):
            pairs.append((k, v))
    if not pairs:
        raise SettingsError("未识别到有效的 Cookie 条目：请上传标准 Netscape cookies.txt，或粘贴 `SESSDATA=...; buvid3=...` 格式字符串。")

    hint = _ALLOWED_COOKIE_HINT_DOMAINS.get((domain_hint or "").strip().lower(), "")
    names = {k for k, _ in pairs}
    if not hint:
        if names & {"SESSDATA", "bili_jct", "buvid3", "buvid4", "DedeUserID", "b_nut"}:
            hint = ".bilibili.com"
        elif names & {"SAPISID", "__Secure-3PSID", "LOGIN_INFO", "VISITOR_INFO1_LIVE", "YSC"}:
            hint = ".youtube.com"
        else:
            raise SettingsError("未能自动识别这些 Cookie 所属站点：请在弹窗中选择目标站点（B 站 / YouTube），或上传标准 Netscape cookies.txt。")

    exp = str(int(time.time()) + 180 * 86400)
    return [(hint, "TRUE", "/", "TRUE", exp, k, v) for k, v in pairs]


def describe_media_cookies(s) -> dict:
    """返回媒体站点 Cookies 的脱敏摘要（仅域名与条数，绝不回传任何 Cookie 值）。"""
    with _lock:
        wp = cookies_path()
        env_raw = str(getattr(s, "ytdlp_cookies_file", "") or "").strip()
        has_env = bool(env_raw and Path(os.path.expanduser(env_raw)).is_file())
        source = "unset"
        target: Path | None = None
        updated_at: float | None = None
        if wp.is_file() and wp.stat().st_size > 0:
            source = "web"
            target = wp
            try:
                updated_at = round(wp.stat().st_mtime, 3)
            except OSError:
                pass
        elif has_env:
            source = "env"
            target = Path(os.path.expanduser(env_raw))

        domains: list[str] = []
        count = 0
        if target is not None:
            try:
                rows = _parse_netscape_lines(target.read_text(encoding="utf-8", errors="replace"))
                count = len(rows)
                seen: set[str] = set()
                for r in rows:
                    rd = _root_domain_of(r[0])
                    if rd and rd not in seen:
                        seen.add(rd)
                        domains.append(rd)
            except OSError:
                pass
        return {
            "set": count > 0,
            "source": source if count > 0 else "unset",
            "domains": domains[:12],
            "count": count,
            "has_env": has_env,
            "updated_at": updated_at if source == "web" and count > 0 else None,
        }


def update_media_cookies(
    s,
    raw_text: str | None,
    *,
    domain_hint: str = "",
    merge: bool = True,
    user: str = "",
) -> dict:
    """管理员弹窗保存或清除媒体站点 Cookies（固定写入 <DATA_DIR>/media-cookies.txt，0600，绝不回传明文）。"""
    with _lock:
        wp = cookies_path()
        if raw_text is None or not str(raw_text).strip():
            wp.unlink(missing_ok=True)
            return describe_media_cookies(s)

        new_rows = _normalize_cookies_input(raw_text, domain_hint=domain_hint)
        merged_map: dict[tuple[str, str, str], tuple[str, str, str, str, str, str, str]] = {}
        if merge and wp.is_file():
            try:
                for r in _parse_netscape_lines(wp.read_text(encoding="utf-8", errors="replace")):
                    merged_map[(r[0].removeprefix("#HttpOnly_").lower(), r[2], r[5])] = r
            except OSError:
                pass
        for r in new_rows:
            merged_map[(r[0].removeprefix("#HttpOnly_").lower(), r[2], r[5])] = r

        lines = ["# Netscape HTTP Cookie File", "# Managed via Reflexive Reader admin write-only modal"]
        lines.extend("\t".join(r) for r in merged_map.values())
        wp.parent.mkdir(parents=True, exist_ok=True)
        tmp = wp.with_suffix(".tmp")
        tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(wp)
        return describe_media_cookies(s)


def apply(s) -> list[str]:
    """启动时调用：记下 .env / 默认值，再叠加 settings.json 与 secrets.json 中合法的项。返回被忽略的键。"""
    with _lock:
        for f in FIELDS:
            _BASE.setdefault(f.key, _get(s, f.attr))
        data = _read_file()
        _META.clear()
        _META.update({k: data.get(k) for k in ("updated_at", "updated_by")})
        _OVERRIDES.clear()
        ignored = []
        for key, value in (data.get("values") or {}).items():
            f = BY_KEY.get(key)
            try:
                if not f:
                    raise SettingsError("不支持")
                v = validate(f, value)
            except SettingsError:
                ignored.append(key)
                continue
            _OVERRIDES[key] = v
            _set(s, f.attr, v)
        apply_secrets(s)
        return ignored


def update(s, changes: dict, user: str = "") -> list[str]:
    """changes：{键: 新值}；值为 None 表示“恢复 .env 值”。先全部校验，全部合法才写入并生效。返回实际改动的键。"""
    with _lock:
        for f in FIELDS:
            _BASE.setdefault(f.key, _get(s, f.attr))
        staged: dict[str, object] = {}
        errors = []
        for key, value in (changes or {}).items():
            f = BY_KEY.get(key)
            if not f:
                errors.append(f"{key}：不能在网页上修改（只能改 .env 并重启）")
                continue
            if value is None:
                staged[key] = None
                continue
            try:
                staged[key] = validate(f, value)
            except SettingsError as exc:
                errors.append(f"{f.label}（{key}）：{exc}")
        if errors:
            raise SettingsError("；".join(errors))
        changed = []
        new = dict(_OVERRIDES)
        for key, v in staged.items():
            f = BY_KEY[key]
            if v is None or v == _BASE.get(key):
                if key in new or _get(s, f.attr) != _BASE.get(key):
                    changed.append(key)
                new.pop(key, None)  # 与 .env 相同就不必单独保存
            elif new.get(key) != v:
                new[key] = v
                changed.append(key)
        if not changed:
            return []
        meta = {"updated_at": round(time.time(), 3), "updated_by": user}
        _write_file({"version": 1, **meta, "values": new})
        _OVERRIDES.clear()
        _OVERRIDES.update(new)
        _META.update(meta)
        for key in changed:
            f = BY_KEY[key]
            _set(s, f.attr, new.get(key, _BASE.get(key)))
        return changed


def _jsonable(v):
    return list(v) if isinstance(v, (list, tuple)) else v


def describe(s) -> dict:
    """设置页用：分组的字段定义、当前值、.env 值、来源（web / env / default）。"""
    with _lock:
        groups: dict[str, list] = {}
        for f in FIELDS:
            base = _BASE.get(f.key, _get(s, f.attr))
            groups.setdefault(f.group, []).append({
                "key": f.key, "label": f.label, "help": f.help, "kind": f.kind, "lo": f.lo, "hi": f.hi,
                "choices": list(f.choices), "cli": f.cli, "provider": _PROV_OF.get(f.key, ""),
                "value": _jsonable(_get(s, f.attr)), "env_value": _jsonable(base),
                "source": "web" if f.key in _OVERRIDES else ("env" if os.environ.get(f.key, "").strip() else "default"),
            })
        agy_live = discover_agy_models(s.agy_cli_path, keep_api_keys=s.cli_keep_api_keys)
        agy_choices = ["", *agy_live] if agy_live else MODEL_CHOICES.get("agy_cli", [])
        return {
            "groups": [{"name": g, "fields": fs} for g, fs in groups.items()],
            "providers": [{"id": p, "label": s.label_for(p), "ready": not s.config_error_for(p)} for p in PROVIDERS],
            "model_choices": {
                p: [m or "default" for m in (agy_choices if p == "agy_cli" else MODEL_CHOICES.get(p, []))]
                for p in _MODEL_ATTR
            },
            "file": str(path()), "updated_at": _META.get("updated_at"), "updated_by": _META.get("updated_by"),
        }
