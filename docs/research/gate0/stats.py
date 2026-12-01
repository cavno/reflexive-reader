"""闸门 0：汇总每个样本的调用次数、用量和成本。

两类数字：
  订阅模式实测 = Claude Code 报的 token 和等价接口价（含思考、内部重试、约 2,300 token 的固定开销，按 1 小时缓存写入计价）
  直连接口估算 = 按每次调用真正发出/收回的字符数换算成 token 再乘单价（不含思考）
换算比例（2026-11-26 用 Opus 5.5 实测，字符/token）：英文原文 3.55；任务提示（带缩进的前序结果）2.86；
  输出 JSON 2.93；中文系统提示 + 结构定义 1.69。工具调用自带的固定开销按 350 token 估（假设）。
直连接口的三种情形：
  不缓存   = 全部输入按原价
  现有代码 = 每次调用把"系统提示 + 原文"按 1.25 倍写入 5 分钟缓存，但各次调用的工具不同，缓存读不到（上限）
  修好缓存 = 每次都带全部工具定义，"工具 + 系统提示 + 原文"第一次写入（1.25 倍），之后按 0.05 倍读取
单价（美元/百万 token，输入/输出）：Opus 5.5 4/20，Sonnet 5.5 2/10。
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRICE = {"opus": (4.0, 20.0), "sonnet": (2.0, 10.0)}
R_DOC, R_PROMPT, R_OUT, R_ZH, TOOL_OVERHEAD = 3.55, 2.86, 2.93, 1.69, 350
ALL_TOOLS_CHARS = 24_868  # 六个工具的结构定义合计字符数（零阶到四阶 + 综合），见各次调用的 schema_chars


def sizes_for(stem: str, summary: dict) -> list[dict] | None:
    calls = [c for c in summary["per_call"] if not c.get("error")]
    if calls and "system_chars" in calls[0]:
        return calls
    p = HERE / "out" / f"{stem}.sizes.json"
    if p.exists():
        s = json.loads(p.read_text(encoding="utf-8"))
        return s["per_call"] if s.get("exact_replay") else None
    return None


def direct(calls: list[dict], tier: str) -> dict:
    pin, pout = PRICE[tier]
    tin = tout = prefix = 0.0
    fixed = 0.0
    has_digest = any("digest" in c["tool"] for c in calls)
    for i, c in enumerate(calls):
        sys_schema = (c["system_chars"] + c["schema_chars"]) / R_ZH
        # 长文走分块摘要时，"原文块"其实是带缩进的摘要 JSON，按任务提示的比例算
        doc = c["document_chars"] / (R_PROMPT if has_digest else R_DOC)
        prompt = c["prompt_chars"] / R_PROMPT
        # 分块摘要调用没有"原文"块，分块本身在任务提示里，按英文原文的比例算
        if "digest" in c["tool"]:
            prompt = c["prompt_chars"] / R_DOC
        out = c["result_chars"] / R_OUT
        tin += sys_schema + doc + prompt + TOOL_OVERHEAD
        tout += out
        prefix += c["system_chars"] / R_ZH + doc  # 现有代码每次写缓存的部分
        # 修好缓存：工具全集 + 系统提示 + 原文 是共用前缀
        shared = (ALL_TOOLS_CHARS + c["system_chars"]) / R_ZH + doc + TOOL_OVERHEAD
        if "digest" in c["tool"] or doc == 0:
            fixed += (sys_schema + prompt + TOOL_OVERHEAD) * pin
        else:
            first = not any("digest" not in x["tool"] for x in calls[:i])
            fixed += shared * pin * (1.25 if first else 0.05) + prompt * pin
    plain = (tin * pin + tout * pout) / 1e6
    return {"tin": tin, "tout": tout, "plain": plain, "as_coded": plain + prefix * pin * 0.25 / 1e6,
            "fixed": (fixed + tout * pout) / 1e6}


def main() -> None:
    detail = "--calls" in sys.argv
    print("样本 | 档 | 原文字符 | 状态 | 审计轮数 | 调用 | 耗时(分) | 订阅实测：输入/输出 token | 订阅等价 $ | "
          "直连估算：输入/输出 token | 不缓存 $ | 现有代码 $ | 修好缓存 $ | 折成 10 次调用(现有代码) $")
    for p in sorted((HERE / "out").glob("*.calls.json")):
        s = json.loads(p.read_text(encoding="utf-8"))
        stem = f"{s['key']}.{s['tag']}"
        u = s.get("usage") or {}
        tier = "sonnet" if "sonnet" in s["tag"] else "opus"
        cli_in = sum(int(u.get(k) or 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
        calls = sizes_for(stem, s)
        n = len([c for c in s["per_call"] if not c.get("error")]) or 1
        line = (f"{s['key']} | {s['tag']} | {s['chars']:,} | {s['status']} | {s['rounds']} | {s['calls']} | "
                f"{s['wall_seconds'] / 60:.1f} | {cli_in:,} / {int(u.get('output_tokens') or 0):,} | {u.get('equiv_cost_usd', 0):.2f} | ")
        if calls:
            d = direct(calls, tier)
            line += (f"{d['tin']:,.0f} / {d['tout']:,.0f} | {d['plain']:.2f} | {d['as_coded']:.2f} | {d['fixed']:.2f} | "
                     f"{d['as_coded'] / n * 10:.2f}")
        else:
            line += "（没有收发大小）"
        print(line)
        if s.get("error"):
            print("   错误:", s["error"][:300])
        if detail and calls:
            for i, c in enumerate(calls, 1):
                print(f"     {i:2d} {c['tool']:<22s} 原文 {c['document_chars']:>7,} 任务 {c['prompt_chars']:>7,} → 结果 {c['result_chars']:>6,}")


if __name__ == "__main__":
    main()
