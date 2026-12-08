"""把各种上传媒介统一解析成纯文本 + 元数据。

支持：PDF / EPUB / DOCX / TXT / Markdown / HTML / 字幕（SRT/VTT）/ 音视频文件、
网页 URL（含 YouTube / B站 / 小宇宙 / Apple Podcasts / Podcast RSS / Vimeo / TED / 嵌入式音视频与音视频直链）、
直接粘贴的文本。
"""
from __future__ import annotations

import io
import posixpath
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree as ET

import httpx
from bs4 import BeautifulSoup


@dataclass
class Document:
    title: str
    source: str  # 文件名 / URL / "粘贴文本"
    media_type: str  # pdf / epub / docx / text / markdown / html / url / video / audio / subtitle
    text: str
    meta: dict = field(default_factory=dict)

    @property
    def char_count(self) -> int:
        return len(self.text)


class IngestError(Exception):
    pass


# ---------------------------------------------------------------- helpers
def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "gb18030", "big5", "utf-16"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _clean(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _html_to_text(html: str, prefer_main: bool = True) -> tuple[str, str]:
    # XHTML 章节以 <?xml ...?> 开头时先剥离声明，避免 BeautifulSoup+lxml 触发 XMLParsedAsHTMLWarning
    cleaned_html = re.sub(r"^\s*<\?xml[^>]*\?>", "", html or "", count=1)
    soup = BeautifulSoup(cleaned_html, "lxml")
    title = ""
    if soup.title and soup.title.string:
        title = soup.title.string.strip()
    h1 = soup.find("h1")
    if not title and h1:
        title = h1.get_text(" ", strip=True)
    for tag in soup(["script", "style", "noscript", "svg", "iframe", "form", "button"]):
        tag.decompose()
    root = None
    if prefer_main:
        for tag in soup(["nav", "header", "footer", "aside"]):
            tag.decompose()
        candidates = soup.find_all(["article", "main"])
        if candidates:
            root = max(candidates, key=lambda c: len(c.get_text()))
    root = root or soup.body or soup
    # 让块级元素换行
    for br in root.find_all("br"):
        br.replace_with("\n")
    for blk in root.find_all(["p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "blockquote", "pre"]):
        blk.insert_after("\n")
    for h in root.find_all(["h1", "h2", "h3", "h4"]):
        level = int(h.name[1])
        h.insert_before("\n" + "#" * level + " ")
    return title, _clean(root.get_text())


def _xml_local(tag: object) -> str:
    """提取 XML 标签的本地名（小写），自动忽略 lxml 的 Comment/PI 节点及命名空间/未声明前缀。"""
    if not isinstance(tag, str):
        return ""
    if "}" in tag:
        return tag.rsplit("}", 1)[-1].lower()
    if ":" in tag:
        return tag.rsplit(":", 1)[-1].lower()
    return tag.lower()


def _xml_text(el) -> str:
    """安全提取 XML 元素纯文本，兼容 lxml 禁用外部实体后残留的 _Entity / _Comment 子节点。"""
    if not isinstance(el.tag, str):
        return ""
    try:
        return "".join(el.itertext()).strip()
    except (TypeError, ValueError):
        return (el.text or "").strip()


def _parse_xml_tolerant(raw: bytes):
    """容错解析 EPUB 元数据 XML：优先标准库，失败后降级到禁用外部实体的 lxml 容错模式。"""
    try:
        return ET.fromstring(raw)
    except ET.ParseError:
        pass
    from lxml import etree

    # 先按多编码自动转码并剥离非法 XML 1.0 控制字符与声明编码冲突，再启用 recover=True（严禁 XXE/网络访问）
    decoded = _decode(raw)
    decoded = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", decoded)
    decoded = re.sub(r"^\s*<\?xml[^>]*\?>", "", decoded, count=1)
    parser = etree.XMLParser(
        recover=True,
        resolve_entities=False,
        no_network=True,
        load_dtd=False,
        huge_tree=False,
    )
    root = etree.fromstring(decoded.encode("utf-8"), parser=parser)
    if root is None:
        raise ValueError("XML 内容为空或无法恢复")
    return root


def _natural_sort_key(path: str) -> list[object]:
    return [int(tok) if tok.isdigit() else tok.lower() for tok in re.split(r"(\d+)", path)]


# ---------------------------------------------------------------- parsers
def parse_pdf(data: bytes, name: str) -> Document:
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(data))
    except Exception as exc:  # noqa: BLE001
        raise IngestError(f"PDF 无法打开：{exc}") from exc
    parts = []
    for i, page in enumerate(reader.pages, 1):
        try:
            txt = page.extract_text() or ""
        except Exception:  # noqa: BLE001
            txt = ""
        if txt.strip():
            parts.append(f"[p.{i}]\n{txt}")
    text = _clean("\n\n".join(parts))
    if not text:
        raise IngestError("PDF 中没有可提取的文字（可能是扫描版，需要先 OCR）。")
    title = ""
    try:
        title = (reader.metadata.title or "").strip() if reader.metadata else ""
    except Exception:  # noqa: BLE001
        pass
    return Document(title or name, name, "pdf", text, {"pages": len(reader.pages)})


def parse_epub(data: bytes, name: str) -> Document:
    try:
        zf_ctx = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise IngestError("EPUB 文件损坏或不是有效的 zip 包。") from exc

    with zf_ctx as zf:
        names = [n for n in zf.namelist() if not n.endswith("/")]
        exact_set = set(names)
        norm_map: dict[str, str] = {}
        lower_map: dict[str, str] = {}
        for n in names:
            norm = posixpath.normpath(n.replace("\\", "/")).lstrip("/")
            norm_map.setdefault(norm, n)
            lower_map.setdefault(norm.lower(), n)

        def _resolve_member(candidate: str) -> str | None:
            if not candidate:
                return None
            variants = [candidate]
            unq = unquote(candidate)
            if unq != candidate:
                variants.append(unq)
            for cand in variants:
                if cand in exact_set:
                    return cand
                norm = posixpath.normpath(cand.replace("\\", "/")).lstrip("/")
                if norm in norm_map:
                    return norm_map[norm]
                hit = lower_map.get(norm.lower())
                if hit is not None:
                    return hit
            return None

        def _resolve_href(base_dir: str, href: str) -> str | None:
            raw_href = (href or "").split("#", 1)[0].strip()
            if not raw_href:
                return None
            for cand in (raw_href, unquote(raw_href)):
                joined = posixpath.join(base_dir, cand) if base_dir else cand
                hit = _resolve_member(joined) or _resolve_member(cand)
                if hit is not None:
                    return hit
            return None

        # 1. 定位 OPF：优先 META-INF/container.xml（容错解析），失败则自动扫描包内 .opf 文件
        opf_member: str | None = None
        container_member = _resolve_member("META-INF/container.xml")
        if container_member is not None:
            try:
                container = _parse_xml_tolerant(zf.read(container_member))
                for el in container.iter():
                    if _xml_local(el.tag) == "rootfile":
                        full_path = next(
                            (v for k, v in el.attrib.items() if k.lower() == "full-path" and v),
                            "",
                        )
                        hit = _resolve_member(full_path)
                        if hit is not None:
                            opf_member = hit
                            break
            except Exception:  # noqa: BLE001
                opf_member = None

        if opf_member is None:
            opf_candidates = [n for n in names if n.lower().endswith(".opf")]
            opf_candidates.sort(key=lambda n: (n.count("/"), n.lower()))
            if opf_candidates:
                opf_member = opf_candidates[0]

        # 2. 解析 OPF 元数据、manifest 与 spine（命名空间宽松 + 容错恢复）
        title = ""
        author = ""
        chapter_members: list[str] = []
        seen_members: set[str] = set()

        def _is_doc_item(href: str, media_type: str) -> bool:
            mt = (media_type or "").lower()
            hl = (href or "").split("#", 1)[0].lower()
            if mt:
                if "html" in mt:
                    return True
                if any(mt.startswith(p) for p in ("image/", "audio/", "video/", "font/", "text/css")):
                    return False
                if "ncx" in mt or "svg" in mt or "javascript" in mt or "opentype" in mt:
                    return False
            return hl.endswith((".xhtml", ".html", ".htm", ".xml")) and not hl.endswith((".ncx", ".opf"))

        if opf_member is not None:
            try:
                opf = _parse_xml_tolerant(zf.read(opf_member))
            except Exception as exc:  # noqa: BLE001
                opf = None
                opf_err: Exception | None = exc
            else:
                opf_err = None

            if opf is not None:
                base = posixpath.dirname(opf_member)
                manifest: dict[str, tuple[str, str]] = {}
                manifest_order: list[tuple[str, str]] = []
                spine_refs: list[str] = []
                in_metadata_title = ""

                for el in opf.iter():
                    loc = _xml_local(el.tag)
                    if loc == "metadata":
                        for child in el.iter():
                            cloc = _xml_local(child.tag)
                            if cloc == "title" and not in_metadata_title:
                                txt = _xml_text(child)
                                if txt:
                                    in_metadata_title = txt
                            elif cloc == "creator" and not author:
                                txt = _xml_text(child)
                                if txt:
                                    author = txt
                    elif loc == "title" and not title:
                        txt = _xml_text(el)
                        if txt:
                            title = txt
                    elif loc == "creator" and not author:
                        txt = _xml_text(el)
                        if txt:
                            author = txt
                    elif loc == "item":
                        item_id = el.attrib.get("id") or ""
                        href = el.attrib.get("href") or ""
                        mtype = el.attrib.get("media-type") or ""
                        if href:
                            manifest_order.append((href, mtype))
                            if item_id:
                                manifest[item_id] = (href, mtype)
                    elif loc == "itemref":
                        idref = el.attrib.get("idref") or ""
                        if idref:
                            spine_refs.append(idref)

                title = in_metadata_title or title

                for idref in spine_refs:
                    entry = manifest.get(idref)
                    if not entry:
                        continue
                    href, mtype = entry
                    if not _is_doc_item(href, mtype):
                        continue
                    member = _resolve_href(base, href)
                    if member and member not in seen_members:
                        seen_members.add(member)
                        chapter_members.append(member)

                # 若 spine 缺失或 idref 未命中，按 manifest 顺序回退读取 HTML/XHTML 文档
                if not chapter_members:
                    for href, mtype in manifest_order:
                        if not _is_doc_item(href, mtype):
                            continue
                        member = _resolve_href(base, href)
                        if member and member not in seen_members:
                            seen_members.add(member)
                            chapter_members.append(member)
        else:
            opf_err = None

        # 3. 终极兜底：连 OPF 也缺失/损坏时，按自然顺序扫描包内所有 XHTML/HTML 章节
        if not chapter_members:
            html_entries = [
                n for n in names
                if not n.upper().startswith("META-INF/")
                and n.lower().endswith((".xhtml", ".html", ".htm"))
            ]
            html_entries.sort(key=_natural_sort_key)
            for member in html_entries:
                if member not in seen_members:
                    seen_members.add(member)
                    chapter_members.append(member)

        if not chapter_members and opf_err is not None:
            raise IngestError(f"EPUB 结构无法解析：{opf_err}") from opf_err

        chapters = []
        first_html_title = ""
        for member in chapter_members:
            try:
                html = _decode(zf.read(member))
            except KeyError:
                continue
            htitle, txt = _html_to_text(html, prefer_main=False)
            if not first_html_title and htitle:
                first_html_title = htitle
            if txt.strip():
                chapters.append(txt)

        text = _clean("\n\n".join(chapters))
        if not text:
            if _resolve_member("META-INF/encryption.xml") is not None:
                raise IngestError("EPUB 中没有可提取的文字（检测到加密元数据，该书可能受 DRM 保护，需先解除 DRM）。")
            raise IngestError("EPUB 中没有可提取的文字。")

        meta: dict[str, object] = {"chapters": len(chapters)}
        if author:
            meta["author"] = author
        final_title = title or first_html_title or name
        return Document(final_title, name, "epub", text, meta)


def parse_docx(data: bytes, name: str) -> Document:
    import docx

    try:
        d = docx.Document(io.BytesIO(data))
    except Exception as exc:  # noqa: BLE001
        raise IngestError(f"DOCX 无法打开：{exc}") from exc
    lines = []
    for p in d.paragraphs:
        t = p.text.strip()
        if not t:
            continue
        style = (p.style.name or "").lower() if p.style is not None else ""
        if style.startswith("heading"):
            m = re.search(r"(\d)", style)
            lines.append("#" * int(m.group(1) if m else 2) + " " + t)
        else:
            lines.append(t)
    for table in d.tables:
        for row in table.rows:
            lines.append(" | ".join(c.text.strip() for c in row.cells))
    text = _clean("\n\n".join(lines))
    if not text:
        raise IngestError("DOCX 中没有可提取的文字。")
    title = (d.core_properties.title or "").strip() or name
    meta = {}
    if d.core_properties.author:
        meta["author"] = d.core_properties.author
    return Document(title, name, "docx", text, meta)


def parse_text(data: bytes, name: str, media_type: str = "text") -> Document:
    text = _clean(_decode(data))
    if not text:
        raise IngestError("文件为空。")
    title = name
    m = re.search(r"^#\s+(.+)$", text, re.M)
    if m:
        title = m.group(1).strip()
    return Document(title, name, media_type, text)


def parse_html(data: bytes, name: str) -> Document:
    title, text = _html_to_text(_decode(data))
    if not text:
        raise IngestError("HTML 中没有可提取的文字。")
    return Document(title or name, name, "html", text)


def parse_file(data: bytes, filename: str) -> Document:
    from . import media

    lower = filename.lower()
    ext = Path(lower).suffix
    if lower.endswith(".pdf") or data[:5] == b"%PDF-":
        return parse_pdf(data, filename)
    if lower.endswith(".epub"):
        return parse_epub(data, filename)
    if lower.endswith(".docx"):
        return parse_docx(data, filename)
    if lower.endswith((".html", ".htm", ".xhtml")):
        return parse_html(data, filename)
    if lower.endswith((".md", ".markdown")):
        return parse_text(data, filename, "markdown")
    if ext in media.SUBTITLE_EXTS:
        return media.parse_subtitle_bytes(data, filename)
    if ext in media.MEDIA_EXTS:
        return media.extract_media_file(data, filename)
    if lower.endswith((".txt", ".text", ".rst", ".org", ".csv")) or "." not in lower:
        return parse_text(data, filename, "text")
    raise IngestError(
        f"暂不支持的文件类型：{filename}"
        "（支持 PDF / EPUB / DOCX / TXT / MD / HTML / SRT / VTT 及 MP3 / M4A / WAV / OGG / MP4 / WEBM 等音视频）"
    )


def _parse_jats_xml(raw_bytes: bytes, source: str) -> Document | None:
    """解析 NIH PubMed Central 官方 JATS XML 开放获取学术论文全文（禁用外部实体防 XXE）。"""
    try:
        root = _parse_xml_tolerant(raw_bytes)
    except Exception:  # noqa: BLE001
        return None
    title = ""
    authors: list[str] = []
    abstract_parts: list[str] = []
    body_parts: list[str] = []

    def _flat(el) -> str:
        return re.sub(r"\s+", " ", _xml_text(el)).strip()

    for el in root.iter():
        loc = _xml_local(el.tag)
        if loc == "article-title" and not title:
            title = _flat(el)
        elif loc == "contrib" and (el.attrib.get("contrib-type") or "").lower() in ("author", ""):
            sn = ""
            gn = ""
            for ch in el.iter():
                cl = _xml_local(ch.tag)
                if cl == "surname" and not sn:
                    sn = _flat(ch)
                elif cl == "given-names" and not gn:
                    gn = _flat(ch)
            full = " ".join(x for x in (gn, sn) if x)
            if full and full not in authors:
                authors.append(full)
        elif loc == "abstract" and not abstract_parts:
            for ch in el.iter():
                if _xml_local(ch.tag) == "p":
                    t = _flat(ch)
                    if t:
                        abstract_parts.append(t)
        elif loc == "body" and not body_parts:
            def _walk_body(node, depth: int = 2) -> None:
                for ch in node:
                    cl = _xml_local(ch.tag)
                    if cl == "sec":
                        sec_title = ""
                        for sub in ch:
                            if _xml_local(sub.tag) == "title":
                                sec_title = _flat(sub)
                                break
                        if sec_title:
                            body_parts.append(f"{'#' * min(depth, 4)} {sec_title}")
                        _walk_body(ch, depth + 1)
                    elif cl == "p":
                        t = _flat(ch)
                        if t:
                            body_parts.append(t)
                    elif cl == "list":
                        for li in ch.iter():
                            if _xml_local(li.tag) == "p":
                                t = _flat(li)
                                if t:
                                    body_parts.append(f"- {t}")
            _walk_body(el, 2)

    sections: list[str] = []
    if title:
        sections.append(f"# {title}")
    if abstract_parts:
        sections.append("## Abstract\n\n" + "\n\n".join(abstract_parts))
    if body_parts:
        sections.append("\n\n".join(body_parts))
    text = _clean("\n\n".join(sections))
    if not text or (not abstract_parts and not body_parts):
        return None
    meta: dict[str, object] = {"url": source, "format": "jats_xml"}
    if authors:
        meta["author"] = ", ".join(authors[:8]) + (" et al." if len(authors) > 8 else "")
    return Document(title or source, source, "url", text, meta)


def parse_url(url: str) -> Document:
    from . import media
    from .config import settings

    url = (url or "").strip()
    if not url:
        raise IngestError("请填写网址。")
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url

    # 1. 已知视频 / 音频 / 播客 / 字幕直链平台，直接走多媒体提取引擎（不拿空 HTML 壳）
    classified = media.classify_media_url(url)
    if classified is not None:
        return media.extract_media_url(url, classified)

    # 2. 流式探测响应头：先看重定向后的真实网址与 Content-Type，防止大音视频直链把内存撑爆
    from urllib.parse import urlparse

    max_non_media_bytes = max(20, int(settings.max_upload_mb)) * 1024 * 1024
    raw_bytes = b""
    ctype = ""
    final_url = url
    encoding = None
    host = (urlparse(url).hostname or "").lower()
    use_app_ua = (
        host.endswith((".wikisource.org", ".wikipedia.org", ".wiktionary.org", ".wikimedia.org"))
        or host == "eutils.ncbi.nlm.nih.gov"
    )
    ua = "ReflexiveReader/2.0 (https://github.com/cavno/reflexive-reader)" if use_app_ua else media._UA
    try:
        with httpx.Client(
            follow_redirects=True,
            timeout=40,
            headers={
                "User-Agent": ua,
                "Accept-Language": "zh-CN,zh;q=0.9,en-US;q=0.8,en;q=0.7",
            },
        ) as client:
            with client.stream("GET", url) as resp:
                resp.raise_for_status()
                final_url = str(resp.url)
                ctype = (resp.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
                encoding = resp.encoding

                # 短链重定向到了 YouTube / B站 / 小宇宙 / Apple Podcasts / 音视频直链
                redir_cls = media.classify_media_url(final_url) if final_url != url else None
                if redir_cls is not None:
                    doc = media.extract_media_url(final_url, redir_cls)
                    doc.source = url
                    doc.meta["url"] = url
                    return doc

                # 无扩展名但响应头明确为音频或视频流
                if ctype.startswith(("audio/", "video/")) or ctype == "application/ogg":
                    kind = "video" if ctype.startswith("video/") else "audio"
                    doc = media.extract_media_url(
                        final_url,
                        {
                            "platform": "direct_video" if kind == "video" else "direct_audio",
                            "platform_label": "视频直链" if kind == "video" else "音频直链",
                            "media_kind": kind,
                            "canonical_url": final_url,
                        },
                    )
                    doc.source = url
                    doc.meta["url"] = url
                    return doc

                buf = bytearray()
                for chunk in resp.iter_bytes(chunk_size=131072):
                    buf.extend(chunk)
                    if len(buf) > max_non_media_bytes:
                        raise IngestError(f"网页返回内容超过 {max_non_media_bytes // (1024 * 1024)} MB 上限。")
                raw_bytes = bytes(buf)
    except IngestError:
        raise
    except httpx.HTTPError as exc:
        raise IngestError(f"无法获取网页：{exc}") from exc

    # 3. 字幕直链 MIME
    if ctype in ("text/vtt", "application/x-subrip", "text/srt"):
        doc = media.parse_subtitle_bytes(raw_bytes, Path(final_url).name or "subtitle.vtt")
        doc.source = url
        doc.meta["url"] = url
        return doc

    if "pdf" in ctype or raw_bytes[:5] == b"%PDF-":
        doc = parse_pdf(raw_bytes, url)
        doc.media_type = "url"
        doc.meta["url"] = url
        return doc
    if "epub" in ctype:
        doc = parse_epub(raw_bytes, url)
        doc.media_type = "url"
        doc.meta["url"] = url
        return doc

    text_body = raw_bytes.decode(encoding, errors="replace") if encoding else _decode(raw_bytes)

    # 4. 播客 RSS / Atom XML 订阅源 & PubMed Central JATS XML 学术论文全文
    if "xml" in ctype or "rss" in ctype or "atom" in ctype or media.is_podcast_rss_xml(text_body):
        if media.is_podcast_rss_xml(text_body):
            return media.extract_podcast_rss_from_xml(text_body, url)
        if "<pmc-articleset" in text_body[:2000].lower() or "<article-title" in text_body[:6000].lower():
            jats_doc = _parse_jats_xml(raw_bytes, url)
            if jats_doc is not None:
                return jats_doc

    # 5. HTML 页面：先探测嵌入的音视频/播客/字幕轨道，再做空壳/反爬页面拦截
    if "html" in ctype or "xml" in ctype or not ctype:
        title, text = _html_to_text(text_body)
        embedded = media.try_extract_embedded_media_from_html(url, text_body, title, text)
        if embedded is not None:
            return embedded
        shell_err = media.detect_empty_or_shell_html(url, title, text, text_body)
        if shell_err:
            raise IngestError(shell_err)
        if not text:
            raise IngestError("网页中没有可提取的正文。")
        doc = Document(title or url, url, "url", text, {"url": url})
        return doc

    doc = parse_text(raw_bytes, url)
    doc.media_type = "url"
    doc.meta["url"] = url
    return doc


def parse_pasted(text: str, title: str | None = None) -> Document:
    text = _clean(text)
    if not text:
        raise IngestError("粘贴的文本为空。")
    first = text.splitlines()[0].lstrip("# ").strip()
    return Document(title or first[:60] or "粘贴文本", "粘贴文本", "text", text)


# ---------------------------------------------------------------- chunking
def utf8_len(text: str) -> int:
    return len((text or "").encode("utf-8"))


def truncate_utf8(text: str, max_bytes: int, *, prefer_boundary: bool = True) -> str:
    """按 UTF-8 字节上限干净截断字符串，绝不劈裂多字节字符；尽量落在段落或句子边界。"""
    if not text or max_bytes <= 0:
        return ""
    raw = text.encode("utf-8")
    if len(raw) <= max_bytes:
        return text
    cut = raw[:max_bytes].decode("utf-8", errors="ignore")
    if prefer_boundary and len(cut) > 80:
        floor = int(len(cut) * 0.7)
        for sep in ("\n\n", "\n", "。", "！", "？", ". ", "! ", "? "):
            idx = cut.rfind(sep)
            if idx >= floor:
                return cut[:idx + len(sep)].rstrip()
    return cut


def _fits(s: str, size: int, max_bytes: int) -> bool:
    if len(s) > size:
        return False
    return not max_bytes or utf8_len(s) <= max_bytes


def _slice_piece(p: str, size: int, max_bytes: int) -> tuple[str, str]:
    """从超长段落中切出一段同时满足字符上限与 UTF-8 字节上限的前缀，优先在行尾/句末切分。"""
    head = p[:size]
    if max_bytes and utf8_len(head) > max_bytes:
        head = truncate_utf8(head, max_bytes, prefer_boundary=True)
    elif len(head) < len(p) and len(head) > 80:
        floor = int(len(head) * 0.7)
        for sep in ("\n", "。", "！", "？", "；", ". ", "! ", "? ", "; "):
            idx = head.rfind(sep)
            if idx >= floor:
                head = head[:idx + len(sep)]
                break
    if not head:  # 极端：单个字符都超 max_bytes 时至少前进 1 字符避免死循环
        head = p[:1]
    return head, p[len(head):]


def chunk_text(text: str, size: int, max_bytes: int = 0) -> list[str]:
    """按段落边界切块：每块不超过 size 字符；当 max_bytes>0 时同时不超过 max_bytes UTF-8 字节。"""
    size = max(1, int(size))
    max_bytes = max(0, int(max_bytes or 0))
    if _fits(text, size, max_bytes):
        return [text]
    paras = text.split("\n\n")
    chunks: list[str] = []
    buf: list[str] = []
    n_chars = 0
    n_bytes = 0
    for p in paras:
        while not _fits(p, size, max_bytes):
            if buf:
                chunks.append("\n\n".join(buf))
                buf, n_chars, n_bytes = [], 0, 0
            head, p = _slice_piece(p, size, max_bytes)
            chunks.append(head)
        if not p:
            continue
        p_chars = len(p)
        p_bytes = utf8_len(p) if max_bytes else 0
        sep = 2 if buf else 0
        if buf and ((n_chars + sep + p_chars > size) or (max_bytes and n_bytes + sep + p_bytes > max_bytes)):
            chunks.append("\n\n".join(buf))
            buf, n_chars, n_bytes = [], 0, 0
            sep = 0
        buf.append(p)
        n_chars += sep + p_chars
        n_bytes += sep + p_bytes
    if buf:
        chunks.append("\n\n".join(buf))
    return chunks
