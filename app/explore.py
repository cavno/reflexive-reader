"""“探索”：从公开书单与论文热榜挑选要剖析的内容。

数据源（均为只读公开接口，结果在内存中缓存 EXPLORE_CACHE_MINUTES 分钟）：
- nyt          纽约时报畅销书（官方 Books API，需要 NYT_API_KEY；未配置时该源显示为“未启用”）
- amazon       Amazon 图书畅销榜（无官方接口，尽力解析公开网页；遇到反爬验证时报错并退回缓存）
- openlibrary  Open Library 热门图书（公开 JSON 接口，无需密钥）
- hf_papers    Hugging Face 每日论文（按点赞数排序的社区热门论文，公开 JSON 接口）
- arxiv        arXiv 各领域最新论文（官方 Atom 接口）
- douban       豆瓣读书 Top 250 / 新书速递（无官方接口，尽力解析公开网页；被拦截时报错并退回缓存）
- gutenberg       Project Gutenberg 公版书下载排行（Gutendex 公开接口；附 EPUB / 纯文本全文链接，可直接剖析全文）
- doab            DOAB 开放获取学术专著（官方 OAI-PMH 公开接口；附合法 PDF/EPUB 全文链接）
- standardebooks  Standard Ebooks 精排公版英文书（官方 Atom 订阅与分类目录；附单页全文链接）
- wikisource      中文维基文库典籍（官方 MediaWiki 公开接口；公版中文经典全文直读）
- openalex        OpenAlex 近一年各学科高被引论文（公开接口；OPENALEX_API_KEY 可选，提高限额）
- biorxiv         bioRxiv / medRxiv 最新预印本（官方接口）
- semanticscholar Semantic Scholar 跨学科热门论文（官方 Graph API；SEMANTIC_SCHOLAR_API_KEY 可选，避免共享 IP 限流）
- pmc             PubMed Central (PMC) 生物医学开放获取全文（NIH NCBI 官方 E-utilities 接口）
- doaj            DOAJ 全球同行评审开放获取期刊论文（官方公开 JSON 接口，无需密钥）

不接入 Z-Library、Sci-Hub 等传播盗版的站点。

每个条目统一成 Item 字典；论文与公版/开放获取书籍附带可直接交给“网址”剖析的全文链接（ingest_url），
版权畅销书通常没有可合法获取的全文，前端提供“以简介剖析”（预填粘贴框）或提示上传电子书文件。

上游失败时：有旧缓存就返回旧结果并带 stale/warning，没有就抛 ExploreError（接口返回 502 与中文提示），
任何一个源失败都不影响其他源。
"""
from __future__ import annotations

import re
import threading
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Any, Callable
from urllib.parse import quote, urljoin

import httpx

from .config import settings


class ExploreError(Exception):
    """数据源暂不可用（网络、鉴权、反爬、格式变化等），消息直接展示给管理员。"""


@dataclass(frozen=True)
class Source:
    key: str
    label: str
    kind: str                 # book / paper
    desc: str
    options: list[tuple[str, str]] = field(default_factory=list)  # (值, 中文名)；第一个为默认
    needs_key: str = ""       # 需要的密钥名（如 NYT_API_KEY），为空表示无需密钥
    homepage: str = ""


NYT_LISTS = [
    ("combined-print-and-e-book-fiction", "虚构类（纸书 + 电子书）"),
    ("combined-print-and-e-book-nonfiction", "非虚构类（纸书 + 电子书）"),
    ("hardcover-fiction", "精装虚构类"),
    ("hardcover-nonfiction", "精装非虚构类"),
    ("paperback-nonfiction", "平装非虚构类"),
    ("advice-how-to-and-miscellaneous", "建议 / 方法 / 其他"),
    ("business-books", "商业（月榜）"),
    ("science", "科学（月榜）"),
    ("young-adult-hardcover", "青少年精装"),
]

AMAZON_LISTS = [
    ("books", "图书总榜"),
    ("kindle", "Kindle 电子书"),
    ("business", "商业与投资"),
    ("science", "科学与数学"),
    ("history", "历史"),
]
_AMAZON_PATHS = {
    "books": "/gp/bestsellers/books",
    "kindle": "/gp/bestsellers/digital-text/154606011",
    "business": "/gp/bestsellers/books/3",
    "science": "/gp/bestsellers/books/75",
    "history": "/gp/bestsellers/books/9",
}

OPENLIBRARY_PERIODS = [("daily", "今日"), ("weekly", "本周"), ("monthly", "本月"), ("yearly", "今年")]

HF_RANGES = [("today", "最新一期"), ("week", "近 7 天")]

ARXIV_CATEGORIES = [
    ("cs.AI", "人工智能 cs.AI"),
    ("cs.CL", "计算语言学 / NLP cs.CL"),
    ("cs.LG", "机器学习 cs.LG"),
    ("cs.CV", "计算机视觉 cs.CV"),
    ("cs.CY", "计算机与社会 cs.CY"),
    ("econ.GN", "经济学 econ.GN"),
    ("q-bio.NC", "神经与认知 q-bio.NC"),
    ("physics.soc-ph", "社会物理 physics.soc-ph"),
    ("stat.ML", "统计机器学习 stat.ML"),
]

DOUBAN_LISTS = [("top250", "豆瓣读书 Top 250"), ("latest", "新书速递")]

GUTENBERG_LANGS = [("", "全部语言"), ("zh", "中文"), ("en", "英文"), ("fr", "法文"), ("de", "德文")]

DOAB_SETS = [
    ("com_20.500.12854_5", "开放获取学术专著（Books）"),
    ("col_20.500.12854_12", "OAPEN 馆藏学术书"),
    ("com_20.500.12854_7", "开放获取学术章节"),
]

STANDARDEBOOKS_LISTS = [
    ("new-releases", "最新精排"),
    ("philosophy", "哲学"),
    ("nonfiction", "非虚构"),
    ("fiction", "文学小说"),
    ("science-fiction", "科幻"),
    ("biography", "传记"),
    ("poetry", "诗歌"),
]

WIKISOURCE_CATS = [
    ("Category:儒家", "儒家典籍"),
    ("Category:道家", "道家典籍"),
    ("Category:法家", "法家典籍"),
    ("Category:兵家", "兵家典籍"),
    ("Category:子部", "子部（四部丛刊）"),
    ("Category:史部", "史部（四部丛刊）"),
    ("Category:集部", "集部（四部丛刊）"),
    ("Category:史書", "史书典籍"),
]

# OpenAlex 学科（field）编号：https://api.openalex.org/fields
OPENALEX_FIELDS = [
    ("17", "计算机科学"),
    ("27", "医学"),
    ("13", "生物化学、遗传与分子生物学"),
    ("20", "经济学、计量与金融"),
    ("33", "社会科学"),
    ("32", "心理学"),
    ("31", "物理学与天文学"),
    ("12", "艺术与人文"),
    ("14", "商业、管理与会计"),
    ("23", "环境科学"),
]

BIORXIV_SERVERS = [("biorxiv", "bioRxiv 生物学"), ("medrxiv", "medRxiv 医学")]

S2_TOPICS = [
    ("artificial intelligence", "人工智能"),
    ("economics", "经济学"),
    ("philosophy", "哲学"),
    ("sociology", "社会学"),
    ("psychology", "心理学"),
    ("medicine", "医学"),
    ("physics", "物理学"),
    ("political science", "政治学"),
]

PMC_TOPICS = [
    ("artificial intelligence", "人工智能与医学"),
    ("neuroscience", "神经科学"),
    ("genetics", "遗传与基因组学"),
    ("immunology", "免疫学"),
    ("oncology", "肿瘤学"),
    ("mental health", "心理与精神健康"),
    ("public health", "公共卫生"),
    ("aging longevity", "衰老与长寿"),
]

DOAJ_SUBJECTS = [
    ("philosophy", "哲学"),
    ("economics", "经济学"),
    ("sociology", "社会学"),
    ("political science", "政治学"),
    ("law", "法学"),
    ("history", "历史学"),
    ("psychology", "心理学"),
    ("computer science", "计算机科学"),
    ("education", "教育学"),
    ("medicine", "医学"),
]

SOURCES: dict[str, Source] = {s.key: s for s in [
    Source("douban", "豆瓣读书", "book", "豆瓣读书 Top 250 与新书速递（解析公开网页，偶尔会被豆瓣拦截）。",
           DOUBAN_LISTS, homepage="https://book.douban.com/"),
    Source("nyt", "纽约时报畅销书", "book", "《纽约时报》每周畅销书榜（官方 Books API）。",
           NYT_LISTS, needs_key="NYT_API_KEY", homepage="https://www.nytimes.com/books/best-sellers/"),
    Source("amazon", "Amazon 畅销书", "book", "Amazon.com 每小时更新的图书畅销榜（解析公开网页，偶尔会被反爬拦截）。",
           AMAZON_LISTS, homepage="https://www.amazon.com/gp/bestsellers/books"),
    Source("openlibrary", "Open Library 热门", "book", "Internet Archive 旗下 Open Library 的热门图书（公开接口，无需密钥）。",
           OPENLIBRARY_PERIODS, homepage="https://openlibrary.org/trending"),
    Source("gutenberg", "古腾堡公版书", "book", "Project Gutenberg 近 30 天下载最多的公版书（Gutendex 接口），可直接剖析全文。",
           GUTENBERG_LANGS, homepage="https://www.gutenberg.org/browse/scores/top"),
    Source("doab", "DOAB 开放学术书", "book", "Directory of Open Access Books 全球开放获取学术专著库（官方 OAI-PMH 接口）；附 PDF/EPUB 直链的可直接剖析全文。",
           DOAB_SETS, homepage="https://www.doabooks.org/"),
    Source("standardebooks", "Standard Ebooks 精排公版", "book", "高质量精排英文公版经典（官方 Atom 订阅与分类目录），可直接剖析完整全文。",
           STANDARDEBOOKS_LISTS, homepage="https://standardebooks.org/ebooks"),
    Source("wikisource", "中文维基文库", "book", "中文维基文库公开古籍与经典典籍（官方 MediaWiki API），可直接剖析全文。",
           WIKISOURCE_CATS, homepage="https://zh.wikisource.org/"),
    Source("hf_papers", "Hugging Face 热门论文", "paper", "Hugging Face 每日论文，按社区点赞数排序（AI / ML 方向热榜）。",
           HF_RANGES, homepage="https://huggingface.co/papers"),
    Source("arxiv", "arXiv 最新论文", "paper", "arXiv 各领域最新提交的论文（官方 API）。",
           ARXIV_CATEGORIES, homepage="https://arxiv.org/"),
    Source("openalex", "OpenAlex 高被引论文", "paper", "OpenAlex 开放学术图谱中近 12 个月各学科被引最多的论文；有开放获取全文的可直接剖析。",
           OPENALEX_FIELDS, homepage="https://openalex.org/"),
    Source("biorxiv", "bioRxiv / medRxiv 预印本", "paper", "生物学与医学预印本平台最新发布的论文（官方 API）。",
           BIORXIV_SERVERS, homepage="https://www.biorxiv.org/"),
    Source("semanticscholar", "Semantic Scholar 热门", "paper", "Semantic Scholar 跨学科近期高被引论文（官方 Graph API；可选配 SEMANTIC_SCHOLAR_API_KEY 避免共享 IP 限流）。",
           S2_TOPICS, homepage="https://www.semanticscholar.org/"),
    Source("pmc", "PubMed Central (PMC)", "paper", "美国 NIH 旗下生物医学开放获取全文库（官方 E-utilities API），全部支持直接剖析全文。",
           PMC_TOPICS, homepage="https://pmc.ncbi.nlm.nih.gov/"),
    Source("doaj", "DOAJ 开放获取期刊", "paper", "全球同行评审开放获取期刊最新论文（DOAJ 官方公开 API，覆盖人文社科与理工全学科）。",
           DOAJ_SUBJECTS, homepage="https://doaj.org/"),
]}

USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
MAX_ITEMS = 50
HTTP_TIMEOUT = 20


# ---------------------------------------------------------------- HTTP（测试中替换为假实现）
def http_get(url: str, *, params: dict | None = None, headers: dict | None = None) -> httpx.Response:
    h = {"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"}
    h.update(headers or {})
    with httpx.Client(follow_redirects=True, timeout=HTTP_TIMEOUT, headers=h) as client:
        return client.get(url, params=params)


def _get(url: str, label: str, **kw) -> httpx.Response:
    try:
        resp = http_get(url, **kw)
    except httpx.HTTPError as exc:
        # 不回显异常原文：NYT 的密钥在查询参数里，部分异常会带上完整网址
        raise ExploreError(f"{label} 连接失败（{type(exc).__name__}），请稍后重试。") from None
    if resp.status_code in (401, 403) and label.startswith("纽约时报"):
        raise ExploreError("纽约时报 API 拒绝了请求：请检查 NYT_API_KEY 是否正确、是否已启用 Books API。")
    if resp.status_code == 429:
        raise ExploreError(f"{label} 请求过于频繁（HTTP 429），请过几分钟再试。")
    if resp.status_code >= 400:
        raise ExploreError(f"{label} 暂时不可用（HTTP {resp.status_code}）。")
    return resp


def _json(resp: httpx.Response, label: str) -> Any:
    try:
        return resp.json()
    except ValueError:
        raise ExploreError(f"{label} 返回的不是有效的 JSON，接口可能已变更。") from None


def _clean(s: Any) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip()


def _item(**kw) -> dict:
    base = {"id": "", "rank": None, "title": "", "authors": "", "description": "", "image": "",
            "url": "", "ingest_url": "", "meta": [], "links": [], "kind": "book"}
    base.update(kw)
    base["title"] = _clean(base["title"])
    base["authors"] = _clean(base["authors"])
    base["description"] = _clean(base["description"])
    base["meta"] = [_clean(m) for m in base["meta"] if _clean(m)]
    return base


# ---------------------------------------------------------------- 各数据源
def fetch_nyt(option: str) -> dict:
    key = (settings.nyt_api_key or "").strip()
    if not key:
        raise ExploreError("未配置 NYT_API_KEY：请在“网页设置”里填入纽约时报 Books API 密钥（developer.nytimes.com 免费申请）。")
    resp = _get(f"https://api.nytimes.com/svc/books/v3/lists/current/{option}.json", "纽约时报 Books API",
                params={"api-key": key})
    data = _json(resp, "纽约时报 Books API")
    res = data.get("results") if isinstance(data, dict) else None
    if not isinstance(res, dict) or not isinstance(res.get("books"), list):
        raise ExploreError("纽约时报 API 返回格式异常。")
    items = []
    for b in res["books"][:MAX_ITEMS]:
        if not isinstance(b, dict) or not b.get("title"):
            continue
        weeks = b.get("weeks_on_list") or 0
        meta = [b.get("publisher") or "", f"上榜 {weeks} 周" if weeks else "本周新上榜"]
        links = [("Amazon", b.get("amazon_product_url"))] + [
            (x.get("name"), x.get("url")) for x in (b.get("buy_links") or []) if isinstance(x, dict)]
        items.append(_item(
            id=b.get("primary_isbn13") or b.get("primary_isbn10") or b.get("title"),
            rank=b.get("rank"), title=str(b.get("title", "")).title(), authors=b.get("author") or b.get("contributor"),
            description=b.get("description"), image=b.get("book_image") or "",
            url=b.get("amazon_product_url") or "", meta=meta, kind="book",
            links=[{"label": n, "url": u} for n, u in links if n and u and str(u).startswith("http")][:4],
            isbn=b.get("primary_isbn13") or "",
        ))
    when = res.get("bestsellers_date") or res.get("published_date") or ""
    return {"items": items, "note": f"榜单日期：{when}" if when else "", "title": res.get("display_name") or ""}


def _amazon_parse(html: str, base: str) -> list[dict]:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "lxml")
    cells = soup.select("#gridItemRoot, [id^=p13n-asin-index-], .zg-grid-general-faceout")
    seen: set[str] = set()
    items: list[dict] = []
    for cell in cells:
        a = cell.select_one("a[href*='/dp/']")
        if not a:
            continue
        m = re.search(r"/dp/([A-Z0-9]{10})", a.get("href", ""))
        asin = m.group(1) if m else a.get("href", "")
        if asin in seen:
            continue
        img = cell.select_one("img")
        clamps = [_clean(x.get_text(" ")) for x in cell.select("[class*='line-clamp']")]
        clamps = [c for c in clamps if c]
        title = clamps[0] if clamps else (img.get("alt", "") if img else "")
        if not title:
            continue
        seen.add(asin)
        author = ""
        au = cell.select_one(".a-size-small.a-link-child, .a-row.a-size-small, span.a-size-small.a-color-base")
        if au:
            author = _clean(au.get_text(" "))
        elif len(clamps) > 1:
            author = clamps[1]
        rank_el = cell.select_one(".zg-bdg-text")
        rank = None
        if rank_el:
            rm = re.search(r"\d+", rank_el.get_text())
            rank = int(rm.group()) if rm else None
        meta = []
        rating = cell.select_one(".a-icon-alt")
        if rating:
            meta.append(_clean(rating.get_text()).replace(" out of 5 stars", " / 5 星"))
        price = cell.select_one("[class*='price'] span, .p13n-sc-price, ._cDEzb_p13n-sc-price_3mJ9Z")
        if price:
            meta.append(_clean(price.get_text()))
        fmt = cell.select_one(".a-size-small.a-color-secondary")
        if fmt:
            meta.append(_clean(fmt.get_text()))
        href = urljoin(base, a.get("href", "")).split("/ref=")[0]
        items.append(_item(id=asin, rank=rank or len(items) + 1, title=title, authors=author,
                           image=(img.get("src", "") if img else ""), url=href, meta=meta, kind="book",
                           links=[{"label": "Amazon", "url": href}]))
        if len(items) >= MAX_ITEMS:
            break
    return items


def fetch_amazon(option: str) -> dict:
    base = "https://www.amazon.com"
    resp = _get(base + _AMAZON_PATHS.get(option, _AMAZON_PATHS["books"]), "Amazon 畅销榜",
                headers={"Accept": "text/html,application/xhtml+xml"})
    html = resp.text
    items = _amazon_parse(html, base)
    if not items:
        if re.search(r"captcha|Robot Check|api-services-support@amazon", html, re.I):
            raise ExploreError("Amazon 暂时拦截了服务器的访问（反爬验证），请稍后再试，或先看纽约时报 / Open Library 书单。")
        raise ExploreError("没能从 Amazon 页面中解析出榜单（页面结构可能已变更）。")
    return {"items": items, "note": "Amazon 榜单每小时更新，排名以 Amazon 页面为准。"}


def fetch_openlibrary(option: str) -> dict:
    period = option if option in dict(OPENLIBRARY_PERIODS) else "daily"
    resp = _get(f"https://openlibrary.org/trending/{period}.json", "Open Library", params={"limit": MAX_ITEMS})
    data = _json(resp, "Open Library")
    works = data.get("works") if isinstance(data, dict) else None
    if not isinstance(works, list):
        raise ExploreError("Open Library 返回格式异常。")
    items = []
    for i, w in enumerate(works[:MAX_ITEMS], 1):
        if not isinstance(w, dict) or not w.get("title"):
            continue
        key = str(w.get("key") or "")
        url = f"https://openlibrary.org{key}" if key.startswith("/") else ""
        cover = w.get("cover_i")
        meta = []
        if w.get("first_publish_year"):
            meta.append(f"首版 {w['first_publish_year']}")
        if w.get("edition_count"):
            meta.append(f"{w['edition_count']} 个版本")
        if w.get("ebook_access") == "public":
            meta.append("公版 · 可免费阅读")
        items.append(_item(
            id=key or w.get("title"), rank=i, title=w.get("title"), authors=", ".join(w.get("author_name") or []),
            image=f"https://covers.openlibrary.org/b/id/{cover}-M.jpg" if cover else "",
            url=url, meta=meta, kind="book",
            links=[{"label": "Open Library", "url": url}] if url else [],
        ))
    return {"items": items, "note": ""}


def _arxiv_id(s: str) -> str:
    m = re.search(r"(\d{4}\.\d{4,5}|[a-z\-]+(?:\.[A-Z]{2})?/\d{7})(v\d+)?", s or "")
    return m.group(1) if m else ""


def _paper_links(aid: str) -> dict:
    if not aid:
        return {}
    return {
        "url": f"https://arxiv.org/abs/{aid}",
        "ingest_url": f"https://arxiv.org/pdf/{aid}",
        "links": [{"label": "arXiv", "url": f"https://arxiv.org/abs/{aid}"},
                  {"label": "PDF", "url": f"https://arxiv.org/pdf/{aid}"}],
    }


def fetch_hf_papers(option: str) -> dict:
    params: dict[str, Any] = {"limit": 100}
    resp = _get("https://huggingface.co/api/daily_papers", "Hugging Face", params=params)
    data = _json(resp, "Hugging Face")
    if not isinstance(data, list):
        raise ExploreError("Hugging Face 返回格式异常。")
    rows = []
    for d in data:
        if not isinstance(d, dict):
            continue
        p = d.get("paper") if isinstance(d.get("paper"), dict) else {}
        aid = _arxiv_id(str(p.get("id") or ""))
        title = p.get("title") or d.get("title")
        if not title:
            continue
        rows.append((d, p, aid, title))
    if option != "week" and rows:
        # “最新一期”：只保留最新发布日的论文（接口默认返回最近几天）
        dates = [str(d.get("publishedAt") or p.get("publishedAt") or "")[:10] for d, p, _, _ in rows]
        latest = max(dates)
        rows = [r for r, dt in zip(rows, dates) if dt == latest] or rows
    rows.sort(key=lambda r: -(r[1].get("upvotes") or 0))
    items = []
    for i, (d, p, aid, title) in enumerate(rows[:MAX_ITEMS], 1):
        authors = [a.get("name", "") for a in (p.get("authors") or []) if isinstance(a, dict)]
        meta = [f"▲ {p.get('upvotes') or 0} 赞", str(d.get("publishedAt") or p.get("publishedAt") or "")[:10]]
        if d.get("numComments"):
            meta.append(f"{d['numComments']} 条讨论")
        links = _paper_links(aid)
        if aid:
            links["links"] = [{"label": "HF 论文页", "url": f"https://huggingface.co/papers/{aid}"}] + links["links"]
        items.append(_item(
            id=aid or title, rank=i, title=title,
            authors=", ".join(authors[:6]) + (" 等" if len(authors) > 6 else ""),
            description=p.get("ai_summary") or p.get("summary") or d.get("summary") or "",
            image=d.get("thumbnail") or "", meta=meta, kind="paper", arxiv_id=aid, **links,
        ))
    return {"items": items, "note": "按 Hugging Face 社区点赞数排序。"}


_ATOM = "{http://www.w3.org/2005/Atom}"


def fetch_arxiv(option: str) -> dict:
    cat = option if option in dict(ARXIV_CATEGORIES) else ARXIV_CATEGORIES[0][0]
    resp = _get("https://export.arxiv.org/api/query", "arXiv", params={
        "search_query": f"cat:{cat}", "sortBy": "submittedDate", "sortOrder": "descending",
        "max_results": 30})
    try:
        root = ET.fromstring(resp.content)
    except ET.ParseError:
        raise ExploreError("arXiv 返回的不是有效的 Atom XML。") from None
    items = []
    for i, e in enumerate(root.findall(f"{_ATOM}entry"), 1):
        title = e.findtext(f"{_ATOM}title") or ""
        aid = _arxiv_id(e.findtext(f"{_ATOM}id") or "")
        if not title or not aid:
            continue
        authors = [a.findtext(f"{_ATOM}name") or "" for a in e.findall(f"{_ATOM}author")]
        published = (e.findtext(f"{_ATOM}published") or "")[:10]
        cats = [c.get("term", "") for c in e.findall(f"{_ATOM}category")][:3]
        items.append(_item(
            id=aid, rank=i, title=title, authors=", ".join(authors[:6]) + (" 等" if len(authors) > 6 else ""),
            description=e.findtext(f"{_ATOM}summary") or "", meta=[published, " · ".join(cats)],
            kind="paper", arxiv_id=aid, **_paper_links(aid),
        ))
    if not items:
        raise ExploreError("arXiv 没有返回论文，请稍后再试。")
    return {"items": items, "note": "按提交时间倒序（arXiv 没有官方热度榜）。"}


# ---------------------------------------------------------------- 豆瓣读书（网页解析）
_DOUBAN_SUBJECT = re.compile(r"https?://book\.douban\.com/subject/(\d+)/?")


def _douban_parse(html: str) -> list[dict]:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "lxml")
    # Top 250：table tr.item；新书速递：li.media / ul li。统一按“包含条目链接的最小块”解析
    blocks = soup.select("tr.item, li.media, ul.chart-dashed-list > li, li.subject-item")
    items: list[dict] = []
    seen: set[str] = set()
    for blk in blocks:
        link = None
        for a in blk.select("a[href*='book.douban.com/subject/']"):
            if _clean(a.get("title") or a.get_text(" ")):
                link = a
                break
        if not link:
            continue
        m = _DOUBAN_SUBJECT.match(link.get("href", ""))
        if not m or m.group(1) in seen:
            continue
        seen.add(m.group(1))
        title = _clean(link.get("title") or link.get_text(" "))
        info_el = blk.select_one("p.pl, p.subject-abstract, .pub, p.color-gray")
        info = _clean(info_el.get_text(" ")) if info_el else ""
        authors = info.split(" / ")[0] if info else ""
        meta = []
        rating = blk.select_one(".rating_nums, span.font-small.color-red, .rating_num")
        if rating and _clean(rating.get_text()):
            meta.append(f"豆瓣 {_clean(rating.get_text())} 分")
        if info:
            meta.append(" / ".join(info.split(" / ")[1:])[:60])
        desc_el = blk.select_one("span.inq, p.detail, .info p")
        img = blk.select_one("img")
        url = f"https://book.douban.com/subject/{m.group(1)}/"
        items.append(_item(id=m.group(1), rank=len(items) + 1, title=title, authors=authors,
                           description=desc_el.get_text(" ") if desc_el else "",
                           image=img.get("src", "") if img else "", url=url, meta=meta, kind="book",
                           links=[{"label": "豆瓣", "url": url}]))
        if len(items) >= MAX_ITEMS:
            break
    return items


def fetch_douban(option: str) -> dict:
    headers = {"Accept": "text/html,application/xhtml+xml", "Accept-Language": "zh-CN,zh;q=0.9",
               "Referer": "https://book.douban.com/"}
    if option == "latest":
        pages = ["https://book.douban.com/latest"]
    else:
        pages = ["https://book.douban.com/top250?start=0", "https://book.douban.com/top250?start=25"]
    items: list[dict] = []
    for i, url in enumerate(pages):
        try:
            html = _get(url, "豆瓣读书", headers=headers).text
        except ExploreError:
            if items:  # 第二页失败时保留第一页
                break
            raise
        page = _douban_parse(html)
        if not page and i == 0:
            if re.search(r"sec\.douban\.com|验证码|异常请求|captcha", html, re.I):
                raise ExploreError("豆瓣暂时拦截了服务器的访问（异常请求验证），请稍后再试，或先看其他书单。")
            raise ExploreError("没能从豆瓣页面中解析出书单（页面结构可能已变更）。")
        have = {x["id"] for x in items}
        for it in page:
            if it["id"] in have:
                continue
            it["rank"] = len(items) + 1
            items.append(it)
    return {"items": items[:MAX_ITEMS], "note": "评分与排名以豆瓣页面为准。"}


# ---------------------------------------------------------------- Project Gutenberg（Gutendex）
def _gutenberg_fulltext(formats: dict) -> str:
    for mime in ("application/epub+zip", "text/plain; charset=utf-8", "text/plain; charset=us-ascii", "text/plain"):
        for k, v in formats.items():
            if k.startswith(mime) and isinstance(v, str) and v.startswith("http") and not v.endswith(".zip"):
                return v
    return ""


def fetch_gutenberg(option: str) -> dict:
    params: dict[str, Any] = {"sort": "popular"}
    if option:
        params["languages"] = option
    data = _json(_get("https://gutendex.com/books/", "Gutendex（古腾堡）", params=params), "Gutendex（古腾堡）")
    results = data.get("results") if isinstance(data, dict) else None
    if not isinstance(results, list):
        raise ExploreError("Gutendex 返回格式异常。")
    items = []
    for b in results[:MAX_ITEMS]:
        if not isinstance(b, dict) or not b.get("title"):
            continue
        formats = b.get("formats") if isinstance(b.get("formats"), dict) else {}
        authors = []
        for a in b.get("authors") or []:
            if isinstance(a, dict) and a.get("name"):
                yrs = "–".join(str(y) for y in (a.get("birth_year"), a.get("death_year")) if y)
                authors.append(f"{a['name']}（{yrs}）" if yrs else a["name"])
        url = f"https://www.gutenberg.org/ebooks/{b.get('id')}"
        meta = [f"近 30 天下载 {b.get('download_count') or 0} 次", "公版 · 全文可用"]
        meta += [str(x) for x in (b.get("subjects") or [])[:2]]
        items.append(_item(
            id=str(b.get("id")), rank=len(items) + 1, title=b.get("title"), authors="; ".join(authors),
            description="", image=formats.get("image/jpeg", ""), url=url, ingest_url=_gutenberg_fulltext(formats),
            meta=meta, kind="book", links=[{"label": "Gutenberg", "url": url}],
        ))
    return {"items": items, "note": "公有领域作品，可合法获取全文直接剖析。"}


# ---------------------------------------------------------------- OpenAlex
def _openalex_abstract(inv: Any) -> str:
    if not isinstance(inv, dict):
        return ""
    pos: list[tuple[int, str]] = []
    for word, idxs in inv.items():
        for i in idxs if isinstance(idxs, list) else []:
            if isinstance(i, int):
                pos.append((i, word))
    return " ".join(w for _, w in sorted(pos))


def fetch_openalex(option: str) -> dict:
    since = time.strftime("%Y-%m-%d", time.gmtime(time.time() - 365 * 86400))
    params: dict[str, Any] = {
        "filter": f"from_publication_date:{since},primary_topic.field.id:{option},type:article",
        "sort": "cited_by_count:desc", "per_page": 30,
        "select": "id,doi,display_name,authorships,publication_date,cited_by_count,primary_location,"
                  "best_oa_location,open_access,abstract_inverted_index",
    }
    key = (settings.openalex_api_key or "").strip()
    if key:
        params["api_key"] = key
    data = _json(_get("https://api.openalex.org/works", "OpenAlex", params=params), "OpenAlex")
    results = data.get("results") if isinstance(data, dict) else None
    if not isinstance(results, list):
        raise ExploreError("OpenAlex 返回格式异常。")
    items = []
    for w in results[:MAX_ITEMS]:
        if not isinstance(w, dict) or not w.get("display_name"):
            continue
        names = [((a.get("author") or {}).get("display_name") or "") for a in (w.get("authorships") or [])
                 if isinstance(a, dict)]
        names = [n for n in names if n]
        doi = str(w.get("doi") or "")
        prim = w.get("primary_location") if isinstance(w.get("primary_location"), dict) else {}
        venue = ((prim.get("source") or {}) if isinstance(prim.get("source"), dict) else {}).get("display_name") or ""
        oa = w.get("best_oa_location") if isinstance(w.get("best_oa_location"), dict) else {}
        pdf = oa.get("pdf_url") or ""
        landing = doi or prim.get("landing_page_url") or str(w.get("id") or "")
        arxiv = _arxiv_id(pdf or str(oa.get("landing_page_url") or "")) if "arxiv" in (pdf + str(oa.get("landing_page_url") or "")) else ""
        meta = [f"被引 {w.get('cited_by_count') or 0} 次", str(w.get("publication_date") or ""), venue]
        meta.append("开放获取" if (w.get("open_access") or {}).get("is_oa") else "非开放获取")
        links = [{"label": "DOI" if doi else "原文页", "url": landing}] if landing else []
        if pdf:
            links.append({"label": "PDF", "url": pdf})
        items.append(_item(
            id=str(w.get("id") or doi), rank=len(items) + 1, title=w.get("display_name"),
            authors=", ".join(names[:6]) + (" 等" if len(names) > 6 else ""),
            description=_openalex_abstract(w.get("abstract_inverted_index")), url=landing,
            ingest_url=f"https://arxiv.org/pdf/{arxiv}" if arxiv else pdf, meta=meta, kind="paper", links=links,
        ))
    return {"items": items, "note": f"{since} 以来发表、按被引次数排序；只有开放获取的论文提供全文链接。"}


# ---------------------------------------------------------------- bioRxiv / medRxiv
def fetch_biorxiv(option: str) -> dict:
    server = option if option in dict(BIORXIV_SERVERS) else "biorxiv"
    label = "medRxiv" if server == "medrxiv" else "bioRxiv"
    data = _json(_get(f"https://api.biorxiv.org/details/{server}/7d/0/json", label), label)
    coll = data.get("collection") if isinstance(data, dict) else None
    if not isinstance(coll, list):
        raise ExploreError(f"{label} 返回格式异常。")
    latest: dict[str, dict] = {}
    for p in coll:  # 同一 DOI 可能有多个版本：只保留最新版本
        if isinstance(p, dict) and p.get("doi") and p.get("title"):
            old = latest.get(p["doi"])
            if not old or str(p.get("version") or "") > str(old.get("version") or ""):
                latest[p["doi"]] = p
    rows = sorted(latest.values(), key=lambda p: str(p.get("date") or ""), reverse=True)
    items = []
    for p in rows[:MAX_ITEMS]:
        doi, ver = p["doi"], p.get("version") or "1"
        page = f"https://www.{server}.org/content/{doi}v{ver}"
        authors = [a.strip() for a in str(p.get("authors") or "").split(";") if a.strip()]
        items.append(_item(
            id=doi, rank=len(items) + 1, title=p["title"],
            authors=", ".join(authors[:6]) + (" 等" if len(authors) > 6 else ""),
            description=p.get("abstract") or "", url=page, ingest_url=f"{page}.full.pdf",
            meta=[str(p.get("date") or ""), str(p.get("category") or "").replace("_", " "), p.get("type") or ""],
            kind="paper", links=[{"label": label, "url": page}, {"label": "PDF", "url": f"{page}.full.pdf"}],
        ))
    if not items:
        raise ExploreError(f"{label} 最近 7 天没有返回论文，请稍后再试。")
    return {"items": items, "note": "最近 7 天发布，按日期倒序（预印本未经同行评审）。"}


# ---------------------------------------------------------------- DOAB（OAI-PMH 开放获取学术书）
def _oai_local(tag: object) -> str:
    if not isinstance(tag, str):
        return ""
    return tag.rsplit("}", 1)[-1].lower() if "}" in tag else tag.lower()


def _parse_doab_oai(xml_bytes: bytes) -> list[dict]:
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        raise ExploreError("DOAB OAI-PMH 返回的不是有效的 XML。") from None
    rows: list[dict] = []
    for rec in root.iter():
        if _oai_local(rec.tag) != "record":
            continue
        header = next((c for c in rec if _oai_local(c.tag) == "header"), None)
        if header is not None and (header.attrib.get("status") or "").lower() == "deleted":
            continue
        rec_id = ""
        datestamp = ""
        if header is not None:
            for c in header:
                loc = _oai_local(c.tag)
                if loc == "identifier" and c.text:
                    rec_id = c.text.strip()
                elif loc == "datestamp" and c.text:
                    datestamp = c.text.strip()[:10]
        meta_el = next((c for c in rec if _oai_local(c.tag) == "metadata"), None)
        if meta_el is None:
            continue
        title, desc, publisher, lang, pages, issued = "", "", "", "", "", ""
        authors: list[str] = []
        handle_url, pdf_url, epub_url, other_url = "", "", "", ""
        for el in meta_el.iter():
            loc = _oai_local(el.tag)
            txt = _clean(el.text or "")
            if not txt:
                continue
            if loc == "title" and not title:
                title = txt
            elif loc == "creator":
                authors.append(txt)
            elif loc == "description" and len(txt) > len(desc):
                desc = txt
            elif loc == "publisher" and not publisher:
                publisher = txt
            elif loc == "language" and not lang:
                lang = txt
            elif loc == "pages" and not pages:
                pages = txt
            elif loc == "date":
                if (el.attrib.get("type") or "").lower() == "issued":
                    issued = txt[:10]
                elif not issued and re.match(r"^\d{4}", txt):
                    issued = txt[:4]
            elif loc == "identifier" and txt.startswith(("http://", "https://")):
                low = txt.lower().split("?", 1)[0]
                if "directory.doabooks.org/handle/" in low:
                    handle_url = txt
                elif low.endswith(".pdf") and not pdf_url:
                    pdf_url = txt
                elif low.endswith(".epub") and not epub_url:
                    epub_url = txt
                elif not other_url:
                    other_url = txt
        if not title:
            continue
        ingest = epub_url or pdf_url
        page_url = handle_url or other_url or ingest
        meta = [issued or datestamp, publisher, f"{pages} 页" if pages else "", lang.upper() if lang else ""]
        meta.append("开放获取 · 全文直链" if ingest else "开放获取专著")
        links: list[dict] = []
        if handle_url:
            links.append({"label": "DOAB", "url": handle_url})
        elif page_url:
            links.append({"label": "原站", "url": page_url})
        if pdf_url:
            links.append({"label": "PDF", "url": pdf_url})
        if epub_url:
            links.append({"label": "EPUB", "url": epub_url})
        rows.append({
            "has_fulltext": bool(ingest),
            "sort_date": issued or datestamp,
            "item": _item(
                id=rec_id or page_url or title, rank=0, title=title,
                authors=", ".join(authors[:6]) + (" 等" if len(authors) > 6 else ""),
                description=desc[:1000], url=page_url, ingest_url=ingest,
                meta=meta, kind="book", links=links[:4],
            ),
        })
    # 优先展示带直接 PDF/EPUB 全文链接的开放获取专著
    rows.sort(key=lambda r: (1 if r["has_fulltext"] else 0, r["sort_date"]), reverse=True)
    out = []
    for i, r in enumerate(rows[:MAX_ITEMS], 1):
        it = r["item"]
        it["rank"] = i
        out.append(it)
    return out


def fetch_doab(option: str) -> dict:
    set_spec = option if option in dict(DOAB_SETS) else DOAB_SETS[0][0]
    since = time.strftime("%Y-%m-%d", time.gmtime(time.time() - 90 * 86400))
    params = {"verb": "ListRecords", "metadataPrefix": "oai_dc", "set": set_spec, "from": since}
    resp = _get("https://directory.doabooks.org/oai/request", "DOAB", params=params)
    items = _parse_doab_oai(resp.content)
    if not items:
        # 若近期窗口无记录，放宽时间窗口重新拉取首页记录
        resp = _get("https://directory.doabooks.org/oai/request", "DOAB",
                    params={"verb": "ListRecords", "metadataPrefix": "oai_dc", "set": set_spec})
        items = _parse_doab_oai(resp.content)
    if not items:
        raise ExploreError("DOAB 暂未返回开放获取图书记录，请稍后再试。")
    return {"items": items, "note": "DOAB 全球开放获取学术专著（优先排列附带 PDF/EPUB 直链的书目）。"}


# ---------------------------------------------------------------- Standard Ebooks（Atom + 分类目录）
_MRSS = "{http://search.yahoo.com/mrss/}"


def _parse_standardebooks_atom(xml_bytes: bytes) -> list[dict]:
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        raise ExploreError("Standard Ebooks 返回的不是有效的 Atom XML。") from None
    items: list[dict] = []
    for i, e in enumerate(root.findall(f"{_ATOM}entry")[:MAX_ITEMS], 1):
        title = _clean(e.findtext(f"{_ATOM}title") or "")
        book_url = _clean(e.findtext(f"{_ATOM}id") or "")
        if not title:
            continue
        authors = [_clean(a.findtext(f"{_ATOM}name") or "") for a in e.findall(f"{_ATOM}author")]
        authors = [a for a in authors if a]
        pub = _clean(e.findtext(f"{_ATOM}published") or "")[:10]
        summary = _clean(e.findtext(f"{_ATOM}summary") or "")
        cats = [c.get("term", "") for c in e.findall(f"{_ATOM}category")
                if "vocab/subjects" in (c.get("scheme") or "")][:3]
        thumb_el = e.find(f"{_MRSS}thumbnail")
        image = thumb_el.get("url", "") if thumb_el is not None else ""
        single_page = ""
        epub_url = ""
        for lk in e.findall(f"{_ATOM}link"):
            href = lk.get("href") or ""
            rel = lk.get("rel") or ""
            ltype = lk.get("type") or ""
            if rel == "alternate" and href and not book_url:
                book_url = href
            elif href.endswith("/text/single-page"):
                single_page = href
            elif ltype == "application/epub+zip" and not epub_url:
                epub_url = href
        ingest = single_page or (f"{book_url.rstrip('/')}/text/single-page" if book_url.startswith("http") else "")
        links = []
        if book_url:
            links.append({"label": "Standard Ebooks", "url": book_url})
        if ingest:
            links.append({"label": "在线全文", "url": ingest})
        if epub_url:
            links.append({"label": "EPUB", "url": epub_url})
        items.append(_item(
            id=book_url or title, rank=i, title=title, authors=", ".join(authors),
            description=summary, image=image, url=book_url, ingest_url=ingest,
            meta=[pub, "公版精排 · 全文可用", *cats], kind="book", links=links[:3],
        ))
    return items


def _parse_standardebooks_catalog(html: str) -> list[dict]:
    from bs4 import BeautifulSoup

    cleaned = re.sub(r"^\s*<\?xml[^>]*\?>", "", html or "", count=1)
    soup = BeautifulSoup(cleaned, "lxml")
    base = "https://standardebooks.org"
    items: list[dict] = []
    seen: set[str] = set()
    for li in soup.select("ol.ebooks-list > li"):
        about = (li.get("about") or "").strip()
        a_title = li.select_one("p > a[href^='/ebooks/']")
        href = about or (a_title.get("href", "") if a_title else "")
        if not href or href in seen:
            continue
        title_el = li.select_one("p > a span[property='schema:name']") or a_title
        title = _clean(title_el.get_text(" ")) if title_el else ""
        if not title:
            continue
        seen.add(href)
        authors = [_clean(el.get_text(" ")) for el in li.select("p.author span[property='schema:name']")]
        authors = [a for a in authors if a]
        img = li.select_one("img")
        img_src = urljoin(base, img.get("src", "")) if img and img.get("src") else ""
        book_url = urljoin(base, href)
        ingest = f"{book_url.rstrip('/')}/text/single-page"
        items.append(_item(
            id=href, rank=len(items) + 1, title=title, authors=", ".join(authors),
            description="", image=img_src, url=book_url, ingest_url=ingest,
            meta=["公版精排 · 全文可用"], kind="book",
            links=[{"label": "Standard Ebooks", "url": book_url}, {"label": "在线全文", "url": ingest}],
        ))
        if len(items) >= MAX_ITEMS:
            break
    return items


def fetch_standardebooks(option: str) -> dict:
    if option == "new-releases" or option not in dict(STANDARDEBOOKS_LISTS):
        resp = _get("https://standardebooks.org/feeds/atom/new-releases", "Standard Ebooks",
                    headers={"Accept": "application/atom+xml,application/xml"})
        items = _parse_standardebooks_atom(resp.content)
        note = "Standard Ebooks 最新发布的公版精排英文名著，支持一键剖析在线完整全文。"
    else:
        resp = _get("https://standardebooks.org/ebooks", "Standard Ebooks",
                    params={"tags[]": option, "sort": "popularity", "per-page": 24},
                    headers={"Accept": "text/html,application/xhtml+xml"})
        items = _parse_standardebooks_catalog(resp.text)
        note = "按热门度排序的公版精排英文名著，支持一键剖析在线完整全文。"
    if not items:
        raise ExploreError("Standard Ebooks 暂未返回书目，请稍后再试。")
    return {"items": items, "note": note}


# ---------------------------------------------------------------- 中文维基文库（MediaWiki API）
def fetch_wikisource(option: str) -> dict:
    cat = option if option in dict(WIKISOURCE_CATS) else WIKISOURCE_CATS[0][0]
    params = {
        "action": "query",
        "generator": "categorymembers",
        "gcmtitle": cat,
        "gcmlimit": 40,
        "gcmnamespace": 0,
        "prop": "info|extracts",
        "inprop": "url",
        "exintro": 1,
        "explaintext": 1,
        "exchars": 240,
        "format": "json",
    }
    data = _json(
        _get(
            "https://zh.wikisource.org/w/api.php",
            "中文维基文库",
            params=params,
            headers={"User-Agent": "ReflexiveReader/2.0 (https://github.com/cavno/reflexive-reader)"},
        ),
        "中文维基文库",
    )
    pages = ((data.get("query") or {}).get("pages")) if isinstance(data, dict) else None
    if not isinstance(pages, dict) or not pages:
        raise ExploreError("中文维基文库暂未返回该分类下的典籍，请切换分类或稍后再试。")
    rows = [p for p in pages.values() if isinstance(p, dict) and p.get("title")]
    # 优先展示顶层作品页并按页面字节长度倒序（优先直达单页全文经典）
    rows.sort(key=lambda p: (0 if "/" not in str(p.get("title") or "") else 1, -int(p.get("length") or 0)))
    items: list[dict] = []
    for p in rows[:MAX_ITEMS]:
        title = str(p.get("title") or "").strip()
        fullurl = str(p.get("fullurl") or p.get("canonicalurl") or "")
        if not fullurl:
            fullurl = f"https://zh.wikisource.org/wiki/{quote(title.replace(' ', '_'))}"
        length = int(p.get("length") or 0)
        kb = f"约 {length / 1024:.1f} KB" if length >= 1024 else (f"{length} 字节" if length else "")
        meta = ["公版中文典籍 · 全文可用", kb]
        items.append(_item(
            id=str(p.get("pageid") or title), rank=len(items) + 1, title=title,
            authors="中文维基文库", description=str(p.get("extract") or ""),
            url=fullurl, ingest_url=fullurl, meta=meta, kind="book",
            links=[{"label": "维基文库", "url": fullurl}],
        ))
    return {"items": items, "note": "公有领域中文经典，支持直接剖析页面全文（多卷目录页可点击原站进入具体卷次）。"}


# ---------------------------------------------------------------- Semantic Scholar（Graph API）
def fetch_semanticscholar(option: str) -> dict:
    topic = option if option in dict(S2_TOPICS) else S2_TOPICS[0][0]
    cur_year = int(time.strftime("%Y", time.gmtime()))
    params = {
        "query": topic,
        "year": f"{cur_year - 1}-{cur_year}",
        "limit": 40,
        "fields": "paperId,title,authors,year,citationCount,abstract,openAccessPdf,url,venue,publicationDate,externalIds",
    }
    headers: dict[str, str] = {}
    key = (settings.semantic_scholar_api_key or "").strip()
    if key:
        headers["x-api-key"] = key
    try:
        resp = _get("https://api.semanticscholar.org/graph/v1/paper/search", "Semantic Scholar",
                    params=params, headers=headers)
    except ExploreError as exc:
        if "429" in str(exc) and not key:
            raise ExploreError(
                "Semantic Scholar 共享 IP 触发限流（HTTP 429）：请稍后再试，或在「⚙ 设置 → SEMANTIC_SCHOLAR_API_KEY」填入免费申请的密钥获得独立配额。"
            ) from None
        raise
    data = _json(resp, "Semantic Scholar")
    papers = data.get("data") if isinstance(data, dict) else None
    if not isinstance(papers, list):
        raise ExploreError("Semantic Scholar 返回格式异常。")
    papers = [p for p in papers if isinstance(p, dict) and p.get("title")]
    papers.sort(key=lambda p: -(int(p.get("citationCount") or 0)))
    items: list[dict] = []
    for p in papers[:MAX_ITEMS]:
        authors = [a.get("name", "") for a in (p.get("authors") or []) if isinstance(a, dict) and a.get("name")]
        ext_ids = p.get("externalIds") if isinstance(p.get("externalIds"), dict) else {}
        arxiv_id = _arxiv_id(str(ext_ids.get("ArXiv") or ""))
        oa_pdf = ((p.get("openAccessPdf") or {}) if isinstance(p.get("openAccessPdf"), dict) else {}).get("url") or ""
        ingest = f"https://arxiv.org/pdf/{arxiv_id}" if arxiv_id else (oa_pdf if str(oa_pdf).startswith("http") else "")
        page_url = str(p.get("url") or "") or (f"https://arxiv.org/abs/{arxiv_id}" if arxiv_id else "")
        cites = int(p.get("citationCount") or 0)
        pub_date = str(p.get("publicationDate") or p.get("year") or "")
        venue = str(p.get("venue") or "")
        meta = [f"被引 {cites} 次", pub_date, venue, "开放获取" if ingest else "仅摘要"]
        links = [{"label": "Semantic Scholar", "url": page_url}] if page_url else []
        if ingest:
            links.append({"label": "PDF", "url": ingest})
        items.append(_item(
            id=str(p.get("paperId") or p.get("title")), rank=len(items) + 1, title=p.get("title"),
            authors=", ".join(authors[:6]) + (" 等" if len(authors) > 6 else ""),
            description=p.get("abstract") or "", url=page_url, ingest_url=ingest,
            meta=meta, kind="paper", arxiv_id=arxiv_id, links=links,
        ))
    if not items:
        raise ExploreError("Semantic Scholar 暂未返回论文，请稍后再试。")
    return {"items": items, "note": f"{cur_year - 1}–{cur_year} 年发表、按被引次数排序；含开放获取 PDF 的论文可直接剖析全文。"}


# ---------------------------------------------------------------- PubMed Central（NIH NCBI E-utilities）
def fetch_pmc(option: str) -> dict:
    topic = option if option in dict(PMC_TOPICS) else PMC_TOPICS[0][0]
    esearch = _json(_get(
        "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi",
        "PubMed Central",
        params={"db": "pmc", "term": f'"open access"[filter] AND ({topic})', "retmax": 30, "sort": "relevance", "retmode": "json"},
    ), "PubMed Central")
    idlist = ((esearch.get("esearchresult") or {}).get("idlist")) if isinstance(esearch, dict) else None
    if not isinstance(idlist, list) or not idlist:
        raise ExploreError("PubMed Central 暂未返回开放获取论文，请稍后再试。")
    esummary = _json(_get(
        "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi",
        "PubMed Central",
        params={"db": "pmc", "id": ",".join(str(x) for x in idlist[:30]), "retmode": "json"},
    ), "PubMed Central")
    result = esummary.get("result") if isinstance(esummary, dict) else None
    if not isinstance(result, dict):
        raise ExploreError("PubMed Central 摘要接口返回格式异常。")
    items: list[dict] = []
    for uid in idlist[:MAX_ITEMS]:
        rec = result.get(str(uid))
        if not isinstance(rec, dict) or not rec.get("title"):
            continue
        pmcid = ""
        doi = ""
        for aid in rec.get("articleids") or []:
            if not isinstance(aid, dict):
                continue
            idtype = str(aid.get("idtype") or "").lower()
            val = str(aid.get("value") or "").strip()
            if idtype == "pmcid" and val:
                pmcid = val if val.upper().startswith("PMC") else f"PMC{val}"
            elif idtype == "doi" and val:
                doi = val
        if not pmcid:
            pmcid = f"PMC{uid}"
        page_url = f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/"
        efetch_url = f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&id={pmcid}&retmode=xml"
        authors = [a.get("name", "") for a in (rec.get("authors") or []) if isinstance(a, dict) and a.get("name")]
        meta = [str(rec.get("pubdate") or rec.get("epubdate") or ""), str(rec.get("source") or ""), pmcid, "开放获取全文"]
        links = [{"label": "PMC 原文页", "url": page_url}]
        if doi:
            links.append({"label": "DOI", "url": f"https://doi.org/{doi}"})
        items.append(_item(
            id=pmcid, rank=len(items) + 1, title=rec.get("title"),
            authors=", ".join(authors[:6]) + (" 等" if len(authors) > 6 else ""),
            description="", url=page_url, ingest_url=efetch_url,
            meta=meta, kind="paper", links=links,
        ))
    if not items:
        raise ExploreError("PubMed Central 未解析到有效论文条目。")
    return {"items": items, "note": "NIH PubMed Central 开放获取子集，所有条目均支持直接剖析完整论文全文。"}


# ---------------------------------------------------------------- DOAJ（开放获取期刊论文）
def fetch_doaj(option: str) -> dict:
    subj = option if option in dict(DOAJ_SUBJECTS) else DOAJ_SUBJECTS[0][0]
    url = f"https://doaj.org/api/search/articles/{quote(subj, safe='')}"
    data = _json(_get(url, "DOAJ", params={"pageSize": 30, "sort": "created_date:desc"}), "DOAJ")
    results = data.get("results") if isinstance(data, dict) else None
    if not isinstance(results, list):
        raise ExploreError("DOAJ 返回格式异常。")
    items: list[dict] = []
    for row in results[:MAX_ITEMS]:
        bib = row.get("bibjson") if isinstance(row, dict) and isinstance(row.get("bibjson"), dict) else {}
        title = bib.get("title") or ""
        if not title:
            continue
        authors = [a.get("name", "") for a in (bib.get("author") or []) if isinstance(a, dict) and a.get("name")]
        journal = (bib.get("journal") or {}) if isinstance(bib.get("journal"), dict) else {}
        jtitle = str(journal.get("title") or "")
        year = str(bib.get("year") or "")
        doi = ""
        for ident in bib.get("identifier") or []:
            if isinstance(ident, dict) and str(ident.get("type") or "").lower() == "doi" and ident.get("id"):
                doi = str(ident["id"]).strip()
                break
        pdf_url, html_url = "", ""
        for lk in bib.get("link") or []:
            if not isinstance(lk, dict):
                continue
            u = str(lk.get("url") or "").strip()
            if not u.startswith(("http://", "https://")):
                continue
            ctype = str(lk.get("content_type") or "").upper()
            ltype = str(lk.get("type") or "").lower()
            if ltype == "fulltext" or not html_url:
                if "PDF" in ctype or u.lower().split("?", 1)[0].endswith(".pdf"):
                    pdf_url = pdf_url or u
                else:
                    html_url = html_url or u
        ingest = pdf_url or html_url
        page_url = html_url or (f"https://doi.org/{doi}" if doi else pdf_url)
        langs = [str(x).upper() for x in (journal.get("language") or [])[:2] if x]
        meta = [year, jtitle, "/".join(langs), "同行评审 · 开放获取"]
        links = []
        if page_url:
            links.append({"label": "原文页", "url": page_url})
        if pdf_url and pdf_url != page_url:
            links.append({"label": "PDF", "url": pdf_url})
        if doi and f"doi.org/{doi}" not in page_url:
            links.append({"label": "DOI", "url": f"https://doi.org/{doi}"})
        items.append(_item(
            id=str(row.get("id") or doi or title), rank=len(items) + 1, title=title,
            authors=", ".join(authors[:6]) + (" 等" if len(authors) > 6 else ""),
            description=bib.get("abstract") or "", url=page_url, ingest_url=ingest,
            meta=meta, kind="paper", links=links[:3],
        ))
    if not items:
        raise ExploreError("DOAJ 暂未返回该学科的开放获取论文，请稍后再试。")
    return {"items": items, "note": "DOAJ 全球同行评审开放获取期刊最新收录文章，支持直接剖析全文。"}


FETCHERS: dict[str, Callable[[str], dict]] = {
    "douban": fetch_douban, "nyt": fetch_nyt, "amazon": fetch_amazon, "openlibrary": fetch_openlibrary,
    "gutenberg": fetch_gutenberg, "doab": fetch_doab, "standardebooks": fetch_standardebooks,
    "wikisource": fetch_wikisource, "hf_papers": fetch_hf_papers, "arxiv": fetch_arxiv,
    "openalex": fetch_openalex, "biorxiv": fetch_biorxiv, "semanticscholar": fetch_semanticscholar,
    "pmc": fetch_pmc, "doaj": fetch_doaj,
}


# ---------------------------------------------------------------- 缓存与对外接口
_cache: dict[tuple[str, str], dict] = {}
_lock = threading.Lock()


def clear_cache() -> None:
    with _lock:
        _cache.clear()


def source_enabled(src: Source) -> bool:
    if src.needs_key == "NYT_API_KEY":
        return bool((settings.nyt_api_key or "").strip())
    return True


def list_sources() -> list[dict]:
    out = []
    for s in SOURCES.values():
        out.append({
            "key": s.key, "label": s.label, "kind": s.kind, "desc": s.desc, "homepage": s.homepage,
            "options": [{"value": v, "label": lab} for v, lab in s.options],
            "needs_key": s.needs_key, "enabled": source_enabled(s),
        })
    return out


def get_list(source: str, option: str = "", refresh: bool = False) -> dict:
    src = SOURCES.get(source)
    if not src:
        raise KeyError(source)
    if not source_enabled(src):
        raise ExploreError(f"{src.label} 未启用：需要先在“网页设置”里配置 {src.needs_key}。")
    valid = [v for v, _ in src.options]
    opt = option if option in valid else (valid[0] if valid else "")
    ttl = max(1, int(settings.explore_cache_minutes)) * 60
    key = (source, opt)
    now = time.time()
    with _lock:
        hit = _cache.get(key)
    if hit and not refresh and now - hit["fetched_at"] < ttl:
        return {**hit, "cached": True, "stale": False, "warning": ""}
    try:
        res = FETCHERS[source](opt)
    except ExploreError as exc:
        if hit:  # 降级：上游失败时返回上次成功的结果
            return {**hit, "cached": True, "stale": True, "warning": f"{exc}（以下为 {time.strftime('%m-%d %H:%M', time.localtime(hit['fetched_at']))} 缓存的结果）"}
        raise
    payload = {"source": source, "option": opt, "label": src.label, "kind": src.kind,
               "items": res.get("items", []), "note": res.get("note", ""), "list_title": res.get("title", ""),
               "fetched_at": now}
    with _lock:
        _cache[key] = payload
    return {**payload, "cached": False, "stale": False, "warning": ""}


def verify_nyt_key(key: str) -> dict:
    """密钥弹窗“保存后验证”：用最便宜的 names 接口测试 NYT Books API 密钥。"""
    label = "纽约时报 Books API"
    try:
        resp = http_get("https://api.nytimes.com/svc/books/v3/lists/names.json", params={"api-key": key})
    except httpx.HTTPError as exc:
        return {"ok": False, "model": label, "status_code": None, "detail": f"网络请求失败（{type(exc).__name__}）。"}
    if resp.status_code == 200:
        clear_cache()
        return {"ok": True, "model": label, "status_code": 200, "detail": f"{label} 鉴权与连通性正常（HTTP 200）。"}
    if resp.status_code in (401, 403):
        return {"ok": False, "model": label, "status_code": resp.status_code,
                "detail": f"HTTP {resp.status_code}：密钥无效或该应用未启用 Books API。"}
    return {"ok": False, "model": label, "status_code": resp.status_code, "detail": f"HTTP {resp.status_code}"}


def verify_openalex_key(key: str) -> dict:
    """密钥弹窗“保存后验证”：请求 1 条记录测试 OpenAlex 密钥。"""
    label = "OpenAlex"
    try:
        resp = http_get("https://api.openalex.org/works", params={"per_page": 1, "select": "id", "api_key": key})
    except httpx.HTTPError as exc:
        return {"ok": False, "model": label, "status_code": None, "detail": f"网络请求失败（{type(exc).__name__}）。"}
    if resp.status_code == 200:
        clear_cache()
        return {"ok": True, "model": label, "status_code": 200, "detail": f"{label} 密钥可用（HTTP 200）。"}
    return {"ok": False, "model": label, "status_code": resp.status_code,
            "detail": f"HTTP {resp.status_code}：密钥无效或已超出额度。" if resp.status_code in (401, 403, 429) else f"HTTP {resp.status_code}"}


def verify_semantic_scholar_key(key: str) -> dict:
    """密钥弹窗“保存后验证”：请求 1 条记录测试 Semantic Scholar API 密钥。"""
    label = "Semantic Scholar"
    try:
        resp = http_get(
            "https://api.semanticscholar.org/graph/v1/paper/search",
            params={"query": "science", "limit": 1, "fields": "paperId"},
            headers={"x-api-key": key},
        )
    except httpx.HTTPError as exc:
        return {"ok": False, "model": label, "status_code": None, "detail": f"网络请求失败（{type(exc).__name__}）。"}
    if resp.status_code == 200:
        clear_cache()
        return {"ok": True, "model": label, "status_code": 200, "detail": f"{label} 密钥可用（HTTP 200）。"}
    return {"ok": False, "model": label, "status_code": resp.status_code,
            "detail": f"HTTP {resp.status_code}：密钥无效或已超出速率限制。" if resp.status_code in (401, 403, 429) else f"HTTP {resp.status_code}"}
