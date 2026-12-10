from __future__ import annotations

from pathlib import Path


PAGE_WIDTH = 595.28
PAGE_HEIGHT = 841.89
MARGIN_X = 48.0
MARGIN_TOP = 52.0
MARGIN_BOTTOM = 48.0
CONTENT_WIDTH = PAGE_WIDTH - (2 * MARGIN_X)

NAVY = (0.063, 0.149, 0.275)
DEEP_NAVY = (0.039, 0.102, 0.196)
SLATE = (0.26, 0.31, 0.38)
MUTED = (0.45, 0.49, 0.56)
GOLD = (0.74, 0.53, 0.15)
LIGHT_GOLD = (0.985, 0.968, 0.930)
BODY_INK = (0.11, 0.13, 0.16)
LIGHT_BG = (0.962, 0.972, 0.986)
ALT_ROW_BG = (0.978, 0.984, 0.992)
BORDER_GRAY = (0.81, 0.84, 0.89)
BULL_GREEN = (0.07, 0.42, 0.24)
BEAR_RED = (0.64, 0.14, 0.14)
BASE_BLUE = (0.10, 0.29, 0.53)
WHITE = (1.0, 1.0, 1.0)


def _normalize_pdf_text(text: str) -> str:
    """Normalize text to WinAnsi (cp1252)-safe characters for standard Type1 PDF fonts."""
    if not text:
        return ""
    replacements = {
        "\u20b9": "Rs. ",
        "\u2014": "--",
        "\u2013": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2022": "*",
        "\u2026": "...",
        "\u00a0": " ",
        "\r\n": "\n",
        "\r": "\n",
    }
    out = str(text)
    for src, dst in replacements.items():
        out = out.replace(src, dst)
    return out.encode("cp1252", errors="replace").decode("cp1252")


def _pdf_escape(text: str) -> str:
    safe = _normalize_pdf_text(text)
    return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _char_unit_width(ch: str, serif: bool = True, bold: bool = False) -> float:
    if ch == " ":
        return 0.26 if serif else 0.28
    if ch in "ilIjtfr.,:;!'|()[]":
        return 0.30 if serif else 0.32
    if ch in "mwMW@%":
        return 0.78 if serif else 0.80
    if ch == "\u00b3":
        return 0.34
    if ch.isupper():
        return (0.68 if bold else 0.64) if serif else (0.70 if bold else 0.66)
    if ch.isdigit():
        return 0.50
    return (0.49 if bold else 0.46) if serif else (0.53 if bold else 0.50)


def _measure_text_width(text: str, font_size: float, font_key: str = "/F3") -> float:
    serif = font_key in ("/F3", "/F4", "/F5")
    bold = font_key in ("/F2", "/F4")
    return sum(_char_unit_width(c, serif=serif, bold=bold) for c in _normalize_pdf_text(text)) * font_size


def _wrap_lines_exact(
    text: str,
    font_size: float,
    max_width: float,
    font_key: str = "/F3",
) -> list[tuple[str, bool]]:
    """Wrap text by measured character width, returning (line, is_paragraph_end) pairs."""
    normalized = _normalize_pdf_text(text)
    out: list[tuple[str, bool]] = []
    space_w = _char_unit_width(" ", serif=(font_key in ("/F3", "/F4", "/F5"))) * font_size

    for paragraph in normalized.split("\n"):
        stripped = paragraph.strip()
        if not stripped:
            out.append(("", True))
            continue

        words = stripped.split()
        cur_words: list[str] = []
        cur_width = 0.0

        for word in words:
            word_w = _measure_text_width(word, font_size, font_key=font_key)
            if not cur_words:
                if word_w <= max_width:
                    cur_words = [word]
                    cur_width = word_w
                else:
                    chunk = ""
                    for ch in word:
                        if _measure_text_width(chunk + ch, font_size, font_key=font_key) > max_width and chunk:
                            out.append((chunk, False))
                            chunk = ch
                        else:
                            chunk += ch
                    cur_words = [chunk] if chunk else []
                    cur_width = _measure_text_width(chunk, font_size, font_key=font_key)
            elif cur_width + space_w + word_w <= max_width:
                cur_words.append(word)
                cur_width += space_w + word_w
            else:
                out.append((" ".join(cur_words), False))
                if word_w <= max_width:
                    cur_words = [word]
                    cur_width = word_w
                else:
                    chunk = ""
                    for ch in word:
                        if _measure_text_width(chunk + ch, font_size, font_key=font_key) > max_width and chunk:
                            out.append((chunk, False))
                            chunk = ch
                        else:
                            chunk += ch
                    cur_words = [chunk] if chunk else []
                    cur_width = _measure_text_width(chunk, font_size, font_key=font_key)

        if cur_words:
            out.append((" ".join(cur_words), True))
    return out


def _signal_color(sig: str) -> tuple[float, float, float]:
    val = str(sig or "").strip().lower()
    if val in ("bullish", "increasing", "positive"):
        return BULL_GREEN
    if val in ("bearish", "decreasing", "negative"):
        return BEAR_RED
    if val in ("mixed", "range"):
        return GOLD
    return MUTED


class _ResearchPaperCanvas:
    """Multi-page institutional PDF 1.4 layout engine with W³ brand emblem."""

    def __init__(self, running_header_left: str, running_header_right: str) -> None:
        self.pages: list[list[str]] = [[]]
        self.y: float = PAGE_HEIGHT - MARGIN_TOP
        self.running_header_left = running_header_left
        self.running_header_right = running_header_right

    def new_page(self) -> None:
        self.pages.append([])
        self.y = PAGE_HEIGHT - MARGIN_TOP
        if len(self.pages) >= 2:
            hdr_y = PAGE_HEIGHT - 29.0
            # Mini W³ crest on running header
            self.draw_w3_badge(MARGIN_X, hdr_y - 3.5, size=14.0)
            self.draw_text_line(
                MARGIN_X + 19.0,
                hdr_y,
                self.running_header_left,
                font_size=7.6,
                font_key="/F2",
                rgb=NAVY,
            )
            rw = _measure_text_width(self.running_header_right, 7.6, font_key="/F1")
            self.draw_text_line(
                PAGE_WIDTH - MARGIN_X - rw,
                hdr_y,
                self.running_header_right,
                font_size=7.6,
                font_key="/F1",
                rgb=MUTED,
            )
            self.draw_line(MARGIN_X, hdr_y - 6.5, PAGE_WIDTH - MARGIN_X, hdr_y - 6.5, rgb=BORDER_GRAY, width=0.55)
            self.draw_line(MARGIN_X, hdr_y - 6.5, MARGIN_X + 46.0, hdr_y - 6.5, rgb=GOLD, width=1.2)
            self.y = hdr_y - 23.0

    def ensure_space(self, needed_height: float) -> None:
        if self.y - needed_height < MARGIN_BOTTOM:
            self.new_page()

    def _emit(self, cmd: str) -> None:
        self.pages[-1].append(cmd)

    def draw_rect(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        fill_rgb: tuple[float, float, float] | None = None,
        stroke_rgb: tuple[float, float, float] | None = None,
        line_width: float = 0.6,
    ) -> None:
        parts = ["q"]
        if fill_rgb is not None:
            parts.append(f"{fill_rgb[0]:.3f} {fill_rgb[1]:.3f} {fill_rgb[2]:.3f} rg")
        if stroke_rgb is not None:
            parts.append(f"{stroke_rgb[0]:.3f} {stroke_rgb[1]:.3f} {stroke_rgb[2]:.3f} RG")
            parts.append(f"{line_width:.2f} w")
        parts.append(f"{x:.2f} {y:.2f} {w:.2f} {h:.2f} re")
        if fill_rgb is not None and stroke_rgb is not None:
            parts.append("B")
        elif fill_rgb is not None:
            parts.append("f")
        else:
            parts.append("S")
        parts.append("Q")
        self._emit(" ".join(parts))

    def draw_line(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        rgb: tuple[float, float, float] = BORDER_GRAY,
        width: float = 0.6,
    ) -> None:
        self._emit(
            f"q {rgb[0]:.3f} {rgb[1]:.3f} {rgb[2]:.3f} RG {width:.2f} w "
            f"{x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S Q"
        )

    def draw_polygon(
        self,
        points: list[tuple[float, float]],
        fill_rgb: tuple[float, float, float] | None = None,
        stroke_rgb: tuple[float, float, float] | None = None,
        line_width: float = 0.8,
    ) -> None:
        if len(points) < 3:
            return
        parts = ["q"]
        if fill_rgb is not None:
            parts.append(f"{fill_rgb[0]:.3f} {fill_rgb[1]:.3f} {fill_rgb[2]:.3f} rg")
        if stroke_rgb is not None:
            parts.append(f"{stroke_rgb[0]:.3f} {stroke_rgb[1]:.3f} {stroke_rgb[2]:.3f} RG")
            parts.append(f"{line_width:.2f} w")
        p0 = points[0]
        parts.append(f"{p0[0]:.2f} {p0[1]:.2f} m")
        for px, py in points[1:]:
            parts.append(f"{px:.2f} {py:.2f} l")
        parts.append("h")
        if fill_rgb is not None and stroke_rgb is not None:
            parts.append("B")
        elif fill_rgb is not None:
            parts.append("f")
        else:
            parts.append("S")
        parts.append("Q")
        self._emit(" ".join(parts))

    def draw_text_line(
        self,
        x: float,
        y: float,
        text: str,
        font_size: float = 10.0,
        font_key: str = "/F3",
        rgb: tuple[float, float, float] = BODY_INK,
        word_spacing: float = 0.0,
    ) -> None:
        escaped = _pdf_escape(text)
        if word_spacing > 0.01:
            self._emit(
                f"BT {font_key} {font_size:.2f} Tf {word_spacing:.3f} Tw {rgb[0]:.3f} {rgb[1]:.3f} {rgb[2]:.3f} rg "
                f"1 0 0 1 {x:.2f} {y:.2f} Tm ({escaped}) Tj 0 Tw ET"
            )
        else:
            self._emit(
                f"BT {font_key} {font_size:.2f} Tf {rgb[0]:.3f} {rgb[1]:.3f} {rgb[2]:.3f} rg "
                f"1 0 0 1 {x:.2f} {y:.2f} Tm ({escaped}) Tj ET"
            )

    def draw_w3_badge(self, x: float, y_bottom: float, size: float = 40.0, caption: str | None = None) -> None:
        """Draw a crisp geometric W³ monogram crest with a chamfered architectural frame."""
        chamfer = size * 0.16
        outer_pts = [
            (x + chamfer, y_bottom),
            (x + size, y_bottom),
            (x + size, y_bottom + size - chamfer),
            (x + size - chamfer, y_bottom + size),
            (x, y_bottom + size),
            (x, y_bottom + chamfer),
        ]
        self.draw_polygon(outer_pts, fill_rgb=DEEP_NAVY, stroke_rgb=GOLD, line_width=max(0.7, size * 0.03))

        # Inner hairline gold accent frame
        pad = size * 0.10
        inner_c = chamfer * 0.72
        inner_pts = [
            (x + pad + inner_c, y_bottom + pad),
            (x + size - pad, y_bottom + pad),
            (x + size - pad, y_bottom + size - pad - inner_c),
            (x + size - pad - inner_c, y_bottom + size - pad),
            (x + pad, y_bottom + size - pad),
            (x + pad, y_bottom + pad + inner_c),
        ]
        self.draw_polygon(inner_pts, fill_rgb=None, stroke_rgb=GOLD, line_width=max(0.4, size * 0.014))

        # Bold 'W' + elevated gold superscript '3'
        w_font = size * 0.50
        sup_font = size * 0.29
        w_x = x + size * 0.17
        w_y = y_bottom + size * 0.27
        sup_x = x + size * 0.68
        sup_y = y_bottom + size * 0.55

        self.draw_text_line(w_x, w_y, "W", font_size=w_font, font_key="/F4", rgb=WHITE)
        self.draw_text_line(sup_x, sup_y, "3", font_size=sup_font, font_key="/F2", rgb=GOLD)

        if caption:
            cw = _measure_text_width(caption, 6.4, font_key="/F2")
            cx = x + (size - cw) / 2.0
            self.draw_text_line(cx, y_bottom - 9.0, caption, font_size=6.4, font_key="/F2", rgb=SLATE)

    def write_paragraph(
        self,
        text: str,
        font_size: float = 9.9,
        font_key: str = "/F3",
        leading: float = 14.0,
        indent: float = 0.0,
        right_pad: float = 0.0,
        rgb: tuple[float, float, float] = BODY_INK,
        space_after: float = 5.0,
        justify: bool = True,
    ) -> None:
        max_w = CONTENT_WIDTH - indent - right_pad
        lines = _wrap_lines_exact(text, font_size=font_size, max_width=max_w, font_key=font_key)
        for line, is_end in lines:
            self.ensure_space(leading + 2)
            if line:
                ws = 0.0
                if justify and not is_end:
                    spaces = line.count(" ")
                    if spaces >= 2:
                        line_w = _measure_text_width(line, font_size, font_key=font_key)
                        slack = max_w - line_w
                        if 0.5 < slack <= (spaces * 3.4):
                            ws = slack / spaces
                self.draw_text_line(
                    MARGIN_X + indent,
                    self.y,
                    line,
                    font_size=font_size,
                    font_key=font_key,
                    rgb=rgb,
                    word_spacing=ws,
                )
            self.y -= leading
        self.y -= space_after

    def write_section_heading(self, num: str, title: str) -> None:
        self.ensure_space(44)
        self.y -= 8.0
        self.draw_text_line(
            MARGIN_X,
            self.y,
            f"{num}  {title.upper()}",
            font_size=11.2,
            font_key="/F2",
            rgb=NAVY,
        )
        self.y -= 5.5
        self.draw_line(MARGIN_X, self.y, PAGE_WIDTH - MARGIN_X, self.y, rgb=NAVY, width=1.1)
        self.draw_line(MARGIN_X, self.y - 2.0, MARGIN_X + 76.0, self.y - 2.0, rgb=GOLD, width=1.6)
        self.y -= 15.0

    def write_subsection_heading(self, title: str, accent_rgb: tuple[float, float, float] = NAVY) -> None:
        self.ensure_space(30)
        self.y -= 3.0
        self.draw_text_line(MARGIN_X, self.y, title, font_size=10.3, font_key="/F4", rgb=accent_rgb)
        self.y -= 13.5

    def write_callout_box(
        self,
        label: str,
        body: str,
        accent_rgb: tuple[float, float, float] = NAVY,
        fill_rgb: tuple[float, float, float] = LIGHT_BG,
        justify: bool = True,
    ) -> None:
        body_text = body or "Not reported in retrieved evidence."
        inner_x = MARGIN_X + 12.0
        inner_w = CONTENT_WIDTH - 22.0
        leading = 13.6
        lines = _wrap_lines_exact(body_text, font_size=9.7, max_width=inner_w, font_key="/F3")

        box_h = 24.0 + max(1, len(lines)) * leading + 8.0
        if box_h <= (PAGE_HEIGHT - MARGIN_TOP - MARGIN_BOTTOM - 20):
            self.ensure_space(box_h + 6.0)
            box_bottom = self.y - box_h + 10.0
            self.draw_rect(MARGIN_X, box_bottom, CONTENT_WIDTH, box_h, fill_rgb=fill_rgb, stroke_rgb=BORDER_GRAY, line_width=0.45)
            self.draw_rect(MARGIN_X, box_bottom, 3.2, box_h, fill_rgb=accent_rgb)

            self.draw_text_line(inner_x, self.y - 4.0, label, font_size=9.0, font_key="/F2", rgb=accent_rgb)
            cur_y = self.y - 19.5
            for line, is_end in lines:
                if line:
                    ws = 0.0
                    if justify and not is_end:
                        spaces = line.count(" ")
                        if spaces >= 2:
                            slack = inner_w - _measure_text_width(line, 9.7, font_key="/F3")
                            if 0.5 < slack <= (spaces * 3.2):
                                ws = slack / spaces
                    self.draw_text_line(inner_x, cur_y, line, font_size=9.7, font_key="/F3", rgb=BODY_INK, word_spacing=ws)
                cur_y -= leading
            self.y = box_bottom - 11.0
        else:
            self.write_subsection_heading(label, accent_rgb=accent_rgb)
            self.write_paragraph(body_text, font_size=9.7, font_key="/F3", leading=leading, indent=8.0, justify=justify)

    def write_two_column_cards(
        self,
        left_title: str,
        left_body: str,
        right_title: str,
        right_body: str,
        left_accent: tuple[float, float, float] = NAVY,
        right_accent: tuple[float, float, float] = GOLD,
        left_fill: tuple[float, float, float] = LIGHT_BG,
        right_fill: tuple[float, float, float] = LIGHT_GOLD,
    ) -> None:
        gap = 10.0
        card_w = (CONTENT_WIDTH - gap) / 2.0
        inner_w = card_w - 20.0
        leading = 12.6

        left_lines = _wrap_lines_exact(left_body or "Not reported in retrieved evidence.", font_size=9.0, max_width=inner_w, font_key="/F3")
        right_lines = _wrap_lines_exact(right_body or "Not reported in retrieved evidence.", font_size=9.0, max_width=inner_w, font_key="/F3")
        max_lines = max(1, len(left_lines), len(right_lines))
        box_h = 25.0 + max_lines * leading + 8.0

        if box_h > (PAGE_HEIGHT - MARGIN_TOP - MARGIN_BOTTOM - 20):
            self.write_callout_box(left_title, left_body, accent_rgb=left_accent, fill_rgb=left_fill)
            self.write_callout_box(right_title, right_body, accent_rgb=right_accent, fill_rgb=right_fill)
            return

        self.ensure_space(box_h + 6.0)
        box_bottom = self.y - box_h + 10.0
        cards = [
            (MARGIN_X, left_title, left_lines, left_accent, left_fill),
            (MARGIN_X + card_w + gap, right_title, right_lines, right_accent, right_fill),
        ]
        for cx, title, lines, accent, fill in cards:
            self.draw_rect(cx, box_bottom, card_w, box_h, fill_rgb=fill, stroke_rgb=BORDER_GRAY, line_width=0.45)
            self.draw_rect(cx, box_bottom + box_h - 2.6, card_w, 2.6, fill_rgb=accent)
            self.draw_text_line(cx + 10.0, self.y - 5.0, title, font_size=8.4, font_key="/F2", rgb=accent)
            cy = self.y - 20.0
            for line, _ in lines:
                if line:
                    self.draw_text_line(cx + 10.0, cy, line, font_size=9.0, font_key="/F3", rgb=BODY_INK)
                cy -= leading
        self.y = box_bottom - 12.0

    def write_two_column_bullets(
        self,
        left_title: str,
        left_items: list[str],
        right_title: str,
        right_items: list[str],
        left_accent: tuple[float, float, float] = BULL_GREEN,
        right_accent: tuple[float, float, float] = BEAR_RED,
    ) -> None:
        gap = 12.0
        col_w = (CONTENT_WIDTH - gap) / 2.0
        inner_w = col_w - 18.0
        leading = 12.2

        def _prep(items: list[str]) -> list[str]:
            lines_out: list[str] = []
            for item in items:
                wrapped = _wrap_lines_exact(f"*  {item}", font_size=8.9, max_width=inner_w, font_key="/F3")
                for ln, _ in wrapped:
                    lines_out.append(ln)
                lines_out.append("")
            if lines_out and lines_out[-1] == "":
                lines_out.pop()
            return lines_out or ["*  None reported."]

        l_lines = _prep(left_items)
        r_lines = _prep(right_items)
        max_lines = max(len(l_lines), len(r_lines))
        box_h = 26.0 + max_lines * leading + 8.0

        if box_h > (PAGE_HEIGHT - MARGIN_TOP - MARGIN_BOTTOM - 20):
            self.write_subsection_heading(left_title, accent_rgb=left_accent)
            for item in left_items:
                self.write_paragraph(f"*  {item}", font_size=9.2, indent=10.0, space_after=2.5)
            self.write_subsection_heading(right_title, accent_rgb=right_accent)
            for item in right_items:
                self.write_paragraph(f"*  {item}", font_size=9.2, indent=10.0, space_after=2.5)
            return

        self.ensure_space(box_h + 6.0)
        box_bottom = self.y - box_h + 10.0
        for cx, title, lines, accent in (
            (MARGIN_X, left_title, l_lines, left_accent),
            (MARGIN_X + col_w + gap, right_title, r_lines, right_accent),
        ):
            self.draw_rect(cx, box_bottom, col_w, box_h, fill_rgb=ALT_ROW_BG, stroke_rgb=BORDER_GRAY, line_width=0.45)
            self.draw_rect(cx, box_bottom, 2.8, box_h, fill_rgb=accent)
            self.draw_text_line(cx + 10.0, self.y - 4.5, title, font_size=8.8, font_key="/F2", rgb=accent)
            cy = self.y - 19.5
            for ln in lines:
                if ln:
                    self.draw_text_line(cx + 10.0, cy, ln, font_size=8.9, font_key="/F3", rgb=BODY_INK)
                    cy -= leading
                else:
                    cy -= 3.5
        self.y = box_bottom - 12.0

    def draw_table(
        self,
        headers: list[str],
        col_widths: list[float],
        rows: list[list[tuple[str, str, tuple[float, float, float]]]],
        caption: str | None = None,
    ) -> None:
        """Draw a ruled academic table with page-break header repetition."""
        if caption:
            self.ensure_space(56)
            self.draw_text_line(MARGIN_X, self.y, caption, font_size=9.0, font_key="/F2", rgb=SLATE)
            self.y -= 12.0

        header_h = 22.0

        def _draw_header() -> None:
            self.ensure_space(header_h + 26.0)
            top_y = self.y + 8.0
            bottom_y = top_y - header_h
            self.draw_rect(MARGIN_X, bottom_y, sum(col_widths), header_h, fill_rgb=NAVY)
            self.draw_line(MARGIN_X, bottom_y, MARGIN_X + sum(col_widths), bottom_y, rgb=GOLD, width=1.2)
            cx = MARGIN_X
            for title, w in zip(headers, col_widths):
                self.draw_text_line(cx + 6.0, bottom_y + 7.5, title, font_size=8.4, font_key="/F2", rgb=WHITE)
                cx += w
            self.y = bottom_y

        _draw_header()
        pad_x = 6.0
        pad_y = 6.0
        row_leading = 12.2

        for r_idx, row in enumerate(rows):
            wrapped_cells: list[tuple[list[tuple[str, bool]], str, tuple[float, float, float]]] = []
            max_lines = 1
            for (cell_text, fkey, rgb), w in zip(row, col_widths):
                lines = _wrap_lines_exact(cell_text or "-", font_size=8.8, max_width=w - (2 * pad_x), font_key=fkey)
                if not lines:
                    lines = [("-", True)]
                max_lines = max(max_lines, len(lines))
                wrapped_cells.append((lines, fkey, rgb))

            row_h = (max_lines * row_leading) + (2 * pad_y)
            if self.y - row_h < MARGIN_BOTTOM:
                self.new_page()
                _draw_header()

            row_top = self.y
            row_bottom = row_top - row_h
            if r_idx % 2 == 1:
                self.draw_rect(MARGIN_X, row_bottom, sum(col_widths), row_h, fill_rgb=ALT_ROW_BG)
            self.draw_line(MARGIN_X, row_bottom, MARGIN_X + sum(col_widths), row_bottom, rgb=BORDER_GRAY, width=0.5)

            cx = MARGIN_X
            for col_i, ((lines, fkey, rgb), w) in enumerate(zip(wrapped_cells, col_widths)):
                if col_i > 0:
                    self.draw_line(cx, row_bottom, cx, row_top, rgb=BORDER_GRAY, width=0.35)
                cy = row_top - pad_y - 8.5
                for line, _ in lines:
                    if line:
                        self.draw_text_line(cx + pad_x, cy, line, font_size=8.8, font_key=fkey, rgb=rgb)
                    cy -= row_leading
                cx += w

            self.y = row_bottom

        self.draw_line(MARGIN_X, self.y, MARGIN_X + sum(col_widths), self.y, rgb=NAVY, width=0.9)
        self.y -= 14.0

    def build_pdf_bytes(self, footer_note: str) -> bytes:
        total_pages = len(self.pages)
        for idx, page_cmds in enumerate(self.pages, start=1):
            footer_y = 23.0
            page_cmds.append(
                f"q {BORDER_GRAY[0]:.3f} {BORDER_GRAY[1]:.3f} {BORDER_GRAY[2]:.3f} RG 0.5 w "
                f"{MARGIN_X:.2f} {footer_y + 11:.2f} m {PAGE_WIDTH - MARGIN_X:.2f} {footer_y + 11:.2f} l S Q"
            )
            page_cmds.append(
                f"BT /F2 7.6 Tf {NAVY[0]:.3f} {NAVY[1]:.3f} {NAVY[2]:.3f} rg "
                f"1 0 0 1 {MARGIN_X:.2f} {footer_y:.2f} Tm ({_pdf_escape('W\u00b3')}) Tj ET"
            )
            note_x = MARGIN_X + 16.0
            page_cmds.append(
                f"BT /F1 7.6 Tf {MUTED[0]:.3f} {MUTED[1]:.3f} {MUTED[2]:.3f} rg "
                f"1 0 0 1 {note_x:.2f} {footer_y:.2f} Tm ({_pdf_escape(footer_note)}) Tj ET"
            )
            page_label = f"Page {idx} of {total_pages}"
            pw = _measure_text_width(page_label, 7.6, font_key="/F2")
            page_cmds.append(
                f"BT /F2 7.6 Tf {SLATE[0]:.3f} {SLATE[1]:.3f} {SLATE[2]:.3f} rg "
                f"1 0 0 1 {PAGE_WIDTH - MARGIN_X - pw:.2f} {footer_y:.2f} Tm ({_pdf_escape(page_label)}) Tj ET"
            )

        objects: list[bytes] = []
        # 1: Catalog, 2: Pages, 3-7: Standard Type1 Fonts (/F1..F5)
        objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")

        page_obj_ids: list[int] = []
        next_id = 8
        page_entries: list[tuple[int, int, bytes]] = []
        for page_cmds in self.pages:
            content_bytes = "\n".join(page_cmds).encode("cp1252", errors="replace")
            page_id = next_id
            content_id = next_id + 1
            next_id += 2
            page_obj_ids.append(page_id)
            page_entries.append((page_id, content_id, content_bytes))

        kids_str = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
        objects.append(f"<< /Type /Pages /Kids [{kids_str}] /Count {len(page_obj_ids)} >>".encode("ascii"))
        objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
        objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
        objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Times-Roman /Encoding /WinAnsiEncoding >>")
        objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Times-Bold /Encoding /WinAnsiEncoding >>")
        objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Times-Italic /Encoding /WinAnsiEncoding >>")

        font_res = "/F1 3 0 R /F2 4 0 R /F3 5 0 R /F4 6 0 R /F5 7 0 R"
        for _, content_id, content_bytes in page_entries:
            page_dict = (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_WIDTH:.2f} {PAGE_HEIGHT:.2f}] "
                f"/Resources << /Font << {font_res} >> >> /Contents {content_id} 0 R >>"
            ).encode("ascii")
            stream_obj = (
                f"<< /Length {len(content_bytes)} >>\nstream\n".encode("ascii")
                + content_bytes
                + b"\nendstream"
            )
            objects.append(page_dict)
            objects.append(stream_obj)

        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets: list[int] = [0]
        for idx, obj_body in enumerate(objects, start=1):
            offsets.append(len(out))
            out.extend(f"{idx} 0 obj\n".encode("ascii"))
            out.extend(obj_body)
            out.extend(b"\nendobj\n")

        xref_pos = len(out)
        out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
        out.extend(b"0000000000 65535 f \n")
        for off in offsets[1:]:
            out.extend(f"{off:010d} 00000 n \n".encode("ascii"))

        out.extend(
            (
                f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
                f"startxref\n{xref_pos}\n%%EOF\n"
            ).encode("ascii")
        )
        return bytes(out)


def generate_daily_pdf(artifact: dict, output_path: Path | str) -> Path:
    """Render an institutional-grade W³ Indian Bitumen Macro & Commodity Research Monograph PDF."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    as_of = artifact.get("as_of_date") or str(artifact.get("started_at", ""))[:10] or "unknown"
    horizon = artifact.get("horizon", "1M")
    custom_focus = (artifact.get("custom_focus") or "").strip()

    is_macro_mode = "macro_research" in artifact or "storage_research" not in artifact
    research = (artifact.get("macro_research") if is_macro_mode else artifact.get("storage_research")) or {}
    impact = artifact.get("commodity_impact") or {}

    demand_bias = str(impact.get("demand_bias") or "unclear").upper()
    price_bias = str(impact.get("commodity_price_bias") or "unclear").upper()
    confidence = int(impact.get("confidence") or 0)

    if is_macro_mode:
        kicker = "W\u00b3 COMMODITY & MACRO INTELLIGENCE   |   INDIA BITUMEN DESK"
        paper_title = "US Dollar (USD/INR) & Petroleum Pricing Impact on the Indian Bitumen Market"
        subtitle = (
            f"Macro-to-Commodity Transmission Analysis: FX, Crude & PSU Pricing (Focus: {custom_focus})"
            if custom_focus
            else "Empirical Analysis of USD/INR Pass-Through, Crude & HSFO Benchmarks, Import Parity, and PSU Bitumen Pricing"
        )
        running_left = "W\u00b3 INDIA BITUMEN FX & PETROLEUM RESEARCH MONOGRAPH"
        sec1_title = "Macro & Petroleum Drivers: What, How & Future Impact"
        sec1_sub1 = "1.1  WHAT -- Observed USD/INR, Crude/HSFO & Indian Bitumen Revisions"
        sec1_sub2 = "1.2  HOW -- Currency Pass-Through, Import Parity & Refinery Transmission"
        sec1_sub3 = "1.3  FUTURE IMPACT -- Indian Paving Demand & Commodity Price Trajectory"
        sec3_title = "FX, Petroleum & Bitumen Market Developments"
        table2_caption = "Table 2: Summary of Researched USD/INR, Petroleum & Indian Bitumen Pricing Drivers"
        table2_col_hdr = "Driver Category"
        default_item_cat = "Macro / Pricing"
    else:
        kicker = "W\u00b3 COMMODITY INFRASTRUCTURE RESEARCH   |   BITUMEN STORAGE & PRICING"
        paper_title = "Bitumen Storage Devices, Heated Tankage Infrastructure, and Commodity Market Impact"
        subtitle = (
            f"Empirical Synthesis of Storage Technology & Tankage Developments (Focus: {custom_focus})"
            if custom_focus
            else "Empirical Synthesis of Storage Technology, Terminal Tankage & Transmission to Bitumen Demand and Pricing"
        )
        running_left = "W\u00b3 BITUMEN STORAGE & COMMODITY RESEARCH MONOGRAPH"
        sec1_title = "Storage Device Research: What, How & Future Impact"
        sec1_sub1 = "1.1  WHAT -- Latest Storage Device & Tankage Developments"
        sec1_sub2 = "1.2  HOW -- Thermodynamic, Operational & Logistics Transmission"
        sec1_sub3 = "1.3  FUTURE IMPACT -- Demand Elasticity & Commodity Price Trajectory"
        sec3_title = "Storage Device Developments & Field Case Briefs"
        table2_caption = "Table 2: Summary of Researched Bitumen Storage Device & Tankage Developments"
        table2_col_hdr = "Equipment / Asset"
        default_item_cat = "Storage Device"

    canvas = _ResearchPaperCanvas(
        running_header_left=running_left,
        running_header_right=f"{as_of}   |   {horizon} HORIZON",
    )

    # --- Editorial Masthead with W³ Vector Crest ---
    top_y = canvas.y + 12.0
    canvas.draw_rect(MARGIN_X, top_y, CONTENT_WIDTH, 4.2, fill_rgb=DEEP_NAVY)
    canvas.draw_rect(MARGIN_X, top_y - 2.2, CONTENT_WIDTH, 1.3, fill_rgb=GOLD)

    badge_size = 44.0
    badge_x = PAGE_WIDTH - MARGIN_X - badge_size
    badge_y = top_y - 54.0
    canvas.draw_w3_badge(badge_x, badge_y, size=badge_size, caption="W\u00b3 RESEARCH")

    title_max_w = CONTENT_WIDTH - badge_size - 16.0
    canvas.y = top_y - 16.0
    canvas.draw_text_line(
        MARGIN_X,
        canvas.y,
        kicker,
        font_size=8.0,
        font_key="/F2",
        rgb=GOLD,
    )
    canvas.y -= 19.0

    for tline, _ in _wrap_lines_exact(paper_title, font_size=16.8, max_width=title_max_w, font_key="/F4"):
        canvas.draw_text_line(MARGIN_X, canvas.y, tline, font_size=16.8, font_key="/F4", rgb=DEEP_NAVY)
        canvas.y -= 20.5

    canvas.y = min(canvas.y, badge_y - 14.0)
    for sline, _ in _wrap_lines_exact(subtitle, font_size=9.8, max_width=CONTENT_WIDTH, font_key="/F5"):
        canvas.draw_text_line(MARGIN_X, canvas.y, sline, font_size=9.8, font_key="/F5", rgb=SLATE)
        canvas.y -= 13.0

    canvas.y -= 5.0

    # --- 4-Column Executive KPI Strip ---
    kpi_h = 38.0
    kpi_bottom = canvas.y - kpi_h + 6.0
    col_w = CONTENT_WIDTH / 4.0
    canvas.draw_rect(MARGIN_X, kpi_bottom, CONTENT_WIDTH, kpi_h, fill_rgb=LIGHT_BG, stroke_rgb=BORDER_GRAY, line_width=0.6)
    canvas.draw_rect(MARGIN_X, kpi_bottom + kpi_h - 2.0, CONTENT_WIDTH, 2.0, fill_rgb=NAVY)
    kpis = [
        ("PUBLICATION DATE", as_of, DEEP_NAVY),
        ("ANALYSIS HORIZON", f"{horizon} Forward", DEEP_NAVY),
        ("INDIA DEMAND BIAS", demand_bias, _signal_color(demand_bias)),
        ("BITUMEN PRICE BIAS", f"{price_bias} ({confidence}% conf.)", _signal_color(price_bias)),
    ]
    for i, (k_lbl, k_val, k_rgb) in enumerate(kpis):
        kx = MARGIN_X + i * col_w
        if i > 0:
            canvas.draw_line(kx, kpi_bottom + 5.0, kx, kpi_bottom + kpi_h - 6.0, rgb=BORDER_GRAY, width=0.5)
        canvas.draw_text_line(kx + 8.0, kpi_bottom + 23.0, k_lbl, font_size=7.1, font_key="/F2", rgb=MUTED)
        canvas.draw_text_line(kx + 8.0, kpi_bottom + 8.5, k_val, font_size=9.4, font_key="/F2", rgb=k_rgb)

    canvas.y = kpi_bottom - 14.0

    # --- Abstract ---
    abstract_text = research.get("executive_summary") or "No executive abstract was synthesized for this run."
    canvas.write_callout_box("EXECUTIVE ABSTRACT", abstract_text, accent_rgb=DEEP_NAVY, fill_rgb=LIGHT_BG, justify=True)

    # --- Macro Baseline Cards (FX & Petroleum) ---
    if is_macro_mode:
        fx_snap = research.get("usd_inr_snapshot") or "USD/INR spot details not present in retrieved evidence."
        petrol_snap = research.get("petroleum_benchmark_snapshot") or "Crude/HSFO benchmark figures not present in retrieved evidence."
        canvas.write_two_column_cards(
            "USD / INR EXCHANGE RATE BASELINE",
            fx_snap,
            "PETROLEUM & CRUDE BENCHMARKS",
            petrol_snap,
            left_accent=BASE_BLUE,
            right_accent=GOLD,
            left_fill=LIGHT_BG,
            right_fill=LIGHT_GOLD,
        )

    # --- Section 1: What / How / Future Impact ---
    canvas.write_section_heading("1.", sec1_title)
    canvas.write_callout_box(sec1_sub1, research.get("what_summary") or "", accent_rgb=DEEP_NAVY, fill_rgb=LIGHT_BG)
    canvas.write_callout_box(sec1_sub2, research.get("how_summary") or "", accent_rgb=BASE_BLUE, fill_rgb=LIGHT_BG)
    canvas.write_callout_box(sec1_sub3, research.get("future_impact_summary") or "", accent_rgb=GOLD, fill_rgb=LIGHT_GOLD)

    # --- Section 2: Demand & Commodity Price Outlook ---
    canvas.write_section_heading("2.", "Impact on Indian Bitumen Demand & Commodity Pricing")

    canvas.write_subsection_heading(
        f"2.1  Aggregate Indian Bitumen Demand Outlook (Signal: {demand_bias})",
        accent_rgb=_signal_color(demand_bias),
    )
    canvas.write_paragraph(impact.get("demand_outlook_summary") or "Not reported.", font_size=9.9, font_key="/F3")

    mechanisms = impact.get("demand_mechanisms") or []
    if mechanisms:
        canvas.write_paragraph("Primary Demand Transmission Channels:", font_size=9.2, font_key="/F2", rgb=SLATE, space_after=3.0, justify=False)
        for idx, mech in enumerate(mechanisms, start=1):
            canvas.write_paragraph(f"{idx}.  {mech}", font_size=9.5, font_key="/F3", indent=12.0, space_after=3.0)

    canvas.write_subsection_heading(
        f"2.2  Bitumen Commodity Price Transmission (Signal: {price_bias})",
        accent_rgb=_signal_color(price_bias),
    )
    canvas.write_callout_box("WHAT -- Observed FX, Crude & Bitumen Price Baseline", impact.get("commodity_price_what") or "", accent_rgb=DEEP_NAVY)
    canvas.write_callout_box("HOW -- Dollar & Petroleum-to-Bitumen Pass-Through", impact.get("commodity_price_how") or "", accent_rgb=BASE_BLUE)
    canvas.write_callout_box("FUTURE IMPACT -- Forward INR/MT Price & Spread Trajectory", impact.get("commodity_price_future_impact") or "", accent_rgb=GOLD, fill_rgb=LIGHT_GOLD)

    obs_prices = impact.get("observed_reference_prices") or []
    if obs_prices:
        price_rows = [[(p, "/F3", BODY_INK)] for p in obs_prices]
        canvas.draw_table(
            headers=["Observed Reference FX, Crude & Bitumen Benchmarks (Strictly Grounded)"],
            col_widths=[CONTENT_WIDTH],
            rows=price_rows,
        )

    # Table 1: Scenario Matrix
    scenario_rows = [
        [("BEAR CASE", "/F2", BEAR_RED), (impact.get("scenario_bear") or "Not reported.", "/F3", BODY_INK)],
        [("BASE CASE", "/F2", BASE_BLUE), (impact.get("scenario_base") or "Not reported.", "/F3", BODY_INK)],
        [("BULL CASE", "/F2", BULL_GREEN), (impact.get("scenario_bull") or "Not reported.", "/F3", BODY_INK)],
    ]
    canvas.draw_table(
        headers=["Scenario", f"Indian Bitumen Demand & Commodity Price Trajectory ({horizon} Horizon)"],
        col_widths=[86.0, CONTENT_WIDTH - 86.0],
        rows=scenario_rows,
        caption=f"Table 1: Scenario Matrix -- Indian Bitumen Demand & Price Outlook (Confidence: {confidence}%)",
    )

    catalysts = impact.get("key_catalysts") or []
    invalidations = impact.get("invalidation_triggers") or []
    if catalysts or invalidations:
        canvas.write_subsection_heading("2.3  Monitorable Catalysts & Thesis Invalidation Triggers")
        canvas.write_two_column_bullets(
            "KEY CATALYSTS",
            catalysts,
            "INVALIDATION TRIGGERS",
            invalidations,
            left_accent=BULL_GREEN,
            right_accent=BEAR_RED,
        )

    # --- Section 3: News & Driver Briefs ---
    news_items = research.get("news_items") or []
    if news_items:
        canvas.write_section_heading("3.", f"{sec3_title} ({len(news_items)})")
        summary_rows = []
        for idx, item in enumerate(news_items, start=1):
            d_sig = str(item.get("demand_signal") or "unclear").upper()
            p_sig = str(item.get("price_signal") or "unclear").upper()
            cat_val = item.get("driver_category") or item.get("device_or_infrastructure_type") or default_item_cat
            summary_rows.append(
                [
                    (str(idx), "/F2", DEEP_NAVY),
                    (item.get("headline") or f"Development {idx}", "/F3", BODY_INK),
                    (cat_val, "/F3", SLATE),
                    (d_sig, "/F2", _signal_color(d_sig)),
                    (p_sig, "/F2", _signal_color(p_sig)),
                    (str(item.get("published_date") or "unknown")[:16], "/F1", MUTED),
                ]
            )
        canvas.draw_table(
            headers=["#", "Headline", table2_col_hdr, "Demand", "Price", "Published"],
            col_widths=[22.0, 184.0, 102.0, 62.0, 62.0, CONTENT_WIDTH - 432.0],
            rows=summary_rows,
            caption=table2_caption,
        )

        for idx, item in enumerate(news_items, start=1):
            canvas.ensure_space(88)
            headline = item.get("headline") or f"Development {idx}"
            cat_val = item.get("driver_category") or item.get("device_or_infrastructure_type") or default_item_cat
            d_sig = str(item.get("demand_signal") or "unclear").upper()
            p_sig = str(item.get("price_signal") or "unclear").upper()

            canvas.write_subsection_heading(f"3.{idx}  {headline}", accent_rgb=DEEP_NAVY)
            meta_line = (
                f"Driver: {cat_val}   |   Demand: {d_sig}   |   "
                f"Price: {p_sig}   |   Published: {item.get('published_date') or 'unknown'}"
            )
            canvas.write_paragraph(meta_line, font_size=8.1, font_key="/F2", leading=11.0, indent=6.0, rgb=MUTED, space_after=4.0, justify=False)
            canvas.write_paragraph(f"What: {item.get('what') or ''}", font_size=9.5, font_key="/F3", indent=8.0, space_after=3.0)
            canvas.write_paragraph(f"How: {item.get('how') or ''}", font_size=9.5, font_key="/F3", indent=8.0, space_after=3.0)
            canvas.write_paragraph(f"Future Impact: {item.get('future_impact') or ''}", font_size=9.5, font_key="/F3", indent=8.0, space_after=2.5)
            canvas.write_paragraph(
                f"Source: {item.get('source_url') or 'unknown'}",
                font_size=8.1,
                font_key="/F5",
                indent=8.0,
                rgb=MUTED,
                space_after=8.0,
                justify=False,
            )

    # --- Section 4: Contradictions & Data Gaps ---
    contradictions = impact.get("contradictions") or []
    gaps = list(dict.fromkeys(list(research.get("data_gaps") or []) + list(impact.get("data_gaps") or [])))
    if contradictions or gaps:
        canvas.write_section_heading("4.", "Methodological Limitations, Contradictions & Data Gaps")
        if contradictions:
            canvas.write_subsection_heading("4.1  Cross-Source Contradictions & Divergences")
            for item in contradictions:
                canvas.write_paragraph(f"*  {item}", font_size=9.3, font_key="/F3", indent=10.0, space_after=2.5)
        if gaps:
            canvas.write_subsection_heading("4.2  Observed Data Gaps & Excluded Undated Materials")
            for g in gaps:
                canvas.write_paragraph(f"*  {g}", font_size=9.3, font_key="/F3", indent=10.0, space_after=2.5)

    # --- Section 5: References ---
    evidence = research.get("evidence") or []
    if evidence:
        canvas.write_section_heading("5.", "References & Verified Evidence")
        for idx, ev in enumerate(evidence, start=1):
            pub = ev.get("published_date") or "unknown"
            ret = str(ev.get("retrieved_at") or "")[:19]
            url = ev.get("source_url") or ""
            claim = ev.get("claim") or ""
            canvas.write_paragraph(
                f"[{idx}]  {claim} (Published: {pub}; Retrieved: {ret} UTC) -- {url}",
                font_size=8.5,
                font_key="/F3",
                leading=11.8,
                indent=6.0,
                rgb=SLATE,
                space_after=4.0,
                justify=False,
            )

    pdf_bytes = canvas.build_pdf_bytes(
        f"Research Monograph ({as_of})  |  India Bitumen Macro & Pricing Desk  --  Research synthesis only, not financial advice."
    )
    output_path.write_bytes(pdf_bytes)
    return output_path
