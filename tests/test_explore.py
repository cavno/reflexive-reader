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

DOUBAN_TOP250 = """<html><body><table><tr class="item">
  <td><a class="nbg" href="https://book.douban.com/subject/1007305/"><img src="https://img.doubanio.com/s1.jpg"></a></td>
  <td><div class="pl2"><a href="https://book.douban.com/subject/1007305/" title="红楼梦">红楼梦</a></div>
  <p class="pl">[清] 曹雪芹 著 / 人民文学出版社 / 1996-12 / 59.70元</p>
  <div class="star"><span class="rating_nums">9.6</span></div>
  <p class="quote"><span class="inq">都云作者痴，谁解其中味？</span></p></td>
</tr></table></body></html>"""

DOUBAN_LATEST = """<html><body><ul class="chart-dashed-list">
<li class="media clearfix"><div class="media__img"><a href="https://book.douban.com/subject/37000001/"><img class="subject-cover" src="https://img.doubanio.com/n1.jpg"></a></div>
<div class="media__body"><h2 class="clearfix"><a class="fleft" href="https://book.douban.com/subject/37000001/">新书一号</a></h2>
<p class="subject-abstract color-gray">张三 / 2026-11 / 某出版社</p>
<p class="clearfix w250"><span class="font-small color-red fleft">8.7</span></p>
<p class="detail">一本关于阅读的新书。</p></div></li>
</ul></body></html>"""

GUTENDEX_JSON = {"count": 2, "results": [
    {"id": 1342, "title": "Pride and Prejudice", "authors": [{"name": "Austen, Jane", "birth_year": 1775, "death_year": 1817}],
     "subjects": ["Courtship -- Fiction"], "languages": ["en"], "download_count": 90000,
     "formats": {"application/epub+zip": "https://www.gutenberg.org/ebooks/1342.epub3.images",
                 "text/plain; charset=us-ascii": "https://www.gutenberg.org/ebooks/1342.txt.utf-8",
                 "image/jpeg": "https://www.gutenberg.org/cache/epub/1342/pg1342.cover.medium.jpg"}},
    {"id": 7, "title": "Only Text", "authors": [], "download_count": 5,
     "formats": {"text/plain; charset=utf-8": "https://www.gutenberg.org/files/7/7-0.txt",
                 "application/octet-stream": "https://www.gutenberg.org/files/7/7-0.zip"}},
]}

OPENALEX_JSON = {"results": [
    {"id": "https://openalex.org/W1", "doi": "https://doi.org/10.1/abc", "display_name": "Cited Work",
     "authorships": [{"author": {"display_name": "Ann"}}, {"author": {"display_name": "Bob"}}],
     "publication_date": "2026-03-01", "cited_by_count": 321,
     "primary_location": {"source": {"display_name": "Nature"}, "landing_page_url": "https://nature.com/x"},
     "best_oa_location": {"pdf_url": "https://example.org/w1.pdf"}, "open_access": {"is_oa": True},
     "abstract_inverted_index": {"world": [1], "Hello": [0], "again": [2]}},
    {"id": "https://openalex.org/W2", "doi": None, "display_name": "Arxiv Work", "authorships": [],
     "cited_by_count": 50, "primary_location": {"landing_page_url": "https://arxiv.org/abs/2501.00001"},
     "best_oa_location": {"pdf_url": "https://arxiv.org/pdf/2501.00001v2", "landing_page_url": "https://arxiv.org/abs/2501.00001v2"},
     "open_access": {"is_oa": True}},
    {"id": "https://openalex.org/W3", "doi": "https://doi.org/10.1/closed", "display_name": "Closed Work",
     "authorships": [], "cited_by_count": 10, "primary_location": None, "best_oa_location": None,
     "open_access": {"is_oa": False}},
]}

BIORXIV_JSON = {"messages": [{"status": "ok"}], "collection": [
    {"doi": "10.1101/2026.12.01.000001", "title": "Old Version", "authors": "Li, A.; Wang, B.", "date": "2026-12-01",
     "version": "1", "type": "new results", "category": "cell_biology", "abstract": "v1 abs"},
    {"doi": "10.1101/2026.12.01.000001", "title": "New Version", "authors": "Li, A.; Wang, B.", "date": "2026-12-06",
     "version": "2", "type": "new results", "category": "cell_biology", "abstract": "v2 abs"},
    {"doi": "10.1101/2026.12.03.000002", "title": "Middle Paper", "authors": "Chen, C.", "date": "2026-12-03",
     "version": "1", "type": "new results", "category": "neuroscience", "abstract": "mid"},
]}

DOAB_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">
  <ListRecords>
    <record>
      <header status="deleted"><identifier>oai:doab:del</identifier></header>
    </record>
    <record>
      <header><identifier>oai:doab:2</identifier><datestamp>2026-11-20T00:00:00Z</datestamp></header>
      <metadata><oai_dc:dc xmlns:oai_dc="http://www.openarchives.org/OAI/2.0/oai_dc/" xmlns:dc="http://purl.org/dc/elements/1.1/">
        <dc:title>Landing Only Monograph</dc:title>
        <dc:creator>Author B</dc:creator>
        <dc:description>Only landing page.</dc:description>
        <dc:identifier type="URL">https://directory.doabooks.org/handle/20.500.12854/2</dc:identifier>
      </oai_dc:dc></metadata>
    </record>
    <record>
      <header><identifier>oai:doab:1</identifier><datestamp>2026-11-10T00:00:00Z</datestamp></header>
      <metadata><oai_dc:dc xmlns:oai_dc="http://www.openarchives.org/OAI/2.0/oai_dc/" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:oapen="http://purl.org/dc/elements/1.1/">
        <dc:title>Open Access Philosophy</dc:title>
        <dc:creator>Alice Smith</dc:creator><dc:creator>Bob Jones</dc:creator>
        <dc:description>Full open access book.</dc:description>
        <dc:publisher>Open Press</dc:publisher>
        <dc:language>eng</dc:language>
        <dc:date type="Issued">2026</dc:date>
        <oapen:pages>320</oapen:pages>
        <dc:identifier type="URL">https://directory.doabooks.org/handle/20.500.12854/1</dc:identifier>
        <dc:identifier>https://press.example/oa-phil.pdf</dc:identifier>
      </oai_dc:dc></metadata>
    </record>
  </ListRecords>
</OAI-PMH>"""

SE_ATOM = b"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:media="http://search.yahoo.com/mrss/">
  <entry>
    <id>https://standardebooks.org/ebooks/marcus-aurelius/meditations/george-long</id>
    <title>Meditations</title>
    <author><name>Marcus Aurelius</name></author>
    <published>2026-12-01T00:00:00Z</published>
    <summary type="text">Stoic philosophy notebook.</summary>
    <category scheme="https://standardebooks.org/vocab/subjects" term="Philosophy"/>
    <media:thumbnail url="https://standardebooks.org/cover.jpg"/>
    <link rel="enclosure" type="application/epub+zip" href="https://standardebooks.org/med.epub?source=feed"/>
    <link rel="enclosure" type="application/xhtml+xml" href="https://standardebooks.org/ebooks/marcus-aurelius/meditations/george-long/text/single-page"/>
  </entry>
</feed>"""

SE_CATALOG = """<?xml version="1.0" encoding="utf-8"?>
<html><body><ol class="ebooks-list">
  <li about="/ebooks/plato/republic/benjamin-jowett" typeof="schema:Book">
    <img src="/images/covers/republic.jpg"/>
    <p><a href="/ebooks/plato/republic/benjamin-jowett"><span property="schema:name">The Republic</span></a></p>
    <p class="author"><a href="/ebooks/plato"><span property="schema:name">Plato</span></a></p>
  </li>
</ol></body></html>"""

WIKISOURCE_JSON = {"query": {"pages": {
    "10": {"pageid": 10, "title": "商君書/卷一", "length": 15000, "fullurl": "https://zh.wikisource.org/wiki/%E5%95%86%E5%90%9B%E6%9B%B8/%E5%8D%B7%E4%B8%80", "extract": "更法第一"},
    "11": {"pageid": 11, "title": "韓非子", "length": 8200, "fullurl": "https://zh.wikisource.org/wiki/%E9%9F%93%E9%9D%9E%E5%AD%90", "extract": "法家集大成著作。"},
    "12": {"pageid": 12, "title": "管子", "length": 1200, "fullurl": "https://zh.wikisource.org/wiki/%E7%AE%A1%E5%AD%90", "extract": "齐国政论汇编。"},
}}}

S2_JSON = {"data": [
    {"paperId": "p1", "title": "Low Cited", "authors": [{"name": "A"}], "year": 2026, "citationCount": 5,
     "abstract": "abs1", "url": "https://www.semanticscholar.org/paper/p1", "venue": "ICML"},
    {"paperId": "p2", "title": "Top Cited OA", "authors": [{"name": "B"}, {"name": "C"}], "year": 2026,
     "publicationDate": "2026-05-01", "citationCount": 420, "abstract": "abs2",
     "url": "https://www.semanticscholar.org/paper/p2", "venue": "NeurIPS",
     "openAccessPdf": {"url": "https://oa.example/p2.pdf"}, "externalIds": {"ArXiv": "2605.00123"}},
]}

PMC_ESEARCH = {"esearchresult": {"idlist": ["13197620", "11970583"]}}
PMC_ESUMMARY = {"result": {
    "13197620": {
        "uid": "13197620", "title": "AI Literacy in Hospitals", "pubdate": "2026", "source": "J Nurs Manag",
        "authors": [{"name": "Xu D"}, {"name": "Zheng Y"}],
        "articleids": [{"idtype": "pmcid", "value": "PMC13197620"}, {"idtype": "doi", "value": "10.1111/test"}],
    },
    "11970583": {
        "uid": "11970583", "title": "Neural Coding Review", "pubdate": "2025", "source": "PLoS Biol",
        "authors": [{"name": "Lin C"}],
        "articleids": [],
    },
}}

DOAJ_JSON = {"results": [
    {"id": "doaj-1", "bibjson": {
        "title": "Epistemic Reflexivity in Open Science",
        "author": [{"name": "Elena V."}],
        "abstract": "An open access philosophy article.",
        "year": "2026",
        "journal": {"title": "Logos", "language": ["EN", "ES"]},
        "identifier": [{"type": "doi", "id": "10.15443/RL3653"}],
        "link": [
            {"type": "fulltext", "content_type": "HTML", "url": "https://revistas.example/article/1"},
            {"type": "fulltext", "content_type": "PDF", "url": "https://revistas.example/article/1.pdf"},
        ],
    }},
]}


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
    headers_seen: list[dict] = []
    routes = {
        "api.nytimes.com/svc/books/v3/lists/current": lambda: _resp(json=NYT_JSON),
        "api.nytimes.com/svc/books/v3/lists/names": lambda: _resp(json={"status": "OK"}),
        "www.amazon.com": lambda: _resp(text=AMAZON_HTML),
        "openlibrary.org/trending": lambda: _resp(json=OL_JSON),
        "huggingface.co/api/daily_papers": lambda: _resp(json=HF_JSON),
        "export.arxiv.org": lambda: _resp(content=ARXIV_XML),
        "book.douban.com/top250": lambda: _resp(text=DOUBAN_TOP250),
        "book.douban.com/latest": lambda: _resp(text=DOUBAN_LATEST),
        "gutendex.com": lambda: _resp(json=GUTENDEX_JSON),
        "api.openalex.org": lambda: _resp(json=OPENALEX_JSON),
        "api.biorxiv.org": lambda: _resp(json=BIORXIV_JSON),
        "directory.doabooks.org/oai/request": lambda: _resp(content=DOAB_XML),
        "standardebooks.org/feeds/atom/new-releases": lambda: _resp(content=SE_ATOM),
        "standardebooks.org/ebooks": lambda: _resp(text=SE_CATALOG),
        "zh.wikisource.org/w/api.php": lambda: _resp(json=WIKISOURCE_JSON),
        "api.semanticscholar.org/graph/v1/paper/search": lambda: _resp(json=S2_JSON),
        "eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi": lambda: _resp(json=PMC_ESEARCH),
        "eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi": lambda: _resp(json=PMC_ESUMMARY),
        "doaj.org/api/search/articles": lambda: _resp(json=DOAJ_JSON),
    }

    def fake(url, *, params=None, headers=None):
        calls.append((url, params or {}))
        headers_seen.append(dict(headers or {}))
        for k, fn in routes.items():
            if k in url:
                return fn()
        raise AssertionError(f"unexpected url {url}")

    monkeypatch.setattr(explore, "http_get", fake)
    monkeypatch.setattr(settings, "nyt_api_key", "")
    monkeypatch.setattr(settings, "openalex_api_key", "")
    monkeypatch.setattr(settings, "semantic_scholar_api_key", "")
    monkeypatch.setattr(settings, "explore_cache_minutes", 60)
    explore.clear_cache()
    yield calls, routes
    explore.clear_cache()


def test_nyt_disabled_without_key(fake_http):
    src = {s["key"]: s for s in explore.list_sources()}
    assert src["nyt"]["enabled"] is False and src["nyt"]["needs_key"] == "NYT_API_KEY"
    assert all(src[k]["enabled"] for k in src if k != "nyt")
    assert {"douban", "gutenberg", "doab", "standardebooks", "wikisource", "openalex", "biorxiv", "semanticscholar", "pmc", "doaj"} <= set(src)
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


def test_no_piracy_sources():
    names = " ".join(f"{k} {s.label} {s.homepage}" for k, s in explore.SOURCES.items()).lower()
    for bad in ("z-lib", "zlib", "sci-hub", "scihub", "libgen"):
        assert bad not in names


def test_douban_top250_two_pages(fake_http):
    d = explore.get_list("douban", "top250")
    assert [c[0] for c in fake_http[0]] == ["https://book.douban.com/top250?start=0", "https://book.douban.com/top250?start=25"]
    a = d["items"][0]
    assert a["title"] == "红楼梦" and a["authors"] == "[清] 曹雪芹 著" and a["id"] == "1007305"
    assert "豆瓣 9.6 分" in a["meta"] and a["description"] == "都云作者痴，谁解其中味？"
    assert a["url"] == "https://book.douban.com/subject/1007305/" and a["image"].endswith("s1.jpg")
    assert len(d["items"]) == 1  # 两页返回同一条目时跨页去重


def test_douban_latest_and_block(fake_http):
    d = explore.get_list("douban", "latest")
    (b,) = d["items"]
    assert b["title"] == "新书一号" and b["authors"] == "张三" and "豆瓣 8.7 分" in b["meta"]
    assert b["description"] == "一本关于阅读的新书。"
    explore.clear_cache()
    fake_http[1]["book.douban.com/latest"] = lambda: _resp(text="<html>请访问 sec.douban.com 完成验证</html>")
    with pytest.raises(explore.ExploreError, match="拦截"):
        explore.get_list("douban", "latest")
    fake_http[1]["book.douban.com/top250"] = lambda: _resp(418, text="")
    with pytest.raises(explore.ExploreError, match="418"):
        explore.get_list("douban", "top250")


def test_gutenberg_fulltext_links(fake_http):
    d = explore.get_list("gutenberg", "en")
    assert fake_http[0][-1][1] == {"sort": "popular", "languages": "en"}
    pp, only = d["items"]
    assert pp["ingest_url"] == "https://www.gutenberg.org/ebooks/1342.epub3.images"  # 优先 EPUB
    assert pp["authors"] == "Austen, Jane（1775–1817）" and "公版 · 全文可用" in pp["meta"]
    assert only["ingest_url"] == "https://www.gutenberg.org/files/7/7-0.txt"  # 不用 zip
    explore.get_list("gutenberg", "")
    assert fake_http[0][-1][1] == {"sort": "popular"}


def test_openalex_parse_and_optional_key(fake_http, monkeypatch):
    d = explore.get_list("openalex", "27")
    params = fake_http[0][-1][1]
    assert "primary_topic.field.id:27" in params["filter"] and params["sort"] == "cited_by_count:desc"
    assert "api_key" not in params
    w1, w2, w3 = d["items"]
    assert w1["description"] == "Hello world again" and w1["ingest_url"] == "https://example.org/w1.pdf"
    assert w1["url"] == "https://doi.org/10.1/abc" and "被引 321 次" in w1["meta"] and "Nature" in w1["meta"]
    assert w2["ingest_url"] == "https://arxiv.org/pdf/2501.00001"
    assert w3["ingest_url"] == "" and "非开放获取" in w3["meta"]
    monkeypatch.setattr(settings, "openalex_api_key", "oa-key-9")
    explore.get_list("openalex", "17", refresh=True)
    assert fake_http[0][-1][1]["api_key"] == "oa-key-9"
    assert explore.verify_openalex_key("oa-key-9")["ok"] is True


def test_biorxiv_dedup_versions(fake_http):
    d = explore.get_list("biorxiv", "medrxiv")
    assert fake_http[0][-1][0] == "https://api.biorxiv.org/details/medrxiv/7d/0/json"
    a, b = d["items"]
    assert a["title"] == "New Version" and a["description"] == "v2 abs"
    assert a["ingest_url"] == "https://www.medrxiv.org/content/10.1101/2026.12.01.000001v2.full.pdf"
    assert a["authors"] == "Li, A., Wang, B." and "cell biology" in a["meta"]
    assert b["title"] == "Middle Paper"


def test_doab_oai_prioritizes_fulltext_and_skips_deleted(fake_http):
    d = explore.get_list("doab", "com_20.500.12854_5")
    assert len(d["items"]) == 2
    first, second = d["items"]
    # 带 PDF 直链的开放获取专著排在前面，且忽略 status="deleted" 记录
    assert first["title"] == "Open Access Philosophy"
    assert first["authors"] == "Alice Smith, Bob Jones"
    assert first["ingest_url"] == "https://press.example/oa-phil.pdf"
    assert first["url"] == "https://directory.doabooks.org/handle/20.500.12854/1"
    assert "320 页" in first["meta"] and "开放获取 · 全文直链" in first["meta"]
    assert second["title"] == "Landing Only Monograph" and second["ingest_url"] == ""


def test_standardebooks_atom_and_catalog_no_xml_warning(fake_http):
    import warnings
    from bs4 import XMLParsedAsHTMLWarning

    d_new = explore.get_list("standardebooks", "new-releases")
    (m,) = d_new["items"]
    assert m["title"] == "Meditations" and m["authors"] == "Marcus Aurelius"
    assert m["ingest_url"].endswith("/text/single-page")
    assert m["image"] == "https://standardebooks.org/cover.jpg"
    assert "Philosophy" in m["meta"]

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", XMLParsedAsHTMLWarning)
        d_phil = explore.get_list("standardebooks", "philosophy")
    assert not [w for w in caught if issubclass(w.category, XMLParsedAsHTMLWarning)]
    (rep,) = d_phil["items"]
    assert rep["title"] == "The Republic" and rep["authors"] == "Plato"
    assert rep["ingest_url"] == "https://standardebooks.org/ebooks/plato/republic/benjamin-jowett/text/single-page"
    assert rep["image"] == "https://standardebooks.org/images/covers/republic.jpg"


def test_wikisource_zh_prefers_top_level_and_length(fake_http):
    d = explore.get_list("wikisource", "Category:法家")
    titles = [x["title"] for x in d["items"]]
    # 顶层作品（无 "/"）按长度降序排在子卷前
    assert titles == ["韓非子", "管子", "商君書/卷一"]
    hfz = d["items"][0]
    assert hfz["ingest_url"] == hfz["url"] and hfz["url"].startswith("https://zh.wikisource.org/wiki/")
    assert hfz["description"] == "法家集大成著作。" and "公版中文典籍 · 全文可用" in hfz["meta"]


def test_semanticscholar_sort_optional_key_and_429_hint(fake_http, monkeypatch):
    from app import media

    d = explore.get_list("semanticscholar", "philosophy")
    assert [x["title"] for x in d["items"]] == ["Top Cited OA", "Low Cited"]
    top, low = d["items"]
    assert top["ingest_url"] == "https://arxiv.org/pdf/2605.00123"
    assert "被引 420 次" in top["meta"] and "开放获取" in top["meta"]
    assert low["ingest_url"] == "" and "仅摘要" in low["meta"]

    # 无密钥遇 429 时给出可选配 SEMANTIC_SCHOLAR_API_KEY 的中文指引
    explore.clear_cache()
    fake_http[1]["api.semanticscholar.org/graph/v1/paper/search"] = lambda: _resp(429, json={"message": "Too Many Requests"})
    with pytest.raises(explore.ExploreError, match="SEMANTIC_SCHOLAR_API_KEY"):
        explore.get_list("semanticscholar", "philosophy")

    # 配置密钥并验证通过
    fake_http[1]["api.semanticscholar.org/graph/v1/paper/search"] = lambda: _resp(json=S2_JSON)
    monkeypatch.setattr(settings, "semantic_scholar_api_key", "s2-key-xyz")
    assert media.verify_api_key("SEMANTIC_SCHOLAR_API_KEY", "s2-key-xyz")["ok"] is True


def test_pmc_esearch_and_esummary(fake_http):
    d = explore.get_list("pmc", "neuroscience")
    a, b = d["items"]
    assert a["id"] == "PMC13197620" and a["title"] == "AI Literacy in Hospitals"
    assert a["url"] == "https://pmc.ncbi.nlm.nih.gov/articles/PMC13197620/"
    assert a["ingest_url"] == "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&id=PMC13197620&retmode=xml"
    assert a["authors"] == "Xu D, Zheng Y" and "J Nurs Manag" in a["meta"]
    assert {"label": "DOI", "url": "https://doi.org/10.1111/test"} in a["links"]
    assert b["id"] == "PMC11970583" and b["ingest_url"].endswith("id=PMC11970583&retmode=xml")


def test_doaj_prefers_pdf_fulltext(fake_http):
    d = explore.get_list("doaj", "philosophy")
    (art,) = d["items"]
    assert art["title"] == "Epistemic Reflexivity in Open Science"
    assert art["authors"] == "Elena V."
    assert art["ingest_url"] == "https://revistas.example/article/1.pdf"
    assert art["url"] == "https://revistas.example/article/1"
    assert "Logos" in art["meta"] and "同行评审 · 开放获取" in art["meta"]


def test_pmc_jats_xml_ingestion():
    from app.ingest import _parse_jats_xml

    jats = b"""<?xml version="1.0" encoding="UTF-8"?>
    <pmc-articleset><article><front><article-meta>
      <title-group><article-title>Reflexive Systems in Medicine</article-title></title-group>
      <contrib-group><contrib contrib-type="author"><name><surname>Xu</surname><given-names>Da</given-names></name></contrib></contrib-group>
      <abstract><p>Abstract summary paragraph.</p></abstract>
    </article-meta></front>
    <body>
      <sec><title>Introduction</title><p>First body paragraph explaining the model.</p></sec>
      <sec><title>Discussion</title><p>Final discussion of empirical outcomes.</p></sec>
    </body></article></pmc-articleset>"""
    doc = _parse_jats_xml(jats, "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&id=PMC13197620&retmode=xml")
    assert doc is not None
    assert doc.title == "Reflexive Systems in Medicine"
    assert doc.meta["author"] == "Da Xu"
    assert "## Abstract" in doc.text and "## Introduction" in doc.text
    assert "First body paragraph" in doc.text and "Final discussion" in doc.text
