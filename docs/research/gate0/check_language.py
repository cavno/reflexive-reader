"""闸门 0：统计英文报告的模型生成内容里残留的中文。
用法：python check_language.py <key> <标签>
短值（不超过 12 个字符、整段是中文）按"枚举标签"算；其余含中文的字段按"正文混入中文"算。"""
import json, re, sys
from collections import Counter
from pathlib import Path
HERE = Path(__file__).resolve().parent
key, tag = sys.argv[1], sys.argv[2]
job = json.loads((HERE / "out" / f"{key}.{tag}.json").read_text(encoding="utf-8"))
cjk = re.compile(r"[一-鿿]")
labels, mixed, total = Counter(), [], 0
def walk(n, path=""):
    global total
    if isinstance(n, dict):
        for k, v in n.items(): walk(v, f"{path}.{k}" if path else k)
    elif isinstance(n, list):
        for i, v in enumerate(n): walk(v, f"{path}[{i}]")
    elif isinstance(n, str):
        total += 1
        if cjk.search(n):
            if len(n) <= 12 and len(cjk.findall(n)) >= len(n) * 0.5:
                labels[(re.sub(r"\[\d+\]", "[]", path).split(".")[-1], n)] += 1
            else:
                mixed.append((path, n))
walk({k: v.get("current") for k, v in job["orders"].items()}); walk(job.get("synthesis"), "synthesis")
print(f"[{key}/{tag}] 字符串字段 {total} 个；中文枚举标签 {sum(labels.values())} 处（{len(labels)} 种）；正文混入中文 {len(mixed)} 处")
print("  枚举标签:", "、".join(f"{k}={v}×{c}" for (k, v), c in labels.most_common(40)))
for path, n in mixed[:8]:
    m = cjk.search(n); a = max(0, m.start() - 50)
    print(f"  混入: {path} :: …{n[a:m.start() + 60]}…")
