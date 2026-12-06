"""多媒体（视频 / 音频 / 播客 / 字幕）网址与文件解析全链路测试。"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from unittest.mock import MagicMock

import httpx
import pytest

os.environ["LLM_PROVIDER"] = "fake"

from app import ingest, library, media, report_md, rewrite  # noqa: E402
from app.config import settings  # noqa: E402
from app.export_docx import job_to_docx  # noqa: E402
from app.ingest import IngestError, parse_file, parse_url  # noqa: E402


# ---------------------------------------------------------------- 1. URL 分类与时间解析
def test_classify_media_urls():
    yt = media.classify_media_url("https://www.youtube.com/watch?v=ARoKJ00cEZ8&t=2926s")
    assert yt is not None
    assert yt["platform"] == "youtube"
    assert yt["video_id"] == "ARoKJ00cEZ8"
    assert yt["canonical_url"] == "https://www.youtube.com/watch?v=ARoKJ00cEZ8"
    assert yt["start_sec"] == 2926
    assert yt["media_kind"] == "video"

    for u in (
        "https://youtu.be/ARoKJ00cEZ8?t=1h2m3s",
        "https://m.youtube.com/watch?v=ARoKJ00cEZ8",
        "https://www.youtube.com/shorts/ARoKJ00cEZ8",
        "https://www.youtube.com/live/ARoKJ00cEZ8",
        "https://www.youtube.com/embed/ARoKJ00cEZ8",
    ):
        c = media.classify_media_url(u)
        assert c is not None and c["platform"] == "youtube" and c["video_id"] == "ARoKJ00cEZ8"

    bili = media.classify_media_url("https://www.bilibili.com/video/BV1xx411c7mD?p=2")
    assert bili is not None and bili["platform"] == "bilibili" and bili["bvid"] == "BV1xx411c7mD" and bili["part"] == 2

    xyz = media.classify_media_url("https://www.xiaoyuzhoufm.com/episode/673a1b2c3d4e5f6a7b8c9d0e")
    assert xyz is not None and xyz["platform"] == "xiaoyuzhou" and xyz["media_kind"] == "audio"

    ap = media.classify_media_url("https://podcasts.apple.com/us/podcast/lex-fridman/id1434243584?i=1000678901234")
    assert ap is not None and ap["platform"] == "apple_podcasts" and ap["show_id"] == "1434243584" and ap["episode_id"] == "1000678901234"

    assert media.classify_media_url("https://cdn.example.com/talk.mp3")["platform"] == "direct_audio"
    assert media.classify_media_url("https://cdn.example.com/lecture.mp4")["platform"] == "direct_video"
    assert media.classify_media_url("https://cdn.example.com/caps.vtt")["platform"] == "direct_subtitle"
    assert media.classify_media_url("https://www.ted.com/talks/some_talk")["platform"] == "ytdlp"
    assert media.classify_media_url("https://vimeo.com/123456789")["platform"] == "ytdlp"
    assert media.classify_media_url("https://example.com/articles/deep-essay") is None


# ---------------------------------------------------------------- 2. 字幕解析与滚动去重 + 章节注入
def test_subtitle_parsers_dedupe_and_chapters():
    # YouTube 滚动自动 VTT（含重复滚动行与 <c> 标签）
    vtt = """WEBVTT
Kind: captions
Language: en

00:00:01.000 --> 00:00:03.000
Welcome to <00:00:01.500><c>DePaul</c> University.

00:00:03.000 --> 00:00:05.000
Welcome to DePaul University.
Tonight we talk with the Wachowskis.

00:00:05.000 --> 00:00:08.000
Tonight we talk with the Wachowskis.

00:02:10.000 --> 00:02:14.000
Let us discuss narrative structure and philosophy.
"""
    chapters = [
        {"start_time": 0, "title": "Opening & Welcome"},
        {"start_time": 120, "title": "Narrative Philosophy"},
    ]
    out = media.parse_vtt(vtt, chapters=chapters)
    assert "### [00:00] Opening & Welcome" in out
    assert "### [02:00] Narrative Philosophy" in out
    assert out.count("Welcome to DePaul University.") == 1
    assert out.count("Tonight we talk with the Wachowskis.") == 1
    assert "narrative structure and philosophy" in out

    # SRT + 文件上传入口
    srt = "1\n00:00:01,000 --> 00:00:04,000\nHost: 你好，欢迎来到本期访谈。\n\n2\n00:00:05,000 --> 00:00:09,000\nGuest: 今天聊聊系统思维与创作。\n"
    doc = parse_file(srt.encode("utf-8"), "interview.srt")
    assert doc.media_type == "subtitle"
    assert doc.title == "interview"
    assert "你好，欢迎来到本期访谈" in doc.text
    assert "系统思维与创作" in doc.text

    # YouTube JSON3
    j3 = {
        "events": [
            {"tStartMs": 1000, "segs": [{"utf8": "First "}, {"utf8": "argument."}]},
            {"tStartMs": 4000, "segs": [{"utf8": "Second argument."}]},
        ]
    }
    assert "First argument. Second argument." in media.parse_yt_json3(j3)

    # XML timedtext（含双重转义 HTML 实体）
    xml = '<transcript><text start="2.5" dur="3.0">It&amp;#39;s a reflexive system.</text></transcript>'
    assert "It's a reflexive system." in media.parse_xml_captions(xml)

    # B站 CC JSON
    bili_sub = {"body": [{"from": 1.2, "to": 3.5, "content": "大家好，这里是反身思考专题。"}]}
    assert "反身思考专题" in media.parse_bilibili_subtitle_json(bili_sub)


# ---------------------------------------------------------------- 3. 空壳 / 页脚 / 反爬页面检测
def test_detect_empty_or_shell_html():
    yt_footer = "关于 媒体 版权 与我们联系 创作者 广告 开发者 条款 隐私权 政策与安全 YouTube 的运作方式 © 2026 Google LLC"
    err = media.detect_empty_or_shell_html("https://www.youtube.com/channel/foo", "- YouTube", yt_footer)
    assert err is not None and "YouTube" in err

    cf_err = media.detect_empty_or_shell_html("https://site.example/post", "Just a moment...", "Checking your browser before accessing")
    assert cf_err is not None

    # 正常短文章绝不误伤
    ok = media.detect_empty_or_shell_html("https://blog.example/note", "短评", "这是一篇只有几十个字的正常短评正文。")
    assert ok is None


# ---------------------------------------------------------------- 4. YouTube 完整场景（含用户原链接）
def test_youtube_subtitles_real_title_and_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "gemini_api_key", "")

    yt_url = "https://www.youtube.com/watch?v=ARoKJ00cEZ8&t=2926s"
    monkeypatch.setattr(media, "_fetch_youtube_oembed", lambda u: {
        "title": "The Wachowskis | DePaul VAS",
        "author": "DePaul Visiting Artists Series",
    })
    monkeypatch.setattr(media, "_ytdlp_probe", lambda u: {
        "title": "The Wachowskis | DePaul VAS",
        "uploader": "DePaul Visiting Artists Series",
        "duration": 5400,
        "description": "00:00 Introduction\n48:46 Meaning of The Matrix\nA conversation at DePaul University.",
        "language": "en",
        "subtitles": {"en": [{"ext": "json3", "url": "https://captions.example/wachowskis.json3"}]},
    })
    fetch_calls = []

    def fake_fetch_caption(track_url, ext, chapters=None, headers=None):
        fetch_calls.append(track_url)
        return "### [00:00] Introduction\n\n[00:05] Lana Wachowski explains storytelling, audience interpretation, and systemic critique in cinema. " * 4

    monkeypatch.setattr(media, "_fetch_and_parse_caption", fake_fetch_caption)

    doc = parse_url(yt_url)
    assert doc.title == "The Wachowskis | DePaul VAS"
    assert doc.media_type == "video"
    assert doc.meta["platform"] == "YouTube"
    assert doc.meta["author"] == "DePaul Visiting Artists Series"
    assert doc.meta["duration_str"] == "1:30:00"
    assert doc.meta["extract_method"] == "subtitles"
    assert doc.meta["url_timestamp"] == "48:46"
    assert "The Wachowskis | DePaul VAS" in doc.text
    assert "DePaul Visiting Artists Series" in doc.text
    assert "Meaning of The Matrix" in doc.text
    assert len(fetch_calls) == 1

    # 第二次用短链访问同一视频：直接命中本地持久化转写缓存，不再请求字幕或 API
    monkeypatch.setattr(media, "_ytdlp_probe", lambda u: (_ for _ in ()).throw(AssertionError("should hit cache")))
    cached_doc = parse_url("https://youtu.be/ARoKJ00cEZ8")
    assert cached_doc.title == "The Wachowskis | DePaul VAS"
    assert cached_doc.meta.get("cached") is True
    assert cached_doc.source == "https://youtu.be/ARoKJ00cEZ8"


def test_youtube_datacenter_ip_fallback_to_gemini_rest_with_continuation(tmp_path, monkeypatch):
    """模拟云主机数据中心 IP：watch 页 LOGIN_REQUIRED + yt-dlp 无字幕 → Gemini REST 原生 YouTube 直读 + MAX_TOKENS 续写。"""
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "gemini_api_key", "test-gemini-key")
    monkeypatch.setattr(settings, "media_transcribe_model", "gemini-4-hydrogen")

    monkeypatch.setattr(media, "_fetch_youtube_oembed", lambda u: {
        "title": "The Wachowskis | DePaul VAS",
        "author": "DePaul Visiting Artists Series",
    })
    monkeypatch.setattr(media, "_ytdlp_probe", lambda u: None)
    monkeypatch.setattr(media, "_probe_youtube_watch_html", lambda u: {"playability_status": "LOGIN_REQUIRED", "caption_tracks": []})

    seen_calls: list[dict] = []

    def fake_gemini_rest(*, parts, model, media_resolution="", max_output_tokens=32768):
        seen_calls.append({"parts": parts, "model": model, "res": media_resolution})
        if len(seen_calls) == 1:
            return (
                "[00:00] Host: Welcome Lana and Lilly Wachowski to DePaul University.\n"
                "[41:20] Lana: Narrative form is always entangled with the spectator's frame of reference.",
                "MAX_TOKENS",
            )
        return (
            "[41:20] Lana: Narrative form is always entangled with the spectator's frame of reference.\n"
            "[58:10] Lilly: And that reflexivity is what keeps the film alive decades later.",
            "STOP",
        )

    monkeypatch.setattr(media, "_gemini_rest_generate", fake_gemini_rest)

    doc = parse_url("https://www.youtube.com/watch?v=ARoKJ00cEZ8&t=2926s")
    assert doc.title == "The Wachowskis | DePaul VAS"
    assert doc.media_type == "video"
    assert doc.meta["extract_method"] == "gemini_youtube"
    assert len(seen_calls) == 2
    # 首次直读 canonical URL，第二次从 41:05（41:20 - 15s 重叠）无缝续写
    assert seen_calls[0]["parts"][0]["file_data"]["file_uri"] == "https://www.youtube.com/watch?v=ARoKJ00cEZ8"
    assert seen_calls[1]["parts"][0]["video_metadata"]["start_offset"] == "2465s"
    # 重叠行已去重，且后半段完整拼接
    assert doc.text.count("entangled with the spectator's frame of reference") == 1
    assert "keeps the film alive decades later" in doc.text


def test_youtube_datacenter_ip_fallback_to_gemini_api_cli(tmp_path, monkeypatch):
    """模拟 VPS 仅配置了 `gemini-api` CLI（密钥在钥匙串/config.yaml，.env 无 GEMINI_API_KEY）。"""
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(settings, "media_transcribe_model", "gemini-4-hydrogen")
    monkeypatch.setattr(settings, "cli_resolved_for", lambda p: "/usr/local/bin/gemini-api" if p == "gemini_api_cli" else "")

    monkeypatch.setattr(media, "_fetch_youtube_oembed", lambda u: {
        "title": "The Wachowskis | DePaul VAS",
        "author": "DePaul Visiting Artists Series",
    })
    monkeypatch.setattr(media, "_ytdlp_probe", lambda u: None)
    monkeypatch.setattr(media, "_probe_youtube_watch_html", lambda u: {"playability_status": "LOGIN_REQUIRED"})

    captured_body: dict = {}

    def fake_run(cmd, **kwargs):
        assert cmd[0] == "/usr/local/bin/gemini-api"
        assert cmd[1] == "generate"
        body_arg = cmd[cmd.index("--body") + 1]
        captured_body.update(json.loads(Path(body_arg[1:]).read_text(encoding="utf-8")))
        out = {
            "status": "completed",
            "steps": [{
                "type": "model_output",
                "content": [{
                    "type": "text",
                    "text": "[00:00] Host: Welcome to DePaul VAS.\n[00:18] Lana Wachowski: Filmmaking is an epistemic conversation between creator and audience.",
                }],
            }],
        }
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(out), stderr="")

    monkeypatch.setattr(media.subprocess, "run", fake_run)

    doc = parse_url("https://www.youtube.com/watch?v=ARoKJ00cEZ8&t=2926s")
    assert doc.title == "The Wachowskis | DePaul VAS"
    assert doc.media_type == "video"
    assert doc.meta["extract_method"] == "gemini_cli_youtube"
    assert captured_body["input"][0]["type"] == "video"
    assert captured_body["input"][0]["uri"] == "https://www.youtube.com/watch?v=ARoKJ00cEZ8"
    assert "epistemic conversation" in doc.text


def test_youtube_never_silently_returns_footer_shell(tmp_path, monkeypatch):
    """即使完全没有字幕和云端转写密钥，也必须报清晰错误并标出真实视频标题，绝不吐出 YouTube 页脚残片。"""
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(settings, "openai_api_key", "")
    monkeypatch.setattr(settings, "asr_api_key", "")
    monkeypatch.setattr(settings, "cli_resolved_for", lambda p: "")

    monkeypatch.setattr(media, "_fetch_youtube_oembed", lambda u: {
        "title": "The Wachowskis | DePaul VAS",
        "author": "DePaul Visiting Artists Series",
    })
    monkeypatch.setattr(media, "_ytdlp_probe", lambda u: None)
    monkeypatch.setattr(media, "_probe_youtube_watch_html", lambda u: {"playability_status": "LOGIN_REQUIRED"})

    with pytest.raises(IngestError) as ei:
        parse_url("https://www.youtube.com/watch?v=ARoKJ00cEZ8&t=2926s")
    msg = str(ei.value)
    assert "The Wachowskis | DePaul VAS" in msg
    assert "DePaul Visiting Artists Series" in msg
    assert "GEMINI_API_KEY" in msg


# ---------------------------------------------------------------- 5. Bilibili 公开 API + CC 字幕
def test_bilibili_view_api_and_cc_subtitles(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)

    def handler(request: httpx.Request) -> httpx.Response:
        if "x/web-interface/view" in str(request.url):
            return httpx.Response(200, json={
                "code": 0,
                "data": {
                    "title": "复杂系统的反馈与涌现",
                    "owner": {"name": "系统科学频道"},
                    "desc": "深入探讨二阶反馈与延迟效应。",
                    "duration": 1820,
                    "cid": 111,
                    "pages": [
                        {"cid": 111, "part": "上篇", "duration": 900},
                        {"cid": 222, "part": "下篇", "duration": 920},
                    ],
                    "subtitle": {"list": [{"subtitle_url": "//aisubtitle.hdslb.com/sub.json"}]},
                },
            })
        if "aisubtitle.hdslb.com" in str(request.url):
            return httpx.Response(200, json={
                "body": [
                    {"from": 1.0, "to": 6.0, "content": "欢迎来到系统科学专题下篇，我们今天分析负反馈回路与时间延迟造成的振荡机制。"},
                    {"from": 7.0, "to": 14.0, "content": "当政策制定者忽略延迟时，纠偏行为本身就会放大系统波动。"},
                ]
            })
        raise AssertionError(f"unexpected url: {request.url}")

    transport = httpx.MockTransport(handler)
    orig_client = media.httpx.Client
    monkeypatch.setattr(media.httpx, "Client", lambda *a, **kw: orig_client(*a, transport=transport, **kw))

    doc = parse_url("https://www.bilibili.com/video/BV1xx411c7mD?p=2")
    assert doc.title == "复杂系统的反馈与涌现（P2：下篇）"
    assert doc.media_type == "video"
    assert doc.meta["platform"] == "Bilibili"
    assert doc.meta["author"] == "系统科学频道"
    assert doc.meta["extract_method"] == "bilibili_cc"
    assert "负反馈回路与时间延迟" in doc.text


# ---------------------------------------------------------------- 6. 小宇宙播客 __NEXT_DATA__ + 云端转写
def test_xiaoyuzhou_podcast_extraction(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    next_data = {
        "props": {
            "pageProps": {
                "episode": {
                    "title": "第 42 期：技术哲学与认知外包",
                    "duration": 3615,
                    "shownotes": "<p>00:00 开场<br>15:00 AI 时代为何更需要反身阅读</p>",
                    "podcast": {"title": "深思播客", "author": "主播甲"},
                    "enclosure": {"url": "https://media.xyzcdn.net/ep42.m4a"},
                }
            }
        }
    }
    html = f'<html><head><script id="__NEXT_DATA__" type="application/json">{json.dumps(next_data)}</script></head><body></body></html>'

    def handler(request: httpx.Request) -> httpx.Response:
        if "xiaoyuzhoufm.com" in str(request.url):
            return httpx.Response(200, text=html, headers={"content-type": "text/html"})
        if "xyzcdn.net" in str(request.url):
            return httpx.Response(200, content=b"FAKE_M4A_AUDIO_BYTES", headers={"content-type": "audio/mp4"})
        raise AssertionError(f"unexpected url: {request.url}")

    transport = httpx.MockTransport(handler)
    orig_client = media.httpx.Client
    monkeypatch.setattr(media.httpx, "Client", lambda *a, **kw: orig_client(*a, transport=transport, **kw))
    monkeypatch.setattr(
        media,
        "_transcribe_local_media_file",
        lambda path, mime_type, media_kind, title="": (
            "[00:00] 主播甲：今天我们讨论工具理性如何重塑阅读习惯。\n[01:12] 嘉宾乙：真正的批判性思考需要建立在自己的认知坐标上。",
            "gemini_media",
        ),
    )

    doc = parse_url("https://www.xiaoyuzhoufm.com/episode/673a1b2c3d4e")
    assert doc.title == "第 42 期：技术哲学与认知外包"
    assert doc.media_type == "audio"
    assert doc.meta["platform"] == "小宇宙"
    assert doc.meta["author"] == "深思播客"
    assert doc.meta["duration_str"] == "1:00:15"
    assert "AI 时代为何更需要反身阅读" in doc.text
    assert "真正的批判性思考" in doc.text


# ---------------------------------------------------------------- 7. Podcast RSS (<podcast:transcript>) & Apple Podcasts
def test_podcast_rss_native_transcript_zero_cost(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    rss = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd" xmlns:podcast="https://podcastindex.org/namespace/1.0">
  <channel>
    <title>Philosophy Talks</title>
    <itunes:author>Prof. Smith</itunes:author>
    <item>
      <title>Ep 10: Epistemology of Models</title>
      <itunes:duration>00:42:10</itunes:duration>
      <description>&lt;p&gt;We examine how models hide assumptions.&lt;/p&gt;</description>
      <podcast:transcript url="https://pod.example/ep10.vtt" type="text/vtt" />
      <enclosure url="https://pod.example/ep10.mp3" type="audio/mpeg" length="123456" />
    </item>
  </channel>
</rss>"""
    vtt = "WEBVTT\n\n00:00:01.000 --> 00:00:08.000\nEvery scientific model fixes some invariants while letting other variables move freely across experiments.\n"

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == "https://pod.example/feed.xml":
            return httpx.Response(200, text=rss, headers={"content-type": "application/rss+xml"})
        if str(request.url) == "https://pod.example/ep10.vtt":
            return httpx.Response(200, text=vtt, headers={"content-type": "text/vtt"})
        raise AssertionError(f"should not download mp3 when transcript exists: {request.url}")

    transport = httpx.MockTransport(handler)
    orig_client = httpx.Client
    monkeypatch.setattr(ingest.httpx, "Client", lambda *a, **kw: orig_client(*a, transport=transport, **kw))
    monkeypatch.setattr(media.httpx, "Client", lambda *a, **kw: orig_client(*a, transport=transport, **kw))

    doc = parse_url("https://pod.example/feed.xml")
    assert doc.title == "Ep 10: Epistemology of Models"
    assert doc.media_type == "audio"
    assert doc.meta["extract_method"] == "podcast_transcript"
    assert doc.meta["author"] == "Prof. Smith"
    assert doc.meta["duration_str"] == "42:10"
    assert "fixes some invariants" in doc.text


def test_apple_podcasts_with_openai_asr_fallback(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(settings, "cli_resolved_for", lambda p: "")
    monkeypatch.setattr(settings, "openai_api_key", "sk-test-whisper")
    monkeypatch.setattr(settings, "asr_api_url", "https://asr.example/v1/audio/transcriptions")

    rss = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
  <channel>
    <title>Science Weekly</title>
    <item>
      <title>Older Episode</title>
      <enclosure url="https://cdn.example/old.mp3" type="audio/mpeg" />
    </item>
    <item>
      <title>Target Episode: Cybernetics Revisited</title>
      <itunes:duration>1200</itunes:duration>
      <enclosure url="https://cdn.example/target.mp3" type="audio/mpeg" />
    </item>
  </channel>
</rss>"""

    def handler(request: httpx.Request) -> httpx.Response:
        u = str(request.url)
        if "itunes.apple.com/lookup" in u and "entity=podcastEpisode" in u:
            return httpx.Response(200, json={"results": [{"trackName": "Target Episode: Cybernetics Revisited"}]})
        if "itunes.apple.com/lookup" in u:
            return httpx.Response(200, json={"results": [{"feedUrl": "https://cdn.example/rss.xml", "collectionName": "Science Weekly", "artistName": "Dr. Ashby"}]})
        if u == "https://cdn.example/rss.xml":
            return httpx.Response(200, text=rss, headers={"content-type": "application/xml"})
        if u == "https://cdn.example/target.mp3":
            return httpx.Response(200, content=b"ID3_FAKE_MP3_PAYLOAD", headers={"content-type": "audio/mpeg"})
        if u == "https://asr.example/v1/audio/transcriptions":
            return httpx.Response(200, json={
                "segments": [
                    {"start": 0.0, "text": "Second-order cybernetics puts the observer back inside the system."},
                    {"start": 12.0, "text": "Without reflexivity, steering mechanisms drift toward blind optimization."},
                ]
            })
        raise AssertionError(f"unexpected url: {u}")

    transport = httpx.MockTransport(handler)
    orig_client = media.httpx.Client
    monkeypatch.setattr(media.httpx, "Client", lambda *a, **kw: orig_client(*a, transport=transport, **kw))

    doc = parse_url("https://podcasts.apple.com/us/podcast/science-weekly/id998877?i=1000555")
    assert doc.title == "Target Episode: Cybernetics Revisited"
    assert doc.media_type == "audio"
    assert doc.meta["platform"] == "Apple Podcasts"
    assert doc.meta["extract_method"] == "openai_asr"
    assert "Second-order cybernetics" in doc.text


# ---------------------------------------------------------------- 8. 网页嵌入式媒体 / 无后缀音视频流 / 普通长文不受干扰
def test_html_embedded_jsonld_transcript_and_plain_article(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    ld = {
        "@context": "https://schema.org",
        "@type": "PodcastEpisode",
        "name": "Lecture on Reflexive Institutional Design",
        "author": {"@type": "Person", "name": "Prof. Lin"},
        "duration": "PT35M10S",
        "transcript": "Institutions fail when their measurement metrics replace their founding purpose. " * 10,
    }
    pod_html = f'<html><head><title>Site</title><script type="application/ld+json">{json.dumps(ld)}</script></head><body><p>Episode page.</p></body></html>'
    essay_html = "<html><head><title>Normal Essay</title></head><body><article><h1>Normal Essay</h1><p>" + ("这是一篇正常的文字评论文章，探讨结构与方法论。" * 80) + "</p></article></body></html>"

    def handler(request: httpx.Request) -> httpx.Response:
        if "podcast-page" in str(request.url):
            return httpx.Response(200, text=pod_html, headers={"content-type": "text/html; charset=utf-8"})
        if "essay-page" in str(request.url):
            return httpx.Response(200, text=essay_html, headers={"content-type": "text/html; charset=utf-8"})
        if "stream-audio" in str(request.url):
            return httpx.Response(200, content=b"FAKE_AUDIO", headers={"content-type": "audio/mpeg"})
        raise AssertionError(f"unexpected url: {request.url}")

    transport = httpx.MockTransport(handler)
    orig_client = httpx.Client
    monkeypatch.setattr(ingest.httpx, "Client", lambda *a, **kw: orig_client(*a, transport=transport, **kw))
    monkeypatch.setattr(media.httpx, "Client", lambda *a, **kw: orig_client(*a, transport=transport, **kw))
    monkeypatch.setattr(
        media,
        "_transcribe_local_media_file",
        lambda path, mime_type, media_kind, title="": ("[00:00] Direct audio stream transcript content.", "gemini_media"),
    )

    pod_doc = parse_url("https://example.org/podcast-page")
    assert pod_doc.title == "Lecture on Reflexive Institutional Design"
    assert pod_doc.media_type == "audio"
    assert pod_doc.meta["extract_method"] == "html_transcript"
    assert pod_doc.meta["duration_str"] == "35:10"

    essay_doc = parse_url("https://example.org/essay-page")
    assert essay_doc.title == "Normal Essay"
    assert essay_doc.media_type == "url"

    stream_doc = parse_url("https://example.org/stream-audio")
    assert stream_doc.media_type == "audio"
    assert "Direct audio stream transcript content." in stream_doc.text


# ---------------------------------------------------------------- 9. 本地上传音视频 + 资料库标签 + 改写准入 + 导出
def test_local_audio_upload_labels_rewrite_and_exports(monkeypatch):
    monkeypatch.setattr(
        media,
        "_transcribe_local_media_file",
        lambda path, mime_type, media_kind, title="": (
            "[00:00] 讲者：今天我们复盘为何复杂的激励系统常常产生与初衷相反的涌现后果。",
            "gemini_media",
        ),
    )
    doc = parse_file(b"FAKE_MP3_DATA", "talk_2026.mp3")
    assert doc.media_type == "audio"
    assert doc.title == "talk_2026"
    assert doc.meta["extract_method"] == "gemini_media"
    assert "涌现后果" in doc.text

    # 资料库格式归类
    assert library.FORMAT_LABELS["video"] == "视频"
    assert library.FORMAT_LABELS["audio"] == "音频"
    assert library.FORMAT_LABELS["subtitle"] == "字幕"
    assert library.format_of({"media_type": "video", "source": "https://www.youtube.com/watch?v=ARoKJ00cEZ8"}) == "video"
    assert library.format_of({"media_type": "audio", "source": "talk_2026.mp3"}) == "audio"
    assert library.format_of({"media_type": "subtitle", "source": "caps.vtt"}) == "subtitle"

    # 深度改写准入：视频/音频访谈逐字稿即使被零阶误标为“书籍”，只要体量在论文上限内仍可改写
    fake_job = {
        "id": "20261205-000001-vid001",
        "status": "done",
        "created_at": 1764900000,
        "updated_at": 1764900100,
        "document": {
            "title": "The Wachowskis | DePaul VAS",
            "source": "https://www.youtube.com/watch?v=ARoKJ00cEZ8&t=2926s",
            "media_type": "video",
            "char_count": 32_000,
            "excerpt": doc.text[:200],
            "doc_hash": library.doc_hash(doc.text),
            "meta": {
                "platform": "YouTube",
                "author": "DePaul Visiting Artists Series",
                "duration_str": "1:18:42",
                "extract_label": "Gemini 原生视频理解转写",
            },
        },
        "options": {"provider": "fake", "model": "fake", "strict": True},
        "orders": {"0": {"current": {"medium": "书籍", "adler_kind": "论说性", "title": "The Wachowskis | DePaul VAS"}}},
        "synthesis": {"overall_summary": "一段关于叙事哲学与观众诠释权的深度访谈。"},
        "rounds": [],
        "usage": {},
    }
    elig = rewrite.check_rewrite_eligibility(fake_job, has_source=True)
    assert elig["eligible"] is True and elig["is_book"] is False

    # Markdown 与 Word 导出均携带平台、时长与提取方式
    md = report_md.job_to_markdown(fake_job)
    assert "YouTube" in md and "1:18:42" in md and "Gemini 原生视频理解转写" in md

    docx_bytes = job_to_docx(fake_job)
    assert docx_bytes[:2] == b"PK" and len(docx_bytes) > 5000


def test_html_track_and_embedded_youtube_iframe(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)

    track_html = (
        '<html><head><title>Open Course Lecture 3</title></head><body>'
        '<video src="/lec3.mp4"><track kind="captions" src="/lec3.vtt"></video>'
        '<p>Watch lecture 3.</p></body></html>'
    )
    track_vtt = "WEBVTT\n\n00:00:02.000 --> 00:00:09.000\nWelcome to lecture three on systems dynamics and institutional memory across generations.\n"

    iframe_html = (
        '<html><head><title>Interview Embed</title></head><body>'
        '<iframe src="https://www.youtube.com/embed/ARoKJ00cEZ8"></iframe>'
        '<p>Watch the interview above.</p></body></html>'
    )

    def handler(request: httpx.Request) -> httpx.Response:
        u = str(request.url)
        if u == "https://course.example/lec3":
            return httpx.Response(200, text=track_html, headers={"content-type": "text/html"})
        if u == "https://course.example/lec3.vtt":
            return httpx.Response(200, text=track_vtt, headers={"content-type": "text/vtt"})
        if u == "https://wrap.example/interview":
            return httpx.Response(200, text=iframe_html, headers={"content-type": "text/html"})
        raise AssertionError(f"unexpected url: {u}")

    transport = httpx.MockTransport(handler)
    orig_client = httpx.Client
    monkeypatch.setattr(ingest.httpx, "Client", lambda *a, **kw: orig_client(*a, transport=transport, **kw))
    monkeypatch.setattr(media.httpx, "Client", lambda *a, **kw: orig_client(*a, transport=transport, **kw))

    d_track = parse_url("https://course.example/lec3")
    assert d_track.title == "Open Course Lecture 3"
    assert d_track.media_type == "video"
    assert d_track.meta["extract_method"] == "html_track"
    assert "institutional memory" in d_track.text

    monkeypatch.setattr(
        media,
        "_extract_youtube",
        lambda u, info: ingest.Document(
            title="The Wachowskis | DePaul VAS",
            source=u,
            media_type="video",
            text="# 《The Wachowskis | DePaul VAS》\n\n[00:00] Full interview transcript.",
            meta={"platform": "YouTube", "extract_method": "gemini_youtube"},
        ),
    )
    d_iframe = parse_url("https://wrap.example/interview")
    assert d_iframe.title == "The Wachowskis | DePaul VAS"
    assert d_iframe.media_type == "video"
    assert d_iframe.meta["embedded_from"] == "https://wrap.example/interview"


def test_gemini_files_api_resumable_upload_and_cleanup(tmp_path, monkeypatch):
    """验证大音频走 Gemini Files API resumable upload → 轮询 ACTIVE → generateContent → finally 删除远端文件。"""
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(settings, "media_transcribe_model", "gemini-4-hydrogen")
    monkeypatch.setattr(media, "_INLINE_MAX_BYTES", 10)  # 强制走 Files API

    audio_file = tmp_path / "long_podcast.mp3"
    audio_file.write_bytes(b"0123456789ABCDEFGH")

    calls: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, str(request.url)))
        u = str(request.url)
        if request.method == "POST" and "/upload/v1beta/files" in u:
            return httpx.Response(200, headers={"x-goog-upload-url": "https://upload.example/session/1"})
        if request.method == "PUT" and u == "https://upload.example/session/1":
            return httpx.Response(200, json={"file": {"name": "files/abc123", "uri": "https://files.example/abc123", "state": "PROCESSING"}})
        if request.method == "GET" and u.endswith("/files/abc123"):
            return httpx.Response(200, json={"name": "files/abc123", "uri": "https://files.example/abc123", "state": "ACTIVE"})
        if request.method == "POST" and ":generateContent" in u:
            body = json.loads(request.content)
            assert body["contents"][0]["parts"][0]["file_data"]["file_uri"] == "https://files.example/abc123"
            return httpx.Response(200, json={
                "candidates": [{
                    "finishReason": "STOP",
                    "content": {"parts": [{"text": "[00:00] Speaker 1: Complete long audio verbatim transcript from Files API."}]},
                }]
            })
        if request.method == "DELETE" and u.endswith("/files/abc123"):
            return httpx.Response(200, json={})
        raise AssertionError(f"unexpected request: {request.method} {u}")

    transport = httpx.MockTransport(handler)
    orig_client = media.httpx.Client
    monkeypatch.setattr(media.httpx, "Client", lambda *a, **kw: orig_client(*a, transport=transport, **kw))
    monkeypatch.setattr(media.time, "sleep", lambda s: None)

    txt = media._transcribe_media_file_via_gemini_rest(
        audio_file, mime_type="audio/mp3", media_kind="audio", title="Long Podcast"
    )
    assert "Complete long audio verbatim transcript" in txt
    assert any(m == "DELETE" and u.endswith("/files/abc123") for m, u in calls)


def test_api_analyze_youtube_url_end_to_end(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from app import main as app_main
    from app.store import JobStore

    st = JobStore(tmp_path)
    monkeypatch.setattr(app_main, "store", st)
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "app_password", "")
    monkeypatch.setattr(app_main, "submit", lambda job_id, doc, options: None)
    monkeypatch.setattr(
        app_main,
        "parse_url",
        lambda u: ingest.Document(
            title="The Wachowskis | DePaul VAS",
            source=u,
            media_type="video",
            text="# 《The Wachowskis | DePaul VAS》\n\n[00:00] Full interview transcript for five-order analysis.",
            meta={
                "url": u,
                "platform": "YouTube",
                "author": "DePaul Visiting Artists Series",
                "duration_str": "1:18:42",
                "extract_method": "gemini_youtube",
                "extract_label": "Gemini 原生视频理解转写",
            },
        ),
    )

    client = TestClient(app_main.app, client=("127.0.0.1", 50000))
    cfg = client.get("/api/config").json()
    assert cfg["formats"]["video"] == "视频"
    assert cfg["formats"]["audio"] == "音频"
    assert cfg["formats"]["subtitle"] == "字幕"

    r = client.post(
        "/api/analyze",
        data={"url": "https://www.youtube.com/watch?v=ARoKJ00cEZ8&t=2926s", "provider": "fake", "model": "fake"},
    )
    assert r.status_code == 200
    jid = r.json()["job_id"]
    job = st.get(jid)
    assert job["document"]["title"] == "The Wachowskis | DePaul VAS"
    assert job["document"]["media_type"] == "video"
    assert job["document"]["meta"]["platform"] == "YouTube"
    assert any("YouTube" in ev["msg"] and "Gemini 原生视频理解转写" in ev["msg"] for ev in job["events"])


def test_gemini_api_key_write_only_modal_api_and_persistence(tmp_path, monkeypatch):
    """验证管理员弹窗配置 GEMINI_API_KEY：权限校验、防 CSRF、0600 落盘、永不回传明文、热生效、连通性验证与清除恢复。"""
    from fastapi.testclient import TestClient
    from app import main as app_main, runtime

    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "app_password", "")
    monkeypatch.setattr(runtime, "PATH", tmp_path / "settings.json")
    monkeypatch.setattr(runtime, "SECRETS_PATH", tmp_path / "secrets.json")
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(runtime, "_SECRET_BASE", {"GEMINI_API_KEY": ""})
    monkeypatch.setattr(runtime, "_SECRET_OVERRIDES", {})
    monkeypatch.setattr(runtime, "_SECRET_META", {})

    guest_client = TestClient(app_main.app, client=("203.0.113.10", 50000))
    admin_client = TestClient(app_main.app, client=("127.0.0.1", 50000))

    # 1. 访客禁止访问 / 修改
    assert guest_client.put(
        "/api/admin/secrets/gemini-api-key",
        json={"api_key": "AIzaSyTestSecretKey1234567890", "verify": False},
    ).status_code == 401

    # 2. 跨站 CSRF 拒绝
    assert admin_client.put(
        "/api/admin/secrets/gemini-api-key",
        json={"api_key": "AIzaSyTestSecretKey1234567890", "verify": False},
        headers={"Origin": "https://evil.example"},
    ).status_code == 403

    # 3. 格式校验（过短或含空格拒绝）
    assert admin_client.put(
        "/api/admin/secrets/gemini-api-key",
        json={"api_key": "short", "verify": False},
    ).status_code == 400
    assert admin_client.put(
        "/api/admin/secrets/gemini-api-key",
        json={"api_key": "AIzaSy bad key with space", "verify": False},
    ).status_code == 400

    # 4. 保存有效密钥 + 实测验证（mock Google 200）
    monkeypatch.setattr(
        media,
        "verify_gemini_api_key",
        lambda k: {"ok": True, "model": "gemini-4-hydrogen", "status_code": 200, "detail": "连接与权限正常"},
    )
    secret_val = "AIzaSyTestSecretKey9876543210"
    r = admin_client.put(
        "/api/admin/secrets/gemini-api-key",
        json={"api_key": secret_val, "verify": True},
    )
    assert r.status_code == 200
    assert secret_val not in r.text  # 绝不回传明文
    body = r.json()
    assert body["secret"]["set"] is True
    assert body["secret"]["source"] == "web"
    assert body["secret"]["masked"] == "AIza••••3210"
    assert body["verification"]["ok"] is True
    assert settings.gemini_api_key == secret_val  # 立即热生效
    assert {"key": "GEMINI_API_KEY", "set": True} in body["readonly"]["api_keys"]

    # 文件权限 0600 且重跑 apply() 后持久恢复
    sec_file = tmp_path / "secrets.json"
    assert sec_file.exists()
    assert (sec_file.stat().st_mode & 0o777) == 0o600
    settings.gemini_api_key = ""
    runtime.apply_secrets(settings)
    assert settings.gemini_api_key == secret_val

    # GET /api/admin/settings 也不暴露明文
    rg = admin_client.get("/api/admin/settings")
    assert rg.status_code == 200
    assert secret_val not in rg.text
    assert rg.json()["secrets"]["GEMINI_API_KEY"]["masked"] == "AIza••••3210"

    # 5. 清除网页覆盖密钥 → 立即恢复为 .env（此处为空）
    rc = admin_client.put(
        "/api/admin/secrets/gemini-api-key",
        json={"api_key": None, "verify": False},
    )
    assert rc.status_code == 200
    assert rc.json()["secret"]["set"] is False
    assert rc.json()["secret"]["source"] == "unset"
    assert settings.gemini_api_key == ""


def test_all_write_only_api_keys_and_safe_runtime_settings(tmp_path, monkeypatch):
    """验证全部 5 个 API 密钥均支持只写弹窗热更新、危险项被严拒，且安全运行项支持热生效。"""
    from fastapi.testclient import TestClient
    from app import main as app_main, runtime

    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "app_password", "")
    monkeypatch.setattr(runtime, "PATH", tmp_path / "settings.json")
    monkeypatch.setattr(runtime, "SECRETS_PATH", tmp_path / "secrets.json")
    for attr in runtime.SECRET_KEYS.values():
        monkeypatch.setattr(settings, attr, "")
    monkeypatch.setattr(runtime, "_SECRET_BASE", {k: "" for k in runtime.SECRET_KEYS})
    monkeypatch.setattr(runtime, "_SECRET_OVERRIDES", {})
    monkeypatch.setattr(runtime, "_SECRET_META", {})

    admin_client = TestClient(app_main.app, client=("127.0.0.1", 50000))

    # 危险项绝不允许通过密钥弹窗接口写入
    for bad in ("SECRET_KEY", "OPENAI_BASE_URL", "CLAUDE_CLI_PATH", "DATA_DIR"):
        assert admin_client.put(
            f"/api/admin/secrets/{bad}",
            json={"api_key": "some-long-value-123456", "verify": False},
        ).status_code == 400

    # 其余 4 项 API 密钥（OpenAI / Anthropic / OpenRouter / ASR）均支持只写弹窗热更新且永不回传明文
    monkeypatch.setattr(
        media,
        "verify_api_key",
        lambda name, val: {"ok": True, "model": name, "status_code": 200, "detail": "OK"},
    )
    samples = {
        "OPENAI_API_KEY": "sk-proj-test-openai-0001",
        "ANTHROPIC_API_KEY": "sk-ant-api03-test-0002",
        "OPENROUTER_API_KEY": "sk-or-v1-test-openrouter-0003",
        "ASR_API_KEY": "gsk_test_groq_whisper_0004",
    }
    for key_name, val in samples.items():
        r = admin_client.put(
            f"/api/admin/secrets/{key_name}",
            json={"api_key": val, "verify": True},
        )
        assert r.status_code == 200
        assert val not in r.text
        data = r.json()
        assert data["secret"]["key"] == key_name
        assert data["secret"]["set"] is True
        assert data["secret"]["source"] == "web"
        assert data["verification"]["ok"] is True
        assert getattr(settings, runtime.SECRET_KEYS[key_name]) == val

    # 安全可热改参数：OPENAI_API_MODE / CLI_KEEP_API_KEYS / MAX_UPLOAD_MB / MAX_IMPORT_MB
    orig_mode = settings.openai_api_mode
    orig_keep = settings.cli_keep_api_keys
    orig_up = settings.max_upload_mb
    orig_imp = settings.max_import_mb
    try:
        ru = admin_client.put(
            "/api/admin/settings",
            json={"values": {"OPENAI_API_MODE": "chat", "CLI_KEEP_API_KEYS": True, "MAX_UPLOAD_MB": 150, "MAX_IMPORT_MB": 512}},
        )
        assert ru.status_code == 200
        assert settings.openai_api_mode == "chat"
        assert settings.cli_keep_api_keys is True
        assert settings.max_upload_mb == 150
        assert settings.max_import_mb == 512
    finally:
        settings.openai_api_mode = orig_mode
        settings.cli_keep_api_keys = orig_keep
        settings.max_upload_mb = orig_up
        settings.max_import_mb = orig_imp


def test_bilibili_playurl_ranged_audio_avoids_567_and_no_500(tmp_path, monkeypatch):
    """复现 BV1x7kHzbEnf 场景：无 CC 字幕时优先走 playurl DASH HTTP Range 分片（避开 mcdn 567），失败也只抛 IngestError 而非 HTTP 500。"""
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(media, "_ytdlp_probe", lambda u: None)

    audio_payload = b"0123456789" * 50  # 500 bytes 模拟 m4a 音频
    range_headers_seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        u = str(request.url)
        if "x/web-interface/view" in u:
            return httpx.Response(200, json={
                "code": 0,
                "data": {
                    "title": "从信仰生活出发，破解中国文化密码【程乐松】",
                    "owner": {"name": "程乐松"},
                    "desc": "文化哲学讲座",
                    "duration": 375,
                    "cid": 44157570343,
                    "subtitle": {"list": []},
                },
            })
        if "x/player/v2" in u:
            return httpx.Response(200, json={"code": 0, "data": {"subtitle": {"subtitles": []}}})
        if "x/player/playurl" in u:
            return httpx.Response(200, json={
                "code": 0,
                "data": {
                    "dash": {
                        "audio": [{
                            "id": 30216,
                            "bandwidth": 65691,
                            "baseUrl": "https://xy.mcdn.bilivideo.cn/bad.m4s",
                            "backupUrl": ["https://upos-sz-mirrorcosov.bilivideo.com/good.m4s"],
                        }]
                    }
                },
            })
        if "mcdn.bilivideo.cn" in u:
            return httpx.Response(567, text="blocked")
        if "upos-sz-mirrorcosov.bilivideo.com" in u:
            rng = request.headers.get("range", "")
            range_headers_seen.append(rng)
            assert rng.startswith("bytes="), f"expected HTTP Range header, got {rng!r}"
            start_s, end_s = rng.removeprefix("bytes=").split("-", 1)
            s = int(start_s)
            e = min(len(audio_payload) - 1, int(end_s))
            chunk = audio_payload[s:e + 1]
            return httpx.Response(
                206,
                content=chunk,
                headers={"content-type": "video/mp4", "content-range": f"bytes {s}-{e}/{len(audio_payload)}"},
            )
        raise AssertionError(f"unexpected url: {u}")

    transport = httpx.MockTransport(handler)
    orig_client = media.httpx.Client
    monkeypatch.setattr(media.httpx, "Client", lambda *a, **kw: orig_client(*a, transport=transport, **kw))
    monkeypatch.setattr(
        media,
        "_transcribe_local_media_file",
        lambda path, mime_type, media_kind, title="": (
            "[00:00] 程乐松：今天我们从信仰生活出发，探讨中国文化的内在结构与秩序逻辑。",
            "gemini_media",
        ),
    )

    doc = parse_url("https://www.bilibili.com/video/BV1x7kHzbEnf/")
    assert doc.title == "从信仰生活出发，破解中国文化密码【程乐松】"
    assert doc.media_type == "video"
    assert doc.meta["author"] == "程乐松"
    assert doc.meta["extract_method"] == "gemini_media"
    assert len(range_headers_seen) >= 1
    assert "中国文化的内在结构" in doc.text

    # 模拟全部下载渠道均失败（含 yt-dlp DownloadError）→ 必须是 IngestError（对应 HTTP 422），绝不能泄漏 HTTP 500
    monkeypatch.setattr(media, "_load_media_cache", lambda u: None)
    monkeypatch.setattr(media, "_bilibili_download_audio", lambda **kw: (_ for _ in ()).throw(IngestError("模拟 playurl 失败")))

    class _BoomYDL:
        def __init__(self, opts): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def download(self, urls): raise RuntimeError("HTTP Error 567: Unknown Status")

    import yt_dlp
    monkeypatch.setattr(yt_dlp, "YoutubeDL", _BoomYDL)

    with pytest.raises(IngestError) as ei:
        parse_url("https://www.bilibili.com/video/BV1x7kHzbEnf/")
    assert "从信仰生活出发" in str(ei.value)
    assert "567" in str(ei.value)


def test_bare_url_in_paste_box_auto_routes_to_parse_url(tmp_path, monkeypatch):
    """用户在「粘贴」框直接粘贴单条视频网址时自动识别为网址抓取，避免对 40 字网址做无意义剖析或报 500。"""
    from fastapi.testclient import TestClient
    from app import main as app_main
    from app.store import JobStore

    st = JobStore(tmp_path)
    monkeypatch.setattr(app_main, "store", st)
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "app_password", "")
    monkeypatch.setattr(app_main, "submit", lambda job_id, doc, options: None)

    seen_urls: list[str] = []

    def fake_parse_url(u: str):
        seen_urls.append(u)
        return ingest.Document(
            title="从信仰生活出发，破解中国文化密码【程乐松】",
            source=u,
            media_type="video",
            text="# 《从信仰生活出发，破解中国文化密码【程乐松】》\n\n[00:00] 完整讲座逐字稿。",
            meta={"platform": "Bilibili", "author": "程乐松", "extract_label": "Gemini 多模态音视频转写"},
        )

    monkeypatch.setattr(app_main, "parse_url", fake_parse_url)
    client = TestClient(app_main.app, client=("127.0.0.1", 50000))
    r = client.post(
        "/api/analyze",
        data={"text": "https://www.bilibili.com/video/BV1x7kHzbEnf/", "provider": "fake", "model": "fake"},
    )
    assert r.status_code == 200
    assert seen_urls == ["https://www.bilibili.com/video/BV1x7kHzbEnf/"]
    job = st.get(r.json()["job_id"])
    assert job["document"]["title"] == "从信仰生活出发，破解中国文化密码【程乐松】"
    assert job["document"]["media_type"] == "video"


def test_media_cookies_write_only_modal_api_and_merge(tmp_path, monkeypatch):
    """验证管理员弹窗配置媒体站点 Cookies：权限、CSRF、格式校验、0600 落盘、绝不回传明文、多站点合并与清除。"""
    from fastapi.testclient import TestClient
    from app import main as app_main, runtime

    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "app_password", "")
    monkeypatch.setattr(settings, "ytdlp_cookies_file", "")
    monkeypatch.setattr(runtime, "PATH", tmp_path / "settings.json")
    monkeypatch.setattr(runtime, "SECRETS_PATH", tmp_path / "secrets.json")
    monkeypatch.setattr(runtime, "COOKIES_PATH", tmp_path / "media-cookies.txt")

    guest_client = TestClient(app_main.app, client=("203.0.113.10", 50000))
    admin_client = TestClient(app_main.app, client=("127.0.0.1", 50000))

    bili_sess = "bili_secret_sessdata_999888"
    bili_jct = "bili_secret_jct_777666"
    yt_sapisid = "yt_secret_sapisid_555444"

    # 1. 访客禁止写入
    assert guest_client.put(
        "/api/admin/secrets/media-cookies",
        json={"cookies_text": f"SESSDATA={bili_sess}; buvid3=ABC"},
    ).status_code == 401

    # 2. 跨站 CSRF 拒绝
    assert admin_client.put(
        "/api/admin/secrets/media-cookies",
        json={"cookies_text": f"SESSDATA={bili_sess}; buvid3=ABC"},
        headers={"Origin": "https://evil.example"},
    ).status_code == 403

    # 3. 无效或无法识别站点的字符串返回 400
    assert admin_client.put(
        "/api/admin/secrets/media-cookies",
        json={"cookies_text": "not_a_cookie_at_all"},
    ).status_code == 400
    assert admin_client.put(
        "/api/admin/secrets/media-cookies",
        json={"cookies_text": "foo=bar; baz=qux"},
    ).status_code == 400

    # 4. 粘贴 B 站 Cookie 请求头字符串：自动识别 .bilibili.com，0600 落盘，绝不回传明文
    r1 = admin_client.put(
        "/api/admin/secrets/media-cookies",
        json={"cookies_text": f"Cookie: SESSDATA={bili_sess}; bili_jct={bili_jct}; buvid3=BUV123"},
    )
    assert r1.status_code == 200
    assert bili_sess not in r1.text
    assert bili_jct not in r1.text
    mc1 = r1.json()["media_cookies"]
    assert mc1["set"] is True
    assert mc1["source"] == "web"
    assert mc1["domains"] == ["bilibili.com"]
    assert mc1["count"] == 3

    ck_file = tmp_path / "media-cookies.txt"
    assert ck_file.exists()
    assert (ck_file.stat().st_mode & 0o777) == 0o600
    assert media._ytdlp_base_opts().get("cookiefile") == str(ck_file)

    # GET /api/admin/settings 也不回传任何 Cookie 明文
    rg = admin_client.get("/api/admin/settings")
    assert rg.status_code == 200
    assert bili_sess not in rg.text
    assert rg.json()["media_cookies"]["domains"] == ["bilibili.com"]

    # 5. 追加合并标准 Netscape YouTube cookies（含 #HttpOnly_ 行与无前导点 TRUE 行）
    yt_netscape = (
        "# Netscape HTTP Cookie File\n"
        f"#HttpOnly_.youtube.com\tTRUE\t/\tTRUE\t2147483647\tLOGIN_INFO\t{yt_sapisid}\n"
        "youtube.com\tTRUE\t/\tTRUE\t2147483647\tYSC\tysc_tok_123\n"
    )
    r2 = admin_client.put(
        "/api/admin/secrets/media-cookies",
        json={"cookies_text": yt_netscape, "merge": True},
    )
    assert r2.status_code == 200
    assert yt_sapisid not in r2.text
    assert bili_sess not in r2.text
    mc2 = r2.json()["media_cookies"]
    assert set(mc2["domains"]) == {"bilibili.com", "youtube.com"}
    assert mc2["count"] == 5

    # 6. 清除网页 Cookies → 删除文件并恢复未设置
    r3 = admin_client.put(
        "/api/admin/secrets/media-cookies",
        json={"cookies_text": None},
    )
    assert r3.status_code == 200
    assert not ck_file.exists()
    assert r3.json()["media_cookies"]["set"] is False
    assert r3.json()["media_cookies"]["source"] == "unset"
    assert r3.json()["media_cookies"]["count"] == 0


def test_bilibili_cookies_unlock_ai_subtitles_and_412_guidance(tmp_path, monkeypatch):
    """验证 B 站未登录 412 给出清晰弹窗指引；配置含 #HttpOnly_ SESSDATA 后按域名隔离发送并直接解锁免费 AI 字幕。"""
    from app import runtime

    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "ytdlp_cookies_file", "")
    monkeypatch.setattr(runtime, "COOKIES_PATH", tmp_path / "media-cookies.txt")
    monkeypatch.setattr(media, "_ytdlp_probe", lambda u: None)

    seen_cookie_headers: dict[str, str] = {}
    bili_sess = "sess_only_for_bilibili_412"

    def handler(request: httpx.Request) -> httpx.Response:
        u = str(request.url)
        ck = request.headers.get("cookie", "")
        seen_cookie_headers[request.url.host] = ck
        if "x/web-interface/view" in u:
            if f"SESSDATA={bili_sess}" not in ck:
                return httpx.Response(412, text="Precondition Failed")
            return httpx.Response(200, json={
                "code": 0,
                "data": {
                    "title": "从信仰生活出发，破解中国文化密码【程乐松】",
                    "owner": {"name": "程乐松"},
                    "desc": "文化哲学讲座",
                    "duration": 375,
                    "cid": 44157570343,
                    "subtitle": {"list": []},
                },
            })
        if "x/player/v2" in u:
            assert f"SESSDATA={bili_sess}" in ck
            return httpx.Response(200, json={
                "code": 0,
                "data": {
                    "subtitle": {
                        "subtitles": [
                            {"lan": "ai-zh", "subtitle_url": "//aisubtitle.hdslb.com/bfs/ai_subtitle/test.json"}
                        ]
                    }
                },
            })
        if "aisubtitle.hdslb.com" in u:
            # 严格按域名隔离：.bilibili.com 的 SESSDATA 绝不可泄漏给 hdslb.com 或任何其他域名
            assert bili_sess not in ck
            return httpx.Response(200, json={
                "body": [
                    {"from": 1.0, "to": 6.0, "content": "大家好，今天我们从信仰生活出发，一起探讨中国文化的深层秩序与精神脉络。"},
                    {"from": 6.5, "to": 12.0, "content": "理解这一文化密码的关键，在于观察日常仪式与价值认同之间的内在张力。"},
                ]
            })
        raise AssertionError(f"unexpected url: {u}")

    transport = httpx.MockTransport(handler)
    orig_client = media.httpx.Client
    monkeypatch.setattr(media.httpx, "Client", lambda *a, **kw: orig_client(*a, transport=transport, **kw))

    # 1. 无 Cookies 时遭遇 B 站 412 风控 → 明确提示 412 与「媒体站点 Cookies」弹窗指引（绝不报 500）
    class _412YDL:
        def __init__(self, opts): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def download(self, urls): raise RuntimeError("ERROR: [BiliBili] 1x7kHzbEnf: HTTP Error 412: Precondition Failed")

    import yt_dlp
    monkeypatch.setattr(yt_dlp, "YoutubeDL", _412YDL)

    with pytest.raises(IngestError) as ei:
        parse_url("https://www.bilibili.com/video/BV1x7kHzbEnf/")
    msg = str(ei.value)
    assert "412" in msg
    assert "媒体站点 Cookies" in msg
    assert "SESSDATA" in msg

    # 2. 保存含 #HttpOnly_ 的 B 站 Netscape Cookies 后，httpx 带上 SESSDATA 直连 view + player/v2 解锁免费 AI 字幕
    bili_netscape = (
        "# Netscape HTTP Cookie File\n"
        f"#HttpOnly_.bilibili.com\tTRUE\t/\tTRUE\t2147483647\tSESSDATA\t{bili_sess}\n"
        ".bilibili.com\tTRUE\t/\tFALSE\t2147483647\tbuvid3\tBUV_XYZ\n"
    )
    runtime.update_media_cookies(settings, bili_netscape, merge=False, user="admin")
    seen_cookie_headers.clear()

    doc = parse_url("https://www.bilibili.com/video/BV1x7kHzbEnf/")
    assert doc.title == "从信仰生活出发，破解中国文化密码【程乐松】"
    assert doc.meta["extract_method"] == "bilibili_cc"
    assert "中国文化的深层秩序" in doc.text
    assert f"SESSDATA={bili_sess}" in seen_cookie_headers.get("api.bilibili.com", "")
    assert bili_sess not in seen_cookie_headers.get("aisubtitle.hdslb.com", "")
