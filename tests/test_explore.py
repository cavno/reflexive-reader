"""“探索”书单 / 论文热榜：解析、缓存、降级、权限与 NYT 密钥。上游请求全部用假实现，不访问网络。"""
from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient

from app import explore, main as app_main, runtime
from app.config import settings

NYT_JSON = {
    "status": "OK",
    "results": {
        "list_name": "Hardcover Fiction", "display_name": "Hardcover Fiction", "bestsellers_date": "2026-11-28",
        "books": [
            {"rank": 1, "title": "THE GREAT NOVEL", "author": "Jane Roe", "description": "A sweeping saga.",
             "publisher": "Big House", "weeks_on_list": 3, "primary_isbn13": "9780000000001",
             "book_image": "https://img.example/1.jpg", "amazon_product_url": "https://www.amazon.com/dp/0000000001",
             "buy_links": [{"name": "Bookshop.org", "url": "https://bookshop.org/a/1"}]},
            {"rank": 2, "title": "SECOND BOOK", "author": "John Doe", "description": "", "weeks_on_list": 0,
             "primary_isbn13": "9780000000002"},
        ],
    },
}

AMAZON_HTML = """<html><body>
<div id="gridItemRoot"><div id="p13n-asin-index-0">
  <span class="zg-bdg-text">#1</span>
  <a class="a-link-normal" href="/Atomic-Habits/dp/0735211299/ref=zg_bs_g_books_d_sccl_1"><img alt="Atomic Habits" src="https://m.media-amazon.com/1.jpg"></a>
  <a class="a-link-normal" href="/Atomic-Habits/dp/0735211299/ref=zg_bs_g_books_d_sccl_1"><span><div class="_cDEzb_p13n-sc-css-line-clamp-1_1Fn1y">Atomic Habits</div></span></a>
  <div class="a-row a-size-small"><a class="a-size-small a-link-child" href="/stores/x"><div class="_cDEzb_p13n-sc-css-line-clamp-1_1Fn1y">James Clear</div></a></div>
  <i class="a-icon a-icon-star-small"><span class="a-icon-alt">4.8 out of 5 stars</span></i>
  <span class="a-size-small a-color-secondary">Hardcover</span>
</div></div>
<div id="gridItemRoot"><div id="p13n-asin-index-1">
  <span class="zg-bdg-text">#2</span>
  <a class="a-link-normal" href="/Other/dp/B0ABCDEFGH/ref=zg_2"><img alt="Other Book Title" src="https://m.media-amazon.com/2.jpg"></a>
</div></div>
</body></html>"""

OL_JSON = {"works": [
    {"key": "/works/OL1W", "title": "Dune", "author_name": ["Frank Herbert"], "first_publish_year": 1965,
     "cover_i": 123, "edition_count": 80},
    {"key": "/works/OL2W", "title": "Pride and Prejudice", "author_name": ["Jane Austen"], "ebook_access": "public"},
]}

HF_JSON = [
    {"paper": {"id": "2412.00001", "title": "Low Paper", "upvotes": 3, "authors": [{"name": "A"}],
               "summary": "abs low", "publishedAt": "2026-12-07T00:00:00Z"}, "publishedAt": "2026-12-07T10:00:00Z"},
    {"paper": {"id": "2412.00002", "title": "Hot Paper", "upvotes": 99, "authors": [{"name": "B"}, {"name": "C"}],
               "summary": "abs hot", "publishedAt": "2026-12-07T00:00:00Z"}, "publishedAt": "2026-12-07T09:00:00Z",
     "numComments": 4},
    {"paper": {"id": "2412.00003", "title": "Old Paper", "upvotes": 500, "authors": [],
               "summary": "abs old", "publishedAt": "2026-12-05T00:00:00Z"}, "publishedAt": "2026-12-05T09:00:00Z"},
]

ARXIV_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <id>http://arxiv.org/abs/2412.01234v2</id>
    <published>2026-12-06T18:00:00Z</published>
    <title>  A Study of
      Reflexive Reading </title>
    <summary> We study things. </summary>
    <author><name>Ada L</name></author><author><name>Alan T</name></author>
    <category term="cs.AI"/><category term="cs.CL"/>
  </entry>
</feed>"""


def _resp(status=200, json=None, text=None, content=None):
    req = httpx.Request("GET", "https://example.test/")
    if json is not None:
        return httpx.Response(status, json=json, request=req)
    if content is not None:
        return httpx.Response(status, content=content, request=req)
    return httpx.Response(status, text=text or "", request=req)


@pytest.fixture
def fake_http(monkeypatch):
    """按网址返回预置响应；calls 记录请求，routes 可在测试中改写。"""
    calls: list[tuple[str, dict]] = []
    routes = {
        "api.nytimes.com/svc/books/v3/lists/current": lambda: _resp(json=NYT_JSON),
        "api.nytimes.com/svc/books/v3/lists/names": lambda: _resp(json={"status": "OK"}),
        "www.amazon.com": lambda: _resp(text=AMAZON_HTML),
        "openlibrary.org/trending": lambda: _resp(json=OL_JSON),
        "huggingface.co/api/daily_papers": lambda: _resp(json=HF_JSON),
        "export.arxiv.org": lambda: _resp(content=ARXIV_XML),
    }

    def fake(url, *, params=None, headers=None):
        calls.append((url, params or {}))
        for k, fn in routes.items():
            if k in url:
                return fn()
        raise AssertionError(f"unexpected url {url}")

    monkeypatch.setattr(explore, "http_get", fake)
    monkeypatch.setattr(settings, "nyt_api_key", "")
    monkeypatch.setattr(settings, "explore_cache_minutes", 60)
    explore.clear_cache()
    yield calls, routes
    explore.clear_cache()


def test_nyt_disabled_without_key(fake_http):
    src = {s["key"]: s for s in explore.list_sources()}
    assert src["nyt"]["enabled"] is False and src["nyt"]["needs_key"] == "NYT_API_KEY"
    assert all(src[k]["enabled"] for k in ("amazon", "openlibrary", "hf_papers", "arxiv"))
    with pytest.raises(explore.ExploreError, match="NYT_API_KEY"):
        explore.get_list("nyt")
    assert fake_http[0] == []  # 没有密钥时不发请求


def test_nyt_parse_and_key_never_leaks(fake_http, monkeypatch):
    calls, routes = fake_http
    monkeypatch.setattr(settings, "nyt_api_key", "nyt-secret-123")
    d = explore.get_list("nyt", "hardcover-fiction")
    assert d["option"] == "hardcover-fiction" and d["list_title"] == "Hardcover Fiction"
    a, b = d["items"]
    assert a["rank"] == 1 and a["title"] == "The Great Novel" and a["authors"] == "Jane Roe"
    assert a["kind"] == "book" and a["ingest_url"] == "" and "上榜 3 周" in a["meta"]
    assert {"label": "Bookshop.org", "url": "https://bookshop.org/a/1"} in a["links"]
    assert "本周新上榜" in b["meta"]
    assert calls[-1][1]["api-key"] == "nyt-secret-123"
    assert "nyt-secret-123" not in str(d)
    # 鉴权失败：中文提示，不回显密钥
    explore.clear_cache()
    routes["api.nytimes.com/svc/books/v3/lists/current"] = lambda: _resp(401, json={"fault": "bad key"})
    with pytest.raises(explore.ExploreError) as ei:
        explore.get_list("nyt", "hardcover-fiction")
    assert "NYT_API_KEY" in str(ei.value) and "nyt-secret-123" not in str(ei.value)


def test_unknown_option_falls_back_to_default(fake_http):
    d = explore.get_list("arxiv", "not-a-cat")
    assert d["option"] == "cs.AI"
    assert fake_http[0][-1][1]["search_query"] == "cat:cs.AI"


def test_amazon_parse(fake_http):
    d = explore.get_list("amazon")
    a, b = d["items"]
    assert a["rank"] == 1 and a["title"] == "Atomic Habits" and a["authors"] == "James Clear"
    assert a["url"] == "https://www.amazon.com/Atomic-Habits/dp/0735211299" and a["id"] == "0735211299"
    assert "4.8 / 5 星" in a["meta"] and "Hardcover" in a["meta"]
    assert b["rank"] == 2 and b["title"] == "Other Book Title"  # 没有标题块时退回封面 alt


def test_amazon_captcha_is_reported(fake_http):
    fake_http[1]["www.amazon.com"] = lambda: _resp(text="<html>Enter the characters you see below — Robot Check captcha</html>")
    with pytest.raises(explore.ExploreError, match="反爬"):
        explore.get_list("amazon")


def test_openlibrary_parse(fake_http):
    d = explore.get_list("openlibrary", "weekly")
    assert "trending/weekly.json" in fake_http[0][-1][0]
    dune, pp = d["items"]
    assert dune["url"] == "https://openlibrary.org/works/OL1W"
    assert dune["image"] == "https://covers.openlibrary.org/b/id/123-M.jpg"
    assert "首版 1965" in dune["meta"] and "公版 · 可免费阅读" in pp["meta"]


def test_hf_papers_latest_day_sorted_by_upvotes(fake_http):
    d = explore.get_list("hf_papers", "today")
    assert [x["title"] for x in d["items"]] == ["Hot Paper", "Low Paper"]
    hot = d["items"][0]
    assert hot["kind"] == "paper" and hot["rank"] == 1 and hot["arxiv_id"] == "2412.00002"
    assert hot["ingest_url"] == "https://arxiv.org/pdf/2412.00002"
    assert hot["links"][0]["url"] == "https://huggingface.co/papers/2412.00002"
    assert "▲ 99 赞" in hot["meta"] and "4 条讨论" in hot["meta"]
    week = explore.get_list("hf_papers", "week")
    assert [x["title"] for x in week["items"]] == ["Old Paper", "Hot Paper", "Low Paper"]


def test_arxiv_parse(fake_http):
    d = explore.get_list("arxiv", "cs.CL")
    (p,) = d["items"]
    assert p["title"] == "A Study of Reflexive Reading" and p["authors"] == "Ada L, Alan T"
    assert p["arxiv_id"] == "2412.01234" and p["ingest_url"] == "https://arxiv.org/pdf/2412.01234"
    assert p["description"] == "We study things." and "2026-12-06" in p["meta"]


def test_cache_refresh_and_stale_fallback(fake_http):
    calls, routes = fake_http
    first = explore.get_list("openlibrary")
    assert first["cached"] is False
    again = explore.get_list("openlibrary")
    assert again["cached"] is True and len(calls) == 1
    # 强制刷新时上游失败：退回旧缓存并给出提示，而不是报错
    routes["openlibrary.org/trending"] = lambda: _resp(503, text="down")
    stale = explore.get_list("openlibrary", refresh=True)
    assert stale["stale"] is True and "503" in stale["warning"] and stale["items"] == first["items"]
    assert len(calls) == 2
    # 没有缓存时失败才报错
    with pytest.raises(explore.ExploreError, match="503"):
        explore.get_list("openlibrary", "monthly")


def test_network_error_is_friendly(fake_http):
    def boom():
        raise httpx.ConnectError("boom https://secret-url")
    fake_http[1]["huggingface.co/api/daily_papers"] = boom
    with pytest.raises(explore.ExploreError) as ei:
        explore.get_list("hf_papers")
    assert "ConnectError" in str(ei.value) and "secret-url" not in str(ei.value)


def test_api_endpoints_admin_only(fake_http):
    admin = TestClient(app_main.app, client=("127.0.0.1", 50000))  # 未配置管理员时本机访问即管理员
    r = admin.get("/api/explore/sources")
    assert r.status_code == 200 and {s["key"] for s in r.json()["sources"]} == set(explore.SOURCES)
    r = admin.get("/api/explore/arxiv", params={"option": "cs.LG"})
    assert r.status_code == 200 and r.json()["items"][0]["arxiv_id"] == "2412.01234"
    assert admin.get("/api/explore/nope").status_code == 404
    r = admin.get("/api/explore/nyt")
    assert r.status_code == 502 and "NYT_API_KEY" in r.json()["detail"]

    guest = TestClient(app_main.app, client=("203.0.113.9", 50000))
    assert guest.get("/api/explore/sources").status_code == 401
    assert guest.get("/api/explore/arxiv").status_code == 401


def test_nyt_key_via_secret_dialog(fake_http, monkeypatch, tmp_path):
    from app import media

    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(runtime, "SECRETS_PATH", tmp_path / "secrets.json")
    monkeypatch.setattr(runtime, "_SECRET_BASE", {k: "" for k in runtime.SECRET_KEYS})
    monkeypatch.setattr(runtime, "_SECRET_OVERRIDES", {})
    monkeypatch.setattr(runtime, "_SECRET_META", {})
    assert media.verify_api_key("NYT_API_KEY", "k")["ok"] is True

    admin = TestClient(app_main.app, client=("127.0.0.1", 50000))
    r = admin.put("/api/admin/secrets/NYT_API_KEY", json={"api_key": "nyt-web-key-456", "verify": True})
    assert r.status_code == 200
    assert "nyt-web-key-456" not in r.text
    assert r.json()["verification"]["ok"] is True
    assert settings.nyt_api_key == "nyt-web-key-456"
    assert any(k["key"] == "NYT_API_KEY" and k["set"] for k in r.json()["readonly"]["api_keys"])
    assert admin.get("/api/explore/nyt").json()["items"][0]["title"] == "The Great Novel"

    fake_http[1]["api.nytimes.com/svc/books/v3/lists/names"] = lambda: _resp(401, json={})
    v = media.verify_api_key("NYT_API_KEY", "bad")
    assert v["ok"] is False and v["status_code"] == 401
