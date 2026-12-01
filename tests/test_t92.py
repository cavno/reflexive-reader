"""T9.2 测试（不联网）：原文库（去重 / 清理 / 兄弟记录兜底）、导入时补全原文、补全原文接口、
Markdown 附带原文、网页设置（白名单、校验、持久化、权限）。

运行：LLM_PROVIDER=fake .venv/bin/pytest -q tests/test_t92.py
"""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path

os.environ["LLM_PROVIDER"] = "fake"
os.environ.setdefault("DATA_DIR", "/tmp/reflexive-reader-test")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import main, runtime  # noqa: E402
from app import store as store_mod  # noqa: E402
from app.config import settings  # noqa: E402
from app.library import doc_hash  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = json.loads((ROOT / "examples" / "example-traffic.report.json").read_text(encoding="utf-8"))
LOCAL = ("127.0.0.1", 50000)
REMOTE = ("203.0.113.9", 50000)
A, B, C = "20260201-000000-aaaaaa", "20260201-000000-bbbbbb", "20260201-000000-cccccc"
TEXT = "城市交通拥堵的根源并不只是道路不足，而是诱发需求与定价缺位。" * 30
OTHER = "完全不同的一段原文，讨论的是货币政策的传导机制。" * 30


def make_job(jid: str, text: str | None = TEXT, **extra) -> dict:
    job = copy.deepcopy(EXAMPLE)
    job.pop("example", None)
    job.update(id=jid, status="done", visibility="public", options={"provider": "fake", "model": "fake", "max_rounds": 2})
    job.setdefault("document", {})["doc_hash"] = doc_hash(text) if text else ""
    job.update(extra)
    return job


@pytest.fixture()
def st(tmp_path, monkeypatch):
    monkeypatch.setattr(store_mod, "LEGACY_DIRS", [])
    s = store_mod.JobStore(tmp_path / "data" / "jobs")
    monkeypatch.setattr(main, "store", s)
    return s


def local() -> TestClient:
    return TestClient(main.app, client=LOCAL)   # 未配置管理员 → 本机访问即管理员


def guest() -> TestClient:
    return TestClient(main.app, client=REMOTE)


# ---------------------------------------------------------------- 原文库
def test_source_pool_dedupes_and_cleans_orphans(st):
    res = st.import_items([(make_job(A), TEXT), (make_job(B), TEXT)])
    assert len(res["imported"]) == 2
    files = list(st.sources.glob("*.txt"))
    assert [f.name for f in files] == [f"{doc_hash(TEXT)}.txt"]  # 同一份原文只存一份
    assert not list(st.dir.glob("*.txt"))                          # 不再逐条保存
    assert st.read_text(A) == TEXT and st.read_text(B) == TEXT
    assert st.delete(A)
    assert files[0].exists()          # B 还在用
    assert st.read_text(B) == TEXT
    assert st.delete(B)
    assert not files[0].exists()      # 没人用了 → 清理
    info = st.sources_info()
    assert info["count"] == 0 and info["legacy_count"] == 0


def test_legacy_sibling_text_is_shared(st):
    st.import_items([(make_job(A), None), (make_job(B), None)])
    assert not st.has_text(A) and not st.has_text(B)
    (st.dir / f"{A}.txt").write_text(TEXT, encoding="utf-8")  # 旧版本逐条保存的原文
    assert st.has_text(B) and st.read_text(B) == TEXT          # 同指纹的记录共用
    assert st.sources_info()["legacy_count"] == 1


def test_import_skip_attaches_source_to_existing_record(st):
    r1 = st.import_items([(make_job(A), None)])                # 先导入不含原文的 Markdown
    assert [x["id"] for x in r1["no_source"]] == [A] and r1["imported"][0]["has_source"] is False
    r2 = st.import_items([(make_job(A), TEXT)], "skip")        # 再导入同一条记录的 JSON（含原文）
    assert r2["imported"] == [] and [x["id"] for x in r2["attached"]] == [A]
    assert st.read_text(A) == TEXT
    r3 = st.import_items([(make_job(A), TEXT)], "skip")        # 已有原文：照常跳过
    assert r3["attached"] == [] and r3["skipped"]


# ---------------------------------------------------------------- 接口
def test_job_detail_has_source_flag_for_admin_only(st):
    st.import_items([(make_job(A), TEXT), (make_job(B, text=None), None)])
    c = local()
    assert c.get(f"/api/jobs/{A}").json()["has_source"] is True
    assert c.get(f"/api/jobs/{B}").json()["has_source"] is False
    assert "has_source" not in guest().get(f"/api/jobs/{A}").json()


def test_markdown_export_with_source_roundtrip_allows_rerun(st, monkeypatch):
    started = []
    monkeypatch.setattr(main, "submit", lambda jid, doc, opts: started.append((jid, doc.text)))  # 不真正运行
    st.import_items([(make_job(A), TEXT)])
    c = local()
    md_plain = c.get(f"/api/jobs/{A}/markdown").text
    md_full = c.get(f"/api/jobs/{A}/markdown?text=1").text
    assert len(md_full) > len(md_plain)
    # 访客（PUBLIC_SOURCE_TEXT=0）即使带 text=1 也拿不到原文
    g = guest()
    assert g.get(f"/api/jobs/{A}/markdown?text=1").text == g.get(f"/api/jobs/{A}/markdown").text

    assert st.delete(A)
    r = c.post("/api/library/import", files=[("files", ("a.md", md_full.encode(), "text/markdown"))])
    assert r.status_code == 200 and len(r.json()["imported"]) == 1 and not r.json()["no_source"]
    assert st.read_text(A) == TEXT
    r = c.post(f"/api/jobs/{A}/rerun", json={"targets": [{"provider": "fake", "model": "fake"}]})
    assert r.status_code == 200, r.text
    assert len(started) == 1 and started[0][1] == TEXT


def test_rerun_without_source_explains_how_to_fix(st):
    st.import_items([(make_job(A, text=None), None)])
    r = local().post(f"/api/jobs/{A}/rerun", json={"targets": [{"provider": "fake", "model": "fake"}]})
    assert r.status_code == 400 and "原文" in r.json()["detail"]


def test_attach_source_endpoint(st):
    st.import_items([(make_job(A, text=None), None), (make_job(B), None)])
    c = local()
    # 访客不能补全原文
    assert guest().post(f"/api/jobs/{A}/source", data={"text": TEXT}).status_code == 401
    # 没有全文指纹的记录：直接接受
    r = c.post(f"/api/jobs/{A}/source", data={"text": TEXT})
    assert r.status_code == 200 and r.json()["has_source"] is True
    assert st.read_text(A) == TEXT and st.get(A)["document"]["doc_hash"] == doc_hash(TEXT)
    # 有全文指纹但内容不同：409，需要确认
    r = c.post(f"/api/jobs/{B}/source", data={"text": OTHER})
    assert r.status_code == 409 and r.json()["mismatch"] is True
    assert not st.has_text(B) or st.read_text(B) == TEXT  # B 与 A 同指纹，已能共用 A 补上的原文
    r = c.post(f"/api/jobs/{B}/source", data={"text": OTHER, "force": "1"})
    assert r.status_code == 200 and st.read_text(B) == OTHER
    assert st.get(B)["document"]["doc_hash"] == doc_hash(OTHER)
    # 上传文件也可以
    r = c.post(f"/api/jobs/{A}/source", files={"file": ("a.txt", TEXT.encode(), "text/plain")})
    assert r.status_code == 200
    # 空内容
    assert c.post(f"/api/jobs/{A}/source", data={"text": "  "}).status_code == 400


def test_attach_source_rejects_cross_site(st):
    st.import_items([(make_job(A, text=None), None)])
    r = local().post(f"/api/jobs/{A}/source", data={"text": TEXT}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403


# ---------------------------------------------------------------- 网页设置
def test_runtime_validate_and_whitelist():
    with pytest.raises(runtime.SettingsError):
        runtime.update(settings, {"OPENAI_BASE_URL": "https://evil.example/v1"})
    with pytest.raises(runtime.SettingsError):
        runtime.update(settings, {"CLAUDE_CLI_PATH": "/bin/sh"})
    with pytest.raises(runtime.SettingsError):
        runtime.update(settings, {"OPENAI_API_KEY": "sk-x"})
    with pytest.raises(runtime.SettingsError):
        runtime.update(settings, {"GEMINI_MODEL": "--dangerously-skip"})
    with pytest.raises(runtime.SettingsError):
        runtime.update(settings, {"DEFAULT_MAX_ROUNDS": 99})
    with pytest.raises(runtime.SettingsError):
        runtime.update(settings, {"PDF_ENGINE": "wkhtml"})
    with pytest.raises(runtime.SettingsError):
        runtime.update(settings, {"LLM_PROVIDERS": "gemini, nope"})
    # 一项不合法时整批都不生效
    before = settings.default_max_rounds
    with pytest.raises(runtime.SettingsError):
        runtime.update(settings, {"DEFAULT_MAX_ROUNDS": 5, "GEMINI_MODEL": "-x"})
    assert settings.default_max_rounds == before
    assert not runtime.path().exists()
    # CLI 模型可留空 / default
    assert runtime.validate(runtime.BY_KEY["CODEX_CLI_MODEL"], "default") == ""
    assert runtime.validate(runtime.BY_KEY["STRICT_ORDERS"], "0") is False
    assert runtime.validate(runtime.BY_KEY["CLAUDE_CLI_MODELS"], "default, opus，sonnet") == ["default", "opus", "sonnet"]


def test_runtime_update_persist_and_revert():
    base_rounds = settings.default_max_rounds
    new_rounds = 5 if base_rounds != 5 else 4
    changed = runtime.update(settings, {"DEFAULT_MAX_ROUNDS": new_rounds, "GEMINI_MODELS": "g-a, g-b"}, "boss")
    assert set(changed) == {"DEFAULT_MAX_ROUNDS", "GEMINI_MODELS"}
    assert settings.default_max_rounds == new_rounds
    assert settings.models_for("gemini")[1:] == ["g-a", "g-b"]  # 默认模型总在第一位
    data = json.loads(runtime.path().read_text(encoding="utf-8"))
    assert data["values"]["DEFAULT_MAX_ROUNDS"] == new_rounds and data["updated_by"] == "boss"
    assert oct(runtime.path().stat().st_mode & 0o777) == "0o600"

    # 模拟重启：属性回到 .env 值，再从 settings.json 叠加
    settings.default_max_rounds = base_rounds
    data["values"]["OPENAI_BASE_URL"] = "https://evil.example"   # 手工塞进去的非白名单项会被忽略
    runtime.path().write_text(json.dumps(data), encoding="utf-8")
    ignored = runtime.apply(settings)
    assert ignored == ["OPENAI_BASE_URL"] and settings.openai_base_url != "https://evil.example"
    assert settings.default_max_rounds == new_rounds

    # 恢复 .env 值
    assert set(runtime.update(settings, {"DEFAULT_MAX_ROUNDS": None, "GEMINI_MODELS": None})) == {"DEFAULT_MAX_ROUNDS", "GEMINI_MODELS"}
    assert settings.default_max_rounds == base_rounds
    assert "g-a" not in settings.models_for("gemini")
    assert json.loads(runtime.path().read_text(encoding="utf-8"))["values"] == {}
    # 改成与 .env 相同的值 = 不单独保存
    assert runtime.update(settings, {"DEFAULT_MAX_ROUNDS": base_rounds}) == []


def test_settings_api_permissions_and_secrets(st, monkeypatch):
    monkeypatch.setattr(settings, "openai_api_key", "sk-very-secret-value")
    g = guest()
    assert g.get("/api/admin/settings").status_code == 401
    assert g.put("/api/admin/settings", json={"values": {"PUBLIC_ACCESS": False}}).status_code == 401
    c = local()
    r = c.get("/api/admin/settings")
    assert r.status_code == 200
    assert "sk-very-secret-value" not in r.text                 # 密钥只显示“已设置”
    d = r.json()
    assert {"key": "OPENAI_API_KEY", "set": True} in d["readonly"]["api_keys"]
    keys = {f["key"] for grp in d["groups"] for f in grp["fields"]}
    assert "PUBLIC_ACCESS" in keys and "GEMINI_MODEL" in keys
    assert not keys & {"OPENAI_API_KEY", "OPENAI_BASE_URL", "CLAUDE_CLI_PATH", "DATA_DIR", "SECRET_KEY", "MAX_CONCURRENT_JOBS"}
    # 跨站提交被拒绝
    r = c.put("/api/admin/settings", json={"values": {"PUBLIC_ACCESS": False}}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403 and settings.public_access is True
    # 非白名单项 → 400
    r = c.put("/api/admin/settings", json={"values": {"OPENAI_BASE_URL": "https://evil.example"}})
    assert r.status_code == 400 and "只能改 .env" in r.json()["detail"]


def test_settings_api_changes_apply_immediately(st):
    st.import_items([(make_job(A), TEXT)])
    c, g = local(), guest()
    assert g.get("/api/jobs").status_code == 200
    r = c.put("/api/admin/settings", json={"values": {"PUBLIC_ACCESS": False}})
    assert r.status_code == 200 and r.json()["changed"] == ["PUBLIC_ACCESS"]
    field = next(f for grp in r.json()["groups"] for f in grp["fields"] if f["key"] == "PUBLIC_ACCESS")
    assert field["value"] is False and field["source"] == "web"
    assert g.get("/api/jobs").status_code == 401                 # 立即变成私有站点
    r = c.put("/api/admin/settings", json={"values": {"PUBLIC_ACCESS": None, "PUBLIC_SOURCE_TEXT": True}})
    assert r.status_code == 200
    assert g.get("/api/jobs").status_code == 200
    assert g.get(f"/api/jobs/{A}/text").status_code == 200       # 原文对访客公开
    # 默认模型改了，/api/config 立即反映
    r = c.put("/api/admin/settings", json={"values": {"OPENAI_MODEL": "gpt-test-1", "OPENAI_MODELS": "gpt-test-2"}})
    assert r.status_code == 200
    info = settings.provider_info("openai")
    assert info["default_model"] == "gpt-test-1" and info["models"][:2] == ["gpt-test-1", "gpt-test-2"]
