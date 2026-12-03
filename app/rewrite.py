"""论文级五阶反身升维改写引擎（单模型改写 + 多模型对比辩证改写）。

设计哲学：
- 只服务论文/文章/评论/报告/政策文件等非书籍文本；书籍、教材、小说/叙事、诗歌/戏剧、EPUB 或超长书稿自动排除，不提供改写。
- 不是表面文字润色或缩写，而是以「不变量上移（Aufhebung / 扬弃式升维）」为骨：
  将一至四阶审计揭示的论证裂缝、动态反馈盲区、学习护栏缺失、隐含目标函数与框架局限转化为新版论文的观念结构。
- 六条硬性认识论约束：零伪造事实/数据/引文、逐条正面回应审计批判、跳出原文框架实现认知跃迁、
  内嵌三阶可检验性与护栏、改写稿自身接受四阶反身审视、完整论文级成文品质。
"""
from __future__ import annotations

import json
import re
from typing import Any

from .config import settings
from .ingest import truncate_utf8, utf8_len
from .library import doc_hash
from .llm import Cancelled, LLMError, make_client
from .orders import ORDER_BY_LEVEL, A, O, S
from .report_md import compute_compare_findings
from .store import now as store_now, store

# 明确排除的书籍/文学媒介（不提供改写）
BOOK_MEDIA = frozenset({"书籍", "教材", "小说/叙事", "诗歌/戏剧"})
STRICT_NON_PAPER_MEDIA = frozenset({"教材", "小说/叙事", "诗歌/戏剧"})
NON_PAPER_ADLER = frozenset({"想象文学"})
BOOK_MEDIA_TYPES = frozenset({"epub"})
# 非 EPUB、非文学且篇幅在论文上限内的以下格式，避免因零阶将带分章结构的长论文标成「书籍」而误杀
PAPER_OVERRIDE_MEDIA_TYPES = frozenset({"docx", "markdown", "md", "pdf"})
BOOK_PDF_MAX_PAGES = 80
PAPER_PDF_MAX_PAGES = 100
MAX_REWRITE_VERSIONS = 20

REWRITE_TOOL_NAME = "reflexive_rewrite"
REWRITE_TOOL_DESC = (
    "基于原文与五阶反身审计结果（或多模型对比审计结果），按照六条认识论约束与不变量上移观念结构，"
    "输出一篇超越原文框架、逻辑严密、具备自我反身性的深度重构论文。"
)

REWRITE_SCHEMA = O({
    "rewritten_title": S("重构后的论文/文章标题：凝练呈现升维后的核心视角与问题重框，而非简单复刻原标题"),
    "rewritten_subtitle": S("副标题（用于点明框架升维路径或核心机制；无则填空字符串）"),
    "abstract": S("重构版学术摘要（200-350 字）：交代原问题局限、框架升维路径、核心新命题、机制与反身结论"),
    "transcendence_thesis": S("超越原文本的核心认知跃迁（3-6 句）：直指本改写稿如何跳出原文默认框架与隐含目标，实现了什么原文未能抵达的认知高度"),
    "conceptual_architecture": O({
        "reframed_question": S("重框后的核心问题：说明相比原文原问题，本稿如何把原本被固定/不可质疑的前提或目标解放为变量"),
        "core_invariants_shifted": A(O({
            "dimension": S("维度（如：目标函数 / 问题边界 / 因果机制 / 概念定义 / 观察者位置）"),
            "original_frame": S("原文中被固定的预设或框架局限"),
            "transcended_frame": S("改写稿升维重构后的上位框架"),
            "cognitive_gain": S("这次不变量上移带来的具体认知增量"),
        }), "不变量上移清单（观念重构核心骨架，3-6 项）"),
        "reconstructed_concepts": A(O({
            "term": S("核心概念"),
            "original_use": S("原文用法及其歧义、滑移或狭隘之处"),
            "reconstructed_definition": S("重构后的精确定义、层次定位与适用边界"),
        }), "重构的核心概念体系（消除一阶歧义并建立高阶分析单元）"),
        "generative_and_learning_backbone": S("嵌入新版论证的二阶动态反馈回路与三阶误差更新/防异化护栏概览"),
    }, desc="观念结构：支撑整篇深度改写稿的理论骨架"),
    "audit_transformations": A(O({
        "source_order": S("来源阶次/视角（如：一阶·证明 / 二阶·生成 / 三阶·学习 / 四阶·反身 / 跨阶张力 / 多模型分歧）"),
        "audit_finding": S("审计揭示的原文本漏洞、盲区、隐含前提、目标偏差或模型分歧"),
        "rewrite_action": S("改写稿采取的具体实质性重构动作（修正前提 / 限定边界 / 引入反馈机制 / 重构目标函数 / 辩证整合）"),
        "where_in_rewrite": S("该重构在改写正文中的具体落脚章节名"),
    }), "审计批判 → 改写重构映射表（逐条追踪核心审计批判如何被实质消化）"),
    "multi_model_reconciliation": A(O({
        "topic": S("跨模型共识或分歧议题"),
        "kind": S("类型", ["跨模型共识", "跨模型分歧"]),
        "models_positions": S("各模型立场概要（标明 A/B/C 或模型名）"),
        "resolution": S("如何回归原文检验并在改写稿中锚定共识或辩证升维化解分歧"),
    }), "多模型共识与分歧的辩证整合（单模型改写时返回空数组）"),
    "sections": A(O({
        "heading": S("章节标题（如：一、问题的重新锚定：从……到……）"),
        "role": S("本节在观念结构中的角色（如：问题重框 / 概念厘清 / 论证重构 / 生成机制 / 学习闭环与检验 / 反身边界与结语）"),
        "content": S("该章节完整、流畅、严谨的学术论文正文（多段成文，段落间用空行分隔；禁止写成提纲或空泛口号，必须具有可独立发表/阅读的思想密度与论证推进）"),
    }), "改写后的完整深度重构论文正文（建议 5-8 个逻辑递进的完整章节，每章充实展开）"),
    "falsifiability_and_open_frontiers": A(O({
        "proposition": S("改写稿提出的关键新命题、机制假设或规范重构"),
        "empirical_status": S("证据状态（必须诚实标注，严禁冒充原文实证）", ["原文已有证据支撑", "基于原文的理论推演", "待实证检验命题"]),
        "falsifier": S("什么观测信号、经验反例或实验结果将推翻或迫使修订该命题"),
    }), "改写稿自身的可检验性与推演边界"),
    "reflexive_self_critique": O({
        "new_presuppositions": A(S(), "本次升维改写自身引入的新前提、新价值预设或新隐含目标"),
        "new_blindspots": A(S(), "本改写框架可能遮蔽的新盲区、边缘利益相关者或时间/空间尺度"),
        "observer_position": S("改写者（分析引擎）自身的观察者位置、时代/知识边界与述行性风险说明"),
        "unresolved_tensions": A(S(), "无法在本文内闭合、必须交还学术共同体或公共讨论继续检验的开放张力"),
    }, desc="对本次深度改写稿自身的四阶反身审视"),
    "epistemic_constraints_check": S("认识论约束自检：明确确认未编造任何原文之外的事实/数据/引文，并说明原文哪些成立的内核被保留并重新锚定"),
})


REWRITE_SYSTEM_PRIMER = """\
你是“五阶反身阅读器”的深度学术重构引擎。你的任务不是对原文做文字润色、同义替换或内容摘要，
而是基于原文与已完成的多阶反身审计报告（零阶体裁、一阶证明、二阶生成、三阶学习、四阶反身及跨阶综合），
对原文进行**扬弃式升维重构（Aufhebung / Reflexive Transcendence Rewrite）**，写出一篇结构完整、
论证严密、具备超越性认知高度与自我反身意识的深度改写论文。

【核心哲学：不变量上移式重构】
- 高阶不取消低阶，而是重新定位低阶：保留原文真正成立的经验洞察与有效局部论证，但将其重新锚定在更高阶的
  概念坐标与边界条件之中；公开拆解并超越原文未经审视的隐含前提、单向线性因果与默认目标函数。
- 绝不停留在原文的语言平面和问题框架内“修修补补”，而是把审计报告中发现的论证裂缝、被遮蔽的反馈回路、
  缺失的误差修正机制、以及四阶揭示的定义权与观察者效应，铸造为新版论文的内在骨骼。

【六条硬性约束条件（必须全部严格遵守）】
1. 零伪造事实、数据与引文（绝对红线）：
   严禁编造原文中不存在的实验数据、统计数字、具体文献引用、案例细节或历史事件。
   凡沿用原文证据处必须忠实于原文；凡基于审计提出的理论推演、反例设想、机制补全或检验方案，
   必须在正文措辞与 falsifiability_and_open_frontiers 中诚实标明为“基于原文的理论推演”或“待实证检验命题”。
2. 逐条正面回应核心审计批判（审计可追溯性）：
   一阶 Adler 四种批评（知识不足/错误/逻辑断裂/不完整）、二阶反馈盲区与非预期后果、三阶学习风险与缺口、
   四阶隐含目标批判/利益相关者缺席/观察者效应/框架盲区，均须在改写正文和 audit_transformations 中给出实质性回应，
   不得回避、轻描淡写或空喊口号。
3. 真正的观念升维与问题重框（超越原文）：
   必须完成清晰的问题重框（reframed_question）与不变量上移（core_invariants_shifted）：
   揭示原问题为何受制于特定的目标函数或观察者位置，构建更高阶的分析框架，使原论文的争论成为新框架下的特例或阶段性切片。
4. 内嵌动态机制与可修正闭环（二阶+三阶内化）：
   新版论证不得退回静态断言，必须内嵌清晰的状态—规则—反馈回路（注明时滞与潜在抵消效应），
   并交代可观测反馈信号、误差触发的规则更新机制，以及防止指标异化（如古德哈特定律）与过拟合的护栏。
5. 改写稿自身的四阶反身闭环（自我批判）：
   不把改写稿包装为“终极真理”。在正文结语与 reflexive_self_critique 中坦诚剖析本次升维引入的新预设、
   新盲区、改写者的观察者位置，以及必须交还学术共同体/公共讨论的未闭合张力。
6. 完整论文级成文品质（拒绝提纲与水话）：
   sections 中的每一章 content 必须写成连贯、精炼、思想密度极高的完整学术散文/论文正文（多段展开，段间空行），
   具有清晰的论证推进、概念张力与问题意识，可直接作为高水准重构论文独立阅读；禁止写成碎片化要点列表或套话堆砌。

【输出语言】{language}（专有名词可附原文）。
严格按工具/JSON Schema 返回完整结构化结果，所有字段务必详实、具体、有穿透力。
"""


# ---------------------------------------------------------------- 论文 vs 书籍准入判定
def _allow_mislabeled_book_paper(media_type: str, char_count: int, pages: int) -> bool:
    """非 EPUB、非文学且篇幅在论文上限内的 docx/markdown/pdf，允许放行（避免带章节结构的长论文被零阶误标为书籍）。"""
    return (
        media_type in PAPER_OVERRIDE_MEDIA_TYPES
        and 0 < char_count <= int(settings.rewrite_max_chars)
        and pages <= BOOK_PDF_MAX_PAGES
    )


def check_rewrite_eligibility(job: dict | None, *, has_source: bool | None = None) -> dict:
    """判定单条剖析记录是否适合「深度改写」（仅针对论文/文章等，书籍/教材/文学/EPUB/超长书稿自动排除）。"""
    if not isinstance(job, dict):
        return {"eligible": False, "is_book": False, "reason": "记录不存在。"}
    doc = job.get("document") or {}
    o0 = ((job.get("orders") or {}).get("0") or {}).get("current") or {}
    medium = str(o0.get("medium") or "").strip()
    adler_kind = str(o0.get("adler_kind") or "").strip()
    media_type = str(doc.get("media_type") or "").strip().lower()
    char_count = int(doc.get("char_count") or 0)
    pages = int((doc.get("meta") or {}).get("pages") or 0)

    # 1. 先判定是否为书籍 / 文学体裁（即便未完成，也标记 is_book 以便 UI 干净隐藏）
    if media_type in BOOK_MEDIA_TYPES:
        return {"eligible": False, "is_book": True, "reason": "EPUB 属于电子书媒介，改写功能仅面向论文与论证性文章，书籍无需改写。"}
    if adler_kind in NON_PAPER_ADLER:
        return {"eligible": False, "is_book": True, "reason": "该文本属于「想象文学」，改写功能仅面向论文与论证性文章。"}
    if medium in STRICT_NON_PAPER_MEDIA:
        return {"eligible": False, "is_book": True, "reason": f"该文本被识别为「{medium}」（非论文/文章类），无需提供改写。"}
    char_limit = max(int(settings.rewrite_max_chars), 120_000) if medium == "学术论文" else int(settings.rewrite_max_chars)
    if char_count > char_limit:
        return {
            "eligible": False,
            "is_book": True,
            "reason": f"原文篇幅达 {char_count:,} 字符（超过论文改写上限 {char_limit:,} 字符，属于书籍/专著体量），无需提供改写。",
        }
    page_limit = PAPER_PDF_MAX_PAGES if medium == "学术论文" else BOOK_PDF_MAX_PAGES
    if pages > page_limit:
        return {
            "eligible": False,
            "is_book": True,
            "reason": f"PDF 共 {pages} 页（超过论文页数阈值 {page_limit} 页，属于书籍体量），无需提供改写。",
        }
    if medium == "书籍" and not _allow_mislabeled_book_paper(media_type, char_count, pages):
        return {"eligible": False, "is_book": True, "reason": "该文本被识别为「书籍」（非论文/文章类），无需提供改写。"}

    # 2. 任务完成度与原文可用性检查
    if job.get("example"):
        return {"eligible": False, "is_book": False, "reason": "内置只读示例不可直接改写（可导入副本后改写）。"}
    if job.get("status") != "done" or not job.get("synthesis"):
        return {"eligible": False, "is_book": False, "reason": "剖析尚未全部完成，完成后才能基于审计结果进行深度改写。"}
    if has_source is False:
        return {"eligible": False, "is_book": False, "reason": "该记录未保存原文，请先补全原文后再执行深度改写。"}

    return {"eligible": True, "is_book": False, "reason": "", "medium": medium or "论文/文章"}


def check_compare_rewrite_eligibility(jobs: list[dict], *, has_source: bool | None = None) -> dict:
    """判定多模型对比组是否适合「跨模型综合深度改写」。"""
    if not jobs:
        return {"eligible": False, "is_book": False, "reason": "没有可对比的记录。"}
    first_doc = jobs[0].get("document") or {}
    h0 = str(first_doc.get("doc_hash") or "")
    same_doc = bool(h0) and all(str((j.get("document") or {}).get("doc_hash") or "") == h0 for j in jobs)
    if not same_doc:
        return {"eligible": False, "is_book": False, "reason": "所选记录不是同一份原文，不能合并做跨模型改写。"}

    # 检查媒介与长度（硬性书稿信号直接排除；≤8 万字非 EPUB 的 docx/markdown/pdf 不因零阶误标「书籍」而误杀）
    media_type = str(first_doc.get("media_type") or "").strip().lower()
    char_count = int(first_doc.get("char_count") or 0)
    pages = int((first_doc.get("meta") or {}).get("pages") or 0)
    if media_type in BOOK_MEDIA_TYPES:
        return {"eligible": False, "is_book": True, "reason": "EPUB 属于电子书媒介，书籍无需改写。"}

    done_jobs = [j for j in jobs if j.get("status") == "done" and j.get("synthesis")]
    media_votes = [str(((j.get("orders") or {}).get("0") or {}).get("current", {}).get("medium") or "").strip() for j in done_jobs]
    adler_votes = [str(((j.get("orders") or {}).get("0") or {}).get("current", {}).get("adler_kind") or "").strip() for j in done_jobs]
    strict_non_paper_votes = sum(
        1 for m, a in zip(media_votes, adler_votes) if m in STRICT_NON_PAPER_MEDIA or a in NON_PAPER_ADLER
    )
    book_votes = sum(1 for m, a in zip(media_votes, adler_votes) if m in BOOK_MEDIA or a in NON_PAPER_ADLER)
    paper_votes = sum(1 for m in media_votes if m == "学术论文")

    if done_jobs and strict_non_paper_votes * 2 >= len(done_jobs):
        top_non = next((m for m in media_votes if m in STRICT_NON_PAPER_MEDIA), "想象文学")
        return {"eligible": False, "is_book": True, "reason": f"对比模型判定该文本为「{top_non}」（非论文/文章类），无需提供改写。"}

    is_academic_paper = bool(done_jobs) and paper_votes * 2 >= len(done_jobs)
    char_limit = max(int(settings.rewrite_max_chars), 120_000) if is_academic_paper else int(settings.rewrite_max_chars)
    if char_count > char_limit:
        return {
            "eligible": False,
            "is_book": True,
            "reason": f"原文篇幅达 {char_count:,} 字符（超过论文改写上限 {char_limit:,} 字符，属于书籍体量），无需提供改写。",
        }
    page_limit = PAPER_PDF_MAX_PAGES if is_academic_paper else BOOK_PDF_MAX_PAGES
    if pages > page_limit:
        return {
            "eligible": False,
            "is_book": True,
            "reason": f"PDF 共 {pages} 页（超过论文页数阈值 {page_limit} 页，属于书籍体量），无需提供改写。",
        }
    if done_jobs and book_votes * 2 >= len(done_jobs) and not _allow_mislabeled_book_paper(media_type, char_count, pages):
        top_book = next((m for m in media_votes if m in BOOK_MEDIA), "书籍")
        return {"eligible": False, "is_book": True, "reason": f"对比模型判定该文本为「{top_book}」（非论文/文章类），无需提供改写。"}

    if len(done_jobs) < 2:
        return {"eligible": False, "is_book": False, "reason": "至少需要 2 个已完成全部分析的模型才能进行跨模型综合改写。"}
    if has_source is False:
        return {"eligible": False, "is_book": False, "reason": "该组对比记录缺少原文全文，请先补全原文后再改写。"}

    return {"eligible": True, "is_book": False, "reason": "", "done_count": len(done_jobs)}


# ---------------------------------------------------------------- 审计压缩与提示词构建
def _compact_order_for_rewrite(slot: dict | None, level: int, *, lean: bool = False) -> Any:
    if not isinstance(slot, dict):
        return None
    if slot.get("skipped") and not slot.get("current"):
        sk = slot["skipped"]
        return {"status": "原文缺席（严格分阶跳过）", "reason": sk.get("reason") or ""}
    cur = slot.get("current")
    if not isinstance(cur, dict):
        return None
    if not lean:
        # 剔除冗余 revision_notes 空串，保留全部实质思想、论证、批评、反馈、反身与延伸
        return {k: v for k, v in cur.items() if not (k == "revision_notes" and not v)}
    # 紧凑模式（仅用于低字节预算无状态 CLI）：保留核心批判、盲区、机制与结论，裁去冗长引文细节
    keep_keys = {
        0: ("title", "medium", "adler_kind", "subject_domain", "central_question", "thesis", "key_terms", "order_structure", "order_profile"),
        1: ("presence", "summary", "terms", "propositions", "adler_critiques", "tests", "verdict", "gaps", "analyst_extensions"),
        2: ("presence", "summary", "state_variables", "feedback_loops", "unintended_consequences", "leverage_points", "text_model_vs_reconstruction", "gaps", "analyst_extensions"),
        3: ("presence", "summary", "uncertain_elements", "update_rules", "adaptive_policies", "text_self_revision", "learning_risks", "gaps", "analyst_extensions"),
        4: ("presence", "summary", "text_reflexivity", "implicit_objective", "objective_critique", "alternative_objectives",
            "stakeholders", "definitional_power", "observer_effects", "framing_blindspots", "open_questions", "gaps", "analyst_extensions"),
    }.get(level, ())
    return {k: cur[k] for k in keep_keys if k in cur and cur[k] not in ("", [], {}, None)}


def _job_audit_dossier(job: dict, *, lean: bool = False) -> dict:
    opts = job.get("options") or {}
    orders_out = {}
    for lvl in range(5):
        c = _compact_order_for_rewrite((job.get("orders") or {}).get(str(lvl)), lvl, lean=lean)
        if c is not None:
            orders_out[f"order_{lvl}_{ORDER_BY_LEVEL[lvl].key}"] = c
    rounds_brief = []
    for r in (job.get("rounds") or []):
        rounds_brief.append({
            "round": r.get("round"),
            "converged": r.get("converged"),
            "stop_reason": r.get("stop_reason") or "",
            "revised_orders": r.get("revised_orders") or [],
            "directives": [
                {"target_order": d.get("target_order"), "severity": d.get("severity"), "directive": d.get("directive")}
                for d in (r.get("directives") or [])
                if isinstance(d, dict)
            ],
        })
    return {
        "model": f"{opts.get('provider') or ''} / {opts.get('model') or 'default'}".strip(" /"),
        "synthesis": job.get("synthesis") or {},
        "orders": orders_out,
        "reflexive_rounds": rounds_brief,
    }


def _jc(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def build_single_rewrite_prompt(job: dict, *, focus: str = "", byte_budget: int = 0) -> str:
    """构建单模型深度改写任务提示词（必要时自动切换 lean 审计档案，始终保留 100% 完整论文本体）。"""
    dossier = _job_audit_dossier(job, lean=False)
    dossier_str = _jc(dossier)
    if byte_budget > 0 and utf8_len(dossier_str) > byte_budget:
        dossier = _job_audit_dossier(job, lean=True)
        dossier_str = _jc(dossier)
        if utf8_len(dossier_str) > byte_budget:
            dossier_str = truncate_utf8(dossier_str, byte_budget, prefer_boundary=True)

    focus_block = f"\n\n【用户特别指定的改写侧重 / 补充约束】\n{focus.strip()}\n" if (focus or "").strip() else ""
    return (
        "以下是针对上方完整原论文已经完成的【五阶反身剖析与审计结果】（包含零至四阶最终版本、严格分阶在场判定、"
        "Adler 四种批评、二阶生成反馈与三阶学习缺口、四阶隐含目标/利益相关者/观察者效应/框架盲区、反身迭代演化与跨阶综合）：\n\n"
        f"<audit_report>\n{dossier_str}\n</audit_report>"
        f"{focus_block}\n"
        "【任务：基于上述五阶审计结果，对原论文进行深度反身升维改写】\n"
        "请严格遵循系统规范中的六条硬性约束与不变量上移观念结构：\n"
        "1. 不要停留在原文的问题框架和措辞里做修补，必须通过“问题重框”和“不变量上移”，跳出原文默认前提与目标函数，给出超越原文的认知视野；\n"
        "2. 正面消化审计报告中一至四阶的所有核心批判、盲区、张力与分析者延伸：修正逻辑裂缝、限定过度泛化的命题边界、补全被遮蔽的动态反馈与时滞、内嵌可检验性与误差更新护栏、并纳入被边缘化的利益相关者与观察者反身维度；\n"
        "3. 严禁编造原文中不存在的任何数据、实验、统计数字或文献引文——原文有效证据如实保留并重新锚定，新增推演与检验设计须明确标注证据状态；\n"
        "4. 在 sections 中写出结构完整、论述饱满、行文严谨的全新学术论文正文（建议 5-8 章，每章多段完整成文），使读者无需对照原稿即可作为一篇更高阶的深度论文独立研读；\n"
        "5. 在 reflexive_self_critique 中对本改写稿自身做一次诚实的四阶反身审视；单模型改写时 multi_model_reconciliation 返回空数组 []。"
    )


def build_compare_rewrite_prompt(jobs: list[dict], *, findings: dict, focus: str = "", byte_budget: int = 0) -> str:
    """构建多模型对比辩证深度改写提示词：整合所有已完成模型的共识与分歧，回归原文实现超越任一单一模型的综合重构。"""
    letters = "ABCDEFGHIJKL"
    done_jobs = [j for j in jobs if j.get("status") == "done" and j.get("synthesis")]

    def _pack(lean: bool) -> str:
        models_block = []
        for idx, j in enumerate(done_jobs):
            tag = letters[idx] if idx < len(letters) else str(idx + 1)
            models_block.append({"label": f"模型 {tag}", **_job_audit_dossier(j, lean=lean)})
        bundle = {
            "compared_model_count": len(done_jobs),
            "cross_model_consensus": findings.get("agree") or [],
            "cross_model_divergences": findings.get("differ") or [],
            "models": models_block,
        }
        return _jc(bundle)

    dossier_str = _pack(lean=False)
    if byte_budget > 0 and utf8_len(dossier_str) > byte_budget:
        dossier_str = _pack(lean=True)
        if utf8_len(dossier_str) > byte_budget:
            dossier_str = truncate_utf8(dossier_str, byte_budget, prefer_boundary=True)

    focus_block = f"\n\n【用户特别指定的改写侧重 / 补充约束】\n{focus.strip()}\n" if (focus or "").strip() else ""
    return (
        f"以下是 {len(done_jobs)} 个独立模型对上方同一份完整原论文分别完成的【多模型五阶反身对比审计结果】"
        "（含自动提炼的跨模型共识、跨模型分歧以及各模型的零至四阶完整审计与综合）：\n\n"
        f"<multi_model_audit>\n{dossier_str}\n</multi_model_audit>"
        f"{focus_block}\n"
        "【任务：结合全部对比模型的共识与分歧，对原论文进行跨模型辩证升维改写】\n"
        "请严格遵循系统规范中的六条硬性约束、不变量上移观念结构与多模型辩证综合规则：\n"
        "1. 共识锚定：多个模型独立得出的共识判定与共同批评（cross_model_consensus）视为高置信度硬约束，必须在改写稿中全部正面吸收；\n"
        "2. 分歧辩证（绝不做平庸折中或机械拼接）：针对跨模型分歧（cross_model_divergences 以及各模型在目标批判、机制模型、盲区识别上的视角差异），"
        "必须回归上方原文逐一核验，在 multi_model_reconciliation 中明确裁决——指出哪一方更贴合文本证据、或如何将分歧双方升维整合为互补的层级/边界条件；\n"
        "3. 实现超越原文、亦超越任一单一模型局部视角的观念跃迁（transcendence_thesis + conceptual_architecture）；\n"
        "4. 严禁编造原文中不存在的任何数据、实验或文献引文，新增理论推演与待验证命题须在 falsifiability_and_open_frontiers 中诚实标注；\n"
        "5. 在 sections 中写出结构完整、论述饱满、思想密度极高的完整重构论文正文（建议 5-8 章，每章多段完整成文），并在 reflexive_self_critique 中对本综合改写稿自身进行四阶反身审视。"
    )


# ---------------------------------------------------------------- 后台执行器
def _build_doc_block(doc_meta: dict, text: str) -> str:
    title = doc_meta.get("title") or ""
    source = doc_meta.get("source") or ""
    media = doc_meta.get("media_type") or "text"
    return f'<document title="{title}" source="{source}" media="{media}" chars="{len(text)}">\n{text}\n</document>'


def _calc_audit_budget(client: Any, doc_block: str, system: str) -> int:
    """对受单次字节预算限制的无状态 CLI，计算留给审计材料的字节预算（始终优先保全完整原论文）。"""
    budget = int(getattr(client, "prompt_budget_bytes", 0) or 0)
    if budget <= 0:
        return 0
    used = utf8_len(doc_block) + utf8_len(system) + 6_000
    return max(16_000, int((budget - used) * 0.85))


def _record_usage(client: Any) -> dict:
    u = getattr(client, "usage", None)
    return dict(u) if isinstance(u, dict) else {}


def run_job_rewrite(job_id: str, *, provider: str = "", model: str = "", focus: str = "") -> None:
    """在后台线程执行单条剖析记录的深度改写（默认使用该剖析任务原本的 provider + model，也支持重新改写时切换执笔模型）。"""
    cancel_key = f"job:{job_id}"
    job = store.get(job_id)
    if not job:
        return
    opts = job.get("options") or {}
    orig_provider = str(opts.get("provider") or settings.provider)
    orig_model = str(opts.get("model") or "")
    eff_provider = (provider or "").strip() or orig_provider
    if (model or "").strip():
        eff_model: str | None = (model or "").strip()
    elif eff_provider == orig_provider and orig_model:
        eff_model = orig_model
    else:
        eff_model = settings.model_for(eff_provider) or None
    language = str(opts.get("language") or settings.output_language)
    text = store.read_text(job_id)
    if not text:
        store.mutate(job_id, lambda j: _fail_rw(j.setdefault("rewrite", {}), "记录缺少原文，无法执行深度改写。", kind="invalid_input"))
        return

    store.mutate(job_id, lambda j: _mark_rw_running(j.setdefault("rewrite", {}), "正在基于五阶审计结果深度重构论文…"))
    try:
        if store.is_rewrite_cancelled(cancel_key):
            raise Cancelled()
        client = make_client(eff_model, eff_provider)
        client.cancel_check = lambda: store.is_rewrite_cancelled(cancel_key)
        system = REWRITE_SYSTEM_PRIMER.format(language=language)
        doc_block = _build_doc_block(job.get("document") or {}, text)
        audit_budget = _calc_audit_budget(client, doc_block, system)
        prompt = build_single_rewrite_prompt(job, focus=focus, byte_budget=audit_budget)
        result = client.call_tool(
            system=system,
            document=doc_block,
            prompt=prompt,
            tool_name=REWRITE_TOOL_NAME,
            tool_description=REWRITE_TOOL_DESC,
            schema=REWRITE_SCHEMA,
        )
        if store.is_rewrite_cancelled(cancel_key):
            raise Cancelled()
        usage = _record_usage(client)
        actual_model = getattr(client, "model", "") or (eff_model or "default")

        def _finish(j: dict) -> None:
            rw = j.setdefault("rewrite", {})
            prev = rw.get("result")
            pm = rw.pop("_prev_meta", None) or rw
            hist = list(rw.get("versions") or [])
            if isinstance(prev, dict) and prev.get("sections"):
                next_ver = max((int(v.get("version") or 0) for v in hist if isinstance(v, dict)), default=0) + 1
                hist.append({
                    "version": next_ver,
                    "finished_at": pm.get("finished_at") or rw.get("finished_at") or rw.get("updated_at") or store_now(),
                    "provider": pm.get("provider") or eff_provider,
                    "model": pm.get("model") or actual_model,
                    "language": pm.get("language") or language,
                    "focus": pm.get("focus") or "",
                    "usage": pm.get("usage") or {},
                    "result": prev,
                })
                rw["versions"] = hist[-MAX_REWRITE_VERSIONS:]
            cur_ver = max((int(v.get("version") or 0) for v in (rw.get("versions") or []) if isinstance(v, dict)), default=0) + 1
            rw.update(
                status="done",
                stage="深度改写已完成",
                provider=eff_provider,
                model=actual_model,
                language=language,
                focus=(focus or "").strip(),
                result=result,
                usage=usage,
                error=None,
                error_kind=None,
                error_detail=None,
                finished_at=store_now(),
                updated_at=store_now(),
            )
            j.setdefault("events", []).append({
                "t": store_now(),
                "msg": f"已完成五阶反身深度改写 v{cur_ver}（{eff_provider} · {actual_model}，共 {len(result.get('sections') or [])} 章）。",
                "level": "info",
            })

        store.mutate(job_id, _finish)
    except Cancelled:
        store.mutate(job_id, lambda j: _fail_rw(j.setdefault("rewrite", {}), "深度改写已取消。", kind="cancelled"))
    except LLMError as exc:
        store.mutate(
            job_id,
            lambda j: _fail_rw(
                j.setdefault("rewrite", {}),
                str(exc),
                kind=getattr(exc, "kind", None) or "llm_error",
                detail=getattr(exc, "detail", None) or "",
            ),
        )
    except Exception as exc:  # noqa: BLE001
        store.mutate(
            job_id,
            lambda j: _fail_rw(j.setdefault("rewrite", {}), f"改写失败：{type(exc).__name__}: {exc}", kind="unexpected"),
        )
    finally:
        store.clear_cancel_rewrite(cancel_key)


def run_compare_rewrite(cmp_key: str, job_ids: list[str], *, provider: str, model: str, focus: str = "") -> None:
    """在后台线程执行多模型对比的跨模型辩证深度改写。"""
    cancel_key = f"cmp:{cmp_key}"
    jobs = [j for jid in job_ids if (j := store.get(jid))]
    done_jobs = [j for j in jobs if j.get("status") == "done" and j.get("synthesis")]
    if len(done_jobs) < 2:
        store.update_compare_rewrite(cmp_key, lambda rw: _fail_rw(rw, "至少需要 2 个已完成的对比模型才能执行跨模型改写。", kind="invalid_input"))
        return
    text = None
    for j in done_jobs:
        text = store.read_text(j["id"])
        if text:
            break
    if not text:
        store.update_compare_rewrite(cmp_key, lambda rw: _fail_rw(rw, "该组对比记录缺少原文，无法执行深度改写。", kind="invalid_input"))
        return

    language = str((done_jobs[0].get("options") or {}).get("language") or settings.output_language)
    store.update_compare_rewrite(
        cmp_key,
        lambda rw: _mark_rw_running(rw, f"正在整合 {len(done_jobs)} 个对比模型结论并深度重构论文…"),
    )
    try:
        if store.is_rewrite_cancelled(cancel_key):
            raise Cancelled()
        client = make_client(model or None, provider)
        client.cancel_check = lambda: store.is_rewrite_cancelled(cancel_key)
        system = REWRITE_SYSTEM_PRIMER.format(language=language)
        doc_block = _build_doc_block(done_jobs[0].get("document") or {}, text)
        audit_budget = _calc_audit_budget(client, doc_block, system)
        findings = compute_compare_findings(done_jobs)
        prompt = build_compare_rewrite_prompt(done_jobs, findings=findings, focus=focus, byte_budget=audit_budget)
        result = client.call_tool(
            system=system,
            document=doc_block,
            prompt=prompt,
            tool_name=REWRITE_TOOL_NAME,
            tool_description=REWRITE_TOOL_DESC,
            schema=REWRITE_SCHEMA,
        )
        if store.is_rewrite_cancelled(cancel_key):
            raise Cancelled()
        usage = _record_usage(client)
        actual_model = getattr(client, "model", "") or (model or "default")
        source_models = [
            {
                "id": j["id"],
                "provider": (j.get("options") or {}).get("provider") or "",
                "model": (j.get("options") or {}).get("model") or "default",
            }
            for j in done_jobs
        ]

        def _finish(rw: dict) -> None:
            prev = rw.get("result")
            pm = rw.pop("_prev_meta", None) or rw
            hist = list(rw.get("versions") or [])
            if isinstance(prev, dict) and prev.get("sections"):
                next_ver = max((int(v.get("version") or 0) for v in hist if isinstance(v, dict)), default=0) + 1
                hist.append({
                    "version": next_ver,
                    "finished_at": pm.get("finished_at") or rw.get("finished_at") or rw.get("updated_at") or store_now(),
                    "provider": pm.get("provider") or provider,
                    "model": pm.get("model") or actual_model,
                    "language": pm.get("language") or language,
                    "focus": pm.get("focus") or "",
                    "source_models": pm.get("source_models") or source_models,
                    "usage": pm.get("usage") or {},
                    "result": prev,
                })
                rw["versions"] = hist[-MAX_REWRITE_VERSIONS:]
            rw.update(
                status="done",
                stage="跨模型深度改写已完成",
                provider=provider,
                model=actual_model,
                language=language,
                focus=(focus or "").strip(),
                job_ids=list(job_ids),
                doc_hash=doc_hash(text),
                source_models=source_models,
                result=result,
                usage=usage,
                error=None,
                error_kind=None,
                error_detail=None,
                finished_at=store_now(),
                updated_at=store_now(),
            )

        store.update_compare_rewrite(cmp_key, _finish)
    except Cancelled:
        store.update_compare_rewrite(cmp_key, lambda rw: _fail_rw(rw, "跨模型深度改写已取消。", kind="cancelled"))
    except LLMError as exc:
        store.update_compare_rewrite(
            cmp_key,
            lambda rw: _fail_rw(
                rw,
                str(exc),
                kind=getattr(exc, "kind", None) or "llm_error",
                detail=getattr(exc, "detail", None) or "",
            ),
        )
    except Exception as exc:  # noqa: BLE001
        store.update_compare_rewrite(
            cmp_key,
            lambda rw: _fail_rw(rw, f"跨模型改写失败：{type(exc).__name__}: {exc}", kind="unexpected"),
        )
    finally:
        store.clear_cancel_rewrite(cancel_key)


def _mark_rw_running(rw: dict, stage: str) -> None:
    rw["status"] = "running"
    rw["stage"] = stage
    rw["error"] = None
    rw["error_kind"] = None
    rw["error_detail"] = None
    rw["started_at"] = store_now()
    rw["updated_at"] = store_now()


def _fail_rw(rw: dict, msg: str, *, kind: str = "error", detail: str = "") -> None:
    pm = rw.pop("_prev_meta", None)
    if isinstance(pm, dict) and isinstance(rw.get("result"), dict):
        for k in ("finished_at", "provider", "model", "language", "focus", "source_models", "usage"):
            if k in pm:
                rw[k] = pm[k]
    rw["status"] = "error"
    rw["stage"] = "改写中断" if kind == "cancelled" else "改写失败"
    rw["error"] = msg
    rw["error_kind"] = kind
    if detail:
        rw["error_detail"] = detail[:4000]
    rw["updated_at"] = store_now()


# ---------------------------------------------------------------- 改写版本解析与结构化导出
def rewrite_versions(rw: dict | None) -> list[dict]:
    """将 rewrite 对象归一化为按时间递增的完整版本列表（v1..vN，最后一项为当前最新已完成版本）。"""
    if not isinstance(rw, dict):
        return []
    out: list[dict] = []
    hist = rw.get("versions") if isinstance(rw.get("versions"), list) else []
    for idx, item in enumerate(hist):
        if not isinstance(item, dict):
            continue
        res = item.get("result")
        if not isinstance(res, dict) or not res:
            continue
        raw_v = item.get("version")
        try:
            ver_num = int(raw_v) if raw_v else (idx + 1)
        except (TypeError, ValueError):
            ver_num = idx + 1
        out.append({
            "version": ver_num,
            "finished_at": item.get("finished_at"),
            "provider": item.get("provider") or "",
            "model": item.get("model") or "",
            "language": item.get("language") or rw.get("language") or "",
            "focus": item.get("focus") or "",
            "source_models": item.get("source_models") or [],
            "usage": item.get("usage") or {},
            "result": res,
            "latest": False,
        })
    res_cur = rw.get("result")
    if isinstance(res_cur, dict) and res_cur:
        # 若新版本正在排队/运行中，旧已完成版本的元数据保存在 _prev_meta 中，避免被新模型名污染
        use_prev = rw.get("status") in ("queued", "running") and isinstance(rw.get("_prev_meta"), dict)
        meta = rw["_prev_meta"] if use_prev else rw
        next_ver = max((v["version"] for v in out), default=0) + 1
        out.append({
            "version": next_ver,
            "finished_at": meta.get("finished_at") or rw.get("finished_at") or rw.get("updated_at"),
            "provider": meta.get("provider") or "",
            "model": meta.get("model") or "",
            "language": meta.get("language") or rw.get("language") or "",
            "focus": meta.get("focus") or "",
            "source_models": meta.get("source_models") if "source_models" in meta else (rw.get("source_models") or []),
            "usage": meta.get("usage") or {},
            "result": res_cur,
            "latest": True,
        })
    elif out:
        out[-1]["latest"] = True
    return out


def resolve_rewrite_version(rw: dict | None, version: int | None = None) -> tuple[dict | None, int, int]:
    """按版本号提取指定改写版本快照；version=None 默认取最新已完成版本。返回 (snapshot, ver_num, total)。"""
    vers = rewrite_versions(rw)
    if not vers:
        return None, 0, 0
    if version is None:
        chosen = vers[-1]
    else:
        chosen = next((v for v in vers if v["version"] == int(version)), None)
        if not chosen:
            return None, 0, len(vers)
    snap = dict(chosen)
    snap["total_versions"] = len(vers)
    return snap, int(chosen["version"]), len(vers)


def rewrite_export_payload(
    rw: dict | None,
    *,
    version: int | None = None,
    orig_title: str = "",
    multi_model: bool = False,
    job_id: str = "",
    compare_key: str = "",
    job_ids: list[str] | None = None,
) -> tuple[dict | None, int, int]:
    """构造独立改写稿的标准结构化 JSON 导出载荷（支持指定历史版本）。"""
    all_vers = rewrite_versions(rw)
    snap, ver_num, total = resolve_rewrite_version(rw, version=version)
    if not snap:
        return None, 0, total
    payload: dict[str, Any] = {
        "kind": "reflexive-reader-compare-rewrite" if multi_model else "reflexive-reader-rewrite",
        "exported_at": store_now(),
        "orig_title": orig_title,
        "version": ver_num,
        "total_versions": total,
        "is_latest": bool(snap.get("latest")),
        "provider": snap.get("provider") or "",
        "model": snap.get("model") or "",
        "language": snap.get("language") or "",
        "focus": snap.get("focus") or "",
        "finished_at": snap.get("finished_at"),
        "source_models": snap.get("source_models") or [],
        "usage": snap.get("usage") or {},
        "result": snap.get("result") or {},
        "versions_summary": [
            {
                "version": v["version"],
                "is_latest": bool(v.get("latest")),
                "provider": v.get("provider") or "",
                "model": v.get("model") or "",
                "focus": v.get("focus") or "",
                "finished_at": v.get("finished_at"),
                "rewritten_title": str((v.get("result") or {}).get("rewritten_title") or ""),
            }
            for v in all_vers
        ],
    }
    if multi_model:
        payload["compare_key"] = compare_key
        payload["job_ids"] = list(job_ids or [])
    else:
        payload["job_id"] = job_id
    return payload, ver_num, total


# ---------------------------------------------------------------- 改写稿 Markdown 导出
def _md_esc_cell(v: Any) -> str:
    return str(v or "").replace("\n", " ").replace("|", "\\|").strip()


def rewrite_to_markdown(
    rw: dict,
    *,
    orig_title: str = "",
    base_level: int = 1,
    multi_model: bool = False,
    version: int | None = None,
) -> str:
    """将已完成的深度改写结果渲染为结构清晰的 Markdown 论文文档（既可独立导出，也可嵌入总报告，支持指定版本）。"""
    snap, ver_num, total = resolve_rewrite_version(rw, version=version)
    if not snap:
        return ""
    res = snap.get("result")
    if not isinstance(res, dict) or not res:
        return ""
    h1 = "#" * max(1, min(4, base_level))
    h2 = "#" * min(6, base_level + 1)
    h3 = "#" * min(6, base_level + 2)

    title = str(res.get("rewritten_title") or orig_title or "深度反身改写稿").strip()
    subtitle = str(res.get("rewritten_subtitle") or "").strip()
    out: list[str] = []
    if base_level == 1:
        out.append(f"{h1} {title}\n")
        if subtitle:
            out.append(f"_{subtitle}_\n")
    else:
        out.append(f"{h1} {'跨模型反身深度改写' if multi_model else '五阶反身深度改写'}：{title}\n")
        if subtitle:
            out.append(f"> {subtitle}\n")

    meta_lines = []
    if orig_title:
        meta_lines.append(f"- 原文：《{orig_title}》")
    if total > 1 or version is not None:
        tag = "最新" if snap.get("latest") else "历史版本"
        meta_lines.append(f"- 改写版本：v{ver_num}（{tag}，共 {total} 版）")
    prov = snap.get("provider") or ""
    mod = snap.get("model") or "default"
    if prov or mod:
        meta_lines.append(f"- 执笔模型：{prov} {mod}".strip())
    src_models = snap.get("source_models") or []
    if src_models:
        names = "、".join(f"{m.get('provider', '')} {m.get('model', 'default')}".strip() for m in src_models)
        meta_lines.append(f"- 综合审计来源（{len(src_models)} 个模型）：{names}")
    if snap.get("focus"):
        meta_lines.append(f"- 改写侧重：{snap['focus']}")
    if meta_lines:
        out.append("\n".join(meta_lines) + "\n")

    if res.get("transcendence_thesis"):
        out.append(f"{h2} 核心认知跃迁\n\n> {str(res['transcendence_thesis']).strip()}\n")

    if res.get("abstract"):
        out.append(f"{h2} 摘要\n\n{str(res['abstract']).strip()}\n")

    arch = res.get("conceptual_architecture")
    if isinstance(arch, dict) and arch:
        out.append(f"{h2} 观念结构\n")
        if arch.get("reframed_question"):
            out.append(f"**重框后的核心问题**：{arch['reframed_question']}\n")
        shifts = [x for x in (arch.get("core_invariants_shifted") or []) if isinstance(x, dict)]
        if shifts:
            out.append(f"{h3} 不变量上移对照\n")
            out.append("| 维度 | 原文框架与局限 | 升维新框架 | 认知增量 |\n|---|---|---|---|")
            for x in shifts:
                out.append(
                    f"| {_md_esc_cell(x.get('dimension'))} | {_md_esc_cell(x.get('original_frame'))} "
                    f"| {_md_esc_cell(x.get('transcended_frame'))} | {_md_esc_cell(x.get('cognitive_gain'))} |"
                )
            out.append("")
        concepts = [x for x in (arch.get("reconstructed_concepts") or []) if isinstance(x, dict)]
        if concepts:
            out.append(f"{h3} 重构概念体系\n")
            out.append("| 概念 | 原文用法与局限 | 重构定义与边界 |\n|---|---|---|")
            for x in concepts:
                out.append(
                    f"| {_md_esc_cell(x.get('term'))} | {_md_esc_cell(x.get('original_use'))} "
                    f"| {_md_esc_cell(x.get('reconstructed_definition'))} |"
                )
            out.append("")
        if arch.get("generative_and_learning_backbone"):
            out.append(f"**内嵌生成与学习机制**：{arch['generative_and_learning_backbone']}\n")

    sections = [x for x in (res.get("sections") or []) if isinstance(x, dict)]
    if sections:
        out.append(f"{h2} 重构正文\n")
        for sec in sections:
            hd = str(sec.get("heading") or "未命名章节").strip()
            role = str(sec.get("role") or "").strip()
            body = str(sec.get("content") or "").strip()
            out.append(f"{h3} {hd}\n")
            if role:
                out.append(f"_【{role}】_\n")
            if body:
                out.append(body + "\n")

    trans = [x for x in (res.get("audit_transformations") or []) if isinstance(x, dict)]
    if trans:
        out.append(f"{h2} 审计批判回应映射\n")
        out.append("| 来源阶次/视角 | 审计发现 | 改写重构处理 | 落脚章节 |\n|---|---|---|---|")
        for x in trans:
            out.append(
                f"| {_md_esc_cell(x.get('source_order'))} | {_md_esc_cell(x.get('audit_finding'))} "
                f"| {_md_esc_cell(x.get('rewrite_action'))} | {_md_esc_cell(x.get('where_in_rewrite'))} |"
            )
        out.append("")

    reconc = [x for x in (res.get("multi_model_reconciliation") or []) if isinstance(x, dict)]
    if reconc:
        out.append(f"{h2} 多模型共识与分歧的辩证整合\n")
        out.append("| 议题 | 类型 | 各模型立场 | 辩证裁决与升维化解 |\n|---|---|---|---|")
        for x in reconc:
            out.append(
                f"| {_md_esc_cell(x.get('topic'))} | {_md_esc_cell(x.get('kind'))} "
                f"| {_md_esc_cell(x.get('models_positions'))} | {_md_esc_cell(x.get('resolution'))} |"
            )
        out.append("")

    fals = [x for x in (res.get("falsifiability_and_open_frontiers") or []) if isinstance(x, dict)]
    if fals:
        out.append(f"{h2} 可检验性与推演边界\n")
        out.append("| 关键命题/推论 | 证据状态 | 证伪/修订条件 |\n|---|---|---|")
        for x in fals:
            out.append(
                f"| {_md_esc_cell(x.get('proposition'))} | {_md_esc_cell(x.get('empirical_status'))} "
                f"| {_md_esc_cell(x.get('falsifier'))} |"
            )
        out.append("")

    self_c = res.get("reflexive_self_critique")
    if isinstance(self_c, dict) and self_c:
        out.append(f"{h2} 对本改写稿的四阶反身审视\n")
        if self_c.get("observer_position"):
            out.append(f"- **改写者观察位置**：{self_c['observer_position']}")
        for key, label in (
            ("new_presuppositions", "本次改写新引入的预设"),
            ("new_blindspots", "本框架可能遮蔽的新盲区"),
            ("unresolved_tensions", "交还公共/学术讨论的开放张力"),
        ):
            items = [str(v).strip() for v in (self_c.get(key) or []) if str(v).strip()]
            if items:
                out.append(f"\n{h3} {label}\n")
                out.extend(f"- {it}" for it in items)
        out.append("")

    if res.get("epistemic_constraints_check"):
        out.append(f"> **认识论约束自检**：{res['epistemic_constraints_check']}\n")

    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip() + "\n"
