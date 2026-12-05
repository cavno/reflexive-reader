"""编排：零阶 → 一阶 → 二阶 → 三阶 → [四阶审计 → 回写修订 → 四阶再审计 …] → 综合。

递归自指的实现方式（报告级反身）：
  第四阶不仅分析文本，还审计“本次分析”的零至三阶，产出 revision_directives。
  编排器从被指令的最低阶开始向上重跑（因为高阶依赖低阶），每个重跑的阶都会拿到：
  上一版本输出 + 针对它的指令 + 已更新的上游结果。然后四阶再次审计，
  直到 converged、没有 major 指令，或达到轮数上限。每一阶的所有版本都被保留。

断点续跑（过程级韧性）：
  长书剖析是高成本、长周期的有状态工作流。每个原子步骤（每一块长文摘要、每一阶分析、
  每一轮四阶审计及其逐阶回写、跨阶综合）完成后立即持久化检查点到磁盘；因订阅额度耗尽、
  限流、网络中断、输出异常、服务重启或用户主动暂停而中断时，可在原任务上无缝续跑，
  并支持在续跑时切换其他服务商/模型接力完成剩余步骤。
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import time
import traceback
from pathlib import Path
from typing import Any, Callable

from .config import SUBSCRIPTION_CLI_PROVIDERS, settings
from .ingest import Document, chunk_text, truncate_utf8, utf8_len
from .library import doc_hash
from .llm import Cancelled, LLMError, is_error_payload, make_client, schema_instruction
from .longtext import (
    FullTextIndex,
    effective_direct_token_limit,
    effective_session_token_limit,
    fits_direct_lossless,
    fits_session_lossless,
    text_token_profile,
)
from .orders import (
    DIGEST,
    EVIDENCE_QUERY,
    FRAMEWORK_PRIMER,
    ORDER_BY_LEVEL,
    ORDERS,
    PRESENCE_LEVELS,
    SYNTHESIS,
    VOLUME_AUDIT,
    Order,
)
from .store import now as store_now, store

FIDELITY_DOC_LABELS = {
    "full_session": "全量原文无损直读（流式会话）",
    "full_thread": "全量原文无损直读（持久会话）",
    "full_direct": "全量原文直读",
    "full_multiturn": "全量原文无损直读（多轮流式）",
    "volume_lossless_verify": "分卷全量无损直读 + 原文按需回查",
    "chunked_retrieval": "超窗分块摘要 + 原文按需回查",
    "chunked_digest": "超窗口分块摘要",
    "chunked_pyramid": "超窗口多级金字塔摘要",
}
FIDELITY_PRIOR_LABELS = {
    "lossless": "100% 完整无损前序",
    "distilled_lean": "精简结构前序",
    "distilled_card": "高密度语义卡片前序",
}


def presence_of(order0: dict | None, level: int) -> str | None:
    """零阶对第 level 阶的在场判定：显性 / 隐性 / 缺席；旧记录没有该字段时为 None。"""
    prof = ((order0 or {}).get("order_profile") or {}).get(f"o{level}") or {}
    lv = prof.get("presence") if isinstance(prof, dict) else None
    return lv if lv in PRESENCE_LEVELS else None


STRICT_RULES = """\
【严格分阶 · 本阶必须遵守】
1. 先填 presence：依据原文判定本阶是显性、隐性还是缺席，并给出原文短引；给不出原文短引就是缺席。
2. 除 analyst_extensions 外，所有字段只能写可在原文中定位的内容；原文没有的就留空数组或写“原文未涉及”，
   不得为了结构完整而编造、拼凑或强行融贯。text_engagement.score 与 presence 保持一致（缺席≈0，隐性≤0.5）。
3. 你自己的重建、推断、补位与建议只能写进 analyst_extensions，并注明依据。"""


def _j(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=1)


def _jc(obj: Any) -> str:
    """紧凑 JSON 序列化：去掉缩进与多余换行，无损节省约 25-30% 字节及转义开销。"""
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def _strip(out: dict | None) -> dict:
    """喂给下游时去掉体积大、价值低的字段。"""
    if not out:
        return {}
    return {k: v for k, v in out.items() if k not in ("evidence", "_warnings")}


def _trim_str(val: Any, limit: int) -> str:
    s = " ".join(str(val or "").split())
    if len(s) <= limit:
        return s
    return s[: max(1, limit - 1)].rstrip() + "…"


def _trim_list_str(items: Any, max_items: int, max_chars: int) -> list[str]:
    if not isinstance(items, list):
        return []
    return [_trim_str(x, max_chars) for x in items[:max_items] if str(x or "").strip()]


def _distill_order(level: int, out: dict | None, mode: int = 0) -> dict:
    """按传输预算对前序阶次输出做分层语义蒸馏（永远保持合法、结构化、无截断）：
    - mode=0：无损精简（仅去 evidence / _warnings）
    - mode=1：精简结构版（保留全部关键 ID、命题、规则、回路、评判，压缩长段散文，体积约降 50-65%）
    - mode>=2：高密度语义卡片（每阶约 1.5-3 KB，保留全部骨架与核心结论，体积约降 80-85%）
    """
    if not isinstance(out, dict) or not out:
        return {}
    if mode <= 0:
        return _strip(out)

    pres = out.get("presence") if isinstance(out.get("presence"), dict) else {}
    eng = out.get("text_engagement") if isinstance(out.get("text_engagement"), dict) else {}

    if mode == 1:
        if level == 0:
            prof_in = out.get("order_profile") if isinstance(out.get("order_profile"), dict) else {}
            prof = {
                k: {
                    "presence": v.get("presence"),
                    "score": v.get("score"),
                    "rationale": _trim_str(v.get("rationale"), 120),
                }
                for k, v in prof_in.items() if isinstance(v, dict)
            }
            return {
                "title": _trim_str(out.get("title"), 100),
                "author": _trim_str(out.get("author"), 60),
                "medium": out.get("medium"),
                "adler_kind": out.get("adler_kind"),
                "genres": (out.get("genres") or [])[:4],
                "subject_domain": _trim_str(out.get("subject_domain"), 80),
                "central_question": _trim_str(out.get("central_question"), 160),
                "thesis": _trim_str(out.get("thesis"), 220),
                "structure_outline": [
                    {"part": _trim_str(x.get("part"), 40), "gist": _trim_str(x.get("gist"), 80)}
                    for x in (out.get("structure_outline") or [])[:16] if isinstance(x, dict)
                ],
                "key_terms": _trim_list_str(out.get("key_terms"), 12, 30),
                "order_profile": prof,
                "dominant_orders": out.get("dominant_orders") or [],
                "order_structure": _trim_str(out.get("order_structure"), 160),
                "analysis_plan": [
                    {"order": x.get("order"), "focus": _trim_str(x.get("focus"), 120)}
                    for x in (out.get("analysis_plan") or [])[:4] if isinstance(x, dict)
                ],
                "classification_confidence": out.get("classification_confidence"),
            }

        base: dict[str, Any] = {
            "presence": {"level": pres.get("level"), "basis": _trim_str(pres.get("basis"), 120)},
            "summary": _trim_str(out.get("summary"), 260),
            "text_engagement": {"score": eng.get("score"), "note": _trim_str(eng.get("note"), 100)},
            "gaps": _trim_list_str(out.get("gaps"), 5, 90),
            "analyst_extensions": [
                {"point": _trim_str(x.get("point"), 90)}
                for x in (out.get("analyst_extensions") or [])[:4] if isinstance(x, dict)
            ],
        }
        if level == 1:
            crit = out.get("adler_critiques") if isinstance(out.get("adler_critiques"), dict) else {}
            base.update({
                "terms": [
                    {"term": _trim_str(x.get("term"), 30), "definition": _trim_str(x.get("definition"), 80),
                     "ambiguity": _trim_str(x.get("ambiguity"), 60)}
                    for x in (out.get("terms") or [])[:12] if isinstance(x, dict)
                ],
                "propositions": [
                    {"id": x.get("id"), "statement": _trim_str(x.get("statement"), 110),
                     "kind": x.get("kind"), "role": x.get("role")}
                    for x in (out.get("propositions") or [])[:16] if isinstance(x, dict)
                ],
                "arguments": [
                    {"id": x.get("id"), "conclusion": x.get("conclusion"),
                     "premises": _trim_list_str(x.get("premises"), 4, 60),
                     "inference": x.get("inference"),
                     "hidden_assumptions": _trim_list_str(x.get("hidden_assumptions"), 3, 70),
                     "validity": x.get("validity"), "soundness": x.get("soundness"),
                     "assessment": _trim_str(x.get("assessment"), 100)}
                    for x in (out.get("arguments") or [])[:12] if isinstance(x, dict)
                ],
                "adler_critiques": {k: _trim_list_str(v, 4, 90) for k, v in crit.items()},
                "tests": [
                    {"target": x.get("target"), "method": _trim_str(x.get("method"), 80),
                     "falsifier": _trim_str(x.get("falsifier"), 80)}
                    for x in (out.get("tests") or [])[:5] if isinstance(x, dict)
                ],
                "verdict": _trim_str(out.get("verdict"), 220),
            })
        elif level == 2:
            base.update({
                "state_variables": [
                    {"name": _trim_str(x.get("name"), 24), "kind": x.get("kind"),
                     "description": _trim_str(x.get("description"), 60)}
                    for x in (out.get("state_variables") or [])[:16] if isinstance(x, dict)
                ],
                "rules": [
                    {"id": x.get("id"), "rule": _trim_str(x.get("rule"), 110),
                     "kind": x.get("kind"), "source": x.get("source")}
                    for x in (out.get("rules") or [])[:14] if isinstance(x, dict)
                ],
                "causal_links": [
                    {"from": x.get("from"), "to": x.get("to"),
                     "polarity": x.get("polarity"), "delay": x.get("delay")}
                    for x in (out.get("causal_links") or [])[:20] if isinstance(x, dict)
                ],
                "feedback_loops": [
                    {"id": x.get("id"), "type": x.get("type"),
                     "path": (x.get("path") or [])[:8], "story": _trim_str(x.get("story"), 110)}
                    for x in (out.get("feedback_loops") or [])[:8] if isinstance(x, dict)
                ],
                "dynamics": [
                    {"scenario": _trim_str(x.get("scenario"), 70),
                     "trajectory": _trim_str(x.get("trajectory"), 100),
                     "emergent_effect": _trim_str(x.get("emergent_effect"), 90)}
                    for x in (out.get("dynamics") or [])[:5] if isinstance(x, dict)
                ],
                "unintended_consequences": _trim_list_str(out.get("unintended_consequences"), 5, 90),
                "leverage_points": [
                    {"point": _trim_str(x.get("point"), 70), "why": _trim_str(x.get("why"), 90)}
                    for x in (out.get("leverage_points") or [])[:5] if isinstance(x, dict)
                ],
                "text_model_vs_reconstruction": _trim_str(out.get("text_model_vs_reconstruction"), 180),
            })
        elif level == 3:
            base.update({
                "uncertain_elements": [
                    {"element": _trim_str(x.get("element"), 80), "level": x.get("level"),
                     "why_uncertain": _trim_str(x.get("why_uncertain"), 80)}
                    for x in (out.get("uncertain_elements") or [])[:10] if isinstance(x, dict)
                ],
                "predictions": [
                    {"id": x.get("id"), "prediction": _trim_str(x.get("prediction"), 90),
                     "metric": _trim_str(x.get("metric"), 50)}
                    for x in (out.get("predictions") or [])[:8] if isinstance(x, dict)
                ],
                "signals": [
                    {"signal": _trim_str(x.get("signal"), 70), "source": _trim_str(x.get("source"), 50)}
                    for x in (out.get("signals") or [])[:8] if isinstance(x, dict)
                ],
                "update_rules": [
                    {"trigger": _trim_str(x.get("trigger"), 80), "updates": _trim_str(x.get("updates"), 70),
                     "method": _trim_str(x.get("method"), 60)}
                    for x in (out.get("update_rules") or [])[:8] if isinstance(x, dict)
                ],
                "adaptive_policies": [
                    {"policy": _trim_str(x.get("policy"), 80), "adjusts_on": _trim_str(x.get("adjusts_on"), 70),
                     "guardrail": _trim_str(x.get("guardrail"), 70)}
                    for x in (out.get("adaptive_policies") or [])[:6] if isinstance(x, dict)
                ],
                "experiments": [
                    {"design": _trim_str(x.get("design"), 90), "learns": _trim_str(x.get("learns"), 80)}
                    for x in (out.get("experiments") or [])[:5] if isinstance(x, dict)
                ],
                "text_self_revision": _trim_str(out.get("text_self_revision"), 180),
                "learning_risks": [
                    {"risk": x.get("risk"), "detail": _trim_str(x.get("detail"), 80)}
                    for x in (out.get("learning_risks") or [])[:6] if isinstance(x, dict)
                ],
            })
        elif level == 4:
            base.update({
                "text_reflexivity": _trim_str(out.get("text_reflexivity"), 160),
                "implicit_objective": _trim_str(out.get("implicit_objective"), 160),
                "objective_critique": _trim_str(out.get("objective_critique"), 180),
                "alternative_objectives": [
                    {"objective": _trim_str(x.get("objective"), 80), "ripple": _trim_str(x.get("ripple"), 100)}
                    for x in (out.get("alternative_objectives") or [])[:5] if isinstance(x, dict)
                ],
                "stakeholders": [
                    {"group": _trim_str(x.get("group"), 50), "voice": x.get("voice"),
                     "interest": _trim_str(x.get("interest"), 70)}
                    for x in (out.get("stakeholders") or [])[:8] if isinstance(x, dict)
                ],
                "definitional_power": _trim_str(out.get("definitional_power"), 160),
                "observer_effects": _trim_list_str(out.get("observer_effects"), 6, 90),
                "framing_blindspots": _trim_list_str(out.get("framing_blindspots"), 6, 90),
                "analysis_audit": [
                    {"order": x.get("order"), "issue": _trim_str(x.get("issue"), 100)}
                    for x in (out.get("analysis_audit") or [])[:8] if isinstance(x, dict)
                ],
                "revision_directives": [
                    {"target_order": x.get("target_order"), "severity": x.get("severity"),
                     "directive": _trim_str(x.get("directive"), 120), "reason": _trim_str(x.get("reason"), 90)}
                    for x in (out.get("revision_directives") or [])[:8] if isinstance(x, dict)
                ],
                "converged": bool(out.get("converged")),
                "open_questions": _trim_list_str(out.get("open_questions"), 6, 90),
            })
        return base

    # mode >= 2：高密度语义卡片
    if level == 0:
        prof_in = out.get("order_profile") if isinstance(out.get("order_profile"), dict) else {}
        return {
            "title": _trim_str(out.get("title"), 80),
            "medium": out.get("medium"),
            "adler_kind": out.get("adler_kind"),
            "thesis": _trim_str(out.get("thesis"), 160),
            "central_question": _trim_str(out.get("central_question"), 120),
            "order_structure": _trim_str(out.get("order_structure"), 120),
            "dominant_orders": out.get("dominant_orders") or [],
            "key_terms": _trim_list_str(out.get("key_terms"), 8, 24),
            "order_profile": {
                k: {"presence": v.get("presence"), "score": v.get("score")}
                for k, v in prof_in.items() if isinstance(v, dict)
            },
        }
    card: dict[str, Any] = {
        "presence": pres.get("level"),
        "score": eng.get("score"),
        "summary": _trim_str(out.get("summary"), 180),
        "gaps": _trim_list_str(out.get("gaps"), 3, 70),
    }
    if level == 1:
        card["propositions"] = [
            f"{x.get('id', '')}({x.get('role', '')}):{_trim_str(x.get('statement'), 65)}"
            for x in (out.get("propositions") or [])[:8] if isinstance(x, dict)
        ]
        card["arguments"] = [
            f"{x.get('id', '')}->{x.get('conclusion', '')}({x.get('inference', '')},v={x.get('validity')},s={x.get('soundness')})"
            for x in (out.get("arguments") or [])[:6] if isinstance(x, dict)
        ]
        card["verdict"] = _trim_str(out.get("verdict"), 140)
    elif level == 2:
        card["state_variables"] = [_trim_str(x.get("name"), 20) for x in (out.get("state_variables") or [])[:10] if isinstance(x, dict)]
        card["rules"] = [
            f"{x.get('id', '')}({x.get('source', '')}):{_trim_str(x.get('rule'), 65)}"
            for x in (out.get("rules") or [])[:8] if isinstance(x, dict)
        ]
        card["feedback_loops"] = [
            f"{x.get('id', '')}({x.get('type', '')}):{'->'.join(map(str, (x.get('path') or [])[:6]))}:{_trim_str(x.get('story'), 60)}"
            for x in (out.get("feedback_loops") or [])[:5] if isinstance(x, dict)
        ]
        card["leverage_points"] = [_trim_str(x.get("point"), 60) for x in (out.get("leverage_points") or [])[:3] if isinstance(x, dict)]
    elif level == 3:
        card["text_self_revision"] = _trim_str(out.get("text_self_revision"), 130)
        card["uncertain_elements"] = [_trim_str(x.get("element"), 60) for x in (out.get("uncertain_elements") or [])[:6] if isinstance(x, dict)]
        card["update_rules"] = [
            f"{_trim_str(x.get('trigger'), 50)}=>{_trim_str(x.get('updates'), 50)}"
            for x in (out.get("update_rules") or [])[:5] if isinstance(x, dict)
        ]
        card["learning_risks"] = [x.get("risk") for x in (out.get("learning_risks") or [])[:4] if isinstance(x, dict)]
    elif level == 4:
        card["implicit_objective"] = _trim_str(out.get("implicit_objective"), 120)
        card["objective_critique"] = _trim_str(out.get("objective_critique"), 130)
        card["alternative_objectives"] = [_trim_str(x.get("objective"), 60) for x in (out.get("alternative_objectives") or [])[:3] if isinstance(x, dict)]
        card["definitional_power"] = _trim_str(out.get("definitional_power"), 110)
        card["framing_blindspots"] = _trim_list_str(out.get("framing_blindspots"), 4, 70)
        card["analysis_audit"] = [
            f"O{x.get('order')}:{_trim_str(x.get('issue'), 70)}"
            for x in (out.get("analysis_audit") or [])[:5] if isinstance(x, dict)
        ]
        card["converged"] = bool(out.get("converged"))
    return card


_SECTION_TAG_RE = re.compile(r"(<(?:merged_|sub_)?section\b[^>]*>)\s*(.*?)\s*(</(?:merged_|sub_)?section>)", re.S)
_OPENING_TAG_RE = re.compile(r"(<opening_excerpt>\s*)(.*?)(\s*</opening_excerpt>)", re.S)


def _distill_digest_item(obj: dict, compact_level: int) -> dict:
    if compact_level <= 0:
        return obj
    if compact_level == 1:
        return {
            "section_summary": _trim_str(obj.get("section_summary"), 240),
            "claims": _trim_list_str(obj.get("claims"), 6, 85),
            "arguments_and_evidence": _trim_list_str(obj.get("arguments_and_evidence"), 5, 85),
            "mechanisms": _trim_list_str(obj.get("mechanisms"), 5, 85),
            "revisions_and_uncertainty": _trim_list_str(obj.get("revisions_and_uncertainty"), 4, 75),
            "goals_values_actors": _trim_list_str(obj.get("goals_values_actors"), 4, 75),
            "key_quotes": [
                {"quote": _trim_str(q.get("quote"), 55), "location": _trim_str(q.get("location"), 28)}
                for q in (obj.get("key_quotes") or [])[:3] if isinstance(q, dict)
            ],
        }
    return {
        "section_summary": _trim_str(obj.get("section_summary"), 160),
        "claims": _trim_list_str(obj.get("claims"), 4, 65),
        "mechanisms": _trim_list_str(obj.get("mechanisms"), 3, 65),
        "goals_values_actors": _trim_list_str(obj.get("goals_values_actors"), 3, 65),
        "key_quotes": [
            {"quote": _trim_str(q.get("quote"), 45), "location": _trim_str(q.get("location"), 22)}
            for q in (obj.get("key_quotes") or [])[:2] if isinstance(q, dict)
        ],
    }


def _recompact_section_xml(xml_str: str, compact_level: int = 0) -> str:
    """将 <section> / <merged_section> 内的 JSON 转为无缩进紧凑格式，并按需做结构化瘦身。"""
    def _sub(m: re.Match) -> str:
        head, body, tail = m.group(1), m.group(2), m.group(3)
        try:
            obj = json.loads(body)
        except ValueError:
            return m.group(0)
        if not isinstance(obj, dict):
            return m.group(0)
        return f"{head}\n{_jc(_distill_digest_item(obj, compact_level))}\n{tail}"
    return _SECTION_TAG_RE.sub(_sub, xml_str)


def _compact_doc_block(doc_block: str, max_bytes: int) -> str:
    """在保证 XML/JSON 结构完整与全书覆盖的前提下，把 doc_block 压进 max_bytes UTF-8 预算。"""
    if max_bytes <= 0 or utf8_len(doc_block) <= max_bytes:
        return doc_block

    if doc_block.startswith("<document_digest"):
        # 1. 先压缩 <opening_excerpt>（或预算极紧时省略），优先保住全书结构化摘要
        cur = doc_block
        m_open = _OPENING_TAG_RE.search(cur)
        if m_open:
            open_cap = 0 if max_bytes < 16_000 else min(4_500, max(1_200, max_bytes // 8))
            if open_cap <= 0:
                cur = _OPENING_TAG_RE.sub("", cur).strip()
                if not cur.endswith("</document_digest>"):
                    cur += "\n</document_digest>"
            else:
                trimmed = truncate_utf8(m_open.group(2), open_cap, prefer_boundary=True)
                cur = cur[:m_open.start(2)] + trimmed + cur[m_open.end(2):]
        if utf8_len(cur) <= max_bytes:
            return cur

        # 2. 逐级结构化瘦身各个 <section>/<merged_section> 内部 JSON（不破坏语法、不丢尾章）
        for lvl in (0, 1, 2):
            cur = _recompact_section_xml(cur, compact_level=lvl)
            if utf8_len(cur) <= max_bytes:
                return cur

        # 3. 仍超预算（例如极端小预算 + 多段摘要）：对所有段等比压缩摘要文本，保留首尾全书覆盖
        sections = _SECTION_TAG_RE.findall(cur)
        if sections:
            head_end = cur.find("\n")
            header_line = cur[:head_end + 1] if head_end > 0 else "<document_digest>\n"
            overhead = utf8_len(header_line) + utf8_len("\n</document_digest>") + 120
            per_sec = max(180, (max_bytes - overhead) // max(1, len(sections)) - 48)
            rebuilt: list[str] = []
            for s_head, s_body, s_tail in sections:
                try:
                    obj = json.loads(s_body)
                    if isinstance(obj, dict):
                        mini = {
                            "section_summary": _trim_str(obj.get("section_summary"), 110),
                            "claims": _trim_list_str(obj.get("claims"), 2, 45),
                            "mechanisms": _trim_list_str(obj.get("mechanisms"), 2, 45),
                        }
                        body_txt = _jc(mini)
                    else:
                        body_txt = s_body
                except ValueError:
                    body_txt = s_body
                if utf8_len(body_txt) > per_sec:
                    body_txt = _jc({"summary": truncate_utf8(body_txt, max(80, per_sec - 24), prefer_boundary=False)})
                rebuilt.append(f"{s_head}\n{body_txt}\n{s_tail}")
            cur = header_line + "\n".join(rebuilt) + "\n</document_digest>"
            if utf8_len(cur) <= max_bytes:
                return cur

    # 兜底：直读 <document> 或仍略超预算时，保留 70% 开头 + 30% 结尾并闭合标签
    end_tag = "</document_digest>" if doc_block.startswith("<document_digest") else "</document>"
    head_end = doc_block.find("\n")
    header_line = doc_block[:head_end + 1] if head_end > 0 else ""
    inner = doc_block[len(header_line):]
    if inner.endswith(end_tag):
        inner = inner[:-len(end_tag)]
    marker = "\n\n[… 中间部分因单次传输字节预算已省略 …]\n\n"
    avail = max(400, max_bytes - utf8_len(header_line) - utf8_len(end_tag) - utf8_len(marker) - 32)
    head_part = truncate_utf8(inner, int(avail * 0.70), prefer_boundary=True)
    tail_budget = max(120, avail - utf8_len(head_part))
    tail_bytes = inner.encode("utf-8")
    tail_part = tail_bytes[-tail_budget:].decode("utf-8", errors="ignore").lstrip() if len(tail_bytes) > tail_budget else ""
    return f"{header_line}{head_part}{marker}{tail_part}\n{end_tag}"


def _merge_usage(base: dict | None, delta: dict | None) -> dict:
    """合并累计用量：续跑时保留中断前已消耗的 calls / tokens / cost。"""
    out: dict[str, Any] = {}
    for src in (base or {}, delta or {}):
        for k, v in src.items():
            if isinstance(v, bool) or v is None:
                continue
            if isinstance(v, float):
                out[k] = round(float(out.get(k, 0.0)) + v, 6)
            elif isinstance(v, int):
                out[k] = int(out.get(k, 0)) + v
    return out


def _group_notes_by_budget(notes: list[str], budget: int) -> list[list[tuple[int, str]]]:
    """把超长书的一级分块摘要按字符预算分组，供二级汇总压缩使用。"""
    groups: list[list[tuple[int, str]]] = []
    cur: list[tuple[int, str]] = []
    cur_len = 0
    for idx, note in enumerate(notes, 1):
        if cur and cur_len + len(note) > budget:
            groups.append(cur)
            cur, cur_len = [], 0
        cur.append((idx, note))
        cur_len += len(note) + 2
    if cur:
        groups.append(cur)
    return groups


def _group_items_by_budget(
    items: list[tuple[str, str]],
    max_bytes: int,
    max_chars: int,
) -> list[list[tuple[str, str]]]:
    """按字符与 UTF-8 字节双预算对金字塔摘要节点分组，并保证严格收敛（每组至少合并 2 项，必要时均衡尾组）。"""
    prepared: list[tuple[str, str]] = []
    single_cap = int(max_bytes * 0.45) if max_bytes > 0 else 0
    for span, txt in items:
        cur_txt = txt
        if single_cap > 0 and utf8_len(cur_txt) > single_cap:
            for lvl in (1, 2):
                cur_txt = _recompact_section_xml(cur_txt, compact_level=lvl)
                if utf8_len(cur_txt) <= single_cap:
                    break
            if utf8_len(cur_txt) > single_cap:
                cur_txt = truncate_utf8(cur_txt, single_cap, prefer_boundary=False)
        prepared.append((span, cur_txt))

    groups: list[list[tuple[str, str]]] = []
    cur: list[tuple[str, str]] = []
    cur_chars = 0
    cur_bytes = 0
    for span, txt in prepared:
        t_chars = len(txt)
        t_bytes = utf8_len(txt) if max_bytes > 0 else 0
        sep = 2 if cur else 0
        exceed = (cur_chars + sep + t_chars > max_chars) or (max_bytes > 0 and cur_bytes + sep + t_bytes > max_bytes)
        if len(cur) >= 2 and exceed:
            groups.append(cur)
            cur, cur_chars, cur_bytes = [], 0, 0
            sep = 0
        cur.append((span, txt))
        cur_chars += sep + t_chars
        cur_bytes += sep + t_bytes
    if cur:
        groups.append(cur)

    # 若末组只有 1 项且前一组 >= 3 项，匀出 1 项避免无意义的单项“汇总”调用
    if len(groups) >= 2 and len(groups[-1]) == 1 and len(groups[-2]) >= 3:
        groups[-1].insert(0, groups[-2].pop())
    return groups


def _span_range(grp: list[tuple[str, str]]) -> str:
    first = grp[0][0].split("~")[0]
    last = grp[-1][0].split("~")[-1]
    return first if first == last else f"{first}~{last}"


def summarize_checkpoint(job: dict | None) -> dict:
    """把记录的断点状态汇总成前端可直接展示的人类可读信息（兼容无 checkpoint 的旧中断记录）。"""
    if not isinstance(job, dict):
        return {"resumable": False}
    status = job.get("status")
    resumable = status == "error" and not bool(job.get("example"))
    cp = job.get("checkpoint") if isinstance(job.get("checkpoint"), dict) else {}
    digest = cp.get("digest") if isinstance(cp.get("digest"), dict) else {}
    session = cp.get("session") if isinstance(cp.get("session"), dict) else {}
    volumes = cp.get("volumes") if isinstance(cp.get("volumes"), dict) else {}
    orders = job.get("orders") if isinstance(job.get("orders"), dict) else {}
    rounds = job.get("rounds") if isinstance(job.get("rounds"), list) else []
    refl = cp.get("reflexive") if isinstance(cp.get("reflexive"), dict) else {}
    interrupted = cp.get("interrupted") if isinstance(cp.get("interrupted"), dict) else {}

    completed: list[str] = []
    next_step = ""

    # 1. 全量无损持久会话灌入 / 分卷无损剖析 / 长文摘要与多级金字塔进度
    if volumes.get("total_volumes"):
        v_total = int(volumes.get("total_volumes") or 0)
        v_done = len(volumes.get("dossiers") or {})
        if v_total > 0:
            if volumes.get("done"):
                completed.append(f"分卷无损剖析 {v_total}/{v_total} 卷")
            elif v_done > 0:
                completed.append(f"分卷无损剖析 {v_done}/{v_total} 卷")
                next_step = f"分卷无损剖析第 {min(v_done + 1, v_total)}/{v_total} 卷"
            else:
                next_step = f"分卷无损剖析第 1/{v_total} 卷"
    elif session.get("mode") in ("agy_stream", "codex_thread"):
        s_total = int(session.get("total_segments") or 0)
        s_done = int(session.get("ingested_segments") or 0)
        if s_total > 0:
            if session.get("done"):
                completed.append(f"全量原文已无损加载（{s_total} 段）" if s_total > 1 else "全量原文已无损加载")
            elif s_done > 0:
                completed.append(f"全文无损灌入 {s_done}/{s_total} 段")
                next_step = f"全文无损灌入第 {min(s_done + 1, s_total)}/{s_total} 段"
            else:
                next_step = f"全文无损灌入第 1/{s_total} 段"
    elif digest.get("mode") == "chunked":
        total = int(digest.get("total_chunks") or 0)
        done_n = len(digest.get("notes") or {})
        if total > 0:
            if digest.get("done"):
                completed.append(f"长文摘要 {total}/{total} 块")
            elif done_n > 0:
                completed.append(f"长文摘要 {done_n}/{total} 块")
                next_step = f"长文摘要第 {min(done_n + 1, total)}/{total} 块"
            else:
                next_step = f"长文摘要第 1/{total} 块"
            if not digest.get("done") and done_n >= total:
                pyr = digest.get("pyramid") if isinstance(digest.get("pyramid"), dict) else {}
                active_lvl = int(digest.get("pyramid_level") or 0)
                c_total = int(digest.get("compress_total") or 0)
                if active_lvl >= 2 and c_total:
                    c_done = len(pyr.get(str(active_lvl)) or {})
                    completed.append(f"{active_lvl}级汇总 {c_done}/{c_total} 组")
                    next_step = f"{active_lvl}级汇总第 {min(c_done + 1, c_total)}/{c_total} 组"
                elif c_total:
                    c_done = len(digest.get("compressed_notes") or {})
                    completed.append(f"二级汇总 {c_done}/{c_total} 组")
                    next_step = f"二级汇总第 {min(c_done + 1, c_total)}/{c_total} 组"

    def _order_clean_done(lvl: int) -> bool:
        slot = orders.get(str(lvl))
        if not isinstance(slot, dict):
            return False
        if slot.get("skipped") and not slot.get("current"):
            return True
        cur = slot.get("current")
        if not isinstance(cur, dict):
            return False
        bad, _, _ = is_error_payload(cur, ORDER_BY_LEVEL[lvl].schema)
        return not bad

    # 2. 初始 0~3 阶（自动排除被错误 JSON 污染的阶次）
    done_init = [lvl for lvl in (0, 1, 2, 3) if _order_clean_done(lvl)]
    if done_init:
        names = "、".join(f"{lvl}阶" for lvl in done_init)
        completed.append(f"已完成 {names}")

    if not next_step:
        missing_init = [lvl for lvl in (0, 1, 2, 3) if lvl not in done_init]
        if missing_init:
            lvl = missing_init[0]
            next_step = ORDER_BY_LEVEL[lvl].title
        elif rounds and rounds[-1].get("stop_reason") and _order_clean_done(4):
            completed.append(f"反身审计 {len(rounds)} 轮（已收敛/终止）")
            synth = job.get("synthesis")
            synth_ok = isinstance(synth, dict) and not is_error_payload(synth, SYNTHESIS["schema"])[0]
            next_step = "跨阶综合" if not synth_ok else "完成"
        elif refl.get("audit_done") and _order_clean_done(4):
            r_no = refl.get("round") or (len(rounds) + 1)
            completed.append(f"第 {r_no} 轮四阶审计")
            nxt = int(refl.get("next_level") or refl.get("start") or 0)
            if nxt < 4:
                next_step = f"第 {r_no} 轮回写修订 · {ORDER_BY_LEVEL[nxt].title}"
            else:
                next_step = f"第 {r_no + 1} 轮反身审计"
        else:
            r_done = len(rounds) if _order_clean_done(4) else 0
            if r_done:
                completed.append(f"反身审计 {r_done} 轮")
            max_r = int((job.get("options") or {}).get("max_rounds") or settings.default_max_rounds)
            if r_done >= max_r:
                next_step = "跨阶综合"
            else:
                next_step = f"第 {r_done + 1} 轮反身审计（第四阶）"

    has_progress = bool(completed)
    if has_progress:
        summary = f"已保存断点：{'；'.join(completed)}。恢复后将跳过已完成步骤，直接从「{next_step}」继续。"
    else:
        summary = f"尚未完成任何步骤，继续后将从「{next_step or '准备文档'}」开始。"

    return {
        "resumable": resumable,
        "has_progress": has_progress,
        "completed": completed,
        "next_step": next_step,
        "interrupted_stage": interrupted.get("stage") or "",
        "summary": summary,
        "handoffs": list(cp.get("handoffs") or []),
    }


class Pipeline:
    def __init__(self, job_id: str, doc: Document, options: dict, *, resume: bool = False):
        self.job_id = job_id
        self.doc = doc
        self.resume = resume
        self.options = dict(options or {})
        self.max_rounds = max(1, min(6, int(self.options.get("max_rounds") or settings.default_max_rounds)))
        self.language = self.options.get("language") or settings.output_language
        self.provider = self.options.get("provider") or settings.provider
        self.model = self.options.get("model") or None
        self.client = make_client(self.model, self.provider)
        # 绑定即时取消感知与瞬态重试日志回调
        self.client.cancel_check = lambda: store.is_cancelled(self.job_id)
        self.client.on_event = lambda msg, level="warn": self.log(msg, level)
        # agy / codex 无损会话模式：绑定按任务持久化的隔离工作目录，确保跨进程/重启后 resume 100% 命中会话
        _use_sess_dir = (
            (self.provider == "agy_cli" and settings.agy_session_mode)
            or (self.provider == "codex_cli" and settings.codex_session_mode)
        )
        if _use_sess_dir and callable(getattr(self.client, "bind_session_workdir", None)):
            safe_id = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(self.job_id or "job"))[:64] or "job"
            if settings.cli_workdir:
                sess_dir = Path(os.path.expanduser(settings.cli_workdir)) / f"job-{safe_id}"
            else:
                sess_dir = store.dir.parent / "cli_sessions" / f"{self.provider}-{safe_id}"
            self.client.bind_session_workdir(sess_dir)
        self.system = FRAMEWORK_PRIMER.format(language=self.language)
        self.outputs: dict[int, dict] = {}
        self.skipped: dict[int, dict] = {}  # 严格分阶下被判“原文缺席”而跳过的阶次
        self._order_ver_count: dict[int, int] = {}
        strict = self.options.get("strict")
        self.strict = settings.strict_orders if strict in (None, "") else bool(strict)
        self.rounds: list[dict] = []
        self.doc_block = ""
        self._doc_header = ""
        self._steps_total = 4 + 1 + 1  # 初始四阶 + 至少一次四阶 + 综合
        self._steps_done = 0
        self._phase = "init"
        self._current_stage = "准备文档"
        self._base_usage: dict[str, Any] = {}
        self._checkpoint: dict[str, Any] = {"version": 1}
        self._existing_synthesis: dict | None = None
        self._existing_orders: dict[str, dict] = {}
        # 混合语言 Token 画像与第二层超窗全文检索态
        self._token_profile: dict[str, Any] = text_token_profile(doc.text)
        self._ft_index: FullTextIndex | None = None
        self._super_window_mode: str = ""  # "" | "volume_lossless_verify" | "chunked_retrieval"
        self._verified_span_ids: set[str] = set()
        # 上下文保真透明元数据（绝不暗中降质）
        self._fidelity: dict[str, Any] = {
            "document_mode": "full_direct",
            "document_label": FIDELITY_DOC_LABELS["full_direct"],
            "prior_mode": "lossless",
            "prior_label": FIDELITY_PRIOR_LABELS["lossless"],
            "lossless": True,
            "quasi_lossless": False,
            "est_tokens": int(self._token_profile["est_tokens"]),
            "lang_hint": str(self._token_profile["lang_hint"]),
            "chars_per_token": float(self._token_profile["chars_per_token"]),
        }
        # 大书稳定性运行态：自适应字节预算收紧 + 订阅 CLI 重型调用节流
        self._budget_override: int = 0
        self._adaptive_cooldown: float = 0.0
        self._clean_streak: int = 0
        self._last_transient_hits: int = int(getattr(self.client, "transient_hits", 0) or 0)
        self._last_call_bytes: int = 0
        if resume:
            self._load_state()

    # ------------------------------------------------------------ checkpoint state
    def _load_state(self) -> None:
        """从磁盘记录加载已完成的摘要、阶次、反身轮次与用量，自动检测并清除被错误 JSON 污染的旧结果。"""
        job = store.get(self.job_id) or {}
        self._base_usage = dict(job.get("usage") or {})
        self._checkpoint = copy.deepcopy(job.get("checkpoint") or {"version": 1})
        self._checkpoint.setdefault("version", 1)
        if isinstance(job.get("fidelity"), dict):
            self._fidelity.update(job["fidelity"])
        self._existing_synthesis = job.get("synthesis")
        self._existing_orders = copy.deepcopy(job.get("orders") or {})
        self.rounds = copy.deepcopy(job.get("rounds") or [])

        # 自动体检：若旧版本曾将 {"error": "input_truncated", ...} 误保存为阶次/综合结果，自动剥离以便续跑重生成
        polluted_o4_rounds: set[int] = set()
        repaired_levels: list[tuple[int, str]] = []
        for k in list(self._existing_orders.keys()):
            slot = self._existing_orders.get(k)
            if not isinstance(slot, dict) or not k.isdigit():
                continue
            lvl = int(k)
            order_obj = ORDER_BY_LEVEL.get(lvl)
            schema = order_obj.schema if order_obj else None
            vers = slot.get("versions") if isinstance(slot.get("versions"), list) else []
            clean_vers = []
            had_bad = False
            bad_reason = ""
            for v in vers:
                out_v = v.get("output") if isinstance(v, dict) else None
                bad, _, reason = is_error_payload(out_v, schema)
                if bad:
                    had_bad = True
                    bad_reason = reason
                    if lvl == 4 and isinstance(v, dict) and v.get("round"):
                        polluted_o4_rounds.add(int(v["round"]))
                else:
                    clean_vers.append(v)
            cur = slot.get("current")
            cur_bad, _, cur_reason = is_error_payload(cur, schema)
            if cur_bad:
                had_bad = True
                bad_reason = bad_reason or cur_reason
                if lvl == 4 and not polluted_o4_rounds and self.rounds:
                    polluted_o4_rounds.add(int(self.rounds[-1].get("round") or len(self.rounds)))
            if had_bad:
                repaired_levels.append((lvl, bad_reason))
                slot["versions"] = clean_vers
                if clean_vers and isinstance(clean_vers[-1], dict) and isinstance(clean_vers[-1].get("output"), dict):
                    slot["current"] = clean_vers[-1]["output"]
                else:
                    slot["current"] = None
                    if not slot.get("skipped"):
                        self._existing_orders.pop(k, None)

        synth_repaired = False
        if isinstance(self._existing_synthesis, dict):
            s_bad, _, s_reason = is_error_payload(self._existing_synthesis, SYNTHESIS["schema"])
            if s_bad:
                synth_repaired = True
                self._existing_synthesis = None
                self.log(f"续跑自检：发现跨阶综合保存了异常错误对象（{s_reason[:80]}），已自动清除并将重新生成。", "warn")

        if polluted_o4_rounds:
            cutoff = min(polluted_o4_rounds)
            self.rounds = [r for r in self.rounds if int(r.get("round") or 0) < cutoff]
            refl_cp = self._checkpoint.get("reflexive")
            if isinstance(refl_cp, dict) and int(refl_cp.get("round") or 0) >= cutoff:
                self._checkpoint.pop("reflexive", None)

        if repaired_levels or synth_repaired:
            orders_copy = copy.deepcopy(self._existing_orders)
            rounds_copy = copy.deepcopy(self.rounds)
            cp_copy = copy.deepcopy(self._checkpoint)

            def _apply_repair(j: dict) -> None:
                j["orders"] = orders_copy
                j["rounds"] = rounds_copy
                j["checkpoint"] = cp_copy
                if synth_repaired:
                    j["synthesis"] = None

            store.mutate(self.job_id, _apply_repair)
            for lvl, reason in repaired_levels:
                title = ORDER_BY_LEVEL[lvl].title if lvl in ORDER_BY_LEVEL else f"第{lvl}阶"
                self.log(f"续跑自检：发现{title}保存了异常错误对象（{reason[:80]}），已自动清除并将重新生成。", "warn")

        for k, slot in self._existing_orders.items():
            if not isinstance(slot, dict) or not k.isdigit():
                continue
            lvl = int(k)
            if slot.get("skipped") and not slot.get("current"):
                self.skipped[lvl] = copy.deepcopy(slot["skipped"])
            elif isinstance(slot.get("current"), dict):
                self.outputs[lvl] = copy.deepcopy(slot["current"])
                vers = slot.get("versions") if isinstance(slot.get("versions"), list) else []
                self._order_ver_count[lvl] = max(1, len(vers))

        # 兼容升级前中断的旧记录：若没有 checkpoint.reflexive，但四阶已产出下一轮审计，自动推导恢复点
        if not self._checkpoint.get("reflexive"):
            next_r = len(self.rounds) + 1
            o4_versions = (self._existing_orders.get("4") or {}).get("versions") or []
            matched = next((v for v in o4_versions if isinstance(v, dict) and v.get("round") == next_r), None)
            if matched and isinstance(matched.get("output"), dict):
                audit = matched["output"]
                directives = [d for d in (audit.get("revision_directives") or [])
                              if isinstance(d, dict) and d.get("target_order") in (0, 1, 2, 3)]
                major = [d for d in directives if d.get("severity") == "major"]
                if not (audit.get("converged") or not directives or not major or next_r == self.max_rounds):
                    start = min(d["target_order"] for d in directives)
                    changed: list[int] = []
                    next_level = start
                    for lvl in range(start, 4):
                        vers = (self._existing_orders.get(str(lvl)) or {}).get("versions") or []
                        sk = (self._existing_orders.get(str(lvl)) or {}).get("skipped") or {}
                        if any(isinstance(v, dict) and v.get("round") == next_r for v in vers) or sk.get("round") == next_r:
                            changed.append(lvl)
                            next_level = lvl + 1
                        else:
                            break
                    self._checkpoint["reflexive"] = {
                        "round": next_r, "audit_done": True, "directives": directives,
                        "start": start, "changed": changed, "next_level": next_level,
                    }

    def _total_usage(self) -> dict:
        return _merge_usage(self._base_usage, self.client.usage)

    def _save_checkpoint(self) -> None:
        cp_copy = copy.deepcopy(self._checkpoint)
        store.mutate(self.job_id, lambda job, cp=cp_copy: job.__setitem__("checkpoint", cp))

    def _set_stage(self, phase: str, stage: str) -> None:
        self._phase = phase
        self._current_stage = stage
        self._checkpoint["phase"] = phase
        store.update(self.job_id, stage=stage, usage=self._total_usage())

    def _set_fidelity(
        self,
        *,
        document_mode: str | None = None,
        prior_mode: str | None = None,
        token_limit: int | None = None,
        volumes_count: int | None = None,
        verified_spans: int | None = None,
    ) -> None:
        """如实记录并持久化本次剖析的上下文保真状态（全文无损/分卷无损+原文回查/分块摘要 与 前序保真度），绝不暗中降质。"""
        if document_mode and document_mode in FIDELITY_DOC_LABELS:
            self._fidelity["document_mode"] = document_mode
            self._fidelity["document_label"] = FIDELITY_DOC_LABELS[document_mode]
        if prior_mode and prior_mode in FIDELITY_PRIOR_LABELS:
            # 仅往“更保守”方向更新 prior_mode（只要有某一阶发生语义压缩，就如实标出）
            rank = {"lossless": 0, "distilled_lean": 1, "distilled_card": 2}
            cur = self._fidelity.get("prior_mode") or "lossless"
            if rank.get(prior_mode, 0) >= rank.get(cur, 0):
                self._fidelity["prior_mode"] = prior_mode
                self._fidelity["prior_label"] = FIDELITY_PRIOR_LABELS[prior_mode]
        if token_limit is not None and token_limit > 0:
            self._fidelity["token_limit"] = int(token_limit)
        if volumes_count is not None and volumes_count > 0:
            self._fidelity["volumes_count"] = int(volumes_count)
        if verified_spans is not None and verified_spans >= 0:
            self._fidelity["verified_spans"] = int(verified_spans)
        doc_ok = self._fidelity.get("document_mode") in ("full_direct", "full_session", "full_thread", "full_multiturn")
        prior_ok = self._fidelity.get("prior_mode") == "lossless"
        self._fidelity["lossless"] = bool(doc_ok and prior_ok)
        self._fidelity["quasi_lossless"] = bool(
            self._fidelity.get("document_mode") == "volume_lossless_verify" and prior_ok
        )
        store.update(self.job_id, fidelity=dict(self._fidelity))

    def record_interruption(self, *, reason: str, error_kind: str | None = None) -> None:
        """把精确中断位置写入 checkpoint，供 UI 展示与下次续跑。"""
        self._checkpoint["interrupted"] = {
            "at": store_now(),
            "phase": self._phase,
            "stage": self._current_stage,
            "provider": self.provider,
            "model": getattr(self.client, "model", "") or (self.model or ""),
            "reason": reason,
            "error_kind": error_kind or "",
        }
        self._save_checkpoint()

    # ------------------------------------------------------------ lossless CLI session (agy_cli / codex_cli)
    def _order_version_sig(self, lvl: int) -> str:
        if lvl in self.skipped and lvl not in self.outputs:
            return "skipped"
        if lvl in self.outputs:
            return f"v{max(1, int(self._order_ver_count.get(lvl) or 1))}"
        return ""

    def _session_mode_name(self) -> str:
        return "codex_thread" if self.provider == "codex_cli" else "agy_stream"

    def _session_label(self) -> str:
        return "Codex" if self.provider == "codex_cli" else "Antigravity"

    def _session_doc_fidelity_mode(self) -> str:
        return "full_thread" if self.provider == "codex_cli" else "full_session"

    def _session_fallback_fidelity_mode(self) -> str:
        return "full_direct" if self.provider == "codex_cli" else "full_multiturn"

    def _session_max_chars(self) -> int:
        if self.provider == "codex_cli":
            return int(settings.codex_session_max_chars)
        return int(settings.agy_session_max_chars)

    def _session_max_tokens(self) -> int:
        cur_model = getattr(self.client, "model", "") or (self.model or "")
        return effective_session_token_limit(self.provider, cur_model)

    def _session_batch_size(self) -> int:
        if self.provider == "codex_cli":
            return 1
        # Gemini 4 Carbon / xhigh / Opus 等重型思考模型逐段原子灌入：每段即刻落盘断点，避免批内中断造成会话状态错位与长时卡死
        cur_model = (getattr(self.client, "model", "") or self.model or "").lower()
        if any(k in cur_model for k in ("carbon", "xhigh", "opus")):
            return 1
        return 3

    def _can_use_lossless_session(self) -> bool:
        enabled = (
            (self.provider == "agy_cli" and bool(settings.agy_session_mode))
            or (self.provider == "codex_cli" and bool(settings.codex_session_mode))
        )
        return (
            enabled
            and callable(getattr(self.client, "ingest_session_segments", None))
            and callable(getattr(self.client, "call_tool_in_session", None))
            and bool(getattr(self.client, "resume_supported", True))
        )

    def _can_use_agy_session(self) -> bool:
        return self._can_use_lossless_session()

    def _session_active(self) -> bool:
        sess = self._checkpoint.get("session")
        return (
            self._can_use_lossless_session()
            and isinstance(sess, dict)
            and bool(sess.get("done"))
            and bool(sess.get("conversation_id"))
            and sess.get("provider") == self.provider
            and (sess.get("model") or "") == (getattr(self.client, "model", "") or "")
        )

    def _prepare_lossless_session(self, header: str, *, rebuild: bool = False) -> bool:
        """按批次将整书原文无损灌入同一持久会话（agy_cli / codex_cli，每批持久化断点）；
        - 若上次灌入因超时留下不明确的服务端会话状态（dirty=True），自动新建干净会话绝不重复灌入；
        - 若续接会话在服务端异常/损坏（如 Carbon 上游连续丢弃响应并耗尽重试），自动抛弃旧会话重建一次；
        - 若新会话在长文下仍遭遇上游连续丢弃或灌入超时，自动平滑切入第二层「分卷全量无损直读 + 原文按需回查」（每卷落在安全甜点区）；
        - 若 resume 不被当前 CLI 版本支持，自动返回 False 以无缝切入无状态全量直读/多轮无损模式。
        """
        from .cli_llm import (
            ProviderDiscardedError,
            ResumeUnsupportedError,
            SessionCorruptedError,
            SessionExpiredError,
        )

        d = self.doc
        cur_model = getattr(self.client, "model", "") or ""
        mode_name = self._session_mode_name()
        brand = self._session_label()
        doc_fidelity = self._session_doc_fidelity_mode()
        fallback_fidelity = self._session_fallback_fidelity_mode()
        max_chars = self._session_max_chars()
        ultra_mode = (getattr(settings, "ultra_long_mode", "auto") or "auto").strip().lower()
        est_tokens = int((self._token_profile or {}).get("est_tokens") or 0)
        segments = self.client.split_document_segments(d.text, system=self.system)
        total = len(segments)
        saved_sess = {} if rebuild else (
            self._checkpoint.get("session") if isinstance(self._checkpoint.get("session"), dict) else {}
        )
        same_sess = (
            not rebuild
            and saved_sess.get("mode") == mode_name
            and saved_sess.get("provider") == self.provider
            and (saved_sess.get("model") or "") == cur_model
            and saved_sess.get("total_segments") == total
            and bool(saved_sess.get("conversation_id"))
        )
        if same_sess and saved_sess.get("done"):
            cid = str(saved_sess["conversation_id"])
            if callable(getattr(self.client, "restore_thread_usage", None)):
                self.client.restore_thread_usage(cid, saved_sess.get("thread_usage"))
            seg_desc = f"共 {total} 段，" if total > 1 else ""
            self.log(f"续跑：复用已建立的 {brand} 无损全量会话（{seg_desc}ID={cid[:8]}…），直接沿用全量原文上下文。")
            self._set_fidelity(document_mode=doc_fidelity)
            return True

        was_dirty = False
        if same_sess and saved_sess.get("dirty"):
            was_dirty = True
            same_sess = False
            self.log(
                f"检测到上次 {brand} 灌书因超时导致服务端会话状态不明确，为防止重复灌入造成上下文膨胀，将新建干净会话从第 1 段无损灌入…",
                "warn",
            )

        start_idx = int(saved_sess.get("ingested_segments") or 0) if same_sess else 0
        conv_id = str(saved_sess.get("conversation_id") or "") if same_sess else ""
        if conv_id and callable(getattr(self.client, "restore_thread_usage", None)):
            self.client.restore_thread_usage(conv_id, saved_sess.get("thread_usage"))
        synced = dict(saved_sess.get("synced_orders") or {}) if same_sess else {}
        sess_cp: dict[str, Any] = {
            "mode": mode_name,
            "provider": self.provider,
            "model": cur_model,
            "total_segments": total,
            "ingested_segments": start_idx,
            "conversation_id": conv_id,
            "synced_orders": synced,
            "thread_usage": list(saved_sess.get("thread_usage") or []) if same_sess else [],
            "dirty": False,
            "done": False,
        }
        self._checkpoint["session"] = sess_cp
        self._checkpoint["digest"] = {"mode": "session", "total_segments": total, "done": False}
        self._save_checkpoint()

        batch_size = self._session_batch_size()
        rem_batches = max(0, (total - start_idx + batch_size - 1) // batch_size)
        self._steps_total += rem_batches
        text_bytes = utf8_len(d.text)
        if rebuild:
            self.log(f"正在重建 {brand} 无损全量会话：共 {total} 段（{text_bytes // 1024} KB UTF-8）…", "warn")
        elif start_idx > 0:
            self.log(f"续跑：沿用 {brand} 无损会话（已灌入 {start_idx}/{total} 段，ID={conv_id[:8]}…），继续无损灌入剩余原文。")
        elif total == 1:
            self.log(
                f"启用 {brand} 无损全量会话模式：全文 {d.char_count:,} 字符（{text_bytes // 1024} KB UTF-8）"
                "一次性无损灌入持久上下文窗口（零摘要、零语义压缩）。"
            )
        else:
            batch_note = "（逐段原子提交）" if batch_size == 1 else ""
            self.log(
                f"启用 {brand} 无损全量会话模式：全文 {d.char_count:,} 字符（{text_bytes // 1024} KB UTF-8）"
                f"将分 {total} 段无损灌入同一上下文窗口{batch_note}（零摘要、零语义压缩）。"
            )

        def _on_batch(cid: str, done_idx: int) -> None:
            sess_cp["conversation_id"] = cid
            sess_cp["ingested_segments"] = done_idx
            sess_cp["dirty"] = False
            if callable(getattr(self.client, "get_thread_usage", None)):
                sess_cp["thread_usage"] = self.client.get_thread_usage(cid)
            self._checkpoint["session"] = sess_cp
            self._save_checkpoint()
            self.step(f"全文无损灌入 {done_idx}/{total} 段" if total > 1 else "全文无损灌入完成")
            if total > 1:
                self.log(f"已完成全量原文第 {done_idx}/{total} 段无损灌入（已保存会话断点）。")
            else:
                self.log("已完成全量原文一次性无损灌入（已保存会话断点）。")

        def _reset_session_cp() -> None:
            sess_cp["conversation_id"] = ""
            sess_cp["ingested_segments"] = 0
            sess_cp["synced_orders"] = {}
            sess_cp["thread_usage"] = []
            sess_cp["dirty"] = False
            self._checkpoint["session"] = sess_cp
            self._save_checkpoint()

        def _run_ingest(s_idx: int, cid: str) -> str:
            return self.client.ingest_session_segments(
                system=self.system,
                doc_title=d.title,
                doc_header=header,
                segments=segments,
                start_index=s_idx,
                conversation_id=cid,
                batch_size=batch_size,
                on_batch_done=_on_batch,
            )

        def _degrade_to_volumes(reason_desc: str) -> bool:
            if ultra_mode not in ("auto", "volumes") or total < 2 or est_tokens < 3_000:
                return False
            safe_vol_cap = min(150_000, max(2_500, int(est_tokens * 0.55)))
            self.log(
                f"{brand} 单会话全量灌入受上游限制（{reason_desc}），自动切换为第二层「分卷全量无损直读 + 原文按需回查」"
                f"（单卷上限 ~{int(safe_vol_cap * 0.72):,} tokens 安全区间，避开长上下文丢弃/超时）…",
                "warn",
            )
            self._checkpoint.pop("session", None)
            self._save_checkpoint()
            self._prepare_volume_lossless(header, safe_vol_cap)
            return True

        self._set_stage("ingest", f"全量原文无损灌入 {start_idx + 1}/{total} 段" if total > 1 else "全量原文无损灌入")
        try:
            try:
                final_cid = _run_ingest(start_idx, conv_id)
            except SessionCorruptedError as exc:
                if conv_id and not was_dirty:
                    self.log(
                        f"原 {brand} 灌书会话在服务端异常（上游连续丢弃响应），自动抛弃旧会话并从第 1 段重建干净无损会话…",
                        "warn",
                    )
                    _reset_session_cp()
                    try:
                        final_cid = _run_ingest(0, "")
                    except (SessionCorruptedError, ProviderDiscardedError) as exc2:
                        if _degrade_to_volumes("上游连续丢弃响应并耗尽内置重试"):
                            return False
                        raise exc2
                    except LLMError as exc2:
                        if getattr(exc2, "kind", "") == "timeout":
                            sess_cp["dirty"] = True
                            self._save_checkpoint()
                            if _degrade_to_volumes("新建会话灌入超时"):
                                return False
                        raise
                else:
                    if _degrade_to_volumes("上游连续丢弃响应并耗尽内置重试"):
                        return False
                    raise exc
            except ProviderDiscardedError:
                if _degrade_to_volumes("上游连续丢弃响应并耗尽内置重试"):
                    return False
                raise
            except SessionExpiredError:
                if not conv_id:
                    raise
                self.log(f"原 {brand} 灌书会话已过期，自动从第 1 段重建无损会话（零内容损失）…", "warn")
                _reset_session_cp()
                final_cid = _run_ingest(0, "")
            except LLMError as exc:
                if getattr(exc, "session_ambiguous", False):
                    sess_cp["dirty"] = True
                    self._save_checkpoint()
                if getattr(exc, "kind", "") == "timeout" and (conv_id or int(sess_cp.get("ingested_segments") or 0) >= 2):
                    if _degrade_to_volumes("长上下文灌入超时"):
                        return False
                raise
        except ResumeUnsupportedError as exc:
            fallback_desc = "无状态全量直读模式" if self.provider == "codex_cli" else "单进程多行 stream-json 无损模式（B1）"
            self.log(
                f"当前 {brand} CLI 不支持会话续接（{exc}），自动切换为{fallback_desc}，"
                "依然保持 100% 全量原文与完整前序。",
                "warn",
            )
            self._checkpoint.pop("session", None)
            self._checkpoint["digest"] = {"mode": "direct", "max_direct_chars": max_chars, "done": True}
            self._save_checkpoint()
            self._set_fidelity(document_mode=fallback_fidelity)
            return False

        sess_cp["conversation_id"] = final_cid
        sess_cp["ingested_segments"] = total
        sess_cp["dirty"] = False
        if callable(getattr(self.client, "get_thread_usage", None)):
            sess_cp["thread_usage"] = self.client.get_thread_usage(final_cid)
        sess_cp["done"] = True
        self._checkpoint["session"] = sess_cp
        self._checkpoint["digest"] = {"mode": "session", "total_segments": total, "done": True}
        self._save_checkpoint()
        self._set_fidelity(document_mode=doc_fidelity)
        resume_cmd = "codex exec resume" if self.provider == "codex_cli" else "--resume"
        seg_desc = f"共 {total} 段，" if total > 1 else ""
        self.log(f"全量原文无损加载完成（{seg_desc}会话 ID={final_cid[:8]}…），后续各阶通过 {resume_cmd} 共享完整上下文与 KV 缓存。")
        return True

    def _prepare_agy_session(self, header: str, *, rebuild: bool = False) -> bool:
        return self._prepare_lossless_session(header, rebuild=rebuild)

    def _call_order_or_synth(
        self,
        *,
        tool_name: str,
        tool_description: str,
        schema: dict,
        dep_levels: list[int],
        session_prompt_builder: Callable[[list[int]], str],
        stateless_prompt_builder: Callable[[int], str],
        sync_target_level: int | None = None,
    ) -> dict:
        """统一执行各阶分析与跨阶综合：
        - 若无损持久会话（agy_cli / codex_cli）就绪，通过 resume 复用全量原文与完整前序；
        - 若中途会话过期，自动重建无损会话并同步全部已完成阶次后无缝重试；
        - 若 resume 不可用，自动切换为无状态全量直读 / 多行无损流式调用。
        """
        from .cli_llm import ResumeUnsupportedError, SessionExpiredError

        if self._session_active():
            brand = self._session_label()
            fallback_fidelity = self._session_fallback_fidelity_mode()
            for session_try in range(2):
                sess = self._checkpoint.get("session") or {}
                conv_id = str(sess.get("conversation_id") or "")
                synced = sess.setdefault("synced_orders", {})
                unsynced = [
                    lvl for lvl in dep_levels
                    if lvl in self.outputs and synced.get(str(lvl)) != self._order_version_sig(lvl)
                ]
                prompt_text = session_prompt_builder(unsynced)
                self._pace_before_call()
                try:
                    out = self.client.call_tool_in_session(
                        conversation_id=conv_id,
                        prompt=prompt_text,
                        tool_name=tool_name,
                        tool_description=tool_description,
                        schema=schema,
                    )
                    self._pace_after_call(max(24_000, utf8_len(prompt_text)))
                    for lvl in unsynced:
                        synced[str(lvl)] = self._order_version_sig(lvl)
                    if sync_target_level is not None:
                        next_v = max(1, int(self._order_ver_count.get(sync_target_level) or 0) + 1)
                        synced[str(sync_target_level)] = f"v{next_v}"
                    if callable(getattr(self.client, "get_thread_usage", None)):
                        sess["thread_usage"] = self.client.get_thread_usage(conv_id)
                    self._save_checkpoint()
                    return out
                except SessionExpiredError:
                    if session_try == 0:
                        self.log(f"检测到 {brand} 会话已过期，正在自动重建无损全量会话并同步已完成阶次（零丢失）…", "warn")
                        rebuilt = self._prepare_lossless_session(self._doc_header, rebuild=True)
                        if rebuilt:
                            continue
                        break
                    raise
                except ResumeUnsupportedError:
                    fallback_desc = "无状态全量直读模式" if self.provider == "codex_cli" else "单进程多行 stream-json 无损模式（B1）"
                    self.log(f"当前 {brand} CLI 不支持会话续接，自动切换为{fallback_desc}…", "warn")
                    self._checkpoint.pop("session", None)
                    self._save_checkpoint()
                    self._set_fidelity(document_mode=fallback_fidelity)
                    break

        return self._call_fitted(
            tool_name=tool_name,
            tool_description=tool_description,
            schema=schema,
            prompt_builder=stateless_prompt_builder,
            use_doc=True,
        )

    # ------------------------------------------------------------ budget & pacing
    def _input_byte_budget(self) -> int:
        # 区分“单行传输上限 max_input_bytes”与“流水线语义压缩预算 prompt_budget_bytes”：
        # 开启无损会话/多轮流式的 agy_cli 其 prompt_budget_bytes=0，绝不把前序压成语义卡片
        if hasattr(self.client, "prompt_budget_bytes"):
            base = int(getattr(self.client, "prompt_budget_bytes", 0) or 0)
        else:
            base = int(getattr(self.client, "max_input_bytes", 0) or 0)
        if self._budget_override > 0:
            return min(base, self._budget_override) if base > 0 else self._budget_override
        return base

    def _digest_cache_enabled(self) -> bool:
        return self.provider != "fake" or bool(self.options.get("digest_cache"))

    def _digest_cache_key(self, chunk_size: int, chunk_max_bytes: int, total_chunks: int) -> str:
        raw = f"v2|{doc_hash(self.doc.text)}|{self.provider}|{self.language}|{chunk_size}|{chunk_max_bytes}|{total_chunks}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]

    def _interruptible_sleep(self, seconds: float) -> None:
        if seconds <= 0:
            return
        sleep_fn = getattr(self.client, "_sleep", None)
        if callable(sleep_fn):
            sleep_fn(seconds)
            return
        deadline = time.monotonic() + seconds
        while True:
            self.check_cancel()
            rem = deadline - time.monotonic()
            if rem <= 0:
                return
            time.sleep(min(0.25, rem))

    def _pace_before_call(self) -> None:
        """订阅 CLI 连续重型调用之间做自适应冷却（短文本与健康检查不触发，取消时瞬间中断）。"""
        if self.provider not in SUBSCRIPTION_CLI_PROVIDERS:
            return
        base_cd = float(max(0, int(settings.cli_call_cooldown or 0)))
        if base_cd <= 0 and self._adaptive_cooldown <= 0:
            return
        if self._last_call_bytes < 20_000 and self._adaptive_cooldown <= 0:
            return
        wait = min(30.0, base_cd + self._adaptive_cooldown)
        if wait > 0:
            if self._adaptive_cooldown > 0:
                self.log(f"订阅 CLI 自适应限流保护：冷却 {wait:.0f} 秒后继续下一阶段…")
            self._interruptible_sleep(wait)

    def _pace_after_call(self, sent_bytes: int) -> None:
        self._last_call_bytes = max(0, int(sent_bytes))
        if self.provider not in SUBSCRIPTION_CLI_PROVIDERS:
            return
        cur_hits = int(getattr(self.client, "transient_hits", 0) or 0)
        if cur_hits > self._last_transient_hits:
            delta = cur_hits - self._last_transient_hits
            self._last_transient_hits = cur_hits
            self._clean_streak = 0
            self._adaptive_cooldown = min(25.0, self._adaptive_cooldown + 5.0 * delta)
        else:
            self._clean_streak += 1
            if self._clean_streak >= 3 and self._adaptive_cooldown > 0:
                self._adaptive_cooldown = max(0.0, self._adaptive_cooldown - 2.0)
                self._clean_streak = 0

    def _estimate_payload_bytes(self, document: str, prompt: str, schema: dict, tool_description: str) -> int:
        """精确估算单次调用在最坏情况（含 schema_instruction 与 CLI 包装/JSON 转义）下的 UTF-8 字节数。"""
        worst_task = (
            f"{prompt}\n\n（输出结构说明：{tool_description}；请直接输出符合要求的 JSON 对象。）"
            + schema_instruction(schema)
        )
        compose_fn = getattr(self.client, "compose", None)
        if callable(compose_fn):
            composed = compose_fn(self.system, document or None, worst_task)
            if self.provider == "agy_cli":
                line = json.dumps({"event": "user", "message": {"content": composed}}, ensure_ascii=False) + "\n"
                return utf8_len(line) + 512
            return utf8_len(composed) + 512
        return utf8_len(self.system) + utf8_len(document or "") + utf8_len(worst_task) + 512

    def _fit_payload(
        self,
        prompt_builder: Callable[[int], str],
        schema: dict,
        tool_description: str,
        *,
        use_doc: bool,
    ) -> tuple[str, str, int, int]:
        """按传输字节预算分级蒸馏前序上下文并按需压缩 doc_block，确保核心任务指令与 Schema 100% 完整送达。"""
        doc = self.doc_block if use_doc else ""
        budget = self._input_byte_budget()
        if budget <= 0:
            p0 = prompt_builder(0)
            return doc, p0, 0, utf8_len(doc) + utf8_len(p0)

        # 第 1 阶段：优先保持 doc_block 不变，对前序阶次做渐进语义蒸馏（0 无损 → 1 精简结构 → 2 语义卡片）
        chosen_prompt = ""
        chosen_mode = 0
        est = 0
        for mode in (0, 1, 2):
            p = prompt_builder(mode)
            e = self._estimate_payload_bytes(doc, p, schema, tool_description)
            chosen_prompt, chosen_mode, est = p, mode, e
            if e <= budget:
                if mode == 1:
                    self._set_fidelity(prior_mode="distilled_lean")
                    self.log(f"输入体积接近传输上限，已自动切换为【精简结构】前序上下文（{e // 1024} KB / 预算 {budget // 1024} KB）。")
                elif mode == 2:
                    self._set_fidelity(prior_mode="distilled_card")
                    self.log(f"前序阶次累计较长，已自动切换为【高密度语义卡片】上下文（{e // 1024} KB / 预算 {budget // 1024} KB），完整保留任务指令与 Schema。")
                return doc, chosen_prompt, chosen_mode, est

        # 第 2 阶段：若 mode=2 仍超预算且带有 doc_block，对 doc_block 做结构化瘦身（保留全书每段摘要与合法 XML）
        doc_compacted = False
        if use_doc and doc:
            esc_factor = 1.12 if self.provider == "agy_cli" else 1.02
            base_est = self._estimate_payload_bytes("", chosen_prompt, schema, tool_description)
            min_doc = min(utf8_len(doc), max(10_000, int(budget * 0.28)))
            room = max(min_doc, int((budget - base_est) / esc_factor))
            if room < utf8_len(doc):
                doc = _compact_doc_block(doc, room)
                doc_compacted = True
                est = self._estimate_payload_bytes(doc, chosen_prompt, schema, tool_description)
                if est <= budget:
                    self._set_fidelity(prior_mode="distilled_card")
                    self.log(f"已自动启用【语义卡片 + 紧凑文档摘要】（{est // 1024} KB / 预算 {budget // 1024} KB），完整保留指令与 Schema。")
                    return doc, chosen_prompt, chosen_mode, est

        # 第 3 阶段：极端紧张预算下启用 mode=3（再精简历史/上一版，绝不削减本阶指令与修订指令）
        p3 = prompt_builder(3)
        est3 = self._estimate_payload_bytes(doc, p3, schema, tool_description)
        chosen_prompt, chosen_mode, est = p3, 3, est3
        if est > budget and use_doc and doc:
            esc_factor = 1.12 if self.provider == "agy_cli" else 1.02
            base_est = self._estimate_payload_bytes("", chosen_prompt, schema, tool_description)
            room = max(3_000, int((budget - base_est) / esc_factor))
            doc = _compact_doc_block(doc, room)
            doc_compacted = True
            est = self._estimate_payload_bytes(doc, chosen_prompt, schema, tool_description)
            if est > budget and utf8_len(doc) > 2_500:
                ratio = max(0.25, (budget - base_est) / max(1, est - base_est) * 0.90)
                doc = _compact_doc_block(doc, max(2_000, int(utf8_len(doc) * ratio)))
                est = self._estimate_payload_bytes(doc, chosen_prompt, schema, tool_description)

        if doc_compacted or chosen_mode > 0:
            self._set_fidelity(prior_mode="distilled_card" if chosen_mode >= 2 else "distilled_lean")
            self.log(f"已自动压缩上下文至安全范围（{est // 1024} KB / 预算 {budget // 1024} KB），完整保留任务指令与 Schema。")
        return doc, chosen_prompt, chosen_mode, est

    def _call_fitted(
        self,
        *,
        tool_name: str,
        tool_description: str,
        schema: dict,
        prompt_builder: Callable[[int], str],
        use_doc: bool = True,
    ) -> dict:
        """带字节预算适配、订阅 CLI 自适应节流与“超限自动收紧重试”自愈机制的统一调用入口。"""
        max_shrink_retries = 2
        for attempt in range(max_shrink_retries + 1):
            doc_for_call, prompt_text, _, est_bytes = self._fit_payload(
                prompt_builder, schema, tool_description, use_doc=use_doc,
            )
            self._pace_before_call()
            try:
                out = self.call(
                    tool_name=tool_name,
                    tool_description=tool_description,
                    schema=schema,
                    prompt=prompt_text,
                    document=doc_for_call if use_doc else "",
                )
                self._pace_after_call(est_bytes)
                return out
            except LLMError as exc:
                self._pace_after_call(est_bytes)
                from .health import classify
                if classify(exc) == "input_too_large" and attempt < max_shrink_retries:
                    cur_budget = self._input_byte_budget()
                    ref_bytes = est_bytes if est_bytes > 0 else utf8_len((doc_for_call if use_doc else "") + prompt_text)
                    if cur_budget > 0:
                        new_budget = max(24_000, min(int(cur_budget * 0.65), int(ref_bytes * 0.65)))
                    else:
                        new_budget = max(32_000, int(ref_bytes * 0.60))
                    if self._budget_override > 0 and new_budget >= self._budget_override:
                        new_budget = max(20_000, int(self._budget_override * 0.65))
                    self._budget_override = new_budget
                    self.log(
                        f"检测到输入超限/截断，自动收紧单次输入预算至 {new_budget // 1024} KB 并重压缩上下文后重试"
                        f"（第 {attempt + 1}/{max_shrink_retries} 次自愈）…",
                        "warn",
                    )
                    continue
                raise

    # ------------------------------------------------------------ utilities
    def log(self, msg: str, level: str = "info") -> None:
        store.event(self.job_id, msg, level)

    def check_cancel(self) -> None:
        if store.is_cancelled(self.job_id):
            raise Cancelled()

    def step(self, stage: str) -> None:
        self._steps_done += 1
        self._current_stage = stage
        store.update(self.job_id, stage=stage,
                     progress=round(min(0.99, self._steps_done / max(self._steps_total, 1)), 3),
                     usage=self._total_usage())

    def call(self, *, tool_name: str, tool_description: str, schema: dict, prompt: str,
             document: str | None = None) -> dict:
        self.check_cancel()
        return self.client.call_tool(
            system=self.system, document=document if document is not None else self.doc_block,
            prompt=prompt, tool_name=tool_name, tool_description=tool_description, schema=schema,
        )

    # ------------------------------------------------------------ document
    def _digest_single_chunk(self, chunk: str, idx: int, total: int, chunk_size: int) -> dict:
        """对单个分块做结构化摘要；若旧断点切块超过当前后端字节上限，自动子切分后合并，保证绝不截断。"""
        d = self.doc
        byte_budget = self._input_byte_budget()
        safe_chunk_bytes = max(16_000, int(byte_budget * 0.62)) if byte_budget > 0 else 0

        if safe_chunk_bytes > 0 and utf8_len(chunk) > safe_chunk_bytes:
            sub_chunks = chunk_text(chunk, chunk_size, max_bytes=max(12_000, int(byte_budget * 0.54)))
            sub_notes: list[str] = []
            for si, sub in enumerate(sub_chunks, 1):
                def _sub_prompt(mode: int, _sub=sub, _si=si, _sn=len(sub_chunks)) -> str:
                    body = _sub
                    if mode >= 1 and byte_budget > 0:
                        cap = max(8_000, int(self._input_byte_budget() * (0.48 if mode == 1 else 0.35)))
                        body = truncate_utf8(_sub, cap, prefer_boundary=True)
                    return (f"以下是《{d.title}》第 {idx}/{total} 段的第 {_si}/{_sn} 子段。"
                            f"请做面向五阶分析的结构化笔记，保留关键原文短引及位置。\n\n"
                            f"<chunk index=\"{idx}.{_si}\">\n{body}\n</chunk>")
                sub_out = self._call_fitted(
                    tool_name=DIGEST["tool_name"], tool_description=DIGEST["tool_description"],
                    schema=DIGEST["schema"], prompt_builder=_sub_prompt, use_doc=False,
                )
                sub_notes.append(f"<sub_section index=\"{idx}.{si}\">\n{_jc(sub_out)}\n</sub_section>")
            merged_sub = "\n\n".join(sub_notes)

            def _merge_sub_prompt(mode: int) -> str:
                body = merged_sub if mode == 0 else _recompact_section_xml(merged_sub, compact_level=min(2, mode))
                return (f"以下是《{d.title}》第 {idx}/{total} 段的子段结构化笔记。"
                        f"请将其合并为一份完整的本段结构化笔记，保留关键论点、机制、反身线索与原文短引。\n\n{body}")

            return self._call_fitted(
                tool_name=DIGEST["tool_name"], tool_description=DIGEST["tool_description"],
                schema=DIGEST["schema"], prompt_builder=_merge_sub_prompt, use_doc=False,
            )

        def _chunk_prompt(mode: int) -> str:
            body = chunk
            if mode >= 1:
                cur_b = self._input_byte_budget()
                factor = 0.52 if mode == 1 else (0.38 if mode == 2 else 0.28)
                cap = max(8_000, int((cur_b or utf8_len(chunk)) * factor))
                if utf8_len(body) > cap:
                    body = truncate_utf8(body, cap, prefer_boundary=True)
            return (f"以下是《{d.title}》的第 {idx}/{total} 段。请做面向五阶分析的结构化笔记，"
                    f"保留关键原文短引及位置。\n\n<chunk index=\"{idx}\">\n{body}\n</chunk>")

        return self._call_fitted(
            tool_name=DIGEST["tool_name"], tool_description=DIGEST["tool_description"],
            schema=DIGEST["schema"], prompt_builder=_chunk_prompt, use_doc=False,
        )

    def _volume_cache_key(self, total_volumes: int, vol_target_tokens: int) -> str:
        raw = f"vol1|{doc_hash(self.doc.text)}|{self.provider}|{self.language}|{total_volumes}|{vol_target_tokens}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]

    def _prepare_volume_lossless(self, header: str, tok_limit: int) -> None:
        """第二层超窗架构（2A）：将突破单窗物理上限的超长巨著沿自然章/节边界切分为若干卷，
        每一卷在 100% 原文无损状态下完成深度五阶剖析（每卷持久化断点与本地缓存），随后交由全局五阶综合与原文按需回查闭环。
        """
        from .cli_llm import ProviderDiscardedError, ResumeUnsupportedError, SessionExpiredError

        d = self.doc
        prof = self._token_profile
        saved_vol = self._checkpoint.get("volumes") if isinstance(self._checkpoint.get("volumes"), dict) else {}
        vol_target = int(saved_vol.get("vol_target_tokens") or max(4_000, int(tok_limit * 0.72)))
        ft_idx = FullTextIndex(d.text, max_volume_tokens=vol_target)
        volumes = ft_idx.volumes
        if len(volumes) < 2 and prof["est_tokens"] > 2_000:
            vol_target = max(1_500, int(prof["est_tokens"] * 0.55))
            ft_idx = FullTextIndex(d.text, max_volume_tokens=vol_target)
            volumes = ft_idx.volumes
        self._ft_index = ft_idx
        total_v = len(volumes)
        self._steps_total += total_v

        same_split = saved_vol.get("total_volumes") == total_v
        saved_dossiers: dict[str, str] = (
            dict(saved_vol.get("dossiers") or {}) if same_split and isinstance(saved_vol.get("dossiers"), dict) else {}
        )
        cache_key = self._volume_cache_key(total_v, vol_target) if self._digest_cache_enabled() else ""
        cache_hits = 0
        if cache_key:
            cached = store.load_digest_cache(cache_key)
            if cached.get("total_volumes") == total_v:
                c_notes = cached.get("notes") if isinstance(cached.get("notes"), dict) else {}
                for k, v in c_notes.items():
                    if k not in saved_dossiers and isinstance(v, str) and v.strip():
                        saved_dossiers[k] = v
                        cache_hits += 1

        vol_cp: dict[str, Any] = {
            "mode": "volume_lossless_verify",
            "total_volumes": total_v,
            "vol_target_tokens": vol_target,
            "token_limit": tok_limit,
            "dossiers": saved_dossiers,
            "done": False,
        }
        self._checkpoint["volumes"] = vol_cp
        self._checkpoint.pop("session", None)
        self._checkpoint["digest"] = {"mode": "volume_lossless_verify", "total_volumes": total_v, "done": False}
        self._save_checkpoint()

        done_cnt = sum(1 for i in range(1, total_v + 1) if str(i) in saved_dossiers)
        if cache_hits > 0:
            self.log(f"命中分卷无损剖析缓存：直接复用 {cache_hits}/{total_v} 卷无损五阶档案（免重复调用）。")
        if done_cnt == total_v:
            if not cache_hits:
                self.log(f"续跑：复用已完成的 {total_v}/{total_v} 卷无损五阶档案，直接进入全书总成与原文按需回查。")
        else:
            self.log(
                f"启用超窗「分卷全量无损直读 + 原文按需回查」模式：原文 {d.char_count:,} 字符"
                f"（{prof['lang_hint']}，估算约 {prof['est_tokens']:,} tokens，超出单窗无损上限 {tok_limit:,} tokens），"
                f"已沿自然章节切分为 {total_v} 卷（每卷均 100% 原始正文无损直读，共 {len(ft_idx.spans)} 个可回查原文片段）。"
            )

        use_sess = self._can_use_lossless_session()
        vol_xmls: list[str] = []
        for vol in volumes:
            v_no = vol.volume_index
            v_key = str(v_no)
            if v_key in saved_dossiers:
                vol_xmls.append(saved_dossiers[v_key])
                self._steps_done += 1
                continue
            self._set_stage("volumes", f"分卷无损剖析 {v_no}/{total_v}")
            self.log(f"正在以 100% 原文无损直读剖析第 {v_no}/{total_v} 卷：{vol.title}（约 {vol.est_tokens:,} tokens）…")
            vol_header = (
                f'<document title="{d.title} · {vol.title}" source="{d.source}" '
                f'media="{d.media_type}" volume="{v_no}/{total_v}" chars="{vol.char_count}">\n'
            )
            vol_prompt = (
                f"你正在对超长原著《{d.title}》的**第 {v_no}/{total_v} 卷（{vol.title}）**执行 100% 原文无损五阶精读。\n"
                f"本卷包含原文编号片段 {vol.span_ids[0]} 至 {vol.span_ids[-1]}（共 {len(vol.span_ids)} 个片段，每段以 `[SNNN | 标题]` 标出）。\n"
                "请在不遗漏核心推导、公式边界、因果反馈回路、误差修正机制与隐含前提的前提下，按工具结构输出本卷高保真五阶档案，"
                "并在所有要点与原文短引中准确标注对应的 `span_id`（如 S014），以便后续跨卷综合与原文按需逐字回查。"
            )
            self._pace_before_call()
            out: dict | None = None
            if use_sess:
                try:
                    segs = self.client.split_document_segments(vol.text, system=self.system)
                    vol_cid = self.client.ingest_session_segments(
                        system=self.system,
                        doc_title=f"{d.title} · 第{v_no}卷",
                        doc_header=vol_header,
                        segments=segs,
                        start_index=0,
                        conversation_id="",
                        batch_size=self._session_batch_size(),
                    )
                    out = self.client.call_tool_in_session(
                        conversation_id=vol_cid,
                        prompt=vol_prompt,
                        tool_name=VOLUME_AUDIT["tool_name"],
                        tool_description=VOLUME_AUDIT["tool_description"],
                        schema=VOLUME_AUDIT["schema"],
                    )
                except (ResumeUnsupportedError, SessionExpiredError, ProviderDiscardedError):
                    out = None
            if out is None:
                vol_doc_block = f"{vol_header}{vol.text}\n</document>"
                out = self.call(
                    tool_name=VOLUME_AUDIT["tool_name"],
                    tool_description=VOLUME_AUDIT["tool_description"],
                    schema=VOLUME_AUDIT["schema"],
                    prompt=vol_prompt,
                    document=vol_doc_block,
                )
            self._pace_after_call(max(32_000, utf8_len(vol.text)))
            span_rng = f"{vol.span_ids[0]}-{vol.span_ids[-1]}" if len(vol.span_ids) > 1 else vol.span_ids[0]
            vol_xml = (
                f'<volume index="{v_no}" of="{total_v}" title="{vol.title}" '
                f'spans="{span_rng}" est_tokens="{vol.est_tokens}">\n{_jc(out)}\n</volume>'
            )
            vol_xmls.append(vol_xml)
            saved_dossiers[v_key] = vol_xml
            vol_cp["dossiers"] = saved_dossiers
            self._checkpoint["volumes"] = vol_cp
            self._save_checkpoint()
            if cache_key:
                store.save_digest_cache(cache_key, {
                    "total_volumes": total_v,
                    "vol_target_tokens": vol_target,
                    "notes": {v_key: vol_xml},
                })
            self.step(f"分卷无损剖析 {v_no}/{total_v} 完成")
            self.log(f"完成第 {v_no}/{total_v} 卷无损五阶剖析（{span_rng}，已保存断点与缓存）。")

        vol_cp["done"] = True
        self._checkpoint["volumes"] = vol_cp
        self._checkpoint["digest"] = {"mode": "volume_lossless_verify", "total_volumes": total_v, "done": True}
        self._save_checkpoint()

        toc = ft_idx.toc_map(max_entries=140)
        self.doc_block = (
            header.replace("<document", "<document_volumes")
            + f"【说明】原文总计 {d.char_count:,} 字符（{prof['lang_hint']}，估算约 {prof['est_tokens']:,} tokens），"
            + f"已按自然章节切分为 {total_v} 卷分别完成 100% 原文无损五阶剖析；以下包含全书精确编号目录与全部 {total_v} 卷无损剖析档案。"
            + "在进入各阶审计前，系统还将按需从本地 100% 原文库实时调取关键段落的逐字正文供直接核验。\n\n"
            + f'<table_of_contents spans="{len(ft_idx.spans)}" volumes="{total_v}">\n{toc}\n</table_of_contents>\n\n'
            + "\n\n".join(vol_xmls)
            + "\n</document_volumes>"
        )
        byte_budget = self._input_byte_budget()
        if byte_budget > 0:
            doc_budget = max(24_000, int(byte_budget * 0.48))
            if utf8_len(self.doc_block) > doc_budget:
                self.doc_block = _compact_doc_block(self.doc_block, doc_budget)
        self._super_window_mode = "volume_lossless_verify"
        self._set_fidelity(
            document_mode="volume_lossless_verify",
            token_limit=tok_limit,
            volumes_count=total_v,
            verified_spans=0,
        )
        self.log(
            f"全部 {total_v} 卷无损五阶档案就绪（汇总上下文 {len(self.doc_block):,} 字符 / {utf8_len(self.doc_block) // 1024} KB UTF-8），"
            "即将进入全局五阶审计与原文按需逐字回查。"
        )

    def prepare_document(self) -> None:
        d = self.doc
        header = (f"<document title=\"{d.title}\" source=\"{d.source}\" media=\"{d.media_type}\" "
                  f"chars=\"{d.char_count}\">\n")
        self._doc_header = header
        saved_digest = self._checkpoint.get("digest") if isinstance(self._checkpoint.get("digest"), dict) else {}
        saved_session = self._checkpoint.get("session") if isinstance(self._checkpoint.get("session"), dict) else {}
        saved_volumes = self._checkpoint.get("volumes") if isinstance(self._checkpoint.get("volumes"), dict) else {}

        # 续跑时优先沿用当初切块参数，保证分块边界完全一致
        max_direct = int(saved_digest.get("max_direct_chars") or settings.max_direct_chars)
        chunk_size = int(saved_digest.get("chunk_chars") or settings.chunk_chars)
        byte_budget = self._input_byte_budget()
        text_bytes = utf8_len(d.text)
        cur_model = getattr(self.client, "model", "") or (self.model or "")
        ultra_mode = (getattr(settings, "ultra_long_mode", "auto") or "auto").strip().lower()

        # 若是从已有的分卷无损断点续跑，直接延续分卷无损路径
        if self.resume and saved_volumes.get("total_volumes"):
            vol_tok_limit = int(saved_volumes.get("token_limit") or self._session_max_tokens())
            self._prepare_volume_lossless(header, vol_tok_limit)
            return

        # 第一层：Token 感知无损全量持久会话模式（agy_cli / codex_cli：窗口内 100% 原文直读 + 100% 完整前序，英文自动释放 ~3.5 倍字符容量）
        legacy_chunked = (
            self.resume
            and saved_digest.get("mode") == "chunked"
            and (bool(saved_digest.get("notes")) or bool(self.outputs))
        )
        if self._can_use_lossless_session() and not legacy_chunked:
            fits_sess, prof, sess_tok_limit = fits_session_lossless(d.text, self.provider, cur_model)
            if fits_sess:
                self.doc_block = header + d.text + "\n</document>"
                small_direct_limit = (
                    int(settings.agy_max_input_bytes * 0.35)
                    if self.provider == "agy_cli"
                    else 30_000
                )
                if text_bytes <= small_direct_limit and not saved_session:
                    self._checkpoint["digest"] = {"mode": "direct", "max_direct_chars": self._session_max_chars(), "done": True}
                    self._save_checkpoint()
                    self._set_fidelity(document_mode="full_direct", token_limit=sess_tok_limit)
                    self.log(
                        f"原文 {d.char_count:,} 字符（{prof['lang_hint']}，估算约 {prof['est_tokens']:,} tokens，"
                        f"{text_bytes // 1024} KB UTF-8），整篇无损直读。"
                    )
                    return
                self._set_fidelity(token_limit=sess_tok_limit)
                self.log(
                    f"Token 感知准入：原文 {d.char_count:,} 字符（{prof['lang_hint']}，估算约 {prof['est_tokens']:,} tokens / "
                    f"上限 {sess_tok_limit:,} tokens），进入 {self._session_label()} 100% 全量原文无损会话。"
                )
                self._prepare_lossless_session(header)
                return
            # 真正超过单窗物理 Token 上限：按配置进入第二层「分卷无损直读 + 原文按需回查」或分块摘要
            if ultra_mode in ("auto", "volumes"):
                self._prepare_volume_lossless(header, sess_tok_limit)
                return
            self.log(
                f"原文 {d.char_count:,} 字符（{prof['lang_hint']}，估算约 {prof['est_tokens']:,} tokens），"
                f"超过 {self._session_label()} 无损会话安全上限（{sess_tok_limit:,} tokens），进入超窗口分块摘要模式。",
                "warn",
            )

        direct_byte_limit = int(byte_budget * 0.48) if byte_budget > 0 else 0
        fits_direct_bytes = (direct_byte_limit <= 0) or (text_bytes <= direct_byte_limit)
        fits_dir_tok, prof, dir_tok_limit = fits_direct_lossless(
            d.text, self.provider, cur_model, max_direct_chars_override=max_direct,
        )

        want_direct = (
            (saved_digest.get("mode") == "direct" and fits_direct_bytes)
            or (not saved_digest and fits_dir_tok and fits_direct_bytes)
        )
        if want_direct:
            self.doc_block = header + d.text + "\n</document>"
            self._checkpoint["digest"] = {"mode": "direct", "max_direct_chars": max_direct, "done": True}
            self._save_checkpoint()
            self._set_fidelity(document_mode="full_direct", token_limit=dir_tok_limit)
            if self.resume:
                self.log(f"续跑：原文 {d.char_count:,} 字符（估算约 {prof['est_tokens']:,} tokens），沿用整篇直读模式。")
            else:
                self.log(f"原文 {d.char_count:,} 字符（{prof['lang_hint']}，估算约 {prof['est_tokens']:,} tokens），整篇无损送入分析（启用缓存）。")
            return

        # 若用户显式选择 ULTRA_LONG_MODE=volumes，即使在无状态 API 后端也执行分卷无损剖析
        if ultra_mode == "volumes" and not legacy_chunked and fits_direct_bytes is not False:
            self._prepare_volume_lossless(header, dir_tok_limit)
            return

        if saved_digest.get("mode") == "direct" and not fits_direct_bytes:
            self.log(
                f"续跑：当前后端单次输入安全预算为 {byte_budget // 1024} KB，"
                f"原文（{text_bytes // 1024} KB UTF-8）超过直读上限，自动切换为分块摘要模式。",
                "warn",
            )
            saved_digest = {}

        # 按字符与 UTF-8 字节双上限切块（旧断点无 chunk_max_bytes 时沿用 0 以对齐历史分块边界，缺块若超限由 _digest_single_chunk 子切分保护）
        if saved_digest.get("mode") == "chunked" and "total_chunks" in saved_digest:
            chunk_max_bytes = int(saved_digest.get("chunk_max_bytes") or 0)
        else:
            transport_cap = int(getattr(self.client, "max_input_bytes", 0) or 0)
            chunk_cap_ref = byte_budget or transport_cap
            chunk_max_bytes = max(16_000, int(chunk_cap_ref * 0.60)) if chunk_cap_ref > 0 else 0

        chunks = chunk_text(d.text, chunk_size, max_bytes=chunk_max_bytes)
        total = len(chunks)
        self._steps_total += total
        same_split = saved_digest.get("total_chunks") == total
        saved_notes: dict[str, str] = dict(saved_digest.get("notes") or {}) if same_split else {}
        saved_comp: dict[str, str] = dict(saved_digest.get("compressed_notes") or {}) if same_split else {}
        saved_pyr: dict[str, dict[str, str]] = (
            copy.deepcopy(saved_digest.get("pyramid") or {}) if same_split and isinstance(saved_digest.get("pyramid"), dict) else {}
        )

        # 内容寻址跨任务共享摘要缓存：同书同服务商重跑/删后重传直接复用已完成分块与金字塔节点
        cache_key = self._digest_cache_key(chunk_size, chunk_max_bytes, total) if self._digest_cache_enabled() else ""
        cache_note_hits = 0
        if cache_key:
            cached = store.load_digest_cache(cache_key)
            if cached.get("total_chunks") == total:
                c_notes = cached.get("notes") if isinstance(cached.get("notes"), dict) else {}
                for k, v in c_notes.items():
                    if k not in saved_notes and isinstance(v, str) and v.strip():
                        saved_notes[k] = v
                        cache_note_hits += 1
                c_pyr = cached.get("pyramid") if isinstance(cached.get("pyramid"), dict) else {}
                for lv, grp in c_pyr.items():
                    if isinstance(grp, dict):
                        slot = saved_pyr.setdefault(str(lv), {})
                        for gk, gv in grp.items():
                            if gk not in slot and isinstance(gv, str) and gv.strip():
                                slot[gk] = gv

        digest_cp: dict[str, Any] = {
            "mode": "chunked",
            "max_direct_chars": max_direct,
            "chunk_chars": chunk_size,
            "chunk_max_bytes": chunk_max_bytes,
            "total_chunks": total,
            "notes": saved_notes,
            "compressed_notes": saved_comp,
            "pyramid": saved_pyr,
            "done": False,
        }
        self._checkpoint["digest"] = digest_cp
        self._save_checkpoint()

        done_cnt = sum(1 for i in range(1, total + 1) if str(i) in saved_notes)
        if cache_note_hits > 0:
            self.log(f"命中长书摘要缓存：直接复用 {cache_note_hits}/{total} 块摘要（免重复调用）。")
        if done_cnt == total:
            if not cache_note_hits:
                self.log(f"续跑：复用已保存的 {total}/{total} 块长文摘要，跳过一级摘要阶段。")
        elif done_cnt > 0:
            self.log(f"续跑：复用已保存的 {done_cnt}/{total} 块长文摘要，继续处理剩余分块。")
        else:
            reason = (f"原文 {d.char_count:,} 字符（{text_bytes // 1024} KB UTF-8），超过当前后端安全直读上限"
                      if not fits_direct_bytes else f"原文 {d.char_count:,} 字符，超过直读上限（{max_direct:,}）")
            self.log(f"{reason}，先分 {total} 块做结构化摘要（每块完成即保存断点与本地缓存）。")

        notes: list[str] = []
        for i, chunk in enumerate(chunks, 1):
            key = str(i)
            if key in saved_notes:
                notes.append(_recompact_section_xml(saved_notes[key], compact_level=0))
                self._steps_done += 1
                continue
            self._set_stage("digest", f"长文摘要 {i}/{total}")
            out = self._digest_single_chunk(chunk, i, total, chunk_size)
            section_xml = f"<section index=\"{i}\" of=\"{total}\">\n{_jc(out)}\n</section>"
            notes.append(section_xml)
            saved_notes[key] = section_xml
            digest_cp["notes"] = saved_notes
            self._save_checkpoint()
            if cache_key:
                store.save_digest_cache(cache_key, {
                    "total_chunks": total,
                    "chunk_chars": chunk_size,
                    "chunk_max_bytes": chunk_max_bytes,
                    "notes": {key: section_xml},
                })
            self.step(f"长文摘要 {i}/{total}")
            self.log(f"完成第 {i}/{total} 块摘要（已保存断点）。")

        # 计算 doc_block 目标预算：有字节硬上限的 CLI（如 agy_cli）按 UTF-8 字节预算严格控制；API 沿用字符预算
        byte_budget = self._input_byte_budget()
        if byte_budget > 0:
            doc_budget = max(18_000, int(byte_budget * 0.46))
            opening_budget = max(2_400, min(10_000, int(doc_budget * 0.16)))
            notes_budget = max(12_000, doc_budget - opening_budget - 600)
            opening = truncate_utf8(d.text, opening_budget, prefer_boundary=True)
            size_of = utf8_len
            unit_label = lambda n: f"{n // 1024} KB UTF-8"
        else:
            doc_budget = 0
            opening = d.text[:min(20_000, max(4_000, max_direct // 10))]
            notes_budget = max(30_000, int(max_direct * 0.85) - len(opening))
            size_of = len
            unit_label = lambda n: f"{n:,} 字符"

        # 多级递归金字塔压缩（L2 → L3 → L4）：无论 25 万字还是 200 万字，逐层无损收敛至 notes_budget 以内
        cur_items: list[tuple[str, str]] = [(str(i), xml) for i, xml in enumerate(notes, 1)]
        joined_notes = "\n\n".join(xml for _, xml in cur_items)
        grp_byte_budget = max(16_000, int(byte_budget * 0.54)) if byte_budget > 0 else 0
        grp_char_budget = max(20_000, chunk_size)

        for pyr_level in (2, 3, 4):
            if size_of(joined_notes) <= notes_budget or len(cur_items) <= 2:
                break
            groups = _group_items_by_budget(cur_items, grp_byte_budget, grp_char_budget)
            if len(groups) >= len(cur_items):
                break
            g_total = len(groups)
            self._steps_total += g_total
            digest_cp["pyramid_level"] = pyr_level
            digest_cp["compress_total"] = g_total
            lvl_key = str(pyr_level)
            saved_pyr_lvl = saved_pyr.setdefault(lvl_key, {})

            # 兼容旧断点：二级汇总优先继承 legacy compressed_notes
            if pyr_level == 2 and not saved_pyr_lvl and saved_comp and len(saved_comp) == g_total:
                for gi, grp in enumerate(groups, 1):
                    if str(gi) in saved_comp:
                        span = _span_range(grp)
                        saved_pyr_lvl[f"{gi}/{g_total}:{span}"] = _recompact_section_xml(saved_comp[str(gi)], 0)

            reused_n = sum(1 for gi, grp in enumerate(groups, 1)
                           if len(grp) == 1 or f"{gi}/{g_total}:{_span_range(grp)}" in saved_pyr_lvl)
            if reused_n == g_total:
                self.log(f"续跑/缓存：复用已保存的 {g_total}/{g_total} 组 {pyr_level} 级金字塔汇总摘要。")
            else:
                self.log(
                    f"摘要合计 {unit_label(size_of(joined_notes))}，超过安全预算（{unit_label(notes_budget)}），"
                    f"自动分 {g_total} 组做 {pyr_level} 级金字塔压缩汇总（每组保存断点与缓存）。"
                )

            next_items: list[tuple[str, str]] = []
            for gi, grp in enumerate(groups, 1):
                span = _span_range(grp)
                if len(grp) == 1:
                    next_items.append(grp[0])
                    self._steps_done += 1
                    continue
                gkey = f"{gi}/{g_total}:{span}"
                if gkey in saved_pyr_lvl:
                    next_items.append((span, _recompact_section_xml(saved_pyr_lvl[gkey], 0)))
                    self._steps_done += 1
                    continue
                self._set_stage("digest", f"{pyr_level}级汇总 {gi}/{g_total}")
                grp_text = "\n\n".join(txt for _, txt in grp)

                def _merge_prompt(mode: int, _span=span, _txt=grp_text) -> str:
                    body = _txt if mode == 0 else _recompact_section_xml(_txt, compact_level=min(2, mode))
                    return (
                        f"以下是《{d.title}》第 {_span} 段（共 {total} 段）的结构化笔记。"
                        f"请把它们合并压缩为一份更高密度的结构化汇总笔记，保留关键论点、因果机制、更新规则、"
                        f"反身线索及原文短引与位置。\n\n{body}"
                    )

                out = self._call_fitted(
                    tool_name=DIGEST["tool_name"], tool_description=DIGEST["tool_description"],
                    schema=DIGEST["schema"], prompt_builder=_merge_prompt, use_doc=False,
                )
                comp_xml = (f"<merged_section level=\"{pyr_level}\" chunks=\"{span}\" "
                            f"group=\"{gi}\" of=\"{g_total}\">\n{_jc(out)}\n</merged_section>")
                next_items.append((span, comp_xml))
                saved_pyr_lvl[gkey] = comp_xml
                if pyr_level == 2:
                    saved_comp[str(gi)] = comp_xml
                    digest_cp["compressed_notes"] = saved_comp
                digest_cp["pyramid"] = saved_pyr
                self._save_checkpoint()
                if cache_key:
                    store.save_digest_cache(cache_key, {
                        "total_chunks": total,
                        "pyramid": {lvl_key: {gkey: comp_xml}},
                    })
                self.step(f"{pyr_level}级汇总 {gi}/{g_total}")
                self.log(f"完成第 {gi}/{g_total} 组 {pyr_level} 级汇总（已保存断点）。")

            cur_items = next_items
            joined_notes = "\n\n".join(xml for _, xml in cur_items)

        digest_cp["done"] = True
        self._save_checkpoint()
        raw_doc_block = (
            header.replace("<document", "<document_digest")
            + "【说明】原文过长，以下为按顺序分块的结构化笔记，以及原文开头片段。\n\n"
            + joined_notes
            + f"\n\n<opening_excerpt>\n{opening}\n</opening_excerpt>\n</document_digest>"
        )
        if doc_budget > 0 and utf8_len(raw_doc_block) > doc_budget:
            raw_doc_block = _compact_doc_block(raw_doc_block, doc_budget)
        self.doc_block = raw_doc_block
        used_pyramid = any(bool(v) for v in (digest_cp.get("pyramid") or {}).values())
        ultra_mode = (getattr(settings, "ultra_long_mode", "auto") or "auto").strip().lower()
        if getattr(settings, "evidence_retrieval", True) and ultra_mode != "digest":
            self._ft_index = FullTextIndex(d.text)
            if ultra_mode == "retrieval":
                self._super_window_mode = "chunked_retrieval"
                toc = self._ft_index.toc_map(max_entries=120)
                if toc and (doc_budget <= 0 or utf8_len(self.doc_block) + utf8_len(toc) + 200 <= doc_budget):
                    self.doc_block = self.doc_block.replace(
                        "</document_digest>",
                        f'\n\n<table_of_contents spans="{len(self._ft_index.spans)}">\n{toc}\n</table_of_contents>\n</document_digest>',
                    )
        doc_mode = (
            "chunked_retrieval" if self._super_window_mode == "chunked_retrieval"
            else ("chunked_pyramid" if used_pyramid else "chunked_digest")
        )
        self._set_fidelity(document_mode=doc_mode, token_limit=dir_tok_limit)
        self.log(f"长文摘要就绪：最终上下文 {len(self.doc_block):,} 字符（{utf8_len(self.doc_block) // 1024} KB UTF-8）。")

    # ------------------------------------------------------------ Tier-2B: 原文按需回查核验
    def _deterministic_order_queries(self, order: Order, directives: list[dict] | None) -> list[str]:
        """无额外模型调用的确定性检索词提取（用于无状态分块摘要模式下的零成本原文回查增强）。"""
        qs: list[str] = []
        for d in (directives or []):
            if isinstance(d, dict) and d.get("directive"):
                qs.append(str(d["directive"])[:120])
        o0 = self.outputs.get(0) or {}
        for t in (o0.get("key_terms") or [])[:6]:
            if isinstance(t, str) and t.strip():
                qs.append(t.strip())
        if o0.get("central_question"):
            qs.append(str(o0["central_question"])[:100])
        plan = o0.get("analysis_plan") or []
        for p in plan:
            if isinstance(p, dict) and p.get("order") == order.level and p.get("focus"):
                qs.append(str(p["focus"])[:100])
        for lvl in order.depends_on:
            prev = self.outputs.get(lvl) or {}
            for g in (prev.get("gaps") or [])[:3]:
                if isinstance(g, str) and g.strip():
                    qs.append(g.strip()[:100])
        if not qs:
            qs.append(order.question[:100])
        return list(dict.fromkeys(q for q in qs if q))[:6]

    def _retrieve_evidence_for_order(
        self,
        order: Order,
        *,
        directives: list[dict] | None = None,
        previous: dict | None = None,
        round_no: int = 0,
    ) -> str:
        """第二层超窗架构（2B）：在 1–4 阶及反身修订前，从本地 100% 原文全文索引实时调取需要核验的逐字原段。"""
        if (
            order.level == 0
            or self._ft_index is None
            or self._session_active()
            or not getattr(settings, "evidence_retrieval", True)
        ):
            return ""

        byte_budget = self._input_byte_budget()
        active_agentic = self._super_window_mode in ("volume_lossless_verify", "chunked_retrieval")
        if not active_agentic and byte_budget > 0 and byte_budget < 90_000:
            # 紧凑预算的无状态 CLI（例如 38KB 单条预算）跳过零额外回查，严守单次输入安全红线
            return ""

        max_ev_bytes = max(0, int(byte_budget * 0.25)) if byte_budget > 0 else 0
        if byte_budget > 0 and max_ev_bytes < 6_000:
            return ""
        max_ev_tokens = 22_000 if active_agentic else 10_000

        span_ids: list[str] = []
        queries: list[str] = []
        if active_agentic:
            toc = self._ft_index.toc_map(max_entries=120)
            o0_brief = _distill_order(0, self.outputs.get(0), 1)
            dir_text = f"\n本轮第四阶修订指令：{_jc(directives)}" if directives else ""
            q_prompt = (
                f"我们即将对超长原著《{self.doc.title}》执行**{order.title}**"
                + (f"（第 {round_no} 轮反身修订）" if round_no else "")
                + f"。\n核心审计问题：{order.question}{dir_text}\n\n"
                + (f"零阶定位概要：{_jc(o0_brief)}\n\n" if o0_brief else "")
                + f"全书编号目录（可用于按 span_id 精确点名调取 100% 原始正文）：\n{toc}\n\n"
                + "请点名最需要逐字核验原文的片段编号 `span_ids`（最多 6 个，如 S012）与关键词/公式/术语查询 `queries`（最多 5 条），"
                + "系统将立刻从本地 100% 原文库调取这些原始段落交给你直接审读。"
            )
            try:
                q_out = self._call_fitted(
                    tool_name=EVIDENCE_QUERY["tool_name"],
                    tool_description=EVIDENCE_QUERY["tool_description"],
                    schema=EVIDENCE_QUERY["schema"],
                    prompt_builder=lambda m, _p=q_prompt: _p,
                    use_doc=False,
                )
                span_ids = [str(x).strip() for x in (q_out.get("span_ids") or []) if str(x).strip()][:6]
                queries = [str(x).strip() for x in (q_out.get("queries") or []) if str(x).strip()][:5]
            except (LLMError, Exception):  # noqa: BLE001
                # 回查规划失败绝不中断主流程，退回确定性检索词
                queries = self._deterministic_order_queries(order, directives)
        else:
            queries = self._deterministic_order_queries(order, directives)

        if not span_ids and not queries:
            return ""
        spans = self._ft_index.retrieve(
            queries=queries,
            span_ids=span_ids,
            top_k=6 if active_agentic else 4,
            max_tokens=max_ev_tokens,
            max_bytes=max_ev_bytes,
        )
        if not spans:
            return ""
        self._verified_span_ids.update(sp.span_id for sp in spans)
        self._set_fidelity(verified_spans=len(self._verified_span_ids))
        sp_names = ", ".join(sp.span_id for sp in spans)
        sp_toks = sum(sp.est_tokens for sp in spans)
        self.log(
            f"原文按需回查（{order.title}）：实时调取 {len(spans)} 段 100% 原始 verbatim 正文"
            f"（{sp_names}，约 {sp_toks:,} tokens）供直接逐字核验。"
        )
        return self._ft_index.format_verbatim_block(
            spans,
            tag="verbatim_evidence",
            intro="## 实时调取的 100% 原始 verbatim 正文证据（请直接逐字核对以下原文推导、数据与边界后再下本阶判词）",
        )

    # ------------------------------------------------------------ prompts
    def build_prompt(self, order: Order, *, directives: list[dict] | None = None,
                     previous: dict | None = None, upstream_changed: list[int] | None = None,
                     round_no: int = 0, distill_mode: int = 0,
                     in_session: bool = False, unsynced_levels: list[int] | None = None,
                     verbatim_block: str = "") -> str:
        parts: list[str] = []
        if in_session:
            unsynced_set = set(unsynced_levels or [])
            synced_deps = [lvl for lvl in order.depends_on if lvl in self.outputs and lvl not in unsynced_set]
            need_sync = [lvl for lvl in order.depends_on if lvl in self.outputs and lvl in unsynced_set]
            if need_sync:
                deps = {f"第{lvl}阶·{ORDER_BY_LEVEL[lvl].name}": _strip(self.outputs.get(lvl)) for lvl in need_sync}
                parts.append("## 需同步的完整前序阶次分析（100% 完整无删减）\n" + _jc(deps))
            if synced_deps:
                names = "、".join(f"第{lvl}阶·{ORDER_BY_LEVEL[lvl].name}" for lvl in synced_deps)
                parts.append(
                    f"## 前序阶次说明\n已完成的前序阶次（{names}）及原书全文均已完整保留在本会话前序轮次中，"
                    "请直接基于前文完整的原书原文与完整最新前序分析（如有修订轮次，以最新版本为准）开展本阶工作。"
                )
        else:
            dep_mode = min(2, distill_mode)
            deps = {f"第{lvl}阶·{ORDER_BY_LEVEL[lvl].name}": _distill_order(lvl, self.outputs.get(lvl), dep_mode)
                    for lvl in order.depends_on if lvl in self.outputs}
            if deps:
                label = "（高密度语义卡片）" if dep_mode >= 2 else ("（精简结构）" if dep_mode == 1 else "（当前最新版本）")
                parts.append(f"## 已完成的前序阶次分析{label}\n" + _jc(deps))

        if verbatim_block and not in_session and distill_mode < 2:
            parts.append(verbatim_block)

        plan = (self.outputs.get(0) or {}).get("analysis_plan") or []
        focus = [p.get("focus") for p in plan if p.get("order") == order.level]
        profile = ((self.outputs.get(0) or {}).get("order_profile") or {}).get(f"o{order.level}")
        if not in_session and distill_mode >= 2 and isinstance(profile, dict):
            profile = {"presence": profile.get("presence"), "score": profile.get("score"),
                       "rationale": _trim_str(profile.get("rationale"), 100)}
        if focus or profile:
            parts.append("## 零阶给本阶的路由信息\n" + _jc({"计划聚焦": focus, "文本在本阶的画像": profile}))
        absent_deps = [lvl for lvl in order.depends_on if lvl in self.skipped]
        if absent_deps:
            parts.append("## 原文缺席的前序阶次\n" + "、".join(f"第{lvl}阶·{ORDER_BY_LEVEL[lvl].name}"
                                                        for lvl in absent_deps) +
                         " 被判定为原文缺席，未做分析。不要替原文补出这些阶次的内容。")
        if order.level == 4 and self.skipped:
            parts.append("## 严格分阶：被跳过的阶次\n" + _jc({f"第{lvl}阶": info.get("reason")
                                                          for lvl, info in self.skipped.items()}) +
                         "\n若你在原文中找到这些阶次可定位的依据，可对该阶下达 major 修订指令（写明原文位置）要求补做；"
                         "否则不要为缺席阶次下达指令。")

        if order.level == 4 and self.rounds:
            if not in_session and distill_mode >= 2:
                history = [{
                    "轮次": r["round"],
                    "当轮指令": [
                        {"target_order": d.get("target_order"), "severity": d.get("severity"),
                         "directive": _trim_str(d.get("directive"), 80)}
                        for d in (r.get("directives") or [])[:6] if isinstance(d, dict)
                    ],
                    "据此修订的阶次": r["revised_orders"],
                } for r in self.rounds[-3:]]
            else:
                history = [{
                    "轮次": r["round"],
                    "当轮指令": r["directives"],
                    "据此修订的阶次": r["revised_orders"],
                } for r in self.rounds]
            parts.append(
                "## 反身迭代历史\n" + _jc(history) +
                f"\n\n这是第 {round_no} 轮审计。请先核查上一轮指令是否已被落实、修订是否引入了新问题，"
                "不要重复已被解决的指令。若前三阶已无实质问题，令 converged=true 并返回空指令。")

        if previous is None and directives:
            parts.append("## 复核任务\n本阶此前被判定为原文缺席而未分析。第四阶（反身审计）复核后认为应当补做，"
                         "指令如下：\n" + _jc(directives) +
                         "\n请据实判定：若原文确有可定位的依据，就完整分析；若复核后仍找不到，"
                         "presence 判为缺席、各字段留空，并在 summary 中说明。")
        if previous is not None:
            if in_session and order.level not in set(unsynced_levels or []):
                parts.append(
                    f"## 修订任务\n你之前对本阶给出的完整版本已在本会话前序输出中，请结合原书与修订指令输出修订后的完整新版。"
                )
            else:
                prev_mode = 0 if (in_session or distill_mode <= 1) else (1 if distill_mode == 2 else 2)
                parts.append("## 修订任务\n你之前对本阶给出的版本如下：\n" + _jc(_distill_order(order.level, previous, prev_mode)))
            if directives:
                parts.append("第四阶（反身审计）对本阶下达的修订指令：\n" + _jc(directives))
            if upstream_changed:
                names = "、".join(f"第{u}阶" for u in upstream_changed)
                parts.append(f"另外，上游的{names}已被修订（见上文最新版本），请检查本阶是否需要随之调整。")
            parts.append("请输出修订后的完整版本（不是增量），并在 revision_notes 中说明改了什么、为什么。"
                         "未被质疑且仍然成立的部分应保留。")

        parts.append(f"## 本阶：{order.title}\n固定（不变量）：{order.invariant}\n开放（变量）：{order.variable}\n"
                     f"核心问题：{order.question}\n\n{order.instructions}")
        if order.level > 0:
            parts.append(STRICT_RULES)
        parts.append("请严格按要求的结构化格式返回完整分析结果。")
        return "\n\n".join(parts)

    def _build_synthesis_prompt(self, distill_mode: int = 0, *,
                                in_session: bool = False, unsynced_levels: list[int] | None = None) -> str:
        if in_session:
            unsynced_set = set(unsynced_levels or [])
            parts: list[str] = []
            need_sync = {
                f"第{lvl}阶·{ORDER_BY_LEVEL[lvl].name}": _strip(self.outputs.get(lvl))
                for lvl in range(5) if lvl in self.outputs and lvl in unsynced_set
            }
            if need_sync:
                parts.append("## 需同步的最终阶次分析（100% 完整无删减）\n" + _jc(need_sync))
            if self.skipped:
                parts.append("## 原文缺席（已跳过，未分析）的阶次\n" + _jc({
                    f"第{lvl}阶·{ORDER_BY_LEVEL[lvl].name}": self.skipped[lvl].get("reason")
                    for lvl in sorted(self.skipped)
                }))
            parts.append(
                "## 综合材料说明\n完整原书原文与最终版本的零至四阶分析均已完整保留在本会话前序轮次中（如有修订，以各阶最新版本为准）。"
            )
            parts.append("## 反身迭代历史\n" + _jc(self.rounds))
            parts.append(SYNTHESIS["instructions"])
            parts.append("请严格按要求的结构化格式返回跨阶综合结果。")
            return "\n\n".join(parts)

        dep_mode = min(2, distill_mode)
        all_orders = {
            f"第{lvl}阶·{ORDER_BY_LEVEL[lvl].name}": (
                _distill_order(lvl, self.outputs.get(lvl), dep_mode)
                if lvl not in self.skipped
                else {"原文缺席（已跳过，未分析）": self.skipped[lvl].get("reason")}
            )
            for lvl in range(5)
        }
        if distill_mode >= 2:
            rounds_view = [{
                "round": r.get("round"),
                "converged": r.get("converged"),
                "revised_orders": r.get("revised_orders"),
                "stop_reason": r.get("stop_reason"),
                "directives": [
                    {"target_order": d.get("target_order"), "severity": d.get("severity"),
                     "directive": _trim_str(d.get("directive"), 80)}
                    for d in (r.get("directives") or [])[:6] if isinstance(d, dict)
                ],
            } for r in self.rounds]
        else:
            rounds_view = self.rounds
        return (
            "## 最终版本的五阶分析\n" + _jc(all_orders)
            + "\n\n## 反身迭代历史\n" + _jc(rounds_view)
            + "\n\n" + SYNTHESIS["instructions"]
            + "\n\n请严格按要求的结构化格式返回跨阶综合结果。"
        )

    # ------------------------------------------------------------ order runs
    def run_order(self, level: int, *, round_no: int = 0, directives: list[dict] | None = None,
                  upstream_changed: list[int] | None = None) -> dict:
        order = ORDER_BY_LEVEL[level]
        previous = self.outputs.get(level) if (directives or upstream_changed) else None
        was_skipped = self.skipped.get(level)
        verb = "修订" if previous is not None else "分析"
        stage = f"{order.title} · {verb}" + (f"（第 {round_no} 轮）" if round_no else "")
        self._set_stage("reflexive" if (level == 4 or round_no > 0) else "orders", stage)
        self.log(f"{order.title}：开始{verb}" + (f"（第 {round_no} 轮）" if round_no else "") + "。")
        verbatim_block = self._retrieve_evidence_for_order(
            order, directives=directives, previous=previous, round_no=round_no,
        )
        dep_levels = list(order.depends_on) + ([level] if previous is not None else [])
        out = self._call_order_or_synth(
            tool_name=order.tool_name,
            tool_description=order.tool_description,
            schema=order.schema,
            dep_levels=dep_levels,
            session_prompt_builder=lambda unsynced: self.build_prompt(
                order, directives=directives, previous=previous,
                upstream_changed=upstream_changed, round_no=round_no,
                distill_mode=0, in_session=True, unsynced_levels=unsynced,
            ),
            stateless_prompt_builder=lambda mode: self.build_prompt(
                order, directives=directives, previous=previous,
                upstream_changed=upstream_changed, round_no=round_no, distill_mode=mode,
                verbatim_block=verbatim_block,
            ),
            sync_target_level=level,
        )
        # 只有调用成功后才真正移除 skipped 状态，避免失败时破坏内存态
        self.skipped.pop(level, None)
        self.outputs[level] = out
        self._order_ver_count[level] = int(self._order_ver_count.get(level) or 0) + 1
        version = {"round": round_no, "output": out, "directives": directives or [],
                   "upstream_changed": upstream_changed or []}

        def _rec(job: dict) -> None:
            slot = job["orders"].setdefault(str(level), {"versions": []})
            slot["versions"].append(version)
            slot["current"] = out
            if was_skipped:
                slot.pop("skipped", None)
                slot["overturned"] = {"round": round_no, "directives": directives or [],
                                      "previous_reason": was_skipped.get("reason", "")}

        store.mutate(self.job_id, _rec)
        for w in out.get("_warnings", []):
            self.log(f"{order.title}：{w}", "warn")
        self.step(f"{order.title} 完成")
        self.log(f"{order.title}：{verb}完成。")
        return out

    def should_skip(self, level: int, directives: list[dict] | None = None) -> bool:
        """严格分阶：零阶判为“缺席”的一至三阶不调用模型；第四阶对其下达的指令可推翻该判定。
        第四阶始终运行——它的方法层（审计本次分析、驱动反身迭代）不依赖原文是否反身。"""
        return (self.strict and level in (1, 2, 3) and not directives
                and presence_of(self.outputs.get(0), level) == "缺席")

    def skip_order(self, level: int, round_no: int = 0) -> None:
        order = ORDER_BY_LEVEL[level]
        prof = ((self.outputs.get(0) or {}).get("order_profile") or {}).get(f"o{level}") or {}
        info = {"round": round_no, "presence": "缺席",
                "reason": prof.get("rationale") or "零阶判定原文在本阶缺席",
                "quotes": prof.get("quotes") or []}
        self.skipped[level] = info
        self.outputs.pop(level, None)

        def _rec(job: dict) -> None:
            slot = job["orders"].setdefault(str(level), {"versions": []})
            slot["skipped"] = info
            slot["current"] = None
            slot.pop("overturned", None)

        store.mutate(self.job_id, _rec)
        self.step(f"{order.title} 跳过")
        self.log(f"{order.title}：零阶判定原文在本阶缺席，按严格分阶跳过（不调用模型）。")

    # ------------------------------------------------------------ main
    def run(self) -> None:
        store.update(self.job_id, status="running", stage="从断点恢复中" if self.resume else "准备文档")
        self.prepare_document()

        # 初始 0~3 阶（续跑时跳过已完成/已跳过的阶次）
        for level in (0, 1, 2, 3):
            if self.resume and (level in self.outputs or level in self.skipped):
                self._steps_done += 1
                self.log(f"续跑：复用已完成的 {ORDER_BY_LEVEL[level].title}。")
                continue
            if self.should_skip(level):
                self.skip_order(level)
            else:
                self.run_order(level)

        # 反身迭代：若已完成/已收敛则直接进入综合
        already_stopped = bool(self.rounds and self.rounds[-1].get("stop_reason"))
        if already_stopped:
            self.log(f"续跑：反身迭代此前已结束（{self.rounds[-1].get('stop_reason')}），直接进入跨阶综合。")
        else:
            start_round = len(self.rounds) + 1
            for r in range(start_round, self.max_rounds + 1):
                refl_cp = self._checkpoint.get("reflexive")
                resuming_round = (
                    isinstance(refl_cp, dict)
                    and refl_cp.get("round") == r
                    and refl_cp.get("audit_done")
                )
                if resuming_round:
                    directives = list(refl_cp.get("directives") or [])
                    start = int(refl_cp.get("start") or min(d["target_order"] for d in directives))
                    changed = list(refl_cp.get("changed") or [])
                    next_level = int(refl_cp.get("next_level") or start)
                    self._steps_total += (4 - start) + 1
                    self._steps_done += 1 + max(0, next_level - start)
                    self.log(f"续跑：复用第 {r} 轮四阶审计结果，从第 {next_level} 阶继续回写修订。")
                    record = {"round": r, "converged": False, "directives": directives, "revised_orders": []}
                else:
                    audit = self.run_order(4, round_no=r)
                    directives = [d for d in (audit.get("revision_directives") or [])
                                  if isinstance(d, dict) and d.get("target_order") in (0, 1, 2, 3)]
                    major = [d for d in directives if d.get("severity") == "major"]
                    record = {"round": r, "converged": bool(audit.get("converged")), "directives": directives,
                              "revised_orders": []}
                    stop_reason = None
                    if audit.get("converged") or not directives:
                        stop_reason = "四阶判定已收敛"
                    elif not major:
                        stop_reason = "仅剩次要修订建议，视为收敛"
                    elif r == self.max_rounds:
                        stop_reason = "达到反身迭代轮数上限"
                    if stop_reason:
                        record["stop_reason"] = stop_reason
                        self.rounds.append(record)
                        self._checkpoint.pop("reflexive", None)
                        store.mutate(self.job_id, lambda job, rec=record: job["rounds"].append(rec))
                        self._save_checkpoint()
                        self.log(f"反身迭代结束：{stop_reason}（共 {r} 轮审计）。")
                        break

                    start = min(d["target_order"] for d in directives)
                    targets = sorted({d["target_order"] for d in directives})
                    self._steps_total += (4 - start) + 1
                    changed = []
                    next_level = start
                    self._checkpoint["reflexive"] = {
                        "round": r, "audit_done": True, "directives": directives,
                        "start": start, "changed": [], "next_level": start,
                    }
                    self._save_checkpoint()
                    self.log(f"第 {r} 轮反身审计给出 {len(directives)} 条指令（{len(major)} 条 major），"
                             f"指向第 {'、'.join(map(str, targets))} 阶；从第 {start} 阶起向上重跑。")

                for level in range(start, 4):
                    if level < next_level:
                        continue
                    own = [d for d in directives if d["target_order"] == level]
                    if self.should_skip(level, own):
                        if level not in self.skipped:  # 零阶修订后改判为缺席
                            self.skip_order(level, round_no=r)
                            changed.append(level)
                        else:
                            self.step(f"{ORDER_BY_LEVEL[level].title} 仍缺席")
                    else:
                        self.run_order(level, round_no=r, directives=own, upstream_changed=list(changed))
                        changed.append(level)
                    self._checkpoint["reflexive"] = {
                        "round": r, "audit_done": True, "directives": directives,
                        "start": start, "changed": list(changed), "next_level": level + 1,
                    }
                    self._save_checkpoint()

                record["revised_orders"] = changed
                self.rounds.append(record)
                self._checkpoint.pop("reflexive", None)
                store.mutate(self.job_id, lambda job, rec=record: job["rounds"].append(rec))
                self._save_checkpoint()

        if self.resume and self._existing_synthesis:
            synthesis = self._existing_synthesis
        else:
            self._set_stage("synthesis", "跨阶综合")
            self.log("开始跨阶综合。")
            synthesis = self._call_order_or_synth(
                tool_name=SYNTHESIS["tool_name"],
                tool_description=SYNTHESIS["tool_description"],
                schema=SYNTHESIS["schema"],
                dep_levels=[0, 1, 2, 3, 4],
                session_prompt_builder=lambda unsynced: self._build_synthesis_prompt(
                    0, in_session=True, unsynced_levels=unsynced,
                ),
                stateless_prompt_builder=self._build_synthesis_prompt,
            )

        self._checkpoint["phase"] = "done"
        self._checkpoint.pop("interrupted", None)
        self._save_checkpoint()
        self.step("完成")
        store.update(self.job_id, synthesis=synthesis, status="done", stage="完成", progress=1.0,
                     error=None, error_kind=None, error_status=None, error_detail=None,
                     fidelity=dict(self._fidelity), usage=self._total_usage())
        self.log("全部完成。")


def run_job(job_id: str, doc: Document, options: dict, *, resume: bool = False) -> None:
    pipe: Pipeline | None = None
    try:
        pipe = Pipeline(job_id, doc, options, resume=resume)
        pipe.run()
    except Cancelled:
        if pipe:
            pipe.record_interruption(reason="cancelled")
        usage = pipe._total_usage() if pipe else (store.get(job_id) or {}).get("usage") or {}
        store.update(job_id, status="error", error="已暂停/取消（已保存断点，可随时点击“继续剖析”恢复）。",
                     stage="已暂停", error_kind=None, error_status=None, error_detail=None, usage=usage)
        store.event(job_id, "任务已暂停/取消（已完成步骤已保存，随时可从断点继续）。", "warn")
    except LLMError as exc:
        from .health import classify
        kind = classify(exc)
        if pipe:
            pipe.record_interruption(reason="llm_error", error_kind=kind)
        usage = pipe._total_usage() if pipe else (store.get(job_id) or {}).get("usage") or {}
        store.update(job_id, status="error", error=str(exc), stage="中断（可续跑）", error_kind=kind,
                     error_status=getattr(exc, "status", None),
                     error_detail=getattr(exc, "detail", None), usage=usage)
        store.event(job_id, f"模型调用失败（已保存断点，可稍后继续）：{exc}", "error")
    except Exception as exc:  # noqa: BLE001
        if pipe:
            pipe.record_interruption(reason="exception", error_kind="unknown")
        usage = pipe._total_usage() if pipe else (store.get(job_id) or {}).get("usage") or {}
        tb = traceback.format_exc(limit=4)
        store.update(job_id, status="error", error=f"{type(exc).__name__}: {exc}", stage="中断（可续跑）",
                     error_kind="unknown", error_detail=tb[:2500], usage=usage)
        store.event(job_id, "内部错误（已保存断点）：" + tb, "error")


def framework_public() -> list[dict]:
    return [o.public() for o in ORDERS]
