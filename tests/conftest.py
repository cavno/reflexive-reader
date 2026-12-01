"""测试公共设置：每个测试都使用隔离的管理员账号存储与签名密钥，不受服务器上 .env / users.json 的影响。"""
from __future__ import annotations

import os

os.environ["LLM_PROVIDER"] = "fake"
os.environ.setdefault("DATA_DIR", "/tmp/reflexive-reader-test")

import pytest  # noqa: E402

from app import auth, runtime  # noqa: E402
from app.config import settings  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_auth(tmp_path, monkeypatch):
    """默认：未配置任何管理员、整站对访客开放、原文不公开。需要别的设置的测试自行 monkeypatch。"""
    monkeypatch.setattr(auth, "users", auth.UserStore(tmp_path / "users.json"))
    monkeypatch.setattr(settings, "app_user", "admin")
    monkeypatch.setattr(settings, "app_password", "")
    monkeypatch.setattr(settings, "secret_key", "test-secret-key-0123456789-abcdefghijklmnop")
    monkeypatch.setattr(settings, "public_access", True)
    monkeypatch.setattr(settings, "public_source_text", False)
    monkeypatch.setattr(settings, "default_visibility", "public")
    monkeypatch.setattr(settings, "guest_pdf_per_hour", 10)
    monkeypatch.setattr(settings, "login_max_failures", 5)
    monkeypatch.setattr(settings, "cookie_secure", "auto")
    auth.login_failures.reset()
    auth.guest_pdf.reset()
    # 网页设置：写到临时文件，且每个测试开始时没有任何网页覆盖项
    monkeypatch.setattr(runtime, "PATH", tmp_path / "settings.json")
    monkeypatch.setattr(runtime, "_OVERRIDES", {})
    monkeypatch.setattr(runtime, "_META", {})
    monkeypatch.setattr(settings, "model_lists", dict(settings.model_lists))
    for f in runtime.FIELDS:  # runtime.update 直接改 settings 属性：登记原值，测试结束时由 monkeypatch 还原
        if not f.attr.startswith("model_lists:"):
            monkeypatch.setattr(settings, f.attr, getattr(settings, f.attr))
    yield
    auth.login_failures.reset()
    auth.guest_pdf.reset()
