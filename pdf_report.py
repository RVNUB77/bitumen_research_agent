from __future__ import annotations

from pathlib import Path


PAGE_WIDTH = 595.28
PAGE_HEIGHT = 841.89
MARGIN_X = 50.0
MARGIN_TOP = 54.0
MARGIN_BOTTOM = 50.0
CONTENT_WIDTH = PAGE_WIDTH - (2 * MARGIN_X)

NAVY = (0.067, 0.165, 0.290)
SLATE = (0.28, 0.33, 0.40)
MUTED = (0.45, 0.49, 0.55)
GOLD = (0.71, 0.50, 0.14)
BODY_INK = (0.12, 0.14, 0.17)
LIGHT_BG = (0.960, 0.970, 0.985)
ALT_ROW_BG = (0.976, 0.982, 0.990)
BORDER_GRAY = (0.81, 0.84, 0.89)
BULL_GREEN = (0.07, 0.40, 0.22)
BEAR_RED = (0.62, 0.14, 0.14)
BASE_BLUE = (0.10, 0.27, 0.49)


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
                    # Break an overlong URL or token safely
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
    """Multi-page editorial PDF 1.4 layout engine using standard Type1 fonts."""

    def __init__(self, running_header: str) -> None:
        self.pages: list[list[str]] = [[]]
        self.y: float = PAGE_HEIGHT - MARGIN_TOP
        self.running_header = running_header

    def new_page(self) -> None:
        self.pages.append([])
        self.y = PAGE_HEIGHT - MARGIN_TOP
        if len(self.pages) >= 2:
            hdr_y = PAGE_HEIGHT - 30.0
            self.draw_text_line(
                MARGIN_X,
                hdr_y,
                self.running_header,
                font_size=7.8,
                font_key="/F1",
                rgb=MUTED,
            )
            self.draw_line(MARGIN_X, hdr_y - 5.0, PAGE_WIDTH - MARGIN_X, hdr_y - 5.0, rgb=BORDER_GRAY, width=0.5)
            self.y = hdr_y - 22.0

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

    def write_paragraph(
        self,
        text: str,
        font_size: float = 10.0,
        font_key: str = "/F3",
        leading: float = 14.2,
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
            font_size=11.5,
            font_key="/F2",
            rgb=NAVY,
        )
        self.y -= 5.0
        self.draw_line(MARGIN_X, self.y, PAGE_WIDTH - MARGIN_X, self.y, rgb=NAVY, width=1.1)
        self.draw_line(MARGIN_X, self.y - 2.0, MARGIN_X + 72.0, self.y - 2.0, rgb=GOLD, width=1.5)
        self.y -= 15.0

    def write_subsection_heading(self, title: str, accent_rgb: tuple[float, float, float] = NAVY) -> None:
        self.ensure_space(30)
        self.y -= 3.0
        self.draw_text_line(MARGIN_X, self.y, title, font_size=10.5, font_key="/F4", rgb=accent_rgb)
        self.y -= 14.0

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
        leading = 13.8
        lines = _wrap_lines_exact(body_text, font_size=9.8, max_width=inner_w, font_key="/F3")

        box_h = 24.0 + max(1, len(lines)) * leading + 8.0
        if box_h <= (PAGE_HEIGHT - MARGIN_TOP - MARGIN_BOTTOM - 20):
            self.ensure_space(box_h + 6.0)
            box_bottom = self.y - box_h + 10.0
            self.draw_rect(MARGIN_X, box_bottom, CONTENT_WIDTH, box_h, fill_rgb=fill_rgb, stroke_rgb=BORDER_GRAY, line_width=0.4)
            self.draw_rect(MARGIN_X, box_bottom, 3.2, box_h, fill_rgb=accent_rgb)

            self.draw_text_line(inner_x, self.y - 4.0, label, font_size=9.2, font_key="/F2", rgb=accent_rgb)
            cur_y = self.y - 20.0
            for line, is_end in lines:
                if line:
                    ws = 0.0
                    if justify and not is_end:
                        spaces = line.count(" ")
                        if spaces >= 2:
                            slack = inner_w - _measure_text_width(line, 9.8, font_key="/F3")
                            if 0.5 < slack <= (spaces * 3.2):
                                ws = slack / spaces
                    self.draw_text_line(inner_x, cur_y, line, font_size=9.8, font_key="/F3", rgb=BODY_INK, word_spacing=ws)
                cur_y -= leading
            self.y = box_bottom - 12.0
        else:
            # Very long block: render with subsection header + normal paginated justified prose
            self.write_subsection_heading(label, accent_rgb=accent_rgb)
            self.write_paragraph(body_text, font_size=9.8, font_key="/F3", leading=leading, indent=8.0, justify=justify)

    def draw_table(
        self,
        headers: list[str],
        col_widths: list[float],
        rows: list[list[tuple[str, str, tuple[float, float, float]]]],
        caption: str | None = None,
    ) -> None:
        """Draw a ruled academic table with page-break header repetition.
        Each cell is (text, font_key, rgb).
        """
        if caption:
            self.ensure_space(48)
            self.draw_text_line(MARGIN_X, self.y, caption, font_size=9.2, font_key="/F2", rgb=SLATE)
            self.y -= 12.0

        header_h = 22.0

        def _draw_header() -> None:
            self.ensure_space(header_h + 24.0)
            top_y = self.y + 8.0
            bottom_y = top_y - header_h
            self.draw_rect(MARGIN_X, bottom_y, sum(col_widths), header_h, fill_rgb=NAVY)
            cx = MARGIN_X
            for title, w in zip(headers, col_widths):
                self.draw_text_line(cx + 6.0, bottom_y + 7.5, title, font_size=8.6, font_key="/F2", rgb=(1.0, 1.0, 1.0))
                cx += w
            self.y = bottom_y

        _draw_header()
        pad_x = 6.0
        pad_y = 6.0
        row_leading = 12.4

        for r_idx, row in enumerate(rows):
            wrapped_cells: list[tuple[list[tuple[str, bool]], str, tuple[float, float, float]]] = []
            max_lines = 1
            for (cell_text, fkey, rgb), w in zip(row, col_widths):
                lines = _wrap_lines_exact(cell_text or "-", font_size=8.9, max_width=w - (2 * pad_x), font_key=fkey)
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
            for (lines, fkey, rgb), w in zip(wrapped_cells, col_widths):
                cy = row_top - pad_y - 8.5
                for line, _ in lines:
                    if line:
                        self.draw_text_line(cx + pad_x, cy, line, font_size=8.9, font_key=fkey, rgb=rgb)
                    cy -= row_leading
                cx += w

            self.y = row_bottom

        self.draw_line(MARGIN_X, self.y, MARGIN_X + sum(col_widths), self.y, rgb=NAVY, width=0.8)
        self.y -= 14.0

    def build_pdf_bytes(self, footer_note: str) -> bytes:
        total_pages = len(self.pages)
        for idx, page_cmds in enumerate(self.pages, start=1):
            footer_y = 24.0
            page_cmds.append(
                f"q {BORDER_GRAY[0]:.3f} {BORDER_GRAY[1]:.3f} {BORDER_GRAY[2]:.3f} RG 0.5 w "
                f"{MARGIN_X:.2f} {footer_y + 11:.2f} m {PAGE_WIDTH - MARGIN_X:.2f} {footer_y + 11:.2f} l S Q"
            )
            page_cmds.append(
                f"BT /F1 7.8 Tf {MUTED[0]:.3f} {MUTED[1]:.3f} {MUTED[2]:.3f} rg "
                f"1 0 0 1 {MARGIN_X:.2f} {footer_y:.2f} Tm ({_pdf_escape(footer_note)}) Tj ET"
            )
            page_label = f"Page {idx} of {total_pages}"
            page_cmds.append(
                f"BT /F1 7.8 Tf {MUTED[0]:.3f} {MUTED[1]:.3f} {MUTED[2]:.3f} rg "
                f"1 0 0 1 {PAGE_WIDTH - MARGIN_X - 48:.2f} {footer_y:.2f} Tm ({_pdf_escape(page_label)}) Tj ET"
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
    """Render a publication-grade Bitumen Storage & Commodity Research Paper PDF."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    as_of = artifact.get("as_of_date") or str(artifact.get("started_at", ""))[:10] or "unknown"
    horizon = artifact.get("horizon", "1M")
    custom_focus = (artifact.get("custom_focus") or "").strip()
    research = artifact.get("storage_research") or {}
    impact = artifact.get("commodity_impact") or {}

    demand_bias = str(impact.get("demand_bias") or "unclear").upper()
    price_bias = str(impact.get("commodity_price_bias") or "unclear").upper()
    confidence = int(impact.get("confidence") or 0)

    canvas = _ResearchPaperCanvas(
        running_header=f"BITUMEN STORAGE & COMMODITY RESEARCH MONOGRAPH   |   {as_of}   |   HORIZON: {horizon}"
    )

    # --- Editorial Masthead ---
    top_y = canvas.y + 12.0
    canvas.draw_rect(MARGIN_X, top_y, CONTENT_WIDTH, 4.0, fill_rgb=NAVY)
    canvas.draw_rect(MARGIN_X, top_y - 2.0, CONTENT_WIDTH, 1.2, fill_rgb=GOLD)
    canvas.y = top_y - 16.0

    canvas.draw_text_line(
        MARGIN_X,
        canvas.y,
        "COMMODITY INFRASTRUCTURE RESEARCH MONOGRAPH   |   BITUMEN STORAGE & PRICING",
        font_size=8.2,
        font_key="/F2",
        rgb=GOLD,
    )
    canvas.y -= 20.0

    paper_title = "Bitumen Storage Devices, Heated Tankage Infrastructure, and Commodity Market Impact"
    for tline, _ in _wrap_lines_exact(paper_title, font_size=17.5, max_width=CONTENT_WIDTH, font_key="/F4"):
        canvas.draw_text_line(MARGIN_X, canvas.y, tline, font_size=17.5, font_key="/F4", rgb=NAVY)
        canvas.y -= 21.0

    subtitle = (
        f"Empirical Synthesis of Storage Technology & Tankage Developments (Focus: {custom_focus})"
        if custom_focus
        else "Empirical Synthesis of Storage Technology, Terminal Tankage & Transmission to Bitumen Demand and Pricing"
    )
    for sline, _ in _wrap_lines_exact(subtitle, font_size=10.2, max_width=CONTENT_WIDTH, font_key="/F5"):
        canvas.draw_text_line(MARGIN_X, canvas.y, sline, font_size=10.2, font_key="/F5", rgb=SLATE)
        canvas.y -= 13.5

    canvas.y -= 4.0

    # --- 4-Column Metadata KPI Bar ---
    kpi_h = 36.0
    kpi_bottom = canvas.y - kpi_h + 6.0
    col_w = CONTENT_WIDTH / 4.0
    canvas.draw_rect(MARGIN_X, kpi_bottom, CONTENT_WIDTH, kpi_h, fill_rgb=LIGHT_BG, stroke_rgb=BORDER_GRAY, line_width=0.6)
    kpis = [
        ("PUBLICATION DATE", as_of, NAVY),
        ("ANALYSIS HORIZON", f"{horizon} Forward", NAVY),
        ("DEMAND BIAS", demand_bias, _signal_color(demand_bias)),
        ("COMMODITY PRICE BIAS", f"{price_bias} ({confidence}% conf.)", _signal_color(price_bias)),
    ]
    for i, (k_lbl, k_val, k_rgb) in enumerate(kpis):
        kx = MARGIN_X + i * col_w
        if i > 0:
            canvas.draw_line(kx, kpi_bottom + 5.0, kx, kpi_bottom + kpi_h - 5.0, rgb=BORDER_GRAY, width=0.5)
        canvas.draw_text_line(kx + 8.0, kpi_bottom + 22.0, k_lbl, font_size=7.3, font_key="/F2", rgb=MUTED)
        canvas.draw_text_line(kx + 8.0, kpi_bottom + 8.5, k_val, font_size=9.5, font_key="/F2", rgb=k_rgb)

    canvas.y = kpi_bottom - 14.0

    # --- Abstract ---
    abstract_text = research.get("executive_summary") or "No executive abstract was synthesized for this run."
    canvas.write_callout_box("ABSTRACT", abstract_text, accent_rgb=NAVY, fill_rgb=LIGHT_BG, justify=True)

    # --- Section 1: What / How / Future Impact ---
    canvas.write_section_heading("1.", "Storage Device Research: What, How & Future Impact")
    canvas.write_callout_box(
        "1.1  WHAT -- Latest Storage Device & Tankage Developments",
        research.get("what_summary") or "",
        accent_rgb=NAVY,
        fill_rgb=LIGHT_BG,
    )
    canvas.write_callout_box(
        "1.2  HOW -- Thermodynamic, Operational & Logistics Transmission",
        research.get("how_summary") or "",
        accent_rgb=BASE_BLUE,
        fill_rgb=LIGHT_BG,
    )
    canvas.write_callout_box(
        "1.3  FUTURE IMPACT -- Demand Elasticity & Commodity Price Trajectory",
        research.get("future_impact_summary") or "",
        accent_rgb=GOLD,
        fill_rgb=LIGHT_BG,
    )

    # --- Section 2: Demand & Commodity Price Outlook ---
    canvas.write_section_heading("2.", "Impact on Bitumen Demand & Commodity Pricing")

    canvas.write_subsection_heading(f"2.1  Aggregate Bitumen Demand Outlook (Signal: {demand_bias})", accent_rgb=_signal_color(demand_bias))
    canvas.write_paragraph(impact.get("demand_outlook_summary") or "Not reported.", font_size=10.0, font_key="/F3")

    mechanisms = impact.get("demand_mechanisms") or []
    if mechanisms:
        canvas.write_paragraph("Primary Demand Transmission Channels:", font_size=9.4, font_key="/F2", rgb=SLATE, space_after=3.0, justify=False)
        for idx, mech in enumerate(mechanisms, start=1):
            canvas.write_paragraph(f"{idx}.  {mech}", font_size=9.6, font_key="/F3", indent=12.0, space_after=3.0)

    canvas.write_subsection_heading(f"2.2  Bitumen Commodity Price Transmission (Signal: {price_bias})", accent_rgb=_signal_color(price_bias))
    canvas.write_callout_box("WHAT -- Observed Commodity Price & Cost Baseline", impact.get("commodity_price_what") or "", accent_rgb=NAVY)
    canvas.write_callout_box("HOW -- Storage-to-Commodity Price Pass-Through", impact.get("commodity_price_how") or "", accent_rgb=BASE_BLUE)
    canvas.write_callout_box("FUTURE IMPACT -- Forward Price & Bulk-Drum Spread Outlook", impact.get("commodity_price_future_impact") or "", accent_rgb=GOLD)

    obs_prices = impact.get("observed_reference_prices") or []
    if obs_prices:
        price_rows = [[(p, "/F3", BODY_INK)] for p in obs_prices]
        canvas.draw_table(
            headers=["Observed Reference Commodity Benchmarks (Strictly Grounded)"],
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
        headers=["Scenario", f"Bitumen Demand & Commodity Price Trajectory ({horizon} Horizon)"],
        col_widths=[88.0, CONTENT_WIDTH - 88.0],
        rows=scenario_rows,
        caption=f"Table 1: Scenario Matrix -- Bitumen Demand & Commodity Price Outlook (Confidence: {confidence}%)",
    )

    catalysts = impact.get("key_catalysts") or []
    if catalysts:
        canvas.write_subsection_heading("2.3  Monitorable Catalysts")
        for c in catalysts:
            canvas.write_paragraph(f"*  {c}", font_size=9.6, font_key="/F3", indent=10.0, space_after=2.5)

    invalidations = impact.get("invalidation_triggers") or []
    if invalidations:
        canvas.write_subsection_heading("2.4  Thesis Invalidation Triggers")
        for t in invalidations:
            canvas.write_paragraph(f"*  {t}", font_size=9.6, font_key="/F3", indent=10.0, space_after=2.5)

    # --- Section 3: Storage Device News & Case Briefs ---
    news_items = research.get("news_items") or []
    if news_items:
        canvas.write_section_heading("3.", f"Storage Device Developments & Field Case Briefs ({len(news_items)})")
        summary_rows = []
        for idx, item in enumerate(news_items, start=1):
            d_sig = str(item.get("demand_signal") or "unclear").upper()
            p_sig = str(item.get("price_signal") or "unclear").upper()
            summary_rows.append(
                [
                    (str(idx), "/F2", NAVY),
                    (item.get("headline") or f"Development {idx}", "/F3", BODY_INK),
                    (item.get("device_or_infrastructure_type") or "Storage", "/F3", SLATE),
                    (d_sig, "/F2", _signal_color(d_sig)),
                    (p_sig, "/F2", _signal_color(p_sig)),
                    (str(item.get("published_date") or "unknown")[:16], "/F1", MUTED),
                ]
            )
        canvas.draw_table(
            headers=["#", "Headline", "Equipment / Asset", "Demand", "Price", "Published"],
            col_widths=[22.0, 195.0, 108.0, 52.0, 50.0, CONTENT_WIDTH - 427.0],
            rows=summary_rows,
            caption="Table 2: Summary of Researched Bitumen Storage Device & Tankage Developments",
        )

        for idx, item in enumerate(news_items, start=1):
            canvas.ensure_space(84)
            headline = item.get("headline") or f"Development {idx}"
            dev_type = item.get("device_or_infrastructure_type") or "Storage Device"
            d_sig = str(item.get("demand_signal") or "unclear").upper()
            p_sig = str(item.get("price_signal") or "unclear").upper()

            canvas.write_subsection_heading(f"3.{idx}  {headline}", accent_rgb=NAVY)
            canvas.draw_text_line(
                MARGIN_X + 6.0,
                canvas.y + 4.0,
                f"Asset Class: {dev_type}   |   Demand Signal: {d_sig}   |   Price Signal: {p_sig}   |   Published: {item.get('published_date') or 'unknown'}",
                font_size=8.2,
                font_key="/F2",
                rgb=MUTED,
            )
            canvas.y -= 10.0

            canvas.write_paragraph(f"What: {item.get('what') or ''}", font_size=9.6, font_key="/F3", indent=8.0, space_after=3.0)
            canvas.write_paragraph(f"How: {item.get('how') or ''}", font_size=9.6, font_key="/F3", indent=8.0, space_after=3.0)
            canvas.write_paragraph(f"Future Impact: {item.get('future_impact') or ''}", font_size=9.6, font_key="/F3", indent=8.0, space_after=2.5)
            canvas.write_paragraph(
                f"Source: {item.get('source_url') or 'unknown'}",
                font_size=8.2,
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
                canvas.write_paragraph(f"*  {item}", font_size=9.4, font_key="/F3", indent=10.0, space_after=2.5)
        if gaps:
            canvas.write_subsection_heading("4.2  Observed Data Gaps & Excluded Undated Materials")
            for g in gaps:
                canvas.write_paragraph(f"*  {g}", font_size=9.4, font_key="/F3", indent=10.0, space_after=2.5)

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
                font_size=8.6,
                font_key="/F3",
                leading=12.0,
                indent=6.0,
                rgb=SLATE,
                space_after=4.0,
                justify=False,
            )

    pdf_bytes = canvas.build_pdf_bytes(
        f"Bitumen Market Intelligence Monograph ({as_of})  --  Research synthesis only, not financial or trading advice."
    )
    output_path.write_bytes(pdf_bytes)
    return output_path
