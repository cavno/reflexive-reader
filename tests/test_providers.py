"""各模型服务商客户端的请求构造与响应解析测试（不联网：用假的 httpx.Client 拦截请求）。

运行：LLM_PROVIDER=fake .venv/bin/pytest -q
"""
from __future__ import annotations

import json
import os

os.environ["LLM_PROVIDER"] = "fake"
os.environ.setdefault("DATA_DIR", "/tmp/reflexive-reader-test")

import pytest  # noqa: E402

from app import llm  # noqa: E402
from app.config import settings  # noqa: E402

SCHEMA = {"type": "object", "properties": {"thesis": {"type": "string"}, "score": {"type": "number"}},
          "required": ["thesis"]}
KW = dict(system="SYS", document="<document>原文</document>", prompt="PROMPT",
          tool_name="order_1_proof", tool_description="证明", schema=SCHEMA)


class FakeResp:
    def __init__(self, status: int, payload: dict | str):
        self.status_code = status
        self._payload = payload
        self.text = payload if isinstance(payload, str) else json.dumps(payload)
        self.headers: dict = {}

    def json(self):
        return self._payload if isinstance(self._payload, dict) else json.loads(self._payload)


class Recorder:
    """按顺序返回预设响应，并记录每次请求。"""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls: list[dict] = []

    def factory(self, *a, **k):
        rec = self

        class _C:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def post(self, url, headers=None, json=None):
                rec.calls.append({"url": url, "headers": headers, "json": json})
                return rec.responses.pop(0)

        return _C()


@pytest.fixture
def use(monkeypatch):
    def _use(provider: str, responses, **overrides):
        rec = Recorder(responses)
        monkeypatch.setattr(llm.httpx, "Client", rec.factory)
        monkeypatch.setattr(llm.time, "sleep", lambda s: None)
        monkeypatch.setattr(settings, "provider", provider)
        for k, v in overrides.items():
            monkeypatch.setattr(settings, k, v)
        return rec
    return _use


def test_provider_detection_and_errors(monkeypatch):
    from app import config
    for k in ("LLM_PROVIDER", "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "g-key")
    assert config._detect_provider() == "gemini"
    monkeypatch.setenv("LLM_PROVIDER", "ChatGPT")
    assert config._detect_provider() == "openai"
    s = config.Settings()
    assert s.provider == "openai" and s.model == "gpt-6.1-sol" and s.openai_mode == "responses"
    assert "OPENAI_API_KEY" in s.config_error and not s.llm_ready
    s.openai_base_url = "http://localhost:11434/v1"
    assert s.openai_mode == "chat" and s.llm_ready  # 本地 Ollama 免密钥


def test_anthropic(use):
    rec = use("anthropic", [FakeResp(200, {
        "content": [{"type": "tool_use", "name": "order_1_proof", "input": {"thesis": "T"}}],
        "stop_reason": "tool_use", "usage": {"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 3}})],
        anthropic_api_key="sk-ant-x", anthropic_model="claude-opus-5-5")
    c = llm.make_client()
    assert isinstance(c, llm.AnthropicClient)
    assert c.call_tool(**KW) == {"thesis": "T"}
    body = rec.calls[0]["json"]
    assert rec.calls[0]["url"].endswith("/v1/messages")
    assert body["tool_choice"] == {"type": "tool", "name": "order_1_proof"}
    assert body["system"][1]["cache_control"] == {"type": "ephemeral"}
    assert c.usage["cache_read_input_tokens"] == 3


def test_openai_responses(use):
    rec = use("openai", [
        FakeResp(429, "rate limited"),
        FakeResp(200, {"status": "completed", "output": [
            {"type": "reasoning", "summary": []},
            {"type": "function_call", "name": "order_1_proof", "arguments": '{"thesis": "R", "score": 0.5}'}],
            "usage": {"input_tokens": 100, "output_tokens": 20, "input_tokens_details": {"cached_tokens": 80}}})],
        openai_api_key="sk-x", openai_base_url="https://api.openai.com/v1", openai_api_mode="auto",
        openai_model="gpt-6.1-sol", openai_reasoning_effort="medium")
    c = llm.make_client()
    assert isinstance(c, llm.OpenAIResponsesClient)
    assert c.call_tool(**KW) == {"thesis": "R", "score": 0.5}
    call = rec.calls[-1]
    assert call["url"] == "https://api.openai.com/v1/responses"
    assert call["headers"]["authorization"] == "Bearer sk-x"
    body = call["json"]
    assert body["instructions"] == "SYS" and body["tool_choice"] == {"type": "function", "name": "order_1_proof"}
    assert body["input"][0]["content"][0]["text"].startswith("<document>")
    assert body["reasoning"] == {"effort": "medium"} and "temperature" not in body
    assert c.usage["cache_read_input_tokens"] == 80 and len(rec.calls) == 2


def test_openai_chat_tool_call(use):
    rec = use("openai", [FakeResp(200, {"choices": [{"finish_reason": "stop", "message": {"tool_calls": [
        {"type": "function", "function": {"name": "order_1_proof", "arguments": '{"thesis": "C"}'}}]}}],
        "usage": {"prompt_tokens": 7, "completion_tokens": 3, "prompt_cache_hit_tokens": 4}})],
        openai_api_key="sk-ds", openai_base_url="https://api.deepseek.com", openai_api_mode="auto",
        openai_model="deepseek-chat")
    c = llm.make_client()
    assert isinstance(c, llm.OpenAIChatClient)
    assert c.call_tool(**KW) == {"thesis": "C"}
    body = rec.calls[0]["json"]
    assert rec.calls[0]["url"] == "https://api.deepseek.com/chat/completions"
    assert "max_tokens" in body and body["tool_choice"]["function"]["name"] == "order_1_proof"
    assert "原文" in body["messages"][0]["content"]
    assert c.usage["cache_read_input_tokens"] == 4


def test_openai_chat_degrades_to_json_mode(use):
    rec = use("openai", [
        FakeResp(400, {"error": {"message": "tool_choice is not supported"}}),
        FakeResp(200, {"choices": [{"finish_reason": "stop",
                                    "message": {"content": '好的：\n```json\n{"thesis": "J"}\n```'}}]})],
        openai_api_key="", openai_base_url="http://localhost:11434/v1", openai_api_mode="auto",
        openai_model="qwen3")
    c = llm.make_client()
    assert c.call_tool(**KW) == {"thesis": "J"}
    second = rec.calls[1]["json"]
    assert second["response_format"] == {"type": "json_object"} and "tools" not in second
    assert "JSON Schema" in second["messages"][1]["content"]
    assert "authorization" not in rec.calls[0]["headers"]


def test_gemini(use):
    rec = use("gemini", [FakeResp(200, {
        "candidates": [{"finishReason": "STOP", "content": {"parts": [
            {"text": "思考过程", "thought": True}, {"text": '{"thesis": "G"}'}]}}],
        "usageMetadata": {"promptTokenCount": 50, "candidatesTokenCount": 9, "thoughtsTokenCount": 30,
                          "cachedContentTokenCount": 40}})],
        gemini_api_key="AIza-x", gemini_model="models/gemini-4-argon", gemini_thinking_level="LOW")
    c = llm.make_client()
    assert isinstance(c, llm.GeminiClient)
    assert c.call_tool(**KW) == {"thesis": "G"}
    call = rec.calls[0]
    assert call["url"].endswith("/models/gemini-4-argon:generateContent")
    assert call["headers"]["x-goog-api-key"] == "AIza-x"
    gen = call["json"]["generationConfig"]
    assert gen["responseJsonSchema"] == SCHEMA and gen["responseMimeType"] == "application/json"
    assert gen["thinkingConfig"] == {"thinkingLevel": "LOW"}
    assert call["json"]["systemInstruction"]["parts"][1]["text"].startswith("<document>")
    assert c.usage["output_tokens"] == 39 and c.usage["cache_read_input_tokens"] == 40


def test_gemini_empty_output_hint(use):
    use("gemini", [FakeResp(200, {"candidates": [{"finishReason": "MAX_TOKENS", "content": {"parts": []}}]})],
        gemini_api_key="AIza-x", gemini_model="gemini-4-argon", gemini_thinking_level="")
    with pytest.raises(llm.LLMError, match="REASONING_MAX_OUTPUT_TOKENS"):
        llm.make_client().call_tool(**KW)


def test_missing_key_message(use):
    use("gemini", [], gemini_api_key="")
    with pytest.raises(llm.LLMError, match="GEMINI_API_KEY"):
        llm.make_client()


def test_extract_json():
    assert llm.extract_json('前言 {"a": 1} 结尾') == {"a": 1}
    assert llm.extract_json('[{"a": 2}]') == {"a": 2}
    with pytest.raises(llm.LLMError):
        llm.extract_json("没有 JSON")


def test_openrouter(use):
    rec = use("openrouter", [FakeResp(200, {"choices": [{"finish_reason": "tool_calls", "message": {"tool_calls": [
        {"type": "function", "function": {"name": "order_1_proof", "arguments": '{"thesis": "O"}'}}]}}],
        "usage": {"prompt_tokens": 1000, "completion_tokens": 50, "cost": 0.0123,
                  "prompt_tokens_details": {"cached_tokens": 900, "cache_write_tokens": 0}}})],
        openrouter_api_key="sk-or-x", openrouter_base_url="https://openrouter.ai/api/v1",
        openrouter_model="anthropic/claude-sonnet-5.5", openrouter_provider_order="anthropic, amazon-bedrock",
        openrouter_reasoning_effort="")
    c = llm.make_client()
    assert isinstance(c, llm.OpenAIChatClient) and c.openrouter
    assert c.call_tool(**KW) == {"thesis": "O"}
    call = rec.calls[0]
    assert call["url"] == "https://openrouter.ai/api/v1/chat/completions"
    assert call["headers"]["authorization"] == "Bearer sk-or-x"
    body = call["json"]
    sys_blocks = body["messages"][0]["content"]
    assert sys_blocks[1]["cache_control"] == {"type": "ephemeral"} and sys_blocks[1]["text"].startswith("<document>")
    assert body["provider"] == {"require_parameters": True, "order": ["anthropic", "amazon-bedrock"]}
    assert body["session_id"].startswith("rr-") and body["max_tokens"] >= 32000
    assert body["model"] == "anthropic/claude-sonnet-5.5"
    assert c.usage["cache_read_input_tokens"] == 900 and c.usage["cost_usd"] == 0.0123


def test_openrouter_no_endpoint_for_params_degrades(use):
    rec = use("openrouter", [
        FakeResp(404, {"error": {"message": "No endpoints found that can handle the requested parameters.", "code": 404}}),
        FakeResp(200, {"choices": [{"finish_reason": "stop", "message": {"content": '{"thesis": "D"}'}}]})],
        openrouter_api_key="sk-or-x", openrouter_base_url="https://openrouter.ai/api/v1",
        openrouter_model="some/open-model", openrouter_provider_order="", openrouter_reasoning_effort="")
    assert llm.make_client().call_tool(**KW) == {"thesis": "D"}
    assert rec.calls[1]["json"]["response_format"] == {"type": "json_object"}


def test_openrouter_detected_from_key(monkeypatch):
    from app import config
    for k in ("LLM_PROVIDER", "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-1")
    s = config.Settings()
    assert s.provider == "openrouter" and s.model == "anthropic/claude-sonnet-5.5" and s.llm_ready
