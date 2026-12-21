"""Dựng deck .pptx theo template HUST của nhóm N01 từ một file JSON.

Cách dùng:
    python build_deck.py spec.json output.pptx

Template, logo và thông tin nhóm mặc định lấy từ thư mục assets/ cạnh script.
Xem SKILL.md để biết cấu trúc JSON và các loại slide.
"""
import copy
import json
import re
import sys
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent / "assets"
TEMPLATE = ASSETS / "hust_template.pptx"
LOGO = ASSETS / "hust_logo_full.png"

# ---- Bảng màu & cỡ chữ của template ----
RED = RGBColor(0xC0, 0x00, 0x00)        # tiêu đề đỏ (trang bìa, NỘI DUNG, THANK YOU)
TABLE_RED = RGBColor(0xBE, 0x1D, 0x2D)  # header bảng
TEXT = RGBColor(0x21, 0x21, 0x21)       # chữ thân
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
ROW_ALT = RGBColor(0xF5, 0xF5, 0xF5)    # dòng bảng xen kẽ
CALLOUT = RGBColor(0xFB, 0xF2, 0xF3)    # hộp nhấn mạnh hồng nhạt
FONT = "Arial"

# Vùng nội dung của slide nội dung (4:3, 10" x 7.5"): dưới thanh tiêu đề đỏ, trên footer HUST
CX, CW = 0.65, 8.7
CY_TOP, CY_BOTTOM = 1.15, 6.75

LAYOUTS = {
    "cover": "Custom Layout",
    "title": "1_Title and Content",
    "toc": "1_Title Only",
    "content": "3_Blank",
    "thanks": "1_Content with Caption",
}

DEFAULT_MEMBERS = [
    "20261254M  Đinh Việt Hoàng",
    "20261110M  Nguyễn Hoàng Quốc",
    "20261247M  Nguyễn Việt Dũng",
]
DEFAULT_LECTURERS = [
    "PGS.TS. Nguyễn Linh Giang",
    "TS. Tống Văn Vạn",
    "TS. Nguyễn Đức Toàn",
]


# ---------------------------------------------------------------- helpers
def runs_from_markup(text):
    """'**Nhãn:** nội dung' -> [(Nhãn:, True), ( nội dung, False)]."""
    parts = re.split(r"(\*\*.+?\*\*)", text)
    out = []
    for p in parts:
        if not p:
            continue
        if p.startswith("**") and p.endswith("**"):
            out.append((p[2:-2], True))
        else:
            out.append((p, False))
    return out


def style_run(run, size, color=TEXT, bold=False):
    f = run.font
    f.name = FONT
    f.size = Pt(size)
    f.bold = bold
    f.color.rgb = color


def set_bullet(paragraph, kind, size):
    """kind: 'bullet' (●), 'number' (1. 2. 3.) hoặc None."""
    pPr = paragraph._p.get_or_add_pPr()
    for tag in ("a:buNone", "a:buChar", "a:buAutoNum", "a:buClr", "a:buSzPts", "a:buFont"):
        for el in pPr.findall(qn(tag)):
            pPr.remove(el)
    if kind is None:
        pPr.set("marL", "0")
        pPr.set("indent", "0")
        pPr.append(pPr.makeelement(qn("a:buNone"), {}))
        return
    pPr.set("marL", "457200")
    pPr.set("indent", "-342900")
    clr = pPr.makeelement(qn("a:buClr"), {})
    clr.append(clr.makeelement(qn("a:srgbClr"), {"val": "212121"}))
    pPr.append(clr)
    pPr.append(pPr.makeelement(qn("a:buSzPts"), {"val": str(size * 100)}))
    if kind == "number":
        pPr.append(pPr.makeelement(qn("a:buAutoNum"), {"type": "arabicPeriod"}))
    else:
        pPr.append(pPr.makeelement(qn("a:buChar"), {"char": "●"}))


def write_paragraphs(tf, items, size=18, bullet="bullet", color=TEXT, space_before=6,
                     line=1.05, first_bold=False):
    """items: list chuỗi (hỗ trợ **đậm**). Mỗi item là một đoạn."""
    tf.word_wrap = True
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = PP_ALIGN.LEFT
        p.line_spacing = line
        p.space_before = Pt(space_before if i else 0)
        set_bullet(p, bullet, size)
        for text, bold in runs_from_markup(item):
            r = p.add_run()
            r.text = text
            style_run(r, size, color, bold or (first_bold and i == 0))


def textbox(slide, x, y, w, h, items, name=None, **kw):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        tb.name = name
    tf = tb.text_frame
    tf.vertical_anchor = kw.pop("anchor", MSO_ANCHOR.TOP)
    write_paragraphs(tf, items, **kw)
    return tb


def flat_shape(shp):
    """Bỏ <p:style> mặc định (bóng đổ, viền theme) để hộp phẳng như template gốc."""
    st = shp._element.find(qn("p:style"))
    if st is not None:
        shp._element.remove(st)
    shp.line.fill.background()


def callout(slide, x, y, w, h, title=None, text=None, size=16):
    """Hộp nhấn mạnh nền hồng nhạt FBF2F3, không viền: dòng đầu đậm, dòng sau thường."""
    shp = slide.shapes.add_shape(1, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.name = "Callout"
    shp.fill.solid()
    shp.fill.fore_color.rgb = CALLOUT
    flat_shape(shp)
    tf = shp.text_frame
    tf.margin_left = tf.margin_right = Emu(164575)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    items = []
    if title:
        items.append(f"**{title}**")
    if text:
        items.append(text)
    write_paragraphs(tf, items, size=size, bullet=None, space_before=0, line=1.0)
    return shp


def table(slide, x, y, w, columns, rows, col_widths=None, size=12, row_h=0.4, head_h=0.45):
    n_rows, n_cols = len(rows) + 1, len(columns)
    gf = slide.shapes.add_table(n_rows, n_cols, Inches(x), Inches(y), Inches(w),
                                Inches(head_h + row_h * (n_rows - 1)))
    gf.name = "Table"
    tbl = gf.table
    tbl.first_row = True
    tbl.horz_banding = False
    if col_widths:
        total = sum(col_widths)
        for i, cw in enumerate(col_widths):
            tbl.columns[i].width = Inches(w * cw / total)
    for r in range(n_rows):
        tbl.rows[r].height = Inches(head_h if r == 0 else row_h)
        for c in range(n_cols):
            cell = tbl.cell(r, c)
            cell.margin_left = cell.margin_right = Emu(73150)
            cell.margin_top = cell.margin_bottom = Emu(45725)
            header = r == 0
            val = columns[c] if header else str(rows[r - 1][c])
            cell.fill.solid()
            cell.fill.fore_color.rgb = TABLE_RED if header else (ROW_ALT if r % 2 else WHITE)
            tf = cell.text_frame
            tf.word_wrap = True
            write_paragraphs(tf, [val], size=size, bullet=None, space_before=0, line=1.0,
                             color=WHITE if header else TEXT, first_bold=header)
    return gf


def picture(slide, path, x, y, w=None, h=None):
    """Chèn ảnh, giữ tỉ lệ và căn giữa trong khung (x, y, w, h)."""
    from PIL import Image
    iw, ih = Image.open(path).size
    if w and h:
        scale = min(w / iw, h / ih)
        pw, ph = iw * scale, ih * scale
        x, y = x + (w - pw) / 2, y + (h - ph) / 2
        return slide.shapes.add_picture(str(path), Inches(x), Inches(y), Inches(pw), Inches(ph))
    return slide.shapes.add_picture(str(path), Inches(x), Inches(y),
                                    Inches(w) if w else None, Inches(h) if h else None)


def add_slide_number(slide):
    for shp in slide.slide_layout.placeholders:
        if shp.placeholder_format.type is not None and shp.placeholder_format.idx == 12:
            slide.shapes._spTree.append(copy.deepcopy(shp._element))
            return


def strip_placeholders(slide, keep_title=True):
    for shp in list(slide.placeholders):
        if keep_title and shp.placeholder_format.idx == 0:
            continue
        shp._element.getparent().remove(shp._element)


def set_title(slide, text):
    t = slide.shapes.title
    t.text_frame.text = ""
    p = t.text_frame.paragraphs[0]
    r = p.add_run()
    r.text = text
    r.font.color.rgb = WHITE  # cỡ 28pt đậm Arial kế thừa từ layout


# ---------------------------------------------------------------- slide builders
def s_cover(prs, s):
    return prs.slides.add_slide(prs._lay["cover"])


def s_title(prs, s):
    sl = prs.slides.add_slide(prs._lay["title"])
    strip_placeholders(sl, keep_title=False)
    sl.shapes.add_picture(str(LOGO), Inches(0.45), Inches(0.44), Inches(2.23), Inches(0.67))
    title_lines = s["title"] if isinstance(s["title"], list) else [s["title"]]
    textbox(sl, 0.45, 1.76, 8.11, 1.22, [t.upper() if s.get("upper", True) else t for t in title_lines], name="Title",
            size=34, bullet=None, color=RED, first_bold=True, space_before=0)
    for p in sl.shapes[-1].text_frame.paragraphs:
        for r in p.runs:
            r.font.bold = True
    group = s.get("group", "NHÓM N01")
    members = s.get("members", DEFAULT_MEMBERS)
    lecturers = s.get("lecturers", DEFAULT_LECTURERS)
    for x, w, head, lines in ((0.45, 4.51, group, members),
                              (5.38, 3.9, s.get("lecturer_label", "GIẢNG VIÊN"), lecturers)):
        tb = textbox(sl, x, 3.88, w, 2.3, [f"**{head}**"] + lines, size=17, bullet=None,
                     space_before=3, line=1.1)
        r = tb.text_frame.paragraphs[0].runs[0]
        style_run(r, 18, RED, True)
    return sl


def s_toc(prs, s):
    sl = prs.slides.add_slide(prs._lay["toc"])
    strip_placeholders(sl)
    t = sl.shapes.title
    t.left, t.top, t.width, t.height = Inches(3.92), Inches(0.57), Inches(5.62), Inches(0.61)
    t.text_frame.text = ""
    r = t.text_frame.paragraphs[0].add_run()
    r.text = s.get("title", "NỘI DUNG")
    r.font.color.rgb = RED
    items = [f"{i:02d}  {it}" for i, it in enumerate(s["items"], 1)]
    textbox(sl, 3.91, 1.25, 5.64, 5.5, items, size=18, bullet=None, space_before=13)
    add_slide_number(sl)
    return sl


def content_base(prs, s):
    sl = prs.slides.add_slide(prs._lay["content"])
    strip_placeholders(sl)
    t = sl.shapes.title
    t.left, t.top, t.width, t.height = Emu(234950), Emu(78740), Emu(8674200), Emu(457200)
    set_title(sl, s["title"])
    add_slide_number(sl)
    return sl


def place_callout(sl, s, y):
    c = s.get("callout")
    if not c:
        return y
    h = c.get("h", 1.2)
    cy = c.get("y", min(y + 0.3, CY_BOTTOM - h))
    callout(sl, CX, cy, CW, h, c.get("title"), c.get("text"))
    return cy + h


def s_bullets(prs, s):
    sl = content_base(prs, s)
    h = s.get("h", 3.0)
    textbox(sl, CX, s.get("y", 1.25), CW, h, s["bullets"], name="Body",
            size=s.get("size", 18), bullet=s.get("bullet", "bullet"))
    place_callout(sl, s, s.get("y", 1.25) + h)
    return sl


def s_table(prs, s):
    sl = content_base(prs, s)
    y = 1.2
    if s.get("intro"):
        textbox(sl, CX, 1.05, CW, 0.5, s["intro"] if isinstance(s["intro"], list) else [s["intro"]],
                size=18, bullet=None)
        y = 1.7
    row_h = s.get("row_h", 0.4)
    side = s.get("side")
    tx = s.get("x", CX if (s.get("intro") or side) else 0.5)
    tw = s.get("w", 4.3 if side else (CW if s.get("intro") else 9.0))
    ty = s.get("y", y)
    table(sl, tx, ty, tw, s["columns"], s["rows"],
          s.get("col_widths"), size=s.get("size", 12), row_h=row_h)
    bottom = ty + 0.45 + row_h * len(s["rows"])
    if side:  # khối chữ bên phải bảng (ví dụ công thức, nhận xét)
        sx = tx + tw + 0.3
        sh = side.get("h", 3.0)
        textbox(sl, sx, ty, CX + CW - sx, sh, side["bullets"], name="Side",
                size=side.get("size", 16), bullet=side.get("bullet"), space_before=side.get("space", 8))
        bottom = max(bottom, ty + sh)
    place_callout(sl, s, bottom)
    return sl


def arrow(slide, x1, y1, x2, y2, label=None):
    from pptx.enum.shapes import MSO_CONNECTOR
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = TABLE_RED
    c.line.width = Pt(1.5)
    ln = c.line._get_or_add_ln()
    ln.append(ln.makeelement(qn("a:tailEnd"), {"type": "triangle", "w": "med", "len": "med"}))
    if label:
        if y1 == y2:  # mũi tên ngang: nhãn phía trên
            lx, ly, lw = min(x1, x2) - 0.15, y1 - 0.32, abs(x2 - x1) + 0.3
        else:         # mũi tên dọc: nhãn bên phải
            lx, ly, lw = x1 + 0.08, (y1 + y2) / 2 - 0.15, 1.6
        tb = textbox(slide, lx, ly, lw, 0.3, [label], size=10, bullet=None, color=TEXT)
        tb.text_frame.margin_left = tb.text_frame.margin_right = 0
        if y1 == y2:
            tb.text_frame.paragraphs[0].alignment = PP_ALIGN.CENTER


def s_flow(prs, s):
    """Sơ đồ luồng dạng chữ S: hàng 1 trái→phải, hàng 2 phải→trái, ...
    steps: [{title, text, human (bool: bước con người quyết định), label (nhãn mũi tên đi vào)}]"""
    sl = content_base(prs, s)
    steps, per = s["steps"], s.get("per_row", 4)
    gap = s.get("gap", 0.75)
    bw, bh = (CW - gap * (per - 1)) / per, s.get("box_h", 1.05)
    y0, vgap = s.get("y", 1.3), s.get("row_gap", 0.6)
    pos = []
    for i, st in enumerate(steps):
        r, c = divmod(i, per)
        if r % 2:
            c = per - 1 - c
        x, y = CX + c * (bw + gap), y0 + r * (bh + vgap)
        pos.append((x, y))
        box = sl.shapes.add_shape(1, Inches(x), Inches(y), Inches(bw), Inches(bh))
        box.name = f"Step {i + 1}"
        flat_shape(box)
        box.fill.solid()
        box.fill.fore_color.rgb = CALLOUT if st.get("human") else ROW_ALT
        if st.get("human"):
            box.line.color.rgb = TABLE_RED
            box.line.width = Pt(1.5)
        tf = box.text_frame
        tf.margin_left = tf.margin_right = Inches(0.08)
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        write_paragraphs(tf, [f"**{st['title']}**"] + ([st["text"]] if st.get("text") else []),
                         size=s.get("size", 12), bullet=None, space_before=2, line=1.0)
        style_run(tf.paragraphs[0].runs[0], s.get("size", 12) + 2, RED, True)
        for p in tf.paragraphs:
            p.alignment = PP_ALIGN.CENTER
    for i in range(1, len(steps)):
        (xa, ya), (xb, yb) = pos[i - 1], pos[i]
        lab = steps[i].get("label")
        if abs(ya - yb) < 1e-6:
            if xb > xa:
                arrow(sl, xa + bw, ya + bh / 2, xb, yb + bh / 2, lab)
            else:
                arrow(sl, xa, ya + bh / 2, xb + bw, yb + bh / 2, lab)
        else:
            arrow(sl, xa + bw / 2, ya + bh, xb + bw / 2, yb, lab)
    bottom = pos[-1][1] + bh if len(steps) <= per else y0 + ((len(steps) - 1) // per + 1) * (bh + vgap) - vgap
    if s.get("legend"):
        tb = textbox(sl, CX, bottom + 0.15, CW, 0.35, [s["legend"]], size=12, bullet=None)
        bottom += 0.5
    place_callout(sl, s, bottom)
    return sl


def s_image(prs, s):
    sl = content_base(prs, s)
    y = 1.2
    if s.get("intro"):
        textbox(sl, CX, 1.05, CW, 0.5, [s["intro"]], size=18, bullet=None)
        y = 1.7
    img_h = s.get("img_h", 3.4)
    picture(sl, s["image"], s.get("img_x", 0.4), y, s.get("img_w", 9.2), img_h)
    if s.get("caption"):
        callout(sl, CX, y + img_h + 0.3, CW, s.get("caption_h", 1.0), None, s["caption"])
    return sl


def s_two_column(prs, s):
    sl = content_base(prs, s)
    gap, w = 0.3, (CW - 0.3) / 2
    for i, col in enumerate((s["left"], s["right"])):
        x = CX + i * (w + gap)
        items = ([f"**{col['heading']}**"] if col.get("heading") else []) + col.get("bullets", [])
        slide_card = None
        if s.get("cards", True):
            slide_card = sl.shapes.add_shape(1, Inches(x), Inches(1.25), Inches(w), Inches(s.get("h", 4.2)))
            slide_card.name = f"Card {i + 1}"
            slide_card.fill.solid()
            slide_card.fill.fore_color.rgb = CALLOUT if i == 0 else ROW_ALT
            flat_shape(slide_card)
        tb = textbox(sl, x + 0.15, 1.4, w - 0.3, s.get("h", 4.2) - 0.3, items,
                     size=s.get("size", 16), bullet="bullet")
        if col.get("heading"):
            p0 = tb.text_frame.paragraphs[0]
            set_bullet(p0, None, 16)
            style_run(p0.runs[0], s.get("size", 16) + 2, RED, True)
    place_callout(sl, s, 1.25 + s.get("h", 4.2))
    return sl


def s_thanks(prs, s):
    sl = prs.slides.add_slide(prs._lay["thanks"])
    strip_placeholders(sl, keep_title=False)
    tb = textbox(sl, 4.57, 3.3, 4.6, 0.89, [s.get("text", "THANK YOU !")], size=48,
                 bullet=None, color=RED)
    tb.text_frame.paragraphs[0].runs[0].font.bold = True
    add_slide_number(sl)
    return sl


BUILDERS = {
    "cover": s_cover, "title": s_title, "toc": s_toc, "bullets": s_bullets,
    "table": s_table, "image": s_image, "two_column": s_two_column, "flow": s_flow,
    "thanks": s_thanks,
}


def build(spec, out):
    base = Path(spec.get("_base_dir", "."))
    prs = Presentation(str(TEMPLATE))
    # Xóa toàn bộ slide cũ, chỉ giữ master/layout/ảnh nền của template
    sldIdLst = prs.slides._sldIdLst
    for sldId in list(sldIdLst):
        prs.part.drop_rel(sldId.rId)
        sldIdLst.remove(sldId)
    prs._lay = {k: next(l for l in prs.slide_layouts if l.name == v) for k, v in LAYOUTS.items()}

    for s in spec["slides"]:
        # Ảnh tương đối: tìm theo thư mục hiện tại (gốc repo) trước, rồi theo thư mục file spec
        if s.get("image") and not Path(s["image"]).exists():
            s["image"] = str(base / s["image"])
        sl = BUILDERS[s["type"]](prs, s)
        if s.get("notes"):
            sl.notes_slide.notes_text_frame.text = s["notes"]
    prs.core_properties.title = spec.get("title", "")
    prs.save(out)
    print(f"Saved {out} ({len(prs.slides)} slides)")


if __name__ == "__main__":
    spec_path = Path(sys.argv[1])
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    spec.setdefault("_base_dir", str(spec_path.parent))
    build(spec, sys.argv[2])
