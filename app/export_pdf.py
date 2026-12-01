"""PDF 导出：服务端用无头 Chromium（Playwright）把前端生成的“静态报告 HTML”打印成 PDF。

- 安全：禁用 JavaScript、拦截一切网络请求（只允许 data: 内联资源）——报告里含有原文与模型输出，
  不能让它们触发任何外部访问；Mermaid 图在浏览器端已渲染为内联 SVG，无需脚本。
- 版式：A4、保留背景色、页眉文档标题、页脚页码、按标题层级生成 PDF 书签（新版 Chromium 支持）。
- 可选依赖：未安装 Playwright/Chromium 时 status() 返回 available=False，前端自动改用浏览器
  “打印 → 另存为 PDF”（内容与版式相同，由打印样式表保证）。
安装：.venv/bin/pip install playwright && .venv/bin/python -m playwright install --with-deps chromium
中文字体：sudo apt install -y fonts-noto-cjk（否则 PDF 中的中文会显示为方框）
"""
from __future__ import annotations

import html as html_lib
import os
import shutil
import subprocess
import threading
from pathlib import Path

from .config import settings

# 安装脚本（WITH_PDF=1）把 Chromium 装在“程序目录/.playwright”；命令行工具（app.check）没有 systemd 的环境变量，
# 这里统一指过去，保证服务与自检看到的是同一个 Chromium
_LOCAL_BROWSERS = Path(__file__).resolve().parent.parent / ".playwright"
if not os.environ.get("PLAYWRIGHT_BROWSERS_PATH") and _LOCAL_BROWSERS.is_dir():
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(_LOCAL_BROWSERS)

_lock = threading.Lock()
_status: dict | None = None


class PDFError(Exception):
    pass


def cjk_fonts() -> bool | None:
    """系统是否装有中文字体（fontconfig）。无法判断时返回 None。"""
    if not shutil.which("fc-list"):
        return None
    try:
        out = subprocess.run(["fc-list", ":lang=zh", "family"], capture_output=True, text=True, timeout=15,
                             stdin=subprocess.DEVNULL).stdout
        return bool(out.strip())
    except (OSError, subprocess.SubprocessError):
        return None


def reset() -> None:
    """清除检测缓存（网页设置里改了 PDF_ENGINE 后调用，下次按新配置重新检测）。"""
    global _status
    with _lock:
        _status = None


def status(refresh: bool = False) -> dict:
    """PDF 引擎可用性（结果缓存；首次检测约需 1 秒）。"""
    global _status
    if _status is not None and not refresh:
        return _status
    engine = settings.pdf_engine if settings.pdf_engine in ("auto", "browser", "playwright") else "auto"
    res = {"engine": "browser", "configured": engine, "available": False, "reason": "", "cjk_fonts": cjk_fonts()}
    if engine == "browser":
        res["reason"] = "PDF_ENGINE=browser：使用浏览器打印"
    else:
        try:
            from playwright.sync_api import sync_playwright  # noqa: F401

            with sync_playwright() as p:
                exe = p.chromium.executable_path
            if exe and os.path.exists(exe):
                res.update(engine="playwright", available=True, reason=f"Chromium：{exe}")
            else:
                res["reason"] = "已安装 Playwright 但缺少 Chromium：运行 .venv/bin/python -m playwright install --with-deps chromium"
        except ImportError:
            res["reason"] = "未安装 Playwright（可选）：.venv/bin/pip install playwright"
        except Exception as exc:  # noqa: BLE001
            res["reason"] = f"Playwright 不可用：{type(exc).__name__}: {str(exc)[:200]}"
    _status = res
    return res


def _footer(title: str) -> tuple[str, str]:
    t = html_lib.escape(title[:80])
    style = "font-size:8px;color:#888;width:100%;padding:0 14mm;font-family:'Noto Sans CJK SC',sans-serif;"
    header = f'<div style="{style}text-align:right;">{t}</div>'
    footer = (f'<div style="{style}text-align:center;">'
              '<span class="pageNumber"></span> / <span class="totalPages"></span></div>')
    return header, footer


def html_to_pdf(html: str, title: str = "") -> bytes:
    st = status()
    if not st["available"]:
        raise PDFError(st["reason"] or "服务端 PDF 引擎不可用")
    from playwright.sync_api import sync_playwright

    header, footer = _footer(title)
    with _lock, sync_playwright() as p:  # 同一时间只开一个 Chromium，避免小内存服务器被打满
        browser = p.chromium.launch()
        try:
            ctx = browser.new_context(java_script_enabled=False)
            page = ctx.new_page()
            page.route("**/*", lambda route: route.continue_() if route.request.url.startswith("data:")
                       else route.abort())
            page.set_content(html, wait_until="load", timeout=120_000)
            page.emulate_media(media="print")
            opts = dict(format="A4", print_background=True, display_header_footer=True,
                        header_template=header, footer_template=footer, prefer_css_page_size=True,
                        margin={"top": "16mm", "bottom": "16mm", "left": "14mm", "right": "14mm"})
            try:
                return page.pdf(**opts, outline=True, tagged=True)
            except TypeError:  # 旧版 Playwright 不支持书签 / 标签化 PDF
                return page.pdf(**opts)
        finally:
            browser.close()
