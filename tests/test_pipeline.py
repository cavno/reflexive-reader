"""离线测试：用 FakeClient 跑通整条流水线（含反身回写循环）和各类解析器。

运行：LLM_PROVIDER=fake .venv/bin/pytest -q
"""
from __future__ import annotations

import io
import os
import zipfile

os.environ["LLM_PROVIDER"] = "fake"
os.environ.setdefault("DATA_DIR", "/tmp/reflexive-reader-test")

from app.ingest import chunk_text, parse_file, parse_pasted  # noqa: E402
from app.orders import ORDERS  # noqa: E402
from app.pipeline import run_job  # noqa: E402
from app.report_md import job_to_markdown  # noqa: E402
from app.store import store  # noqa: E402


def _run(text: str, rounds: int = 3, options: dict | None = None, **settings_override):
    from app.config import settings
    old = {k: getattr(settings, k) for k in settings_override}
    for k, v in settings_override.items():
        setattr(settings, k, v)
    try:
        doc = parse_pasted(text, "测试文本")
        job = store.create({"title": doc.title, "source": doc.source, "media_type": doc.media_type,
                            "char_count": doc.char_count, "meta": {}, "excerpt": doc.text[:100]},
                           {"max_rounds": rounds}, [o.public() for o in ORDERS])
        run_job(job["id"], doc, {"max_rounds": rounds, **(options or {})})
        return store.get(job["id"])
    finally:
        for k, v in old.items():
            setattr(settings, k, v)


def test_reflexive_loop_revises_and_converges():
    job = _run("城市交通拥堵：道路通行能力不足是拥堵原因之一。扩容会诱发需求。")
    assert job["status"] == "done", job.get("error")
    # 第 1 轮给出指向 1、2 阶的 major 指令 → 从 1 阶起重跑 1/2（第 3 阶原文缺席，仍跳过）；第 2 轮收敛
    assert len(job["rounds"]) == 2
    assert job["rounds"][0]["revised_orders"] == [1, 2]
    assert job["rounds"][1]["converged"] is True
    assert len(job["orders"]["0"]["versions"]) == 1
    assert len(job["orders"]["1"]["versions"]) == 2
    assert len(job["orders"]["4"]["versions"]) == 2
    assert job["orders"]["1"]["versions"][1]["directives"][0]["target_order"] == 1
    assert job["orders"]["2"]["versions"][1]["upstream_changed"] == [1]
    assert job["synthesis"]
    md = job_to_markdown(job)
    assert "```mermaid" in md and "反身迭代历史" in md


def test_round_cap():
    job = _run("一段短文。", rounds=1)
    assert job["status"] == "done"
    assert len(job["rounds"]) == 1
    assert job["rounds"][0]["stop_reason"] == "达到反身迭代轮数上限"


def test_long_document_digest_path():
    text = ("第一段论述。" * 400 + "\n\n") * 10
    job = _run(text, max_direct_chars=5_000, chunk_chars=6_000)
    assert job["status"] == "done", job.get("error")
    assert any("块摘要" in e["msg"] for e in job["events"])


def test_parsers():
    # txt (GB18030)
    d = parse_file("# 标题\n\n正文内容".encode("gb18030"), "a.txt")
    assert d.title == "标题" and "正文" in d.text
    # epub (minimal)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml", """<?xml version="1.0"?><container version="1.0"
          xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>
          <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>""")
        z.writestr("OEBPS/content.opf", """<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf"
          xmlns:dc="http://purl.org/dc/elements/1.1/" version="3.0"><metadata><dc:title>测试书</dc:title>
          <dc:creator>某人</dc:creator></metadata><manifest><item id="c1" href="c1.xhtml" media-type="application/xhtml+xml"/>
          </manifest><spine><itemref idref="c1"/></spine></package>""")
        z.writestr("OEBPS/c1.xhtml", "<html><body><h1>第一章</h1><p>证明与生成。</p></body></html>")
    d = parse_file(buf.getvalue(), "b.epub")
    assert d.title == "测试书" and "证明与生成" in d.text and d.meta["author"] == "某人"
    # docx
    import docx
    doc = docx.Document()
    doc.add_heading("章节", level=1)
    doc.add_paragraph("一段文字")
    b = io.BytesIO()
    doc.save(b)
    d = parse_file(b.getvalue(), "c.docx")
    assert "# 章节" in d.text and "一段文字" in d.text
    # html
    d = parse_file("<html><head><title>T</title></head><body><nav>菜单</nav><article><p>正文</p></article></body></html>".encode(), "d.html")
    assert d.title == "T" and "正文" in d.text and "菜单" not in d.text


def test_chunking():
    chunks = chunk_text("\n\n".join(["x" * 100] * 50), 1000)
    assert all(len(c) <= 1000 for c in chunks) and len(chunks) > 1


def test_strict_mode_skips_absent_order():
    job = _run("只有论证、没有学习机制的短文。")
    assert job["status"] == "done", job.get("error")
    slot = job["orders"]["3"]
    assert slot["skipped"]["presence"] == "缺席" and slot["current"] is None and slot["versions"] == []
    assert "按严格分阶跳过" in " ".join(e["msg"] for e in job["events"])
    # 第一至二阶与第四阶都带 presence 与 analyst_extensions
    for lvl in ("1", "2", "4"):
        cur = job["orders"][lvl]["current"]
        assert cur["presence"]["level"] in ("显性", "隐性", "缺席") and "analyst_extensions" in cur
    assert "order_structure_verdict" in job["synthesis"]
    md = job_to_markdown(job)
    assert "原文缺席" in md


def test_strict_off_runs_every_order():
    job = _run("短文。", options={"strict": False})
    assert job["status"] == "done"
    assert job["orders"]["3"]["current"] and not job["orders"]["3"].get("skipped")


def test_order4_can_overturn_absence(monkeypatch):
    from app.llm import FakeClient

    orig = FakeClient.call_tool

    def call_tool(self, **kw):
        out = orig(self, **kw)
        if kw.get("tool_name") == "order_4_reflexive" and self._reflex_round == 1:
            out["revision_directives"] = [{"target_order": 3, "directive": "原文第 5 段讨论了按误差修订",
                                           "reason": "零阶判定过严", "severity": "major"}]
        return out

    monkeypatch.setattr(FakeClient, "call_tool", call_tool)
    job = _run("短文。")
    slot = job["orders"]["3"]
    assert job["status"] == "done"
    assert slot["current"] and not slot.get("skipped") and slot["overturned"]["round"] == 1
    assert len(slot["versions"]) == 1 and slot["versions"][0]["directives"][0]["target_order"] == 3
    assert job["rounds"][0]["revised_orders"] == [3]


def _make_epub_bytes(entries: dict[str, str | bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        for path, body in entries.items():
            z.writestr(path, body)
    return buf.getvalue()


def test_epub_tolerant_kindle_double_hyphen_comment_and_no_xhtml_warning():
    """复现 KindleUnpack 转换书源（如《商君书》）：OPF 注释块内含非法 `--`，且章节含 `<?xml ...?>` 声明。"""
    import warnings
    from bs4 import XMLParsedAsHTMLWarning

    raw = _make_epub_bytes({
        "META-INF/container.xml": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles>'
            '</container>'
        ),
        "OEBPS/content.opf": (
            '<?xml version="1.0" encoding="utf-8"?>\n'
            '<package version="2.0" xmlns="http://www.idpf.org/2007/opf" unique-identifier="uid">\n'
            '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">\n'
            '<dc:title>中华经典名著全本全注全译丛书：商君书</dc:title>\n'
            '<dc:creator>石磊 译注</dc:creator>\n'
            '<!-- BEGIN INFORMATION ONLY\n'
            '<meta name="Title-Pronunciation" content="shang jun shu -- zhong hua" />\n'
            '<meta name="Updated_Title" content="商君书--中华经典名著" />\n'
            'END INFORMATION ONLY -->\n'
            '</metadata>\n'
            '<manifest>\n'
            '  <item id="c1" media-type="application/xhtml+xml" href="Text/part0001.xhtml" />\n'
            '  <item id="c2" media-type="application/xhtml+xml" href="Text/part0002.xhtml" />\n'
            '</manifest>\n'
            '<spine><itemref idref="c1"/><itemref idref="c2"/></spine>\n'
            '</package>'
        ),
        "OEBPS/Text/part0001.xhtml": '<?xml version="1.0" encoding="utf-8"?><html><body><h1>更法第一</h1><p>治世不一道，便国不法古。</p></body></html>',
        "OEBPS/Text/part0002.xhtml": '<?xml version="1.0" encoding="utf-8"?><html><body><h1>农战第三</h1><p>国之所以兴者，农战也。</p></body></html>',
    })
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", XMLParsedAsHTMLWarning)
        doc = parse_file(raw, "商君书.epub")
    assert not [w for w in caught if issubclass(w.category, XMLParsedAsHTMLWarning)]
    assert doc.title == "中华经典名著全本全注全译丛书：商君书"
    assert doc.meta["author"] == "石磊 译注"
    assert doc.meta["chapters"] == 2
    assert "治世不一道" in doc.text and "农战也" in doc.text


def test_epub_tolerant_malformed_opf_encoded_href_and_fallbacks():
    """验证无命名空间、未转义 &、非法控制字符、GB18030 OPF、百分号编码中文路径/大小写不匹配与缺 container/OPF 兜底。"""
    # 1. 无命名空间 + 未转义 & + 控制字符 \x0b + GB18030 编码 + URL 编码中文路径与大小写差异
    malformed_opf = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<package><metadata>'
        '<title>法家 & 变法\x0b史</title>'
        '<creator>编者甲</creator>'
        '</metadata><manifest>'
        '<item id="ch1" href="Text/%E7%AC%AC1%E7%AB%A0%20%E6%9B%B4%E6%B3%95.xhtml" media-type="application/xhtml+xml"/>'
        '</manifest><spine><itemref idref="broken_idref"/></spine></package>'
    ).encode("gb18030")
    raw1 = _make_epub_bytes({
        "OEBPS/book.opf": malformed_opf,  # 故意缺少 META-INF/container.xml 且 spine idref 错配
        "oebps/text/第1章 更法.xhtml": "<html><body><h1>更法</h1><p>三代不同礼而王，五霸不同法而霸。</p></body></html>",
    })
    d1 = parse_file(raw1, "malformed.epub")
    assert "法家" in d1.title and "变法" in d1.title
    assert d1.meta["author"] == "编者甲"
    assert "三代不同礼而王" in d1.text

    # 2. 完全缺少 container.xml 与 .opf 时，按自然数字顺序扫描包内 HTML 章节
    raw2 = _make_epub_bytes({
        "chapters/ch10.xhtml": "<html><body><p>第十章收尾。</p></body></html>",
        "chapters/ch2.xhtml": "<html><head><title>无OPF古籍</title></head><body><p>第二章起承。</p></body></html>",
    })
    d2 = parse_file(raw2, "no_opf.epub")
    assert d2.title == "无OPF古籍"
    assert d2.text.index("第二章起承") < d2.text.index("第十章收尾")


def test_epub_blocks_xxe_and_reports_drm_hint():
    """验证容错 XML 解析严禁展开外部实体（防 XXE），以及加密 DRM 空书给出清晰提示。"""
    import pytest
    from app.ingest import IngestError

    xxe_opf = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>'
        '<package xmlns="http://www.idpf.org/2007/opf" xmlns:dc="http://purl.org/dc/elements/1.1/">'
        '<metadata><dc:title>Book &xxe; --</dc:title><!-- bad -- comment --></metadata>'
        '<manifest><item id="c1" href="c1.xhtml" media-type="application/xhtml+xml"/></manifest>'
        '<spine><itemref idref="c1"/></spine></package>'
    )
    raw_xxe = _make_epub_bytes({
        "META-INF/container.xml": (
            '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles><rootfile full-path="content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>'
        ),
        "content.opf": xxe_opf,
        "c1.xhtml": "<html><body><p>安全正文内容。</p></body></html>",
    })
    doc = parse_file(raw_xxe, "xxe.epub")
    assert "root:x:0:0" not in doc.title and "root:x:0:0" not in doc.text
    assert "安全正文内容" in doc.text

    raw_drm = _make_epub_bytes({
        "META-INF/encryption.xml": "<encryption/>",
        "OEBPS/ch1.xhtml": "<html><body></body></html>",
    })
    with pytest.raises(IngestError, match="DRM"):
        parse_file(raw_drm, "locked.epub")
