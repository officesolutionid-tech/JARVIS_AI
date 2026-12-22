#!/usr/bin/env python3
"""Pembuat panduan PDF JARVIS AI.

Berkas ini menghasilkan docs/PANDUAN-INSTALL-DAN-JALANKAN.pdf.

Pemakaian:
    python3 docs/buat-panduan.py

Kebutuhan: Python 3.10+, fpdf2, Pillow, dan font DejaVu Sans
(biasanya sudah tersedia di Termux/Linux: /usr/share/fonts/truetype/dejavu).
"""

from __future__ import annotations

import math
import os
import sys
from pathlib import Path

try:
    from fpdf import FPDF
except ImportError:  # pragma: no cover
    sys.exit("Modul fpdf2 belum terpasang. Coba: pip install fpdf pillow")

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
ASSETS = ROOT / "app" / "assets"
OUT_PDF = DOCS / "PANDUAN-INSTALL-DAN-JALANKAN.pdf"

# ---------------------------------------------------------------- palet warna
NAVY = (8, 24, 38)
INK = (17, 30, 46)
MUTED = (74, 92, 112)
SOFT = (116, 133, 151)
TEAL = (8, 126, 153)
TEAL_DARK = (7, 88, 112)
TEAL_LIGHT = (228, 246, 251)
CYAN = (34, 193, 220)
PALE = (221, 241, 247)
LINE = (213, 225, 234)
PAPER_TINT = (247, 250, 252)
WHITE = (255, 255, 255)
AMBER = (166, 83, 8)
AMBER_BG = (255, 246, 228)
AMBER_LINE = (245, 200, 120)
RED = (176, 42, 42)
RED_BG = (253, 238, 238)
GREEN = (20, 122, 72)
GREEN_BG = (233, 248, 240)
GREEN_LINE = (170, 220, 190)
SLATE_BG = (240, 244, 248)
# warna untuk mockup layar gelap
M_DARK = (5, 14, 24)
M_PANEL = (11, 27, 43)
M_PANEL2 = (15, 36, 55)
M_LINE = (30, 66, 91)
M_TEXT = (186, 220, 235)
M_CYAN = (63, 231, 255)
M_MUTED = (96, 134, 156)

# ---------------------------------------------------------------- font
FONT_DIRS = [
    os.environ.get("JARVIS_FONT_DIR", ""),
    "/usr/share/fonts/truetype/dejavu",
    "/usr/share/fonts/dejavu",
    "/data/data/com.termux/files/usr/share/fonts/TTF",
    str(Path.home() / ".fonts"),
]
FONT_FILES = {
    ("DJV", ""): "DejaVuSans.ttf",
    ("DJV", "B"): "DejaVuSans-Bold.ttf",
    ("DJV", "I"): "DejaVuSans-Oblique.ttf",
    ("DJV", "BI"): "DejaVuSans-BoldOblique.ttf",
    ("DJM", ""): "DejaVuSansMono.ttf",
    ("DJM", "B"): "DejaVuSansMono-Bold.ttf",
}


def _find_font(filename: str) -> str:
    for d in FONT_DIRS:
        if not d:
            continue
        p = Path(d) / filename
        if p.is_file():
            return str(p)
    raise FileNotFoundError(f"Font {filename} tidak ditemukan")


def _font_paths() -> dict[tuple[str, str], str]:
    return {key: _find_font(fn) for key, fn in FONT_FILES.items()}


def _prep_icon() -> str:
    """Buat ikon bulat transparan dari aset aplikasi (butuh Pillow)."""
    from PIL import Image, ImageDraw

    dst = Path("/tmp/opencode/jarvis_icon_round.png")
    dst.parent.mkdir(parents=True, exist_ok=True)
    src = ASSETS / "icon-512.png"
    im = Image.open(src).convert("RGBA")
    w, h = im.size
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).ellipse((1, 1, w - 2, h - 2), fill=255)
    im.putalpha(mask)
    im.save(dst)
    return str(dst)


# ======================================================================
#  Kelas dasar dokumen
# ======================================================================
class Guide(FPDF):
    def __init__(self, font_files: dict[tuple[str, str], str], toc_pages: dict[int, int] | None = None):
        super().__init__(orientation="P", unit="mm", format="A4")
        self.font_files = dict(font_files)
        self.toc_pages = toc_pages or {}
        self.cover_active = False
        self.chapter_pages: dict[int, int] = {}
        self.set_margins(17, 17, 17)
        self.set_auto_page_break(auto=True, margin=19)
        self.set_title("JARVIS AI — Panduan Pemasangan dan Penggunaan")
        self.set_author("JARVIS AI")
        self.set_subject("Panduan langkah demi langkah untuk pemula total")
        self.set_keywords("JARVIS, panduan, instalasi, Android, Termux, Ollama, pemula")
        self.set_creator("JARVIS AI — buat-panduan.py")
        for (family, style), path in self.font_files.items():
            self.add_font(family, style, path)
        self.set_font("DJV", "", 10.2)

    def multi_cell(self, w, h=None, text="", *args, markdown=False, **kwargs):
        # fpdf2's markdown parser menelan ``--``; sisipkan zero-width space agar
        # tanda hubung ganda (opsi CLI seperti --vision, --port) tampil utuh.
        if markdown and isinstance(text, str) and "--" in text:
            text = text.replace("--", "-\u200b-")
        return super().multi_cell(w, h, text, *args, markdown=markdown, **kwargs)

    # ------------------------------------------------------------ header/footer
    def header(self):
        if self.cover_active or self.page_no() == 1:
            return

    def footer(self):
        if self.cover_active or self.page_no() == 1:
            return
        y = 284.5
        self.set_draw_color(*LINE)
        self.set_line_width(0.25)
        self.line(self.l_margin, y, self.w - self.r_margin, y)
        self.set_font("DJV", "", 8)
        self.set_text_color(*SOFT)
        self.set_xy(self.l_margin, y + 1.6)
        self.cell(120, 4, "JARVIS AI  ·  Panduan Pemasangan & Penggunaan", align="L")
        self.set_xy(self.w - self.r_margin - 50, y + 1.6)
        self.set_text_color(*TEAL_DARK)
        self.set_font("DJV", "B", 8)
        self.cell(50, 4, f"Halaman {self.page_no()}", align="R")

    # ------------------------------------------------------------ primitif
    @property
    def cw(self) -> float:
        return self.w - self.l_margin - self.r_margin

    def col(self, rgb):
        self.set_text_color(*rgb)
        return self

    def fill(self, rgb):
        self.set_fill_color(*rgb)
        return self

    def stroke(self, rgb):
        self.set_draw_color(*rgb)
        return self

    def font(self, family="DJV", style="", size=10.2):
        self.set_font(family, style, size)
        return self

    def need(self, height: float):
        """Pastikan masih ada ruang; pindah halaman bila tidak cukup."""
        if self.get_y() + height > self.h - self.b_margin:
            self.add_page()

    def rounded(self, x, y, w, h, fill=None, border=None, radius=2.5, lw=0.3):
        style = "DF" if (fill is not None and border is not None) else ("F" if fill is not None else "D")
        if fill is not None:
            self.set_fill_color(*fill)
        if border is not None:
            self.set_draw_color(*border)
            self.set_line_width(lw)
        r = min(radius, w / 2, h / 2)
        self.rect(x, y, w, h, style=style, round_corners=True, corner_radius=r)

    def disc(self, cx, cy, r, fill=None, border=None, lw=0.35):
        style = "DF" if (fill is not None and border is not None) else ("F" if fill is not None else "D")
        if fill is not None:
            self.set_fill_color(*fill)
        if border is not None:
            self.set_draw_color(*border)
            self.set_line_width(lw)
        self.ellipse(cx - r, cy - r, 2 * r, 2 * r, style=style)

    def arc_c(self, cx, cy, d, a1, a2, rgb=None, lw=0.35):
        if rgb is not None:
            self.set_draw_color(*rgb)
        self.set_line_width(lw)
        self.arc(cx - d / 2, cy - d / 2, d, a1, a2)

    def tx(self, x, y, txt, family="DJV", style="", size=9, rgb=INK, align="L", w=None):
        """Tulis teks satu baris dengan koordinat kiri-atas (x, y)."""
        self.set_font(family, style, size)
        self.set_text_color(*rgb)
        if align == "C" and w is not None:
            self.set_xy(x, y)
            self.cell(w, size * 0.45, txt, align="C")
        elif align == "R" and w is not None:
            self.set_xy(x, y)
            self.cell(w, size * 0.45, txt, align="R")
        else:
            self.text(x, y + size * 0.3528 * 0.82, txt)

    def text_mid(self, cx, cy, txt, family="DJV", style="", size=9, rgb=INK):
        """Teks terpusat secara horizontal dan mendekati tengah vertikal sel."""
        self.set_font(family, style, size)
        self.set_text_color(*rgb)
        w = self.get_string_width(txt) + 2
        h = size * 0.3528 + 0.2
        self.set_xy(cx - w / 2, cy - h / 2 - 0.15)
        self.cell(w, h, txt, align="C")

    def dry_h(self, w, lh, text, size=10.2, style="", markdown=True, family="DJV") -> float:
        self.set_font(family, style, size)
        return float(
            self.multi_cell(w, lh, text, dry_run=True, output="HEIGHT", markdown=markdown)
        )

    def wrap_mono(self, line: str, width: float, size: float):
        self.set_font("DJM", "", size)
        if self.get_string_width(line) <= width:
            return [line]
        out, cur = [], ""
        for ch in line:
            if self.get_string_width(cur + ch) > width and cur:
                out.append(cur)
                cur = ch
            else:
                cur += ch
        if cur:
            out.append(cur)
        return out or [""]

    # ============================================================ KOMPONEN
    def para(self, text, size=10.2, lh=5.25, color=INK, gap=2.2, width=None, x=None, align="L", markdown=True, style=""):
        if x is None:
            x = self.l_margin
        if width is None:
            width = self.cw - (x - self.l_margin)
        self.set_font("DJV", style, size)
        self.set_text_color(*color)
        self.set_xy(x, self.get_y())
        self.multi_cell(width, lh, text, align=align, markdown=markdown, new_x="LMARGIN", new_y="NEXT")
        self.ln(gap)

    def lead(self, text):
        self.para(text, size=10.5, lh=5.45, color=(40, 58, 76), gap=3)
        return self

    def h1(self, num: int, title: str, desc: str = ""):
        self.add_page()
        self.chapter_pages[num] = self.page_no()
        x = self.l_margin
        y = 16.5
        # angka dekoratif
        self.set_font("DJV", "B", 54)
        self.set_text_color(*PALE)
        self.text(self.w - self.r_margin - 34, y + 19, f"{num:02d}")
        # lencana bab
        self.rounded(x, y + 1.5, 18.5, 6.4, fill=TEAL, radius=2)
        self.text_mid(x + 9.25, y + 4.7, f"BAB {num}", style="B", size=7.6, rgb=WHITE)
        # judul
        self.set_font("DJV", "B", 21.5)
        self.set_text_color(*INK)
        self.set_xy(x, y + 10.5)
        self.multi_cell(136, 9.6, title, align="L", new_x="LMARGIN", new_y="NEXT")
        y2 = self.get_y() + 1.4
        if desc:
            self.set_font("DJV", "", 10.4)
            self.set_text_color(*MUTED)
            self.set_xy(x, y2)
            self.multi_cell(158, 5.4, desc, align="L", markdown=True, new_x="LMARGIN", new_y="NEXT")
            y2 = self.get_y()
        # garis aksen
        y2 += 3.2
        self.set_fill_color(*TEAL)
        self.rounded(x, y2, 24, 1.25, fill=TEAL, radius=0.6)
        self.set_fill_color(*LINE)
        self.rect(x + 27, y2 + 0.35, self.cw - 27, 0.55, style="F")
        self.set_y(y2 + 6.6)
        return self

    def h2(self, title: str, after: float = 3.2):
        self.need(30)
        y = self.get_y() + 2.2
        x = self.l_margin
        self.rounded(x, y + 0.6, 2.4, 6.4, fill=TEAL, radius=1.1)
        self.set_font("DJV", "B", 13.2)
        self.set_text_color(*INK)
        self.set_xy(x + 5.2, y)
        self.multi_cell(self.cw - 5.2, 7.2, title, align="L", new_x="LMARGIN", new_y="NEXT")
        self.set_y(max(self.get_y(), y + 8.2) + after)
        return self

    def h3(self, title: str, after: float = 1.8):
        self.need(20)
        self.set_font("DJV", "B", 10.8)
        self.set_text_color(*TEAL_DARK)
        self.set_xy(self.l_margin, self.get_y() + 0.6)
        self.multi_cell(self.cw, 5.4, title, align="L", new_x="LMARGIN", new_y="NEXT")
        self.ln(after)
        return self

    def bullets(self, items, size=10.2, lh=5.2, gap=1.7, color=INK, bullet_color=TEAL):
        x0 = self.l_margin
        w = self.cw - 6.5
        for item in items:
            h = self.dry_h(w, lh, item, size=size, markdown=True)
            self.need(h + 0.6)
            y = self.get_y()
            self.set_fill_color(*bullet_color)
            self.ellipse(x0 + 0.9, y + lh * 0.5 - 0.85, 1.7, 1.7, style="F")
            self.set_font("DJV", "", size)
            self.set_text_color(*color)
            self.set_xy(x0 + 6.0, y)
            self.multi_cell(w, lh, item, align="L", markdown=True, new_x="LMARGIN", new_y="NEXT")
            self.ln(gap)
        return self

    def checkboxes(self, items, size=10.1, lh=5.1, gap=2.0):
        x0 = self.l_margin
        w = self.cw - 8.5
        for item in items:
            h = self.dry_h(w, lh, item, size=size, markdown=True)
            self.need(h + 2.0)
            y = self.get_y()
            self.rounded(x0, y + 0.7, 3.7, 3.7, fill=WHITE, border=TEAL, radius=0.8, lw=0.45)
            self.set_font("DJV", "", size)
            self.set_text_color(*INK)
            self.set_xy(x0 + 7.2, y)
            self.multi_cell(w, lh, item, align="L", markdown=True, new_x="LMARGIN", new_y="NEXT")
            self.ln(gap)
        return self

    def callout(self, kind: str, title: str, body: str, gap: float = 3.4):
        palette = {
            "tips": (TEAL, TEAL_LIGHT, "TIPS", None),
            "important": (AMBER, AMBER_BG, "PENTING", AMBER_LINE),
            "warning": (RED, RED_BG, "HATI-HATI", (238, 190, 190)),
            "note": ((71, 92, 114), SLATE_BG, "CATATAN", LINE),
            "ok": (GREEN, GREEN_BG, "SIAP", GREEN_LINE),
        }
        accent, bg, tag, border = palette.get(kind, palette["note"])
        x = self.l_margin
        w = self.cw
        pad = 3.6
        tw = w - 2 * pad - 3.0
        body_h = self.dry_h(tw, 5.0, body, size=9.8, markdown=True) if body else 0
        title_h = 5.0 if title else 0
        extra = 1.0 if (title and body) else 0
        total = pad * 2 + title_h + extra + body_h
        self.need(total + gap)
        y = self.get_y()
        self.rounded(x, y, w, total, fill=bg, border=border, radius=2.6, lw=0.3)
        self.rounded(x, y, 2.2, total, fill=accent, radius=1.0)
        ty = y + pad - 0.2
        if title:
            self.set_font("DJV", "B", 9.9)
            self.set_text_color(*accent)
            label = f"{tag}  ·  {title}" if title else tag
            self.set_xy(x + pad + 3.0, ty)
            self.cell(tw, 4.8, label, align="L")
            ty += title_h + extra
        if body:
            self.set_font("DJV", "", 9.8)
            self.set_text_color(*INK)
            self.set_xy(x + pad + 3.0, ty)
            self.multi_cell(tw, 5.0, body, align="L", markdown=True, new_x="LMARGIN", new_y="NEXT")
        self.set_y(y + total + gap)
        return self

    def code_block(self, lines, label=None, x=None, width=None, gap=3.0, size=8.25, lh=4.35):
        if isinstance(lines, str):
            lines = [lines]
        if x is None:
            x = self.l_margin
        if width is None:
            width = self.cw
        pad_x = 3.4
        pad_top = 3.0
        pad_bottom = 2.7
        wrapped = []
        for line in lines:
            wrapped.extend(self.wrap_mono(line, width - 2 * pad_x, size))
        label_h = 4.0 if label else 0
        total = pad_top + label_h + len(wrapped) * lh + pad_bottom
        self.need(total + gap)
        y = self.get_y()
        self.rounded(x, y, width, total, fill=NAVY, radius=2.4)
        if label:
            self.set_font("DJV", "B", 6.9)
            self.set_text_color(*M_CYAN)
            self.text(x + pad_x, y + pad_top + 2.2, label.upper())
        ty = y + pad_top + label_h
        self.set_font("DJM", "", size)
        self.set_text_color(226, 238, 247)
        for line in wrapped:
            self.text(x + pad_x, ty + size * 0.3528 * 0.95, line)
            ty += lh
        self.set_y(y + total + gap)
        return self

    def table(self, headers, rows, widths=None, font_size=9.15, lh=4.5, markdown=True, gap=3.2, first_bold=False):
        n = len(headers)
        if widths is None:
            widths = [1 / n] * n
        total_frac = sum(widths)
        cols_w = [self.cw * w / total_frac for w in widths]
        x0 = self.l_margin
        pad_x, pad_y = 2.2, 1.9

        # tinggi header mengikuti isi (agar judul panjang tidak terpotong)
        head_heights = []
        for i, htxt in enumerate(headers):
            self.set_font("DJV", "B", font_size - 0.15)
            hh = self.dry_h(cols_w[i] - 2 * pad_x, lh, htxt, size=font_size - 0.15, style="B", markdown=markdown)
            head_heights.append(hh)
        head_h = max(8.0, max(head_heights) + 2 * pad_y)

        def draw_head(y):
            self.rounded(x0, y, self.cw, head_h, fill=NAVY, radius=2.2)
            x = x0
            for i, htxt in enumerate(headers):
                self.set_font("DJV", "B", font_size - 0.15)
                self.set_text_color(*WHITE)
                self.set_xy(x + pad_x, y + pad_y - 0.15)
                self.multi_cell(cols_w[i] - 2 * pad_x, lh, htxt, align="L", markdown=markdown,
                                new_x="LEFT", new_y="TOP")
                x += cols_w[i]
            return y + head_h

        row_heights = []
        for row in rows:
            max_h = lh + 2 * pad_y
            for i, cell_text in enumerate(row):
                self.set_font("DJV", "B" if (first_bold and i == 0) else "", font_size)
                h = self.dry_h(cols_w[i] - 2 * pad_x, lh, str(cell_text), size=font_size,
                               style="B" if (first_bold and i == 0) else "", markdown=markdown)
                max_h = max(max_h, h + 2 * pad_y)
            row_heights.append(max_h)

        self.need(head_h + row_heights[0] + gap)
        y = self.get_y()
        y = draw_head(y)
        for ridx, row in enumerate(rows):
            rh = row_heights[ridx]
            if y + rh > self.h - self.b_margin:
                self.add_page()
                y = draw_head(self.get_y())
            if ridx % 2 == 1:
                self._row_bg(x0, y, rh)
            x = x0
            for i, cell_text in enumerate(row):
                style = "B" if (first_bold and i == 0) else ""
                self.set_font("DJV", style, font_size)
                self.set_text_color(*(INK if i == 0 else (45, 63, 82)))
                self.set_xy(x + pad_x, y + pad_y - 0.15)
                self.multi_cell(cols_w[i] - 2 * pad_x, lh, str(cell_text), align="L", markdown=markdown,
                                new_x="LEFT", new_y="TOP")
                x += cols_w[i]
            self.set_draw_color(*LINE)
            self.set_line_width(0.22)
            self.line(x0, y + rh, x0 + self.cw, y + rh)
            y += rh
        self.set_draw_color(*LINE)
        self.set_line_width(0.25)
        self.line(x0, y, x0 + self.cw, y)
        self.set_y(y + gap)
        return self

    def _row_bg(self, x, y, rh):
        self.set_fill_color(*PAPER_TINT)
        self.rect(x, y, self.cw, rh, style="F")

    def cards(self, items, cols=3, gap=3.5, body_size=9.2, tag_size=6.8, title_size=10.4, gap_after=3.2):
        x0 = self.l_margin
        w = (self.cw - gap * (cols - 1)) / cols
        inner = w - 7.0
        # bagi menjadi baris
        for start in range(0, len(items), cols):
            row = items[start:start + cols]
            info = []
            max_h = 0
            for it in row:
                body = it.get("body", "")
                tag = it.get("tag", "")
                title = it.get("title", "")
                bh = self.dry_h(inner, 4.55, body, size=body_size, markdown=True) if body else 0
                th = self.dry_h(inner, 5.0, title, size=title_size, style="B", markdown=True) if title else 0
                tagh = 4.6 if tag else 0
                content_h = tagh + (1.0 if tag else 0) + th + 0.8 + bh
                info.append((it, bh, th, tagh, content_h))
                max_h = max(max_h, content_h)
            card_h = max_h + 8.6
            self.need(card_h + gap_after + 0.5)
            y = self.get_y()
            for i, (it, bh, th, tagh, content_h) in enumerate(info):
                cxx = x0 + i * (w + gap)
                accent = it.get("accent", TEAL)
                self.rounded(cxx, y, w, card_h, fill=WHITE, border=LINE, radius=2.6, lw=0.3)
                self.rounded(cxx, y, w, 1.8, fill=accent, radius=0.8)
                yy = y + 4.4
                if it.get("tag"):
                    self.set_font("DJV", "B", tag_size)
                    self.set_text_color(*accent)
                    self.set_xy(cxx + 3.5, yy)
                    self.cell(inner, 4.2, it["tag"].upper())
                    yy += tagh + 1.0
                if it.get("title"):
                    self.set_font("DJV", "B", title_size)
                    self.set_text_color(*INK)
                    self.set_xy(cxx + 3.5, yy)
                    self.multi_cell(inner, 5.0, it["title"], align="L", markdown=True, new_x="LEFT", new_y="NEXT")
                    yy = self.get_y() + 0.8
                if it.get("body"):
                    self.set_font("DJV", "", body_size)
                    self.set_text_color(*MUTED)
                    self.set_xy(cxx + 3.5, yy)
                    self.multi_cell(inner, 4.55, it["body"], align="L", markdown=True, new_x="LEFT", new_y="NEXT")
            self.set_y(y + card_h + gap_after)
        return self

    def steps(self, items, gap=3.2):
        """items: list of dict {title, body, code?}"""
        x0 = self.l_margin
        indent = 12.2
        tw = self.cw - indent
        for idx, it in enumerate(items, start=1):
            title = it.get("title", "")
            body = it.get("body", "")
            code = it.get("code")
            title_h = self.dry_h(tw, 5.2, title, size=10.7, style="B", markdown=True) if title else 0
            body_h = self.dry_h(tw, 5.15, body, size=10.0, markdown=True) if body else 0
            code_lines_total = 0
            code_h = 0
            if code:
                lines = [code] if isinstance(code, str) else code
                wrapped = []
                for line in lines:
                    wrapped.extend(self.wrap_mono(line, tw - 6.8, 8.25))
                code_lines_total = len(wrapped)
                code_h = 3.0 + 4.0 * (1 if it.get("code_label") else 0) + len(wrapped) * 4.35 + 2.7
            content_h = title_h + (0.9 if body else 0) + body_h + (2.2 + code_h if code else 0)
            total_h = max(content_h, 8.4)
            self.need(total_h + gap + 6.0)
            y = self.get_y()
            self.disc(x0 + 3.7, y + 3.5, 3.55, fill=TEAL)
            self.text_mid(x0 + 3.7, y + 3.5, str(idx), style="B", size=10.2, rgb=WHITE)
            yy = y
            if title:
                self.set_font("DJV", "B", 10.7)
                self.set_text_color(*INK)
                self.set_xy(x0 + indent, yy)
                self.multi_cell(tw, 5.2, title, align="L", markdown=True, new_x="LMARGIN", new_y="NEXT")
                yy = self.get_y()
            if body:
                yy += 0.9
                self.set_font("DJV", "", 10.0)
                self.set_text_color(*(40, 58, 76))
                self.set_xy(x0 + indent, yy)
                self.multi_cell(tw, 5.15, body, align="L", markdown=True, new_x="LMARGIN", new_y="NEXT")
                yy = self.get_y()
            if code:
                yy += 2.2
                self.set_y(yy)
                self.code_block(code, label=it.get("code_label"), x=x0 + indent, width=tw, gap=0, size=8.25)
                yy = self.get_y()
            self.set_y(max(yy, y + 8.4) + gap)
        return self

    # ============================================================ HALAMAN
    def cover(self):
        self.cover_active = True
        self.add_page()
        W, H = self.w, self.h
        self.set_fill_color(4, 16, 28)
        self.rect(0, 0, W, H, style="F")
        # grid halus
        self.set_draw_color(10, 34, 52)
        self.set_line_width(0.18)
        for gx in range(0, 211, 14):
            self.line(gx, 0, gx, H)
        for gy in range(0, 298, 14):
            self.line(0, gy, W, gy)
        # pita cahaya atas
        self.set_fill_color(7, 38, 56)
        self.rect(0, 0, W, 44, style="F")
        # teks atas
        self.tx(17, 15, "PANDUAN PENGGUNA", style="B", size=9.5, rgb=M_CYAN)
        self.tx(W - 67, 15, "VERSI APLIKASI 1.0.0", style="B", size=8.2, rgb=M_TEXT, align="R", w=50)
        self.set_draw_color(25, 84, 108)
        self.set_line_width(0.35)
        self.line(17, 24, W - 17, 24)

        # orb pusat
        cx, cy = W / 2, 117
        for r, col, lw in [
            (48, (13, 58, 80), 0.5),
            (42, (16, 88, 118), 0.8),
            (35, (30, 140, 171), 0.6),
            (30, (18, 78, 102), 0.45),
        ]:
            self.stroke(col)
            self.set_line_width(lw)
            self.ellipse(cx - r, cy - r, 2 * r, 2 * r, style="D")
        # tanda derajat keliling
        for deg in range(0, 360, 5):
            ang = math.radians(deg)
            r1 = 44.0
            r2 = 46.4 if deg % 30 == 0 else 45.3
            self.set_draw_color(*(M_CYAN if deg % 30 == 0 else (26, 100, 124)))
            self.set_line_width(0.4 if deg % 30 == 0 else 0.22)
            self.line(cx + r1 * math.cos(ang), cy + r1 * math.sin(ang),
                      cx + r2 * math.cos(ang), cy + r2 * math.sin(ang))
        # busur aksen
        self.arc_c(cx, cy, 76, 190, 250, rgb=M_CYAN, lw=1.1)
        self.arc_c(cx, cy, 76, 10, 70, rgb=M_CYAN, lw=1.1)
        # ikon
        icon = _prep_icon()
        self.image(icon, cx - 26, cy - 26, 52, 52)

        # judul
        self.set_font("DJV", "B", 39)
        self.set_text_color(245, 251, 255)
        title = "JARVIS AI"
        self.set_xy(0, 177)
        self.cell(W, 16, title, align="C")
        self.set_font("DJV", "", 14.5)
        self.set_text_color(*M_CYAN)
        self.set_xy(0, 196.5)
        self.cell(W, 8, "Panduan Lengkap Memasang & Menjalankan", align="C")
        self.set_font("DJV", "", 10.4)
        self.set_text_color(*M_TEXT)
        self.set_xy(0, 206.5)
        self.cell(W, 6, "Asisten pribadi lokal untuk komputer dan HP Android", align="C")

        # garis pemisah dengan titik
        self.set_draw_color(25, 84, 108)
        self.set_line_width(0.3)
        self.line(40, 219, 94, 219)
        self.line(116, 219, 170, 219)
        self.disc(cx, 219, 1.1, fill=M_CYAN)

        # chip platform
        chips = ["Windows", "macOS / Linux", "Android (APK)", "Termux"]
        cw_chip = 37
        total = len(chips) * cw_chip + (len(chips) - 1) * 4
        x = (W - total) / 2
        for label in chips:
            self.rounded(x, 228, cw_chip, 8.6, fill=None, border=(32, 112, 138), radius=4.3, lw=0.35)
            self.text_mid(x + cw_chip / 2, 232.3, label, size=8.6, rgb=(214, 240, 249))
            x += cw_chip + 4

        # catatan bawah
        self.set_font("DJV", "", 9.4)
        self.set_text_color(*M_TEXT)
        self.set_xy(0, 254)
        self.cell(W, 5, "Ditulis untuk pemula total  ·  Langkah demi langkah  ·  Tanpa asumsi ilmu komputer", align="C")
        self.set_draw_color(18, 62, 84)
        self.line(17, 268, W - 17, 268)
        self.set_font("DJV", "", 8.2)
        self.set_text_color(*M_MUTED)
        self.set_xy(17, 272.5)
        self.cell(100, 4, "Desember 2026  ·  Edisi 1.0", align="L")
        self.set_xy(W - 117, 272.5)
        self.cell(100, 4, "Data tersimpan di perangkat Anda", align="R")
        self.cover_active = False

    def page_title(self, title: str, sub: str = "", record: int | None = None):
        self.add_page()
        if record is not None:
            self.chapter_pages[record] = self.page_no()
        x, y = self.l_margin, 17
        self.set_font("DJV", "B", 22.5)
        self.set_text_color(*INK)
        self.set_xy(x, y)
        self.multi_cell(self.cw, 10, title, align="L", new_x="LMARGIN", new_y="NEXT")
        yy = self.get_y() + 1.2
        if sub:
            self.set_font("DJV", "", 10.4)
            self.set_text_color(*MUTED)
            self.set_xy(x, yy)
            self.multi_cell(160, 5.3, sub, align="L", markdown=True, new_x="LMARGIN", new_y="NEXT")
            yy = self.get_y()
        self.rounded(x, yy + 2.2, 24, 1.25, fill=TEAL, radius=0.6)
        self.set_fill_color(*LINE)
        self.rect(x + 27, yy + 2.55, self.cw - 27, 0.55, style="F")
        self.set_y(yy + 9.2)
        return self

    # ============================================================ DIAGRAM
    def diagram_workflow(self):
        x0 = self.l_margin
        w = self.cw
        h = 37
        self.need(h + 5)
        y = self.get_y()
        self.rounded(x0, y, w, h, fill=PAPER_TINT, border=LINE, radius=3)
        # baris 1: web + server
        bw, bh = 67, 12.2
        legend = [
            (x0 + 5, y + 4.2, "TAMPILAN", "Browser di komputer/HP", "Yang Anda lihat & klik", TEAL),
            (x0 + 5 + w - bw - 5, y + 4.2, "DAPUR", "Folder JARVIS_AI (server)", "Otak perintah + penyimpanan data", TEAL_DARK),
        ]
        for (bx, by, tag, t1, t2, col) in legend:
            self.rounded(bx, by, bw, bh, fill=WHITE, border=col, radius=2.2, lw=0.4)
            self.tx(bx + 3, by + 1.2, tag, style="B", size=6.6, rgb=col)
            self.tx(bx + 3, by + 4.0, t1, style="B", size=8.9, rgb=INK)
            self.tx(bx + 3, by + 7.9, t2, size=7.6, rgb=MUTED)
        # panah baris 1
        ax1, ax2, ay = x0 + 5 + bw + 3, x0 + w - bw - 8, y + 10.3
        self.stroke(TEAL)
        self.set_line_width(0.55)
        self.line(ax1, ay, ax2, ay)
        self.line(ax2, ay, ax2 - 2, ay - 1.4)
        self.line(ax2, ay, ax2 - 2, ay + 1.4)
        self.line(ax2, ay, ax1, ay)
        self.line(ax1, ay, ax1 + 2, ay + 1.4)
        self.line(ax1, ay, ax1 + 2, ay - 1.4)
        self.text_mid((ax1 + ax2) / 2, ay - 2.6, "http://127.0.0.1:8787", size=6.9, rgb=TEAL_DARK)
        # baris 2: APK
        bx = x0 + 5 + w - bw - 5
        by = y + 21.2
        self.rounded(x0 + 5, by, w - 10, bh, fill=WHITE, border=(124, 92, 190), radius=2.2, lw=0.4)
        self.tx(x0 + 8, by + 1.2, "MANDIRI (APK ANDROID)", style="B", size=6.6, rgb=(96, 66, 162))
        self.tx(x0 + 8, by + 4.0, "Aplikasi JARVIS di HP", style="B", size=8.9, rgb=INK)
        self.tx(x0 + 8, by + 7.9, "Tampilan, otak perintah, dan data ikut berada di dalam HP — tidak perlu komputer.", size=7.6, rgb=MUTED)
        self.set_y(y + h + 4)

    def diagram_ai(self):
        x0 = self.l_margin
        h = 57
        self.need(h + 4)
        y = self.get_y()
        self.rounded(x0, y, self.cw, h, fill=PAPER_TINT, border=LINE, radius=3)
        # kiri: Anda
        self.rounded(x0 + 4, y + 16.5, 28, 14.5, fill=WHITE, border=LINE, radius=2.4)
        self.text_mid(x0 + 18, y + 21.7, "Anda", style="B", size=9.4, rgb=INK)
        self.text_mid(x0 + 18, y + 27.0, "ketik / bicara", size=7.0, rgb=MUTED)
        # panah Anda -> JARVIS
        ay = y + 23.75
        self.set_draw_color(*TEAL)
        self.set_line_width(0.55)
        self.line(x0 + 33, ay, x0 + 42, ay)
        self.line(x0 + 42, ay, x0 + 39.8, ay - 1.4)
        self.line(x0 + 42, ay, x0 + 39.8, ay + 1.4)
        # tengah: JARVIS
        self.rounded(x0 + 42.8, y + 12.5, 34, 22.5, fill=NAVY, radius=2.6)
        self.text_mid(x0 + 59.8, y + 20.2, "JARVIS", style="B", size=10.8, rgb=M_WHITE)
        self.text_mid(x0 + 59.8, y + 25.5, "router + pemilih AI", size=6.9, rgb=M_CYAN)
        self.text_mid(x0 + 59.8, y + 29.6, "memilih cara menjawab", size=6.2, rgb=M_TEXT)
        # tiga cabang kanan
        outs = [
            ("1", "Router lokal", "selalu aktif · tanpa internet",
             "Salam, jam, hitung, pengingat, catatan, rumah, sistem", TEAL, GREEN_BG),
            ("2", "Ollama (lokal)", "jika terpasang & menyala",
             "Pertanyaan bebas, menulis, menjelaskan", (94, 64, 164), (240, 234, 252)),
            ("3", "API online", "jika diisi & ada internet",
             "Pertanyaan bebas lewat layanan berbayar", AMBER, AMBER_BG),
        ]
        ox = x0 + 83
        ow = self.cw - 83 - 4
        bh = 13.0
        gap_b = 2.6
        top = y + 3.6
        for i, (no, name, sub, desc, col, bg) in enumerate(outs):
            by = top + i * (bh + gap_b)
            self.rounded(ox, by, ow, bh, fill=bg, border=None, radius=2.2)
            self.disc(ox + 5.4, by + bh / 2, 2.7, fill=col)
            self.text_mid(ox + 5.4, by + bh / 2, no, style="B", size=7.8, rgb=WHITE)
            name_col = INK if bg != (240, 234, 252) else (64, 42, 110)
            self.tx(ox + 10.2, by + 1.75, name, style="B", size=8.6, rgb=name_col)
            self.tx(ox + 10.2 + self.get_string_width(name) + 2.2, by + 2.35, sub, size=6.3, rgb=(72, 90, 108))
            self.tx(ox + 10.2, by + 7.25, desc, size=6.7, rgb=(48, 66, 84))
            # konektor dari JARVIS
            self.set_draw_color(150, 170, 185)
            self.set_line_width(0.35)
            midy = by + bh / 2
            self.line(x0 + 76.8, ay, x0 + 79.5, ay)
            self.line(x0 + 79.5, ay, x0 + 79.5, midy)
            self.line(x0 + 79.5, midy, ox, midy)
        # catatan fallback
        self.tx(x0 + 4, y + h - 6.8,
                "Urutan mode Otomatis: 2 → 3 → 1. Bila model AI gagal atau tidak tersedia, JARVIS kembali ke router lokal.",
                size=6.9, rgb=MUTED)
        self.set_y(y + h + 4)

    def diagram_screen(self):
        x0 = self.l_margin
        w = self.cw
        top = 8.5
        h = 112
        self.need(h + 3)
        y = self.get_y()
        # bingkai browser
        self.rounded(x0, y, w, h, fill=M_DARK, border=LINE, radius=3, lw=0.35)
        # bilah browser
        self.rounded(x0, y, w, top, fill=(226, 234, 241), radius=3)
        self.rect(x0, y + top - 3, w, 3, style="F")
        for i, c in enumerate([(224, 92, 80), (236, 178, 64), (88, 182, 104)]):
            self.disc(x0 + 5 + i * 4.2, y + 4.25, 1.25, fill=c)
        self.rounded(x0 + 21, y + 2.1, 92, 4.4, fill=WHITE, border=(206, 217, 226), radius=2.2, lw=0.2)
        self.tx(x0 + 25, y + 2.65, "http://127.0.0.1:8787/", size=6.2, rgb=(70, 90, 108))
        # isi gelap
        ix, iy = x0 + 2.2, y + top + 2.2
        iw, ih = w - 4.4, h - top - 4.4
        # topbar aplikasi
        tb = 7.2
        self.rounded(ix, iy, iw, tb, fill=M_PANEL2, radius=1.6)
        self.disc(ix + 4.2, iy + tb / 2, 1.7, border=M_CYAN, lw=0.4)
        self.tx(ix + 7.8, iy + 1.6, "JARVIS", style="B", size=6.8, rgb=WHITE)
        self.tx(ix + 20.2, iy + 2.0, "Just A Rather Very Intelligent System", size=4.6, rgb=M_MUTED)
        # pill-pill
        pill_y = iy + 1.9
        self.rounded(ix + iw - 79, pill_y, 15.5, 3.5, fill=(8, 48, 60), radius=1.7)
        self.disc(ix + iw - 76, pill_y + 1.75, 0.65, fill=M_CYAN)
        self.tx(ix + iw - 74.3, pill_y + 0.72, "LOKAL", size=5.0, rgb=M_CYAN)
        self.rounded(ix + iw - 61.5, pill_y, 21, 3.5, fill=(8, 48, 60), radius=1.7)
        self.disc(ix + iw - 58.5, pill_y + 1.75, 0.65, fill=(94, 224, 154))
        self.tx(ix + iw - 56.8, pill_y + 0.72, "SERVER LOKAL", size=4.8, rgb=(140, 235, 184))
        self.rounded(ix + iw - 38.5, pill_y, 13, 3.5, fill=(8, 48, 60), radius=1.7)
        self.tx(ix + iw - 36.5, pill_y + 0.72, "BAT 82%", size=4.7, rgb=M_TEXT)
        self.tx(ix + iw - 29.5, pill_y - 0.2, "14:32:08", style="B", size=6.4, rgb=WHITE, align="R", w=14.0)
        self.disc(ix + iw - 5.0, iy + tb / 2, 2.1, border=M_LINE, lw=0.35)
        self.tx(ix + iw - 6.1, iy + 2.3, "⚙", size=5.4, rgb=M_TEXT)

        cy0 = iy + tb + 2.0
        avail_h = ih - tb - 2.0
        lw_col, rw_col, gapc = 37.5, 49.5, 2.2
        cw_col = iw - lw_col - rw_col - 2 * gapc
        lx = ix
        cxp = ix + lw_col + gapc
        rx = cxp + cw_col + gapc

        def card(x, y, w, h, title=None, tag=None):
            self.rounded(x, y, w, h, fill=M_PANEL, border=M_LINE, radius=1.8, lw=0.22)
            if title:
                self.tx(x + 2.0, y + 1.25, title, style="B", size=5.0, rgb=(224, 242, 249))
            if tag:
                tw = self.get_string_width(tag) + 2.0
                self.rounded(x + w - tw - 1.5, y + 1.0, tw, 2.8, fill=(16, 46, 64), radius=1.2)
                self.tx(x + w - tw - 0.5, y + 1.35, tag, size=3.9, rgb=M_CYAN)

        # ---- kolom kiri
        y0 = cy0
        card(lx, y0, lw_col, 21.5, "Status Sistem", "server")
        for i, (lab, val, frac) in enumerate([("CPU", "23%", 0.23), ("RAM", "61%", 0.61), ("DISK", "48%", 0.48)]):
            by = y0 + 6.6 + i * 4.1
            self.tx(lx + 2.0, by, lab, size=4.7, rgb=M_MUTED)
            self.rounded(lx + 9.5, by + 0.55, lw_col - 24.0, 1.45, fill=(20, 45, 64), radius=0.7)
            self.rounded(lx + 9.5, by + 0.55, (lw_col - 24.0) * frac, 1.45, fill=M_CYAN, radius=0.7)
            self.tx(lx + lw_col - 12.0, by, val, style="B", size=4.7, rgb=M_TEXT, align="R", w=10)
        y0 += 23.5
        card(lx, y0, lw_col, 12.5, "Cuaca", "Jakarta")
        self.tx(lx + 2.2, y0 + 6.2, "29°C", style="B", size=8.2, rgb=WHITE)
        self.tx(lx + 15.0, y0 + 7.1, "Cerah berawan", size=4.6, rgb=M_MUTED)
        y0 += 14.5
        card(lx, y0, lw_col, 24.5, "Perangkat Rumah", "demo")
        devs = [("Lampu Ruang Tamu", "NYALA", True), ("Lampu Kamar", "MATI", False), ("Kipas Angin", "NYALA", True), ("AC Kamar", "22°C", True)]
        for i, (nm, st, on) in enumerate(devs):
            by = y0 + 6.3 + i * 4.35
            self.tx(lx + 2.0, by, nm, size=4.65, rgb=M_TEXT)
            self.rounded(lx + lw_col - 8.3, by - 0.15, 5.4, 2.7, fill=(16, 86, 102) if on else (22, 42, 58), radius=1.35)
            self.disc(lx + lw_col - (3.9 if on else 6.6), by + 1.2, 0.85, fill=M_CYAN if on else M_MUTED)
        y0 += 26.5
        card(lx, y0, lw_col, 13.5, "Pengingat", "2")
        self.tx(lx + 2.0, y0 + 6.3, "07:00  minum obat", size=4.65, rgb=M_TEXT)
        self.tx(lx + 2.0, y0 + 9.7, "15:30  rapat", size=4.65, rgb=M_MUTED)
        y0 += 15.5
        card(lx, y0, lw_col, max(8, cy0 + avail_h - y0), "Catatan & Memori", "3")
        self.tx(lx + 2.0, y0 + 6.1, "• beli susu", size=4.65, rgb=M_TEXT)
        self.tx(lx + 2.0, y0 + 8.8, "• suka kopi tubruk", size=4.65, rgb=M_MUTED)

        # ---- kolom tengah: orb + vision
        orb_h = 49.5
        self.rounded(cxp, cy0, cw_col, orb_h, fill=(6, 20, 34), border=M_LINE, radius=1.8, lw=0.22)
        ocx, ocy = cxp + cw_col / 2, cy0 + orb_h / 2 - 2.5
        for rr, col, lw_ in [(16.5, (20, 86, 108), 0.35), (12.8, (32, 144, 172), 0.55), (9.5, (20, 90, 114), 0.3)]:
            self.stroke(col)
            self.set_line_width(lw_)
            self.ellipse(ocx - rr, ocy - rr, 2 * rr, 2 * rr, style="D")
        self.arc_c(ocx, ocy, 26.6, 200, 260, rgb=M_CYAN, lw=0.7)
        self.arc_c(ocx, ocy, 26.6, 20, 80, rgb=M_CYAN, lw=0.7)
        self.text_mid(ocx, ocy - 1.7, "JARVIS", style="B", size=8.0, rgb=WHITE)
        self.text_mid(ocx, ocy + 2.9, "SIAP", size=4.7, rgb=M_CYAN)
        # tombol orb mic + mata
        self.disc(cxp + cw_col / 2 - 7.0, cy0 + orb_h - 7.0, 3.6, fill=(10, 62, 82), border=M_CYAN, lw=0.35)
        self.tx(cxp + cw_col / 2 - 8.7, cy0 + orb_h - 8.6, "🎙", size=5.5, rgb=WHITE) if False else self.mic_glyph(cxp + cw_col / 2 - 7.0, cy0 + orb_h - 7.0, 1.6, M_TEXT)
        self.disc(cxp + cw_col / 2 + 7.0, cy0 + orb_h - 7.0, 3.6, fill=(10, 62, 82), border=M_CYAN, lw=0.35)
        self.eye_glyph(cxp + cw_col / 2 + 7.0, cy0 + orb_h - 7.0, M_TEXT)
        self.tx(cxp + 2.0, cy0 + 1.6, "MARK VII · LOCAL CORE", size=4.2, rgb=M_MUTED)

        vy = cy0 + orb_h + 2.0
        vh = avail_h - orb_h - 2.0
        self.rounded(cxp, vy, cw_col, vh, fill=M_PANEL, border=M_LINE, radius=1.8, lw=0.22)
        self.tx(cxp + 2.0, vy + 1.35, "Computer Vision", style="B", size=5.3, rgb=(224, 242, 249))
        # tombol kecil
        bx = cxp + cw_col - 44.5
        for lab, bgc in [("Aktifkan", (12, 104, 128)), ("Matikan", (21, 45, 64)), ("Snapshot", (21, 45, 64)), ("Analisis", (8, 82, 102))]:
            bw_ = 9.6 if lab != "Snapshot" else 11.2
            self.rounded(bx, vy + 0.8, bw_, 3.2, fill=bgc, radius=1.2)
            self.text_mid(bx + bw_ / 2, vy + 2.4, lab, size=3.4, rgb=WHITE if lab in ("Aktifkan", "Analisis") else M_TEXT)
            bx += bw_ + 1.2
        # bingkai kamera
        vx, vyy = cxp + 2.0, vy + 5.7
        vw_, vhh = cw_col - 4.0, vh - 9.2
        self.rounded(vx, vyy, vw_, vhh, fill=(3, 10, 18), border=(24, 66, 88), radius=1.3, lw=0.25)
        # sudut bidik
        ccol = M_CYAN
        for (ddx, ddy, sx, sy) in [(4, 4, 1, 1), (vw_ - 4, 4, -1, 1), (4, vhh - 4, 1, -1), (vw_ - 4, vhh - 4, -1, -1)]:
            self.stroke(ccol)
            self.set_line_width(0.45)
            self.line(vx + ddx, vyy + ddy, vx + ddx + sx * 4.5, vyy + ddy)
            self.line(vx + ddx, vyy + ddy, vx + ddx, vyy + ddy + sy * 4.5)
        self.rounded(vx + vw_ / 2 - 5, vyy + vhh - 4.0, 10, 2.5, fill=(8, 30, 44), radius=1.1)
        self.tx(vx + vw_ / 2 - 3.5, vyy + vhh - 3.9, "STANDBY", size=3.7, rgb=M_CYAN)
        self.tx(vx + 1.8, vyy + 1.2, "640×480  ·  30 FPS", size=3.7, rgb=M_MUTED)
        # teks ringkas bawah kamera
        self.tx(vx, vyy + vhh + 1.1, "Belum ada analisis. Aktifkan kamera lalu tekan Analisis.", size=3.9, rgb=M_MUTED)

        # ---- kolom kanan: chat
        self.rounded(rx, cy0, rw_col, avail_h, fill=M_PANEL, border=M_LINE, radius=1.8, lw=0.22)
        self.tx(rx + 2.2, cy0 + 1.5, "JARVIS CHAT", style="B", size=5.6, rgb=(224, 242, 249))
        self.tx(rx + 2.2, cy0 + 4.25, "Lokal · Hybrid AI", size=3.8, rgb=M_MUTED)
        self.rounded(rx + 2.0, cy0 + 7.2, rw_col - 16.5, 6.0, fill=(18, 44, 64), radius=1.8)
        self.tx(rx + 3.6, cy0 + 8.5, "Halo JARVIS, nyalakan lampu ruang tamu.", size=4.3, rgb=M_TEXT)
        self.rounded(rx + 9.5, cy0 + 14.6, rw_col - 11.5, 7.2, fill=(8, 62, 82), radius=1.8)
        self.tx(rx + 11.2, cy0 + 15.7, "Baik, Lampu Ruang Tamu sudah menyala.", size=4.3, rgb=(228, 248, 255))
        self.tx(rx + 11.2, cy0 + 18.3, "Ada lagi yang bisa saya bantu?", size=4.0, rgb=(156, 216, 234))
        self.rounded(rx + 2.0, cy0 + 24.0, rw_col - 16.5, 6.2, fill=(18, 44, 64), radius=1.8)
        self.tx(rx + 3.6, cy0 + 25.3, "Ingatkan saya 10 menit lagi minum obat", size=4.3, rgb=M_TEXT)
        self.rounded(rx + 9.5, cy0 + 31.8, rw_col - 11.5, 6.0, fill=(8, 62, 82), radius=1.8)
        self.tx(rx + 11.2, cy0 + 33.0, "Siap, pengingat dibuat untuk 10 menit lagi.", size=4.2, rgb=(228, 248, 255))
        # area kosong + chip cepat
        chip_y = cy0 + avail_h - 19.6
        self.tx(rx + 2.2, chip_y - 1.2, "Coba juga:", size=3.8, rgb=M_MUTED)
        chip_w = (rw_col - 5.4) / 2
        for i, lab in enumerate(["Kemampuan", "Pengingat", "Semua lampu", "Status rumah"]):
            cxx = rx + 2.0 + (i % 2) * (chip_w + 1.4)
            cyy = chip_y + (i // 2) * 4.6
            self.rounded(cxx, cyy, chip_w, 3.7, fill=(16, 40, 58), border=(28, 68, 90), radius=1.5, lw=0.2)
            self.tx(cxx + 1.8, cyy + 0.75, lab, size=3.8, rgb=M_TEXT)
        # input bar
        inp_y = cy0 + avail_h - 11.0
        self.rounded(rx + 2.0, inp_y, rw_col - 4.0, 6.4, fill=(5, 17, 30), border=M_LINE, radius=1.8, lw=0.25)
        self.tx(rx + 4.0, inp_y + 1.85, "Ketik perintah atau pertanyaan…", size=4.3, rgb=M_MUTED)
        self.disc(rx + 7.2, inp_y + 3.2, 2.2, fill=(16, 50, 68))
        self.mic_glyph(rx + 7.2, inp_y + 3.2, 1.1, M_CYAN)
        self.disc(rx + rw_col - 6.4, inp_y + 3.2, 2.4, fill=(10, 104, 128))
        self.tx(rx + rw_col - 7.8, inp_y + 2.1, "➤", size=4.4, rgb=WHITE) if False else self.send_glyph(rx + rw_col - 6.4, inp_y + 3.2, M_WHITE)
        # switch suara & mode bangun
        self.rounded(rx + 2.0, inp_y + 7.6, 5.2, 2.6, fill=(10, 88, 108), radius=1.3)
        self.disc(rx + 5.8, inp_y + 8.9, 0.8, fill=M_CYAN)
        self.tx(rx + 8.2, inp_y + 7.8, "Suara", size=3.9, rgb=M_TEXT)
        self.rounded(rx + 17.0, inp_y + 7.6, 5.2, 2.6, fill=(22, 46, 64), radius=1.3)
        self.disc(rx + 18.4, inp_y + 8.9, 0.8, fill=M_MUTED)
        self.tx(rx + 23.2, inp_y + 7.8, "Mode bangun", size=3.9, rgb=M_MUTED)

        # nomor penanda pada mockup
        markers = [
            (ix + iw - 11.2, iy + tb / 2, 5),
            (lx + lw_col - 14.2, cy0 + 2.4, 1),
            (ocx + 17.5, ocy - 13.0, 2),
            (rx + rw_col - 2.2, cy0 + 2.2, 3),
            (cxp + cw_col - 50.0, vy + 2.6, 4),
        ]
        for mx, my, no in markers:
            self.disc(mx, my, 2.7, fill=(255, 196, 64), border=M_DARK, lw=0.4)
            self.text_mid(mx, my, str(no), style="B", size=5.2, rgb=(24, 30, 38))
        self.set_y(y + h + 4.2)

    # ---- ikon vektor kecil untuk mockup
    def mic_glyph(self, cx, cy, s, rgb):
        self.set_fill_color(*rgb)
        self.rounded(cx - s * 0.45, cy - s * 1.25, s * 0.9, s * 1.55, fill=rgb, radius=s * 0.45)
        self.arc_c(cx, cy + s * 0.25, s * 1.9, 15, 165, rgb=rgb, lw=0.28)
        self.line(cx, cy + s * 0.95, cx, cy + s * 1.45)
        self.line(cx - s * 0.55, cy + s * 1.45, cx + s * 0.55, cy + s * 1.45)

    def eye_glyph(self, cx, cy, rgb):
        self.arc_c(cx, cy, 4.2, 200, 340, rgb=rgb, lw=0.3)
        self.arc_c(cx, cy, 4.2, 20, 160, rgb=rgb, lw=0.3)
        self.disc(cx, cy, 1.0, fill=rgb)

    def send_glyph(self, cx, cy, rgb):
        self.set_draw_color(*rgb)
        self.set_line_width(0.34)
        self.line(cx - 1.4, cy + 1.1, cx + 1.5, cy)
        self.line(cx - 1.4, cy - 1.1, cx + 1.5, cy)
        self.line(cx - 1.4, cy + 1.1, cx - 0.55, cy)
        self.line(cx - 1.4, cy - 1.1, cx - 0.55, cy)

    def dock_strip(self):
        """Ilustrasi bilah navigasi bawah pada HP."""
        x0 = self.l_margin
        w = self.cw
        self.need(26)
        y = self.get_y()
        self.rounded(x0, y, w, 19, fill=M_DARK, border=M_LINE, radius=3)
        labels = [
            ("HUD", "pad"),
            ("Vision", "eye"),
            ("Chat", "bubble"),
            ("Rumah", "home"),
            ("Setelan", "gear"),
        ]
        colw = w / len(labels)
        for i, (lab, kind) in enumerate(labels):
            cx = x0 + colw * (i + 0.5)
            active = i == 0
            self.disc(cx, y + 6.0, 2.5, fill=(10, 70, 90) if active else (20, 42, 58))
            self.dock_glyph(kind, cx, y + 6.0, M_CYAN if active else M_MUTED)
            self.text_mid(cx, y + 12.4, lab, size=6.4, rgb=M_CYAN if active else M_TEXT, style="B" if active else "")
            if i > 0:
                self.stroke((24, 52, 72))
                self.set_line_width(0.2)
                self.line(x0 + colw * i, y + 4.5, x0 + colw * i, y + 14.5)
        self.set_y(y + 23)
        return self

    def dock_glyph(self, kind, cx, cy, rgb):
        self.set_draw_color(*rgb)
        self.set_fill_color(*rgb)
        self.set_line_width(0.38)
        if kind == "pad":
            self.disc(cx, cy, 1.45, border=rgb, lw=0.38)
            self.disc(cx, cy, 0.5, fill=rgb)
        elif kind == "eye":
            self.arc_c(cx, cy, 3.4, 200, 340, rgb=rgb, lw=0.38)
            self.arc_c(cx, cy, 3.4, 20, 160, rgb=rgb, lw=0.38)
            self.disc(cx, cy, 0.7, fill=rgb)
        elif kind == "bubble":
            self.rounded(cx - 1.7, cy - 1.25, 3.4, 2.3, fill=None, border=rgb, radius=0.6, lw=0.35)
            self.line(cx - 0.9, cy + 1.05, cx - 1.35, cy + 1.65)
        elif kind == "home":
            self.line(cx - 1.7, cy, cx, cy - 1.5)
            self.line(cx, cy - 1.5, cx + 1.7, cy)
            self.line(cx - 1.2, cy - 0.1, cx - 1.2, cy + 1.5)
            self.line(cx - 1.2, cy + 1.5, cx + 1.2, cy + 1.5)
            self.line(cx + 1.2, cy + 1.5, cx + 1.2, cy - 0.1)
        elif kind == "gear":
            self.disc(cx, cy, 1.0, border=rgb, lw=0.38)
            for a in range(0, 360, 45):
                ang = math.radians(a)
                self.line(cx + 1.05 * math.cos(ang), cy + 1.05 * math.sin(ang),
                          cx + 1.65 * math.cos(ang), cy + 1.65 * math.sin(ang))



    # ============================================================ DAFTAR ISI
    def toc(self, entries):
        self.page_title(
            "Daftar Isi",
            "Anda tidak perlu membaca semuanya sekaligus. Pilih satu jalur utama sesuai perangkat, "
            "lalu kembali ke bab lain saat membutuhkannya.",
        )
        y = self.get_y()
        x0 = self.l_margin
        for num, title, desc in entries:
            if num == 0:
                badge = "L"
            else:
                badge = str(num)
            page_no = self.toc_pages.get(num)
            self.disc(x0 + 3.7, y + 3.4, 3.55, fill=TEAL if page_no else PALE)
            self.text_mid(x0 + 3.7, y + 3.4, badge, style="B", size=9.8,
                          rgb=WHITE if page_no else TEAL_DARK)
            self.set_font("DJV", "B", 11.0)
            self.set_text_color(*INK)
            self.set_xy(x0 + 11.0, y + 0.15)
            self.cell(self.cw - 34, 5.2, title)
            # deskripsi
            self.set_font("DJV", "", 8.9)
            self.set_text_color(*MUTED)
            self.set_xy(x0 + 11.0, y + 5.55)
            self.multi_cell(self.cw - 34, 4.5, desc, align="L", new_x="LMARGIN", new_y="NEXT")
            # nomor halaman
            self.rounded(x0 + self.cw - 17, y + 0.2, 17, 7.0,
                         fill=TEAL_LIGHT if page_no else PAPER_TINT, radius=2.2)
            self.text_mid(x0 + self.cw - 8.5, y + 3.7, str(page_no) if page_no else "—",
                          style="B", size=10.2, rgb=TEAL_DARK if page_no else SOFT)
            y += 12.6
        self.set_y(y + 3.0)
        self.cards(
            [
                {"tag": "Langkah 1", "title": "Pilih jalur", "accent": TEAL,
                 "body": "Cocokkan perangkat Anda dengan tabel di Bab 1, lalu buka bab yang sesuai."},
                {"tag": "Langkah 2", "title": "Ikuti urutannya", "accent": (94, 64, 164),
                 "body": "Kerjakan langkah bernomor dari atas ke bawah. Jangan lewati bagian **PENTING**."},
                {"tag": "Langkah 3", "title": "Coba & cadangkan", "accent": GREEN,
                 "body": "Buka aplikasi, coba beberapa perintah di Bab 8, lalu buat cadangan pertama Anda."},
            ],
            cols=3,
            gap_after=3.2,
        )
        self.callout(
            "note",
            "Tiga aturan aman",
            "1) Jangan menutup jendela hitam/server selama JARVIS dipakai.   "
            "2) Berikan izin kamera & mikrofon hanya saat Anda memerlukannya.   "
            "3) Jangan membuka alamat server JARVIS ke internet publik — aplikasi ini tidak memakai kata sandi.",
        )

    # ============================================================ BAB 1
    def chapter1(self):
        self.h1(
            1,
            "Kenalan dengan JARVIS",
            "Sebelum memasang, mari pahami dulu apa yang Anda miliki dan jalur mana yang paling cocok. "
            "Tidak perlu latar belakang komputer — semua istilah akan dijelaskan dengan bahasa sehari-hari.",
        )
        self.h2("1.1 Apa itu JARVIS AI?")
        self.para(
            "JARVIS AI adalah **asisten pribadi digital** yang bisa diajak ngobrol lewat tulisan maupun suara, "
            "melihat lewat kamera, mengingatkan jadwal, mencatat hal penting, dan mengendalikan perangkat rumah. "
            "Semua datanya tersimpan di perangkat Anda sendiri, bukan di akun internet."
        )
        self.para(
            "Agar mudah dibayangkan, JARVIS terdiri dari dua bagian. **Tampilan** adalah layar yang Anda lihat dan klik "
            "di browser atau di HP. **Server** adalah “dapur” kecil di dalam folder aplikasi yang mengolah perintah dan "
            "menyimpan data. Saat Anda menekan tombol di tampilan, tampilan bertanya ke dapur, lalu hasilnya muncul kembali di layar."
        )
        self.diagram_workflow()
        self.callout(
            "tips",
            "Bedanya versi web dan APK",
            "Versi web (Bab 3, 4, dan 6) memakai browser sebagai tampilan dan folder JARVIS_AI sebagai dapurnya. "
            "Versi **APK Android** (Bab 5) sudah membawa tampilan sekaligus dapurnya di dalam HP, sehingga bisa dipakai tanpa komputer.",
        )
        self.h2("1.2 Apa saja yang bisa dilakukan JARVIS?")
        self.cards(
            [
                {"title": "Ngobrol & menghitung", "body": "Sapa, tanya jam dan tanggal, hitung matematika, dan minta bantuan singkat."},
                {"title": "Suara dua arah", "body": "Dengar lewat mikrofon, menjawab dengan suara, dan mode bangun “Jarvis, …”."},
                {"title": "Kamera & Vision", "body": "Nyalakan kamera, ambil snapshot, analisis kecerahan, warna, ketajaman, dan gerakan."},
                {"title": "Pengingat & catatan", "body": "Buat pengingat, simpan daftar belanja, dan simpan fakta tentang Anda sebagai memori."},
                {"title": "Rumah pintar", "body": "Kendalikan perangkat demo di aplikasi; hubungkan Home Assistant untuk perangkat nyata."},
                {"title": "Cuaca & sistem", "body": "Lihat cuaca kota Anda dan pantau CPU, RAM, penyimpanan, serta baterai perangkat."},
            ],
            cols=3,
        )
        self.h2("1.3 Apa yang wajib dan apa yang opsional?")
        self.table(
            ["Kebutuhan", "Wajib atau opsional?", "Penjelasan singkat"],
            [
                ["Folder JARVIS_AI atau APK", "**Wajib**", "Berkas aplikasinya. Untuk pengguna APK, cukup satu berkas aplikasi.apk."],
                ["Python 3.10+", "**Wajib untuk versi web**", "Tidak perlu untuk pengguna APK. Di Bab 3 dan 4 dijelaskan cara memasangnya."],
                ["Internet", "**Opsional**", "Perintah dasar jalan tanpa internet. Cuaca, pengenalan suara browser, dan API online membutuhkannya."],
                ["Ollama (AI lokal)", "**Opsional**", "Menjawab pertanyaan bebas seperti “jelaskan fotosintesis” tanpa mengirim data ke luar."],
                ["API online (OpenAI-compatible)", "**Opsional**", "Alternatif Ollama, butuh koneksi internet dan biasanya berbayar."],
                ["Home Assistant", "**Opsional**", "Hanya jika Anda punya perangkat rumah pintar yang ingin dikendalikan sungguhan."],
            ],
            widths=[0.27, 0.21, 0.52],
        )
        self.callout(
            "important",
            "Jangan khawatir kalau belum punya Ollama atau API key",
            "Tanpa keduanya, JARVIS tetap bisa menyapa, menghitung, mengatur pengingat, mencatat, memeriksa sistem, "
            "mengendalikan perangkat demo, membuka kamera, dan menjawab perintah lokal lain. Pertanyaan bebas di luar perintah lokal "
            "baru membutuhkan Ollama atau API online (Bab 7).",
        )

    # ============================================================ BAB 1 lanjut
    def chapter1b(self):
        self.h2("1.4 Pilih jalur pemasangan Anda")
        self.para(
            "Pilih **satu** jalur utama di bawah ini, lalu ikuti babnya dari awal sampai akhir. "
            "Kolom waktu hanyalah perkiraan untuk orang yang baru pertama kali melakukannya.",
        )
        self.table(
            ["Kondisi Anda", "Buka bab", "Perkiraan waktu", "Yang perlu disiapkan"],
            [
                ["Punya komputer **Windows**", "Bab 3", "± 10 menit", "Komputer, browser Chrome/Edge, Python (sekali pasang)"],
                ["Punya komputer **macOS atau Linux**", "Bab 4", "± 10 menit", "Komputer, aplikasi Terminal, Python 3.10+"],
                ["Punya **HP Android**, ingin aplikasi mandiri tanpa komputer", "Bab 5 (APK)", "± 3 menit", "Berkas installer/android/aplikasi.apk, Android 6.0+"],
                ["Punya **HP Android**, ingin server berjalan di HP", "Bab 6 (Termux)", "± 15 menit", "Aplikasi Termux dari F-Droid, internet untuk memasang paket"],
                ["Ingin fitur AI tambahan", "Bab 7 (opsional)", "± 15 menit", "Ollama atau API online; lakukan setelah jalur utama berhasil"],
            ],
            widths=[0.35, 0.15, 0.15, 0.35],
        )
        self.callout(
            "tips",
            "Bingung memilih?",
            "Kalau Anda punya komputer Windows, pilih **Bab 3** karena paling sedikit mengetik. "
            "Kalau ingin JARVIS dibawa di HP tanpa komputer, pilih **Bab 5 (APK)**. "
            "Bab 6 (Termux) dan Bab 7 (AI tambahan) sifatnya opsional dan bisa dicoba belakangan.",
        )
        self.h2("1.5 Kata-kata yang akan sering Anda lihat")
        self.table(
            ["Istilah", "Artinya dalam bahasa sehari-hari"],
            [
                ["**Browser**", "Aplikasi untuk membuka internet, misalnya Chrome, Edge, atau Safari."],
                ["**Server**", "Program “dapur” milik JARVIS yang berjalan di komputer. Selama dipakai, jendela hitamnya harus tetap terbuka."],
                ["**Terminal / Command Prompt**", "Jendela hitam tempat mengetik perintah singkat, lalu menekan Enter untuk menjalankannya."],
                ["**127.0.0.1 atau localhost**", "Alamat “rumah sendiri” di dalam komputer Anda. Artinya, Anda terhubung ke aplikasi di perangkat yang sama."],
                ["**Port 8787**", "Nomor “pintu” tempat JARVIS mendengarkan. Biasanya ditulis di belakang alamat, misalnya http://127.0.0.1:8787/."],
                ["**Folder**", "Map atau direktori tempat berkas dikelompokkan. Folder aplikasi ini bernama JARVIS_AI."],
                ["**APK**", "Berkas pemasang aplikasi untuk HP Android, seperti installer aplikasi di Play Store tetapi dipasang manual."],
                ["**Ollama**", "Program AI lokal opsional yang membuat JARVIS bisa menjawab pertanyaan bebas tanpa internet."],
            ],
            widths=[0.27, 0.73],
            first_bold=False,
        )

    # ============================================================ BAB 2
    def chapter2(self):
        self.h1(
            2,
            "Menyiapkan Berkas Aplikasi",
            "Semua cara pemasangan berangkat dari folder JARVIS_AI yang sama. Luangkan dua menit untuk memastikan "
            "berkasnya sudah lengkap dan berada di tempat yang mudah Anda temukan.",
        )
        self.h2("2.1 Jika berkas masih berupa ZIP")
        self.para(
            "Bila Anda menerima berkas dalam bentuk arsip **ZIP** (misalnya JARVIS_AI.zip), langkah pertama adalah "
            "**mengekstrak** atau membukanya menjadi folder biasa. Jangan menjalankan aplikasi langsung dari dalam ZIP, "
            "karena program tidak bisa membaca berkas di dalamnya dengan benar."
        )
        self.bullets(
            [
                "**Windows:** klik kanan berkas ZIP → pilih **Extract All…** → pilih lokasi yang mudah, misalnya C:\\ → klik **Extract**.",
                "**macOS:** klik dua kali berkas ZIP. Folder hasil ekstrak akan muncul di sebelah berkas ZIP tersebut.",
                "**Linux:** klik kanan berkas ZIP → pilih **Extract Here** atau **Extract to JARVIS_AI/**.",
                "**Android:** buka aplikasi Files → ketuk berkas ZIP → pilih **Extract**. Letakkan di folder Download agar mudah ditemukan.",
            ]
        )
        self.callout(
            "important",
            "Pastikan yang diekstrak adalah foldernya",
            "Setelah ekstrak, Anda harus melihat folder bernama **JARVIS_AI** yang berisi berkas seperti run.sh, run.bat, server.py, "
            "dan folder app. Kalau di dalamnya masih ada ZIP lagi, ekstrak sekali lagi sampai muncul berkas-berkas tersebut.",
        )
        self.h2("2.2 Letakkan di lokasi yang mudah diingat")
        self.para(
            "Anda bebas menyimpan folder di mana saja. Lokasi yang disarankan agar mudah ditemukan dan diketik:"
        )
        self.table(
            ["Perangkat", "Contoh lokasi yang disarankan", "Cara menemukannya lagi"],
            [
                ["Windows", "C:\\JARVIS_AI atau Documents\\JARVIS_AI", "Buka File Explorer (ikon folder kuning), lalu klik lokasi tersebut."],
                ["macOS / Linux", "Folder Home Anda, misalnya ~/JARVIS_AI", "Buka Finder (macOS) atau Files (Linux) → Home."],
                ["Android (APK)", "Folder Download di HP", "Cukup ingat letak berkas aplikasi.apk yang Anda salin."],
                ["Android (Termux)", "/sdcard/Download/JARVIS_AI", "Akan dipandu lagi di Bab 6."],
            ],
            widths=[0.20, 0.39, 0.41],
            font_size=8.8,
            lh=4.35,
        )
        self.h2("2.3 Isi folder — mana yang penting?")
        self.para("Tidak semua berkas perlu Anda buka. Berikut yang paling sering dipakai:")
        self.code_block(
            [
                "JARVIS_AI/",
                "├── run.bat              # peluncur untuk Windows",
                "├── run.sh               # peluncur untuk macOS / Linux / Termux",
                "├── install-termux.sh    # pemasang paket untuk Termux",
                "├── server.py            # program utama server JARVIS",
                "├── app/                 # tampilan web (HTML, CSS, gambar)",
                "├── jarvis/              # otak program: perintah, AI, pengingat, dll.",
                "├── installer/android/",
                "│   └── aplikasi.apk     # aplikasi Android siap pasang",
                "├── tools/               # CLI opsional untuk pengguna Node.js",
                "└── data/                # data Anda (dibuat otomatis saat pertama jalan)",
            ],
            label="Struktur folder JARVIS_AI",
            size=8.05,
        )
        self.callout(
            "tips",
            "Untuk pengguna APK Android",
            "Anda **tidak perlu menyalin seluruh folder** ke HP. Cukup salin satu berkas: "
            "**installer/android/aplikasi.apk**. Ukurannya sekitar 0,5 MB. Sisanya sudah ada di dalam berkas APK tersebut.",
        )
        self.h2("2.4 Ceklis sebelum mulai")
        self.checkboxes(
            [
                "Folder **JARVIS_AI** sudah diekstrak dan tidak berada di dalam berkas ZIP lagi.",
                "Anda ingat letak folder tersebut dan bisa membukanya kembali.",
                "Untuk pengguna APK: berkas **aplikasi.apk** sudah siap di HP atau Flashdisk.",
                "Anda sudah memilih satu jalur utama di Bab 1 (Windows, macOS/Linux, APK, atau Termux).",
            ]
        )



    # ============================================================ BAB 3
    def chapter3(self):
        self.h1(
            3,
            "Memasang di Windows",
            "Jalur paling ramah pemula. Anda hanya perlu memasang Python satu kali, lalu klik dua kali berkas run.bat. "
            "Perkiraan waktu: 10 menit untuk pemasangan pertama.",
        )
        self.h2("3.1 Pasang Python (cukup sekali)")
        self.para(
            "Python adalah program pendukung yang menjalankan “dapur” JARVIS. Versi web membutuhkannya, "
            "sedangkan versi APK tidak. Kalau komputer ini sudah pernah dipakai untuk Python 3.10 atau lebih baru, "
            "Anda boleh langsung menuju bagian 3.2."
        )
        self.steps(
            [
                {
                    "title": "Buka situs resmi Python",
                    "body": "Di browser, buka **https://www.python.org/downloads/** lalu klik tombol kuning **Download Python 3.x**.",
                },
                {
                    "title": "Buka berkas pemasang",
                    "body": "Klik berkas yang selesai diunduh. Biasanya tersimpan di folder **Downloads** dengan nama seperti "
                            "python-3.12.x-amd64.exe. Jika muncul pertanyaan keamanan, klik **Yes**.",
                },
                {
                    "title": "Centang “Add python.exe to PATH”",
                    "body": "Di layar pertama pemasang, **centang kotak kecil di bagian bawah bertuliskan “Add python.exe to PATH”**. "
                            "Ini penting agar JARVIS bisa menemukan Python. Jangan langsung klik Install sebelum kotak ini tercentang.",
                },
                {
                    "title": "Klik Install Now dan tunggu",
                    "body": "Tunggu hingga muncul tulisan **Setup was successful**, lalu klik **Close**. Pemasangan Python selesai dan tidak perlu diulang.",
                },
            ]
        )
        self.callout(
            "important",
            "Jendela biru “User Account Control”",
            "Jika Windows menampilkan jendela biru bertanya apakah Anda mengizinkan perubahan, klik **Yes** atau **Allow**. "
            "Itu tanda Anda sedang memasang program resmi dari Python.org.",
        )
        self.h2("3.2 Jalankan JARVIS")
        self.steps(
            [
                {
                    "title": "Buka folder JARVIS_AI",
                    "body": "Klik ikon **File Explorer** (folder kuning) di taskbar, lalu buka folder tempat Anda menyimpan JARVIS_AI, misalnya C:\\JARVIS_AI. Pastikan di dalamnya terlihat berkas **run.bat**.",
                },
                {
                    "title": "Klik dua kali run.bat",
                    "body": "Akan muncul jendela hitam kecil berisi tulisan “JARVIS AI — asisten pribadi lokal” dan alamat http://127.0.0.1:8787/. "
                            "**Biarkan jendela ini terbuka** selama Anda memakai JARVIS.",
                },
                {
                    "title": "Tunggu browser terbuka",
                    "body": "Browser (Chrome atau Edge) akan terbuka otomatis. Jika tidak terbuka, buka browser Anda lalu ketik alamat **http://127.0.0.1:8787/** di baris paling atas, kemudian tekan Enter.",
                },
                {
                    "title": "Tunggu layar pembuka selesai",
                    "body": "Anda akan melihat animasi pembuka JARVIS selama beberapa detik. Setelah itu muncul dasbor berwarna gelap dengan orb di tengah dan panel chat di kanan. "
                            "Di bagian atas terlihat label **SERVER LOKAL** — artinya aplikasi sudah berjalan dengan benar.",
                },
            ]
        )
        self.callout(
            "warning",
            "Jendela hitam adalah “dapur” JARVIS",
            "Jika jendela hitam ditutup, tampilan di browser tidak bisa lagi mengambil data dan akan terlihat seperti macet. "
            "Biarkan jendela itu terbuka, boleh diminimalkan. Untuk menghentikan JARVIS, tutup jendela hitam tersebut atau tekan **Ctrl + C** di dalamnya.",
        )
        self.h2("3.3 Izinkan kamera dan mikrofon")
        self.para(
            "Saat pertama kali memakai kamera atau mikrofon, browser akan meminta izin. Ini normal dan hanya muncul sekali untuk setiap browser."
        )
        self.bullets(
            [
                "**Kamera:** buka panel Computer Vision → klik tombol **Aktifkan** → pada pertanyaan browser klik **Allow** atau **Izinkan**.",
                "**Mikrofon:** klik ikon **mikrofon** di bawah orb atau di panel chat → klik **Allow** atau **Izinkan**.",
                "**Kalau tidak sengaja menolak:** klik ikon **gembok** di sebelah kiri alamat website → pilih **Site settings** (Pengaturan situs) → ubah Camera dan Microphone menjadi **Allow** → muat ulang halaman dengan menekan **F5**.",
            ]
        )
        self.callout(
            "tips",
            "Browser yang disarankan",
            "Gunakan **Google Chrome** atau **Microsoft Edge** versi terbaru. Keduanya paling lengkap untuk fitur suara (pengenalan ucapan) dan kamera. "
            "Jika browser lain dipakai, tombol kamera biasanya tetap bekerja, tetapi fitur dengar suara bisa terbatas.",
        )
        self.h2("3.4 Menghentikan dan menjalankan lagi")
        self.para(
            "Klik tanda **X** pada jendela hitam atau tekan **Ctrl + C** untuk menghentikan JARVIS. "
            "Untuk menyalakannya lagi, cukup klik dua kali **run.bat** dan tunggu browser terbuka. "
            "Semua catatan, pengingat, dan pengaturan tersimpan di folder **data** sehingga tidak hilang ketika aplikasi ditutup."
        )

    # ============================================================ BAB 4
    def chapter4(self):
        self.h1(
            4,
            "Memasang di macOS dan Linux",
            "Di Mac dan Linux, JARVIS dijalankan lewat aplikasi Terminal dengan beberapa baris perintah. "
            "Tidak perlu hafal — cukup salin atau ketik apa adanya, lalu tekan Enter.",
        )
        self.h2("4.1 Buka aplikasi Terminal")
        self.bullets(
            [
                "**macOS:** buka **Launchpad** → folder **Other** → klik **Terminal**. Atau tekan **Cmd + Spasi**, ketik Terminal, lalu tekan Enter.",
                "**Linux (Ubuntu dan sejenisnya):** tekan **Ctrl + Alt + T**, atau cari kata “Terminal” di menu aplikasi.",
            ]
        )
        self.callout(
            "tips",
            "Apa itu Terminal?",
            "Terminal adalah jendela untuk mengetik perintah singkat. Anda cukup mengetik atau menempel satu baris perintah, "
            "lalu menekan **Enter**. Setelah perintah selesai, akan muncul baris baru untuk perintah berikutnya.",
        )
        self.h2("4.2 Pastikan Python sudah terpasang")
        self.para("Di jendela Terminal, ketik perintah berikut lalu tekan Enter:")
        self.code_block(["python3 --version"], label="Terminal")
        self.para(
            "Jika muncul tulisan **Python 3.10.x** atau versi yang lebih tinggi (misalnya Python 3.12.3), lanjut ke bagian 4.3. "
            "Jika muncul “command not found” atau versinya di bawah 3.10, pasang Python terlebih dahulu:"
        )
        self.h3("Jika memakai macOS")
        self.bullets(
            [
                "Buka **https://www.python.org/downloads/** di browser, unduh pemasang untuk macOS, lalu buka berkas .pkg tersebut.",
                "Klik **Continue** dan **Install**, masukkan kata sandi komputer Anda bila diminta, lalu tunggu sampai selesai.",
                "**Tutup lalu buka kembali jendela Terminal**, kemudian ulangi perintah python3 --version di atas.",
            ]
        )
        self.h3("Jika memakai Linux")
        self.para("Untuk Ubuntu, Debian, dan distro sejenis, jalankan dua perintah berikut satu per satu:")
        self.code_block(
            ["sudo apt update", "sudo apt install -y python3"],
            label="Terminal Linux",
        )
        self.para(
            "Saat diminta kata sandi, ketik kata sandi komputer Anda lalu tekan Enter. Huruf yang diketik memang tidak terlihat di layar — itu normal. "
            "Untuk distro lain, cara pemasangannya bisa sedikit berbeda; minta bantuan bila diperlukan."
        )
        self.h2("4.3 Masuk ke folder JARVIS_AI")
        self.para(
            "Perintah **cd** berarti berpindah folder. Ketik **cd** lalu beri satu spasi, **seret folder JARVIS_AI** dari Finder atau File Manager ke jendela Terminal, "
            "lalu tekan Enter. Alternatifnya, Anda bisa mengetik lokasinya langsung. Contoh bila folder ada di Home:"
        )
        self.code_block(["cd ~/JARVIS_AI", "./run.sh"], label="Terminal — jalankan JARVIS")
        self.para(
            "Baris pertama hanya perlu jika Anda belum berada di dalam folder JARVIS_AI. Jika muncul pesan izin ditolak, jalankan **chmod +x run.sh** sekali, lalu jalankan **./run.sh** lagi. "
            "Jika tetap bermasalah, coba **bash run.sh**."
        )
        self.para(
            "Setelah beberapa detik, Terminal akan menampilkan alamat http://127.0.0.1:8787/ dan browser terbuka otomatis. "
            "Jika browser tidak terbuka, buka Chrome atau Edge lalu ketik alamat tersebut. **Biarkan jendela Terminal tetap terbuka** selama memakai JARVIS."
        )
        self.h2("4.4 Izin kamera, mikrofon, dan menghentikan aplikasi")
        self.bullets(
            [
                "Saat kamera atau mikrofon pertama kali dipakai, browser akan meminta izin. Klik **Allow** atau **Izinkan**.",
                "Di macOS, jika izin tidak muncul, buka **System Settings → Privacy & Security → Camera / Microphone** dan pastikan browser yang Anda pakai sudah diizinkan.",
                "Untuk menghentikan JARVIS, tekan **Ctrl + C** di Terminal atau tutup jendela Terminal.",
                "Untuk menjalankan lagi: buka Terminal, masuk ke folder dengan **cd**, lalu jalankan **./run.sh**. Data Anda tetap tersimpan di folder data.",
            ]
        )
        self.callout(
            "note",
            "Mengapa Terminal harus tetap terbuka?",
            "Di versi web, JARVIS berjalan sebagai server kecil di dalam Terminal. Menutup Terminal sama dengan mematikan dapurnya. "
            "Anda boleh mengecilkan jendela Terminal dan memakai aplikasi lain seperti biasa.",
        )



    # ============================================================ BAB 5
    def chapter5(self):
        self.h1(
            5,
            "Memasang APK Android",
            "Versi APK adalah aplikasi mandiri di HP: tidak perlu komputer, tidak perlu membuka browser, dan tidak ada jendela hitam. "
            "Cukup salin satu berkas, pasang, lalu izinkan kamera dan mikrofon.",
        )
        self.h2("5.1 Salin berkas APK ke HP")
        self.para(
            "Di dalam folder aplikasi terdapat berkas **installer/android/aplikasi.apk**. Ukurannya sekitar 0,5 MB. "
            "Pindahkan berkas itu ke HP dengan salah satu cara berikut:"
        )
        self.bullets(
            [
                "**Kabel USB:** sambungkan HP ke komputer, buka penyimpanan HP, lalu salin aplikasi.apk ke folder **Download**.",
                "**Google Drive, email, atau aplikasi chat:** kirim berkas aplikasi.apk ke diri sendiri, lalu unduh di HP.",
                "**Sudah ada di HP:** jika folder JARVIS_AI memang sudah berada di HP, cukup ingat letak **installer/android/aplikasi.apk**.",
            ]
        )
        self.callout(
            "note",
            "Syarat HP",
            "HP Anda perlu memakai **Android 6.0 (Marshmallow) atau lebih baru**. Hampir semua HP yang masih dipakai saat ini sudah memenuhinya. "
            "Tidak perlu menginstal Python atau aplikasi tambahan lain.",
        )
        self.h2("5.2 Pasang aplikasi di HP")
        self.steps(
            [
                {
                    "title": "Buka berkas aplikasi.apk",
                    "body": "Di HP, buka aplikasi **Files** (atau **File Manager**) → buka folder **Downloads** → ketuk **aplikasi.apk**. "
                            "Jika muncul pertanyaan ingin membuka dengan apa, pilih **Package installer** atau **Penginstal paket**.",
                },
                {
                    "title": "Izinkan pemasangan dari sumber ini",
                    "body": "Android mungkin menampilkan pesan **“For your security, your phone is not allowed to install unknown apps from this source”**. "
                            "Ketuk **Settings** (Setelan) → aktifkan sakelar **Allow from this source** (Izinkan dari sumber ini) → tekan tombol Kembali → lanjutkan pemasangan.",
                },
                {
                    "title": "Jika Play Protect menampilkan peringatan",
                    "body": "Pesan seperti **“Unsafe app blocked”** atau **“App scan recommended”** wajar muncul untuk aplikasi di luar Play Store. "
                            "Ketuk **More details** (Detail lainnya) → **Install anyway** (Tetap pasang). Lakukan ini hanya untuk berkas APK yang Anda dapat dari sumber tepercaya, seperti folder proyek ini.",
                },
                {
                    "title": "Tunggu sampai selesai, lalu buka",
                    "body": "Ketuk **Install** → tunggu beberapa detik → ketuk **Open**. Ikon **JARVIS** juga akan muncul di layar utama HP dan dapat dibuka kapan saja seperti aplikasi biasa.",
                },
            ]
        )
        self.h2("5.3 Izinkan kamera dan mikrofon")
        self.para(
            "Saat pertama kali membuka kamera atau menekan tombol mikrofon, Android akan menampilkan pertanyaan izin. Ketuk **Allow** atau **Saat aplikasi sedang digunakan**."
        )
        self.bullets(
            [
                "**Jika tidak sengaja menolak:** tekannya lama ikon **JARVIS** di layar utama → **App info** (Info aplikasi) → **Permissions** (Izin) → **Camera** dan **Microphone** → pilih **Allow**.",
                "**Fitur suara:** JARVIS di APK memakai layanan pengenalan suara dan suara bawaan Android. Jika HP belum memiliki layanan pengenalan suara Google, tombol dengar bisa tidak berfungsi, tetapi chat lewat tulisan tetap berjalan normal.",
                "**Kamera:** HP akan menampilkan pratinjau kamera di panel Computer Vision setelah tombol **Aktifkan** ditekan. Tekan **Matikan** bila sudah tidak dipakai.",
            ]
        )
        self.h2("5.4 Hal penting tentang versi APK")
        self.bullets(
            [
                "**Mandiri:** data pengaturan, riwayat chat, catatan, pengingat, dan perangkat tersimpan di HP. Tidak ada folder data atau jendela hitam yang perlu diurus.",
                "**Bisa memakai Ollama di komputer:** agar otak AI lokal tetap bisa dipakai, isi URL Ollama di Setelan → AI dengan **alamat IP komputer** (contoh http://192.168.1.20:11434), bukan 127.0.0.1. Caranya dijelaskan di Bab 7.",
                "**Cuaca dan API online:** membutuhkan koneksi internet. Perintah lokal seperti pengingat, catatan, hitung, dan perangkat demo tetap jalan tanpa internet.",
                "**Memperbarui aplikasi:** salin APK versi baru ke HP lalu pasang di atas aplikasi lama. Sebelumnya, buat cadangan lewat **Setelan → Data → Ekspor cadangan JSON**.",
                "**Menghapus aplikasi:** tekan lama ikon JARVIS → **Uninstall**. Menghapus aplikasi juga menghapus datanya, jadi buat cadangan terlebih dahulu bila perlu.",
            ]
        )
        self.callout(
            "important",
            "Catatan jujur tentang pengujian APK",
            "Berkas APK di folder ini sudah selesai dibangun, ditandatangani secara digital, dan lolos pemeriksaan tanda tangan. "
            "Namun, dalam proses pengembangan ini APK **belum diuji pada perangkat Android fisik**. Jika di HP Anda muncul kendala seperti layar putih, "
            "coba langkah di Bab 9 atau gunakan versi web (Bab 3, 4, atau 6) yang menjadi jalur utama dan lebih dulu diuji.",
        )

    # ============================================================ BAB 6
    def chapter6(self):
        self.h1(
            6,
            "Menjalankan di Termux (Opsional)",
            "Termux adalah aplikasi terminal untuk Android. Dengan Termux, server JARVIS berjalan langsung di dalam HP "
            "tanpa komputer, lalu Anda membukanya lewat browser HP. Jalur ini opsional dan sedikit lebih teknis.",
        )
        self.callout(
            "note",
            "Kapan sebaiknya memilih jalur ini?",
            "Kalau Anda hanya ingin memakai JARVIS di HP tanpa komputer, **Bab 5 (APK) jauh lebih mudah**. "
            "Pilih Termux jika APK bermasalah di HP Anda, Anda ingin memakai versi web di HP, atau Anda memang nyaman mengetik perintah di terminal.",
        )
        self.h2("6.1 Pasang Termux dan siapkan penyimpanan")
        self.steps(
            [
                {
                    "title": "Pasang Termux dari F-Droid",
                    "body": "Di browser HP, buka **https://f-droid.org/packages/com.termux/** lalu unduh dan pasang aplikasinya. "
                            "Hindari versi lama yang ada di Play Store karena tidak lagi diperbarui. Jika diminta izin memasang aplikasi tidak dikenal, izinkan untuk browser yang Anda pakai.",
                },
                {
                    "title": "Opsional: pasang Termux:API",
                    "body": "Jika ingin JARVIS bisa membaca persentase baterai di Termux, pasang juga aplikasi **Termux:API** dari F-Droid. "
                            "Fitur lain tetap berjalan tanpa aplikasi ini.",
                },
                {
                    "title": "Buka Termux dan izinkan penyimpanan",
                    "body": "Buka Termux, ketik perintah di bawah ini, lalu tekan Enter dan ketuk **Allow** pada permintaan izin.",
                    "code": ["termux-setup-storage"],
                    "code_label": "Termux",
                },
            ]
        )
        self.h2("6.2 Salin folder dan pasang paket")
        self.para(
            "Pastikan folder **JARVIS_AI** sudah ada di folder **Download** HP. Caranya bisa lewat kabel USB, unduhan, atau ekstrak ZIP di HP. "
            "Di Termux, ketik perintah berikut satu per satu (tekan Enter setiap selesai satu baris):"
        )
        self.code_block(
            [
                "cd /sdcard/Download",
                "ls",
            ],
            label="Termux — cek folder",
        )
        self.para(
            "Perintah **ls** akan menampilkan daftar isi folder. Pastikan terlihat **JARVIS_AI** di daftar tersebut. "
            "Selanjutnya masuk ke foldernya dan jalankan pemasang paket:"
        )
        self.code_block(
            [
                "cd /sdcard/Download/JARVIS_AI",
                "bash install-termux.sh",
            ],
            label="Termux — pasang paket",
        )
        self.para(
            "Proses ini membutuhkan internet dan bisa memakan waktu beberapa menit. Anda akan melihat tulisan **“Selesai”** di bagian akhir. "
            "Jika ingin sekaligus memasang pendukung analisis gambar server dan CLI, gunakan **bash install-termux.sh --vision** atau **bash install-termux.sh --all**."
        )
        self.h2("6.3 Jalankan dan buka di browser HP")
        self.code_block(
            [
                "chmod +x run.sh",
                "./run.sh",
            ],
            label="Termux — jalankan JARVIS",
        )
        self.para(
            "Setelah muncul tulisan alamat http://127.0.0.1:8787/, **jangan tutup Termux**. Buka Chrome di HP (bisa dengan menekan tombol Home, "
            "Termux akan tetap berjalan di latar belakang), lalu ketik **http://127.0.0.1:8787/** di baris alamat. Izinkan kamera dan mikrofon saat diminta."
        )
        self.callout(
            "tips",
            "Agar Termux tidak ditutup otomatis oleh HP",
            "Di beberapa HP, sistem menghentikan aplikasi latar belakang untuk menghemat baterai. Buka Setelan HP → Aplikasi → Termux → Baterai → pilih **Tanpa batas** atau **Tidak dibatasi**. "
            "Anda juga bisa mengetik **termux-wake-lock** di Termux agar server tetap hidup saat layar mati.",
        )
        self.h2("6.4 Menghentikan dan menjalankan lagi")
        self.bullets(
            [
                "Untuk menghentikan: kembali ke Termux lalu tekan **Ctrl + C** (tombol Ctrl ada di baris tombol tambahan Termux), atau tutup Termux dari daftar aplikasi terakhir.",
                "Untuk menjalankan lagi: buka Termux, ketik **cd /sdcard/Download/JARVIS_AI** lalu **./run.sh**.",
                "Jika muncul “Permission denied”, jalankan **chmod +x run.sh** kemudian ulangi **./run.sh**; alternatifnya jalankan **bash run.sh**.",
                "Data JARVIS tetap tersimpan di folder JARVIS_AI/data dan tidak hilang ketika Termux ditutup.",
            ]
        )

    # ============================================================ BAB 7
    def chapter7(self):
        self.h1(
            7,
            "Menambah Kepintaran (Opsional)",
            "Bab ini boleh dilewati. Tanpa Ollama atau API online, JARVIS sudah bisa menjalankan semua perintah lokal. "
            "Di sini dijelaskan cara menambah kemampuan menjawab pertanyaan bebas serta menghubungkan layanan lain.",
        )
        self.h2("7.1 Mengerti tiga lapis otak JARVIS")
        self.para(
            "JARVIS memilih cara menjawab berdasarkan jenis pertanyaan Anda. Perintah sehari-hari ditangani **router lokal** di dalam aplikasi. "
            "Pertanyaan bebas yang tidak dikenali router baru diteruskan ke model AI jika tersedia."
        )
        self.diagram_ai()
        self.table(
            ["Pilihan mode di Setelan → AI", "Apa yang terjadi"],
            [
                ["**Otomatis** (bawaan)", "Coba Ollama lokal lebih dulu → bila tidak ada, coba API online → bila tidak ada juga, jawab dengan router lokal."],
                ["**Hanya Ollama lokal**", "Pertanyaan bebas selalu diarahkan ke Ollama. Bila Ollama gagal, JARVIS kembali ke router lokal."],
                ["**Hanya API online**", "Pertanyaan bebas dikirim ke layanan OpenAI-compatible yang Anda isi. Perlu internet dan biasanya berbayar."],
                ["**Selalu luring**", "Tidak pernah memanggil model AI. JARVIS hanya memakai perintah lokal dan tidak mengirim data ke luar."],
            ],
            widths=[0.27, 0.73],
        )
        self.callout(
            "tips",
            "Pengaturan bawaan sudah aman",
            "Biarkan mode **Otomatis**. Jika Anda belum memasang Ollama dan belum mengisi API online, JARVIS otomatis memakai router lokal tanpa error. "
            "Setelah salah satu AI tersedia, JARVIS akan langsung memakainya.",
        )

        self.h2("7.2 Memasang Ollama — AI lokal gratis")
        self.para(
            "Ollama adalah program yang menjalankan model AI di komputer Anda sendiri. Pertanyaan dan jawaban tidak dikirim ke internet setelah model terunduh, "
            "sehingga gratis dan menjaga privasi. Model yang disarankan adalah **qwen2.5:3b** dengan ukuran unduhan sekitar 2 GB."
        )
        self.callout(
            "important",
            "Periksa kemampuan komputer Anda",
            "Untuk model qwen2.5:3b, komputer sebaiknya memiliki RAM minimal **8 GB** dan ruang disk kosong sekitar 4 GB. "
            "Komputer lama dengan RAM 4 GB masih bisa mencoba model lebih kecil **qwen2.5:1.5b**, atau lewati Ollama dan tetap pakai perintah lokal.",
        )
        self.h3("Pemasangan di Windows dan macOS")
        self.steps(
            [
                {
                    "title": "Unduh Ollama",
                    "body": "Buka **https://ollama.com/download** di browser, pilih **Windows** atau **macOS**, lalu unduh pemasangnya.",
                },
                {
                    "title": "Jalankan pemasang",
                    "body": "Buka berkas yang diunduh dan ikuti petunjuk di layar sampai selesai (klik Next/Install, lalu Finish). "
                            "Setelah selesai, biasanya Ollama langsung berjalan di latar belakang dan ikonnya muncul di area notifikasi (Windows) atau menu bar (macOS).",
                },
            ]
        )
        self.h3("Pemasangan di Linux")
        self.para("Buka Terminal, lalu jalankan perintah resmi pemasangan Ollama berikut. Masukkan kata sandi komputer bila diminta:")
        self.code_block(["curl -fsSL https://ollama.com/install.sh | sh"], label="Terminal Linux — pasang Ollama")
        self.para("Tunggu hingga proses selesai. Setelah itu lanjut ke langkah berikutnya.")
        self.h3("Unduh model dan hubungkan ke JARVIS")
        self.steps(
            [
                {
                    "title": "Buka terminal baru dan unduh model",
                    "body": "Di Windows, tekan tombol **Start**, ketik **PowerShell** atau **Command Prompt**, lalu tekan Enter. Di macOS/Linux buka **Terminal**. "
                            "Kemudian ketik perintah berikut dan tunggu sampai proses unduhan mencapai 100%. Pastikan internet stabil.",
                    "code": ["ollama pull qwen2.5:3b"],
                    "code_label": "Terminal — unduh model (sekitar 2 GB)",
                },
                {
                    "title": "Pastikan Ollama sudah berjalan",
                    "body": "Buka browser dan kunjungi **http://127.0.0.1:11434**. Jika muncul tulisan **“Ollama is running”**, berarti Ollama siap dipakai. "
                            "Jika halaman tidak terbuka, buka aplikasi Ollama dari menu Start/Applications terlebih dahulu.",
                },
                {
                    "title": "Hubungkan JARVIS ke Ollama",
                    "body": "Buka JARVIS → klik ikon **roda gigi** di kanan atas → tab **AI**. Pilih **Mode mesin AI: Otomatis**, isi **URL Ollama** dengan "
                            "http://127.0.0.1:11434, dan biarkan **Model Ollama** kosong (otomatis) atau isi qwen2.5:3b. Klik **Tes koneksi AI**. "
                            "Jika muncul pesan berhasil, klik **Simpan pengaturan**.",
                },
                {
                    "title": "Coba bertanya bebas",
                    "body": "Buka panel **JARVIS CHAT**, ketik pertanyaan yang tidak berhubungan dengan perintah, misalnya **“Jelaskan manfaat minum air putih”** atau "
                            "**“Buatkan jadwal belajar bahasa Inggris 5 hari”**, lalu tekan Enter. Jawaban mungkin memerlukan beberapa detik karena diproses di komputer Anda.",
                },
            ]
        )
        self.callout(
            "tips",
            "Kalau komputer terasa berat",
            "Tutup aplikasi lain yang berat saat memakai model 3b. Untuk komputer dengan RAM 4 GB, unduh model lebih kecil dengan **ollama pull qwen2.5:1.5b**, "
            "lalu isi **Model Ollama** di Setelan → AI dengan qwen2.5:1.5b agar JARVIS memakai model tersebut.",
        )
        self.h3("Opsional: deskripsi gambar dengan AI visual")
        self.para(
            "Jika ingin JARVIS mendeskripsikan isi kamera, unduh model visual (membutuhkan komputer lebih kuat dan ruang disk lebih besar), misalnya:"
        )
        self.code_block(["ollama pull qwen2.5vl:3b"], label="Terminal — model visual (opsional)")
        self.para(
            "Setelah terunduh, buka **Setelan → AI**, isi **Model visual Ollama** dengan qwen2.5vl:3b, lalu buka **Setelan → Kamera** dan aktifkan "
            "**Deskripsi AI saat analisis**. Klik **Simpan pengaturan**. Tekan **Analisis** pada panel Computer Vision untuk mencobanya."
        )
        self.h3("Memakai Ollama dari HP (APK atau Termux)")
        self.para(
            "Jika JARVIS berjalan di HP dan Ollama berjalan di komputer, keduanya harus berada di **jaringan Wi-Fi yang sama**. "
            "Langkah ini tergolong lanjutan; lewati saja jika Anda memakai JARVIS di komputer yang sama."
        )
        self.bullets(
            [
                "**Izinkan Ollama diakses dari jaringan:** di Windows, buka **Environment Variables** → **New** → nama **OLLAMA_HOST**, nilai **0.0.0.0** → OK, lalu keluar dan buka lagi Ollama. "
                "Di macOS/Linux, jalankan Ollama dengan pengaturan **OLLAMA_HOST=0.0.0.0** (misalnya **OLLAMA_HOST=0.0.0.0 ollama serve** di Terminal).",
                "**Cari alamat IP komputer:** di Windows buka Command Prompt lalu ketik **ipconfig** dan lihat **IPv4 Address** (contoh 192.168.1.20). "
                "Di macOS lihat di System Settings → Wi-Fi → Details; di Linux jalankan **hostname -I**.",
                "**Hubungkan dari HP:** buka Setelan → AI → isi URL Ollama dengan **http://192.168.1.20:11434** (sesuaikan dengan IP komputer Anda) → **Tes koneksi AI** → **Simpan**. "
                "Jika Windows menampilkan permintaan izin firewall, izinkan untuk jaringan pribadi.",
                "**Jangan memakai 127.0.0.1 di HP**, karena alamat itu menunjuk ke HP itu sendiri, bukan ke komputer.",
            ]
        )

        self.h2("7.3 API online (opsional, biasanya berbayar)")
        self.para(
            "API online berguna jika komputer Anda tidak cukup kuat untuk Ollama, tetapi Anda tetap ingin pertanyaan bebas dijawab. "
            "Layanan ini membutuhkan internet dan kunci API dari penyedia yang kompatibel dengan format OpenAI. Pemakaiannya biasanya dikenakan biaya sesuai jumlah kata."
        )
        self.steps(
            [
                {
                    "title": "Siapkan kunci API",
                    "body": "Daftar di penyedia layanan yang Anda pilih, lalu buat **API key**. Perlakukan kunci ini seperti kata sandi — jangan dibagikan ke orang lain.",
                },
                {
                    "title": "Isi pengaturan di JARVIS",
                    "body": "Buka **Setelan → AI**. Isi **Base URL** (contoh untuk OpenAI: https://api.openai.com/v1), **Model online** (contoh: gpt-4o-mini), "
                            "dan **API key online**. Anda juga bisa memakai penyedia lain yang menyediakan endpoint kompatibel OpenAI.",
                },
                {
                    "title": "Tes dan simpan",
                    "body": "Klik **Tes koneksi AI**, pastikan berhasil, lalu klik **Simpan pengaturan**. Kunci API disimpan di perangkat Anda dan tidak ditampilkan lagi secara utuh.",
                },
            ]
        )
        self.callout(
            "note",
            "Privasi dan cadangan",
            "Jika API online diisi, pertanyaan Anda beserta riwayat percakapan relevan dikirim ke penyedia tersebut. "
            "Kunci API dan token Home Assistant **tidak disertakan** dalam berkas cadangan yang diekspor, sehingga aman untuk memindahkan data Anda.",
        )

        self.h2("7.4 Menghubungkan Home Assistant (opsional)")
        self.para(
            "Tanpa Home Assistant, JARVIS memakai 7 perangkat demo yang hanya berupa simulasi di dalam aplikasi. "
            "Jika Anda memiliki rumah pintar dengan Home Assistant, JARVIS bisa menampilkan dan mengendalikan perangkat nyata Anda."
        )
        self.steps(
            [
                {
                    "title": "Buat token di Home Assistant",
                    "body": "Buka Home Assistant di browser → klik profil Anda → **Security** → bagian **Long-lived access tokens** → **Create token** → beri nama, lalu salin token yang muncul. "
                            "Simpan di tempat aman karena token hanya ditampilkan sekali.",
                },
                {
                    "title": "Isi pengaturan di JARVIS",
                    "body": "Buka **Setelan → Rumah**. Isi **URL Home Assistant** (contoh: http://192.168.1.10:8123) dan tempel token tadi, lalu klik **Simpan pengaturan**.",
                },
                {
                    "title": "Sinkronkan dan uji",
                    "body": "Klik **Sinkronkan sekarang**. Jika berhasil, perangkat Home Assistant Anda muncul di panel Perangkat Rumah. "
                            "Jika belum berhasil, periksa alamat, token, dan pastikan HP/komputer berada di jaringan yang sama. Perangkat demo tetap tersedia sebagai cadangan.",
                },
            ]
        )

        self.h2("7.5 Cuaca, suara, dan kamera")
        self.h3("Mengatur lokasi cuaca")
        self.para(
            "Buka **Setelan → Cuaca**, ketik nama kota Anda (misalnya Bandung), klik **Cari koordinat kota**, pilih salah satu hasil, lalu klik **Simpan pengaturan**. "
            "Cuaca memakai layanan gratis Open-Meteo tanpa API key. Saat internet mati, JARVIS menampilkan data terakhir yang tersimpan."
        )
        self.h3("Mengatur suara")
        self.para(
            "Buka **Setelan → Suara**. Di sini Anda dapat menyalakan suara, memilih agar jawaban dibacakan otomatis, mengatur kecepatan dan nada bicara, "
            "memilih bahasa pengenalan suara Indonesia, serta mengganti **kata bangun** (bawaannya “jarvis”). Tombol **Tes suara** hanya mengecek apakah JARVIS bisa bersuara; "
            "tombol ini tidak menguji mikrofon."
        )
        self.h3("Mengatur kamera")
        self.para(
            "Buka **Setelan → Kamera** untuk mengaktifkan modul kamera, mengatur sensitivitas gerakan, interval analisis, dan pilihan **Deskripsi AI saat analisis**. "
            "Jangan lupa klik **Simpan pengaturan** setelah mengubah nilai."
        )
        self.h2("7.6 Ringkasan layanan opsional")
        self.table(
            ["Layanan", "Butuh internet?", "Butuh akun / biaya?"],
            [
                ["**Ollama lokal**", "Tidak, setelah model terunduh", "Tidak — gratis"],
                ["**API online**", "Ya", "Ya — kunci API, umumnya berbayar"],
                ["**Home Assistant**", "Hanya jaringan lokal", "Token dari Home Assistant Anda"],
                ["**Cuaca (Open-Meteo)**", "Ya saat mengambil data baru", "Tidak — tanpa API key"],
            ],
            widths=[0.24, 0.37, 0.39],
            font_size=8.9,
            lh=4.3,
            gap=3.4,
        )
        self.callout(
            "note",
            "Tidak ada yang wajib diisi",
            "Semua layanan di bab ini bersifat tambahan. Anda bisa mulai memakai JARVIS lebih dulu, lalu kembali ke sini kapan saja "
            "ketika ingin jawaban AI yang lebih pintar atau ingin terhubung ke perangkat rumah sungguhan.",
        )

    # ============================================================ BAB 8
    def chapter8(self):
        self.h1(
            8,
            "Cara Memakai JARVIS",
            "Panduan praktis dari layar pertama sampai mahir: mengenal bagian-bagian tampilan, mengobrol, berbicara, "
            "memakai kamera, mengatur pengingat, rumah pintar, pengaturan, dan membuat cadangan data.",
        )
        self.h2("8.1 Mengenal layar JARVIS")
        self.para(
            "Setelah layar pembuka selesai, Anda akan melihat dasbor JARVIS. Di komputer, tampilan terbagi menjadi tiga kolom: "
            "panel informasi di kiri, orb dan kamera di tengah, serta percakapan di kanan. Di HP, Anda berpindah bagian lewat menu di bagian bawah layar."
        )
        self.diagram_screen()
        self.bullets(
            [
                "**Bilah atas:** menampilkan nama JARVIS, status mesin AI (misalnya **LOKAL**), status koneksi (**SERVER LOKAL** atau **APK · LOKAL**), "
                "persentase baterai, jam, dan ikon **roda gigi** untuk membuka Pengaturan.",
                "**1 — Panel kiri:** berisi Status Sistem (CPU, RAM, penyimpanan), Cuaca, Perangkat Rumah, Pengingat, serta Catatan & Memori. Semua bisa dipakai langsung dengan mengklik.",
                "**2 — Orb JARVIS:** lingkaran bercahaya di tengah. Di bawahnya ada tombol **mikrofon** besar untuk berbicara dan tombol **mata** untuk melihat sekitar dengan kamera. "
                "Tulisan di orb menunjukkan keadaannya, misalnya SIAP, MENDENGAR, atau BERPIKIR.",
                "**3 — Panel chat:** tempat percakapan berlangsung. Ada riwayat pesan, tombol mikrofon kecil, kolom ketik, tombol kirim, serta sakelar **Suara** dan **Mode bangun**.",
                "**4 — Computer Vision:** panel kamera dengan tombol **Aktifkan**, **Matikan**, **Snapshot**, dan **Analisis**, lengkap dengan pratinjau dan angka pengukuran.",
                "**5 — Pengaturan:** dibuka lewat ikon roda gigi di pojok kanan atas. Isinya tab AI, Suara, Kamera, Cuaca, Rumah, Umum, dan Data.",
            ]
        )
        self.para(
            "Di HP (baik APK maupun browser), tersedia bilah navigasi di bagian bawah dengan lima tombol: **HUD**, **Vision**, **Chat**, **Rumah**, dan **Setelan**. "
            "Ketuk salah satunya untuk berpindah bagian."
        )
        self.dock_strip()

        self.h2("8.2 Mengobrol lewat chat")
        self.para(
            "Klik kolom bertuliskan **“Ketik perintah atau pertanyaan…”** di panel JARVIS CHAT, ketik pesan Anda, lalu tekan **Enter** atau tombol panah kirim. "
            "JARVIS akan membalas di panel yang sama. Anda juga bisa menekan tombol cepat di bawah orb (misalnya Jam berapa?, Cuaca, Sistem) atau chip di atas kolom chat untuk mencoba."
        )
        self.table(
            ["Yang ingin dilakukan", "Contoh yang bisa Anda ketik"],
            [
                ["Menyapa & bertanya tentang JARVIS", "halo jarvis  ·  jam berapa sekarang?  ·  kamu siapa?"],
                ["Menghitung", "berapa 12 kali 8  ·  hitung (25 + 17) / 6  ·  15% dari 200000"],
                ["Membuat pengingat", "ingatkan saya 10 menit lagi minum obat  ·  alarm jam 07:00 besok olahraga"],
                ["Mencatat & melihat catatan", "catat beli susu dan telur  ·  catatan apa saja?"],
                ["Menyimpan memori tentang Anda", "ingat bahwa saya suka kopi tubruk  ·  apa yang kamu ingat?"],
                ["Mengatur nama panggilan", "nama saya Budi  ·  panggil saya Budi"],
                ["Mengendalikan perangkat rumah", "nyalakan lampu ruang tamu  ·  atur lampu kamar 50  ·  matikan semua lampu"],
                ["Melihat sistem & cuaca", "status sistem  ·  baterai  ·  cuaca hari ini"],
                ["Menggunakan kamera", "nyalakan kamera  ·  foto  ·  apa yang kamu lihat?"],
                ["Bertanya bebas (butuh AI)", "jelaskan cara kerja fotosintesis  ·  buatkan puisi tentang hujan"],
            ],
            widths=[0.31, 0.69],
            font_size=8.9,
            lh=4.3,
        )
        self.callout(
            "note",
            "Daftar perintah lengkap",
            "Semua contoh di atas bisa dikombinasikan dengan bahasa sehari-hari. Daftar lengkap tersedia di berkas **docs/PERINTAH.md** di dalam folder aplikasi, "
            "yang bisa dibuka dengan Notepad (Windows) atau TextEdit (macOS).",
        )

        self.h2("8.3 Berbicara dan mendengarkan")
        self.steps(
            [
                {
                    "title": "Tekan tombol mikrofon",
                    "body": "Tekan tombol mikrofon besar di bawah orb atau tombol mikrofon kecil di panel chat. Saat pertama kali, izinkan browser/HP mengakses mikrofon. "
                            "Saat JARVIS mendengarkan, orb akan menunjukkan keadaan **MENDENGAR**.",
                },
                {
                    "title": "Ucapkan perintah dengan jelas",
                    "body": "Contohnya: “jam berapa sekarang”, “ingatkan saya lima belas menit lagi minum obat”, atau “nyalakan lampu ruang tamu”. "
                            "Tekan sekali lagi tombol mikrofon untuk berhenti mendengarkan.",
                },
                {
                    "title": "Aktifkan jawaban bersuara",
                    "body": "Pastikan sakelar **Suara** di bawah kolom chat menyala agar JARVIS membacakan jawabannya. Anda juga bisa mengatur kecepatan, nada, dan bahasa di **Setelan → Suara**.",
                },
                {
                    "title": "Coba Mode bangun (bebas tangan)",
                    "body": "Nyalakan sakelar **Mode bangun**. Ucapkan **“Jarvis, nyalakan lampu ruang tamu”** atau ucapkan **“Jarvis”** saja lalu tunggu JARVIS menjawab "
                            "“Ya, saya di sini” sebelum menyebut perintah. Biarkan tab JARVIS tetap terbuka selama mode ini aktif.",
                },
            ]
        )
        self.callout(
            "important",
            "Yang perlu diketahui tentang fitur suara",
            "Pengenalan suara di browser memakai fitur bawaan Chrome/Edge yang umumnya memerlukan koneksi internet. Di APK, fitur ini memakai layanan pengenalan suara Android. "
            "Jika tombol dengar tidak merespons, periksa izin mikrofon, koneksi internet, dan pengaturan bahasa Indonesia. Tombol **Tes suara** di Setelan → Suara hanya menguji suara JARVIS, bukan mikrofon.",
        )

        self.h2("8.4 Menggunakan kamera (Computer Vision)")
        self.para(
            "Panel Computer Vision menampilkan pratinjau kamera dengan bingkai bidik bergaya HUD. Kamera tidak menyala sendiri — Anda yang memutuskan kapan mengaktifkannya."
        )
        self.steps(
            [
                {
                    "title": "Aktifkan kamera",
                    "body": "Buka tab **Vision** (di HP) atau gulir ke panel Computer Vision (di komputer), lalu tekan **Aktifkan**. Izinkan akses kamera bila diminta. "
                            "Pratinjau akan muncul beserta keterangan resolusi, FPS, tingkat gerakan, dan kecerahan.",
                },
                {
                    "title": "Ambil snapshot atau analisis",
                    "body": "Tekan **Snapshot** untuk mengambil satu bingkai, lalu **Analisis** untuk mengukur kecerahan, kontras, ketajaman, warna dominan, dan gerakan. "
                            "Jika model visual AI tersedia dan opsi deskripsi AI aktif, JARVIS juga akan menjelaskan isi gambar.",
                },
                {
                    "title": "Matikan kamera bila selesai",
                    "body": "Tekan **Matikan** untuk mematikan kamera dan indikatornya. Anda juga bisa mengetik **“matikan kamera”** di chat. "
                            "Kamera yang sedang aktif dapat membuat baterai HP lebih cepat habis dan menaikkan suhu perangkat.",
                },
            ]
        )
        self.callout(
            "note",
            "Privasi kamera",
            "Bingkai kamera diproses di perangkat Anda dan tidak disimpan sebagai berkas. Saat Analisis ditekan, satu bingkai dikirim ke server JARVIS lokal di komputer/HP Anda. "
            "Gambar hanya dikirim ke model AI tambahan jika Anda mengaktifkan **Deskripsi AI saat analisis** dan mengonfigurasi Ollama visual atau API online.",
        )

        self.h2("8.5 Mengendalikan rumah pintar")
        self.para(
            "JARVIS menyertakan tujuh perangkat demo bawaan: **Lampu Ruang Tamu, Lampu Kamar, Lampu Dapur, Kipas Angin, AC Kamar, TV Ruang Tamu,** dan **Colokan Meja**. "
            "Anda bisa menyalakan, mematikan, dan mengatur tingkatnya lewat chat atau panel Perangkat Rumah di kiri."
        )
        self.bullets(
            [
                "**Lewat chat:** ketik misalnya “nyalakan lampu ruang tamu”, “matikan kipas”, “atur lampu kamar 50”, atau “atur ac kamar ke 22”.",
                "**Lewat panel:** klik tombol sakelar pada kartu perangkat di panel kiri untuk menyalakan atau mematikannya. Untuk perangkat yang mendukung tingkat, atur nilainya lewat perintah chat atau panel.",
                "**Menambah perangkat demo:** klik **+ Tambah perangkat demo** di panel kiri → isi nama, ruangan, dan jenis perangkat (lampu, kipas, AC, TV, colokan, saklar) → klik **Tambah**.",
            ]
        )
        self.callout(
            "important",
            "Perangkat demo hanyalah simulasi",
            "Lampu, kipas, dan AC demo **tidak benar-benar menyalakan alat listrik** di rumah Anda. Mereka hanya contoh untuk mencoba perintah. "
            "Untuk mengendalikan perangkat fisik, hubungkan **Home Assistant** seperti dijelaskan di Bagian 7.4.",
        )

        self.h2("8.6 Pengingat, catatan, dan memori")
        self.h3("Pengingat")
        self.para(
            "Buat pengingat lewat chat, misalnya **“ingatkan saya 10 menit lagi minum obat”**, **“ingatkan saya dalam 2 jam rapat”**, "
            "atau **“ingatkan saya setiap hari jam 07:00 minum obat”**. Anda juga bisa memakai panel Pengingat di kiri: pilih jam, tulis keperluan, lalu klik tombol +. "
            "Saat waktunya tiba, JARVIS menampilkan pemberitahuan di layar dan membacakannya bila suara aktif — selama halaman JARVIS masih terbuka. "
            "Ketik **“pengingat apa saja?”** untuk melihat daftar atau **“hapus pengingat”** untuk menghapus."
        )
        self.h3("Catatan dan memori")
        self.bullets(
            [
                "**Catatan:** ketik **“catat beli susu dan telur”** atau isi kolom **Catatan & Memori** di panel kiri lalu tekan +. Lihat dengan **“catatan apa saja?”**, hapus dengan **“hapus catatan 2”**.",
                "**Memori:** simpan fakta tentang diri Anda dengan **“ingat bahwa saya suka kopi tubruk”** atau kolom **Ingat bahwa…** di panel kiri. JARVIS memakainya sebagai konteks saat menjawab. "
                "Lihat dengan **“apa yang kamu ingat?”** dan hapus dengan **“lupakan bahwa saya suka kopi tubruk”**.",
            ]
        )

        self.h2("8.7 Mengenal jendela Pengaturan")
        self.para(
            "Klik ikon **roda gigi** di kanan atas atau tab **Setelan** di HP. Setiap perubahan disimpan setelah Anda menekan **Simpan pengaturan** di bagian bawah jendela. "
            "Tombol **Batal** menutup jendela tanpa menyimpan perubahan."
        )
        self.table(
            ["Tab", "Isi dan kegunaannya"],
            [
                ["**AI**", "Memilih mode mesin AI (Otomatis, Hanya Ollama, Hanya API online, Selalu luring), mengatur URL dan model Ollama, model visual, API online, serta tombol Tes koneksi AI."],
                ["**Suara**", "Menyalakan suara, membacakan jawaban otomatis, kecepatan dan nada bicara, bahasa pengenalan suara, kata bangun, dan tombol Tes suara."],
                ["**Kamera**", "Mengaktifkan modul kamera, deskripsi AI saat analisis, sensitivitas gerakan, dan interval analisis."],
                ["**Cuaca**", "Kota, koordinat lintang/bujur, pencarian koordinat otomatis, dan lama penyimpanan cache cuaca."],
                ["**Rumah**", "URL dan token Home Assistant, pilihan menampilkan perangkat demo, interval sinkronisasi, dan tombol Sinkronkan sekarang."],
                ["**Umum**", "Nama asisten, panggilan untuk Anda, zona waktu (misalnya Asia/Jakarta), bahasa antarmuka, kurangi animasi, dan tampilkan log aktivitas."],
                ["**Data**", "Ekspor/impor cadangan JSON, reset pengaturan, hapus riwayat chat, dan informasi data Anda."],
            ],
            widths=[0.15, 0.85],
            font_size=8.9,
            lh=4.35,
        )

        self.h2("8.8 Cadangan, pindah perangkat, dan privasi data")
        self.steps(
            [
                {
                    "title": "Buat cadangan secara berkala",
                    "body": "Buka **Setelan → Data** → klik **Ekspor cadangan JSON**. Di browser, berkas akan masuk ke folder Unduhan; di APK, berkas disimpan ke penyimpanan aplikasi. "
                            "Simpan berkas cadangan di tempat aman seperti Google Drive atau Flashdisk, dan jangan membagikannya kepada orang lain karena berisi data pribadi Anda.",
                },
                {
                    "title": "Pulihkan di perangkat baru",
                    "body": "Pasang JARVIS di perangkat baru, buka **Setelan → Data** → **Impor cadangan** → pilih berkas JSON cadangan Anda. "
                            "Catatan, pengingat, memori, perangkat, dan pengaturan akan dipulihkan. Kunci API dan token Home Assistant perlu diisi ulang demi keamanan.",
                },
                {
                    "title": "Cadangan versi server",
                    "body": "Di komputer, seluruh data juga tersimpan di folder **data** di dalam JARVIS_AI. Hentikan JARVIS terlebih dahulu, lalu salin folder data ke tempat aman. "
                            "Jangan menghapus folder ini bila ingin data tetap ada.",
                },
                {
                    "title": "Ketahui apa yang dihapus",
                    "body": "**Reset pengaturan** mengembalikan pengaturan ke bawaan tanpa menghapus catatan, pengingat, atau memori. **Hapus riwayat chat** hanya menghapus riwayat percakapan. "
                            "Untuk menghapus seluruh data APK, aplikasi harus di-uninstall atau data aplikasi dihapus — karena itu buat cadangan lebih dulu.",
                },
            ]
        )



    # ============================================================ BAB 9
    def chapter9(self):
        self.h1(
            9,
            "Jika Ada Masalah",
            "Hampir semua kendala punya penyebab sederhana dan bisa diperbaiki sendiri. Temukan gejala yang paling mirip "
            "dengan yang Anda alami, lalu ikuti petunjuk di sebelahnya.",
        )
        self.h2("9.1 Saat memasang dan membuka aplikasi")
        self.table(
            ["Gejala yang terlihat", "Yang perlu Anda lakukan"],
            [
                ["**Windows: jendela hitam langsung tertutup** atau muncul pesan “Python was not found”",
                 "Python belum terpasang atau belum masuk PATH. Pasang Python dan centang **Add python.exe to PATH** (Bagian 3.1). "
                 "Untuk melihat pesan lengkap, buka Command Prompt di folder JARVIS_AI lalu jalankan: **py -3 server.py --port 8787 --open**."],
                ["**Muncul “Address already in use”** atau port 8787 sedang dipakai",
                 "Tutup JARVIS lain yang masih berjalan, atau pilih port lain: di macOS/Linux/Termux jalankan **./run.sh 8790**; "
                 "di Windows buka Command Prompt di folder lalu jalankan **run.bat 8790**. Buka alamat **http://127.0.0.1:8790/**."],
                ["**macOS/Linux: “Permission denied”** saat menjalankan ./run.sh",
                 "Jalankan **chmod +x run.sh** lalu **./run.sh**. Jika masih gagal, jalankan **bash run.sh**."],
                ["**“python3: command not found”**",
                 "Python belum terpasang atau belum dikenali. Pasang Python 3.10 atau lebih baru (Bagian 4.2), "
                 "tutup lalu buka lagi Terminal, kemudian cek dengan **python3 --version**."],
                ["**Browser: “Tidak dapat terhubung”** atau “can’t reach this page”",
                 "Pastikan jendela hitam/Termux masih terbuka dan tidak ada pesan kesalahan di dalamnya. Pastikan alamat ditulis lengkap "
                 "**http://127.0.0.1:8787/** (bukan https). Tunggu 3 detik lalu muat ulang dengan F5. Bila memakai port lain, sesuaikan angkanya."],
                ["**Halaman terbuka tetapi data tidak muncul**",
                 "Muat ulang halaman. Pastikan folder JARVIS_AI tidak terpisah atau ada berkas yang terhapus. Coba browser Chrome/Edge terbaru. "
                 "Jika memakai APK, tutup paksa aplikasi lalu buka lagi."],
                ["**APK: layar putih atau macet saat dibuka**",
                 "Tutup paksa aplikasi lalu buka lagi. Perbarui **Android System WebView** dan Chrome di Play Store. "
                 "Jika masih bermasalah, gunakan versi web (Bab 3, 4, atau 6); APK memang belum diuji pada perangkat fisik (Bagian 5.4)."],
            ],
            widths=[0.34, 0.66],
            font_size=8.85,
            lh=4.3,
        )
        self.h2("9.2 Saat memakai fitur")
        self.table(
            ["Gejala yang terlihat", "Yang perlu Anda lakukan"],
            [
                ["**Kamera tidak muncul** atau akses ditolak",
                 "Klik ikon gembok di kiri alamat → **Site settings** → **Camera** → **Allow** → muat ulang halaman. Tutup aplikasi lain yang sedang memakai kamera. "
                 "Di APK: Info aplikasi → Izin → Kamera → Izinkan. Di macOS: System Settings → Privacy & Security → Camera → izinkan browser."],
                ["**Tombol mikrofon tidak mendengarkan**",
                 "Periksa izin mikrofon dengan cara yang sama seperti kamera (pilih **Microphone**). Gunakan Chrome/Edge dan pastikan internet aktif untuk pengenalan suara browser. "
                 "Pastikan mikrofon perangkat tidak dibisukan. Di APK, pastikan layanan pengenalan suara Google terpasang dan aktif."],
                ["**JARVIS tidak mengeluarkan suara**",
                 "Periksa volume perangkat tidak mute. Pastikan sakelar **Suara** di bawah kolom chat menyala dan **Bacakan jawaban otomatis** aktif di Setelan → Suara. "
                 "Klik sekali di halaman (browser menahan suara otomatis sebelum ada interaksi), lalu gunakan tombol **Tes suara**."],
                ["**Pertanyaan bebas dijawab “mode AI tidak tersedia”** atau hanya diberi panduan singkat",
                 "Ini bukan kerusakan. Artinya belum ada model AI yang aktif. Pasang Ollama (Bagian 7.2) atau isi API online (Bagian 7.3). "
                 "Buka Setelan → AI, pilih mode **Otomatis** atau **Hanya Ollama lokal**, klik **Tes koneksi AI**, lalu **Simpan pengaturan**. Pastikan mode bukan Selalu luring."],
                ["**Tes koneksi AI atau Ollama gagal**",
                 "Buka **http://127.0.0.1:11434** di browser. Jika tidak muncul “Ollama is running”, jalankan aplikasi Ollama. "
                 "Pastikan model sudah diunduh dengan **ollama pull qwen2.5:3b**. Dari HP, isi URL dengan alamat IP komputer (bukan 127.0.0.1), "
                 "pastikan keduanya di Wi-Fi yang sama, dan izinkan port 11434 di firewall."],
                ["**Cuaca tidak muncul atau hanya “—”**",
                 "Cuaca membutuhkan internet saat pertama kali diambil. Buka Setelan → Cuaca → ketik nama kota → **Cari koordinat kota** → pilih hasil → **Simpan pengaturan**. "
                 "Saat internet mati, data terakhir yang tersimpan tetap ditampilkan bila ada."],
                ["**APK tidak mau terpasang**",
                 "Pastikan Android 6.0 atau lebih baru. Izinkan pemasangan dari aplikasi yang Anda pakai untuk membuka berkas (Files atau browser). "
                 "Jika Play Protect memblokir, pilih **More details → Install anyway**. Salin ulang berkas APK (sekitar 0,5 MB) bila unduhan rusak."],
                ["**Data hilang atau tidak tersimpan**",
                 "Di APK, jangan memakai mode penyamaran dan jangan menghapus data aplikasi sebelum membuat cadangan. Di server, jangan menghapus folder data. "
                 "Pulihkan cadangan melalui **Setelan → Data → Impor cadangan**, dan biasakan **Ekspor cadangan JSON** secara berkala."],
                ["**Ingin mengulang dari awal**",
                 "Untuk mengembalikan pengaturan saja: Setelan → Data → **Reset pengaturan**. Untuk menghapus data server: hentikan JARVIS lalu hapus folder data "
                 "(berkas bawaan akan dibuat ulang saat mulai). Untuk APK: hapus data aplikasi dari Setelan HP atau uninstall lalu pasang lagi."],
            ],
            widths=[0.34, 0.66],
            font_size=8.85,
            lh=4.3,
        )
        self.callout(
            "tips",
            "Masih belum berhasil?",
            "Perhatikan pesan kesalahan yang muncul di jendela hitam atau Terminal — biasanya pesan itu menyebutkan berkas atau masalahnya. "
            "Periksa kembali bab sesuai perangkat Anda, dan jangan menghapus folder **data** saat mencoba perbaikan agar catatan serta pengingat tetap aman.",
        )

    # ============================================================ BAB 10
    def chapter10(self):
        self.h1(
            10,
            "Tanya Jawab & Perawatan",
            "Jawaban singkat untuk pertanyaan yang paling sering muncul, cara opsional membuka JARVIS dari HP lain, "
            "sedikit catatan tentang CLI, dan ceklis terakhir sebelum Anda menyelesaikan panduan ini.",
        )
        self.h2("10.1 Pertanyaan yang sering diajukan")
        self.table(
            ["Pertanyaan", "Jawaban singkat"],
            [
                ["**Apakah JARVIS wajib memakai internet?**",
                 "Tidak untuk perintah dasar. Internet dibutuhkan untuk cuaca, pengenalan suara di browser, API online, pemasangan paket Termux, dan pembaruan. "
                 "Ollama lokal bekerja tanpa internet setelah modelnya terunduh."],
                ["**Apakah data saya dikirim ke luar?**",
                 "Data tersimpan lokal di perangkat Anda. Pengecualian: koordinat kota dikirim ke Open-Meteo untuk cuaca; pertanyaan dikirim ke API online bila Anda mengaktifkannya; "
                 "suara di browser diproses oleh layanan browser; deskripsi gambar dikirim ke model AI yang Anda pilih. Kunci API dan token HA tidak ikut diekspor."],
                ["**Apakah butuh komputer yang kuat?**",
                 "Tidak untuk fitur dasar — server JARVIS sangat ringan. Ollama dengan model 3b disarankan untuk komputer dengan RAM 8 GB. APK mandiri berjalan di HP Android 6.0+."],
                ["**Bisakah dipakai di beberapa HP sekaligus?**",
                 "Bisa melalui jaringan Wi-Fi rumah (lihat Bagian 10.2). Satu server melayani beberapa perangkat dan datanya dipakai bersama. "
                 "Karena tidak memakai kata sandi, batasi hanya untuk jaringan yang Anda percaya."],
                ["**Apakah perangkat demo menyalakan lampu sungguhan?**",
                 "Tidak. Perangkat demo hanya simulasi di dalam aplikasi. Untuk perangkat fisik, hubungkan Home Assistant (Bagian 7.4)."],
                ["**Bagaimana memperbarui aplikasi?**",
                 "Salin berkas versi baru untuk mengganti berkas program, tetapi **pertahankan folder data**. Untuk APK, pasang APK baru di atas yang lama. Buat cadangan lebih dulu."],
                ["**Bisakah mengganti nama asisten atau panggilan?**",
                 "Bisa. Buka Setelan → Umum untuk nama asisten dan panggilan Anda; kata bangun diatur di Setelan → Suara. Jangan lupa **Simpan pengaturan**."],
                ["**Di mana daftar perintah lengkapnya?**",
                 "Buka berkas **docs/PERINTAH.md** dan **README.md** di folder aplikasi dengan Notepad/TextEdit. Di dalam chat, ketik **“bantuan”** atau **“apa yang bisa kamu lakukan?”**."],
            ],
            widths=[0.29, 0.71],
            font_size=8.9,
            lh=4.35,
        )

        self.h2("10.2 Memakai JARVIS dari HP lewat browser (opsional)")
        self.para(
            "Secara bawaan, versi web hanya bisa dibuka dari komputer itu sendiri. Jika Anda ingin membuka **tampilan web** dari HP di jaringan Wi-Fi rumah, "
            "ikuti langkah berikut. Untuk pemakaian di HP tanpa komputer, versi **APK** (Bab 5) tetap lebih sederhana."
        )
        self.steps(
            [
                {
                    "title": "Pastikan HP dan komputer berada di Wi-Fi yang sama",
                    "body": "Matikan data seluler atau VPN di HP bila koneksi tidak kunjung tersambung. Alamat IP rumah biasanya berbentuk 192.168.x.x.",
                },
                {
                    "title": "Jalankan ulang server dengan izin jaringan",
                    "body": "Hentikan JARVIS yang sedang berjalan, lalu jalankan perintah sesuai sistem operasi Anda di Terminal/Command Prompt:",
                    "code": [
                        "# macOS / Linux / Termux",
                        "python3 server.py --host 0.0.0.0 --port 8787",
                        "",
                        "# Windows (Command Prompt)",
                        "py -3 server.py --host 0.0.0.0 --port 8787",
                    ],
                    "code_label": "Membuka akses ke jaringan rumah",
                },
                {
                    "title": "Cari alamat IP komputer",
                    "body": "Di Windows, buka Command Prompt lalu ketik **ipconfig** dan catat **IPv4 Address**. Di macOS, lihat System Settings → Wi-Fi → Details. "
                            "Di Linux, jalankan **hostname -I**. Contoh hasil: 192.168.1.20.",
                },
                {
                    "title": "Buka alamat IP di browser HP",
                    "body": "Di HP, buka **http://192.168.1.20:8787/** (ganti dengan IP komputer Anda). Izinkan kamera dan mikrofon bila diminta. "
                            "Jika belum terbuka, izinkan Python/port 8787 di firewall komputer untuk jaringan privat, lalu coba lagi.",
                },
            ]
        )
        self.callout(
            "warning",
            "Tanpa kata sandi — hanya untuk jaringan tepercaya",
            "Saat dijalankan dengan host 0.0.0.0, siapa pun yang terhubung ke Wi-Fi yang sama dapat membuka JARVIS dan melihat data Anda. "
            "Jangan gunakan pengaturan ini di Wi-Fi kafe, kantor bersama, atau jaringan publik. Setelah selesai, jalankan kembali dengan cara biasa "
            "(**./run.sh** atau **run.bat**) agar hanya bisa diakses dari komputer sendiri.",
        )

        self.h2("10.3 CLI TypeScript (opsional untuk pengguna lanjutan)")
        self.para(
            "JARVIS juga menyediakan antarmuka baris perintah (CLI) berbasis TypeScript. Fitur ini **tidak diperlukan** untuk memakai versi web maupun APK. "
            "CLI membutuhkan Node.js 22.6 atau lebih baru (diuji di Node 24) dan server JARVIS yang sedang berjalan."
        )
        self.code_block(
            [
                "node tools/jarvis.ts help",
                "node tools/jarvis.ts status",
                'node tools/jarvis.ts ask "berapa 12 kali 8"',
                'node tools/jarvis.ts on "lampu ruang tamu"',
                'node tools/jarvis.ts remind "minum obat" --in 15m',
            ],
            label="Terminal — contoh CLI (dari folder JARVIS_AI)",
        )
        self.para(
            "Jika Anda memakai server dengan port atau alamat lain, tambahkan opsi global **--url http://127.0.0.1:8787** pada perintah. "
            "Daftar lengkap perintah CLI ada di dokumentasi PERINTAH.md."
        )

        self.h2("10.4 Kebiasaan baik merawat JARVIS")
        self.bullets(
            [
                "**Cadangkan data secara rutin:** gunakan Setelan → Data → Ekspor cadangan JSON, dan simpan berkasnya di tempat aman selain HP/komputer.",
                "**Perbarui browser:** Chrome atau Edge yang terbaru membuat kamera, mikrofon, dan tampilan berjalan lebih baik. Di APK, perbarui Android System WebView.",
                "**Jaga kerahasiaan kunci:** jangan berbagi API key atau token Home Assistant. Berkas cadangan tidak memuat keduanya, jadi simpan di pengelola kata sandi.",
                "**Bersihkan secara berkala:** hapus catatan atau pengingat yang sudah selesai lewat chat agar daftar tetap ringkas. Hapus riwayat chat bila perlu.",
                "**Jangan mengekspos server ke internet publik:** JARVIS tidak memakai login. Untuk pemakaian dari HP, gunakan hanya jaringan rumah yang Anda percayai.",
            ]
        )

        self.h2("10.5 Ceklis akhir")
        self.checkboxes(
            [
                "Aplikasi sudah terbuka di komputer (**http://127.0.0.1:8787/**) atau ikon **JARVIS** sudah terpasang di HP.",
                "Izin kamera dan mikrofon sudah diberikan, dan saya tahu cara mengubahnya bila ingin mematikan.",
                "Saya sudah mencoba **“halo jarvis”**, **“jam berapa sekarang?”**, dan **“berapa 12 kali 8”**.",
                "Saya sudah mencoba menyalakan lampu ruang tamu dan membuat pengingat.",
                "Saya sudah mencoba kamera: **Aktifkan**, **Snapshot**, lalu **Analisis**.",
                "**Opsional:** Ollama atau API online sudah terhubung dan **Tes koneksi AI** berhasil.",
                "Saya tahu cara menghentikan aplikasi (tutup jendela hitam / Ctrl+C / tutup APK).",
                "Saya sudah membuat cadangan pertama melalui **Setelan → Data → Ekspor cadangan JSON**.",
            ]
        )
        self.callout(
            "ok",
            "Selamat, JARVIS siap dipakai!",
            "Anda telah menyelesaikan seluruh langkah pemasangan dan pengenalan dasar. Mulailah dari perintah sederhana di Bab 8, "
            "lalu jelajahi Ollama atau Home Assistant saat sudah nyaman. Simpan berkas **docs/PERINTAH.md** dan halaman Lampiran sebagai teman cepat Anda.",
        )

    # ============================================================ LAMPIRAN
    def appendix(self):
        self.page_title(
            "Lampiran · Lembar Contekan",
            "Satu halaman ringkas untuk dicetak atau disimpan. Semua alamat, perintah cepat, dan solusi kilat ada di sini.",
            record=0,
        )
        x0 = self.l_margin
        # kotak alamat gelap
        y = self.get_y()
        self.rounded(x0, y, self.cw, 23, fill=NAVY, radius=2.8)
        self.tx(x0 + 5.5, y + 4.2, "ALAMAT JARVIS VERSI WEB", style="B", size=7.0, rgb=M_CYAN)
        self.tx(x0 + 5.5, y + 9.4, "http://127.0.0.1:8787/", style="B", size=19.5, rgb=WHITE)
        self.tx(x0 + self.cw - 65, y + 7.0, "APK Android:", size=7.2, rgb=M_TEXT, align="R", w=60)
        self.tx(x0 + self.cw - 65, y + 11.8, "ketuk ikon JARVIS", style="B", size=9.4, rgb=WHITE, align="R", w=60)
        self.tx(x0 + self.cw - 65, y + 17.0, "tanpa jendela server", size=6.6, rgb=M_MUTED, align="R", w=60)
        self.set_y(y + 27.5)

        self.table(
            ["Perangkat", "Cara memulai", "Cara menghentikan"],
            [
                ["Windows", "Klik dua kali **run.bat** di folder JARVIS_AI", "Tutup jendela hitam atau **Ctrl + C**"],
                ["macOS / Linux", "Di Terminal: **cd** ke folder, lalu **./run.sh**", "Tekan **Ctrl + C** atau tutup Terminal"],
                ["Termux (Android)", "Ketik **cd /sdcard/Download/JARVIS_AI** lalu **./run.sh**", "Tekan **Ctrl + C** di Termux"],
                ["APK Android", "Ketuk ikon **JARVIS** di layar utama", "Tutup dari daftar aplikasi terakhir"],
            ],
            widths=[0.18, 0.44, 0.38],
            font_size=8.7,
            lh=4.25,
            gap=3.6,
        )

        self.cards(
            [
                {
                    "tag": "Perintah cepat",
                    "title": "Ketik di chat JARVIS",
                    "body": (
                        "halo jarvis  ·  jam berapa sekarang?\n"
                        "berapa 12 kali 8\n"
                        "status sistem  ·  cuaca hari ini\n"
                        "ingatkan saya 10 menit lagi minum obat\n"
                        "catat beli susu  ·  catatan apa saja?\n"
                        "ingat bahwa saya suka kopi tubruk\n"
                        "nyalakan lampu ruang tamu\n"
                        "atur lampu kamar 50  ·  matikan semua lampu\n"
                        "foto  ·  apa yang kamu lihat?\n"
                        "jelaskan fotosintesis (butuh AI)"
                    ),
                    "accent": TEAL,
                },
                {
                    "tag": "Solusi kilat",
                    "title": "Jika ada kendala",
                    "body": (
                        "**Halaman tidak terbuka** → pastikan jendela hitam/server masih hidup.\n"
                        "**Port 8787 dipakai** → jalankan dengan port 8790.\n"
                        "**Kamera/mikrofon diblokir** → ikon gembok di kiri alamat → izinkan.\n"
                        "**Tidak ada suara** → nyalakan sakelar Suara dan volume.\n"
                        "**Pertanyaan bebas tidak dijawab** → pasang Ollama atau API online (Bab 7).\n"
                        "**APK bermasalah** → gunakan versi web (Bab 3, 4, atau 6).\n"
                        "**Data penting** → Setelan → Data → Ekspor cadangan."
                    ),
                    "accent": AMBER,
                },
            ],
            cols=2,
            gap=4.0,
            body_size=8.85,
            gap_after=3.5,
        )
        self.callout(
            "note",
            "Dokumentasi lain di folder aplikasi",
            "**README.md** merangkum fitur dan cara menjalankan; **docs/PERINTAH.md** memuat daftar perintah lengkap; "
            "**docs/ARSITEKTUR.md** menjelaskan cara kerja teknis untuk yang ingin belajar. Ketiganya dapat dibuka dengan aplikasi teks biasa.",
        )


M_WHITE = (255, 255, 255)


TOC_ENTRIES = [
    (1, "Kenalan dengan JARVIS", "Apa itu JARVIS, apa kemampuannya, jalur pemasangan, dan kamus istilah sederhana."),
    (2, "Menyiapkan Berkas Aplikasi", "Mengekstrak ZIP, memilih lokasi folder, dan memeriksa isi penting sebelum mulai."),
    (3, "Memasang di Windows", "Paling mudah: pasang Python sekali saja, klik dua kali run.bat, lalu buka browser."),
    (4, "Memasang di macOS dan Linux", "Membuka Terminal, berpindah ke folder, dan menjalankan aplikasi dengan run.sh."),
    (5, "Memasang APK Android", "Aplikasi mandiri di HP: salin, pasang, izinkan kamera & mikrofon, lalu coba."),
    (6, "Menjalankan di Termux (Opsional)", "Menjalankan server JARVIS langsung di HP Android tanpa memerlukan komputer."),
    (7, "Menambah Kepintaran (Opsional)", "Ollama, API online, Home Assistant, cuaca, serta pengaturan suara dan kamera."),
    (8, "Cara Memakai JARVIS", "Mengenal layar HUD, chat, suara, kamera, pengingat, rumah pintar, dan cadangan."),
    (9, "Jika Ada Masalah", "Solusi langkah demi langkah untuk pesan galat dan kendala yang paling sering terjadi."),
    (10, "Tanya Jawab & Perawatan", "Pertanyaan umum, cara mengakses dari HP lain, CLI opsional, dan ceklis akhir."),
    (0, "Lampiran: Lembar Contekan", "Alamat penting, contoh perintah, dan solusi kilat dalam satu halaman untuk dicetak."),
]


class FullGuide(Guide):
    def build(self):
        self.cover()
        self.toc(TOC_ENTRIES)
        self.chapter1()
        self.chapter1b()
        self.chapter2()
        self.chapter3()
        self.chapter4()
        self.chapter5()
        self.chapter6()
        self.chapter7()
        self.chapter8()
        self.chapter9()
        self.chapter10()
        self.appendix()


def build_pdf():
    fonts = _font_paths()
    # Tahap 1: cari nomor halaman tiap bab
    probe = FullGuide(fonts)
    probe.build()
    pages = dict(probe.chapter_pages)
    # Tahap 2: susun ulang dengan daftar isi bernomor halaman
    final = FullGuide(fonts, toc_pages=pages)
    final.build()
    OUT_PDF.parent.mkdir(parents=True, exist_ok=True)
    final.output(str(OUT_PDF))
    print(f"PDF dibuat: {OUT_PDF} ({final.page_no()} halaman, {OUT_PDF.stat().st_size / 1024:.1f} KB)")
    return pages


if __name__ == "__main__":
    build_pdf()
