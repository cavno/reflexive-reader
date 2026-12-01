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
