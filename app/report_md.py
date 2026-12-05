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
    dmeta = doc.get("meta") if isinstance(doc.get("meta"), dict) else {}
    media_extras = [x for x in (dmeta.get("platform"), dmeta.get("duration_str"), dmeta.get("extract_label")) if x]
    media_suffix = f" · {' · '.join(media_extras)}" if media_extras else ""
    out = [f"# 五阶反身剖析：{doc.get('title', '')}\n",
           f"- 来源：{doc.get('source', '')}（{doc.get('media_type', '')}，{doc.get('char_count', 0):,} 字符{media_suffix}）",
           f"- 模型：{(job.get('options') or {}).get('provider', '')} {(job.get('options') or {}).get('model', '')}".rstrip()]
    fid = job.get("fidelity") if isinstance(job.get("fidelity"), dict) else None
    if fid and (fid.get("document_label") or fid.get("prior_label")):
        badge = "无损全量" if fid.get("lossless") else ("准无损·分卷+原文回查" if fid.get("quasi_lossless") else "含压缩/摘要")
        extras = []
        if fid.get("est_tokens"):
            lh = f"，{fid['lang_hint']}" if fid.get("lang_hint") else ""
            extras.append(f"约 {int(fid['est_tokens']):,} tokens{lh}")
        if fid.get("volumes_count") and int(fid["volumes_count"]) > 1:
            extras.append(f"分 {int(fid['volumes_count'])} 卷无损")
        if fid.get("verified_spans"):
            extras.append(f"回查原文 {int(fid['verified_spans'])} 段")
        ext_s = f" · {' · '.join(extras)}" if extras else ""
        out.append(f"- 上下文保真：{fid.get('document_label', '')} ｜ {fid.get('prior_label', '')}（{badge}）{ext_s}")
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
    rw = job.get("rewrite")
    if isinstance(rw, dict) and rw.get("status") == "done" and isinstance(rw.get("result"), dict):
        from .rewrite import rewrite_to_markdown

        rw_md = rewrite_to_markdown(rw, orig_title=str(doc.get("title") or ""), base_level=2, multi_model=False)
        if rw_md:
            out.append("\n" + rw_md.rstrip())
    return "\n".join(out)


_CN_NUM = ("零", "一", "二", "三", "四")
_LETTERS = "ABCDEFGHIJKL"
_STATUS_CN = {"queued": "排队中", "running": "剖析中", "done": "已完成", "error": "出错"}


def _job_presence(job: dict, lvl: int) -> str | None:
    slot = (job.get("orders") or {}).get(str(lvl)) or {}
    cur = slot.get("current") if isinstance(slot.get("current"), dict) else {}
    p = cur.get("presence") if isinstance(cur.get("presence"), dict) else {}
    if p.get("level"):
        return str(p["level"])
    if slot.get("skipped"):
        return "缺席"
    o0 = ((job.get("orders") or {}).get("0") or {}).get("current") or {}
    prof = (o0.get("order_profile") or {}).get(f"o{lvl}") or {}
    return str(prof["presence"]) if isinstance(prof, dict) and prof.get("presence") else None


def _job_score(job: dict, lvl: int) -> float | None:
    o0 = ((job.get("orders") or {}).get("0") or {}).get("current") or {}
    if lvl == 0:
        v = o0.get("classification_confidence")
        return float(v) if isinstance(v, (int, float)) else None
    slot = (job.get("orders") or {}).get(str(lvl))
    if not isinstance(slot, dict):
        return None
    if slot.get("skipped") and not slot.get("current"):
        return 0.0
    cur = slot.get("current") if isinstance(slot.get("current"), dict) else {}
    te = cur.get("text_engagement") if isinstance(cur.get("text_engagement"), dict) else {}
    v = te.get("score")
    if isinstance(v, (int, float)):
        return float(v)
    prof = (o0.get("order_profile") or {}).get(f"o{lvl}") or {}
    pv = prof.get("score") if isinstance(prof, dict) else None
    return float(pv) if isinstance(pv, (int, float)) else None


def _job_tag(jobs: list[dict], j: dict) -> str:
    idx = jobs.index(j)
    return _LETTERS[idx] if idx < len(_LETTERS) else str(idx + 1)


def _model_display(j: dict) -> str:
    from .config import CLI_PROVIDERS, settings

    opts = j.get("options") or {}
    p = str(opts.get("provider") or "")
    m = str(opts.get("model") or "")
    m_lbl = "默认模型" if (not m or m == "default") and p in CLI_PROVIDERS else (m or "default")
    return f"{settings.label_for(p)} · {m_lbl}" if p else m_lbl


def compute_compare_findings(jobs: list[dict]) -> dict[str, list[str]]:
    """计算多模型对比的「一致与分歧」（与前端 compareFindings 口径完全一致，供导出与跨模型改写共用）。"""
    done = [j for j in jobs if (j.get("orders") or {}).get("0")]
    if len(done) < 2:
        return {"agree": [], "differ": []}
    agree: list[str] = []
    differ: list[str] = []

    def o0(j: dict) -> dict:
        return ((j.get("orders") or {}).get("0") or {}).get("current") or {}

    def facet(label: str, fn) -> None:
        vals = [(j, fn(j)) for j in done]
        vals = [(j, v) for j, v in vals if v]
        if len(vals) < 2:
            return
        uniq = list(dict.fromkeys(v for _, v in vals))
        if len(uniq) == 1:
            agree.append(f"{label}：{uniq[0]}")
        else:
            differ.append(f"{label}：" + "；".join(f"[{_job_tag(jobs, j)}] {v}" for j, v in vals))

    facet("主导阶次", lambda j: "+".join(
        f"{_CN_NUM[o]}阶" for o in sorted(x for x in (o0(j).get("dominant_orders") or []) if isinstance(x, int) and 0 <= x <= 4)
    ))
    facet("体裁（媒介）", lambda j: str(o0(j).get("medium") or ""))
    facet("Adler 大类", lambda j: str(o0(j).get("adler_kind") or ""))
    facet(
        "首要学科",
        lambda j: (
            sorted((o0(j).get("genres") or []), key=lambda g: -(g.get("weight") or 0) if isinstance(g, dict) else 0)[0].get("genre", "")
            if (o0(j).get("genres") or []) and isinstance((o0(j).get("genres") or [])[0], dict) else ""
        ),
    )

    for lvl in (1, 2, 3, 4):
        pvals = [(j, _job_presence(j, lvl)) for j in done]
        pvals = [(j, v) for j, v in pvals if v]
        if len(pvals) >= 2:
            uniq = list(dict.fromkeys(v for _, v in pvals))
            if len(uniq) == 1:
                agree.append(f"{_CN_NUM[lvl]}阶在场判定：{PRESENCE_MARK.get(uniq[0], '')} {uniq[0]}")
            else:
                differ.append(
                    f"{_CN_NUM[lvl]}阶在场判定不一致："
                    + " ".join(f"[{_job_tag(jobs, j)}] {PRESENCE_MARK.get(v, '')}{v}" for j, v in pvals)
                    + "——建议回到原文核对该阶引文依据。"
                )
        svals = [(j, _job_score(j, lvl)) for j in done]
        svals = [(j, v) for j, v in svals if isinstance(v, (int, float))]
        if len(svals) >= 2:
            vs = [v for _, v in svals]
            spread = max(vs) - min(vs)
            if spread > 0.3:
                differ.append(
                    f"{_CN_NUM[lvl]}阶强度分差 {spread:.2f}："
                    + "；".join(f"[{_job_tag(jobs, j)}] {round(v * 100)}%" for j, v in svals)
                )
    return {"agree": agree, "differ": differ}


def _fmt_dur(seconds: float) -> str:
    if seconds < 60:
        return f"{round(seconds)} 秒"
    if seconds < 3600:
        return f"{int(seconds // 60)} 分 {round(seconds % 60)} 秒"
    return f"{seconds / 3600:.1f} 小时"


def compare_to_markdown(
    jobs: list[dict],
    *,
    compare_rewrite: dict | None = None,
    source_text: str | None = None,
) -> str:
    """把多模型对比视图导出为结构完整的 Markdown 报告。"""
    if not jobs:
        return "# 多模型对比报告\n\n_（无可对比记录）_\n"
    first = jobs[0]
    d = first.get("document") or {}
    o0_first = ((first.get("orders") or {}).get("0") or {}).get("current") or {}
    title = (first.get("library") or {}).get("title") or o0_first.get("title") or d.get("title") or "多模型对比"
    h0 = str(d.get("doc_hash") or "")
    same_doc = all(str((j.get("document") or {}).get("doc_hash") or "") == h0 for j in jobs)

    out: list[str] = [f"# 多模型对比报告：{title}\n"]
    meta = [f"- 参与对比模型：{len(jobs)} 个"]
    if h0:
        meta.append(f"- 原文指纹：`{h0}`")
    if d.get("char_count"):
        meta.append(f"- 篇幅：{int(d['char_count']):,} 字符（{d.get('media_type') or 'text'}）")
    if d.get("source"):
        meta.append(f"- 来源：{d['source']}")
    out.append("\n".join(meta) + "\n")
    if not same_doc:
        out.append("> **注意**：所选记录不是同一份原文（原文指纹不同），以下比较仅供参考。\n")

    # 1. 模型概览
    out.append("## 模型概览\n")
    out.append("| 编号 | 模型 | 状态 | 耗时 | 调用 / 令牌 | 反身审计 | 严格分阶 |")
    out.append("|---|---|---|---|---|---|---|")
    for idx, j in enumerate(jobs):
        tag = _LETTERS[idx] if idx < len(_LETTERS) else str(idx + 1)
        u = j.get("usage") or {}
        dur = _fmt_dur(max(0.0, float((j.get("updated_at") or 0) - (j.get("created_at") or 0)))) if j.get("updated_at") and j.get("created_at") else "—"
        st = _STATUS_CN.get(str(j.get("status") or ""), str(j.get("status") or ""))
        conv = any(r.get("converged") for r in (j.get("rounds") or []) if isinstance(r, dict))
        rnd = f"{len(j.get('rounds') or [])} 轮" + ("（已收敛）" if conv else "")
        tok_str = f"{u.get('calls') or 0} 次 · 入 {u.get('input_tokens') or 0:,} / 出 {u.get('output_tokens') or 0:,}"
        strict = "关" if (j.get("options") or {}).get("strict") is False else "开"
        out.append(f"| {tag} | {_fmt_scalar(_model_display(j))} | {st} | {dur} | {tok_str} | {rnd} | {strict} |")
    out.append("")

    # 2. 一致与分歧
    findings = compute_compare_findings(jobs)
    out.append("## 一致与分歧\n")
    out.append("### ✓ 共识（多个模型独立得出，较可靠）\n")
    if findings["agree"]:
        out.extend(f"- {item}" for item in findings["agree"])
    else:
        out.append("_（暂无完全一致的判定，或少于两个模型完成零阶）_")
    out.append("\n### ≠ 分歧（最值得回到原文核对之处）\n")
    if findings["differ"]:
        out.extend(f"- {item}" for item in findings["differ"])
    else:
        out.append("_（主要判定没有分歧）_")
    out.append("")

    # 3. 阶次结构判定
    out.append("## 阶次结构判定\n")
    out.append("| 模型 | 阶次结构判定 |")
    out.append("|---|---|")
    for idx, j in enumerate(jobs):
        tag = _LETTERS[idx] if idx < len(_LETTERS) else str(idx + 1)
        v = (j.get("synthesis") or {}).get("order_structure_verdict") or (((j.get("orders") or {}).get("0") or {}).get("current") or {}).get("order_structure") or "（未生成）"
        out.append(f"| [{tag}] {_fmt_scalar(_model_display(j))} | {_fmt_scalar(v)} |")
    out.append("")

    # 4. 五阶在场与强度矩阵
    out.append("## 五阶在场与强度矩阵\n")
    cols = [f"[{_LETTERS[i] if i < len(_LETTERS) else i + 1}] {_fmt_scalar(_model_display(j))}" for i, j in enumerate(jobs)]
    out.append("| 阶次 | " + " | ".join(cols) + " | 共识 / 分差 |")
    out.append("|---|" + "---|" * (len(jobs) + 1))
    for lvl in range(5):
        order = ORDER_BY_LEVEL[lvl]
        row_cells = []
        pres_list: list[str] = []
        scores: list[float] = []
        for j in jobs:
            if not (j.get("orders") or {}).get(str(lvl)):
                row_cells.append("—")
                continue
            pr = _job_presence(j, lvl) if lvl > 0 else None
            sc = _job_score(j, lvl)
            if pr:
                pres_list.append(pr)
            if isinstance(sc, (int, float)):
                scores.append(float(sc))
            if lvl == 0:
                med = (((j.get("orders") or {}).get("0") or {}).get("current") or {}).get("medium") or ""
                pct_s = f"{round(sc * 100)}%" if isinstance(sc, (int, float)) else ""
                row_cells.append(f"{pct_s} {med}".strip() or "—")
            else:
                mark = f"{PRESENCE_MARK.get(pr or '', '')}{pr}" if pr else ""
                pct_s = "" if pr == "缺席" else (f"{round(sc * 100)}%" if isinstance(sc, (int, float)) else "")
                row_cells.append(f"{mark} {pct_s}".strip() or "—")
        if len(scores) < 2:
            cons = "—"
        else:
            spread = max(scores) - min(scores)
            uniq_p = list(dict.fromkeys(pres_list))
            diverge = len(uniq_p) > 1 or spread > 0.3
            p_desc = ""
            if lvl > 0 and pres_list:
                if len(uniq_p) == 1:
                    p_desc = f"一致：{uniq_p[0]} · "
                else:
                    counts = {k: pres_list.count(k) for k in uniq_p}
                    p_desc = "分歧：" + "/".join(f"{k}×{c}" for k, c in counts.items()) + " · "
            cons = f"{'≠' if diverge else '✓'} {p_desc}分差 {spread:.2f}"
        out.append(f"| {_CN_NUM[lvl]}阶 · {order.name} | " + " | ".join(row_cells) + f" | {cons} |")
    out.append("")

    # 5. 各阶要点并排
    out.append("## 各阶要点并排\n")
    for lvl in range(5):
        order = ORDER_BY_LEVEL[lvl]
        out.append(f"### {_CN_NUM[lvl]}阶 · {order.name}\n")
        for idx, j in enumerate(jobs):
            tag = _LETTERS[idx] if idx < len(_LETTERS) else str(idx + 1)
            slot = (j.get("orders") or {}).get(str(lvl))
            head = f"#### [{tag}] {_model_display(j)}\n"
            if not isinstance(slot, dict):
                out.append(head + "_（本阶尚未生成）_\n")
                continue
            if slot.get("skipped") and not slot.get("current"):
                reason = (slot.get("skipped") or {}).get("reason") or ""
                out.append(head + f"> **○ 原文缺席**（严格分阶未调用模型）{('：' + reason) if reason else ''}\n")
                continue
            cur = slot.get("current") or {}
            if lvl == 0:
                thesis = cur.get("thesis") or ""
                tags = " · ".join(x for x in (cur.get("medium"), cur.get("adler_kind"), cur.get("subject_domain")) if x)
                out.append(head + (f"- 定位：{tags}\n" if tags else "") + f"- 主旨：{thesis}\n")
            else:
                pr = (cur.get("presence") or {}) if isinstance(cur.get("presence"), dict) else {}
                plv = pr.get("level") or ""
                p_line = f"- 在场判定：{PRESENCE_MARK.get(plv, '')} {plv}" + (f"（{pr.get('basis')}）" if pr.get("basis") else "") if plv else ""
                summary = cur.get("summary") or ""
                ext_n = len(cur.get("analyst_extensions") or [])
                lines = [head.rstrip()]
                if p_line:
                    lines.append(p_line)
                if summary:
                    lines.append(f"- 要点：{summary}")
                if ext_n:
                    lines.append(f"- 分析者延伸：{ext_n} 项（非原文，见该模型完整报告）")
                out.append("\n".join(lines) + "\n")

    # 6. 综合摘要并排
    out.append("## 综合摘要并排\n")
    for idx, j in enumerate(jobs):
        tag = _LETTERS[idx] if idx < len(_LETTERS) else str(idx + 1)
        es = (j.get("synthesis") or {}).get("executive_summary") or "（综合尚未生成）"
        out.append(f"### [{tag}] {_model_display(j)}\n\n{es}\n")

    # 7. 跨模型反身深度改写（如有）
    if isinstance(compare_rewrite, dict) and compare_rewrite.get("status") == "done" and isinstance(compare_rewrite.get("result"), dict):
        from .rewrite import rewrite_to_markdown

        rw_md = rewrite_to_markdown(compare_rewrite, orig_title=str(title), base_level=2, multi_model=True)
        if rw_md:
            out.append("\n" + rw_md.rstrip() + "\n")

    # 8. 可选附带原文
    if source_text:
        out.append(f"\n## 原文（{len(source_text):,} 字符）\n\n{source_text}\n")

    return "\n".join(out)
