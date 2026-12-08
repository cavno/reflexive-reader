"""多媒体（视频 / 音频 / 播客 / 字幕）网址与文件统一提取引擎。

分级提取策略（兼顾低内存服务器、零额外费用优先、数据中心 IP 抗风控）：
1. 真实元数据优先：YouTube oEmbed / B站 view API / 小宇宙 __NEXT_DATA__ / Apple Podcasts iTunes Lookup
   + RSS / OpenGraph & JSON-LD / yt-dlp，绝不用网页空壳（如 “- YouTube” + 页脚版权）充数。
2. 第一层（零额度、秒级）：提取原站人工/自动字幕（JSON3 / VTT / SRT / XML / B站 CC）、
   播客原生文字稿（Podcasting 2.0 `<podcast:transcript>`）、HTML `<track>` / JSON-LD `transcript`。
3. 第二层（云端多模态 / 语音转写，不占本地 GPU 与大内存）：
   - YouTube 网址：优先走官方 Gemini API 原生 YouTube `file_data.file_uri`（直连 REST 或 `gemini-api` CLI
     Interactions API），由 Google 服务端直读视频，彻底绕开云服务器数据中心 IP 的登录验证墙；
     超长访谈（>55 分钟或触及输出上限）自动分段续写并无缝拼接。
   - 播客 / B站 / Vimeo / TED / 直链音视频 / 本地上传音视频：受控流式下载音轨到临时文件
     （上限 `MEDIA_MAX_DOWNLOAD_MB`），优先走 Gemini Files API / 内联音频或 `gemini-api transcribe`
     转写（支持长达 9.5 小时音频 + 说话人区分 + 时间戳），未配置 Gemini 时回退 OpenAI 兼容
     `/v1/audio/transcriptions` 接口（Whisper / Groq / SiliconFlow 等）。
4. 本地按规范化网址哈希持久化缓存转写正文（`<DATA_DIR>/_cache/media_<hash>.json`），
   多模型对比或重复剖析同一视频/播客时秒级命中、零重复转写成本。
5. 空壳 / 反爬 / 页脚残片兜底拦截：绝不静默把 YouTube 页脚、登录墙、JS 占位页送入五阶剖析。
"""
from __future__ import annotations

import base64
import hashlib
import html as html_lib
import http.cookiejar
import json
import mimetypes
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urljoin, urlparse
from xml.etree import ElementTree as ET

import httpx
from bs4 import BeautifulSoup

from .config import settings
from .ingest import Document, IngestError, _clean, _decode, _html_to_text

_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

AUDIO_EXTS = frozenset({".mp3", ".m4a", ".wav", ".ogg", ".oga", ".opus", ".flac", ".aac", ".aiff", ".wma"})
VIDEO_EXTS = frozenset({".mp4", ".webm", ".mov", ".mkv", ".m4v", ".avi", ".flv", ".3gp"})
SUBTITLE_EXTS = frozenset({".srt", ".vtt"})
MEDIA_EXTS = AUDIO_EXTS | VIDEO_EXTS

_EXT_MIME: dict[str, str] = {
    ".mp3": "audio/mp3",
    ".m4a": "audio/mp4",
    ".aac": "audio/aac",
    ".wav": "audio/wav",
    ".ogg": "audio/ogg",
    ".oga": "audio/ogg",
    ".opus": "audio/ogg",
    ".flac": "audio/flac",
    ".aiff": "audio/aiff",
    ".wma": "audio/x-ms-wma",
    ".mp4": "video/mp4",
    ".m4v": "video/mp4",
    ".webm": "video/webm",
    ".mov": "video/quicktime",
    ".mkv": "video/x-matroska",
    ".avi": "video/avi",
    ".flv": "video/x-flv",
    ".3gp": "video/3gpp",
}

_KNOWN_MEDIA_HOSTS = frozenset({
    "vimeo.com", "player.vimeo.com",
    "soundcloud.com", "m.soundcloud.com",
    "twitch.tv", "www.twitch.tv", "clips.twitch.tv",
    "dailymotion.com", "www.dailymotion.com", "dai.ly",
    "nicovideo.jp", "www.nicovideo.jp", "nico.ms",
    "rumble.com", "odysee.com", "loom.com", "www.loom.com",
    "overcast.fm", "pca.st", "pocketcasts.com", "play.pocketcasts.com",
    "ximalaya.com", "www.ximalaya.com", "m.ximalaya.com",
    "acfun.cn", "www.acfun.cn",
    "lizhi.fm", "www.lizhi.fm",
    "buzzsprout.com", "www.buzzsprout.com",
    "transistor.fm", "simplecast.com", "captivate.fm",
    "podcasters.spotify.com", "anchor.fm",
    "v.qq.com", "v.youku.com", "www.iqiyi.com",
    "www.douyin.com", "v.douyin.com", "www.tiktok.com", "vm.tiktok.com",
})

_EXTRACT_LABELS = {
    "subtitles": "原站字幕提取",
    "auto_subtitles": "原站自动字幕提取",
    "bilibili_cc": "B站 CC 字幕提取",
    "podcast_transcript": "播客原生文字稿",
    "html_transcript": "网页结构化文字稿",
    "html_track": "网页嵌入式字幕轨道",
    "subtitle_file": "字幕文件解析",
    "gemini_youtube": "Gemini 原生视频理解转写",
    "gemini_cli_youtube": "Gemini API CLI 原生视频转写",
    "gemini_media": "Gemini 多模态音视频转写",
    "gemini_cli_media": "Gemini API CLI 音视频转写",
    "openai_asr": "OpenAI 兼容语音转写（ASR）",
}

_CACHE_VERSION = 1
_INLINE_MAX_BYTES = 14 * 1024 * 1024  # 14 MiB 内联阈值（留足 base64 开销余量）
_OPENAI_ASR_MAX_BYTES = 24 * 1024 * 1024
_YOUTUBE_LONG_SEC = 3300  # 55 分钟以上主动分段转写，避免单次输出截断
_YOUTUBE_SEG_SEC = 2400   # 每段 40 分钟
_YOUTUBE_OVERLAP_SEC = 15

_TRANSCRIBE_PROMPT_VIDEO = (
    "You are an ultra-accurate verbatim transcription engine for deep intellectual analysis.\n"
    "Produce a COMPLETE, FAITHFUL, VERBATIM transcript of ALL spoken content in this video "
    "in its ORIGINAL spoken language (do NOT translate and do NOT summarize).\n"
    "Rules:\n"
    "1. Preserve every argument, nuance, counter-question, example, name, book/film title, and digression.\n"
    "2. Mark timestamps regularly at speaker changes or paragraph breaks as [MM:SS] or [HH:MM:SS].\n"
    "3. Distinguish speakers clearly whenever there are multiple speakers (e.g., `Host:`, `Guest 1:`, `Guest 2:` "
    "or their real names if introduced in the video/title).\n"
    "4. If important slides, titles, quotes, or diagrams appear on screen that are NOT spoken aloud, briefly add "
    "[On-screen: ...] inline.\n"
    "5. Output ONLY the clean transcript text with timestamps and speaker labels — no preamble, no closing summary."
)

_TRANSCRIBE_PROMPT_AUDIO = (
    "You are an ultra-accurate verbatim transcription engine for deep intellectual analysis.\n"
    "Produce a COMPLETE, FAITHFUL, VERBATIM transcript of ALL spoken content in this audio recording "
    "in its ORIGINAL spoken language (do NOT translate and do NOT summarize).\n"
    "Rules:\n"
    "1. Preserve every argument, nuance, question, example, name, and digression completely.\n"
    "2. Mark timestamps regularly at speaker changes or paragraph breaks as [MM:SS] or [HH:MM:SS].\n"
    "3. Distinguish speakers clearly (e.g., `Host:`, `Guest:`, or their real names if introduced).\n"
    "4. Output ONLY the clean transcript text with timestamps and speaker labels — no preamble, no closing summary."
)


# ---------------------------------------------------------------- 通用格式化与时间辅助
def format_duration(sec: float | int | None) -> str:
    if not sec or sec <= 0:
        return ""
    total = int(round(float(sec)))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def parse_timestamp_param(val: str | None) -> int | None:
    """解析 YouTube t= 参数（如 2926s / 2926 / 48m46s / 1h2m3s）。"""
    if not val:
        return None
    s = str(val).strip().lower()
    if s.isdigit():
        return int(s)
    m = re.fullmatch(r"(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s?)?", s)
    if m and any(m.groups()):
        h = int(m.group(1) or 0)
        mi = int(m.group(2) or 0)
        se = int(m.group(3) or 0)
        return h * 3600 + mi * 60 + se
    return None


def parse_iso8601_duration(val: str | None) -> int | None:
    """解析 ISO 8601 时长（如 PT1H18M42S）或 HH:MM:SS / 纯秒数。"""
    if not val:
        return None
    s = str(val).strip()
    if s.isdigit():
        return int(s)
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?", s, re.I)
    if m and any(m.groups()):
        d = int(m.group(1) or 0)
        h = int(m.group(2) or 0)
        mi = int(m.group(3) or 0)
        se = int(float(m.group(4) or 0))
        return d * 86400 + h * 3600 + mi * 60 + se
    parts = s.split(":")
    if 2 <= len(parts) <= 3 and all(p.strip().isdigit() for p in parts):
        nums = [int(p.strip()) for p in parts]
        if len(nums) == 2:
            return nums[0] * 60 + nums[1]
        return nums[0] * 3600 + nums[1] * 60 + nums[2]
    return None


def _last_timestamp_seconds(text: str) -> int | None:
    """从转写文本末尾提取最后一个 [HH:MM:SS] 或 [MM:SS] 时间戳（秒）。"""
    matches = re.findall(r"\[(\d{1,2}):(\d{2})(?::(\d{2}))?\]", text or "")
    if not matches:
        return None
    a, b, c = matches[-1]
    if c:
        return int(a) * 3600 + int(b) * 60 + int(c)
    return int(a) * 60 + int(b)


def _dedupe_transcript_overlap(prev: str, nxt: str) -> str:
    """拼接相邻分段转写时去掉边界处重复的 1-3 行。"""
    p_lines = [ln.rstrip() for ln in (prev or "").splitlines() if ln.strip()]
    n_lines = [ln.rstrip() for ln in (nxt or "").splitlines() if ln.strip()]
    if not p_lines or not n_lines:
        return "\n\n".join(x for x in (prev.strip(), nxt.strip()) if x)
    tail = {re.sub(r"^\[[\d:]+\]\s*", "", ln).strip().lower() for ln in p_lines[-6:]}
    cut = 0
    for idx, ln in enumerate(n_lines[:6]):
        norm = re.sub(r"^\[[\d:]+\]\s*", "", ln).strip().lower()
        if norm and norm in tail:
            cut = idx + 1
        elif cut:
            break
    merged_next = "\n".join(n_lines[cut:]).strip()
    if not merged_next:
        return prev.strip()
    return f"{prev.strip()}\n\n{merged_next}"


def _guess_mime(path_or_name: str, fallback: str = "audio/mp3") -> str:
    ext = Path(urlparse(path_or_name).path if "://" in path_or_name else path_or_name).suffix.lower()
    if ext in _EXT_MIME:
        return _EXT_MIME[ext]
    mt, _ = mimetypes.guess_type(path_or_name)
    return mt or fallback


def _is_generic_shell_title(title: str | None) -> bool:
    t = re.sub(r"\s+", " ", str(title or "")).strip().lower()
    return t in ("", "-", "- youtube", "youtube", "bilibili", "哔哩哔哩", "loading...", "just a moment...")


def _media_headers(extra: dict[str, str] | None = None) -> dict[str, str]:
    h = {
        "User-Agent": _UA,
        "Accept-Language": "zh-CN,zh;q=0.9,en-US;q=0.8,en;q=0.7",
    }
    if extra:
        h.update(extra)
    return h


# ---------------------------------------------------------------- URL 分类器
_YT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
_BILI_BV_RE = re.compile(r"(BV[0-9A-Za-z]{10})", re.I)
_BILI_AV_RE = re.compile(r"/video/av(\d+)", re.I)


def extract_youtube_id(url: str) -> str | None:
    p = urlparse(url)
    host = (p.hostname or "").lower().removeprefix("www.")
    if host == "youtu.be":
        vid = p.path.strip("/").split("/")[0]
        return vid if _YT_ID_RE.match(vid) else None
    if host in ("youtube.com", "m.youtube.com", "music.youtube.com", "youtube-nocookie.com"):
        qs = parse_qs(p.query)
        if "v" in qs and qs["v"] and _YT_ID_RE.match(qs["v"][0]):
            return qs["v"][0]
        parts = [x for x in p.path.split("/") if x]
        if len(parts) >= 2 and parts[0] in ("shorts", "live", "embed", "v") and _YT_ID_RE.match(parts[1]):
            return parts[1]
    return None


def classify_media_url(url: str) -> dict[str, Any] | None:
    """识别已知视频/音频/播客/字幕直链 URL；普通文章网页返回 None。"""
    p = urlparse(url)
    host = (p.hostname or "").lower()
    bare_host = host.removeprefix("www.")
    path = p.path or ""
    path_lower = path.lower()
    qs = parse_qs(p.query)

    # 1. YouTube
    yt_id = extract_youtube_id(url)
    if yt_id:
        start_sec = parse_timestamp_param((qs.get("t") or qs.get("start") or [None])[0])
        return {
            "platform": "youtube",
            "platform_label": "YouTube",
            "media_kind": "video",
            "video_id": yt_id,
            "canonical_url": f"https://www.youtube.com/watch?v={yt_id}",
            "start_sec": start_sec,
        }

    # 2. Bilibili
    if bare_host in ("bilibili.com", "m.bilibili.com", "b23.tv"):
        if bare_host == "b23.tv" or "/video/" in path_lower:
            m_bv = _BILI_BV_RE.search(path)
            m_av = _BILI_AV_RE.search(path)
            part_no = 1
            if "p" in qs and qs["p"] and qs["p"][0].isdigit():
                part_no = max(1, int(qs["p"][0]))
            return {
                "platform": "bilibili",
                "platform_label": "Bilibili",
                "media_kind": "video",
                "bvid": m_bv.group(1) if m_bv else "",
                "aid": m_av.group(1) if m_av else "",
                "part": part_no,
                "canonical_url": url,
            }

    # 3. 小宇宙播客
    if bare_host in ("xiaoyuzhoufm.com", "m.xiaoyuzhoufm.com") and "/episode/" in path_lower:
        m = re.search(r"/episode/([A-Za-z0-9_-]+)", path)
        if m:
            eid = m.group(1)
            return {
                "platform": "xiaoyuzhou",
                "platform_label": "小宇宙",
                "media_kind": "audio",
                "episode_id": eid,
                "canonical_url": f"https://www.xiaoyuzhoufm.com/episode/{eid}",
            }

    # 4. Apple Podcasts
    if bare_host == "podcasts.apple.com" and re.search(r"/id(\d+)", path_lower):
        show_id = re.search(r"/id(\d+)", path_lower).group(1)  # type: ignore[union-attr]
        ep_id = (qs.get("i") or [""])[0]
        return {
            "platform": "apple_podcasts",
            "platform_label": "Apple Podcasts",
            "media_kind": "audio",
            "show_id": show_id,
            "episode_id": ep_id,
            "canonical_url": url,
        }

    # 5. TED Talks
    if bare_host == "ted.com" and path_lower.startswith("/talks/"):
        return {
            "platform": "ytdlp",
            "platform_label": "TED",
            "media_kind": "video",
            "canonical_url": url,
        }

    # 6. 直接音视频/字幕文件直链（按后缀）
    ext = Path(path_lower).suffix
    if ext in AUDIO_EXTS:
        return {
            "platform": "direct_audio",
            "platform_label": "音频直链",
            "media_kind": "audio",
            "ext": ext,
            "canonical_url": url,
        }
    if ext in VIDEO_EXTS:
        return {
            "platform": "direct_video",
            "platform_label": "视频直链",
            "media_kind": "video",
            "ext": ext,
            "canonical_url": url,
        }
    if ext in SUBTITLE_EXTS:
        return {
            "platform": "direct_subtitle",
            "platform_label": "字幕直链",
            "media_kind": "subtitle",
            "ext": ext,
            "canonical_url": url,
        }

    # 7. 其他常见音视频/播客平台（交给 yt-dlp）
    if host in _KNOWN_MEDIA_HOSTS or bare_host in _KNOWN_MEDIA_HOSTS:
        audio_hosts = ("soundcloud", "overcast", "pca.st", "pocketcasts", "ximalaya", "lizhi",
                       "buzzsprout", "transistor", "simplecast", "captivate", "spotify", "anchor")
        kind = "audio" if any(k in bare_host for k in audio_hosts) else "video"
        return {
            "platform": "ytdlp",
            "platform_label": bare_host,
            "media_kind": kind,
            "canonical_url": url,
        }

    return None


# ---------------------------------------------------------------- 空壳 / 反爬网页检测
_YOUTUBE_FOOTER_MARKERS = (
    "google llc",
    "about press copyright",
    "关于 媒体 版权",
    "条款 隐私权 政策与安全",
    "terms privacy policy & safety",
    "how youtube works",
    "youtube 的运作方式",
)

_BOT_SHELL_MARKERS = (
    "enable javascript to run this app",
    "please enable javascript",
    "you need to enable javascript",
    "checking your browser before accessing",
    "verify you are human",
    "sign in to confirm you're not a bot",
    "sign in to confirm you’re not a bot",
    "请登录，以便我们确认你不是聊天机器人",
    "请开启 javascript",
    "attention required! | cloudflare",
)


def detect_empty_or_shell_html(url: str, title: str, text: str, raw_html: str = "") -> str | None:
    """检测网页是否只抓到了空壳/页脚/反爬验证页，避免垃圾碎片进入五阶剖析。"""
    host = (urlparse(url).hostname or "").lower()
    low_text = re.sub(r"\s+", " ", (text or "")).strip().lower()
    low_title = (title or "").strip().lower()

    # YouTube 任意残页（含非标准链接）
    if "youtube.com" in host or host == "youtu.be":
        if _is_generic_shell_title(title) or any(m in low_text for m in _YOUTUBE_FOOTER_MARKERS):
            return "该 YouTube 页面仅返回了网页页脚/登录验证壳，未包含视频正文内容。"

    # 极短正文 + 明显 JS 占位/人机验证页
    if len(low_text) < 500:
        for marker in _BOT_SHELL_MARKERS:
            if marker in low_text or (marker in (raw_html or "").lower() and len(low_text) < 220):
                return f"目标网页仅返回了浏览器验证或 JavaScript 空壳（标题：{title or url}），未包含实质正文。请确认链接可公开访问，或改用文件上传/粘贴正文。"

    # 标题本身就是 Cloudflare / 机器人验证
    if any(k in low_title for k in ("just a moment", "attention required", "access denied", "403 forbidden")) and len(low_text) < 600:
        return f"目标网站拦截了抓取请求（{title}），未获取到正文内容。"

    return None


# ---------------------------------------------------------------- 字幕与文字稿解析（零额度、100% 忠实）
_TIME_PART_RE = re.compile(r"(?:(\d{1,2}):)?(\d{1,2}):(\d{2})(?:[.,](\d{1,3}))?")
_TAG_STRIP_RE = re.compile(r"<[^>]+>|\{\\[^}]+\}")


def _parse_cue_time(s: str) -> float:
    m = _TIME_PART_RE.search(s or "")
    if not m:
        return 0.0
    h = int(m.group(1) or 0)
    mi = int(m.group(2) or 0)
    se = int(m.group(3) or 0)
    ms = int((m.group(4) or "0").ljust(3, "0")[:3])
    return h * 3600 + mi * 60 + se + ms / 1000.0


def _clean_caption_line(line: str) -> str:
    s = _TAG_STRIP_RE.sub("", line or "")
    s = html_lib.unescape(html_lib.unescape(s))
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _dedupe_segments(segments: list[tuple[float, str]]) -> list[tuple[float, str]]:
    """去除滚动字幕（尤其是 YouTube 自动 VTT）中的重复/重叠前缀，保留完整原文。"""
    out: list[tuple[float, str]] = []
    for ts, raw in segments:
        txt = _clean_caption_line(raw)
        if not txt:
            continue
        if out:
            prev_ts, prev_txt = out[-1]
            if txt == prev_txt:
                continue
            # 滚动字幕常见：新行完整包含上一行（追加词）
            if txt.startswith(prev_txt) and len(txt) > len(prev_txt):
                out[-1] = (prev_ts, txt)
                continue
            # 上一行完整包含新行（退行残影）
            if prev_txt.endswith(txt) and len(txt) < len(prev_txt):
                continue
            # 重叠尾部-头部拼接（至少 12 字符重叠）
            max_ov = min(len(prev_txt), len(txt), 80)
            trimmed = ""
            for k in range(max_ov, 11, -1):
                if prev_txt[-k:] == txt[:k]:
                    trimmed = txt[k:].strip()
                    break
            if trimmed:
                txt = trimmed
            elif max_ov >= 12 and prev_txt.endswith(txt):
                continue
        out.append((ts, txt))
    return out


def format_segments_as_transcript(
    segments: list[tuple[float, str]],
    chapters: list[dict[str, Any]] | None = None,
    *,
    para_interval_sec: float = 55.0,
) -> str:
    """将 `(timestamp_sec, text)` 合并为带时间戳与章节标题的高可读逐字稿段落。"""
    clean_segs = _dedupe_segments(segments)
    if not clean_segs:
        return ""

    # 整理章节边界
    chap_list: list[tuple[float, str]] = []
    for ch in chapters or []:
        if not isinstance(ch, dict):
            continue
        ctitle = str(ch.get("title") or "").strip()
        if not ctitle:
            continue
        cstart = float(ch.get("start_time") or ch.get("start") or 0.0)
        chap_list.append((cstart, ctitle))
    chap_list.sort(key=lambda x: x[0])
    chap_idx = 0

    blocks: list[str] = []
    cur_start: float | None = None
    cur_parts: list[str] = []

    def _flush() -> None:
        nonlocal cur_start, cur_parts
        if not cur_parts:
            return
        joined = _join_caption_fragments(cur_parts)
        stamp = format_duration(cur_start or 0) or "00:00"
        blocks.append(f"[{stamp}] {joined}")
        cur_start = None
        cur_parts = []

    for ts, txt in clean_segs:
        while chap_idx < len(chap_list) and ts >= chap_list[chap_idx][0] - 0.5:
            _flush()
            c_ts, c_title = chap_list[chap_idx]
            c_stamp = format_duration(c_ts) or "00:00"
            blocks.append(f"### [{c_stamp}] {c_title}")
            chap_idx += 1

        # 说话人前缀（如 "Host:" / "Speaker 1:" / ">> "）触发新段落
        speaker_change = bool(re.match(r"^(?:>>\s*|[-–—]\s+|[\w\u4e00-\u9fff][\w\u4e00-\u9fff .]{0,24}[：:]\s+)", txt))
        if cur_start is None:
            cur_start = ts
            cur_parts = [txt]
        elif speaker_change or (ts - cur_start >= para_interval_sec) or sum(len(x) for x in cur_parts) >= 480:
            _flush()
            cur_start = ts
            cur_parts = [txt]
        else:
            cur_parts.append(txt)
    _flush()
    return _clean("\n\n".join(blocks))


def _join_caption_fragments(parts: list[str]) -> str:
    """智能连接中/英字幕碎片（中文不插多余空格，英文插单空格）。"""
    out = ""
    for p in parts:
        p = p.strip()
        if not p:
            continue
        if not out:
            out = p
            continue
        last_ch = out[-1]
        first_ch = p[0]
        if ("\u4e00" <= last_ch <= "\u9fff" or last_ch in "，。！？；：、）】》」") and (
            "\u4e00" <= first_ch <= "\u9fff" or first_ch in "（【《「"
        ):
            out += p
        else:
            out += " " + p
    return out


def parse_srt(text: str, chapters: list[dict[str, Any]] | None = None) -> str:
    raw = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    segments: list[tuple[float, str]] = []
    for block in re.split(r"\n{2,}", raw.strip()):
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        time_idx = next((i for i, ln in enumerate(lines) if "-->" in ln), -1)
        if time_idx < 0:
            continue
        ts = _parse_cue_time(lines[time_idx].split("-->", 1)[0])
        body = " ".join(lines[time_idx + 1:])
        if body.strip():
            segments.append((ts, body))
    return format_segments_as_transcript(segments, chapters=chapters)


def parse_vtt(text: str, chapters: list[dict[str, Any]] | None = None) -> str:
    raw = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    segments: list[tuple[float, str]] = []
    for block in re.split(r"\n{2,}", raw.strip()):
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        head = lines[0].upper()
        if head.startswith(("WEBVTT", "NOTE", "STYLE", "REGION", "KIND:", "LANGUAGE:")):
            continue
        time_idx = next((i for i, ln in enumerate(lines) if "-->" in ln), -1)
        if time_idx < 0:
            continue
        ts = _parse_cue_time(lines[time_idx].split("-->", 1)[0])
        cue_lines = [ln for ln in lines[time_idx + 1:] if ln.strip()]
        for ln in cue_lines:
            cleaned = _clean_caption_line(ln)
            if cleaned:
                segments.append((ts, cleaned))
    return format_segments_as_transcript(segments, chapters=chapters)


def parse_yt_json3(data: dict[str, Any], chapters: list[dict[str, Any]] | None = None) -> str:
    segments: list[tuple[float, str]] = []
    for ev in data.get("events") or []:
        if not isinstance(ev, dict):
            continue
        segs = ev.get("segs")
        if not isinstance(segs, list):
            continue
        ts = float(ev.get("tStartMs") or 0) / 1000.0
        txt = "".join(str(s.get("utf8") or "") for s in segs if isinstance(s, dict))
        txt = re.sub(r"\s+", " ", txt).strip()
        if txt:
            segments.append((ts, txt))
    return format_segments_as_transcript(segments, chapters=chapters)


def parse_xml_captions(xml_text: str, chapters: list[dict[str, Any]] | None = None) -> str:
    segments: list[tuple[float, str]] = []
    try:
        root = ET.fromstring(xml_text.strip())
    except ET.ParseError:
        return ""
    for el in root.iter():
        tag = el.tag.split("}")[-1].lower()
        if tag == "text":
            ts = float(el.attrib.get("start") or 0.0)
            txt = "".join(el.itertext())
            if txt.strip():
                segments.append((ts, txt))
        elif tag == "p":
            if "t" in el.attrib:
                ts = float(el.attrib.get("t") or 0.0) / 1000.0
            elif "begin" in el.attrib:
                ts = _parse_cue_time(el.attrib.get("begin") or "")
            else:
                continue
            txt = "".join(el.itertext())
            if txt.strip():
                segments.append((ts, txt))
    return format_segments_as_transcript(segments, chapters=chapters)


def parse_bilibili_subtitle_json(data: dict[str, Any], chapters: list[dict[str, Any]] | None = None) -> str:
    segments: list[tuple[float, str]] = []
    for item in data.get("body") or []:
        if not isinstance(item, dict):
            continue
        ts = float(item.get("from") or 0.0)
        txt = str(item.get("content") or "").strip()
        if txt:
            segments.append((ts, txt))
    return format_segments_as_transcript(segments, chapters=chapters)


def parse_podcast_json_transcript(data: dict[str, Any]) -> str:
    """解析 Podcasting 2.0 JSON transcript (`application/json` segments)。"""
    segments: list[tuple[float, str]] = []
    for item in data.get("segments") or []:
        if not isinstance(item, dict):
            continue
        ts = float(item.get("startTime") or item.get("start") or 0.0)
        speaker = str(item.get("speaker") or "").strip()
        body = str(item.get("body") or item.get("text") or "").strip()
        if body:
            segments.append((ts, f"{speaker}: {body}" if speaker else body))
    return format_segments_as_transcript(segments)


def parse_subtitle_bytes(data: bytes, filename: str) -> Document:
    raw = _decode(data)
    lower = filename.lower()
    if lower.endswith(".vtt") or raw.lstrip().upper().startswith("WEBVTT"):
        text = parse_vtt(raw)
    else:
        text = parse_srt(raw)
    if not text:
        raise IngestError("字幕文件中没有可提取的文字内容。")
    title = Path(filename).stem or filename
    return Document(
        title=title,
        source=filename,
        media_type="subtitle",
        text=text,
        meta={"extract_method": "subtitle_file", "extract_label": _EXTRACT_LABELS["subtitle_file"]},
    )


def _extract_chapters_from_description(desc: str) -> list[dict[str, Any]]:
    """从视频简介中识别形如 `00:00 Intro` / `1:02:15 Q&A` 的章节时间戳。"""
    chapters: list[dict[str, Any]] = []
    for ln in (desc or "").splitlines():
        m = re.match(r"^\s*(?:\[)?(?:(\d{1,2}):)?(\d{1,2}):(\d{2})(?:\])?\s*[-–—|·:]?\s*(.{2,120})$", ln)
        if not m:
            continue
        h = int(m.group(1) or 0)
        mi = int(m.group(2) or 0)
        se = int(m.group(3) or 0)
        title = m.group(4).strip()
        if mi < 60 and se < 60 and title:
            chapters.append({"start_time": h * 3600 + mi * 60 + se, "title": title})
    return chapters if len(chapters) >= 2 else []


# ---------------------------------------------------------------- 媒体转写持久化缓存
def _cache_path(canonical_url: str) -> Path:
    h = hashlib.sha256(f"v{_CACHE_VERSION}:{canonical_url}".encode("utf-8")).hexdigest()[:24]
    return settings.data_dir / "_cache" / f"media_{h}.json"


def _load_media_cache(canonical_url: str) -> Document | None:
    p = _cache_path(canonical_url)
    if not p.exists():
        return None
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(raw, dict) or raw.get("version") != _CACHE_VERSION:
            return None
        text = str(raw.get("text") or "").strip()
        title = str(raw.get("title") or "").strip()
        if not text or not title:
            return None
        meta = dict(raw.get("meta") or {})
        meta["cached"] = True
        return Document(
            title=title,
            source=str(raw.get("source") or canonical_url),
            media_type=str(raw.get("media_type") or "video"),
            text=text,
            meta=meta,
        )
    except (OSError, ValueError):
        return None


def _save_media_cache(canonical_url: str, doc: Document) -> None:
    p = _cache_path(canonical_url)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": _CACHE_VERSION,
            "saved_at": round(time.time(), 3),
            "canonical_url": canonical_url,
            "title": doc.title,
            "source": doc.source,
            "media_type": doc.media_type,
            "text": doc.text,
            "meta": {k: v for k, v in (doc.meta or {}).items() if k != "cached"},
        }
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        tmp.replace(p)
    except OSError:
        pass


# ---------------------------------------------------------------- 文档组装
def _assemble_media_document(
    *,
    title: str,
    source: str,
    media_type: str,
    transcript: str,
    platform_label: str = "",
    canonical_url: str = "",
    author: str = "",
    duration_sec: int | float | None = None,
    description: str = "",
    chapters: list[dict[str, Any]] | None = None,
    extract_method: str = "",
    extra_meta: dict[str, Any] | None = None,
) -> Document:
    clean_title = _clean(title or "") or Path(urlparse(source).path).stem or source
    clean_transcript = _clean(transcript)
    if not clean_transcript:
        raise IngestError(f"未能从《{clean_title}》提取到有效逐字稿或字幕正文。")

    dur_int = int(round(float(duration_sec))) if duration_sec and float(duration_sec) > 0 else 0
    dur_str = format_duration(dur_int)
    extract_label = _EXTRACT_LABELS.get(extract_method, extract_method)
    kind_cn = {"video": "视频", "audio": "音频", "subtitle": "字幕"}.get(media_type, media_type)

    header_lines = [f"# 《{clean_title}》", ""]
    plat_suffix = f"（{platform_label}）" if platform_label else ""
    header_lines.append(f"- 媒介：{kind_cn}{plat_suffix}")
    if author:
        header_lines.append(f"- 频道 / 主讲：{author}")
    if dur_str:
        header_lines.append(f"- 时长：{dur_str}")
    header_lines.append(f"- 来源：{source}")
    if extract_label:
        header_lines.append(f"- 文本提取方式：{extract_label}")

    sections = ["\n".join(header_lines)]

    clean_desc = _clean(description or "")
    if clean_desc:
        # 简介过长时截断至 3000 字，避免淹没逐字稿主体
        if len(clean_desc) > 3000:
            clean_desc = clean_desc[:3000].rstrip() + "…"
        sections.append(f"## 内容简介 / Shownotes\n\n{clean_desc}")

    if chapters:
        ch_lines = []
        for ch in chapters[:60]:
            ct = str(ch.get("title") or "").strip()
            cs = format_duration(ch.get("start_time") or ch.get("start") or 0) or "00:00"
            if ct:
                ch_lines.append(f"- [{cs}] {ct}")
        if ch_lines:
            sections.append("## 章节目录\n\n" + "\n".join(ch_lines))

    sections.append(f"## 完整逐字稿 / 字幕正文\n\n{clean_transcript}")

    meta: dict[str, Any] = {
        "url": source if source.startswith(("http://", "https://")) else "",
        "canonical_url": canonical_url or (source if source.startswith(("http://", "https://")) else ""),
        "platform": platform_label,
        "author": author,
        "duration_sec": dur_int or None,
        "duration_str": dur_str,
        "extract_method": extract_method,
        "extract_label": extract_label,
        "chapters_count": len(chapters or []),
    }
    if extra_meta:
        meta.update(extra_meta)
    meta = {k: v for k, v in meta.items() if v not in (None, "", 0)}

    return Document(
        title=clean_title,
        source=source,
        media_type=media_type,
        text=_clean("\n\n".join(sections)),
        meta=meta,
    )


# ---------------------------------------------------------------- 受控流式下载
def _stream_download_to_temp(
    url: str,
    *,
    suffix: str = ".bin",
    headers: dict[str, str] | None = None,
    max_mb: int | None = None,
) -> tuple[Path, str]:
    """流式下载远程媒体到临时文件，严格限制体积避免低内存 VPS 爆内存/爆盘。"""
    if not re.match(r"^https?://", url, re.I):
        raise IngestError("仅支持 http:// 或 https:// 音视频地址。")
    limit_mb = max_mb or int(settings.media_max_download_mb)
    limit_bytes = limit_mb * 1024 * 1024
    fd, tmp_name = tempfile.mkstemp(prefix="rr-media-", suffix=suffix)
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        with httpx.Client(follow_redirects=True, timeout=min(180, settings.media_timeout), headers=_media_headers(headers)) as client:
            with client.stream("GET", url) as resp:
                resp.raise_for_status()
                ctype = (resp.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
                clen = resp.headers.get("content-length")
                if clen and clen.isdigit() and int(clen) > limit_bytes:
                    mb = int(clen) / (1024 * 1024)
                    raise IngestError(
                        f"媒体文件体积约 {mb:.1f} MB，超过当前下载上限 {limit_mb} MB"
                        "（可在设置中调大 MEDIA_MAX_DOWNLOAD_MB，或优先使用带字幕的链接）。"
                    )
                written = 0
                with tmp_path.open("wb") as fp:
                    for chunk in resp.iter_bytes(chunk_size=131072):
                        written += len(chunk)
                        if written > limit_bytes:
                            raise IngestError(
                                f"媒体文件下载已超过 {limit_mb} MB 上限"
                                "（可在设置中调大 MEDIA_MAX_DOWNLOAD_MB）。"
                            )
                        fp.write(chunk)
        if tmp_path.stat().st_size == 0:
            raise IngestError("下载到的音视频文件为空。")
        return tmp_path, ctype
    except IngestError:
        tmp_path.unlink(missing_ok=True)
        raise
    except (httpx.HTTPError, OSError) as exc:
        tmp_path.unlink(missing_ok=True)
        raise IngestError(f"媒体文件下载失败：{exc}") from exc
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def _stream_download_ranged_to_temp(
    url: str,
    *,
    suffix: str = ".m4a",
    headers: dict[str, str] | None = None,
    max_mb: int | None = None,
    chunk_bytes: int = 1024 * 1024,
) -> tuple[Path, str]:
    """按标准 HTTP Range 分片（默认 1 MiB）流式下载 DASH 音频流到临时文件，避免部分 CDN 拒绝无 Range 全量 GET（如 B 站 HTTP 567）。"""
    if not re.match(r"^https?://", url, re.I):
        raise IngestError("仅支持 http:// 或 https:// 音视频地址。")
    limit_mb = max_mb or int(settings.media_max_download_mb)
    limit_bytes = limit_mb * 1024 * 1024
    fd, tmp_name = tempfile.mkstemp(prefix="rr-media-", suffix=suffix)
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        offset = 0
        total: int | None = None
        ctype = ""
        with httpx.Client(follow_redirects=True, timeout=min(180, settings.media_timeout), headers=_media_headers(headers)) as client:
            with tmp_path.open("wb") as fp:
                while total is None or offset < total:
                    end = min(total - 1, offset + chunk_bytes - 1) if total is not None else offset + chunk_bytes - 1
                    with client.stream("GET", url, headers={"Range": f"bytes={offset}-{end}"}) as resp:
                        resp.raise_for_status()
                        if not ctype:
                            ctype = (resp.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
                        cr = resp.headers.get("content-range") or ""
                        m = re.search(r"/(\d+)$", cr)
                        if m:
                            total = int(m.group(1))
                            if total > limit_bytes:
                                mb = total / (1024 * 1024)
                                raise IngestError(
                                    f"媒体文件体积约 {mb:.1f} MB，超过当前下载上限 {limit_mb} MB"
                                    "（可在设置中调大 MEDIA_MAX_DOWNLOAD_MB）。"
                                )
                        chunk_got = 0
                        for buf in resp.iter_bytes(chunk_size=131072):
                            chunk_got += len(buf)
                            if offset + chunk_got > limit_bytes:
                                raise IngestError(
                                    f"媒体文件下载已超过 {limit_mb} MB 上限"
                                    "（可在设置中调大 MEDIA_MAX_DOWNLOAD_MB）。"
                                )
                            fp.write(buf)
                        offset += chunk_got
                        if resp.status_code == 200 or chunk_got == 0:
                            break
        if tmp_path.stat().st_size == 0:
            raise IngestError("下载到的音视频文件为空。")
        return tmp_path, ctype
    except IngestError:
        tmp_path.unlink(missing_ok=True)
        raise
    except (httpx.HTTPError, OSError) as exc:
        tmp_path.unlink(missing_ok=True)
        raise IngestError(f"分片下载媒体失败：{exc}") from exc
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


# ---------------------------------------------------------------- Gemini & OpenAI ASR 云端转写
def _gemini_model_candidates() -> list[str]:
    cands: list[str] = []
    for m in (settings.media_transcribe_model, "gemini-4-hydrogen", "gemini-3.8-flash", settings.gemini_model):
        s = str(m or "").strip().removeprefix("models/")
        if s and s not in cands:
            cands.append(s)
    return cands or ["gemini-4-hydrogen"]


def _gemini_upload_endpoint() -> str:
    base = settings.gemini_base_url.rstrip("/")
    if "/v1beta" in base:
        return base.replace("/v1beta", "/upload/v1beta", 1) + "/files"
    if "/v1" in base:
        return base.replace("/v1", "/upload/v1", 1) + "/files"
    return base + "/upload/v1beta/files"


def _gemini_rest_generate(
    *,
    parts: list[dict[str, Any]],
    model: str,
    media_resolution: str = "",
    max_output_tokens: int = 32768,
) -> tuple[str, str]:
    """调用 Gemini REST generateContent；返回 `(text, finish_reason)`。"""
    url = f"{settings.gemini_base_url.rstrip('/')}/models/{model}:generateContent"
    headers = {"x-goog-api-key": settings.gemini_api_key, "Content-Type": "application/json"}
    cur_parts = [dict(p) for p in parts]
    gen_cfg: dict[str, Any] = {"temperature": 0.1, "maxOutputTokens": max_output_tokens}
    if media_resolution:
        gen_cfg["mediaResolution"] = media_resolution

    for attempt in range(3):
        body = {"contents": [{"role": "user", "parts": cur_parts}], "generationConfig": gen_cfg}
        with httpx.Client(timeout=settings.media_timeout) as client:
            resp = client.post(url, headers=headers, json=body)
        if resp.status_code == 400 and attempt < 2:
            low = resp.text.lower()
            changed = False
            if "mediaresolution" in low or "media_resolution" in low:
                if gen_cfg.pop("mediaResolution", None) is not None:
                    changed = True
            if "videometadata" in low or "video_metadata" in low or "fps" in low:
                for p in cur_parts:
                    if "video_metadata" in p:
                        p.pop("video_metadata", None)
                        changed = True
            if changed:
                continue
        if resp.status_code >= 400:
            raise IngestError(f"Gemini 转写接口返回 HTTP {resp.status_code}：{resp.text[:260]}")
        data = resp.json()
        cands = data.get("candidates") or []
        if not cands:
            raise IngestError(f"Gemini 转写未返回候选结果：{str(data)[:220]}")
        cand = cands[0]
        finish = str(cand.get("finishReason") or "")
        out_parts = ((cand.get("content") or {}).get("parts") or [])
        text = "".join(str(p.get("text") or "") for p in out_parts if isinstance(p, dict) and not p.get("thought"))
        if not text.strip():
            text = "".join(str(p.get("text") or "") for p in out_parts if isinstance(p, dict))
        return text.strip(), finish
    raise IngestError("Gemini 转写多次参数降级后仍失败。")


def _gemini_rest_upload_file(path: Path, mime_type: str, display_name: str) -> tuple[str, str]:
    """通过 Gemini Files API 分步 resumable 上传大音频/视频，返回 `(file_name, file_uri)`。"""
    size = path.stat().st_size
    start_url = _gemini_upload_endpoint()
    headers = {
        "x-goog-api-key": settings.gemini_api_key,
        "X-Goog-Upload-Protocol": "resumable",
        "X-Goog-Upload-Command": "start",
        "X-Goog-Upload-Header-Content-Length": str(size),
        "X-Goog-Upload-Header-Content-Type": mime_type,
        "Content-Type": "application/json",
    }
    with httpx.Client(timeout=settings.media_timeout) as client:
        r1 = client.post(start_url, headers=headers, json={"file": {"display_name": display_name[:120]}})
        if r1.status_code >= 400:
            raise IngestError(f"Gemini Files API 初始化上传失败（HTTP {r1.status_code}）：{r1.text[:220]}")
        upload_url = r1.headers.get("x-goog-upload-url") or r1.headers.get("X-Goog-Upload-URL")
        if not upload_url:
            raise IngestError("Gemini Files API 未返回上传地址。")

        def _file_chunks():
            with path.open("rb") as fp:
                while True:
                    buf = fp.read(262144)
                    if not buf:
                        break
                    yield buf

        r2 = client.put(
            upload_url,
            headers={
                "Content-Length": str(size),
                "X-Goog-Upload-Offset": "0",
                "X-Goog-Upload-Command": "upload, finalize",
            },
            content=_file_chunks(),
        )
        if r2.status_code >= 400:
            raise IngestError(f"Gemini Files API 上传媒体失败（HTTP {r2.status_code}）：{r2.text[:220]}")
        info = r2.json()
        fobj = info.get("file") if isinstance(info.get("file"), dict) else info
        file_name = str(fobj.get("name") or "")
        file_uri = str(fobj.get("uri") or "")
        state = str(fobj.get("state") or "ACTIVE").upper()
        if not file_name or not file_uri:
            raise IngestError("Gemini Files API 未返回有效的 file_uri。")

        # 视频文件需轮询至 ACTIVE
        deadline = time.monotonic() + min(300, settings.media_timeout)
        while state == "PROCESSING" and time.monotonic() < deadline:
            time.sleep(3)
            rp = client.get(f"{settings.gemini_base_url.rstrip('/')}/{file_name}",
                            headers={"x-goog-api-key": settings.gemini_api_key})
            if rp.status_code == 200:
                pinfo = rp.json()
                pf = pinfo.get("file") if isinstance(pinfo.get("file"), dict) else pinfo
                state = str(pf.get("state") or "").upper()
                if pf.get("uri"):
                    file_uri = str(pf["uri"])
        if state == "FAILED":
            raise IngestError("Gemini Files API 服务端处理该音视频文件失败。")
        return file_name, file_uri


def _gemini_rest_delete_file(file_name: str) -> None:
    if not file_name or not settings.gemini_api_key:
        return
    try:
        with httpx.Client(timeout=20) as client:
            client.delete(
                f"{settings.gemini_base_url.rstrip('/')}/{file_name}",
                headers={"x-goog-api-key": settings.gemini_api_key},
            )
    except Exception:  # noqa: BLE001
        pass


def _gemini_cli_env() -> dict[str, str]:
    env = dict(os.environ)
    if settings.gemini_api_key:
        env["GEMINI_API_KEY"] = settings.gemini_api_key
    return env


def verify_gemini_api_key(api_key: str) -> dict[str, Any]:
    """用极小请求实测 GEMINI_API_KEY 是否具备 generateContent 权限（区分 200 / 403 ACCESS_DENIED / 400 KEY_INVALID）。"""
    key = (api_key or "").strip()
    if not key:
        return {"ok": False, "model": "", "status_code": None, "detail": "密钥为空。"}
    cands = _gemini_model_candidates()
    last_code: int | None = None
    last_detail = ""
    for model in cands[:2]:
        url = f"{settings.gemini_base_url.rstrip('/')}/models/{model}:generateContent"
        try:
            with httpx.Client(timeout=20) as client:
                resp = client.post(
                    url,
                    headers={"x-goog-api-key": key, "Content-Type": "application/json"},
                    json={
                        "contents": [{"role": "user", "parts": [{"text": "Reply OK."}]}],
                        "generationConfig": {"maxOutputTokens": 8, "temperature": 0},
                    },
                )
        except httpx.HTTPError as exc:
            return {"ok": False, "model": model, "status_code": None, "detail": f"网络请求失败：{exc}"}
        last_code = resp.status_code
        if resp.status_code == 200:
            return {"ok": True, "model": model, "status_code": 200, "detail": f"连接与权限正常（已验证模型 {model}）。"}
        try:
            err_obj = (resp.json() or {}).get("error") or {}
            msg = str(err_obj.get("message") or "").strip()
            status = str(err_obj.get("status") or "").strip()
            last_detail = f"HTTP {resp.status_code} {status}：{msg}" if msg else f"HTTP {resp.status_code}：{resp.text[:220]}"
        except ValueError:
            last_detail = f"HTTP {resp.status_code}：{resp.text[:220]}"
        # 401/403 密钥或项目级权限拒绝时，若两模型同为 403 则无需继续尝试更多模型
        if resp.status_code in (400, 401) and ("api key" in last_detail.lower() or "api_key_invalid" in last_detail.lower()):
            return {"ok": False, "model": model, "status_code": resp.status_code, "detail": f"密钥无效：{last_detail}"}
    extra_hint = ""
    if last_code == 403:
        extra_hint = "（Google AI Studio 拒绝了该项目的 API 访问，请检查该密钥所在项目是否已完成验证/启用计费或领取 Pro/Ultra API 额度）"
    return {"ok": False, "model": cands[0], "status_code": last_code, "detail": f"{last_detail}{extra_hint}"}


def verify_api_key(key_name: str, api_key: str) -> dict[str, Any]:
    """针对不同服务商的只写密钥执行零成本或极低成本实测连通性探针。"""
    k = str(key_name or "").upper()
    val = (api_key or "").strip()
    if not val:
        return {"ok": False, "model": "", "status_code": None, "detail": "密钥为空。"}
    if k == "GEMINI_API_KEY":
        return verify_gemini_api_key(val)

    url = ""
    headers: dict[str, str] = {}
    label = k
    if k == "OPENAI_API_KEY":
        url = f"{settings.openai_base_url.rstrip('/')}/models"
        headers = {"Authorization": f"Bearer {val}"}
        label = "OpenAI / 兼容接口"
    elif k == "ANTHROPIC_API_KEY":
        url = f"{settings.anthropic_base_url.rstrip('/')}/v1/models"
        headers = {"x-api-key": val, "anthropic-version": settings.anthropic_version}
        label = "Anthropic Claude"
    elif k == "OPENROUTER_API_KEY":
        url = f"{settings.openrouter_base_url.rstrip('/')}/auth/key"
        headers = {"Authorization": f"Bearer {val}"}
        label = "OpenRouter"
    elif k == "ASR_API_KEY":
        if settings.asr_api_url:
            return {"ok": True, "model": settings.asr_model or "whisper-1", "status_code": None,
                    "detail": "已保存自定义 ASR 密钥（第三方转写端点将在实际转写时校验）。"}
        url = f"{settings.openai_base_url.rstrip('/')}/models"
        headers = {"Authorization": f"Bearer {val}"}
        label = "OpenAI 兼容 ASR"
    elif k == "NYT_API_KEY":
        from .explore import verify_nyt_key
        return verify_nyt_key(val)
    elif k == "OPENALEX_API_KEY":
        from .explore import verify_openalex_key
        return verify_openalex_key(val)
    elif k == "SEMANTIC_SCHOLAR_API_KEY":
        from .explore import verify_semantic_scholar_key
        return verify_semantic_scholar_key(val)
    else:
        return {"ok": False, "model": "", "status_code": None, "detail": f"不支持验证的密钥项：{k}"}

    try:
        with httpx.Client(timeout=15) as client:
            resp = client.get(url, headers=headers)
    except httpx.HTTPError as exc:
        return {"ok": False, "model": label, "status_code": None, "detail": f"网络请求失败：{exc}"}
    if resp.status_code == 200:
        return {"ok": True, "model": label, "status_code": 200, "detail": f"{label} 鉴权与连通性正常（HTTP 200）。"}
    detail = f"HTTP {resp.status_code}：{resp.text[:220]}"
    try:
        j = resp.json()
        err = j.get("error") if isinstance(j, dict) else None
        msg = err.get("message") if isinstance(err, dict) else (err if isinstance(err, str) else "")
        if msg:
            detail = f"HTTP {resp.status_code}：{msg}"
    except ValueError:
        pass
    return {"ok": False, "model": label, "status_code": resp.status_code, "detail": detail}


def _gemini_cli_extract_interaction_text(stdout: str) -> tuple[str, str]:
    """解析 `gemini-api generate --output-format json` 输出，返回 `(text, status)`。"""
    raw = (stdout or "").strip()
    if not raw:
        return "", ""
    try:
        data = json.loads(raw)
    except ValueError:
        # 容忍前后有非 JSON 日志行
        m = re.search(r"\{.*\}", raw, re.S)
        if not m:
            return raw, ""
        try:
            data = json.loads(m.group(0))
        except ValueError:
            return raw, ""
    if not isinstance(data, dict):
        return "", ""
    status = str(data.get("status") or "").lower()
    text = "".join(
        str(c.get("text") or "")
        for step in (data.get("steps") or [])
        if isinstance(step, dict) and step.get("type") == "model_output"
        for c in (step.get("content") or [])
        if isinstance(c, dict) and c.get("type") == "text"
    )
    if not text.strip() and isinstance(data.get("output_text"), str):
        text = data["output_text"]
    return text.strip(), status


def _transcribe_youtube_via_gemini_rest(
    canonical_url: str,
    *,
    title: str = "",
    author: str = "",
    duration_sec: int | None = None,
) -> str:
    """使用官方 Gemini REST `file_data.file_uri` 直接读取并逐字转写 YouTube 视频。"""
    ctx_hint = ""
    if title or author:
        ctx_hint = f"\nVideo metadata — Title: {title or 'Unknown'}; Channel/Speaker: {author or 'Unknown'}.\n"

    last_err: Exception | None = None
    for model in _gemini_model_candidates():
        try:
            # 已知超长视频（>55 分钟）：主动按 40 分钟窗口切片转写，杜绝截断
            if duration_sec and duration_sec > _YOUTUBE_LONG_SEC:
                combined = ""
                start = 0
                while start < duration_sec:
                    end = min(duration_sec, start + _YOUTUBE_SEG_SEC)
                    seg_prompt = (
                        f"{_TRANSCRIBE_PROMPT_VIDEO}{ctx_hint}"
                        f"Transcribe ONLY the segment from {format_duration(start) or '00:00'} "
                        f"to {format_duration(end)}, keeping real video timestamps."
                    )
                    part: dict[str, Any] = {
                        "file_data": {"file_uri": canonical_url},
                        "video_metadata": {
                            "start_offset": f"{start}s",
                            "end_offset": f"{end}s",
                            "fps": 0.25,
                        },
                    }
                    chunk, _ = _gemini_rest_generate(
                        parts=[part, {"text": seg_prompt}],
                        model=model,
                        media_resolution="MEDIA_RESOLUTION_LOW",
                    )
                    if chunk:
                        combined = _dedupe_transcript_overlap(combined, chunk) if combined else chunk
                    if end >= duration_sec:
                        break
                    start = max(start + 60, end - _YOUTUBE_OVERLAP_SEC)
                if len(combined.strip()) >= 80:
                    return combined.strip()
                raise IngestError("分段转写结果为空。")

            # 常规或未知时长：低帧率直读 + 若触发 MAX_TOKENS 则按末时间戳自动续写
            prompt = f"{_TRANSCRIBE_PROMPT_VIDEO}{ctx_hint}"
            first_part: dict[str, Any] = {
                "file_data": {"file_uri": canonical_url},
                "video_metadata": {"fps": 0.2},
            }
            text, finish = _gemini_rest_generate(
                parts=[first_part, {"text": prompt}],
                model=model,
                media_resolution="MEDIA_RESOLUTION_LOW",
            )
            if not text or len(text) < 60:
                raise IngestError("Gemini 返回的视频转写正文过短。")

            combined = text
            for _ in range(4):
                if finish.upper() != "MAX_TOKENS":
                    break
                last_sec = _last_timestamp_seconds(combined)
                if last_sec is None or last_sec < 30:
                    break
                resume_sec = max(0, last_sec - _YOUTUBE_OVERLAP_SEC)
                cont_prompt = (
                    f"{_TRANSCRIBE_PROMPT_VIDEO}{ctx_hint}"
                    f"Continue the exact verbatim transcript starting from [{format_duration(resume_sec)}] "
                    "to the end of the video, keeping original video timestamps."
                )
                cont_part: dict[str, Any] = {
                    "file_data": {"file_uri": canonical_url},
                    "video_metadata": {"start_offset": f"{resume_sec}s", "fps": 0.2},
                }
                more, finish = _gemini_rest_generate(
                    parts=[cont_part, {"text": cont_prompt}],
                    model=model,
                    media_resolution="MEDIA_RESOLUTION_LOW",
                )
                if not more or len(more) < 40:
                    break
                combined = _dedupe_transcript_overlap(combined, more)
            return combined.strip()
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            continue
    raise IngestError(f"Gemini 原生 YouTube 转写失败：{last_err}")


def _transcribe_youtube_via_gemini_cli(
    canonical_url: str,
    *,
    title: str = "",
    author: str = "",
) -> str:
    """当环境已安装 `gemini-api` CLI 时，通过 Interactions API 原生读取 YouTube 网址并转写。"""
    cli_path = settings.cli_resolved_for("gemini_api_cli")
    if not cli_path:
        raise IngestError("未找到 gemini-api CLI。")
    ctx_hint = ""
    if title or author:
        ctx_hint = f"\nVideo metadata — Title: {title or 'Unknown'}; Channel/Speaker: {author or 'Unknown'}.\n"
    prompt = f"{_TRANSCRIBE_PROMPT_VIDEO}{ctx_hint}"
    model = (settings.media_transcribe_model or settings.gemini_api_cli_model or "gemini-4-hydrogen").strip()
    env = _gemini_cli_env()

    def _run_interaction(prompt_text: str, *, include_mime: bool = True, use_model: str = model) -> tuple[str, str]:
        video_item: dict[str, Any] = {"type": "video", "uri": canonical_url}
        if include_mime:
            video_item["mime_type"] = "video/mp4"
        body: dict[str, Any] = {
            "stream": False,
            "store": False,
            "input": [video_item, {"type": "text", "text": prompt_text}],
            "generation_config": {"max_output_tokens": 32768},
        }
        if use_model:
            body["model"] = use_model
        with tempfile.TemporaryDirectory(prefix="rr-gapi-yt-") as td:
            body_path = Path(td) / "body.json"
            body_path.write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")
            proc = subprocess.run(
                [cli_path, "generate", "--body", f"@{body_path}", "--output-format", "json", "--no-interactive"],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                timeout=settings.media_timeout,
                check=False,
            )
        if proc.returncode != 0:
            raise IngestError(f"gemini-api generate 失败（code={proc.returncode}）：{(proc.stderr or proc.stdout)[:260]}")
        return _gemini_cli_extract_interaction_text(proc.stdout)

    text, status = "", ""
    first_err: Exception | None = None
    attempts = [(model, True), (model, False)]
    if model:
        attempts.append(("", True))
    used_model = model
    used_mime = True
    for cand_model, inc_mime in attempts:
        try:
            text, status = _run_interaction(prompt, include_mime=inc_mime, use_model=cand_model)
            if len(text) >= 60:
                used_model = cand_model
                used_mime = inc_mime
                break
        except Exception as exc:  # noqa: BLE001
            first_err = exc
            continue

    # 若 `generate` 不接受视频 URI，退回到 `gemini-api analyze -i <url> <prompt>`
    if len(text) < 60:
        cmd = [cli_path, "analyze", "-i", canonical_url, "--no-interactive"]
        if model:
            cmd.extend(["-m", model])
        cmd.append(prompt)
        proc = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=settings.media_timeout,
            check=False,
        )
        if proc.returncode == 0 and len((proc.stdout or "").strip()) >= 60:
            text = proc.stdout.strip()
            status = "completed"
        else:
            detail = (proc.stderr or proc.stdout or str(first_err or ""))[:260]
            raise IngestError(f"gemini-api CLI 无法转写该 YouTube 视频：{detail}")

    combined = text
    for _ in range(4):
        if status not in ("incomplete", "budget_exceeded"):
            break
        last_sec = _last_timestamp_seconds(combined)
        if last_sec is None or last_sec < 30:
            break
        resume_sec = max(0, last_sec - _YOUTUBE_OVERLAP_SEC)
        cont_prompt = (
            f"{_TRANSCRIBE_PROMPT_VIDEO}{ctx_hint}"
            f"Continue the exact verbatim transcript starting from [{format_duration(resume_sec)}] "
            "to the end of the video, keeping original video timestamps."
        )
        try:
            more, status = _run_interaction(cont_prompt, include_mime=used_mime, use_model=used_model)
        except Exception:  # noqa: BLE001
            break
        if not more or len(more) < 40:
            break
        combined = _dedupe_transcript_overlap(combined, more)

    return combined.strip()


def _transcribe_media_file_via_gemini_rest(
    path: Path,
    *,
    mime_type: str,
    media_kind: str,
    title: str = "",
) -> str:
    prompt = _TRANSCRIBE_PROMPT_VIDEO if media_kind == "video" else _TRANSCRIBE_PROMPT_AUDIO
    if title:
        prompt += f"\nTitle: {title}\n"
    size = path.stat().st_size
    file_name = ""
    try:
        if size <= _INLINE_MAX_BYTES:
            b64 = base64.b64encode(path.read_bytes()).decode("ascii")
            media_part: dict[str, Any] = {"inline_data": {"mime_type": mime_type, "data": b64}}
        else:
            file_name, file_uri = _gemini_rest_upload_file(path, mime_type, title or path.name)
            media_part = {"file_data": {"mime_type": mime_type, "file_uri": file_uri}}

        last_err: Exception | None = None
        for model in _gemini_model_candidates():
            try:
                text, _ = _gemini_rest_generate(
                    parts=[media_part, {"text": prompt}],
                    model=model,
                    media_resolution="MEDIA_RESOLUTION_LOW" if media_kind == "video" else "",
                )
                if len(text) >= 20:
                    return text.strip()
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                continue
        raise IngestError(f"Gemini 音视频转写失败：{last_err}")
    finally:
        if file_name:
            _gemini_rest_delete_file(file_name)


def _transcribe_media_file_via_gemini_cli(
    path: Path,
    *,
    mime_type: str,
    media_kind: str,
    title: str = "",
) -> str:
    """通过 `gemini-api` CLI 转写本地/已下载音视频（优先 `transcribe --format srt`，大文件走 `files upload --wait`）。"""
    cli_path = settings.cli_resolved_for("gemini_api_cli")
    if not cli_path:
        raise IngestError("未找到 gemini-api CLI。")
    env = _gemini_cli_env()
    size = path.stat().st_size
    uploaded_name = ""
    try:
        target_ref = str(path)
        if size > _INLINE_MAX_BYTES:
            up = subprocess.run(
                [cli_path, "files", "upload", str(path), "--wait", "-o", "json", "--no-interactive"],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                timeout=settings.media_timeout,
                check=False,
            )
            if up.returncode != 0:
                raise IngestError(f"gemini-api files upload 失败：{(up.stderr or up.stdout)[:240]}")
            up_info = json.loads(up.stdout)
            uploaded_name = str(up_info.get("name") or (up_info.get("file") or {}).get("name") or "")
            target_ref = str(up_info.get("uri") or (up_info.get("file") or {}).get("uri") or uploaded_name)
            if not target_ref:
                raise IngestError("gemini-api files upload 未返回有效 URI。")

        with tempfile.TemporaryDirectory(prefix="rr-gapi-tr-") as td:
            out_srt = Path(td) / "out.srt"
            proc = subprocess.run(
                [cli_path, "transcribe", "-i", target_ref, "--format", "srt", "--out", str(out_srt), "--no-interactive"],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                timeout=settings.media_timeout,
                check=False,
            )
            if proc.returncode == 0 and out_srt.exists():
                raw_srt = out_srt.read_text(encoding="utf-8", errors="replace")
                parsed = parse_srt(raw_srt) or _clean(raw_srt)
                if len(parsed) >= 20:
                    return parsed

            # 回退到 `gemini-api generate` Interactions API
            prompt = _TRANSCRIBE_PROMPT_VIDEO if media_kind == "video" else _TRANSCRIBE_PROMPT_AUDIO
            if title:
                prompt += f"\nTitle: {title}\n"
            kind_key = "video" if media_kind == "video" else "audio"
            if uploaded_name:
                media_item: dict[str, Any] = {"type": kind_key, "uri": target_ref, "mime_type": mime_type}
            else:
                b64 = base64.b64encode(path.read_bytes()).decode("ascii")
                media_item = {"type": kind_key, "data": b64, "mime_type": mime_type}
            body: dict[str, Any] = {
                "stream": False,
                "store": False,
                "input": [media_item, {"type": "text", "text": prompt}],
                "generation_config": {"max_output_tokens": 32768},
            }
            model = (settings.media_transcribe_model or settings.gemini_api_cli_model or "gemini-4-hydrogen").strip()
            if model:
                body["model"] = model
            body_path = Path(td) / "body.json"
            body_path.write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")
            gproc = subprocess.run(
                [cli_path, "generate", "--body", f"@{body_path}", "--output-format", "json", "--no-interactive"],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                timeout=settings.media_timeout,
                check=False,
            )
            if gproc.returncode == 0:
                txt, _ = _gemini_cli_extract_interaction_text(gproc.stdout)
                if len(txt) >= 20:
                    return txt
            raise IngestError(f"gemini-api CLI 转写失败：{(gproc.stderr or proc.stderr or proc.stdout)[:260]}")
    finally:
        if uploaded_name:
            try:
                subprocess.run(
                    [cli_path, "files", "delete", uploaded_name, "--no-interactive"],
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    env=env,
                    timeout=20,
                    check=False,
                )
            except Exception:  # noqa: BLE001
                pass


def _transcribe_audio_via_openai_asr(path: Path, *, mime_type: str) -> str:
    """使用 OpenAI 兼容 `/audio/transcriptions` 接口（Whisper / Groq / SiliconFlow 等）转写音频。"""
    api_key = settings.asr_api_key or settings.openai_api_key
    if not api_key:
        raise IngestError("未配置 ASR_API_KEY 或 OPENAI_API_KEY。")
    url = settings.asr_api_url or f"{settings.openai_base_url.rstrip('/')}/audio/transcriptions"
    model = settings.asr_model or "whisper-1"

    def _call_one(chunk_path: Path, offset_sec: float = 0.0) -> str:
        with chunk_path.open("rb") as fp:
            files = {"file": (chunk_path.name, fp, mime_type)}
            data = {"model": model, "response_format": "verbose_json"}
            with httpx.Client(timeout=settings.media_timeout) as client:
                resp = client.post(url, headers={"Authorization": f"Bearer {api_key}"}, files=files, data=data)
                if resp.status_code == 400 and "verbose_json" in resp.text.lower():
                    fp.seek(0)
                    resp = client.post(
                        url,
                        headers={"Authorization": f"Bearer {api_key}"},
                        files={"file": (chunk_path.name, fp, mime_type)},
                        data={"model": model, "response_format": "json"},
                    )
        if resp.status_code >= 400:
            raise IngestError(f"语音转写接口返回 HTTP {resp.status_code}：{resp.text[:240]}")
        ctype = (resp.headers.get("content-type") or "").lower()
        if "json" in ctype:
            payload = resp.json()
            segs = payload.get("segments")
            if isinstance(segs, list) and segs:
                tuples = [
                    (float(s.get("start") or 0.0) + offset_sec, str(s.get("text") or "").strip())
                    for s in segs if isinstance(s, dict) and str(s.get("text") or "").strip()
                ]
                return format_segments_as_transcript(tuples)
            return _clean(str(payload.get("text") or ""))
        return _clean(resp.text)

    if path.stat().st_size <= _OPENAI_ASR_MAX_BYTES:
        return _call_one(path, 0.0)

    # 超过 24 MB：若本机装了 ffmpeg，自动按 15 分钟切片转写并拼接时间戳
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        mb = path.stat().st_size / (1024 * 1024)
        raise IngestError(
            f"音视频文件达 {mb:.1f} MB，超过 OpenAI 语音接口单次 25 MB 限制；"
            "请配置 GEMINI_API_KEY / gemini-api（原生支持最大 2 GB / 9.5 小时音频），或安装 ffmpeg 自动切片。"
        )
    seg_sec = 900
    with tempfile.TemporaryDirectory(prefix="rr-asr-split-") as td:
        pattern = str(Path(td) / "part_%03d.mp3")
        proc = subprocess.run(
            [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(path), "-vn",
             "-ac", "1", "-ar", "16000", "-b:a", "64k", "-f", "segment", "-segment_time", str(seg_sec), pattern],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
        parts = sorted(Path(td).glob("part_*.mp3"))
        if proc.returncode != 0 or not parts:
            raise IngestError(f"ffmpeg 切分长音频失败：{proc.stderr[:200]}")
        texts = [_call_one(p, i * seg_sec) for i, p in enumerate(parts)]
        return _clean("\n\n".join(t for t in texts if t))


def _transcribe_local_media_file(
    path: Path,
    *,
    mime_type: str,
    media_kind: str,
    title: str = "",
) -> tuple[str, str]:
    """按可用后端自动转写本地/已下载音视频文件；返回 `(transcript, extract_method)`。"""
    errors: list[str] = []

    if settings.gemini_api_key:
        try:
            txt = _transcribe_media_file_via_gemini_rest(path, mime_type=mime_type, media_kind=media_kind, title=title)
            return txt, "gemini_media"
        except Exception as exc:  # noqa: BLE001
            errors.append(f"Gemini REST：{exc}")

    if settings.cli_resolved_for("gemini_api_cli"):
        try:
            txt = _transcribe_media_file_via_gemini_cli(path, mime_type=mime_type, media_kind=media_kind, title=title)
            return txt, "gemini_cli_media"
        except Exception as exc:  # noqa: BLE001
            errors.append(f"Gemini API CLI：{exc}")

    if settings.asr_api_key or settings.openai_api_key:
        try:
            txt = _transcribe_audio_via_openai_asr(path, mime_type=mime_type)
            return txt, "openai_asr"
        except Exception as exc:  # noqa: BLE001
            errors.append(f"OpenAI 兼容 ASR：{exc}")

    if errors:
        raise IngestError(f"《{title or path.name}》云端音视频转写失败：{'；'.join(errors)}")
    raise IngestError(
        f"已识别《{title or path.name}》为音视频内容，但未找到可用的字幕/文字稿，且服务端尚未配置云端转写能力。"
        "请在网页「⚙ 设置 → API 密钥」弹窗中配置 GEMINI_API_KEY、OPENAI_API_KEY 或 ASR_API_KEY（立即生效、无需重启）后重试。"
    )


# ---------------------------------------------------------------- 媒体站点 Cookies（只写文件 / .env）
def _resolve_cookies_file() -> str:
    from . import runtime

    p = runtime.effective_cookies_file(settings)
    return str(p) if p is not None else ""


def _load_cookie_jar() -> http.cookiejar.CookieJar | None:
    """将 Netscape cookies.txt（含 #HttpOnly_ 条目如 B 站 SESSDATA）加载为严格按域名隔离的 CookieJar。"""
    from . import runtime

    path_str = _resolve_cookies_file()
    if not path_str:
        return None
    try:
        rows = runtime._parse_netscape_lines(Path(path_str).read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return None
    if not rows:
        return None
    jar = http.cookiejar.CookieJar()
    for raw_dom, flag, cpath, secure_s, exp_s, name, val in rows:
        dom = raw_dom.removeprefix("#HttpOnly_")
        include_sub = flag.upper() == "TRUE"
        if include_sub and not dom.startswith("."):
            dom = "." + dom
        initial_dot = dom.startswith(".")
        domain_specified = initial_dot or include_sub
        try:
            exp = int(exp_s)
            expires = exp if exp > 0 else None
        except ValueError:
            expires = None
        ck = http.cookiejar.Cookie(
            version=0,
            name=name,
            value=val,
            port=None,
            port_specified=False,
            domain=dom,
            domain_specified=domain_specified,
            domain_initial_dot=initial_dot,
            path=cpath or "/",
            path_specified=True,
            secure=(secure_s.upper() == "TRUE"),
            expires=expires,
            discard=False,
            comment=None,
            comment_url=None,
            rest={"HttpOnly": None} if raw_dom.startswith("#HttpOnly_") else {},
            rfc2109=False,
        )
        jar.set_cookie(ck)
    return jar


# ---------------------------------------------------------------- yt-dlp 统一封装
def _ytdlp_base_opts() -> dict[str, Any]:
    opts: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "skip_download": True,
        "socket_timeout": 25,
        "extractor_retries": 1,
    }
    cookiefile = _resolve_cookies_file()
    if cookiefile:
        opts["cookiefile"] = cookiefile
    return opts


def _ytdlp_probe(url: str) -> dict[str, Any] | None:
    """用 yt-dlp 非下载探测元数据与可用字幕轨道；失败静默返回 None。"""
    try:
        import yt_dlp  # type: ignore[import-not-found]
    except ImportError:
        return None
    try:
        with yt_dlp.YoutubeDL(_ytdlp_base_opts()) as ydl:
            info = ydl.extract_info(url, download=False)
            return info if isinstance(info, dict) else None
    except Exception:  # noqa: BLE001
        return None


def _pick_caption_track(
    sub_map: dict[str, list[dict[str, Any]]] | None,
    *,
    orig_lang: str = "",
) -> tuple[str, str, str] | None:
    """从 yt-dlp `subtitles` / `automatic_captions` 字典中挑选最佳轨道，返回 `(url, ext, lang)`。"""
    if not isinstance(sub_map, dict) or not sub_map:
        return None

    lang_order: list[str] = []
    if orig_lang:
        lang_order.append(orig_lang)
        lang_order.append(orig_lang.split("-")[0])
    lang_order.extend(["zh-Hans", "zh-CN", "zh-Hant", "zh", "en", "en-US", "en-GB", "en-orig"])

    ordered_keys: list[str] = []
    lower_map = {k.lower(): k for k in sub_map}
    for pref in lang_order:
        k = lower_map.get(pref.lower())
        if k and k not in ordered_keys:
            ordered_keys.append(k)
    for k in sub_map:
        if k not in ordered_keys and k.lower() != "live_chat":
            ordered_keys.append(k)

    ext_rank = {"json3": 0, "vtt": 1, "srt": 2, "srv3": 3, "srv2": 4, "srv1": 5, "ttml": 6}
    for lang in ordered_keys:
        tracks = sub_map.get(lang) or []
        valid = [t for t in tracks if isinstance(t, dict) and t.get("url")]
        if not valid:
            continue
        valid.sort(key=lambda t: ext_rank.get(str(t.get("ext") or "").lower(), 99))
        best = valid[0]
        return str(best["url"]), str(best.get("ext") or "").lower(), lang
    return None


def _fetch_and_parse_caption(
    track_url: str,
    ext: str,
    *,
    chapters: list[dict[str, Any]] | None = None,
    headers: dict[str, str] | None = None,
) -> str:
    with httpx.Client(follow_redirects=True, timeout=30, headers=_media_headers(headers), cookies=_load_cookie_jar()) as client:
        resp = client.get(track_url)
        resp.raise_for_status()
        raw_text = resp.text
    if ext == "json3" or raw_text.lstrip().startswith("{"):
        try:
            data = json.loads(raw_text)
            if "events" in data:
                return parse_yt_json3(data, chapters=chapters)
            if "body" in data:
                return parse_bilibili_subtitle_json(data, chapters=chapters)
            if "segments" in data:
                return parse_podcast_json_transcript(data)
        except ValueError:
            pass
    if ext == "vtt" or raw_text.lstrip().upper().startswith("WEBVTT"):
        return parse_vtt(raw_text, chapters=chapters)
    if ext == "srt" or ("-->" in raw_text[:400] and not raw_text.lstrip().startswith("<")):
        return parse_srt(raw_text, chapters=chapters)
    if raw_text.lstrip().startswith("<"):
        return parse_xml_captions(raw_text, chapters=chapters)
    return _clean(raw_text)


def _ytdlp_download_audio(url: str) -> tuple[Path, str]:
    """用 yt-dlp 下载体积受控的纯音轨（低内存流式落盘），返回 `(temp_path, mime_type)`。"""
    try:
        import yt_dlp  # type: ignore[import-not-found]
    except ImportError as exc:
        raise IngestError("服务器未安装 yt-dlp，无法抓取该平台的音轨。") from exc

    limit_bytes = int(settings.media_max_download_mb) * 1024 * 1024
    td = Path(tempfile.mkdtemp(prefix="rr-ytdlp-"))
    outtmpl = str(td / "audio.%(ext)s")
    opts = _ytdlp_base_opts()
    opts.update({
        "skip_download": False,
        "format": "bestaudio[ext=m4a]/bestaudio[ext=mp3]/bestaudio[ext=webm]/bestaudio/worst",
        "outtmpl": outtmpl,
        "max_filesize": limit_bytes,
        "http_chunk_size": 1024 * 1024,
    })
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])
        files = [f for f in td.iterdir() if f.is_file() and f.stat().st_size > 0]
        if not files:
            raise IngestError("yt-dlp 未下载到有效音频文件（可能超过体积上限或被源站拦截）。")
        chosen = files[0]
        if chosen.stat().st_size > limit_bytes:
            raise IngestError(f"下载到的音轨超过 {settings.media_max_download_mb} MB 上限。")
        # 移到独立临时文件后清理目录
        final_fd, final_name = tempfile.mkstemp(prefix="rr-audio-", suffix=chosen.suffix or ".m4a")
        os.close(final_fd)
        final_path = Path(final_name)
        shutil.move(str(chosen), str(final_path))
        return final_path, _guess_mime(final_path.name, "audio/mp4")
    except IngestError:
        raise
    except Exception as exc:  # noqa: BLE001
        msg = re.sub(r"[\r\n]+", " ", str(exc)).strip()
        raise IngestError(f"音轨下载失败：{msg}") from exc
    finally:
        shutil.rmtree(td, ignore_errors=True)


# ---------------------------------------------------------------- 平台提取器：YouTube
def _fetch_youtube_oembed(canonical_url: str) -> dict[str, str]:
    """YouTube 官方 oEmbed 接口（轻量、不触发登录墙、云主机 IP 也能稳定拿真实标题与频道名）。"""
    try:
        with httpx.Client(follow_redirects=True, timeout=15, headers=_media_headers()) as client:
            r = client.get("https://www.youtube.com/oembed", params={"url": canonical_url, "format": "json"})
            if r.status_code == 200:
                d = r.json()
                return {
                    "title": str(d.get("title") or "").strip(),
                    "author": str(d.get("author_name") or "").strip(),
                }
    except Exception:  # noqa: BLE001
        pass
    return {}


def _extract_balanced_json(text: str, marker: str) -> dict[str, Any] | None:
    idx = text.find(marker)
    if idx < 0:
        return None
    start = text.find("{", idx + len(marker))
    if start < 0:
        return None
    depth = 0
    in_str = False
    esc = False
    for i in range(start, min(len(text), start + 600_000)):
        ch = text[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(text[start:i + 1])
                except ValueError:
                    return None
    return None


def _probe_youtube_watch_html(canonical_url: str) -> dict[str, Any]:
    """轻量读取 watch HTML 中的 ytInitialPlayerResponse（若遇云主机 LOGIN_REQUIRED 则优雅返回空字幕）。"""
    try:
        with httpx.Client(follow_redirects=True, timeout=20, headers=_media_headers(), cookies=_load_cookie_jar()) as client:
            r = client.get(canonical_url)
            if r.status_code != 200:
                return {}
            player = _extract_balanced_json(r.text, "var ytInitialPlayerResponse =")
            if not player:
                return {}
            vd = player.get("videoDetails") or {}
            caps = ((player.get("captions") or {}).get("playerCaptionsTracklistRenderer") or {}).get("captionTracks") or []
            return {
                "title": str(vd.get("title") or "").strip(),
                "author": str(vd.get("author") or "").strip(),
                "duration_sec": int(vd["lengthSeconds"]) if str(vd.get("lengthSeconds") or "").isdigit() else None,
                "description": str(vd.get("shortDescription") or "").strip(),
                "caption_tracks": caps if isinstance(caps, list) else [],
                "playability_status": str((player.get("playabilityStatus") or {}).get("status") or ""),
            }
    except Exception:  # noqa: BLE001
        return {}


def _extract_youtube(url: str, info: dict[str, Any]) -> Document:
    canonical_url = info["canonical_url"]
    cached = _load_media_cache(canonical_url)
    if cached is not None:
        cached.source = url
        return cached

    # 1. 多源元数据融合，保证 100% 拿到真实视频标题与频道名
    oembed = _fetch_youtube_oembed(canonical_url)
    title = oembed.get("title") or ""
    author = oembed.get("author") or ""
    duration_sec: int | None = None
    description = ""
    chapters: list[dict[str, Any]] = []
    transcript = ""
    extract_method = ""

    # 2. 尝试 yt-dlp 探测元数据 + 零成本字幕
    ydl_info = _ytdlp_probe(canonical_url)
    if ydl_info:
        if _is_generic_shell_title(title) and ydl_info.get("title"):
            title = str(ydl_info["title"]).strip()
        if not author:
            author = str(ydl_info.get("uploader") or ydl_info.get("channel") or "").strip()
        if ydl_info.get("duration"):
            duration_sec = int(ydl_info["duration"])
        if ydl_info.get("description"):
            description = str(ydl_info["description"]).strip()
        if isinstance(ydl_info.get("chapters"), list) and ydl_info["chapters"]:
            chapters = ydl_info["chapters"]
        elif description:
            chapters = _extract_chapters_from_description(description)

        orig_lang = str(ydl_info.get("language") or "")
        for key, method_name in (("subtitles", "subtitles"), ("automatic_captions", "auto_subtitles")):
            picked = _pick_caption_track(ydl_info.get(key), orig_lang=orig_lang)
            if picked:
                try:
                    cand = _fetch_and_parse_caption(picked[0], picked[1], chapters=chapters)
                    if len(cand) >= 100:
                        transcript = cand
                        extract_method = method_name
                        break
                except Exception:  # noqa: BLE001
                    continue

    # 3. 轻量 watch HTML 补充元数据与字幕轨道（若上一步未命中字幕）
    watch_info: dict[str, Any] = {}
    if not transcript or not duration_sec or _is_generic_shell_title(title):
        watch_info = _probe_youtube_watch_html(canonical_url)
        if _is_generic_shell_title(title) and watch_info.get("title"):
            title = watch_info["title"]
        if not author and watch_info.get("author"):
            author = watch_info["author"]
        if not duration_sec and watch_info.get("duration_sec"):
            duration_sec = watch_info["duration_sec"]
        if not description and watch_info.get("description"):
            description = watch_info["description"]
        if not chapters and description:
            chapters = _extract_chapters_from_description(description)
        if not transcript and watch_info.get("caption_tracks"):
            # 优先非自动（无 kind=asr）字幕
            tracks = sorted(
                [t for t in watch_info["caption_tracks"] if isinstance(t, dict) and t.get("baseUrl")],
                key=lambda t: (1 if t.get("kind") == "asr" else 0),
            )
            for tr in tracks[:3]:
                base_u = str(tr["baseUrl"])
                sep = "&" if "?" in base_u else "?"
                try:
                    cand = _fetch_and_parse_caption(f"{base_u}{sep}fmt=json3", "json3", chapters=chapters)
                    if len(cand) >= 100:
                        transcript = cand
                        extract_method = "auto_subtitles" if tr.get("kind") == "asr" else "subtitles"
                        break
                except Exception:  # noqa: BLE001
                    continue

    # 4. 第二层：官方 Gemini 原生 YouTube URL 直读（Google 服务端读取，不受云主机 IP 验证影响！）
    fallback_errors: list[str] = []
    if not transcript and settings.gemini_api_key:
        try:
            transcript = _transcribe_youtube_via_gemini_rest(
                canonical_url, title=title, author=author, duration_sec=duration_sec
            )
            extract_method = "gemini_youtube"
        except Exception as exc:  # noqa: BLE001
            fallback_errors.append(f"Gemini REST：{exc}")

    if not transcript and settings.cli_resolved_for("gemini_api_cli"):
        try:
            transcript = _transcribe_youtube_via_gemini_cli(canonical_url, title=title, author=author)
            extract_method = "gemini_cli_youtube"
        except Exception as exc:  # noqa: BLE001
            fallback_errors.append(f"Gemini API CLI：{exc}")

    # 5. 第三层：yt-dlp 下载纯音轨 + 云端 ASR（例如仅配置了 OPENAI_API_KEY / ASR_API_KEY + cookies）
    if not transcript and (settings.asr_api_key or settings.openai_api_key or settings.gemini_api_key or settings.cli_resolved_for("gemini_api_cli")):
        audio_path: Path | None = None
        try:
            audio_path, mime = _ytdlp_download_audio(canonical_url)
            transcript, extract_method = _transcribe_local_media_file(
                audio_path, mime_type=mime, media_kind="audio", title=title or info["video_id"]
            )
        except Exception as exc:  # noqa: BLE001
            fallback_errors.append(f"音轨抓取转写：{exc}")
        finally:
            if audio_path is not None:
                audio_path.unlink(missing_ok=True)

    real_title = title if not _is_generic_shell_title(title) else f"YouTube 视频 {info['video_id']}"
    if not transcript:
        hint = "；".join(fallback_errors) if fallback_errors else (
            "该服务器 IP 触发了 YouTube 字幕访问验证，且尚未配置云端视频转写通道"
        )
        raise IngestError(
            f"已识别 YouTube 视频《{real_title}》"
            + (f"（频道：{author}）" if author else "")
            + f"，但未能提取字幕或转写正文：{hint}。"
            "解决方案：① 在右上角「⚙ 设置 → API 密钥 → GEMINI_API_KEY」弹窗填入有效密钥（立即生效、无需重启，推荐由 Google 原生直读公开 YouTube 视频）；"
            "② 或在「⚙ 设置 → 媒体站点 Cookies（YouTube / B站）」弹窗上传/粘贴 Cookies 读取原站字幕；③ 或直接下载 .srt/.vtt 字幕文件后在“文件”栏上传。"
        )

    extra_meta = {"video_id": info["video_id"]}
    if info.get("start_sec"):
        extra_meta["url_timestamp"] = format_duration(info["start_sec"])
    doc = _assemble_media_document(
        title=real_title,
        source=url,
        media_type="video",
        transcript=transcript,
        platform_label="YouTube",
        canonical_url=canonical_url,
        author=author,
        duration_sec=duration_sec,
        description=description,
        chapters=chapters,
        extract_method=extract_method,
        extra_meta=extra_meta,
    )
    _save_media_cache(canonical_url, doc)
    return doc


# ---------------------------------------------------------------- 平台提取器：Bilibili
def _bilibili_cdn_rank(u: str) -> tuple[int, int]:
    """海外/云服务器优先走 upos/akamai 官方镜像，避开易返回 HTTP 567 的 mcdn P2P 节点。"""
    low = (u or "").lower()
    if "mcdn.bilivideo" in low or ".pcdn." in low:
        return (2, len(low))
    if "akamaized.net" in low or "mirrorcosov" in low or "upos-" in low:
        return (0, len(low))
    return (1, len(low))


def _bilibili_download_audio(
    *,
    bvid: str = "",
    aid: str = "",
    cid: int = 0,
    headers: dict[str, str] | None = None,
) -> tuple[Path, str]:
    """通过 B 站官方 playurl 接口下载低码率纯音轨（优先 upos/Akamai 镜像，避开 mcdn 567 拦截）。"""
    if not cid or (not bvid and not aid):
        raise IngestError("缺少 B 站视频 cid，无法请求 playurl 音轨。")
    bili_hdrs = {"Referer": "https://www.bilibili.com/", "Origin": "https://www.bilibili.com"}
    if headers:
        bili_hdrs.update(headers)
    base_params: dict[str, Any] = {"cid": cid, "qn": 32}
    if bvid:
        base_params["bvid"] = bvid
    else:
        base_params["avid"] = aid

    candidates: list[tuple[str, str, str]] = []  # (url, suffix, mime)
    jar = _load_cookie_jar()
    with httpx.Client(follow_redirects=True, timeout=20, headers=_media_headers(bili_hdrs), cookies=jar) as client:
        # 1. 优先 DASH 纯音频轨（体积小、人声清晰、不下载视频画面）
        try:
            r = client.get("https://api.bilibili.com/x/player/playurl", params={**base_params, "fnval": 16})
            if r.status_code == 200:
                dash = ((r.json() or {}).get("data") or {}).get("dash") or {}
                audios = [a for a in (dash.get("audio") or []) if isinstance(a, dict)]
                audios.sort(key=lambda a: int(a.get("bandwidth") or 10**9))
                for a in audios[:3]:
                    urls = [a.get("baseUrl") or a.get("base_url")] + list(a.get("backupUrl") or a.get("backup_url") or [])
                    valid = sorted({str(u).strip() for u in urls if u}, key=_bilibili_cdn_rank)
                    for u in valid:
                        candidates.append((u, ".m4a", "audio/mp4"))
        except Exception:  # noqa: BLE001
            pass

        # 2. 兜底单文件 HTML5 MP4（durl）
        if not candidates:
            try:
                r2 = client.get(
                    "https://api.bilibili.com/x/player/playurl",
                    params={**base_params, "fnval": 1, "platform": "html5"},
                )
                if r2.status_code == 200:
                    durls = ((r2.json() or {}).get("data") or {}).get("durl") or []
                    for d in durls[:1]:
                        if not isinstance(d, dict):
                            continue
                        urls = [d.get("url")] + list(d.get("backup_url") or [])
                        valid = sorted({str(u).strip() for u in urls if u}, key=_bilibili_cdn_rank)
                        for u in valid:
                            candidates.append((u, ".mp4", "video/mp4"))
            except Exception:  # noqa: BLE001
                pass

    if not candidates:
        raise IngestError("B 站 playurl 接口未返回可用的音视频流地址。")

    last_err: Exception | None = None
    seen: set[str] = set()
    for stream_url, suffix, mime in candidates:
        if stream_url in seen:
            continue
        seen.add(stream_url)
        try:
            path, _ = _stream_download_ranged_to_temp(stream_url, suffix=suffix, headers=bili_hdrs)
            return path, mime
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            continue
    raise IngestError(f"所有 B 站音轨镜像均下载失败：{last_err}")


def _extract_bilibili(url: str, info: dict[str, Any]) -> Document:
    resolved_url = url
    bvid = info.get("bvid") or ""
    aid = info.get("aid") or ""
    part_no = int(info.get("part") or 1)
    jar = _load_cookie_jar()

    # b23.tv 短链解析
    if not bvid and not aid:
        try:
            with httpx.Client(follow_redirects=True, timeout=20, headers=_media_headers(), cookies=jar) as client:
                r = client.get(url)
                resolved_url = str(r.url)
            m_bv = _BILI_BV_RE.search(resolved_url)
            m_av = _BILI_AV_RE.search(resolved_url)
            bvid = m_bv.group(1) if m_bv else ""
            aid = m_av.group(1) if m_av else ""
        except Exception:  # noqa: BLE001
            pass

    canonical_url = f"https://www.bilibili.com/video/{bvid}" if bvid else resolved_url
    if part_no > 1:
        canonical_url += f"?p={part_no}"

    cached = _load_media_cache(canonical_url)
    if cached is not None:
        cached.source = url
        return cached

    title, author, description = "", "", ""
    duration_sec: int | None = None
    cid = 0
    transcript, extract_method = "", ""
    bili_headers = {"Referer": "https://www.bilibili.com/"}
    view_http_status = 0

    # 1. B站公开 view API 拿真实标题、UP主、简介、分P cid 与字幕列表（带用户 Cookies 时可同时解锁免费 AI 字幕与绕开未登录 412）
    if bvid or aid:
        params = {"bvid": bvid} if bvid else {"aid": aid}
        try:
            with httpx.Client(follow_redirects=True, timeout=20, headers=_media_headers(bili_headers), cookies=jar) as client:
                vr = client.get("https://api.bilibili.com/x/web-interface/view", params=params)
                view_http_status = vr.status_code
                if vr.status_code == 200:
                    vd = (vr.json() or {}).get("data") or {}
                    title = str(vd.get("title") or "").strip()
                    author = str((vd.get("owner") or {}).get("name") or "").strip()
                    description = str(vd.get("desc") or "").strip()
                    duration_sec = int(vd.get("duration") or 0) or None
                    pages = vd.get("pages") or []
                    if pages and 1 <= part_no <= len(pages):
                        pg = pages[part_no - 1]
                        cid = int(pg.get("cid") or vd.get("cid") or 0)
                        if len(pages) > 1 and pg.get("part"):
                            title = f"{title}（P{part_no}：{pg['part']}）"
                        if pg.get("duration"):
                            duration_sec = int(pg["duration"])
                    else:
                        cid = int(vd.get("cid") or 0)

                    # CC / AI 字幕检查（view.subtitle.list + player/v2，带登录态 Cookie 时可直接返回免费 ai-zh 字幕）
                    sub_list = list((vd.get("subtitle") or {}).get("list") or [])
                    if not sub_list and cid and bvid:
                        pr = client.get("https://api.bilibili.com/x/player/v2", params={"bvid": bvid, "cid": cid})
                        if pr.status_code == 200:
                            sub_list = list((((pr.json() or {}).get("data") or {}).get("subtitle") or {}).get("subtitles") or [])
                    for item in sub_list:
                        sub_u = str(item.get("subtitle_url") or "").strip()
                        if not sub_u:
                            continue
                        if sub_u.startswith("//"):
                            sub_u = "https:" + sub_u
                        try:
                            sr = client.get(sub_u)
                            if sr.status_code == 200:
                                cand = parse_bilibili_subtitle_json(sr.json())
                                if len(cand) >= 60:
                                    transcript = cand
                                    extract_method = "bilibili_cc"
                                    break
                        except Exception:  # noqa: BLE001
                            continue
        except Exception:  # noqa: BLE001
            pass

    # 2. 回退到 yt-dlp（字幕 → 音轨转写）
    chapters = _extract_chapters_from_description(description)
    if not transcript:
        ydl_info = _ytdlp_probe(canonical_url)
        if ydl_info:
            if not title and ydl_info.get("title"):
                title = str(ydl_info["title"]).strip()
            if not author and ydl_info.get("uploader"):
                author = str(ydl_info["uploader"]).strip()
            if not duration_sec and ydl_info.get("duration"):
                duration_sec = int(ydl_info["duration"])
            for key, mname in (("subtitles", "subtitles"), ("automatic_captions", "auto_subtitles")):
                picked = _pick_caption_track(ydl_info.get(key))
                if picked:
                    try:
                        cand = _fetch_and_parse_caption(picked[0], picked[1], chapters=chapters, headers=bili_headers)
                        if len(cand) >= 60:
                            transcript = cand
                            extract_method = mname
                            break
                    except Exception:  # noqa: BLE001
                        continue

    if not transcript:
        audio_path: Path | None = None
        dl_errors: list[str] = []
        try:
            if cid and (bvid or aid):
                try:
                    audio_path, mime = _bilibili_download_audio(bvid=bvid, aid=aid, cid=cid, headers=bili_headers)
                except Exception as exc:  # noqa: BLE001
                    dl_errors.append(f"B站 playurl 音轨：{exc}")
            if audio_path is None:
                try:
                    audio_path, mime = _ytdlp_download_audio(canonical_url)
                except Exception as exc:  # noqa: BLE001
                    dl_errors.append(f"yt-dlp 音轨：{exc}")
            if audio_path is None:
                real_name = title or bvid or url
                is_412 = view_http_status == 412 or any("412" in e for e in dl_errors)
                hint_412 = (
                    "原因：B 站对当前云服务器 IP 的未登录访问触发了 HTTP 412 风控拦截。"
                    "解决方案：① 在网页「⚙ 设置 → 媒体站点 Cookies（YouTube / B站）」弹窗粘贴或上传您自己的 B 站 Cookies（如浏览器里的 SESSDATA=...; buvid3=...，只写 0600 保存、不入 Git、立即生效，且能自动解锁 B 站免费 AI 字幕）；"
                    "② 或在本机下载音频/视频/字幕文件后通过「文件」栏直接上传。"
                    if is_412 else ""
                )
                raise IngestError(
                    f"已识别 B 站视频《{real_name}》"
                    + (f"（UP主：{author}）" if author else "")
                    + f"，该视频无公开 CC 字幕且音轨下载失败：{'；'.join(dl_errors)}。"
                    + (f" {hint_412}" if hint_412 else "")
                )
            transcript, extract_method = _transcribe_local_media_file(
                audio_path, mime_type=mime, media_kind="audio", title=title or bvid or url
            )
        finally:
            if audio_path is not None:
                audio_path.unlink(missing_ok=True)

    doc = _assemble_media_document(
        title=title or bvid or url,
        source=url,
        media_type="video",
        transcript=transcript,
        platform_label="Bilibili",
        canonical_url=canonical_url,
        author=author,
        duration_sec=duration_sec,
        description=description,
        chapters=chapters,
        extract_method=extract_method,
        extra_meta={"bvid": bvid} if bvid else None,
    )
    _save_media_cache(canonical_url, doc)
    return doc


# ---------------------------------------------------------------- 平台提取器：小宇宙播客
def _extract_xiaoyuzhou(url: str, info: dict[str, Any]) -> Document:
    canonical_url = info["canonical_url"]
    cached = _load_media_cache(canonical_url)
    if cached is not None:
        cached.source = url
        return cached

    try:
        with httpx.Client(follow_redirects=True, timeout=30, headers=_media_headers()) as client:
            resp = client.get(canonical_url)
            resp.raise_for_status()
            html = resp.text
    except httpx.HTTPError as exc:
        raise IngestError(f"无法获取小宇宙播客页面：{exc}") from exc

    soup = BeautifulSoup(html, "lxml")
    title, author, shownotes, audio_url = "", "", "", ""
    duration_sec: int | None = None

    nd_tag = soup.find("script", id="__NEXT_DATA__")
    if nd_tag and nd_tag.string:
        try:
            nd = json.loads(nd_tag.string)
            ep = (((nd.get("props") or {}).get("pageProps") or {}).get("episode")) or {}
            if isinstance(ep, dict):
                title = str(ep.get("title") or "").strip()
                pod = ep.get("podcast") if isinstance(ep.get("podcast"), dict) else {}
                author = str(pod.get("title") or pod.get("author") or "").strip()
                if ep.get("duration"):
                    duration_sec = int(ep["duration"])
                raw_notes = str(ep.get("shownotes") or ep.get("description") or "")
                if raw_notes:
                    _, shownotes = _html_to_text(raw_notes, prefer_main=False)
                enc = ep.get("enclosure") if isinstance(ep.get("enclosure"), dict) else {}
                media_src = ((ep.get("media") or {}).get("source")) if isinstance(ep.get("media"), dict) else {}
                audio_url = str(enc.get("url") or (media_src or {}).get("url") or "").strip()
        except ValueError:
            pass

    if not title:
        og_t = soup.find("meta", property="og:title")
        title = str(og_t.get("content") or "").strip() if og_t else ""
    if not audio_url:
        og_a = soup.find("meta", property="og:audio")
        audio_url = str(og_a.get("content") or "").strip() if og_a else ""
    if not shownotes:
        og_d = soup.find("meta", property="og:description")
        shownotes = str(og_d.get("content") or "").strip() if og_d else ""

    if not audio_url:
        raise IngestError(f"已解析小宇宙播客《{title or canonical_url}》，但未找到可公开访问的音频地址（可能为付费单集）。")

    ext = Path(urlparse(audio_url).path).suffix.lower() or ".m4a"
    audio_path: Path | None = None
    try:
        audio_path, ctype = _stream_download_to_temp(audio_url, suffix=ext)
        mime = ctype if ctype.startswith("audio/") else _guess_mime(audio_url, "audio/mp4")
        transcript, extract_method = _transcribe_local_media_file(
            audio_path, mime_type=mime, media_kind="audio", title=title or canonical_url
        )
    finally:
        if audio_path is not None:
            audio_path.unlink(missing_ok=True)

    doc = _assemble_media_document(
        title=title or canonical_url,
        source=url,
        media_type="audio",
        transcript=transcript,
        platform_label="小宇宙",
        canonical_url=canonical_url,
        author=author,
        duration_sec=duration_sec,
        description=shownotes,
        chapters=_extract_chapters_from_description(shownotes),
        extract_method=extract_method,
    )
    _save_media_cache(canonical_url, doc)
    return doc


# ---------------------------------------------------------------- 平台提取器：Apple Podcasts & Podcast RSS
def _norm_match(s: str) -> str:
    return re.sub(r"[\W_]+", "", (s or "").lower())


def _extract_apple_podcasts(url: str, info: dict[str, Any]) -> Document:
    canonical_url = info["canonical_url"]
    cached = _load_media_cache(canonical_url)
    if cached is not None:
        cached.source = url
        return cached

    show_id = info["show_id"]
    ep_id = info.get("episode_id") or ""
    feed_url, show_name, artist_name = "", "", ""
    target_ep_title = ""

    # 1. iTunes Lookup API 拿官方 RSS feedUrl
    try:
        with httpx.Client(follow_redirects=True, timeout=20, headers=_media_headers()) as client:
            r = client.get("https://itunes.apple.com/lookup", params={"id": show_id, "entity": "podcast"})
            if r.status_code == 200:
                results = (r.json() or {}).get("results") or []
                if results:
                    feed_url = str(results[0].get("feedUrl") or "").strip()
                    show_name = str(results[0].get("collectionName") or "").strip()
                    artist_name = str(results[0].get("artistName") or "").strip()
            # 若带有 ?i=episode_id，尝试查具体单集标题以在 RSS 中精确匹配
            if ep_id:
                r2 = client.get("https://itunes.apple.com/lookup", params={"id": ep_id, "entity": "podcastEpisode"})
                if r2.status_code == 200:
                    res2 = (r2.json() or {}).get("results") or []
                    if res2:
                        target_ep_title = str(res2[0].get("trackName") or "").strip()
                        if not feed_url:
                            feed_url = str(res2[0].get("feedUrl") or "").strip()
    except Exception:  # noqa: BLE001
        pass

    if not feed_url:
        raise IngestError(f"未能获取该 Apple Podcasts 节目（id={show_id}）的 RSS 源地址。")

    try:
        with httpx.Client(follow_redirects=True, timeout=30, headers=_media_headers()) as client:
            rf = client.get(feed_url)
            rf.raise_for_status()
            rss_xml = rf.text
    except httpx.HTTPError as exc:
        raise IngestError(f"无法读取播客 RSS 源（{feed_url}）：{exc}") from exc

    doc = extract_podcast_rss_from_xml(
        rss_xml,
        source_url=url,
        canonical_url=canonical_url,
        platform_label="Apple Podcasts",
        match_episode_title=target_ep_title,
        match_episode_id=ep_id,
        fallback_author=artist_name or show_name,
    )
    _save_media_cache(canonical_url, doc)
    return doc


def is_podcast_rss_xml(xml_text: str) -> bool:
    head = (xml_text or "").lstrip()[:2000].lower()
    if not (head.startswith("<?xml") or "<rss" in head or "<feed" in head):
        return False
    low = xml_text[:50_000].lower()
    return ("<enclosure" in low and ("audio/" in low or "video/" in low)) or "podcast:transcript" in low


def extract_podcast_rss_from_xml(
    xml_text: str,
    source_url: str,
    *,
    canonical_url: str = "",
    platform_label: str = "Podcast RSS",
    match_episode_title: str = "",
    match_episode_id: str = "",
    fallback_author: str = "",
) -> Document:
    """解析 Podcast RSS / Atom XML：优先零额度读取 `<podcast:transcript>`，否则下载音频转写。"""
    cache_key = canonical_url or source_url
    cached = _load_media_cache(cache_key)
    if cached is not None:
        cached.source = source_url
        return cached

    try:
        root = ET.fromstring(xml_text.strip())
    except ET.ParseError as exc:
        raise IngestError(f"播客 RSS XML 解析失败：{exc}") from exc

    def _find_child(el: ET.Element, *local_names: str) -> ET.Element | None:
        targets = {n.lower() for n in local_names}
        for child in el:
            if child.tag.split("}")[-1].lower() in targets:
                return child
        return None

    def _find_children(el: ET.Element, *local_names: str) -> list[ET.Element]:
        targets = {n.lower() for n in local_names}
        return [c for c in el if c.tag.split("}")[-1].lower() in targets]

    ch_el = _find_child(root, "channel")
    channel = ch_el if ch_el is not None else root
    show_title_el = _find_child(channel, "title")
    show_author_el = _find_child(channel, "author")
    show_title = (show_title_el.text or "").strip() if show_title_el is not None else ""
    author = (show_author_el.text or "").strip() if show_author_el is not None else ""
    author = author or show_title or fallback_author

    items = _find_children(channel, "item") or _find_children(channel, "entry")
    if not items:
        raise IngestError("播客 RSS 中没有找到单集条目。")

    # 匹配指定单集（默认取最新一集）
    chosen = items[0]
    if match_episode_title or match_episode_id:
        norm_target = _norm_match(match_episode_title)
        for it in items:
            t_el = _find_child(it, "title")
            g_el = _find_child(it, "guid", "id")
            it_title = (t_el.text or "").strip() if t_el is not None else ""
            it_guid = (g_el.text or "").strip() if g_el is not None else ""
            if match_episode_id and match_episode_id in it_guid:
                chosen = it
                break
            if norm_target and it_title and (norm_target == _norm_match(it_title) or norm_target in _norm_match(it_title)):
                chosen = it
                break

    ep_title_el = _find_child(chosen, "title")
    ep_title = (ep_title_el.text or "").strip() if ep_title_el is not None else (show_title or source_url)
    dur_el = _find_child(chosen, "duration")
    duration_sec = parse_iso8601_duration(dur_el.text if dur_el is not None else None)
    desc_el = _find_child(chosen, "encoded", "description", "summary")
    shownotes = ""
    if desc_el is not None and desc_el.text:
        _, shownotes = _html_to_text(desc_el.text, prefer_main=False)

    # 1. Podcasting 2.0 `<podcast:transcript>`（零额度优先！）
    transcript, extract_method = "", ""
    tr_els = _find_children(chosen, "transcript")
    tr_rank = {"text/vtt": 0, "application/srt": 1, "application/x-subrip": 2, "text/plain": 3, "application/json": 4, "text/html": 5}
    tr_els.sort(key=lambda e: tr_rank.get(str(e.attrib.get("type") or "").lower(), 99))
    for tr in tr_els:
        tu = str(tr.attrib.get("url") or "").strip()
        tt = str(tr.attrib.get("type") or "").lower()
        if not tu:
            continue
        try:
            ext = "vtt" if "vtt" in tt else ("srt" if "srt" in tt or "subrip" in tt else ("json3" if "json" in tt else "txt"))
            if "html" in tt:
                with httpx.Client(follow_redirects=True, timeout=25, headers=_media_headers()) as client:
                    _, cand = _html_to_text(client.get(tu).text, prefer_main=False)
            else:
                cand = _fetch_and_parse_caption(tu, ext)
            if len(cand) >= 80:
                transcript = cand
                extract_method = "podcast_transcript"
                break
        except Exception:  # noqa: BLE001
            continue

    # 2. 回退到 `<enclosure>` 音视频下载 + 云端转写
    media_type = "audio"
    if not transcript:
        enc_el = _find_child(chosen, "enclosure")
        enc_url = str(enc_el.attrib.get("url") or "").strip() if enc_el is not None else ""
        enc_type = str(enc_el.attrib.get("type") or "").lower() if enc_el is not None else ""
        if not enc_url:
            raise IngestError(f"播客单集《{ep_title}》既无原生文字稿，也缺少音频 enclosure 链接。")
        if enc_type.startswith("video/"):
            media_type = "video"
        ext = Path(urlparse(enc_url).path).suffix.lower() or (".mp4" if media_type == "video" else ".mp3")
        media_path: Path | None = None
        try:
            media_path, ctype = _stream_download_to_temp(enc_url, suffix=ext)
            mime = enc_type or (ctype if ctype.startswith(("audio/", "video/")) else _guess_mime(enc_url))
            transcript, extract_method = _transcribe_local_media_file(
                media_path, mime_type=mime, media_kind=media_type, title=ep_title
            )
        finally:
            if media_path is not None:
                media_path.unlink(missing_ok=True)

    doc = _assemble_media_document(
        title=ep_title,
        source=source_url,
        media_type=media_type,
        transcript=transcript,
        platform_label=platform_label,
        canonical_url=cache_key,
        author=author,
        duration_sec=duration_sec,
        description=shownotes,
        chapters=_extract_chapters_from_description(shownotes),
        extract_method=extract_method,
    )
    _save_media_cache(cache_key, doc)
    return doc


# ---------------------------------------------------------------- 通用 yt-dlp / 直链 / HTML 嵌入式媒体
def _extract_generic_ytdlp(url: str, info: dict[str, Any]) -> Document:
    canonical_url = info["canonical_url"]
    cached = _load_media_cache(canonical_url)
    if cached is not None:
        cached.source = url
        return cached

    media_kind = info.get("media_kind") or "video"
    platform_label = info.get("platform_label") or urlparse(url).hostname or ""
    ydl_info = _ytdlp_probe(url) or {}
    title = str(ydl_info.get("title") or "").strip()
    author = str(ydl_info.get("uploader") or ydl_info.get("channel") or ydl_info.get("creator") or "").strip()
    duration_sec = int(ydl_info["duration"]) if ydl_info.get("duration") else None
    description = str(ydl_info.get("description") or "").strip()
    chapters = ydl_info.get("chapters") if isinstance(ydl_info.get("chapters"), list) else _extract_chapters_from_description(description)

    transcript, extract_method = "", ""
    orig_lang = str(ydl_info.get("language") or "")
    for key, mname in (("subtitles", "subtitles"), ("automatic_captions", "auto_subtitles")):
        picked = _pick_caption_track(ydl_info.get(key), orig_lang=orig_lang)
        if picked:
            try:
                cand = _fetch_and_parse_caption(picked[0], picked[1], chapters=chapters)
                if len(cand) >= 80:
                    transcript = cand
                    extract_method = mname
                    break
            except Exception:  # noqa: BLE001
                continue

    if not transcript:
        audio_path: Path | None = None
        try:
            audio_path, mime = _ytdlp_download_audio(url)
            transcript, extract_method = _transcribe_local_media_file(
                audio_path, mime_type=mime, media_kind="audio", title=title or url
            )
        finally:
            if audio_path is not None:
                audio_path.unlink(missing_ok=True)

    doc = _assemble_media_document(
        title=title or url,
        source=url,
        media_type=media_kind,
        transcript=transcript,
        platform_label=platform_label,
        canonical_url=canonical_url,
        author=author,
        duration_sec=duration_sec,
        description=description,
        chapters=chapters,
        extract_method=extract_method,
    )
    _save_media_cache(canonical_url, doc)
    return doc


def _extract_direct_media(url: str, info: dict[str, Any]) -> Document:
    canonical_url = info["canonical_url"]
    cached = _load_media_cache(canonical_url)
    if cached is not None:
        cached.source = url
        return cached

    media_kind = info["media_kind"]
    ext = info.get("ext") or Path(urlparse(url).path).suffix.lower()
    raw_name = unquote(Path(urlparse(url).path).name)
    title = Path(raw_name).stem or url

    if media_kind == "subtitle":
        try:
            with httpx.Client(follow_redirects=True, timeout=30, headers=_media_headers()) as client:
                resp = client.get(url)
                resp.raise_for_status()
        except httpx.HTTPError as exc:
            raise IngestError(f"无法获取字幕文件：{exc}") from exc
        doc = parse_subtitle_bytes(resp.content, raw_name or "subtitle.srt")
        doc.source = url
        doc.meta["url"] = url
        _save_media_cache(canonical_url, doc)
        return doc

    media_path: Path | None = None
    try:
        media_path, ctype = _stream_download_to_temp(url, suffix=ext or (".mp3" if media_kind == "audio" else ".mp4"))
        if ctype.startswith("audio/"):
            media_kind = "audio"
        elif ctype.startswith("video/"):
            media_kind = "video"
        mime = ctype if ctype.startswith(("audio/", "video/")) else _guess_mime(url, "audio/mp3" if media_kind == "audio" else "video/mp4")
        transcript, extract_method = _transcribe_local_media_file(
            media_path, mime_type=mime, media_kind=media_kind, title=title
        )
    finally:
        if media_path is not None:
            media_path.unlink(missing_ok=True)

    doc = _assemble_media_document(
        title=title,
        source=url,
        media_type=media_kind,
        transcript=transcript,
        platform_label="音频直链" if media_kind == "audio" else "视频直链",
        canonical_url=canonical_url,
        extract_method=extract_method,
    )
    _save_media_cache(canonical_url, doc)
    return doc


def extract_media_url(url: str, info: dict[str, Any] | None = None) -> Document:
    """统一入口：解析并提取视频/音频/播客/字幕网址为带真实标题与完整逐字稿的 Document。"""
    meta = info or classify_media_url(url)
    if not meta:
        raise IngestError(f"无法识别的媒体网址：{url}")
    plat = meta["platform"]
    try:
        if plat == "youtube":
            return _extract_youtube(url, meta)
        if plat == "bilibili":
            return _extract_bilibili(url, meta)
        if plat == "xiaoyuzhou":
            return _extract_xiaoyuzhou(url, meta)
        if plat == "apple_podcasts":
            return _extract_apple_podcasts(url, meta)
        if plat in ("direct_audio", "direct_video", "direct_subtitle"):
            return _extract_direct_media(url, meta)
        return _extract_generic_ytdlp(url, meta)
    except IngestError:
        raise
    except (httpx.HTTPError, subprocess.SubprocessError, OSError) as exc:
        raise IngestError(f"多媒体网址解析失败（{meta.get('platform_label') or plat}）：{exc}") from exc


def _iter_jsonld_objects(soup: BeautifulSoup) -> list[dict[str, Any]]:
    objs: list[dict[str, Any]] = []
    for tag in soup.find_all("script", attrs={"type": re.compile(r"ld\+json", re.I)}):
        if not tag.string:
            continue
        try:
            data = json.loads(tag.string)
        except ValueError:
            continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            cur = stack.pop(0)
            if isinstance(cur, dict):
                objs.append(cur)
                if isinstance(cur.get("@graph"), list):
                    stack.extend(cur["@graph"])
    return objs


def try_extract_embedded_media_from_html(
    url: str,
    html: str,
    article_title: str,
    article_text: str,
) -> Document | None:
    """识别普通网页中嵌入的音视频/播客/字幕轨道（JSON-LD / `<track>` / `<audio>` / `<video>` / `og:audio` / 嵌入 iframe）。

    原则：不干扰纯文字长文（若页面本身已有充分正文且非音视频页，返回 None 沿用文章抓取）。
    """
    soup = BeautifulSoup(re.sub(r"^\s*<\?xml[^>]*\?>", "", html or "", count=1), "lxml")
    title = article_title
    og_t = soup.find("meta", property="og:title")
    if (_is_generic_shell_title(title) or not title) and og_t and og_t.get("content"):
        title = str(og_t["content"]).strip()

    author = ""
    duration_sec: int | None = None
    description = ""
    jsonld_transcript = ""
    media_url = ""
    media_kind = ""
    is_media_page = False

    # 1. JSON-LD VideoObject / AudioObject / PodcastEpisode
    for obj in _iter_jsonld_objects(soup):
        raw_t = obj.get("@type")
        types = [raw_t] if isinstance(raw_t, str) else (raw_t if isinstance(raw_t, list) else [])
        types_l = {str(t).lower() for t in types}
        if types_l & {"videoobject", "audioobject", "podcastepisode", "radioepisode"}:
            is_media_page = True
            media_kind = "audio" if (types_l & {"audioobject", "podcastepisode", "radioepisode"}) else "video"
            if obj.get("name"):
                title = str(obj["name"]).strip()
            if obj.get("description") and not description:
                description = str(obj["description"]).strip()
            if obj.get("duration") and not duration_sec:
                duration_sec = parse_iso8601_duration(str(obj["duration"]))
            auth = obj.get("author") or obj.get("creator") or obj.get("partOfSeries")
            if isinstance(auth, dict) and auth.get("name"):
                author = str(auth["name"]).strip()
            elif isinstance(auth, str):
                author = auth.strip()
            tr = obj.get("transcript")
            if isinstance(tr, str) and len(tr.strip()) >= 200:
                jsonld_transcript = tr.strip()
            cand_u = obj.get("contentUrl") or ((obj.get("associatedMedia") or {}).get("contentUrl") if isinstance(obj.get("associatedMedia"), dict) else "")
            if isinstance(cand_u, str) and cand_u.strip():
                media_url = urljoin(url, cand_u.strip())
            break

    # 2. 网页内 `<track kind="subtitles|captions">`
    track_url = ""
    for tr_el in soup.find_all("track"):
        kind = str(tr_el.get("kind") or "").lower()
        src = str(tr_el.get("src") or "").strip()
        if src and kind in ("subtitles", "captions", ""):
            track_url = urljoin(url, src)
            break

    # 3. `og:audio` / `og:video` / `<audio>` / `<video>`
    og_audio = soup.find("meta", property="og:audio")
    if og_audio and og_audio.get("content"):
        is_media_page = True
        media_kind = "audio"
        if not media_url:
            media_url = urljoin(url, str(og_audio["content"]).strip())

    if not media_url:
        for tag_name, kind in (("audio", "audio"), ("video", "video")):
            el = soup.find(tag_name)
            if not el:
                continue
            src = str(el.get("src") or "").strip()
            if not src:
                s_el = el.find("source")
                if s_el and s_el.get("src"):
                    src = str(s_el["src"]).strip()
            if src:
                media_url = urljoin(url, src)
                media_kind = kind
                break

    # 若 JSON-LD 已有完整文字稿且页面正文少于文字稿：零额度直接产出！
    if jsonld_transcript and len(jsonld_transcript) >= max(200, len(article_text) * 0.6):
        return _assemble_media_document(
            title=title or url,
            source=url,
            media_type=media_kind or "audio",
            transcript=jsonld_transcript,
            platform_label=urlparse(url).hostname or "网页媒体",
            canonical_url=url,
            author=author,
            duration_sec=duration_sec,
            description=description or (article_text if len(article_text) < 1500 else ""),
            extract_method="html_transcript",
        )

    # 若页面嵌入了 `<track>` 字幕且正文较短或为媒体页：零额度读取字幕
    if track_url and (is_media_page or len(article_text) < 1500):
        try:
            ext = Path(urlparse(track_url).path).suffix.lower().lstrip(".") or "vtt"
            tr_text = _fetch_and_parse_caption(track_url, ext)
            if len(tr_text) >= 80:
                return _assemble_media_document(
                    title=title or url,
                    source=url,
                    media_type=media_kind or "video",
                    transcript=tr_text,
                    platform_label=urlparse(url).hostname or "网页媒体",
                    canonical_url=url,
                    author=author,
                    duration_sec=duration_sec,
                    description=description or (article_text if len(article_text) < 1500 else ""),
                    extract_method="html_track",
                )
        except Exception:  # noqa: BLE001
            pass

    # 若存在直接音频/视频媒体地址，且该页是媒体页或正文较短（<1500 字）
    if media_url and (is_media_page or len(article_text) < 1500):
        cached = _load_media_cache(url)
        if cached is not None:
            cached.source = url
            return cached
        m_ext = Path(urlparse(media_url).path).suffix.lower() or (".mp3" if media_kind == "audio" else ".mp4")
        tmp_path: Path | None = None
        try:
            tmp_path, ctype = _stream_download_to_temp(media_url, suffix=m_ext)
            mime = ctype if ctype.startswith(("audio/", "video/")) else _guess_mime(media_url)
            transcript, extract_method = _transcribe_local_media_file(
                tmp_path, mime_type=mime, media_kind=media_kind or "audio", title=title or url
            )
            doc = _assemble_media_document(
                title=title or url,
                source=url,
                media_type=media_kind or "audio",
                transcript=transcript,
                platform_label=urlparse(url).hostname or "网页媒体",
                canonical_url=url,
                author=author,
                duration_sec=duration_sec,
                description=description or (article_text if len(article_text) < 1500 else ""),
                extract_method=extract_method,
            )
            _save_media_cache(url, doc)
            return doc
        except IngestError:
            if not is_media_page and len(article_text) >= 400:
                return None
            raise
        finally:
            if tmp_path is not None:
                tmp_path.unlink(missing_ok=True)

    # 4. 页面正文很少（<600 字）但内嵌了 YouTube / Bilibili / Vimeo iframe → 委托给对应视频平台解析
    if len(article_text) < 600:
        for iframe in soup.find_all("iframe"):
            isrc = str(iframe.get("src") or "").strip()
            if not isrc:
                continue
            if isrc.startswith("//"):
                isrc = "https:" + isrc
            if not isrc.startswith(("http://", "https://")):
                continue
            cls = classify_media_url(isrc)
            if cls and cls["platform"] in ("youtube", "bilibili", "ytdlp"):
                doc = extract_media_url(isrc, cls)
                doc.source = url
                doc.meta["embedded_from"] = url
                return doc

    return None


# ---------------------------------------------------------------- 本地上传音视频文件
def extract_media_file(data: bytes, filename: str) -> Document:
    """解析用户直接上传的本地音频/视频文件（.mp3/.m4a/.wav/.ogg/.mp4/.webm/...）。"""
    ext = Path(filename.lower()).suffix
    media_kind = "video" if ext in VIDEO_EXTS else "audio"
    mime = _guess_mime(filename, "video/mp4" if media_kind == "video" else "audio/mp3")
    title = Path(filename).stem or filename

    fd, tmp_name = tempfile.mkstemp(prefix="rr-upload-media-", suffix=ext or ".bin")
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        tmp_path.write_bytes(data)
        transcript, extract_method = _transcribe_local_media_file(
            tmp_path, mime_type=mime, media_kind=media_kind, title=title
        )
    finally:
        tmp_path.unlink(missing_ok=True)

    return _assemble_media_document(
        title=title,
        source=filename,
        media_type=media_kind,
        transcript=transcript,
        platform_label="本地上传",
        extract_method=extract_method,
    )
