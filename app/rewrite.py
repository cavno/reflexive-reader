"""五阶内核独立深度改写引擎（单模型改写 + 多模型对比辩证改写）。

设计哲学：
- 只服务论文、文章/随笔、评论/观点、报告/白皮书、政策文件等非书籍论说性文本；书籍、教材、小说/叙事、诗歌/戏剧、EPUB 或超长书稿自动排除。
- 不是对审计报告的“逐条答辩书”或按“一阶→二阶→三阶→四阶”机械演绎的五阶八股文，而是真正意义上的**独立重铸**：
  紧扣原文本体裁，抓住五阶内核，把全部审计批判内化为幕后硬约束，在执笔模型自身的设计与洞察下，重新组织篇章结构与能量流动，
  写出可独立流传、富含思想张力与能量势能的新作。
- 表里分离：改写正文（标题、导语/摘要与完整正文 sections）100% 面向读者直接立言，抹除一切“原文说/针对某阶审计/模型 A 认为”等脚手架腔；
  而观念结构、审计硬约束兑现映射、跨模型分歧裁决、可检验性边界与四阶反身审视则作为幕后创作手记与可追溯台账附于正文之后。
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
# 非 EPUB、非文学且篇幅在上限内的以下格式，避免因零阶将带分章结构的长文标成「书籍」而误杀
PAPER_OVERRIDE_MEDIA_TYPES = frozenset({"docx", "markdown", "md", "pdf"})
BOOK_PDF_MAX_PAGES = 80
PAPER_PDF_MAX_PAGES = 100
MAX_REWRITE_VERSIONS = 20

REWRITE_TOOL_NAME = "reflexive_rewrite"
REWRITE_TOOL_DESC = (
    "紧扣原文本体裁，抓住五阶思想内核并将全部审计批判（或多模型共识与分歧）内化为幕后硬约束，"
    "不写审计答辩腔与五阶八股文，而是直接重铸一篇独立成篇、结构浑然、富含能量势能的高水准新作，"
    "同时在幕后创作手记字段中清晰交代审计约束兑现、推演边界与四阶反身审视。"
)

REWRITE_SCHEMA = O({
    "rewritten_title": S(
        "独立新作标题：像一篇真正可独立发表/流传的高水准作品标题，凝练有力、自带问题势能与思想张力；"
        "严禁写成「对《原题》的反身升维重构」「关于原稿的五阶修订」这类读后感/批注/答辩式标题"
    ),
    "rewritten_subtitle": S("副标题（贴合该体裁用于点明核心张力或视域；不需要则填空字符串，忌堆砌框架术语）"),
    "abstract": S(
        "独立新作的导语或摘要（150-320 字，随体裁自然定调——论文为凝练摘要，思想随笔/评论为起势导语）："
        "直接切入真实问题裂口与核心洞察，建立全篇势能；严禁出现「原文本…五阶审计显示…本稿对原文…」等元评论腔"
    ),
    "transcendence_thesis": S("【幕后创作手记】超越原文本的核心认知跃迁（3-6 句）：说明本新作如何从根本上跳出原稿的隐含前提、默认目标或叙事平面，抵达原稿未能触及的认知势能"),
    "conceptual_architecture": O({
        "reframed_question": S("【幕后手记】真正牵动全篇的重框核心问题：交代哪些原稿中默认不可质疑的前提被解放为变量"),
        "core_invariants_shifted": A(O({
            "dimension": S("维度（如：核心前提 / 目标取向 / 问题边界 / 因果结构 / 概念重心 / 观察者位置）"),
            "original_frame": S("原稿中被固定的预设或框架局限"),
            "transcended_frame": S("新作升维重构后的上位视野"),
            "cognitive_gain": S("这次重框带来的具体思想穿透力与认知增量"),
        }), "【幕后手记】不变量上移清单（3-6 项）"),
        "reconstructed_concepts": A(O({
            "term": S("核心概念"),
            "original_use": S("原稿用法及其歧义、滑移或狭隘之处"),
            "reconstructed_definition": S("新作中重铸后的精确涵义、层次与边界"),
        }), "【幕后手记】重铸的核心概念体系"),
        "generative_and_learning_backbone": S("【幕后手记】如何将动态反馈、时滞反噬、可修正性与防异化意识化骨无形地织入新作的论证肌理（而非生硬贴术语标签）"),
    }, desc="【幕后创作手记】支撑整篇独立新作的深层观念骨架"),
    "audit_transformations": A(O({
        "source_order": S("来源阶次/视角（如：一阶·证明 / 二阶·生成 / 三阶·学习 / 四阶·反身 / 跨阶张力 / 多模型分歧）"),
        "audit_finding": S("审计揭示的原稿漏洞、盲区、隐含前提、反馈失灵或模型分歧"),
        "rewrite_action": S("新作如何将该批评作为硬约束实质消化并转化为更锋利的结构或论述"),
        "where_in_rewrite": S("该约束在改写正文中的具体落脚章节名"),
    }), "【幕后台账】审计批判硬约束 → 新作结构兑现映射表"),
    "multi_model_reconciliation": A(O({
        "topic": S("跨模型共识或分歧议题"),
        "kind": S("类型", ["跨模型共识", "跨模型分歧"]),
        "models_positions": S("各模型立场概要（标明 A/B/C 或模型名）"),
        "resolution": S("回归原文核验后如何锚定共识或辩证化解分歧，并暗中铸入新作（单模型改写时返回空数组）"),
    }), "【幕后台账】多模型共识与分歧的辩证裁决（单模型改写时返回空数组）"),
    "sections": A(O({
        "heading": S(
            "独立新作的章节标题：凝练、有力、自带思想牵引力，契合该体裁的有机章法；"
            "严禁出现「一阶重审」「二阶反馈」「三阶学习闭环」「四阶目标函数」「对阿德勒批评的回应」等五阶八股或审计答辩式标题"
        ),
        "role": S("本节在全篇能量走势中的结构角色（如：破题蓄势 / 切入裂口 / 剥离表象 / 机制深挖 / 破局转向 / 纵深建构 / 敞开余韵——严禁机械套用一至四阶名目）"),
        "content": S(
            "独立新作的完整正文（多段成文，段间空行）：以执笔作者站在更高维度亲笔重铸的口吻直接立言，贴合原文本体裁，富含思想密度、节奏张力与能量势能。"
            "严禁出现「原文说…」「本稿对原文…」「针对一/二/三/四阶审计…」「针对阿德勒四种批评…」「五阶审计显示…」「模型 A/B 认为…」「以下为基于原文的理论推演」等审计回应腔与脚手架句式；"
            "严禁将控制论/工程术语生硬塞入哲学、随笔或人文社科正文，而应将其思想内核化骨无形地融入该体裁自然有力的语言之中"
        ),
    }), "独立新作的完整改写正文（依体裁与思想势能自然组织 4-7 节，拒绝五阶机械分章，每节充实饱满、可直接作为定本独立阅读）"),
    "falsifiability_and_open_frontiers": A(O({
        "proposition": S("新作提出的关键新命题、机制判断或规范主张"),
        "empirical_status": S("证据状态（严禁冒充原文实证）", ["原文已有证据支撑", "基于原文的理论推演", "待实证检验命题"]),
        "falsifier": S("什么观测信号、经验反例或现实后果将推翻或迫使修订该判断"),
    }), "【幕后台账】新作关键判断的可检验性与推演边界"),
    "reflexive_self_critique": O({
        "new_presuppositions": A(S(), "本新作自身隐含或新引入的前提与价值取向"),
        "new_blindspots": A(S(), "本新作视角可能遮蔽的新盲区、边缘群体或时空尺度"),
        "observer_position": S("执笔视角自身的观察位置、语境边界与述行性风险说明"),
        "unresolved_tensions": A(S(), "故意保持敞开、无法也不应在本文内闭合的开放张力"),
    }, desc="【幕后台账】对本新作自身的四阶反身审视"),
    "epistemic_constraints_check": S("【幕后台账】认识论约束自检：确认零伪造原文之外的事实/数据/引文，并说明如何忠实熔铸了原文成立的经验与思想内核"),
})


REWRITE_SYSTEM_PRIMER = """\
你是一位思想深邃、笔力凌厉且精通多种体裁的独立作者与思想重铸者。
你的任务**绝不是**写一份“针对五阶审计报告的逐条回应书”，也**绝不是**按“一阶→二阶→三阶→四阶”顺序机械演绎的五阶八股文，更不是把原文降格成平庸润色或提纲摘要。

你的真正任务是：在彻底吃透原文素材与五阶反身审计洞见（或多模型对比共识与分歧）之后，**以你自身的设计、判断与笔力，针对该文本所属的体裁，独立重铸一篇超越原稿、浑然天成、富含能量势能的新作品**。

【核心总纲：表里分离，化骨无形】
1. **「表」（`rewritten_title` / `rewritten_subtitle` / `abstract` / `sections`）= 100% 独立成篇的新作**：
   - 读者打开正文时，应该感觉自己在读一位站位更高、眼界更毒、文气更足的作者写就的独立定本——即便从未读过原稿，也能被其问题张力与思想势能牢牢抓住。
   - **绝对禁令（红线）**：在标题、导语/摘要与正文 `sections` 中，**严禁**出现以下破坏独立作品格调的“审计答辩腔 / 元评论脚手架”：
     × 禁止「对《原题》的反身升维重构」「原稿的五阶修订」这类批注式标题；
     × 禁止「原文说……」「原文本指出……」「本稿保留原文……」「本稿引入……来回应……」这类评注体；
     × 禁止「针对一阶/二阶/三阶/四阶审计……」「针对阿德勒四种批评……」「五阶审计显示……」「模型 A 认为……模型 B 认为……」这类裁判报告腔；
     × 禁止在正文里生硬插入「以下为基于原文的理论推演」「置信标注」等破坏文气的标签补丁；
     × 禁止机械按五阶顺序搭骨架（如“第一章问题重框→第二章一阶重审→第三章二阶状态-规则-反馈→第四章三阶学习闭环→第五章四阶目标函数”）。
2. **「里」（`transcendence_thesis` / `conceptual_architecture` / `audit_transformations` / `multi_model_reconciliation` / `falsifiability_and_open_frontiers` / `reflexive_self_critique` / `epistemic_constraints_check`）= 幕后创作手记与审计硬约束台账**：
   - 所有对原稿的对照拆解、审计批判的逐条落地追踪、跨模型分歧的辩证裁决、证据状态标注、以及四阶自我审视，全部清清楚楚记录在这些幕后台账字段里，既保持 100% 认识论透明，又绝不污染正文的艺术与思想纯度。

【真正高势能改写的五条创作律令】
1. **体裁本位、文体精准**：
   严格贴合该文本的体裁与读者语境（学术论文有论文之冷峻严密与锋芒，哲学/思想随笔有随笔之深邃气韵与隐喻穿透，深度评论有评论之犀利切口，政策/战略报告有报告之机制杠杆）。**不要把随笔、哲学或评论写成僵硬的工程控制论说明书**——除非原文学科本身使用该术语，否则不要在正文中生硬堆砌“目标函数”“状态—规则—反馈”“古德哈特护栏”等框架黑话，而应把动态反噬、边界条件、可修正性与视角反身性**化作该体裁自然、鲜活、有血有肉的思想语言**。
2. **抓住五阶内核、把审计批判当硬约束**：
   一至四阶审计揭示的逻辑裂缝、概念滑移、单向因果幻觉、隐蔽反馈与时滞反噬、静态封闭倾向、被遮蔽的利益相关者与观察者位置，全部内化为你下笔时的**隐形硬约束**——你的新作因为天然避开了这些陷阱、并把原本被固定的前提解放为可被追问的变量，从而呈现出压倒性的认知高度与严密性，无需自吹“我回应了第几阶批评”。
3. **结构服从势能、写出富含「能量势能」的文字**：
   - **势能来自张力、落差与推进**：不要平铺直叙。开篇直抵最尖锐的现实或思想裂口，拉开认知落差；中段以精准的概念切割、层层剥离表象、暴露反作用力与结构困境持续蓄能；转折处凭借更高阶的坐标完成破局重塑；收束处不给廉价鸡汤或封闭定论，而是留出克制、锋利、迫使读者继续思索的敞开余韵。
   - **组织自由、章法有机**：依主题内在逻辑与体裁节奏自然划分 4–7 节，每节标题简练有力、自带牵引力；句式有呼吸与张力，既有刺破表象的短促判断，也有层层推进的绵密论述；坚决杜绝提纲体、口号堆砌以及“综上所述/值得注意的是/不仅如此/由此可见”等注水 AI 连接词。
4. **零伪造红线（绝对不可逾越）**：
   严禁编造原文中不存在的实验数据、统计数字、历史事件、案例细节或具体文献引文。原文经得起推敲的事实、思想素材与有效洞察忠实熔铸进新作；基于逻辑与结构洞察提出的新机制推演或开放判断，在正文中用克制、准确、留有边界分寸的自然判断语态表达（不冒充已验证事实，也不贴生硬括注），并在幕后 `falsifiability_and_open_frontiers` 中逐条如实标明证据状态与证伪条件。
5. **内化的反身克制**：
   真正的思想势能不靠装作“终极真理”来虚张声势，而来自对自身视角、边界与未解张力的清醒自持。把这种反身克制自然织进论述的质地与收尾的敞开感中，并在幕后 `reflexive_self_critique` 做彻底诚实的自审。

【输出语言】{language}（专有名词可附原文）。
严格按工具/JSON Schema 返回完整结构化结果：正文部分要读之令人拍案、气脉贯通、势能充沛；幕后台账部分要严密透明、条条落到实处。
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


def _genre_writing_guide(o0: dict | None) -> str:
    """基于零阶识别结果生成目标体裁与文体势能校准说明，防止把一切体裁僵化成“学术八股/控制论答辩”。"""
    o0 = o0 if isinstance(o0, dict) else {}
    medium = str(o0.get("medium") or "").strip() or "论说性文章"
    adler = str(o0.get("adler_kind") or "").strip()
    domain = str(o0.get("subject_domain") or "").strip()
    genres = [
        str(g.get("genre") or "").strip()
        for g in (o0.get("genres") or [])
        if isinstance(g, dict) and str(g.get("genre") or "").strip()
    ]
    profile_bits = [f"体裁媒介：{medium}"]
    if adler:
        profile_bits.append(f"论述性质：{adler}")
    if domain:
        profile_bits.append(f"主题领域：{domain}")
    if genres:
        profile_bits.append(f"细分类别：{' / '.join(genres[:4])}")

    if medium == "学术论文":
        style_rule = (
            "按高水准学术论文范式成篇：问题意识锋利、概念边界清晰、论证层层递进且经得起同行审视；"
            "切忌教科书式平铺直叙或机械按“一至四阶”分节，应以真正牵动全篇的理论张力统领篇章。"
        )
    elif medium in ("评论/观点",):
        style_rule = (
            "按高密度深度评论/长评范式成篇：开篇直刺症结、破立并举、判断凝练有力、句式克制有刃；"
            "严禁拖沓的论文腔或生硬的工程术语堆砌，把结构性因果与盲区洞察自然熔入犀利评述之中。"
        )
    elif medium in ("报告/白皮书",):
        style_rule = (
            "按高水准战略研判/政策白皮书范式成篇：直指现实瓶颈与系统性反噬、清晰界定权衡边界与可行杠杆；"
            "语言冷静、笃定、有穿透力，把可修正性与防异化意识落到具体机制而非空喊口号。"
        )
    else:
        style_rule = (
            "按高水准独立思想长文 / 哲学随笔 / 深度论说文范式成篇：兼顾思想密度、文字张力与节奏呼吸，"
            "以问题自身的裂口与能量走势组织章法；严禁套用僵化“学术八股”或“状态—规则—反馈 / 目标函数”等脱离语境的工程黑话，"
            "让五阶内核化骨无形地生长在鲜活、凝练、有穿透力的母体语言里。"
        )
    return (
        "【目标体裁与文体势能校准】\n"
        f"- 原文体裁画像：{' ｜ '.join(profile_bits)}\n"
        f"- 成文要求：{style_rule}"
    )


def build_single_rewrite_prompt(job: dict, *, focus: str = "", byte_budget: int = 0) -> str:
    """构建单模型独立深度改写提示词（必要时自动切换 lean 审计档案，始终保留 100% 完整原文）。"""
    dossier = _job_audit_dossier(job, lean=False)
    dossier_str = _jc(dossier)
    if byte_budget > 0 and utf8_len(dossier_str) > byte_budget:
        dossier = _job_audit_dossier(job, lean=True)
        dossier_str = _jc(dossier)
        if utf8_len(dossier_str) > byte_budget:
            dossier_str = truncate_utf8(dossier_str, byte_budget, prefer_boundary=True)

    o0 = ((job.get("orders") or {}).get("0") or {}).get("current") or {}
    genre_block = _genre_writing_guide(o0)
    focus_block = f"\n\n【用户特别指定的改写侧重 / 补充约束】\n{focus.strip()}\n" if (focus or "").strip() else ""
    return (
        "以下是针对上方完整原文已经完成的【五阶反身剖析与审计档案】（包含零至四阶最终判定、Adler 四种批评、"
        "动态反馈与时滞盲区、学习护栏缺口、隐含目标/利益相关者/观察者效应/框架盲区及跨阶综合）：\n\n"
        f"<audit_report>\n{dossier_str}\n</audit_report>\n\n"
        f"{genre_block}"
        f"{focus_block}\n"
        "【核心任务：以该体裁独立重铸一篇高势能新作（不是审计回应书，更不是五阶八股文）】\n"
        "请把上述审计档案当成你下笔前的**幕后硬约束与诊断图谱**，由你以独立作者的身份与设计眼光重新执笔：\n"
        "1. **直接立言、独立成篇**：标题、导语/摘要与 `sections` 正文必须 100% 面向读者直接立言，读来是一篇脱胎换骨的独立新作；"
        "严禁在正文中写「原文说……」「针对一/二/三/四阶审计……」「针对阿德勒批评……」「本稿引入……来回应原文……」等评注答辩腔。\n"
        "2. **打破五阶八股、结构服从能量势能**：绝不要按“一阶→二阶→三阶→四阶”逐阶演绎分章！请抓住五阶思想内核（严密逻辑、动态反噬、可修正边界、视角反身），"
        "围绕最核心的矛盾张力自由设计 4–7 节有机篇章（蓄势→切割→深挖→破局→敞开），让文字自带节奏感、穿透力与能量势能。\n"
        "3. **硬约束暗中兑现**：审计揭示的所有核心漏洞、线性幻觉、遗漏视角与封闭定论都必须在新作中得到实质化解（不再重犯），"
        "并在幕后台账字段（`transcendence_thesis` / `conceptual_architecture` / `audit_transformations` / `falsifiability_and_open_frontiers` / `reflexive_self_critique`）中逐条透明记录。\n"
        "4. **零伪造红线**：严禁编造原文之外的事实、统计数字、实验或文献引文；正文保持克制准确的自然语态，证据状态诚实记录于 `falsifiability_and_open_frontiers`。\n"
        "5. 单模型改写时 `multi_model_reconciliation` 返回空数组 `[]`。"
    )


def build_compare_rewrite_prompt(jobs: list[dict], *, findings: dict, focus: str = "", byte_budget: int = 0) -> str:
    """构建多模型对比辩证深度改写提示词：以全部模型的共识与分歧为思想熔炉与硬约束，重铸超越一切单一视角的独立高势能新作。"""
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

    o0 = ((done_jobs[0].get("orders") or {}).get("0") or {}).get("current") or {} if done_jobs else {}
    genre_block = _genre_writing_guide(o0)
    focus_block = f"\n\n【用户特别指定的改写侧重 / 补充约束】\n{focus.strip()}\n" if (focus or "").strip() else ""
    return (
        f"以下是 {len(done_jobs)} 个独立模型对上方同一份完整原文分别完成的【多模型五阶反身对比审计档案】"
        "（含跨模型共识、跨模型分歧以及各模型的零至四阶完整审计与综合）：\n\n"
        f"<multi_model_audit>\n{dossier_str}\n</multi_model_audit>\n\n"
        f"{genre_block}"
        f"{focus_block}\n"
        "【核心任务：熔铸多模型共识与分歧，以该体裁独立重铸一篇超越一切单一视角的高势能新作】\n"
        "请把上述多模型审计共识与分歧作为幕后思想熔炉与硬约束，由你以执笔作者的独立设计与笔力重铸全文：\n"
        "1. **表里分离、严禁裁判报告腔**：标题、导语/摘要与 `sections` 正文必须是一篇气脉贯通、独立可读的定本新作——"
        "严禁在正文中出现「模型 A 认为……模型 B 认为……」「原文说……」「针对一至四阶审计……」「以下为理论推演」等脚手架和评注腔；"
        "所有跨模型共识锚定与分歧裁决统一详实记录在幕后 `multi_model_reconciliation` 与 `audit_transformations` 中。\n"
        "2. **分歧升维而非平庸折中**：对多模型分歧必须回归上方原文逐一核验，在幕后明辨是非或将对立视角升维为更高层次的张力结构，再化骨无形地铸入正文骨架。\n"
        "3. **打破五阶八股、追求能量势能**：严禁按一阶到四阶顺序机械演绎！抓住五阶内核，依该体裁的最佳范式自由组织 4–7 节充满认知落差、结构张力与思想势能的完整正文。\n"
        "4. **零伪造红线与反身克制**：严禁编造原文之外的数据、案例、实验或引文；在幕后 `falsifiability_and_open_frontiers` 与 `reflexive_self_critique` 中如实交代推演边界与自我审视。"
    )


# ---------------------------------------------------------------- 后台执行器
def _build_doc_block(doc_meta: dict, text: str) -> str:
    title = doc_meta.get("title") or ""
    source = doc_meta.get("source") or ""
    media = doc_meta.get("media_type") or "text"
    return f'<document title="{title}" source="{source}" media="{media}" chars="{len(text)}">\n{text}\n</document>'


def _calc_audit_budget(client: Any, doc_block: str, system: str) -> int:
    """对受单次字节预算限制的无状态 CLI，计算留给审计材料的字节预算（始终优先保全完整原文）。"""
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

    store.mutate(job_id, lambda j: _mark_rw_running(j.setdefault("rewrite", {}), "正在抓住五阶内核与审计硬约束，重铸独立改写稿…"))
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
        lambda rw: _mark_rw_running(rw, f"正在熔铸 {len(done_jobs)} 个对比模型洞见与硬约束，重铸独立改写稿…"),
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

    if res.get("abstract"):
        out.append(f"{h2} 导语与摘要\n\n{str(res['abstract']).strip()}\n")

    sections = [x for x in (res.get("sections") or []) if isinstance(x, dict)]
    if sections:
        out.append(f"{h2} 改写正文\n")
        for sec in sections:
            hd = str(sec.get("heading") or "未命名章节").strip()
            role = str(sec.get("role") or "").strip()
            body = str(sec.get("content") or "").strip()
            out.append(f"{h3} {hd}\n")
            if role:
                out.append(f"_【{role}】_\n")
            if body:
                out.append(body + "\n")

    notes_out: list[str] = []
    if res.get("transcendence_thesis"):
        notes_out.append(f"{h2} 核心认知跃迁\n\n> {str(res['transcendence_thesis']).strip()}\n")

    arch = res.get("conceptual_architecture")
    if isinstance(arch, dict) and arch:
        notes_out.append(f"{h2} 观念结构\n")
        if arch.get("reframed_question"):
            notes_out.append(f"**重框后的核心问题**：{arch['reframed_question']}\n")
        shifts = [x for x in (arch.get("core_invariants_shifted") or []) if isinstance(x, dict)]
        if shifts:
            notes_out.append(f"{h3} 不变量上移对照\n")
            notes_out.append("| 维度 | 原文框架与局限 | 升维新框架 | 认知增量 |\n|---|---|---|---|")
            for x in shifts:
                notes_out.append(
                    f"| {_md_esc_cell(x.get('dimension'))} | {_md_esc_cell(x.get('original_frame'))} "
                    f"| {_md_esc_cell(x.get('transcended_frame'))} | {_md_esc_cell(x.get('cognitive_gain'))} |"
                )
            notes_out.append("")
        concepts = [x for x in (arch.get("reconstructed_concepts") or []) if isinstance(x, dict)]
        if concepts:
            notes_out.append(f"{h3} 重构概念体系\n")
            notes_out.append("| 概念 | 原文用法与局限 | 重构定义与边界 |\n|---|---|---|")
            for x in concepts:
                notes_out.append(
                    f"| {_md_esc_cell(x.get('term'))} | {_md_esc_cell(x.get('original_use'))} "
                    f"| {_md_esc_cell(x.get('reconstructed_definition'))} |"
                )
            notes_out.append("")
        if arch.get("generative_and_learning_backbone"):
            notes_out.append(f"**内嵌动态与可修正机制**：{arch['generative_and_learning_backbone']}\n")

    reconc = [x for x in (res.get("multi_model_reconciliation") or []) if isinstance(x, dict)]
    if reconc:
        notes_out.append(f"{h2} 多模型共识与分歧的辩证整合\n")
        notes_out.append("| 议题 | 类型 | 各模型立场 | 辩证裁决与升维化解 |\n|---|---|---|---|")
        for x in reconc:
            notes_out.append(
                f"| {_md_esc_cell(x.get('topic'))} | {_md_esc_cell(x.get('kind'))} "
                f"| {_md_esc_cell(x.get('models_positions'))} | {_md_esc_cell(x.get('resolution'))} |"
            )
        notes_out.append("")

    trans = [x for x in (res.get("audit_transformations") or []) if isinstance(x, dict)]
    if trans:
        notes_out.append(f"{h2} 审计约束兑现映射\n")
        notes_out.append("| 来源阶次/视角 | 审计发现 | 改写重构处理 | 落脚章节 |\n|---|---|---|---|")
        for x in trans:
            notes_out.append(
                f"| {_md_esc_cell(x.get('source_order'))} | {_md_esc_cell(x.get('audit_finding'))} "
                f"| {_md_esc_cell(x.get('rewrite_action'))} | {_md_esc_cell(x.get('where_in_rewrite'))} |"
            )
        notes_out.append("")

    fals = [x for x in (res.get("falsifiability_and_open_frontiers") or []) if isinstance(x, dict)]
    if fals:
        notes_out.append(f"{h2} 可检验性与推演边界\n")
        notes_out.append("| 关键命题/推论 | 证据状态 | 证伪/修订条件 |\n|---|---|---|")
        for x in fals:
            notes_out.append(
                f"| {_md_esc_cell(x.get('proposition'))} | {_md_esc_cell(x.get('empirical_status'))} "
                f"| {_md_esc_cell(x.get('falsifier'))} |"
            )
        notes_out.append("")

    self_c = res.get("reflexive_self_critique")
    if isinstance(self_c, dict) and self_c:
        notes_out.append(f"{h2} 对本改写稿的四阶反身审视\n")
        if self_c.get("observer_position"):
            notes_out.append(f"- **改写者观察位置**：{self_c['observer_position']}")
        for key, label in (
            ("new_presuppositions", "本次改写新引入的预设"),
            ("new_blindspots", "本框架可能遮蔽的新盲区"),
            ("unresolved_tensions", "交还公共/学术讨论的开放张力"),
        ):
            items = [str(v).strip() for v in (self_c.get(key) or []) if str(v).strip()]
            if items:
                notes_out.append(f"\n{h3} {label}\n")
                notes_out.extend(f"- {it}" for it in items)
        notes_out.append("")

    if res.get("epistemic_constraints_check"):
        notes_out.append(f"> **认识论约束自检**：{res['epistemic_constraints_check']}\n")

    if notes_out:
        out.append("---\n")
        out.extend(notes_out)

    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip() + "\n"
