"""生成内置示例报告 examples/example-traffic.report.json（手工撰写的“理想输出”，用于演示报告结构）。

运行：.venv/bin/python examples/build_traffic_example.py
"""
import json
import time
from pathlib import Path

HERE = Path(__file__).parent
TEXT = (HERE / "example-traffic.txt").read_text(encoding="utf-8")

import sys  # noqa: E402
sys.path.insert(0, str(HERE.parent))
from app.orders import ORDERS  # noqa: E402

EV_SPEED = {"quote": "早晚高峰主干道平均车速已降到每小时 18 公里", "location": "第1段", "supports": "现状数据"}
EV_GROWTH = {"quote": "机动车保有量从 180 万辆增长到 420 万辆，而城市道路总里程只增加了 31%", "location": "第1段", "supports": "供需失衡论据"}
EV_EAST = {"quote": "开通首年高峰车速从 16 公里提升到 29 公里", "location": "第2段", "supports": "扩容有效的证据"}
EV_FALL = {"quote": "后来车速回落到 21 公里，那是因为沿线新开了三个大型楼盘，属于外部因素", "location": "第2段", "supports": "被排除的诱发需求"}
EV_SIGNAL = {"quote": "信号系统每季度根据检测数据重新标定参数，确保持续优化", "location": "第3段", "supports": "文本中唯一的学习机制"}
EV_GOAL = {"quote": "衡量成败的标准只有一个：高峰时段机动车平均车速", "location": "第4段", "supports": "单一目标函数"}

o0 = {
    "title": "治堵，先要把路修够", "author": "未知（市政评论）", "medium": "评论/观点", "adler_kind": "实用性",
    "genres": [{"genre": "政策/规划", "weight": 0.7}, {"genre": "评论/观点", "weight": 0.3}],
    "subject_domain": "城市交通拥堵治理",
    "central_question": "城市拥堵的原因是什么、应当如何治理？",
    "thesis": "拥堵的根本原因是道路通行能力不足，应以大规模扩容为主、智慧信号为辅，把高峰车速提到 30 公里/小时。",
    "structure_outline": [
        {"part": "第1段", "gist": "以车辆增长与道路增长的落差论证“通行能力不足”"},
        {"part": "第2段", "gist": "以东环路拓宽为证据反驳“越修越堵”，把车速回落归为外部因素"},
        {"part": "第3段", "gist": "提出自适应信号灯作为辅助手段，含季度参数标定"},
        {"part": "第4段", "gist": "确立唯一评价标准（高峰车速）并给出五年扩容目标"},
    ],
    "key_terms": ["通行能力", "拥堵", "扩容", "外部因素", "智慧信号", "高峰车速", "民生工程"],
    "order_profile": {
        "o1": {"score": 0.75, "rationale": "全文以数据+因果断言为主干，是典型的一阶论证文本。"},
        "o2": {"score": 0.2, "rationale": "提到了车速回落，却主动把反馈机制排除在模型之外。"},
        "o3": {"score": 0.3, "rationale": "信号灯“每季度重新标定参数”是唯一的学习闭环，且限于参数层。"},
        "o4": {"score": 0.05, "rationale": "目标被直接宣布为“唯一标准”，没有任何对目标本身的反思。"},
    },
    "dominant_orders": [1],
    "analysis_plan": [
        {"order": 1, "focus": "检验“通行能力不足是根本原因”这一因果命题及东环路证据的有效性。"},
        {"order": 2, "focus": "以透镜补位：重建被文本排除的诱发需求与土地开发反馈。"},
        {"order": 3, "focus": "把季度标定扩展为对需求模型与投资规则的误差驱动更新。"},
        {"order": 4, "focus": "审视“机动车车速”作为唯一目标的正当性及定义权。"},
    ],
    "classification_confidence": 0.88,
    "classification_caveats": "兼具政策建议与舆论动员色彩；修辞性结论（“再清楚不过”）多于论证。",
    "evidence": [EV_GROWTH, EV_GOAL],
    "revision_notes": "",
}

o1_v0 = {
    "summary": "文本的核心命题是“拥堵的根本原因是通行能力不足”。论据是车辆增速远超道路增速和东环路首年提速。推理在“原因之一”层面大体成立，但从“原因之一”跳到“根本原因”缺少论证；东环路证据只取了有利时点，并把不利数据归为外部因素。",
    "text_engagement": {"score": 0.75, "note": "有数据、有因果断言、有反驳，是标准的一阶论证结构。"},
    "terms": [
        {"term": "通行能力", "definition": "道路单位时间可通过的车辆数（文中以里程代理）", "ambiguity": "用“道路里程”代替“通行能力”，忽略交叉口、信号和网络结构。"},
        {"term": "拥堵", "definition": "高峰车速低", "ambiguity": "只看机动车车速，不含公交、步行的出行时间。"},
        {"term": "外部因素", "definition": "与扩容无关的需求增长", "ambiguity": "沿线楼盘开发是否“外部”，正是争议所在。"},
    ],
    "propositions": [
        {"id": "P1", "statement": "拥堵的根本原因是道路通行能力不足", "kind": "因果性", "role": "主论点"},
        {"id": "P2", "statement": "车辆增长速度远超道路里程增长速度", "kind": "描述性", "role": "前提"},
        {"id": "P3", "statement": "东环路拓宽后首年高峰车速显著提升", "kind": "描述性", "role": "前提"},
        {"id": "P4", "statement": "扩容能有效缓解拥堵", "kind": "因果性", "role": "分论点"},
        {"id": "P5", "statement": "车速回落源于与扩容无关的外部因素", "kind": "因果性", "role": "前提"},
        {"id": "P6", "statement": "道路里程可以代表通行能力", "kind": "定义性", "role": "隐含前提"},
        {"id": "P7", "statement": "应以新增快速路和拓宽主干道为主要治堵手段", "kind": "规范性", "role": "主论点"},
    ],
    "arguments": [
        {"id": "A1", "conclusion": "P1", "premises": ["P2", "P6"], "inference": "归纳",
         "hidden_assumptions": ["需求是外生给定的", "其他原因（定价、用地、公交）不重要"],
         "evidence_used": "十年车辆与道路增长对比", "validity": 0.45, "soundness": 0.6,
         "assessment": "能支持“供需失衡是原因之一”，不能支持“根本原因”。"},
        {"id": "A2", "conclusion": "P4", "premises": ["P3", "P5"], "inference": "归纳",
         "hidden_assumptions": ["首年数据能代表长期效果"], "evidence_used": "东环路单一案例",
         "validity": 0.4, "soundness": 0.35, "assessment": "单案例且截断时点；P5 未经论证。"},
        {"id": "A3", "conclusion": "P7", "premises": ["P1", "P4"], "inference": "演绎",
         "hidden_assumptions": ["扩容的成本与机会成本可忽略"], "evidence_used": "无",
         "validity": 0.7, "soundness": 0.35, "assessment": "形式上通顺，但前提不牢。"},
    ],
    "adler_critiques": {
        "uninformed": ["未提及诱发需求（induced demand）的实证文献"],
        "misinformed": ["以道路里程代替通行能力"],
        "illogical": ["从“原因之一”滑向“根本原因”", "把不利数据归为外部因素以保护结论（特设性辩护）"],
        "incomplete": ["未比较拥堵收费、公交优先等替代方案的效果"],
    },
    "tests": [
        {"target": "P4", "method": "对东环路做 5 年以上中断时间序列分析，并选取未扩容的相似走廊作对照（双重差分）", "falsifier": "3 年后车速回到扩容前水平且对照组无此变化"},
        {"target": "P1", "method": "按路段比较供需比与拥堵指数，控制定价、公交覆盖、用地密度", "falsifier": "控制其他变量后供需比的解释力很弱"},
    ],
    "verdict": "P2、P3 作为事实大体可信；P1 应降级为“原因之一”；P4 与 P5 证据不足，应暂停判断，等检验结果再定。",
    "gaps": ["没有因果识别设计", "没有长期数据"],
    "evidence": [EV_GROWTH, EV_EAST, EV_FALL],
    "revision_notes": "",
}

o1_v1 = dict(o1_v0)
o1_v1.update({
    "summary": "核心命题 P1 只能作为“原因之一”成立。修订后把 P5 重新定位：沿线楼盘开发很可能是扩容带来可达性提升后的内生结果，不是外部因素。因此东环路案例从“扩容有效”的证据，变成了“扩容效果被诱发需求部分抵消”的证据。",
    "adler_critiques": {
        **o1_v0["adler_critiques"],
        "misinformed": ["以道路里程代替通行能力", "把内生的土地开发误判为外部因素"],
    },
    "verdict": "P1 降级为“原因之一”；P4 修正为“扩容只有短期效果，长期会被需求部分抵消（29→21 公里）”；P5 被推翻。",
    "revision_notes": "根据四阶指令：①把 P5 从“前提”改判为“被推翻的前提”，理由是楼盘开发与扩容之间存在可达性传导；②A2 的可靠性从 0.35 降为 0.2；③补充“扩容后 2~5 年回落比例”作为检验指标。",
})
o1_v1["arguments"] = [dict(a) for a in o1_v0["arguments"]]
o1_v1["arguments"][1]["soundness"] = 0.2

o2_v0 = {
    "summary": "重建出两条核心回路：拥堵本身抑制需求的调节回路 L1，以及扩容降低出行成本、诱发需求、拥堵再现的抵消回路 L2（政策阻力）。文本只看到了“扩容 → 车速上升”这一条直线因果。",
    "text_engagement": {"score": 0.2, "note": "文本没有反馈思维，回落数据被当作噪声处理。"},
    "state_variables": [
        {"name": "道路容量", "description": "有效通行能力", "kind": "存量"},
        {"name": "拥堵", "description": "高峰延误水平", "kind": "存量"},
        {"name": "出行成本", "description": "时间+货币的广义成本", "kind": "感知/预期"},
        {"name": "机动车需求", "description": "高峰机动车出行量", "kind": "流量"},
        {"name": "扩容投资", "description": "新增/拓宽道路的投入", "kind": "流量"},
    ],
    "rules": [
        {"id": "R1", "rule": "需求超过容量时延误非线性上升", "kind": "物理/技术", "source": "分析者重建"},
        {"id": "R2", "rule": "出行成本下降时，被抑制的出行、换路和改换方式的出行会回流", "kind": "行为", "source": "分析者重建"},
        {"id": "R3", "rule": "拥堵越严重，扩容投资的政治压力越大", "kind": "制度", "source": "原文（隐含）"},
    ],
    "causal_links": [
        {"from": "机动车需求", "to": "拥堵", "polarity": "+", "delay": "none", "note": "R1"},
        {"from": "拥堵", "to": "出行成本", "polarity": "+", "delay": "none", "note": ""},
        {"from": "出行成本", "to": "机动车需求", "polarity": "-", "delay": "short", "note": "R2"},
        {"from": "拥堵", "to": "扩容投资", "polarity": "+", "delay": "long", "note": "R3"},
        {"from": "扩容投资", "to": "道路容量", "polarity": "+", "delay": "long", "note": "建设周期"},
        {"from": "道路容量", "to": "拥堵", "polarity": "-", "delay": "none", "note": ""},
    ],
    "feedback_loops": [
        {"id": "L1", "type": "调节", "path": ["机动车需求", "拥堵", "出行成本", "机动车需求"], "story": "拥堵本身会抑制需求，形成自我限制的“拥堵均衡”。"},
        {"id": "L2", "type": "调节", "path": ["拥堵", "扩容投资", "道路容量", "拥堵"], "story": "扩容在短期内降低拥堵，但会经由 L1 释放被抑制的需求，效果被抵消。"},
    ],
    "dynamics": [
        {"scenario": "东环路拓宽", "trajectory": "第1年车速大幅上升（16→29），第2~4年需求回流，车速回落到 21", "emergent_effect": "车速最终停在比原先略高的新均衡，而车流总量更大"},
    ],
    "unintended_consequences": ["机动车出行占比上升", "扩容投资被锁定在不断加码的路径上"],
    "leverage_points": [{"point": "出行成本中的价格部分（拥堵收费）", "why": "直接作用于 R2，不会诱发需求"}],
    "text_model_vs_reconstruction": "文本的模型是“容量 → 车速”的单向直线；重建模型显示车速由需求与容量共同决定，需求是内生的。",
    "gaps": ["未纳入土地开发与公共交通"],
    "evidence": [EV_EAST, EV_FALL],
    "revision_notes": "",
}

o2_v1 = json.loads(json.dumps(o2_v0, ensure_ascii=False))
o2_v1["summary"] = "修订后加入土地开发回路 L3 和公交衰退回路 L4。扩容不仅会释放被抑制的需求，还会通过可达性提升带动沿线开发，长期制造新需求；同时机动车出行增多会挤压公交客流，形成“越修越依赖小汽车”的增强回路。这正是文本称作“外部因素”的那三个楼盘的生成机制。"
o2_v1["state_variables"] += [
    {"name": "沿线开发", "description": "沿线住宅与商业开发强度", "kind": "存量"},
    {"name": "公交吸引力", "description": "公交相对小汽车的竞争力", "kind": "感知/预期"},
]
o2_v1["causal_links"] += [
    {"from": "道路容量", "to": "沿线开发", "polarity": "+", "delay": "long", "note": "可达性资本化"},
    {"from": "沿线开发", "to": "机动车需求", "polarity": "+", "delay": "long", "note": "三个大型楼盘"},
    {"from": "机动车需求", "to": "公交吸引力", "polarity": "-", "delay": "long", "note": "客流流失→班次减少"},
    {"from": "公交吸引力", "to": "机动车需求", "polarity": "-", "delay": "long", "note": ""},
]
o2_v1["feedback_loops"] += [
    {"id": "L3", "type": "增强", "path": ["道路容量", "沿线开发", "机动车需求", "拥堵", "扩容投资", "道路容量"], "story": "扩容带动开发，开发制造需求，需求又要求再扩容。"},
    {"id": "L4", "type": "增强", "path": ["机动车需求", "公交吸引力", "机动车需求"], "story": "公交客流流失导致服务变差，更多人转向小汽车。"},
]
o2_v1["leverage_points"] += [{"point": "用地与交通一体规划（TOD）", "why": "切断 L3，让开发需求落在公交走廊上"}]
o2_v1["revision_notes"] = "根据四阶指令新增“沿线开发”“公交吸引力”两个变量和 L3、L4 两条增强回路；同时随一阶修订，把 P5 的楼盘开发纳入模型内部。"

o3_v0 = {
    "summary": "文本唯一的学习机制是信号灯参数的季度标定，属于参数层学习，且以车速为损失函数。建议把学习对象扩展到需求弹性和投资规则，用扩容后的预测误差来修订“是否继续扩容”的决策规则。",
    "text_engagement": {"score": 0.3, "note": "有闭环，但只在参数层。"},
    "uncertain_elements": [
        {"element": "需求对出行成本的弹性", "level": "参数", "current_belief": "文本隐含为 0", "why_uncertain": "各城市实证差异大"},
        {"element": "扩容→开发的传导强度", "level": "规则", "current_belief": "未建模", "why_uncertain": "取决于土地政策"},
        {"element": "需求模型结构", "level": "模型结构", "current_belief": "固定 OD 矩阵", "why_uncertain": "忽略方式转移"},
    ],
    "predictions": [
        {"id": "F1", "prediction": "新扩容走廊 3 年内车流增幅 ≥ 容量增幅的 50%", "metric": "断面流量/容量", "horizon": "3年"},
        {"id": "F2", "prediction": "自适应信号使路口延误下降 10~15%", "metric": "路口平均延误", "horizon": "6个月"},
    ],
    "signals": [
        {"signal": "断面流量与车速", "source": "线圈/卡口数据", "cadence": "实时"},
        {"signal": "沿线新开发面积", "source": "规划许可数据", "cadence": "季度"},
    ],
    "update_rules": [
        {"trigger": "F1 实际增幅显著高于预测", "updates": "需求弹性参数", "method": "贝叶斯更新，并把结果写入后续项目评估"},
        {"trigger": "连续两年需求弹性后验 > 0.6", "updates": "投资决策规则", "method": "暂停同类扩容，转为需求管理试点"},
    ],
    "adaptive_policies": [
        {"policy": "自适应信号配时", "adjusts_on": "实时车流", "guardrail": "行人最短绿灯时间不得被压缩"},
    ],
    "experiments": [{"design": "在两条走廊对比“扩容”与“公交专用道+错峰”方案", "learns": "不同干预的需求响应"}],
    "text_self_revision": "文本把不利数据归为外部因素，等于关闭了自身的修正通道。",
    "learning_risks": [
        {"risk": "古德哈特定律", "detail": "以车速为唯一损失函数，信号优化可能牺牲行人和公交。"},
    ],
    "gaps": ["没有定义何种证据会让作者改变主张"],
    "evidence": [EV_SIGNAL, EV_FALL],
    "revision_notes": "",
}
o3_v1 = json.loads(json.dumps(o3_v0, ensure_ascii=False))
o3_v1["signals"].append({"signal": "公交客流与班次", "source": "公交 IC 卡数据", "cadence": "月度"})
o3_v1["update_rules"].append({"trigger": "L3 回路的开发传导系数显著为正", "updates": "模型结构：把用地作为内生变量", "method": "结构替换 + 回测"})
o3_v1["learning_risks"].append({"risk": "其他", "detail": "评估指标里同时记录可达性（30 分钟可达岗位数），但本阶不替换目标，只把它作为监测项，目标的取舍留给四阶。"})
o3_v1["revision_notes"] = "随二阶新增回路，增加公交客流信号和“用地内生化”的结构更新规则；按四阶的 minor 指令，把可达性列为监测指标。"

o4_r1 = {
    "summary": "文本的目标函数是“高峰机动车车速”，这把交通问题定义成了小汽车的移动问题。本分析的前三阶虽然批评了文本，却在一定程度上沿用了它的框架：一阶把楼盘开发当作争议点而不是机制，二阶缺少土地开发回路，三阶的学习闭环仍以车速为损失函数。",
    "text_engagement": {"score": 0.05, "note": "目标被宣布为唯一标准，没有任何反思。"},
    "implicit_objective": "最大化高峰时段机动车平均车速",
    "objective_critique": "车速只衡量已经开车的人的体验，忽略了不开车的人（老人、儿童、低收入者），也忽略了出行距离被拉长的问题。车速上升可能伴随可达性下降。",
    "alternative_objectives": [
        {"objective": "全体居民 30 分钟可达的岗位与服务数量", "beneficiaries": "受益：公交与步行人群；受损：长距离驾车通勤者", "ripple": "一阶的核心命题变成“可达性不足的原因是什么”；二阶的杠杆点转向用地混合；三阶的损失函数随之替换"},
        {"objective": "人均出行时间与碳排放的加权最小化", "beneficiaries": "受益：全体与后代", "ripple": "扩容的净收益可能由正转负"},
    ],
    "stakeholders": [
        {"group": "驾车通勤者", "voice": "主导", "interest": "车速"},
        {"group": "公交与步行出行者", "voice": "缺席", "interest": "可达性与安全"},
        {"group": "沿线开发商", "voice": "缺席", "interest": "土地增值，是扩容的隐性受益者"},
        {"group": "沿线居民", "voice": "缺席", "interest": "噪声、拆迁与社区割裂"},
    ],
    "definitional_power": "目标由文本（规划话语）单方面宣布为“唯一标准”，没有公共协商程序；“民生工程”的修辞把特定群体的利益表述成了全体利益。",
    "observer_effects": ["规划者以车速为 KPI，会系统性地生产出更多机动车需求（述行性）", "把开发称为“外部因素”，使规划者不必为自己引发的需求承担责任"],
    "framing_blindspots": ["时间尺度只看首年", "空间尺度只看单条走廊", "完全没有提到价格工具"],
    "analysis_audit": [
        {"order": 1, "issue": "把 P5 当成证据不足，而没有指出它在机制上是错误的"},
        {"order": 2, "issue": "模型缺少土地开发与公交两条长期回路"},
        {"order": 3, "issue": "学习闭环默认了车速目标，没有监测可达性"},
    ],
    "revision_directives": [
        {"target_order": 1, "directive": "重新评估 P5：楼盘开发是否由扩容引发的可达性提升所致？若是，应推翻 P5 并重估 A2", "reason": "一阶目前只说证据不足，没有触及机制", "severity": "major"},
        {"target_order": 2, "directive": "加入“沿线开发”和“公交吸引力”变量，补出相应回路", "reason": "长期动态由这两条回路主导", "severity": "major"},
        {"target_order": 3, "directive": "把可达性列为监测指标（目标是否替换由四阶讨论）", "reason": "避免学习闭环被单一目标锁定", "severity": "minor"},
    ],
    "converged": False,
    "open_questions": ["谁有权决定城市交通的目标函数？", "扩容带来的土地增值应否用于补偿公交？"],
    "gaps": [],
    "evidence": [EV_GOAL, EV_FALL],
    "revision_notes": "",
}
o4_r2 = json.loads(json.dumps(o4_r1, ensure_ascii=False))
o4_r2.update({
    "summary": "第 1 轮的三条指令都已落实：一阶推翻了 P5，二阶补上了 L3、L4 两条增强回路，三阶加入了可达性监测。前三阶已无需实质修订。剩下的是目标选择问题（车速还是可达性），这属于价值判断，应当交给公共讨论，不能由本分析替读者决定。",
    "analysis_audit": [{"order": 3, "issue": "可达性目前只是监测项，这是有意保留的，不算缺陷"}],
    "revision_directives": [],
    "converged": True,
    "revision_notes": "核查了第 1 轮的指令，全部落实，修订没有引入新的矛盾。",
})

synthesis = {
    "executive_summary": "这是一篇以一阶论证为主的政策评论：数据真实，但用“根本原因”替换了“原因之一”。二阶重建显示，文本称作“外部因素”的楼盘开发，正是扩容引发的增强回路，东环路的车速回落是诱发需求的典型轨迹。三阶上，文本唯一的学习机制是信号参数标定，而它把不利证据外部化，等于关闭了自我修正的通道。四阶揭示，所有问题的根源在于把“机动车车速”当作唯一目标；换成“全体居民可达性”后，一至三阶的结论都会被改写。",
    "order_matrix": [
        {"order": 0, "text_strength": 0.88, "key_finding": "实用性政策评论，以一阶论证为主"},
        {"order": 1, "text_strength": 0.75, "key_finding": "P1 降级为原因之一，P5 被推翻"},
        {"order": 2, "text_strength": 0.2, "key_finding": "文本缺席的增强回路 L3 主导长期动态"},
        {"order": 3, "text_strength": 0.3, "key_finding": "只有参数层学习，且不利证据被外部化"},
        {"order": 4, "text_strength": 0.05, "key_finding": "单一车速目标是所有盲区的源头"},
    ],
    "cross_order_insights": [
        {"insight": "一阶里的“特设性辩护”（把不利数据称为外部因素）在二阶看就是一条被删掉的反馈回路：逻辑上的缺陷对应着模型上的缺口。", "orders": [1, 2]},
        {"insight": "三阶的学习闭环越高效，若目标错了，就会越快地把城市推向小汽车依赖，这就是古德哈特定律在系统层面的表现。", "orders": [3, 4]},
    ],
    "tensions": ["一阶中成立的“扩容首年提速”，在二阶的时间尺度上被抵消"],
    "evolution_story": "第 1 轮审计发现分析本身也沿用了文本的框架，于是一阶推翻了 P5，二阶补上了土地与公交两条回路，三阶加入了可达性监测。第 2 轮审计确认收敛，并把目标选择作为开放问题交还给读者。",
    "reading_questions": [
        {"order": 1, "question": "作者在什么证据面前会改变主张？"},
        {"order": 2, "question": "东环路车速从 29 回落到 21，这条轨迹是由哪些回路生成的？"},
        {"order": 4, "question": "如果你不开车，这篇文章里有你的位置吗？"},
    ],
    "next_actions": ["获取东环路 2019–2025 年逐年车速与流量数据", "对照阅读诱发需求的实证研究（如 Duranton & Turner, 2011）"],
}

orders = {
    "0": {"versions": [{"round": 0, "output": o0, "directives": [], "upstream_changed": []}]},
    "1": {"versions": [
        {"round": 0, "output": o1_v0, "directives": [], "upstream_changed": []},
        {"round": 1, "output": o1_v1, "directives": [o4_r1["revision_directives"][0]], "upstream_changed": []},
    ]},
    "2": {"versions": [
        {"round": 0, "output": o2_v0, "directives": [], "upstream_changed": []},
        {"round": 1, "output": o2_v1, "directives": [o4_r1["revision_directives"][1]], "upstream_changed": [1]},
    ]},
    "3": {"versions": [
        {"round": 0, "output": o3_v0, "directives": [], "upstream_changed": []},
        {"round": 1, "output": o3_v1, "directives": [o4_r1["revision_directives"][2]], "upstream_changed": [1, 2]},
    ]},
    "4": {"versions": [
        {"round": 1, "output": o4_r1, "directives": [], "upstream_changed": []},
        {"round": 2, "output": o4_r2, "directives": [], "upstream_changed": []},
    ]},
}
for slot in orders.values():
    slot["current"] = slot["versions"][-1]["output"]

t = time.time() - 86400
job = {
    "id": "example-traffic", "created_at": t, "updated_at": t, "status": "done", "stage": "完成", "progress": 1.0,
    "error": None, "options": {"max_rounds": 3, "model": "（示例：手工撰写）"},
    "document": {"title": "治堵，先要把路修够", "source": "example-traffic.txt", "media_type": "text",
                 "char_count": len(TEXT), "meta": {}, "excerpt": TEXT[:1200]},
    "framework": [o.public() for o in ORDERS],
    "events": [{"t": t, "msg": "内置示例：展示五阶剖析与一轮反身回写。", "level": "info"}],
    "orders": orders,
    "rounds": [
        {"round": 1, "converged": False, "directives": o4_r1["revision_directives"], "revised_orders": [1, 2, 3]},
        {"round": 2, "converged": True, "directives": [], "revised_orders": [], "stop_reason": "四阶判定已收敛"},
    ],
    "synthesis": synthesis, "usage": {},
}
(HERE / "example-traffic.report.json").write_text(json.dumps(job, ensure_ascii=False, indent=1), encoding="utf-8")
print("written", HERE / "example-traffic.report.json")
