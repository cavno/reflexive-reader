"""闸门 0：把报告里标成"引文"的句子逐条拿回原文核对。

用法：python check_quotes.py <key> <标签> [--all]
读 out/<key>.<标签>.json 和 texts/<key>.txt。只看 quote / quotes 字段（模型明确声称是原文的句子）。
判定：归一化（大小写、空白、引号、破折号）后是原文的连续片段 = 对得上；
      省略号两侧各自对得上 = 对得上（有省略）；否则列出来，附最长的连续重合片段长度。
"""
import json
import re
import sys
from difflib import SequenceMatcher
from pathlib import Path

HERE = Path(__file__).resolve().parent


def norm(s: str) -> str:
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = s.replace("—", "-").replace("–", "-").replace("--", "-").replace("_", "")
    s = re.sub(r"[\"'`*]", "", s)
    s = re.sub(r"\s*-\s*", "-", s)
    s = re.sub(r"\s+", " ", s).strip().lower()
    return s.strip(" .,;:!?")


def collect(node, path="", out=None):
    out = [] if out is None else out
    if isinstance(node, dict):
        for k, v in node.items():
            p = f"{path}.{k}" if path else k
            if k == "quote" and isinstance(v, str) and v.strip():
                out.append((p, v))
            elif k == "quotes" and isinstance(v, list):
                out.extend((p, q) for q in v if isinstance(q, str) and q.strip())
            else:
                collect(v, p, out)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            collect(v, f"{path}[{i}]", out)
    return out


def main() -> None:
    key, tag = sys.argv[1], sys.argv[2]
    show_all = "--all" in sys.argv
    job = json.loads((HERE / "out" / f"{key}.{tag}.json").read_text(encoding="utf-8"))
    src = norm((HERE / "texts" / f"{key}.txt").read_text(encoding="utf-8"))
    scope = {"orders": {k: v.get("current") for k, v in (job.get("orders") or {}).items()},
             "synthesis": job.get("synthesis")}
    seen, rows = set(), []
    for path, q in collect(scope):
        nq = norm(q)
        if not nq or nq in seen:
            continue
        seen.add(nq)
        parts = [p.strip(" .,;:") for p in re.split(r"\s*(?:\.\.\.+|…|\[\s*…\s*\]|\[\s*\.\.\.\s*\])\s*", nq) if len(p.strip(" .,;:")) >= 8]
        if nq in src:
            verdict = "对得上"
        elif parts and all(p in src for p in parts):
            verdict = "对得上（有省略）"
        else:
            m = SequenceMatcher(None, src, nq, autojunk=False).find_longest_match(0, len(src), 0, len(nq))
            verdict = f"对不上（最长连续重合 {m.size}/{len(nq)} 字符）"
        rows.append((verdict, path, q))
    ok = sum(1 for r in rows if r[0].startswith("对得上"))
    print(f"[{key}/{tag}] 引文 {len(rows)} 条，对得上 {ok} 条，对不上 {len(rows) - ok} 条")
    for verdict, path, q in rows:
        if show_all or not verdict.startswith("对得上"):
            print(f"  - {verdict} | {path}\n      {q[:260]}")


if __name__ == "__main__":
    main()
