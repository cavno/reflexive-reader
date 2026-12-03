"""任务调度：限制同时运行的剖析任务数（MAX_CONCURRENT_JOBS），命令行后端（订阅 CLI 与 gemini-api）同一服务商串行。

多模型对比会一次提交多个任务；不加限制会同时打满 API 速率或订阅额度，反而让每个任务都变慢、
更容易触发 429。这里用一个全局信号量 + 每个 CLI 服务商一把锁，排队中的任务显示“排队中”。
"""
from __future__ import annotations

import threading

from .config import CLI_PROVIDERS, settings
from .ingest import Document
from .pipeline import run_job
from .store import store

_slots = threading.BoundedSemaphore(settings.max_concurrent_jobs)
_cli_locks: dict[str, threading.Lock] = {p: threading.Lock() for p in CLI_PROVIDERS}


def _worker(job_id: str, doc: Document, options: dict, resume: bool = False) -> None:
    provider = options.get("provider") or settings.provider
    lock = _cli_locks.get(provider)
    try:
        if lock:
            lock.acquire()
        with _slots:
            if store.is_cancelled(job_id):
                store.update(job_id, status="error", error="已暂停/取消（已保存断点，可随时点击“继续剖析”恢复）。",
                             stage="已暂停")
                return
            run_job(job_id, doc, options, resume=resume)
    finally:
        if lock:
            lock.release()


def submit(job_id: str, doc: Document, options: dict, *, resume: bool = False) -> None:
    store.update(job_id, stage="排队中（准备从断点继续）" if resume else "排队中（等待空闲槽位）")
    threading.Thread(target=_worker, args=(job_id, doc, options, resume), daemon=True).start()


def _job_rewrite_worker(job_id: str, provider: str, model: str, focus: str) -> None:
    from .rewrite import run_job_rewrite

    lock = _cli_locks.get(provider)
    try:
        if lock:
            lock.acquire()
        with _slots:
            run_job_rewrite(job_id, provider=provider, model=model, focus=focus)
    finally:
        if lock:
            lock.release()


def submit_job_rewrite(job_id: str, provider: str, *, model: str = "", focus: str = "") -> None:
    threading.Thread(target=_job_rewrite_worker, args=(job_id, provider, model, focus), daemon=True).start()


def _compare_rewrite_worker(cmp_key: str, job_ids: list[str], provider: str, model: str, focus: str) -> None:
    from .rewrite import run_compare_rewrite

    lock = _cli_locks.get(provider)
    try:
        if lock:
            lock.acquire()
        with _slots:
            run_compare_rewrite(cmp_key, job_ids, provider=provider, model=model, focus=focus)
    finally:
        if lock:
            lock.release()


def submit_compare_rewrite(cmp_key: str, job_ids: list[str], provider: str, model: str, *, focus: str = "") -> None:
    threading.Thread(
        target=_compare_rewrite_worker,
        args=(cmp_key, list(job_ids), provider, model, focus),
        daemon=True,
    ).start()
