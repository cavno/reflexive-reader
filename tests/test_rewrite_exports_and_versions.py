"""深度改写独立全格式导出（MD/JSON/DOCX）+ 多版本留存与单篇换模型改写离线测试。

运行：LLM_PROVIDER=fake .venv/bin/pytest -q tests/test_rewrite_exports_and_versions.py
"""
from __future__ import annotations

import copy
import io
import json
import os
import time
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
from app.export_docx import rewrite_to_docx  # noqa: E402
from app.library import doc_hash  # noqa: E402
from app.rewrite import resolve_rewrite_version, rewrite_versions  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = json.loads((ROOT / "examples" / "example-traffic.report.json").read_text(encoding="utf-8"))
LOCAL = ("127.0.0.1", 50000)
REMOTE = ("203.0.113.9", 50000)
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
PAPER_TEXT = "论城市交通治理中的诱发需求与四阶目标函数重构。\n\n原文正文段落内容。" * 25


def _extract_all_text(doc: Document) -> str:
    chunks = [p.text for p in doc.paragraphs]
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                chunks.extend(p.text for p in cell.paragraphs)
    return "\n".join(chunks)


def _sample_result(tag: str, *, multi_model: bool = False) -> dict:
    return {
        "rewritten_title": f"重构标题-{tag}",
        "rewritten_subtitle": f"副标题-{tag}",
        "abstract": f"这是 {tag} 版本的学术重构摘要。",
        "transcendence_thesis": f"{tag} 版本的核心认知跃迁声明。",
        "conceptual_architecture": {
            "reframed_question": f"{tag} 版本的重框核心问题？",
            "core_invariants_shifted": [
                {
                    "dimension": "目标函数",
                    "original_frame": "静态供给视角",
                    "transcended_frame": f"{tag} 升维可达性视角",
                    "cognitive_gain": "揭示指标异化根源",
                }
            ],
            "reconstructed_concepts": [
                {
                    "term": "拥堵",
                    "original_use": "静态缺口",
                    "reconstructed_definition": f"{tag} 动态激励均衡态",
                }
            ],
            "generative_and_learning_backbone": f"{tag} 二阶反馈与三阶学习护栏。",
        },
        "audit_transformations": [
            {
                "source_order": "二阶·生成",
                "audit_finding": "忽视诱发需求",
                "rewrite_action": f"{tag} 引入反馈回路",
                "where_in_rewrite": "一、重构分析",
            }
        ],
        "multi_model_reconciliation": [
            {
                "topic": "二阶在场判定",
                "kind": "跨模型分歧",
                "models_positions": "A 显性 / B 隐性",
                "resolution": f"{tag} 回归原文确立动态回路",
            }
        ] if multi_model else [],
        "sections": [
            {
                "heading": f"一、{tag} 问题重框",
                "role": "问题重框",
                "content": f"这是 **{tag}** 版本的第一章正文。\n\n包含严谨的多段论证。",
            },
            {
                "heading": f"二、{tag} 反馈机制",
                "role": "生成机制",
                "content": f"这是 {tag} 版本的第二章正文。",
            },
        ],
        "falsifiability_and_open_frontiers": [
            {
                "proposition": f"{tag} 核心可检验命题",
                "empirical_status": "基于原文的理论推演",
                "falsifier": "若长期观测无诱发需求则证伪",
            }
        ],
        "reflexive_self_critique": {
            "observer_position": f"{tag} 版本的观察者位置说明。",
            "new_presuppositions": [f"{tag} 新预设"],
            "new_blindspots": [f"{tag} 新盲区"],
            "unresolved_tensions": [f"{tag} 开放张力"],
        },
        "epistemic_constraints_check": f"{tag} 约束自检通过，未编造任何原文外数据。",
    }


def _make_job(jid: str, *, model: str = "fake", visibility: str = "public", created_at: float = 1700000000.0) -> dict:
    job = copy.deepcopy(EXAMPLE)
    job.pop("example", None)
    job["id"] = jid
    job["status"] = "done"
    job["visibility"] = visibility
    job["created_at"] = created_at
    job["updated_at"] = created_at + 60
    job["options"] = {"provider": "fake", "model": model, "max_rounds": 2, "strict": True, "language": "简体中文"}
    job["document"]["doc_hash"] = doc_hash(PAPER_TEXT)
    job["document"]["char_count"] = len(PAPER_TEXT)
    job["document"]["media_type"] = "pdf"
    job["orders"]["0"]["current"]["medium"] = "学术论文"
    job["orders"]["0"]["current"]["adler_kind"] = "论说性"
    job["library"] = {"title": "治堵原论文", "note": "管理员私有备注-不公开", "tags": ["交通"]}
    return job


def _multi_version_rw(*, multi_model: bool = False) -> dict:
    src_models = [{"id": "j1", "provider": "fake", "model": "fake"}, {"id": "j2", "provider": "fake", "model": "fake-b"}] if multi_model else []
    return {
        "status": "done",
        "stage": "深度改写已完成",
        "provider": "fake",
        "model": "fake-b",
        "language": "简体中文",
        "focus": "第二版侧重：强化三阶学习护栏",
        "finished_at": 1700002000.0,
        "updated_at": 1700002000.0,
        "source_models": src_models,
        "usage": {"input_tokens": 900, "output_tokens": 500},
        "result": _sample_result("V2-新版", multi_model=multi_model),
        "versions": [
            {
                "version": 1,
                "finished_at": 1700001000.0,
                "provider": "fake",
                "model": "fake",
                "language": "简体中文",
                "focus": "第一版侧重：基础框架重框",
                "source_models": src_models,
                "usage": {"input_tokens": 800, "output_tokens": 450},
                "result": _sample_result("V1-初版", multi_model=multi_model),
            }
        ],
    }


def _wait_until(predicate, timeout: float = 10.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        val = predicate()
        if val:
            return val
        time.sleep(0.05)
    raise AssertionError("等待后台改写任务完成超时")


@pytest.fixture()
def isolated_env(tmp_path, monkeypatch):
    monkeypatch.setattr(store_mod, "LEGACY_DIRS", [])
    s = store_mod.JobStore(tmp_path / "data" / "jobs")
    monkeypatch.setattr(main, "store", s)
    monkeypatch.setattr(rewrite, "store", s)
    monkeypatch.setattr(store_mod, "store", s)
    monkeypatch.setattr(settings, "provider", "fake")
    monkeypatch.setattr(settings, "providers_env", ["fake"])
    monkeypatch.setitem(settings.model_lists, "fake", ["fake", "fake-b", "fake-c"])
    monkeypatch.setattr(settings, "app_user", "admin")
    monkeypatch.setattr(settings, "app_password", "test-pass-1234")
    monkeypatch.setattr(settings, "public_access", True)
    monkeypatch.setattr(settings, "public_source_text", False)
    return s


# ---------------------------------------------------------------- 1. 单篇改写可切换执笔模型 + 多版本完整保留（绝不覆盖旧版）
def test_single_job_rewrite_model_switching_and_version_preservation(isolated_env):
    s = isolated_env
    job = _make_job("20260110-000001-ver001", model="fake-b")
    s.import_items([(job, PAPER_TEXT)])

    admin_c = TestClient(main.app, client=LOCAL)
    assert admin_c.post("/api/login", json={"username": "admin", "password": "test-pass-1234"}).status_code == 200
    guest_c = TestClient(main.app, client=REMOTE)

    # 1) v1：默认沿用原剖析模型 fake-b
    r1 = admin_c.post(f"/api/jobs/{job['id']}/rewrite", json={"focus": "初版：默认原模型"})
    assert r1.status_code == 200
    assert r1.json()["model"] == "fake-b"
    j1 = _wait_until(lambda: (j := s.get(job["id"])) if (j := s.get(job["id"])) and (j.get("rewrite") or {}).get("status") == "done" else None)
    assert len(rewrite_versions(j1["rewrite"])) == 1

    # 2) v2：重新改写并切换执笔模型为 fake-c（不覆盖 v1）
    r2 = admin_c.post(f"/api/jobs/{job['id']}/rewrite", json={"provider": "fake", "model": "fake-c", "focus": "二版：切换模型 fake-c"})
    assert r2.status_code == 200
    assert r2.json()["model"] == "fake-c"
    j2 = _wait_until(
        lambda: (j := s.get(job["id"]))
        if (j := s.get(job["id"])) and (j.get("rewrite") or {}).get("status") == "done"
        and len((j.get("rewrite") or {}).get("versions") or []) == 1
        else None
    )
    vers2 = rewrite_versions(j2["rewrite"])
    assert [v["version"] for v in vers2] == [1, 2]
    assert vers2[0]["model"] == "fake-b" and vers2[0]["focus"] == "初版：默认原模型" and vers2[0]["latest"] is False
    assert vers2[1]["model"] == "fake-c" and vers2[1]["focus"] == "二版：切换模型 fake-c" and vers2[1]["latest"] is True

    # 3) v3：再次切换模型为 fake（不覆盖 v1 / v2）
    r3 = admin_c.post(f"/api/jobs/{job['id']}/rewrite", json={"provider": "fake", "model": "fake", "focus": "三版：再切 fake"})
    assert r3.status_code == 200
    j3 = _wait_until(
        lambda: (j := s.get(job["id"]))
        if (j := s.get(job["id"])) and (j.get("rewrite") or {}).get("status") == "done"
        and len((j.get("rewrite") or {}).get("versions") or []) == 2
        else None
    )
    vers3 = rewrite_versions(j3["rewrite"])
    assert [v["version"] for v in vers3] == [1, 2, 3]
    assert [v["model"] for v in vers3] == ["fake-b", "fake-c", "fake"]

    # 4) 正在生成 v4 期间（status=running + _prev_meta）：v3 元数据不被新模型污染，且访客仍能看到已完成版本
    rw_in_prog = copy.deepcopy(j3["rewrite"])
    rw_in_prog["_prev_meta"] = {
        "finished_at": rw_in_prog["finished_at"],
        "provider": "fake",
        "model": "fake",
        "focus": "三版：再切 fake",
        "usage": rw_in_prog.get("usage") or {},
    }
    rw_in_prog["status"] = "running"
    rw_in_prog["model"] = "fake-c"
    rw_in_prog["focus"] = "四版进行中"
    snap3, ver3, total3 = resolve_rewrite_version(rw_in_prog)
    assert ver3 == 3 and total3 == 3
    assert snap3["model"] == "fake" and snap3["focus"] == "三版：再切 fake"

    san = main._sanitize_rewrite_for_guest(rw_in_prog)
    assert san is not None and san["status"] == "done"
    assert san["model"] == "fake" and san["focus"] == "三版：再切 fake"
    assert "_prev_meta" not in san

    # 访客不能触发改写（即使指定模型也返回 401）
    assert guest_c.post(f"/api/jobs/{job['id']}/rewrite", json={"provider": "fake", "model": "fake"}).status_code == 401


# ---------------------------------------------------------------- 2. 独立改写稿 Word (.docx) 引擎：正文优先 + 版本切换 + 纯净正文 vs 完整附表
def test_standalone_rewrite_to_docx_versions_and_appendix_toggle():
    rw = _multi_version_rw(multi_model=True)

    # 导出历史版本 v1（完整附表，正文先于幕后手记）
    b1 = rewrite_to_docx(rw, orig_title="治堵原文", multi_model=True, version=1, include_appendix=True)
    assert b1[:2] == b"PK" and len(b1) > 8_000
    d1 = Document(io.BytesIO(b1))
    txt1 = _extract_all_text(d1)
    assert "重构标题-V1-初版" in txt1
    assert "v1（历史版本 · 共 2 版）" in txt1
    assert "改写正文" in txt1 and "重构论文正文" not in txt1
    assert "观念结构与升维骨架" in txt1
    assert "多模型共识与分歧的辩证整合" in txt1
    assert "审计约束兑现映射" in txt1
    assert "对本改写稿的四阶反身审视" in txt1
    assert "重构标题-V2-新版" not in txt1
    # 校验“独立正文先于幕后附表”
    assert txt1.index("改写正文") < txt1.index("观念结构与升维骨架")

    # 校验 A4 纵向、首页独立抬头、原生 PAGE/NUMPAGES 页脚与 Heading 1 顶级大纲
    sec = d1.sections[0]
    assert sec.orientation == WD_ORIENT.PORTRAIT
    assert sec.different_first_page_header_footer is True
    ftr_xml = sec.footer._element.xml
    assert "PAGE" in ftr_xml and "NUMPAGES" in ftr_xml
    assert any(p.style.name == "Heading 1" for p in d1.paragraphs)

    # 导出最新版本 v2（仅纯净独立改写正文：include_appendix=False）
    b2 = rewrite_to_docx(rw, orig_title="治堵原文", multi_model=True, version=2, include_appendix=False)
    d2 = Document(io.BytesIO(b2))
    txt2 = _extract_all_text(d2)
    assert "重构标题-V2-新版" in txt2
    assert "v2（最新 · 共 2 版）" in txt2
    assert "改写正文" in txt2 and "重构论文正文" not in txt2
    assert "一、V2-新版 问题重框" in txt2
    assert "核心认知跃迁" not in txt2
    assert "观念结构与升维骨架" not in txt2
    assert "审计约束兑现映射" not in txt2
    assert "对本改写稿的四阶反身审视" not in txt2

    # 不存在的版本号抛出 ValueError
    with pytest.raises(ValueError):
        rewrite_to_docx(rw, orig_title="治堵原文", multi_model=True, version=99)


def test_genre_aware_anti_formulaic_rewrite_prompts():
    essay = _make_job("20260110-000009-ess001", model="fake")
    essay["orders"]["0"]["current"]["medium"] = "文章/随笔"
    essay["orders"]["0"]["current"]["subject_domain"] = "存在哲学与现代性"
    p_single = rewrite.build_single_rewrite_prompt(essay, focus="增强思想穿透力")
    assert "体裁媒介：文章/随笔" in p_single
    assert "存在哲学与现代性" in p_single
    assert "五阶八股" in p_single and "能量势能" in p_single
    assert "重构论文正文" not in p_single

    essay2 = _make_job("20260110-000010-ess002", model="fake-b")
    essay2["orders"]["0"]["current"]["medium"] = "评论/观点"
    p_cmp = rewrite.build_compare_rewrite_prompt([essay, essay2], findings={"agree": ["一致"], "differ": ["分歧"]})
    assert "目标体裁与文体势能校准" in p_cmp
    assert "严禁在正文中出现「模型 A 认为" in p_cmp
    assert "能量势能" in p_cmp
    assert "重构论文正文" not in p_cmp
    assert "表里分离" in rewrite.REWRITE_SYSTEM_PRIMER
    assert "能量势能" in rewrite.REWRITE_SYSTEM_PRIMER


# ---------------------------------------------------------------- 3. 单篇 & 跨模型改写全格式导出 API + 版本切换 + 权限 + 零 AI 调用
def test_rewrite_export_api_endpoints_versions_permissions_and_zero_llm(isolated_env, monkeypatch):
    s = isolated_env
    j1 = _make_job("20260111-000001-pub001", model="fake", visibility="public", created_at=100)
    j1["rewrite"] = _multi_version_rw(multi_model=False)
    j2 = _make_job("20260111-000002-pub002", model="fake-b", visibility="public", created_at=200)
    j_priv = _make_job("20260111-000003-prv003", model="fake", visibility="private", created_at=300)
    j_priv["rewrite"] = _multi_version_rw(multi_model=False)
    s.import_items([(j1, PAPER_TEXT), (j2, PAPER_TEXT), (j_priv, PAPER_TEXT)])

    cmp_key = s.compare_key([j1["id"], j2["id"]])
    cmp_rw = _multi_version_rw(multi_model=True)
    cmp_rw["key"] = cmp_key
    cmp_rw["job_ids"] = [j1["id"], j2["id"]]
    s.update_compare_rewrite(cmp_key, lambda cur: cur.update(cmp_rw))

    # 强制禁止任何 LLM 调用：保证全部改写导出接口 0 token / 0 额度
    def _forbid_llm(*args, **kwargs):
        raise AssertionError("改写导出功能绝不应调用任何 LLM！")

    monkeypatch.setattr(llm, "make_client", _forbid_llm)

    admin_c = TestClient(main.app, client=LOCAL)
    assert admin_c.post("/api/login", json={"username": "admin", "password": "test-pass-1234"}).status_code == 200
    guest_c = TestClient(main.app, client=REMOTE)

    # ---- A. 单篇深度改写：MD / JSON / DOCX（按版本 v1 & v2）
    r_md1 = guest_c.get(f"/api/jobs/{j1['id']}/rewrite/markdown?version=1")
    assert r_md1.status_code == 200
    assert "重构标题-V1-初版" in r_md1.text and "v1（历史版本，共 2 版）" in r_md1.text
    assert "-v1.md" in r_md1.headers.get("content-disposition", "")

    r_md2 = guest_c.get(f"/api/jobs/{j1['id']}/rewrite/markdown?version=2")
    assert r_md2.status_code == 200
    assert "重构标题-V2-新版" in r_md2.text and "v2（最新，共 2 版）" in r_md2.text

    r_js1 = guest_c.get(f"/api/jobs/{j1['id']}/rewrite/json?version=1")
    assert r_js1.status_code == 200
    js1 = r_js1.json()
    assert js1["kind"] == "reflexive-reader-rewrite"
    assert js1["version"] == 1 and js1["total_versions"] == 2 and js1["is_latest"] is False
    assert js1["model"] == "fake" and js1["result"]["rewritten_title"] == "重构标题-V1-初版"
    assert len(js1["versions_summary"]) == 2

    r_js_latest = admin_c.get(f"/api/jobs/{j1['id']}/rewrite/json")
    assert r_js_latest.status_code == 200
    assert r_js_latest.json()["version"] == 2 and r_js_latest.json()["is_latest"] is True

    # 单篇改写 Word：管理员附带原文，访客禁止泄露原文与私有备注
    r_docx_adm = admin_c.post(f"/api/jobs/{j1['id']}/rewrite/docx", json={"version": 1, "appendix": True, "source": True})
    assert r_docx_adm.status_code == 200
    assert r_docx_adm.headers["content-type"] == DOCX_MIME
    assert "-v1.docx" in r_docx_adm.headers.get("content-disposition", "")
    adm_txt = _extract_all_text(Document(io.BytesIO(r_docx_adm.content)))
    assert "重构标题-V1-初版" in adm_txt
    assert "论城市交通治理中的诱发需求" in adm_txt  # 管理员含原文

    r_docx_guest = guest_c.post(f"/api/jobs/{j1['id']}/rewrite/docx", json={"version": 2, "appendix": False, "source": True})
    assert r_docx_guest.status_code == 200
    g_txt = _extract_all_text(Document(io.BytesIO(r_docx_guest.content)))
    assert "重构标题-V2-新版" in g_txt
    assert "观念结构与升维骨架" not in g_txt  # appendix=False 纯净论文稿
    assert "论城市交通治理中的诱发需求" not in g_txt  # 访客不泄露原文
    assert "管理员私有备注" not in g_txt

    r_docx_get = guest_c.get(f"/api/jobs/{j1['id']}/rewrite/docx?version=1")
    assert r_docx_get.status_code == 200 and r_docx_get.content[:2] == b"PK"

    # 不存在版本 → 404；访客访问私有记录改写导出 → 404
    assert guest_c.get(f"/api/jobs/{j1['id']}/rewrite/json?version=99").status_code == 404
    assert guest_c.get(f"/api/jobs/{j1['id']}/rewrite/docx?version=99").status_code == 404
    assert guest_c.get(f"/api/jobs/{j_priv['id']}/rewrite/markdown").status_code == 404
    assert guest_c.get(f"/api/jobs/{j_priv['id']}/rewrite/json").status_code == 404
    assert guest_c.get(f"/api/jobs/{j_priv['id']}/rewrite/docx").status_code == 404
    assert guest_c.post(f"/api/jobs/{j_priv['id']}/rewrite/docx", json={}).status_code == 404

    # ---- B. 跨模型对比辩证深度改写：MD / JSON / DOCX（按版本 v1 & v2）
    ids_q = f"{j1['id']},{j2['id']}"
    rc_md1 = guest_c.get(f"/api/compare/rewrite/markdown?ids={ids_q}&version=1")
    assert rc_md1.status_code == 200
    assert "重构标题-V1-初版" in rc_md1.text and "多模型共识与分歧的辩证整合" in rc_md1.text

    rc_js1 = guest_c.get(f"/api/compare/rewrite/json?ids={ids_q}&version=1")
    assert rc_js1.status_code == 200
    cjs1 = rc_js1.json()
    assert cjs1["kind"] == "reflexive-reader-compare-rewrite"
    assert cjs1["compare_key"] == cmp_key
    assert cjs1["version"] == 1 and cjs1["total_versions"] == 2
    assert cjs1["result"]["rewritten_title"] == "重构标题-V1-初版"

    rc_docx_adm = admin_c.post(
        "/api/compare/rewrite/docx",
        json={"ids": [j1["id"], j2["id"]], "version": 2, "appendix": True, "source": True},
    )
    assert rc_docx_adm.status_code == 200
    assert rc_docx_adm.headers["content-type"] == DOCX_MIME
    c_adm_txt = _extract_all_text(Document(io.BytesIO(rc_docx_adm.content)))
    assert "重构标题-V2-新版" in c_adm_txt
    assert "多模型共识与分歧的辩证整合" in c_adm_txt
    assert "论城市交通治理中的诱发需求" in c_adm_txt

    rc_docx_guest = guest_c.post(
        "/api/compare/rewrite/docx",
        json={"ids": [j1["id"], j2["id"]], "version": 1, "appendix": False, "source": True},
    )
    assert rc_docx_guest.status_code == 200
    c_g_txt = _extract_all_text(Document(io.BytesIO(rc_docx_guest.content)))
    assert "重构标题-V1-初版" in c_g_txt
    assert "多模型共识与分歧的辩证整合" not in c_g_txt
    assert "论城市交通治理中的诱发需求" not in c_g_txt  # 访客不泄露原文

    rc_docx_get = guest_c.get(f"/api/compare/rewrite/docx?ids={ids_q}&version=2")
    assert rc_docx_get.status_code == 200 and rc_docx_get.content[:2] == b"PK"

    # 不存在版本 / 包含私有记录 → 404
    assert guest_c.get(f"/api/compare/rewrite/json?ids={ids_q}&version=99").status_code == 404
    assert guest_c.get(f"/api/compare/rewrite/docx?ids={ids_q}&version=99").status_code == 404
    priv_ids_q = f"{j1['id']},{j_priv['id']}"
    assert guest_c.get(f"/api/compare/rewrite/json?ids={priv_ids_q}").status_code == 404
    assert guest_c.get(f"/api/compare/rewrite/docx?ids={priv_ids_q}").status_code == 404
    assert guest_c.post("/api/compare/rewrite/docx", json={"ids": [j1["id"], j_priv["id"]]}).status_code == 404
