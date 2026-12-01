"""把任务结果导出为 Markdown（含 Mermaid 因果回路图）。"""
from __future__ import annotations

from typing import Any

from .labels import LABELS
from .orders import ORDER_BY_LEVEL


def _label(k: str) -> str:
    return LABELS.get(k, k)


def _fmt_scalar(v: Any) -> str:
    if isinstance(v, bool):
        return "是" if v else "否"
    if isinstance(v, float):
        return f"{v:.2f}"
    return str(v).replace("\n", " ").replace("|", "\\|")


def _is_flat(obj: dict) -> bool:
    return all(not isinstance(v, (dict, list)) or (isinstance(v, list) and all(not isinstance(x, (dict, list)) for x in v))
               for v in obj.values())


def render_value(v: Any, depth: int = 0) -> str:
    if v is None or v == "" or v == [] or v == {}:
        return "_（无）_\n"
    if isinstance(v, (str, int, float, bool)):
        return _fmt_scalar(v) + "\n"
    if isinstance(v, list):
        if all(not isinstance(x, (dict, list)) for x in v):
            return "".join(f"- {_fmt_scalar(x)}\n" for x in v)
        if all(isinstance(x, dict) and _is_flat(x) for x in v):
            keys: list[str] = []
            for x in v:
                for k in x:
                    if k not in keys:
                        keys.append(k)
            lines = ["| " + " | ".join(_label(k) for k in keys) + " |",
                     "|" + "---|" * len(keys)]
            for x in v:
                cells = []
                for k in keys:
                    c = x.get(k, "")
                    cells.append("、".join(map(_fmt_scalar, c)) if isinstance(c, list) else _fmt_scalar(c))
                lines.append("| " + " | ".join(cells) + " |")
            return "\n".join(lines) + "\n"
        return "".join(f"\n**#{i}**\n\n" + render_value(x, depth + 1) for i, x in enumerate(v, 1))
    if isinstance(v, dict):
        out = []
        prev_block = False
        for k, sub in v.items():
            if k == "revision_notes" and not sub:
                continue
            if isinstance(sub, (dict, list)):
                out.append(f"\n{'#' * min(6, depth + 4)} {_label(k)}\n\n{render_value(sub, depth + 1)}")
                prev_block = True
            else:
                lead = "\n" if prev_block else ""
                out.append(f"{lead}- **{_label(k)}**：{_fmt_scalar(sub) if sub not in ('', None) else '（无）'}\n")
                prev_block = False
        return "".join(out)
    return str(v) + "\n"


PRESENCE_MARK = {"显性": "●", "隐性": "◐", "缺席": "○"}


def presence_md(p: Any) -> str:
    """本阶的“原文在场判定”（严格分阶）。旧记录没有该字段时返回空串。"""
    if not isinstance(p, dict) or not p.get("level"):
        return ""
    lv = str(p.get("level"))
    out = f"\n> **原文在场判定：{PRESENCE_MARK.get(lv, '')} {lv}**"
    if p.get("basis"):
        out += f"　{_fmt_scalar(p['basis'])}"
    quotes = [q for q in (p.get("quotes") or []) if q]
    if quotes:
        out += "\n>\n" + "\n".join(f"> - “{_fmt_scalar(q)}”" for q in quotes)
    return out + "\n"


def mermaid_cld(order2: dict) -> str:
    links = order2.get("causal_links") or []
    if not links:
        return ""
    names: dict[str, str] = {}

    def nid(name: str) -> str:
        if name not in names:
            names[name] = f"v{len(names)}"
        return names[name]

    lines = ["flowchart LR"]
    for link in links:
        a, b = str(link.get("from", "?")), str(link.get("to", "?"))
        pol = link.get("polarity", "+")
        delay = " ⧗" if link.get("delay") == "long" else ""
        lines.append(f'  {nid(a)}["{a}"] -->|"{pol}{delay}"| {nid(b)}["{b}"]')
    return "```mermaid\n" + "\n".join(lines) + "\n```\n"


def job_to_markdown(job: dict) -> str:
    doc = job.get("document", {})
    out = [f"# 五阶反身剖析：{doc.get('title', '')}\n",
           f"- 来源：{doc.get('source', '')}（{doc.get('media_type', '')}，{doc.get('char_count', 0):,} 字符）",
           f"- 模型：{(job.get('options') or {}).get('provider', '')} {(job.get('options') or {}).get('model', '')}".rstrip()]
    fid = job.get("fidelity") if isinstance(job.get("fidelity"), dict) else None
    if fid and (fid.get("document_label") or fid.get("prior_label")):
        badge = "无损全量" if fid.get("lossless") else "含压缩/摘要"
        out.append(f"- 上下文保真：{fid.get('document_label', '')} ｜ {fid.get('prior_label', '')}（{badge}）")
    out.append(f"- 状态：{job.get('status')}　反身审计轮数：{len(job.get('rounds', []))}\n")
    verdict = (job.get("synthesis") or {}).get("order_structure_verdict") or \
        ((job.get("orders", {}).get("0") or {}).get("current") or {}).get("order_structure")
    if verdict:
        out.append(f"> **阶次结构判定**：{verdict}\n")
    syn = job.get("synthesis")
    if syn:
        out.append("## 综合\n")
        out.append(render_value(syn, 1))
    for lvl in range(5):
        slot = job.get("orders", {}).get(str(lvl))
        if not slot:
            continue
        order = ORDER_BY_LEVEL[lvl]
        out.append(f"\n## {order.title}\n")
        out.append(f"> 固定：{order.invariant}　｜　开放：{order.variable}\n>\n> {order.question}\n")
        if slot.get("skipped"):
            sk = slot["skipped"]
            out.append(f"\n> **本阶：○ 原文缺席**（严格分阶：零阶判定原文没有本阶内容，未调用模型、未作分析）\n>\n"
                       f"> 判定依据：{_fmt_scalar(sk.get('reason') or '（无）')}\n")
            continue
        cur = dict(slot.get("current") or {})
        if slot.get("overturned"):
            out.append("\n> ⟲ 本阶曾被判为原文缺席，第 "
                       f"{slot['overturned'].get('round')} 轮反身审计复核后推翻该判定并补做。\n")
        out.append(presence_md(cur.pop("presence", None)))
        ext = cur.pop("analyst_extensions", None)
        if lvl == 2:
            cld = mermaid_cld(cur)
            if cld:
                out.append("\n### 因果回路图\n\n" + cld)
        out.append(render_value(cur, 1))
        if ext:
            out.append("\n### 分析者延伸（非原文内容，与上文严格分开）\n\n" + render_value(ext, 2))
        if len(slot.get("versions", [])) > 1:
            out.append(f"\n_本阶共 {len(slot['versions'])} 个版本，以上为最终版。_\n")
    if job.get("rounds"):
        out.append("\n## 反身迭代历史\n")
        for r in job["rounds"]:
            out.append(f"\n### 第 {r['round']} 轮审计\n")
            if r.get("stop_reason"):
                out.append(f"- 结束原因：{r['stop_reason']}\n")
            if r.get("revised_orders"):
                out.append(f"- 重跑阶次：{'、'.join(map(str, r['revised_orders']))}\n")
            out.append(render_value(r.get("directives") or [], 2))
    return "\n".join(out)
