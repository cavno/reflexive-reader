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


# ---------------------------------------------------------------- 4. 三阶段全量上下文精写引擎（Schema / 尺度 / 无损会话 / 降级 / 取消）
def test_multistage_rewrite_schemas_scaling_and_task_splitter():
    from app.cli_llm import AgyCLIClient, sanitize_json_schema, strict_schema

    for sch in (rewrite.BLUEPRINT_SCHEMA, rewrite.CHAPTER_SCHEMA, rewrite.REVIEW_SCHEMA):
        san = sanitize_json_schema(sch)
        assert san["type"] == "object"
        assert set(san["required"]) == set(san["properties"].keys())
        strict = strict_schema(sch)
        assert strict["additionalProperties"] is False

    # 自适应体量尺度：4 万字长文扩展为 7-9 章、单章 3,400 字左右、总计 2.2-3.6 万字
    sc_long = rewrite._compute_rewrite_scale(40_880)
    assert sc_long["min_chapters"] == 7 and sc_long["max_chapters"] == 9
    assert sc_long["ch_target"] >= 3_200 and sc_long["total_min"] >= 20_000

    sc_short = rewrite._compute_rewrite_scale(2_200)
    assert sc_short["min_chapters"] == 3 and sc_short["ch_target"] == 1_000

    # 若模型在蓝图阶段低估单章目标字数，_normalize_chapter_plan 自动抬升到体量下限之上
    norm = rewrite._normalize_chapter_plan(
        {"chapter_plan": [{"chapter_index": 1, "heading": "一、裂口", "role": "破题", "target_chars": 500}]},
        sc_long,
    )
    assert len(norm) == 1 and norm[0]["target_chars"] == sc_long["ch_target"]

    # AgyCLIClient 任务切分器必须识别「## 改写阶段：」锚点，保证大审计档案无损拆行而不切碎指令
    j = _make_job("20260112-000001-spl001")
    p1 = rewrite.build_single_rewrite_prompt(j, char_count=40_880)
    prefix, core = AgyCLIClient._split_task_context_and_core(p1)
    assert "<audit_report>" in prefix and "</audit_report>" in prefix
    assert core.startswith("## 改写阶段：一、")


def test_multistage_rewrite_session_engine_fallback_and_cancel(isolated_env, monkeypatch):
    from app.cli_llm import SessionExpiredError

    s = isolated_env
    job = _make_job("20260112-000002-ses001", model="fake")
    s.import_items([(job, PAPER_TEXT)])

    # 1) 验证标准三阶段调用次数（1 蓝图 + 3 章精写 + 1 审校 = 5 次）
    rewrite.run_job_rewrite(job["id"], provider="fake", model="fake", focus="全量三阶段验证")
    j_done = s.get(job["id"])
    assert j_done["rewrite"]["status"] == "done"
    assert j_done["rewrite"]["version"] == 1
    assert j_done["rewrite"]["usage"]["calls"] == 5
    assert len(j_done["rewrite"]["result"]["sections"]) == 3
    assert j_done["rewrite"]["result"]["abstract"]
    assert j_done["rewrite"]["result"]["audit_transformations"]

    # 2) 验证无损持久会话（阶段 0 灌入全文一次 → 阶段 1/2/3 全在 session 内运行，不重复发全文和审计档案）
    class _SessionStub(llm.FakeClient):
        def __init__(self, *, expire_on_chapter: int = 0):
            super().__init__("session-stub")
            self.expire_on_chapter = expire_on_chapter
            self.last_conversation_id = ""
            self.ingested: list[list[str]] = []
            self.session_calls: list[tuple[str, str]] = []
            self.stateless_calls: list[tuple[str, str, str]] = []
            self._ch_seen = 0

        def split_document_segments(self, text: str, system: str = "") -> list[str]:
            return [text]

        def ingest_session_segments(self, *, segments, **kwargs) -> str:
            self.ingested.append(list(segments))
            self.last_conversation_id = "conv-rewrite-001"
            return self.last_conversation_id

        def call_tool_in_session(self, *, conversation_id: str, prompt: str, tool_name: str, schema: dict, **kwargs) -> dict:
            if tool_name == "rewrite_chapter":
                self._ch_seen += 1
                if self.expire_on_chapter and self._ch_seen == self.expire_on_chapter:
                    raise SessionExpiredError("会话过期模拟")
            self.session_calls.append((tool_name, prompt))
            return super().call_tool(tool_name=tool_name, schema=schema, prompt=prompt)

        def call_tool(self, *, tool_name: str, schema: dict, prompt: str = "", document: str | None = None, **kwargs) -> dict:
            self.stateless_calls.append((tool_name, document or "", prompt))
            return super().call_tool(tool_name=tool_name, schema=schema, prompt=prompt, document=document)

    stub_ok = _SessionStub()
    monkeypatch.setattr(rewrite, "make_client", lambda m, p: stub_ok)
    s.prepare_job_rewrite(job["id"], provider="fake", model="fake", language="简体中文", focus="无损会话测试")
    rewrite.run_job_rewrite(job["id"], provider="fake", model="fake", focus="无损会话测试")
    j_sess = s.get(job["id"])
    assert j_sess["rewrite"]["status"] == "done" and j_sess["rewrite"]["version"] == 2
    assert len(stub_ok.ingested) == 1 and stub_ok.ingested[0][0] == PAPER_TEXT
    assert [t for t, _ in stub_ok.session_calls] == [
        "rewrite_blueprint", "rewrite_chapter", "rewrite_chapter", "rewrite_chapter", "rewrite_review",
    ]
    assert stub_ok.stateless_calls == []
    # 阶段 2/3 在无损会话中不重复发送 <audit_report> 与 <finished_manuscript>
    assert "<audit_report>" in stub_ok.session_calls[0][1]
    assert "<audit_report>" not in stub_ok.session_calls[1][1]
    assert "<finished_manuscript>" not in stub_ok.session_calls[-1][1]

    # 3) 验证会话中途在第 2 章过期时，无缝降级为无状态全量直读且第 3 阶段自动附带完整定稿正文
    stub_exp = _SessionStub(expire_on_chapter=2)
    monkeypatch.setattr(rewrite, "make_client", lambda m, p: stub_exp)
    s.prepare_job_rewrite(job["id"], provider="fake", model="fake", language="简体中文", focus="会话过期降级测试")
    rewrite.run_job_rewrite(job["id"], provider="fake", model="fake", focus="会话过期降级测试")
    j_fb = s.get(job["id"])
    assert j_fb["rewrite"]["status"] == "done" and j_fb["rewrite"]["version"] == 3
    assert [t for t, _ in stub_exp.session_calls] == ["rewrite_blueprint", "rewrite_chapter"]
    assert [t for t, _, _ in stub_exp.stateless_calls] == ["rewrite_chapter", "rewrite_chapter", "rewrite_review"]
    # 降级后的阶段 3 必须携带完整原文与完整已写章节，零章节丢失
    rev_doc, rev_prompt = stub_exp.stateless_calls[-1][1], stub_exp.stateless_calls[-1][2]
    assert PAPER_TEXT in rev_doc
    assert "<finished_manuscript>" in rev_prompt and "越宽的路" in rev_prompt and "看不见的反弹" in rev_prompt

    # 4) 验证逐章写作中途取消时立即中止并完整保住既有 v1..v3（不丢失旧版、不污染元数据）
    class _CancellingClient(llm.FakeClient):
        def call_tool(self, *, tool_name: str, schema: dict, prompt: str = "", document: str | None = None, **kwargs) -> dict:
            if tool_name == "rewrite_chapter":
                s.cancel_rewrite(f"job:{job['id']}")
            return super().call_tool(tool_name=tool_name, schema=schema, prompt=prompt, document=document)

    monkeypatch.setattr(rewrite, "make_client", lambda m, p: _CancellingClient("cancel-stub"))
    s.prepare_job_rewrite(job["id"], provider="fake", model="fake-c", language="简体中文", focus="中途取消测试")
    rewrite.run_job_rewrite(job["id"], provider="fake", model="fake-c", focus="中途取消测试")
    j_can = s.get(job["id"])
    assert j_can["rewrite"]["status"] == "error" and j_can["rewrite"]["error_kind"] == "cancelled"
    vers_after = rewrite_versions(j_can["rewrite"])
    assert [v["version"] for v in vers_after] == [1, 2, 3]
    assert vers_after[-1]["focus"] == "会话过期降级测试" and vers_after[-1]["model"] == "session-stub"


# ---------------------------------------------------------------- 5. 删除改写（单版本删除 & 清空全部版本 · 单篇 + 跨模型）
def test_delete_single_job_rewrite_versions_and_clear_all(isolated_env):
    s = isolated_env
    job = _make_job("20260113-000001-del001", model="fake", visibility="public")
    job["rewrite"] = {
        "version": 3,
        "status": "done",
        "stage": "深度改写已完成",
        "provider": "fake",
        "model": "fake-c",
        "language": "简体中文",
        "focus": "第三版",
        "finished_at": 1700003000.0,
        "updated_at": 1700003000.0,
        "usage": {"calls": 5},
        "result": _sample_result("V3-最新"),
        "versions": [
            {
                "version": 1,
                "finished_at": 1700001000.0,
                "provider": "fake",
                "model": "fake",
                "language": "简体中文",
                "focus": "第一版",
                "usage": {"calls": 5},
                "result": _sample_result("V1-初版"),
            },
            {
                "version": 2,
                "finished_at": 1700002000.0,
                "provider": "fake",
                "model": "fake-b",
                "language": "简体中文",
                "focus": "第二版",
                "usage": {"calls": 5},
                "result": _sample_result("V2-中版"),
            },
        ],
    }
    s.import_items([(job, PAPER_TEXT)])

    admin_c = TestClient(main.app, client=LOCAL)
    assert admin_c.post("/api/login", json={"username": "admin", "password": "test-pass-1234"}).status_code == 200
    guest_c = TestClient(main.app, client=REMOTE)

    # 1) 访客无权删除（单版本与清空均返回 401）
    assert guest_c.delete(f"/api/jobs/{job['id']}/rewrite").status_code == 401
    assert guest_c.delete(f"/api/jobs/{job['id']}/rewrite?version=1").status_code == 401

    # 2) 运行中禁止删除（409）
    s.mutate(job["id"], lambda j: j["rewrite"].update(status="running"))
    assert admin_c.delete(f"/api/jobs/{job['id']}/rewrite?version=1").status_code == 409
    assert admin_c.delete(f"/api/jobs/{job['id']}/rewrite").status_code == 409
    s.mutate(job["id"], lambda j: j["rewrite"].update(status="done"))

    # 3) 不存在的版本号 → 404
    assert admin_c.delete(f"/api/jobs/{job['id']}/rewrite?version=99").status_code == 404

    # 4) 删除中间归档版本 v2 → 剩余 [v1, v3]（v3 版本号不发生静默偏移！）
    r_d2 = admin_c.delete(f"/api/jobs/{job['id']}/rewrite?version=2")
    assert r_d2.status_code == 200 and r_d2.json()["deleted"] == "v2"
    vers_a = rewrite_versions(s.get(job["id"])["rewrite"])
    assert [v["version"] for v in vers_a] == [1, 3]
    assert vers_a[0]["result"]["rewritten_title"] == "重构标题-V1-初版"
    assert vers_a[1]["result"]["rewritten_title"] == "重构标题-V3-最新" and vers_a[1]["latest"] is True

    # 5) 删除最新版本 v3 → 自动提升仅存历史版本 v1 为新最新（完整保留 v1 的模型与侧重）
    r_d3 = admin_c.delete(f"/api/jobs/{job['id']}/rewrite?version=3")
    assert r_d3.status_code == 200 and r_d3.json()["deleted"] == "v3"
    rw_after_d3 = s.get(job["id"])["rewrite"]
    vers_b = rewrite_versions(rw_after_d3)
    assert [v["version"] for v in vers_b] == [1]
    assert rw_after_d3["model"] == "fake" and rw_after_d3["focus"] == "第一版"
    assert rw_after_d3["result"]["rewritten_title"] == "重构标题-V1-初版"
    assert "versions" not in rw_after_d3

    # 6) 删除仅存的最后一个版本（指定 version=1）→ 彻底清除 job["rewrite"]
    r_d1 = admin_c.delete(f"/api/jobs/{job['id']}/rewrite?version=1")
    assert r_d1.status_code == 200 and r_d1.json()["rewrite"] is None
    assert "rewrite" not in s.get(job["id"])
    assert admin_c.delete(f"/api/jobs/{job['id']}/rewrite").status_code == 404

    # 7) 多版本一键清空（不传 version）
    s.mutate(job["id"], lambda j: j.update(rewrite=_multi_version_rw(multi_model=False)))
    r_all = admin_c.delete(f"/api/jobs/{job['id']}/rewrite")
    assert r_all.status_code == 200 and r_all.json()["deleted"] == "all" and r_all.json()["rewrite"] is None
    assert "rewrite" not in s.get(job["id"])


def test_delete_compare_rewrite_versions_and_clear_all(isolated_env):
    s = isolated_env
    j1 = _make_job("20260114-000001-cdel01", model="fake", created_at=100)
    j2 = _make_job("20260114-000002-cdel02", model="fake-b", created_at=200)
    s.import_items([(j1, PAPER_TEXT), (j2, PAPER_TEXT)])
    ids_q = f"{j1['id']},{j2['id']}"
    cmp_key = s.compare_key([j1["id"], j2["id"]])
    src_models = [{"id": j1["id"], "provider": "fake", "model": "fake"}, {"id": j2["id"], "provider": "fake", "model": "fake-b"}]

    s.update_compare_rewrite(cmp_key, lambda cur: cur.update({
        "key": cmp_key,
        "job_ids": [j1["id"], j2["id"]],
        "version": 3,
        "status": "done",
        "stage": "跨模型深度改写已完成",
        "provider": "fake",
        "model": "fake-c",
        "language": "简体中文",
        "focus": "跨模型 v3",
        "source_models": src_models,
        "finished_at": 1700003000.0,
        "result": _sample_result("CMP-V3", multi_model=True),
        "versions": [
            {
                "version": 1,
                "finished_at": 1700001000.0,
                "provider": "fake",
                "model": "fake",
                "language": "简体中文",
                "focus": "跨模型 v1",
                "source_models": src_models,
                "result": _sample_result("CMP-V1", multi_model=True),
            },
            {
                "version": 2,
                "finished_at": 1700002000.0,
                "provider": "fake",
                "model": "fake-b",
                "language": "简体中文",
                "focus": "跨模型 v2",
                "source_models": src_models,
                "result": _sample_result("CMP-V2", multi_model=True),
            },
        ],
    }))

    admin_c = TestClient(main.app, client=LOCAL)
    assert admin_c.post("/api/login", json={"username": "admin", "password": "test-pass-1234"}).status_code == 200
    guest_c = TestClient(main.app, client=REMOTE)

    # 访客拒绝删除（401）
    assert guest_c.delete(f"/api/compare/rewrite?ids={ids_q}").status_code == 401
    assert guest_c.delete(f"/api/compare/rewrite?ids={ids_q}&version=1").status_code == 401

    # 运行中拒绝删除（409）
    s.update_compare_rewrite(cmp_key, lambda cur: cur.update(status="running"))
    assert admin_c.delete(f"/api/compare/rewrite?ids={ids_q}&version=1").status_code == 409
    s.update_compare_rewrite(cmp_key, lambda cur: cur.update(status="done"))

    # 删除历史版本 v1 → 保留 [v2, v3]
    r1 = admin_c.delete(f"/api/compare/rewrite?ids={ids_q}&version=1")
    assert r1.status_code == 200 and r1.json()["deleted"] == "v1"
    vers1 = rewrite_versions(s.get_compare_rewrite(cmp_key))
    assert [v["version"] for v in vers1] == [2, 3]

    # 删除最新版本 v3 → 提升 v2 为最新并保留 source_models
    r2 = admin_c.delete(f"/api/compare/rewrite?compare_key={cmp_key}&version=3")
    assert r2.status_code == 200 and r2.json()["deleted"] == "v3"
    cur_cmp = s.get_compare_rewrite(cmp_key)
    assert cur_cmp["model"] == "fake-b" and cur_cmp["focus"] == "跨模型 v2"
    assert len(cur_cmp["source_models"]) == 2
    assert [v["version"] for v in rewrite_versions(cur_cmp)] == [2]

    # 清空全部版本 → 磁盘 JSON 文件被删除且 GET 返回 rewrite=None
    cmp_file = s._compare_path(cmp_key)
    assert cmp_file is not None and cmp_file.exists()
    r_clear = admin_c.delete(f"/api/compare/rewrite?ids={ids_q}")
    assert r_clear.status_code == 200 and r_clear.json()["deleted"] == "all" and r_clear.json()["rewrite"] is None
    assert not cmp_file.exists()
    r_get = admin_c.get(f"/api/compare/rewrite?ids={ids_q}")
    assert r_get.status_code == 200 and r_get.json()["rewrite"] is None
