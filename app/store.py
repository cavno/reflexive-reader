"""任务存储：磁盘 JSON（<DATA_DIR>/jobs/<id>.json）+ 原文库（<DATA_DIR>/sources/<原文指纹>.txt）+ 内存摘要索引。

- 数据目录默认在程序目录之外（见 config._default_data_dir），升级、换目录都不会丢失记录；
  首次启动时会自动把旧版本放在“程序目录/data/jobs”下的记录复制过来（只做一次，不删除旧文件）。
- 启动时只为每条记录建立摘要索引（index.json 缓存，按文件 mtime/大小校验），完整报告按需读取并做
  LRU 缓存：记录成百上千条时也不会占满内存。
- 列表接口会检测 jobs 目录的变化：用命令行导入、或手工拷入的记录，刷新网页即可看到。
- 原文按“原文指纹”（doc_hash）存一份：同一原文被多个模型剖析、或被重复导入时只占一份空间；
  任何一条记录（如从 Markdown 导入、本身不带原文的记录）只要指纹相同，就能用这份原文重新剖析。
  旧版本的 jobs/<id>.txt 仍然照常读取（不做强制迁移，降级回旧版本也不受影响）。
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
import shutil
import threading
import time
import uuid
from collections import OrderedDict
from pathlib import Path

from .config import ROOT, settings
from .library import ID_RE, VISIBILITIES, LibraryError, apply_library_patch, doc_hash, export_zip, summarize, validate_job

JOBS_DIR = settings.data_dir / "jobs"
JOBS_DIR.mkdir(parents=True, exist_ok=True)
SOURCES_DIRNAME = "sources"
HASH_RE = re.compile(r"^[0-9a-f]{16}$")
EXAMPLES_DIR = ROOT / "examples"
LEGACY_DIRS = [ROOT / "data" / "jobs"]
INDEX_VERSION = 5  # 3：摘要新增 doc_hash / structure / presence / error_kind；4：新增 visibility；5：新增 resumable
LIVE = ("queued", "running")


def now() -> float:
    return round(time.time(), 3)


def new_id() -> str:
    return time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]


class JobStore:
    CACHE_SIZE = 24

    def __init__(self, jobs_dir: Path = JOBS_DIR) -> None:
        self.dir = Path(jobs_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.index_file = self.dir.parent / "index.json"
        self.sources = self.dir.parent / SOURCES_DIRNAME   # 原文库：<指纹>.txt
        self.sources.mkdir(parents=True, exist_ok=True)
        self.digests = self.dir.parent / "digests"         # 长书分块摘要缓存（按内容指纹+切块规格去重）
        self.digests.mkdir(parents=True, exist_ok=True)
        self.compares = self.dir.parent / "compares"       # 多模型对比的跨模型深度改写持久化目录
        self.compares.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._index: dict[str, dict] = {}        # id -> 摘要
        self._stats: dict[str, tuple] = {}       # id -> (mtime_ns, size)，用于识别外部改动
        self._examples: dict[str, dict] = {}     # 内置示例（只读）
        self._live: dict[str, dict] = {}         # 运行中的任务常驻内存
        self._live_compares: dict[str, dict] = {}  # 运行中的跨模型改写常驻内存
        self._cache: OrderedDict[str, dict] = OrderedDict()
        self._cancel: set[str] = set()
        self._cancel_rewrites: set[str] = set()
        self._dir_mtime = 0
        self.migrated = self._migrate_legacy()
        self._load()

    # ---------------------------------------------------------------- 迁移 / 加载
    def _migrate_legacy(self) -> int:
        """把旧版本“程序目录/data/jobs”中的记录复制到新的数据目录（每个旧目录只迁移一次）。"""
        count = 0
        for legacy in LEGACY_DIRS:
            try:
                if not legacy.is_dir() or legacy.resolve() == self.dir.resolve():
                    continue
            except OSError:
                continue
            marker = self.dir.parent / f".migrated-{hashlib.md5(str(legacy.resolve()).encode()).hexdigest()[:10]}"
            if marker.exists():
                continue
            for src in legacy.iterdir():
                if src.suffix in (".json", ".txt") and not (self.dir / src.name).exists():
                    try:
                        shutil.copy2(src, self.dir / src.name)
                        count += src.suffix == ".json"
                    except OSError:
                        pass
            try:
                marker.write_text(f"{legacy}\n", encoding="utf-8")
            except OSError:
                pass
        return count

    @staticmethod
    def _read(path: Path) -> dict | None:
        try:
            job = json.loads(path.read_text(encoding="utf-8"))
            return job if isinstance(job, dict) and job.get("id") else None
        except Exception:  # noqa: BLE001
            return None

    def _stat(self, path: Path) -> tuple:
        st = path.stat()
        return (st.st_mtime_ns, st.st_size)

    def _load(self) -> None:
        for path in sorted(EXAMPLES_DIR.glob("*.report.json")):
            job = self._read(path)
            if job:
                job["example"] = True
                self._backfill_hash(job, path.with_name(f"{job['id']}.txt"))
                self._examples[job["id"]] = job
                self._index[job["id"]] = summarize(job)
        cached: dict = {}
        try:
            raw = json.loads(self.index_file.read_text(encoding="utf-8"))
            if raw.get("version") == INDEX_VERSION:
                cached = raw.get("items") or {}
        except Exception:  # noqa: BLE001
            pass
        self._scan(cached)
        self._write_index()

    def _scan(self, cached: dict | None = None) -> bool:
        """同步磁盘与索引：新增/变动的文件重新读取，被删除的文件移出索引。返回是否有变化。"""
        cached = cached or {}
        changed = False
        seen: set[str] = set()
        for path in self.dir.glob("*.json"):
            jid = path.stem
            if path.name.endswith(".tmp") or jid in self._examples:
                continue
            try:
                stat = self._stat(path)
            except OSError:
                continue
            seen.add(jid)
            if self._stats.get(jid) == stat and jid in self._index:
                continue
            ent = cached.get(jid)
            if ent and tuple(ent.get("stat") or ()) == stat and (ent.get("sum") or {}).get("status") not in LIVE:
                self._index[jid], self._stats[jid] = ent["sum"], stat
                continue
            if jid in self._live:  # 本进程正在写入的任务，以内存为准
                self._stats[jid] = stat
                continue
            job = self._read(path)
            if not job:
                continue
            if job.get("id") != jid:
                job["id"] = jid
            dirty = self._backfill_hash(job, self.dir / f"{jid}.txt")
            if job.get("status") in LIVE:
                prev_stage = job.get("stage") or ""
                job["status"] = "error"
                job["error"] = "服务重启时任务中断（已保存断点，可点击“继续剖析”恢复）。"
                if prev_stage:
                    cp = job.setdefault("checkpoint", {})
                    cp["interrupted"] = {"at": now(), "stage": prev_stage, "reason": "server_restart"}
                dirty = True
            rw = job.get("rewrite")
            if isinstance(rw, dict) and rw.get("status") in LIVE:
                rw["status"] = "error"
                rw["stage"] = "改写中断"
                rw["error"] = "服务重启时改写中断，请重新点击“深度改写”。"
                rw["error_kind"] = "interrupted"
                rw["updated_at"] = now()
                dirty = True
            if dirty:
                self._write(job)
                stat = self._stat(path)
            self._cache.pop(jid, None)
            self._index[jid], self._stats[jid] = summarize(job), stat
            changed = True
        for jid in [j for j in self._index if j not in seen and j not in self._examples and j not in self._live]:
            self._index.pop(jid, None)
            self._stats.pop(jid, None)
            self._cache.pop(jid, None)
            changed = True
        try:
            self._dir_mtime = self.dir.stat().st_mtime_ns
        except OSError:
            pass
        return changed

    @staticmethod
    def _backfill_hash(job: dict, text_path: Path) -> bool:
        """旧记录补上原文指纹（多模型对比按它分组）。返回是否有改动。"""
        d = job.get("document")
        if not isinstance(d, dict):
            return False
        h = str(d.get("doc_hash") or "")
        if h and not (h.startswith("e:") and text_path.exists()):
            return False
        try:
            text = text_path.read_text(encoding="utf-8", errors="replace") if text_path.exists() else None
        except OSError:
            text = None
        new = doc_hash(text) if text else (h or doc_hash(d.get("excerpt"), excerpt=True))
        if new == h:
            return False
        d["doc_hash"] = new
        return bool(new)

    def _write_index(self) -> None:
        items = {jid: {"stat": list(self._stats[jid]), "sum": s}
                 for jid, s in self._index.items() if jid in self._stats and s.get("status") not in LIVE}
        try:
            tmp = self.index_file.with_suffix(".tmp")
            tmp.write_text(json.dumps({"version": INDEX_VERSION, "items": items}, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.index_file)
        except OSError:
            pass

    def _write(self, job: dict) -> None:
        path = self.dir / f"{job['id']}.json"
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)

    def _save(self, job: dict) -> None:
        if job.get("example"):
            return
        self._write(job)
        jid = job["id"]
        self._stats[jid] = self._stat(self.dir / f"{jid}.json")
        self._index[jid] = summarize(job)
        rw_live = isinstance(job.get("rewrite"), dict) and job["rewrite"].get("status") in LIVE
        if job.get("status") in LIVE or rw_live:
            self._live[jid] = job
        else:
            self._live.pop(jid, None)
            self._remember(job)
            self._write_index()

    def _remember(self, job: dict) -> None:
        self._cache[job["id"]] = job
        self._cache.move_to_end(job["id"])
        while len(self._cache) > self.CACHE_SIZE:
            self._cache.popitem(last=False)

    def _full(self, job_id: str) -> dict | None:
        """完整记录（内部引用，不复制）。"""
        if job_id in self._examples:
            return self._examples[job_id]
        if job_id in self._live:
            return self._live[job_id]
        if job_id in self._cache:
            self._cache.move_to_end(job_id)
            return self._cache[job_id]
        if not ID_RE.match(job_id or ""):
            return None
        job = self._read(self.dir / f"{job_id}.json")
        if job:
            job["id"] = job_id
            self._remember(job)
        return job

    # ---------------------------------------------------------------- api
    def create(self, document: dict, options: dict, framework: list[dict]) -> dict:
        job_id = new_id()
        job = {
            "id": job_id, "created_at": now(), "updated_at": now(),
            "status": "queued", "stage": "排队中", "progress": 0.0, "error": None,
            "options": options, "document": document, "framework": framework,
            "events": [], "orders": {}, "rounds": [], "synthesis": None, "usage": {},
        }
        with self._lock:
            self._live[job_id] = job
            self._save(job)
        return copy.deepcopy(job)

    def get(self, job_id: str) -> dict | None:
        with self._lock:
            job = self._full(job_id)
            return copy.deepcopy(job) if job else None

    def exists(self, job_id: str) -> bool:
        with self._lock:
            return job_id in self._index

    def list(self) -> list[dict]:
        with self._lock:
            try:
                if self.dir.stat().st_mtime_ns != self._dir_mtime and self._scan():
                    self._write_index()
            except OSError:
                pass
            items = [dict(s) for s in self._index.values()]
        return sorted(items, key=lambda x: (not x["example"], -(x["created_at"] or 0)))

    def update(self, job_id: str, **fields) -> None:
        with self._lock:
            job = self._full(job_id)
            job.update(fields)
            job["updated_at"] = now()
            self._save(job)

    def event(self, job_id: str, msg: str, level: str = "info") -> None:
        with self._lock:
            job = self._full(job_id)
            job["events"].append({"t": now(), "msg": msg, "level": level})
            job["updated_at"] = now()
            self._save(job)

    def mutate(self, job_id: str, fn) -> None:
        with self._lock:
            job = self._full(job_id)
            fn(job)
            job["updated_at"] = now()
            self._save(job)

    def delete(self, job_id: str) -> bool:
        with self._lock:
            job = self._full(job_id)
            if not job or job.get("example") or job.get("status") in LIVE:
                return False
            h = self._hash_of(job)
            for p in (self.dir / f"{job_id}.json", self.dir / f"{job_id}.txt"):
                p.unlink(missing_ok=True)
            for d in (self._index, self._stats, self._cache, self._live):
                d.pop(job_id, None)
            if h and not any(s.get("doc_hash") == h for s in self._index.values()):
                (self.sources / f"{h}.txt").unlink(missing_ok=True)  # 没有别的记录再用这份原文
            self._write_index()
            return True

    # ---------------------------------------------------------------- 原文库
    @staticmethod
    def _hash_of(job: dict | None) -> str:
        h = str(((job or {}).get("document") or {}).get("doc_hash") or "")
        return h if HASH_RE.match(h) else ""

    def _source_path(self, h: str) -> Path | None:
        return self.sources / f"{h}.txt" if HASH_RE.match(h or "") else None

    def save_text(self, job_id: str, text: str) -> Path:
        """把原文存进原文库（按指纹去重），并让记录的指纹与之一致（旧记录 / 只有摘录指纹的记录会被补全）。"""
        h = doc_hash(text)
        path = self.sources / f"{h}.txt"
        if not path.exists():
            tmp = path.with_suffix(f".{uuid.uuid4().hex[:6]}.tmp")
            tmp.write_text(text, encoding="utf-8")
            tmp.replace(path)
        with self._lock:
            job = self._full(job_id)
            if job and not job.get("example") and self._hash_of(job) != h and isinstance(job.get("document"), dict):
                job["document"]["doc_hash"] = h
                self._save(job)
        return path

    def _text_file(self, job_id: str) -> Path | None:
        """这条记录可用的原文文件：自己的旧式 .txt → 原文库中同指纹的原文 → 同指纹其它记录的旧式 .txt → 内置示例。"""
        if not ID_RE.match(job_id or ""):
            return None
        own = self.dir / f"{job_id}.txt"
        if own.exists():
            return own
        with self._lock:
            h = self._hash_of(self._full(job_id))
            siblings = [j for j, s in self._index.items() if h and j != job_id and s.get("doc_hash") == h]
        pool = self._source_path(h)
        if pool and pool.exists():
            return pool
        for jid in siblings:
            p = self.dir / f"{jid}.txt"
            if p.exists():
                return p
        ex = EXAMPLES_DIR / f"{job_id}.txt"
        return ex if ex.exists() else None

    def has_text(self, job_id: str) -> bool:
        return self._text_file(job_id) is not None

    def read_text(self, job_id: str) -> str | None:
        path = self._text_file(job_id)
        try:
            return path.read_text(encoding="utf-8", errors="replace") if path else None
        except OSError:
            return None

    def sources_info(self) -> dict:
        files = list(self.sources.glob("*.txt"))
        legacy = list(self.dir.glob("*.txt"))
        return {"dir": str(self.sources), "count": len(files),
                "bytes": sum(f.stat().st_size for f in files) + sum(f.stat().st_size for f in legacy),
                "legacy_count": len(legacy)}

    # ---------------------------------------------------------------- 长书摘要缓存
    @staticmethod
    def _digest_key_ok(key: str) -> bool:
        return bool(re.match(r"^[0-9a-f]{16,40}$", key or ""))

    def load_digest_cache(self, key: str) -> dict:
        """读取同文档+切块规格的共享分块摘要缓存（损坏或不存在时返回空字典）。"""
        if not self._digest_key_ok(key):
            return {}
        path = self.digests / f"{key}.json"
        with self._lock:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                return data if isinstance(data, dict) else {}
            except (OSError, ValueError):
                return {}

    def save_digest_cache(self, key: str, data: dict) -> None:
        """原子写入共享分块摘要缓存（新块与已有块按 key 合并，避免并发覆盖丢失）。"""
        if not self._digest_key_ok(key) or not isinstance(data, dict):
            return
        path = self.digests / f"{key}.json"
        with self._lock:
            existing: dict = {}
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    existing = raw
            except (OSError, ValueError):
                pass
            merged = dict(existing)
            for k, v in data.items():
                if k == "notes" and isinstance(v, dict):
                    notes = dict(merged.get("notes") or {})
                    notes.update(v)
                    merged["notes"] = notes
                elif k == "pyramid" and isinstance(v, dict):
                    pyr = copy.deepcopy(merged.get("pyramid") or {})
                    for lv, grp in v.items():
                        if isinstance(grp, dict):
                            slot = dict(pyr.get(lv) or {})
                            slot.update(grp)
                            pyr[lv] = slot
                    merged["pyramid"] = pyr
                else:
                    merged[k] = v
            merged["updated_at"] = now()
            try:
                self.digests.mkdir(parents=True, exist_ok=True)
                tmp = path.with_suffix(f".{uuid.uuid4().hex[:6]}.tmp")
                tmp.write_text(json.dumps(merged, ensure_ascii=False), encoding="utf-8")
                tmp.replace(path)
            except OSError:
                pass

    def cancel(self, job_id: str) -> None:
        self._cancel.add(job_id)

    def clear_cancel(self, job_id: str) -> None:
        self._cancel.discard(job_id)

    def is_cancelled(self, job_id: str) -> bool:
        return job_id in self._cancel

    def prepare_resume(self, job_id: str, *, provider: str = "", model: str = "",
                       max_rounds: int = 0, event_msg: str = "") -> tuple[dict | None, str, int]:
        """原子地将中断任务切换为排队恢复状态，避免并发重复点击。
        返回 (job副本或None, 错误消息, HTTP状态码)。"""
        with self._lock:
            job = self._full(job_id)
            if not job:
                return None, "记录不存在。", 404
            if job.get("example"):
                return None, "内置示例不能恢复执行。", 400
            if job.get("status") in LIVE:
                return None, "任务已在运行或排队中。", 409
            if job.get("status") == "done" and job.get("synthesis"):
                return None, "该任务已全部完成，无需继续。", 400

            self._cancel.discard(job_id)
            opts = job.setdefault("options", {})
            old_p = str(opts.get("provider") or "")
            old_m = str(opts.get("model") or "")
            new_p = provider or old_p
            new_m = model if provider or model else old_m
            if (new_p != old_p or new_m != old_m) and (new_p or new_m):
                opts.setdefault("original_provider", old_p)
                opts.setdefault("original_model", old_m)
                opts["provider"] = new_p
                opts["model"] = new_m
                cp = job.setdefault("checkpoint", {})
                cp.setdefault("handoffs", []).append({
                    "at": now(),
                    "from_provider": old_p,
                    "from_model": old_m,
                    "to_provider": new_p,
                    "to_model": new_m,
                    "from_stage": (cp.get("interrupted") or {}).get("stage") or job.get("stage") or "",
                })
            if max_rounds > 0:
                opts["max_rounds"] = max(1, min(6, int(max_rounds)))

            job["status"] = "queued"
            job["stage"] = "排队中（准备从断点继续）"
            job["error"] = None
            job["error_kind"] = None
            job["error_status"] = None
            job["error_detail"] = None
            if event_msg:
                job.setdefault("events", []).append({"t": now(), "msg": event_msg, "level": "info"})
            job["updated_at"] = now()
            self._live[job_id] = job
            self._save(job)
            return copy.deepcopy(job), "", 200

    # ---------------------------------------------------------------- 深度改写（单模型 + 跨模型对比）
    def cancel_rewrite(self, key: str) -> None:
        self._cancel_rewrites.add(key)

    def clear_cancel_rewrite(self, key: str) -> None:
        self._cancel_rewrites.discard(key)

    def is_rewrite_cancelled(self, key: str) -> bool:
        return key in self._cancel_rewrites

    def prepare_job_rewrite(self, job_id: str, *, provider: str, model: str,
                            language: str = "", focus: str = "") -> tuple[dict | None, str, int]:
        """原子地将单条剖析记录的 rewrite 置为 queued（保留已有 result/versions 以便中途失败不丢旧版）。"""
        with self._lock:
            job = self._full(job_id)
            if not job:
                return None, "记录不存在。", 404
            if job.get("example"):
                return None, "内置只读示例不能改写。", 400
            if job.get("status") != "done" or not job.get("synthesis"):
                return None, "剖析尚未全部完成，请等待完成后再改写。", 400
            cur_rw = job.get("rewrite")
            if isinstance(cur_rw, dict) and cur_rw.get("status") in LIVE:
                return None, "深度改写正在进行中，请稍候。", 409
            self._cancel_rewrites.discard(f"job:{job_id}")
            rw = dict(cur_rw) if isinstance(cur_rw, dict) else {}
            if isinstance(rw.get("result"), dict) and rw["result"].get("sections") and not rw.get("_prev_meta"):
                rw["_prev_meta"] = {
                    "version": rw.get("version"),
                    "finished_at": rw.get("finished_at") or rw.get("updated_at") or now(),
                    "provider": rw.get("provider") or "",
                    "model": rw.get("model") or "",
                    "language": rw.get("language") or "",
                    "focus": rw.get("focus") or "",
                    "usage": copy.deepcopy(rw.get("usage") or {}),
                    "fidelity": copy.deepcopy(rw.get("fidelity") or {}),
                }
            rw.update(
                status="queued",
                stage="排队中（等待空闲槽位）",
                provider=provider,
                model=model,
                language=language,
                focus=(focus or "").strip(),
                error=None,
                error_kind=None,
                error_detail=None,
                created_at=rw.get("created_at") or now(),
                updated_at=now(),
            )
            job["rewrite"] = rw
            job["updated_at"] = now()
            self._live[job_id] = job
            self._save(job)
            return copy.deepcopy(rw), "", 200

    @staticmethod
    def _remove_rewrite_version(rw: dict, version: int | None, *, default_stage: str) -> tuple[dict | None, str, int]:
        """从 rewrite 对象中删除指定版本（version=N）或清空全部版本（version=None）。
        返回 (updated_rw_or_empty_dict_to_clear_or_None, err_msg, http_status)。
        返回空字典 `{}` 表示应彻底清除整条 rewrite 记录。
        """
        if rw.get("status") in LIVE:
            return None, "深度改写正在进行中，请先停止后再删除。", 409
        if version is None:
            return {}, "", 200
        try:
            target = int(version)
        except (TypeError, ValueError):
            return None, "无效的改写版本号。", 400
        if target <= 0:
            return None, "无效的改写版本号。", 400

        raw_hist = rw.get("versions") if isinstance(rw.get("versions"), list) else []
        hist_entries: list[tuple[int, dict]] = []
        for idx, item in enumerate(raw_hist):
            if not isinstance(item, dict):
                continue
            res = item.get("result")
            if not isinstance(res, dict) or not res:
                continue
            try:
                ver_num = int(item.get("version") or 0) or (idx + 1)
            except (TypeError, ValueError):
                ver_num = idx + 1
            hist_entries.append((ver_num, item))

        res_cur = rw.get("result")
        has_cur = isinstance(res_cur, dict) and bool(res_cur)
        cur_ver = 0
        if has_cur:
            max_hist = max((v for v, _ in hist_entries), default=0)
            try:
                raw_cur_v = int(rw.get("version") or 0)
            except (TypeError, ValueError):
                raw_cur_v = 0
            cur_ver = raw_cur_v if raw_cur_v > max_hist else (max_hist + 1)

        total_vers = len(hist_entries) + (1 if has_cur else 0)
        if total_vers == 0:
            return None, "当前暂无已完成的改写版本可删除。", 404

        if has_cur and target == cur_ver:
            if not hist_entries:
                return {}, "", 200
            prom_ver, prom = hist_entries[-1]
            remaining_hist = [item for _, item in hist_entries[:-1]]
            updated = dict(rw)
            updated["version"] = prom_ver
            updated["status"] = "done"
            updated["stage"] = default_stage
            updated["finished_at"] = prom.get("finished_at") or updated.get("finished_at") or now()
            updated["provider"] = prom.get("provider") or updated.get("provider") or ""
            updated["model"] = prom.get("model") or updated.get("model") or ""
            updated["language"] = prom.get("language") or updated.get("language") or ""
            updated["focus"] = prom.get("focus") or ""
            updated["usage"] = copy.deepcopy(prom.get("usage") or {})
            updated["fidelity"] = copy.deepcopy(prom.get("fidelity") or {})
            updated["result"] = copy.deepcopy(prom["result"])
            if prom.get("source_models"):
                updated["source_models"] = copy.deepcopy(prom["source_models"])
            updated["error"] = None
            updated["error_kind"] = None
            updated["error_detail"] = None
            updated.pop("_prev_meta", None)
            if remaining_hist:
                updated["versions"] = remaining_hist
            else:
                updated.pop("versions", None)
            updated["updated_at"] = now()
            return updated, "", 200

        match_idx = next((i for i, (v, _) in enumerate(hist_entries) if v == target), None)
        if match_idx is None:
            return None, f"未找到改写版本 v{target}。", 404
        if total_vers == 1:
            return {}, "", 200
        remaining_hist = [item for i, (_, item) in enumerate(hist_entries) if i != match_idx]
        updated = dict(rw)
        if has_cur:
            updated["version"] = cur_ver
        if remaining_hist:
            updated["versions"] = remaining_hist
        else:
            updated.pop("versions", None)
        updated["updated_at"] = now()
        return updated, "", 200

    def delete_job_rewrite(self, job_id: str, *, version: int | None = None) -> tuple[dict | None, str, int]:
        """原子删除单条剖析记录的指定改写版本（version=N）或清空全部改写版本（version=None）。"""
        with self._lock:
            job = self._full(job_id)
            if not job:
                return None, "记录不存在。", 404
            if job.get("example"):
                return None, "内置只读示例不可修改。", 400
            rw = job.get("rewrite")
            if not isinstance(rw, dict) or not rw:
                return None, "该记录暂无深度改写内容。", 404
            updated, err_msg, code = self._remove_rewrite_version(rw, version, default_stage="深度改写已完成")
            if updated is None:
                return None, err_msg, code
            if not updated:
                job.pop("rewrite", None)
                deleted_tag = "all" if version is None else f"v{int(version)}"
                ev_msg = "已清空全部深度改写版本。" if version is None else f"已删除深度改写版本 v{int(version)}（无剩余版本）。"
                ret_rw = None
            else:
                job["rewrite"] = updated
                deleted_tag = f"v{int(version)}"
                ev_msg = f"已删除深度改写版本 v{int(version)}。"
                ret_rw = copy.deepcopy(updated)
            job["updated_at"] = now()
            job.setdefault("events", []).append({"t": now(), "msg": ev_msg, "level": "info"})
            if job_id in self._live:
                self._live[job_id] = job
            self._save(job)
            return {"deleted": deleted_tag, "rewrite": ret_rw}, "", 200

    @staticmethod
    def compare_key(job_ids: list[str]) -> str:
        norm = sorted({str(i).strip() for i in (job_ids or []) if str(i).strip()})
        if not norm:
            return ""
        return hashlib.sha256(",".join(norm).encode("utf-8")).hexdigest()[:20]

    @staticmethod
    def _compare_key_ok(key: str) -> bool:
        return bool(re.match(r"^[0-9a-f]{16,40}$", key or ""))

    def _compare_path(self, key: str) -> Path | None:
        return (self.compares / f"{key}.json") if self._compare_key_ok(key) else None

    def _write_compare(self, key: str, data: dict) -> None:
        path = self._compare_path(key)
        if not path:
            return
        self.compares.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(f".{uuid.uuid4().hex[:6]}.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)

    def get_compare_rewrite(self, cmp_key: str) -> dict | None:
        if not self._compare_key_ok(cmp_key):
            return None
        with self._lock:
            if cmp_key in self._live_compares:
                return copy.deepcopy(self._live_compares[cmp_key])
            path = self._compare_path(cmp_key)
            if not path or not path.exists():
                return None
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return None
            if not isinstance(data, dict):
                return None
            if data.get("status") in LIVE:
                # 磁盘上仍为 running/queued 但不在本进程 _live_compares 中 → 说明服务曾重启中断
                data["status"] = "error"
                data["stage"] = "改写中断"
                data["error"] = "服务重启时跨模型改写中断，请重新点击“跨模型深度改写”。"
                data["error_kind"] = "interrupted"
                data["updated_at"] = now()
                try:
                    self._write_compare(cmp_key, data)
                except OSError:
                    pass
            return copy.deepcopy(data)

    def prepare_compare_rewrite(
        self,
        cmp_key: str,
        *,
        job_ids: list[str],
        doc_hash_val: str,
        title: str,
        provider: str,
        model: str,
        language: str,
        focus: str = "",
    ) -> tuple[dict | None, str, int]:
        if not self._compare_key_ok(cmp_key):
            return None, "无效的对比标识。", 400
        with self._lock:
            existing = self.get_compare_rewrite(cmp_key) or {}
            if existing.get("status") in LIVE:
                return None, "跨模型深度改写正在进行中，请稍候。", 409
            self._cancel_rewrites.discard(f"cmp:{cmp_key}")
            rw = dict(existing)
            if isinstance(rw.get("result"), dict) and rw["result"].get("sections") and not rw.get("_prev_meta"):
                rw["_prev_meta"] = {
                    "version": rw.get("version"),
                    "finished_at": rw.get("finished_at") or rw.get("updated_at") or now(),
                    "provider": rw.get("provider") or "",
                    "model": rw.get("model") or "",
                    "language": rw.get("language") or "",
                    "focus": rw.get("focus") or "",
                    "source_models": copy.deepcopy(rw.get("source_models") or []),
                    "usage": copy.deepcopy(rw.get("usage") or {}),
                    "fidelity": copy.deepcopy(rw.get("fidelity") or {}),
                }
            rw.update(
                key=cmp_key,
                job_ids=list(job_ids),
                doc_hash=doc_hash_val,
                title=title,
                status="queued",
                stage="排队中（等待空闲槽位）",
                provider=provider,
                model=model,
                language=language,
                focus=(focus or "").strip(),
                error=None,
                error_kind=None,
                error_detail=None,
                created_at=rw.get("created_at") or now(),
                updated_at=now(),
            )
            self._live_compares[cmp_key] = rw
            self._write_compare(cmp_key, rw)
            return copy.deepcopy(rw), "", 200

    def update_compare_rewrite(self, cmp_key: str, fn) -> dict | None:
        if not self._compare_key_ok(cmp_key):
            return None
        with self._lock:
            cur = self._live_compares.get(cmp_key)
            if cur is None:
                cur = self.get_compare_rewrite(cmp_key) or {"key": cmp_key}
            fn(cur)
            cur["updated_at"] = now()
            self._write_compare(cmp_key, cur)
            if cur.get("status") in LIVE:
                self._live_compares[cmp_key] = cur
            else:
                self._live_compares.pop(cmp_key, None)
            return copy.deepcopy(cur)

    def delete_compare_rewrite(self, cmp_key: str, *, version: int | None = None) -> tuple[dict | None, str, int]:
        """原子删除多模型对比的指定跨模型改写版本（version=N）或清空全部改写版本（version=None）。"""
        if not self._compare_key_ok(cmp_key):
            return None, "无效的对比标识。", 400
        with self._lock:
            cur = self.get_compare_rewrite(cmp_key)
            if not isinstance(cur, dict) or not cur:
                return None, "该对比组暂无跨模型深度改写内容。", 404
            updated, err_msg, code = self._remove_rewrite_version(cur, version, default_stage="跨模型深度改写已完成")
            if updated is None:
                return None, err_msg, code
            self._live_compares.pop(cmp_key, None)
            if not updated:
                path = self._compare_path(cmp_key)
                if path:
                    try:
                        path.unlink(missing_ok=True)
                    except OSError:
                        pass
                deleted_tag = "all" if version is None else f"v{int(version)}"
                return {"deleted": deleted_tag, "rewrite": None}, "", 200
            self._write_compare(cmp_key, updated)
            return {"deleted": f"v{int(version)}", "rewrite": copy.deepcopy(updated)}, "", 200

    # ---------------------------------------------------------------- 资料库整理
    def update_library(self, job_id: str, patch: dict) -> dict:
        with self._lock:
            job = self._full(job_id)
            if not job:
                raise LibraryError("记录不存在")
            if job.get("example"):
                raise LibraryError("内置示例不能整理；可先导出再导入一份副本")
            lib = apply_library_patch(job, patch)
            self._save(job)
            return lib

    def set_visibility(self, job_id: str, value: str) -> str:
        """public = 访客可见；private = 仅管理员可见；default = 清除单独设置、跟随 DEFAULT_VISIBILITY。"""
        if value not in (*VISIBILITIES, "default"):
            raise LibraryError("可见性只能是 public / private / default")
        with self._lock:
            job = self._full(job_id)
            if not job:
                raise LibraryError("记录不存在")
            if job.get("example"):
                raise LibraryError("内置示例总是对访客可见")
            if value == "default":
                job.pop("visibility", None)
            else:
                job["visibility"] = value
            self._save(job)
            return job.get("visibility", "")

    def bulk(self, ids: list[str], action: str, value=None) -> dict:
        done, failed = [], []
        patches = {"star": {"starred": True}, "unstar": {"starred": False}, "shelf": {"shelf": value or ""},
                   "add_tags": {"add_tags": value or []}, "remove_tags": {"remove_tags": value or []}}
        for jid in ids:
            try:
                if action == "delete":
                    ok = self.delete(jid)
                    (done if ok else failed).append(jid)
                elif action == "visibility":
                    self.set_visibility(jid, str(value or ""))
                    done.append(jid)
                elif action in patches:
                    self.update_library(jid, patches[action])
                    done.append(jid)
                else:
                    raise LibraryError(f"未知操作 {action}")
            except LibraryError:
                failed.append(jid)
        return {"done": done, "failed": failed}

    # ---------------------------------------------------------------- 导入 / 导出
    def export_items(self, ids: list[str]) -> list[tuple[dict, str | None]]:
        out = []
        for jid in ids:
            job = self.get(jid)
            if job:
                out.append((job, self.read_text(jid)))
        return out

    def export_zip(self, ids: list[str]) -> bytes:
        return export_zip(self.export_items(ids))

    def import_items(self, items: list[tuple[dict, str | None]], mode: str = "skip") -> dict:
        """mode：skip = 已存在则跳过；overwrite = 覆盖同 ID 记录；copy = 已存在时另存为新 ID 的副本。"""
        imported, skipped, errors, attached = [], [], [], []
        for job, text in items:
            try:
                job, t = validate_job(job, text)
                text = t if t is not None else text
            except LibraryError as exc:
                errors.append(str(exc))
                continue
            with self._lock:
                jid = job["id"]
                if not ID_RE.match(jid):
                    jid = job["id"] = new_id()
                exists = jid in self._index
                if exists and (jid in self._examples or (jid in self._live)):
                    if mode != "copy":
                        skipped.append({"id": jid, "title": job["document"].get("title"),
                                        "reason": "内置示例或正在运行的任务" if jid in self._examples else "任务正在运行"})
                        continue
                if exists and mode == "skip":
                    if text and not self.has_text(jid):
                        # 记录已在库中但缺原文（例如先导入了 Markdown）：只补全原文，不改动记录本身
                        self.save_text(jid, text)
                        attached.append({"id": jid, "title": summarize(self._full(jid) or job)["title"]})
                        continue
                    skipped.append({"id": jid, "title": job["document"].get("title"), "reason": "已存在（同一条记录）"})
                    continue
                if exists and mode == "copy":
                    jid = job["id"] = new_id()
                    lib = job.setdefault("library", {})
                    base = lib.get("title") or summarize(job)["title"]
                    lib["title"] = base if base.endswith("（副本）") else f"{base}（副本）"
                job["imported_at"] = now()
                self._cache.pop(jid, None)
                self._save(job)
                if text:
                    self.save_text(jid, text)
                imported.append({"id": jid, "title": summarize(job)["title"], "has_source": self.has_text(jid)})
        with self._lock:
            self._write_index()
        no_source = [x for x in imported if not x["has_source"]]
        return {"imported": imported, "skipped": skipped, "errors": errors, "attached": attached, "no_source": no_source}


store = JobStore()
