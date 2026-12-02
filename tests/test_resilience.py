"""断点续跑、CLI 韧性（Agy/Codex/JSON 提取/瞬态重试/即时取消）与错误归类测试。

运行：LLM_PROVIDER=fake .venv/bin/pytest -q tests/test_resilience.py
"""
from __future__ import annotations

import json
import os
import stat
import sys
import textwrap
import threading
import time
from pathlib import Path

os.environ["LLM_PROVIDER"] = "fake"
os.environ.setdefault("DATA_DIR", "/tmp/reflexive-reader-test")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import cli_llm, health, llm, main  # noqa: E402
from app import store as store_mod  # noqa: E402
from app.config import settings  # noqa: E402
from app.ingest import parse_pasted  # noqa: E402
from app.llm import Cancelled, FakeClient, LLMError  # noqa: E402
from app.orders import ORDERS  # noqa: E402
from app.pipeline import run_job, summarize_checkpoint  # noqa: E402

SCHEMA = {"type": "object", "properties": {"thesis": {"type": "string"}}, "required": ["thesis"]}
KW = dict(system="SYS", document="<document>原文</document>", prompt="PROMPT",
          tool_name="order_1_proof", tool_description="证明", schema=SCHEMA)


# ---------------------------------------------------------------- extract_json
def test_extract_json_handles_braces_in_preamble_and_nested_fences():
    # 前言里有 {1} 花括号：旧实现 find("{")..rfind("}") 会把整个前缀并入导致崩溃
    txt = '参考章节 {1} 的论述，下面是结果：\n{"thesis": "核心论点", "note": "包含 ```python\\nprint(1)\\n``` 代码"}'
    assert llm.extract_json(txt)["thesis"] == "核心论点"

    # 外层 ```json 内部又嵌了 ``` 代码块：非贪婪正则会提前截断，新实现可完整取出
    fenced = '好的：\n```json\n{"thesis": "内嵌围栏", "snippet": "```js\\nconst a = 1;\\n```"}\n```\n完毕。'
    assert llm.extract_json(fenced)["thesis"] == "内嵌围栏"

    # 前面有一个非 JSON 代码块，后面才是 JSON
    multi = '示例：\n```text\nhello\n```\n最终输出：\n```json\n{"thesis": "第二个块"}\n```'
    assert llm.extract_json(multi)["thesis"] == "第二个块"

    # 空输出 / 截断输出给出清晰报错
    with pytest.raises(LLMError, match="输出为空"):
        llm.extract_json("   ")
    with pytest.raises(LLMError, match="可能被截断"):
        llm.extract_json('{"thesis": "写到一半')


# ---------------------------------------------------------------- 错误分类与提示顺序
@pytest.mark.parametrize("msg,want", [
    ("Antigravity CLI 调用失败（退出码 1）。输出：RESOURCE_EXHAUSTED", "quota_exhausted"),
    ("Codex CLI 调用失败（退出码 1）。输出：unexpected status 429 Too Many Requests: You've hit your usage limit. Try again at 5:00 PM.", "quota_exhausted"),
    ("Codex CLI 调用失败（退出码 1）。输出：stream disconnected before completion", "network"),
    ("Antigravity CLI 调用失败（退出码 1）。输出：503 Service Unavailable", "overloaded"),
    ("Codex CLI 调用失败（退出码 1）。输出：context_length_exceeded: input exceeds the context window", "input_too_large"),
])
def test_cli_error_classification_avoids_unknown(msg, want):
    assert health.classify(msg) == want


def test_failure_hint_precedence():
    # context length exceeded / deadline exceeded 不应被“exceeded”误判为额度上限
    assert "上下文" in cli_llm.failure_hint("context_length_exceeded: maximum context length exceeded")
    assert "超时" in cli_llm.failure_hint("DEADLINE_EXCEEDED: deadline exceeded while waiting")
    assert "断点" in cli_llm.failure_hint("stream disconnected before completion")
    assert "额度" in cli_llm.failure_hint("You've hit your usage limit. Try again at 18:00.")


# ---------------------------------------------------------------- Agy / Codex CLI 韧性
EDGE_CLI = textwrap.dedent(r'''
    #!{python}
    import json, os, sys, time
    name = os.path.basename(sys.argv[0]); args = sys.argv[1:]
    stdin = "" if sys.stdin.isatty() else sys.stdin.read()
    log = os.environ["FAKE_LOG"]
    calls = json.load(open(log)) if os.path.exists(log) else []
    calls.append({{"name": name, "args": args, "stdin": stdin}})
    json.dump(calls, open(log, "w"))
    n = len(calls)
    mode = os.environ.get("FAKE_MODE", "ok")
    def opt(flag):
        return args[args.index(flag) + 1] if flag in args else None

    if mode == "hang":
        time.sleep(30)
        sys.exit(0)

    if name == "agy":
        if mode == "stream_only":
            # result.response 为空，但正文在 step_update text_delta 里
            print(json.dumps({{"event": "init", "init": {{}}}}))
            print(json.dumps({{"event": "step_update", "step_update": {{"step_type": "thought", "text_delta": "思考中"}}}}))
            print(json.dumps({{"event": "step_update", "step_update": {{"step_type": "agent_response", "text_delta": "{{\"thesis\":"}}}}))
            print(json.dumps({{"event": "step_update", "step_update": {{"step_type": "agent_response", "text_delta": "\"来自流\"}}"}}}}))
            print(json.dumps({{"event": "result", "result": {{"status": "SUCCESS", "response": ""}}}}))
            sys.exit(0)
        if mode == "str_structured":
            print(json.dumps({{"event": "result", "result": {{"status": "SUCCESS", "structured_output": "{{\"thesis\": \"字符串结构化\"}}"}}}}))
            sys.exit(0)
        if mode == "empty_result":
            # 空 result 对象不应被默认当成 SUCCESS 再误报“模型输出不是 JSON：”
            print(json.dumps({{"event": "result", "result": {{}}}}))
            sys.exit(0)
        if mode == "embedded_quota":
            # 退出码 0，但把额度报错写进了 response 文本
            print(json.dumps({{"event": "result", "result": {{"status": "SUCCESS",
                  "response": "RESOURCE_EXHAUSTED: You have exceeded your current quota."}}}}))
            sys.exit(0)
        if mode == "prose_then_ok":
            if n == 1:
                print(json.dumps({{"event": "result", "result": {{"status": "SUCCESS", "response": "让我先说明一下思路，没有输出 JSON。"}}}}))
            else:
                print(json.dumps({{"event": "result", "result": {{"status": "SUCCESS", "response": "{{\"thesis\": \"修复成功\"}}"}}}}))
            sys.exit(0)
        if mode == "transient_once":
            if n == 1:
                print("stream disconnected before completion", file=sys.stderr)
                sys.exit(1)
            print(json.dumps({{"event": "result", "result": {{"status": "SUCCESS", "structured_output": {{"thesis": "重连成功"}}}}}}))
            sys.exit(0)

    if name == "codex":
        out_path = opt("-o")
        if mode == "stdout_fallback":
            open(out_path, "w").close()  # -o 文件为空，但 stdout 有合法 JSON
            print(json.dumps({{"thesis": "来自stdout"}}))
            sys.exit(0)
        if mode == "noisy_limit":
            # stderr 前面有大量噪声，末尾有真正报错
            for i in range(40):
                print(f"thinking step {{i}} ... " + "x" * 60, file=sys.stderr)
            print("ERROR: unexpected status 429 Too Many Requests: You've hit your usage limit.", file=sys.stderr)
            sys.exit(1)
        if mode == "echoed_prompt_limit":
            # 精确复现 报错.txt：codex exec 把完整提示词（含 error/limit 等词）回显到 stderr，
            # 紧接 `warning: Codex could not ...` 与真正报错
            print("OpenAI Codex v0.x\n--------\nuser\n" + stdin, file=sys.stderr)
            print("warning: Codex could not write last message to " + (out_path or "out.txt"), file=sys.stderr)
            print("ERROR: You've hit your usage limit. Try again at 18:30.", file=sys.stderr)
            sys.exit(1)
    if name == "agy":
        if mode == "empty_thinking_budget":
            print(json.dumps({{"event": "init", "init": {{}}}}))
            print(json.dumps({{"event": "result", "result": {{"status": "SUCCESS", "response": "", "num_turns": 1,
                  "usage": {{"input_tokens": 80000, "output_tokens": 0, "thinking_tokens": 16000}}}}}}))
            sys.exit(0)
        if mode == "nested_content":
            print(json.dumps({{"event": "result", "result": {{"status": "SUCCESS", "response": "",
                  "content": [{{"type": "thought", "text": "先思考"}}, {{"type": "text", "text": "{{\"thesis\": \"分段正文\"}}"}}]}}}}))
            sys.exit(0)
        if mode == "safety_stop":
            print(json.dumps({{"event": "result", "result": {{"status": "SUCCESS", "response": "", "stop_reason": "SAFETY"}}}}))
            sys.exit(0)
        if mode in ("tool_denied_then_ok", "tool_denied_twice"):
            if mode == "tool_denied_then_ok" and n >= 2:
                print(json.dumps({{"event": "result", "result": {{"status": "SUCCESS", "response": "{{\"thesis\": \"禁工具后成功\"}}"}}}}))
                sys.exit(0)
            # 精确复现 断点剖析问题.txt：模型尝试 run_command("ls -la ...") 被无头模式自动拒绝
            print(json.dumps({{"event": "init", "init": {{"model": "gemini-4-neon-high", "tools": ["run_command"]}}}}))
            print(json.dumps({{"event": "step_update", "step_update": {{"step_index": 2, "state": "ERROR",
                  "step_type": "tool", "tool_name": "run_command"}}}}))
            print(json.dumps({{"event": "result", "result": {{"status": "SUCCESS", "response": "", "num_turns": 1,
                  "denied_actions": [{{"tool_name": "run_command"}}],
                  "usage": {{"input_tokens": 60516, "output_tokens": 520, "thinking_tokens": 463}}}}}}))
            print('jetski: no output produced — a tool required the "command" permission that headless mode cannot prompt for, so it was auto-denied.', file=sys.stderr)
            sys.exit(0)
        if mode == "error_json_truncated":
            # 精确复现 error.txt 场景 1：模型返回 error=input_truncated JSON 对象
            err_obj = {{
                "error": "input_truncated",
                "message": "本轮输入在 <task> 部分的“第1阶·证明”处发生截断（<truncated 105651 bytes>），导致后续任务指令与 Schema 缺失。",
                "action_needed": "请压缩前序阶次分析体积后重试。",
            }}
            print(json.dumps({{"event": "result", "result": {{"status": "SUCCESS", "structured_output": err_obj}}}}, ensure_ascii=False))
            sys.exit(0)
        if mode == "plain_text_truncated":
            # 精确复现 error.txt 场景 2：模型输出纯文本截断拒答
            msg = "输入的 `<task>` 部分在 `第2阶·生成` 处发生截断（`<truncated 44163 bytes>`），导致后续任务指令与 JSON Schema 均未被传入。"
            print(json.dumps({{"event": "result", "result": {{"status": "SUCCESS", "response": msg}}}}, ensure_ascii=False))
            sys.exit(0)
    sys.exit(2)
''').lstrip()


@pytest.fixture
def edge_cli(tmp_path, monkeypatch):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    for name in ("agy", "codex"):
        p = bindir / name
        p.write_text(EDGE_CLI.format(python=sys.executable), encoding="utf-8")
        p.chmod(p.stat().st_mode | stat.S_IEXEC)
    log = tmp_path / "calls.json"
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_LOG", str(log))

    def use(provider: str, mode: str):
        if log.exists():
            log.unlink()
        monkeypatch.setenv("FAKE_MODE", mode)
        monkeypatch.setattr(settings, "provider", provider)
        return lambda: json.loads(log.read_text()) if log.exists() else []
    return use


def test_agy_stream_fallback_and_str_structured_output(edge_cli):
    edge_cli("agy_cli", "stream_only")
    assert llm.make_client().call_tool(**KW) == {"thesis": "来自流"}

    edge_cli("agy_cli", "str_structured")
    assert llm.make_client().call_tool(**KW) == {"thesis": "字符串结构化"}

    edge_cli("agy_cli", "nested_content")
    assert llm.make_client().call_tool(**KW) == {"thesis": "分段正文"}


def test_agy_empty_result_and_embedded_quota_not_misdiagnosed(edge_cli):
    calls = edge_cli("agy_cli", "empty_result")
    with pytest.raises(LLMError) as ei:
        llm.make_client().call_tool(**KW)
    assert "result 事件为空" in str(ei.value) and len(calls()) == 1

    calls = edge_cli("agy_cli", "embedded_quota")
    with pytest.raises(LLMError) as ei:
        llm.make_client().call_tool(**KW)
    assert health.classify(ei.value) == "quota_exhausted"
    assert len(calls()) == 1  # 识别到内嵌额度报错，立刻停下，绝不浪费 2 次重试

    calls = edge_cli("agy_cli", "empty_thinking_budget")
    with pytest.raises(LLMError) as ei:
        llm.make_client().call_tool(**KW)
    assert "思考耗尽了输出额度" in str(ei.value) and "think=16000" in str(ei.value)
    assert ei.value.detail and "[stream_tail]" in ei.value.detail
    assert len(calls()) == 2

    calls = edge_cli("agy_cli", "safety_stop")
    with pytest.raises(LLMError) as ei:
        llm.make_client().call_tool(**KW)
    assert health.classify(ei.value) == "blocked" and len(calls()) == 1


def test_agy_tool_auto_denied_recovery_and_prompts_never_invite_tool_calls(edge_cli):
    from app.orders import FRAMEWORK_PRIMER, ORDER_BY_LEVEL
    from app.pipeline import Pipeline

    # 1. 系统提示与各阶任务绝不再包含诱导 CLI 找工具的“请调用工具”
    assert "调用指定工具" not in FRAMEWORK_PRIMER
    doc = parse_pasted("测试短文。", "测试")
    pipe = Pipeline("test-job", doc, {"provider": "fake", "model": "fake"})
    p4 = pipe.build_prompt(ORDER_BY_LEVEL[4], round_no=1)
    assert "请调用工具" not in p4 and "order_4_reflexive" not in p4

    # 2. 精确复现 断点剖析问题.txt：首轮尝试 run_command 被无头模式自动拒绝 → 自动发严禁工具警告并重试成功
    calls = edge_cli("agy_cli", "tool_denied_then_ok")
    c = llm.make_client()
    events = []
    c.on_event = lambda msg, level="warn": events.append(msg)
    assert c.call_tool(**KW) == {"thesis": "禁工具后成功"}
    log = calls()
    assert len(log) == 2
    first_content = json.loads(log[0]["stdin"])["message"]["content"]
    second_content = json.loads(log[1]["stdin"])["message"]["content"]
    assert "order_1_proof" not in first_content and "严禁调用任何工具" in first_content
    assert "严重警告：严禁调用任何工具" in second_content and "run_command" in second_content
    assert any("run_command" in e for e in events)

    # 3. 若两次仍被拒绝，报错精确指出违规工具名与处理建议（而非模糊的“可能是输入过大”）
    calls = edge_cli("agy_cli", "tool_denied_twice")
    with pytest.raises(LLMError) as ei:
        llm.make_client().call_tool(**KW)
    msg = str(ei.value)
    assert "run_command" in msg and "无头模式自动拒绝" in msg and "换模型继续" in msg
    assert ei.value.detail and "denied=run_command" in ei.value.detail and len(calls()) == 2


def test_agy_native_non_json_repairs_in_two_calls_and_keeps_native_schema(edge_cli):
    calls = edge_cli("agy_cli", "prose_then_ok")
    c = llm.make_client()
    assert c.call_tool(**KW) == {"thesis": "修复成功"}
    assert len(calls()) == 2  # 仅 2 次调用（不再 3 次）
    assert c.native_schema is True  # 不永久关闭原生 Schema


def test_agy_transient_disconnect_auto_retries(edge_cli, monkeypatch):
    calls = edge_cli("agy_cli", "transient_once")
    c = llm.make_client()
    monkeypatch.setattr(c, "_retry_delay", lambda attempt: 0.01)
    events = []
    c.on_event = lambda msg, level="warn": events.append(msg)
    assert c.call_tool(**KW) == {"thesis": "重连成功"}
    assert len(calls()) == 2 and any("自动重试" in e for e in events)


def test_codex_stdout_fallback_and_noisy_usage_limit(edge_cli):
    edge_cli("codex_cli", "stdout_fallback")
    assert llm.make_client().call_tool(**KW) == {"thesis": "来自stdout"}

    calls = edge_cli("codex_cli", "noisy_limit")
    with pytest.raises(LLMError) as ei:
        llm.make_client().call_tool(**KW)
    assert health.classify(ei.value) == "quota_exhausted"
    assert "额度" in str(ei.value) and ei.value.detail and len(calls()) == 1

    # 精确复现 报错.txt：codex exec 把超长提示词回显到 stderr，旧代码被 [:900] 截在 `warning: Codex could not`
    calls = edge_cli("codex_cli", "echoed_prompt_limit")
    big_doc = "<document>" + ("万历十五年 error invalid limit " * 300) + "</document>"
    with pytest.raises(LLMError) as ei:
        llm.make_client().call_tool(**{**KW, "document": big_doc})
    msg = str(ei.value)
    assert "【执行约束】" not in msg  # 回显提示词已被剥离
    assert "You've hit your usage limit" in msg  # 真正报错完整保留
    assert health.classify(ei.value) == "quota_exhausted"  # 不再落入“未知错误”
    assert ei.value.detail and "【执行约束】" not in ei.value.detail and len(calls()) == 1


def test_cli_cancel_terminates_hung_subprocess_immediately(edge_cli):
    edge_cli("agy_cli", "hang")
    c = llm.make_client()
    cancelled = threading.Event()
    c.cancel_check = cancelled.is_set

    def trigger():
        time.sleep(0.35)
        cancelled.set()

    threading.Thread(target=trigger, daemon=True).start()
    t0 = time.monotonic()
    with pytest.raises(Cancelled):
        c.call_tool(**KW)
    assert time.monotonic() - t0 < 3.0  # 立刻杀掉 30 秒卡死进程


# ---------------------------------------------------------------- 断点续跑（流水线 + API）
def test_checkpoint_resume_during_chunked_digest(monkeypatch):
    """长书分块摘要在第 3 块因额度耗尽中断 → 续跑时完全跳过前 2 块，总调用数零浪费。"""
    orig = FakeClient.call_tool
    digest_prompts: list[str] = []
    state = {"fail_on_digest": 3}

    def flaky(self, **kw):
        if kw.get("tool_name") == "digest_chunk":
            digest_prompts.append(kw.get("prompt", ""))
            if state["fail_on_digest"] and len(digest_prompts) == state["fail_on_digest"]:
                state["fail_on_digest"] = 0
                raise LLMError("You've hit your usage limit", kind="quota_exhausted", detail="[stderr] 429 quota")
        return orig(self, **kw)

    monkeypatch.setattr(FakeClient, "call_tool", flaky)
    old_direct, old_chunk = settings.max_direct_chars, settings.chunk_chars
    settings.max_direct_chars, settings.chunk_chars = 3000, 1500
    try:
        from app.store import store
        text = ("第一段论述与机制分析。" * 60 + "\n\n") * 12  # ~7000 字符 → 约 5 块
        doc = parse_pasted(text, "长书断点测试")
        job = store.create({"title": doc.title, "source": doc.source, "media_type": doc.media_type,
                            "char_count": doc.char_count, "meta": {}, "excerpt": doc.text[:100]},
                           {"max_rounds": 1, "provider": "fake", "model": "fake"}, [o.public() for o in ORDERS])
        jid = job["id"]
        store.save_text(jid, doc.text)

        # 第一次运行：在第 3 块中断
        run_job(jid, doc, {"max_rounds": 1, "provider": "fake", "model": "fake"})
        j1 = store.get(jid)
        assert j1["status"] == "error" and j1["error_kind"] == "quota_exhausted"
        assert j1["error_detail"] == "[stderr] 429 quota"
        d_cp = j1["checkpoint"]["digest"]
        assert d_cp["mode"] == "chunked" and sorted(d_cp["notes"].keys()) == ["1", "2"]
        ri = summarize_checkpoint(j1)
        assert ri["resumable"] and ri["has_progress"] and "2/" in ri["summary"]
        calls_before = j1["usage"]["calls"]
        assert calls_before >= 2

        # 续跑：只跑剩余分块 + 0~4 阶 + 综合，不重跑第 1、2 块
        run_job(jid, doc, {"max_rounds": 1, "provider": "fake", "model": "fake"}, resume=True)
        j2 = store.get(jid)
        assert j2["status"] == "done", j2.get("error")
        assert j2["synthesis"] and j2["progress"] == 1.0
        assert j2["checkpoint"]["digest"]["done"] is True
        # 第 1、2 块各只调用 1 次，第 3 块失败 1 次 + 续跑成功 1 次，剩余块各 1 次 → 绝无重跑第 1、2 块
        total_chunks = d_cp["total_chunks"]
        assert len(digest_prompts) == total_chunks + 1
        assert j2["usage"]["calls"] > calls_before
        store.delete(jid)
    finally:
        settings.max_direct_chars, settings.chunk_chars = old_direct, old_chunk


def test_checkpoint_resume_mid_reflexive_revision_round(monkeypatch):
    """第 1 轮四阶下达 [1, 2] 修订指令，1 阶修完、2 阶失败 → 续跑时不重跑四阶和 1 阶，精准从 2 阶继续。"""
    orig = FakeClient.call_tool
    order_calls: list[str] = []
    fail_once = {"o2_rev": True}

    def flaky(self, **kw):
        tn = kw.get("tool_name", "")
        order_calls.append(tn)
        if tn == "order_2_generative" and "修订任务" in kw.get("prompt", "") and fail_once["o2_rev"]:
            fail_once["o2_rev"] = False
            raise LLMError("RESOURCE_EXHAUSTED: quota exceeded")
        # 模拟续跑后的第二轮四阶收敛
        out = orig(self, **kw)
        if tn == "order_4_reflexive" and "第 2 轮审计" in kw.get("prompt", ""):
            out["revision_directives"] = []
            out["converged"] = True
        return out

    monkeypatch.setattr(FakeClient, "call_tool", flaky)
    from app.store import store
    doc = parse_pasted("道路扩容会诱发需求，进而再次导致拥堵。", "反身中途断点测试")
    job = store.create({"title": doc.title, "source": doc.source, "media_type": doc.media_type,
                        "char_count": doc.char_count, "meta": {}, "excerpt": doc.text[:100]},
                       {"max_rounds": 3, "provider": "fake", "model": "fake"}, [o.public() for o in ORDERS])
    jid = job["id"]

    run_job(jid, doc, {"max_rounds": 3, "provider": "fake", "model": "fake"})
    j1 = store.get(jid)
    assert j1["status"] == "error" and j1["error_kind"] == "quota_exhausted"
    rcp = j1["checkpoint"]["reflexive"]
    assert rcp["round"] == 1 and rcp["audit_done"] is True and rcp["changed"] == [1] and rcp["next_level"] == 2
    assert len(j1["orders"]["1"]["versions"]) == 2
    assert len(j1["orders"]["2"]["versions"]) == 1

    before_len = len(order_calls)
    run_job(jid, doc, {"max_rounds": 3, "provider": "fake", "model": "fake"}, resume=True)
    j2 = store.get(jid)
    assert j2["status"] == "done", j2.get("error")
    resumed_calls = order_calls[before_len:]
    # 续跑后的第一通调用必须直接是 2 阶修订（跳过 0/1/2/3 初始、跳过第 1 轮四阶、跳过第 1 轮 1 阶修订）
    assert resumed_calls[0] == "order_2_generative"
    assert resumed_calls[1] == "order_4_reflexive"
    assert resumed_calls[2] == "synthesis"
    assert len(j2["orders"]["1"]["versions"]) == 2  # 没有多出重复版本
    assert len(j2["orders"]["2"]["versions"]) == 2
    assert len(j2["rounds"]) == 2 and j2["rounds"][1]["converged"] is True
    store.delete(jid)


def test_resume_api_permissions_and_model_handoff(tmp_path, monkeypatch):
    """HTTP /api/jobs/{id}/resume：权限保护、原位续跑、跨模型接力，以及访客视图隐藏内部断点。"""
    monkeypatch.setattr(store_mod, "LEGACY_DIRS", [])
    st = store_mod.JobStore(tmp_path / "data" / "jobs")
    monkeypatch.setattr(main, "store", st)
    monkeypatch.setattr("app.pipeline.store", st)
    monkeypatch.setattr("app.runner.store", st)

    text = "城市交通拥堵的根源在于诱发需求与定价缺位。" * 10
    doc = parse_pasted(text, "接力续跑测试")
    # 构造一条历史中断记录（无 checkpoint 字段，模拟升级前的旧中断记录，已完成 0、1 阶）
    job = st.create({"title": doc.title, "source": doc.source, "media_type": doc.media_type,
                     "char_count": doc.char_count, "meta": {}, "excerpt": doc.text[:100]},
                    {"max_rounds": 1, "provider": "fake", "model": "sim-429"}, [o.public() for o in ORDERS])
    jid = job["id"]
    st.save_text(jid, doc.text)
    o0 = FakeClient("fake").call_tool(tool_name="order_0_genre", schema=ORDERS[0].schema)
    o1 = FakeClient("fake").call_tool(tool_name="order_1_proof", schema=ORDERS[1].schema)
    st.mutate(jid, lambda j: (
        j["orders"].update({
            "0": {"versions": [{"round": 0, "output": o0, "directives": [], "upstream_changed": []}], "current": o0},
            "1": {"versions": [{"round": 0, "output": o1, "directives": [], "upstream_changed": []}], "current": o1},
        }),
        j.update(status="error", error="限流中断", error_kind="rate_limited", error_detail="raw stderr"),
    ))

    admin = TestClient(main.app, client=("127.0.0.1", 50000))
    guest = TestClient(main.app, client=("203.0.113.9", 50000))

    # 权限校验：访客 401，跨站 403
    assert guest.post(f"/api/jobs/{jid}/resume", json={}).status_code == 401
    assert admin.post(f"/api/jobs/{jid}/resume", json={}, headers={"Origin": "https://evil.example"}).status_code == 403

    # 管理员详情包含 resume_info
    detail = admin.get(f"/api/jobs/{jid}").json()
    assert detail["resume_info"]["resumable"] is True
    assert "0阶、1阶" in detail["resume_info"]["summary"]

    # 切换模型接力续跑（从 sim-429 切到 fake）
    r = admin.post(f"/api/jobs/{jid}/resume", json={"provider": "fake", "model": "fake"})
    assert r.status_code == 200, r.text
    assert r.json()["switched"] is True

    # 等待完成
    end = time.time() + 20
    while time.time() < end:
        cur = admin.get(f"/api/jobs/{jid}").json()
        if cur["status"] not in ("queued", "running"):
            break
        time.sleep(0.1)
    assert cur["status"] == "done", cur.get("error")
    assert cur["options"]["original_model"] == "sim-429"
    assert cur["options"]["model"] == "fake"
    assert len(cur["checkpoint"]["handoffs"]) == 1
    assert len(cur["orders"]["0"]["versions"]) == 1  # 旧的 0 阶被复用，未重跑
    assert len(cur["orders"]["1"]["versions"]) == 1  # 旧的 1 阶被复用，未重跑
    assert cur["synthesis"]

    # 完成后再点继续 → 400
    assert admin.post(f"/api/jobs/{jid}/resume", json={}).status_code == 400

    # 访客看到的已完成记录绝不泄露 checkpoint 与 error_detail
    gview = guest.get(f"/api/jobs/{jid}").json()
    assert "checkpoint" not in gview and "error_detail" not in gview and "resume_info" not in gview


# ---------------------------------------------------------------- 超大文本无损稳定引擎（五大支柱）
def test_chunk_text_enforces_utf8_byte_cap_on_dense_chinese():
    from app.ingest import chunk_text, utf8_len

    # 混合多段落 + 单个超大中文段落（无空行，按句末切分）
    paras = [("这是第%d段的深度论证，包含因果机制与反馈回路。" % i) * 35 for i in range(1, 7)]
    huge_single = "单段超长叙述，探讨制度演化与学习闭环。" * 180
    text = "\n\n".join(paras + [huge_single])

    chunks = chunk_text(text, 60_000, max_bytes=3_000)
    assert len(chunks) >= 6
    assert all(utf8_len(c) <= 3_000 for c in chunks)
    assert all(len(c) <= 60_000 for c in chunks)
    # 全部内容完整覆盖、无多字节字符劈裂
    assert "这是第1段" in chunks[0] and "单段超长叙述" in chunks[-1]


def test_validate_tool_output_rejects_error_txt_and_plain_text_truncation(edge_cli):
    from app.orders import ORDER_BY_LEVEL

    # 1. 模型返回 error.txt 中的 JSON 错误对象 → 绝不静默当成分析结果，归类为 input_too_large 且只调用 1 次
    calls = edge_cli("agy_cli", "error_json_truncated")
    with pytest.raises(LLMError) as ei:
        llm.make_client().call_tool(**{**KW, "schema": ORDER_BY_LEVEL[4].schema})
    assert health.classify(ei.value) == "input_too_large"
    assert "截断" in str(ei.value) and len(calls()) == 1

    # 2. 模型输出 error.txt 中的纯文本截断拒答 → 立刻识别为 input_too_large，不浪费修复重试
    calls = edge_cli("agy_cli", "plain_text_truncated")
    with pytest.raises(LLMError) as ei:
        llm.make_client().call_tool(**{**KW, "schema": ORDER_BY_LEVEL[4].schema})
    assert health.classify(ei.value) == "input_too_large"
    assert len(calls()) == 1

    # 3. 正式多字段分析 Schema 与输出完全零交集 → 拒绝保存
    with pytest.raises(LLMError) as ei:
        llm.validate_tool_output({"unexpected": "hello"}, ORDER_BY_LEVEL[1].schema, "Test")
    assert health.classify(ei.value) == "invalid_output"


def test_agy_large_book_enforces_budget_pyramid_distillation_and_shared_cache(tmp_path, monkeypatch):
    """端到端模拟超大中文书通过 agy_cli：
    1) 严格验证每一次 stdin UTF-8 字节数都不超过 agy_max_input_bytes（远低于 128 KiB），且末尾指令 100% 完整；
    2) 验证多级金字塔压缩与前序阶次渐进语义蒸馏自动触发；
    3) 验证同书第二次建任务命中本地共享摘要缓存，0 次重复分块调用。
    """
    monkeypatch.setattr(store_mod, "LEGACY_DIRS", [])
    st = store_mod.JobStore(tmp_path / "data" / "jobs")
    monkeypatch.setattr("app.pipeline.store", st)

    root = Path(__file__).resolve().parent.parent
    bindir = tmp_path / "bin"
    bindir.mkdir()
    log_path = tmp_path / "agy_calls.jsonl"
    # 假 agy 二进制：根据 --json-schema 返回“肥大”合法结构（模拟真实长书剖析动辄每阶 10-20 KB 的输出），
    # 并把每次调用的 stdin UTF-8 字节数与完整性记入日志
    fake_agy = textwrap.dedent(f'''
        #!{sys.executable}
        import json, os, sys
        sys.path.insert(0, {str(root)!r})
        from app.llm import _fake_from_schema

        args = sys.argv[1:]
        stdin = sys.stdin.read()
        stdin_bytes = len(stdin.encode("utf-8"))
        msg = json.loads(stdin.strip().splitlines()[0])
        content = msg["message"]["content"]
        schema_path = args[args.index("--json-schema") + 1] if "--json-schema" in args else None
        schema = json.load(open(schema_path, encoding="utf-8")) if schema_path else {{}}
        props = schema.get("properties") or {{}}

        with open(os.environ["AGY_AUDIT_LOG"], "a", encoding="utf-8") as fp:
            fp.write(json.dumps({{
                "stdin_bytes": stdin_bytes,
                "has_task_end": "</task>" in content,
                "has_no_tools": "严禁调用任何工具" in content,
                "is_digest": "section_summary" in props,
                "is_order4": "revision_directives" in props,
                "is_synth": "executive_summary" in props,
            }}) + "\\n")

        # 若超出 128 KiB 硬上限，直接模拟真实 agy 截断报错
        if stdin_bytes > 131072:
            out = {{"error": "input_truncated", "message": f"<truncated {{stdin_bytes - 131072}} bytes>"}}
        else:
            out = _fake_from_schema(schema)
            # 故意把每个字段填长，制造真实长书“前序阶次动辄数万字节”的压强
            pad = "这是一段面向全书机制与制度结构的详尽分析论证。" * 14
            if "section_summary" in out:
                out["section_summary"] = pad
                out["claims"] = [pad[:180] for _ in range(5)]
                out["mechanisms"] = [pad[:180] for _ in range(4)]
            elif "order_profile" in out:
                out["thesis"] = pad
                out["central_question"] = pad
                for k in ("o1", "o2", "o3", "o4"):
                    out["order_profile"][k].update(presence="显性", score=0.8, rationale=pad)
            elif "propositions" in out:
                out["summary"] = pad
                out["propositions"] = [
                    {{"id": f"P{{i}}", "statement": pad[:200], "kind": "因果性", "role": "主论点"}} for i in range(1, 12)
                ]
                out["arguments"] = [
                    {{"id": f"A{{i}}", "conclusion": f"P{{i}}", "premises": [pad[:120]], "inference": "归纳",
                      "hidden_assumptions": [pad[:120]], "evidence_used": pad * 2, "validity": 0.8,
                      "soundness": 0.75, "assessment": pad[:200]}}
                    for i in range(1, 9)
                ]
            elif "state_variables" in out:
                out["summary"] = pad
                out["rules"] = [{{"id": f"R{{i}}", "rule": pad[:200], "kind": "制度", "source": "原文明示"}} for i in range(1, 10)]
                out["feedback_loops"] = [{{"id": f"L{{i}}", "type": "增强", "path": ["A", "B", "A"], "story": pad[:200]}} for i in range(1, 6)]
            elif "uncertain_elements" in out:
                out["summary"] = pad
                out["text_self_revision"] = pad
                out["update_rules"] = [{{"trigger": pad[:150], "updates": pad[:150], "method": "贝叶斯"}} for i in range(1, 7)]
            elif "revision_directives" in out:
                out["revision_directives"] = []
                out["converged"] = True
                out["summary"] = pad

        res = {{"status": "SUCCESS", "num_turns": 1, "structured_output": out,
               "usage": {{"input_tokens": 500, "output_tokens": 120}}}}
        print(json.dumps({{"event": "result", "result": res}}, ensure_ascii=False))
        sys.exit(0)
    ''').lstrip()
    agy_exe = bindir / "agy"
    agy_exe.write_text(fake_agy, encoding="utf-8")
    agy_exe.chmod(agy_exe.stat().st_mode | stat.S_IEXEC)

    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("AGY_AUDIT_LOG", str(log_path))
    monkeypatch.setattr(settings, "provider", "agy_cli")
    monkeypatch.setattr(settings, "agy_session_mode", False)  # 测试无状态退化路径（如 AGY_SESSION_MODE=0 或超 1M 窗口）
    monkeypatch.setattr(settings, "agy_max_input_bytes", 38_000)
    monkeypatch.setattr(settings, "cli_call_cooldown", 0)  # 测试不等待真实时钟

    # 构造 ~45,000 中文字符（~135 KB UTF-8，远超 38 KB 预算 → 触发分块 + 多级金字塔 + 语义蒸馏）
    book_text = "\n\n".join(
        f"第{ch}章：关于制度激励、反馈回路与误差学习的实证考察。" + ("历史案例与论证过程显示了结构性演化规律。" * 35)
        for ch in range(1, 65)
    )
    doc = parse_pasted(book_text, "超大部头测试书")

    # 第 1 次剖析：完整走通分块 → 金字塔 → 0~4 阶（含蒸馏）→ 综合
    j1_init = st.create({"title": doc.title, "source": doc.source, "media_type": doc.media_type,
                         "char_count": doc.char_count, "meta": {}, "excerpt": doc.text[:100]},
                        {"max_rounds": 1, "provider": "agy_cli"}, [o.public() for o in ORDERS])
    run_job(j1_init["id"], doc, {"max_rounds": 1, "provider": "agy_cli"})
    j1 = st.get(j1_init["id"])
    assert j1["status"] == "done", j1.get("error")
    assert j1["synthesis"] and j1["checkpoint"]["digest"]["done"] is True
    assert j1["checkpoint"]["digest"].get("pyramid"), "超预算分块摘要应自动触发金字塔压缩"
    assert j1.get("fidelity", {}).get("lossless") is False  # 如实标注非无损全量

    calls1 = [json.loads(ln) for ln in log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(calls1) >= 10
    # 核心硬保证：每一次经 stdin 发给 agy 的实际字节数严格 <= 预算（且远小于 128 KiB），且末尾指令完整
    assert all(c["stdin_bytes"] <= 38_000 for c in calls1), f"超预算调用: {[c['stdin_bytes'] for c in calls1]}"
    assert all(c["has_task_end"] and c["has_no_tools"] for c in calls1)
    events1 = " ".join(e["msg"] for e in j1["events"])
    assert ("精简结构" in events1) or ("高密度语义卡片" in events1) or ("紧凑文档摘要" in events1)

    # 第 2 次剖析同一本书（全新任务 ID）：应命中共享长书摘要缓存，0 次 digest 调用！
    log_path.unlink()
    j2_init = st.create({"title": doc.title, "source": doc.source, "media_type": doc.media_type,
                         "char_count": doc.char_count, "meta": {}, "excerpt": doc.text[:100]},
                        {"max_rounds": 1, "provider": "agy_cli"}, [o.public() for o in ORDERS])
    run_job(j2_init["id"], doc, {"max_rounds": 1, "provider": "agy_cli"})
    j2 = st.get(j2_init["id"])
    assert j2["status"] == "done", j2.get("error")
    calls2 = [json.loads(ln) for ln in log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert sum(1 for c in calls2 if c["is_digest"]) == 0, "第二次剖析同书应完全复用共享摘要与金字塔缓存"
    assert any("命中长书摘要缓存" in e["msg"] for e in j2["events"])


def test_reactive_self_healing_shrinks_budget_on_unexpected_truncation(tmp_path, monkeypatch):
    """即使后端存在未知的更低截断上限，收到 input_too_large 后流水线自动收紧预算、重压缩并自愈成功。"""
    monkeypatch.setattr(store_mod, "LEGACY_DIRS", [])
    st = store_mod.JobStore(tmp_path / "data" / "jobs")
    monkeypatch.setattr("app.pipeline.store", st)

    orig = FakeClient.call_tool
    saw_shrink_retry = {"triggered": 0, "sizes": []}

    def hidden_cap_call(self, **kw):
        doc_s = kw.get("document") or ""
        prompt_s = kw.get("prompt") or ""
        total_b = len((doc_s + prompt_s).encode("utf-8"))
        if kw.get("tool_name") == "order_4_reflexive":
            saw_shrink_retry["sizes"].append(total_b)
            # 模拟未知的隐藏 22 KB 上限：首次超限返回 error.txt 同款截断错误
            if total_b > 22_000:
                saw_shrink_retry["triggered"] += 1
                raise LLMError("输入过长被截断：<truncated 15000 bytes>", kind="input_too_large")
        out = orig(self, **kw)
        if kw.get("tool_name") == "order_0_genre":
            for k in ("o1", "o2", "o3", "o4"):
                out["order_profile"][k].update(presence="显性", score=0.8)
        elif kw.get("tool_name") == "order_1_proof":
            out["summary"] = "详尽论证分析。" * 600
        elif kw.get("tool_name") == "order_2_generative":
            out["summary"] = "详尽生成机制。" * 600
        elif kw.get("tool_name") == "order_4_reflexive":
            out["revision_directives"] = []
            out["converged"] = True
        return out

    monkeypatch.setattr(FakeClient, "call_tool", hidden_cap_call)
    doc = parse_pasted("核心论述与动态反馈机制。" * 300, "自愈测试")
    job = st.create({"title": doc.title, "source": doc.source, "media_type": doc.media_type,
                     "char_count": doc.char_count, "meta": {}, "excerpt": doc.text[:100]},
                    {"max_rounds": 1, "provider": "fake", "model": "fake"}, [o.public() for o in ORDERS])
    run_job(job["id"], doc, {"max_rounds": 1, "provider": "fake", "model": "fake"})
    done = st.get(job["id"])
    assert done["status"] == "done", done.get("error")
    assert saw_shrink_retry["triggered"] >= 1
    assert saw_shrink_retry["sizes"][-1] < saw_shrink_retry["sizes"][0]
    assert any("自动收紧单次输入预算" in e["msg"] for e in done["events"])


def test_resume_auto_repairs_polluted_error_checkpoint_and_recompresses_legacy_digest(tmp_path, monkeypatch):
    """模拟升级前因 error.txt 损坏的旧记录：
    - digest.done=True 但保存了 5 块很大的 indent=1 旧摘要（无 chunk_max_bytes）；
    - orders["4"] 误存了 {"error": "input_truncated", ...}，并写入了一轮假收敛 rounds[0]；
    续跑时应自动清除被污染的四阶与假收敛轮次、复用 0~3 阶与全部 5 块一级摘要、自动补做金字塔压缩并完成任务。
    """
    monkeypatch.setattr(store_mod, "LEGACY_DIRS", [])
    st = store_mod.JobStore(tmp_path / "data" / "jobs")
    monkeypatch.setattr("app.pipeline.store", st)

    text = "\n\n".join(f"第{i}节：" + ("系统演化与反身审视。" * 80) for i in range(1, 16))
    doc = parse_pasted(text, "旧断点自修测试")
    from app.ingest import chunk_text
    legacy_chunks = chunk_text(doc.text, 3_000)
    big_note_body = json.dumps({
        "section_summary": "详尽分块摘要。" * 80,
        "claims": ["核心主张。" * 30] * 4,
        "arguments_and_evidence": ["证据。" * 30] * 3,
        "mechanisms": ["机制。" * 30] * 3,
        "revisions_and_uncertainty": ["不确定性。" * 20] * 2,
        "goals_values_actors": ["目标。" * 20] * 2,
        "key_quotes": [{"quote": "短引", "location": "p.1"}],
    }, ensure_ascii=False, indent=1)
    legacy_notes = {
        str(i): f"<section index=\"{i}\" of=\"{len(legacy_chunks)}\">\n{big_note_body}\n</section>"
        for i in range(1, len(legacy_chunks) + 1)
    }

    fake_c = FakeClient("fake")
    o0 = fake_c.call_tool(tool_name="order_0_genre", schema=ORDERS[0].schema)
    o1 = fake_c.call_tool(tool_name="order_1_proof", schema=ORDERS[1].schema)
    o2 = fake_c.call_tool(tool_name="order_2_generative", schema=ORDERS[2].schema)
    o3 = fake_c.call_tool(tool_name="order_3_learning", schema=ORDERS[3].schema)
    polluted_o4 = {"error": "input_truncated", "message": "本轮输入在 <task> 处发生截断（<truncated 105651 bytes>）"}

    job = st.create({"title": doc.title, "source": doc.source, "media_type": doc.media_type,
                     "char_count": doc.char_count, "meta": {}, "excerpt": doc.text[:100]},
                    {"max_rounds": 1, "provider": "fake", "model": "fake"}, [o.public() for o in ORDERS])
    jid = job["id"]
    st.mutate(jid, lambda j: (
        j["orders"].update({
            "0": {"versions": [{"round": 0, "output": o0, "directives": [], "upstream_changed": []}], "current": o0},
            "1": {"versions": [{"round": 0, "output": o1, "directives": [], "upstream_changed": []}], "current": o1},
            "2": {"versions": [{"round": 0, "output": o2, "directives": [], "upstream_changed": []}], "current": o2},
            "3": {"versions": [{"round": 0, "output": o3, "directives": [], "upstream_changed": []}], "current": o3},
            "4": {"versions": [{"round": 1, "output": polluted_o4, "directives": [], "upstream_changed": []}], "current": polluted_o4},
        }),
        j["rounds"].append({"round": 1, "converged": False, "directives": [], "revised_orders": [], "stop_reason": "四阶判定已收敛"}),
        j.__setitem__("checkpoint", {
            "version": 1,
            "digest": {
                "mode": "chunked", "max_direct_chars": 2_000, "chunk_chars": 3_000,
                "total_chunks": len(legacy_chunks), "notes": legacy_notes, "done": True,
            },
        }),
        j.update(status="error", error="综合阶段截断失败", error_kind="input_too_large"),
    ))

    # 1. summarize_checkpoint 应识别出四阶被污染，next_step 应指向第四阶而非“跨阶综合”
    ri = summarize_checkpoint(st.get(jid))
    assert "第四阶" in ri["next_step"]

    # 2. 续跑时给 FakeClient 模拟 40 KB 字节预算，验证零重跑 0~3 阶、零重读原始分块、自动补做金字塔、重跑干净四阶与综合
    orig = FakeClient.call_tool
    called_tools: list[str] = []

    def tracking_call(self, **kw):
        called_tools.append(kw.get("tool_name", ""))
        out = orig(self, **kw)
        if kw.get("tool_name") == "order_4_reflexive":
            out["revision_directives"] = []
            out["converged"] = True
        return out

    monkeypatch.setattr(FakeClient, "call_tool", tracking_call)
    monkeypatch.setattr(FakeClient, "max_input_bytes", 40_000, raising=False)

    run_job(jid, doc, {"max_rounds": 1, "provider": "fake", "model": "fake"}, resume=True)
    repaired = st.get(jid)
    assert repaired["status"] == "done", repaired.get("error")
    assert "error" not in (repaired["orders"]["4"]["current"] or {})
    assert len(repaired["orders"]["4"]["versions"]) == 1  # 被污染的旧版本已剥离
    # 0~3 阶完全未重跑
    for old_t in ("order_0_genre", "order_1_proof", "order_2_generative", "order_3_learning"):
        assert old_t not in called_tools
    assert "order_4_reflexive" in called_tools and "synthesis" in called_tools
    # 原始分块全部复用，仅补做了少量金字塔汇总调用（远少于 len(legacy_chunks)）
    digest_calls = sum(1 for t in called_tools if t == "digest_chunk")
    assert 1 <= digest_calls < len(legacy_chunks)
    assert any("续跑自检" in e["msg"] and "异常错误对象" in e["msg"] for e in repaired["events"])


def test_adaptive_pacing_triggers_only_on_heavy_subscription_cli_calls(monkeypatch):
    from app.pipeline import Pipeline

    doc = parse_pasted("短文测试。", "节流测试")
    pipe = Pipeline("pace-test", doc, {"provider": "fake", "model": "fake"})
    sleeps: list[float] = []
    logs: list[str] = []
    monkeypatch.setattr(pipe, "_interruptible_sleep", lambda s: sleeps.append(s))
    monkeypatch.setattr(pipe, "log", lambda msg, level="info": logs.append(msg))
    monkeypatch.setattr(settings, "cli_call_cooldown", 2)

    # 非订阅 CLI：绝不休眠
    pipe._pace_after_call(50_000)
    pipe._pace_before_call()
    assert sleeps == []

    # 切换为订阅 CLI（agy_cli）：小包（<20 KB）不休眠；重包（>=20 KB）休眠 base_cd
    pipe.provider = "agy_cli"
    pipe._pace_after_call(5_000)
    pipe._pace_before_call()
    assert sleeps == []

    pipe._pace_after_call(45_000)
    pipe._pace_before_call()
    assert sleeps == [2.0]

    # 模拟发生 1 次瞬态限流重试：冷却自适应拉长 +5s（2 + 5 = 7s）
    pipe.client.transient_hits = 1
    pipe._pace_after_call(45_000)
    pipe._pace_before_call()
    assert sleeps[-1] == 7.0 and any("自适应限流保护" in m for m in logs)

    # 连续 3 次无故障成功：自适应冷却自动回落 -2s（2 + 3 = 5s）
    for _ in range(3):
        pipe._pace_after_call(45_000)
    pipe._pace_before_call()
    assert sleeps[-1] == 5.0


# ---------------------------------------------------------------- 真·全量无损流式会话引擎（路线 B2 + B1）
STATEFUL_AGY = r'''
#!{python}
import json, os, sys, uuid
from pathlib import Path
sys.path.insert(0, {root!r})
from app.llm import _fake_from_schema

args = sys.argv[1:]
def opt(flag):
    return args[args.index(flag) + 1] if flag in args else None

mode = os.environ.get("STATEFUL_MODE", "ok")
state_dir = Path(os.environ["STATEFUL_DIR"])
state_dir.mkdir(parents=True, exist_ok=True)
log_path = Path(os.environ["STATEFUL_LOG"])
ctrl_path = Path(os.environ["STATEFUL_CTRL"])
ctrl = json.loads(ctrl_path.read_text(encoding="utf-8")) if ctrl_path.exists() else {{}}

resume_id = opt("--resume")
effort = opt("--effort")
schema_path = opt("--json-schema")
schema = json.loads(Path(schema_path).read_text(encoding="utf-8")) if schema_path else None

# 与真实 agy 1.5.21 保持一致：强制校验 --json-schema 的 required/enum 唯一性（Draft 2020-12 metaschema）
def _check_unique(node):
    if isinstance(node, dict):
        req = node.get("required")
        if isinstance(req, list) and len(req) != len(set(req)):
            return "required has duplicate items"
        en = node.get("enum")
        if isinstance(en, list) and len(en) != len(set(en)):
            return "enum has duplicate items"
        for v in node.values():
            e = _check_unique(v)
            if e:
                return e
    elif isinstance(node, list):
        for v in node:
            e = _check_unique(v)
            if e:
                return e
    return ""

if schema is not None:
    if mode == "reject_schema_with_session_path":
        print(
            f'Error: invalid --json-schema: invalid JSON Schema standard validation: '
            f'"file:///var/lib/reflexive-reader/cli_sessions/agy_cli-test/schema.json#" '
            f"is not valid against metaschema: jsonschema validation failed with 'https://json-schema.org/draft/2020-12/schema#'",
            file=sys.stderr,
        )
        sys.exit(1)
    sch_err = _check_unique(schema)
    if sch_err:
        print(
            f'Error: invalid --json-schema: invalid JSON Schema standard validation: '
            f'"file://{{schema_path}}#" is not valid against metaschema ({{sch_err}})',
            file=sys.stderr,
        )
        sys.exit(1)

raw_lines = [ln for ln in sys.stdin.read().splitlines() if ln.strip()]
line_bytes = [len((ln + "\n").encode("utf-8")) for ln in raw_lines]
msgs = [json.loads(ln)["message"]["content"] for ln in raw_lines]

# 若不支持 --resume 模式，首次带 --resume 或灌书前报错
if mode == "no_resume" and resume_id:
    print("Error: unknown flag: --resume", file=sys.stderr)
    sys.exit(2)

# 加载或创建持久会话历史（真实模拟 agy 1.5.21 的 --resume 上下文记忆）
if resume_id:
    sess_file = state_dir / f"{{resume_id}}.json"
    if not sess_file.exists():
        print(f"error: conversation {{resume_id}} not found or expired", file=sys.stderr)
        sys.exit(1)
    history = json.loads(sess_file.read_text(encoding="utf-8"))
    conv_id = resume_id
else:
    conv_id = str(uuid.uuid4())
    history = []

# 按批次模拟中途限额中断（测试灌书断点续灌）
call_idx = int(ctrl.get("calls", 0)) + 1
ctrl["calls"] = call_idx
if ctrl.get("fail_on_call") == call_idx:
    ctrl["fail_on_call"] = 0
    ctrl_path.write_text(json.dumps(ctrl), encoding="utf-8")
    print("RESOURCE_EXHAUSTED: quota exceeded on batch", file=sys.stderr)
    sys.exit(1)
ctrl_path.write_text(json.dumps(ctrl), encoding="utf-8")

# 如果任何单行超过 128 KiB，严格模拟真实 agy 截断故障
if any(b > 131072 for b in line_bytes):
    bad_b = max(line_bytes)
    print(json.dumps({{"event": "result", "result": {{
        "status": "SUCCESS", "conversation_id": conv_id,
        "structured_output": {{"error": "input_truncated", "message": f"<truncated {{bad_b - 131072}} bytes>"}},
    }}}}, ensure_ascii=False))
    sys.exit(0)

# 逐轮执行：前 len-1 轮（或无 schema 的灌书轮）回复 OK，末轮有 schema 或文本 JSON 提示则返回合法结构化对象
print(json.dumps({{"event": "init", "conversation_id": conv_id, "init": {{"cwd": os.getcwd()}}}}))
needles = ["ALPHA_CH1", "BETA_CH25", "GAMMA_CH50", "OMEGA_CH70"]

for i, content in enumerate(msgs, 1):
    history.append({{"role": "user", "content": content}})
    is_last = (i == len(msgs))
    text_schema_mode = (is_last and schema is None and "【输出格式要求】" in content)
    if (is_last and schema is not None) or text_schema_mode:
        all_text = "\n".join(h["content"] for h in history)
        seen_needles = [k for k in needles if k in all_text]
        eff_schema = schema
        if eff_schema is None:
            from app.orders import ORDER_BY_LEVEL
            eff_schema = ORDER_BY_LEVEL[4].schema
        out = _fake_from_schema(eff_schema)
        pad = "全量无损上下文深度剖析论证段落。" * 10
        props = eff_schema.get("properties") or {{}}
        if "order_profile" in props:
            out["thesis"] = f"MARKE_O0:{{','.join(seen_needles)}}"
            for k in ("o1", "o2", "o3", "o4"):
                out["order_profile"][k].update(presence="显性", score=0.85, rationale=pad)
        elif "propositions" in props:
            out["summary"] = f"MARKER_O1_FULL_DETAIL:{{pad}}"
        elif "state_variables" in props:
            out["summary"] = f"MARKER_O2_FULL_DETAIL:{{pad}}"
        elif "uncertain_elements" in props:
            out["summary"] = f"MARKER_O3_FULL_DETAIL:{{pad}}"
        elif "revision_directives" in props:
            if mode == "two_rounds" and "第 2 轮审计" not in content:
                out["revision_directives"] = [
                    {{"target_order": 1, "directive": "补强反例检验", "reason": "一阶论证需完善", "severity": "major"}},
                    {{"target_order": 2, "directive": "补齐时滞反馈回路", "reason": "二阶回路缺时滞", "severity": "major"}},
                ]
                out["converged"] = False
            else:
                out["revision_directives"] = []
                out["converged"] = True
            out["summary"] = f"O4_NEEDLES={{','.join(seen_needles)}}"
        elif "executive_summary" in props:
            out["executive_summary"] = f"SYNTH_NEEDLES={{','.join(seen_needles)}}"
        history.append({{"role": "assistant", "content": json.dumps(out, ensure_ascii=False)}})
        res = {{
            "conversation_id": conv_id, "status": "SUCCESS", "num_turns": i,
            "response": json.dumps(out, ensure_ascii=False),
            "usage": {{"input_tokens": 1000 * i, "output_tokens": 200 * i, "thinking_tokens": 50 * i,
                      "cache_read_tokens": 800 * i if (resume_id or i > 1) else 0}},
        }}
        if schema is not None:
            res["structured_output"] = out
        print(json.dumps({{"event": "result", "result": res}}, ensure_ascii=False))
    else:
        history.append({{"role": "assistant", "content": "OK"}})
        res = {{
            "conversation_id": conv_id, "status": "SUCCESS", "num_turns": i,
            "response": "OK\n",
            "usage": {{"input_tokens": 1000 * i, "output_tokens": 20 * i, "thinking_tokens": 10 * i,
                      "cache_read_tokens": 800 * (i - 1) if i > 1 else 0}},
        }}
        print(json.dumps({{"event": "result", "result": res}}, ensure_ascii=False))

(state_dir / f"{{conv_id}}.json").write_text(json.dumps(history, ensure_ascii=False), encoding="utf-8")

all_hist = "\n".join(h["content"] for h in history)
with log_path.open("a", encoding="utf-8") as fp:
    fp.write(json.dumps({{
        "call_idx": call_idx,
        "conv_id": conv_id,
        "resume_id": resume_id or "",
        "effort": effort or "",
        "cwd": os.getcwd(),
        "msg_count": len(msgs),
        "line_bytes": line_bytes,
        "has_schema": schema is not None,
        "schema_keys": sorted((schema.get("properties") or {{}}).keys()) if schema else [],
        "seen_needles": [k for k in needles if k in all_hist],
        "has_o1_full": "MARKER_O1_FULL_DETAIL" in all_hist,
        "has_sync_header": any("需同步的完整前序阶次分析" in m for m in msgs),
    }}, ensure_ascii=False) + "\n")
sys.exit(0)
'''.lstrip()


def _install_stateful_agy(tmp_path: Path, monkeypatch, *, mode: str = "ok", fail_on_call: int = 0):
    root = Path(__file__).resolve().parent.parent
    bindir = tmp_path / "bin"
    bindir.mkdir(exist_ok=True)
    exe = bindir / "agy"
    exe.write_text(STATEFUL_AGY.format(python=sys.executable, root=str(root)), encoding="utf-8")
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    state_dir = tmp_path / "agy_sessions"
    log_path = tmp_path / "stateful_calls.jsonl"
    ctrl_path = tmp_path / "stateful_ctrl.json"
    ctrl_path.write_text(json.dumps({"calls": 0, "fail_on_call": fail_on_call}), encoding="utf-8")
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("STATEFUL_MODE", mode)
    monkeypatch.setenv("STATEFUL_DIR", str(state_dir))
    monkeypatch.setenv("STATEFUL_LOG", str(log_path))
    monkeypatch.setenv("STATEFUL_CTRL", str(ctrl_path))
    monkeypatch.setattr(settings, "provider", "agy_cli")
    monkeypatch.setattr(settings, "agy_session_mode", True)
    monkeypatch.setattr(settings, "agy_max_input_bytes", 38_000)
    monkeypatch.setattr(settings, "cli_call_cooldown", 0)
    return state_dir, log_path, ctrl_path


def _make_marker_book() -> str:
    chapters = []
    for ch in range(1, 71):
        tag = ""
        if ch == 1:
            tag = " [ALPHA_CH1] "
        elif ch == 25:
            tag = " [BETA_CH25] "
        elif ch == 50:
            tag = " [GAMMA_CH50] "
        elif ch == 70:
            tag = " [OMEGA_CH70] "
        chapters.append(
            f"第{ch}章{tag}关于制度演化、证明理性、动态反馈与反身框架的详实论述。"
            + ("文本系统性地记录了历史实证材料与因果机制推演过程。" * 28)
        )
    return "\n\n".join(chapters)


def test_agy_lossless_session_full_book_ingestion_mid_resume_and_cross_order_reuse(tmp_path, monkeypatch):
    """路线 B2 端到端验证：
    1) 整本书（~135 KB > 38 KB 单行上限）按段流式无损灌入同一会话（--effort low），不走摘要、不压语义卡片；
    2) 第 2 批灌书时模拟额度耗尽中断 → 续跑时通过 --resume 从断点段接着灌，绝不重灌前 3 段；
    3) 0~4 阶与综合全部通过 --resume 共享 100% 全量原文 + 100% 完整前序，四阶能完整看到首尾 4 个暗号；
    4) 报告保真元数据与导出 Markdown 准确标注“无损全量”。
    """
    from app.report_md import job_to_markdown

    monkeypatch.setattr(store_mod, "LEGACY_DIRS", [])
    st = store_mod.JobStore(tmp_path / "data" / "jobs")
    monkeypatch.setattr("app.pipeline.store", st)
    _, log_path, _ = _install_stateful_agy(tmp_path, monkeypatch, mode="ok", fail_on_call=2)

    doc = parse_pasted(_make_marker_book(), "全量无损会话测试书")
    job = st.create({"title": doc.title, "source": doc.source, "media_type": doc.media_type,
                     "char_count": doc.char_count, "meta": {}, "excerpt": doc.text[:100]},
                    {"max_rounds": 1, "provider": "agy_cli"}, [o.public() for o in ORDERS])
    jid = job["id"]

    # 第一次运行：第 1 批（3 段）成功持久化 conversation_id，第 2 批命中额度耗尽中断
    run_job(jid, doc, {"max_rounds": 1, "provider": "agy_cli"})
    j1 = st.get(jid)
    assert j1["status"] == "error" and j1["error_kind"] == "quota_exhausted"
    sess1 = j1["checkpoint"]["session"]
    assert sess1["done"] is False and sess1["ingested_segments"] == 3 and sess1["conversation_id"]
    ri = summarize_checkpoint(j1)
    assert ri["resumable"] and "全文无损灌入 3/" in ri["summary"]

    # 续跑：复用第 1 批已灌入的 3 段与同一个持久工作目录，接着灌剩余段并完成全部 0~4 阶与综合
    run_job(jid, doc, {"max_rounds": 1, "provider": "agy_cli"}, resume=True)
    j2 = st.get(jid)
    assert j2["status"] == "done", j2.get("error")
    assert j2["checkpoint"]["session"]["done"] is True
    assert j2["fidelity"]["document_mode"] == "full_session"
    assert j2["fidelity"]["prior_mode"] == "lossless"
    assert j2["fidelity"]["lossless"] is True

    calls = [json.loads(ln) for ln in log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    # 所有调用共享同一个持久会话 ID 与隔离工作目录，每一条 NDJSON 行严格 <= 38 KB（<< 128 KiB）
    assert len({c["conv_id"] for c in calls}) == 1
    assert len({c["cwd"] for c in calls}) == 1
    assert all(all(b <= 38_000 for b in c["line_bytes"]) for c in calls)
    # 灌书调用使用 --effort low，且零 digest_chunk 摘要调用
    ingest_calls = [c for c in calls if not c["has_schema"]]
    assert len(ingest_calls) >= 2 and all(c["effort"] == "low" for c in ingest_calls)
    assert all("section_summary" not in c["schema_keys"] for c in calls)
    # 四阶与跨阶综合均在同一个会话里完整看到了全书 4 个首尾暗号与 100% 完整前序
    o4_call = next(c for c in calls if "revision_directives" in c["schema_keys"])
    synth_call = next(c for c in calls if "executive_summary" in c["schema_keys"])
    assert o4_call["resume_id"] == calls[0]["conv_id"]
    assert o4_call["seen_needles"] == ["ALPHA_CH1", "BETA_CH25", "GAMMA_CH50", "OMEGA_CH70"]
    assert o4_call["has_o1_full"] is True and synth_call["has_o1_full"] is True
    assert "ALPHA_CH1,BETA_CH25,GAMMA_CH50,OMEGA_CH70" in j2["orders"]["4"]["current"]["summary"]
    # 零“高密度语义卡片”降级
    events_all = " ".join(e["msg"] for e in j2["events"])
    assert "高密度语义卡片" not in events_all and "精简结构" not in events_all
    md = job_to_markdown(j2)
    assert "上下文保真：全量原文无损直读（流式会话） ｜ 100% 完整无损前序（无损全量）" in md


def test_agy_session_expired_auto_rebuilds_and_syncs_orders_losslessly(tmp_path, monkeypatch):
    """模拟次日续跑时原 agy conversation_id 已过期：
    自动重建新会话、重灌全文并把已完成阶次（0、1 阶）100% 无损同步进新会话，随后无缝完成 2~4 阶与综合。
    """
    monkeypatch.setattr(store_mod, "LEGACY_DIRS", [])
    st = store_mod.JobStore(tmp_path / "data" / "jobs")
    monkeypatch.setattr("app.pipeline.store", st)
    state_dir, log_path, _ = _install_stateful_agy(tmp_path, monkeypatch, mode="ok")

    doc = parse_pasted(_make_marker_book(), "会话过期自愈测试书")
    fake_c = FakeClient("fake")
    o0 = fake_c.call_tool(tool_name="order_0_genre", schema=ORDERS[0].schema)
    for k in ("o1", "o2", "o3", "o4"):
        o0["order_profile"][k].update(presence="显性", score=0.8)
    o1 = fake_c.call_tool(tool_name="order_1_proof", schema=ORDERS[1].schema)
    o1["summary"] = "MARKER_O1_FULL_DETAIL: 完整未压缩的一阶论证记录"

    job = st.create({"title": doc.title, "source": doc.source, "media_type": doc.media_type,
                     "char_count": doc.char_count, "meta": {}, "excerpt": doc.text[:100]},
                    {"max_rounds": 1, "provider": "agy_cli"}, [o.public() for o in ORDERS])
    jid = job["id"]
    # 预置一个指向已过期 conversation_id 的断点（且 state_dir 中没有该文件 → --resume 必然返回 conversation not found）
    from app.cli_llm import AgyCLIClient
    segs = AgyCLIClient().split_document_segments(doc.text, system="")
    st.mutate(jid, lambda j: (
        j["orders"].update({
            "0": {"versions": [{"round": 0, "output": o0, "directives": [], "upstream_changed": []}], "current": o0},
            "1": {"versions": [{"round": 0, "output": o1, "directives": [], "upstream_changed": []}], "current": o1},
        }),
        j.__setitem__("checkpoint", {
            "version": 1,
            "session": {
                "mode": "agy_stream", "provider": "agy_cli", "model": "",
                "total_segments": len(segs), "ingested_segments": len(segs),
                "conversation_id": "expired-conv-deadbeef",
                "synced_orders": {"0": "v1", "1": "v1"}, "done": True,
            },
            "digest": {"mode": "session", "total_segments": len(segs), "done": True},
        }),
        j.update(status="error", error="上次中断"),
    ))

    # 让 total_segments 与真实 system 对齐，确保先尝试 --resume 旧会话再触发重建
    from app.orders import FRAMEWORK_PRIMER
    real_segs = AgyCLIClient().split_document_segments(doc.text, system=FRAMEWORK_PRIMER.format(language=settings.output_language))
    st.mutate(jid, lambda j: j["checkpoint"]["session"].update(
        total_segments=len(real_segs), ingested_segments=len(real_segs),
    ))
    assert not (state_dir / "expired-conv-deadbeef.json").exists()

    run_job(jid, doc, {"max_rounds": 1, "provider": "agy_cli"}, resume=True)
    done = st.get(jid)
    assert done["status"] == "done", done.get("error")
    assert done["fidelity"]["lossless"] is True
    assert done["checkpoint"]["session"]["conversation_id"] != "expired-conv-deadbeef"
    assert any("会话已过期" in e["msg"] and "重建无损全量会话" in e["msg"] for e in done["events"])

    calls = [json.loads(ln) for ln in log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    # 0、1 阶未重跑；第 2 阶调用时自动把 0、1 阶完整无损同步进了新会话
    o2_call = next(c for c in calls if "state_variables" in c["schema_keys"])
    assert o2_call["has_sync_header"] is True and o2_call["has_o1_full"] is True
    assert o2_call["seen_needles"] == ["ALPHA_CH1", "BETA_CH25", "GAMMA_CH50", "OMEGA_CH70"]
    assert all("order_profile" not in c["schema_keys"] and "propositions" not in c["schema_keys"] for c in calls)


def test_agy_resume_unsupported_falls_back_to_b1_multiline_lossless(tmp_path, monkeypatch):
    """若旧版 agy CLI 不支持 --resume，自动无缝切入路线 B1（单进程多行 stream-json 无损发送），
    每行仍严格 <= agy_max_input_bytes 且全书 4 个首尾暗号与完整前序 100% 无损送达。
    """
    monkeypatch.setattr(store_mod, "LEGACY_DIRS", [])
    st = store_mod.JobStore(tmp_path / "data" / "jobs")
    monkeypatch.setattr("app.pipeline.store", st)
    _, log_path, _ = _install_stateful_agy(tmp_path, monkeypatch, mode="no_resume")

    doc = parse_pasted(_make_marker_book(), "B1 多行无损降级测试书")
    job = st.create({"title": doc.title, "source": doc.source, "media_type": doc.media_type,
                     "char_count": doc.char_count, "meta": {}, "excerpt": doc.text[:100]},
                    {"max_rounds": 1, "provider": "agy_cli"}, [o.public() for o in ORDERS])
    run_job(job["id"], doc, {"max_rounds": 1, "provider": "agy_cli"})
    done = st.get(job["id"])
    assert done["status"] == "done", done.get("error")
    assert done["fidelity"]["document_mode"] == "full_multiturn"
    assert done["fidelity"]["prior_mode"] == "lossless"
    assert done["fidelity"]["lossless"] is True
    assert any("单进程多行 stream-json 无损模式（B1）" in e["msg"] for e in done["events"])

    calls = [json.loads(ln) for ln in log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    o4_call = next(c for c in calls if "revision_directives" in c["schema_keys"])
    assert o4_call["msg_count"] >= 4  # 自动拆成多条 NDJSON 行无损送达
    assert all(b <= 38_000 for b in o4_call["line_bytes"])
    assert o4_call["seen_needles"] == ["ALPHA_CH1", "BETA_CH25", "GAMMA_CH50", "OMEGA_CH70"]
    assert o4_call["has_o1_full"] is True


def test_agy_multiturn_parser_uses_final_turn_and_tracks_cumulative_usage(tmp_path, monkeypatch):
    """单进程多行 stream-json 协议单元测试：
    忽略前序 OK 轮、精确提取末轮 JSON、按末轮累计值记账（绝不重复累加多轮 usage）。
    """
    _install_stateful_agy(tmp_path, monkeypatch, mode="ok")
    c = llm.make_client()
    big_doc = "<document>\n[ALPHA_CH1]\n" + ("这是多轮无损流式解析测试正文。" * 2500) + "\n[OMEGA_CH70]\n</document>"
    out = c.call_tool(
        system="SYS", document=big_doc, prompt="## 本阶：测试\n请返回结构化结果。",
        tool_name="order_1_proof", tool_description="证明", schema=ORDERS[1].schema,
    )
    assert "MARKER_O1_FULL_DETAIL" in out["summary"]
    # 累计 usage 取自最后一轮（1000 * turns），不应把第 1..N 轮重复叠加成 N*(N+1)/2 倍
    log_path = tmp_path / "stateful_calls.jsonl"
    rec = json.loads(log_path.read_text(encoding="utf-8").splitlines()[-1])
    assert rec["msg_count"] >= 3
    assert all(b <= 38_000 for b in rec["line_bytes"])
    assert c.usage["input_tokens"] == 1000 * rec["msg_count"]
    assert c.usage["calls"] == 1


def test_agy_session_model_handoff_opens_fresh_session_and_syncs_orders(tmp_path, monkeypatch):
    """中途在 agy_cli 下换模型继续（model-A → model-B）：
    自动为新模型重建独立无损会话，并将已完成阶次（0、1 阶）完整同步进新会话，绝不混用旧模型会话。
    """
    monkeypatch.setattr(store_mod, "LEGACY_DIRS", [])
    st = store_mod.JobStore(tmp_path / "data" / "jobs")
    monkeypatch.setattr("app.pipeline.store", st)
    _, log_path, _ = _install_stateful_agy(tmp_path, monkeypatch, mode="ok")

    doc = parse_pasted(_make_marker_book(), "换模型会话接力测试")
    fake_c = FakeClient("fake")
    o0 = fake_c.call_tool(tool_name="order_0_genre", schema=ORDERS[0].schema)
    for k in ("o1", "o2", "o3", "o4"):
        o0["order_profile"][k].update(presence="显性", score=0.8)
    o1 = fake_c.call_tool(tool_name="order_1_proof", schema=ORDERS[1].schema)
    o1["summary"] = "MARKER_O1_FULL_DETAIL: 模型A产出的完整一阶"

    job = st.create({"title": doc.title, "source": doc.source, "media_type": doc.media_type,
                     "char_count": doc.char_count, "meta": {}, "excerpt": doc.text[:100]},
                    {"max_rounds": 1, "provider": "agy_cli", "model": "model-B"}, [o.public() for o in ORDERS])
    jid = job["id"]
    st.mutate(jid, lambda j: (
        j["orders"].update({
            "0": {"versions": [{"round": 0, "output": o0, "directives": [], "upstream_changed": []}], "current": o0},
            "1": {"versions": [{"round": 0, "output": o1, "directives": [], "upstream_changed": []}], "current": o1},
        }),
        j.__setitem__("checkpoint", {
            "version": 1,
            "session": {
                "mode": "agy_stream", "provider": "agy_cli", "model": "model-A",
                "total_segments": 6, "ingested_segments": 6,
                "conversation_id": "conv-of-model-a", "synced_orders": {"0": "v1", "1": "v1"}, "done": True,
            },
            "digest": {"mode": "session", "total_segments": 6, "done": True},
        }),
        j.update(status="error", error="模型 A 额度耗尽"),
    ))

    run_job(jid, doc, {"max_rounds": 1, "provider": "agy_cli", "model": "model-B"}, resume=True)
    done = st.get(jid)
    assert done["status"] == "done", done.get("error")
    assert done["checkpoint"]["session"]["model"] == "model-B"
    assert done["checkpoint"]["session"]["conversation_id"] != "conv-of-model-a"
    assert done["fidelity"]["lossless"] is True

    calls = [json.loads(ln) for ln in log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    o2_call = next(c for c in calls if "state_variables" in c["schema_keys"])
    assert o2_call["has_sync_header"] is True and o2_call["has_o1_full"] is True
    assert o2_call["seen_needles"] == ["ALPHA_CH1", "BETA_CH25", "GAMMA_CH50", "OMEGA_CH70"]


def test_all_json_schemas_strictly_valid_draft_2020_12():
    """全仓所有 JSON Schema（含 ORDER_0~4、SYNTHESIS、DIGEST、PROBE 及 strict/sanitize 变体）
    必须严格符合 JSON Schema Draft 2020-12 元校验（尤其 required/enum 唯一性、无未定义 required 键）。
    """
    from app.orders import DIGEST, SYNTHESIS

    valid_types = {"object", "array", "string", "number", "integer", "boolean", "null"}
    valid_kw = {"type", "description", "properties", "required", "items", "enum", "minimum", "maximum", "additionalProperties"}

    def verify(name: str, node: dict, path: str = "$") -> None:
        assert isinstance(node, dict), f"{name}{path} must be dict"
        assert set(node.keys()) <= valid_kw, f"{name}{path} unknown keys: {set(node.keys()) - valid_kw}"
        t = node.get("type")
        assert t in valid_types, f"{name}{path} invalid type: {t}"
        if "enum" in node:
            assert len(node["enum"]) == len(set(node["enum"])), f"{name}{path} duplicate enum"
        if t == "object":
            props = node.get("properties")
            assert isinstance(props, dict) and props, f"{name}{path} missing properties"
            if "required" in node:
                req = node["required"]
                assert len(req) == len(set(req)), f"{name}{path} duplicate required: {req}"
                assert set(req) <= set(props.keys()), f"{name}{path} required missing from properties: {set(req) - set(props.keys())}"
            for k, v in props.items():
                verify(name, v, f"{path}.properties.{k}")
        elif t == "array":
            verify(name, node["items"], f"{path}.items")

    targets = [(f"ORDER_{o.level}", o.schema) for o in ORDERS] + [
        ("SYNTHESIS", SYNTHESIS["schema"]),
        ("DIGEST", DIGEST["schema"]),
        ("PROBE", health.PROBE_SCHEMA),
    ]
    for name, sc in targets:
        verify(name, sc)
        verify(f"{name}:strict", cli_llm.strict_schema(sc))
        verify(f"{name}:sanitized", cli_llm.sanitize_json_schema(sc))

    # 防御性规整器也能把人为构造的脏 Schema（重复 required/enum）清洗合法
    dirty = {"type": "object", "properties": {"a": {"type": "string", "enum": ["x", "x"]}}, "required": ["a", "a", "ghost"]}
    clean = cli_llm.sanitize_json_schema(dirty)
    assert clean["required"] == ["a"] and clean["properties"]["a"]["enum"] == ["x"]


def test_agy_invalid_schema_in_cli_sessions_path_never_triggers_false_session_expired(tmp_path, monkeypatch):
    """精确复现生产报错：
    stderr 中含 `invalid --json-schema` 且路径含 `/cli_sessions/` 时，绝不能误判为 SessionExpiredError；
    应平滑走 _SchemaUnsupported 降级为提示词 JSON，在同一个会话中直接完成（不重建会话）。
    """
    raw_err = (
        'Error: invalid --json-schema: invalid JSON Schema standard validation: '
        '"file:///var/lib/reflexive-reader/cli_sessions/agy_cli-20261202-030320-17c21d/schema.json#" '
        "is not valid against metaschema: jsonschema validation failed with 'https://json-schema.org/draft/2020-12/schema#'"
    )
    assert cli_llm._is_schema_error_text(raw_err) is True
    assert cli_llm._is_session_expired_error(raw_err) is False
    # 真实的会话过期报错仍能准确识别
    assert cli_llm._is_session_expired_error("error: conversation abc-123 not found or expired") is True
    assert cli_llm._is_session_expired_error("Session deadbeef does not exist") is True

    state_dir, log_path, _ = _install_stateful_agy(tmp_path, monkeypatch, mode="reject_schema_with_session_path")
    # 准备一个有效会话文件
    state_dir.mkdir(parents=True, exist_ok=True)
    (state_dir / "sess-live-001.json").write_text(json.dumps([{"role": "user", "content": "全书正文 [ALPHA_CH1]"}]), encoding="utf-8")
    c = llm.make_client()
    out = c.call_tool_in_session(
        conversation_id="sess-live-001",
        prompt="请执行四阶反身审计。",
        tool_name="order_4_reflexive",
        tool_description="反身审计",
        schema=ORDERS[4].schema,
    )
    assert out["converged"] is True
    assert c.native_schema is False  # 自动降级为提示词 JSON，未抛出 SessionExpiredError
    calls = [json.loads(ln) for ln in log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(calls) == 1 and calls[0]["resume_id"] == "sess-live-001" and calls[0]["has_schema"] is False


def test_agy_b2_session_full_multi_round_reflexive_revision_and_synthesis(tmp_path, monkeypatch):
    """端到端跑通完整 2 轮反身迭代（灌书 → 0/1/2/3 阶 → 第1轮四阶发 [1,2] 修订指令 → 级联修订 1、2、3 阶 → 第2轮四阶收敛 → 跨阶综合），
    并且每一步都经过真实的 Draft 2020-12 Schema 唯一性校验，全程共享同一个会话零重建。
    """
    monkeypatch.setattr(store_mod, "LEGACY_DIRS", [])
    st = store_mod.JobStore(tmp_path / "data" / "jobs")
    monkeypatch.setattr("app.pipeline.store", st)
    _, log_path, _ = _install_stateful_agy(tmp_path, monkeypatch, mode="two_rounds")

    doc = parse_pasted(_make_marker_book(), "完整两轮反身无损测试书")
    job = st.create({"title": doc.title, "source": doc.source, "media_type": doc.media_type,
                     "char_count": doc.char_count, "meta": {}, "excerpt": doc.text[:100]},
                    {"max_rounds": 3, "provider": "agy_cli"}, [o.public() for o in ORDERS])
    run_job(job["id"], doc, {"max_rounds": 3, "provider": "agy_cli"})
    done = st.get(job["id"])
    assert done["status"] == "done", done.get("error")
    assert len(done["rounds"]) == 2
    assert done["rounds"][0]["revised_orders"] == [1, 2, 3]
    assert done["rounds"][1]["converged"] is True
    assert len(done["orders"]["1"]["versions"]) == 2
    assert len(done["orders"]["2"]["versions"]) == 2
    assert len(done["orders"]["3"]["versions"]) == 2
    assert len(done["orders"]["4"]["versions"]) == 2
    assert done["synthesis"] and done["fidelity"]["lossless"] is True

    calls = [json.loads(ln) for ln in log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    # 全程同一个会话、零会话重建、零超 38 KB 行、每阶原生 --json-schema 一次通过
    assert len({c["conv_id"] for c in calls}) == 1
    assert all(all(b <= 38_000 for b in c["line_bytes"]) for c in calls)
    assert not any("会话已过期" in e["msg"] for e in done["events"])
    assert not any("高密度语义卡片" in e["msg"] for e in done["events"])


# ================================================================ Codex CLI 全量无损持久线程引擎测试
_STATEFUL_CODEX_SCRIPT = r"""#!{python}
import json, os, sys, uuid
from pathlib import Path

sys.path.insert(0, os.environ["FAKE_CODEX_REPO_ROOT"])
state_dir = Path(os.environ["FAKE_CODEX_STATE_DIR"])
state_dir.mkdir(parents=True, exist_ok=True)
log_path = Path(os.environ["FAKE_CODEX_LOG"])
mode = os.environ.get("FAKE_CODEX_MODE", "normal")
args = sys.argv[1:]
stdin_text = sys.stdin.read()

is_resume = len(args) >= 2 and args[0] == "exec" and args[1] == "resume"
resume_id = args[2] if is_resume and len(args) >= 3 and not args[2].startswith("-") else ""

# 真实 codex-cli 0.172.0：`exec resume` 不接受 --sandbox 或 --color
if is_resume and ("--sandbox" in args or "--color" in args):
    print("error: unexpected argument '--sandbox' or '--color' found in exec resume", file=sys.stderr)
    sys.exit(2)

def opt(flag):
    return args[args.index(flag) + 1] if flag in args and args.index(flag) + 1 < len(args) else ""

out_file = opt("-o")
schema_file = opt("--output-schema")
model = opt("-m")
has_effort = any("model_reasoning_effort" in a for a in args)

if mode == "no_effort_no_resume_o":
    if has_effort:
        print("error: invalid config model_reasoning_effort: effort not supported", file=sys.stderr)
        sys.exit(2)
    if is_resume and out_file:
        print("error: unexpected argument '-o' found", file=sys.stderr)
        sys.exit(2)

if mode == "resume_no_schema" and is_resume and schema_file:
    print("error: unexpected argument '--output-schema' found on exec resume", file=sys.stderr)
    sys.exit(2)

def log_call(rec):
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

def _fake_from_schema(sc):
    t = sc.get("type")
    if isinstance(t, list):
        t = next((x for x in t if x != "null"), t[0])
    if "enum" in sc:
        return sc["enum"][0]
    if t == "object":
        return {k: _fake_from_schema(v) for k, v in (sc.get("properties") or {}).items()}
    if t == "array":
        return [_fake_from_schema(sc.get("items") or {"type": "string"})]
    if t == "boolean":
        return True
    if t == "integer":
        return 1
    if t == "number":
        return 0.85
    return "完整内容"

if is_resume:
    sf = state_dir / f"{resume_id}.json"
    if not sf.exists():
        print(f"Error: Thread {resume_id} not found or expired", file=sys.stderr)
        sys.exit(1)
    st = json.loads(sf.read_text(encoding="utf-8"))
    tid = resume_id
else:
    tid = f"codex-{uuid.uuid4().hex[:12]}"
    st = {"messages": [], "cum_in": 0, "cum_out": 0, "cum_cached": 0}

st["messages"].append(stdin_text)
full_ctx = "\n".join(st["messages"])
has_all_markers = all(m in full_ctx for m in ("[ALPHA_CH1]", "[BETA_MID]", "[GAMMA_END]"))

schema = json.loads(Path(schema_file).read_text(encoding="utf-8")) if schema_file else None
is_ingest = ("仅回复 OK" in stdin_text) and ("【输出格式要求】" not in stdin_text) and schema is None

if not is_ingest:
    if mode == "fail_order2_once" and schema is not None and "state_variables" in (schema.get("properties") or {}):
        flag = state_dir / "failed_order2.flag"
        if not flag.exists():
            flag.write_text("1", encoding="utf-8")
            log_call({"is_resume": is_resume, "tid": tid, "model": model, "has_effort": has_effort,
                      "has_schema": schema is not None, "failed": "order2"})
            print("Error: Usage limit reached for Codex CLI", file=sys.stderr)
            sys.exit(1)

    eff_schema = schema
    if eff_schema is None:
        from app.orders import ORDER_BY_LEVEL
        eff_schema = ORDER_BY_LEVEL[4].schema
    payload = _fake_from_schema(eff_schema)
    props = eff_schema.get("properties") or {}
    if "order_profile" in props:
        for k in ("o1", "o2", "o3", "o4"):
            payload["order_profile"][k].update(presence="显性", score=0.9, rationale="全量原文直读依据")
    elif "revision_directives" in props:
        payload["revision_directives"] = []
        payload["converged"] = True
        payload["summary"] = f"CODEX_ALL_MARKERS={has_all_markers}"
    elif "executive_summary" in props:
        payload["executive_summary"] = f"Codex 全量无损持久线程综合结论 (markers={has_all_markers})"
    reply_text = json.dumps(payload, ensure_ascii=False)
else:
    reply_text = "OK"

# 模拟真实 codex exec resume 的累计用量模型（每轮累加，cached_input_tokens 覆盖全书）
turn_in = max(500, len(stdin_text) // 2) if not is_resume else max(500, len(full_ctx) // 2)
turn_cached = (turn_in - 200) if is_resume else 1000
turn_out = 5 if is_ingest else 120
st["cum_in"] += turn_in
st["cum_out"] += turn_out
st["cum_cached"] += turn_cached
(state_dir / f"{tid}.json").write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")

log_call({
    "is_resume": is_resume,
    "tid": tid,
    "model": model,
    "has_effort": has_effort,
    "has_schema": schema is not None,
    "has_out_file": bool(out_file),
    "is_ingest": is_ingest,
    "stdin_bytes": len(stdin_text.encode("utf-8")),
    "has_all_markers": has_all_markers,
    "turn_in": turn_in,
    "turn_out": turn_out,
})

if out_file:
    Path(out_file).write_text(reply_text, encoding="utf-8")

print(json.dumps({"type": "thread.started", "thread_id": tid}))
print(json.dumps({"type": "turn.started"}))
print(json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": reply_text}}))
print(json.dumps({"type": "turn.completed", "usage": {
    "input_tokens": st["cum_in"],
    "cached_input_tokens": st["cum_cached"],
    "output_tokens": st["cum_out"],
    "reasoning_output_tokens": 0,
}}))
"""


def _make_200k_marker_book(target_chars: int = 200_000) -> str:
    para = "制度变迁并非单一意志的顶层设计，而是在财政约束与地方博弈的长期拉扯中逐步定型。历史实证材料记录了完整的因果机制推演过程。\n"
    half = max(1, (target_chars // 2) // len(para))
    return (
        "第一章 [ALPHA_CH1] 开篇论述\n" + (para * half)
        + "\n中卷 [BETA_MID] 关键转折\n" + (para * half)
        + "\n终章 [GAMMA_END] 结语总结\n"
    )


def _install_stateful_codex(tmp_path, monkeypatch, mode="normal", *, session_mode=True, max_chars=450_000):
    tmp_path.mkdir(parents=True, exist_ok=True)
    state_dir = tmp_path / "codex_threads"
    log_path = tmp_path / "codex_calls.jsonl"
    exe = tmp_path / "fake-codex"
    exe.write_text(_STATEFUL_CODEX_SCRIPT.replace("{python}", sys.executable), encoding="utf-8")
    exe.chmod(0o755)
    monkeypatch.setenv("FAKE_CODEX_REPO_ROOT", str(Path(__file__).resolve().parent.parent))
    monkeypatch.setenv("FAKE_CODEX_STATE_DIR", str(state_dir))
    monkeypatch.setenv("FAKE_CODEX_LOG", str(log_path))
    monkeypatch.setenv("FAKE_CODEX_MODE", mode)
    monkeypatch.setattr(settings, "provider", "codex_cli")
    monkeypatch.setattr(settings, "codex_cli_path", str(exe))
    monkeypatch.setattr(settings, "codex_cli_model", "")
    monkeypatch.setattr(settings, "codex_cli_args", "")
    monkeypatch.setattr(settings, "codex_session_mode", session_mode)
    monkeypatch.setattr(settings, "codex_session_max_chars", max_chars)
    monkeypatch.setattr(settings, "cli_call_cooldown", 0)
    return state_dir, log_path, exe


def test_codex_lossless_session_200k_book_interrupt_and_resume(tmp_path, monkeypatch):
    """端到端模拟 20 万字（~600 KB UTF-8）中文书通过 codex_cli：
    1) 一次性无损直灌持久线程（-c model_reasoning_effort="low"），零分块摘要、零语义卡片；
    2) 各阶通过 `codex exec resume <tid> --json -o ... --output-schema ... -` 复用全书与完整前序；
    3) 第二阶遇额度中断后断点续跑：直接复用已保存的 codex_thread（不重复灌书）；
    4) 验证线程累计 usage 按增量统计（不重复翻倍），Markdown 导出如实标注全量无损直读。
    """
    from app.report_md import job_to_markdown

    monkeypatch.setattr(store_mod, "LEGACY_DIRS", [])
    st = store_mod.JobStore(tmp_path / "data" / "jobs")
    monkeypatch.setattr("app.pipeline.store", st)
    _, log_path, _ = _install_stateful_codex(tmp_path, monkeypatch, mode="fail_order2_once")

    # 构造 ~200,000 汉字（~600 KB UTF-8），精确匹配用户 200,109 字真实书籍规模
    raw_book = _make_200k_marker_book(200_000)
    assert len(raw_book) >= 195_000 and len(raw_book.encode("utf-8")) >= 540_000
    doc = parse_pasted(raw_book, "Codex 20万字全量测试书")
    job = st.create({"title": doc.title, "source": doc.source, "media_type": doc.media_type,
                     "char_count": doc.char_count, "meta": {}, "excerpt": doc.text[:100]},
                    {"max_rounds": 1, "provider": "codex_cli"}, [o.public() for o in ORDERS])
    jid = job["id"]

    # 首次运行：1 次直灌 + 0/1 阶成功 → 第 2 阶遇额度上限中断
    run_job(jid, doc, {"max_rounds": 1, "provider": "codex_cli"})
    j1 = st.get(jid)
    assert j1["status"] == "error"
    assert j1["checkpoint"]["session"]["mode"] == "codex_thread"
    assert j1["checkpoint"]["session"]["done"] is True
    tid_saved = j1["checkpoint"]["session"]["conversation_id"]
    assert tid_saved.startswith("codex-")
    assert "0" in j1["orders"] and "1" in j1["orders"] and "2" not in j1["orders"]
    assert "全量原文已无损加载" in summarize_checkpoint(j1)["completed"][0]

    # 断点续跑：直接沿用已建立的 codex_thread，不重新灌书、不重跑 0/1 阶
    run_job(jid, doc, {"max_rounds": 1, "provider": "codex_cli"}, resume=True)
    j2 = st.get(jid)
    assert j2["status"] == "done", j2.get("error")
    assert j2["synthesis"] and all(str(lv) in j2["orders"] for lv in range(5))
    assert j2["fidelity"]["lossless"] is True
    assert j2["fidelity"]["document_mode"] == "full_thread"
    assert j2["fidelity"]["prior_mode"] == "lossless"

    calls = [json.loads(ln) for ln in log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    ingest_calls = [c for c in calls if c.get("is_ingest")]
    order_calls = [c for c in calls if not c.get("is_ingest") and not c.get("failed")]
    # 全程只灌书 1 次（续跑零重复灌书），使用 low 思考强度，且所有分析轮都持有全部 3 个锚点 + 原生 --output-schema
    assert len(ingest_calls) == 1 and ingest_calls[0]["has_effort"] is True and ingest_calls[0]["is_resume"] is False
    assert len(order_calls) == 6  # 0/1/2/3/4 阶 + 综合
    assert all(c["is_resume"] is True and c["tid"] == tid_saved for c in order_calls)
    assert all(c["has_all_markers"] is True and c["has_schema"] is True for c in order_calls)
    # 验证累计 usage 按增量统计（等于所有轮 turn_in / turn_out 之和，而非二次方累计）
    expected_in = sum(c["turn_in"] for c in ingest_calls + order_calls)
    expected_out = sum(c["turn_out"] for c in ingest_calls + order_calls)
    assert j2["usage"]["input_tokens"] == expected_in
    assert j2["usage"]["output_tokens"] == expected_out
    assert j2["usage"]["cache_read_input_tokens"] > 0

    assert not any("高密度语义卡片" in e["msg"] or "分块摘要" in e["msg"] for e in j2["events"])
    md = job_to_markdown(j2)
    assert "上下文保真：全量原文无损直读（持久会话） ｜ 100% 完整无损前序（无损全量）" in md


def test_codex_session_expired_auto_rebuilds_and_syncs_orders(tmp_path, monkeypatch):
    """Codex 线程过期（Thread not found）时，自动重建持久线程并同步已完成阶次，零损失完成。"""
    monkeypatch.setattr(store_mod, "LEGACY_DIRS", [])
    st = store_mod.JobStore(tmp_path / "data" / "jobs")
    monkeypatch.setattr("app.pipeline.store", st)
    _, log_path, _ = _install_stateful_codex(tmp_path, monkeypatch, mode="normal")

    doc = parse_pasted(_make_200k_marker_book(60_000), "Codex 过期重建测试书")
    job = st.create({"title": doc.title, "source": doc.source, "media_type": doc.media_type,
                     "char_count": doc.char_count, "meta": {}, "excerpt": doc.text[:100]},
                    {"max_rounds": 1, "provider": "codex_cli"}, [o.public() for o in ORDERS])
    jid = job["id"]

    # 预置一个已完成 0 阶但 thread_id 已失效的断点
    st.update(
        jid,
        status="error",
        orders={"0": {**ORDERS[0].public(),
                      "current": {"thesis": "已完成的零阶核心论点", "summary": "零阶摘要",
                                  "core_claims": ["论点1"], "key_concepts": [{"term": "概念", "definition": "定义"}],
                                  "structure": ["结构1"], "evidence_and_methods": ["证据1"],
                                  "rhetorical_moves": ["修辞1"], "quotes": ["[ALPHA_CH1]"],
                                  "order_profile": {"o1": {"presence": "显性", "score": 0.9, "rationale": "r1"},
                                                    "o2": {"presence": "显性", "score": 0.9, "rationale": "r2"},
                                                    "o3": {"presence": "显性", "score": 0.9, "rationale": "r3"},
                                                    "o4": {"presence": "显性", "score": 0.9, "rationale": "r4"}}},
                      "versions": [{"round": 0, "data": {"thesis": "已完成的零阶核心论点"}}]}},
        checkpoint={
            "version": 1,
            "digest": {"mode": "session", "total_segments": 1, "done": True},
            "session": {
                "mode": "codex_thread", "provider": "codex_cli", "model": "",
                "total_segments": 1, "ingested_segments": 1,
                "conversation_id": "codex-expired-ghost", "synced_orders": {"0": "v1"}, "done": True,
            },
        },
    )

    run_job(jid, doc, {"max_rounds": 1, "provider": "codex_cli"}, resume=True)
    done = st.get(jid)
    assert done["status"] == "done", done.get("error")
    assert done["fidelity"]["lossless"] is True
    assert done["checkpoint"]["session"]["conversation_id"] != "codex-expired-ghost"
    assert any("会话已过期，正在自动重建" in e["msg"] for e in done["events"])
    calls = [json.loads(ln) for ln in log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert any(c["is_ingest"] for c in calls)


def test_codex_resume_unsupported_schema_and_flags_fallback(tmp_path, monkeypatch):
    """兼容旧版 Codex CLI：
    1) `codex exec resume` 不支持 `--output-schema`（如 codex#14343）时，不误判会话过期，自动在同一线程降级提示词 JSON；
    2) 不支持 `-c model_reasoning_effort` 或 `resume -o` 时，自动去掉对应参数并经由 JSONL 正文完成。
    """
    # 场景 1：exec resume 拒绝 --output-schema
    _, log1, _ = _install_stateful_codex(tmp_path / "s1", monkeypatch, mode="resume_no_schema")
    c1 = llm.make_client()
    tid1 = c1.ingest_session_segments(
        system="SYS", doc_title="T", doc_header="<document>\n",
        segments=["[ALPHA_CH1] [BETA_MID] [GAMMA_END]"],
    )
    out1 = c1.call_tool_in_session(
        conversation_id=tid1, prompt="请执行第四阶反身审计。",
        tool_name="order_4_reflexive", tool_description="反身审计", schema=ORDERS[4].schema,
    )
    assert out1["converged"] is True and c1.native_schema is False
    calls1 = [json.loads(ln) for ln in log1.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(calls1) == 2 and calls1[1]["tid"] == tid1 and calls1[1]["has_schema"] is False

    # 场景 2：拒绝 -c model_reasoning_effort 且 exec resume 拒绝 -o
    _, log2, _ = _install_stateful_codex(tmp_path / "s2", monkeypatch, mode="no_effort_no_resume_o")
    c2 = llm.make_client()
    tid2 = c2.ingest_session_segments(
        system="SYS", doc_title="T", doc_header="<document>\n",
        segments=["[ALPHA_CH1] [BETA_MID] [GAMMA_END]"],
    )
    assert c2.effort_supported is False
    out2 = c2.call_tool_in_session(
        conversation_id=tid2, prompt="请执行第四阶反身审计。",
        tool_name="order_4_reflexive", tool_description="反身审计", schema=ORDERS[4].schema,
    )
    assert out2["converged"] is True and c2.output_file_on_resume is False
    calls2 = [json.loads(ln) for ln in log2.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(calls2) == 2 and calls2[0]["has_effort"] is False and calls2[1]["has_out_file"] is False


def test_codex_session_model_handoff_opens_fresh_thread(tmp_path, monkeypatch):
    """中途在 codex_cli 下换模型继续（gpt-6.1-sol → gpt-6-astra）：不复用旧模型线程，自动用新模型建立新线程并完成。"""
    monkeypatch.setattr(store_mod, "LEGACY_DIRS", [])
    st = store_mod.JobStore(tmp_path / "data" / "jobs")
    monkeypatch.setattr("app.pipeline.store", st)
    _, log_path, _ = _install_stateful_codex(tmp_path, monkeypatch, mode="normal")

    doc = parse_pasted(_make_200k_marker_book(60_000), "Codex 换模型接力书")
    job = st.create({"title": doc.title, "source": doc.source, "media_type": doc.media_type,
                     "char_count": doc.char_count, "meta": {}, "excerpt": doc.text[:100]},
                    {"max_rounds": 1, "provider": "codex_cli", "model": "gpt-6-astra"}, [o.public() for o in ORDERS])
    jid = job["id"]
    st.update(
        jid,
        status="error",
        checkpoint={
            "version": 1,
            "digest": {"mode": "session", "total_segments": 1, "done": True},
            "session": {
                "mode": "codex_thread", "provider": "codex_cli", "model": "gpt-6.1-sol",
                "total_segments": 1, "ingested_segments": 1,
                "conversation_id": "codex-old-sol-thread", "synced_orders": {}, "done": True,
            },
        },
    )

    run_job(jid, doc, {"max_rounds": 1, "provider": "codex_cli", "model": "gpt-6-astra"}, resume=True)
    done = st.get(jid)
    assert done["status"] == "done", done.get("error")
    assert done["checkpoint"]["session"]["model"] == "gpt-6-astra"
    assert done["checkpoint"]["session"]["conversation_id"] != "codex-old-sol-thread"
    calls = [json.loads(ln) for ln in log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert all(c["model"] == "gpt-6-astra" for c in calls)
