"""FastAPI 入口。"""
from __future__ import annotations

import base64
import json
import re
import time
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from pydantic import BaseModel
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from .config import CLI_PROVIDERS, ROOT, _normalize_provider, settings
from . import auth, explore, export_pdf, health, runtime
from .export_docx import compare_to_docx, job_to_docx, rewrite_to_docx
from .ingest import Document, IngestError, parse_file, parse_pasted, parse_url
from .labels import LABELS
from .library import FORMAT_LABELS, LibraryError, doc_hash, markdown_data_block, parse_import
from .pipeline import framework_public, summarize_checkpoint
from .report_md import compare_to_markdown, compute_compare_findings, job_to_markdown
from .rewrite import (
    check_compare_rewrite_eligibility,
    check_rewrite_eligibility,
    resolve_rewrite_version,
    rewrite_export_payload,
    rewrite_to_markdown,
)
from .runner import submit, submit_compare_rewrite, submit_job_rewrite
from .store import store

app = FastAPI(title="五阶反身阅读器 Reflexive Reader")
STATIC = ROOT / "static"


@app.middleware("http")
async def access_control(request: Request, call_next):
    """访客 / 管理员权限（见 app/auth.py）：
    1) 写操作先检查是否来自本站页面，拒绝跨站提交；
    2) 识别角色（签名 Cookie → 管理员；未配置任何管理员时本机访问 → 管理员；其余 → 访客）；
    3) 访客只能访问白名单内的只读接口（PUBLIC_ACCESS=0 时只剩登录页），其余接口一律需要管理员——
       新增接口默认受保护，不会因为忘了加检查而对外开放。具体记录的可见性在各接口内再判断。"""
    if request.method in auth.UNSAFE_METHODS and not auth.same_origin(request):
        return JSONResponse({"detail": "拒绝跨站提交：请从本站页面操作。"}, status_code=403)
    ctx = auth.resolve(request)
    request.state.auth = ctx
    if ctx["role"] != "admin" and not auth.guest_allowed(request.method, request.url.path):
        msg = "需要管理员登录。" if settings.public_access else "本站未对访客开放，请先登录。"
        return JSONResponse({"detail": msg, "login": True}, status_code=401)
    response = await call_next(request)
    path = request.url.path
    if path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")  # 不同角色看到的内容不同，禁止缓存
    elif path in ("/", "/index.html") or path.startswith("/static/"):
        if path.startswith("/static/vendor/"):
            response.headers.setdefault("Cache-Control", "public, max-age=604800")
        else:
            # 走 ETag / Last-Modified 协商（未变返 304），避免更新后浏览器启发式缓存旧版 app.js / style.css
            response.headers.setdefault("Cache-Control", "no-cache")
    return response


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


# ---------------------------------------------------------------- 登录 / 会话
def _session_info(request: Request) -> dict:
    ctx = request.state.auth
    return {
        "role": ctx["role"], "user": ctx["user"], "via": ctx["via"],
        "public_access": settings.public_access,
        "public_source_text": settings.public_source_text,
        "can_view_source": auth.can_view_source(request),
        "admins_configured": auth.admins_configured(),
        "default_visibility": settings.default_visibility,
        "session_days": settings.session_days,
    }


@app.get("/api/session")
def session(request: Request) -> dict:
    return _session_info(request)


class LoginRequest(BaseModel):
    username: str = ""
    password: str = ""


@app.post("/api/login")
async def login(request: Request, req: LoginRequest) -> JSONResponse:
    ip = auth.client_ip(request)
    wait = auth.login_blocked(ip)
    if wait:
        return JSONResponse({"detail": f"登录失败次数过多，请 {max(1, round(wait / 60))} 分钟后再试。", "retry_after": wait},
                            status_code=429, headers={"Retry-After": str(wait)})
    if not auth.admins_configured():
        return JSONResponse({"detail": "尚未配置管理员账号：在服务器上设置 .env 的 APP_PASSWORD，"
                                       "或运行 python -m app.users add 名字（本机访问时无需登录）。"}, status_code=400)
    acc = await run_in_threadpool(auth.check_login, req.username, req.password)  # scrypt 约 0.1 秒，不阻塞事件循环
    if not acc:
        auth.login_failures.add(ip)
        left = settings.login_max_failures - auth.login_failures.count(ip, settings.login_lock_minutes * 60)
        tail = f"（再失败 {left} 次将暂停登录 {settings.login_lock_minutes} 分钟）" if 0 < left <= 2 else ""
        return JSONResponse({"detail": f"用户名或密码错误{tail}。"}, status_code=401)
    auth.login_failures.reset(ip)
    request.state.auth = {"role": "admin", "user": acc["name"], "via": "session"}
    resp = JSONResponse(_session_info(request))
    resp.set_cookie(auth.COOKIE, auth.make_token(acc), max_age=settings.session_days * 86400, path="/",
                    httponly=True, samesite="lax", secure=auth.cookie_secure(request))
    return resp


@app.post("/api/logout")
def logout(request: Request) -> JSONResponse:
    request.state.auth = auth.resolve_without_cookie(request)
    resp = JSONResponse(_session_info(request))
    resp.delete_cookie(auth.COOKIE, path="/", httponly=True, samesite="lax", secure=auth.cookie_secure(request))
    return resp


@app.get("/api/config")
def config(request: Request) -> dict:
    if not auth.is_admin(request):
        # 访客只需要显示用的标签：不暴露服务商配置、错误信息、数据目录与检测结果
        return {
            "guest": True,
            "providers": [{"id": p, "label": settings.label_for(p), "cli": p in CLI_PROVIDERS}
                          for p in settings.enabled_providers],
            "language": settings.output_language,
            "formats": FORMAT_LABELS,
            "default_max_rounds": settings.default_max_rounds,
            "strict_orders": settings.strict_orders,
            "health_statuses": health.taxonomy() + [{"id": k, **v} for k, v in health.UI_STATES.items()],
            "health": {},
        }
    providers = [settings.provider_info(p) for p in settings.enabled_providers]
    return {
        "provider": settings.provider,
        "provider_label": settings.provider_label,
        "model": settings.model,
        "api_mode": settings.openai_mode if settings.provider == "openai" else "",
        "cli": settings.is_cli,
        "llm_ready": any(p["ready"] for p in providers),
        "config_error": settings.config_error,
        "providers": providers,
        "default_max_rounds": settings.default_max_rounds,
        "language": settings.output_language,
        "max_upload_mb": settings.max_upload_mb,
        "data_dir": str(settings.data_dir),
        "migrated": store.migrated,
        "formats": FORMAT_LABELS,
        "strict_orders": settings.strict_orders,
        "max_concurrent_jobs": settings.max_concurrent_jobs,
        "health_statuses": health.taxonomy() + [{"id": k, **v} for k, v in health.UI_STATES.items()],
        "health": health.results(),
    }


def _pick_provider(provider: str) -> str:
    """校验前端选择的服务商：必须在 LLM_PROVIDERS（或自动识别）的可选列表里且已配置好。"""
    p = _normalize_provider(provider) or settings.provider
    if p not in settings.enabled_providers:
        raise HTTPException(400, f"服务商 {p} 未在服务端启用（见“设置”页或 .env 的 LLM_PROVIDERS）。")
    err = settings.config_error_for(p)
    if err:
        raise HTTPException(400, f"{err}，无法分析。请在 .env 中设置后重启。")
    return p


@app.get("/api/framework")
def framework() -> dict:
    return {"orders": framework_public(), "labels": LABELS}


@app.post("/api/analyze")
async def analyze(
    file: UploadFile | None = File(None),
    url: str = Form(""),
    text: str = Form(""),
    title: str = Form(""),
    max_rounds: int = Form(0),
    model: str = Form(""),
    provider: str = Form(""),
    language: str = Form(""),
    targets: str = Form(""),
    strict: str = Form(""),
) -> dict:
    """targets：可选，JSON 数组 [{"provider": "...", "model": "..."}, ...]，一次用多个模型剖析同一对象
    （每个模型一条独立记录，按原文指纹归为一组，可在“对比”视图中并排比较）。"""
    pairs = _parse_targets(targets, provider, model)
    try:
        if file is not None and file.filename:
            data = await file.read()
            if len(data) > settings.max_upload_mb * 1024 * 1024:
                raise HTTPException(413, f"文件超过 {settings.max_upload_mb} MB 上限。")
            doc = await run_in_threadpool(parse_file, data, file.filename)
        elif url.strip():
            doc = await run_in_threadpool(parse_url, url.strip())
        elif text.strip():
            raw_text = text.strip()
            if re.fullmatch(r"https?://\S+", raw_text, re.I):
                doc = await run_in_threadpool(parse_url, raw_text)
            else:
                doc = parse_pasted(text, title.strip() or None)
        else:
            raise HTTPException(400, "请上传文件、填写网址或粘贴文本。")
    except IngestError as exc:
        raise HTTPException(422, str(exc)) from exc
    if title.strip():
        doc.title = title.strip()

    ids = _start_jobs(doc, pairs, max_rounds=max_rounds, language=language, strict=strict)
    return {"job_id": ids[0], "job_ids": ids, "doc_hash": doc_hash(doc.text)}


def _parse_targets(targets: str, provider: str, model: str) -> list[tuple[str, str]]:
    raw: list = []
    if targets.strip():
        try:
            raw = json.loads(targets)
        except ValueError as exc:
            raise HTTPException(400, "targets 不是合法的 JSON。") from exc
    if not raw:
        raw = [{"provider": provider, "model": model}]
    pairs: list[tuple[str, str]] = []
    for t in raw[:12]:
        if not isinstance(t, dict):
            continue
        p = _pick_provider(str(t.get("provider") or ""))
        m = str(t.get("model") or "").strip() or settings.model_for(p)
        if (p, m) not in pairs:
            pairs.append((p, m))
    if not pairs:
        raise HTTPException(400, "没有可用的模型。")
    return pairs


def _strict_flag(strict) -> bool:
    if isinstance(strict, bool):
        return strict
    s = str(strict or "").strip().lower()
    return settings.strict_orders if not s else s not in ("0", "false", "no", "off")


def _start_jobs(doc: Document, pairs: list[tuple[str, str]], *, max_rounds: int = 0, language: str = "",
                strict="", rerun_of: str = "") -> list[str]:
    document = {
        "title": doc.title, "source": doc.source, "media_type": doc.media_type,
        "char_count": doc.char_count, "meta": doc.meta, "excerpt": doc.text[:1200],
        "doc_hash": doc_hash(doc.text),
    }
    ids = []
    for p, m in pairs:
        options = {
            "max_rounds": max_rounds or settings.default_max_rounds,
            "provider": p,
            "model": m,
            "language": (language or "").strip() or settings.output_language,
            "strict": _strict_flag(strict),
        }
        if rerun_of:
            options["rerun_of"] = rerun_of
        job = store.create(document, options, framework_public())
        store.save_text(job["id"], doc.text)
        meta_bits = [x for x in ((doc.meta or {}).get("platform"), (doc.meta or {}).get("duration_str"),
                                 (doc.meta or {}).get("extract_label"),
                                 "命中本地转写缓存" if (doc.meta or {}).get("cached") else "") if x]
        meta_note = f"（{' · '.join(meta_bits)}）" if meta_bits else ""
        store.event(job["id"], f"已解析《{doc.title}》：{doc.media_type}{meta_note}，{doc.char_count:,} 字符。"
                    f"模型：{settings.label_for(p)} {m}" + (f"（第 {len(ids) + 1}/{len(pairs)} 个对比模型）"
                                                         if len(pairs) > 1 else ""))
        submit(job["id"], doc, options)
        ids.append(job["id"])
    return ids


class RerunRequest(BaseModel):
    targets: list[dict]
    max_rounds: int = 0
    strict: bool | None = None


@app.post("/api/jobs/{job_id}/rerun")
def rerun_job(job_id: str, req: RerunRequest) -> dict:
    """用其他模型重新剖析同一份原文（复用已保存的原文，不必重新上传）。"""
    job = store.get(job_id)
    if not job:
        raise HTTPException(404, "记录不存在。")
    text = store.read_text(job_id)
    if not text:
        raise HTTPException(400, "这条记录没有保存原文（例如从不含原文的 Markdown / JSON 导入），无法重新剖析。"
                                 "请在报告页“用其他模型重新剖析”弹窗中上传原文件补全原文；或导入带原文的 JSON / 备份 ZIP。")
    d = job.get("document") or {}
    doc = Document(title=d.get("title") or job_id, source=d.get("source") or "", media_type=d.get("media_type") or "text",
                   text=text, meta=d.get("meta") or {})
    pairs = _parse_targets(json.dumps(req.targets), "", "")
    opts = job.get("options") or {}
    ids = _start_jobs(doc, pairs, max_rounds=req.max_rounds or int(opts.get("max_rounds") or 0),
                      language=opts.get("language") or "",
                      strict="" if req.strict is None else req.strict, rerun_of=job_id)
    return {"job_id": ids[0], "job_ids": ids, "doc_hash": doc_hash(text)}


class ResumeRequest(BaseModel):
    provider: str = ""
    model: str = ""
    max_rounds: int = 0


@app.post("/api/jobs/{job_id}/resume")
def resume_job(job_id: str, req: ResumeRequest | None = None) -> dict:
    """从上次中断的检查点继续剖析（复用已完成的分块摘要、阶次与反身轮次），可选切换其他模型接力。"""
    req = req or ResumeRequest()
    job = store.get(job_id)
    if not job:
        raise HTTPException(404, "记录不存在。")
    if job.get("example"):
        raise HTTPException(400, "内置示例不能继续执行。")
    if job.get("status") in ("queued", "running"):
        raise HTTPException(409, "任务已在运行或排队中。")
    if job.get("status") == "done" and job.get("synthesis"):
        raise HTTPException(400, "该任务已全部完成，无需继续。")

    text = store.read_text(job_id)
    if not text:
        raise HTTPException(400, "这条记录没有保存原文，无法从断点继续。请先在报告页补全原文。")

    opts = job.get("options") or {}
    old_p = str(opts.get("provider") or settings.provider)
    old_m = str(opts.get("model") or "")
    target_p_raw = (req.provider or "").strip() or old_p
    p = _pick_provider(target_p_raw)
    if (req.provider or "").strip() and not (req.model or "").strip():
        m = settings.model_for(p)
    else:
        m = (req.model or "").strip() or old_m or settings.model_for(p)

    switched = (p != old_p) or (m != old_m)
    if switched:
        ev_msg = (f"从断点继续剖析（切换模型接力：{settings.label_for(old_p)} {old_m or 'default'} → "
                  f"{settings.label_for(p)} {m or 'default'}）。")
    else:
        ev_msg = f"从断点继续剖析（{settings.label_for(p)} {m or 'default'}）。"

    resumed, err_msg, code = store.prepare_resume(
        job_id,
        provider=p,
        model=m,
        max_rounds=req.max_rounds,
        event_msg=ev_msg,
    )
    if not resumed:
        raise HTTPException(code, err_msg)

    d = resumed.get("document") or {}
    doc = Document(title=d.get("title") or job_id, source=d.get("source") or "",
                   media_type=d.get("media_type") or "text", text=text, meta=d.get("meta") or {})
    submit(job_id, doc, resumed.get("options") or {}, resume=True)
    return {"ok": True, "job_id": job_id, "provider": p, "model": m,
            "switched": switched, "resume_info": summarize_checkpoint(resumed)}


# ---------------------------------------------------------------- 模型状态
@app.get("/api/health")
def health_overview() -> dict:
    return health.overview()


class HealthCheck(BaseModel):
    provider: str
    model: str = ""


@app.post("/api/health/check")
def health_check(req: HealthCheck) -> dict:
    """真实调用一次该模型（极小的结构化输出任务），返回精确的状态标签。会消耗少量额度。"""
    p = _normalize_provider(req.provider)
    if p not in settings.enabled_providers:
        raise HTTPException(400, f"服务商 {p} 未在服务端启用（见 .env 的 LLM_PROVIDERS）。")
    return health.probe(p, req.model)


# ---------------------------------------------------------------- PDF 导出
@app.get("/api/export/pdf/status")
def pdf_status(request: Request, refresh: int = 0) -> dict:
    admin = auth.is_admin(request)
    st = dict(export_pdf.status(bool(refresh) and admin))  # 访客不能触发重新检测（要启动 Chromium）
    if not admin:
        if settings.guest_pdf_per_hour <= 0:
            st.update(available=False, reason="服务端排版只对管理员开放，将改用浏览器打印")
        elif st.get("available"):
            st.pop("reason", None)  # 不向访客暴露服务器上的 Chromium 路径
    return st


class PdfRequest(BaseModel):
    html: str
    filename: str = "report.pdf"
    title: str = ""


@app.post("/api/export/pdf")
def export_pdf_endpoint(request: Request, req: PdfRequest) -> Response:
    """把前端已生成的静态报告 HTML 排成 PDF（无头 Chromium，禁用脚本与网络）。不调用任何模型。
    访客按 IP 限流（GUEST_PDF_PER_HOUR）；超限时前端自动改用浏览器打印。"""
    if len(req.html) > 80 * 1024 * 1024:
        raise HTTPException(413, "报告过大（>80 MB），请取消“附带原文”后再导出。")
    if not auth.is_admin(request):
        limit = settings.guest_pdf_per_hour
        ok, wait = auth.guest_pdf.hit(auth.client_ip(request), limit, 3600) if limit > 0 else (False, 3600)
        if not ok:
            msg = (f"访客每小时最多用服务端排版 {limit} 次，请 {max(1, round(wait / 60))} 分钟后再试" if limit > 0
                   else "服务端排版只对管理员开放")
            return JSONResponse({"detail": msg, "retry_after": wait}, status_code=429, headers={"Retry-After": str(wait)})
    try:
        data = export_pdf.html_to_pdf(req.html, req.title)
    except export_pdf.PDFError as exc:
        raise HTTPException(501, str(exc)) from exc
    name = re.sub(r'[\\/:*?"<>|\r\n]+', "_", req.filename or "report.pdf")[:150]
    if not name.lower().endswith(".pdf"):
        name += ".pdf"
    from urllib.parse import quote
    return Response(data, media_type="application/pdf",
                    headers={"Content-Disposition": f"attachment; filename=\"report.pdf\"; filename*=UTF-8''{quote(name)}"})


def _safe_dl_name(title: str, suffix: str, fallback: str = "report") -> str:
    base = re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", (title or "").strip()).strip(" .")[:100] or fallback
    return f"{base}{suffix}"


def _disposition(filename: str, ascii_fallback: str) -> str:
    return f'attachment; filename="{ascii_fallback}"; filename*=UTF-8\'\'{quote(filename)}'


def _sanitize_rewrite_for_guest(rw: dict | None) -> dict | None:
    """访客只能看到已完成的改写结果，且不暴露内部错误详情与运行中状态（管理员生成新版本时仍保留旧已完成版本可见）。"""
    if not isinstance(rw, dict) or not isinstance(rw.get("result"), dict) or not rw["result"]:
        return None
    out = {k: v for k, v in rw.items() if k not in ("error", "error_kind", "error_detail") and not str(k).startswith("_")}
    if rw.get("status") != "done":
        pm = rw.get("_prev_meta") if isinstance(rw.get("_prev_meta"), dict) else {}
        for k in ("version", "finished_at", "provider", "model", "language", "focus", "source_models", "usage", "fidelity"):
            if k in pm:
                out[k] = pm[k]
        out["status"] = "done"
        out["stage"] = "深度改写已完成"
    return out


# ---------------------------------------------------------------- 读取记录（访客只能看到“已完成且访客可见”的记录）
def _guest_view(job: dict) -> dict:
    """访客看到的记录：去掉运行日志、错误详情、断点状态、管理员备注与可见性设置；原文不公开时连同摘录一并去掉。"""
    job = dict(job)
    for k in ("events", "error", "error_kind", "error_status", "error_detail", "checkpoint", "visibility"):
        job.pop(k, None)
    if isinstance(job.get("library"), dict):
        job["library"] = {k: v for k, v in job["library"].items() if k != "note"}
    if not settings.public_source_text and isinstance(job.get("document"), dict):
        job["document"] = {k: v for k, v in job["document"].items() if k != "excerpt"}
    if "rewrite" in job:
        san = _sanitize_rewrite_for_guest(job.get("rewrite"))
        if san is None:
            job.pop("rewrite", None)
        else:
            job["rewrite"] = san
    return job


def _job_for(request: Request, job_id: str, *, effective: bool = True) -> dict:
    """按当前角色取记录：管理员拿到完整记录，访客拿到精简后的记录；看不到时一律 404。
    effective=True 时管理员拿到的 visibility 是实际生效的值（网页显示用）；导出时保留记录上的原始设置。"""
    job = store.get(job_id)
    if not job:
        raise HTTPException(404, "任务不存在。")
    if auth.is_admin(request):
        if effective:
            job["visibility"] = auth.visibility_of(job)
        return job
    if not auth.guest_can_see(job):
        raise HTTPException(404, "任务不存在。")  # 不暴露“存在但不可见”
    return _guest_view(job)


def _source_for(request: Request, job_id: str) -> str | None:
    return store.read_text(job_id) if auth.can_view_source(request) else None


@app.get("/api/jobs")
def list_jobs(request: Request) -> list[dict]:
    items = store.list()
    if auth.is_admin(request):
        for x in items:
            x["visibility"] = auth.visibility_of(x)
        return items
    out = []
    for x in items:
        if auth.guest_can_see(x):
            x.pop("note", None)
            x.pop("visibility", None)
            out.append(x)
    return out


@app.get("/api/jobs/{job_id}")
def get_job(request: Request, job_id: str) -> dict:
    job = _job_for(request, job_id)
    if auth.is_admin(request):
        has_src = store.has_text(job_id)
        job["has_source"] = has_src  # 是否能“用其他模型重新剖析 / 从断点继续 / 深度改写”
        job["resume_info"] = summarize_checkpoint(job)
        job["rewrite_eligibility"] = check_rewrite_eligibility(job, has_source=has_src)
    return job


@app.post("/api/jobs/{job_id}/source")
async def attach_source(job_id: str, file: UploadFile | None = File(None), text: str = Form(""),
                        force: str = Form("")) -> dict:
    """为缺原文的记录补全原文（例如从不含原文的 Markdown 导入的记录），之后即可重新剖析。
    记录带有全文指纹时会校验上传内容是否为同一份原文；不一致时需 force=1 确认（记录将改按新原文归组）。"""
    job = store.get(job_id)
    if not job or job.get("example"):
        raise HTTPException(404, "记录不存在。")
    try:
        if file is not None and file.filename:
            data = await file.read()
            if len(data) > settings.max_upload_mb * 1024 * 1024:
                raise HTTPException(413, f"文件超过 {settings.max_upload_mb} MB 上限。")
            doc = await run_in_threadpool(parse_file, data, file.filename)
        elif text.strip():
            doc = parse_pasted(text, None)
        else:
            raise HTTPException(400, "请上传原文件或粘贴原文。")
    except IngestError as exc:
        raise HTTPException(422, str(exc)) from exc
    old = str((job.get("document") or {}).get("doc_hash") or "")
    new = doc_hash(doc.text)
    if old and not old.startswith("e:") and old != new and force not in ("1", "true", "yes"):
        return JSONResponse({"detail": "上传的内容与这条记录当初剖析的原文不一致（原文指纹不同）。"
                                       "确认仍要使用它吗？使用后该记录将按新原文归组，重新剖析的结果也基于新原文。",
                             "mismatch": True, "doc_hash": new}, status_code=409)
    await run_in_threadpool(store.save_text, job_id, doc.text)
    if old and old != new:
        store.event(job_id, f"已补全原文（与原指纹不同，改按新原文归组：{old} → {new}）。", "warn")
    else:
        store.event(job_id, f"已补全原文：{doc.char_count:,} 字符。")
    return {"ok": True, "doc_hash": new, "char_count": doc.char_count, "has_source": True}


@app.delete("/api/jobs/{job_id}")
def delete_job(job_id: str) -> dict:
    if not store.delete(job_id):
        raise HTTPException(400, "无法删除（不存在或为示例）。")
    return {"ok": True}


@app.post("/api/jobs/{job_id}/cancel")
def cancel_job(job_id: str) -> dict:
    store.cancel(job_id)
    return {"ok": True}


@app.get("/api/jobs/{job_id}/markdown")
def job_markdown(request: Request, job_id: str, embed: int = 1, text: int = 0) -> PlainTextResponse:
    job = _job_for(request, job_id, effective=False)
    md = job_to_markdown(job)
    if embed:  # 文末附加可重新导入的数据块（HTML 注释，Markdown 阅读器中不可见）
        # text=1：数据块附带原文（gzip 压缩），导入后可重新剖析；访客仅在 PUBLIC_SOURCE_TEXT=1 时附带
        md = md.rstrip() + "\n\n" + markdown_data_block(job, _source_for(request, job_id) if text else None)
    return PlainTextResponse(md, media_type="text/markdown; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{job_id}.md"'})


@app.get("/api/jobs/{job_id}/json")
def job_json(request: Request, job_id: str, text: int = 1) -> JSONResponse:
    job = _job_for(request, job_id, effective=False)
    job.pop("example", None)
    if text:  # 附带原文，重新导入后“原文”标签页仍可查看（访客仅在 PUBLIC_SOURCE_TEXT=1 时附带）
        src = _source_for(request, job_id)
        if src is not None:
            job["source_text"] = src
    return JSONResponse(job, headers={"Content-Disposition": f'attachment; filename="{job_id}.json"'})


_DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _decode_diagrams(raw: dict[str, str] | None) -> dict[str, bytes]:
    """校验并解码浏览器端随 Word 导出附带的 Mermaid 图表 PNG（最多 16 张，单张 ≤ 2.5 MB）。"""
    out: dict[str, bytes] = {}
    if not isinstance(raw, dict):
        return out
    for k, val in list(raw.items())[:16]:
        if not isinstance(val, str):
            continue
        s = val.strip()
        if s.startswith("data:image/png;base64,"):
            s = s.split(",", 1)[1]
        if not s or len(s) > 3_500_000:
            continue
        try:
            data = base64.b64decode(s, validate=True)
        except Exception:  # noqa: BLE001
            continue
        if len(data) <= 2_500_000 and data.startswith(b"\x89PNG\r\n\x1a\n"):
            out[str(k)[:64]] = data
    return out


class JobDocxRequest(BaseModel):
    rewrite: bool = True
    source: bool = False
    history: bool = False
    rounds: bool = True
    events: bool = False
    diagrams: dict[str, str] = {}


async def _render_job_docx_response(
    request: Request,
    job_id: str,
    *,
    include_rewrite: bool,
    include_source: bool,
    include_history: bool,
    include_rounds: bool,
    include_events: bool,
    diagrams: dict[str, bytes] | None = None,
) -> Response:
    job = _job_for(request, job_id, effective=False)
    src = _source_for(request, job_id) if include_source else None
    ev_flag = bool(include_events) and auth.is_admin(request)
    data = await run_in_threadpool(
        job_to_docx,
        job,
        include_rewrite=include_rewrite,
        include_history=include_history,
        include_rounds=include_rounds,
        include_events=ev_flag,
        source_text=src,
        diagrams=diagrams,
    )
    d = job.get("document") or {}
    o0 = ((job.get("orders") or {}).get("0") or {}).get("current") or {}
    title = str((job.get("library") or {}).get("title") or o0.get("title") or d.get("title") or job_id)
    fname = _safe_dl_name(title, "-五阶剖析.docx", "report")
    return Response(
        content=data,
        media_type=_DOCX_MIME,
        headers={"Content-Disposition": _disposition(fname, "report.docx")},
    )


@app.get("/api/jobs/{job_id}/docx")
async def job_docx_get(
    request: Request,
    job_id: str,
    rewrite: int = 1,
    source: int = 0,
    history: int = 0,
    rounds: int = 1,
    events: int = 0,
) -> Response:
    """将单篇五阶剖析报告精排导出为 Word (.docx)（纯本地程序排版，不调用模型、不消耗额度）。"""
    return await _render_job_docx_response(
        request,
        job_id,
        include_rewrite=bool(rewrite),
        include_source=bool(source),
        include_history=bool(history),
        include_rounds=bool(rounds),
        include_events=bool(events),
    )


@app.post("/api/jobs/{job_id}/docx")
async def job_docx_post(request: Request, job_id: str, req: JobDocxRequest | None = None) -> Response:
    """网页端导出 Word (.docx)（支持勾选导出版块及嵌入前端离屏渲染的高清 Mermaid 图表 PNG）。"""
    req = req or JobDocxRequest()
    return await _render_job_docx_response(
        request,
        job_id,
        include_rewrite=req.rewrite,
        include_source=req.source,
        include_history=req.history,
        include_rounds=req.rounds,
        include_events=req.events,
        diagrams=_decode_diagrams(req.diagrams),
    )


@app.get("/api/jobs/{job_id}/datablock")
def job_datablock(request: Request, job_id: str, text: int = 0) -> PlainTextResponse:
    """HTML 导出用：可重新导入的数据块（text=1 时附带原文；访客仅在 PUBLIC_SOURCE_TEXT=1 时附带）。"""
    job = _job_for(request, job_id, effective=False)
    return PlainTextResponse(markdown_data_block(job, _source_for(request, job_id) if text else None))


@app.get("/api/jobs/{job_id}/text")
def job_text(request: Request, job_id: str) -> PlainTextResponse:
    _job_for(request, job_id)  # 访客看不到的记录 → 404
    if not auth.can_view_source(request):
        raise HTTPException(403, "原文全文不对访客公开。")
    text = store.read_text(job_id)
    if text is None:
        raise HTTPException(404, "原文不存在。")
    return PlainTextResponse(text)


# ---------------------------------------------------------------- 论文深度反身改写（单模型）
class RewriteRequest(BaseModel):
    provider: str = ""
    model: str = ""
    focus: str = ""


class RewriteDocxRequest(BaseModel):
    version: int | None = None
    appendix: bool = True
    source: bool = False


def _resolve_rw_or_404(rw: dict | None, version: int | None, empty_msg: str) -> tuple[dict, int, int]:
    snap, ver_num, total = resolve_rewrite_version(rw, version=version)
    if not snap:
        if version is not None and total > 0:
            raise HTTPException(404, f"未找到改写版本 v{version}（当前共有 {total} 个版本）。")
        raise HTTPException(404, empty_msg)
    return snap, ver_num, total


def _rw_ver_suffix(ver: int, total: int, explicit: int | None) -> str:
    return f"-v{ver}" if (total > 1 or explicit is not None) else ""


def _job_orig_title(job: dict, job_id: str) -> str:
    d = job.get("document") or {}
    o0 = ((job.get("orders") or {}).get("0") or {}).get("current") or {}
    return str((job.get("library") or {}).get("title") or o0.get("title") or d.get("title") or job_id)


@app.post("/api/jobs/{job_id}/rewrite")
def start_job_rewrite(job_id: str, req: RewriteRequest | None = None) -> dict:
    """在剖析任务全部完成后，抓住五阶内核并以审计批判为硬约束深度重铸原文（默认沿用原剖析模型，也支持重新改写时切换执笔模型；书籍等自动拒绝）。"""
    req = req or RewriteRequest()
    job = store.get(job_id)
    if not job:
        raise HTTPException(404, "记录不存在。")
    elig = check_rewrite_eligibility(job, has_source=store.has_text(job_id))
    if not elig["eligible"]:
        raise HTTPException(400, elig["reason"] or "该记录不满足深度改写条件。")
    opts = job.get("options") or {}
    orig_provider = _normalize_provider(str(opts.get("provider") or "")) or settings.provider
    orig_model = str(opts.get("model") or "").strip() or settings.model_for(orig_provider)
    if (req.provider or "").strip():
        provider = _pick_provider(req.provider)
        model = (req.model or "").strip() or settings.model_for(provider)
    else:
        provider = orig_provider
        model = (req.model or "").strip() or orig_model
        cfg_err = settings.config_error_for(provider)
        if cfg_err:
            raise HTTPException(400, f"原剖析模型所属服务商未就绪：{cfg_err}")
    language = str(opts.get("language") or settings.output_language)
    rw, err_msg, code = store.prepare_job_rewrite(
        job_id, provider=provider, model=model, language=language, focus=(req.focus or "")[:1500],
    )
    if not rw:
        raise HTTPException(code, err_msg)
    submit_job_rewrite(job_id, provider, model=model, focus=(req.focus or "")[:1500])
    return {"ok": True, "job_id": job_id, "provider": provider, "model": model, "rewrite": rw}


@app.post("/api/jobs/{job_id}/rewrite/cancel")
def cancel_job_rewrite(job_id: str) -> dict:
    store.cancel_rewrite(f"job:{job_id}")
    return {"ok": True}


@app.delete("/api/jobs/{job_id}/rewrite")
def delete_job_rewrite(job_id: str, version: int | None = None) -> dict:
    """删除单条记录的指定改写版本（传 version=N）或清空全部改写版本（不传 version）。仅管理员可调用。"""
    res, err_msg, code = store.delete_job_rewrite(job_id, version=version)
    if res is None:
        raise HTTPException(code, err_msg)
    return {"ok": True, "job_id": job_id, **res}


@app.get("/api/jobs/{job_id}/rewrite/markdown")
def job_rewrite_markdown(request: Request, job_id: str, version: int | None = None) -> PlainTextResponse:
    """单独导出该记录的深度改写论文（干净 Markdown，支持指定历史版本，零模型调用）。"""
    job = _job_for(request, job_id, effective=False)
    rw = job.get("rewrite")
    snap, ver_num, total = _resolve_rw_or_404(rw, version, "该记录尚未生成已完成的深度改写稿。")
    orig_title = _job_orig_title(job, job_id)
    md = rewrite_to_markdown(rw, orig_title=orig_title, base_level=1, multi_model=False, version=ver_num)
    rw_title = str((snap.get("result") or {}).get("rewritten_title") or orig_title)
    vtag = _rw_ver_suffix(ver_num, total, version)
    fname = _safe_dl_name(rw_title, f"-深度改写{vtag}.md", "rewrite")
    return PlainTextResponse(md, media_type="text/markdown; charset=utf-8",
                             headers={"Content-Disposition": _disposition(fname, f"rewrite{vtag}.md")})


@app.get("/api/jobs/{job_id}/rewrite/json")
def job_rewrite_json(request: Request, job_id: str, version: int | None = None) -> Response:
    """单独导出该记录的结构化深度改写 JSON（支持指定历史版本，零模型调用）。"""
    job = _job_for(request, job_id, effective=False)
    rw = job.get("rewrite")
    orig_title = _job_orig_title(job, job_id)
    payload, ver_num, total = rewrite_export_payload(
        rw, version=version, orig_title=orig_title, multi_model=False, job_id=job_id,
    )
    if not payload:
        if version is not None and total > 0:
            raise HTTPException(404, f"未找到改写版本 v{version}（当前共有 {total} 个版本）。")
        raise HTTPException(404, "该记录尚未生成已完成的深度改写稿。")
    rw_title = str((payload.get("result") or {}).get("rewritten_title") or orig_title)
    vtag = _rw_ver_suffix(ver_num, total, version)
    fname = _safe_dl_name(rw_title, f"-深度改写{vtag}.json", "rewrite")
    return Response(
        content=json.dumps(payload, ensure_ascii=False, indent=2),
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": _disposition(fname, f"rewrite{vtag}.json")},
    )


async def _render_job_rewrite_docx_response(
    request: Request,
    job_id: str,
    *,
    version: int | None,
    include_appendix: bool,
    include_source: bool,
) -> Response:
    job = _job_for(request, job_id, effective=False)
    rw = job.get("rewrite")
    snap, ver_num, total = _resolve_rw_or_404(rw, version, "该记录尚未生成已完成的深度改写稿。")
    orig_title = _job_orig_title(job, job_id)
    src = _source_for(request, job_id) if include_source else None
    char_count = int((job.get("document") or {}).get("char_count") or 0)
    data = await run_in_threadpool(
        rewrite_to_docx,
        rw,
        orig_title=orig_title,
        multi_model=False,
        version=ver_num,
        include_appendix=include_appendix,
        source_text=src,
        source_char_count=char_count,
    )
    rw_title = str((snap.get("result") or {}).get("rewritten_title") or orig_title)
    vtag = _rw_ver_suffix(ver_num, total, version)
    fname = _safe_dl_name(rw_title, f"-深度改写{vtag}.docx", "rewrite")
    return Response(
        content=data,
        media_type=_DOCX_MIME,
        headers={"Content-Disposition": _disposition(fname, f"rewrite{vtag}.docx")},
    )


@app.get("/api/jobs/{job_id}/rewrite/docx")
async def job_rewrite_docx_get(
    request: Request,
    job_id: str,
    version: int | None = None,
    appendix: int = 1,
    source: int = 0,
) -> Response:
    """将单篇深度改写稿精排导出为 Word (.docx)（支持指定版本，纯本地程序排版，不消耗额度）。"""
    return await _render_job_rewrite_docx_response(
        request, job_id, version=version, include_appendix=bool(appendix), include_source=bool(source),
    )


@app.post("/api/jobs/{job_id}/rewrite/docx")
async def job_rewrite_docx_post(request: Request, job_id: str, req: RewriteDocxRequest | None = None) -> Response:
    """网页端导出单篇深度改写 Word (.docx)（支持指定版本与版块勾选项）。"""
    req = req or RewriteDocxRequest()
    return await _render_job_rewrite_docx_response(
        request, job_id, version=req.version, include_appendix=req.appendix, include_source=req.source,
    )


# ---------------------------------------------------------------- 多模型对比导出 & 跨模型辩证改写
def _parse_compare_ids(raw_ids: str | list[str]) -> list[str]:
    if isinstance(raw_ids, str):
        items = [x.strip() for x in raw_ids.split(",")]
    else:
        items = [str(x).strip() for x in (raw_ids or [])]
    out: list[str] = []
    for x in items:
        if x and x not in out:
            out.append(x)
    return out[:12]


def _load_compare_jobs(request: Request, raw_ids: str | list[str], *, effective: bool = False) -> list[dict]:
    ids = _parse_compare_ids(raw_ids)
    if not ids:
        raise HTTPException(400, "请指定要对比的记录 ID（ids）。")
    jobs = [_job_for(request, jid, effective=effective) for jid in ids]
    jobs.sort(key=lambda j: j.get("created_at") or 0)
    return jobs


def _compare_title(jobs: list[dict]) -> str:
    first = jobs[0] if jobs else {}
    d = first.get("document") or {}
    o0 = ((first.get("orders") or {}).get("0") or {}).get("current") or {}
    return str((first.get("library") or {}).get("title") or o0.get("title") or d.get("title") or "多模型对比")


def _compare_source(request: Request, jobs: list[dict]) -> str | None:
    if not auth.can_view_source(request):
        return None
    for j in jobs:
        t = store.read_text(j["id"])
        if t:
            return t
    return None


@app.get("/api/compare/markdown")
def compare_markdown(request: Request, ids: str = "", text: int = 0) -> PlainTextResponse:
    jobs = _load_compare_jobs(request, ids, effective=False)
    cmp_key = store.compare_key([j["id"] for j in jobs])
    cmp_rw = store.get_compare_rewrite(cmp_key)
    if not auth.is_admin(request):
        cmp_rw = _sanitize_rewrite_for_guest(cmp_rw)
    src = _compare_source(request, jobs) if text else None
    md = compare_to_markdown(jobs, compare_rewrite=cmp_rw, source_text=src)
    fname = _safe_dl_name(_compare_title(jobs), "-多模型对比.md", "compare")
    return PlainTextResponse(md, media_type="text/markdown; charset=utf-8",
                             headers={"Content-Disposition": _disposition(fname, "compare.md")})


@app.get("/api/compare/json")
def compare_json(request: Request, ids: str = "", text: int = 0) -> JSONResponse:
    jobs = _load_compare_jobs(request, ids, effective=False)
    clean_jobs = []
    for j in jobs:
        jc = dict(j)
        jc.pop("example", None)
        clean_jobs.append(jc)
    cmp_key = store.compare_key([j["id"] for j in jobs])
    cmp_rw = store.get_compare_rewrite(cmp_key)
    if not auth.is_admin(request):
        cmp_rw = _sanitize_rewrite_for_guest(cmp_rw)
    first_doc = jobs[0].get("document") or {}
    h0 = str(first_doc.get("doc_hash") or "")
    payload: dict = {
        "kind": "reflexive-reader-comparison",
        "version": 1,
        "exported_at": round(time.time(), 3),
        "title": _compare_title(jobs),
        "doc_hash": h0,
        "same_document": bool(h0) and all(str((j.get("document") or {}).get("doc_hash") or "") == h0 for j in jobs),
        "compare_key": cmp_key,
        "findings": compute_compare_findings(jobs),
        "jobs": clean_jobs,
    }
    if isinstance(cmp_rw, dict) and cmp_rw.get("status") == "done":
        payload["compare_rewrite"] = cmp_rw
    if text:
        src = _compare_source(request, jobs)
        if src is not None:
            payload["source_text"] = src
    fname = _safe_dl_name(_compare_title(jobs), "-多模型对比.json", "compare")
    return JSONResponse(payload, headers={"Content-Disposition": _disposition(fname, "compare.json")})


class CompareDocxRequest(BaseModel):
    ids: list[str]
    rewrite: bool = True
    details: bool = False
    source: bool = False
    diagrams: dict[str, str] = {}


async def _render_compare_docx_response(
    request: Request,
    raw_ids: str | list[str],
    *,
    include_rewrite: bool,
    include_details: bool,
    include_source: bool,
    diagrams: dict[str, bytes] | None = None,
) -> Response:
    jobs = _load_compare_jobs(request, raw_ids, effective=False)
    cmp_key = store.compare_key([j["id"] for j in jobs])
    cmp_rw = store.get_compare_rewrite(cmp_key)
    if not auth.is_admin(request):
        cmp_rw = _sanitize_rewrite_for_guest(cmp_rw)
    src = _compare_source(request, jobs) if include_source else None
    data = await run_in_threadpool(
        compare_to_docx,
        jobs,
        compare_rewrite=cmp_rw,
        include_rewrite=include_rewrite,
        include_details=include_details,
        source_text=src,
        diagrams=diagrams,
    )
    fname = _safe_dl_name(_compare_title(jobs), "-多模型对比.docx", "compare")
    return Response(
        content=data,
        media_type=_DOCX_MIME,
        headers={"Content-Disposition": _disposition(fname, "compare.docx")},
    )


@app.get("/api/compare/docx")
async def compare_docx_get(
    request: Request,
    ids: str = "",
    rewrite: int = 1,
    details: int = 0,
    source: int = 0,
) -> Response:
    """将多模型对比报告精排导出为 Word (.docx)（纯本地程序排版，不调用模型、不消耗额度）。"""
    return await _render_compare_docx_response(
        request,
        ids,
        include_rewrite=bool(rewrite),
        include_details=bool(details),
        include_source=bool(source),
    )


@app.post("/api/compare/docx")
async def compare_docx_post(request: Request, req: CompareDocxRequest) -> Response:
    """网页端导出多模型对比 Word (.docx)（支持勾选项与高清图表嵌入）。"""
    return await _render_compare_docx_response(
        request,
        req.ids,
        include_rewrite=req.rewrite,
        include_details=req.details,
        include_source=req.source,
        diagrams=_decode_diagrams(req.diagrams),
    )


@app.get("/api/compare/rewrite")
def get_compare_rewrite(request: Request, ids: str = "") -> dict:
    jobs = _load_compare_jobs(request, ids, effective=False)
    cmp_key = store.compare_key([j["id"] for j in jobs])
    has_src = any(store.has_text(j["id"]) for j in jobs)
    elig = check_compare_rewrite_eligibility(jobs, has_source=has_src)
    rw = store.get_compare_rewrite(cmp_key)
    if not auth.is_admin(request):
        rw = _sanitize_rewrite_for_guest(rw)
    return {"compare_key": cmp_key, "eligibility": elig, "rewrite": rw}


class CompareRewriteRequest(BaseModel):
    ids: list[str]
    provider: str = ""
    model: str = ""
    focus: str = ""


@app.post("/api/compare/rewrite")
def start_compare_rewrite(req: CompareRewriteRequest) -> dict:
    """结合当前多个对比模型的共识与分歧进行跨模型辩证深度改写（仅面向论文/文章类，书籍自动拒绝）。"""
    ids = _parse_compare_ids(req.ids)
    if len(ids) < 2:
        raise HTTPException(400, "跨模型深度改写至少需要 2 条对比记录。")
    jobs = []
    for jid in ids:
        j = store.get(jid)
        if not j:
            raise HTTPException(404, f"记录 {jid} 不存在。")
        jobs.append(j)
    jobs.sort(key=lambda j: j.get("created_at") or 0)
    has_src = any(store.has_text(j["id"]) for j in jobs)
    elig = check_compare_rewrite_eligibility(jobs, has_source=has_src)
    if not elig["eligible"]:
        raise HTTPException(400, elig["reason"] or "当前对比组不满足跨模型深度改写条件。")

    done_jobs = [j for j in jobs if j.get("status") == "done" and j.get("synthesis")]
    if (req.provider or "").strip():
        provider = _pick_provider(req.provider)
        model = (req.model or "").strip() or settings.model_for(provider)
    else:
        # 默认选用对比组内第一个已就绪的剖析模型
        picked = None
        for j in done_jobs:
            opts = j.get("options") or {}
            cand_p = _normalize_provider(str(opts.get("provider") or ""))
            if cand_p and not settings.config_error_for(cand_p):
                picked = (cand_p, str(opts.get("model") or "").strip() or settings.model_for(cand_p))
                break
        if picked:
            provider, model = picked
        else:
            provider = _pick_provider(settings.provider)
            model = settings.model_for(provider)

    cmp_key = store.compare_key([j["id"] for j in jobs])
    language = str((done_jobs[0].get("options") or {}).get("language") or settings.output_language)
    first_hash = str((jobs[0].get("document") or {}).get("doc_hash") or "")
    rw, err_msg, code = store.prepare_compare_rewrite(
        cmp_key,
        job_ids=[j["id"] for j in jobs],
        doc_hash_val=first_hash,
        title=_compare_title(jobs),
        provider=provider,
        model=model,
        language=language,
        focus=(req.focus or "")[:1500],
    )
    if not rw:
        raise HTTPException(code, err_msg)
    submit_compare_rewrite(cmp_key, [j["id"] for j in jobs], provider, model, focus=(req.focus or "")[:1500])
    return {"ok": True, "compare_key": cmp_key, "provider": provider, "model": model, "rewrite": rw}


class CompareCancelRequest(BaseModel):
    ids: list[str] = []
    compare_key: str = ""


@app.post("/api/compare/rewrite/cancel")
def cancel_compare_rewrite(req: CompareCancelRequest) -> dict:
    key = (req.compare_key or "").strip() or store.compare_key(_parse_compare_ids(req.ids))
    if not key:
        raise HTTPException(400, "缺少 compare_key 或 ids。")
    store.cancel_rewrite(f"cmp:{key}")
    return {"ok": True}


@app.delete("/api/compare/rewrite")
def delete_compare_rewrite(ids: str = "", compare_key: str = "", version: int | None = None) -> dict:
    """删除多模型对比的指定跨模型改写版本（传 version=N）或清空全部改写版本（不传 version）。仅管理员可调用。"""
    key = (compare_key or "").strip() or store.compare_key(_parse_compare_ids(ids))
    if not key:
        raise HTTPException(400, "缺少 compare_key 或 ids。")
    res, err_msg, code = store.delete_compare_rewrite(key, version=version)
    if res is None:
        raise HTTPException(code, err_msg)
    return {"ok": True, "compare_key": key, **res}


class CompareRewriteDocxRequest(BaseModel):
    ids: list[str]
    version: int | None = None
    appendix: bool = True
    source: bool = False


@app.get("/api/compare/rewrite/markdown")
def compare_rewrite_markdown(request: Request, ids: str = "", version: int | None = None) -> PlainTextResponse:
    """单独导出多模型对比的跨模型深度改写论文（干净 Markdown，支持指定历史版本，零模型调用）。"""
    jobs = _load_compare_jobs(request, ids, effective=False)
    cmp_key = store.compare_key([j["id"] for j in jobs])
    rw = store.get_compare_rewrite(cmp_key)
    if not auth.is_admin(request):
        rw = _sanitize_rewrite_for_guest(rw)
    snap, ver_num, total = _resolve_rw_or_404(rw, version, "该对比组尚未生成已完成的跨模型深度改写稿。")
    orig_title = _compare_title(jobs)
    md = rewrite_to_markdown(rw, orig_title=orig_title, base_level=1, multi_model=True, version=ver_num)
    rw_title = str((snap.get("result") or {}).get("rewritten_title") or orig_title)
    vtag = _rw_ver_suffix(ver_num, total, version)
    fname = _safe_dl_name(rw_title, f"-跨模型深度改写{vtag}.md", "compare-rewrite")
    return PlainTextResponse(md, media_type="text/markdown; charset=utf-8",
                             headers={"Content-Disposition": _disposition(fname, f"compare-rewrite{vtag}.md")})


@app.get("/api/compare/rewrite/json")
def compare_rewrite_json(request: Request, ids: str = "", version: int | None = None) -> Response:
    """单独导出多模型对比的跨模型深度改写结构化 JSON（支持指定历史版本，零模型调用）。"""
    jobs = _load_compare_jobs(request, ids, effective=False)
    cmp_key = store.compare_key([j["id"] for j in jobs])
    rw = store.get_compare_rewrite(cmp_key)
    if not auth.is_admin(request):
        rw = _sanitize_rewrite_for_guest(rw)
    orig_title = _compare_title(jobs)
    payload, ver_num, total = rewrite_export_payload(
        rw,
        version=version,
        orig_title=orig_title,
        multi_model=True,
        compare_key=cmp_key,
        job_ids=[j["id"] for j in jobs],
    )
    if not payload:
        if version is not None and total > 0:
            raise HTTPException(404, f"未找到改写版本 v{version}（当前共有 {total} 个版本）。")
        raise HTTPException(404, "该对比组尚未生成已完成的跨模型深度改写稿。")
    rw_title = str((payload.get("result") or {}).get("rewritten_title") or orig_title)
    vtag = _rw_ver_suffix(ver_num, total, version)
    fname = _safe_dl_name(rw_title, f"-跨模型深度改写{vtag}.json", "compare-rewrite")
    return Response(
        content=json.dumps(payload, ensure_ascii=False, indent=2),
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": _disposition(fname, f"compare-rewrite{vtag}.json")},
    )


async def _render_compare_rewrite_docx_response(
    request: Request,
    raw_ids: str | list[str],
    *,
    version: int | None,
    include_appendix: bool,
    include_source: bool,
) -> Response:
    jobs = _load_compare_jobs(request, raw_ids, effective=False)
    cmp_key = store.compare_key([j["id"] for j in jobs])
    rw = store.get_compare_rewrite(cmp_key)
    if not auth.is_admin(request):
        rw = _sanitize_rewrite_for_guest(rw)
    snap, ver_num, total = _resolve_rw_or_404(rw, version, "该对比组尚未生成已完成的跨模型深度改写稿。")
    orig_title = _compare_title(jobs)
    src = _compare_source(request, jobs) if include_source else None
    char_count = int((jobs[0].get("document") or {}).get("char_count") or 0) if jobs else 0
    data = await run_in_threadpool(
        rewrite_to_docx,
        rw,
        orig_title=orig_title,
        multi_model=True,
        version=ver_num,
        include_appendix=include_appendix,
        source_text=src,
        source_char_count=char_count,
    )
    rw_title = str((snap.get("result") or {}).get("rewritten_title") or orig_title)
    vtag = _rw_ver_suffix(ver_num, total, version)
    fname = _safe_dl_name(rw_title, f"-跨模型深度改写{vtag}.docx", "compare-rewrite")
    return Response(
        content=data,
        media_type=_DOCX_MIME,
        headers={"Content-Disposition": _disposition(fname, f"compare-rewrite{vtag}.docx")},
    )


@app.get("/api/compare/rewrite/docx")
async def compare_rewrite_docx_get(
    request: Request,
    ids: str = "",
    version: int | None = None,
    appendix: int = 1,
    source: int = 0,
) -> Response:
    """将跨模型辩证深度改写稿精排导出为 Word (.docx)（支持指定版本，纯本地程序排版，不消耗额度）。"""
    return await _render_compare_rewrite_docx_response(
        request, ids, version=version, include_appendix=bool(appendix), include_source=bool(source),
    )


@app.post("/api/compare/rewrite/docx")
async def compare_rewrite_docx_post(request: Request, req: CompareRewriteDocxRequest) -> Response:
    """网页端导出跨模型辩证深度改写 Word (.docx)（支持指定版本与版块勾选项）。"""
    return await _render_compare_rewrite_docx_response(
        request, req.ids, version=req.version, include_appendix=req.appendix, include_source=req.source,
    )


# ---------------------------------------------------------------- 资料库
class LibraryPatch(BaseModel):
    title: str | None = None
    shelf: str | None = None
    tags: list[str] | str | None = None
    starred: bool | None = None
    note: str | None = None
    visibility: str | None = None  # public = 访客可见；private = 仅管理员可见；default = 跟随 DEFAULT_VISIBILITY


@app.patch("/api/jobs/{job_id}/library")
def patch_library(job_id: str, patch: LibraryPatch) -> dict:
    fields = patch.model_dump(exclude_none=True)
    vis = fields.pop("visibility", None)
    try:
        if vis is not None:
            store.set_visibility(job_id, vis)
        lib = store.update_library(job_id, fields) if fields or vis is None else (store.get(job_id) or {}).get("library")
    except LibraryError as exc:
        raise HTTPException(400, str(exc)) from exc
    job = store.get(job_id) or {}
    return {"ok": True, "library": lib or {}, "visibility": auth.visibility_of(job)}


class BulkRequest(BaseModel):
    ids: list[str]
    action: str  # star / unstar / shelf / add_tags / remove_tags / visibility（value=public/private/default）/ delete
    value: str | list[str] | None = None


@app.post("/api/library/bulk")
def library_bulk(req: BulkRequest) -> dict:
    return store.bulk(req.ids, req.action, req.value)


class ExportRequest(BaseModel):
    ids: list[str] = []


def _zip_response(ids: list[str]) -> Response:
    data = store.export_zip(ids)
    name = f"reflexive-library-{time.strftime('%Y%m%d-%H%M')}-{len(ids)}.zip"
    return Response(data, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.get("/api/library/export")
def library_export_all() -> Response:
    """备份全部记录（不含内置示例）。"""
    return _zip_response([x["id"] for x in store.list() if not x["example"]])


@app.post("/api/library/export")
def library_export(req: ExportRequest) -> Response:
    ids = [i for i in req.ids if store.exists(i)] or [x["id"] for x in store.list() if not x["example"]]
    return _zip_response(ids)


@app.post("/api/library/import")
async def library_import(files: list[UploadFile] = File(...), mode: str = Form("skip")) -> dict:
    if mode not in ("skip", "overwrite", "copy"):
        raise HTTPException(400, "mode 只能是 skip / overwrite / copy。")
    limit = max(settings.max_upload_mb, settings.max_import_mb) * 1024 * 1024
    items, errors = [], []
    for f in files:
        data = await f.read()
        if len(data) > limit:
            errors.append(f"{f.filename}：超过 {limit // 1024 // 1024} MB 上限（可调大 .env 中的 MAX_IMPORT_MB）")
            continue
        try:
            got, errs = await run_in_threadpool(parse_import, f.filename or "upload", data)
            items += got
            errors += errs
        except LibraryError as exc:
            errors.append(str(exc))
    result = await run_in_threadpool(store.import_items, items, mode)
    result["errors"] = errors + result["errors"]
    return result


# ---------------------------------------------------------------- 探索：书单 / 论文热榜（仅管理员：不在访客白名单内）
@app.get("/api/explore/sources")
def explore_sources() -> dict:
    return {"sources": explore.list_sources(), "cache_minutes": settings.explore_cache_minutes}


@app.get("/api/explore/{source}")
async def explore_list(source: str, option: str = "", refresh: bool = False) -> dict:
    if source not in explore.SOURCES:
        raise HTTPException(404, f"未知的探索来源：{source}")
    try:
        return await run_in_threadpool(explore.get_list, source, option, refresh)
    except explore.ExploreError as exc:
        raise HTTPException(502, str(exc)) from None


# ---------------------------------------------------------------- 网页设置（仅管理员；/api/admin/* 不在访客白名单内）
def _readonly_settings() -> dict:
    """只读或脱敏展示项。API 密钥只显示“已设置 / 未设置”，绝不返回明文。"""
    keys = {
        "ANTHROPIC_API_KEY": settings.anthropic_api_key,
        "OPENAI_API_KEY": settings.openai_api_key,
        "GEMINI_API_KEY": settings.gemini_api_key,
        "OPENROUTER_API_KEY": settings.openrouter_api_key,
        "ASR_API_KEY": settings.asr_api_key,
        "NYT_API_KEY": settings.nyt_api_key,
        "OPENALEX_API_KEY": settings.openalex_api_key,
        "SEMANTIC_SCHOLAR_API_KEY": settings.semantic_scholar_api_key,
    }
    clis = []
    for p in CLI_PROVIDERS:
        clis.append({"provider": p, "label": settings.label_for(p),
                     "path": getattr(settings, f"{p}_path", ""), "args": bool(getattr(settings, f"{p}_args", "")),
                     "resolved": settings.cli_resolved_for(p), "error": settings.config_error_for(p)})
    return {
        "api_keys": [{"key": k, "set": bool(v)} for k, v in keys.items()],
        "base_urls": {
            "ANTHROPIC_BASE_URL": settings.anthropic_base_url,
            "OPENAI_BASE_URL": settings.openai_base_url,
            "GEMINI_BASE_URL": settings.gemini_base_url,
            "OPENROUTER_BASE_URL": settings.openrouter_base_url,
            **({"ASR_API_URL": settings.asr_api_url} if settings.asr_api_url else {}),
        },
        "openai_api_mode": settings.openai_api_mode,
        "clis": clis,
        "cli_keep_api_keys": settings.cli_keep_api_keys,
        "data_dir": str(settings.data_dir),
        "max_concurrent_jobs": settings.max_concurrent_jobs,
        "max_upload_mb": settings.max_upload_mb,
        "max_import_mb": settings.max_import_mb,
        "admins": auth.admin_names(),
        "secret_key": ".env" if settings.secret_key else "自动生成（数据目录/secret.key）",
        "cookie_secure": settings.cookie_secure,
        "trusted_proxies": settings.trusted_proxies,
        "sources": store.sources_info(),
    }


def _settings_payload() -> dict:
    return {
        **runtime.describe(settings),
        "readonly": _readonly_settings(),
        "secrets": runtime.describe_secrets(settings),
        "media_cookies": runtime.describe_media_cookies(settings),
    }


@app.get("/api/admin/settings")
def admin_settings() -> dict:
    return _settings_payload()


class SettingsUpdate(BaseModel):
    values: dict = {}


@app.put("/api/admin/settings")
def admin_settings_update(request: Request, req: SettingsUpdate) -> dict:
    user = request.state.auth.get("user") or "local"
    try:
        changed = runtime.update(settings, req.values, user)
    except runtime.SettingsError as exc:
        raise HTTPException(400, str(exc)) from None
    if "PDF_ENGINE" in changed:
        export_pdf.reset()
    if changed:
        print(f"[settings] {user} 修改了：{', '.join(changed)}", flush=True)
    return {**_settings_payload(), "changed": changed}


class SecretKeyUpdate(BaseModel):
    api_key: str | None = None
    verify: bool = True


class MediaCookiesUpdate(BaseModel):
    cookies_text: str | None = None
    domain_hint: str = ""
    merge: bool = True


async def _handle_secret_key_update(request: Request, raw_key: str, req: SecretKeyUpdate) -> dict:
    from .media import verify_api_key

    norm = re.sub(r"[^A-Za-z0-9]+", "_", str(raw_key or "").strip()).strip("_").upper()
    if norm not in runtime.SECRET_KEYS:
        raise HTTPException(400, f"{raw_key} 不支持在网页弹窗修改（仅支持：{', '.join(runtime.SECRET_KEYS)}）。")
    user = request.state.auth.get("user") or "local"
    try:
        sec = runtime.update_secret(settings, norm, req.api_key, user)
    except runtime.SettingsError as exc:
        raise HTTPException(400, str(exc)) from None

    action = "更新了" if (req.api_key and req.api_key.strip()) else "清除了网页覆盖的"
    print(f"[secrets] {user} {action} {norm}（当前状态：{'已设置' if sec['set'] else '未设置'}，来源：{sec['source']}）", flush=True)

    verification = None
    if req.api_key and req.api_key.strip() and req.verify:
        attr = runtime.SECRET_KEYS[norm]
        verification = await run_in_threadpool(verify_api_key, norm, getattr(settings, attr, ""))

    return {**_settings_payload(), "secret": sec, "verification": verification}


@app.put("/api/admin/secrets/media-cookies")
def admin_update_media_cookies(request: Request, req: MediaCookiesUpdate) -> dict:
    """管理员弹窗保存或清除媒体站点 Cookies（固定写入 <DATA_DIR>/media-cookies.txt，0600，立即生效、永不回传明文）。"""
    user = request.state.auth.get("user") or "local"
    try:
        mc = runtime.update_media_cookies(
            settings,
            req.cookies_text,
            domain_hint=req.domain_hint,
            merge=req.merge,
            user=user,
        )
    except runtime.SettingsError as exc:
        raise HTTPException(400, str(exc)) from None

    action = "更新了" if (req.cookies_text and req.cookies_text.strip()) else "清除了网页"
    dom_str = ", ".join(mc.get("domains") or []) or "无"
    print(f"[secrets] {user} {action}媒体站点 Cookies（来源：{mc['source']}，站点：{dom_str}，条数：{mc['count']}）", flush=True)
    return {**_settings_payload(), "media_cookies": mc}


@app.put("/api/admin/secrets/gemini-api-key")
async def admin_update_gemini_api_key(request: Request, req: SecretKeyUpdate) -> dict:
    """兼容路径：管理员弹窗配置/清除 GEMINI_API_KEY。"""
    return await _handle_secret_key_update(request, "GEMINI_API_KEY", req)


@app.put("/api/admin/secrets/{secret_key}")
async def admin_update_secret_key(request: Request, secret_key: str, req: SecretKeyUpdate) -> dict:
    """管理员弹窗配置/清除允许热更新的只写 API 密钥（写入 <DATA_DIR>/secrets.json，0600，立即生效、无需重启，永不回传明文）。"""
    return await _handle_secret_key_update(request, secret_key, req)


app.mount("/static", StaticFiles(directory=Path(STATIC)), name="static")
