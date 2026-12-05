"""超长文本全量保真引擎核心组件（第一层 Token 感知准入 + 第二层分卷无损切分与原文按需回查索引）。

零外部依赖，纯 Python 实现，供五阶剖析流水线（pipeline.py）与三阶段深度改写（rewrite.py）共用：
1. 混合语言 Token 估算器（estimate_tokens / text_token_profile）：
   - 区分中文 CJK（~0.95 tok/字）、英文拉丁字母与空白（~0.255 tok/字）、数字/公式符号（~0.42 tok/字）与其他 Unicode（~0.70 tok/字）；
   - 避免用“按纯中文估算的字符阈值”误伤英文长著（例如 115 万字符英文原著实际仅约 31 万 tokens，远低于 1M 窗口安全上限）。
2. 模型与配置自适应预算（effective_session_token_limit / effective_direct_token_limit / effective_rewrite_token_limit）：
   - 同时兼容新版 *_TOKENS 预算与历史 *_CHARS 阈值覆盖（若测试或用户显式收紧/放宽旧字符上限，自动协同生效）。
3. 结构化段落切分、自然卷边界分卷与纯本地全文检索引擎（split_into_spans / partition_into_volumes / FullTextIndex）：
   - 沿自然章/节/页边界将超物理窗口的百万级巨著切分为严格落入单窗无损上限的若干卷（Volume）；
   - 建立零成本本地混合 BM25 + 精确段落编号（S001..SNNN）索引，支持在分析各阶与改写各章时实时回查 100% 原始 verbatim 正文。
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from .config import settings
from .ingest import chunk_text, truncate_utf8, utf8_len

# ---------------------------------------------------------------- 1. 混合语言 Token 估算器
# 四个字符类彼此完全互斥，用 C 加速正则分段统计，百万字符仅需 ~15ms
_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]+")
_CJK_PUNCT_RE = re.compile(r"[\u3000-\u303f\uff00-\uffef]+")
_ASCII_WORD_WS_RE = re.compile(r"[A-Za-z \t\r\n]+")
_ASCII_NUM_SYM_RE = re.compile(r"[0-9\x21-\x2f\x3a-\x40\x5b-\x60\x7b-\x7e]+")

# 历史默认字符阈值（用于判断用户/测试是否显式覆盖了旧 *_MAX_CHARS 参数）
DEFAULT_AGY_SESSION_MAX_CHARS = 550_000
DEFAULT_CODEX_SESSION_MAX_CHARS = 450_000
DEFAULT_MAX_DIRECT_CHARS = 240_000
DEFAULT_REWRITE_MAX_CHARS = 80_000


def text_token_profile(text: str, *, total_chars_override: int = 0) -> dict[str, Any]:
    """统计文本语言构成与估算 Token 数（支持用摘录样本按比例外推总字符数）。"""
    s = text or ""
    sample_len = len(s)
    total_chars = max(sample_len, int(total_chars_override or 0))
    if sample_len == 0:
        # 无文本样本时按最保守的中文密度（0.95 tok/char）估算，绝不低估
        est = max(0, int(math.ceil(total_chars * 0.95))) if total_chars > 0 else 0
        return {
            "chars": total_chars,
            "est_tokens": est,
            "cjk_ratio": 0.0,
            "latin_ratio": 0.0,
            "tokens_per_char": 0.95 if total_chars > 0 else 0.0,
            "chars_per_token": round(1.0 / 0.95, 2) if total_chars > 0 else 0.0,
            "lang_hint": "未知",
        }

    cjk = sum(len(m) for m in _CJK_RE.findall(s))
    cjk_p = sum(len(m) for m in _CJK_PUNCT_RE.findall(s))
    latin = sum(len(m) for m in _ASCII_WORD_WS_RE.findall(s))
    num_sym = sum(len(m) for m in _ASCII_NUM_SYM_RE.findall(s))
    other = max(0, sample_len - cjk - cjk_p - latin - num_sym)

    sample_tokens = cjk * 0.95 + cjk_p * 0.65 + latin * 0.255 + num_sym * 0.42 + other * 0.70
    tpc = sample_tokens / sample_len
    est_tokens = max(1, int(math.ceil(total_chars * tpc)))
    cjk_ratio = (cjk + cjk_p) / sample_len
    latin_ratio = (latin + num_sym) / sample_len
    if cjk_ratio >= 0.35 and latin_ratio >= 0.35:
        lang_hint = "中英混合"
    elif cjk_ratio >= 0.20:
        lang_hint = "中文为主"
    elif latin_ratio >= 0.55:
        lang_hint = "英文为主"
    else:
        lang_hint = "多语/符号混合"
    return {
        "chars": total_chars,
        "est_tokens": est_tokens,
        "cjk_ratio": round(cjk_ratio, 3),
        "latin_ratio": round(latin_ratio, 3),
        "tokens_per_char": round(tpc, 4),
        "chars_per_token": round(1.0 / max(tpc, 0.05), 2),
        "lang_hint": lang_hint,
    }


def estimate_tokens(text: str) -> int:
    """快速估算文本 Token 数（中英文及公式混合感知）。"""
    if not text:
        return 0
    return int(text_token_profile(text)["est_tokens"])


def estimate_tokens_from_meta(char_count: int, sample_text: str = "") -> int:
    """仅有元信息 char_count 与部分样本（如 excerpt）时估算全文 Token 数。"""
    n = max(0, int(char_count or 0))
    if n <= 0:
        return 0
    if sample_text and len(sample_text) >= 40:
        return int(text_token_profile(sample_text[:8_000], total_chars_override=n)["est_tokens"])
    return int(math.ceil(n * 0.95))


# ---------------------------------------------------------------- 2. 自适应 Token 预算（兼容历史字符上限）
def _harmonize_token_and_legacy_char_limit(token_cap: int, legacy_chars: int, legacy_default: int) -> int:
    """将新版 Token 上限与旧版 *_MAX_CHARS 配置协调一致：
    - 旧字符上限保持默认值时：完全以 Token 上限为准（英文自动释放 ~3.5 倍字符容量）；
    - 旧字符上限被显式收紧（< 默认值，如用户调小或单元测试覆盖）：同步按中文等效收紧 Token 上限；
    - 旧字符上限被显式调高（> 默认值）：允许按等效 Token 同步抬高上限。
    """
    cap = max(2_000, int(token_cap or 0))
    lc = int(legacy_chars or 0)
    if lc <= 0 or lc == legacy_default:
        return cap
    legacy_as_tok = max(1_000, int(lc * 0.92))
    if lc < legacy_default:
        return min(cap, legacy_as_tok)
    return max(cap, legacy_as_tok)


def effective_session_token_limit(provider: str, model: str = "") -> int:
    """返回无损持久会话（agy_cli / codex_cli）的原文安全 Token 上限。"""
    if provider == "codex_cli":
        base = int(getattr(settings, "codex_session_max_tokens", 380_000) or 380_000)
        return _harmonize_token_and_legacy_char_limit(
            base, int(settings.codex_session_max_chars), DEFAULT_CODEX_SESSION_MAX_CHARS,
        )
    base = int(getattr(settings, "agy_session_max_tokens", 380_000) or 380_000)
    # 适配 Antigravity 当前 512K 平台窗口留足五阶与思考余量（网页设置 AGY_SESSION_MAX_TOKENS 最高可配至 1,600,000）
    return _harmonize_token_and_legacy_char_limit(
        base, int(settings.agy_session_max_chars), DEFAULT_AGY_SESSION_MAX_CHARS,
    )


def effective_direct_token_limit(provider: str = "", model: str = "") -> int:
    """返回无状态直读模式（API / 非会话模式）的原文安全 Token 上限。"""
    base = int(getattr(settings, "max_direct_tokens", 240_000) or 240_000)
    return _harmonize_token_and_legacy_char_limit(
        base, int(settings.max_direct_chars), DEFAULT_MAX_DIRECT_CHARS,
    )


def effective_rewrite_token_limit(medium: str = "") -> int:
    """返回论文/文章深度改写的 Token 上限（避免 20 万字符英文论文被按中文字符上限误杀为书籍）。"""
    base_chars = int(settings.rewrite_max_chars)
    base_tok = max(5_000, int(base_chars * 0.95))
    if medium == "学术论文":
        return max(base_tok, 115_000)
    return base_tok


def fits_session_lossless(text: str, provider: str, model: str = "") -> tuple[bool, dict[str, Any], int]:
    """判定文本是否可 100% 装入无损持久会话：返回 (fits, token_profile, token_limit)。"""
    prof = text_token_profile(text)
    tok_limit = effective_session_token_limit(provider, model)
    # 若旧字符阈值被显式收紧到低于默认值（例如测试设为 5000 字符），同时校验字符上限以保持 100% 行为兼容
    legacy_cap = int(settings.codex_session_max_chars if provider == "codex_cli" else settings.agy_session_max_chars)
    legacy_def = DEFAULT_CODEX_SESSION_MAX_CHARS if provider == "codex_cli" else DEFAULT_AGY_SESSION_MAX_CHARS
    if legacy_cap < legacy_def and prof["chars"] > legacy_cap:
        return False, prof, tok_limit
    return prof["est_tokens"] <= tok_limit, prof, tok_limit


def fits_direct_lossless(text: str, provider: str = "", model: str = "", *, max_direct_chars_override: int = 0) -> tuple[bool, dict[str, Any], int]:
    """判定文本是否可直接整篇送入无状态直读：返回 (fits, token_profile, token_limit)。"""
    prof = text_token_profile(text)
    lc = int(max_direct_chars_override or settings.max_direct_chars)
    tok_limit = _harmonize_token_and_legacy_char_limit(
        int(getattr(settings, "max_direct_tokens", 240_000) or 240_000),
        lc,
        DEFAULT_MAX_DIRECT_CHARS,
    )
    if lc < DEFAULT_MAX_DIRECT_CHARS and prof["chars"] > lc:
        return False, prof, tok_limit
    return prof["est_tokens"] <= tok_limit, prof, tok_limit


# ---------------------------------------------------------------- 3. 结构化分段、自然卷切分与全文检索索引
_HEADING_RE = re.compile(
    r"^(?:"
    r"#{1,4}\s+.+|"
    r"(?:CHAPTER|Chapter|PART|Part|SECTION|Section|APPENDIX|Appendix|BOOK|Book|VOLUME|Volume)\s+[0-9IVXLC]+(?:[:.\-—\s].*)?|"
    r"第\s*[一二三四五六七八九十百千万零〇\d]+\s*[卷部篇章节回讲编](?:[:：.\s—\-].*)?"
    r")$"
)
_PAGE_RE = re.compile(r"^\[p\.(\d+)\]$")


@dataclass
class TextSpan:
    span_id: str
    title: str
    start_char: int
    end_char: int
    text: str
    est_tokens: int
    volume_index: int = 1

    @property
    def char_count(self) -> int:
        return len(self.text)


@dataclass
class Volume:
    volume_index: int
    title: str
    span_ids: list[str]
    start_char: int
    end_char: int
    text: str
    est_tokens: int
    spans: list[TextSpan] = field(default_factory=list)

    @property
    def char_count(self) -> int:
        return len(self.text)


def _first_clue(text: str, limit: int = 72) -> str:
    for ln in (text or "").splitlines():
        s = ln.strip().lstrip("#").strip()
        if s and not _PAGE_RE.match(s):
            return s[:limit] + ("…" if len(s) > limit else "")
    return ""


def split_into_spans(text: str, *, target_span_chars: int = 4_800, max_span_chars: int = 8_500) -> list[TextSpan]:
    """将全文沿自然章节/标题与段落边界切分为带编号（S001..SNNN）的原文片段，保持 100% 原始字符零丢失。"""
    raw = text or ""
    if not raw.strip():
        return []

    # 1. 按自然标题边界初分段落组
    blocks: list[tuple[str, int, str]] = []  # (heading_title, start_offset, body)
    lines = raw.splitlines(keepends=True)
    cur_title = ""
    cur_page = ""
    cur_start = 0
    buf: list[str] = []
    offset = 0

    def _flush() -> None:
        nonlocal buf
        joined = "".join(buf)
        if joined.strip():
            title = cur_title or (f"[p.{cur_page}]" if cur_page else "")
            blocks.append((title, cur_start, joined))
        buf = []

    for ln in lines:
        stripped = ln.strip()
        m_page = _PAGE_RE.match(stripped)
        if m_page:
            cur_page = m_page.group(1)
        if stripped and len(stripped) <= 120 and _HEADING_RE.match(stripped):
            if buf and sum(len(x) for x in buf) >= 200:
                _flush()
                cur_start = offset
                cur_title = stripped.lstrip("#").strip()
                if cur_page and "[p." not in cur_title:
                    cur_title = f"{cur_title} [p.{cur_page}]"
            elif not cur_title:
                cur_title = stripped.lstrip("#").strip()
        buf.append(ln)
        offset += len(ln)
    _flush()

    # 2. 对过长的章节按段落边界细分，对过碎的微段向后合并（不跨大标题）
    spans: list[TextSpan] = []
    seq = 0
    for title, b_start, body in blocks:
        if len(body) <= max_span_chars:
            pieces = [(0, body)]
        else:
            # 细分大章节：按 chunk_text 在段落/句边界切分，保留精确字符偏移
            sub_texts = chunk_text(body, target_span_chars)
            pieces = []
            pos = 0
            for st in sub_texts:
                found = body.find(st[:80], pos)
                rel = found if found >= 0 else pos
                pieces.append((rel, st))
                pos = rel + len(st)
        for sub_i, (rel, part) in enumerate(pieces, 1):
            clean_part = part.strip()
            if not clean_part:
                continue
            seq += 1
            base_title = title or _first_clue(clean_part, 56) or f"片段 {seq}"
            sp_title = f"{base_title} ({sub_i}/{len(pieces)})" if len(pieces) > 1 else base_title
            spans.append(TextSpan(
                span_id=f"S{seq:03d}",
                title=sp_title[:90],
                start_char=b_start + rel,
                end_char=b_start + rel + len(clean_part),
                text=clean_part,
                est_tokens=estimate_tokens(clean_part),
            ))
    return spans


def partition_into_volumes(spans: list[TextSpan], max_volume_tokens: int) -> list[Volume]:
    """将全文 Span 列表按自然边界切分为若干严格位于 max_volume_tokens 内的无损卷（Volume）。"""
    if not spans:
        return []
    cap = max(2_000, int(max_volume_tokens or 350_000))
    vols: list[Volume] = []
    cur: list[TextSpan] = []
    cur_tok = 0

    def _emit() -> None:
        nonlocal cur, cur_tok
        if not cur:
            return
        v_idx = len(vols) + 1
        for sp in cur:
            sp.volume_index = v_idx
        first_t = cur[0].title[:36]
        last_t = cur[-1].title[:36]
        span_range = f"{cur[0].span_id}–{cur[-1].span_id}" if len(cur) > 1 else cur[0].span_id
        v_title = f"第 {v_idx} 卷（{span_range}：{first_t}" + (f" … 至 {last_t}" if len(cur) > 1 and last_t != first_t else "") + "）"
        joined = "\n\n".join(f"[{sp.span_id} | {sp.title}]\n{sp.text}" for sp in cur)
        vols.append(Volume(
            volume_index=v_idx,
            title=v_title,
            span_ids=[sp.span_id for sp in cur],
            start_char=cur[0].start_char,
            end_char=cur[-1].end_char,
            text=joined,
            est_tokens=cur_tok,
            spans=list(cur),
        ))
        cur = []
        cur_tok = 0

    for sp in spans:
        # 每个 span 加上标题标头约增加 18 tokens
        sp_cost = sp.est_tokens + 18
        if cur and (cur_tok + sp_cost) > cap:
            _emit()
        cur.append(sp)
        cur_tok += sp_cost
    _emit()
    return vols


# ---------------------------------------------------------------- 4. 纯本地双语 BM25 + Span 全文检索引擎
_EN_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9_.\-+/%]{1,}")
_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]{2,}")
_STOPWORDS = frozenset({
    "the", "and", "for", "that", "this", "with", "from", "are", "was", "were", "have", "has", "had",
    "not", "but", "they", "their", "them", "been", "into", "over", "also", "more", "than", "when",
    "which", "what", "where", "there", "these", "those", "will", "would", "could", "should", "about",
    "such", "only", "very", "most", "some", "many", "much", "each", "other", "then", "does", "did",
    "的", "了", "在", "是", "和", "与", "或", "及", "对", "中", "为", "以", "由", "从", "而", "但", "并", "等",
})


def _tokenize_bilingual(text: str) -> list[str]:
    """双语零依赖分词：英文词/术语/数字符号 + 中文 2-gram 与关键 3-gram。"""
    if not text:
        return []
    low = text.lower()
    toks: list[str] = [t for t in _EN_TOKEN_RE.findall(low) if t not in _STOPWORDS and len(t) <= 48]
    for run in _CJK_RUN_RE.findall(text):
        n = len(run)
        if n <= 4 and run not in _STOPWORDS:
            toks.append(run)
        for i in range(n - 1):
            bg = run[i : i + 2]
            if bg not in _STOPWORDS:
                toks.append(bg)
    return toks


class FullTextIndex:
    """超长文零成本本地全文索引：支持按精确 span_id 直接读取与双语 BM25 原文回查。"""

    def __init__(self, text: str, *, spans: list[TextSpan] | None = None, max_volume_tokens: int = 0) -> None:
        self.text = text or ""
        self.profile = text_token_profile(self.text)
        self.spans: list[TextSpan] = list(spans) if spans is not None else split_into_spans(self.text)
        self.volumes: list[Volume] = (
            partition_into_volumes(self.spans, max_volume_tokens)
            if max_volume_tokens > 0 else []
        )
        self._by_id: dict[str, TextSpan] = {sp.span_id: sp for sp in self.spans}
        self._by_id_idx: dict[str, int] = {sp.span_id: i for i, sp in enumerate(self.spans)}

        # 构建倒排索引与 BM25 统计量
        self._postings: dict[str, list[tuple[int, int]]] = {}
        self._title_terms: list[set[str]] = []
        self._doc_lens: list[int] = []
        for idx, sp in enumerate(self.spans):
            title_toks = set(_tokenize_bilingual(sp.title))
            self._title_terms.append(title_toks)
            toks = _tokenize_bilingual(sp.title + "\n" + sp.text)
            self._doc_lens.append(len(toks))
            tf = Counter(toks)
            for term, cnt in tf.items():
                self._postings.setdefault(term, []).append((idx, cnt))
        self._avgdl = (sum(self._doc_lens) / len(self._doc_lens)) if self._doc_lens else 1.0
        self._n_docs = len(self.spans)

    def toc_map(self, *, max_entries: int = 120) -> str:
        """生成带精确 span_id、卷号与估算 token 数的全书结构导航目录。"""
        if not self.spans:
            return ""
        total = len(self.spans)
        if total <= max_entries:
            picked = self.spans
        else:
            # 均匀覆盖全书首尾及各章节，绝不丢弃中后段
            step = (total - 1) / max(1, max_entries - 1)
            idxs = sorted({int(round(i * step)) for i in range(max_entries)})
            picked = [self.spans[i] for i in idxs if i < total]
        lines = []
        has_vols = len(self.volumes) > 1
        for sp in picked:
            v_tag = f"卷{sp.volume_index} | " if has_vols else ""
            clue = _first_clue(sp.text, 52)
            extra = f" — {clue}" if clue and clue[:20] not in sp.title else ""
            lines.append(f"- {sp.span_id} [{v_tag}~{sp.est_tokens:,} tok] {sp.title}{extra}")
        if total > len(picked):
            lines.append(f"（全书共 {total} 个编号片段 S001–S{total:03d}，以上为均匀抽样目录，可按任意编号或关键词精确调取 100% 原文。）")
        return "\n".join(lines)

    def _score_query(self, query: str) -> dict[int, float]:
        q_toks = _tokenize_bilingual(query)
        if not q_toks or self._n_docs == 0:
            return {}
        scores: dict[int, float] = {}
        k1, b = 1.5, 0.75
        q_low = query.strip().lower()
        for term in set(q_toks):
            plist = self._postings.get(term)
            if not plist:
                continue
            df = len(plist)
            idf = math.log(1.0 + (self._n_docs - df + 0.5) / (df + 0.5))
            for doc_idx, tf in plist:
                dl = self._doc_lens[doc_idx] or 1
                denom = tf + k1 * (1.0 - b + b * dl / self._avgdl)
                sc = idf * (tf * (k1 + 1.0)) / max(denom, 1e-6)
                if term in self._title_terms[doc_idx]:
                    sc *= 1.45
                scores[doc_idx] = scores.get(doc_idx, 0.0) + sc
        # 精确短语加分（对英文公式/术语或中文专名极其有效）
        if len(q_low) >= 4:
            for doc_idx in list(scores.keys()):
                if q_low in self.spans[doc_idx].text.lower():
                    scores[doc_idx] *= 1.35
        return scores

    def retrieve(
        self,
        *,
        queries: list[str] | None = None,
        span_ids: list[str] | None = None,
        top_k: int = 6,
        max_tokens: int = 24_000,
        max_bytes: int = 0,
    ) -> list[TextSpan]:
        """混合调取 100% 原始 verbatim 片段：优先命中显式指定的 span_id，再补足 BM25 最高分匹配片段，严格遵守 token 与字节预算。"""
        if not self.spans:
            return []
        chosen_idxs: list[int] = []
        seen: set[int] = set()

        # 1) 显式点名的 span_id 优先（支持 "S014" 或 "14" 或 "S014-S016" 区间）
        for raw_id in (span_ids or []):
            s_id = str(raw_id or "").strip().upper()
            if not s_id:
                continue
            m_rng = re.match(r"^S?(\d+)\s*[-–~]\s*S?(\d+)$", s_id)
            if m_rng:
                lo, hi = int(m_rng.group(1)), int(m_rng.group(2))
                for n in range(lo, min(hi, lo + 4) + 1):
                    key = f"S{n:03d}"
                    idx = self._by_id_idx.get(key)
                    if idx is not None and idx not in seen:
                        seen.add(idx)
                        chosen_idxs.append(idx)
                continue
            if re.match(r"^\d+$", s_id):
                s_id = f"S{int(s_id):03d}"
            idx = self._by_id_idx.get(s_id)
            if idx is not None and idx not in seen:
                seen.add(idx)
                chosen_idxs.append(idx)

        # 2) 多查询 BM25 融合打分
        agg: dict[int, float] = {}
        for q in (queries or []):
            q_str = str(q or "").strip()
            if not q_str:
                continue
            for doc_idx, sc in self._score_query(q_str).items():
                agg[doc_idx] = agg.get(doc_idx, 0.0) + sc

        ranked = sorted(agg.items(), key=lambda kv: (-kv[1], kv[0]))
        for doc_idx, _ in ranked:
            if len(chosen_idxs) >= max(top_k, len(chosen_idxs)):
                break
            if doc_idx not in seen:
                seen.add(doc_idx)
                chosen_idxs.append(doc_idx)
            if len(chosen_idxs) >= top_k:
                break

        # 3) 按预算装填，保证绝不超 max_tokens 或 max_bytes，最后按原书先后顺序排列便于连贯阅读
        picked: list[TextSpan] = []
        used_tok = 0
        used_bytes = 0
        for idx in chosen_idxs[: max(top_k, len(span_ids or []))]:
            sp = self.spans[idx]
            sp_bytes = utf8_len(sp.text) + 160
            if picked and max_tokens > 0 and (used_tok + sp.est_tokens) > max_tokens:
                continue
            if picked and max_bytes > 0 and (used_bytes + sp_bytes) > max_bytes:
                continue
            if not picked and max_bytes > 0 and sp_bytes > max_bytes:
                # 单段超字节预算时安全截断首段而非返回空
                clipped = truncate_utf8(sp.text, max(1_000, max_bytes - 200), prefer_boundary=True)
                picked.append(TextSpan(
                    span_id=sp.span_id,
                    title=sp.title,
                    start_char=sp.start_char,
                    end_char=sp.start_char + len(clipped),
                    text=clipped,
                    est_tokens=estimate_tokens(clipped),
                    volume_index=sp.volume_index,
                ))
                break
            picked.append(sp)
            used_tok += sp.est_tokens
            used_bytes += sp_bytes
            if len(picked) >= top_k:
                break

        picked.sort(key=lambda s: s.start_char)
        return picked

    def format_verbatim_block(self, spans: list[TextSpan], *, tag: str = "verbatim_evidence", intro: str = "") -> str:
        if not spans:
            return ""
        has_vols = len(self.volumes) > 1
        parts = []
        for sp in spans:
            v_tag = f"卷 {sp.volume_index} | " if has_vols else ""
            parts.append(f'<span id="{sp.span_id}" location="{v_tag}{sp.title}" chars="{sp.char_count}">\n{sp.text}\n</span>')
        head = f"{intro}\n\n" if intro else ""
        return f"{head}<{tag} count=\"{len(spans)}\">\n" + "\n\n".join(parts) + f"\n</{tag}>"
