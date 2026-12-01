"""编排：零阶 → 一阶 → 二阶 → 三阶 → [四阶审计 → 回写修订 → 四阶再审计 …] → 综合。

递归自指的实现方式（报告级反身）：
  第四阶不仅分析文本，还审计“本次分析”的零至三阶，产出 revision_directives。
  编排器从被指令的最低阶开始向上重跑（因为高阶依赖低阶），每个重跑的阶都会拿到：
  上一版本输出 + 针对它的指令 + 已更新的上游结果。然后四阶再次审计，
  直到 converged、没有 major 指令，或达到轮数上限。每一阶的所有版本都被保留。
"""
from __future__ import annotations

import json
import traceback
from typing import Any

from .config import settings
from .ingest import Document, chunk_text
from .llm import LLMError, make_client
from .orders import DIGEST, FRAMEWORK_PRIMER, ORDER_BY_LEVEL, ORDERS, PRESENCE_LEVELS, SYNTHESIS, Order
from .store import store


class Cancelled(Exception):
    pass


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


class Pipeline:
    def __init__(self, job_id: str, doc: Document, options: dict):
        self.job_id = job_id
        self.doc = doc
        self.max_rounds = max(1, min(6, int(options.get("max_rounds") or settings.default_max_rounds)))
        self.language = options.get("language") or settings.output_language
        self.client = make_client(options.get("model") or None, options.get("provider") or None)
        self.system = FRAMEWORK_PRIMER.format(language=self.language)
        self.outputs: dict[int, dict] = {}
        self.skipped: dict[int, dict] = {}  # 严格分阶下被判“原文缺席”而跳过的阶次
        strict = options.get("strict")
        self.strict = settings.strict_orders if strict in (None, "") else bool(strict)
        self.rounds: list[dict] = []
        self.doc_block = ""
        self._steps_total = 4 + 1 + 1  # 初始四阶 + 至少一次四阶 + 综合
        self._steps_done = 0

    # ------------------------------------------------------------ utilities
    def log(self, msg: str, level: str = "info") -> None:
        store.event(self.job_id, msg, level)

    def check_cancel(self) -> None:
        if store.is_cancelled(self.job_id):
            raise Cancelled()

    def step(self, stage: str) -> None:
        self._steps_done += 1
        store.update(self.job_id, stage=stage,
                     progress=round(min(0.99, self._steps_done / max(self._steps_total, 1)), 3),
                     usage=dict(self.client.usage))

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
        if d.char_count <= settings.max_direct_chars:
            self.doc_block = header + d.text + "\n</document>"
            self.log(f"原文 {d.char_count:,} 字符，整篇送入分析（启用缓存）。")
            return
        chunks = chunk_text(d.text, settings.chunk_chars)
        self._steps_total += len(chunks)
        self.log(f"原文 {d.char_count:,} 字符，超过直读上限，先分 {len(chunks)} 块做结构化摘要。")
        store.update(self.job_id, status="running", stage="长文摘要")
        notes = []
        for i, chunk in enumerate(chunks, 1):
            out = self.call(
                tool_name=DIGEST["tool_name"], tool_description=DIGEST["tool_description"],
                schema=DIGEST["schema"], document="",
                prompt=(f"以下是《{d.title}》的第 {i}/{len(chunks)} 段。请做面向五阶分析的结构化笔记，"
                        f"保留关键原文短引及位置。\n\n<chunk index=\"{i}\">\n{chunk}\n</chunk>"),
            )
            notes.append(f"<section index=\"{i}\" of=\"{len(chunks)}\">\n{_j(out)}\n</section>")
            self.step(f"长文摘要 {i}/{len(chunks)}")
            self.log(f"完成第 {i}/{len(chunks)} 块摘要。")
        opening = d.text[:20_000]
        self.doc_block = (header.replace("<document", "<document_digest") +
                          "【说明】原文过长，以下为按顺序分块的结构化笔记，以及原文开头片段。\n\n" +
                          "\n\n".join(notes) +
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
        was_skipped = self.skipped.pop(level, None)
        verb = "修订" if previous is not None else "分析"
        store.update(self.job_id, stage=f"{order.title} · {verb}")
        self.log(f"{order.title}：开始{verb}" + (f"（第 {round_no} 轮）" if round_no else "") + "。")
        prompt = self.build_prompt(order, directives=directives, previous=previous,
                                   upstream_changed=upstream_changed, round_no=round_no)
        out = self.call(tool_name=order.tool_name, tool_description=order.tool_description,
                        schema=order.schema, prompt=prompt)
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
        store.update(self.job_id, status="running", stage="准备文档")
        self.prepare_document()

        for level in (0, 1, 2, 3):
            if self.should_skip(level):
                self.skip_order(level)
            else:
                self.run_order(level)

        for r in range(1, self.max_rounds + 1):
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
                store.mutate(self.job_id, lambda job, rec=record: job["rounds"].append(rec))
                self.log(f"反身迭代结束：{stop_reason}（共 {r} 轮审计）。")
                break

            start = min(d["target_order"] for d in directives)
            targets = sorted({d["target_order"] for d in directives})
            self._steps_total += (4 - start) + 1
            self.log(f"第 {r} 轮反身审计给出 {len(directives)} 条指令（{len(major)} 条 major），"
                     f"指向第 {'、'.join(map(str, targets))} 阶；从第 {start} 阶起向上重跑。")
            changed: list[int] = []
            for level in range(start, 4):
                own = [d for d in directives if d["target_order"] == level]
                if self.should_skip(level, own):
                    if level not in self.skipped:  # 零阶修订后改判为缺席
                        self.skip_order(level, round_no=r)
                        changed.append(level)
                    else:
                        self.step(f"{ORDER_BY_LEVEL[level].title} 仍缺席")
                    continue
                self.run_order(level, round_no=r, directives=own, upstream_changed=list(changed))
                changed.append(level)
            record["revised_orders"] = changed
            self.rounds.append(record)
            store.mutate(self.job_id, lambda job, rec=record: job["rounds"].append(rec))

        store.update(self.job_id, stage="跨阶综合")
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
        self.step("完成")
        store.update(self.job_id, synthesis=synthesis, status="done", stage="完成", progress=1.0,
                     usage=dict(self.client.usage))
        self.log("全部完成。")


def run_job(job_id: str, doc: Document, options: dict) -> None:
    try:
        Pipeline(job_id, doc, options).run()
    except Cancelled:
        store.update(job_id, status="error", error="已取消。", stage="已取消")
        store.event(job_id, "任务已被取消。", "warn")
    except LLMError as exc:
        from .health import classify
        store.update(job_id, status="error", error=str(exc), stage="出错", error_kind=classify(exc),
                     error_status=getattr(exc, "status", None))
        store.event(job_id, f"模型调用失败：{exc}", "error")
    except Exception as exc:  # noqa: BLE001
        store.update(job_id, status="error", error=f"{type(exc).__name__}: {exc}", stage="出错",
                     error_kind="unknown")
        store.event(job_id, "内部错误：" + traceback.format_exc(limit=3), "error")


def framework_public() -> list[dict]:
    return [o.public() for o in ORDERS]
