"""闸门 0：核对报告里"位置"写的段落号（¶N）和引文在原文里的实际段落是否一致。
用法：python check_locations.py <key> <标签>；只适用于按空行分段的短文。"""
import json, re, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from check_quotes import norm

key, tag = sys.argv[1], sys.argv[2]
raw = (HERE / "texts" / f"{key}.txt").read_text(encoding="utf-8")
paras = [norm(p) for p in re.split(r"\n\s*\n", raw) if p.strip()]
job = json.loads((HERE / "out" / f"{key}.{tag}.json").read_text(encoding="utf-8"))
items = []
def walk(n):
    if isinstance(n, dict):
        if isinstance(n.get("quote"), str) and isinstance(n.get("location"), str):
            items.append((n["quote"], n["location"]))
        for v in n.values(): walk(v)
    elif isinstance(n, list):
        for v in n: walk(v)
walk({k: v.get("current") for k, v in job["orders"].items()}); walk(job.get("synthesis"))
print(f"原文按空行分成 {len(paras)} 段（含抬头/落款）；带段落号的引文 {len(items)} 条")
offs = {}
for q, loc in items:
    m = re.search(r"¶\s*(\d+)", loc)
    nq = norm(q).split("...")[0].strip(" .,;:")
    hit = next((i for i, p in enumerate(paras) if nq and nq in p), None)
    if m and hit is not None:
        offs.setdefault(hit - int(m.group(1)), []).append((loc, q[:60]))
for off, rows in sorted(offs.items(), key=lambda kv: -len(kv[1])):
    print(f"  实际段落序号 − 报告写的段落号 = {off:+d}：{len(rows)} 条" + ("" if len(rows) > 3 else "  例：" + "; ".join(f"{l} | {q}" for l, q in rows)))
