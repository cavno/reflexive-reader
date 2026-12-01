"""访客 / 管理员权限测试（不联网）：账号与 scrypt、签名 Cookie、本机管理、可见性、导出、限流、跨站提交。

运行：LLM_PROVIDER=fake .venv/bin/pytest -q tests/test_access.py
"""
from __future__ import annotations

import copy
import io
import json
import os
import stat
import time
from pathlib import Path

os.environ["LLM_PROVIDER"] = "fake"
os.environ.setdefault("DATA_DIR", "/tmp/reflexive-reader-test")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import auth, main  # noqa: E402
from app import library as lib  # noqa: E402
from app import store as store_mod  # noqa: E402
from app import users as users_cli  # noqa: E402
from app.config import settings  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = json.loads((ROOT / "examples" / "example-traffic.report.json").read_text(encoding="utf-8"))
EXAMPLE_ID = EXAMPLE["id"]
LOCAL = ("127.0.0.1", 50000)
REMOTE = ("203.0.113.9", 50000)
PUB, PRIV, DEF, ERR = ("20260101-000000-aaaaaa", "20260101-000000-bbbbbb", "20260101-000000-cccccc",
                       "20260101-000000-dddddd")
SECRET_TEXT = "原文全文：只有管理员能看。" * 20


def make_job(jid: str, **extra) -> dict:
    job = copy.deepcopy(EXAMPLE)
    job.pop("example", None)
    job.update(id=jid, status="done", options={"provider": "fake", "model": "fake", "max_rounds": 2})
    job["library"] = {"title": f"记录 {jid[-6:]}", "note": "管理员的私人备注", "tags": ["t"]}
    job["events"] = [{"t": 1, "msg": "内部日志 /srv/secret/path", "level": "info"}]
    job.update(extra)
    return job


@pytest.fixture()
def st(tmp_path, monkeypatch):
    monkeypatch.setattr(store_mod, "LEGACY_DIRS", [])
    s = store_mod.JobStore(tmp_path / "data" / "jobs")
    res = s.import_items([
        (make_job(PUB, visibility="public"), SECRET_TEXT),
        (make_job(PRIV, visibility="private"), SECRET_TEXT),
        (make_job(DEF), SECRET_TEXT),  # 未单独设置 → 跟随 DEFAULT_VISIBILITY
        (make_job(ERR, status="error", error="boom", synthesis=None, visibility="public"), SECRET_TEXT),
    ])
    assert len(res["imported"]) == 4, res
    monkeypatch.setattr(main, "store", s)
    return s


def client(addr=REMOTE, **kw) -> TestClient:
    return TestClient(main.app, client=addr, **kw)


def set_env_admin(monkeypatch, user="boss", password="correct horse battery"):
    monkeypatch.setattr(settings, "app_user", user)
    monkeypatch.setattr(settings, "app_password", password)


def login(c: TestClient, user="boss", password="correct horse battery", **headers):
    return c.post("/api/login", json={"username": user, "password": password}, headers=headers)


ADMIN_ONLY = [
    ("post", "/api/analyze", {"data": {"text": "x" * 50}}),
    ("post", f"/api/jobs/{PUB}/rerun", {"json": {"targets": [{"provider": "fake"}]}}),
    ("get", "/api/health", {}),
    ("post", "/api/health/check", {"json": {"provider": "fake"}}),
    ("delete", f"/api/jobs/{PUB}", {}),
    ("post", f"/api/jobs/{PUB}/cancel", {}),
    ("patch", f"/api/jobs/{PUB}/library", {"json": {"starred": True}}),
    ("post", "/api/library/bulk", {"json": {"ids": [PUB], "action": "visibility", "value": "private"}}),
    ("get", "/api/library/export", {}),
    ("post", "/api/library/export", {"json": {"ids": [PUB]}}),
    ("post", "/api/library/import", {"files": {"files": ("a.json", b"{}", "application/json")}}),
    ("get", "/docs", {}),
]


# ---------------------------------------------------------------- 密码哈希与账号存储
def test_scrypt_hash_roundtrip():
    h = auth.hash_password("s3cret-pass")
    assert auth.is_hash(h) and h.startswith(f"scrypt${auth.SCRYPT_N}$")
    assert auth.verify_password("s3cret-pass", h)
    assert not auth.verify_password("s3cret-pasS", h)
    assert not auth.verify_password("x", "scrypt$bad")
    assert auth.hash_password("s3cret-pass") != h  # 每次随机盐


def test_user_store_file_is_private_and_hashed(tmp_path):
    us = auth.UserStore(tmp_path / "u" / "users.json")
    assert us.set_password("alice", "alice-password") is True
    assert us.set_password("alice", "alice-password-2") is False
    raw = (tmp_path / "u" / "users.json").read_text(encoding="utf-8")
    assert "alice-password" not in raw and "scrypt$" in raw
    assert stat.S_IMODE((tmp_path / "u" / "users.json").stat().st_mode) == 0o600
    with pytest.raises(ValueError):
        us.set_password("bob", "short")
    with pytest.raises(ValueError):
        us.set_password("bad name", "long-enough-pw")
    assert us.delete("alice") and not us.delete("alice")


# ---------------------------------------------------------------- 访客：只读、可见性、导出
def test_guest_cannot_use_admin_endpoints(st):
    c = client()
    assert c.get("/api/session").json()["role"] == "guest"
    for method, path, kw in ADMIN_ONLY:
        r = getattr(c, method)(path, **kw)
        assert r.status_code == 401, (method, path, r.status_code, r.text)
        assert r.json().get("login") is True
    assert c.get("/").status_code == 200 and c.get("/static/app.js").status_code == 200


def test_guest_sees_only_done_and_public_records(st):
    c = client()
    ids = [x["id"] for x in c.get("/api/jobs").json()]
    assert set(ids) == {EXAMPLE_ID, PUB, DEF}  # 私有的、出错的都看不到；示例总是公开
    assert all("note" not in x and "visibility" not in x for x in c.get("/api/jobs").json())
    for jid in (PRIV, ERR, "no-such-id"):
        for suffix in ("", "/markdown", "/json", "/datablock", "/text"):
            assert c.get(f"/api/jobs/{jid}{suffix}").status_code == 404, (jid, suffix)
    job = c.get(f"/api/jobs/{PUB}").json()
    assert "events" not in job and "note" not in job["library"] and "excerpt" not in job["document"]
    assert job["library"]["title"].startswith("记录")


def test_default_visibility_private_hides_unset_records(st, monkeypatch):
    monkeypatch.setattr(settings, "default_visibility", "private")
    ids = {x["id"] for x in client().get("/api/jobs").json()}
    assert ids == {EXAMPLE_ID, PUB}


def test_guest_exports_without_source_text_and_without_model_calls(st, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("导出不应调用模型")
    monkeypatch.setattr(main, "submit", boom)
    c = client()
    md = c.get(f"/api/jobs/{PUB}/markdown")
    assert md.status_code == 200 and "reflexive-reader:data" in md.text
    data = lib.parse_markdown(md.text)
    assert "events" not in data and "note" not in data.get("library", {}) and "source_text" not in data
    js = c.get(f"/api/jobs/{PUB}/json").json()
    assert "source_text" not in js and "events" not in js
    block = c.get(f"/api/jobs/{PUB}/datablock?text=1").text
    assert "source_text" not in lib.parse_markdown(block)
    r = c.get(f"/api/jobs/{PUB}/text")
    assert r.status_code == 403 and "不对访客公开" in r.json()["detail"]


def test_public_source_text_switch(st, monkeypatch):
    monkeypatch.setattr(settings, "public_source_text", True)
    c = client()
    assert c.get("/api/session").json()["can_view_source"] is True
    assert c.get(f"/api/jobs/{PUB}/text").text == SECRET_TEXT
    assert c.get(f"/api/jobs/{PUB}/json").json()["source_text"] == SECRET_TEXT
    assert lib.parse_markdown(c.get(f"/api/jobs/{PUB}/datablock?text=1").text)["source_text"] == SECRET_TEXT
    assert "excerpt" in c.get(f"/api/jobs/{PUB}").json()["document"]
    assert c.get(f"/api/jobs/{PRIV}/text").status_code == 404  # 私有记录仍不可见


def test_guest_config_hides_server_details(st):
    cfg = client().get("/api/config").json()
    assert cfg["guest"] is True and "data_dir" not in cfg and "config_error" not in cfg
    assert all(set(p) == {"id", "label", "cli"} for p in cfg["providers"])
    full = client(LOCAL).get("/api/config").json()
    assert "data_dir" in full and "guest" not in full


def test_private_site_mode(st, monkeypatch):
    monkeypatch.setattr(settings, "public_access", False)
    set_env_admin(monkeypatch)
    c = client()
    s = c.get("/api/session").json()
    assert s["role"] == "guest" and s["public_access"] is False
    for path in ("/api/jobs", f"/api/jobs/{PUB}", f"/api/jobs/{PUB}/markdown", "/api/config", "/api/framework",
                 "/api/export/pdf/status"):
        assert c.get(path).status_code == 401, path
    assert c.get("/").status_code == 200 and c.get("/static/style.css").status_code == 200
    assert login(c).status_code == 200
    assert len(c.get("/api/jobs").json()) == 5


# ---------------------------------------------------------------- 管理员：本机 / 登录
def test_local_access_is_admin_only_when_no_admin_configured(st, monkeypatch):
    s = client(LOCAL).get("/api/session").json()
    assert s["role"] == "admin" and s["via"] == "local" and s["admins_configured"] is False
    assert client(("::1", 1)).get("/api/session").json()["role"] == "admin"
    # 经反向代理转发来的外部访客，即使直接来源是 127.0.0.1 也不是本机
    proxied = client(LOCAL).get("/api/session", headers={"X-Real-IP": "198.51.100.7"}).json()
    assert proxied["role"] == "guest"
    assert client(LOCAL).get("/api/session", headers={"X-Forwarded-For": "1.2.3.4, 198.51.100.7"}).json()["role"] == "guest"
    assert client(LOCAL).get("/api/session", headers={"Forwarded": "for=1.2.3.4"}).json()["role"] == "guest"
    # SSH 隧道连到 Nginx：代理报告的来源仍是本机
    assert client(LOCAL).get("/api/session", headers={"X-Real-IP": "127.0.0.1"}).json()["role"] == "admin"
    # 外部地址伪造转发头没有用
    assert client().get("/api/session", headers={"X-Real-IP": "127.0.0.1"}).json()["role"] == "guest"
    # 一旦配置了管理员，本机访问也必须登录
    set_env_admin(monkeypatch)
    assert client(LOCAL).get("/api/session").json()["role"] == "guest"
    r = client().post("/api/login", json={"username": "x", "password": "y"})
    assert r.status_code == 401


def test_login_with_env_password_and_cookie_flags(st, monkeypatch):
    set_env_admin(monkeypatch)
    c = client()
    bad = login(c, password="wrong")
    assert bad.status_code == 401 and "错误" in bad.json()["detail"] and auth.COOKIE not in c.cookies
    r = login(c)
    assert r.status_code == 200 and r.json()["role"] == "admin" and r.json()["user"] == "boss"
    sc = r.headers["set-cookie"].lower()
    assert "httponly" in sc and "samesite=lax" in sc and "secure" not in sc and "max-age=" in sc
    assert c.get("/api/session").json()["role"] == "admin"
    ids = {x["id"] for x in c.get("/api/jobs").json()}
    assert ids == {EXAMPLE_ID, PUB, PRIV, DEF, ERR}
    vis = {x["id"]: x["visibility"] for x in c.get("/api/jobs").json()}
    assert vis[PRIV] == "private" and vis[DEF] == "public" and vis[EXAMPLE_ID] == "public"
    assert c.get(f"/api/jobs/{PRIV}/text").text == SECRET_TEXT
    assert "events" in c.get(f"/api/jobs/{PRIV}").json()
    # 退出
    out = c.post("/api/logout")
    assert out.status_code == 200 and out.json()["role"] == "guest"
    assert c.get("/api/session").json()["role"] == "guest"
    # HTTPS（经受信任的反向代理）时 Cookie 带 Secure
    r2 = login(client(LOCAL), **{"X-Forwarded-Proto": "https", "X-Real-IP": "198.51.100.8"})
    assert "secure" in r2.headers["set-cookie"].lower()


def test_env_password_may_be_scrypt_hash(st, monkeypatch):
    set_env_admin(monkeypatch, password=auth.hash_password("hashed-in-env"))
    c = client()
    assert login(c, password="hashed-in-env").status_code == 200
    assert login(client(), password=settings.app_password).status_code == 401  # 哈希串本身不能当密码


def test_password_change_invalidates_old_sessions(st, monkeypatch):
    set_env_admin(monkeypatch)
    c = client()
    assert login(c).status_code == 200
    monkeypatch.setattr(settings, "app_password", "a brand new password")
    assert c.get("/api/session").json()["role"] == "guest"  # .env 改了密码 → 旧 Cookie 失效
    # users.json 账号：passwd 后旧 Cookie 失效；删除后也失效
    auth.users.set_password("alice", "alice-password-1")
    c2 = client()
    assert login(c2, "alice", "alice-password-1").status_code == 200
    assert c2.get("/api/session").json()["user"] == "alice"
    time.sleep(0.01)
    auth.users.set_password("alice", "alice-password-2")
    assert c2.get("/api/session").json()["role"] == "guest"
    assert login(c2, "alice", "alice-password-2").status_code == 200
    auth.users.delete("alice")
    assert c2.get("/api/session").json()["role"] == "guest"


def test_users_json_takes_precedence_over_env(st, monkeypatch):
    set_env_admin(monkeypatch, user="admin", password="env-password-1")
    auth.users.set_password("admin", "file-password-1")
    assert login(client(), "admin", "env-password-1").status_code == 401
    assert login(client(), "admin", "file-password-1").status_code == 200
    assert set(auth.admin_names()) == {"admin"}


def test_tampered_or_expired_cookie_is_ignored(st, monkeypatch):
    set_env_admin(monkeypatch)
    acc = auth.account("boss")
    tok = auth.make_token(acc)
    assert auth.read_token(tok) == "boss"
    body, sig = tok.split(".")
    forged = auth._b64(json.dumps({"u": "boss", "v": acc["ver"], "iat": 0, "exp": 2 ** 40}).encode())
    assert auth.read_token(f"{forged}.{sig}") is None
    assert auth.read_token(tok + "x") is None and auth.read_token("garbage") is None
    old = auth.make_token(acc, now=time.time() - settings.session_days * 86400 - 10)
    assert auth.read_token(old) is None
    c = client()
    c.cookies.set(auth.COOKIE, f"{forged}.{sig}")
    assert c.get("/api/session").json()["role"] == "guest"
    # 换了签名密钥 → 旧 Cookie 全部失效
    monkeypatch.setattr(settings, "secret_key", "another-secret-key-0123456789-abcdefghij")
    assert auth.read_token(tok) is None


# ---------------------------------------------------------------- 管理员操作：可见性设置
def test_admin_sets_visibility_single_and_bulk(st):
    c = client(LOCAL)
    r = c.patch(f"/api/jobs/{PRIV}/library", json={"visibility": "public"})
    assert r.status_code == 200 and r.json()["visibility"] == "public"
    assert PRIV in {x["id"] for x in client().get("/api/jobs").json()}
    r = c.post("/api/library/bulk", json={"ids": [PUB, PRIV, DEF, EXAMPLE_ID], "action": "visibility", "value": "private"})
    assert set(r.json()["done"]) == {PUB, PRIV, DEF} and r.json()["failed"] == [EXAMPLE_ID]
    assert {x["id"] for x in client().get("/api/jobs").json()} == {EXAMPLE_ID}
    assert c.patch(f"/api/jobs/{PUB}/library", json={"visibility": "default"}).json()["visibility"] == "public"
    assert c.patch(f"/api/jobs/{PUB}/library", json={"visibility": "secret"}).status_code == 400
    assert c.patch(f"/api/jobs/{EXAMPLE_ID}/library", json={"visibility": "private"}).status_code == 400
    # 只改可见性不会动整理信息；整理与可见性可一起改
    r = c.patch(f"/api/jobs/{DEF}/library", json={"visibility": "public", "starred": True})
    assert r.json()["library"]["starred"] is True and r.json()["library"]["note"] == "管理员的私人备注"
    # 备份 ZIP 带上可见性设置，导入后保留
    data = c.post("/api/library/export", json={"ids": [PRIV]}).content
    items, errs = lib.parse_import("b.zip", data)
    assert not errs and items[0][0]["visibility"] == "private"


def test_visibility_in_summary_and_validation():
    j = make_job(PUB, visibility="private")
    assert lib.summarize(j)["visibility"] == "private"
    assert lib.summarize(make_job(PUB))["visibility"] == ""
    job, _ = lib.validate_job(make_job(PUB, visibility="weird"))
    assert "visibility" not in job
    assert store_mod.INDEX_VERSION >= 4


# ---------------------------------------------------------------- 限流
def test_login_rate_limit_per_ip(st, monkeypatch):
    set_env_admin(monkeypatch)
    monkeypatch.setattr(settings, "login_max_failures", 3)
    c = client()
    msgs = [login(c, password=f"wrong{i}").json()["detail"] for i in range(3)]
    assert "再失败 1 次" in msgs[1]
    r = login(c)  # 密码正确也要等
    assert r.status_code == 429 and int(r.headers["retry-after"]) > 0 and "分钟后再试" in r.json()["detail"]
    assert login(client(("203.0.113.10", 1))).status_code == 200  # 其他 IP 不受影响
    # 经反向代理时按真实 IP 计数；外部伪造的 X-Real-IP 不会被采信
    p = client(LOCAL)
    for i in range(3):
        login(p, password="bad", **{"X-Real-IP": "198.51.100.20"})
    assert login(p, **{"X-Real-IP": "198.51.100.20"}).status_code == 429
    assert login(p, **{"X-Real-IP": "198.51.100.21"}).status_code == 200
    spoof = client(("203.0.113.9", 2))
    assert login(spoof, **{"X-Real-IP": "8.8.8.8"}).status_code == 429  # 仍按 203.0.113.9 计
    # 成功登录清零
    auth.login_failures.reset()
    login(c, password="bad")
    assert login(c).status_code == 200
    assert auth.login_failures.count(REMOTE[0], 900) == 0


def test_guest_pdf_rate_limit(st, monkeypatch):
    calls = []
    monkeypatch.setattr(main.export_pdf, "html_to_pdf", lambda html, title="": calls.append(1) or b"%PDF-1.7 fake")
    monkeypatch.setattr(main.export_pdf, "status", lambda refresh=False: {"available": True, "engine": "playwright",
                                                                         "reason": "Chromium：/opt/x"})
    monkeypatch.setattr(settings, "guest_pdf_per_hour", 2)
    c = client()
    assert "reason" not in c.get("/api/export/pdf/status").json()
    body = {"html": "<p>hi</p>", "filename": "a.pdf"}
    assert c.post("/api/export/pdf", json=body).status_code == 200
    assert c.post("/api/export/pdf", json=body).status_code == 200
    r = c.post("/api/export/pdf", json=body)
    assert r.status_code == 429 and "每小时最多" in r.json()["detail"] and len(calls) == 2
    assert client(("203.0.113.77", 1)).post("/api/export/pdf", json=body).status_code == 200
    admin = client(LOCAL)
    for _ in range(4):
        assert admin.post("/api/export/pdf", json=body).status_code == 200  # 管理员不限
    monkeypatch.setattr(settings, "guest_pdf_per_hour", 0)
    assert client(("203.0.113.78", 1)).get("/api/export/pdf/status").json()["available"] is False
    assert client(("203.0.113.78", 1)).post("/api/export/pdf", json=body).status_code == 429


# ---------------------------------------------------------------- 跨站提交
def test_cross_site_writes_are_rejected(st, monkeypatch):
    set_env_admin(monkeypatch)
    c = client()
    assert login(c, Origin="https://evil.example").status_code == 403  # 登录也防跨站
    assert login(c, Origin="http://testserver").status_code == 200
    for h in ({"Origin": "https://evil.example"}, {"Referer": "https://evil.example/x"},
              {"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"}, {"Origin": "null"}):
        r = c.patch(f"/api/jobs/{PUB}/library", json={"starred": True}, headers=h)
        assert r.status_code == 403 and "跨站" in r.json()["detail"], h
    ok = c.patch(f"/api/jobs/{PUB}/library", json={"starred": True},
                 headers={"Origin": "http://testserver:8080", "Sec-Fetch-Site": "same-origin"})
    assert ok.status_code == 200  # 只比较主机名（Nginx 的 Host 不含端口）
    assert c.post("/api/logout", headers={"Origin": "https://evil.example"}).status_code == 403
    assert c.get("/api/jobs", headers={"Origin": "https://evil.example"}).status_code == 200  # 只读请求不受影响


# ---------------------------------------------------------------- 命令行 python -m app.users
def test_users_cli(st, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr("sys.stdin", io.StringIO("cli-password-1\n"))
    assert users_cli._cli(["add", "carol", "--stdin"]) == 0
    assert auth.users.get("carol") and login(client(), "carol", "cli-password-1").status_code == 200
    monkeypatch.setattr("sys.stdin", io.StringIO("x\n"))
    assert users_cli._cli(["add", "carol", "--stdin"]) == 1  # 已存在
    monkeypatch.setattr("sys.stdin", io.StringIO("short\n"))
    assert users_cli._cli(["passwd", "carol", "--stdin"]) == 1  # 太短
    monkeypatch.setattr("sys.stdin", io.StringIO("cli-password-2\n"))
    assert users_cli._cli(["passwd", "carol", "--stdin"]) == 0
    assert users_cli._cli(["passwd", "nobody", "--stdin"]) == 1
    monkeypatch.setattr("sys.stdin", io.StringIO("env-hash-password\n"))
    capsys.readouterr()
    assert users_cli._cli(["hash", "--stdin"]) == 0
    h = capsys.readouterr().out.strip().splitlines()[0]
    assert auth.verify_password("env-hash-password", h)
    assert users_cli._cli(["list"]) == 0 and "carol" in capsys.readouterr().out
    # logout-all：更换签名密钥，已登录的浏览器失效
    monkeypatch.setattr(settings, "secret_key", "")
    c = client()
    assert login(c, "carol", "cli-password-2").status_code == 200
    assert (tmp_path / "secret.key").exists()
    assert stat.S_IMODE((tmp_path / "secret.key").stat().st_mode) == 0o600
    assert users_cli._cli(["logout-all"]) == 0
    assert c.get("/api/session").json()["role"] == "guest"
    assert users_cli._cli(["del", "carol"]) == 0 and users_cli._cli(["del", "carol"]) == 1
    assert users_cli._cli(["--help"]) == 0


def test_login_without_any_admin_explains(st):
    r = client().post("/api/login", json={"username": "admin", "password": "whatever"})
    assert r.status_code == 400 and "APP_PASSWORD" in r.json()["detail"]
