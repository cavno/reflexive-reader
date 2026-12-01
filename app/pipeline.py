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
import json
import traceback
from typing import Any

from .config import settings
from .ingest import Document, chunk_text
from .llm import Cancelled, LLMError, make_client
from .orders import DIGEST, FRAMEWORK_PRIMER, ORDER_BY_LEVEL, ORDERS, PRESENCE_LEVELS, SYNTHESIS, Order
from .store import now as store_now, store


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


def _strip(out: dict | None) -> dict:
    """喂给下游时去掉体积大、价值低的字段。"""
    if not out:
        return {}
    return {k: v for k, v in out.items() if k not in ("evidence", "_warnings")}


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


def summarize_checkpoint(job: dict | None) -> dict:
    """把记录的断点状态汇总成前端可直接展示的人类可读信息（兼容无 checkpoint 的旧中断记录）。"""
    if not isinstance(job, dict):
        return {"resumable": False}
    status = job.get("status")
    resumable = status == "error" and not bool(job.get("example"))
    cp = job.get("checkpoint") if isinstance(job.get("checkpoint"), dict) else {}
    digest = cp.get("digest") if isinstance(cp.get("digest"), dict) else {}
    orders = job.get("orders") if isinstance(job.get("orders"), dict) else {}
    rounds = job.get("rounds") if isinstance(job.get("rounds"), list) else []
    refl = cp.get("reflexive") if isinstance(cp.get("reflexive"), dict) else {}
    interrupted = cp.get("interrupted") if isinstance(cp.get("interrupted"), dict) else {}

    completed: list[str] = []
    next_step = ""

    # 1. 长文摘要进度
    if digest.get("mode") == "chunked":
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
                c_total = int(digest.get("compress_total") or 0)
                c_done = len(digest.get("compressed_notes") or {})
                if c_total:
                    completed.append(f"二级汇总 {c_done}/{c_total} 组")
                    next_step = f"二级汇总第 {min(c_done + 1, c_total)}/{c_total} 组"

    # 2. 初始 0~3 阶
    done_init = [lvl for lvl in (0, 1, 2, 3) if str(lvl) in orders]
    if done_init:
        names = "、".join(f"{lvl}阶" for lvl in done_init)
        completed.append(f"已完成 {names}")

    if not next_step:
        missing_init = [lvl for lvl in (0, 1, 2, 3) if str(lvl) not in orders]
        if missing_init:
            lvl = missing_init[0]
            next_step = ORDER_BY_LEVEL[lvl].title
        elif rounds and rounds[-1].get("stop_reason"):
            completed.append(f"反身审计 {len(rounds)} 轮（已收敛/终止）")
            next_step = "跨阶综合" if not job.get("synthesis") else "完成"
        elif refl.get("audit_done"):
            r_no = refl.get("round") or (len(rounds) + 1)
            completed.append(f"第 {r_no} 轮四阶审计")
            nxt = int(refl.get("next_level") or refl.get("start") or 0)
            if nxt < 4:
                next_step = f"第 {r_no} 轮回写修订 · {ORDER_BY_LEVEL[nxt].title}"
            else:
                next_step = f"第 {r_no + 1} 轮反身审计"
        else:
            r_done = len(rounds)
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
        self.system = FRAMEWORK_PRIMER.format(language=self.language)
        self.outputs: dict[int, dict] = {}
        self.skipped: dict[int, dict] = {}  # 严格分阶下被判“原文缺席”而跳过的阶次
        strict = self.options.get("strict")
        self.strict = settings.strict_orders if strict in (None, "") else bool(strict)
        self.rounds: list[dict] = []
        self.doc_block = ""
        self._steps_total = 4 + 1 + 1  # 初始四阶 + 至少一次四阶 + 综合
        self._steps_done = 0
        self._phase = "init"
        self._current_stage = "准备文档"
        self._base_usage: dict[str, Any] = {}
        self._checkpoint: dict[str, Any] = {"version": 1}
        self._existing_synthesis: dict | None = None
        self._existing_orders: dict[str, dict] = {}
        if resume:
            self._load_state()

    # ------------------------------------------------------------ checkpoint state
    def _load_state(self) -> None:
        """从磁盘记录加载已完成的摘要、阶次、反身轮次与用量，实现无缝断点续跑。"""
        job = store.get(self.job_id) or {}
        self._base_usage = dict(job.get("usage") or {})
        self._checkpoint = copy.deepcopy(job.get("checkpoint") or {"version": 1})
        self._checkpoint.setdefault("version", 1)
        self._existing_synthesis = job.get("synthesis")
        self._existing_orders = copy.deepcopy(job.get("orders") or {})

        for k, slot in self._existing_orders.items():
            if not isinstance(slot, dict) or not k.isdigit():
                continue
            lvl = int(k)
            if slot.get("skipped") and not slot.get("current"):
                self.skipped[lvl] = copy.deepcopy(slot["skipped"])
            elif isinstance(slot.get("current"), dict):
                self.outputs[lvl] = copy.deepcopy(slot["current"])

        self.rounds = copy.deepcopy(job.get("rounds") or [])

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
    def prepare_document(self) -> None:
        d = self.doc
        header = (f"<document title=\"{d.title}\" source=\"{d.source}\" media=\"{d.media_type}\" "
                  f"chars=\"{d.char_count}\">\n")
        saved_digest = self._checkpoint.get("digest") if isinstance(self._checkpoint.get("digest"), dict) else {}

        # 续跑时优先沿用当初切块参数，保证分块边界完全一致
        max_direct = int(saved_digest.get("max_direct_chars") or settings.max_direct_chars)
        chunk_size = int(saved_digest.get("chunk_chars") or settings.chunk_chars)

        if (saved_digest.get("mode") == "direct") or (not saved_digest and d.char_count <= max_direct):
            self.doc_block = header + d.text + "\n</document>"
            self._checkpoint["digest"] = {"mode": "direct", "max_direct_chars": max_direct, "done": True}
            self._save_checkpoint()
            if self.resume:
                self.log(f"续跑：原文 {d.char_count:,} 字符，沿用整篇直读模式。")
            else:
                self.log(f"原文 {d.char_count:,} 字符，整篇送入分析（启用缓存）。")
            return

        chunks = chunk_text(d.text, chunk_size)
        total = len(chunks)
        self._steps_total += total
        saved_notes: dict[str, str] = dict(saved_digest.get("notes") or {}) if saved_digest.get("total_chunks") == total else {}
        saved_comp: dict[str, str] = dict(saved_digest.get("compressed_notes") or {}) if saved_digest.get("total_chunks") == total else {}

        digest_cp: dict[str, Any] = {
            "mode": "chunked",
            "max_direct_chars": max_direct,
            "chunk_chars": chunk_size,
            "total_chunks": total,
            "notes": saved_notes,
            "compressed_notes": saved_comp,
            "done": False,
        }
        self._checkpoint["digest"] = digest_cp
        self._save_checkpoint()

        if saved_notes:
            done_cnt = sum(1 for i in range(1, total + 1) if str(i) in saved_notes)
            if done_cnt == total:
                self.log(f"续跑：复用已保存的 {total}/{total} 块长文摘要，跳过一级摘要阶段。")
            else:
                self.log(f"续跑：复用已保存的 {done_cnt}/{total} 块长文摘要，继续处理剩余分块。")
        else:
            self.log(f"原文 {d.char_count:,} 字符，超过直读上限（{max_direct:,}），先分 {total} 块做结构化摘要（每块完成即保存断点）。")

        notes: list[str] = []
        for i, chunk in enumerate(chunks, 1):
            key = str(i)
            if key in saved_notes:
                notes.append(saved_notes[key])
                self._steps_done += 1
                continue
            self._set_stage("digest", f"长文摘要 {i}/{total}")
            out = self.call(
                tool_name=DIGEST["tool_name"], tool_description=DIGEST["tool_description"],
                schema=DIGEST["schema"], document="",
                prompt=(f"以下是《{d.title}》的第 {i}/{total} 段。请做面向五阶分析的结构化笔记，"
                        f"保留关键原文短引及位置。\n\n<chunk index=\"{i}\">\n{chunk}\n</chunk>"),
            )
            section_xml = f"<section index=\"{i}\" of=\"{total}\">\n{_j(out)}\n</section>"
            notes.append(section_xml)
            saved_notes[key] = section_xml
            digest_cp["notes"] = saved_notes
            self._save_checkpoint()
            self.step(f"长文摘要 {i}/{total}")
            self.log(f"完成第 {i}/{total} 块摘要（已保存断点）。")

        opening = d.text[:min(20_000, max(4_000, max_direct // 10))]
        joined_notes = "\n\n".join(notes)

        # 超大部头护栏：若分块摘要拼接后仍超过直读上限，做一次可断点续跑的二级汇总，防止后续 0~4 阶爆上下文
        budget = max(30_000, int(max_direct * 0.85) - len(opening))
        if len(joined_notes) > budget and len(notes) > 2:
            groups = _group_notes_by_budget(notes, max(20_000, chunk_size))
            g_total = len(groups)
            self._steps_total += g_total
            digest_cp["compress_total"] = g_total
            if saved_comp and len(saved_comp) == g_total:
                self.log(f"续跑：复用已保存的 {g_total}/{g_total} 组二级汇总摘要。")
            else:
                self.log(f"分块摘要合计 {len(joined_notes):,} 字符，超过上下文安全预算（{budget:,}），"
                         f"自动分 {g_total} 组做二级压缩汇总（每组保存断点）。")
            comp_list: list[str] = []
            for gi, grp in enumerate(groups, 1):
                gkey = str(gi)
                if gkey in saved_comp:
                    comp_list.append(saved_comp[gkey])
                    self._steps_done += 1
                    continue
                self._set_stage("digest", f"二级汇总 {gi}/{g_total}")
                span = f"{grp[0][0]}~{grp[-1][0]}"
                grp_text = "\n\n".join(txt for _, txt in grp)
                out = self.call(
                    tool_name=DIGEST["tool_name"], tool_description=DIGEST["tool_description"],
                    schema=DIGEST["schema"], document="",
                    prompt=(f"以下是《{d.title}》第 {span} 段（共 {total} 段）的结构化笔记。"
                            f"请把它们合并压缩为一份更高密度的结构化汇总笔记，保留关键论点、因果机制、更新规则、"
                            f"反身线索及原文短引与位置。\n\n{grp_text}"),
                )
                comp_xml = f"<merged_section chunks=\"{span}\" group=\"{gi}\" of=\"{g_total}\">\n{_j(out)}\n</merged_section>"
                comp_list.append(comp_xml)
                saved_comp[gkey] = comp_xml
                digest_cp["compressed_notes"] = saved_comp
                self._save_checkpoint()
                self.step(f"二级汇总 {gi}/{g_total}")
                self.log(f"完成第 {gi}/{g_total} 组二级汇总（已保存断点）。")
            joined_notes = "\n\n".join(comp_list)

        digest_cp["done"] = True
        self._save_checkpoint()
        self.doc_block = (header.replace("<document", "<document_digest") +
                          "【说明】原文过长，以下为按顺序分块的结构化笔记，以及原文开头片段。\n\n" +
                          joined_notes +
                          f"\n\n<opening_excerpt>\n{opening}\n</opening_excerpt>\n</document_digest>")

    # ------------------------------------------------------------ prompts
    def build_prompt(self, order: Order, *, directives: list[dict] | None = None,
                     previous: dict | None = None, upstream_changed: list[int] | None = None,
                     round_no: int = 0) -> str:
        parts: list[str] = []
        deps = {f"第{lvl}阶·{ORDER_BY_LEVEL[lvl].name}": _strip(self.outputs.get(lvl))
                for lvl in order.depends_on if lvl in self.outputs}
        if deps:
            parts.append("## 已完成的前序阶次分析（当前最新版本）\n" + _j(deps))

        plan = (self.outputs.get(0) or {}).get("analysis_plan") or []
        focus = [p.get("focus") for p in plan if p.get("order") == order.level]
        profile = ((self.outputs.get(0) or {}).get("order_profile") or {}).get(f"o{order.level}")
        if focus or profile:
            parts.append("## 零阶给本阶的路由信息\n" + _j({"计划聚焦": focus, "文本在本阶的画像": profile}))
        absent_deps = [lvl for lvl in order.depends_on if lvl in self.skipped]
        if absent_deps:
            parts.append("## 原文缺席的前序阶次\n" + "、".join(f"第{lvl}阶·{ORDER_BY_LEVEL[lvl].name}"
                                                        for lvl in absent_deps) +
                         " 被判定为原文缺席，未做分析。不要替原文补出这些阶次的内容。")
        if order.level == 4 and self.skipped:
            parts.append("## 严格分阶：被跳过的阶次\n" + _j({f"第{lvl}阶": info.get("reason")
                                                         for lvl, info in self.skipped.items()}) +
                         "\n若你在原文中找到这些阶次可定位的依据，可对该阶下达 major 修订指令（写明原文位置）要求补做；"
                         "否则不要为缺席阶次下达指令。")

        if order.level == 4 and self.rounds:
            history = [{
                "轮次": r["round"],
                "当轮指令": r["directives"],
                "据此修订的阶次": r["revised_orders"],
            } for r in self.rounds]
            parts.append(
                "## 反身迭代历史\n" + _j(history) +
                f"\n\n这是第 {round_no} 轮审计。请先核查上一轮指令是否已被落实、修订是否引入了新问题，"
                "不要重复已被解决的指令。若前三阶已无实质问题，令 converged=true 并返回空指令。")

        if previous is None and directives:
            parts.append("## 复核任务\n本阶此前被判定为原文缺席而未分析。第四阶（反身审计）复核后认为应当补做，"
                         "指令如下：\n" + _j(directives) +
                         "\n请据实判定：若原文确有可定位的依据，就完整分析；若复核后仍找不到，"
                         "presence 判为缺席、各字段留空，并在 summary 中说明。")
        if previous is not None:
            parts.append("## 修订任务\n你之前对本阶给出的版本如下：\n" + _j(_strip(previous)))
            if directives:
                parts.append("第四阶（反身审计）对本阶下达的修订指令：\n" + _j(directives))
            if upstream_changed:
                names = "、".join(f"第{u}阶" for u in upstream_changed)
                parts.append(f"另外，上游的{names}已被修订（见上文最新版本），请检查本阶是否需要随之调整。")
            parts.append("请输出修订后的完整版本（不是增量），并在 revision_notes 中说明改了什么、为什么。"
                         "未被质疑且仍然成立的部分应保留。")

        parts.append(f"## 本阶：{order.title}\n固定（不变量）：{order.invariant}\n开放（变量）：{order.variable}\n"
                     f"核心问题：{order.question}\n\n{order.instructions}")
        if order.level > 0:
            parts.append(STRICT_RULES)
        parts.append(f"请调用工具 `{order.tool_name}` 返回结果。")
        return "\n\n".join(parts)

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
        prompt = self.build_prompt(order, directives=directives, previous=previous,
                                   upstream_changed=upstream_changed, round_no=round_no)
        out = self.call(tool_name=order.tool_name, tool_description=order.tool_description,
                        schema=order.schema, prompt=prompt)
        # 只有调用成功后才真正移除 skipped 状态，避免失败时破坏内存态
        self.skipped.pop(level, None)
        self.outputs[level] = out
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
            synth_prompt = (
                "## 最终版本的五阶分析\n" +
                _j({f"第{lvl}阶·{ORDER_BY_LEVEL[lvl].name}":
                    (_strip(self.outputs.get(lvl)) if lvl not in self.skipped
                     else {"原文缺席（已跳过，未分析）": self.skipped[lvl].get("reason")})
                    for lvl in range(5)}) +
                "\n\n## 反身迭代历史\n" + _j(self.rounds) + "\n\n" + SYNTHESIS["instructions"] +
                f"\n\n请调用工具 `{SYNTHESIS['tool_name']}` 返回结果。"
            )
            synthesis = self.call(tool_name=SYNTHESIS["tool_name"], tool_description=SYNTHESIS["tool_description"],
                                  schema=SYNTHESIS["schema"], prompt=synth_prompt)

        self._checkpoint["phase"] = "done"
        self._checkpoint.pop("interrupted", None)
        self._save_checkpoint()
        self.step("完成")
        store.update(self.job_id, synthesis=synthesis, status="done", stage="完成", progress=1.0,
                     error=None, error_kind=None, error_status=None, error_detail=None,
                     usage=self._total_usage())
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
