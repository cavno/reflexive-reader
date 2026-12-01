"""字段名 → 中文标签。前端与 Markdown 导出共用（通过 /api/framework 下发）。"""

LABELS = {
    # 通用
    "summary": "本阶结论", "text_engagement": "文本在本阶的运作强度", "score": "得分", "note": "说明",
    "evidence": "原文证据", "quote": "引文", "location": "位置", "supports": "支撑",
    "gaps": "缺口与盲区", "revision_notes": "修订说明", "_warnings": "警告",
    # 严格分阶（T8）
    "presence": "原文在场判定", "basis": "判定依据", "quotes": "原文短引",
    "analyst_extensions": "分析者延伸（非原文内容）", "order_structure": "阶次结构判定",
    "order_structure_verdict": "阶次结构判定", "text_reflexivity": "文本自身的反身内容",
    # 0
    "title": "标题", "author": "作者", "medium": "媒介", "adler_kind": "Adler 大类", "genres": "体裁",
    "genre": "体裁", "weight": "权重", "subject_domain": "主题领域", "central_question": "核心问题",
    "thesis": "一句话主旨", "structure_outline": "结构纲要", "part": "部分", "gist": "要旨",
    "key_terms": "关键术语", "order_profile": "五阶画像", "rationale": "理由", "dominant_orders": "主导阶次",
    "analysis_plan": "分析计划", "order": "阶次", "focus": "聚焦", "classification_confidence": "分类置信度",
    "classification_caveats": "分类说明",
    # 1
    "terms": "关键词义", "term": "术语", "definition": "定义/用法", "ambiguity": "歧义",
    "propositions": "命题", "id": "编号", "statement": "表述", "kind": "类型", "role": "角色",
    "arguments": "论证链", "conclusion": "结论", "premises": "前提", "inference": "推理类型",
    "hidden_assumptions": "隐含假设", "evidence_used": "所用证据", "validity": "有效性",
    "soundness": "可靠性", "assessment": "简评", "adler_critiques": "Adler 四种批评",
    "uninformed": "知识不足", "misinformed": "知识错误", "illogical": "不合逻辑", "incomplete": "分析不完整",
    "tests": "检验设计", "target": "对象", "method": "方法", "falsifier": "证伪条件", "verdict": "总体判断",
    # 2
    "state_variables": "状态变量", "name": "名称", "description": "含义", "rules": "生成规则", "rule": "规则",
    "source": "来源", "causal_links": "因果链接", "from": "从", "to": "到", "polarity": "极性", "delay": "时滞",
    "feedback_loops": "反馈回路", "type": "类型", "path": "路径", "story": "运作机制", "dynamics": "情景推演",
    "scenario": "情景", "trajectory": "演化轨迹", "emergent_effect": "涌现效应",
    "unintended_consequences": "非预期后果", "leverage_points": "杠杆点", "point": "要点", "why": "原因",
    "text_model_vs_reconstruction": "文本模型 vs 重建模型",
    # 3
    "uncertain_elements": "待学习对象", "element": "对象", "level": "层级", "current_belief": "当前信念",
    "why_uncertain": "不确定原因", "predictions": "可检验预测", "prediction": "预测", "metric": "指标",
    "horizon": "时间尺度", "signals": "反馈信号", "signal": "信号", "cadence": "频率",
    "update_rules": "更新规则（元规则）", "trigger": "触发条件", "updates": "更新对象",
    "adaptive_policies": "自适应策略", "policy": "策略", "adjusts_on": "调整依据", "guardrail": "护栏",
    "experiments": "主动实验", "design": "设计", "learns": "可学到", "text_self_revision": "文本自身的可修正性",
    "learning_risks": "学习风险", "risk": "风险", "detail": "说明",
    # 4
    "implicit_objective": "隐含目标", "objective_critique": "目标批判", "alternative_objectives": "替代目标",
    "objective": "目标", "beneficiaries": "受益/受损者", "ripple": "向下改写", "stakeholders": "利益相关者",
    "group": "群体", "voice": "声音", "interest": "利益与视角", "definitional_power": "定义权",
    "observer_effects": "观察者效应", "framing_blindspots": "框架盲区", "analysis_audit": "对本分析的自我审计",
    "issue": "问题", "revision_directives": "修订指令", "target_order": "目标阶次", "directive": "指令",
    "reason": "理由", "severity": "严重度", "converged": "已收敛", "open_questions": "开放问题",
    # 综合
    "executive_summary": "总览", "order_matrix": "五阶矩阵", "text_strength": "文本强度",
    "key_finding": "关键发现", "cross_order_insights": "跨阶洞见", "insight": "洞见", "orders": "涉及阶次",
    "tensions": "阶间张力", "evolution_story": "迭代演化", "reading_questions": "重读问题",
    "question": "问题", "next_actions": "下一步",
}
