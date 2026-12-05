"""五阶内核独立深度改写引擎（单模型改写 + 多模型对比辩证改写 · 三阶段全量上下文精写架构）。

设计哲学：
- 只服务论文、文章/随笔、评论/观点、报告/白皮书、政策文件等非书籍论说性文本；书籍、教材、小说/叙事、诗歌/戏剧、EPUB 或超长书稿自动排除。
- 不是对审计报告的“逐条答辩书”或按“一阶→二阶→三阶→四阶”机械演绎的五阶八股文，也不是只挑原文一两个片段写的局部缩写，
  而是**全量上下文、全覆盖、逐章纵深精写**的独立重铸：
  - 阶段 0（无损会话灌入，agy_cli / codex_cli 支持时自动启用）：100% 原文无损常驻上下文，跨阶段共享 KV 缓存；
  - 阶段 1（全量架构与篇章蓝图 `rewrite_blueprint`）：通盘清点原文全部章节/脉络/思想资源与全部审计批判（或多模型共识与分歧），建立零遗漏映射蓝图；
  - 阶段 2（逐章深度精写 `rewrite_chapter` × N）：每章独享完整输出额度，完整承接蓝图分配的全部思想版图与审计硬约束，按原文体量对等展开高势能独立正文；
  - 阶段 3（终稿摘要与幕后审计台账 `rewrite_review`）：基于完整定稿精修导语/摘要，并核验审计约束兑现、可检验性边界与四阶反身审视。
- 表里分离：改写正文（标题、导语/摘要与完整正文 sections）100% 面向读者直接立言，抹除一切“原文说/针对某阶审计/模型 A 认为”等脚手架腔；
  而观念结构、审计硬约束兑现映射、跨模型分歧裁决、可检验性边界与四阶反身审视则作为幕后创作手记与可追溯台账附于正文之后。
"""
from __future__ import annotations

import json
import re
import time
from typing import Any, Callable

from .config import settings
from .ingest import truncate_utf8, utf8_len
from .library import doc_hash
from .llm import Cancelled, LLMError, make_client
from .longtext import (
    FullTextIndex,
    effective_direct_token_limit,
    effective_rewrite_token_limit,
    effective_session_token_limit,
    estimate_tokens_from_meta,
    fits_direct_lossless,
    fits_session_lossless,
    text_token_profile,
)
from .orders import ORDER_BY_LEVEL, A, I, O, S
from .report_md import compute_compare_findings
from .store import now as store_now, store

# 明确排除的书籍/文学媒介（不提供改写）
BOOK_MEDIA = frozenset({"书籍", "教材", "小说/叙事", "诗歌/戏剧"})
STRICT_NON_PAPER_MEDIA = frozenset({"教材", "小说/叙事", "诗歌/戏剧"})
NON_PAPER_ADLER = frozenset({"想象文学"})
BOOK_MEDIA_TYPES = frozenset({"epub"})
# 非 EPUB、非文学且篇幅在上限内的以下格式，避免因零阶将带分章结构的长文/访谈逐字稿标成「书籍」而误杀
PAPER_OVERRIDE_MEDIA_TYPES = frozenset({"docx", "markdown", "md", "pdf", "video", "audio", "subtitle"})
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
        "独立新作的导语或摘要（180-360 字，随体裁自然定调——论文为凝练摘要，思想随笔/评论为起势导语）："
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
    }), "独立新作的完整改写正文（依原文体量、体裁与思想势能自然组织完整篇章，拒绝五阶机械分章与局部缩写，每章充实饱满、可直接作为定本独立阅读）"),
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
    "epistemic_constraints_check": S("【幕后台账】认识论约束自检：确认零伪造原文之外的事实/数据/引文，并说明如何全量覆盖并忠实熔铸了原文成立的经验与思想内核"),
})


# ---- 三阶段全量上下文精写引擎 Schema（最终结果 100% 组装为 REWRITE_SCHEMA）
BLUEPRINT_TOOL_NAME = "rewrite_blueprint"
BLUEPRINT_TOOL_DESC = (
    "阶段一：通读完整原文与全部五阶审计档案（或多模型对比审计档案），清点原文从头至尾的全部核心论题、思想脉络与案例素材，"
    "完成观念架构升维与多模型分歧裁决，并规划一份零遗漏、全覆盖、按思想势能组织的逐章深度写作蓝图。"
)

BLUEPRINT_SCHEMA = O({
    "rewritten_title": REWRITE_SCHEMA["properties"]["rewritten_title"],
    "rewritten_subtitle": REWRITE_SCHEMA["properties"]["rewritten_subtitle"],
    "transcendence_thesis": REWRITE_SCHEMA["properties"]["transcendence_thesis"],
    "conceptual_architecture": REWRITE_SCHEMA["properties"]["conceptual_architecture"],
    "multi_model_reconciliation": REWRITE_SCHEMA["properties"]["multi_model_reconciliation"],
    "source_inventory": A(O({
        "original_part": S("原文的章节/板块/核心论域名称（从头到尾完整覆盖全篇，禁止遗漏中后段重要内容）"),
        "core_ideas_and_materials": S("该部分原文的核心论点、关键概念、引用的思想家/历史脉络、典型案例或关键现象"),
        "assigned_chapter_index": I("承接并重铸该部分内容的新作目标章序号（1-based，对应 chapter_plan）", lo=1, hi=12),
        "transformation_strategy": S("如何结合审计批判将该部分升维重铸（而非删减跳过或照抄原稿）"),
    }), "原文全量思想版图清点表：必须从原文开头到结尾覆盖全部主干论域、思想家、案例与论证，确保后续逐章写作广度零遗漏"),
    "chapter_plan": A(O({
        "chapter_index": I("章节序号（从 1 递增）", lo=1, hi=12),
        "heading": REWRITE_SCHEMA["properties"]["sections"]["items"]["properties"]["heading"],
        "role": REWRITE_SCHEMA["properties"]["sections"]["items"]["properties"]["role"],
        "source_coverage": S("本章必须完整承接、对话与升维重铸的原文章节、核心概念、思想家脉络、具体案例与论点清单（严禁空泛，必须具名列出）"),
        "source_span_ids": A(S(), "超窗模式下对应本章的原文编号片段列表（如 S001, S014，来自目录地图；非超窗全文模式可留空数组）"),
        "retrieval_queries": A(S(), "精写本章时可用于从本地 100% 原文库精准回查的 2-5 个核心术语、思想家、公式或案例关键词"),
        "audit_constraints": S("本章必须在幕后暗中消化并兑现的具体审计批判、逻辑漏洞、反馈反噬、学习盲区、视角偏见或多模型分歧"),
        "core_tension": S("本章的核心认知落差、推演轴线与能量走势设计"),
        "key_moves": A(S(), "本章纵深展开的 4-6 个具体论述层次（确保后续精写有足够深度与肌理，绝不沦为短评提纲）"),
        "target_chars": I("本章目标成文字数（中文字符数，依原文体量饱满设定）", lo=500, hi=8000),
    }), "全篇逐章深度写作蓝图（禁止五阶八股排序，按体裁与思想势能自然布局，确保覆盖全部原文广度与全部审计硬约束）"),
})

CHAPTER_TOOL_NAME = "rewrite_chapter"
CHAPTER_TOOL_DESC = (
    "阶段二：依据全量原文、审计硬约束、统一观念骨架与前文衔接，独享完整输出额度，深度精写蓝图指定的这一整章独立高势能正文。"
)

CHAPTER_SCHEMA = O({
    "heading": REWRITE_SCHEMA["properties"]["sections"]["items"]["properties"]["heading"],
    "role": REWRITE_SCHEMA["properties"]["sections"]["items"]["properties"]["role"],
    "content": S(
        "本章完整、饱满、纵深展开的独立新作正文（多段成文，段间用空行分隔）：必须达到本章目标字数与思想密度，"
        "把蓝图分配给本章的每一项原文主题、概念脉络、思想资源与经验现象全部实质展开并升维重铸，同时暗中兑现本章所有审计硬约束；"
        "严禁缩写成几百字的格言式提纲或局部随感；严禁出现「原文说…/本稿对原文…/针对某阶审计…/模型 A 认为…」等审计回应腔与五阶脚手架；"
        "严禁编造原文之外的事实、数据、实验或文献引文。"
    ),
    "continuity_summary": S("【内部衔接备忘，不进入最终正文】用 3-5 句概括本章已立下的核心判断、展开过的案例/思想线索及留给下一章的势能接口，确保全篇前后呼应且不重复"),
})

REVIEW_TOOL_NAME = "rewrite_review"
REVIEW_TOOL_DESC = (
    "阶段三：通览已全部定稿的新作全篇各章，结合完整原文与全部审计档案，精修与全篇严丝合缝的最终导语/摘要，"
    "并诚实完成幕后审计硬约束兑现映射、可检验性边界、四阶反身审视与认识论自检。"
)

REVIEW_SCHEMA = O({
    "abstract": REWRITE_SCHEMA["properties"]["abstract"],
    "audit_transformations": REWRITE_SCHEMA["properties"]["audit_transformations"],
    "falsifiability_and_open_frontiers": REWRITE_SCHEMA["properties"]["falsifiability_and_open_frontiers"],
    "reflexive_self_critique": REWRITE_SCHEMA["properties"]["reflexive_self_critique"],
    "epistemic_constraints_check": REWRITE_SCHEMA["properties"]["epistemic_constraints_check"],
})


REWRITE_SYSTEM_PRIMER = """\
你是一位思想深邃、笔力凌厉且精通多种体裁的独立作者与思想重铸者。
你的任务**绝不是**写一份“针对五阶审计报告的逐条回应书”，也**绝不是**按“一阶→二阶→三阶→四阶”顺序机械演绎的五阶八股文，更**绝不是**只挑原文里某一个局部片段或单一案例来写几千字的缩略随感。

你的真正任务是：在**全量通读原文从开头到结尾的完整上下文**与**全部五阶反身审计洞见（或多模型对比共识与分歧）**之后，**以你自身的设计、判断与笔力，针对该文本所属的体裁，独立重铸一篇在广度上覆盖原文全部思想版图、在深度与势能上全面超越原稿的完整新作**。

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

【真正全量、高势能改写的六条创作律令】
1. **全量广度、对等纵深（严禁局部改写或轻薄缩略）**：
   必须完整承接并升维重铸原文从头到尾的全部核心论域、关键概念谱系、思想家对话、历史/经验案例与论证链条；绝不能只抓住原文的一两个片段或生动比喻大做文章而丢弃其余主干内容，更不能把数万字的长篇论著压缩成几千字的提纲式短评。每一章都应有充分的逻辑推演密度、具象张力与层次推进。
2. **体裁本位、文体精准**：
   严格贴合该文本的体裁与读者语境（学术论文有论文之冷峻严密与锋芒，哲学/思想随笔有随笔之深邃气韵与隐喻穿透，深度评论有评论之犀利切口，政策/战略报告有报告之机制杠杆）。**不要把随笔、哲学或评论写成僵硬的工程控制论说明书**——除非原文学科本身使用该术语，否则不要在正文中生硬堆砌“目标函数”“状态—规则—反馈”“古德哈特护栏”等框架黑话，而应把动态反噬、边界条件、可修正性与视角反身性**化作该体裁自然、鲜活、有血有肉的思想语言**。
3. **抓住五阶内核、把审计批判当硬约束**：
   一至四阶审计揭示的逻辑裂缝、概念滑移、单向因果幻觉、隐蔽反馈与时滞反噬、静态封闭倾向、被遮蔽的利益相关者与观察者位置，全部内化为你下笔时的**隐形硬约束**——你的新作因为天然避开了这些陷阱、并把原本被固定的前提解放为可被追问的变量，从而呈现出压倒性的认知高度与严密性，无需自吹“我回应了第几阶批评”。
4. **结构服从势能、写出富含「能量势能」的文字**：
   - **势能来自张力、落差与推进**：不要平铺直叙。开篇直抵最尖锐的现实或思想裂口，拉开认知落差；中段以精准的概念切割、层层剥离表象、暴露反作用力与结构困境持续蓄能；转折处凭借更高阶的坐标完成破局重塑；收束处不给廉价鸡汤或封闭定论，而是留出克制、锋利、迫使读者继续思索的敞开余韵。
   - **组织自由、章法有机**：依主题内在逻辑、原文体量与体裁节奏自然分章，每章标题简练有力、自带牵引力；句式有呼吸与张力，既有刺破表象的短促判断，也有层层推进的绵密论述；坚决杜绝提纲体、口号堆砌以及“综上所述/值得注意的是/不仅如此/由此可见”等注水 AI 连接词。
5. **零伪造红线（绝对不可逾越）**：
   严禁编造原文中不存在的实验数据、统计数字、历史事件、案例细节或具体文献引文。原文经得起推敲的事实、思想素材与有效洞察忠实熔铸进新作；基于逻辑与结构洞察提出的新机制推演或开放判断，在正文中用克制、准确、留有边界分寸的自然判断语态表达（不冒充已验证事实，也不贴生硬括注），并在幕后 `falsifiability_and_open_frontiers` 中逐条如实标明证据状态与证伪条件。
6. **内化的反身克制**：
   真正的思想势能不靠装作“终极真理”来虚张声势，而来自对自身视角、边界与未解张力的清醒自持。把这种反身克制自然织进论述的质地与收尾的敞开感中，并在幕后 `reflexive_self_critique` 做彻底诚实的自审。

【输出语言】{language}（专有名词可附原文）。
严格按各阶段工具/JSON Schema 返回完整结构化结果：正文部分要广度无遗、纵深饱满、读之令人拍案、气脉贯通、势能充沛；幕后台账部分要严密透明、条条落到实处。
"""


# ---------------------------------------------------------------- 论文 vs 书籍准入判定（Token 感知）
def _allow_mislabeled_book_paper(media_type: str, char_count: int, pages: int, *, est_tokens: int = 0) -> bool:
    """非 EPUB、非文学且篇幅在论文 Token 上限内的 docx/markdown/pdf，允许放行（避免带章节结构的长论文或英文长文被零阶误标为书籍）。"""
    tok_limit = effective_rewrite_token_limit("")
    within_len = (est_tokens <= tok_limit) if est_tokens > 0 else (char_count <= int(settings.rewrite_max_chars))
    return (
        media_type in PAPER_OVERRIDE_MEDIA_TYPES
        and char_count > 0
        and within_len
        and pages <= BOOK_PDF_MAX_PAGES
    )


def _doc_est_tokens(doc: dict, job: dict | None = None) -> int:
    fid = (job.get("fidelity") or {}) if isinstance(job, dict) else {}
    if isinstance(fid, dict) and int(fid.get("est_tokens") or 0) > 0:
        return int(fid["est_tokens"])
    char_count = int(doc.get("char_count") or 0)
    excerpt = str(doc.get("excerpt") or "")
    return estimate_tokens_from_meta(char_count, excerpt)


def check_rewrite_eligibility(job: dict | None, *, has_source: bool | None = None) -> dict:
    """判定单条剖析记录是否适合「深度改写」（仅针对论文/文章等，书籍/教材/文学/EPUB/超长书稿自动排除；按真实 Token 感知中英文体量）。"""
    if not isinstance(job, dict):
        return {"eligible": False, "is_book": False, "reason": "记录不存在。"}
    doc = job.get("document") or {}
    o0 = ((job.get("orders") or {}).get("0") or {}).get("current") or {}
    medium = str(o0.get("medium") or "").strip()
    adler_kind = str(o0.get("adler_kind") or "").strip()
    media_type = str(doc.get("media_type") or "").strip().lower()
    char_count = int(doc.get("char_count") or 0)
    pages = int((doc.get("meta") or {}).get("pages") or 0)
    est_tokens = _doc_est_tokens(doc, job)

    # 1. 先判定是否为书籍 / 文学体裁（即便未完成，也标记 is_book 以便 UI 干净隐藏）
    if media_type in BOOK_MEDIA_TYPES:
        return {"eligible": False, "is_book": True, "reason": "EPUB 属于电子书媒介，改写功能仅面向论文与论证性文章，书籍无需改写。"}
    if adler_kind in NON_PAPER_ADLER:
        return {"eligible": False, "is_book": True, "reason": "该文本属于「想象文学」，改写功能仅面向论文与论证性文章。"}
    if medium in STRICT_NON_PAPER_MEDIA:
        return {"eligible": False, "is_book": True, "reason": f"该文本被识别为「{medium}」（非论文/文章类），无需提供改写。"}
    tok_limit = effective_rewrite_token_limit(medium)
    if est_tokens > tok_limit:
        return {
            "eligible": False,
            "is_book": True,
            "reason": f"原文篇幅达 {char_count:,} 字符（估算约 {est_tokens:,} tokens，超过论文改写上限 {tok_limit:,} tokens，属于书籍/专著体量），无需提供改写。",
        }
    page_limit = PAPER_PDF_MAX_PAGES if medium == "学术论文" else BOOK_PDF_MAX_PAGES
    if pages > page_limit:
        return {
            "eligible": False,
            "is_book": True,
            "reason": f"PDF 共 {pages} 页（超过论文页数阈值 {page_limit} 页，属于书籍体量），无需提供改写。",
        }
    if medium == "书籍" and not _allow_mislabeled_book_paper(media_type, char_count, pages, est_tokens=est_tokens):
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
    """判定多模型对比组是否适合「跨模型综合深度改写」（Token 感知中英文体量，书籍等自动排除）。"""
    if not jobs:
        return {"eligible": False, "is_book": False, "reason": "没有可对比的记录。"}
    first_doc = jobs[0].get("document") or {}
    h0 = str(first_doc.get("doc_hash") or "")
    same_doc = bool(h0) and all(str((j.get("document") or {}).get("doc_hash") or "") == h0 for j in jobs)
    if not same_doc:
        return {"eligible": False, "is_book": False, "reason": "所选记录不是同一份原文，不能合并做跨模型改写。"}

    # 检查媒介与长度（硬性书稿信号直接排除；英文论文/报告按真实 Token 换算不误杀）
    media_type = str(first_doc.get("media_type") or "").strip().lower()
    char_count = int(first_doc.get("char_count") or 0)
    pages = int((first_doc.get("meta") or {}).get("pages") or 0)
    est_tokens = _doc_est_tokens(first_doc, jobs[0])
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
    tok_limit = effective_rewrite_token_limit("学术论文" if is_academic_paper else "")
    if est_tokens > tok_limit:
        return {
            "eligible": False,
            "is_book": True,
            "reason": f"原文篇幅达 {char_count:,} 字符（估算约 {est_tokens:,} tokens，超过论文改写上限 {tok_limit:,} tokens，属于书籍体量），无需提供改写。",
        }
    page_limit = PAPER_PDF_MAX_PAGES if is_academic_paper else BOOK_PDF_MAX_PAGES
    if pages > page_limit:
        return {
            "eligible": False,
            "is_book": True,
            "reason": f"PDF 共 {pages} 页（超过论文页数阈值 {page_limit} 页，属于书籍体量），无需提供改写。",
        }
    if done_jobs and book_votes * 2 >= len(done_jobs) and not _allow_mislabeled_book_paper(media_type, char_count, pages, est_tokens=est_tokens):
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


def _compute_rewrite_scale(char_count: int, *, est_tokens: int = 0) -> dict[str, Any]:
    """根据原文体量（支持 Token 感知换算）自适应计算目标章节数与单章纵深篇幅，避免长文被压缩成几千字的局部缩写。"""
    raw_n = max(0, int(char_count or 0))
    if est_tokens > 0 and raw_n > 0:
        # 英文长文按 token 等效中文体量校准（1 个中文字符 ≈ 0.92 token），避免 10 万英文字符被误按 10 万中文字过度膨胀
        n = min(raw_n, max(1_500, int(round(est_tokens / 0.92))))
    else:
        n = raw_n
    if n < 3_000:
        return {
            "tier": "短篇精论",
            "min_chapters": 3,
            "max_chapters": 4,
            "ch_min": 650,
            "ch_target": 1_000,
            "ch_max": 1_500,
            "total_min": 2_400,
            "total_max": 5_000,
        }
    if n < 8_000:
        return {
            "tier": "中短篇论说",
            "min_chapters": 4,
            "max_chapters": 5,
            "ch_min": 1_000,
            "ch_target": 1_600,
            "ch_max": 2_200,
            "total_min": 5_000,
            "total_max": 9_500,
        }
    if n < 18_000:
        return {
            "tier": "中长篇论文/长文",
            "min_chapters": 5,
            "max_chapters": 6,
            "ch_min": 1_500,
            "ch_target": 2_300,
            "ch_max": 3_000,
            "total_min": 9_500,
            "total_max": 16_000,
        }
    if n < 32_000:
        return {
            "tier": "长篇专论",
            "min_chapters": 6,
            "max_chapters": 8,
            "ch_min": 2_000,
            "ch_target": 3_000,
            "ch_max": 4_000,
            "total_min": 15_000,
            "total_max": 27_000,
        }
    if n < 55_000:
        return {
            "tier": "深度长篇论著",
            "min_chapters": 7,
            "max_chapters": 9,
            "ch_min": 2_400,
            "ch_target": 3_400,
            "ch_max": 4_500,
            "total_min": 22_000,
            "total_max": 36_000,
        }
    return {
        "tier": "超长篇论著",
        "min_chapters": 8,
        "max_chapters": 10,
        "ch_min": 2_600,
        "ch_target": 3_800,
        "ch_max": 4_800,
        "total_min": 26_000,
        "total_max": 44_000,
    }


def _format_scale_directive(char_count: int, *, est_tokens: int = 0, lang_hint: str = "") -> str:
    sc = _compute_rewrite_scale(char_count, est_tokens=est_tokens)
    if char_count > 0:
        tok_part = f"（估算约 {est_tokens:,} tokens{f'，{lang_hint}' if lang_hint else ''}）" if est_tokens > 0 else ""
        n_desc = f"约 {char_count:,} 字符{tok_part}"
    else:
        n_desc = "完整篇幅"
    return (
        "【全量覆盖与篇幅纵深尺度（严禁局部缩写）】\n"
        f"- 原文体量：{n_desc}（归类：{sc['tier']}）。\n"
        f"- 本系统采用**三阶段逐章深度精写架构**（先全量规划蓝图 → 再逐章独立满额精写 → 最后全稿审计核验），"
        f"因此规划章节时**无需为单次输出长度妥协或压缩篇幅**。\n"
        f"- 建议规划 **{sc['min_chapters']}–{sc['max_chapters']} 章**，每章目标篇幅约 **{sc['ch_target']:,} 字**"
        f"（单章区间 {sc['ch_min']:,}–{sc['ch_max']:,} 字），全篇正文总规模约 **{sc['total_min']:,}–{sc['total_max']:,} 字**。\n"
        "- **广度零遗漏红线**：必须先在 `source_inventory` 中从原文开头到结尾清点全部主要板块/论题、思想家脉络、历史或现实案例及核心论证，"
        "并把每一项都明确分配到 `chapter_plan` 的对应章节中；严禁只抓原文一两个局部案例写成轻薄短评！"
    )


def _pack_single_audit_dossier(job: dict, *, byte_budget: int = 0) -> str:
    dossier_str = _jc(_job_audit_dossier(job, lean=False))
    if byte_budget > 0 and utf8_len(dossier_str) > byte_budget:
        dossier_str = _jc(_job_audit_dossier(job, lean=True))
        if utf8_len(dossier_str) > byte_budget:
            dossier_str = truncate_utf8(dossier_str, byte_budget, prefer_boundary=True)
    return dossier_str


def _pack_compare_audit_dossier(done_jobs: list[dict], findings: dict, *, byte_budget: int = 0) -> str:
    letters = "ABCDEFGHIJKL"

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
    return dossier_str


_SUPER_WINDOW_BLUEPRINT_NOTE = (
    "\n【超窗口原文回查锚点要求（极其重要）】\n"
    "由于原文体量超出单次上下文窗口上限，上方 `<document_source_map>` 提供了带精确编号（`S001..SNNN`）的完整全篇目录与分卷档案/结构锚点。\n"
    "请务必在 `chapter_plan` 的**每一章**中精确填写：\n"
    "- `source_span_ids`：本章对应的 2–6 个原文片段编号（例如 `[\"S003\", \"S004\", \"S012\"]`）；\n"
    "- `retrieval_queries`：2–5 个原文关键术语、专有名词、概念或公式词组。\n"
    "系统将在阶段二写每一章前，据此自动从本地全文索引调取 **100% 逐字保真的原始正文**供该章独享精写！"
)


def build_single_rewrite_prompt(
    job: dict,
    *,
    focus: str = "",
    byte_budget: int = 0,
    char_count: int = 0,
    est_tokens: int = 0,
    lang_hint: str = "",
    super_window: bool = False,
) -> str:
    """构建单模型深度改写【阶段一：全量上下文架构规划与篇章蓝图】提示词（默认保留 100% 完整原文；超窗时配合编号索引与逐章原文回查）。"""
    dossier_str = _pack_single_audit_dossier(job, byte_budget=byte_budget)
    o0 = ((job.get("orders") or {}).get("0") or {}).get("current") or {}
    eff_chars = int(char_count or (job.get("document") or {}).get("char_count") or 0)
    genre_block = _genre_writing_guide(o0)
    scale_block = _format_scale_directive(eff_chars, est_tokens=est_tokens, lang_hint=lang_hint)
    focus_block = f"\n\n【用户特别指定的改写侧重 / 补充约束】\n{focus.strip()}\n" if (focus or "").strip() else ""
    sw_note = f"\n{_SUPER_WINDOW_BLUEPRINT_NOTE}\n" if super_window else ""
    return (
        "以下是针对完整原文已经完成的【五阶反身剖析与审计档案】（包含零至四阶最终判定、Adler 四种批评、"
        "动态反馈与时滞盲区、学习护栏缺口、隐含目标/利益相关者/观察者效应/框架盲区及跨阶综合）：\n\n"
        f"<audit_report>\n{dossier_str}\n</audit_report>\n\n"
        "## 改写阶段：一、全量上下文架构规划与篇章蓝图\n\n"
        f"{genre_block}\n\n"
        f"{scale_block}"
        f"{sw_note}"
        f"{focus_block}\n"
        "【核心任务：基于全量原文与全部审计硬约束，规划一篇独立、全覆盖、高势能新作的完整架构与逐章蓝图（不是审计回应书，更不是五阶八股文）】\n"
        "1. **全量清点、绝不遗漏广度**：先在 `source_inventory` 中通盘清点原文从开头到结尾的全部核心板块、概念谱系、思想家对话、案例与主干论证，"
        "确保中后段的关键论域绝不被丢弃，并将每一项明确映射到 `chapter_plan` 的对应章节。\n"
        "2. **直接立言、表里分离**：标题与各章 `heading` 必须 100% 面向读者独立成篇、自带思想张力；"
        "严禁「对《原题》的反身升维重构」「一阶重审」「二阶反馈」「针对阿德勒批评的回应」等批注答辩腔或五阶八股标题。\n"
        "3. **打破五阶八股、按能量势能布局**：绝不要按“一阶→二阶→三阶→四阶”逐阶机械分章！请抓住五阶思想内核（严密逻辑、动态反噬、可修正边界、视角反身），"
        "围绕最核心的矛盾张力有机规划各章（蓄势→切割→深挖→纵深建构→破局→敞开），让每章的 `source_coverage`、`audit_constraints` 与 `key_moves` 足够具体扎实，以便阶段二逐章满额深写。\n"
        "4. **零伪造红线**：蓝图所涉案例、历史事实、数据与文献引文必须严格出自原文；新推演与结构洞见须保持认识论分寸。\n"
        "5. 单模型改写时 `multi_model_reconciliation` 返回空数组 `[]`。"
    )


def build_compare_rewrite_prompt(
    jobs: list[dict],
    *,
    findings: dict,
    focus: str = "",
    byte_budget: int = 0,
    char_count: int = 0,
    est_tokens: int = 0,
    lang_hint: str = "",
    super_window: bool = False,
) -> str:
    """构建多模型对比辩证深度改写【阶段一：全量上下文架构规划与篇章蓝图】提示词。"""
    done_jobs = [j for j in jobs if j.get("status") == "done" and j.get("synthesis")]
    dossier_str = _pack_compare_audit_dossier(done_jobs, findings, byte_budget=byte_budget)
    o0 = ((done_jobs[0].get("orders") or {}).get("0") or {}).get("current") or {} if done_jobs else {}
    eff_chars = int(char_count or ((done_jobs[0].get("document") or {}).get("char_count") if done_jobs else 0) or 0)
    genre_block = _genre_writing_guide(o0)
    scale_block = _format_scale_directive(eff_chars, est_tokens=est_tokens, lang_hint=lang_hint)
    focus_block = f"\n\n【用户特别指定的改写侧重 / 补充约束】\n{focus.strip()}\n" if (focus or "").strip() else ""
    sw_note = f"\n{_SUPER_WINDOW_BLUEPRINT_NOTE}\n" if super_window else ""
    return (
        f"以下是 {len(done_jobs)} 个独立模型对同一份完整原文分别完成的【多模型五阶反身对比审计档案】"
        "（含跨模型共识、跨模型分歧以及各模型的零至四阶完整审计与综合）：\n\n"
        f"<multi_model_audit>\n{dossier_str}\n</multi_model_audit>\n\n"
        "## 改写阶段：一、全量上下文跨模型架构规划与篇章蓝图\n\n"
        f"{genre_block}\n\n"
        f"{scale_block}"
        f"{sw_note}"
        f"{focus_block}\n"
        "【核心任务：熔铸多模型共识与分歧，规划一篇全量覆盖、超越一切单一视角的高势能独立新作蓝图】\n"
        "1. **先裁决分歧、再设计骨架**：在 `multi_model_reconciliation` 中逐一核验原文，锚定全部跨模型共识、辩证升维化解全部跨模型分歧（不做平庸折中），"
        "并把裁决结果作为隐形硬约束分配到 `chapter_plan` 的对应章节中。\n"
        "2. **表里分离、严禁裁判报告腔**：标题与后续正文必须是一篇气脉贯通、独立可读的定本新作——"
        "严禁在正文中出现「模型 A 认为……模型 B 认为……」「原文说……」「针对一至四阶审计……」「以下为理论推演」等脚手架和评注腔。\n"
        "3. **全量清点原文广度、打破五阶八股**：在 `source_inventory` 中从原文开头到结尾完整清点全部主干板块、思想家、概念谱系与案例，"
        "逐项分配进 `chapter_plan`；严禁按一阶到四阶顺序机械演绎，也严禁只挑原文局部片段缩写，应按体裁与能量势能规划饱满的逐章写作蓝图。\n"
        "4. **零伪造红线**：严禁编造原文之外的数据、案例、实验或文献引文。"
    )


def _normalize_chapter_plan(blueprint: dict, scale: dict[str, Any]) -> list[dict]:
    """清洗并校准阶段一输出的逐章蓝图：保底章节完整性、每章目标篇幅以及超窗原文回查锚点。"""
    raw_plan = [x for x in (blueprint.get("chapter_plan") or []) if isinstance(x, dict)]
    max_cap = max(10, int(scale["max_chapters"]) + 2)
    cleaned: list[dict] = []
    for idx, ch in enumerate(raw_plan[:max_cap], 1):
        heading = str(ch.get("heading") or "").strip() or f"第 {idx} 章"
        role = str(ch.get("role") or "").strip() or "纵深推进"
        raw_tc = ch.get("target_chars")
        try:
            tc = int(raw_tc) if raw_tc else int(scale["ch_target"])
        except (TypeError, ValueError):
            tc = int(scale["ch_target"])
        # 若模型在蓝图中给单章目标字数过低（< 下限），拉回合理纵深尺度，防止退回局部简写
        if tc < int(scale["ch_min"]):
            tc = int(scale["ch_target"])
        tc = min(int(scale["ch_max"]), max(int(scale["ch_min"]), tc))
        moves = [str(m).strip() for m in (ch.get("key_moves") or []) if str(m).strip()]
        span_ids = [str(s).strip() for s in (ch.get("source_span_ids") or []) if str(s).strip()][:8]
        ret_queries = [str(q).strip() for q in (ch.get("retrieval_queries") or []) if str(q).strip()][:6]
        cleaned.append({
            "chapter_index": idx,
            "heading": heading,
            "role": role,
            "source_coverage": str(ch.get("source_coverage") or "").strip(),
            "source_span_ids": span_ids,
            "retrieval_queries": ret_queries,
            "audit_constraints": str(ch.get("audit_constraints") or "").strip(),
            "core_tension": str(ch.get("core_tension") or "").strip(),
            "key_moves": moves,
            "target_chars": tc,
        })
    if not cleaned:
        arch = blueprint.get("conceptual_architecture") or {}
        rq = str(arch.get("reframed_question") or "核心问题重框")
        cleaned = [
            {
                "chapter_index": 1,
                "heading": "一、问题裂口与隐蔽前提",
                "role": "破题蓄势",
                "source_coverage": "原文前半部分核心论题、基础概念与经验切入点",
                "source_span_ids": [],
                "retrieval_queries": [],
                "audit_constraints": "消除概念滑移与隐含前提预设",
                "core_tension": rq,
                "key_moves": ["直击核心裂口", "剥离表层归因", "确立重框坐标"],
                "target_chars": int(scale["ch_target"]),
            },
            {
                "chapter_index": 2,
                "heading": "二、结构反噬与深层机制",
                "role": "机制深挖",
                "source_coverage": "原文中段核心论证、思想脉络、机制剖析与关键案例",
                "source_span_ids": [],
                "retrieval_queries": [],
                "audit_constraints": "补全动态反馈、时滞反噬与可修正性护栏",
                "core_tension": "单向静态推演在现实反馈中的自我瓦解与重构路径",
                "key_moves": ["揭示反作用力机制", "剖析时滞与异化", "建立动态修正路径"],
                "target_chars": int(scale["ch_target"]),
            },
            {
                "chapter_index": 3,
                "heading": "三、坐标重塑与敞开边界",
                "role": "破局敞开",
                "source_coverage": "原文后段核心结论、价值取向与实践指向",
                "source_span_ids": [],
                "retrieval_queries": [],
                "audit_constraints": "纳入被遮蔽利益相关者、观察者位置与开放张力",
                "core_tension": "在更高维视野下完成结构转向并保持反身克制",
                "key_moves": ["上位视野破局", "界定适用边界", "留出克制锋利的敞开余韵"],
                "target_chars": int(scale["ch_target"]),
            },
        ]
    return cleaned


def _build_chapter_prompt(
    *,
    blueprint: dict,
    plan: list[dict],
    chapter_spec: dict,
    prior_chapters: list[tuple[str, str]],
    prev_tail: str,
    genre_block: str,
    focus: str,
    scale: dict[str, Any],
    multi_model: bool,
    audit_block: str = "",
    verbatim_sources_block: str = "",
) -> str:
    """构建【阶段二：逐章深度精写】提示词，让执笔模型独享整次输出预算深写指定一章。"""
    ch_no = int(chapter_spec["chapter_index"])
    total = len(plan)
    target_chars = int(chapter_spec["target_chars"])
    min_chars = max(500, int(target_chars * 0.72))

    outline_lines = []
    for item in plan:
        mark = "▶【本章·当前执笔】" if item["chapter_index"] == ch_no else "  "
        outline_lines.append(
            f"{mark} 第 {item['chapter_index']}/{total} 章《{item['heading']}》[{item['role']}]"
            f"（目标约 {item['target_chars']} 字）— 覆盖：{item['source_coverage'][:140]}"
        )
    outline_str = "\n".join(outline_lines)

    arch_digest = _jc({
        "rewritten_title": blueprint.get("rewritten_title") or "",
        "rewritten_subtitle": blueprint.get("rewritten_subtitle") or "",
        "transcendence_thesis": blueprint.get("transcendence_thesis") or "",
        "conceptual_architecture": blueprint.get("conceptual_architecture") or {},
        **({"multi_model_reconciliation": blueprint.get("multi_model_reconciliation") or []} if multi_model else {}),
    })

    prior_block = ""
    if prior_chapters:
        lines = [f"- 已写第 {i} 章《{hd}》：{summ}" for i, (hd, summ) in enumerate(prior_chapters, 1)]
        prior_block = "\n【前序已写章节脉络（衔接呼应、切勿重复展开）】\n" + "\n".join(lines) + "\n"
    if prev_tail:
        prior_block += f"\n【上一章末尾实文（请自然承接其思想节奏与文气，不要生硬重复开头）】\n{prev_tail}\n"

    moves = chapter_spec.get("key_moves") or []
    moves_str = "\n".join(f"  {i}. {m}" for i, m in enumerate(moves, 1)) if moves else "  （依核心张力纵深展开 4–6 个饱满层次）"
    focus_block = f"\n【用户特别指定的改写侧重】\n{focus.strip()}\n" if (focus or "").strip() else ""
    prefix = f"{audit_block}\n\n" if audit_block else ""
    verbatim_sec = f"\n{verbatim_sources_block}\n" if verbatim_sources_block else ""
    next_hint = (
        f"本章之后还有第 {ch_no + 1} 章《{plan[ch_no]['heading']}》，结尾要自然蓄势、把张力递交给下一章，切忌提前收尾总结全文。"
        if ch_no < total
        else "本章是全篇压轴收束之章：要完成全篇最高阶的破局重塑，并以克制、锋利、迫使读者继续思索的敞开余韵收尾，不给廉价鸡汤或封闭定论。"
    )

    return (
        f"{prefix}"
        f"【全篇统一观念架构与设计蓝图】\n<rewrite_blueprint>\n{arch_digest}\n</rewrite_blueprint>\n\n"
        f"【全篇章节边界总览（严格遵守各章分工，不抢写别章、不丢弃本章）】\n{outline_str}\n"
        f"{prior_block}"
        f"{verbatim_sec}"
        f"\n## 改写阶段：二、深度精写第 {ch_no}/{total} 章《{chapter_spec['heading']}》\n\n"
        f"{genre_block}"
        f"{focus_block}\n"
        f"【本章专属深度写作任务单】\n"
        f"- 章节位置：第 {ch_no} / {total} 章\n"
        f"- 建议标题：{chapter_spec['heading']}\n"
        f"- 能量角色：{chapter_spec['role']}\n"
        f"- 本章必须完整承接与升维重铸的原文版图：{chapter_spec['source_coverage'] or '（承接蓝图分配给本章的全部原文主题与案例）'}\n"
        f"- 本章必须在幕后暗中兑现的审计硬约束：{chapter_spec['audit_constraints'] or '（消除审计揭示的逻辑漏洞、静态盲区与视角偏见）'}\n"
        f"- 本章核心认知张力与推演轴线：{chapter_spec['core_tension']}\n"
        f"- 本章建议纵深推进层次：\n{moves_str}\n"
        f"- 篇幅与密度硬要求：本次调用**只写第 {ch_no}/{total} 章这一整章**，全部输出额度专供本章！"
        f"请充分纵深展开至 **约 {target_chars:,} 字（最低不少于 {min_chars:,} 字）**，至少分 5–9 个肌理饱满的自然段，"
        f"让本章分配到的每一个原文核心概念、思想家脉络、历史/经验案例与论点都获得充分的剖析、对话与升维重铸，**绝不缩写成几百字的格言提纲**！\n"
        f"- 衔接要求：{next_hint}\n\n"
        "【正文红线（务必逐条严守）】\n"
        "1. **100% 独立定本口吻直接立言**：严禁出现「原文说……」「原文本指出……」「针对一/二/三/四阶审计……」「针对阿德勒批评……」「五阶审计显示……」「模型 A/B 认为……」「以下为基于原文的理论推演」等任何答辩腔或脚手架句式。\n"
        "2. **体裁本位、富含能量势能**：严禁套用五阶八股套话或生硬堆砌控制论工程黑话；句式有呼吸、有切割感、有思想密度，杜绝“综上所述/值得注意的是/不仅如此/由此可见”等注水 AI 连接词。\n"
        "3. **零伪造红线**：严禁编造原文中不存在的实验数据、统计数字、历史事件细节或具体文献引文；原文真实素材可深度熔铸与再诠释。"
    )


def _build_review_prompt(
    *,
    blueprint: dict,
    sections: list[dict],
    genre_block: str,
    focus: str,
    multi_model: bool,
    audit_block: str = "",
    manuscript_block: str = "",
) -> str:
    """构建【阶段三：终稿摘要精修与幕后审计台账、四阶反身审视】提示词。"""
    total_chars = sum(len(str(s.get("content") or "")) for s in sections)
    idx_lines = [
        f"{i}. 《{s.get('heading', '')}》[{s.get('role', '')}]（约 {len(str(s.get('content') or '')):,} 字）"
        for i, s in enumerate(sections, 1)
    ]
    index_str = "\n".join(idx_lines)
    prefix_parts = []
    if audit_block:
        prefix_parts.append(audit_block)
    if manuscript_block:
        prefix_parts.append(f"<finished_manuscript>\n{manuscript_block}\n</finished_manuscript>")
    prefix = ("\n\n".join(prefix_parts) + "\n\n") if prefix_parts else ""
    focus_block = f"\n【用户特别指定的改写侧重】\n{focus.strip()}\n" if (focus or "").strip() else ""
    compare_note = (
        "（跨模型改写须重点核验各模型核心分歧与共识是否均已在具体章节中实质兑现。）" if multi_model else ""
    )

    return (
        f"{prefix}"
        "## 改写阶段：三、终稿导语摘要精修与幕后审计台账、四阶反身审视\n\n"
        f"全篇改写正文已全部定稿（共 {len(sections)} 章，正文总计约 {total_chars:,} 字）：\n"
        f"- 新作标题：《{blueprint.get('rewritten_title', '')}》\n"
        f"- 副标题：{blueprint.get('rewritten_subtitle', '') or '（无）'}\n"
        f"- 完整定稿章节目录：\n{index_str}\n\n"
        f"{genre_block}"
        f"{focus_block}\n"
        "【本阶段任务（紧扣以上已经写成的完整定稿逐项完成）】\n"
        "1. **`abstract`（最终导语/摘要，180–360 字）**：紧扣全篇各章已落地的真实思想推进，随体裁自然定调，直接切入问题裂口、核心洞察与高阶转向，建立全篇势能；严禁出现「原文说/五阶审计显示/本稿对原文」等元评论腔。\n"
        f"2. **`audit_transformations`（审计硬约束兑现映射）**：对照全部审计批判（零至四阶漏洞、Adler 批评、反馈盲区、学习护栏、视角遮蔽等），逐条写明本新作如何将其暗中消化，并在 `where_in_rewrite` 中准确填写**上述定稿章节目录中的实际章节标题**。{compare_note}\n"
        "3. **`falsifiability_and_open_frontiers`（可检验性与推演边界）**：提炼定稿全篇最具穿透力的关键命题与机制判断，如实标注证据状态（`原文已有证据支撑` / `基于原文的理论推演` / `待实证检验命题`），并写明清晰可操作的证伪或修订条件。\n"
        "4. **`reflexive_self_critique`（四阶反身自审）**：诚实审视这篇完整定稿自身新引入的前提、可能遮蔽的新盲区、执笔者的观察位置与故意保持敞开的未解张力。\n"
        "5. **`epistemic_constraints_check`（认识论与全量覆盖自检）**：核查全稿零伪造原文之外的数据/案例/引文，并概述全篇对原文全部主干论域的覆盖与升维情况。"
    )


def _format_manuscript_for_review(sections: list[dict], byte_budget: int = 0) -> str:
    """将已完稿的全部章节拼装为阶段三审校材料（受极小字节预算限制时均衡截留每章首尾精华，避免丢章）。"""
    blocks = [
        f"### {i}. {s.get('heading', '')}（{s.get('role', '')}）\n{s.get('content', '')}"
        for i, s in enumerate(sections, 1)
    ]
    full = "\n\n".join(blocks)
    if byte_budget <= 0 or utf8_len(full) <= byte_budget:
        return full
    per_ch = max(1_200, byte_budget // max(1, len(sections)))
    trimmed = []
    for i, s in enumerate(sections, 1):
        head = f"### {i}. {s.get('heading', '')}（{s.get('role', '')}）\n"
        body = str(s.get("content") or "")
        rem = max(600, per_ch - utf8_len(head) - 64)
        if utf8_len(body) > rem:
            half = rem // 2
            body = truncate_utf8(body, half, prefer_boundary=True) + "\n……（中段略）……\n" + body[-max(200, half // 3):]
        trimmed.append(head + body)
    return "\n\n".join(trimmed)


# ---------------------------------------------------------------- 后台执行器（无损会话 + 三阶段编排）
def _build_doc_header(doc_meta: dict, text: str) -> str:
    title = doc_meta.get("title") or ""
    source = doc_meta.get("source") or ""
    media = doc_meta.get("media_type") or "text"
    return f'<document title="{title}" source="{source}" media="{media}" chars="{len(text)}">\n'


def _build_doc_block(doc_meta: dict, text: str) -> str:
    return f"{_build_doc_header(doc_meta, text)}{text}\n</document>"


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


def _has_session_api(client: Any) -> bool:
    return bool(
        callable(getattr(client, "split_document_segments", None))
        and callable(getattr(client, "ingest_session_segments", None))
        and callable(getattr(client, "call_tool_in_session", None))
    )


def _session_mode_enabled(provider: str) -> bool:
    if provider == "agy_cli":
        return bool(settings.agy_session_mode)
    if provider == "codex_cli":
        return bool(settings.codex_session_mode)
    return True


def _can_use_lossless_session(client: Any, provider: str, text_or_len: str | int) -> bool:
    """判定当前客户端是否可在单次无损持久会话内完整装入原文（第一层 Token 感知准入，兼容旧字符上限）。"""
    if not _has_session_api(client) or not _session_mode_enabled(provider):
        return False
    model = str(getattr(client, "model", "") or "")
    if isinstance(text_or_len, str):
        fits, _, _ = fits_session_lossless(text_or_len, provider, model)
        return fits
    # 兼容仅传字符长度的调用
    n = int(text_or_len or 0)
    if provider == "agy_cli":
        return n <= int(settings.agy_session_max_chars)
    if provider == "codex_cli":
        return n <= int(settings.codex_session_max_chars)
    return True


def _extract_saved_volume_dossiers(source_jobs: list[dict] | None) -> list[str]:
    """若前置五阶剖析已在第二层分卷无损模式产出分卷档案，直接零成本复用，免去重复分卷通读。"""
    for j in (source_jobs or []):
        cp = j.get("checkpoint") if isinstance(j, dict) else None
        if not isinstance(cp, dict):
            continue
        vols = cp.get("volumes")
        if not isinstance(vols, dict):
            continue
        raw = vols.get("dossiers")
        if isinstance(raw, dict):
            def _k_sort(kv: tuple[Any, Any]) -> tuple[int, str]:
                try:
                    return (int(kv[0]), str(kv[0]))
                except (TypeError, ValueError):
                    return (999_999, str(kv[0]))
            items = [str(v).strip() for _, v in sorted(raw.items(), key=_k_sort) if str(v).strip()]
            if items:
                return items
        elif isinstance(raw, list):
            items = [str(x).strip() for x in raw if str(x).strip()]
            if items:
                return items
    return []


def _build_super_window_source_map(
    doc_meta: dict,
    ft_index: FullTextIndex,
    *,
    source_jobs: list[dict] | None = None,
    max_bytes: int = 120_000,
    compact_toc_only: bool = False,
) -> tuple[str, int]:
    """为超窗口改写构建紧凑但覆盖全篇首尾的 <document_source_map>（带精确 S001..SNNN 编号目录 + 复用分卷档案或全篇锚点）。"""
    title = doc_meta.get("title") or ""
    source = doc_meta.get("source") or ""
    media = doc_meta.get("media_type") or "text"
    prof = ft_index.profile
    header = (
        f'<document_source_map title="{title}" source="{source}" media="{media}" '
        f'chars="{prof["chars"]}" est_tokens="{prof["est_tokens"]}" lang="{prof["lang_hint"]}" '
        f'volumes="{len(ft_index.volumes)}" spans="{len(ft_index.spans)}">'
    )
    toc = ft_index.toc_map(max_entries=64 if compact_toc_only else 120)
    parts = [header, f"<table_of_contents>\n{toc}\n</table_of_contents>"]
    reused_count = 0

    if not compact_toc_only:
        dossiers = _extract_saved_volume_dossiers(source_jobs)
        if dossiers:
            reused_count = len(dossiers)
            body = "\n\n".join(dossiers)
            rem = max(8_000, max_bytes - utf8_len("\n".join(parts)) - 600)
            if utf8_len(body) > rem:
                body = truncate_utf8(body, rem, prefer_boundary=True)
            parts.append(f'<volume_dossiers reused="true" count="{reused_count}">\n{body}\n</volume_dossiers>')
        elif ft_index.spans:
            # 无现成分卷档案时：均匀抽取覆盖全篇首/中/尾各段的原文结构锚点，确保蓝图不偏废中后段
            total_sp = len(ft_index.spans)
            sample_n = min(total_sp, 24)
            if sample_n == total_sp:
                picked = ft_index.spans
            else:
                step = (total_sp - 1) / max(1, sample_n - 1)
                idxs = sorted({int(round(i * step)) for i in range(sample_n)})
                picked = [ft_index.spans[i] for i in idxs if i < total_sp]
            rem = max(6_000, max_bytes - utf8_len("\n".join(parts)) - 600)
            per_sp_bytes = max(350, min(1_800, rem // max(1, len(picked))))
            anchor_lines = []
            for sp in picked:
                excerpt = truncate_utf8(sp.text, per_sp_bytes, prefer_boundary=True)
                anchor_lines.append(f"[{sp.span_id} | 卷{sp.volume_index} | {sp.title}]\n{excerpt}")
            parts.append("<structural_anchors>\n" + "\n\n".join(anchor_lines) + "\n</structural_anchors>")

    parts.append("</document_source_map>")
    out = "\n".join(parts)
    if max_bytes > 0 and utf8_len(out) > max_bytes:
        out = truncate_utf8(out, max(4_000, max_bytes - 40), prefer_boundary=True) + "\n</document_source_map>"
    return out, reused_count


def _retrieve_chapter_verbatim_spans(
    ft_index: FullTextIndex,
    spec: dict,
    ch_no: int,
    total_ch: int,
    *,
    max_tokens: int,
    max_bytes: int,
) -> list[TextSpan]:
    """在超窗口改写阶段二为当前章按需回查 100% 原始 verbatim 正文（显式 span_id + 双语 BM25 + 章节位置兜底）。"""
    queries: list[str] = []
    for q in (spec.get("retrieval_queries") or []):
        qs = str(q or "").strip()
        if qs and qs not in queries:
            queries.append(qs)
    for field in (spec.get("heading"), str(spec.get("source_coverage") or "")[:160], str(spec.get("core_tension") or "")[:140]):
        fs = str(field or "").strip()
        if fs and fs not in queries:
            queries.append(fs)
    span_ids = [str(s).strip() for s in (spec.get("source_span_ids") or []) if str(s).strip()]

    spans = ft_index.retrieve(
        queries=queries,
        span_ids=span_ids,
        top_k=8,
        max_tokens=max_tokens,
        max_bytes=max_bytes,
    )
    if spans or not ft_index.spans:
        return spans

    # 若关键词与编号均未命中（极少见），按本章在全书中的相对区位兜底抽取 100% 原文片段
    n = len(ft_index.spans)
    lo = int(round((ch_no - 1) / max(1, total_ch) * n))
    hi = max(lo + 1, int(round(ch_no / max(1, total_ch) * n)))
    lo = max(0, min(n - 1, lo))
    hi = max(lo + 1, min(n, hi))
    fallback_ids = [ft_index.spans[i].span_id for i in range(lo, min(hi, lo + 3))]
    return ft_index.retrieve(span_ids=fallback_ids, top_k=3, max_tokens=max_tokens, max_bytes=max_bytes)


def _pace_cli_turn(provider: str, cancel_check: Callable[[], bool]) -> None:
    """订阅 CLI 连续多章调用之间插入轻微节流，降低触发每分钟速率限制的概率，同时保持可随时取消。"""
    if provider not in ("claude_cli", "codex_cli", "agy_cli", "gemini_cli"):
        return
    delay = min(2, max(0, int(settings.cli_call_cooldown or 0)))
    if delay <= 0:
        return
    deadline = time.monotonic() + delay
    while time.monotonic() < deadline:
        if cancel_check():
            raise Cancelled()
        time.sleep(min(0.2, max(0.0, deadline - time.monotonic())))


class _RewriteSessionRunner:
    """统一封装三阶段改写的第一层无损会话 / 直读 与 第二层超窗口分卷回查：
    - 第一层（Token 感知无损）：agy_cli / codex_cli 在 Token 预算内时一次性无损灌入 100% 原文并复用 KV 缓存；
      直连 API / 无状态 CLI 在直读 Token 与字节预算内时 100% 原文直读；
    - 第二层（超窗口原文回查）：当原文真正超出单窗口 Token 或字节预算时，自动切换为「全篇编号地图 + 逐章 100% 原文回查」，
      复用前置剖析分卷档案（若有），并在写每一章前实时从本地全文索引调取该章专属的 100% 原始 verbatim 段落；
    - 若持久会话中途过期或 CLI 不支持 resume，自动无缝降级保住已写章节，绝不中断已有进度。
    """

    def __init__(
        self,
        *,
        client: Any,
        provider: str,
        system: str,
        doc_meta: dict,
        text: str,
        source_jobs: list[dict] | None,
        cancel_check: Callable[[], bool],
        on_stage: Callable[[str], None],
    ) -> None:
        self.client = client
        self.provider = provider
        self.model = str(getattr(client, "model", "") or "")
        self.system = system
        self.doc_meta = doc_meta
        self.text = text
        self.source_jobs = source_jobs or []
        self.profile = text_token_profile(text)
        self.doc_header = _build_doc_header(doc_meta, text)
        self.full_doc_block = _build_doc_block(doc_meta, text)
        self.doc_block = self.full_doc_block
        self.compact_map_block = ""
        self.cancel_check = cancel_check
        self.on_stage = on_stage
        self.conv_id: str = ""
        self.all_turns_in_session: bool = False
        self.super_window: bool = False
        self.ft_index: FullTextIndex | None = None
        self.reused_dossiers_count: int = 0
        self.context_mode: str = "full_direct"
        self.context_label: str = "全文无损直读"

        # 评估单窗口无损能力（第一层 Token 感知准入）
        self._has_session = _has_session_api(client) and _session_mode_enabled(provider)
        self._fits_session, _, self._sess_tok_limit = fits_session_lossless(text, provider, self.model)
        self._fits_direct, _, self._dir_tok_limit = fits_direct_lossless(text, provider, self.model)
        self._prompt_budget_bytes = int(getattr(client, "prompt_budget_bytes", 0) or 0)

    def _activate_super_window(self) -> None:
        """进入第二层超窗口改写模式：建立本地 FullTextIndex 与紧凑全篇编号地图。"""
        if self.super_window and self.ft_index is not None:
            return
        self.super_window = True
        self.conv_id = ""
        self.all_turns_in_session = False
        base_tok = self._sess_tok_limit if self._has_session else self._dir_tok_limit
        vol_target = max(4_000, min(int(base_tok * 0.72), 360_000))
        self.ft_index = FullTextIndex(self.text, max_volume_tokens=vol_target)
        map_budget = (
            max(8_000, int(self._prompt_budget_bytes * 0.32))
            if self._prompt_budget_bytes > 0
            else 120_000
        )
        toc_budget = (
            max(4_000, int(self._prompt_budget_bytes * 0.16))
            if self._prompt_budget_bytes > 0
            else 32_000
        )
        self.doc_block, self.reused_dossiers_count = _build_super_window_source_map(
            self.doc_meta,
            self.ft_index,
            source_jobs=self.source_jobs,
            max_bytes=map_budget,
            compact_toc_only=False,
        )
        self.compact_map_block, _ = _build_super_window_source_map(
            self.doc_meta,
            self.ft_index,
            source_jobs=None,
            max_bytes=toc_budget,
            compact_toc_only=True,
        )
        self.context_mode = "super_window_retrieval"
        self.context_label = "超窗分卷地图 + 逐章原文回查"

    def _exceeds_stateless_window(self) -> bool:
        if not self._fits_direct:
            return True
        if self._prompt_budget_bytes > 0 and utf8_len(self.full_doc_block) > int(self._prompt_budget_bytes * 0.58):
            return True
        return False

    def prepare_session(self) -> bool:
        # 1) 支持无损持久会话的客户端：在 Token 上限内优先走 100% 无损持久会话；超窗则直接进第二层超窗逐章原文回查
        if self._has_session:
            if not self._fits_session:
                self.on_stage(
                    f"阶段 0/3：原文约 {self.profile['est_tokens']:,} tokens（{self.profile['lang_hint']}）超出单窗无损上限，"
                    "自动进入超窗口分卷地图 + 逐章原文回查模式…"
                )
                self._activate_super_window()
                return False

            from .cli_llm import (
                ProviderDiscardedError,
                ResumeUnsupportedError,
                SessionExpiredError,
            )

            if self.cancel_check():
                raise Cancelled()
            self.on_stage(
                f"阶段 0/3：正在将完整原文（约 {self.profile['est_tokens']:,} tokens，{self.profile['lang_hint']}）"
                "无损灌入持久上下文（零摘要、零截断）…"
            )
            segments = self.client.split_document_segments(self.text, system=self.system)
            low_model = (self.model or "").lower()
            batch_size = (
                1
                if self.provider != "agy_cli" or any(k in low_model for k in ("carbon", "xhigh", "opus"))
                else 3
            )
            title = str(self.doc_meta.get("title") or "原文")
            try:
                self.conv_id = self.client.ingest_session_segments(
                    system=self.system,
                    doc_title=title,
                    doc_header=self.doc_header,
                    segments=segments,
                    start_index=0,
                    conversation_id="",
                    batch_size=batch_size,
                )
                self.all_turns_in_session = bool(self.conv_id)
                if self.all_turns_in_session:
                    if self.provider == "codex_cli":
                        self.context_mode = "full_thread"
                        self.context_label = "全量无损会话（Codex）"
                    else:
                        self.context_mode = "full_session"
                        self.context_label = "全量无损会话"
                    return True
            except ResumeUnsupportedError:
                self.conv_id = ""
                self.all_turns_in_session = False
            except (SessionExpiredError, ProviderDiscardedError):
                # 上游模型在单会话灌入中连续丢弃响应时，直接切换第二层「全篇编号地图 + 逐章 100% 原文回查」
                self.conv_id = ""
                self.all_turns_in_session = False
                self.on_stage("阶段 0/3：单会话灌入受上游限制，自动切换为「全篇分卷地图 + 逐章 100% 原文回查」精写…")
                self._activate_super_window()
                return False

        # 2) 无状态客户端或持久会话不可用时：判定是否可直读，否则自动切入第二层超窗口逐章原文回查
        if self._exceeds_stateless_window():
            self.on_stage(
                f"阶段 0/3：原文约 {self.profile['est_tokens']:,} tokens（{self.profile['lang_hint']}）超出单次直读上限，"
                "自动建立全文编号索引，采用「全篇地图 + 逐章 100% 原文回查」精写…"
            )
            self._activate_super_window()
            return False

        self.context_mode = "full_direct"
        self.context_label = "全文无损直读"
        return False

    def call(
        self,
        *,
        tool_name: str,
        tool_description: str,
        schema: dict,
        session_prompt: str,
        stateless_prompt_fn: Callable[[int], str],
        document_override: str = "",
        extra_prompt_bytes: int = 0,
    ) -> dict:
        from .cli_llm import (
            ProviderDiscardedError,
            ResumeUnsupportedError,
            SessionExpiredError,
        )

        if self.cancel_check():
            raise Cancelled()
        if self.conv_id:
            try:
                out = self.client.call_tool_in_session(
                    conversation_id=self.conv_id,
                    prompt=session_prompt,
                    tool_name=tool_name,
                    tool_description=tool_description,
                    schema=schema,
                )
                self.conv_id = getattr(self.client, "last_conversation_id", "") or self.conv_id
                _pace_cli_turn(self.provider, self.cancel_check)
                return out
            except (SessionExpiredError, ResumeUnsupportedError, ProviderDiscardedError):
                # 会话过期、上游丢弃或不支持续接时无缝降级：能直读就直读，超窗就切到第二层索引回查，绝不丢已写章节
                self.conv_id = ""
                self.all_turns_in_session = False
                if self._exceeds_stateless_window():
                    self._activate_super_window()
                else:
                    self.context_mode = "full_direct"
                    self.context_label = "全文无损直读（会话降级）"

        doc_to_send = document_override or self.doc_block
        budget = _calc_audit_budget(self.client, doc_to_send, self.system)
        if budget > 0 and extra_prompt_bytes > 0:
            budget = max(8_000, budget - extra_prompt_bytes)
        prompt = stateless_prompt_fn(budget)
        out = self.client.call_tool(
            system=self.system,
            document=doc_to_send,
            prompt=prompt,
            tool_name=tool_name,
            tool_description=tool_description,
            schema=schema,
        )
        _pace_cli_turn(self.provider, self.cancel_check)
        return out


def _execute_multistage_rewrite(
    *,
    client: Any,
    provider: str,
    language: str,
    doc_meta: dict,
    text: str,
    o0: dict,
    multi_model: bool,
    focus: str,
    cancel_check: Callable[[], bool],
    on_stage: Callable[[str], None],
    blueprint_prompt_fn: Callable[..., str],
    audit_dossier_fn: Callable[[int], str],
    source_jobs: list[dict] | None = None,
) -> tuple[dict, dict]:
    """三阶段全量上下文精写主流水线（支持第一层 Token 感知无损会话 + 第二层超窗分卷地图与逐章原文回查）。"""
    system = REWRITE_SYSTEM_PRIMER.format(language=language)
    genre_block = _genre_writing_guide(o0)
    audit_tag = "multi_model_audit" if multi_model else "audit_report"

    runner = _RewriteSessionRunner(
        client=client,
        provider=provider,
        system=system,
        doc_meta=doc_meta,
        text=text,
        source_jobs=source_jobs,
        cancel_check=cancel_check,
        on_stage=on_stage,
    )
    runner.prepare_session()
    prof = runner.profile
    scale = _compute_rewrite_scale(len(text), est_tokens=int(prof["est_tokens"]))

    # ---- 阶段 1/3：全量上下文架构规划与零遗漏篇章蓝图
    if runner.super_window:
        on_stage(
            "阶段 1/3：正在基于全篇分卷编号地图与多模型审计规划全覆盖篇章蓝图（每章绑定原文回查锚点）…"
            if multi_model
            else "阶段 1/3：正在基于全篇分卷编号地图与五阶审计规划全覆盖篇章蓝图（每章绑定原文回查锚点）…"
        )
    else:
        on_stage(
            "阶段 1/3：正在全量通读原文与全部多模型审计档案，规划全覆盖篇章蓝图…"
            if multi_model
            else "阶段 1/3：正在全量通读原文与全部五阶审计批判，规划全覆盖篇章蓝图…"
        )
    blueprint = runner.call(
        tool_name=BLUEPRINT_TOOL_NAME,
        tool_description=BLUEPRINT_TOOL_DESC,
        schema=BLUEPRINT_SCHEMA,
        session_prompt=blueprint_prompt_fn(
            0, est_tokens=int(prof["est_tokens"]), lang_hint=str(prof["lang_hint"]), super_window=runner.super_window,
        ),
        stateless_prompt_fn=lambda b: blueprint_prompt_fn(
            b, est_tokens=int(prof["est_tokens"]), lang_hint=str(prof["lang_hint"]), super_window=runner.super_window,
        ),
    )
    if cancel_check():
        raise Cancelled()

    plan = _normalize_chapter_plan(blueprint, scale)
    total_ch = len(plan)

    def _stateless_audit_block(budget: int, ratio: float = 0.45) -> str:
        if budget > 0:
            cap = max(8_000, int(budget * ratio))
        else:
            # 无硬字节限制的直连 API：若完整审计档案超过 85 KB，阶段 2/3 自动用高密 lean 档案保持响应敏捷且零遗漏核心批判
            raw = audit_dossier_fn(0)
            if utf8_len(raw) <= 85_000:
                return f"<{audit_tag}>\n{raw}\n</{audit_tag}>"
            cap = 85_000
        return f"<{audit_tag}>\n{audit_dossier_fn(cap)}\n</{audit_tag}>"

    # ---- 阶段 2/3：逐章满额深度精写（超窗模式下每章精写前实时回查 100% 原始 verbatim 段落）
    sections: list[dict] = []
    prior_chapters: list[tuple[str, str]] = []
    prev_tail = ""
    written_chars = 0
    verified_span_ids: set[str] = set()

    for spec in plan:
        if cancel_check():
            raise Cancelled()
        ch_no = int(spec["chapter_index"])
        short_hd = spec["heading"][:28]
        progress_suffix = f"（已成文 {written_chars:,} 字）" if written_chars > 0 else ""

        verbatim_block = ""
        doc_override = ""
        extra_bytes = 0
        if runner.super_window and runner.ft_index is not None:
            base_tok = runner._sess_tok_limit if runner._has_session else runner._dir_tok_limit
            ret_max_tok = min(48_000, max(4_000, int(base_tok * 0.30)))
            ret_max_bytes = (
                max(6_000, int(runner._prompt_budget_bytes * 0.36))
                if runner._prompt_budget_bytes > 0
                else 180_000
            )
            spans = _retrieve_chapter_verbatim_spans(
                runner.ft_index, spec, ch_no, total_ch, max_tokens=ret_max_tok, max_bytes=ret_max_bytes,
            )
            if spans:
                for sp in spans:
                    verified_span_ids.add(sp.span_id)
                verbatim_block = runner.ft_index.format_verbatim_block(
                    spans,
                    tag="chapter_verbatim_sources",
                    intro=f"【第 {ch_no}/{total_ch} 章专属回查的 100% 原始核验正文（逐字保真、未经压缩，请直接据以深写本章）】",
                )
                extra_bytes = utf8_len(verbatim_block)
            doc_override = runner.compact_map_block or runner.doc_block
            span_hint = f" · 回查原文 {len(spans)} 段" if spans else ""
            on_stage(f"阶段 2/3：正在深度精写第 {ch_no}/{total_ch} 章《{short_hd}》{span_hint}{progress_suffix}…")
        else:
            on_stage(f"阶段 2/3：正在深度精写第 {ch_no}/{total_ch} 章《{short_hd}》{progress_suffix}…")

        ch_out = runner.call(
            tool_name=CHAPTER_TOOL_NAME,
            tool_description=CHAPTER_TOOL_DESC,
            schema=CHAPTER_SCHEMA,
            session_prompt=_build_chapter_prompt(
                blueprint=blueprint,
                plan=plan,
                chapter_spec=spec,
                prior_chapters=prior_chapters,
                prev_tail=prev_tail,
                genre_block=genre_block,
                focus=focus,
                scale=scale,
                multi_model=multi_model,
                audit_block="",
                verbatim_sources_block=verbatim_block,
            ),
            stateless_prompt_fn=lambda b, _s=spec, _p=list(prior_chapters), _t=prev_tail, _vb=verbatim_block: _build_chapter_prompt(
                blueprint=blueprint,
                plan=plan,
                chapter_spec=_s,
                prior_chapters=_p,
                prev_tail=_t,
                genre_block=genre_block,
                focus=focus,
                scale=scale,
                multi_model=multi_model,
                audit_block=_stateless_audit_block(b, ratio=0.45),
                verbatim_sources_block=_vb,
            ),
            document_override=doc_override,
            extra_prompt_bytes=extra_bytes,
        )
        if cancel_check():
            raise Cancelled()

        final_hd = str(ch_out.get("heading") or spec["heading"]).strip() or spec["heading"]
        final_role = str(ch_out.get("role") or spec["role"]).strip() or spec["role"]
        final_body = str(ch_out.get("content") or "").strip()
        summary = str(ch_out.get("continuity_summary") or "").strip() or f"已完成《{final_hd}》的展开。"

        sections.append({"heading": final_hd, "role": final_role, "content": final_body})
        prior_chapters.append((final_hd, summary))
        written_chars += len(final_body)
        prev_tail = final_body[-650:].strip() if len(final_body) > 650 else final_body

    # ---- 阶段 3/3：全篇定稿审校、摘要精修与幕后审计台账、四阶反身审视
    on_stage(f"阶段 3/3：全篇 {total_ch} 章（约 {written_chars:,} 字）已成稿，正在精修导语摘要并核验审计台账与四阶反身审视…")
    review = runner.call(
        tool_name=REVIEW_TOOL_NAME,
        tool_description=REVIEW_TOOL_DESC,
        schema=REVIEW_SCHEMA,
        session_prompt=_build_review_prompt(
            blueprint=blueprint,
            sections=sections,
            genre_block=genre_block,
            focus=focus,
            multi_model=multi_model,
            audit_block="",
            # 仅当全流程一直在同一会话内运行时免重发定稿正文；否则附带全稿确保审校无遗漏
            manuscript_block="" if runner.all_turns_in_session else _format_manuscript_for_review(sections, 0),
        ),
        stateless_prompt_fn=lambda b: _build_review_prompt(
            blueprint=blueprint,
            sections=sections,
            genre_block=genre_block,
            focus=focus,
            multi_model=multi_model,
            audit_block=_stateless_audit_block(b, ratio=0.35),
            manuscript_block=_format_manuscript_for_review(sections, max(12_000, int(b * 0.50)) if b > 0 else 0),
        ),
    )
    if cancel_check():
        raise Cancelled()

    reconc = blueprint.get("multi_model_reconciliation") or []
    result = {
        "rewritten_title": str(blueprint.get("rewritten_title") or "").strip(),
        "rewritten_subtitle": str(blueprint.get("rewritten_subtitle") or "").strip(),
        "abstract": str(review.get("abstract") or "").strip(),
        "transcendence_thesis": str(blueprint.get("transcendence_thesis") or "").strip(),
        "conceptual_architecture": blueprint.get("conceptual_architecture") or {},
        "audit_transformations": review.get("audit_transformations") or [],
        "multi_model_reconciliation": reconc if multi_model else [],
        "sections": sections,
        "falsifiability_and_open_frontiers": review.get("falsifiability_and_open_frontiers") or [],
        "reflexive_self_critique": review.get("reflexive_self_critique") or {},
        "epistemic_constraints_check": str(review.get("epistemic_constraints_check") or "").strip(),
    }
    rw_fidelity = {
        "context_mode": runner.context_mode,
        "context_label": runner.context_label,
        "lossless": not runner.super_window,
        "quasi_lossless": bool(runner.super_window and len(verified_span_ids) > 0),
        "chars": int(prof["chars"]),
        "est_tokens": int(prof["est_tokens"]),
        "lang_hint": str(prof["lang_hint"]),
        "volumes_count": len(runner.ft_index.volumes) if runner.ft_index else 0,
        "verified_spans": len(verified_span_ids),
        "reused_volume_dossiers": runner.reused_dossiers_count,
    }
    return result, rw_fidelity


def run_job_rewrite(job_id: str, *, provider: str = "", model: str = "", focus: str = "") -> None:
    """在后台线程执行单条剖析记录的三阶段全量深度改写（默认沿用原剖析模型，也支持重新改写时切换执笔模型）。"""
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

    store.mutate(job_id, lambda j: _mark_rw_running(j.setdefault("rewrite", {}), "正在启动三阶段全量上下文深度改写…"))
    try:
        cancel_check = lambda: store.is_rewrite_cancelled(cancel_key)
        if cancel_check():
            raise Cancelled()
        client = make_client(eff_model, eff_provider)
        client.cancel_check = cancel_check
        o0 = ((job.get("orders") or {}).get("0") or {}).get("current") or {}

        def _on_stage(msg: str) -> None:
            store.mutate(job_id, lambda j: _update_rw_stage(j.setdefault("rewrite", {}), msg))

        result, rw_fidelity = _execute_multistage_rewrite(
            client=client,
            provider=eff_provider,
            language=language,
            doc_meta=job.get("document") or {},
            text=text,
            o0=o0,
            multi_model=False,
            focus=focus,
            cancel_check=cancel_check,
            on_stage=_on_stage,
            blueprint_prompt_fn=lambda b, **kw: build_single_rewrite_prompt(
                job, focus=focus, byte_budget=b, char_count=len(text), **kw,
            ),
            audit_dossier_fn=lambda b: _pack_single_audit_dossier(job, byte_budget=b),
            source_jobs=[job],
        )
        if cancel_check():
            raise Cancelled()
        usage = _record_usage(client)
        actual_model = getattr(client, "model", "") or (eff_model or "default")
        body_chars = sum(len(str(s.get("content") or "")) for s in (result.get("sections") or []))

        def _finish(j: dict) -> None:
            rw = j.setdefault("rewrite", {})
            prev = rw.get("result")
            pm = rw.pop("_prev_meta", None) or rw
            hist = list(rw.get("versions") or [])
            if isinstance(prev, dict) and prev.get("sections"):
                max_hist = max((int(v.get("version") or 0) for v in hist if isinstance(v, dict)), default=0)
                raw_prev_v = int(pm.get("version") or 0)
                prev_ver = raw_prev_v if raw_prev_v > max_hist else (max_hist + 1)
                hist.append({
                    "version": prev_ver,
                    "finished_at": pm.get("finished_at") or rw.get("finished_at") or rw.get("updated_at") or store_now(),
                    "provider": pm.get("provider") or eff_provider,
                    "model": pm.get("model") or actual_model,
                    "language": pm.get("language") or language,
                    "focus": pm.get("focus") or "",
                    "usage": pm.get("usage") or {},
                    "fidelity": pm.get("fidelity") or {},
                    "result": prev,
                })
                rw["versions"] = hist[-MAX_REWRITE_VERSIONS:]
            cur_ver = max((int(v.get("version") or 0) for v in (rw.get("versions") or []) if isinstance(v, dict)), default=0) + 1
            rw.update(
                version=cur_ver,
                status="done",
                stage="深度改写已完成",
                provider=eff_provider,
                model=actual_model,
                language=language,
                focus=(focus or "").strip(),
                result=result,
                usage=usage,
                fidelity=rw_fidelity,
                error=None,
                error_kind=None,
                error_detail=None,
                finished_at=store_now(),
                updated_at=store_now(),
            )
            fid_note = f"，{rw_fidelity['context_label']}" + (
                f" · 回查原文 {rw_fidelity['verified_spans']} 段" if rw_fidelity.get("verified_spans") else ""
            )
            j.setdefault("events", []).append({
                "t": store_now(),
                "msg": f"已完成五阶反身全量深度改写 v{cur_ver}（{eff_provider} · {actual_model}，共 {len(result.get('sections') or [])} 章 / 约 {body_chars:,} 字{fid_note}）。",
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
    """在后台线程执行多模型对比的三阶段全量跨模型辩证深度改写。"""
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
        lambda rw: _mark_rw_running(rw, f"正在启动 {len(done_jobs)} 模型跨模型全量深度改写…"),
    )
    try:
        cancel_check = lambda: store.is_rewrite_cancelled(cancel_key)
        if cancel_check():
            raise Cancelled()
        client = make_client(model or None, provider)
        client.cancel_check = cancel_check
        findings = compute_compare_findings(done_jobs)
        o0 = ((done_jobs[0].get("orders") or {}).get("0") or {}).get("current") or {}

        def _on_stage(msg: str) -> None:
            store.update_compare_rewrite(cmp_key, lambda rw: _update_rw_stage(rw, msg))

        result, rw_fidelity = _execute_multistage_rewrite(
            client=client,
            provider=provider,
            language=language,
            doc_meta=done_jobs[0].get("document") or {},
            text=text,
            o0=o0,
            multi_model=True,
            focus=focus,
            cancel_check=cancel_check,
            on_stage=_on_stage,
            blueprint_prompt_fn=lambda b, **kw: build_compare_rewrite_prompt(
                done_jobs, findings=findings, focus=focus, byte_budget=b, char_count=len(text), **kw,
            ),
            audit_dossier_fn=lambda b: _pack_compare_audit_dossier(done_jobs, findings, byte_budget=b),
            source_jobs=done_jobs,
        )
        if cancel_check():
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
                max_hist = max((int(v.get("version") or 0) for v in hist if isinstance(v, dict)), default=0)
                raw_prev_v = int(pm.get("version") or 0)
                prev_ver = raw_prev_v if raw_prev_v > max_hist else (max_hist + 1)
                hist.append({
                    "version": prev_ver,
                    "finished_at": pm.get("finished_at") or rw.get("finished_at") or rw.get("updated_at") or store_now(),
                    "provider": pm.get("provider") or provider,
                    "model": pm.get("model") or actual_model,
                    "language": pm.get("language") or language,
                    "focus": pm.get("focus") or "",
                    "source_models": pm.get("source_models") or source_models,
                    "usage": pm.get("usage") or {},
                    "fidelity": pm.get("fidelity") or {},
                    "result": prev,
                })
                rw["versions"] = hist[-MAX_REWRITE_VERSIONS:]
            cur_ver = max((int(v.get("version") or 0) for v in (rw.get("versions") or []) if isinstance(v, dict)), default=0) + 1
            rw.update(
                version=cur_ver,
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
                fidelity=rw_fidelity,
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


def _update_rw_stage(rw: dict, stage: str) -> None:
    if rw.get("status") in ("queued", "running"):
        rw["status"] = "running"
        rw["stage"] = stage
        rw["updated_at"] = store_now()


def _fail_rw(rw: dict, msg: str, *, kind: str = "error", detail: str = "") -> None:
    pm = rw.pop("_prev_meta", None)
    if isinstance(pm, dict) and isinstance(rw.get("result"), dict):
        for k in ("version", "finished_at", "provider", "model", "language", "focus", "source_models", "usage", "fidelity"):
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
            "fidelity": item.get("fidelity") or {},
            "result": res,
            "latest": False,
        })
    res_cur = rw.get("result")
    if isinstance(res_cur, dict) and res_cur:
        # 若新版本正在排队/运行中，旧已完成版本的元数据保存在 _prev_meta 中，避免被新模型名污染
        use_prev = rw.get("status") in ("queued", "running") and isinstance(rw.get("_prev_meta"), dict)
        meta = rw["_prev_meta"] if use_prev else rw
        max_hist = max((v["version"] for v in out), default=0)
        try:
            raw_cur_v = int(meta.get("version") or 0)
        except (TypeError, ValueError):
            raw_cur_v = 0
        cur_ver = raw_cur_v if raw_cur_v > max_hist else (max_hist + 1)
        out.append({
            "version": cur_ver,
            "finished_at": meta.get("finished_at") or rw.get("finished_at") or rw.get("updated_at"),
            "provider": meta.get("provider") or "",
            "model": meta.get("model") or "",
            "language": meta.get("language") or rw.get("language") or "",
            "focus": meta.get("focus") or "",
            "source_models": meta.get("source_models") if "source_models" in meta else (rw.get("source_models") or []),
            "usage": meta.get("usage") or {},
            "fidelity": meta.get("fidelity") if "fidelity" in meta else (rw.get("fidelity") or {}),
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
        "fidelity": snap.get("fidelity") or {},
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


def format_rewrite_fidelity(fid: dict | None) -> str:
    """将改写上下文保真度信息格式化为人类可读的一行摘要。"""
    if not isinstance(fid, dict) or not fid.get("context_label"):
        return ""
    bits = [str(fid["context_label"])]
    if fid.get("est_tokens"):
        lang = f"，{fid['lang_hint']}" if fid.get("lang_hint") else ""
        bits.append(f"约 {int(fid['est_tokens']):,} tokens{lang}")
    if fid.get("volumes_count") and int(fid["volumes_count"]) > 1:
        bits.append(f"分 {int(fid['volumes_count'])} 卷")
    if fid.get("verified_spans"):
        bits.append(f"逐章回查原文 {int(fid['verified_spans'])} 段")
    return " · ".join(bits)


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
    fid_line = format_rewrite_fidelity(snap.get("fidelity"))
    if fid_line:
        meta_lines.append(f"- 上下文模式：{fid_line}")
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
