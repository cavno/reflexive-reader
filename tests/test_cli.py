"""订阅命令行后端测试：用假的 claude / codex / agy / gemini 可执行文件（Python 脚本）替代真实 CLI，
真实地走一遍子进程调用、参数拼装、stdin 传参、环境变量清理与输出解析。不联网、不需要任何登录。

运行：LLM_PROVIDER=fake .venv/bin/pytest -q
"""
from __future__ import annotations

import json
import os
import stat
import sys
import textwrap
from pathlib import Path

os.environ["LLM_PROVIDER"] = "fake"
os.environ.setdefault("DATA_DIR", "/tmp/reflexive-reader-test")

import pytest  # noqa: E402

from app import cli_llm, llm  # noqa: E402
from app.config import settings  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = {"type": "object", "properties": {"thesis": {"type": "string"}, "score": {"type": "number"},
                                           "items": {"type": "array", "items": {"type": "object", "properties": {
                                               "k": {"type": "string"}}, "required": []}}},
          "required": ["thesis"]}
KW = dict(system="SYS-设定", document="<document>原文内容</document>", prompt="PROMPT-任务",
          tool_name="order_1_proof", tool_description="证明", schema=SCHEMA)

# 假 CLI：记录 argv / stdin / 环境变量到 $FAKE_LOG，按 $FAKE_MODE 返回不同输出
FAKE = textwrap.dedent(r'''
    #!{python}
    import json, os, sys, time
    sys.path.insert(0, {root!r})
    name = os.path.basename(sys.argv[0]); args = sys.argv[1:]
    stdin = "" if sys.stdin.isatty() else sys.stdin.read()
    log = os.environ["FAKE_LOG"]
    calls = json.load(open(log)) if os.path.exists(log) else []
    body = None  # gemini-api：--body @文件 里的完整请求体
    if "--body" in args:
        ref = args[args.index("--body") + 1]
        body = json.load(open(ref[1:], encoding="utf-8")) if ref.startswith("@") else json.loads(ref)
    calls.append({{"name": name, "args": args, "stdin": stdin, "body": body,
                  "env": {{k: os.environ.get(k) for k in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "OPENAI_BASE_URL",
                                                         "GEMINI_API_KEY", "KEEP_ME")}}}})
    json.dump(calls, open(log, "w"))
    mode = os.environ.get("FAKE_MODE", "ok"); n = len(calls)
    def opt(flag):
        return args[args.index(flag) + 1] if flag in args else None
    if args[:1] == ["--version"]:
        print(name + " 9.9.9"); sys.exit(0)
    if mode == "sleep":
        time.sleep(5)
    if name == "claude":
        if mode == "nologin":
            print(json.dumps({{"type": "result", "is_error": True, "result": "Not logged in · Please run /login"}}))
            sys.exit(1)
        if mode == "noschema" and "--json-schema" in args:
            print("error: unknown option '--json-schema'", file=sys.stderr); sys.exit(2)
        schema = opt("--json-schema")
        if schema and mode == "auto":
            from app.llm import _fake_from_schema
            out = _fake_from_schema(json.loads(schema))
        else:
            out = {{"thesis": "C"}}
        res = {{"type": "result", "subtype": "success", "is_error": False, "total_cost_usd": 0.0125,
               "usage": {{"input_tokens": 100, "output_tokens": 20, "cache_read_input_tokens": 7}}}}
        if schema:
            res["structured_output"] = out; res["result"] = ""
        else:
            res["result"] = "好的：\n```json\n" + json.dumps(out, ensure_ascii=False) + "\n```"
        print(json.dumps(res, ensure_ascii=False)); sys.exit(0)
    if name == "codex":
        out_path = opt("-o")
        if mode == "badschema" and "--output-schema" in args:
            print("ERROR: invalid_json_schema: Invalid schema for response_format", file=sys.stderr)
            open(out_path, "w").close(); sys.exit(1)
        open(out_path, "w").write(json.dumps({{"thesis": "X"}}))
        print("tokens used: 123", file=sys.stderr); sys.exit(0)
    if name == "gemini":
        if mode == "repair" and n == 1:
            resp = "抱歉，我先说明一下思路……"
        else:
            resp = "以下是结果 {{\"thesis\": \"G\", \"score\": 0.5}}"
        print("Loaded cached credentials.")
        print(json.dumps({{"response": resp, "stats": {{"models": {{"gemini-x": {{"tokens": {{
            "prompt": 50, "candidates": 10, "thoughts": 5, "cached": 20}}}}}}}}}}, ensure_ascii=False))
        sys.exit(0)
    if name == "agy":
        msg = json.loads(stdin.strip().splitlines()[0])  # stream-json 输入：一行一个 user 事件
        assert msg["event"] == "user"
        schema_path = opt("--json-schema")
        if mode == "nologin":
            print("error: authentication required: run agy interactively to sign in", file=sys.stderr); sys.exit(1)
        if mode == "noschema" and schema_path:
            print("Error: unknown flag: --json-schema", file=sys.stderr); sys.exit(1)
        print(json.dumps({{"event": "init", "conversation_id": "c1", "init": {{"cwd": os.getcwd(),
              "json_schema": json.load(open(schema_path)) if schema_path else None}}}}))
        print(json.dumps({{"event": "step_update", "step_update": {{"step_type": "agent_response", "text_delta": "…"}}}}))
        res = {{"conversation_id": "c1", "status": "SUCCESS", "num_turns": 1,
               "usage": {{"input_tokens": 300, "output_tokens": 40, "thinking_tokens": 10, "cache_read_tokens": 200}}}}
        if schema_path:
            res["structured_output"] = {{"thesis": "A"}}; res["response"] = json.dumps(res["structured_output"])
        else:
            res["response"] = "结果如下：{{\"thesis\": \"A\"}}"
        if mode == "quota":
            res = {{"conversation_id": "c1", "status": "ERROR", "response": "",
                   "error": "RESOURCE_EXHAUSTED: quota exceeded for this plan"}}
        print(json.dumps({{"event": "result", "result": res}}, ensure_ascii=False))
        sys.exit(0 if res["status"] == "SUCCESS" else 1)
    if name == "gemini-api":
        def fail(status, message, reason, code=1):  # 与真实 CLI 一致：stderr 输出缩进的 JSON 错误信封
            print(json.dumps({{"error_type": "api_error", "error_reason": reason, "message": message,
                              "status_code": status, "hints": ["See https://aistudio.google.com/docs"]}}, indent=2),
                  file=sys.stderr)
            sys.exit(code)
        if args[:1] == ["whoami"]:
            src = "env" if os.environ.get("GEMINI_API_KEY") else os.environ.get("FAKE_KEY_SOURCE", "unset")
            print("Configuration\n=============\n\nCredentials:\n  --%-25s [%-7s] %s\n  --%-25s [%-7s] %s"
                  % ("api-key", src, "****" if src != "unset" else "", "access-token", "unset", ""))
            sys.exit(0)
        assert args[0] == "generate" and body["stream"] is False and body["store"] is False
        gen = body.get("generation_config") or {{}}
        if mode == "region":
            fail(400, "User location is not supported for the API use.", "FAILED_PRECONDITION")
        if mode == "badkey":
            fail(400, "API key not valid. Please pass a valid API key.", "API_KEY_INVALID", 3)
        if mode == "ratelimit":
            fail(429, "Resource has been exhausted (e.g. check quota). Requests per minute limit reached.",
                 "RESOURCE_EXHAUSTED")
        if mode == "noschema" and "response_format" in body:
            fail(400, "Invalid JSON payload received. Unknown name \"response_format\": Cannot find field.",
                 "INVALID_ARGUMENT", 2)
        if mode == "nothinking" and "thinking_level" in gen:
            fail(400, "thinking_level is not supported by this model.", "INVALID_ARGUMENT")
        text = json.dumps({{"thesis": "I"}}) if "response_format" in body else "结果如下：{{\"thesis\": \"I\"}}"
        status = "completed"
        if mode == "truncated":
            text, status = "{{\"thesis\": \"写到一半", "incomplete"
        print(json.dumps({{"id": "int-1", "object": "interaction", "status": status,
              "model": body.get("model") or "gemini-4-hydrogen",
              "steps": [{{"type": "thought", "summary": [{{"type": "text", "text": "不应出现在结果里"}}]}},
                        {{"type": "model_output", "content": [{{"type": "text", "text": text}}]}}],
              "usage": {{"total_input_tokens": 400, "total_output_tokens": 30, "total_thought_tokens": 12,
                        "total_cached_tokens": 250, "total_tokens": 442}}}}, ensure_ascii=False))
        sys.exit(0)
    sys.exit(3)
''').lstrip()


@pytest.fixture
def fake_cli(tmp_path, monkeypatch):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    for name in ("claude", "codex", "agy", "gemini", "gemini-api"):
        p = bindir / name
        p.write_text(FAKE.format(python=sys.executable, root=str(ROOT)), encoding="utf-8")
        p.chmod(p.stat().st_mode | stat.S_IEXEC)
    log = tmp_path / "calls.json"
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_LOG", str(log))
    for k in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "OPENAI_BASE_URL", "GEMINI_API_KEY"):
        monkeypatch.setenv(k, "secret-" + k)
    monkeypatch.setenv("KEEP_ME", "yes")

    def use(provider: str, mode: str = "ok", **overrides):
        monkeypatch.setenv("FAKE_MODE", mode)
        monkeypatch.setattr(settings, "provider", provider)
        for k, v in overrides.items():
            monkeypatch.setattr(settings, k, v)
        return lambda: json.loads(log.read_text()) if log.exists() else []
    return use


def test_config_aliases_and_missing_cli(monkeypatch):
    from app import config
    monkeypatch.setenv("LLM_PROVIDER", "Claude-Code")
    assert config._detect_provider() == "claude_cli"
    monkeypatch.setenv("LLM_PROVIDER", "codex")
    assert config._detect_provider() == "codex_cli"
    s = config.Settings()
    s.codex_cli_path = "/nonexistent/codex"
    assert "找不到命令行工具" in s.config_error and "CODEX_CLI_PATH" in s.config_error
    assert s.model == "default" and s.is_cli
    s.codex_cli_model = "gpt-6.1-sol"
    assert s.model == "gpt-6.1-sol"


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="root 不受目录权限限制")
def test_cli_in_other_users_home_is_diagnosed(monkeypatch, tmp_path):
    """典型错误：以 root 安装 CLI（/root/.local/bin/codex），服务却以 reflexive 运行 → 应明确指出是权限 / 用户问题。"""
    from app import config
    monkeypatch.setenv("LLM_PROVIDER", "codex_cli")
    home = tmp_path / "root-home"
    (home / "bin").mkdir(parents=True)
    exe = home / "bin" / "codex"
    exe.write_text("#!/bin/sh\n")
    exe.chmod(0o755)
    home.chmod(0o000)  # 模拟别人的 /root（700）：当前用户无法进入
    try:
        s = config.Settings()
        s.codex_cli_path = str(exe)
        err = s.config_error
        assert "无权访问" in err and config.run_user() in err and "SVC_USER" in err
    finally:
        home.chmod(0o700)
    s.codex_cli_path = str(tmp_path / "nope" / "codex")
    assert "该路径不存在" in s.config_error


def test_claude_native_structured_output(fake_cli):
    calls = fake_cli("claude_cli", claude_cli_model="sonnet", claude_cli_args="--effort high")
    c = llm.make_client()
    assert isinstance(c, cli_llm.ClaudeCLIClient)
    out = c.call_tool(**KW)
    assert out == {"thesis": "C"}
    call = calls()[0]
    a = call["args"]
    assert a[0] == "-p" and a[a.index("--output-format") + 1] == "json"
    assert json.loads(a[a.index("--json-schema") + 1]) == SCHEMA
    assert a[a.index("--system-prompt") + 1] == "SYS-设定"
    assert a[a.index("--tools") + 1] == "" and a[a.index("--model") + 1] == "sonnet"
    assert a[-2:] == ["--effort", "high"]
    assert "原文内容" in call["stdin"] and "PROMPT-任务" in call["stdin"] and "SYS-设定" not in call["stdin"]
    # 订阅模式：API 密钥被移除，其他环境变量保留
    assert call["env"]["ANTHROPIC_API_KEY"] is None and call["env"]["KEEP_ME"] == "yes"
    assert c.usage["input_tokens"] == 100 and c.usage["cache_read_input_tokens"] == 7
    assert c.usage["equiv_cost_usd"] == 0.0125


def test_claude_keep_api_keys(fake_cli):
    calls = fake_cli("claude_cli", cli_keep_api_keys=True)
    llm.make_client().call_tool(**KW)
    assert calls()[0]["env"]["ANTHROPIC_API_KEY"] == "secret-ANTHROPIC_API_KEY"


def test_claude_falls_back_when_schema_flag_unsupported(fake_cli):
    calls = fake_cli("claude_cli", mode="noschema")
    c = llm.make_client()
    assert c.call_tool(**KW) == {"thesis": "C"}  # 旧版 CLI 不认识 --json-schema → 自动改用提示词 JSON
    assert c.native_schema is False
    log = calls()
    assert "--json-schema" in log[0]["args"] and "--json-schema" not in log[1]["args"]
    c.call_tool(**KW)
    assert len(calls()) == 3  # 之后不再尝试原生 Schema


def test_claude_text_mode_parses_fenced_json(fake_cli):
    calls = fake_cli("claude_cli")
    c = llm.make_client()
    c.native_schema = False
    assert c.call_tool(**KW) == {"thesis": "C"}
    a, stdin = calls()[0]["args"], calls()[0]["stdin"]
    assert "--json-schema" not in a and "【输出格式要求】" in stdin


def test_claude_not_logged_in_hint(fake_cli):
    fake_cli("claude_cli", mode="nologin")
    with pytest.raises(llm.LLMError) as ei:
        llm.make_client().call_tool(**KW)
    assert "未登录" in str(ei.value)


def test_codex_strict_schema_and_stdin(fake_cli):
    calls = fake_cli("codex_cli", codex_cli_model="gpt-6.1-sol")
    c = llm.make_client()
    assert c.call_tool(**KW) == {"thesis": "X"}
    call = calls()[0]
    a = call["args"]
    assert a[0] == "exec" and a[-1] == "-" and "--skip-git-repo-check" in a
    assert a[a.index("--sandbox") + 1] == "read-only" and a[a.index("-m") + 1] == "gpt-6.1-sol"
    assert "SYS-设定" in call["stdin"] and "原文内容" in call["stdin"] and "不要运行任何命令" in call["stdin"]
    assert call["env"]["OPENAI_API_KEY"] is None and call["env"]["OPENAI_BASE_URL"] is None


def test_codex_schema_rejected_falls_back_to_prompt_json(fake_cli):
    calls = fake_cli("codex_cli", mode="badschema")
    c = llm.make_client()
    assert c.call_tool(**KW) == {"thesis": "X"}
    assert c.native_schema is False
    log = calls()
    assert "--output-schema" in log[0]["args"] and "--output-schema" not in log[1]["args"]
    assert "【输出格式要求】" in log[1]["stdin"]


def test_agy_stream_json_native_schema(fake_cli):
    calls = fake_cli("agy_cli", agy_cli_model="gemini-4-neon-high", agy_cli_args="--effort high")
    c = llm.make_client()
    assert isinstance(c, cli_llm.AgyCLIClient)
    assert c.call_tool(**KW) == {"thesis": "A"}
    call = calls()[0]
    a = call["args"]
    assert a[a.index("--input-format") + 1] == "stream-json" and a[a.index("--output-format") + 1] == "stream-json"
    assert "-p" not in a and "--dangerously-skip-permissions" not in a
    assert json.loads(Path(a[a.index("--json-schema") + 1]).read_text(encoding="utf-8")) == SCHEMA
    assert a[a.index("--model") + 1] == "gemini-4-neon-high" and a[-2:] == ["--effort", "high"]
    content = json.loads(call["stdin"])["message"]["content"]
    assert "SYS-设定" in content and "原文内容" in content and "PROMPT-任务" in content
    assert call["env"]["GEMINI_API_KEY"] is None
    assert c.usage["input_tokens"] == 300 and c.usage["output_tokens"] == 50
    assert c.usage["cache_read_input_tokens"] == 200


def test_agy_falls_back_and_reports_errors(fake_cli):
    calls = fake_cli("agy_cli", mode="noschema")
    c = llm.make_client()
    assert c.call_tool(**KW) == {"thesis": "A"} and c.native_schema is False
    log = calls()
    assert "--json-schema" in log[0]["args"] and "--json-schema" not in log[1]["args"]
    assert "【输出格式要求】" in json.loads(log[1]["stdin"])["message"]["content"]

    fake_cli("agy_cli", mode="quota")
    with pytest.raises(llm.LLMError) as ei:
        llm.make_client().call_tool(**KW)
    assert "额度" in str(ei.value) and len(calls()) == 3  # 额度错误不应被误判为“不支持 Schema”而重试

    fake_cli("agy_cli", mode="nologin")
    with pytest.raises(llm.LLMError) as ei:
        llm.make_client().call_tool(**KW)
    assert "未登录" in str(ei.value)


def test_cli_workdir(fake_cli, tmp_path):
    base = tmp_path / "work"
    fake_cli("agy_cli", cli_workdir=str(base))
    c = llm.make_client()
    assert c.workdir.parent == base and c.workdir.is_dir()
    assert c.call_tool(**KW) == {"thesis": "A"}


def test_agy_aliases(monkeypatch):
    from app import config
    for v in ("agy", "Antigravity", "antigravity-cli"):
        monkeypatch.setenv("LLM_PROVIDER", v)
        assert config._detect_provider() == "agy_cli"


def test_strict_schema():
    s = cli_llm.strict_schema(SCHEMA)
    assert s["additionalProperties"] is False and s["required"] == ["thesis", "score", "items"]
    item = s["properties"]["items"]["items"]
    assert item["additionalProperties"] is False and item["required"] == ["k"]
    assert SCHEMA["required"] == ["thesis"]  # 原 schema 未被修改


def test_gemini_cli_prompt_json_and_usage(fake_cli):
    calls = fake_cli("gemini_cli", gemini_cli_model="gemini-4-argon")
    c = llm.make_client()
    assert c.call_tool(**KW) == {"thesis": "G", "score": 0.5}
    call = calls()[0]
    a = call["args"]
    assert a[0] == "-p" and a[a.index("--output-format") + 1] == "json" and a[a.index("-m") + 1] == "gemini-4-argon"
    assert "【输出格式要求】" in call["stdin"] and call["env"]["GEMINI_API_KEY"] is None
    assert c.usage["input_tokens"] == 50 and c.usage["output_tokens"] == 15 and c.usage["cache_read_input_tokens"] == 20


def test_gemini_cli_repairs_non_json_once(fake_cli):
    calls = fake_cli("gemini_cli", mode="repair")
    assert llm.make_client().call_tool(**KW)["thesis"] == "G"
    log = calls()
    assert len(log) == 2 and "无法解析为 JSON" in log[1]["stdin"]


# ---------------------------------------------------------------- Gemini API CLI（gemini-api，API 密钥计费）
def test_gemini_api_cli_aliases_and_billing(monkeypatch):
    from app import config
    for v in ("gemini-api", "Gemini_API", "geminiapi", "gemini_api_cli", "gemini-api-cli"):
        monkeypatch.setenv("LLM_PROVIDER", v)
        assert config._detect_provider() == "gemini_api_cli"
    s = config.Settings()
    assert s.is_cli and s.model == "default" and s.cli_path == "gemini-api"
    # 它是 CLI，但不是订阅：计费方式要和订阅 CLI 区分开，子进程里也不能移除 GEMINI_API_KEY
    assert s.provider_info("gemini_api_cli")["billing"] == "api_key"
    assert s.provider_info("agy_cli")["billing"] == "subscription"
    assert "gemini_api_cli" not in config.CLI_STRIP_ENV
    s.gemini_api_cli_path = "/nonexistent/gemini-api"
    assert "GEMINI_API_CLI_PATH" in s.config_error and "登录" not in s.config_error  # 不需要登录，别让人去登录


def test_gemini_api_cli_request_body_and_usage(fake_cli):
    calls = fake_cli("gemini_api_cli", gemini_api_cli_model="models/gemini-4-argon",
                     gemini_api_cli_args="--timeout 5m", gemini_thinking_level="HIGH")
    c = llm.make_client()
    assert isinstance(c, cli_llm.GeminiAPICLIClient)
    assert c.call_tool(**KW) == {"thesis": "I"}
    call = calls()[0]
    a = call["args"]
    assert a[0] == "generate" and a[a.index("--output-format") + 1] == "json" and "--no-interactive" in a
    assert a[-2:] == ["--timeout", "5m"] and call["stdin"] == ""
    body_ref = a[a.index("--body") + 1]
    assert body_ref.startswith("@") and not Path(body_ref[1:]).exists()  # 含原文全文的请求体文件用完即删
    b = call["body"]
    assert b["model"] == "gemini-4-argon" and b["system_instruction"] == "SYS-设定"
    assert b["stream"] is False and b["store"] is False  # 一次取回完整结果；不让服务端保存原文
    assert b["input"].startswith("<document>原文内容</document>") and "PROMPT-任务" in b["input"]
    assert "不要运行任何命令" not in b["input"]  # 纯模型调用，没有工具可用
    assert b["response_format"] == {"type": "text", "mime_type": "application/json", "schema": SCHEMA}
    assert b["generation_config"] == {"max_output_tokens": settings.reasoning_output_tokens,
                                      "thinking_level": "high"}
    # API 密钥必须保留（订阅 CLI 则会移除），其余环境变量不动
    assert call["env"]["GEMINI_API_KEY"] == "secret-GEMINI_API_KEY" and call["env"]["KEEP_ME"] == "yes"
    assert c.usage["input_tokens"] == 400 and c.usage["output_tokens"] == 42
    assert c.usage["cache_read_input_tokens"] == 250


def test_gemini_api_cli_default_model_and_key_from_settings(fake_cli, monkeypatch):
    """模型留空 = 不写 model，交给 gemini-api 的默认模型；环境里没有 GEMINI_API_KEY 时用配置里的密钥（如 GOOGLE_API_KEY）。"""
    monkeypatch.delenv("GEMINI_API_KEY")
    calls = fake_cli("gemini_api_cli", gemini_api_key="from-settings")
    assert llm.make_client().call_tool(**KW) == {"thesis": "I"}
    call = calls()[0]
    assert "model" not in call["body"] and "thinking_level" not in call["body"]["generation_config"]
    assert call["env"]["GEMINI_API_KEY"] == "from-settings"
    # .env 里写着空的 GEMINI_API_KEY=、密钥实际配在 GOOGLE_API_KEY：空值也要被配置里的密钥补上
    monkeypatch.setenv("GEMINI_API_KEY", "")
    assert llm.make_client().call_tool(**KW) == {"thesis": "I"}
    assert calls()[-1]["env"]["GEMINI_API_KEY"] == "from-settings"


def test_gemini_api_cli_schema_rejected_falls_back_to_prompt_json(fake_cli):
    calls = fake_cli("gemini_api_cli", mode="noschema")
    c = llm.make_client()
    assert c.call_tool(**KW) == {"thesis": "I"} and c.native_schema is False
    log = calls()
    assert "response_format" in log[0]["body"] and "response_format" not in log[1]["body"]
    assert "【输出格式要求】" in log[1]["body"]["input"]


def test_gemini_api_cli_drops_rejected_generation_param(fake_cli):
    calls = fake_cli("gemini_api_cli", mode="nothinking", gemini_thinking_level="LOW")
    c = llm.make_client()
    assert c.call_tool(**KW) == {"thesis": "I"} and c.native_schema is True  # 不该被误判成“不支持 Schema”
    assert c.call_tool(**KW) == {"thesis": "I"}
    gens = [x["body"]["generation_config"] for x in calls()]
    assert [("thinking_level" in g) for g in gens] == [True, False, False]  # 被拒一次后不再发送


def test_gemini_api_cli_errors_are_classified(fake_cli):
    from app import health

    calls = fake_cli("gemini_api_cli", mode="region")
    with pytest.raises(llm.LLMError) as ei:
        llm.make_client().call_tool(**KW)
    # 地区不受支持：接口返回的是 400，但应归为“无权限”，并且只调用一次（不当成 Schema 问题重试）
    assert ei.value.status == 400 and health.classify(ei.value) == "forbidden"
    assert "地区" in str(ei.value) and "location is not supported" in str(ei.value) and len(calls()) == 1

    fake_cli("gemini_api_cli", mode="badkey")
    with pytest.raises(llm.LLMError) as ei:
        llm.make_client().call_tool(**KW)
    assert health.classify(ei.value) == "auth_failed" and "GEMINI_API_KEY" in str(ei.value)

    fake_cli("gemini_api_cli", mode="ratelimit")
    with pytest.raises(llm.LLMError) as ei:
        llm.make_client().call_tool(**KW)
    assert ei.value.status == 429 and health.classify(ei.value) == "rate_limited"


def test_gemini_api_cli_truncated_output(fake_cli):
    from app import health

    fake_cli("gemini_api_cli", mode="truncated")
    c = llm.make_client()
    with pytest.raises(llm.LLMError) as ei:
        c.call_tool(**KW)
    assert health.classify(ei.value) == "invalid_output" and "REASONING_MAX_OUTPUT_TOKENS" in str(ei.value)
    assert c.native_schema is True  # 截断不是“不支持 Schema”


def test_region_errors_without_status_code_are_forbidden():
    """订阅 CLI 的报错没有 HTTP 状态码：地区不受支持要归为“无权限”，而不是“认证失败 / 未知”。"""
    from app import health

    agy = ("Antigravity CLI 调用失败（退出码 1）。输出：Eligibility check failed: Your current account is not "
           "eligible for Antigravity, because it is not currently available in your location.")
    assert health.classify(agy) == "forbidden"
    assert health.classify("Gemini CLI 调用失败：User location is not supported for the API use.") == "forbidden"
    assert "地区" in cli_llm.failure_hint(agy)


def test_check_reports_gemini_api_cli_credentials(fake_cli, monkeypatch, capsys):
    from app import check

    fake_cli("gemini_api_cli", gemini_api_key="AIzaSyTEST-0123456789")
    assert check.check_one() == 0
    out = capsys.readouterr().out
    assert "gemini-api 9.9.9" in out and "凭据：GEMINI_API_KEY=AIzaSy…6789" in out
    assert "不消耗 Google AI Pro/Ultra 订阅额度" in out and "订阅登录仅供本人使用" not in out

    # .env 没填密钥：看 gemini-api whoami 报告的来源
    monkeypatch.delenv("GEMINI_API_KEY")
    fake_cli("gemini_api_cli", gemini_api_key="")
    assert check.check_one() == 1
    assert "没有可用的 API 密钥" in capsys.readouterr().out
    monkeypatch.setenv("FAKE_KEY_SOURCE", "config")
    assert check.check_one() == 0
    assert "config.yaml" in capsys.readouterr().out


def test_timeout(fake_cli):
    fake_cli("gemini_cli", mode="sleep", cli_timeout=1)
    with pytest.raises(llm.LLMError) as ei:
        llm.make_client().call_tool(**KW)
    assert "CLI_TIMEOUT" in str(ei.value)


def test_full_pipeline_through_fake_claude_cli(fake_cli):
    """整条五阶流水线（含反身回写）经由 claude_cli 子进程跑通。"""
    from app.ingest import parse_pasted
    from app.orders import ORDERS
    from app.pipeline import run_job
    from app.store import store

    calls = fake_cli("claude_cli", mode="auto")
    doc = parse_pasted("城市交通拥堵：道路通行能力不足是拥堵原因之一。扩容会诱发需求。", "CLI 测试")
    job = store.create({"title": doc.title, "source": doc.source, "media_type": doc.media_type,
                        "char_count": doc.char_count, "meta": {}, "excerpt": doc.text[:100]},
                       {"max_rounds": 1}, [o.public() for o in ORDERS])
    run_job(job["id"], doc, {"max_rounds": 1})
    job = store.get(job["id"])
    assert job["status"] == "done", job.get("error")
    assert job["synthesis"] and len(calls()) >= 6
    assert all(c["name"] == "claude" and "--json-schema" in c["args"] for c in calls())


def test_agy_model_choices_are_current_and_exclude_retired():
    """内置 agy_cli 候选清单应移除已下线模型，并包含当前全部可用最新模型与思考档位。"""
    from app.config import MODEL_CHOICES

    choices = MODEL_CHOICES["agy_cli"]
    assert choices[0] == ""
    retired_prefixes = ("gemini-4-argon", "gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.6-flash",
                        "gemini-3.1-pro", "claude-opus-4-6", "claude-sonnet-4-6", "gpt-oss-120b",
                        "gemini-pro-orchestrator-argon")
    for m in choices:
        assert not any(m.startswith(p) for p in retired_prefixes), f"retired model still listed: {m}"

    expected = [
        "gemini-4-neon-xhigh", "gemini-4-neon-high", "gemini-4-neon-medium", "gemini-4-neon-low",
        "gemini-4-carbon-high", "gemini-4-carbon-medium", "gemini-4-carbon-low",
        "gemini-4-hydrogen-xhigh", "gemini-4-hydrogen-high", "gemini-4-hydrogen-medium", "gemini-4-hydrogen-low",
        "claude-opus-5-5-high", "claude-opus-5-5-medium", "claude-opus-5-5-low",
        "claude-sonnet-5-5-high", "claude-sonnet-5-5-medium", "claude-sonnet-5-5-low",
        "gemini-pro-orchestrator-neon", "gemini-pro-orchestrator",
    ]
    for m in expected:
        assert m in choices, f"missing current agy model: {m}"
    assert len(choices) == len(set(choices))


def test_parse_agy_models_output():
    from app.config import parse_agy_models_output

    raw = (
        "\x1b[1mAvailable models:\x1b[0m\n"
        "SLUG\tNAME\n"
        "gemini-4-neon-xhigh\tGemini 4 Neon (Extra High)\n"
        "gemini-4-neon-high\tGemini 4 Neon (High)\n"
        "  - gemini-4-hydrogen-high   Gemini 4 Hydrogen (High)\n"
        "claude-opus-5-5-high\tClaude Opus 5.5 (High)\n"
        "claude-sonnet-5-5-high\tClaude Sonnet 5.5 (High)\n"
        "gemini-pro-orchestrator-neon\tOrchestrator (Neon)\n"
        "gemini-4-neon-high\tDuplicate should be ignored\n"
        "Gemini 4 Neon (High)\n"
    )
    assert parse_agy_models_output(raw) == [
        "gemini-4-neon-xhigh",
        "gemini-4-neon-high",
        "gemini-4-hydrogen-high",
        "claude-opus-5-5-high",
        "claude-sonnet-5-5-high",
        "gemini-pro-orchestrator-neon",
    ]

    # 也支持未来版本可能输出的 JSON 格式
    js = json.dumps({"models": [{"slug": "gemini-4-neon-high"}, {"id": "claude-opus-5-5-high"}, {"id": "BAD HEADER"}]})
    assert parse_agy_models_output(js) == ["gemini-4-neon-high", "claude-opus-5-5-high"]
    assert parse_agy_models_output("") == []
    assert parse_agy_models_output("Error: Please sign in first") == []


def test_agy_models_live_discovery_and_fallback(tmp_path, monkeypatch):
    from app.config import MODEL_CHOICES, Settings, clear_agy_models_cache

    clear_agy_models_cache()
    count_file = tmp_path / "count.txt"
    env_file = tmp_path / "env.txt"
    fake_agy = tmp_path / "agy"
    fake_agy.write_text(
        f"#!{sys.executable}\n"
        "import os, sys\n"
        f"cf = {str(count_file)!r}\n"
        "n = int(open(cf).read()) + 1 if os.path.exists(cf) else 1\n"
        "open(cf, 'w').write(str(n))\n"
        f"open({str(env_file)!r}, 'w').write(str(os.environ.get('GEMINI_API_KEY') or ''))\n"
        "if sys.argv[1:2] == ['models']:\n"
        "    print('gemini-4-neon-xhigh\\tGemini 4 Neon (Extra High)')\n"
        "    print('gemini-4-hydrogen-high\\tGemini 4 Hydrogen (High)')\n"
        "    print('claude-opus-5-5-high\\tClaude Opus 5.5 (High)')\n"
        "    sys.exit(0)\n"
        "sys.exit(1)\n",
        encoding="utf-8",
    )
    fake_agy.chmod(0o755)
    monkeypatch.setenv("GEMINI_API_KEY", "should-be-stripped")

    s = Settings(agy_cli_path=str(fake_agy), agy_cli_model="", model_lists={"agy_cli": []})
    first = s.models_for("agy_cli")
    assert first == ["", "gemini-4-neon-xhigh", "gemini-4-hydrogen-high", "claude-opus-5-5-high"]
    assert env_file.read_text(encoding="utf-8") == ""  # 订阅探测已移除 GEMINI_API_KEY

    # 第二次读取命中内存缓存，不重复启动子进程
    second = s.models_for("agy_cli")
    assert second == first
    assert int(count_file.read_text(encoding="utf-8")) == 1

    # 手动配置 AGY_CLI_MODELS 时优先生效（覆盖实时探测）
    s_custom = Settings(agy_cli_path=str(fake_agy), agy_cli_model="",
                        model_lists={"agy_cli": ["gemini-4-carbon-high", "claude-sonnet-5-5-high"]})
    assert s_custom.models_for("agy_cli") == ["", "gemini-4-carbon-high", "claude-sonnet-5-5-high"]

    # 找不到 agy 或 `agy models` 失败时，静默回退到内置最新清单
    clear_agy_models_cache()
    s_missing = Settings(agy_cli_path=str(tmp_path / "no-such-agy"), agy_cli_model="", model_lists={"agy_cli": []})
    assert s_missing.models_for("agy_cli") == MODEL_CHOICES["agy_cli"]

    broken_agy = tmp_path / "broken-agy"
    broken_agy.write_text(f"#!{sys.executable}\nimport sys\nprint('not logged in', file=sys.stderr)\nsys.exit(1)\n",
                          encoding="utf-8")
    broken_agy.chmod(0o755)
    s_broken = Settings(agy_cli_path=str(broken_agy), agy_cli_model="", model_lists={"agy_cli": []})
    assert s_broken.models_for("agy_cli") == MODEL_CHOICES["agy_cli"]
    clear_agy_models_cache()


def test_agy_effort_unsupported_fallback(tmp_path, monkeypatch):
    """当所选模型（如 Orchestrator 或带档位后缀的模型）拒绝 --effort low 时，自动去掉 --effort 并重试成功。"""
    from app.config import settings

    log_file = tmp_path / "calls.jsonl"
    script = tmp_path / "agy-effort-check"
    script.write_text(
        f"#!{sys.executable}\n"
        "import json, os, sys\n"
        f"log = {str(log_file)!r}\n"
        "args = sys.argv[1:]\n"
        "mode = os.environ.get('EFFORT_ERR_MODE', 'stderr')\n"
        "with open(log, 'a', encoding='utf-8') as fh:\n"
        "    fh.write(json.dumps({'args': args}) + '\\n')\n"
        "if '--effort' in args:\n"
        "    if mode == 'stderr':\n"
        "        print(\"Error: Effort isn't adjustable for Orchestrator\", file=sys.stderr)\n"
        "        sys.exit(1)\n"
        "    print(json.dumps({'event': 'result', 'result': {'status': 'ERROR', 'error': 'effort mismatch with model tier'}}))\n"
        "    sys.exit(0)\n"
        "print(json.dumps({'event': 'init', 'init': {'conversation_id': 'conv-ok-1'}}))\n"
        "print(json.dumps({'event': 'result', 'result': {'status': 'SUCCESS', 'response': 'OK', 'conversation_id': 'conv-ok-1'}}))\n",
        encoding="utf-8",
    )
    script.chmod(0o755)
    monkeypatch.setattr(settings, "provider", "agy_cli")
    monkeypatch.setattr(settings, "agy_cli_path", str(script))
    monkeypatch.setattr(settings, "agy_cli_model", "gemini-pro-orchestrator-neon")

    # 场景 1：非零退出 + stderr 报 Effort isn't adjustable
    monkeypatch.setenv("EFFORT_ERR_MODE", "stderr")
    c1 = cli_llm.AgyCLIClient(model="gemini-pro-orchestrator-neon")
    res1 = c1._invoke_messages(["hello"], schema=None, effort="low")
    assert res1["status"] == "SUCCESS" and c1.effort_supported is False
    recorded1 = [json.loads(ln)["args"] for ln in log_file.read_text(encoding="utf-8").splitlines()]
    assert "--effort" in recorded1[0] and "--effort" not in recorded1[1]

    # 场景 2：退出码 0 但 stream-json result 报 effort mismatch
    log_file.unlink()
    monkeypatch.setenv("EFFORT_ERR_MODE", "stream")
    c2 = cli_llm.AgyCLIClient(model="gemini-4-neon-high")
    res2 = c2._invoke_messages(["hello"], schema=None, effort="low")
    assert res2["status"] == "SUCCESS" and c2.effort_supported is False
    recorded2 = [json.loads(ln)["args"] for ln in log_file.read_text(encoding="utf-8").splitlines()]
    assert "--effort" in recorded2[0] and "--effort" not in recorded2[1]
