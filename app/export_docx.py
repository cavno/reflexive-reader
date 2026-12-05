"""Word (.docx) 精排导出引擎：纯程序本地排版生成标准 OOXML（.docx），绝不调用任何 AI 模型、不消耗任何 token/额度。

版式对标网页与 PDF 导出：
- A4 版心、暖纸学术编辑配色（零至四阶专属色 + 深度改写赤陶色）、中英双字体声明（微软雅黑 / 楷体 / Calibri / Georgia）；
- 首页独立封面抬头（无页眉页脚干扰），正文页带细线页眉（文档标题）与 Word 原生「第 X 页 / 共 Y 页」页脚；
- 原生 Word 标题大纲（Heading 1/2/3，打开 Word 左侧导航窗格即见完整目录，自动防孤立标题）；
- 固定列宽美学表格（暖色表头、跨页自动重复表头、行内防截断、无生硬黑网格）、色条引文/判定卡片、可视化五阶强度梯；
- 多模型对比在 ≥3 个模型时自动切换为 A4 横向节展示宽矩阵，跨模型深度改写与单模型详情自动切回 A4 纵向节；
- 支持嵌入浏览器端离屏渲染的高清 Mermaid 论证图 / 因果回路图 PNG（严格校验 PNG 文件头与尺寸）。
"""
from __future__ import annotations

import io
import re
import struct
from datetime import datetime
from typing import Any

from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from .config import CLI_PROVIDERS, settings
from .labels import LABELS
from .orders import ORDER_BY_LEVEL
from .report_md import (
    PRESENCE_MARK,
    _CN_NUM,
    _LETTERS,
    _STATUS_CN,
    _fmt_dur,
    _is_flat,
    _job_presence,
    _job_score,
    _model_display,
    compute_compare_findings,
)
from .rewrite import format_rewrite_fidelity, resolve_rewrite_version

# ---------------------------------------------------------------- 视觉色板（与 static/style.css 保持一致）
C_INK = "26211C"
C_INK2 = "595149"
C_INK3 = "857C72"
C_RULE = "DDD5C7"
C_RULE2 = "ECE6DA"
C_PAPER = "F7F2E7"
C_CARD = "FCFBF8"
C_TBL_HEAD = "F2ECE0"
C_ACCENT = "AC4429"  # 深度改写 / 品牌赤陶色

ORDER_COLORS = {
    0: "787162",  # 零阶 · 体裁（暖灰）
    1: "2E5B88",  # 一阶 · 证明（普鲁士蓝）
    2: "3A734D",  # 二阶 · 生成（松绿）
    3: "A36629",  # 三阶 · 学习（赭琥珀）
    4: "8A3838",  # 四阶 · 反身（绯褐）
}
ORDER_TINTS = {
    0: "F4F2ED",
    1: "EEF4FA",
    2: "EEF6F1",
    3: "FBF4EA",
    4: "FAEEEE",
}
PRES_STYLE = {
    "显性": ("255733", "E7F4EC"),
    "隐性": ("80521A", "FBF1DC"),
    "缺席": ("6E665C", "F0EDE7"),
}

FONT_SANS_EA = "微软雅黑"
FONT_SANS_LATIN = "Calibri"
FONT_QUOTE_EA = "楷体"
FONT_QUOTE_LATIN = "Georgia"
FONT_MONO_LATIN = "Consolas"

PORTRAIT_WIDTH_CM = 17.4   # A4 21.0 - 2*1.8
LANDSCAPE_WIDTH_CM = 26.5  # A4 29.7 - 2*1.6

_XML_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_BOLD_SPLIT_RE = re.compile(r"(\*\*[^*]+\*\*)")
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"

_SKIP_ORDER_FIELDS = {
    "summary", "text_engagement", "evidence", "revision_notes", "_warnings",
    "propositions", "arguments", "classification_confidence", "thesis",
    "central_question", "title", "presence", "order_structure",
    "author", "medium", "adler_kind", "subject_domain",
}


# ---------------------------------------------------------------- 基础文本与格式化工具
def _s(v: Any) -> str:
    if v is None:
        return ""
    return _XML_CTRL_RE.sub("", str(v))


def _label(k: str) -> str:
    return LABELS.get(k, k)


def _fmt_scalar(v: Any) -> str:
    if v is None or v == "":
        return ""
    if isinstance(v, bool):
        return "是" if v else "否"
    if isinstance(v, float):
        return f"{v:.2f}"
    return _s(v)


def _fmt_ts(ts: Any) -> str:
    try:
        t = float(ts)
        if t <= 0:
            return ""
        return datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError, OSError):
        return ""


def _fmt_tok(n: Any) -> str:
    try:
        v = int(n or 0)
    except (TypeError, ValueError):
        return "0"
    return f"{v / 1000:.1f}k" if v >= 10000 else f"{v:,}"


def _is_empty(v: Any) -> bool:
    return v is None or v == "" or v == [] or v == {}


def _pct(x: Any) -> int:
    try:
        return max(0, min(100, round(float(x) * 100)))
    except (TypeError, ValueError):
        return 0


def _bar_str(score: Any, width: int = 10) -> str:
    p = _pct(score)
    filled = round(p / 100 * width)
    return "█" * filled + "░" * (width - filled) + f"  {p}%"


def _report_title(job: dict) -> str:
    d = job.get("document") or {}
    o0 = ((job.get("orders") or {}).get("0") or {}).get("current") or {}
    lib = job.get("library") or {}
    return _s(lib.get("title") or o0.get("title") or d.get("title") or job.get("id") or "五阶反身剖析报告").strip()


def _compare_title(jobs: list[dict]) -> str:
    return _report_title(jobs[0]) if jobs else "多模型对比报告"


def _png_dimensions(png_bytes: bytes) -> tuple[int, int] | None:
    if not isinstance(png_bytes, (bytes, bytearray)) or len(png_bytes) < 24:
        return None
    if bytes(png_bytes[:8]) != _PNG_MAGIC:
        return None
    try:
        w, h = struct.unpack(">II", png_bytes[16:24])
        if w > 0 and h > 0:
            return int(w), int(h)
    except struct.error:
        pass
    return None


# ---------------------------------------------------------------- OOXML 底层排版原语
def _set_run_font(
    run,
    *,
    east_asia: str = FONT_SANS_EA,
    ascii_font: str = FONT_SANS_LATIN,
    size_pt: float | None = None,
    bold: bool | None = None,
    italic: bool | None = None,
    color_hex: str | None = None,
) -> None:
    run.font.name = ascii_font
    if size_pt is not None:
        run.font.size = Pt(size_pt)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic
    if color_hex:
        run.font.color.rgb = RGBColor.from_string(color_hex.lstrip("#"))
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:ascii"), ascii_font)
    rFonts.set(qn("w:hAnsi"), ascii_font)
    rFonts.set(qn("w:eastAsia"), east_asia)
    rFonts.set(qn("w:cs"), ascii_font)


def _set_style_font(style, *, east_asia: str = FONT_SANS_EA, ascii_font: str = FONT_SANS_LATIN,
                    size_pt: float | None = None, bold: bool | None = None, color_hex: str | None = None) -> None:
    style.font.name = ascii_font
    if size_pt is not None:
        style.font.size = Pt(size_pt)
    if bold is not None:
        style.font.bold = bold
    if color_hex:
        style.font.color.rgb = RGBColor.from_string(color_hex.lstrip("#"))
    rPr = style.element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:ascii"), ascii_font)
    rFonts.set(qn("w:hAnsi"), ascii_font)
    rFonts.set(qn("w:eastAsia"), east_asia)
    rFonts.set(qn("w:cs"), ascii_font)


def _set_p_border(p, *, bottom: tuple[str, int] | None = None, left: tuple[str, int] | None = None,
                  top: tuple[str, int] | None = None, space: int = 4) -> None:
    pPr = p._p.get_or_add_pPr()
    pBdr = pPr.find(qn("w:pBdr"))
    if pBdr is None:
        pBdr = OxmlElement("w:pBdr")
        pPr.append(pBdr)
    for side, spec in (("top", top), ("bottom", bottom), ("left", left)):
        if not spec:
            continue
        color, sz = spec
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), str(sz))
        el.set(qn("w:space"), str(space))
        el.set(qn("w:color"), color.lstrip("#"))
        pBdr.append(el)


def _set_cell_shading(cell, fill_hex: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    for old in tcPr.findall(qn("w:shd")):
        tcPr.remove(old)
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill_hex.lstrip("#"))
    tcPr.append(shd)


def _set_cell_margins(cell, *, top: int = 90, bottom: int = 90, left: int = 130, right: int = 130) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = tcPr.find(qn("w:tcMar"))
    if tcMar is None:
        tcMar = OxmlElement("w:tcMar")
        tcPr.append(tcMar)
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        for old in tcMar.findall(qn(f"w:{side}")):
            tcMar.remove(old)
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:w"), str(val))
        el.set(qn("w:type"), "dxa")
        tcMar.append(el)


def _set_cell_borders(cell, **sides: tuple[str, int] | None) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    for old in tcPr.findall(qn("w:tcBorders")):
        tcPr.remove(old)
    tcB = OxmlElement("w:tcBorders")
    for side in ("top", "left", "bottom", "right"):
        spec = sides.get(side)
        el = OxmlElement(f"w:{side}")
        if spec is None:
            el.set(qn("w:val"), "none")
        else:
            color, sz = spec
            el.set(qn("w:val"), "single")
            el.set(qn("w:sz"), str(sz))
            el.set(qn("w:space"), "0")
            el.set(qn("w:color"), color.lstrip("#"))
        tcB.append(el)
    tcPr.append(tcB)


def _set_table_borders(
    table,
    *,
    outer: str = C_RULE,
    inside_h: str = C_RULE2,
    inside_v: str | None = C_RULE2,
) -> None:
    tblPr = table._tbl.tblPr
    for old in tblPr.findall(qn("w:tblBorders")):
        tblPr.remove(old)
    borders = OxmlElement("w:tblBorders")
    specs = {
        "top": (outer, 6),
        "bottom": (outer, 6),
        "left": (outer, 4) if outer else None,
        "right": (outer, 4) if outer else None,
        "insideH": (inside_h, 4) if inside_h else None,
        "insideV": (inside_v, 4) if inside_v else None,
    }
    for name, spec in specs.items():
        el = OxmlElement(f"w:{name}")
        if not spec:
            el.set(qn("w:val"), "none")
        else:
            color, sz = spec
            el.set(qn("w:val"), "single")
            el.set(qn("w:sz"), str(sz))
            el.set(qn("w:space"), "0")
            el.set(qn("w:color"), color.lstrip("#"))
        borders.append(el)
    tblPr.append(borders)


def _cm_to_dxa(cm_val: float) -> int:
    return max(100, int(round(cm_val * 566.929)))


def _set_table_layout_fixed(table, col_widths_cm: list[float]) -> None:
    total_dxa = sum(_cm_to_dxa(w) for w in col_widths_cm)
    tblPr = table._tbl.tblPr
    for tag in ("w:tblW", "w:tblLayout"):
        for old in tblPr.findall(qn(tag)):
            tblPr.remove(old)
    tblW = OxmlElement("w:tblW")
    tblW.set(qn("w:w"), str(total_dxa))
    tblW.set(qn("w:type"), "dxa")
    tblPr.append(tblW)
    tblLayout = OxmlElement("w:tblLayout")
    tblLayout.set(qn("w:type"), "fixed")
    tblPr.append(tblLayout)

    tblGrid = table._tbl.tblGrid
    if tblGrid is not None:
        table._tbl.remove(tblGrid)
    grid = OxmlElement("w:tblGrid")
    for w in col_widths_cm:
        gc = OxmlElement("w:gridCol")
        gc.set(qn("w:w"), str(_cm_to_dxa(w)))
        grid.append(gc)
    table._tbl.insert(1, grid)

    for row in table.rows:
        for cell, w in zip(row.cells, col_widths_cm):
            tcPr = cell._tc.get_or_add_tcPr()
            for old in tcPr.findall(qn("w:tcW")):
                tcPr.remove(old)
            tcW = OxmlElement("w:tcW")
            tcW.set(qn("w:w"), str(_cm_to_dxa(w)))
            tcW.set(qn("w:type"), "dxa")
            tcPr.append(tcW)


def _set_row_header(row) -> None:
    trPr = row._tr.get_or_add_trPr()
    if trPr.find(qn("w:tblHeader")) is None:
        trPr.append(OxmlElement("w:tblHeader"))


def _set_row_cant_split(row) -> None:
    trPr = row._tr.get_or_add_trPr()
    if trPr.find(qn("w:cantSplit")) is None:
        trPr.append(OxmlElement("w:cantSplit"))


def _add_field(p, field_name: str, *, size_pt: float = 8.5, color_hex: str = C_INK3) -> None:
    r_begin = p.add_run()
    _set_run_font(r_begin, size_pt=size_pt, color_hex=color_hex)
    fld1 = OxmlElement("w:fldChar")
    fld1.set(qn("w:fldCharType"), "begin")
    r_begin._r.append(fld1)

    r_instr = p.add_run()
    _set_run_font(r_instr, size_pt=size_pt, color_hex=color_hex)
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" {field_name} "
    r_instr._r.append(instr)

    r_sep = p.add_run()
    _set_run_font(r_sep, size_pt=size_pt, color_hex=color_hex)
    fld2 = OxmlElement("w:fldChar")
    fld2.set(qn("w:fldCharType"), "separate")
    r_sep._r.append(fld2)

    r_val = p.add_run("1")
    _set_run_font(r_val, size_pt=size_pt, color_hex=color_hex)

    r_end = p.add_run()
    _set_run_font(r_end, size_pt=size_pt, color_hex=color_hex)
    fld3 = OxmlElement("w:fldChar")
    fld3.set(qn("w:fldCharType"), "end")
    r_end._r.append(fld3)


def _configure_section(section, *, title: str, landscape: bool = False, first_page_blank: bool = False) -> float:
    if landscape:
        section.orientation = WD_ORIENT.LANDSCAPE
        section.page_width = Cm(29.7)
        section.page_height = Cm(21.0)
        section.top_margin = Cm(1.7)
        section.bottom_margin = Cm(1.7)
        section.left_margin = Cm(1.6)
        section.right_margin = Cm(1.6)
        usable = LANDSCAPE_WIDTH_CM
    else:
        section.orientation = WD_ORIENT.PORTRAIT
        section.page_width = Cm(21.0)
        section.page_height = Cm(29.7)
        section.top_margin = Cm(2.0)
        section.bottom_margin = Cm(2.0)
        section.left_margin = Cm(1.8)
        section.right_margin = Cm(1.8)
        usable = PORTRAIT_WIDTH_CM

    section.header_distance = Cm(1.0)
    section.footer_distance = Cm(1.0)
    section.different_first_page_header_footer = first_page_blank

    hdr = section.header
    hdr.is_linked_to_previous = False
    hp = hdr.paragraphs[0]
    hp.text = ""
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    hp.paragraph_format.space_after = Pt(3)
    hr = hp.add_run(_s(title)[:72])
    _set_run_font(hr, size_pt=8.5, color_hex=C_INK3)
    _set_p_border(hp, bottom=(C_RULE, 4), space=3)

    ftr = section.footer
    ftr.is_linked_to_previous = False
    fp = ftr.paragraphs[0]
    fp.text = ""
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fp.paragraph_format.space_before = Pt(3)
    _set_p_border(fp, top=(C_RULE2, 4), space=3)
    r1 = fp.add_run("五阶反身阅读器  ·  第 ")
    _set_run_font(r1, size_pt=8.5, color_hex=C_INK3)
    _add_field(fp, "PAGE", size_pt=8.5, color_hex=C_INK3)
    r2 = fp.add_run(" 页 / 共 ")
    _set_run_font(r2, size_pt=8.5, color_hex=C_INK3)
    _add_field(fp, "NUMPAGES", size_pt=8.5, color_hex=C_INK3)
    r3 = fp.add_run(" 页")
    _set_run_font(r3, size_pt=8.5, color_hex=C_INK3)
    return usable


def _new_document(header_title: str) -> tuple[Document, float]:
    doc = Document()
    # 打开时自动刷新页码/目录域
    upd = OxmlElement("w:updateFields")
    upd.set(qn("w:val"), "true")
    doc.settings.element.append(upd)

    normal = doc.styles["Normal"]
    _set_style_font(normal, east_asia=FONT_SANS_EA, ascii_font=FONT_SANS_LATIN, size_pt=10.0, color_hex=C_INK)
    normal.paragraph_format.line_spacing = 1.42
    normal.paragraph_format.space_after = Pt(5)
    normal.paragraph_format.widow_control = True

    for lvl, sz, sb, sa in ((1, 15.5, 16, 7), (2, 12.5, 13, 5), (3, 10.8, 10, 4)):
        st = doc.styles[f"Heading {lvl}"]
        _set_style_font(st, east_asia=FONT_SANS_EA, ascii_font=FONT_SANS_LATIN, size_pt=sz, bold=True, color_hex=C_INK)
        st.paragraph_format.space_before = Pt(sb)
        st.paragraph_format.space_after = Pt(sa)
        st.paragraph_format.keep_with_next = True
        st.paragraph_format.line_spacing = 1.25

    usable = _configure_section(doc.sections[0], title=header_title, landscape=False, first_page_blank=True)
    return doc, usable


# ---------------------------------------------------------------- 高层排版组件
def _add_p(
    container,
    text: str = "",
    *,
    size_pt: float = 10.0,
    bold: bool = False,
    italic: bool = False,
    color_hex: str = C_INK,
    east_asia: str = FONT_SANS_EA,
    ascii_font: str = FONT_SANS_LATIN,
    space_before: float = 0,
    space_after: float = 5,
    line_spacing: float = 1.42,
    align: WD_ALIGN_PARAGRAPH | None = None,
    keep_with_next: bool = False,
) -> Any:
    p = container.add_paragraph()
    if align is not None:
        p.alignment = align
    pf = p.paragraph_format
    pf.space_before = Pt(space_before)
    pf.space_after = Pt(space_after)
    pf.line_spacing = line_spacing
    pf.keep_with_next = keep_with_next
    pf.widow_control = True
    if text:
        r = p.add_run(_s(text))
        _set_run_font(r, east_asia=east_asia, ascii_font=ascii_font, size_pt=size_pt,
                      bold=bold, italic=italic, color_hex=color_hex)
    return p


def _add_rich_para(
    container,
    text: str,
    *,
    size_pt: float = 10.2,
    color_hex: str = C_INK,
    east_asia: str = FONT_SANS_EA,
    ascii_font: str = FONT_SANS_LATIN,
    line_spacing: float = 1.55,
    space_after: float = 7,
    justify: bool = True,
) -> Any:
    """渲染支持 **加粗** 与单换行符的正文段落。"""
    p = container.add_paragraph()
    if justify:
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf = p.paragraph_format
    pf.space_before = Pt(0)
    pf.space_after = Pt(space_after)
    pf.line_spacing = line_spacing
    pf.widow_control = True
    clean = _s(text)
    for part in _BOLD_SPLIT_RE.split(clean):
        if not part:
            continue
        is_bold = len(part) >= 4 and part.startswith("**") and part.endswith("**")
        chunk = part[2:-2] if is_bold else part
        lines = chunk.split("\n")
        for idx, seg in enumerate(lines):
            if seg:
                r = p.add_run(seg)
                _set_run_font(r, east_asia=east_asia, ascii_font=ascii_font, size_pt=size_pt,
                              bold=is_bold, color_hex=color_hex)
            if idx < len(lines) - 1:
                p.add_run().add_break()
    return p


def _add_heading(doc: Document, text: str, *, level: int = 1, color_hex: str = C_INK,
                 underline_hex: str | None = None, page_break: bool = False) -> Any:
    if page_break:
        doc.add_page_break()
    p = doc.add_paragraph(style=f"Heading {level}")
    p.paragraph_format.keep_with_next = True
    r = p.add_run(_s(text))
    sizes = {1: 15.5, 2: 12.2, 3: 10.6}
    _set_run_font(r, size_pt=sizes.get(level, 10.5), bold=True, color_hex=color_hex)
    if underline_hex:
        _set_p_border(p, bottom=(underline_hex, 12 if level == 1 else 6), space=4)
    return p


def _add_callout(
    doc: Document,
    *,
    title: str = "",
    body: str | list[str] = "",
    accent_hex: str = C_INK,
    fill_hex: str = C_PAPER,
    width_cm: float = PORTRAIT_WIDTH_CM,
    quote_style: bool = False,
    footer: str = "",
) -> None:
    lines = [body] if isinstance(body, str) else [str(x) for x in (body or []) if str(x).strip()]
    lines = [_s(x).strip() for x in lines if _s(x).strip()]
    if not title and not lines and not footer:
        return
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_layout_fixed(tbl, [width_cm])
    _set_table_borders(tbl, outer="", inside_h="", inside_v=None)
    if sum(len(x) for x in lines) < 1200:
        _set_row_cant_split(tbl.rows[0])
    cell = tbl.cell(0, 0)
    _set_cell_shading(cell, fill_hex)
    _set_cell_margins(cell, top=120, bottom=120, left=190, right=160)
    _set_cell_borders(
        cell,
        left=(accent_hex, 24),
        top=(C_RULE2, 4),
        right=(C_RULE2, 4),
        bottom=(C_RULE2, 4),
    )
    first = cell.paragraphs[0]
    first.text = ""
    used_first = False

    def next_p():
        nonlocal used_first
        if not used_first:
            used_first = True
            return first
        return cell.add_paragraph()

    if title:
        p = next_p()
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(4 if lines else 0)
        p.paragraph_format.line_spacing = 1.35
        r = p.add_run(_s(title))
        _set_run_font(r, size_pt=9.8, bold=True, color_hex=accent_hex)

    ea = FONT_QUOTE_EA if quote_style else FONT_SANS_EA
    lat = FONT_QUOTE_LATIN if quote_style else FONT_SANS_LATIN
    for idx, ln in enumerate(lines):
        p = next_p()
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(4 if idx < len(lines) - 1 or footer else 0)
        p.paragraph_format.line_spacing = 1.48
        r = p.add_run(ln)
        _set_run_font(r, east_asia=ea, ascii_font=lat, size_pt=9.8, color_hex=C_INK)

    if footer:
        p = next_p()
        p.paragraph_format.space_before = Pt(3)
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(_s(footer))
        _set_run_font(r, size_pt=8.8, color_hex=C_INK3)

    # 卡片后的呼吸间距
    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(4)
    sp.paragraph_format.line_spacing = 1.0


def _add_styled_table(
    doc: Document,
    headers: list[str],
    rows: list[list[Any]],
    *,
    col_widths_cm: list[float] | None = None,
    width_cm: float = PORTRAIT_WIDTH_CM,
    header_fill: str = C_TBL_HEAD,
    header_color: str = C_INK,
    font_pt: float = 9.0,
    cell_fills: dict[tuple[int, int], str] | None = None,
    cell_colors: dict[tuple[int, int], str] | None = None,
    bold_cols: set[int] | None = None,
) -> None:
    ncols = len(headers)
    if ncols == 0:
        return
    if not col_widths_cm or len(col_widths_cm) != ncols:
        col_widths_cm = _auto_col_widths(headers, rows, width_cm)

    tbl = doc.add_table(rows=1 + len(rows), cols=ncols)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(tbl, outer=C_RULE, inside_h=C_RULE2, inside_v=C_RULE2)
    _set_table_layout_fixed(tbl, col_widths_cm)

    # 表头行（跨页自动重复）
    hdr_row = tbl.rows[0]
    _set_row_header(hdr_row)
    _set_row_cant_split(hdr_row)
    for c_idx, h_text in enumerate(headers):
        cell = hdr_row.cells[c_idx]
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        _set_cell_shading(cell, header_fill)
        _set_cell_margins(cell, top=95, bottom=95, left=110, right=110)
        p = cell.paragraphs[0]
        p.text = ""
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.25
        r = p.add_run(_s(h_text))
        _set_run_font(r, size_pt=font_pt, bold=True, color_hex=header_color)

    # 数据行
    for r_idx, row_vals in enumerate(rows):
        row = tbl.rows[r_idx + 1]
        # 短行禁跨页，超长单元格（>900字）允许自然分页以免出现大块空白
        row_len = sum(len(_s(v)) for v in row_vals)
        if row_len < 900:
            _set_row_cant_split(row)
        default_fill = C_CARD if r_idx % 2 == 1 else "FFFFFF"
        for c_idx in range(ncols):
            val = row_vals[c_idx] if c_idx < len(row_vals) else ""
            cell = row.cells[c_idx]
            cell.vertical_alignment = WD_ALIGN_VERTICAL.TOP
            fill = (cell_fills or {}).get((r_idx, c_idx), default_fill)
            color = (cell_colors or {}).get((r_idx, c_idx), C_INK)
            is_bold = c_idx in (bold_cols or set())
            if fill and fill != "FFFFFF":
                _set_cell_shading(cell, fill)
            _set_cell_margins(cell, top=85, bottom=85, left=110, right=110)
            p = cell.paragraphs[0]
            p.text = ""
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.35
            text = _s(val)
            parts = text.split("\n")
            for p_i, seg in enumerate(parts):
                if p_i > 0:
                    p = cell.add_paragraph()
                    p.paragraph_format.space_before = Pt(2)
                    p.paragraph_format.space_after = Pt(0)
                    p.paragraph_format.line_spacing = 1.35
                if seg:
                    r = p.add_run(seg)
                    _set_run_font(r, size_pt=font_pt, bold=is_bold and p_i == 0, color_hex=color)

    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(4)
    sp.paragraph_format.line_spacing = 1.0


def _auto_col_widths(headers: list[str], rows: list[list[Any]], total_cm: float) -> list[float]:
    """根据表头与样本文本长度智能分配列宽，避免 Word 窄列挤成竖条。"""
    n = len(headers)
    if n == 1:
        return [total_cm]
    weights = []
    for c in range(n):
        samples = [len(_s(headers[c]))]
        for r in rows[:25]:
            if c < len(r):
                samples.append(min(120, len(_s(r[c]))))
        avg = sum(samples) / max(1, len(samples))
        w = max(6.0, min(60.0, avg))
        weights.append(w)
    s = sum(weights) or 1.0
    min_w = min(2.2, total_cm / n * 0.65)
    raw = [max(min_w, total_cm * (w / s)) for w in weights]
    scale = total_cm / sum(raw)
    return [round(x * scale, 2) for x in raw]


def _add_kv_table(doc: Document, pairs: list[tuple[str, Any]], *, width_cm: float = PORTRAIT_WIDTH_CM,
                  key_cm: float = 3.2) -> None:
    clean = [(k, _fmt_scalar(v)) for k, v in pairs if not _is_empty(v)]
    if not clean:
        return
    tbl = doc.add_table(rows=len(clean), cols=2)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(tbl, outer=C_RULE, inside_h=C_RULE2, inside_v=None)
    _set_table_layout_fixed(tbl, [key_cm, round(width_cm - key_cm, 2)])
    for i, (k, v) in enumerate(clean):
        row = tbl.rows[i]
        _set_row_cant_split(row)
        c0, c1 = row.cells[0], row.cells[1]
        _set_cell_shading(c0, C_PAPER)
        _set_cell_shading(c1, C_CARD if i % 2 == 1 else "FFFFFF")
        _set_cell_margins(c0, top=70, bottom=70, left=110, right=100)
        _set_cell_margins(c1, top=70, bottom=70, left=120, right=110)
        p0 = c0.paragraphs[0]
        p0.text = ""
        p0.paragraph_format.space_after = Pt(0)
        _set_run_font(p0.add_run(_s(k)), size_pt=9.0, bold=True, color_hex=C_INK2)
        p1 = c1.paragraphs[0]
        p1.text = ""
        p1.paragraph_format.space_after = Pt(0)
        p1.paragraph_format.line_spacing = 1.35
        _set_run_font(p1.add_run(_s(v)), size_pt=9.2, color_hex=C_INK)
    sp = doc.add_paragraph()
    sp.paragraph_format.space_after = Pt(4)
    sp.paragraph_format.line_spacing = 1.0


def _add_bullets(doc: Document, items: list[str], *, color_hex: str = C_INK, marker: str = "• ") -> None:
    for it in items:
        s = _s(it).strip()
        if not s:
            continue
        p = doc.add_paragraph()
        pf = p.paragraph_format
        pf.left_indent = Cm(0.55)
        pf.first_line_indent = Cm(-0.35)
        pf.space_before = Pt(0)
        pf.space_after = Pt(3)
        pf.line_spacing = 1.4
        r0 = p.add_run(marker)
        _set_run_font(r0, size_pt=9.5, bold=True, color_hex=C_INK3)
        r1 = p.add_run(s)
        _set_run_font(r1, size_pt=9.6, color_hex=color_hex)


def _add_diagram_image(doc: Document, png_bytes: bytes | None, *, caption: str, width_cm: float) -> bool:
    dims = _png_dimensions(png_bytes or b"")
    if not dims:
        return False
    px_w, px_h = dims
    max_w = max(6.0, width_cm - 0.8)
    # 假设约 150 DPI，且高度不超过 17.5cm 避免单图撑爆页面
    disp_w = min(max_w, max(9.0, px_w / 150.0 * 2.54))
    disp_h = disp_w * (px_h / px_w)
    if disp_h > 17.5:
        disp_w = disp_w * (17.5 / disp_h)

    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_layout_fixed(tbl, [width_cm])
    _set_table_borders(tbl, outer=C_RULE, inside_h="", inside_v=None)
    _set_row_cant_split(tbl.rows[0])
    cell = tbl.cell(0, 0)
    _set_cell_shading(cell, "FFFFFF")
    _set_cell_margins(cell, top=120, bottom=100, left=100, right=100)
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(4)
    run = p.add_run()
    run.add_picture(io.BytesIO(png_bytes), width=Cm(disp_w))
    cap = cell.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.paragraph_format.space_after = Pt(0)
    _set_run_font(cap.add_run(_s(caption)), size_pt=8.5, color_hex=C_INK3)

    sp = doc.add_paragraph()
    sp.paragraph_format.space_after = Pt(5)
    sp.paragraph_format.line_spacing = 1.0
    return True


def _render_generic_value(doc: Document, key: str, val: Any, *, width_cm: float, depth: int = 0) -> None:
    if _is_empty(val):
        _add_p(doc, "（无）", size_pt=9.2, italic=True, color_hex=C_INK3)
        return
    if isinstance(val, (str, int, float, bool)):
        _add_p(doc, _fmt_scalar(val), size_pt=9.8)
        return
    if isinstance(val, list):
        if all(not isinstance(x, (dict, list)) for x in val):
            _add_bullets(doc, [_fmt_scalar(x) for x in val])
            return
        if all(isinstance(x, dict) and _is_flat(x) for x in val):
            keys: list[str] = []
            for x in val:
                for k in x:
                    if k not in keys:
                        keys.append(k)
            headers = [_label(k) for k in keys]
            rows = []
            for x in val:
                row = []
                for k in keys:
                    c = x.get(k, "")
                    row.append("、".join(_fmt_scalar(it) for it in c) if isinstance(c, list) else _fmt_scalar(c))
                rows.append(row)
            _add_styled_table(doc, headers, rows, width_cm=width_cm, bold_cols={0})
            return
        for idx, item in enumerate(val, 1):
            if isinstance(item, dict):
                ttl_parts = [item.get("id"), item.get("name"), item.get("term"), item.get("title")]
                ttl = " · ".join(_s(x) for x in ttl_parts if x) or f"#{idx}"
                _add_p(doc, ttl, size_pt=10.0, bold=True, color_hex=C_INK, space_before=6, space_after=2, keep_with_next=True)
                _render_generic_value(doc, key, {k: v for k, v in item.items() if k not in ("id", "name")},
                                      width_cm=width_cm, depth=depth + 1)
            else:
                _render_generic_value(doc, key, item, width_cm=width_cm, depth=depth + 1)
        return
    if isinstance(val, dict):
        scalars = []
        nested = []
        for k, sub in val.items():
            if k == "revision_notes" and not sub:
                continue
            if isinstance(sub, (dict, list)):
                nested.append((k, sub))
            else:
                scalars.append((_label(k), sub))
        if scalars:
            _add_kv_table(doc, scalars, width_cm=width_cm)
        for k, sub in nested:
            _add_p(doc, _label(k), size_pt=10.0, bold=True, color_hex=C_INK2, space_before=6, space_after=3, keep_with_next=True)
            _render_generic_value(doc, k, sub, width_cm=width_cm, depth=depth + 1)


# ---------------------------------------------------------------- 单篇剖析报告核心块
def _render_order_banner(doc: Document, lvl: int, *, score: Any = None, score_label: str = "",
                         presence: str | None = None, width_cm: float = PORTRAIT_WIDTH_CM) -> None:
    order = ORDER_BY_LEVEL[lvl]
    accent = ORDER_COLORS[lvl]
    tint = ORDER_TINTS[lvl]

    tbl = doc.add_table(rows=1, cols=2)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    right_w = 4.3
    _set_table_layout_fixed(tbl, [round(width_cm - right_w, 2), right_w])
    _set_table_borders(tbl, outer="", inside_h="", inside_v=None)
    _set_row_cant_split(tbl.rows[0])

    c0, c1 = tbl.cell(0, 0), tbl.cell(0, 1)
    for c in (c0, c1):
        _set_cell_shading(c, tint)
        _set_cell_margins(c, top=110, bottom=110, left=160, right=140)
    _set_cell_borders(c0, left=(accent, 28), top=(C_RULE2, 4), bottom=(C_RULE2, 4), right=None)
    _set_cell_borders(c1, right=(C_RULE2, 4), top=(C_RULE2, 4), bottom=(C_RULE2, 4), left=None)

    p0 = c0.paragraphs[0]
    p0.text = ""
    p0.paragraph_format.space_after = Pt(3)
    _set_run_font(p0.add_run(f"{_CN_NUM[lvl]}阶 · {order.name}"), size_pt=12.0, bold=True, color_hex=accent)
    p0b = c0.add_paragraph()
    p0b.paragraph_format.space_after = Pt(2)
    p0b.paragraph_format.line_spacing = 1.3
    _set_run_font(p0b.add_run(f"固定：{order.invariant}   ｜   开放：{order.variable}"), size_pt=8.8, color_hex=C_INK2)
    p0c = c0.add_paragraph()
    p0c.paragraph_format.space_after = Pt(0)
    p0c.paragraph_format.line_spacing = 1.3
    _set_run_font(p0c.add_run(order.question), size_pt=8.8, color_hex=C_INK3)

    c1.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    p1 = c1.paragraphs[0]
    p1.text = ""
    p1.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p1.paragraph_format.space_after = Pt(2)
    if presence == "缺席":
        _set_run_font(p1.add_run("○ 原文缺席"), size_pt=11.5, bold=True, color_hex=C_INK3)
        p1b = c1.add_paragraph()
        p1b.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p1b.paragraph_format.space_after = Pt(0)
        _set_run_font(p1b.add_run("严格分阶跳过"), size_pt=8.5, color_hex=C_INK3)
    else:
        if score is not None:
            _set_run_font(p1.add_run(f"{_pct(score)}%"), size_pt=15.0, bold=True, color_hex=accent)
        if score_label:
            p1b = c1.add_paragraph()
            p1b.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            p1b.paragraph_format.space_after = Pt(2)
            _set_run_font(p1b.add_run(score_label), size_pt=8.3, color_hex=C_INK3)
        if presence:
            fg, _ = PRES_STYLE.get(presence, (C_INK2, C_PAPER))
            p1c = c1.add_paragraph()
            p1c.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            p1c.paragraph_format.space_after = Pt(0)
            _set_run_font(p1c.add_run(f"{PRESENCE_MARK.get(presence, '')} 原文{presence}"), size_pt=9.0, bold=True, color_hex=fg)

    sp = doc.add_paragraph()
    sp.paragraph_format.space_after = Pt(4)
    sp.paragraph_format.line_spacing = 1.0


def _render_synthesis_block(doc: Document, job: dict, *, width_cm: float) -> None:
    syn = job.get("synthesis")
    if not isinstance(syn, dict) or not syn:
        _add_p(doc, "综合尚未生成。", size_pt=9.5, italic=True, color_hex=C_INK3)
        return
    o0 = ((job.get("orders") or {}).get("0") or {}).get("current") or {}
    verdict = syn.get("order_structure_verdict") or o0.get("order_structure")
    if verdict:
        _add_callout(doc, title="阶次结构判定", body=str(verdict), accent_hex=ORDER_COLORS[1],
                     fill_hex=ORDER_TINTS[1], width_cm=width_cm)
    if syn.get("executive_summary"):
        _add_rich_para(doc, str(syn["executive_summary"]), size_pt=10.5, line_spacing=1.55, space_after=8)

    matrix = [r for r in (syn.get("order_matrix") or []) if isinstance(r, dict)]
    if matrix:
        _add_heading(doc, _label("order_matrix"), level=2, color_hex=C_INK)
        rows = []
        colors: dict[tuple[int, int], str] = {}
        for idx, r in enumerate(matrix):
            lv = r.get("order", idx)
            lv_i = int(lv) if isinstance(lv, (int, float)) and 0 <= int(lv) <= 4 else 0
            nm = ORDER_BY_LEVEL[lv_i].name
            pr = _job_presence(job, lv_i) or r.get("presence") or ""
            pr_txt = f"{PRESENCE_MARK.get(pr, '')} {pr}".strip() if lv_i > 0 and pr else "—"
            bar = "○ 缺席" if pr == "缺席" else _bar_str(r.get("text_strength"))
            rows.append([f"{_CN_NUM[lv_i]}阶 · {nm}", pr_txt, bar, _s(r.get("key_finding"))])
            colors[(idx, 0)] = ORDER_COLORS[lv_i]
            if pr in PRES_STYLE:
                colors[(idx, 1)] = PRES_STYLE[pr][0]
        _add_styled_table(
            doc,
            ["阶次", "在场", "文本运作强度", "核心发现"],
            rows,
            col_widths_cm=[round(width_cm * 0.16, 2), round(width_cm * 0.11, 2), round(width_cm * 0.19, 2),
                           round(width_cm * 0.54, 2)],
            width_cm=width_cm,
            cell_colors=colors,
            bold_cols={0},
        )

    insights = [c for c in (syn.get("cross_order_insights") or []) if isinstance(c, dict)]
    if insights:
        _add_heading(doc, _label("cross_order_insights"), level=2, color_hex=C_INK)
        rows = []
        for c in insights:
            ords = " + ".join(f"{_CN_NUM[int(x)]}阶" for x in (c.get("orders") or []) if isinstance(x, int) and 0 <= x <= 4)
            rows.append([ords or "跨阶", _s(c.get("insight"))])
        _add_styled_table(
            doc, ["关联阶次", "跨阶洞见"], rows,
            col_widths_cm=[round(width_cm * 0.22, 2), round(width_cm * 0.78, 2)],
            width_cm=width_cm, bold_cols={0},
        )

    if not _is_empty(syn.get("tensions")):
        _add_heading(doc, _label("tensions"), level=2, color_hex=C_INK)
        _render_generic_value(doc, "tensions", syn["tensions"], width_cm=width_cm)

    if syn.get("evolution_story"):
        _add_heading(doc, _label("evolution_story"), level=2, color_hex=C_INK)
        _add_rich_para(doc, str(syn["evolution_story"]), size_pt=9.8, line_spacing=1.5)

    rqs = [q for q in (syn.get("reading_questions") or []) if isinstance(q, dict)]
    if rqs:
        _add_heading(doc, _label("reading_questions"), level=2, color_hex=C_INK)
        rows = []
        for q in rqs:
            lv = q.get("order")
            tag = f"{_CN_NUM[int(lv)]}阶" if isinstance(lv, int) and 0 <= lv <= 4 else "综合"
            rows.append([tag, _s(q.get("question"))])
        _add_styled_table(
            doc, ["阶次", "进一步追问"], rows,
            col_widths_cm=[round(width_cm * 0.14, 2), round(width_cm * 0.86, 2)],
            width_cm=width_cm, bold_cols={0},
        )

    if not _is_empty(syn.get("next_actions")):
        _add_heading(doc, _label("next_actions"), level=2, color_hex=C_INK)
        _render_generic_value(doc, "next_actions", syn["next_actions"], width_cm=width_cm)


def _render_order_content(
    doc: Document,
    job: dict,
    lvl: int,
    *,
    width_cm: float,
    version_idx: int | None = None,
    diagram_png: bytes | None = None,
    show_banner: bool = True,
) -> None:
    slot = (job.get("orders") or {}).get(str(lvl))
    if not isinstance(slot, dict):
        _add_p(doc, "本阶尚未完成。", size_pt=9.5, italic=True, color_hex=C_INK3)
        return
    if slot.get("skipped") and version_idx is None:
        sk = slot["skipped"]
        if show_banner:
            _render_order_banner(doc, lvl, presence="缺席", width_cm=width_cm)
        lines = [
            "严格分阶：零阶判定原文没有本阶的内容，因此未调用模型、未作强行分析（第四阶反身审计仍会复核此判定）。",
        ]
        if sk.get("reason"):
            lines.append(f"判定依据：{_s(sk['reason'])}")
        for q in (sk.get("quotes") or []):
            if q:
                lines.append(f"原文依据：“{_s(q)}”")
        _add_callout(doc, title="○ 原文在本阶缺席", body=lines, accent_hex=C_INK3, fill_hex="F3F0EA", width_cm=width_cm)
        return

    vs = slot.get("versions") or []
    idx = (len(vs) - 1) if version_idx is None else max(0, min(len(vs) - 1, version_idx))
    version = vs[idx] if vs else {"output": slot.get("current")}
    out = version.get("output") if isinstance(version, dict) else slot.get("current")
    if not isinstance(out, dict):
        return

    if show_banner:
        if lvl == 0:
            _render_order_banner(doc, 0, score=out.get("classification_confidence"), score_label="分类置信度", width_cm=width_cm)
        else:
            pres_lv = (out.get("presence") or {}).get("level") if isinstance(out.get("presence"), dict) else None
            sc = (out.get("text_engagement") or {}).get("score") if isinstance(out.get("text_engagement"), dict) else None
            _render_order_banner(doc, lvl, score=sc, score_label="文本运作强度", presence=pres_lv, width_cm=width_cm)

    # 修订说明 / 推翻缺席说明
    rev_lines = []
    if isinstance(version, dict) and version.get("directives"):
        rev_lines.append("接收到的指令：" + "；".join(_s(d.get("directive")) for d in version["directives"] if isinstance(d, dict)))
    if isinstance(version, dict) and version.get("upstream_changed"):
        rev_lines.append("上游已修订：" + "、".join(f"第{x}阶" for x in version["upstream_changed"]))
    if out.get("revision_notes"):
        rev_lines.append(f"修订说明：{_s(out['revision_notes'])}")
    if rev_lines:
        _add_callout(doc, title="反身回写修订记录", body=rev_lines, accent_hex=ORDER_COLORS[4],
                     fill_hex=ORDER_TINTS[4], width_cm=width_cm)
    if slot.get("overturned") and version_idx is None:
        ov = slot["overturned"]
        dirs = "；".join(_s(d.get("directive")) for d in (ov.get("directives") or []) if isinstance(d, dict))
        _add_callout(
            doc,
            title="⟲ 推翻缺席判定",
            body=f"本阶曾被判为原文缺席，第 {ov.get('round')} 轮反身审计复核后要求补做（{dirs}）。",
            accent_hex=ORDER_COLORS[4], fill_hex=ORDER_TINTS[4], width_cm=width_cm,
        )

    if lvl == 0:
        if out.get("thesis"):
            _add_callout(doc, title="核心主张", body=str(out["thesis"]), accent_hex=C_INK,
                         fill_hex=C_PAPER, width_cm=width_cm, quote_style=True)
        if out.get("order_structure"):
            _add_callout(doc, title="阶次结构判定", body=str(out["order_structure"]),
                         accent_hex=ORDER_COLORS[1], fill_hex=ORDER_TINTS[1], width_cm=width_cm)
        if out.get("central_question"):
            _add_heading(doc, _label("central_question"), level=2, color_hex=C_INK)
            _add_rich_para(doc, str(out["central_question"]), size_pt=9.8)
        _add_heading(doc, "文本定位", level=2, color_hex=C_INK)
        _add_kv_table(doc, [
            ("标题", out.get("title")),
            ("作者", out.get("author")),
            ("媒介 / 体裁", out.get("medium")),
            ("Adler 大类", out.get("adler_kind")),
            ("主题领域", out.get("subject_domain")),
        ], width_cm=width_cm)
    else:
        pres = out.get("presence")
        if isinstance(pres, dict) and pres.get("level"):
            lv_s = str(pres["level"])
            fg, bg = PRES_STYLE.get(lv_s, (C_INK2, C_PAPER))
            p_lines = []
            if pres.get("basis"):
                p_lines.append(str(pres["basis"]))
            for q in (pres.get("quotes") or []):
                if q:
                    p_lines.append(f"“{_s(q)}”")
            _add_callout(doc, title=f"原文在场判定：{PRESENCE_MARK.get(lv_s, '')} {lv_s}",
                         body=p_lines, accent_hex=fg, fill_hex=bg, width_cm=width_cm)
        if out.get("summary"):
            _add_rich_para(doc, str(out["summary"]), size_pt=10.2, line_spacing=1.5)
        te_note = (out.get("text_engagement") or {}).get("note") if isinstance(out.get("text_engagement"), dict) else ""
        if te_note:
            _add_p(doc, f"强度判断：{_s(te_note)}", size_pt=9.2, color_hex=C_INK2, space_after=6)

    # 一阶：论证图 + 命题 + 论证
    if lvl == 1:
        if diagram_png:
            _add_heading(doc, "论证图", level=2, color_hex=ORDER_COLORS[1])
            _add_diagram_image(doc, diagram_png, caption="图：一阶论证结构图（前提 → 推论 / 核心主张）", width_cm=width_cm)
        if not _is_empty(out.get("propositions")):
            _add_heading(doc, _label("propositions"), level=2, color_hex=C_INK)
            _render_generic_value(doc, "propositions", out["propositions"], width_cm=width_cm)
        if not _is_empty(out.get("arguments")):
            _add_heading(doc, _label("arguments"), level=2, color_hex=C_INK)
            _render_generic_value(doc, "arguments", out["arguments"], width_cm=width_cm)

    # 其余特定字段（特殊渲染 + 通用渲染）
    tail = ("gaps", "analyst_extensions")
    for k, v in out.items():
        if k in _SKIP_ORDER_FIELDS or k in tail:
            continue
        if k == "causal_links":
            if diagram_png:
                _add_heading(doc, "因果回路图", level=2, color_hex=ORDER_COLORS[2])
                _add_diagram_image(doc, diagram_png, caption="图：二阶因果回路图（+ 同向 / − 反向 / ⧗ 长时滞）", width_cm=width_cm)
            if not _is_empty(v):
                _add_heading(doc, _label("causal_links"), level=2, color_hex=C_INK)
                _render_generic_value(doc, k, v, width_cm=width_cm)
        elif k == "adler_critiques" and isinstance(v, dict):
            _add_heading(doc, _label("adler_critiques"), level=2, color_hex=C_INK)
            rows = []
            for ck in ("uninformed", "misinformed", "illogical", "incomplete"):
                items = v.get(ck) or []
                txt = "\n".join(f"• {_s(x)}" for x in items) if isinstance(items, list) else _fmt_scalar(items)
                rows.append([_label(ck), txt or "（无）"])
            _add_styled_table(doc, ["批评维度", "具体批评"], rows,
                              col_widths_cm=[round(width_cm * 0.24, 2), round(width_cm * 0.76, 2)],
                              width_cm=width_cm, bold_cols={0})
        elif k == "genres" and isinstance(v, list):
            _add_heading(doc, _label("genres"), level=2, color_hex=C_INK)
            txt = "   ｜   ".join(f"{_s(g.get('genre'))}（{_pct(g.get('weight'))}%）" for g in v if isinstance(g, dict))
            _add_p(doc, txt or "（无）", size_pt=9.6)
        elif k == "key_terms" and isinstance(v, list):
            _add_heading(doc, _label("key_terms"), level=2, color_hex=C_INK)
            _add_p(doc, "  ·  ".join(_s(x) for x in v if x), size_pt=9.6, color_hex=C_INK2)
        elif k == "dominant_orders" and isinstance(v, list):
            _add_heading(doc, _label("dominant_orders"), level=2, color_hex=C_INK)
            txt = "  +  ".join(f"{_CN_NUM[int(x)]}阶 · {ORDER_BY_LEVEL[int(x)].name}"
                              for x in v if isinstance(x, int) and 0 <= x <= 4)
            _add_p(doc, txt or "（无）", size_pt=9.8, bold=True)
        elif k == "order_profile" and isinstance(v, dict):
            _add_heading(doc, "五阶在场画像", level=2, color_hex=C_INK)
            rows = []
            colors: dict[tuple[int, int], str] = {}
            for row_i, lv_i in enumerate((1, 2, 3, 4)):
                o = v.get(f"o{lv_i}") or {}
                pr = str(o.get("presence") or "")
                pr_s = f"{PRESENCE_MARK.get(pr, '')} {pr}".strip() if pr else "—"
                bar = "○ 缺席" if pr == "缺席" else _bar_str(o.get("score"))
                rat = _s(o.get("rationale"))
                qs = [f"“{_s(q)}”" for q in (o.get("quotes") or []) if q]
                if qs:
                    rat = (rat + "\n" if rat else "") + "\n".join(qs)
                rows.append([f"{_CN_NUM[lv_i]}阶 · {ORDER_BY_LEVEL[lv_i].name}", pr_s, bar, rat])
                colors[(row_i, 0)] = ORDER_COLORS[lv_i]
                if pr in PRES_STYLE:
                    colors[(row_i, 1)] = PRES_STYLE[pr][0]
            _add_styled_table(
                doc, ["阶次", "在场", "强度", "依据与引文"], rows,
                col_widths_cm=[round(width_cm * 0.16, 2), round(width_cm * 0.11, 2), round(width_cm * 0.19, 2),
                               round(width_cm * 0.54, 2)],
                width_cm=width_cm, cell_colors=colors, bold_cols={0},
            )
        elif k == "revision_directives":
            _add_heading(doc, _label("revision_directives"), level=2, color_hex=C_INK)
            if _is_empty(v):
                _add_p(doc, "无修订指令——本轮审计认为前三阶已足够。", size_pt=9.4, italic=True, color_hex=C_INK3)
            else:
                rows = []
                for d in v:
                    if not isinstance(d, dict):
                        continue
                    to = d.get("target_order")
                    to_s = f"{_CN_NUM[int(to)]}阶" if isinstance(to, int) and 0 <= to <= 4 else _s(to)
                    rows.append([to_s, _s(d.get("severity")), _s(d.get("directive")), _s(d.get("reason"))])
                _add_styled_table(
                    doc, ["目标阶次", "严重度", "修订指令", "理由"], rows,
                    col_widths_cm=[round(width_cm * 0.12, 2), round(width_cm * 0.11, 2),
                                   round(width_cm * 0.42, 2), round(width_cm * 0.35, 2)],
                    width_cm=width_cm, bold_cols={0},
                )
        elif k == "converged":
            _add_heading(doc, _label("converged"), level=2, color_hex=C_INK)
            _add_p(doc, "✓ 已收敛" if v else "✗ 未收敛，需继续迭代", size_pt=9.8,
                   bold=True, color_hex="2D663F" if v else ORDER_COLORS[4])
        else:
            if not _is_empty(v):
                _add_heading(doc, _label(k), level=2, color_hex=C_INK)
                _render_generic_value(doc, k, v, width_cm=width_cm)

    # gaps & analyst_extensions
    if not _is_empty(out.get("gaps")):
        _add_heading(doc, _label("gaps"), level=2, color_hex=C_INK)
        _render_generic_value(doc, "gaps", out["gaps"], width_cm=width_cm)

    if not _is_empty(out.get("analyst_extensions")):
        _add_heading(doc, f"【非原文】{_label('analyst_extensions')}", level=2, color_hex="5E467A")
        _add_callout(
            doc,
            title="分析者扩展说明（非原文内容，与上文严格分开）",
            body="以下内容是分析者超出原文的重建、补位或建议，不代表原文自身观点。",
            accent_hex="5E467A", fill_hex="F7F4FB", width_cm=width_cm,
        )
        _render_generic_value(doc, "analyst_extensions", out["analyst_extensions"], width_cm=width_cm)

    # 原文证据摘录
    evs = [e for e in (out.get("evidence") or []) if isinstance(e, dict) and e.get("quote")]
    if evs:
        _add_heading(doc, _label("evidence"), level=2, color_hex=C_INK)
        for ev in evs:
            ft = " — ".join(_s(x) for x in (ev.get("location"), ev.get("note")) if x)
            _add_callout(doc, body=f"“{_s(ev['quote'])}”", footer=ft,
                         accent_hex=ORDER_COLORS[lvl], fill_hex=C_CARD, width_cm=width_cm, quote_style=True)


def _render_rounds_block(doc: Document, job: dict, *, width_cm: float) -> None:
    rounds = job.get("rounds") or []
    r4_vs = ((job.get("orders") or {}).get("4") or {}).get("versions") or []
    _add_callout(
        doc, title="初始分析",
        body="零阶 → 一阶 → 二阶 → 三阶 依次完成，每阶以前序各阶为输入。",
        accent_hex=ORDER_COLORS[1], fill_hex=ORDER_TINTS[1], width_cm=width_cm,
    )
    if not rounds:
        _add_p(doc, "尚未进入反身迭代。", size_pt=9.5, italic=True, color_hex=C_INK3)
        return
    for r in rounds:
        if not isinstance(r, dict):
            continue
        rnd = r.get("round")
        conv = " · 已收敛" if r.get("converged") else ""
        _add_heading(doc, f"第 {rnd} 轮反身审计{conv}", level=2, color_hex=ORDER_COLORS[4])
        audit = next((v.get("output") or {} for v in r4_vs if isinstance(v, dict) and v.get("round") == rnd), {})
        if audit.get("summary"):
            _add_p(doc, str(audit["summary"]), size_pt=9.5, color_hex=C_INK2)
        dirs = [d for d in (r.get("directives") or []) if isinstance(d, dict)]
        if dirs:
            rows = [
                [f"{_CN_NUM[int(d['target_order'])]}阶" if isinstance(d.get("target_order"), int) and 0 <= d["target_order"] <= 4 else _s(d.get("target_order")),
                 _s(d.get("severity")), _s(d.get("directive")), _s(d.get("reason"))]
                for d in dirs
            ]
            _add_styled_table(
                doc, ["目标阶次", "严重度", "修订指令", "理由"], rows,
                col_widths_cm=[round(width_cm * 0.12, 2), round(width_cm * 0.11, 2),
                               round(width_cm * 0.42, 2), round(width_cm * 0.35, 2)],
                width_cm=width_cm, bold_cols={0},
            )
        if r.get("revised_orders"):
            ro = "、".join(f"{_CN_NUM[int(x)]}阶" for x in r["revised_orders"] if isinstance(x, int) and 0 <= x <= 4)
            _add_p(doc, f"回写修订：从第 {r['revised_orders'][0]} 阶起向上重跑（{ro}）。", size_pt=9.3, color_hex=ORDER_COLORS[2])
        if r.get("stop_reason"):
            _add_p(doc, f"终止原因：{_s(r['stop_reason'])}", size_pt=9.3, bold=True, color_hex=C_INK)


def _render_rewrite_block(
    doc: Document,
    rw: dict,
    *,
    orig_title: str,
    multi_model: bool,
    width_cm: float,
    standalone: bool = False,
    include_appendix: bool = True,
    version_label: str = "",
) -> None:
    res = (rw or {}).get("result")
    if not isinstance(res, dict) or not res:
        return
    title = _s(res.get("rewritten_title") or orig_title or "深度反身改写稿").strip()
    subtitle = _s(res.get("rewritten_subtitle") or "").strip()
    h_sec = 1 if standalone else 2
    h_sub = 2 if standalone else 3

    # 赤陶色独立新作稿头
    kicker = "跨模型辩证深度改写 · 独立重铸" if multi_model else "五阶内核深度改写 · 独立重铸"
    meta_bits = []
    if version_label:
        meta_bits.append(f"版本：{version_label}")
    if standalone and orig_title and orig_title.strip() != title:
        meta_bits.append(f"原文：《{_s(orig_title).strip()}》")
    prov = rw.get("provider") or ""
    mod = rw.get("model") or "default"
    if prov or mod:
        meta_bits.append(f"执笔模型：{settings.label_for(prov) if prov else ''} · {mod}".strip(" ·"))
    src_models = rw.get("source_models") or []
    if src_models:
        ms = " / ".join(f"{_LETTERS[i] if i < len(_LETTERS) else i + 1} {m.get('model') or 'default'}"
                        for i, m in enumerate(src_models) if isinstance(m, dict))
        meta_bits.append(f"综合 {len(src_models)} 个对比模型：{ms}")
    fid_rw = format_rewrite_fidelity(rw.get("fidelity"))
    if fid_rw:
        meta_bits.append(f"上下文：{fid_rw}")
    if rw.get("finished_at"):
        meta_bits.append(f"完成于 {_fmt_ts(rw['finished_at'])}")
    if rw.get("focus"):
        meta_bits.append(f"改写侧重：{_s(rw['focus'])}")

    htbl = doc.add_table(rows=1, cols=1)
    htbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_layout_fixed(htbl, [width_cm])
    _set_table_borders(htbl, outer="", inside_h="", inside_v=None)
    _set_row_cant_split(htbl.rows[0])
    hcell = htbl.cell(0, 0)
    _set_cell_shading(hcell, "FDF8F5")
    _set_cell_margins(hcell, top=165 if standalone else 150, bottom=150 if standalone else 140, left=200 if standalone else 190, right=190 if standalone else 180)
    _set_cell_borders(hcell, top=(C_ACCENT, 28 if standalone else 24), left=(C_RULE, 4), right=(C_RULE, 4), bottom=(C_RULE, 4))
    hp0 = hcell.paragraphs[0]
    hp0.text = ""
    hp0.paragraph_format.space_after = Pt(4)
    _set_run_font(hp0.add_run(kicker), size_pt=9.0 if standalone else 8.8, bold=True, color_hex=C_ACCENT)
    hp1 = hcell.add_paragraph()
    hp1.paragraph_format.space_after = Pt(4 if subtitle else 6)
    hp1.paragraph_format.line_spacing = 1.28
    _set_run_font(hp1.add_run(title), size_pt=17.0 if standalone else 14.5, bold=True, color_hex=C_INK)
    if subtitle:
        hp2 = hcell.add_paragraph()
        hp2.paragraph_format.space_after = Pt(6)
        hp2.paragraph_format.line_spacing = 1.35
        _set_run_font(hp2.add_run(subtitle), east_asia=FONT_QUOTE_EA, ascii_font=FONT_QUOTE_LATIN,
                      size_pt=11.0 if standalone else 10.5, italic=True, color_hex=C_INK2)
    if meta_bits:
        hp3 = hcell.add_paragraph()
        hp3.paragraph_format.space_before = Pt(3)
        hp3.paragraph_format.space_after = Pt(0)
        hp3.paragraph_format.line_spacing = 1.35
        _set_p_border(hp3, top=(C_RULE2, 4), space=4)
        _set_run_font(hp3.add_run("   ｜   ".join(meta_bits)), size_pt=8.7, color_hex=C_INK3)
    hsp = doc.add_paragraph()
    hsp.paragraph_format.space_after = Pt(6 if standalone else 5)
    hsp.paragraph_format.line_spacing = 1.0

    # 1. 导语 / 摘要（直入独立新作）
    if res.get("abstract"):
        _add_callout(doc, title="导语 / 摘要", body=[p.strip() for p in str(res["abstract"]).split("\n\n") if p.strip()],
                     accent_hex=C_INK2, fill_hex=C_CARD, width_cm=width_cm)

    # 2. 改写正文（体裁中性，出版级段落排版）
    secs = [x for x in (res.get("sections") or []) if isinstance(x, dict)]
    if secs:
        _add_heading(doc, "改写正文", level=h_sec, color_hex=C_ACCENT,
                     underline_hex=C_ACCENT if standalone else None)
        for sec in secs:
            hd = _s(sec.get("heading") or "未命名章节").strip()
            role = _s(sec.get("role") or "").strip()
            p_hd = _add_heading(doc, hd, level=h_sub, color_hex=C_INK)
            if role:
                r_role = p_hd.add_run(f"   【{role}】")
                _set_run_font(r_role, size_pt=9.0, bold=False, color_hex=C_INK3)
            body_text = _s(sec.get("content") or "").strip()
            for para in re.split(r"\n{2,}", body_text):
                para = para.strip()
                if para:
                    _add_rich_para(doc, para, size_pt=10.5, line_spacing=1.6, space_after=8, justify=True)

    if not include_appendix:
        return

    # 3. 幕后创作手记与审计硬约束兑现（附表区）
    if res.get("transcendence_thesis"):
        _add_heading(doc, "创作手记：核心认知跃迁", level=h_sec, color_hex=C_ACCENT,
                     underline_hex=C_ACCENT if standalone else None, page_break=standalone)
        _add_callout(doc, title="核心认知跃迁 · 超越原稿框架", body=str(res["transcendence_thesis"]),
                     accent_hex=C_ACCENT, fill_hex="FBF0EB", width_cm=width_cm, quote_style=True)

    # 观念结构
    arch = res.get("conceptual_architecture")
    if isinstance(arch, dict) and arch:
        _add_heading(doc, "观念结构与升维骨架", level=h_sec, color_hex=C_ACCENT,
                     underline_hex=C_ACCENT if standalone else None)
        if arch.get("reframed_question"):
            _add_callout(doc, title="重框后的核心问题", body=str(arch["reframed_question"]),
                         accent_hex=ORDER_COLORS[1], fill_hex=ORDER_TINTS[1], width_cm=width_cm)
        shifts = [x for x in (arch.get("core_invariants_shifted") or []) if isinstance(x, dict)]
        if shifts:
            _add_heading(doc, "不变量上移对照", level=h_sub, color_hex=C_INK)
            _add_styled_table(
                doc,
                ["维度", "原文框架与局限", "升维新框架", "认知增量"],
                [[_s(x.get("dimension")), _s(x.get("original_frame")),
                  _s(x.get("transcended_frame")), _s(x.get("cognitive_gain"))] for x in shifts],
                col_widths_cm=[round(width_cm * 0.15, 2), round(width_cm * 0.28, 2),
                               round(width_cm * 0.29, 2), round(width_cm * 0.28, 2)],
                width_cm=width_cm, bold_cols={0},
            )
        concepts = [x for x in (arch.get("reconstructed_concepts") or []) if isinstance(x, dict)]
        if concepts:
            _add_heading(doc, "重构概念体系", level=h_sub, color_hex=C_INK)
            _add_styled_table(
                doc,
                ["核心概念", "原文用法与局限", "重构定义与边界"],
                [[_s(x.get("term")), _s(x.get("original_use")), _s(x.get("reconstructed_definition"))] for x in concepts],
                col_widths_cm=[round(width_cm * 0.18, 2), round(width_cm * 0.36, 2), round(width_cm * 0.46, 2)],
                width_cm=width_cm, bold_cols={0},
            )
        if arch.get("generative_and_learning_backbone"):
            _add_callout(doc, title="内嵌动态反馈与可修正护栏", body=str(arch["generative_and_learning_backbone"]),
                         accent_hex=ORDER_COLORS[2], fill_hex=ORDER_TINTS[2], width_cm=width_cm)

    # 多模型共识与分歧辩证整合
    reconc = [x for x in (res.get("multi_model_reconciliation") or []) if isinstance(x, dict)]
    if reconc:
        _add_heading(doc, "多模型共识与分歧的辩证整合", level=h_sec, color_hex=C_ACCENT,
                     underline_hex=C_ACCENT if standalone else None)
        colors: dict[tuple[int, int], str] = {}
        fills: dict[tuple[int, int], str] = {}
        rows = []
        for idx, x in enumerate(reconc):
            kd = _s(x.get("kind"))
            rows.append([_s(x.get("topic")), kd, _s(x.get("models_positions")), _s(x.get("resolution"))])
            if kd == "跨模型分歧":
                colors[(idx, 1)] = ORDER_COLORS[4]
                fills[(idx, 1)] = ORDER_TINTS[4]
            else:
                colors[(idx, 1)] = "255733"
                fills[(idx, 1)] = "E7F4EC"
        _add_styled_table(
            doc, ["议题", "类型", "各模型立场", "辩证裁决与升维化解"], rows,
            col_widths_cm=[round(width_cm * 0.18, 2), round(width_cm * 0.13, 2),
                           round(width_cm * 0.32, 2), round(width_cm * 0.37, 2)],
            width_cm=width_cm, cell_colors=colors, cell_fills=fills, bold_cols={0},
        )

    # 审计约束兑现映射
    trans = [x for x in (res.get("audit_transformations") or []) if isinstance(x, dict)]
    if trans:
        _add_heading(doc, "审计约束兑现映射", level=h_sec, color_hex=C_ACCENT,
                     underline_hex=C_ACCENT if standalone else None)
        _add_styled_table(
            doc,
            ["来源阶次/视角", "审计发现", "改写重构处理", "落脚章节"],
            [[_s(x.get("source_order")), _s(x.get("audit_finding")),
              _s(x.get("rewrite_action")), _s(x.get("where_in_rewrite"))] for x in trans],
            col_widths_cm=[round(width_cm * 0.16, 2), round(width_cm * 0.32, 2),
                           round(width_cm * 0.34, 2), round(width_cm * 0.18, 2)],
            width_cm=width_cm, bold_cols={0},
        )

    # 可检验性与推演边界
    fals = [x for x in (res.get("falsifiability_and_open_frontiers") or []) if isinstance(x, dict)]
    if fals:
        _add_heading(doc, "可检验性与推演边界", level=h_sec, color_hex=C_ACCENT,
                     underline_hex=C_ACCENT if standalone else None)
        emp_styles = {
            "原文已有证据支撑": ("255733", "E7F4EC"),
            "基于原文的理论推演": ("80521A", "FBF1DC"),
            "待实证检验命题": ("2E5B88", "EEF4FA"),
        }
        colors = {}
        fills = {}
        rows = []
        for idx, x in enumerate(fals):
            st = _s(x.get("empirical_status"))
            rows.append([_s(x.get("proposition")), st, _s(x.get("falsifier"))])
            if st in emp_styles:
                colors[(idx, 1)], fills[(idx, 1)] = emp_styles[st]
        _add_styled_table(
            doc, ["关键命题 / 推论", "证据状态", "证伪 / 修订条件"], rows,
            col_widths_cm=[round(width_cm * 0.42, 2), round(width_cm * 0.18, 2), round(width_cm * 0.40, 2)],
            width_cm=width_cm, cell_colors=colors, cell_fills=fills,
        )

    # 四阶反身审视
    sc = res.get("reflexive_self_critique")
    if isinstance(sc, dict) and sc:
        _add_heading(doc, "对本改写稿的四阶反身审视", level=h_sec, color_hex=ORDER_COLORS[4],
                     underline_hex=ORDER_COLORS[4] if standalone else None)
        if sc.get("observer_position"):
            _add_callout(doc, title="改写者观察位置与边界", body=str(sc["observer_position"]),
                         accent_hex=ORDER_COLORS[4], fill_hex=ORDER_TINTS[4], width_cm=width_cm)
        for key, lbl in (
            ("new_presuppositions", "本次改写新引入的预设"),
            ("new_blindspots", "本框架可能遮蔽的新盲区"),
            ("unresolved_tensions", "交还公共/学术讨论的开放张力"),
        ):
            items = [_s(v).strip() for v in (sc.get(key) or []) if _s(v).strip()]
            if items:
                _add_p(doc, lbl, size_pt=10.0, bold=True, color_hex=ORDER_COLORS[4], space_before=4, space_after=2, keep_with_next=True)
                _add_bullets(doc, items)

    if res.get("epistemic_constraints_check"):
        _add_callout(doc, title="认识论约束自检", body=str(res["epistemic_constraints_check"]),
                     accent_hex=C_INK2, fill_hex=C_PAPER, width_cm=width_cm)


def _render_source_and_events(doc: Document, *, source_text: str | None, events: list[dict] | None,
                              char_count: int, width_cm: float) -> None:
    if source_text is not None:
        _add_heading(doc, f"原文（{(char_count or len(source_text)):,} 字符）",
                     level=1, color_hex=C_INK3, underline_hex=C_RULE, page_break=True)
        if not source_text.strip():
            _add_p(doc, "这条记录没有保存原文。", size_pt=9.5, italic=True, color_hex=C_INK3)
        else:
            for para in re.split(r"\n{2,}", _s(source_text).strip()):
                para = para.strip()
                if para:
                    _add_p(doc, para, size_pt=9.5, line_spacing=1.55, space_after=5, color_hex=C_INK2)
    if events is not None:
        _add_heading(doc, "运行日志", level=1, color_hex=C_INK3, underline_hex=C_RULE, page_break=True)
        for ev in events:
            if not isinstance(ev, dict):
                continue
            lvl = str(ev.get("level") or "info")
            col = ORDER_COLORS[4] if lvl == "error" else ORDER_COLORS[3] if lvl == "warn" else C_INK2
            _add_p(doc, f"{_fmt_ts(ev.get('t'))}  {_s(ev.get('msg'))}",
                   size_pt=8.5, ascii_font=FONT_MONO_LATIN, color_hex=col, space_after=2, line_spacing=1.3)


# ---------------------------------------------------------------- 公开入口 1：单篇剖析报告 → Word (.docx)
def job_to_docx(
    job: dict,
    *,
    include_rewrite: bool = True,
    include_history: bool = False,
    include_rounds: bool = True,
    include_events: bool = False,
    source_text: str | None = None,
    diagrams: dict[str, bytes] | None = None,
) -> bytes:
    """将单篇五阶反身剖析报告精排导出为标准 Word (.docx) 字节流。"""
    title = _report_title(job)
    doc, width_cm = _new_document(f"{title} · 五阶反身剖析")
    d = job.get("document") or {}
    o0 = ((job.get("orders") or {}).get("0") or {}).get("current") or {}
    opts = job.get("options") or {}
    usage = job.get("usage") or {}
    diagrams = diagrams or {}

    # 1. 封面 / 报告报头
    kicker = "五阶反身剖析报告 · 内置示例" if job.get("example") else "五阶反身剖析报告"
    _add_p(doc, kicker, size_pt=9.5, bold=True, color_hex=C_INK3, space_before=4, space_after=3)
    p_t = _add_p(doc, title, size_pt=20.0, bold=True, color_hex=C_INK, space_before=0, space_after=6, line_spacing=1.25)
    _set_p_border(p_t, bottom=(C_INK, 14), space=6)

    chip_bits = [x for x in (o0.get("medium"), o0.get("adler_kind"), o0.get("subject_domain")) if x]
    chip_bits += [f"{_s(g.get('genre'))}" for g in (o0.get("genres") or []) if isinstance(g, dict) and g.get("genre")]
    if chip_bits:
        _add_p(doc, "  ·  ".join(chip_bits), size_pt=9.2, color_hex=ORDER_COLORS[1], space_before=2, space_after=8)

    if o0.get("thesis"):
        _add_callout(doc, title="核心主张", body=str(o0["thesis"]), accent_hex=C_INK,
                     fill_hex=C_PAPER, width_cm=width_cm, quote_style=True)
    if (job.get("library") or {}).get("note"):
        _add_p(doc, f"备注：{_s(job['library']['note'])}", size_pt=9.3, color_hex=C_INK2, space_after=6)

    # 元信息表
    prov = str(opts.get("provider") or "")
    mod = str(opts.get("model") or "")
    mod_lbl = "默认模型" if (not mod or mod == "default") and prov in CLI_PROVIDERS else (mod or "default")
    fid = job.get("fidelity") if isinstance(job.get("fidelity"), dict) else None
    fid_str = ""
    if fid and (fid.get("document_label") or fid.get("prior_label")):
        badge = "无损全量" if fid.get("lossless") else ("准无损·分卷+原文回查" if fid.get("quasi_lossless") else "含压缩/摘要")
        extras = []
        if fid.get("est_tokens"):
            lh = f"，{fid['lang_hint']}" if fid.get("lang_hint") else ""
            extras.append(f"约 {int(fid['est_tokens']):,} tokens{lh}")
        if fid.get("volumes_count") and int(fid["volumes_count"]) > 1:
            extras.append(f"分 {int(fid['volumes_count'])} 卷无损")
        if fid.get("verified_spans"):
            extras.append(f"回查原文 {int(fid['verified_spans'])} 段")
        ext_s = f" · {' · '.join(extras)}" if extras else ""
        fid_str = f"{fid.get('document_label', '')} ｜ {fid.get('prior_label', '')}（{badge}）{ext_s}"
    dmeta = d.get("meta") if isinstance(d.get("meta"), dict) else {}
    media_extras = [x for x in (dmeta.get("platform"), dmeta.get("duration_str"), dmeta.get("extract_label")) if x]
    type_cell = f"{d.get('media_type') or 'text'} · {int(d.get('char_count') or 0):,} 字符" + (
        f" · {' · '.join(media_extras)}" if media_extras else ""
    )
    meta_pairs = [
        ("来源", d.get("source")),
        ("类型 / 篇幅", type_cell),
        ("作者", dmeta.get("author") or (o0.get("author") if o0.get("author") not in ("", "未知", None) else "")),
        ("剖析模型", f"{settings.label_for(prov)} · {mod_lbl}" if prov else mod_lbl),
        ("上下文保真", fid_str),
        ("严格分阶", "关" if opts.get("strict") is False else "开"),
        ("反身审计", f"{len(job.get('rounds') or [])} 轮" + ("（已收敛）" if any(isinstance(r, dict) and r.get("converged") for r in (job.get("rounds") or [])) else "")),
        ("调用统计", f"{usage.get('calls')} 次 · 入 {_fmt_tok(usage.get('input_tokens'))} / 出 {_fmt_tok(usage.get('output_tokens'))} 令牌" if usage.get("calls") else ""),
        ("状态 / 创建时间", f"{_STATUS_CN.get(str(job.get('status') or ''), str(job.get('status') or ''))} · {_fmt_ts(job.get('created_at'))}"),
        ("原文指纹 / 记录 ID", f"{d.get('doc_hash') or '—'}  /  {job.get('id') or ''}"),
        ("导出时间", datetime.now().strftime("%Y-%m-%d %H:%M")),
    ]
    _add_kv_table(doc, meta_pairs, width_cm=width_cm, key_cm=3.5)

    # 五阶阶梯概览表
    _add_p(doc, "五阶运作强度概览（条长 = 文本自身在该阶的运作强度；零阶为分类置信度）",
           size_pt=9.0, bold=True, color_hex=C_INK2, space_before=4, space_after=3, keep_with_next=True)
    ladder_rows = []
    ladder_colors: dict[tuple[int, int], str] = {}
    for lvl in range(5):
        order = ORDER_BY_LEVEL[lvl]
        pr = _job_presence(job, lvl) if lvl > 0 else None
        sc = _job_score(job, lvl)
        pr_str = f"{PRESENCE_MARK.get(pr, '')} {pr}".strip() if pr else "—"
        bar = "○ 原文缺席" if pr == "缺席" else (_bar_str(sc) if sc is not None else "—")
        ladder_rows.append([f"{_CN_NUM[lvl]}阶 · {order.name}", pr_str, bar, order.variable.split("（")[0]])
        ladder_colors[(lvl, 0)] = ORDER_COLORS[lvl]
        if pr in PRES_STYLE:
            ladder_colors[(lvl, 1)] = PRES_STYLE[pr][0]
    _add_styled_table(
        doc, ["阶次", "原文在场", "强度条", "本阶开放变量"], ladder_rows,
        col_widths_cm=[round(width_cm * 0.22, 2), round(width_cm * 0.14, 2),
                       round(width_cm * 0.28, 2), round(width_cm * 0.36, 2)],
        width_cm=width_cm, cell_colors=ladder_colors, bold_cols={0},
    )

    # 2. 综合
    _add_heading(doc, "综合", level=1, color_hex=C_INK, underline_hex=C_INK, page_break=True)
    _render_synthesis_block(doc, job, width_cm=width_cm)

    # 3. 零至四阶
    for lvl in range(5):
        order = ORDER_BY_LEVEL[lvl]
        slot = (job.get("orders") or {}).get(str(lvl))
        _add_heading(doc, f"{_CN_NUM[lvl]}阶 · {order.name}", level=1,
                     color_hex=ORDER_COLORS[lvl], underline_hex=ORDER_COLORS[lvl], page_break=True)
        _render_order_content(doc, job, lvl, width_cm=width_cm, diagram_png=diagrams.get(str(lvl)))
        vs = (slot or {}).get("versions") or []
        if include_history and len(vs) > 1:
            _add_heading(doc, f"本阶历史版本（共 {len(vs) - 1} 个，按时间先后）", level=2, color_hex=C_INK2)
            for vi in range(len(vs) - 1):
                v = vs[vi]
                v_lbl = f"第 {v.get('round')} 轮审计" if lvl == 4 else ("初版" if vi == 0 else f"第 {v.get('round')} 轮修订")
                _add_heading(doc, v_lbl, level=3, color_hex=ORDER_COLORS[lvl])
                _render_order_content(doc, job, lvl, width_cm=width_cm, version_idx=vi, show_banner=False)

    # 4. 反身迭代
    if include_rounds:
        _add_heading(doc, "反身迭代：分析如何修订自身", level=1,
                     color_hex=ORDER_COLORS[4], underline_hex=ORDER_COLORS[4], page_break=True)
        _render_rounds_block(doc, job, width_cm=width_cm)

    # 5. 五阶反身深度改写
    rw = job.get("rewrite")
    rw_snap, rw_ver, rw_total = resolve_rewrite_version(rw) if include_rewrite else (None, 0, 0)
    if rw_snap:
        _add_heading(doc, "五阶反身深度改写", level=1,
                     color_hex=C_ACCENT, underline_hex=C_ACCENT, page_break=True)
        ver_lbl = f"v{rw_ver}（最新 · 共 {rw_total} 版）" if rw_total > 1 else ""
        _render_rewrite_block(doc, rw_snap, orig_title=title, multi_model=False, width_cm=width_cm, version_label=ver_lbl)

    # 6. 原文与日志
    _render_source_and_events(
        doc,
        source_text=source_text,
        events=(job.get("events") or []) if include_events else None,
        char_count=int(d.get("char_count") or 0),
        width_cm=width_cm,
    )

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------- 公开入口 2：多模型对比报告 → Word (.docx)
def compare_to_docx(
    jobs: list[dict],
    *,
    compare_rewrite: dict | None = None,
    include_rewrite: bool = True,
    include_details: bool = False,
    source_text: str | None = None,
    diagrams: dict[str, bytes] | None = None,
) -> bytes:
    """将多模型对比报告精排导出为标准 Word (.docx) 字节流（≥3 模型时矩阵节自动采用 A4 横向排版）。"""
    title = _compare_title(jobs)
    doc, width_cm = _new_document(f"{title} · 多模型对比报告")
    diagrams = diagrams or {}

    if not jobs:
        _add_p(doc, "没有可对比的记录。", size_pt=10.0, italic=True, color_hex=C_INK3)
        buf = io.BytesIO()
        doc.save(buf)
        return buf.getvalue()

    first = jobs[0]
    d = first.get("document") or {}
    h0 = str(d.get("doc_hash") or "")
    same_doc = all(str((j.get("document") or {}).get("doc_hash") or "") == h0 for j in jobs)
    n = len(jobs)
    tags = [_LETTERS[i] if i < len(_LETTERS) else str(i + 1) for i in range(n)]

    # 1. 报头
    _add_p(doc, f"五阶反身剖析 · 多模型对比报告（{n} 个模型）", size_pt=9.5, bold=True, color_hex=C_INK3, space_after=3)
    p_t = _add_p(doc, title, size_pt=19.5, bold=True, color_hex=C_INK, space_after=6, line_spacing=1.25)
    _set_p_border(p_t, bottom=(C_INK, 14), space=6)

    meta_pairs = [
        ("对比模型", "；".join(f"[{tags[i]}] {_model_display(j)}" for i, j in enumerate(jobs))),
        ("类型 / 篇幅", f"{d.get('media_type') or 'text'} · {int(d.get('char_count') or 0):,} 字符"),
        ("来源", d.get("source")),
        ("原文指纹", f"{h0}（{'同一份原文' if same_doc else '注意：原文指纹不同'}）" if h0 else ""),
        ("导出时间", datetime.now().strftime("%Y-%m-%d %H:%M")),
    ]
    _add_kv_table(doc, meta_pairs, width_cm=width_cm, key_cm=3.2)

    if not same_doc:
        _add_callout(doc, title="注意", body="所选记录不是同一份原文（原文指纹不同），以下比较仅供参考。",
                     accent_hex=ORDER_COLORS[4], fill_hex=ORDER_TINTS[4], width_cm=width_cm)

    # 2. 模型概览表
    _add_heading(doc, f"参与对比的模型（{n} 个）", level=1, color_hex=C_INK, underline_hex=C_INK)
    ov_rows = []
    for i, j in enumerate(jobs):
        u = j.get("usage") or {}
        dur = _fmt_dur(max(0.0, float((j.get("updated_at") or 0) - (j.get("created_at") or 0)))) if j.get("updated_at") and j.get("created_at") else "—"
        st = _STATUS_CN.get(str(j.get("status") or ""), str(j.get("status") or ""))
        conv = any(isinstance(r, dict) and r.get("converged") for r in (j.get("rounds") or []))
        rnd = f"{len(j.get('rounds') or [])} 轮" + (" · 已收敛" if conv else "")
        tok_s = f"{u.get('calls') or 0} 次 · 入 {_fmt_tok(u.get('input_tokens'))} / 出 {_fmt_tok(u.get('output_tokens'))}"
        ov_rows.append([tags[i], _model_display(j), st, dur, tok_s, rnd, "关" if (j.get("options") or {}).get("strict") is False else "开"])
    _add_styled_table(
        doc, ["编号", "模型", "状态", "耗时", "调用 / 令牌", "反身审计", "严格分阶"], ov_rows,
        col_widths_cm=[
            round(width_cm * 0.06, 2), round(width_cm * 0.28, 2), round(width_cm * 0.10, 2),
            round(width_cm * 0.11, 2), round(width_cm * 0.22, 2), round(width_cm * 0.14, 2), round(width_cm * 0.09, 2),
        ],
        width_cm=width_cm, bold_cols={0},
    )

    # 3. 一致与分歧
    _add_heading(doc, "一致与分歧", level=1, color_hex=C_INK, underline_hex=C_INK)
    findings = compute_compare_findings(jobs)
    if not findings["agree"] and not findings["differ"]:
        _add_p(doc, "至少两个模型完成零阶后才能比较一致与分歧。", size_pt=9.5, italic=True, color_hex=C_INK3)
    else:
        _add_callout(
            doc,
            title="✓ 共识（多个模型独立得出，较可靠）",
            body=[f"• {x}" for x in findings["agree"]] or ["（没有完全一致的判定）"],
            accent_hex="2D663F", fill_hex="ECF6EF", width_cm=width_cm,
        )
        _add_callout(
            doc,
            title="≠ 分歧（最值得回到原文核对之处）",
            body=[f"• {x}" for x in findings["differ"]] or ["（主要判定没有分歧）"],
            accent_hex=ORDER_COLORS[4], fill_hex=ORDER_TINTS[4], width_cm=width_cm,
        )

    # 若对比模型 ≥ 3 个，切入 A4 横向节展示多列并排矩阵，避免文字被挤成竖条
    use_landscape = n >= 3
    grid_w = width_cm
    if use_landscape:
        sec_land = doc.add_section(WD_SECTION.NEW_PAGE)
        grid_w = _configure_section(sec_land, title=f"{title} · 多模型对比矩阵", landscape=True, first_page_blank=False)

    col_headers = ["阶次"] + [f"[{tags[i]}] {_model_display(j)}" for i, j in enumerate(jobs)]
    rowh_w = 2.5 if not use_landscape else 3.0
    model_col_w = round((grid_w - rowh_w) / n, 2)
    nocons_widths = [rowh_w] + [model_col_w] * n

    # 4. 阶次结构判定
    _add_heading(doc, "阶次结构判定", level=1, color_hex=ORDER_COLORS[1], underline_hex=ORDER_COLORS[1])
    v_row = ["结构判定"]
    for j in jobs:
        v = (j.get("synthesis") or {}).get("order_structure_verdict") or ((j.get("orders") or {}).get("0") or {}).get("current", {}).get("order_structure")
        v_row.append(_s(v) if v else "（未生成）")
    _add_styled_table(doc, col_headers, [v_row], col_widths_cm=nocons_widths, width_cm=grid_w,
                      font_pt=8.8 if use_landscape else 9.0, bold_cols={0})

    # 5. 五阶在场与强度矩阵
    _add_heading(doc, "五阶在场与强度矩阵", level=1, color_hex=C_INK, underline_hex=C_INK)
    cons_w = 2.6 if not use_landscape else 3.3
    m_model_w = round((grid_w - rowh_w - cons_w) / n, 2)
    mat_widths = [rowh_w] + [m_model_w] * n + [cons_w]
    mat_rows = []
    mat_colors: dict[tuple[int, int], str] = {}
    mat_fills: dict[tuple[int, int], str] = {}
    for lvl in range(5):
        order = ORDER_BY_LEVEL[lvl]
        pres_list = [_job_presence(j, lvl) for j in jobs if lvl > 0]
        pres_valid = [p for p in pres_list if p]
        scores = [s for j in jobs if isinstance((s := _job_score(j, lvl)), (int, float))]
        spread = (max(scores) - min(scores)) if len(scores) > 1 else 0.0
        diverge = len(set(pres_valid)) > 1 or spread > 0.3
        row = [f"{_CN_NUM[lvl]}阶 · {order.name}"]
        mat_colors[(lvl, 0)] = ORDER_COLORS[lvl]
        for ci, j in enumerate(jobs, 1):
            if not (j.get("orders") or {}).get(str(lvl)):
                row.append("—")
                continue
            pr = _job_presence(j, lvl) if lvl > 0 else None
            sc = _job_score(j, lvl)
            parts = []
            if pr:
                parts.append(f"{PRESENCE_MARK.get(pr, '')} {pr}".strip())
                if pr in PRES_STYLE:
                    mat_colors[(lvl, ci)] = PRES_STYLE[pr][0]
            if pr != "缺席" and isinstance(sc, (int, float)):
                parts.append(_bar_str(sc, width=8))
            if lvl == 0:
                med = ((j.get("orders") or {}).get("0") or {}).get("current", {}).get("medium")
                if med:
                    parts.append(_s(med))
            row.append("\n".join(parts) or "—")
        if len(scores) < 2:
            cons_txt = "—"
        else:
            c_parts = []
            if lvl > 0 and pres_valid:
                if len(set(pres_valid)) == 1:
                    c_parts.append(f"✓ 一致：{pres_valid[0]}")
                else:
                    counts: dict[str, int] = {}
                    for p in pres_valid:
                        counts[p] = counts.get(p, 0) + 1
                    c_parts.append("≠ 分歧：" + " / ".join(f"{k}×{v}" for k, v in counts.items()))
            else:
                c_parts.append("≠ 分歧" if diverge else "✓ 一致")
            c_parts.append(f"分差 {spread:.2f}")
            cons_txt = "\n".join(c_parts)
        row.append(cons_txt)
        if diverge:
            mat_colors[(lvl, n + 1)] = ORDER_COLORS[4]
            mat_fills[(lvl, n + 1)] = ORDER_TINTS[4]
        else:
            mat_colors[(lvl, n + 1)] = "2D663F"
        mat_rows.append(row)
    _add_styled_table(
        doc, col_headers + ["共识"], mat_rows,
        col_widths_cm=mat_widths, width_cm=grid_w,
        font_pt=8.5 if use_landscape else 8.8,
        cell_colors=mat_colors, cell_fills=mat_fills, bold_cols={0},
    )
    _add_p(doc, "说明：● 显性  ◐ 隐性  ○ 原文缺席；条长为文本在该阶的运作强度（零阶为分类置信度）。在场判定不一致或分差 > 0.30 标为分歧。",
           size_pt=8.5, color_hex=C_INK3, space_after=8)

    # 6. 各阶要点并排
    _add_heading(doc, "各阶要点并排", level=1, color_hex=C_INK, underline_hex=C_INK, page_break=True)
    po_rows = []
    po_colors: dict[tuple[int, int], str] = {}
    for lvl in range(5):
        order = ORDER_BY_LEVEL[lvl]
        row = [f"{_CN_NUM[lvl]}阶 · {order.name}"]
        po_colors[(lvl, 0)] = ORDER_COLORS[lvl]
        for j in jobs:
            slot = (j.get("orders") or {}).get(str(lvl))
            if not isinstance(slot, dict):
                row.append("（未完成）")
                continue
            if slot.get("skipped") and not slot.get("current"):
                sk = slot["skipped"]
                txt = "○ 原文缺席（未调用模型）"
                if sk.get("reason"):
                    txt += f"\n{_s(sk['reason'])}"
                row.append(txt)
                continue
            cur = slot.get("current") or {}
            if lvl == 0:
                bits = [_s(cur.get("thesis"))]
                tags_s = " · ".join(_s(x) for x in (cur.get("medium"), cur.get("adler_kind")) if x)
                if tags_s:
                    bits.append(f"[{tags_s}]")
                row.append("\n".join(b for b in bits if b) or "—")
            else:
                p = cur.get("presence") if isinstance(cur.get("presence"), dict) else {}
                bits = []
                if p.get("level"):
                    bits.append(f"{PRESENCE_MARK.get(p['level'], '')} {p['level']}".strip())
                if cur.get("summary"):
                    bits.append(_s(cur["summary"]))
                if p.get("basis"):
                    bits.append(f"在场依据：{_s(p['basis'])}")
                row.append("\n".join(bits) or "—")
        po_rows.append(row)
    _add_styled_table(
        doc, col_headers, po_rows,
        col_widths_cm=nocons_widths, width_cm=grid_w,
        font_pt=8.5 if use_landscape else 8.8, cell_colors=po_colors, bold_cols={0},
    )

    # 7. 综合摘要并排
    _add_heading(doc, "综合摘要并排", level=1, color_hex=C_INK, underline_hex=C_INK)
    ex_row = ["综合摘要"] + [_s((j.get("synthesis") or {}).get("executive_summary")) or "（尚未生成）" for j in jobs]
    _add_styled_table(doc, col_headers, [ex_row], col_widths_cm=nocons_widths, width_cm=grid_w,
                      font_pt=8.6 if use_landscape else 9.0, bold_cols={0})

    # 若之前切了横向节，后续深度改写 / 完整模型详情 / 原文切回 A4 纵向
    rw_snap, rw_ver, rw_total = resolve_rewrite_version(compare_rewrite) if include_rewrite else (None, 0, 0)
    has_rw = rw_snap is not None
    if use_landscape and (has_rw or include_details or source_text is not None):
        sec_port = doc.add_section(WD_SECTION.NEW_PAGE)
        width_cm = _configure_section(sec_port, title=f"{title} · 多模型对比报告", landscape=False, first_page_blank=False)

    # 8. 跨模型辩证深度改写
    if has_rw:
        _add_heading(doc, "跨模型辩证深度改写", level=1,
                     color_hex=C_ACCENT, underline_hex=C_ACCENT, page_break=not use_landscape)
        ver_lbl = f"v{rw_ver}（最新 · 共 {rw_total} 版）" if rw_total > 1 else ""
        _render_rewrite_block(doc, rw_snap, orig_title=title, multi_model=True, width_cm=width_cm, version_label=ver_lbl)

    # 9. 可选：各模型完整剖析详情
    if include_details:
        for i, j in enumerate(jobs):
            _add_heading(doc, f"模型 {tags[i]} 完整剖析 · {_model_display(j)}", level=1,
                         color_hex=ORDER_COLORS[1], underline_hex=ORDER_COLORS[1], page_break=True)
            _render_synthesis_block(doc, j, width_cm=width_cm)
            for lvl in range(5):
                if (j.get("orders") or {}).get(str(lvl)):
                    _add_heading(doc, f"[{tags[i]}] {_CN_NUM[lvl]}阶 · {ORDER_BY_LEVEL[lvl].name}",
                                 level=2, color_hex=ORDER_COLORS[lvl], underline_hex=ORDER_COLORS[lvl])
                    diag = diagrams.get(f"{j.get('id')}:{lvl}")
                    _render_order_content(doc, j, lvl, width_cm=width_cm, diagram_png=diag)

    # 10. 可选：原文
    _render_source_and_events(doc, source_text=source_text, events=None,
                              char_count=int(d.get("char_count") or 0), width_cm=width_cm)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------- 公开入口 3：独立深度改写稿 → Word (.docx)
def rewrite_to_docx(
    rw: dict | None,
    *,
    orig_title: str = "",
    multi_model: bool = False,
    version: int | None = None,
    include_appendix: bool = True,
    source_text: str | None = None,
    source_char_count: int = 0,
) -> bytes:
    """将单模型或跨模型深度改写稿（支持指定版本）精排导出为独立 A4 出版级 Word (.docx) 字节流。"""
    snap, ver_num, total = resolve_rewrite_version(rw, version=version)
    if not snap or not isinstance(snap.get("result"), dict):
        raise ValueError(f"未找到可导出的改写版本{f' v{version}' if version is not None else ''}。")

    res = snap["result"]
    rw_title = _s(res.get("rewritten_title") or orig_title or "深度反身改写稿").strip()
    kind_lbl = "跨模型辩证深度改写" if multi_model else "五阶反身深度改写"
    ver_tag = "最新" if snap.get("latest") else "历史版本"
    version_label = f"v{ver_num}（{ver_tag} · 共 {total} 版）" if total > 1 else f"v{ver_num}"
    running_title = f"{rw_title} · {kind_lbl}" + (f" v{ver_num}" if total > 1 else "")

    doc, width_cm = _new_document(running_title)

    _render_rewrite_block(
        doc,
        snap,
        orig_title=orig_title,
        multi_model=multi_model,
        width_cm=width_cm,
        standalone=True,
        include_appendix=include_appendix,
        version_label=version_label,
    )

    if source_text is not None:
        _render_source_and_events(
            doc,
            source_text=source_text,
            events=None,
            char_count=source_char_count or len(source_text),
            width_cm=width_cm,
        )

    # 版权与排版注脚
    colophon = doc.add_paragraph()
    colophon.paragraph_format.space_before = Pt(16)
    colophon.paragraph_format.space_after = Pt(0)
    _set_p_border(colophon, top=(C_RULE, 6), space=6)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    _set_run_font(
        colophon.add_run(f"由 五阶反身阅读器 导出 · {kind_lbl} · {version_label} · 导出时间 {now_str} · 纯本地程序排版"),
        size_pt=8.4,
        color_hex=C_INK3,
    )

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
