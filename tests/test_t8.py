"""T8：模型状态分类、多模型对比、严格分阶摘要、HTML 数据块往返、PDF 导出（不联网）。

运行：LLM_PROVIDER=fake .venv/bin/pytest -q
"""
from __future__ import annotations

import copy
import json
import os
import time
from pathlib import Path

os.environ["LLM_PROVIDER"] = "fake"
os.environ.setdefault("DATA_DIR", "/tmp/reflexive-reader-test")

import pytest  # noqa: E402

from app import health  # noqa: E402
from app import library as lib  # noqa: E402
from app.llm import LLMError  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = json.loads((ROOT / "examples" / "example-traffic.report.json").read_text(encoding="utf-8"))
TEXT = (ROOT / "examples" / "example-traffic.txt").read_text(encoding="utf-8")


# ---------------------------------------------------------------- 状态分类：不重不漏
CASES = [
    # (HTTP 状态码, 错误信息, 期望状态)
    (400, "API key not valid. Please pass a valid API key. [API_KEY_INVALID]", "auth_failed"),
    (401, "invalid x-api-key", "auth_failed"),
    (402, "Insufficient credits", "quota_exhausted"),
    (403, "User location is not supported for the API use. [PERMISSION_DENIED]", "forbidden"),
    (404, "model `foo` does not exist", "model_not_found"),
    (404, "No endpoints found for anthropic/claude-x", "model_not_found"),
    (408, "Request Timeout", "timeout"),
    (409, "Conflict", "bad_request"),
    (413, "Payload Too Large", "input_too_large"),
    (400, "prompt is too long: 250000 tokens > 200000 maximum", "input_too_large"),
    (422, "Unprocessable Entity", "bad_request"),
    (400, "Unknown parameter: 'tools'", "bad_request"),
    (429, "Rate limit reached for requests per minute", "rate_limited"),
    (429, "Quota exceeded for metric generate_content_free_tier_requests per minute", "rate_limited"),
    (429, "You exceeded your current quota, please check your plan and billing details", "quota_exhausted"),
    (429, "Too Many Requests", "rate_limited"),
    (500, "Internal server error", "server_error"),
    (502, "Bad Gateway", "server_error"),
    (503, "The model is overloaded. Please try again later.", "overloaded"),
    (504, "Gateway Timeout", "timeout"),
    (524, "A timeout occurred", "timeout"),
    (529, "overloaded_error", "overloaded"),
    # 无状态码（CLI / 网络层）
    (None, "Claude Code 未登录：Please run /login", "auth_failed"),
    (None, "Error: Usage limit reached for your plan", "quota_exhausted"),
    (None, "read ECONNRESET", "network"),
    (None, "request timed out after 600s", "timeout"),
    (None, "模型输出不是 JSON：……", "invalid_output"),
    (None, "something completely unexpected", "unknown"),
]


@pytest.mark.parametrize("code,msg,want", CASES)
def test_classify_matrix(code, msg, want):
    got = health.classify(LLMError(msg, status=code))
    assert got == want
    assert got in health.STATUSES and got not in ("ok", "degraded")


def test_classify_explicit_kind_wins():
    # 程序在出错处已确知的类型优先于状态码与关键词
    assert health.classify(LLMError("HTTP 400 whatever", status=400, kind="blocked")) == "blocked"
    assert health.classify(LLMError("x", kind="timeout")) == "timeout"
    assert health.classify(RuntimeError("boom")) == "unknown"


def test_taxonomy_is_complete():
    ids = [s["id"] for s in health.taxonomy()]
    assert len(ids) == len(set(ids))  # 不重
    for s in health.taxonomy():
        assert s["label"] and s["group"] and s["tone"] in ("ok", "warn", "err", "muted") and s["hint"]


# ---------------------------------------------------------------- 探针
@pytest.fixture()
def hstore(tmp_path, monkeypatch):
    monkeypatch.setattr(health, "_path", lambda: tmp_path / "health.json")
    monkeypatch.setattr(health, "_cache", None)
    return tmp_path


@pytest.mark.parametrize("model,want,code", [
    ("fake", "ok", None), ("sim-401", "auth_failed", 401), ("sim-402", "quota_exhausted", 402),
    ("sim-403", "forbidden", 403), ("sim-404", "model_not_found", 404), ("sim-429", "rate_limited", 429),
    ("sim-500", "server_error", 500), ("sim-503", "overloaded", 503), ("sim-timeout", "timeout", None),
    ("sim-network", "network", None), ("sim-blocked", "blocked", None), ("sim-invalid", "invalid_output", None),
    ("sim-degraded", "degraded", None), ("sim-slow", "degraded", None),
])
def test_probe_simulations(hstore, model, want, code):
    r = health.probe("fake", model)
    assert r["status"] == want
    assert r["http_status"] == code
    assert r["hint"] == health.STATUSES[want]["hint"]
    if want == "degraded":
        assert r["reasons"]
    assert health.results()[f"fake|{model}"]["status"] == want


def test_probe_not_configured(hstore, monkeypatch):
    for k in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    r = health.probe("gemini", "gemini-x", save=False)
    assert r["status"] == "not_configured"


def test_health_endpoints(hstore):
    from fastapi.testclient import TestClient

    from app import main
    c = TestClient(main.app, client=("127.0.0.1", 50000))  # 本机访问 + 未配置管理员 = 管理员
    r = c.post("/api/health/check", json={"provider": "fake", "model": "sim-429"}).json()
    assert r["status"] == "rate_limited" and r["http_status"] == 429
    ov = c.get("/api/health").json()
    assert {t["id"] for t in ov["taxonomy"]} == set(health.STATUSES)
    assert any(row["provider"] == "fake" for row in ov["rows"])
    assert c.post("/api/health/check", json={"provider": "nope"}).status_code == 400
    cfg = c.get("/api/config").json()
    assert cfg["health"]["fake|sim-429"]["status"] == "rate_limited"
    assert {"unchecked", "checking"} <= {s["id"] for s in cfg["health_statuses"]}


# ---------------------------------------------------------------- 原文指纹
def test_doc_hash_normalizes():
    assert lib.doc_hash("甲  乙\r\n丙") == lib.doc_hash("甲 乙\n丙")
    assert lib.doc_hash("a").startswith("e:") is False
    assert lib.doc_hash("a", excerpt=True).startswith("e:")


def test_validate_job_uses_separate_text_for_hash():
    job = copy.deepcopy(EXAMPLE)
    job.pop("example", None)
    j, t = lib.validate_job(job, "独立提供的原文")
    assert t == "独立提供的原文"
    assert j["document"]["doc_hash"] == lib.doc_hash("独立提供的原文")
    # 只有摘录时用摘录指纹（e: 前缀），之后拿到原文会升级为全文指纹
    j2, _ = lib.validate_job(copy.deepcopy(job))
    assert j2["document"]["doc_hash"].startswith("e:")
    j3, _ = lib.validate_job(j2, "独立提供的原文")
    assert j3["document"]["doc_hash"] == lib.doc_hash("独立提供的原文")


def test_html_datablock_roundtrip():
    job = copy.deepcopy(EXAMPLE)
    job.pop("example", None)
    job["id"] = "20260202-000000-htmlrt"
    block = lib.markdown_data_block(job, source_text="原文：HTML 往返")
    html = f"<!doctype html><html><body><main>报告</main>\n{block}</body></html>"
    items, errors = lib.parse_import("r.html", html.encode("utf-8"))
    assert not errors and len(items) == 1
    j, text = items[0]
    assert text == "原文：HTML 往返"
    assert j["id"] == "20260202-000000-htmlrt"
    assert j["document"]["doc_hash"] == lib.doc_hash("原文：HTML 往返")
    with pytest.raises(lib.LibraryError):
        lib.parse_import("plain.html", b"<html><body>no block</body></html>")


# ---------------------------------------------------------------- 多模型：并排的兄弟记录
def _wait(c, ids, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        js = [c.get(f"/api/jobs/{i}").json() for i in ids]
        if all(j["status"] not in ("queued", "running") for j in js):
            return js
        time.sleep(0.2)
    raise AssertionError("jobs did not finish")


def test_multi_target_analyze_compare_and_rerun():
    from fastapi.testclient import TestClient

    from app import main
    from app.store import store
    c = TestClient(main.app, client=("127.0.0.1", 50000))  # 本机访问 + 未配置管理员 = 管理员
    targets = [{"provider": "fake", "model": "fake"}, {"provider": "fake", "model": "fake-b"},
               {"provider": "fake", "model": "sim-503"}]
    r = c.post("/api/analyze", data={"text": TEXT, "title": "对比测试", "max_rounds": "1",
                                     "targets": json.dumps(targets)}).json()
    assert len(r["job_ids"]) == 3 and r["doc_hash"] == lib.doc_hash(TEXT)
    jobs = _wait(c, r["job_ids"])
    by_model = {j["options"]["model"]: j for j in jobs}
    assert by_model["fake"]["status"] == by_model["fake-b"]["status"] == "done"
    bad = by_model["sim-503"]
    assert bad["status"] == "error" and bad["error_kind"] == "overloaded" and bad["error_status"] == 503
    assert all(j["document"]["doc_hash"] == r["doc_hash"] for j in jobs)

    rows = {s["id"]: s for s in c.get("/api/jobs").json()}
    s = rows[r["job_ids"][0]]
    assert s["doc_hash"] == r["doc_hash"]
    assert s["presence"].get("3") == "缺席"  # 假模型零阶判三阶缺席 → 严格分阶跳过
    assert s["structure"]
    assert rows[bad["id"]]["error_kind"] == "overloaded"

    rr = c.post(f"/api/jobs/{r['job_ids'][0]}/rerun", json={"targets": [{"provider": "fake", "model": "fake-b"}]}).json()
    assert rr["doc_hash"] == r["doc_hash"] and len(rr["job_ids"]) == 1
    rerun = _wait(c, rr["job_ids"])[0]
    assert rerun["options"]["rerun_of"] == r["job_ids"][0]

    # 没有原文的记录（如从 Markdown 导入）不能重新剖析
    job = copy.deepcopy(EXAMPLE)
    job.pop("example", None)
    job["id"] = "20260303-000000-notext"
    store.import_items([(job, None)], "overwrite")
    assert c.post("/api/jobs/20260303-000000-notext/rerun",
                  json={"targets": [{"provider": "fake", "model": "fake"}]}).status_code == 400
    assert c.post("/api/jobs/nope/rerun", json={"targets": []}).status_code == 404

    # 数据块端点：可选附带原文
    blk = c.get(f"/api/jobs/{r['job_ids'][0]}/datablock?text=1").text
    items, errs = lib.parse_import("x.html", f"<html>{blk}</html>".encode())
    stored = c.get(f"/api/jobs/{r['job_ids'][0]}/text").text
    assert not errs and items[0][1] == stored and lib.doc_hash(stored) == r["doc_hash"]
    for i in r["job_ids"] + rr["job_ids"] + ["20260303-000000-notext"]:
        c.delete(f"/api/jobs/{i}")


# ---------------------------------------------------------------- PDF
def test_pdf_export():
    from app import export_pdf
    if not export_pdf.status().get("available"):
        pytest.skip("本机没有可用的 Chromium（PDF 引擎），跳过")
    from fastapi.testclient import TestClient

    from app import main
    c = TestClient(main.app, client=("127.0.0.1", 50000))  # 本机访问 + 未配置管理员 = 管理员
    html = "<!doctype html><html><head><meta charset='utf-8'><style>@page{size:A4}</style></head><body><h1>五阶剖析</h1><p>中文测试</p><img src='http://example.com/x.png'></body></html>"
    r = c.post("/api/export/pdf", json={"html": html, "filename": "测试/报告.pdf", "title": "测试"})
    assert r.status_code == 200, r.text
    assert r.content[:5] == b"%PDF-"
    assert "filename*=UTF-8''" in r.headers["content-disposition"]
