"""多模型对比导出（MD/JSON）+ 论文级五阶反身深度改写（单模型 & 跨模型对比）离线测试。

运行：LLM_PROVIDER=fake .venv/bin/pytest -q tests/test_compare_and_rewrite.py
"""
from __future__ import annotations

import copy
import json
import os
import time
from pathlib import Path

os.environ["LLM_PROVIDER"] = "fake"
os.environ.setdefault("DATA_DIR", "/tmp/reflexive-reader-test")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import labels, main, rewrite  # noqa: E402
from app import store as store_mod  # noqa: E402
from app.config import settings  # noqa: E402
from app.library import doc_hash  # noqa: E402
from app.cli_llm import sanitize_json_schema, strict_schema  # noqa: E402
from app.report_md import compare_to_markdown, compute_compare_findings, job_to_markdown  # noqa: E402
from app.rewrite import (  # noqa: E402
    REWRITE_SCHEMA,
    build_compare_rewrite_prompt,
    build_single_rewrite_prompt,
    check_compare_rewrite_eligibility,
    check_rewrite_eligibility,
    rewrite_to_markdown,
)

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = json.loads((ROOT / "examples" / "example-traffic.report.json").read_text(encoding="utf-8"))
PAPER_TEXT = (
    "论人工智能治理中的评价指标异化与反身反馈机制。\n\n"
    "本文认为，单纯依靠静态基准分数来评估模型能力，会诱发组织向指标靠拢的策略行为。"
    "为此需要引入二阶动态反馈追踪与三阶可修正治理护栏，并对治理者自身的目标函数进行四阶反身审视。"
) * 30
LOCAL = ("127.0.0.1", 50000)
REMOTE = ("203.0.113.9", 50000)


def _make_job(
    jid: str,
    *,
    medium: str = "学术论文",
    adler_kind: str = "论说性",
    media_type: str = "pdf",
    char_count: int = 12_000,
    pages: int = 18,
    provider: str = "fake",
    model: str = "fake",
    status: str = "done",
    visibility: str = "public",
    source_text: str = PAPER_TEXT,
    o2_presence: str = "显性",
    o2_score: float = 0.72,
    created_at: float = 1700000000.0,
) -> dict:
    job = copy.deepcopy(EXAMPLE)
    job.pop("example", None)
    h = doc_hash(source_text)
    job["id"] = jid
    job["status"] = status
    job["visibility"] = visibility
    job["created_at"] = created_at
    job["updated_at"] = created_at + 10
    job["options"] = {"provider": provider, "model": model, "max_rounds": 2, "strict": True, "language": "简体中文"}
    job["document"] = {
        "title": "论人工智能治理中的指标异化",
        "source": "paper.pdf",
        "media_type": media_type,
        "char_count": char_count,
        "doc_hash": h,
        "meta": {"pages": pages} if media_type == "pdf" else {},
        "excerpt": source_text[:200],
    }
    job["library"] = {"title": "论人工智能治理中的指标异化", "tags": ["AI治理"], "note": "管理员私有备注"}
    job["orders"]["0"]["current"]["medium"] = medium
    job["orders"]["0"]["current"]["adler_kind"] = adler_kind
    job["orders"]["0"]["current"]["title"] = "论人工智能治理中的指标异化"
    job["orders"]["0"]["current"]["order_profile"]["o2"]["presence"] = o2_presence
    job["orders"]["0"]["current"]["order_profile"]["o2"]["score"] = o2_score
    if job["orders"]["2"].get("current"):
        job["orders"]["2"]["current"].setdefault("presence", {})["level"] = o2_presence
        job["orders"]["2"]["current"].setdefault("text_engagement", {})["score"] = o2_score
    if status != "done":
        job["synthesis"] = None
    return job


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


def _wait_until(predicate, timeout: float = 10.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        val = predicate()
        if val:
            return val
        time.sleep(0.05)
    raise AssertionError("等待后台改写任务完成超时")


# ---------------------------------------------------------------- 1. Schema 与标签合规性
def test_rewrite_schema_strict_and_sanitized():
    san = sanitize_json_schema(REWRITE_SCHEMA)
    assert san["type"] == "object"
    assert set(san["required"]) == set(san["properties"].keys())

    strict = strict_schema(REWRITE_SCHEMA)
    assert strict["additionalProperties"] is False
    # 校验所有顶层字段和主要子字段都在 labels.LABELS 中有中文映射
    for k in REWRITE_SCHEMA["properties"]:
        assert k in labels.LABELS, f"缺少中文标签：{k}"
    # 校验 empirical_status 枚举值完整
    fals_props = REWRITE_SCHEMA["properties"]["falsifiability_and_open_frontiers"]["items"]["properties"]
    assert set(fals_props["empirical_status"]["enum"]) == {
        "原文已有证据支撑",
        "基于原文的理论推演",
        "待实证检验命题",
    }


# ---------------------------------------------------------------- 2. 论文 vs 书籍准入规则矩阵
@pytest.mark.parametrize(
    "kwargs,expect_eligible,expect_book",
    [
        # 合法论文/文章/报告 → 允许改写
        ({"medium": "学术论文", "char_count": 15_000, "pages": 22}, True, False),
        ({"medium": "学术论文", "char_count": 105_000, "pages": 65}, True, False),  # 长篇英文学术论文放宽至 120K
        ({"medium": "文章/随笔", "char_count": 20_000, "media_type": "markdown", "pages": 0}, True, False),
        ({"medium": "报告/白皮书", "char_count": 35_000, "pages": 40}, True, False),
        ({"medium": "评论/观点", "char_count": 5_000, "media_type": "text", "pages": 0}, True, False),
        # 非 EPUB、非文学且 ≤80K 的 docx/markdown/pdf：不因零阶误标为「书籍」而被一刀切拦截
        ({"medium": "书籍", "media_type": "docx", "char_count": 40_880, "adler_kind": "理论性"}, True, False),
        ({"medium": "书籍", "media_type": "markdown", "char_count": 25_000, "adler_kind": "论说性"}, True, False),
        ({"medium": "书籍", "media_type": "pdf", "char_count": 20_000, "pages": 25}, True, False),
        # 真正书籍 / 教材 / 文学 / EPUB / 超长书稿 / 超页数 PDF → 严格按书籍拒绝
        ({"medium": "书籍", "media_type": "epub", "char_count": 20_000}, False, True),
        ({"medium": "书籍", "media_type": "docx", "char_count": 90_000}, False, True),
        ({"medium": "书籍", "media_type": "pdf", "char_count": 40_000, "pages": 85}, False, True),
        ({"medium": "书籍", "media_type": "text", "char_count": 20_000}, False, True),
        ({"medium": "教材", "char_count": 20_000, "pages": 25}, False, True),
        ({"medium": "小说/叙事", "char_count": 10_000, "pages": 15}, False, True),
        ({"medium": "诗歌/戏剧", "char_count": 3_000, "pages": 5}, False, True),
        ({"medium": "文章/随笔", "adler_kind": "想象文学", "char_count": 8_000}, False, True),
        ({"medium": "书籍", "media_type": "docx", "adler_kind": "想象文学", "char_count": 15_000}, False, True),
        ({"medium": "学术论文", "media_type": "epub", "char_count": 15_000}, False, True),
        ({"medium": "文章/随笔", "char_count": 90_000, "media_type": "txt"}, False, True),
        ({"medium": "学术论文", "char_count": 130_000, "media_type": "pdf", "pages": 50}, False, True),
        ({"medium": "报告/白皮书", "char_count": 40_000, "media_type": "pdf", "pages": 85}, False, True),
        ({"medium": "学术论文", "char_count": 40_000, "media_type": "pdf", "pages": 105}, False, True),
        # 非书籍但未完成 → 不可改写，且不标为书籍
        ({"medium": "学术论文", "status": "running", "char_count": 10_000}, False, False),
    ],
)
def test_single_rewrite_eligibility_matrix(kwargs, expect_eligible, expect_book):
    job = _make_job("20260101-000000-test01", **kwargs)
    res = check_rewrite_eligibility(job, has_source=True)
    assert res["eligible"] is expect_eligible, res
    assert res["is_book"] is expect_book, res


def test_single_rewrite_eligibility_missing_source_and_example():
    job = _make_job("20260101-000000-test02", medium="学术论文")
    no_src = check_rewrite_eligibility(job, has_source=False)
    assert no_src["eligible"] is False and no_src["is_book"] is False

    job["example"] = True
    ex = check_rewrite_eligibility(job, has_source=True)
    assert ex["eligible"] is False and ex["is_book"] is False


def test_compare_rewrite_eligibility_rules():
    a = _make_job("20260101-000000-cmp001", model="fake", created_at=100)
    b = _make_job("20260101-000000-cmp002", model="fake-b", created_at=200)
    assert check_compare_rewrite_eligibility([a, b], has_source=True)["eligible"] is True

    # 单模型不足 2 个
    assert check_compare_rewrite_eligibility([a], has_source=True)["eligible"] is False

    # 不同原文指纹
    other = _make_job("20260101-000000-cmp003", source_text="完全不同的另一篇文章。" * 50)
    assert check_compare_rewrite_eligibility([a, other], has_source=True)["eligible"] is False

    # 4 万字 docx 长论文被零阶标为「书籍」：对比组仍应放行
    long_paper_a = _make_job("20260101-000000-cmp004", medium="书籍", media_type="docx", char_count=40_880)
    long_paper_b = _make_job("20260101-000000-cmp005", medium="书籍", media_type="docx", char_count=40_880)
    res_lp = check_compare_rewrite_eligibility([long_paper_a, long_paper_b], has_source=True)
    assert res_lp["eligible"] is True and res_lp["is_book"] is False

    # 真正的 EPUB 书籍或超长书稿：严格拒绝
    book_a = _make_job("20260101-000000-cmp006", medium="书籍", media_type="epub", char_count=200_000)
    book_b = _make_job("20260101-000000-cmp007", medium="书籍", media_type="epub", char_count=200_000)
    res_book = check_compare_rewrite_eligibility([book_a, book_b], has_source=True)
    assert res_book["eligible"] is False and res_book["is_book"] is True

    # 教材 / 文学体裁：即便 docx 短文也严格拒绝
    lit_a = _make_job("20260101-000000-cmp008", medium="小说/叙事", media_type="docx", char_count=12_000)
    lit_b = _make_job("20260101-000000-cmp009", medium="小说/叙事", media_type="docx", char_count=12_000)
    res_lit = check_compare_rewrite_eligibility([lit_a, lit_b], has_source=True)
    assert res_lit["eligible"] is False and res_lit["is_book"] is True


# ---------------------------------------------------------------- 3. 多模型对比导出（MD / JSON）+ 权限
def test_compare_markdown_and_json_export_and_guest_visibility(isolated_env):
    s = isolated_env
    j1 = _make_job("20260101-000001-aaaaaa", model="fake", o2_presence="显性", o2_score=0.85, created_at=100)
    j2 = _make_job("20260101-000002-bbbbbb", model="fake-b", o2_presence="隐性", o2_score=0.35, created_at=200)
    j_priv = _make_job("20260101-000003-cccccc", model="fake-b", visibility="private", created_at=300)
    s.import_items([(j1, PAPER_TEXT), (j2, PAPER_TEXT), (j_priv, PAPER_TEXT)])

    # 后端直接函数校验共识与分歧
    findings = compute_compare_findings([j1, j2])
    assert any("学术论文" in x for x in findings["agree"])
    assert any("二阶在场判定不一致" in x for x in findings["differ"])
    assert any("二阶强度分差" in x for x in findings["differ"])

    # 管理员导出 Markdown（含原文）和 JSON（含原文）
    admin_c = TestClient(main.app, client=LOCAL)
    r = admin_c.post("/api/login", json={"username": "admin", "password": "test-pass-1234"})
    assert r.status_code == 200

    ids = f"{j1['id']},{j2['id']}"
    rmd = admin_c.get(f"/api/compare/markdown?ids={ids}&text=1")
    assert rmd.status_code == 200
    assert "多模型对比" in rmd.text
    assert "一致与分歧" in rmd.text
    assert "五阶在场与强度矩阵" in rmd.text
    assert "各阶要点并排" in rmd.text
    assert "综合摘要并排" in rmd.text
    assert "原文" in rmd.text and "评价指标异化" in rmd.text

    rjs = admin_c.get(f"/api/compare/json?ids={ids}&text=1")
    assert rjs.status_code == 200
    data = rjs.json()
    assert data["kind"] == "reflexive-reader-comparison"
    assert data["same_document"] is True
    assert len(data["jobs"]) == 2
    assert len(data["findings"]["differ"]) >= 2
    assert "评价指标异化" in data["source_text"]

    # 访客：可导出公开对比组的 Markdown 和 JSON，但 PUBLIC_SOURCE_TEXT=0 时不含原文和私有备注
    guest_c = TestClient(main.app, client=REMOTE)
    gmd = guest_c.get(f"/api/compare/markdown?ids={ids}&text=1")
    assert gmd.status_code == 200
    assert "多模型对比" in gmd.text
    assert "评价指标异化与反身反馈机制" not in gmd.text  # 未泄漏原文

    gjs = guest_c.get(f"/api/compare/json?ids={ids}&text=1")
    assert gjs.status_code == 200
    gdata = gjs.json()
    assert "source_text" not in gdata
    assert all("note" not in (j.get("library") or {}) for j in gdata["jobs"])

    # 访客请求包含 private 记录的对比导出 → 404（不泄露存在性）
    assert guest_c.get(f"/api/compare/markdown?ids={j1['id']},{j_priv['id']}").status_code == 404
    assert guest_c.get(f"/api/compare/json?ids={j1['id']},{j_priv['id']}").status_code == 404


# ---------------------------------------------------------------- 4. 单模型深度改写端到端（含书籍拦截 & 版本历史 & 模型锁定）
def test_single_job_rewrite_e2e_and_book_rejection(isolated_env):
    s = isolated_env
    paper = _make_job("20260102-000001-paper1", model="fake-b", medium="学术论文")
    book = _make_job("20260102-000002-book01", model="fake", medium="书籍", media_type="epub", char_count=200_000)
    s.import_items([(paper, PAPER_TEXT), (book, PAPER_TEXT)])

    admin_c = TestClient(main.app, client=LOCAL)
    assert admin_c.post("/api/login", json={"username": "admin", "password": "test-pass-1234"}).status_code == 200
    guest_c = TestClient(main.app, client=REMOTE)

    # 1) 书籍在 GET /api/jobs/{id} 标为 is_book=True 且 POST /rewrite 返回 400
    book_view = admin_c.get(f"/api/jobs/{book['id']}").json()
    assert book_view["rewrite_eligibility"]["eligible"] is False
    assert book_view["rewrite_eligibility"]["is_book"] is True
    r_book = admin_c.post(f"/api/jobs/{book['id']}/rewrite", json={"focus": "试试"})
    assert r_book.status_code == 400
    assert "书籍" in r_book.json()["detail"]

    # 2) 访客不能触发改写或取消改写
    assert guest_c.post(f"/api/jobs/{paper['id']}/rewrite", json={}).status_code == 401
    assert guest_c.post(f"/api/jobs/{paper['id']}/rewrite/cancel").status_code == 401

    # 3) 论文合法：触发改写并锁定在该记录的原剖析模型（fake-b）
    paper_view = admin_c.get(f"/api/jobs/{paper['id']}").json()
    assert paper_view["rewrite_eligibility"]["eligible"] is True
    assert paper_view["rewrite_eligibility"]["is_book"] is False

    r_start = admin_c.post(f"/api/jobs/{paper['id']}/rewrite", json={"focus": "强化四阶目标函数重构"})
    assert r_start.status_code == 200
    body = r_start.json()
    assert body["provider"] == "fake"
    assert body["model"] == "fake-b"  # 严格锁定原剖析模型，而非默认 fake

    done_job = _wait_until(
        lambda: (j := s.get(paper["id"])) if (s.get(paper["id"]) or {}).get("rewrite", {}).get("status") == "done" else None
    )
    rw = done_job["rewrite"]
    assert rw["model"] == "fake-b"
    assert rw["focus"] == "强化四阶目标函数重构"
    res = rw["result"]
    assert res["rewritten_title"]
    assert res["transcendence_thesis"]
    assert len(res["sections"]) >= 3
    assert res["conceptual_architecture"]["core_invariants_shifted"]
    assert res["reflexive_self_critique"]["new_presuppositions"]
    assert res["epistemic_constraints_check"]

    # 4) 单模型改写自动进入主 Markdown / 主 JSON / 独立改写 Markdown，且访客可只读下载
    full_md = admin_c.get(f"/api/jobs/{paper['id']}/markdown").text
    assert "五阶反身深度改写" in full_md and res["rewritten_title"] in full_md

    only_rw_md = admin_c.get(f"/api/jobs/{paper['id']}/rewrite/markdown")
    assert only_rw_md.status_code == 200
    assert res["rewritten_title"] in only_rw_md.text
    assert "核心认知跃迁" in only_rw_md.text
    assert "对本改写稿的四阶反身审视" in only_rw_md.text

    guest_rw_md = guest_c.get(f"/api/jobs/{paper['id']}/rewrite/markdown")
    assert guest_rw_md.status_code == 200 and res["rewritten_title"] in guest_rw_md.text
    guest_job = guest_c.get(f"/api/jobs/{paper['id']}").json()
    assert guest_job["rewrite"]["status"] == "done"

    # 5) 再次改写时保留旧版本到 versions
    r_regen = admin_c.post(f"/api/jobs/{paper['id']}/rewrite", json={"focus": "第二版：强化三阶学习护栏"})
    assert r_regen.status_code == 200
    done_v2 = _wait_until(
        lambda: (j := s.get(paper["id"]))
        if (s.get(paper["id"]) or {}).get("rewrite", {}).get("status") == "done"
        and len((s.get(paper["id"]) or {}).get("rewrite", {}).get("versions") or []) == 1
        else None
    )
    assert done_v2["rewrite"]["focus"] == "第二版：强化三阶学习护栏"
    assert done_v2["rewrite"]["versions"][0]["focus"] == "强化四阶目标函数重构"


# ---------------------------------------------------------------- 5. 多模型对比跨模型深度改写端到端
def test_compare_rewrite_e2e_and_book_rejection(isolated_env):
    s = isolated_env
    j1 = _make_job("20260103-000001-cmpaa1", model="fake", o2_presence="显性", o2_score=0.88, created_at=100)
    j2 = _make_job("20260103-000002-cmpbb2", model="fake-b", o2_presence="隐性", o2_score=0.30, created_at=200)
    b1 = _make_job("20260103-000003-booka1", model="fake", medium="书籍", media_type="epub", char_count=200_000, created_at=100)
    b2 = _make_job("20260103-000004-bookb2", model="fake-b", medium="书籍", media_type="epub", char_count=200_000, created_at=200)
    s.import_items([(j1, PAPER_TEXT), (j2, PAPER_TEXT), (b1, PAPER_TEXT), (b2, PAPER_TEXT)])

    admin_c = TestClient(main.app, client=LOCAL)
    assert admin_c.post("/api/login", json={"username": "admin", "password": "test-pass-1234"}).status_code == 200
    guest_c = TestClient(main.app, client=REMOTE)

    # 书籍对比组：GET 返回 is_book=True，POST 返回 400
    rb_get = admin_c.get(f"/api/compare/rewrite?ids={b1['id']},{b2['id']}")
    assert rb_get.status_code == 200
    assert rb_get.json()["eligibility"]["is_book"] is True
    assert rb_get.json()["eligibility"]["eligible"] is False
    rb_post = admin_c.post("/api/compare/rewrite", json={"ids": [b1["id"], b2["id"]]})
    assert rb_post.status_code == 400

    # 访客无权触发或取消跨模型改写
    assert guest_c.post("/api/compare/rewrite", json={"ids": [j1["id"], j2["id"]]}).status_code == 401
    assert guest_c.post("/api/compare/rewrite/cancel", json={"ids": [j1["id"], j2["id"]]}).status_code == 401

    # 论文对比组：发起跨模型深度改写（指定 fake-b 执笔）
    ids_q = f"{j1['id']},{j2['id']}"
    r_info = admin_c.get(f"/api/compare/rewrite?ids={ids_q}")
    assert r_info.status_code == 200
    assert r_info.json()["eligibility"]["eligible"] is True
    cmp_key = r_info.json()["compare_key"]

    r_start = admin_c.post(
        "/api/compare/rewrite",
        json={"ids": [j1["id"], j2["id"]], "provider": "fake", "model": "fake-b", "focus": "化解二阶反馈分歧"},
    )
    assert r_start.status_code == 200
    assert r_start.json()["compare_key"] == cmp_key
    assert r_start.json()["model"] == "fake-b"

    done_rw = _wait_until(
        lambda: (rw := s.get_compare_rewrite(cmp_key)) if (rw := s.get_compare_rewrite(cmp_key)) and rw.get("status") == "done" else None
    )
    assert done_rw["model"] == "fake-b"
    assert len(done_rw["source_models"]) == 2
    assert done_rw["result"]["multi_model_reconciliation"]

    # 独立导出 & 对比总 Markdown & 对比总 JSON 均包含跨模型改写，访客只读可见
    cmp_rw_md = guest_c.get(f"/api/compare/rewrite/markdown?ids={ids_q}")
    assert cmp_rw_md.status_code == 200
    assert "多模型共识与分歧的辩证整合" in cmp_rw_md.text
    assert done_rw["result"]["rewritten_title"] in cmp_rw_md.text

    cmp_md = guest_c.get(f"/api/compare/markdown?ids={ids_q}")
    assert cmp_md.status_code == 200
    assert "跨模型反身深度改写" in cmp_md.text

    cmp_js = guest_c.get(f"/api/compare/json?ids={ids_q}")
    assert cmp_js.status_code == 200
    assert cmp_js.json()["compare_rewrite"]["status"] == "done"

    # 再次发起跨模型改写，验证版本留存
    assert admin_c.post(
        "/api/compare/rewrite",
        json={"ids": [j1["id"], j2["id"]], "provider": "fake", "model": "fake", "focus": "二版"},
    ).status_code == 200
    done_v2 = _wait_until(
        lambda: (rw := s.get_compare_rewrite(cmp_key))
        if (rw := s.get_compare_rewrite(cmp_key)) and rw.get("status") == "done" and len(rw.get("versions") or []) == 1
        else None
    )
    assert done_v2["versions"][0]["focus"] == "化解二阶反馈分歧"


# ---------------------------------------------------------------- 6. 提示词与紧凑预算回退
def test_rewrite_prompts_and_budget_compaction():
    j1 = _make_job("20260104-000001-pr0001", model="fake", o2_presence="显性", o2_score=0.88)
    j2 = _make_job("20260104-000002-pr0002", model="fake-b", o2_presence="隐性", o2_score=0.30)

    p_full = build_single_rewrite_prompt(j1, focus="聚焦四阶")
    assert "聚焦四阶" in p_full and "零伪造" in p_full or "audit" in p_full.lower() or "审计" in p_full
    p_tight = build_single_rewrite_prompt(j1, focus="聚焦四阶", byte_budget=4_000)
    assert len(p_tight.encode("utf-8")) <= len(p_full.encode("utf-8"))
    assert "聚焦四阶" in p_tight

    findings = compute_compare_findings([j1, j2])
    p_cmp = build_compare_rewrite_prompt([j1, j2], findings=findings, focus="对比化解分歧")
    assert "模型 A" in p_cmp and "模型 B" in p_cmp and "对比化解分歧" in p_cmp
    p_cmp_tight = build_compare_rewrite_prompt([j1, j2], findings=findings, focus="对比化解分歧", byte_budget=5_000)
    assert len(p_cmp_tight.encode("utf-8")) <= len(p_cmp.encode("utf-8"))
    assert "对比化解分歧" in p_cmp_tight

    # Markdown 渲染容错：空结果返回空串
    assert rewrite_to_markdown({}) == ""
    assert compare_to_markdown([j1, j2]).startswith("# ")


def test_failed_regen_restores_previous_metadata():
    rw = {
        "status": "running",
        "provider": "fake",
        "model": "new-model",
        "focus": "新侧重",
        "result": {"rewritten_title": "旧版标题", "sections": [{"heading": "一", "content": "正文"}]},
        "_prev_meta": {"provider": "fake", "model": "old-model", "focus": "旧侧重", "finished_at": 1234.0},
    }
    rewrite._fail_rw(rw, "超时", kind="timeout")
    assert rw["status"] == "error"
    assert rw["model"] == "old-model"
    assert rw["focus"] == "旧侧重"
    assert "_prev_meta" not in rw


def test_static_and_index_cache_control_headers(isolated_env):
    c = TestClient(main.app, client=REMOTE)
    for path in ("/", "/static/app.js", "/static/style.css"):
        r = c.get(path)
        assert r.status_code == 200
        assert r.headers.get("cache-control") == "no-cache", (path, r.headers)
    r_api = c.get("/api/config")
    assert r_api.status_code == 200
    assert r_api.headers.get("cache-control") == "no-store"
