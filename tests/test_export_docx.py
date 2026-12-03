"""Word (.docx) 精排导出离线测试（单篇剖析 + 多模型对比 + 权限隔离 + 零模型调用保证）。

运行：LLM_PROVIDER=fake .venv/bin/pytest -q tests/test_export_docx.py
"""
from __future__ import annotations

import base64
import copy
import io
import json
import os
import struct
import zlib
from pathlib import Path

os.environ["LLM_PROVIDER"] = "fake"
os.environ.setdefault("DATA_DIR", "/tmp/reflexive-reader-test")

import pytest  # noqa: E402
from docx import Document  # noqa: E402
from docx.enum.section import WD_ORIENT  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import llm, main, rewrite  # noqa: E402
from app import store as store_mod  # noqa: E402
from app.config import settings  # noqa: E402
from app.export_docx import compare_to_docx, job_to_docx  # noqa: E402
from app.library import doc_hash  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = json.loads((ROOT / "examples" / "example-traffic.report.json").read_text(encoding="utf-8"))
LOCAL = ("127.0.0.1", 50000)
REMOTE = ("203.0.113.9", 50000)
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
PAPER_TEXT = "这是一篇测试论文正文。\x0c包含换页控制符与多段落内容。\n\n第二段讨论反身机制与系统反馈。" * 10


def _tiny_png(width: int = 320, height: int = 160) -> bytes:
    """用纯标准库生成一个合法的 PNG 测试图（无需 Pillow）。"""
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw = b"".join(b"\x00" + (b"\xee\xe8\xdc" * width) for _ in range(height))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def _sample_rewrite(*, multi_model: bool = False) -> dict:
    return {
        "status": "done",
        "provider": "fake",
        "model": "fake-b",
        "focus": "强化四阶目标函数重构",
        "finished_at": 1700001234.0,
        "source_models": [
            {"id": "a", "provider": "fake", "model": "fake"},
            {"id": "b", "provider": "fake", "model": "fake-b"},
        ] if multi_model else [],
        "result": {
            "rewritten_title": "从静态治堵到反身性交通治理：基于不变量上移的重构",
            "rewritten_subtitle": "超越道路供给—需求线性预设的多阶框架",
            "abstract": "本文基于五阶反身审计结果，重构城市交通拥堵问题的理论坐标。",
            "transcendence_thesis": "将‘通行量最大化’从隐含固定前提解放为可被公共讨论修订的目标变量。",
            "conceptual_architecture": {
                "reframed_question": "城市交通治理应如何重构可达性与反馈学习机制？",
                "core_invariants_shifted": [
                    {
                        "dimension": "目标函数",
                        "original_frame": "默认以机动车通行速度为唯一指标",
                        "transcended_frame": "转向全人群可达性与生态约束下的多目标平衡",
                        "cognitive_gain": "揭示扩容诱发需求背后的指标异化根源",
                    }
                ],
                "reconstructed_concepts": [
                    {
                        "term": "拥堵",
                        "original_use": "道路供给不足的静态缺口",
                        "reconstructed_definition": "出行激励结构与空间配置失衡的动态均衡态",
                    }
                ],
                "generative_and_learning_backbone": "内嵌二阶诱发需求反馈回路与三阶分阶段拥堵定价学习护栏。",
            },
            "audit_transformations": [
                {
                    "source_order": "二阶·生成",
                    "audit_finding": "忽视扩容后的诱发需求正反馈",
                    "rewrite_action": "重构动态均衡分析框架",
                    "where_in_rewrite": "二、动态反馈机制重构",
                }
            ],
            "multi_model_reconciliation": [
                {
                    "topic": "二阶在场判定",
                    "kind": "跨模型分歧",
                    "models_positions": "模型 A 显性 / 模型 B 隐性",
                    "resolution": "回归原文检验后以显性动态回路为核心框架",
                }
            ] if multi_model else [],
            "sections": [
                {
                    "heading": "一、问题的重新锚定",
                    "role": "问题重框",
                    "content": "原文将拥堵界定为**供给不足**的静态问题。\n\n在此上位框架中，必须将观察者位置纳入分析。",
                },
                {
                    "heading": "二、动态反馈机制重构",
                    "role": "生成机制",
                    "content": "道路扩容会经由出行方式转换与土地开发时滞诱发新增车流。",
                },
            ],
            "falsifiability_and_open_frontiers": [
                {
                    "proposition": "单纯扩容在 3-5 年内无法降低核心区高峰拥堵指数",
                    "empirical_status": "基于原文的理论推演",
                    "falsifier": "若持续扩容在无需求管理条件下仍长期降低高峰延误则证伪",
                }
            ],
            "reflexive_self_critique": {
                "observer_position": "本改写立足于系统论与公共治理视角。",
                "new_presuppositions": ["假定公共决策具备持续监测与调参能力"],
                "new_blindspots": ["对极低密度乡村路网的适用性有限"],
                "unresolved_tensions": ["效率与公平在定价机制中的权重分配"],
            },
            "epistemic_constraints_check": "未编造原文之外的任何实验数据或文献引用。",
        },
    }


def _make_job(jid: str, *, model: str = "fake", visibility: str = "public",
              o2_presence: str = "显性", o2_score: float = 0.78, created_at: float = 1700000000.0) -> dict:
    job = copy.deepcopy(EXAMPLE)
    job.pop("example", None)
    job["id"] = jid
    job["status"] = "done"
    job["visibility"] = visibility
    job["created_at"] = created_at
    job["updated_at"] = created_at + 120
    job["options"] = {"provider": "fake", "model": model, "max_rounds": 2, "strict": True, "language": "简体中文"}
    job["document"]["doc_hash"] = doc_hash(PAPER_TEXT)
    job["document"]["char_count"] = len(PAPER_TEXT)
    job["library"] = {"title": "治堵，先要把路修够", "note": "管理员私有备注-绝不能泄露给访客", "tags": ["交通"]}
    job["events"] = [{"t": 1700000010.0, "msg": "内部运行日志-仅管理员可见", "level": "info"}]
    job["orders"]["0"]["current"]["order_profile"]["o2"]["presence"] = o2_presence
    job["orders"]["0"]["current"]["order_profile"]["o2"]["score"] = o2_score
    if job["orders"]["2"].get("current"):
        job["orders"]["2"]["current"].setdefault("presence", {})["level"] = o2_presence
        job["orders"]["2"]["current"].setdefault("text_engagement", {})["score"] = o2_score
    return job


def _extract_all_text(doc: Document) -> str:
    chunks = [p.text for p in doc.paragraphs]
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                chunks.extend(p.text for p in cell.paragraphs)
    return "\n".join(chunks)


@pytest.fixture()
def isolated_env(tmp_path, monkeypatch):
    monkeypatch.setattr(store_mod, "LEGACY_DIRS", [])
    s = store_mod.JobStore(tmp_path / "data" / "jobs")
    monkeypatch.setattr(main, "store", s)
    monkeypatch.setattr(rewrite, "store", s)
    monkeypatch.setattr(store_mod, "store", s)
    monkeypatch.setattr(settings, "provider", "fake")
    monkeypatch.setattr(settings, "providers_env", ["fake"])
    monkeypatch.setitem(settings.model_lists, "fake", ["fake", "fake-b"])
    monkeypatch.setattr(settings, "app_user", "admin")
    monkeypatch.setattr(settings, "app_password", "test-pass-1234")
    monkeypatch.setattr(settings, "public_access", True)
    monkeypatch.setattr(settings, "public_source_text", False)
    return s


# ---------------------------------------------------------------- 1. 单篇 Word 排版引擎验证
def test_job_to_docx_structure_typography_and_diagrams():
    job = _make_job("20260105-000001-docx01")
    job["rewrite"] = _sample_rewrite(multi_model=False)
    png = _tiny_png(480, 240)

    data = job_to_docx(
        job,
        include_rewrite=True,
        include_history=True,
        include_rounds=True,
        include_events=True,
        source_text=PAPER_TEXT,
        diagrams={"1": png, "2": png},
    )
    assert data[:2] == b"PK" and len(data) > 10_000

    doc = Document(io.BytesIO(data))
    full_text = _extract_all_text(doc)
    # 校验完整内容结构
    assert "五阶反身剖析报告" in full_text
    assert "治堵，先要把路修够" in full_text
    assert "综合" in full_text
    assert "零阶 · 体裁" in full_text
    assert "四阶 · 反身" in full_text
    assert "反身迭代" in full_text
    assert "五阶反身深度改写" in full_text
    assert "从静态治堵到反身性交通治理" in full_text
    assert "对本改写稿的四阶反身审视" in full_text
    assert "这是一篇测试论文正文" in full_text
    assert "内部运行日志-仅管理员可见" in full_text

    # 校验嵌入的两张高清 PNG 图（一阶论证图 + 二阶因果回路图）
    assert len(doc.inline_shapes) == 2

    # 校验原生页眉页脚（PAGE / NUMPAGES 域）与首页独立设置
    sec = doc.sections[0]
    assert sec.different_first_page_header_footer is True
    assert sec.orientation == WD_ORIENT.PORTRAIT
    ftr_xml = sec.footer._element.xml
    assert "PAGE" in ftr_xml and "NUMPAGES" in ftr_xml
    assert "微软雅黑" in doc.styles["Normal"].element.xml


# ---------------------------------------------------------------- 2. 多模型对比 Word（2 模型纵向 vs 3 模型横向矩阵节）
def test_compare_to_docx_portrait_for_2_and_landscape_section_for_3():
    j1 = _make_job("20260105-000001-cmp001", model="fake", o2_presence="显性", o2_score=0.88, created_at=100)
    j2 = _make_job("20260105-000002-cmp002", model="fake-b", o2_presence="隐性", o2_score=0.32, created_at=200)
    j3 = _make_job("20260105-000003-cmp003", model="fake-c", o2_presence="显性", o2_score=0.75, created_at=300)
    cmp_rw = _sample_rewrite(multi_model=True)

    # 2 模型：全程 A4 纵向
    d2_bytes = compare_to_docx([j1, j2], compare_rewrite=cmp_rw, include_rewrite=True, include_details=False)
    doc2 = Document(io.BytesIO(d2_bytes))
    assert len(doc2.sections) == 1
    assert doc2.sections[0].orientation == WD_ORIENT.PORTRAIT
    txt2 = _extract_all_text(doc2)
    assert "多模型对比报告（2 个模型）" in txt2
    assert "一致与分歧" in txt2
    assert "五阶在场与强度矩阵" in txt2
    assert "跨模型辩证深度改写" in txt2
    assert "多模型共识与分歧的辩证整合" in txt2

    # 3 模型：首页纵向 → 对比矩阵自动切 A4 横向 → 跨模型改写与详情自动切回 A4 纵向
    png = _tiny_png(400, 200)
    d3_bytes = compare_to_docx(
        [j1, j2, j3],
        compare_rewrite=cmp_rw,
        include_rewrite=True,
        include_details=True,
        source_text=PAPER_TEXT,
        diagrams={f"{j1['id']}:2": png},
    )
    doc3 = Document(io.BytesIO(d3_bytes))
    assert len(doc3.sections) == 3
    assert doc3.sections[0].orientation == WD_ORIENT.PORTRAIT
    assert doc3.sections[1].orientation == WD_ORIENT.LANDSCAPE
    assert doc3.sections[2].orientation == WD_ORIENT.PORTRAIT
    assert len(doc3.inline_shapes) == 1
    txt3 = _extract_all_text(doc3)
    assert "多模型对比报告（3 个模型）" in txt3
    assert "模型 A 完整剖析" in txt3
    assert "这是一篇测试论文正文" in txt3


# ---------------------------------------------------------------- 3. API 路由、访客权限隔离与零 AI 调用保证
def test_docx_api_endpoints_permissions_and_zero_llm_calls(isolated_env, monkeypatch):
    s = isolated_env
    j1 = _make_job("20260106-000001-pub001", model="fake", visibility="public", o2_presence="显性", o2_score=0.88, created_at=100)
    j1["rewrite"] = _sample_rewrite(multi_model=False)
    j2 = _make_job("20260106-000002-pub002", model="fake-b", visibility="public", o2_presence="隐性", o2_score=0.30, created_at=200)
    j_priv = _make_job("20260106-000003-prv003", model="fake", visibility="private", created_at=300)
    s.import_items([(j1, PAPER_TEXT), (j2, PAPER_TEXT), (j_priv, PAPER_TEXT)])

    # 强制断言：所有导出接口绝不允许调用 make_client（零 token / 零额度消耗）
    def _forbid_llm(*args, **kwargs):
        raise AssertionError("导出功能绝不应调用任何 LLM！")

    monkeypatch.setattr(llm, "make_client", _forbid_llm)

    admin_c = TestClient(main.app, client=LOCAL)
    assert admin_c.post("/api/login", json={"username": "admin", "password": "test-pass-1234"}).status_code == 200
    guest_c = TestClient(main.app, client=REMOTE)

    png_b64 = "data:image/png;base64," + base64.b64encode(_tiny_png(240, 120)).decode("ascii")

    # 1) 管理员单篇 GET / POST 导出 Word（含原文、日志与 PNG 图表，非法图安全忽略）
    r_get = admin_c.get(f"/api/jobs/{j1['id']}/docx?rewrite=1&source=1&events=1")
    assert r_get.status_code == 200
    assert r_get.headers["content-type"] == DOCX_MIME
    assert ".docx" in r_get.headers.get("content-disposition", "")
    adm_doc = Document(io.BytesIO(r_get.content))
    adm_txt = _extract_all_text(adm_doc)
    assert "这是一篇测试论文正文" in adm_txt
    assert "内部运行日志-仅管理员可见" in adm_txt
    assert "管理员私有备注" in adm_txt

    r_post = admin_c.post(
        f"/api/jobs/{j1['id']}/docx",
        json={"rewrite": True, "source": False, "events": False, "diagrams": {"2": png_b64, "bad": "not-a-png"}},
    )
    assert r_post.status_code == 200
    post_doc = Document(io.BytesIO(r_post.content))
    assert len(post_doc.inline_shapes) == 1

    # 2) 访客单篇 GET / POST 导出 Word：可导出公开记录，但强制不泄露原文、私有备注与运行日志
    rg = guest_c.post(f"/api/jobs/{j1['id']}/docx", json={"rewrite": True, "source": True, "events": True})
    assert rg.status_code == 200
    g_txt = _extract_all_text(Document(io.BytesIO(rg.content)))
    assert "治堵，先要把路修够" in g_txt
    assert "从静态治堵到反身性交通治理" in g_txt
    assert "这是一篇测试论文正文" not in g_txt
    assert "管理员私有备注" not in g_txt
    assert "内部运行日志-仅管理员可见" not in g_txt

    # 访客不能导出 private 记录 → 404
    assert guest_c.get(f"/api/jobs/{j_priv['id']}/docx").status_code == 404
    assert guest_c.post(f"/api/jobs/{j_priv['id']}/docx", json={}).status_code == 404

    # 3) 多模型对比 GET / POST 导出 Word（管理员 & 访客）
    ids_q = f"{j1['id']},{j2['id']}"
    rc_adm = admin_c.get(f"/api/compare/docx?ids={ids_q}&source=1&details=1")
    assert rc_adm.status_code == 200
    assert rc_adm.headers["content-type"] == DOCX_MIME
    rc_adm_txt = _extract_all_text(Document(io.BytesIO(rc_adm.content)))
    assert "多模型对比报告（2 个模型）" in rc_adm_txt
    assert "这是一篇测试论文正文" in rc_adm_txt

    rc_guest = guest_c.post(
        "/api/compare/docx",
        json={"ids": [j1["id"], j2["id"]], "details": True, "source": True, "diagrams": {f"{j1['id']}:2": png_b64}},
    )
    assert rc_guest.status_code == 200
    rc_g_doc = Document(io.BytesIO(rc_guest.content))
    rc_g_txt = _extract_all_text(rc_g_doc)
    assert len(rc_g_doc.inline_shapes) == 1
    assert "多模型对比报告（2 个模型）" in rc_g_txt
    assert "这是一篇测试论文正文" not in rc_g_txt
    assert "管理员私有备注" not in rc_g_txt

    # 访客对比包含 private 记录 → 404
    assert guest_c.get(f"/api/compare/docx?ids={j1['id']},{j_priv['id']}").status_code == 404
    assert guest_c.post("/api/compare/docx", json={"ids": [j1["id"], j_priv["id"]]}).status_code == 404
