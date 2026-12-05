"""资料库：记录摘要、整理元数据、导入 / 导出。

- summarize(job)        为每条剖析记录生成轻量摘要，供前端检索、分面筛选、分组（不必加载完整报告）。
- normalize_library()   用户整理信息：书架（可用 / 分级）、标签、收藏、备注、自定义标题。
- 导出：单条 JSON（含原文）、多条备份 ZIP（jobs/<id>.json + jobs/<id>.txt + manifest.json）、
        Markdown（文末内嵌可重新导入的压缩数据块）。
- 导入：parse_import() 识别以上三种格式，以及旧版本直接打包的 data/jobs 目录（ZIP 或文件夹）。

命令行（服务运行时也可用，网页刷新后即可看到新记录）：
    .venv/bin/python -m app.library import 旧目录/data/jobs  备份.zip  报告.json  报告.md  [--overwrite | --copy]
    .venv/bin/python -m app.library export 备份.zip
    .venv/bin/python -m app.library info
"""
from __future__ import annotations

import base64
import copy
import gzip
import hashlib
import io
import json
import re
import sys
import time
import unicodedata
import zipfile
from pathlib import Path
from typing import Any, Iterable

APP_TAG = "reflexive-reader"
EXPORT_FORMAT = 1
MD_BLOCK_RE = re.compile(r"<!--\s*reflexive-reader:data v(\d+)\s*\n(?:[^\n]*\n)?([A-Za-z0-9+/=\s]+?)-->", re.S)
VISIBILITIES = ("public", "private")  # 访客可见 / 仅管理员可见
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,80}$")
MAX_ZIP_UNCOMPRESSED = 3 * 1024 ** 3  # 防 ZIP 炸弹：解压总量上限 3 GB

FORMAT_LABELS = {"pdf": "PDF", "epub": "EPUB", "docx": "DOCX", "txt": "TXT", "md": "Markdown",
                 "html": "HTML", "url": "网页", "video": "视频", "audio": "音频", "subtitle": "字幕",
                 "paste": "粘贴文本", "other": "其他"}
_MEDIA_TO_FORMAT = {
    "pdf": "pdf", "epub": "epub", "docx": "docx", "text": "txt", "txt": "txt",
    "markdown": "md", "md": "md", "html": "html", "htm": "html", "url": "url",
    "video": "video", "audio": "audio", "subtitle": "subtitle",
    "mp4": "video", "webm": "video", "mov": "video", "mkv": "video", "m4v": "video",
    "mp3": "audio", "m4a": "audio", "wav": "audio", "ogg": "audio", "flac": "audio", "aac": "audio", "opus": "audio",
    "srt": "subtitle", "vtt": "subtitle",
}


class LibraryError(Exception):
    pass


# ---------------------------------------------------------------- 整理元数据
def _clean_str(v: Any, limit: int) -> str:
    return " ".join(str(v or "").split())[:limit]


def normalize_shelf(v: Any) -> str:
    """书架路径：用 / 分级，如 “哲学/认识论”；去掉多余空白与空段。"""
    parts = [_clean_str(p, 40) for p in str(v or "").replace("\\", "/").split("/")]
    return "/".join(p for p in parts if p)[:160]


def normalize_tags(v: Any) -> list[str]:
    if isinstance(v, str):
        v = re.split(r"[,，;；#\n]+", v)
    out: list[str] = []
    for t in v or []:
        t = _clean_str(t, 40).lstrip("#")
        if t and t not in out:
            out.append(t)
    return out[:40]


def normalize_library(lib: Any) -> dict:
    lib = lib if isinstance(lib, dict) else {}
    return {
        "title": _clean_str(lib.get("title"), 300),
        "shelf": normalize_shelf(lib.get("shelf")),
        "tags": normalize_tags(lib.get("tags")),
        "starred": bool(lib.get("starred")),
        "note": str(lib.get("note") or "")[:5000],
    }


def apply_library_patch(job: dict, patch: dict) -> dict:
    """只更新 patch 中出现的字段。支持 add_tags / remove_tags 增量修改。"""
    lib = normalize_library(job.get("library"))
    for k in ("title", "shelf", "tags", "starred", "note"):
        if k in patch:
            lib[k] = patch[k]
    if patch.get("add_tags"):
        lib["tags"] = list(lib["tags"]) + normalize_tags(patch["add_tags"])
    if patch.get("remove_tags"):
        drop = set(normalize_tags(patch["remove_tags"]))
        lib["tags"] = [t for t in normalize_tags(lib["tags"]) if t not in drop]
    job["library"] = normalize_library(lib)
    return job["library"]


# ---------------------------------------------------------------- 摘要
def format_of(document: dict) -> str:
    d = document or {}
    if d.get("source") == "粘贴文本":
        return "paste"
    mt = str(d.get("media_type") or "").lower()
    if mt in _MEDIA_TO_FORMAT:
        return _MEDIA_TO_FORMAT[mt]
    ext = Path(str(d.get("source") or "")).suffix.lower().lstrip(".")
    return _MEDIA_TO_FORMAT.get(ext, "other")


def doc_hash(text: str | None, *, excerpt: bool = False) -> str:
    """同一份原文的指纹（规整空白与 Unicode 形式后取 sha256 前 16 位），用于把“不同模型剖析同一对象”
    的记录归为一组做对比。只有摘录（无全文）的旧记录以 e: 前缀区分，避免与全文指纹误配。"""
    if not text:
        return ""
    norm = " ".join(unicodedata.normalize("NFC", text).split())
    h = hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]
    return ("e:" + h) if excerpt else h


def _presence_map(job: dict) -> dict:
    """各阶的原文在场判定：{"1": "显性", "3": "缺席", ...}（严格分阶跳过的阶次记为缺席）。"""
    out: dict[str, str] = {}
    orders = job.get("orders") or {}
    prof = ((orders.get("0") or {}).get("current") or {}).get("order_profile") or {}
    for lvl in ("1", "2", "3", "4"):
        slot = orders.get(lvl) or {}
        p = ((slot.get("current") or {}).get("presence") or {}) if isinstance(slot.get("current"), dict) else {}
        lv = (p.get("level") if isinstance(p, dict) else None) or \
             ("缺席" if slot.get("skipped") else None) or (prof.get(f"o{lvl}") or {}).get("presence")
        if lv:
            out[lvl] = lv
    return out


def _known(v: Any) -> str:
    s = _clean_str(v, 120)
    return "" if not s or s.startswith("未知") or s.lower() in ("unknown", "n/a") else s


def summarize(job: dict) -> dict:
    d = job.get("document") or {}
    o0 = ((job.get("orders") or {}).get("0") or {}).get("current") or {}
    syn = job.get("synthesis") or {}
    opts = job.get("options") or {}
    lib = normalize_library(job.get("library"))
    genres = [g.get("genre") for g in (o0.get("genres") or []) if isinstance(g, dict) and g.get("genre")]
    return {
        "id": job.get("id"),
        "title": lib["title"] or _clean_str(o0.get("title"), 300) or _clean_str(d.get("title"), 300) or job.get("id"),
        "doc_title": _clean_str(d.get("title"), 300),
        "author": _known((d.get("meta") or {}).get("author")) or _known(o0.get("author")),
        "status": job.get("status"),
        "stage": job.get("stage") if job.get("status") in ("queued", "running") else "",
        "progress": job.get("progress") or 0,
        "created_at": job.get("created_at") or 0,
        "updated_at": job.get("updated_at") or 0,
        "imported_at": job.get("imported_at"),
        "example": bool(job.get("example")),
        "format": format_of(d),
        "source": _clean_str(d.get("source"), 200),
        "url": (d.get("meta") or {}).get("url", ""),
        "char_count": d.get("char_count") or 0,
        "medium": _clean_str(o0.get("medium"), 40),
        "adler_kind": _clean_str(o0.get("adler_kind"), 20),
        "genres": genres[:4],
        "domain": _clean_str(o0.get("subject_domain"), 60),
        "key_terms": [_clean_str(t, 40) for t in (o0.get("key_terms") or [])[:12] if t],
        "dominant": [o for o in (o0.get("dominant_orders") or []) if isinstance(o, int)],
        "thesis": _clean_str(o0.get("thesis"), 260),
        "summary": _clean_str(syn.get("executive_summary"), 260),
        "provider": opts.get("provider") or "",
        "model": opts.get("model") or "",
        "rounds": len(job.get("rounds") or []),
        "doc_hash": d.get("doc_hash") or "",
        "structure": _clean_str(syn.get("order_structure_verdict") or o0.get("order_structure"), 120),
        "presence": _presence_map(job),
        "error_kind": job.get("error_kind") or "",
        "resumable": job.get("status") == "error" and not bool(job.get("example")),
        # 记录上单独设置的可见性（public / private）；空串 = 跟随 .env 的 DEFAULT_VISIBILITY（见 auth.visibility_of）
        "visibility": job.get("visibility") if job.get("visibility") in VISIBILITIES else "",
        **{k: lib[k] for k in ("shelf", "tags", "starred")},
        "note": lib["note"][:300],
    }


# ---------------------------------------------------------------- 校验 / 规整导入的记录
def validate_job(obj: Any, text: str | None = None) -> tuple[dict, str | None]:
    """返回 (job, 原文或 None)。不合格时抛 LibraryError。
    text：记录之外单独提供的原文（如 ZIP 中的 .txt），用于计算原文指纹。"""
    if not isinstance(obj, dict) or not isinstance(obj.get("document"), dict) or not isinstance(obj.get("orders"), dict):
        raise LibraryError("不是本程序导出的剖析记录（缺少 document / orders 字段）")
    job = copy.deepcopy(obj)
    fallback = text
    text = job.pop("source_text", None)
    if not isinstance(text, str) or not text:
        text = fallback
    job.pop("example", None)
    job["id"] = str(job.get("id") or "")
    for k, default in (("events", []), ("rounds", []), ("synthesis", None), ("usage", {}), ("options", {}),
                       ("framework", []), ("error", None), ("stage", ""), ("progress", 0.0)):
        job.setdefault(k, default)
    job.setdefault("created_at", round(time.time(), 3))
    job.setdefault("updated_at", job["created_at"])
    if job.get("status") in (None, "queued", "running"):
        job["status"] = "error" if not job.get("synthesis") else "done"
        if job["status"] == "error":
            job["error"] = job.get("error") or "导出时该任务尚未完成。"
    if "library" in job:
        job["library"] = normalize_library(job["library"])
    if job.get("visibility") not in VISIBILITIES:
        job.pop("visibility", None)
    text = text if isinstance(text, str) else None
    h = str(job["document"].get("doc_hash") or "")
    if not h or (h.startswith("e:") and text):  # 有原文时，用全文指纹替换摘录指纹
        job["document"]["doc_hash"] = doc_hash(text) if text else doc_hash(job["document"].get("excerpt"), excerpt=True)
    return job, text


# ---------------------------------------------------------------- Markdown 数据块
def markdown_data_block(job: dict, source_text: str | None = None) -> str:
    """可重新导入的数据块（HTML 注释，Markdown / HTML 阅读器中都不可见）。
    Markdown / HTML 导出都可选附带原文（source_text，管理员导出时默认附带），带原文的导入后可重新剖析。"""
    data = {k: v for k, v in job.items() if k not in ("example",)}
    if source_text:
        data["source_text"] = source_text
    raw = gzip.compress(json.dumps(data, ensure_ascii=False).encode("utf-8"), mtime=0)
    b64 = base64.b64encode(raw).decode("ascii")
    lines = "\n".join(b64[i:i + 100] for i in range(0, len(b64), 100))
    note = "含原文" if source_text else "不含原文"
    return (f"<!-- reflexive-reader:data v{EXPORT_FORMAT}\n"
            f"以下为可在“资料库 → 导入”中重新导入的剖析数据（gzip+base64，{note}），请勿修改。\n"
            f"{lines}\n-->\n")


def parse_markdown(text: str, kind: str = "Markdown") -> dict:
    """从 Markdown 或 HTML 导出文件中取回内嵌的数据块。"""
    m = MD_BLOCK_RE.search(text)
    if not m:
        raise LibraryError(f"这份 {kind} 没有内嵌数据块（旧版本导出的 {kind} 只能阅读、无法还原），"
                           "请改用 JSON 导出文件或备份 ZIP 导入")
    try:
        raw = base64.b64decode("".join(m.group(2).split()))
        return json.loads(gzip.decompress(raw).decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise LibraryError(f"{kind} 中的数据块已损坏：{exc}") from None


# ---------------------------------------------------------------- 导出
def export_zip(items: Iterable[tuple[dict, str | None]]) -> bytes:
    """items: (job, 原文)。生成备份 ZIP。"""
    buf = io.BytesIO()
    ids: list[str] = []
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for job, text in items:
            jid = job["id"]
            ids.append(jid)
            data = {k: v for k, v in job.items() if k not in ("example", "source_text")}
            zf.writestr(f"jobs/{jid}.json", json.dumps(data, ensure_ascii=False))
            if text:
                zf.writestr(f"jobs/{jid}.txt", text)
        zf.writestr("manifest.json", json.dumps({
            "app": APP_TAG, "format": EXPORT_FORMAT, "exported_at": round(time.time(), 3),
            "count": len(ids), "ids": ids}, ensure_ascii=False, indent=1))
    return buf.getvalue()


# ---------------------------------------------------------------- 导入
def _load_json_bytes(data: bytes, name: str) -> Any:
    try:
        return json.loads(data.decode("utf-8-sig"))
    except Exception as exc:  # noqa: BLE001
        raise LibraryError(f"{name}：不是有效的 JSON（{exc}）") from None


def _jobs_from_json(obj: Any, name: str) -> list[dict]:
    if isinstance(obj, dict) and isinstance(obj.get("jobs"), list):
        obj = obj["jobs"]
    if isinstance(obj, list):
        return [x for x in obj if isinstance(x, dict)]
    if isinstance(obj, dict):
        if obj.get("app") == APP_TAG and "ids" in obj:  # manifest
            return []
        return [obj]
    raise LibraryError(f"{name}：无法识别的 JSON 结构")


def parse_import(name: str, data: bytes) -> tuple[list[tuple[dict, str | None]], list[str]]:
    """解析一个上传文件 → ([(job, 原文)], [错误说明])。"""
    low = name.lower()
    items: list[tuple[dict, str | None]] = []
    errors: list[str] = []

    def add(obj: Any, src: str, text: str | None = None) -> None:
        try:
            job, t = validate_job(obj, text)
            items.append((job, t if t is not None else text))
        except LibraryError as exc:
            errors.append(f"{src}：{exc}")

    if low.endswith(".zip") or data[:4] == b"PK\x03\x04":
        try:
            zf = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            raise LibraryError(f"{name}：ZIP 文件已损坏") from None
        infos = [i for i in zf.infolist() if not i.is_dir() and "__MACOSX" not in i.filename]
        if sum(i.file_size for i in infos) > MAX_ZIP_UNCOMPRESSED:
            raise LibraryError(f"{name}：解压后过大，已拒绝")
        texts = {i.filename[:-4]: i for i in infos if i.filename.lower().endswith(".txt")}
        for info in infos:
            fn = info.filename
            base = fn.rsplit("/", 1)[-1]
            if base.startswith(".") or base in ("manifest.json", "index.json"):
                continue
            try:
                if fn.lower().endswith(".json"):
                    stem = fn[:-5]
                    text = zf.read(texts[stem]).decode("utf-8", "replace") if stem in texts else None
                    for obj in _jobs_from_json(_load_json_bytes(zf.read(info), fn), fn):
                        add(obj, f"{name}/{fn}", text)
                elif fn.lower().endswith((".md", ".markdown")):
                    add(parse_markdown(zf.read(info).decode("utf-8", "replace")), f"{name}/{fn}")
                elif fn.lower().endswith((".html", ".htm")):
                    add(parse_markdown(zf.read(info).decode("utf-8", "replace"), "HTML"), f"{name}/{fn}")
            except LibraryError as exc:
                errors.append(str(exc) if str(exc).startswith(name) else f"{name}/{fn}：{exc}")
        if not items and not errors:
            errors.append(f"{name}：压缩包里没有找到剖析记录（*.json / 内嵌数据的 *.md、*.html）")
        return items, errors
    if low.endswith((".md", ".markdown")):
        add(parse_markdown(data.decode("utf-8", "replace")), name)
        return items, errors
    if low.endswith((".html", ".htm")):
        add(parse_markdown(data.decode("utf-8", "replace"), "HTML"), name)
        return items, errors
    if low.endswith(".json") or data.lstrip()[:1] in (b"{", b"["):
        for obj in _jobs_from_json(_load_json_bytes(data, name), name):
            add(obj, name)
        if not items and not errors:
            errors.append(f"{name}：没有找到剖析记录")
        return items, errors
    raise LibraryError(f"{name}：不支持的文件类型（可导入 .json / .zip / 本程序导出的 .md）")


def collect_path(path: Path) -> tuple[list[tuple[dict, str | None]], list[str]]:
    """命令行导入：文件或目录（目录下递归查找 *.json / *.zip / *.md，并配对同名 .txt 原文）。"""
    items: list[tuple[dict, str | None]] = []
    errors: list[str] = []
    files = [path] if path.is_file() else sorted(p for p in path.rglob("*")
                                                 if p.suffix.lower() in (".json", ".zip", ".md", ".markdown"))
    for f in files:
        if f.name in ("manifest.json", "index.json") or f.name.endswith(".report.json") and "examples" in f.parts:
            continue
        try:
            got, errs = parse_import(f.name, f.read_bytes())
        except LibraryError as exc:
            errors.append(f"{f}：{exc}")
            continue
        txt = f.with_suffix(".txt")
        got = [(j, t if t is not None or not txt.exists() else txt.read_text(encoding="utf-8", errors="replace"))
               for j, t in got]
        items += got
        errors += errs
    return items, errors


# ---------------------------------------------------------------- 命令行
def _cli(argv: list[str]) -> int:
    from .store import store

    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd, rest = argv[0], argv[1:]
    if cmd == "info":
        items = store.list()
        own = [x for x in items if not x["example"]]
        print(f"数据目录：{store.dir}\n记录数：{len(own)}（另有内置示例 {len(items) - len(own)} 条）")
        src = store.sources_info()
        print(f"原文库：{src['dir']}（{src['count']} 份；旧版逐条原文 {src['legacy_count']} 份；合计 {src['bytes'] / 1048576:.1f} MB）")
        no_src = [x["id"] for x in own if not store.has_text(x["id"])]
        if no_src:
            print(f"缺原文的记录：{len(no_src)} 条（不能重新剖析；可在报告页补全原文，或导入带原文的 JSON / ZIP）")
        return 0
    if cmd == "export":
        if not rest:
            print("用法：python -m app.library export 备份.zip")
            return 2
        ids = [x["id"] for x in store.list() if not x["example"]]
        Path(rest[0]).write_bytes(store.export_zip(ids))
        print(f"✓ 已导出 {len(ids)} 条记录到 {rest[0]}")
        return 0
    if cmd == "import":
        mode = "overwrite" if "--overwrite" in rest else "copy" if "--copy" in rest else "skip"
        paths = [Path(p).expanduser() for p in rest if not p.startswith("--")]
        if not paths:
            print("用法：python -m app.library import <文件或目录>… [--overwrite | --copy]")
            return 2
        total = {"imported": 0, "skipped": 0}
        for p in paths:
            if not p.exists():
                print(f"✗ 不存在：{p}")
                continue
            items, errors = collect_path(p)
            res = store.import_items(items, mode)
            total["imported"] += len(res["imported"])
            total["skipped"] += len(res["skipped"])
            for s in res["skipped"]:
                print(f"  跳过 {s['id']}：{s['reason']}")
            for e in errors + res["errors"]:
                print(f"  ✗ {e}")
        print(f"✓ 导入 {total['imported']} 条，跳过 {total['skipped']} 条。数据目录：{store.dir}")
        return 0
    print(f"未知命令：{cmd}\n{__doc__}")
    return 2


if __name__ == "__main__":
    raise SystemExit(_cli(sys.argv[1:]))
