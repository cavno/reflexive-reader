"""第一层（Token 感知无损准入）+ 第二层（超窗口分卷无损剖析 + 原文按需回查）全链路测试，覆盖五阶剖析与单模型/跨模型深度改写。"""
from __future__ import annotations

import copy
import io
import zipfile
from pathlib import Path
from typing import Any

import pytest

from app import export_docx, longtext, pipeline as pipeline_mod, report_md, rewrite
from app.cli_llm import sanitize_json_schema, strict_schema
from app.config import settings
from app.ingest import Document
from app.llm import FakeClient, LLMError
from app.orders import EVIDENCE_QUERY_SCHEMA, ORDERS, VOLUME_AUDIT_SCHEMA
from app.pipeline import run_job, summarize_checkpoint
from app.store import doc_hash, store


# ---------------------------------------------------------------- 辅助构造器
def _make_en_megabook(target_chars: int = 1_150_000) -> str:
    """构造贴近真实英文专业专著（含术语与公式，如《Option Volatility and Pricing》）的百万字符级测试文本。"""
    para = (
        "In dynamic delta hedging of European and American options, the trader continuously rebalances the underlying "
        "position so that portfolio delta remains near zero. Under the Black-Scholes-Merton model, option theoretical "
        "value depends on spot price S=102.50, strike K=100.00, implied volatility sigma=24.5%, risk-free rate r=4.25%, "
        "and time to expiration T=0.50 years. Realized gamma scalping profits arise when realized variance exceeds "
        "implied variance, yet transaction costs, bid-ask slippage, and discrete rebalancing delays create persistent "
        "hedging errors and path-dependent P&L variance across volatility skew regimes.\n\n"
    )
    sections = []
    chap = 1
    cur = 0
    while cur < target_chars:
        head = f"Chapter {chap}: Volatility Skew, Vega Convexity, and Dynamic Hedging Regime {chap}\n\n"
        body = para * 12
        block = head + body
        sections.append(block)
        cur += len(block)
        chap += 1
    return "".join(sections)[:target_chars]


def _make_structured_multivolume_text() -> str:
    """构造结构清晰、三大部分各含独特专有事实与中英术语的长文（用于精确验证分卷无损与逐章/逐阶原文回查）。"""
    part1 = (
        "Chapter 1: Black-Scholes Boundary and Delta Hedging Slippage\n\n"
        "In the foundational derivation of dynamic replication, discrete hedging introduces tracking error proportional "
        "to gamma_exposure_alpha_917 and rebalance interval sqrt(dt). "
        + ("Empirical desk records show bid-ask friction compounds rapidly during earnings jumps and overnight gaps. " * 45)
        + "\n\n"
        "Chapter 2: Implied Volatility Surface and Smile Asymmetry\n\n"
        "Market skew reflects crash-phobia pricing where out-of-the-money puts trade at persistently elevated implied "
        "volatility relative to equidistant calls (skew_invariant_beta_442). "
        + ("Dealers hedge net short put inventories by dynamically selling futures on drawdowns, amplifying feedback loops. " * 45)
        + "\n\n"
    )
    part2 = (
        "Chapter 3: Vega Convexity and Term-Structure Feedback\n\n"
        "Long-dated calendar spreads expose books to term-structure inversion when short-term panic spikes front-month "
        "volatility above back-month expectations (vega_regime_gamma_731). "
        + ("Portfolio margin models often underestimate cross-maturity correlation breaks during liquidity squeezes. " * 45)
        + "\n\n"
        "Chapter 4: Pin Risk, Gamma Squeezes, and Reflexive Market Impact\n\n"
        "Near expiration, concentrated open interest at strike K=100 creates severe pin risk where dealer hedging flows "
        "self-reinforce spot price oscillations (reflexive_pin_delta_808). "
        + ("Observer effects appear when every participant calibrates to the same implied surface simultaneously. " * 45)
        + "\n\n"
    )
    part3 = (
        "第 5 章：反身性风控护栏与可修正边界\n\n"
        "面对尾部流动性枯竭与模型假设漂移，真正稳健的交易系统必须在规则层之外内嵌三阶学习护栏（guardrail_epsilon_559）与"
        "四阶观察者自审机制。"
        + ("当所有做市商同时使用相同的风险价值模型与对冲频率时，微观上理性的风险对冲会在宏观层面合成剧烈的非线性踩踏反馈。" * 36)
        + "\n\n"
        "第 6 章：从静态定价到动态演化框架的重构\n\n"
        "唯有将时滞反噬、市场微结构摩擦与参与者的反身性预期纳入统一结构，才能超越经典封闭解模型的盲区（synthesis_omega_993）。"
        + ("这一重构不否认无套利近似在常态市场中的工具价值，而是清晰划定其失灵边界与提前预警信号。" * 36)
        + "\n"
    )
    return part1 + part2 + part3


def _create_job(title: str, text: str, *, media_type: str = "epub", source: str = "book.epub",
                provider: str = "fake", model: str = "fake", max_rounds: int = 1) -> tuple[dict, Document]:
    doc = Document(title=title, source=source, media_type=media_type, text=text, meta={})
    meta = {
        "title": doc.title,
        "source": doc.source,
        "media_type": doc.media_type,
        "char_count": doc.char_count,
        "doc_hash": doc_hash(text),
        "meta": {},
        "excerpt": text[:400],
    }
    opts = {"provider": provider, "model": model, "max_rounds": max_rounds, "strict": True, "language": "中文"}
    job = store.create(meta, opts, [o.public() for o in ORDERS])
    store.save_text(job["id"], text)
    return job, doc


class _StatefulSessionFakeClient(FakeClient):
    """模拟支持无损持久会话的 agy_cli / codex_cli 客户端，记录每次灌入与调用的完整参数以便断言。"""

    def __init__(self, *, provider_name: str = "agy_cli", model: str = "gemini-4-pro",
                 fail_on_vol_call: int = 0) -> None:
        super().__init__(model=model)
        self.provider_name = provider_name
        self.fail_on_vol_call = fail_on_vol_call
        self.vol_calls = 0
        self.ingest_calls: list[dict[str, Any]] = []
        self.session_tool_calls: list[dict[str, Any]] = []
        self.stateless_tool_calls: list[dict[str, Any]] = []
        self.last_conversation_id = ""
        self._conv_seq = 0

    def split_document_segments(self, text: str, *, system: str = "") -> list[str]:
        step = 260_000
        return [text[i : i + step] for i in range(0, max(1, len(text)), step)]

    def ingest_session_segments(
        self,
        *,
        system: str,
        doc_title: str,
        doc_header: str,
        segments: list[str],
        start_index: int = 0,
        conversation_id: str = "",
        batch_size: int = 3,
        on_batch_done=None,
        **kwargs,
    ) -> str:
        cid = conversation_id
        if not cid:
            self._conv_seq += 1
            cid = f"conv-{self.provider_name}-{self._conv_seq}"
        self.last_conversation_id = cid
        self.ingest_calls.append({
            "conv_id": cid,
            "doc_title": doc_title,
            "segments": len(segments),
            "chars": sum(len(s) for s in segments),
        })
        if callable(on_batch_done):
            on_batch_done(len(segments), cid)
        return cid

    def call_tool_in_session(
        self,
        *,
        conversation_id: str,
        prompt: str,
        tool_name: str,
        tool_description: str,
        schema: dict,
    ) -> dict:
        self.last_conversation_id = conversation_id
        self.session_tool_calls.append({
            "conv_id": conversation_id,
            "tool_name": tool_name,
            "prompt": prompt,
        })
        if tool_name == "volume_five_order_audit":
            self.vol_calls += 1
            if self.fail_on_vol_call and self.vol_calls == self.fail_on_vol_call:
                raise LLMError("模拟速率限制，用于测试分卷断点续跑", kind="rate_limited")
        return super().call_tool(
            system="",
            document="",
            prompt=prompt,
            tool_name=tool_name,
            tool_description=tool_description,
            schema=schema,
        )

    def call_tool(
        self,
        *,
        system: str,
        document: str,
        prompt: str,
        tool_name: str,
        tool_description: str,
        schema: dict,
    ) -> dict:
        self.stateless_tool_calls.append({
            "tool_name": tool_name,
            "document": document,
            "prompt": prompt,
        })
        if tool_name == "volume_five_order_audit":
            self.vol_calls += 1
            if self.fail_on_vol_call and self.vol_calls == self.fail_on_vol_call:
                raise LLMError("模拟速率限制", kind="rate_limited")
        return super().call_tool(
            system=system,
            document=document,
            prompt=prompt,
            tool_name=tool_name,
            tool_description=tool_description,
            schema=schema,
        )


class _RecordingFakeClient(FakeClient):
    """无状态 FakeClient 记录器，用于校验阶段 1/2/3 实际收到的 document 与 prompt。"""

    def __init__(self, model: str = "fake-rewrite") -> None:
        super().__init__(model=model)
        self.calls: list[dict[str, Any]] = []

    def call_tool(self, *, system: str, document: str, prompt: str, tool_name: str, tool_description: str, schema: dict) -> dict:
        self.calls.append({"tool_name": tool_name, "document": document, "prompt": prompt})
        return super().call_tool(
            system=system, document=document, prompt=prompt,
            tool_name=tool_name, tool_description=tool_description, schema=schema,
        )


@pytest.fixture()
def isolated_store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import sys
    from app import store as store_mod

    monkeypatch.setattr(store_mod, "LEGACY_DIRS", [])
    st = store_mod.JobStore(tmp_path / "jobs")
    monkeypatch.setattr(store_mod, "store", st)
    monkeypatch.setattr(pipeline_mod, "store", st)
    monkeypatch.setattr(rewrite, "store", st)
    monkeypatch.setattr(sys.modules[__name__], "store", st)
    return st


# ---------------------------------------------------------------- 1. 第一层 Token 估算与准入测试
def test_token_estimator_bilingual_and_english_megabook_admission():
    # 纯中文 550,000 字 ≈ 500k tokens
    zh_sample = "反身阅读器从零阶到四阶层层剖析文本的隐含前提、因果反馈与观察者盲区。" * 100
    zh_prof = longtext.text_token_profile(zh_sample, total_chars_override=550_000)
    assert zh_prof["lang_hint"] == "中文为主"
    assert 470_000 <= zh_prof["est_tokens"] <= 540_000

    # 1,147,483 字符英文专业原著（模拟《Option Volatility and Pricing》）≈ 290k–350k tokens
    en_book = _make_en_megabook(1_147_483)
    en_prof = longtext.text_token_profile(en_book)
    assert en_prof["lang_hint"] == "英文为主"
    assert 260_000 <= en_prof["est_tokens"] <= 360_000

    # 无论 Antigravity（380k tokens 适配 512K 窗口）还是 Codex（380k tokens），115 万字符英文原著都可直接 100% 无损进持久会话！
    fits_agy, _, agy_lim = longtext.fits_session_lossless(en_book, "agy_cli", "gemini-4-pro")
    fits_codex, _, codex_lim = longtext.fits_session_lossless(en_book, "codex_cli", "gpt-5.4")
    assert fits_agy is True and agy_lim == 380_000
    assert fits_codex is True and codex_lim == 380_000

    # 通过元信息+摘录外推的估算误差应 < 6%
    est_meta = longtext.estimate_tokens_from_meta(len(en_book), en_book[:4_000])
    assert abs(est_meta - en_prof["est_tokens"]) / en_prof["est_tokens"] < 0.06

    # 中英混合识别
    mix = ("Option delta hedging relies on volatility forecasts. " + "期权对冲机制依赖隐含波动率曲面与动态反馈。" * 2) * 30
    assert longtext.text_token_profile(mix)["lang_hint"] == "中英混合"


def test_full_text_index_spans_volumes_and_bilingual_retrieval():
    text = _make_structured_multivolume_text()
    idx = longtext.FullTextIndex(text, max_volume_tokens=3_200)
    assert len(idx.spans) >= 6
    assert len(idx.volumes) >= 2
    assert idx.spans[0].span_id == "S001"
    toc = idx.toc_map()
    assert "S001" in toc and "卷1" in toc

    # 精确 span_id + 区间调取
    exact = idx.retrieve(span_ids=["S002", "S004-S005"], top_k=4, max_tokens=20_000)
    assert [s.span_id for s in exact] == ["S002", "S004", "S005"]

    # 英文术语精确命中
    en_hits = idx.retrieve(queries=["gamma_exposure_alpha_917 discrete hedging"], top_k=2, max_tokens=10_000)
    assert en_hits and "gamma_exposure_alpha_917" in en_hits[0].text

    # 中文专名 + 标识符精确命中
    zh_hits = idx.retrieve(queries=["三阶学习护栏 guardrail_epsilon_559 反身性风控"], top_k=2, max_tokens=10_000)
    assert zh_hits and "guardrail_epsilon_559" in zh_hits[0].text

    # 字节预算硬截断保障
    bounded = idx.retrieve(queries=["volatility hedging", "反身性"], top_k=6, max_tokens=20_000, max_bytes=3_500)
    assert bounded
    block = idx.format_verbatim_block(bounded)
    assert "<verbatim_evidence" in block and len(block.encode("utf-8")) <= 4_200


def test_tier2_schemas_strict_draft_2020_12():
    for name, sc in (
        ("VOLUME_AUDIT_SCHEMA", VOLUME_AUDIT_SCHEMA),
        ("EVIDENCE_QUERY_SCHEMA", EVIDENCE_QUERY_SCHEMA),
        ("BLUEPRINT_SCHEMA", rewrite.BLUEPRINT_SCHEMA),
    ):
        clean = sanitize_json_schema(sc)
        st = strict_schema(clean)
        assert st["type"] == "object", name
        assert st.get("additionalProperties") is False, name
        assert set(st.get("required") or []) == set((st.get("properties") or {}).keys()), name


# ---------------------------------------------------------------- 2. 第一层端到端：115 万字符英文巨著直接 100% 无损持久会话
@pytest.mark.parametrize("provider,expected_mode", [
    ("agy_cli", "full_session"),
    ("codex_cli", "full_thread"),
])
def test_tier1_english_megabook_enters_lossless_session(
    isolated_store: Path, monkeypatch: pytest.MonkeyPatch, provider: str, expected_mode: str,
):
    en_book = _make_en_megabook(1_147_483)
    fake_cli = _StatefulSessionFakeClient(provider_name=provider, model="gemini-4-pro" if provider == "agy_cli" else "gpt-5.4")
    monkeypatch.setattr(settings, "agy_session_mode", True)
    monkeypatch.setattr(settings, "codex_session_mode", True)
    monkeypatch.setattr(settings, "cli_call_cooldown", 0)
    monkeypatch.setattr(pipeline_mod, "make_client", lambda model, prov: fake_cli)

    job, doc = _create_job("Option Volatility and Pricing", en_book, provider=provider, model=fake_cli.model)
    run_job(job["id"], doc, job["options"])
    out = store.get(job["id"])
    assert out is not None and out["status"] == "done", out.get("error") if out else "missing"

    fid = out["fidelity"]
    assert fid["document_mode"] == expected_mode
    assert fid["lossless"] is True
    assert fid["lang_hint"] == "英文为主"
    assert 260_000 <= fid["est_tokens"] <= 360_000
    # 全程无分块摘要、无分卷扫描，全部直接在无损持久会话内完成
    tool_names = [c["tool_name"] for c in fake_cli.session_tool_calls + fake_cli.stateless_tool_calls]
    assert "digest_chunk" not in tool_names
    assert "volume_five_order_audit" not in tool_names
    assert len(fake_cli.ingest_calls) == 1
    assert fake_cli.ingest_calls[0]["chars"] == len(en_book)


# ---------------------------------------------------------------- 3. 第二层端到端：超窗分卷无损 + 断点续跑 + 跨任务缓存 + 逐阶原文回查
def test_tier2_volume_lossless_checkpoint_resume_cache_and_verbatim_retrieval(
    isolated_store: Path, monkeypatch: pytest.MonkeyPatch,
):
    text = _make_structured_multivolume_text()
    # 主动收紧单窗 Token 上限至 3,600（总文本约 ~9k tokens），真实触发第二层分卷无损剖析 + 原文按需回查
    monkeypatch.setattr(settings, "agy_session_mode", True)
    monkeypatch.setattr(settings, "agy_session_max_tokens", 3_600)
    monkeypatch.setattr(settings, "ultra_long_mode", "auto")
    monkeypatch.setattr(settings, "evidence_retrieval", True)
    monkeypatch.setattr(settings, "cli_call_cooldown", 0)

    job, doc = _create_job("超窗衍生品与反身风控巨著", text, provider="agy_cli", model="gemini-4-pro")

    # 第一跑：第 2 卷故意中断，验证分卷断点落盘
    cli_fail = _StatefulSessionFakeClient(provider_name="agy_cli", fail_on_vol_call=2)
    monkeypatch.setattr(pipeline_mod, "make_client", lambda model, prov: cli_fail)
    run_job(job["id"], doc, job["options"])

    paused = store.get(job["id"])
    assert paused is not None and paused["status"] == "error"
    vols_cp = (paused.get("checkpoint") or {}).get("volumes") or {}
    assert len(vols_cp.get("dossiers") or []) == 1
    assert "分卷无损剖析" in summarize_checkpoint(paused)["summary"]

    # 第二跑：断点续跑，应跳过第 1 卷，仅扫描剩余卷，并触发逐阶 retrieve_verbatim_evidence 回查 100% 原文
    cli_resume = _StatefulSessionFakeClient(provider_name="agy_cli")
    monkeypatch.setattr(pipeline_mod, "make_client", lambda model, prov: cli_resume)
    run_job(job["id"], doc, job["options"], resume=True)
    done = store.get(job["id"])
    assert done is not None and done["status"] == "done", done.get("error") if done else "missing"

    fid = done["fidelity"]
    assert fid["document_mode"] == "volume_lossless_verify"
    assert fid["lossless"] is False
    assert fid["quasi_lossless"] is True
    assert fid["volumes_count"] >= 2
    assert fid["verified_spans"] >= 1
    # 断点续跑跳过第 1 卷，所以本次卷扫描次数 = 总卷数 - 1
    assert cli_resume.vol_calls == fid["volumes_count"] - 1

    # 验证各阶确实触发了 agentic 原文回查并注入了 <verbatim_evidence>
    all_calls = cli_resume.session_tool_calls + cli_resume.stateless_tool_calls
    ret_calls = [c for c in all_calls if c["tool_name"] == "retrieve_verbatim_evidence"]
    assert len(ret_calls) >= 1
    order_calls_with_verbatim = [
        c for c in all_calls
        if c["tool_name"].startswith("order_") and "<verbatim_evidence" in c["prompt"]
    ]
    assert len(order_calls_with_verbatim) >= 1

    # 验证 Markdown 与 Word 导出正确呈现准无损、分卷数与原文回查段数
    md = report_md.job_to_markdown(done)
    assert "准无损·分卷+原文回查" in md
    assert "回查原文" in md
    docx_bytes = export_docx.job_to_docx(done)
    with zipfile.ZipFile(io.BytesIO(docx_bytes)) as zf:
        doc_xml = zf.read("word/document.xml").decode("utf-8")
    assert "准无损·分卷+原文回查" in doc_xml
    assert "回查原文" in doc_xml

    # 第三跑：同原文新建另一任务，应 100% 命中磁盘分卷缓存（0 次 repeat volume_five_order_audit！）
    job2, doc2 = _create_job("超窗巨著-复用缓存", text, provider="agy_cli", model="gemini-4-pro")
    cli_cached = _StatefulSessionFakeClient(provider_name="agy_cli")
    monkeypatch.setattr(pipeline_mod, "make_client", lambda model, prov: cli_cached)
    run_job(job2["id"], doc2, job2["options"])
    done2 = store.get(job2["id"])
    assert done2 is not None and done2["status"] == "done"
    assert cli_cached.vol_calls == 0
    assert done2["fidelity"]["document_mode"] == "volume_lossless_verify"


# ---------------------------------------------------------------- 4. 第一层改写准入：Token 感知区分英文长论文与书籍
def test_tier1_rewrite_token_aware_eligibility():
    en_sample = (
        "This paper investigates dynamic hedging errors and market microstructure feedback loops under discrete "
        "rebalancing. Using high-frequency limit order book data from 2018 to 2024, we derive closed-form bounds "
        "for gamma-induced price impact and evaluate empirical falsifiers across equity index derivatives. "
    ) * 10
    # 200,000 字符英文长篇学术论文（约 ~54k tokens < 115k token 上限）应允许深度改写
    en_paper_job = {
        "status": "done",
        "synthesis": {"one_sentence": "ok"},
        "document": {"media_type": "pdf", "char_count": 200_000, "excerpt": en_sample},
        "orders": {"0": {"current": {"medium": "学术论文", "genres": [{"genre": "学术研究论文"}]}}},
    }
    el_en = rewrite.check_rewrite_eligibility(en_paper_job, has_source=True)
    assert el_en["eligible"] is True

    # 90,000 字符中文书籍（~85k tokens）以及 EPUB 仍严格拒绝改写
    zh_sample = "本书从哲学史与制度演化两个维度系统梳理现代社会信任机制的兴衰脉络，共分十二章探讨契约与共同体。" * 10
    zh_book_job = {
        "status": "done",
        "synthesis": {"one_sentence": "ok"},
        "document": {"media_type": "docx", "char_count": 90_000, "excerpt": zh_sample},
        "orders": {"0": {"current": {"medium": "书籍", "genres": [{"genre": "专著"}]}}},
    }
    assert rewrite.check_rewrite_eligibility(zh_book_job, has_source=True)["eligible"] is False

    epub_job = copy.deepcopy(en_paper_job)
    epub_job["document"]["media_type"] = "epub"
    assert rewrite.check_rewrite_eligibility(epub_job, has_source=True)["eligible"] is False


# ---------------------------------------------------------------- 5. 第二层改写端到端：单模型 + 跨模型超窗分卷地图 + 逐章 100% 原文回查
def test_tier2_super_window_single_and_compare_rewrite_with_verbatim_retrieval(
    isolated_store: Path, monkeypatch: pytest.MonkeyPatch,
):
    text = _make_structured_multivolume_text()
    # 收紧直读 Token 上限至 2,200，触发改写的第二层「超窗分卷地图 + 逐章原文回查」模式
    monkeypatch.setattr(settings, "max_direct_tokens", 2_200)
    monkeypatch.setattr(settings, "cli_call_cooldown", 0)

    def _make_done_job(model_name: str, with_vol_dossiers: bool = False) -> str:
        j, d = _create_job("超长篇衍生品与反身风控专论", text, media_type="pdf", source="paper.pdf",
                           provider="fake", model=model_name)
        run_job(j["id"], d, j["options"])
        if with_vol_dossiers:
            def _attach(rec: dict) -> None:
                rec.setdefault("checkpoint", {})["volumes"] = {
                    "total_volumes": 2,
                    "dossiers": {
                        "1": '<volume index="1" title="第 1 卷" spans="S001–S003"><summary>覆盖 Delta 对冲与隐含波动率偏斜</summary></volume>',
                        "2": '<volume index="2" title="第 2 卷" spans="S004–S006"><summary>覆盖 Pin risk 与反身性三阶护栏</summary></volume>',
                    },
                }
            store.mutate(j["id"], _attach)
        return j["id"]

    j1 = _make_done_job("model-alpha", with_vol_dossiers=True)
    j2 = _make_done_job("model-beta", with_vol_dossiers=False)

    # ---- A) 单模型超窗改写
    rec_single = _RecordingFakeClient(model="writer-single-v1")
    monkeypatch.setattr(rewrite, "make_client", lambda model, provider: rec_single)

    rewrite.run_job_rewrite(j1, provider="fake", model="writer-single-v1", focus="强化尾部风控机制")
    done_j1 = store.get(j1)
    assert done_j1 is not None
    rw1 = done_j1["rewrite"]
    assert rw1["status"] == "done", rw1.get("error")
    fid1 = rw1["fidelity"]
    assert fid1["context_mode"] == "super_window_retrieval"
    assert fid1["lossless"] is False
    assert fid1["quasi_lossless"] is True
    assert fid1["verified_spans"] >= 1
    assert fid1["reused_volume_dossiers"] == 2

    # 校验阶段一收到 <document_source_map> 且复用了分卷档案
    bp_calls = [c for c in rec_single.calls if c["tool_name"] == rewrite.BLUEPRINT_TOOL_NAME]
    assert len(bp_calls) == 1
    assert "<document_source_map" in bp_calls[0]["document"]
    assert '<volume_dossiers reused="true"' in bp_calls[0]["document"]

    # 校验阶段二每一章都收到专属的 <chapter_verbatim_sources> 原始核验正文
    ch_calls = [c for c in rec_single.calls if c["tool_name"] == rewrite.CHAPTER_TOOL_NAME]
    assert len(ch_calls) >= 3
    for cc in ch_calls:
        assert "<chapter_verbatim_sources" in cc["prompt"]
        assert '<span id="S' in cc["prompt"]

    # 校验导出（MD / JSON / Word）完整保留改写保真元数据
    md1 = rewrite.rewrite_to_markdown(rw1, orig_title="超长篇衍生品与反身风控专论")
    assert "超窗分卷地图 + 逐章原文回查" in md1
    assert "逐章回查原文" in md1
    payload1, ver1, total1 = rewrite.rewrite_export_payload(rw1, orig_title="超长篇衍生品与反身风控专论", job_id=j1)
    assert ver1 == 1 and total1 == 1 and payload1 is not None
    assert payload1["fidelity"]["context_mode"] == "super_window_retrieval"
    docx1 = export_docx.rewrite_to_docx(rw1, orig_title="超长篇衍生品与反身风控专论")
    with zipfile.ZipFile(io.BytesIO(docx1)) as zf:
        xml1 = zf.read("word/document.xml").decode("utf-8")
    assert "超窗分卷地图 + 逐章原文回查" in xml1

    # 生成 v2 后删除 v2，验证晋升回 v1 时 v1 的 fidelity 完整保留
    rec_single_v2 = _RecordingFakeClient(model="writer-single-v2")
    monkeypatch.setattr(rewrite, "make_client", lambda model, provider: rec_single_v2)
    store.prepare_job_rewrite(j1, provider="fake", model="writer-single-v2", language="中文", focus="第二版")
    rewrite.run_job_rewrite(j1, provider="fake", model="writer-single-v2", focus="第二版")
    vers_before = rewrite.rewrite_versions(store.get(j1)["rewrite"])
    assert len(vers_before) == 2
    assert vers_before[0]["fidelity"]["reused_volume_dossiers"] == 2
    res_del, err_del, code_del = store.delete_job_rewrite(j1, version=2)
    assert code_del == 200 and not err_del and res_del is not None
    rw_after_del = store.get(j1)["rewrite"]
    assert rw_after_del["version"] == 1
    assert rw_after_del["fidelity"]["context_mode"] == "super_window_retrieval"
    assert rw_after_del["fidelity"]["reused_volume_dossiers"] == 2

    # ---- B) 跨模型对比超窗改写
    cmp_key = store.compare_key([j1, j2])
    store.prepare_compare_rewrite(
        cmp_key, job_ids=[j1, j2], doc_hash_val=done_j1["document"]["doc_hash"],
        title="跨模型超窗测试", provider="fake", model="writer-cmp-v1", language="中文",
    )
    rec_cmp = _RecordingFakeClient(model="writer-cmp-v1")
    monkeypatch.setattr(rewrite, "make_client", lambda model, provider: rec_cmp)
    rewrite.run_compare_rewrite(cmp_key, [j1, j2], provider="fake", model="writer-cmp-v1", focus="熔铸两模型分歧")

    cmp_rw = store.get_compare_rewrite(cmp_key)
    assert cmp_rw is not None and cmp_rw["status"] == "done", cmp_rw.get("error") if cmp_rw else "missing"
    cfid = cmp_rw["fidelity"]
    assert cfid["context_mode"] == "super_window_retrieval"
    assert cfid["quasi_lossless"] is True
    assert cfid["verified_spans"] >= 1
    assert cfid["reused_volume_dossiers"] == 2
    cmp_ch_calls = [c for c in rec_cmp.calls if c["tool_name"] == rewrite.CHAPTER_TOOL_NAME]
    assert len(cmp_ch_calls) >= 3
    assert all("<chapter_verbatim_sources" in c["prompt"] for c in cmp_ch_calls)


def test_tier1_and_tier2_stateful_session_rewrite(isolated_store: Path, monkeypatch: pytest.MonkeyPatch):
    """验证无损持久会话（agy_cli）在深度改写中的双层路由：Token 预算内走全量无损会话，超窗自动切分卷地图+逐章原文回查。"""
    text = _make_structured_multivolume_text()
    monkeypatch.setattr(settings, "agy_session_mode", True)
    monkeypatch.setattr(settings, "cli_call_cooldown", 0)

    j, d = _create_job("长篇衍生品风控论文", text, media_type="pdf", source="paper.pdf", provider="fake", model="m1")
    run_job(j["id"], d, j["options"])

    # 1) Token 预算内（默认 550k tokens）→ 第一层全量无损持久会话
    cli_lossless = _StatefulSessionFakeClient(provider_name="agy_cli", model="gemini-4-pro")
    monkeypatch.setattr(rewrite, "make_client", lambda model, provider: cli_lossless)
    rewrite.run_job_rewrite(j["id"], provider="agy_cli", model="gemini-4-pro")
    rw_ok = store.get(j["id"])["rewrite"]
    assert rw_ok["status"] == "done", rw_ok.get("error")
    assert rw_ok["fidelity"]["context_mode"] == "full_session"
    assert rw_ok["fidelity"]["lossless"] is True
    assert len(cli_lossless.ingest_calls) == 1
    assert cli_lossless.ingest_calls[0]["chars"] == len(text)
    assert len(cli_lossless.session_tool_calls) >= 5  # blueprint + chapters + review

    # 2) 收紧单窗 Token 上限至 2,200 → 第二层超窗分卷地图 + 逐章 100% 原文回查
    monkeypatch.setattr(settings, "agy_session_max_tokens", 2_200)
    cli_super = _StatefulSessionFakeClient(provider_name="agy_cli", model="gemini-4-pro")
    monkeypatch.setattr(rewrite, "make_client", lambda model, provider: cli_super)
    store.prepare_job_rewrite(j["id"], provider="agy_cli", model="gemini-4-pro", language="中文", focus="超窗回查版")
    rewrite.run_job_rewrite(j["id"], provider="agy_cli", model="gemini-4-pro", focus="超窗回查版")
    rw_sw = store.get(j["id"])["rewrite"]
    assert rw_sw["status"] == "done", rw_sw.get("error")
    assert rw_sw["fidelity"]["context_mode"] == "super_window_retrieval"
    assert rw_sw["fidelity"]["quasi_lossless"] is True
    assert rw_sw["fidelity"]["verified_spans"] >= 1
    assert len(cli_super.ingest_calls) == 0  # 未尝试把超窗全文硬塞进单会话
    ch_stateless = [c for c in cli_super.stateless_tool_calls if c["tool_name"] == rewrite.CHAPTER_TOOL_NAME]
    assert len(ch_stateless) >= 3
    assert all("<chapter_verbatim_sources" in c["prompt"] for c in ch_stateless)


# ---------------------------------------------------------------- 6. Gemini 4 Carbon 中断根因与自愈回归测试
def test_carbon_error_classification_and_no_retry_amplification():
    """验证 carbon中断代码.md 中的真实报错被准确归类为 server_error（不再是 unknown），且不触发 3 倍盲目重试放大。"""
    from app import cli_llm, health

    raw_carbon_err = (
        'Antigravity CLI 调用失败（退出码 3）。输出：agent executor error: generating and executing: '
        'A response attempt was discarded due to an unspecified provider stop reason\n'
        'Output retries exhausted after 4 attempts | AGY_ERROR: '
        '{"short_error":"agent executor error: generating and executing: A response attempt was discarded due to '
        'an unspecified provider stop reason\\nOutput retries exhausted after 4 attempts","status":"UNKNOWN",'
        '"error_code":2,"code_kind":"grpc","retryable":false,"error_id":"e2c7aadb-1538-45b4-84ea-f9deba243a0b-33"}'
    )
    assert health.classify(raw_carbon_err) == "server_error"
    hint = cli_llm.failure_hint(raw_carbon_err)
    assert "Carbon" in hint or "分卷无损" in hint
    assert cli_llm._is_provider_discarded_error(raw_carbon_err) is True
    assert cli_llm._is_non_retryable_exhausted_error(raw_carbon_err) is True

    # 版权安全过滤误杀也应准确归类为 blocked
    copyright_err = (
        "agent executor error: generating and executing: A response attempt was blocked by content safety filters: "
        "The generated content was filtered because it may contain material that resembles existing copyrighted works."
    )
    assert health.classify(copyright_err) == "blocked"


def test_agy_ingest_prompt_has_no_json_contradiction_and_recovers_partial_batch_progress(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
):
    """验证 agy 灌书轮：
    1) 彻底消除 NO_TOOLS_TOP/NO_TOOLS_NOTE 的“直接输出 JSON”与“仅回复 OK”自相矛盾；
    2) 批内第 3/3 轮遭遇 Carbon unspecified provider stop reason 时，仍立即回调保存前 2 段已提交进度（绝不重复灌入）；
    3) 对 Output retries exhausted 不触发 3 倍 Python 级重复重试放大。
    """
    import json as _json
    import stat
    from app import cli_llm

    log_file = tmp_path / "agy_calls.jsonl"
    fake_agy = tmp_path / "fake-agy"
    fake_agy.write_text(
        "#!/usr/bin/env python3\n"
        "import json, sys\n"
        f"log_path = {str(log_file)!r}\n"
        "stdin_lines = [ln for ln in sys.stdin.read().splitlines() if ln.strip()]\n"
        "msgs = [json.loads(ln)['message']['content'] for ln in stdin_lines]\n"
        "with open(log_path, 'a', encoding='utf-8') as f:\n"
        "    f.write(json.dumps({'args': sys.argv[1:], 'msgs': msgs}, ensure_ascii=False) + '\\n')\n"
        "cid = 'conv-carbon-partial-1'\n"
        "print(json.dumps({'event': 'init', 'init': {'conversation_id': cid}}))\n"
        "# 前两轮成功，第 3 轮复现 carbon中断代码.md 的真实报错\n"
        "for i in range(min(2, len(msgs))):\n"
        "    print(json.dumps({'event': 'result', 'result': {'conversation_id': cid, 'status': 'SUCCESS', 'response': 'OK'}}))\n"
        "err = 'agent executor error: generating and executing: A response attempt was discarded due to an unspecified provider stop reason\\nOutput retries exhausted after 4 attempts'\n"
        "print(json.dumps({'event': 'result', 'result': {'conversation_id': cid, 'status': 'ERROR', 'error': err}}))\n"
        "print('AGY_ERROR: ' + json.dumps({'short_error': err, 'status': 'UNKNOWN', 'error_code': 2, 'code_kind': 'grpc', 'retryable': False}), file=sys.stderr)\n"
        "sys.exit(3)\n",
        encoding="utf-8",
    )
    fake_agy.chmod(fake_agy.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setattr(settings, "agy_cli_path", str(fake_agy))
    monkeypatch.setattr(settings, "cli_timeout", 60)

    cli = cli_llm.AgyCLIClient(model="gemini-4-carbon-high")
    saved_progress: list[tuple[str, int]] = []
    with pytest.raises(cli_llm.ProviderDiscardedError) as ei:
        cli.ingest_session_segments(
            system="系统提示",
            doc_title="人类简史",
            doc_header='<document title="人类简史">\n',
            segments=["第一段内容" * 50, "第二段内容" * 50, "第三段内容" * 50],
            start_index=0,
            conversation_id="",
            batch_size=3,
            on_batch_done=lambda cid, done_idx: saved_progress.append((cid, done_idx)),
        )

    assert ei.value.kind == "server_error"
    assert getattr(ei.value, "completed_turns", 0) == 2
    # 批内前 2 段已立即落盘断点
    assert saved_progress == [("conv-carbon-partial-1", 2)]

    # 仅调用 1 次（绝不因 server_error 对已耗尽重试的 Carbon 盲目放大 3 倍重试）
    calls = [_json.loads(ln) for ln in log_file.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(calls) == 1
    for m in calls[0]["msgs"]:
        assert "直接输出 JSON 文本" not in m
        assert "输出一个完整的 JSON 对象" not in m
        assert "仅回复 OK" in m


def test_carbon_session_recovery_rebuild_volume_fallback_and_dirty_guard(
    isolated_store: Path, monkeypatch: pytest.MonkeyPatch,
):
    """端到端验证 Gemini 4 Carbon 灌书与改写自愈全路径：
    1) Carbon 模型自动使用 batch_size=1 逐段原子灌入；
    2) 续跑遇到已损坏的旧会话（模拟 950b6cf3…）→ 自动抛弃旧会话重建干净会话并成功完成；
    3) 全新会话仍遭遇上游 Carbon 长上下文连续丢弃 → 自动平滑切入第二层「分卷无损 + 原文回查」成功完稿；
    4) 超时标记 dirty=True → 下次续跑绝不向脏会话重复灌入；
    5) 深度改写单会话遭遇 ProviderDiscardedError → 自动切入超窗逐章原文回查模式完稿。
    """
    from app.cli_llm import ProviderDiscardedError, SessionCorruptedError

    text = _make_structured_multivolume_text() + "\n\n" + _make_structured_multivolume_text()
    monkeypatch.setattr(settings, "agy_session_mode", True)
    monkeypatch.setattr(settings, "ultra_long_mode", "auto")
    monkeypatch.setattr(settings, "evidence_retrieval", True)
    monkeypatch.setattr(settings, "cli_call_cooldown", 0)

    class _CarbonSimClient(_StatefulSessionFakeClient):
        def __init__(self, *, mode: str) -> None:
            super().__init__(provider_name="agy_cli", model="gemini-4-carbon-high")
            self.mode = mode
            self.seen_batch_sizes: list[int] = []
            self.seen_resumes: list[str] = []

        def split_document_segments(self, t: str, *, system: str = "") -> list[str]:
            # 让 ~3 万字符测试文本切出 4 段，充分覆盖多段灌书与分卷场景
            step = max(3_500, len(t) // 4 + 1)
            return [t[i : i + step] for i in range(0, max(1, len(t)), step)]

        def ingest_session_segments(
            self, *, system: str, doc_title: str, doc_header: str, segments: list[str],
            start_index: int = 0, conversation_id: str = "", batch_size: int = 3,
            on_batch_done=None, **kwargs,
        ) -> str:
            self.seen_batch_sizes.append(batch_size)
            self.seen_resumes.append(conversation_id)
            if self.mode == "poisoned_old_cid" and conversation_id == "950b6cf3-poisoned":
                raise SessionCorruptedError(
                    "unspecified provider stop reason / Output retries exhausted after 4 attempts",
                    kind="server_error",
                )
            if self.mode == "always_discard_full_book" and len(segments) >= 3:
                raise ProviderDiscardedError(
                    "unspecified provider stop reason / Output retries exhausted after 4 attempts",
                    kind="server_error",
                )
            if self.mode == "timeout_once":
                self.mode = "ok"
                exc = LLMError("timeout during ingest", kind="timeout")
                exc.session_ambiguous = True  # type: ignore[attr-defined]
                if callable(on_batch_done):
                    on_batch_done("conv-timedout-1", 1)
                raise exc
            return super().ingest_session_segments(
                system=system, doc_title=doc_title, doc_header=doc_header, segments=segments,
                start_index=start_index, conversation_id=conversation_id, batch_size=batch_size,
                on_batch_done=on_batch_done, **kwargs,
            )

    # --- 场景 1：旧会话 950b6cf3-poisoned 损坏 → 自动抛弃重建干净会话，batch_size=1，100% 无损完成
    j1, d1 = _create_job("人类简史-损坏会话自愈", text, provider="agy_cli", model="gemini-4-carbon-high")
    cli1 = _CarbonSimClient(mode="poisoned_old_cid")
    segs1 = cli1.split_document_segments(text)
    store.mutate(j1["id"], lambda r: r.setdefault("checkpoint", {}).update({
        "session": {
            "mode": "agy_stream", "provider": "agy_cli", "model": "gemini-4-carbon-high",
            "total_segments": len(segs1), "ingested_segments": 2,
            "conversation_id": "950b6cf3-poisoned", "synced_orders": {}, "done": False,
        }
    }))
    monkeypatch.setattr(pipeline_mod, "make_client", lambda m, p: cli1)
    run_job(j1["id"], d1, j1["options"], resume=True)
    out1 = store.get(j1["id"])
    assert out1 is not None and out1["status"] == "done", out1.get("error") if out1 else "missing"
    assert cli1.seen_batch_sizes and all(bs == 1 for bs in cli1.seen_batch_sizes)
    assert cli1.seen_resumes == ["950b6cf3-poisoned", ""]
    assert out1["fidelity"]["document_mode"] == "full_session"
    assert out1["fidelity"]["lossless"] is True

    # --- 场景 2：Carbon 在全新单会话仍持续丢弃响应 → 自动切换第二层「分卷无损 + 原文回查」成功完稿
    j2, d2 = _create_job("人类简史-自动分卷降级", text, provider="agy_cli", model="gemini-4-carbon-high")
    cli2 = _CarbonSimClient(mode="always_discard_full_book")
    monkeypatch.setattr(pipeline_mod, "make_client", lambda m, p: cli2)
    run_job(j2["id"], d2, j2["options"])
    out2 = store.get(j2["id"])
    assert out2 is not None and out2["status"] == "done", out2.get("error") if out2 else "missing"
    assert out2["fidelity"]["document_mode"] == "volume_lossless_verify"
    assert out2["fidelity"]["quasi_lossless"] is True
    assert out2["fidelity"]["volumes_count"] >= 2
    assert out2["fidelity"]["verified_spans"] >= 1

    # --- 场景 3：超时标记 dirty=True（ultra_long_mode=digest 时不自动分卷，而是暂停保存 dirty 标志，续跑新建干净会话绝不重复灌入）
    monkeypatch.setattr(settings, "ultra_long_mode", "digest")
    j3, d3 = _create_job("人类简史-脏会话防护", text, provider="agy_cli", model="gemini-4-carbon-high")
    cli3 = _CarbonSimClient(mode="timeout_once")
    monkeypatch.setattr(pipeline_mod, "make_client", lambda m, p: cli3)
    run_job(j3["id"], d3, j3["options"])
    paused3 = store.get(j3["id"])
    assert paused3 is not None and paused3["status"] == "error"
    assert paused3["checkpoint"]["session"]["dirty"] is True
    # 续跑：因为 dirty=True，绝不传回旧的 conv-timedout-1，而是以 conversation_id="" 新建干净会话
    cli3.seen_resumes.clear()
    run_job(j3["id"], d3, j3["options"], resume=True)
    out3 = store.get(j3["id"])
    assert out3 is not None and out3["status"] == "done", out3.get("error") if out3 else "missing"
    assert cli3.seen_resumes == [""]

    # --- 场景 4：深度改写单会话遭遇 ProviderDiscardedError → 自动切换超窗逐章原文回查完稿
    monkeypatch.setattr(settings, "ultra_long_mode", "auto")
    cli_rw = _CarbonSimClient(mode="always_discard_full_book")
    monkeypatch.setattr(rewrite, "make_client", lambda m, p: cli_rw)
    store.prepare_job_rewrite(j1["id"], provider="agy_cli", model="gemini-4-carbon-high", language="中文")
    rewrite.run_job_rewrite(j1["id"], provider="agy_cli", model="gemini-4-carbon-high")
    rw_done = store.get(j1["id"])["rewrite"]
    assert rw_done["status"] == "done", rw_done.get("error")
    assert rw_done["fidelity"]["context_mode"] == "super_window_retrieval"
    assert rw_done["fidelity"]["quasi_lossless"] is True
    assert rw_done["fidelity"]["verified_spans"] >= 1
