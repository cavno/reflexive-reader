"""闸门 0：不经网页，直接用项目的流水线跑一篇样本，并记录每次模型调用的用量。

用法：python run_sample.py fetch <key>            # 只取原文，存到 texts/<key>.txt
      python run_sample.py run <key> <标签>       # 读 texts/<key>.txt 跑五阶剖析，结果写到 out/
环境变量（由调用方设置）：LLM_PROVIDER、CLAUDE_CLI_MODEL、OUTPUT_LANGUAGE、DATA_DIR
"""
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))  # 项目根目录

M = "https://gutenberg.pglaf.org"  # Project Gutenberg 官方镜像（主站对自动访问返回 503）
SAMPLES = {
    "fed10": (["https://avalon.law.yale.edu/18th_century/fed10.asp"], "The Federalist No. 10 (James Madison, 1787)"),
    "modest": ([M + "/1/0/8/1080/1080-0.txt"], "A Modest Proposal (Jonathan Swift, 1729)"),
    "manifesto": ([M + "/6/61/61-0.txt", M + "/6/61/61.txt"], "The Communist Manifesto (Marx and Engels, 1848)"),
    "commonsense": ([M + "/1/4/147/147-0.txt", M + "/1/4/147/147.txt"], "Common Sense (Thomas Paine, 1776)"),
    "onliberty": ([M + "/3/4/9/0/34901/34901-0.txt", M + "/3/4/9/0/34901/34901.txt", M + "/3/4/9/0/34901/34901-8.txt"],
                  "On Liberty (John Stuart Mill, 1859)"),
}


def trim_gutenberg(text: str) -> str:
    """去掉 Project Gutenberg 的头尾声明，只留正文。"""
    lines = text.splitlines()
    start = next((i for i, l in enumerate(lines) if l.startswith("*** START OF")), -1)
    end = next((i for i, l in enumerate(lines) if l.startswith("*** END OF")), len(lines))
    return "\n".join(lines[start + 1:end]).strip()


def fetch(key: str) -> None:
    from app.ingest import IngestError, parse_url
    urls, title = SAMPLES[key]
    doc = None
    for url in urls:
        try:
            doc = parse_url(url)
            break
        except IngestError as exc:
            print("  取不到", url, str(exc)[:90])
    if doc is None:
        raise SystemExit(f"{key}: 所有地址都取不到")
    if "gutenberg" in url:
        text = trim_gutenberg(doc.text)
    else:  # Avalon 页面：去掉导航和页脚，只留正文
        a, b = doc.text.find("To the People of the State of New York"), doc.text.rfind("PUBLIUS")
        text = doc.text[a:b + len("PUBLIUS")].strip() if 0 <= a < b else doc.text.strip()
    (HERE / "texts").mkdir(exist_ok=True)
    (HERE / "texts" / f"{key}.txt").write_text(text, encoding="utf-8")
    print(key, "|", title, "|", len(text), "字符 |", len(text.split()), "词 |", url)
    print("  开头:", " ".join(text[:300].split()))
    print("  结尾:", " ".join(text[-160:].split()))


def run(key: str, tag: str) -> None:
    from app.config import settings
    from app.ingest import parse_pasted
    from app.library import doc_hash
    from app.llm import LLMError
    from app.pipeline import Pipeline, framework_public
    from app.report_md import job_to_markdown
    from app.store import store

    _, title = SAMPLES[key]
    doc = parse_pasted((HERE / "texts" / f"{key}.txt").read_text(encoding="utf-8"), title)
    options = {"max_rounds": settings.default_max_rounds, "provider": settings.provider, "model": "",
               "language": settings.output_language, "strict": None}
    document = {"title": doc.title, "source": doc.source, "media_type": doc.media_type,
                "char_count": doc.char_count, "meta": doc.meta, "excerpt": doc.text[:1200],
                "doc_hash": doc_hash(doc.text)}
    job = store.create(document, options, framework_public())
    store.save_text(job["id"], doc.text)

    pipe = Pipeline(job["id"], doc, options)
    calls: list[dict] = []
    inner = pipe.client.call_tool

    def traced(**kw):
        before = dict(pipe.client.usage)
        t0 = time.time()
        err = None
        # 直连接口时真正要发出的内容大小（字符），用来另算一份不含思考和内部重试的成本
        sizes = {"system_chars": len(kw.get("system") or ""), "document_chars": len(kw.get("document") or ""),
                 "prompt_chars": len(kw.get("prompt") or ""),
                 "schema_chars": len(json.dumps(kw.get("schema") or {}, ensure_ascii=False)), "result_chars": 0}
        try:
            res = inner(**kw)
            sizes["result_chars"] = len(json.dumps(res, ensure_ascii=False))
            return res
        except Exception as exc:  # noqa: BLE001
            err = f"{type(exc).__name__}: {exc}"[:300]
            raise
        finally:
            after = pipe.client.usage
            calls.append({"tool": kw.get("tool_name"), "seconds": round(time.time() - t0, 1), "error": err, **sizes,
                          **{k: round((after.get(k) or 0) - (before.get(k) or 0), 6)
                             for k in ("input_tokens", "output_tokens", "cache_read_input_tokens",
                                       "cache_creation_input_tokens", "equiv_cost_usd")}})
            print(f"[{key}/{tag}] 调用 {len(calls)} {kw.get('tool_name')} {calls[-1]['seconds']}s "
                  f"输出 {calls[-1]['output_tokens']} tokens ${calls[-1]['equiv_cost_usd']}"
                  + (f" 出错 {err}" if err else ""), flush=True)

    pipe.client.call_tool = traced
    t0 = time.time()
    error = None
    try:
        pipe.run()
    except LLMError as exc:
        error = f"LLMError: {exc}"
    except Exception as exc:  # noqa: BLE001
        error = f"{type(exc).__name__}: {exc}"
    if error:
        store.update(job["id"], status="error", error=error[:800])

    full = store.get(job["id"])
    out = HERE / "out"
    out.mkdir(exist_ok=True)
    stem = f"{key}.{tag}"
    (out / f"{stem}.json").write_text(json.dumps(full, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / f"{stem}.md").write_text(job_to_markdown(full), encoding="utf-8")
    summary = {"key": key, "tag": tag, "title": title, "chars": doc.char_count, "status": full.get("status"),
               "error": error, "rounds": len(full.get("rounds") or []), "calls": len(calls),
               "wall_seconds": round(time.time() - t0), "usage": dict(pipe.client.usage), "per_call": calls,
               "model": getattr(pipe.client, "model", ""), "language": options["language"]}
    (out / f"{stem}.calls.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[{key}/{tag}] 完成 状态={summary['status']} 轮数={summary['rounds']} 调用={summary['calls']} "
          f"耗时={summary['wall_seconds']}s 用量={summary['usage']}" + (f" 错误={error}" if error else ""), flush=True)


if __name__ == "__main__":
    mode, key = sys.argv[1], sys.argv[2]
    if mode == "fetch":
        fetch(key)
    else:
        run(key, sys.argv[3])
