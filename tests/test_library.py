"""资料库（导入/导出/迁移/整理/索引）与多服务商配置的测试（不联网）。

运行：LLM_PROVIDER=fake .venv/bin/pytest -q
"""
from __future__ import annotations

import copy
import io
import json
import os
import zipfile
from pathlib import Path

os.environ["LLM_PROVIDER"] = "fake"
os.environ.setdefault("DATA_DIR", "/tmp/reflexive-reader-test")

import pytest  # noqa: E402

from app import config as config_mod  # noqa: E402
from app import library as lib  # noqa: E402
from app import store as store_mod  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = json.loads((ROOT / "examples" / "example-traffic.report.json").read_text(encoding="utf-8"))


def make_job(jid: str = "20260101-000000-aaaaaa", **extra) -> dict:
    job = copy.deepcopy(EXAMPLE)
    job.pop("example", None)
    job["id"] = jid
    job["status"] = "done"
    job["options"] = {"provider": "fake", "model": "fake", "max_rounds": 2}
    job.update(extra)
    return job


@pytest.fixture()
def st(tmp_path, monkeypatch):
    monkeypatch.setattr(store_mod, "LEGACY_DIRS", [])
    return store_mod.JobStore(tmp_path / "data" / "jobs")


# ---------------------------------------------------------------- 纯函数
def test_format_and_summary():
    assert lib.format_of({"media_type": "epub"}) == "epub"
    assert lib.format_of({"source": "a/b/paper.PDF"}) == "pdf"
    assert lib.format_of({"source": "粘贴文本"}) == "paste"
    assert lib.format_of({"media_type": "html"}) == "html"
    assert lib.format_of({}) == "other"
    job = make_job(library={"title": "  自定义   标题 ", "shelf": "城市/ 交通 //", "tags": "拥堵，#诱发需求, 拥堵", "starred": 1})
    s = lib.summarize(job)
    assert s["title"] == "自定义 标题"
    assert s["shelf"] == "城市/交通"
    assert s["tags"] == ["拥堵", "诱发需求"]
    assert s["starred"] is True
    assert s["dominant"] == [1] and s["medium"] and s["genres"]
    assert s["provider"] == "fake"


def test_library_patch_add_remove():
    job = make_job()
    lib.apply_library_patch(job, {"tags": ["a", "b"]})
    lib.apply_library_patch(job, {"add_tags": ["c", "a"], "remove_tags": "b"})
    assert job["library"]["tags"] == ["a", "c"]
    lib.apply_library_patch(job, {"shelf": "x/y"})
    assert job["library"]["tags"] == ["a", "c"] and job["library"]["shelf"] == "x/y"


def test_markdown_block_roundtrip_and_old_md():
    job = make_job()
    md = "# 报告\n\n正文\n\n" + lib.markdown_data_block(job)
    back = lib.parse_markdown(md)
    assert back["id"] == job["id"] and back["orders"].keys() == job["orders"].keys()
    items, errs = lib.parse_import("r.md", md.encode())
    assert len(items) == 1 and not errs
    with pytest.raises(lib.LibraryError):
        lib.parse_markdown("# 旧版本导出的报告\n\n没有数据块")


def test_validate_rejects_garbage_and_fixes_running():
    with pytest.raises(lib.LibraryError):
        lib.validate_job({"foo": 1})
    job, text = lib.validate_job(make_job(status="running", synthesis=None, source_text="原文"))
    assert job["status"] == "error" and text == "原文" and "source_text" not in job
    items, errs = lib.parse_import("x.json", b'{"hello": "world"}')
    assert not items and errs


# ---------------------------------------------------------------- store：导入/导出
def test_json_export_import_roundtrip(st):
    st.import_items([(make_job(), "这是原文")])
    job = st.get("20260101-000000-aaaaaa")
    exported = dict(job, source_text=st.read_text(job["id"]))
    assert st.delete(job["id"])
    assert not st.exists(job["id"])
    items, errs = lib.parse_import("one.json", json.dumps(exported, ensure_ascii=False).encode())
    res = st.import_items(items)
    assert [x["id"] for x in res["imported"]] == [job["id"]] and not errs
    assert st.read_text(job["id"]) == "这是原文"
    assert st.get(job["id"])["imported_at"]


def test_zip_modes(st):
    a, b = make_job("20260101-000000-aaaaaa"), make_job("20260102-000000-bbbbbb")
    st.import_items([(a, "A 原文"), (b, None)])
    data = st.export_zip([a["id"], b["id"]])
    names = zipfile.ZipFile(io.BytesIO(data)).namelist()
    assert "manifest.json" in names and f"jobs/{a['id']}.txt" in names
    items, errs = lib.parse_import("backup.zip", data)
    assert len(items) == 2 and not errs
    assert dict((j["id"], t) for j, t in items)[a["id"]] == "A 原文"

    res = st.import_items(items, "skip")
    assert not res["imported"] and len(res["skipped"]) == 2

    st.update_library(a["id"], {"note": "本地修改"})
    res = st.import_items(lib.parse_import("backup.zip", data)[0], "overwrite")
    assert len(res["imported"]) == 2 and (st.get(a["id"]).get("library") or {}).get("note", "") == ""

    res = st.import_items(lib.parse_import("backup.zip", data)[0], "copy")
    new_ids = [x["id"] for x in res["imported"]]
    assert len(new_ids) == 2 and not set(new_ids) & {a["id"], b["id"]}
    assert all(x["title"].endswith("（副本）") for x in res["imported"])
    assert st.read_text(new_ids[0]) == "A 原文"
    assert len([j for j in st.list() if not j["example"]]) == 4


def test_example_cannot_be_overwritten_but_can_be_copied(st):
    ex = copy.deepcopy(EXAMPLE)
    assert st.import_items([(ex, None)], "overwrite")["skipped"]
    res = st.import_items([(copy.deepcopy(EXAMPLE), None)], "copy")
    assert len(res["imported"]) == 1
    assert st.get("example-traffic")["example"] is True


def test_legacy_migration(tmp_path, monkeypatch):
    legacy = tmp_path / "old-version" / "data" / "jobs"
    legacy.mkdir(parents=True)
    job = make_job("20250505-000000-cccccc")
    (legacy / f"{job['id']}.json").write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
    (legacy / f"{job['id']}.txt").write_text("旧原文", encoding="utf-8")
    monkeypatch.setattr(store_mod, "LEGACY_DIRS", [legacy])
    s1 = store_mod.JobStore(tmp_path / "new" / "jobs")
    assert s1.migrated == 1 and s1.exists(job["id"]) and s1.read_text(job["id"]) == "旧原文"
    # 只迁移一次：删除后再启动不会“复活”
    s1.delete(job["id"])
    s2 = store_mod.JobStore(tmp_path / "new" / "jobs")
    assert s2.migrated == 0 and not s2.exists(job["id"])


def test_index_cache_and_external_changes(st):
    st.import_items([(make_job(), None)])
    assert (st.dir.parent / "index.json").exists()
    st2 = store_mod.JobStore(st.dir)
    assert st2._cache == {}  # 摘要来自索引，未读取完整记录
    assert any(j["id"] == "20260101-000000-aaaaaa" for j in st2.list())
    # 外部直接放入一个文件（如手动拷贝备份）→ list() 自动发现
    extra = make_job("20260303-000000-dddddd")
    (st2.dir / f"{extra['id']}.json").write_text(json.dumps(extra, ensure_ascii=False), encoding="utf-8")
    os.utime(st2.dir, ns=(st2._dir_mtime + 10**9, st2._dir_mtime + 10**9))
    assert any(j["id"] == extra["id"] for j in st2.list())


def test_bulk_and_update_library(st):
    ids = ["20260101-000000-aaaaaa", "20260102-000000-bbbbbb"]
    st.import_items([(make_job(i), None) for i in ids])
    assert st.bulk(ids, "star")["done"] == ids
    st.bulk(ids, "shelf", "哲学/认识论")
    st.bulk(ids, "add_tags", ["t1", "t2"])
    st.bulk([ids[0]], "remove_tags", ["t1"])
    rows = {j["id"]: j for j in st.list()}
    assert rows[ids[0]]["tags"] == ["t2"] and rows[ids[1]]["tags"] == ["t1", "t2"]
    assert rows[ids[0]]["shelf"] == "哲学/认识论" and rows[ids[0]]["starred"]
    res = st.bulk(ids + ["example-traffic"], "delete")
    assert res["done"] == ids and res["failed"] == ["example-traffic"]
    with pytest.raises(lib.LibraryError):
        st.update_library("example-traffic", {"starred": True})


# ---------------------------------------------------------------- HTTP 接口
def test_api_library_endpoints(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app import main

    monkeypatch.setattr(store_mod, "LEGACY_DIRS", [])
    st = store_mod.JobStore(tmp_path / "jobs")
    monkeypatch.setattr(main, "store", st)
    c = TestClient(main.app, client=("127.0.0.1", 50000))  # 本机访问 + 未配置管理员 = 管理员

    cfg = c.get("/api/config").json()
    assert cfg["providers"][0]["id"] == "fake" and cfg["providers"][0]["ready"]
    assert "data_dir" in cfg and cfg["formats"]["epub"] == "EPUB"

    job = make_job()
    r = c.post("/api/library/import", files=[("files", ("a.json", json.dumps(dict(job, source_text="原文"), ensure_ascii=False).encode(), "application/json"))],
               data={"mode": "skip"})
    assert r.status_code == 200 and len(r.json()["imported"]) == 1

    r = c.patch(f"/api/jobs/{job['id']}/library", json={"shelf": "A/B", "tags": "x, y", "starred": True})
    assert r.json()["library"]["tags"] == ["x", "y"]
    assert c.get(f"/api/jobs/{job['id']}").json()["library"]["shelf"] == "A/B"

    md = c.get(f"/api/jobs/{job['id']}/markdown").text
    assert "reflexive-reader:data v1" in md
    assert c.get(f"/api/jobs/{job['id']}/json").json()["source_text"] == "原文"

    r = c.post("/api/library/bulk", json={"ids": [job["id"]], "action": "add_tags", "value": ["z"]})
    assert r.json()["done"] == [job["id"]]

    z = c.post("/api/library/export", json={"ids": [job["id"]]})
    assert z.status_code == 200 and z.content[:2] == b"PK"
    assert c.get("/api/library/export").content[:2] == b"PK"

    assert c.delete(f"/api/jobs/{job['id']}").status_code == 200
    r = c.post("/api/library/import", files=[("files", ("r.md", md.encode(), "text/markdown")),
                                              ("files", ("bad.txt", b"hello", "text/plain"))])
    body = r.json()
    assert len(body["imported"]) == 1 and body["errors"]
    assert c.get(f"/api/jobs/{job['id']}").json()["library"]["tags"] == ["x", "y"]

    r = c.post("/api/analyze", data={"text": "测试", "provider": "openrouter"})
    assert r.status_code == 400


# ---------------------------------------------------------------- 多服务商配置
def _fresh(monkeypatch, **env):
    for k in ("LLM_PROVIDER", "LLM_PROVIDERS", "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY",
              "OPENROUTER_API_KEY", "GEMINI_MODELS", "OPENAI_BASE_URL", "OPENAI_MODEL", "CLAUDE_CLI_MODELS"):
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    return config_mod.Settings()


def test_providers_list_and_order(monkeypatch):
    s = _fresh(monkeypatch, LLM_PROVIDERS="gemini, claude-code ,bogus,openrouter")
    assert s.provider == "gemini"
    assert s.enabled_providers == ["gemini", "claude_cli", "openrouter"]
    s = _fresh(monkeypatch, LLM_PROVIDER="openrouter", LLM_PROVIDERS="gemini,openrouter")
    assert s.enabled_providers[0] == "openrouter"


def test_auto_providers_exclude_cli(monkeypatch):
    s = _fresh(monkeypatch, GEMINI_API_KEY="k1", OPENROUTER_API_KEY="k2")
    assert s.provider == "gemini"
    assert s.enabled_providers == ["gemini", "openrouter"]
    assert not any(p.endswith("_cli") for p in s.enabled_providers)
    s = _fresh(monkeypatch, LLM_PROVIDER="claude_cli", GEMINI_API_KEY="k1")
    assert s.enabled_providers == ["claude_cli", "gemini"]


def test_models_for(monkeypatch):
    s = _fresh(monkeypatch, GEMINI_API_KEY="k", GEMINI_MODELS="m-a, m-b,m-a")
    ms = s.models_for("gemini")
    assert ms[0] == s.model_for("gemini") and ms[1:] == ["m-a", "m-b"]
    s = _fresh(monkeypatch, OPENAI_API_KEY="k", OPENAI_BASE_URL="https://api.deepseek.com/v1", OPENAI_MODEL="deepseek-chat")
    assert s.models_for("openai") == ["deepseek-chat"]
    s = _fresh(monkeypatch, CLAUDE_CLI_MODELS="default,opus")
    assert s.models_for("claude_cli") == ["", "opus"]
    info = s.provider_info("gemini")
    assert info["ready"] is False and "GEMINI_API_KEY" in info["error"]


def test_make_client_with_provider(monkeypatch):
    from app import llm

    s = _fresh(monkeypatch, LLM_PROVIDER="fake", LLM_PROVIDERS="fake,gemini", GEMINI_API_KEY="k")
    monkeypatch.setattr(llm, "settings", s)
    c = llm.make_client("gemini-x", "gemini")
    assert c.provider == "gemini" and c.model == "gemini-x"
    assert llm.make_client(None, "gemini").model == s.model_for("gemini")
    s2 = _fresh(monkeypatch, LLM_PROVIDER="fake")
    monkeypatch.setattr(llm, "settings", s2)
    with pytest.raises(Exception):
        llm.make_client(None, "openrouter")
