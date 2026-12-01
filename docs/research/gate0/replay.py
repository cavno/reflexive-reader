"""闸门 0：不调模型，把已跑完的结果按原顺序回放一遍流水线，量出每次调用真正发出和收回的字符数。

用法：LLM_PROVIDER=fake OUTPUT_LANGUAGE=English DATA_DIR=<回放目录> python replay.py <key> <标签> [--dump]
读 out/<key>.<标签>.json 和 texts/<key>.txt，写 out/<key>.<标签>.sizes.json。
--dump：把一次调用的系统提示 + 结构定义、以及一份任务提示存到 calib/，用来标定 token 换算。
"""
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))  # 项目根目录


def main() -> None:
    key, tag = sys.argv[1], sys.argv[2]
    from app.ingest import parse_pasted
    from app.library import doc_hash
    from app.pipeline import Pipeline, framework_public
    from app.store import store

    job = json.loads((HERE / "out" / f"{key}.{tag}.json").read_text(encoding="utf-8"))
    doc = parse_pasted((HERE / "texts" / f"{key}.txt").read_text(encoding="utf-8"), job["document"]["title"])
    options = dict(job["options"], provider="fake", model="")
    document = {"title": doc.title, "source": doc.source, "media_type": doc.media_type, "char_count": doc.char_count,
                "meta": doc.meta, "excerpt": doc.text[:1200], "doc_hash": doc_hash(doc.text)}
    new = store.create(document, options, framework_public())
    store.save_text(new["id"], doc.text)

    queues: dict[str, list] = defaultdict(list)
    for level, slot in (job.get("orders") or {}).items():
        queues[level] = [v["output"] for v in slot.get("versions", [])]
    queues["synthesis"] = [job.get("synthesis")]
    recorded = json.loads((HERE / "out" / f"{key}.{tag}.calls.json").read_text(encoding="utf-8"))["per_call"]
    digests = [c for c in recorded if "digest" in (c.get("tool") or "")]
    if digests:
        raise SystemExit("含分块摘要的任务请直接看 calls.json 里的收发大小，这里不回放。")

    pipe = Pipeline(new["id"], doc, options)
    calls: list[dict] = []

    def replayed(**kw):
        name = kw["tool_name"]
        m = re.match(r"order_(\d)_", name)
        q = queues[m.group(1) if m else "synthesis"]
        if not q:
            raise RuntimeError(f"回放时 {name} 的结果用完了，调用顺序和原任务不一致")
        res = q.pop(0)
        calls.append({"tool": name, "system_chars": len(kw.get("system") or ""),
                      "document_chars": len(kw.get("document") or ""), "prompt_chars": len(kw.get("prompt") or ""),
                      "schema_chars": len(json.dumps(kw.get("schema") or {}, ensure_ascii=False)),
                      "result_chars": len(json.dumps(res, ensure_ascii=False))})
        if "--dump" in sys.argv:
            calib = HERE / "calib"
            calib.mkdir(exist_ok=True)
            if name.startswith("order_1"):
                (calib / "d_system_schema.txt").write_text(
                    (kw.get("system") or "") + "\n" + json.dumps(kw.get("schema") or {}, ensure_ascii=False), encoding="utf-8")
            if name.startswith("order_4") and not (calib / "e_prompt.txt").exists():
                (calib / "e_prompt.txt").write_text(kw.get("prompt") or "", encoding="utf-8")
        return res

    pipe.client.call_tool = replayed
    pipe.run()
    left = {k: len(v) for k, v in queues.items() if v}
    seq_new, seq_old = [c["tool"] for c in calls], [c["tool"] for c in recorded if not c.get("error")]
    ok = seq_new == seq_old and not left
    (HERE / "out" / f"{key}.{tag}.sizes.json").write_text(
        json.dumps({"key": key, "tag": tag, "exact_replay": ok, "per_call": calls}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[{key}/{tag}] 回放 {len(calls)} 次调用；顺序与原任务{'一致' if ok else '不一致'}"
          + (f"；没用到的结果 {left}" if left else ""))
    if not ok:
        print("   原任务:", seq_old, "\n   回放:  ", seq_new)


if __name__ == "__main__":
    main()
