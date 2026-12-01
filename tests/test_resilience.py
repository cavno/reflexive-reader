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
