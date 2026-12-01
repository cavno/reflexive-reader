"""部署自检：检查 Python 版本、依赖、.env 配置，并用真实的结构化输出调用测试所选模型服务商。

用法：.venv/bin/python -m app.check              # 检查默认服务商（LLM_PROVIDER）
      .venv/bin/python -m app.check codex_cli    # 检查指定服务商
      .venv/bin/python -m app.check --all        # 逐个检查前端菜单中的全部服务商
"""
from __future__ import annotations

import re
import sys

HINTS = {
    "anthropic": {401: "密钥无效（检查 ANTHROPIC_API_KEY）", 403: "无权限或所在地区不受支持",
                  404: "模型名不存在，检查 ANTHROPIC_MODEL", 429: "额度/速率受限（检查账户余额）",
                  529: "服务繁忙，稍后再试"},
    "openai": {401: "密钥无效（检查 OPENAI_API_KEY；兼容接口请确认密钥属于 OPENAI_BASE_URL 对应的平台）",
               403: "无权限：所在地区不受支持，或该项目/组织未开通此模型",
               404: "模型名或接口地址不存在：检查 OPENAI_MODEL、OPENAI_BASE_URL（通常以 /v1 结尾），"
                    "第三方兼容接口请设 OPENAI_API_MODE=chat",
               429: "额度不足或速率受限（检查账户余额 / 用量层级）"},
    "gemini": {400: "请求被拒：若含 API_KEY_INVALID 说明密钥错误；若含 model 说明 GEMINI_MODEL 写错",
               403: "密钥被拒：需在 Google Cloud 控制台把该密钥限制为仅可调用 Generative Language API，"
                    "或所在地区不受支持",
               404: "模型名不存在，检查 GEMINI_MODEL（如 gemini-4-argon、gemini-3.8-flash）",
               429: "免费额度/速率受限，稍后再试或开通结算"},
    "openrouter": {401: "密钥无效（检查 OPENROUTER_API_KEY，应以 sk-or- 开头）",
                   402: "OpenRouter 余额不足：到 https://openrouter.ai/settings/credits 充值",
                   403: "该模型对你的账户不可用：上游厂商（OpenAI/Anthropic/Google）的地区限制，或内容审核拦截",
                   404: "模型名错误或暂无可用上游：模型名需带厂商前缀，如 anthropic/claude-sonnet-5.5，"
                        "可在 https://openrouter.ai/models 复制",
                   429: "速率受限（免费模型每日次数有限；付费模型为上游限流，稍后再试）"},
}
# gemini-api 调的是同一套 Gemini API、同一个密钥，状态码含义与直连一致
HINTS["gemini_api_cli"] = {
    **HINTS["gemini"],
    400: "请求被拒：含 API_KEY_INVALID = 密钥错误；含 location is not supported = 这台机器所在地区不在 "
         "Gemini API 支持名单内；含 model = GEMINI_API_CLI_MODEL 写错",
    404: "模型名不存在，检查 GEMINI_API_CLI_MODEL（运行 gemini-api models 查看可用模型）"}


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    from .config import _normalize_provider, settings

    targets = [settings.provider]
    if argv and argv[0] == "--all":
        targets = settings.enabled_providers
    elif argv:
        targets = [_normalize_provider(argv[0])]
    print(f"数据目录：{settings.data_dir}")
    print(f"前端可选服务商：{'、'.join(settings.label_for(p) for p in settings.enabled_providers)}")
    code = 0
    for p in targets:
        if len(targets) > 1:
            print(f"\n======== {settings.label_for(p)}（{p}）========")
        settings.provider = p  # 自检进程内临时切换
        code |= check_one()
    _pdf_line()
    return code


def _pdf_line() -> None:
    """PDF 导出能力（可选功能，不影响退出码）。"""
    try:
        from . import export_pdf
        st = export_pdf.status()
    except Exception as exc:  # noqa: BLE001
        print(f"\n[PDF 导出] 无法检测：{exc}")
        return
    if st["available"]:
        print(f"\n[PDF 导出] ✓ 服务端排版（{st['reason']}）")
    else:
        print(f"\n[PDF 导出] – 未启用服务端排版，网页会改用浏览器“打印 → 另存为 PDF”。原因：{st['reason']}")
    fonts = st.get("cjk_fonts")
    if fonts is False:
        print("           ⚠ 未检测到中文字体：sudo apt install -y fonts-noto-cjk（否则服务端 PDF 中文会显示为方框）")
    elif fonts:
        print("           中文字体 ✓")


def check_one() -> int:
    print(f"[1/4] Python {sys.version.split()[0]}", end=" ")
    if sys.version_info < (3, 10):
        print("✗ 需要 Python 3.10 及以上")
        return 1
    print("✓")

    print("[2/4] 依赖包", end=" ")
    try:
        import bs4, docx, fastapi, httpx, lxml, multipart, pypdf, uvicorn  # noqa: F401,E401
        print("✓")
    except ImportError as exc:
        print(f"✗ 缺少 {exc.name}，请运行：.venv/bin/pip install -r requirements.txt")
        return 1

    from .config import settings

    print("[3/4] 配置", end=" ")
    if settings.provider == "fake":
        print("✓（LLM_PROVIDER=fake，离线假模型，无需密钥）")
        return 0
    if settings.config_error:
        print(f"✗ {settings.config_error}")
        return 1
    if settings.is_cli:
        if not cli_info(settings):
            return 1
    else:
        key = settings.api_key
        masked = f"{key[:6]}…{key[-4:]}" if len(key) > 12 else ("（未设置，本地服务免密钥）" if not key else "***")
        endpoint = {"anthropic": settings.anthropic_base_url,
                    "openai": f"{settings.openai_base_url}（{settings.openai_mode} 模式）",
                    "gemini": settings.gemini_base_url,
                    "openrouter": settings.openrouter_base_url}[settings.provider]
        print(f"✓ 服务商={settings.provider_label}  模型={settings.model}  密钥={masked}\n      接口={endpoint}")

    print(f"[4/4] 调用 {settings.provider_label}（结构化输出测试）…", end=" ", flush=True)
    from .llm import LLMError, make_client

    schema = {"type": "object", "properties": {"reply": {"type": "string", "description": "回复内容"}},
              "required": ["reply"]}
    try:
        client = make_client()
        client.max_attempts = 2
        out = client.call_tool(system="你是连通性测试助手。", document=None,
                               prompt="请在 reply 字段中回复“连通”两个字。", tool_name="ping",
                               tool_description="返回连通性测试结果", schema=schema, max_tokens=2000)
    except LLMError as exc:
        from .health import STATUSES, classify

        msg = str(exc)
        sid = classify(exc)
        code_ = getattr(exc, "status", None)
        m = re.search(r"HTTP (\d{3})", msg)
        code_ = code_ or (int(m.group(1)) if m else None)
        hint = HINTS.get(settings.provider, {}).get(code_, "") if code_ else ""
        if sid == "network":
            hint = "服务器无法访问接口地址：检查防火墙 / 代理（HTTPS_PROXY）/ 所在地区网络"
        st = STATUSES[sid]
        print(f"✗ 状态：{st['label']}（{sid}）{' HTTP ' + str(code_) if code_ else ''}\n"
              f"    {hint or st['hint']}\n    {msg[:900]}")
        return 1
    print(f"✓ 模型回复：{str(out.get('reply', out))[:60]}")
    u = client.usage
    print(f"      本次用量：输入 {u['input_tokens']} tokens，输出 {u['output_tokens']} tokens")
    if "cost_usd" in u:
        print(f"      本次费用：${u['cost_usd']:.6f}（OpenRouter 实际扣费）")
    if "equiv_cost_usd" in u:
        print(f"      等价 API 价格约 ${u['equiv_cost_usd']:.4f}（仅供参考：走订阅额度，不另行扣费）")
    from .config import API_KEY_CLI_PROVIDERS

    if settings.provider in API_KEY_CLI_PROVIDERS:
        print("      提示：gemini-api 用 API 密钥按用量计费，不消耗 Google AI Pro/Ultra 订阅额度；"
              "费用与 LLM_PROVIDER=gemini 直连相同。")
    elif settings.is_cli:
        print("      提示：订阅登录仅供本人使用。请只监听本机（HOST=127.0.0.1 ./run.sh），或设置管理员账号"
              "（APP_PASSWORD / python -m app.users add），访客只能浏览、不能发起分析。")
    return 0


LOGIN_STATUS = {  # 各 CLI 查询登录状态的命令（退出码 0 = 已登录）；agy / Gemini CLI 无此命令
    "claude_cli": ["auth", "status", "--text"],
    "codex_cli": ["login", "status"],
}
LOGIN_HOWTO = {
    "claude_cli": "在终端运行 claude，按提示用 Claude Pro/Max 账号登录（或 claude auth login）",
    "codex_cli": "在终端运行 codex login，选择 “Sign in with ChatGPT”（无浏览器的服务器用 codex login --device-auth）",
    "agy_cli": "在终端运行一次 agy，用订阅了 Google AI Pro/Ultra 的 Google 账号完成登录（远程机器会给出网址，"
               "在浏览器授权后把验证码粘回终端），并信任当前文件夹",
    "gemini_cli": "确认已设置 GEMINI_API_KEY 并 CLI_KEEP_API_KEYS=1，或使用 Code Assist 企业版许可登录"
                  "（个人 Google 账号登录已于 2026-06-18 停用，个人订阅请改用 LLM_PROVIDER=agy_cli）",
    "gemini_api_cli": "在 .env 中填写 GEMINI_API_KEY（https://aistudio.google.com/api-keys 创建），"
                      "或以运行本程序的同一个用户执行 gemini-api configure --api-key 你的密钥",
}


def cli_info(settings) -> bool:
    """打印 CLI 路径、版本与登录状态。返回 False 表示无法继续。"""
    import subprocess

    from .cli_llm import cli_env
    from .config import API_KEY_CLI_PROVIDERS, CLI_STRIP_ENV

    exe = settings.cli_resolved
    env = cli_env(settings.provider)

    def run(args: list[str], limit: int = 300) -> tuple[int, str]:
        try:
            p = subprocess.run([exe, *args], capture_output=True, text=True, timeout=60, env=env,
                               stdin=subprocess.DEVNULL)
            return p.returncode, " ".join((p.stdout + " " + p.stderr).split())[:limit]
        except (OSError, subprocess.TimeoutExpired) as exc:
            return 1, str(exc)

    code, ver = run(["--version"])
    print(f"✓ 服务商={settings.provider_label}  模型={settings.model}\n      命令={exe}  版本={ver or '未知'}")
    if settings.provider in API_KEY_CLI_PROVIDERS:
        return _api_key_cli_info(settings, env, run)
    stripped = [k for k in CLI_STRIP_ENV.get(settings.provider, ()) if k in env]
    if stripped:
        print(f"      ⚠ 将保留 {', '.join(stripped)}（CLI_KEEP_API_KEYS=1）：CLI 可能改用 API 按量计费")
    if settings.provider in LOGIN_STATUS:
        code, out = run(LOGIN_STATUS[settings.provider])
        if code != 0:
            print(f"      ✗ 未登录：{LOGIN_HOWTO[settings.provider]}\n        （{out}）")
            return False
        print(f"      登录状态：{out[:160]}")
    else:
        print(f"      登录状态：无法预先检查，若下一步失败请{LOGIN_HOWTO[settings.provider]}")
    return True


def _api_key_cli_info(settings, env: dict, run) -> bool:
    """gemini-api 的凭据来源：.env 里的 GEMINI_API_KEY，或 `gemini-api configure` 存下的密钥。"""
    if settings.gemini_api_key:
        key = settings.gemini_api_key
        masked = f"{key[:6]}…{key[-4:]}" if len(key) > 12 else "***"
        print(f"      凭据：GEMINI_API_KEY={masked}（.env / 环境变量，按 API 用量计费）")
        return True
    # `gemini-api whoami` 每行形如：  --api-key  [keyring] AIza…（来源为 unset 表示没有配置）
    _, out = run(["whoami", "--no-interactive"], limit=2000)
    m = re.search(r"--api-key\s+\[\s*(\w+)\s*\]", out)
    source = m.group(1).lower() if m else ""
    if source == "unset" and not re.search(r"--access-token\s+\[\s*(?!unset)\w+\s*\]", out):
        print(f"      ✗ 没有可用的 API 密钥：{LOGIN_HOWTO[settings.provider]}")
        return False
    if source:
        where = {"keyring": "系统钥匙串", "config": "~/.config/gemini-api/config.yaml"}.get(source, source)
        print(f"      凭据：.env 未填 GEMINI_API_KEY，使用 gemini-api configure 存下的密钥（来源：{where}）")
    else:
        print(f"      凭据：无法预先检查，若下一步失败请{LOGIN_HOWTO[settings.provider]}")
    return True


if __name__ == "__main__":
    raise SystemExit(main())
