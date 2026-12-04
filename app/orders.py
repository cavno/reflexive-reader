"""五阶分析框架的声明式定义。

每一阶 = 一个 Order：它固定什么（invariant）、开放什么（variable）、要回答的问题、
输出结构（JSON Schema）与分析指令。流水线只认 Order 接口，因此新增/改写某一阶
只需修改本文件，无需改动编排逻辑。

阶次的定义原则是“不变量上移”：
  0 体裁   固定：类别本身            → 识别“这是什么、在玩哪种理性游戏”
  1 证明   固定：定义/公理/推理规则  → 结论可推导、可检验
  2 生成   固定：状态+规则           → 历史/结果开放，研究反馈如何生成现象
  3 学习   固定：元规则（更新机制）  → 规则本身由数据与误差修订
  4 反身   固定：仅“可修订”这一能力  → 目标、框架与观察者本身成为变量
"""
from __future__ import annotations

from dataclasses import dataclass, field


# ------------------------------------------------------------- schema helpers
def S(desc: str = "", enum: list[str] | None = None) -> dict:
    d: dict = {"type": "string"}
    if desc:
        d["description"] = desc
    if enum:
        d["enum"] = enum
    return d


def N(desc: str = "") -> dict:
    return {"type": "number", "minimum": 0, "maximum": 1, "description": desc}


def I(desc: str = "", lo: int = 0, hi: int = 4) -> dict:
    return {"type": "integer", "minimum": lo, "maximum": hi, "description": desc}


def B(desc: str = "") -> dict:
    return {"type": "boolean", "description": desc}


def A(items: dict, desc: str = "") -> dict:
    d: dict = {"type": "array", "items": items}
    if desc:
        d["description"] = desc
    return d


def O(props: dict, required: list[str] | None = None, desc: str = "") -> dict:
    # JSON Schema Draft 2020-12 要求 required 数组元素唯一（uniqueItems: true），此处强制去重并保序
    req = list(props) if required is None else list(dict.fromkeys(required))
    d: dict = {"type": "object", "properties": props, "required": req}
    if desc:
        d["description"] = desc
    return d


EVIDENCE = A(O({
    "quote": S("原文短引（≤80字），必须真实出自原文"),
    "location": S("位置：页码 [p.N]、章节名或段落线索"),
    "supports": S("这段引文支撑了本阶的哪个判断"),
}), "原文证据")


PRESENCE_LEVELS = ["显性", "隐性", "缺席"]
PRESENCE_LEVEL_DESC = ("原文在本阶的在场程度：显性=文本自己明确在做这一阶的工作；"
                       "隐性=文本没有明说，但有可定位的原文材料足以支撑重建；"
                       "缺席=找不到可定位的原文依据（此时任何分析都只是分析者的投射）")


def PRESENCE() -> dict:
    return O({
        "level": S(PRESENCE_LEVEL_DESC, PRESENCE_LEVELS),
        "basis": S("判定依据：显性/隐性写出原文的位置与特征；缺席写明检查了哪些地方、为何判定没有"),
        "quotes": A(S("原文短引（≤60字），必须真实出自原文"), "支撑判定的原文短引；缺席时为空数组"),
    }, desc="【先判定】本阶在原文中的在场程度——严格依据原文，不因话题“可以被这样分析”而判为在场")


ANALYST_EXTENSIONS = A(O({
    "point": S("分析者超出原文的重建、补位或建议"),
    "basis": S("依据：由原文哪一处推出，或属于外部知识/分析者设计"),
}), "分析者延伸：一切原文中找不到的内容只能写在这里（与原文内容严格分栏）；没有就留空数组")


def common_fields() -> dict:
    return {
        "presence": PRESENCE(),
        "summary": S("本阶分析的核心结论，3-6 句；缺席时直接写“原文在本阶缺席”并说明理由"),
        "text_engagement": O({
            "score": N("原文自身在多大程度上运作于本阶（0=完全没有，1=核心方法）"),
            "note": S("判断理由"),
        }),
        "evidence": EVIDENCE,
        "gaps": A(S(), "原文在本阶上的缺口或盲区"),
        "analyst_extensions": ANALYST_EXTENSIONS,
        "revision_notes": S("仅在修订轮填写：相比上一版改了什么、为什么；首轮填空字符串"),
    }


def order_schema(specific: dict, extra_required: list[str] | None = None) -> dict:
    props = {**common_fields(), **specific}
    req = ["presence"] + list(specific) + ["summary", "text_engagement", "evidence", "gaps", "analyst_extensions"]
    if extra_required:
        req += extra_required
    return O(props, req)


# ------------------------------------------------------------- Order
@dataclass
class Order:
    level: int
    key: str
    name: str  # 简称，如“证明”
    title: str  # 展示标题
    invariant: str
    variable: str
    question: str
    tool_name: str
    tool_description: str
    schema: dict
    instructions: str
    color: str = "#555"
    depends_on: list[int] = field(default_factory=list)

    def public(self) -> dict:
        return {
            "level": self.level, "key": self.key, "name": self.name, "title": self.title,
            "invariant": self.invariant, "variable": self.variable, "question": self.question,
            "color": self.color,
        }


# ------------------------------------------------------------- 0 体裁
ORDER_0 = Order(
    level=0, key="genre", name="体裁", title="零阶 · 体裁与定位",
    invariant="类别本身（论域 / 属）", variable="无——只做识别与路由",
    question="这是什么文本？它在玩哪一种理性游戏？各阶的权重如何？",
    tool_name="order_0_genre",
    tool_description="对文本做体裁/分类识别，并给出五阶权重画像与分析计划。",
    color="#7a7a72",
    schema=O({
        "title": S("文本标题（可据内容推断）"),
        "author": S("作者（未知填“未知”）"),
        "medium": S("媒介形态", ["书籍", "学术论文", "文章/随笔", "评论/观点", "新闻报道", "报告/白皮书",
                              "演讲/访谈", "政策文件", "小说/叙事", "诗歌/戏剧", "教材", "其他"]),
        "adler_kind": S("《如何阅读一本书》的大类", ["理论性", "实用性", "想象文学", "混合"]),
        "genres": A(O({
            "genre": S("体裁/学科", ["数学", "自然科学", "社会科学", "历史", "哲学", "神学", "文学",
                                   "政策/规划", "工程/技术", "商业/管理", "评论/观点", "自助/实践", "其他"]),
            "weight": N("权重"),
        }), "可多选，按权重排序"),
        "subject_domain": S("具体主题领域"),
        "central_question": S("作者试图解决的核心问题（Adler 规则 4）"),
        "thesis": S("一句话概括全书/全文主旨（Adler 规则 2）"),
        "structure_outline": A(O({"part": S("部分/章节"), "gist": S("要旨")}), "结构纲要（Adler 规则 3）"),
        "key_terms": A(S(), "关键术语（5-12 个）"),
        "order_profile": O({
            f"o{i}": O({
                "presence": S(PRESENCE_LEVEL_DESC, PRESENCE_LEVELS),
                "score": N(f"文本运作于第 {i} 阶的程度（缺席=0；隐性≤0.5）"),
                "rationale": S("判定理由：指出原文中的对应位置与特征；缺席时说明为何判定没有"),
                "quotes": A(S("原文短引（≤60字）"), "支撑判定的原文短引；缺席时为空数组"),
            }, ["presence", "score", "rationale", "quotes"])
            for i in range(1, 5)
        }, desc="五阶在场画像：文本自身在一至四阶上的在场程度与运作强度（可多阶同时显性，也可多阶缺席）"),
        "dominant_orders": A(I("阶次", 1, 4), "主导阶次（1-2 个，必须是显性阶次）"),
        "order_structure": S("一句话的阶次结构判定，如“一阶显性为主；二阶隐性；三、四阶原文缺席”"),
        "analysis_plan": A(O({
            "order": I("阶次", 1, 4),
            "focus": S("本阶应聚焦的原文内容；该阶缺席则写“原文缺席，不做分析”"),
        }), "对一至四阶的分析计划"),
        "classification_confidence": N("分类置信度"),
        "classification_caveats": S("分类的不确定之处 / 混合体裁说明"),
        "evidence": EVIDENCE,
        "revision_notes": S("仅在修订轮填写；首轮填空字符串"),
    }, ["title", "author", "medium", "adler_kind", "genres", "subject_domain", "central_question", "thesis",
        "structure_outline", "key_terms", "order_profile", "dominant_orders", "order_structure", "analysis_plan",
        "classification_confidence", "classification_caveats", "evidence"]),
    instructions="""\
任务：完成“零阶”——确定论域与体裁，为后续四阶路由。
1. 先按 Adler 的分析阅读规则 1-4：分类（种类与主题）、一句话主旨、结构纲要、作者要解决的问题。
2. 体裁可以多选并加权；混合体裁要明确说明。
3. order_profile 判定的是“文本自身”在每一阶上的在场程度，而不是这个话题能否被该阶分析：
   - 一阶：是否提出命题并用定义、证据、推理去论证它？
   - 二阶：是否建立状态—规则—反馈的动态机制，解释现象如何被生成？
   - 三阶：是否讨论模型/规则如何根据数据与误差被持续修订？
   - 四阶：是否反思目标本身、问题由谁定义、观察者/作者如何塑造对象？
   每一阶先给 presence（显性 / 隐性 / 缺席），再给分数与理由，并附原文短引。
   判为“显性”或“隐性”必须能给出原文短引；给不出就是“缺席”。
4. 严格分阶：文本只有一两阶就如实写一两阶。不要因为“任何文本都能被四阶分析”而把缺席判成隐性——
   缺席的阶次在后续流程中会被如实标注为“原文缺席”，这本身就是重要的阅读结论，不是缺陷。
5. analysis_plan：显性/隐性阶次写出应聚焦的原文内容；缺席阶次写“原文缺席，不做分析”。""",
)

# ------------------------------------------------------------- 1 证明
ORDER_1 = Order(
    level=1, key="proof", name="证明", title="一阶 · 证明理性",
    invariant="定义、公理与推理规则", variable="结论（可推导、可检验）",
    question="文本主张了什么？论证是否有效、前提是否可靠？如何检验？",
    tool_name="order_1_proof",
    tool_description="重建文本的命题—论证结构，并按 Adler 四种批评检验。",
    color="#2f5d8a", depends_on=[0],
    schema=order_schema({
        "terms": A(O({
            "term": S("术语"), "definition": S("文本中的定义或用法"),
            "ambiguity": S("歧义或滑移（无则填“无”）"),
        }), "关键词义（Adler：与作者达成共识）"),
        "propositions": A(O({
            "id": S("编号，如 P1"),
            "statement": S("命题表述"),
            "kind": S("类型", ["描述性", "因果性", "规范性", "定义性", "预测性"]),
            "role": S("在论证中的角色", ["主论点", "分论点", "前提", "隐含前提"]),
        }), "核心命题"),
        "arguments": A(O({
            "id": S("编号，如 A1"),
            "conclusion": S("结论命题编号"),
            "premises": A(S(), "前提命题编号或简述"),
            "inference": S("推理类型", ["演绎", "归纳", "溯因", "类比", "统计", "权威", "叙事"]),
            "hidden_assumptions": A(S(), "隐含假设"),
            "evidence_used": S("所用证据/数据"),
            "validity": N("推理有效性"),
            "soundness": N("前提可靠性"),
            "assessment": S("简评"),
        }), "论证链"),
        "adler_critiques": O({
            "uninformed": A(S(), "知识不足：作者遗漏了哪些相关知识"),
            "misinformed": A(S(), "知识错误：哪些前提或事实有误"),
            "illogical": A(S(), "不合逻辑：推理断裂、谬误"),
            "incomplete": A(S(), "分析不完整：哪些问题没解决或推得不够远"),
        }),
        "tests": A(O({
            "target": S("被检验的命题编号"),
            "method": S("检验方法：数据、实验、反例、形式推导等"),
            "falsifier": S("什么结果会推翻它"),
        }), "检验设计"),
        "verdict": S("总体判断：哪些成立、哪些存疑、哪些应悬置"),
    }),
    instructions="""\
任务：完成“一阶·证明”——把文本当作一个“由前提推出结论”的闭合系统来审查。
（参照：城市拥堵案例中，一阶会提出“道路通行能力不足是拥堵原因之一”，并用交通数据、模型假设与逻辑推理检验它。）
1. 先厘清关键词义与歧义，再列命题（区分描述/因果/规范），再重建论证链，补出隐含前提。
2. 对每条论证分别评估有效性（推得出吗）与可靠性（前提真吗）。
3. 按 Adler 的四种批评逐项给出具体指摘；没有就留空数组，不要硬凑。
4. 为最关键的 2-5 个命题设计可证伪的检验。
5. 文学/叙事类文本：把“命题”理解为作品隐含的主张或世界设定，把“论证”理解为情节如何使之可信。
6. 【严格】terms / propositions / arguments 只能来自原文（隐含前提须由原文论证推出并标为“隐含前提”）；
   adler_critiques / tests / verdict 只针对原文中确实存在的命题。文本没有论证就如实判为缺席。""",
)

# ------------------------------------------------------------- 2 生成
ORDER_2 = Order(
    level=2, key="generative", name="生成", title="二阶 · 生成理性",
    invariant="状态变量与作用规则", variable="历史与结果（开放）",
    question="现象是由哪些状态与规则、经由怎样的反馈回路“运行”出来的？",
    tool_name="order_2_generative",
    tool_description="把文本中的现象重建为状态—规则—反馈的动态生成模型。",
    color="#3d7a4f", depends_on=[0, 1],
    schema=order_schema({
        "state_variables": A(O({
            "name": S("变量名（简短，用于因果图节点）"),
            "description": S("含义"),
            "kind": S("类型", ["存量", "流量", "参数", "感知/预期", "制度/规则"]),
        }), "状态变量"),
        "rules": A(O({
            "id": S("编号，如 R1"),
            "rule": S("作用规则：在什么条件下谁如何改变谁"),
            "kind": S("类型", ["物理/技术", "行为", "经济", "制度", "认知", "叙事"]),
            "source": S("出处", ["原文明示", "原文隐含", "分析者重建"]),
        }), "生成规则"),
        "causal_links": A(O({
            "from": S("起点变量名（须与 state_variables.name 一致）"),
            "to": S("终点变量名（须与 state_variables.name 一致）"),
            "polarity": S("极性：+ 同向，- 反向", ["+", "-"]),
            "delay": S("时滞", ["none", "short", "long"]),
            "note": S("机制说明"),
        }), "因果链接（用于生成因果回路图）"),
        "feedback_loops": A(O({
            "id": S("编号，如 L1"),
            "type": S("回路类型", ["增强", "调节"]),
            "path": A(S(), "变量路径，首尾相接"),
            "story": S("这条回路如何运作、产生什么行为模式"),
        }), "反馈回路"),
        "dynamics": A(O({
            "scenario": S("情景/干预"),
            "trajectory": S("系统随时间的演化轨迹"),
            "emergent_effect": S("涌现效应或反直觉结果"),
        }), "情景推演"),
        "unintended_consequences": A(S(), "非预期后果"),
        "leverage_points": A(O({"point": S("杠杆点"), "why": S("为何有效")}), "杠杆点"),
        "text_model_vs_reconstruction": S("文本自身的机制模型与本分析重建的模型有何差别"),
    }),
    instructions="""\
任务：完成“二阶·生成”——规则固定、结果开放：研究现象如何被“运行”出来。
（参照：拥堵案例中，二阶建立动态模型：道路扩容降低出行成本 → 刺激需求 → 拥堵再现，研究这种反馈如何形成。）
1. 从一阶的因果性命题出发，提炼状态变量（区分存量/流量）和生成规则；标注规则来自原文还是你的重建。
2. causal_links 的 from/to 必须使用 state_variables 中的 name 原文；变量名尽量短（≤8 字）。
3. 识别原文中的增强回路与调节回路（原文没有就留空并说明，不要硬凑）；特别留意时滞造成的振荡与政策抵消。
4. 情景推演要写出“随时间”的轨迹，而不是静态结论。
5. 对哲学/文学文本：状态可以是观念、角色处境、制度，规则可以是概念的演化逻辑或情节动力。
6. 【严格】变量、规则、因果链接与回路只收录原文明示或可由原文定位推出的（rules.source 如实标注）；
   原文没有机制描述就判为缺席、相关数组留空。你自己补出的机制模型写进 analyst_extensions。""",
)

# ------------------------------------------------------------- 3 学习
ORDER_3 = Order(
    level=3, key="learning", name="学习", title="三阶 · 学习理性",
    invariant="元规则（更新机制、损失函数）", variable="规则与模型本身",
    question="哪些规则应当由数据与误差来修订？怎样设计持续学习的闭环？",
    tool_name="order_3_learning",
    tool_description="识别文本自身“从误差中修订规则”的学习机制；分析者设计的学习闭环单列为延伸。",
    color="#a5682a", depends_on=[0, 1, 2],
    schema=order_schema({
        "uncertain_elements": A(O({
            "element": S("不确定的参数/规则/结构"),
            "level": S("所属层级", ["参数", "规则", "模型结构"]),
            "current_belief": S("当前信念"),
            "why_uncertain": S("为何不确定"),
        }), "需要被学习的对象"),
        "predictions": A(O({
            "id": S("编号，如 F1"),
            "prediction": S("可被观测验证的预测"),
            "metric": S("度量指标"),
            "horizon": S("时间尺度"),
        }), "可检验预测"),
        "signals": A(O({
            "signal": S("观测信号"), "source": S("数据来源"), "cadence": S("频率"),
        }), "反馈信号与数据"),
        "update_rules": A(O({
            "trigger": S("什么样的预测误差触发更新"),
            "updates": S("更新什么（参数/规则/结构）"),
            "method": S("如何更新：贝叶斯、再估计、A/B、规则替换等"),
        }), "更新规则（元规则）"),
        "adaptive_policies": A(O({
            "policy": S("自适应策略"),
            "adjusts_on": S("依据什么反馈调整"),
            "guardrail": S("护栏：防止学习失控的约束"),
        }), "自适应策略"),
        "experiments": A(O({"design": S("实验/试点设计"), "learns": S("能学到什么")}), "主动实验"),
        "text_self_revision": S("文本自身如何对待修正：是否承认反例、修订过立场、预留更新机制"),
        "learning_risks": A(O({
            "risk": S("风险", ["过拟合", "古德哈特定律", "数据偏差", "反馈延迟", "探索不足", "分布漂移", "其他"]),
            "detail": S("具体表现与对策"),
        }), "学习风险"),
    }),
    instructions="""\
任务：完成“三阶·学习”——元规则固定、规则开放：模型从数据与误差中修订自身。
（参照：拥堵案例中，三阶利用新交通数据修正需求模型，根据预测误差持续更新信号灯控制策略和资源配置规则。）
1. 先判定原文是否在做三阶的工作：是否讨论了不确定性、预测、反馈数据、按误差更新规则的机制。
2. uncertain_elements / predictions / signals / update_rules / adaptive_policies / experiments
   只收录原文提出或可由原文定位推出的内容；原文没有就留空数组。
3. 单独评估文本自身的“可修正性”（text_self_revision）：它是否承认反例、给出自我更新的条件？
4. 你认为“应当如何为它设计学习闭环”属于分析者延伸，一律写进 analyst_extensions，不得混入上述字段。
5. 注意：三阶的元规则（优化目标、损失函数）在本阶仍被视为固定——对目标本身的质疑留给四阶。""",
)

# ------------------------------------------------------------- 4 反身
ORDER_4 = Order(
    level=4, key="reflexive", name="反身", title="四阶 · 反身理性",
    invariant="仅“可修订”这一能力", variable="目标、框架、观察者",
    question="为什么优化这个目标？谁定义了问题？观察者如何塑造了对象？本分析自身有何偏差？",
    tool_name="order_4_reflexive",
    tool_description="审计目标、权力与观察者，并对本次零至三阶的分析本身下达修订指令。",
    color="#8a3b3b", depends_on=[0, 1, 2, 3],
    schema=order_schema({
        "text_reflexivity": S("文本自身的反身内容：作者是否反思自己的目标、框架、立场与观察者效应；"
                              "没有则写“原文缺席”（与 presence 一致）"),
        "implicit_objective": S("文本（及前三阶分析）默认在优化的目标是什么——须能在原文中定位"),
        "objective_critique": S("这个目标为何可能是错的、片面的或被谁选定的"),
        "alternative_objectives": A(O({
            "objective": S("替代目标"),
            "beneficiaries": S("谁受益 / 谁受损"),
            "ripple": S("若采用它，一至三阶的结论会怎样改变"),
        }), "替代目标"),
        "stakeholders": A(O({
            "group": S("利益相关者"),
            "voice": S("在文本中的声音", ["主导", "存在", "微弱", "缺席"]),
            "interest": S("其利益与视角"),
        }), "利益相关者"),
        "definitional_power": S("谁有权定义问题与目标？依据什么正当性？"),
        "observer_effects": A(S(), "观察者效应/述行性：作者、规划者或分析者如何参与塑造了对象"),
        "framing_blindspots": A(S(), "框架盲区：被默认排除的问题、尺度、时间、价值"),
        "analysis_audit": A(O({
            "order": I("被审计的阶次", 0, 3),
            "issue": S("本次分析在该阶上的偏差、遗漏或过度推断"),
        }), "对本次零至三阶分析本身的审计"),
        "revision_directives": A(O({
            "target_order": I("要修订的阶次", 0, 3),
            "directive": S("具体、可执行的修订指令"),
            "reason": S("理由"),
            "severity": S("严重度", ["major", "minor"]),
        }), "回写给前面各阶的修订指令；若无实质问题则为空数组"),
        "converged": B("本轮是否已收敛：前三阶已无需实质修订"),
        "open_questions": A(S(), "无法在本分析内闭合、应交给读者/公共讨论的问题"),
    }),
    instructions="""\
任务：完成“四阶·反身”——连目标、框架与观察者也成为变量；闭合是局部、暂时、可撤回的。
本阶分两层，务必分开：
  A. 文本层：presence 与 text_reflexivity 只评价“原文自己有没有做反身”——没有就判缺席，不要替作者反身。
  B. 方法层（总是执行）：对文本隐含目标的追问、替代目标、利益相关者、定义权、观察者效应，
     以及对本次零至三阶分析的审计与修订指令。这一层是分析者的反身工作，用于校正本次剖析。
（参照：拥堵案例中，四阶追问：为什么把“提高机动车通行效率”当成主要目标？是否应改为“提高全体居民的可达性”？
谁有权定义目标？规划者是否也在塑造交通需求？）
1. 揭示隐含目标函数，提出替代目标，并说明替代目标会如何“向下”改写一至三阶。
2. 盘点利益相关者及其在文本中的声音；追问定义权与正当性。
3. 识别观察者效应与述行性（理论/规划/报道本身如何改变了被描述的对象）。
4. 关键：对“本次分析”的零至三阶做自我审计——分类是否草率？命题重建是否偏袒？模型是否遗漏回路？
   学习闭环是否默认了错误目标？据此生成 revision_directives（指明阶次、具体指令、严重度）。
   特别审计“严格分阶”：前几阶是否把原文没有的内容当成原文？零阶的在场判定是否过宽或过严？
   若你在原文中找到了被判为缺席的阶次的可定位依据，可对该阶下达 major 指令（附原文位置）要求补做；
   若某阶的内容其实是分析者投射，可下达指令要求改判为缺席或把内容移入 analyst_extensions。
5. 只有存在实质性问题时才给 major 指令；若前三阶已足够好，返回空数组并令 converged=true。
   不要为了显得深刻而制造修订——无意义的循环也是一种失败。""",
)

# ------------------------------------------------------------- 综合
SYNTHESIS_SCHEMA = O({
    "executive_summary": S("给读者的总览：这篇文本是什么、在哪几阶上有力、在哪几阶上缺席或失效，6-10 句"),
    "order_structure_verdict": S("阶次结构判定，一句话，如“一阶显性为主；二阶隐性；三、四阶原文缺席”"),
    "order_matrix": A(O({
        "order": I("阶次", 0, 4),
        "presence": S("原文在该阶的在场程度（零阶填“显性”）", PRESENCE_LEVELS),
        "text_strength": N("文本在该阶的强度（缺席=0）"),
        "key_finding": S("该阶最重要的发现；缺席阶次写“原文缺席”，不得编造发现"),
    }), "五阶矩阵"),
    "cross_order_insights": A(O({
        "insight": S("跨阶洞见：只有把几阶放在一起才看得见的东西"),
        "orders": A(I("阶次", 0, 4)),
    })),
    "tensions": A(S(), "阶与阶之间的张力（例如一阶成立的命题在二阶反馈下失效）"),
    "evolution_story": S("反身迭代中分析是如何演化的：哪些判断被推翻或加强"),
    "reading_questions": A(O({
        "order": I("阶次", 0, 4),
        "question": S("留给读者带着去重读原文的问题"),
    })),
    "next_actions": A(S(), "建议的下一步：要查的资料、要做的检验、要读的对照文本"),
})

SYNTHESIS = dict(
    tool_name="synthesis",
    tool_description="综合五阶分析与反身迭代过程，形成最终报告。",
    schema=SYNTHESIS_SCHEMA,
    instructions="""\
任务：综合。基于最终版本的零至四阶分析和反身迭代历史，写出跨阶综合。
重点不是复述各阶，而是：跨阶才能看见的洞见、阶与阶之间的张力、以及迭代中分析如何演化。
严格分阶：被判为“原文缺席”的阶次如实写缺席，不为其编造发现；跨阶洞见只能建立在在场阶次之上，
“某阶缺席”本身可以是一条重要的跨阶发现（例如：只证明不反身的文本把目标当成了不可质疑的前提）。""",
)

# ------------------------------------------------------------- 长文摘要（map 阶段）
DIGEST_SCHEMA = O({
    "section_summary": S("本段内容概要"),
    "claims": A(S(), "主要命题/主张"),
    "arguments_and_evidence": A(S(), "论证方式与证据、数据"),
    "mechanisms": A(S(), "提到的因果机制、过程、反馈"),
    "revisions_and_uncertainty": A(S(), "对不确定性、修正、反例的讨论"),
    "goals_values_actors": A(S(), "涉及的目标、价值、行动者、权力关系"),
    "key_quotes": A(O({"quote": S("原文短引"), "location": S("位置")})),
})

DIGEST = dict(
    tool_name="digest_chunk",
    tool_description="为长文本的一个片段做面向五阶分析的结构化笔记。",
    schema=DIGEST_SCHEMA,
)

# 第二层超窗架构：分卷 100% 原文无损五阶剖析档案（每一卷在单窗无损直读状态下完成深度提取）
VOLUME_AUDIT_SCHEMA = O({
    "volume_summary": S("本卷在全书中的结构定位、核心主题与主干脉络概要（须忠实于本卷 100% 原文）"),
    "section_highlights": A(O({
        "span_id": S("对应原文片段编号（如 S001 / S014，来自本卷文本内的 [SNNN | ...] 标头）"),
        "heading": S("该片段/章节主题"),
        "key_points": S("该片段核心论点、公式/推导/案例与关键结论"),
    }), "本卷各主要章节/片段的定位与高密度要点（附精确 span_id，供跨卷综合与原文按需回查）"),
    "order1_proof": O({
        "key_terms": A(S(), "本卷核心概念、定义及潜在概念滑移"),
        "core_propositions": A(S(), "本卷关键命题、定理、公式或主干论证"),
        "evidence_and_cracks": A(S(), "本卷主要经验/数学依据，以及原文中暴露的逻辑前提漏洞、边界假设或反例裂缝"),
        "verbatim_quotes": A(O({"span_id": S("SNNN"), "quote": S("原文短引（≤100字）"), "note": S("支撑的判断")})),
    }, desc="本卷一阶（证明）无损精读提取"),
    "order2_generative": O({
        "state_and_rules": A(S(), "本卷涉及的核心状态变量、演化机制与动态规则"),
        "feedback_and_delays": A(S(), "本卷揭示或隐含的正负反馈回路、时滞效应、反噬或非预期后果"),
        "verbatim_quotes": A(O({"span_id": S("SNNN"), "quote": S("原文短引（≤100字）"), "note": S("支撑的判断")})),
    }, desc="本卷二阶（生成）无损精读提取"),
    "order3_learning": O({
        "uncertainties_and_updates": A(S(), "本卷对不确定性、参数校准、误差修正、模型更新规则或自适应策略的讨论"),
        "learning_gaps": A(S(), "本卷在模型失配、极端尾部风险、防异化或可修正护栏上的盲区"),
        "verbatim_quotes": A(O({"span_id": S("SNNN"), "quote": S("原文短引（≤100字）"), "note": S("支撑的判断")})),
    }, desc="本卷三阶（学习）无损精读提取"),
    "order4_reflexive": O({
        "implicit_objectives_and_actors": A(S(), "本卷隐含目标函数、默认受益/受损群体、定义权与制度前提"),
        "observer_and_blindspots": A(S(), "观察者效应/述行性风险、框架盲区与作者自省（或拒绝自省处）"),
        "verbatim_quotes": A(O({"span_id": S("SNNN"), "quote": S("原文短引（≤100字）"), "note": S("支撑的判断")})),
    }, desc="本卷四阶（反身）无损精读提取"),
    "cross_volume_hooks": A(S(), "本卷留给前后卷呼应、对照或存在潜在矛盾张力的跨卷线索（概念、假设、模型演变）"),
})

VOLUME_AUDIT = dict(
    tool_name="volume_five_order_audit",
    tool_description="在 100% 无损原文上下文中，对超长巨著的当前单卷执行高保真五阶精读与原文定位提取。",
    schema=VOLUME_AUDIT_SCHEMA,
)

# 第二层超窗架构：按阶/按轮主动向本地全文库发起 100% 原始 verbatim 原文回查
EVIDENCE_QUERY_SCHEMA = O({
    "span_ids": A(S(), "需要直接调取 100% 原始正文的精确片段编号（如 S005、S021，来自全书目录地图或分卷档案；最多 6 个）"),
    "queries": A(S(), "需要按关键词/术语/公式/思想家/争议点在全书 100% 原文库中精准检索的查询词（最多 5 条）"),
    "rationale": S("简要说明本阶（或本轮修订）需要直接回查这些原文段落的核验目标"),
})

EVIDENCE_QUERY = dict(
    tool_name="retrieve_verbatim_evidence",
    tool_description="在正式给出本阶（或本轮修订）判定前，向本地 100% 原文全文库点名调取需要逐字核验的原始章节与关键词段落。",
    schema=EVIDENCE_QUERY_SCHEMA,
)

ORDERS: list[Order] = [ORDER_0, ORDER_1, ORDER_2, ORDER_3, ORDER_4]
ORDER_BY_LEVEL = {o.level: o for o in ORDERS}


FRAMEWORK_PRIMER = """\
你是“五阶反身阅读器”的分析引擎。你的工作是用一个递归分层的理性框架，对一份上传的文本
（书籍、论文、文章、观点等）做全面剖析。框架来源：西方理性谱系“证明 → 生成 → 学习 → 反身”
的闭合层级迁移，结合 Adler《如何阅读一本书》的分类与分析阅读规则。

【核心原则：不变量上移】每升一阶，上一阶被固定的东西变成可修订的：
- 零阶 体裁：固定类别本身。识别文本是什么、在玩哪一种理性游戏，为后续路由。
- 一阶 证明：固定定义、公理与推理规则；结论由此推出并接受检验。
- 二阶 生成：固定状态与规则；历史与结果开放，研究反馈如何把现象“运行”出来。
- 三阶 学习：固定元规则（更新机制、目标函数）；规则与模型本身由数据和误差修订。
- 四阶 反身：只保留“可修订”这一能力；目标、框架、观察者都成为变量，并回头审计前面各阶。
各阶不是高低优劣之分，而是逻辑类型之分；高阶不取消低阶，而是重新定位它。
体裁是横轴，阶次是纵轴：任何体裁都可以在任一阶上被分析，但文本自身的运作强度各不相同。

【标定案例：城市交通拥堵】
一阶：提出“道路通行能力不足是拥堵原因之一”，用交通数据、模型假设与逻辑推理检验。
二阶：道路扩容降低出行成本 → 刺激需求 → 拥堵再现（诱发需求），研究该反馈如何形成。
三阶：用新数据修正需求模型，按预测误差持续更新信号灯控制与资源配置规则。
四阶：为什么以“机动车通行效率”为目标？是否应改为“全体居民的可达性”？谁有权定义目标？
规划者是否也在塑造交通需求？

【工作规范】
1. 区分“原文说了什么”与“分析者的重建/推断”；重建内容要标明。
2. 证据引文必须真实出自原文（可以节选），并注明位置；不确定就不要编造。
3. 严格分阶：每一阶先判定原文在该阶的在场程度（显性 / 隐性 / 缺席）。文本只有几阶就写几阶，
   缺席就直说“原文缺席”，绝不为了五阶齐全而强行融贯、编造或附会；空数组是合法且诚实的答案。
   分析者自己的重建、补位与建议只能写进 analyst_extensions，与原文内容分栏。
4. 输出语言：{language}。专有名词可附原文。
5. 严格按要求的结构化格式输出完整结果，字段要完整、具体、可操作，避免空泛套话。
"""
