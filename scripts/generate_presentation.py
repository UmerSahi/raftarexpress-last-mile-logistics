"""Generate the executive CEO & Operations Head PowerPoint deck for RaftarExpress."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

# Editorial Swiss Botanical / Archival Executive Palette (non-AI, high-contrast)
C_DARK_BG = RGBColor(0x0E, 0x29, 0x1E)     # Obsidian Forest (Cover / Close)
C_PAPER = RGBColor(0xF7, 0xF4, 0xED)       # Warm Archival Paper (Content slides)
C_SURFACE = RGBColor(0xFF, 0xFF, 0xFF)     # Crisp Card Surface
C_RULE = RGBColor(0xDF, 0xD9, 0xCE)        # Warm Stone Hairline Rule
C_INK = RGBColor(0x17, 0x1A, 0x18)         # Charcoal Primary Ink
C_MUTED = RGBColor(0x5A, 0x5E, 0x58)       # Slate Secondary Ink
C_FAINT = RGBColor(0x88, 0x8B, 0x84)       # Muted Footer Ink
C_EMERALD = RGBColor(0x14, 0x53, 0x38)     # Authority Deep Emerald
C_RUST = RGBColor(0xB8, 0x44, 0x22)        # Terracotta Signal Accent
C_SAND = RGBColor(0xC5, 0xB8, 0x96)        # Warm Sand Accent (on dark)
C_CHALK = RGBColor(0xF5, 0xF2, 0xEB)       # Off-White Ink (on dark)
C_ROW_ALT = RGBColor(0xF1, 0xEE, 0xE6)     # Subtle table striping

FONT_HEAD = "Georgia"
FONT_BODY = "Segoe UI"
FONT_NUM = "Consolas"

ROOT = Path(__file__).resolve().parents[1]
FIGURES = ROOT / "reports" / "figures"
SCREENSHOTS = ROOT / "docs" / "screenshots"
OUT_PATH = ROOT / "docs" / "RaftarExpress_CEO_Capstone_Deck.pptx"


def _set_bg(slide: Any, color: RGBColor) -> None:
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = color


def _add_rect(
    slide: Any,
    left: float,
    top: float,
    width: float,
    height: float,
    fill_color: RGBColor | None = None,
    border_color: RGBColor | None = None,
    border_pt: float = 0.75,
) -> Any:
    shape = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height)
    )
    if fill_color is not None:
        shape.fill.solid()
        shape.fill.fore_color.rgb = fill_color
    else:
        shape.fill.background()
    if border_color is not None:
        shape.line.color.rgb = border_color
        shape.line.width = Pt(border_pt)
    else:
        shape.line.fill.background()
    return shape


def _add_text(
    slide: Any,
    text: str,
    left: float,
    top: float,
    width: float,
    height: float,
    font_name: str = FONT_BODY,
    size_pt: float = 12,
    color: RGBColor = C_INK,
    bold: bool = False,
    italic: bool = False,
    align: PP_ALIGN = PP_ALIGN.LEFT,
    valign: MSO_ANCHOR = MSO_ANCHOR.TOP,
    line_spacing: float = 1.18,
) -> Any:
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(0.02)
    tf.margin_right = Inches(0.02)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    p = tf.paragraphs[0]
    p.alignment = align
    p.line_spacing = line_spacing
    run = p.add_run()
    run.text = text
    run.font.name = font_name
    run.font.size = Pt(size_pt)
    run.font.color.rgb = color
    run.font.bold = bold
    run.font.italic = italic
    return tb


def _add_bullets(
    slide: Any,
    items: list[tuple[str, str]],
    left: float,
    top: float,
    width: float,
    height: float,
    size_pt: float = 11.5,
    lead_color: RGBColor = C_INK,
    body_color: RGBColor = C_MUTED,
) -> None:
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.02)
    tf.margin_right = Inches(0.02)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)

    for idx, (lead, detail) in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(8)
        p.line_spacing = 1.2
        r_mark = p.add_run()
        r_mark.text = "—  "
        r_mark.font.name = FONT_NUM
        r_mark.font.size = Pt(size_pt)
        r_mark.font.color.rgb = C_RUST
        r_mark.font.bold = True

        r_lead = p.add_run()
        r_lead.text = f"{lead}: " if detail else lead
        r_lead.font.name = FONT_BODY
        r_lead.font.size = Pt(size_pt)
        r_lead.font.color.rgb = lead_color
        r_lead.font.bold = True

        if detail:
            r_det = p.add_run()
            r_det.text = detail
            r_det.font.name = FONT_BODY
            r_det.font.size = Pt(size_pt)
            r_det.font.color.rgb = body_color


def _add_chrome(
    slide: Any,
    kicker: str,
    title: str,
    subtitle: str,
    slide_num: int,
    total_slides: int = 12,
) -> None:
    _set_bg(slide, C_PAPER)
    # Top 0.06" authority stripe
    _add_rect(slide, 0.0, 0.0, 13.333, 0.06, fill_color=C_EMERALD)
    # Header kicker & rule
    _add_text(
        slide, kicker.upper(), 0.65, 0.28, 9.0, 0.25,
        font_name=FONT_NUM, size_pt=9.5, color=C_EMERALD, bold=True,
    )
    _add_text(
        slide, "RAFTAREXPRESS · LAHORE CAPSTONE", 9.2, 0.28, 3.48, 0.25,
        font_name=FONT_NUM, size_pt=8.5, color=C_FAINT, align=PP_ALIGN.RIGHT,
    )
    # Main editorial headline
    _add_text(
        slide, title, 0.65, 0.56, 12.0, 0.52,
        font_name=FONT_HEAD, size_pt=23, color=C_INK, bold=True,
    )
    _add_text(
        slide, subtitle, 0.65, 1.08, 12.0, 0.34,
        font_name=FONT_BODY, size_pt=11.5, color=C_MUTED,
    )
    _add_rect(slide, 0.65, 1.46, 12.03, 0.015, fill_color=C_RULE)

    # Minimal footer
    _add_rect(slide, 0.65, 7.05, 12.03, 0.012, fill_color=C_RULE)
    _add_text(
        slide,
        "Verified against local Day 1–5 evaluation reports, PostGIS dataset & live FastAPI service",
        0.65, 7.12, 9.5, 0.26,
        font_name=FONT_BODY, size_pt=8.5, color=C_FAINT,
    )
    _add_text(
        slide,
        f"{slide_num:02d} / {total_slides:02d}",
        11.2, 7.12, 1.48, 0.26,
        font_name=FONT_NUM, size_pt=9, color=C_INK, bold=True, align=PP_ALIGN.RIGHT,
    )


def _add_kpi_block(
    slide: Any,
    left: float,
    top: float,
    width: float,
    height: float,
    label: str,
    value: str,
    note: str,
    accent: RGBColor = C_EMERALD,
) -> None:
    _add_rect(slide, left, top, width, height, fill_color=C_SURFACE, border_color=C_RULE)
    _add_rect(slide, left, top, 0.06, height, fill_color=accent)
    _add_text(
        slide, label.upper(), left + 0.18, top + 0.14, width - 0.28, 0.24,
        font_name=FONT_NUM, size_pt=8.5, color=C_MUTED, bold=True,
    )
    _add_text(
        slide, value, left + 0.18, top + 0.42, width - 0.28, 0.48,
        font_name=FONT_HEAD, size_pt=22, color=C_INK, bold=True,
    )
    _add_text(
        slide, note, left + 0.18, top + 0.94, width - 0.28, 0.30,
        font_name=FONT_BODY, size_pt=9.5, color=accent, bold=True,
    )


def _add_table(
    slide: Any,
    headers: list[str],
    rows: list[list[str]],
    left: float,
    top: float,
    width: float,
    row_height: float = 0.36,
    col_widths: list[float] | None = None,
    highlight_last_col: bool = False,
) -> None:
    n_rows = len(rows) + 1
    n_cols = len(headers)
    shape = slide.shapes.add_table(
        n_rows, n_cols, Inches(left), Inches(top), Inches(width), Inches(n_rows * row_height)
    )
    table = shape.table
    table.rows[0].height = Inches(0.38)
    for r_i in range(1, n_rows):
        table.rows[r_i].height = Inches(row_height)
    if col_widths:
        for i, w in enumerate(col_widths):
            table.columns[i].width = Inches(w)

    for c_idx, h in enumerate(headers):
        cell = table.cell(0, c_idx)
        cell.fill.solid()
        cell.fill.fore_color.rgb = C_DARK_BG
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = cell.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.LEFT if c_idx == 0 else PP_ALIGN.RIGHT
        run = p.add_run()
        run.text = h
        run.font.name = FONT_BODY
        run.font.size = Pt(9.5)
        run.font.bold = True
        run.font.color.rgb = C_CHALK

    for r_idx, row in enumerate(rows, start=1):
        bg = C_SURFACE if r_idx % 2 == 1 else C_ROW_ALT
        for c_idx, val in enumerate(row):
            cell = table.cell(r_idx, c_idx)
            cell.fill.solid()
            cell.fill.fore_color.rgb = bg
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if c_idx == 0 else PP_ALIGN.RIGHT
            run = p.add_run()
            run.text = val
            run.font.name = FONT_BODY if c_idx == 0 else FONT_NUM
            run.font.size = Pt(9.5)
            is_last = highlight_last_col and c_idx == n_cols - 1
            run.font.bold = is_last or (c_idx == 0)
            run.font.color.rgb = C_EMERALD if is_last else C_INK


def _add_framed_image(
    slide: Any,
    img_path: Path,
    left: float,
    top: float,
    width: float,
    height: float,
    caption: str = "",
) -> None:
    _add_rect(slide, left, top, width, height, fill_color=C_SURFACE, border_color=C_RULE)
    if img_path.exists():
        pad = 0.12
        avail_w = width - 2 * pad
        avail_h = height - (0.42 if caption else 0.24)
        with Image.open(img_path) as im:
            iw, ih = im.size
        img_ar = iw / max(ih, 1)
        box_ar = avail_w / max(avail_h, 0.1)
        if img_ar >= box_ar:
            pic_w = avail_w
            pic_h = avail_w / img_ar
        else:
            pic_h = avail_h
            pic_w = avail_h * img_ar
        pic_x = left + pad + (avail_w - pic_w) / 2.0
        pic_y = top + pad + (avail_h - pic_h) / 2.0
        slide.shapes.add_picture(
            str(img_path), Inches(pic_x), Inches(pic_y),
            width=Inches(pic_w), height=Inches(pic_h),
        )
    if caption:
        _add_rect(slide, left + 0.12, top + height - 0.36, width - 0.24, 0.01, fill_color=C_RULE)
        _add_text(
            slide, caption, left + 0.12, top + height - 0.32, width - 0.24, 0.28,
            font_name=FONT_BODY, size_pt=8.8, color=C_MUTED, italic=True,
        )


def build_deck() -> Path:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # ── SLIDE 1: EDITORIAL DARK COVER ─────────────────────────────────────────
    s1 = prs.slides.add_slide(blank)
    _set_bg(s1, C_DARK_BG)
    _add_rect(s1, 0.65, 0.85, 0.85, 0.06, fill_color=C_RUST)
    _add_text(
        s1, "EXECUTIVE CAPSTONE HANDOVER · LAHORE LAST-MILE OPERATIONS",
        0.65, 1.05, 11.5, 0.3, font_name=FONT_NUM, size_pt=10.5, color=C_SAND, bold=True,
    )
    _add_text(
        s1, "RaftarExpress Logistics Intelligence",
        0.65, 1.55, 11.8, 0.9, font_name=FONT_HEAD, size_pt=40, color=C_CHALK, bold=True,
    )
    _add_text(
        s1,
        "From 141,362 road nodes and Roman Urdu address resolution to calibrated ETAs, solver-enforced VRP routes, SimPy digital twins, and sub-second live fleet dispatch.",
        0.65, 2.55, 10.6, 0.9, font_name=FONT_BODY, size_pt=15.5, color=RGBColor(0xD8, 0xDF, 0xD9),
    )

    _add_rect(s1, 0.65, 4.15, 12.03, 0.015, fill_color=RGBColor(0x2D, 0x52, 0x42))
    cover_metrics = [
        ("EST. MONTHLY SAVINGS (25K ORD/DAY)", "PKR 18.98M", "PKR 9.49M/mo conservative 50% pilot"),
        ("REAL-TIME LOAD TEST HEADROOM", "146,977 pings/s", "800 riders @ 10s cadence (0.81 ms dispatch p95)"),
        ("SIMULATED ON-TIME DELIVERY SLA", "99.37%", "5.678 vs 8.053 km/order (-29.5% vs Greedy)"),
    ]
    for i, (lbl, val, note) in enumerate(cover_metrics):
        x = 0.65 + i * 4.1
        _add_text(s1, lbl, x, 4.45, 3.8, 0.25, font_name=FONT_NUM, size_pt=8.5, color=C_SAND, bold=True)
        _add_text(s1, val, x, 4.78, 3.8, 0.55, font_name=FONT_HEAD, size_pt=26, color=C_CHALK, bold=True)
        _add_text(s1, note, x, 5.40, 3.8, 0.42, font_name=FONT_BODY, size_pt=10, color=RGBColor(0xB8, 0xC4, 0xBC))

    _add_rect(s1, 0.65, 6.45, 12.03, 0.015, fill_color=RGBColor(0x2D, 0x52, 0x42))
    _add_text(
        s1, "Prepared for CEO & Head of Operations  ·  12 Lahore Hubs · 800 Riders · December 2026",
        0.65, 6.62, 12.0, 0.3, font_name=FONT_BODY, size_pt=10, color=C_SAND,
    )

    # ── SLIDE 2: EXECUTIVE PROBLEM & PLATFORM THESIS ─────────────────────────
    s2 = prs.slides.add_slide(blank)
    _add_chrome(
        s2, "01 · Executive Thesis",
        "Manual Dispatch Across 800 Riders Leaks Fuel, Late SLAs, and COD Revenue",
        "Rebuilding dispatch around road truth, calibrated uncertainty, and real-time optimization closes every operational gap.",
        2,
    )
    _add_rect(s2, 0.65, 1.72, 5.85, 5.05, fill_color=C_SURFACE, border_color=C_RULE)
    _add_text(s2, "CURRENT OPERATIONAL BOTTLENECKS", 0.9, 1.92, 5.3, 0.28, font_name=FONT_NUM, size_pt=9.5, color=C_RUST, bold=True)
    _add_bullets(
        s2,
        [
            ("Straight-Line Routing", "Euclidean heuristics underestimate true Lahore canal & arterial paths by 1.47x on average."),
            ("Unstructured Addresses", "Roman Urdu and landmark notes ('near LUMS', 'Ghar # 24') trigger rider phone delays and failed drops."),
            ("Phantom ETAs & Late Spikes", "60-day historical baseline runs 9.81% late (worst zones: Shadman 14.61%), while drive-only OSRM ignores vendor prep."),
            ("4.48% COD Refusal Loss", "Unverified Cash-on-Delivery orders fail at the doorstep, wasting rider trips and reverse logistics PKR 180/return."),
        ],
        0.9, 2.30, 5.35, 4.3, size_pt=11.5,
    )

    _add_kpi_block(s2, 6.80, 1.72, 2.85, 1.38, "Road Distance / Order", "-29.5%", "8.053 -> 5.678 km (10d Sim)", C_EMERALD)
    _add_kpi_block(s2, 9.83, 1.72, 2.85, 1.38, "ETA Within +-5 Min", "+12.71 pp", "65.93% -> 78.64% (LightGBM)", C_EMERALD)
    _add_kpi_block(s2, 6.80, 3.28, 2.85, 1.38, "12-Hub VRP vs 2-Opt", "-14.01%", "2,314 km/day citywide saved", C_EMERALD)
    _add_kpi_block(s2, 9.83, 3.28, 2.85, 1.38, "Fleet Capacity Freed", "193 Bikes", "Utilisation 63.31% -> 48.02%", C_RUST)

    _add_rect(s2, 6.80, 4.84, 5.88, 1.93, fill_color=C_SURFACE, border_color=C_RULE)
    _add_text(s2, "PILOT-TO-FULL FINANCIAL CASE (25,000 ORDERS/DAY)", 7.02, 5.02, 5.4, 0.25, font_name=FONT_NUM, size_pt=9, color=C_EMERALD, bold=True)
    _add_text(
        s2, "PKR 18.98M / month  (Full Rollout)",
        7.02, 5.32, 5.4, 0.42, font_name=FONT_HEAD, size_pt=20, color=C_INK, bold=True,
    )
    _add_text(
        s2, "Conservative 50% Phase-1 Pilot yields PKR 9.49M/month (~PKR 113.9M/year), audited via a 7-day 12-hub switchback test before permanent rollout.",
        7.02, 5.80, 5.4, 0.85, font_name=FONT_BODY, size_pt=10.5, color=C_MUTED,
    )

    # ── SLIDE 3: DAY 1 GEOSPATIAL BACKBONE ───────────────────────────────────
    s3 = prs.slides.add_slide(blank)
    _add_chrome(
        s3, "02 · Geospatial & Data Foundation (Day 1)",
        "141,362 Cleaned Road Nodes and H3 Micro-Zones Power All Downstream Routing",
        "Eliminated 511 disconnected street fragments and indexed 1.63M Lahore orders in Supabase PostGIS across 12 fulfillment hubs.",
        3,
    )
    _add_rect(s3, 0.65, 1.72, 4.95, 5.05, fill_color=C_SURFACE, border_color=C_RULE)
    _add_text(s3, "VERIFIED SPATIAL TELEMETRY", 0.88, 1.92, 4.5, 0.25, font_name=FONT_NUM, size_pt=9, color=C_EMERALD, bold=True)
    _add_bullets(
        s3,
        [
            ("Drivable Graph SCC", "141,362 nodes and 359,408 edges retained inside the largest strongly connected component (EPSG:32643 metric)."),
            ("Detour Penalty 1.47x", "550 OD pairs prove straight-line radii misprice canal crossings and congested intersections."),
            ("H3 Resolution 8 Grid", "112 active city hexagons track hourly supply/demand skew and late-delivery hotspots (min sample n >= 30)."),
            ("PostGIS Persistence", "1.63M synthetic orders spanning normal, weekend, rain, and Ramadan surge dynamics."),
        ],
        0.88, 2.30, 4.5, 4.3, size_pt=11,
    )
    _add_framed_image(
        s3, FIGURES / "straight_vs_road_scatter.png", 5.85, 1.72, 6.83, 5.05,
        "Measured across 550 Lahore OD pairs: average road-network detour ratio = 1.47x vs straight-line distance.",
    )

    # ── SLIDE 4: PAKISTANI ADDRESS INTELLIGENCE ──────────────────────────────
    s4 = prs.slides.add_slide(blank)
    _add_chrome(
        s4, "03 · Pakistani Address Intelligence",
        "87.5% Citywide Geocoding Resolution With Strict Anti-Hallucination Guardrails",
        "Combines Roman Urdu normalization, RapidFuzz society/landmark matching, and Nominatim caching — marking ambiguous inputs unresolved.",
        4,
    )
    _add_table(
        s4,
        ["Address Category (n=25 each)", "Resolved", "<=100 m %", "Median Err", "Conf."],
        [
            ["Landmark-Dependent (near LUMS)", "25 / 25", "100%", "39.18 m", "0.81"],
            ["Abbreviated (H.No, Blk, Lhr)", "25 / 25", "100%", "43.26 m", "0.90"],
            ["Complete Standardized", "25 / 25", "24%", "117.16 m", "0.74"],
            ["Incomplete (no street/house)", "25 / 25", "0%", "731.26 m", "0.57"],
            ["Ambiguous (refused safely)", "0 / 25", "0%", "Unresolved", "0.00"],
            ["200-Address Benchmark Total", "175 / 200", "52.5%", "61.44 m", "87.5% Res."],
        ],
        0.65, 1.72, 5.75, row_height=0.44, col_widths=[2.55, 0.85, 0.85, 0.85, 0.65], highlight_last_col=True,
    )
    _add_rect(s4, 0.65, 4.95, 5.75, 1.82, fill_color=C_SURFACE, border_color=C_RULE)
    _add_text(s4, "HONEST DESIGN GUARANTEE", 0.85, 5.12, 5.3, 0.25, font_name=FONT_NUM, size_pt=9, color=C_RUST, bold=True)
    _add_text(
        s4,
        "Ambiguous strings with 0% certainty return 'unresolved' so dispatch triggers an automated customer pin clarification link instead of sending a rider to the wrong sector.",
        0.85, 5.42, 5.35, 1.2, font_name=FONT_BODY, size_pt=10.5, color=C_INK,
    )
    _add_framed_image(
        s4, SCREENSHOTS / "04_address_intelligence.png", 6.62, 1.72, 6.06, 5.05,
        "Live FastAPI console (/addresses/resolve) displaying normalized components, society centroid & confidence tier.",
    )

    # ── SLIDE 5: DAY 2 CALIBRATED ETA & DEMAND FORECASTING ───────────────────
    s5 = prs.slides.add_slide(blank)
    _add_chrome(
        s5, "04 · Predictive ML & Conformal Calibration (Day 2)",
        "LightGBM Cuts ETA Error to 3.43 Minutes With Validated 80% Uncertainty Bounds",
        "Chronological holdout evaluation (9,406 deliveries) with zero target leakage, plus 24-hour demand & JIT prep-time dispatch.",
        5,
    )
    _add_framed_image(
        s5, FIGURES / "day2_eta_model_comparison.png", 0.65, 1.72, 6.20, 5.05,
        "Temporal holdout MAE comparison: OSRM (4.972 min) vs Linear Reg (3.542) vs LightGBM (3.428 min).",
    )
    _add_table(
        s5,
        ["Model (n=9,406 Holdout)", "MAE (min)", "RMSE (min)", "Within +-5m"],
        [
            ["OSRM Baseline", "4.972", "7.397", "65.93%"],
            ["Linear Regression", "3.542", "5.104", "78.49%"],
            ["XGBoost", "3.433", "4.766", "78.69%"],
            ["LightGBM (Production)", "3.428", "4.762", "78.64%"],
        ],
        7.10, 1.72, 5.58, row_height=0.42, col_widths=[2.28, 1.05, 1.05, 1.20], highlight_last_col=True,
    )
    _add_rect(s5, 7.10, 3.98, 5.58, 2.79, fill_color=C_SURFACE, border_color=C_RULE)
    _add_text(s5, "CONFORMAL CALIBRATION, DEMAND & PREP-TIME", 7.30, 4.14, 5.2, 0.25, font_name=FONT_NUM, size_pt=9, color=C_EMERALD, bold=True)
    _add_bullets(
        s5,
        [
            ("Conformal Coverage", "80.47% empirical [P10, P90] coverage (10.18 min mean width); customer ranges align strictly around predicted quantiles."),
            ("24h Demand (112 H3 Cells)", "LightGBM WAPE improves Seasonal Naive from 86.84% -> 77.26% overall (88.93% -> 71.41% normal days)."),
            ("JIT Prep Dispatch", "Prep MAE 2.378 min cuts rider wait from 3.73 -> 1.47 min (-2.26 min/order = 941.7 rider-hrs/day)."),
        ],
        7.30, 4.46, 5.18, 2.25, size_pt=10.2,
    )

    # ── SLIDE 6: COD RISK GATE & SHAP ────────────────────────────────────────
    s6 = prs.slides.add_slide(blank)
    _add_chrome(
        s6, "05 · Cash-on-Delivery Risk Scoring (Day 2)",
        "Pre-Dispatch Confirmation Gate Targets High-Value and Ramadan COD Refusals",
        "Scored using strictly observable checkout & dispatch features (PR-AUC 0.0584, scale_pos_weight 21.23) — no leakage labels.",
        6,
    )
    _add_framed_image(
        s6, FIGURES / "day2_cod_shap_importance.png", 0.65, 1.72, 6.60, 5.05,
        "SHAP feature attributions across 7,492 test COD orders: is_ramadan, order_value_pkr, hour & utilization lead.",
    )
    _add_table(
        s6,
        ["Risk Tier (n=7,492)", "Orders", "Automated Operational Action"],
        [
            ["Low Risk", "6,374", "Instant rider dispatch"],
            ["Medium Risk", "905", "Standard SMS tracking confirmation"],
            ["High Risk", "195", "IVR / WhatsApp confirm pre-dispatch"],
            ["Critical Risk", "18", "Hold + advance fee / digital nudge"],
        ],
        7.50, 1.72, 5.18, row_height=0.45, col_widths=[1.45, 0.85, 2.88], highlight_last_col=True,
    )
    _add_rect(s6, 7.50, 4.20, 5.18, 2.57, fill_color=C_SURFACE, border_color=C_RULE)
    _add_text(s6, "OPERATIONAL TAKEAWAY", 7.72, 4.38, 4.7, 0.25, font_name=FONT_NUM, size_pt=9, color=C_RUST, bold=True)
    _add_bullets(
        s6,
        [
            ("No Blind Deletions", "High-risk COD stops enter a confirmation queue rather than silently vanishing from routing."),
            ("Economic Impact", "Trimming baseline 4.48% refusal -> 3.85% projected via confirmation saves PKR 578,340/month in wasted trips."),
        ],
        7.72, 4.72, 4.75, 1.95, size_pt=10.8,
    )

    # ── SLIDE 7: DAY 3 OR-TOOLS VRP OPTIMIZATION ─────────────────────────────
    s7 = prs.slides.add_slide(blank)
    _add_chrome(
        s7, "06 · Operations Research Fleet Routing (Day 3)",
        "OR-Tools GLS Cuts Citywide Distance 14.01% vs 2-Opt While Enforcing 30m Breaks",
        "Models 25 kg bike limits, <1 PM express windows, 6 pickup-delivery pairs, directional batching, and 85.39% rolling-horizon stability.",
        7,
    )
    _add_framed_image(
        s7, FIGURES / "day3_vrp_baseline_comparison.png", 0.65, 1.72, 5.90, 3.65,
        "54-Stop Hub: OR-Tools GLS (68.77 km) beats FIFO (203.35 km, -66.18%) & 2-Opt (69.2 km) with 0 violations.",
    )
    _add_framed_image(
        s7, FIGURES / "day3_cost_sla_fairness_tradeoff.png", 6.78, 1.72, 5.90, 3.65,
        "Cost vs On-Time vs Fairness Trade-off: Balanced regime trims Gini 0.3452 -> 0.0131 (1.46 km rider span).",
    )
    _add_kpi_block(s7, 0.65, 5.56, 2.85, 1.28, "12-Hub Fleet vs 2-Opt", "-14.01%", "495.35 -> 425.93 km (2,314 km/d)", C_EMERALD)
    _add_kpi_block(s7, 3.71, 5.56, 2.85, 1.28, "18-Parcel <1pm OSM", "100% SLA", "25 kg limit + 30m solver break", C_EMERALD)
    _add_kpi_block(s7, 6.77, 5.56, 2.85, 1.28, "Directional Batching", "-33.35%", "223.88 -> 149.21 km (4 sectors)", C_EMERALD)
    _add_kpi_block(s7, 9.83, 5.56, 2.85, 1.28, "Rolling Stability", "85.39%", "5m ticks · 2 cancel + 1 fail/tick", C_RUST)

    # ── SLIDE 8: DAY 4 DIGITAL TWIN & RL REPOSITIONING ───────────────────────
    s8 = prs.slides.add_slide(blank)
    _add_chrome(
        s8, "07 · Digital Twin & Reinforcement Learning (Day 4)",
        "Hungarian Batching Hits 99.37% On-Time in SimPy Calibrated Within 0.01 Minutes",
        "10-day controlled counterfactual on identical order streams before risking live customer orders.",
        8,
    )
    _add_table(
        s8,
        ["10-Day Dispatch Policy", "On-Time %", "Mean (m)", "km / Ord", "Util %", "PKR / Ord"],
        [
            ["Greedy FIFO (Baseline)", "98.40%", "16.09", "8.053", "63.31%", "317.96"],
            ["OR-Tools Re-opt (Batch)", "77.55%", "28.01", "4.208", "41.95%", "243.80"],
            ["Hungarian Assignment", "99.37%", "12.06", "5.678", "48.02%", "265.24"],
        ],
        0.65, 1.72, 12.03, row_height=0.45, col_widths=[3.6, 1.6, 1.6, 1.6, 1.6, 2.03], highlight_last_col=True,
    )
    _add_table(
        s8,
        ["Repositioning Policy (24h Ep.)", "Mean Reward", "Served", "Unmet", "Deadhead km"],
        [
            ["Static (No Repositioning)", "940.19", "965.7", "46.4", "0.0"],
            ["Heuristic (Max-Deficit Hub)", "914.56", "979.6", "26.6", "629.9"],
            ["PPO RL Agent (45 Epochs)", "879.87", "935.1", "89.6", "74.6"],
        ],
        0.65, 3.82, 7.05, row_height=0.44, col_widths=[2.65, 1.2, 1.0, 1.0, 1.2], highlight_last_col=False,
    )
    _add_rect(s8, 7.95, 3.82, 4.73, 2.95, fill_color=C_SURFACE, border_color=C_RULE)
    _add_text(s8, "HONEST ENGINEERING ASSESSMENT", 8.15, 3.98, 4.3, 0.25, font_name=FONT_NUM, size_pt=9, color=C_RUST, bold=True)
    _add_bullets(
        s8,
        [
            ("Digital Twin Calibration", "SimPy greedy reproduces 60-day historical mean (16.09 vs 16.08 min, delta 0.01 min)."),
            ("Where RL Helped", "PPO learns pre-dinner shifts toward Gulberg/Johar/DHA at low deadhead km (74.6 vs 629.9 km)."),
            ("Production Choice", "Deploy deterministic Hungarian + Max-Deficit heuristic in Phase 1; add weather signals to RL in Phase 2."),
        ],
        8.15, 4.30, 4.33, 2.35, size_pt=10.2,
    )

    # ── SLIDE 9: URDULISH AGENT & OPS COPILOT ────────────────────────────────
    s9 = prs.slides.add_slide(blank)
    _add_chrome(
        s9, "08 · Tool-Grounded AI Agents (Day 4)",
        "UrduLish Customer Assistant and Operations Copilot Never Invent ETAs or Metrics",
        "Strict tool-execution architecture supports Pakistani Roman Urdu support queries and hub-level root-cause briefings.",
        9,
    )
    _add_framed_image(
        s9, SCREENSHOTS / "01_dispatch_overview.jpg", 0.65, 1.72, 6.20, 5.05,
        "RaftarExpress Console integrating Operations Overview, Agent Playground (View 8) & Customer Tracker (View 9).",
    )
    _add_table(
        s9,
        ["Agent & Endpoint", "Grounded Tools / Data Sources", "Hallucination Guardrail"],
        [
            ["UrduLish Agent\nPOST /agents/customer", "get_order_status, reschedule, clarify_address, confirm_cod, raise_complaint", "Refuses unknown IDs; reads exact verified ETA range"],
            ["Operations Copilot\nPOST /agents/copilot", "eda_summary.json, day2_evaluation.json, day3_vrp.json, day4_sim_rl.json", "Answers DHA lateness & SLA shifts using real telemetry"],
            ["Daily Ops Brief\nGET /agents/daily-summary", "Automated shift digest across 12 hubs & 800 riders", "Single-click executive shift handover summary"],
        ],
        7.10, 1.72, 5.58, row_height=0.96, col_widths=[1.55, 2.23, 1.80],
    )
    _add_rect(s9, 7.10, 5.32, 5.58, 1.45, fill_color=C_SURFACE, border_color=C_RULE)
    _add_text(s9, "SAMPLE VERIFIED INTERACTION", 7.30, 5.48, 5.1, 0.24, font_name=FONT_NUM, size_pt=8.8, color=C_EMERALD, bold=True)
    _add_text(
        s9,
        "User: \"Mera parcel ORD-1001 kahan hai?\"  ->  Tool get_order_status('ORD-1001')  ->  \"Status: out_for_delivery · ETA: 25–35 min · Rider: Kamran (RDR-0142).\"",
        7.30, 5.78, 5.18, 0.85, font_name=FONT_BODY, size_pt=10.2, color=C_INK,
    )

    # ── SLIDE 10: DAY 5 REAL-TIME SYSTEM & LOAD TEST ─────────────────────────
    s10 = prs.slides.add_slide(blank)
    _add_chrome(
        s10, "09 · Real-Time Streaming, Redis & Load Test (Day 5)",
        "146,977 Pings/Sec and 0.81 ms p95 Dispatch Exceed 800-Rider Production Load",
        "WebSockets (/ws/tracking), Redis Hash state, Kafka topic bus, 150 m arrival geofencing, and Prometheus /metrics telemetry.",
        10,
    )
    _add_framed_image(
        s10, FIGURES / "day5_impact_comparison.png", 0.65, 1.72, 6.20, 5.05,
        "Measured load test log-scale comparison: required SLA vs achieved throughput for GPS pings & order dispatch.",
    )
    _add_table(
        s10,
        ["Load Test Metric (800 Riders / 25k Day)", "Required SLA", "Measured Result"],
        [
            ["Sustained GPS Ping Throughput", "80.0 pings/sec", "146,977.2 pings/s"],
            ["GPS Ping Latency (p50 / p95 / p99)", "< 20 ms p95", "0.006 / 0.007 / 0.014 ms"],
            ["Order Dispatch Peak Rate", "0.87 ord/sec", "1,907.3 dispatches/s"],
            ["Dispatch Assignment p95 Latency", "< 50.0 ms", "0.809 ms"],
            ["150m Geofence Arrival Triggers", "25 / 25 exact", "25 / 25 (PASSED)"],
        ],
        7.10, 1.72, 5.58, row_height=0.41, col_widths=[2.48, 1.35, 1.75], highlight_last_col=True,
    )
    _add_rect(s10, 7.10, 4.38, 5.58, 2.39, fill_color=C_SURFACE, border_color=C_RULE)
    _add_text(s10, "4 PRODUCTION INTERFACES DELIVERED", 7.30, 4.54, 5.1, 0.25, font_name=FONT_NUM, size_pt=9, color=C_EMERALD, bold=True)
    _add_bullets(
        s10,
        [
            ("Operations Live Map", "12 hubs, 800-rider fleet positions, 150 m geofence circles, and /ws/tracking live feed."),
            ("Rider Mobile View", "Current load vs 25 kg cap, 30m break tracking, one-click GPS arrival & delivery completion."),
            ("Customer Tracking & CEO View", "Live conformal ETA ranges synced with UrduLish agent + executive KPI & demo runner."),
        ],
        7.30, 4.86, 5.18, 1.85, size_pt=10.0,
    )

    # ── SLIDE 11: FINANCIAL SAVINGS IN PKR ───────────────────────────────────
    s11 = prs.slides.add_slide(blank)
    _add_chrome(
        s11, "10 · Executive Financial Impact (25,000 Orders/Day)",
        "PKR 18.98M Monthly Savings at Full Scale — PKR 9.49M Conservative Pilot",
        "Grounded in Day 2–4 empirical improvements scaled to 750,000 monthly Lahore orders (45 km/L bikes @ PKR 260/L petrol).",
        11,
    )
    _add_framed_image(
        s11, FIGURES / "day5_monthly_pkr_savings.png", 0.65, 1.72, 6.10, 5.05,
        "Monthly PKR savings breakdown across Fuel, Failed COD Reduction, and Fleet Capacity Freed.",
    )
    _add_table(
        s11,
        ["Savings Lever (750,000 Orders/Mo)", "Full Rollout", "50% Pilot"],
        [
            ["Fuel Saved (39,583 L @ PKR 260/L)", "PKR 10,291,667", "PKR 5,145,833"],
            ["Failed COD Returns (PKR 180/order)", "PKR 578,340", "PKR 289,170"],
            ["Fleet Capacity Freed (193 bikes @ 42k)", "PKR 8,106,000", "PKR 4,053,000"],
            ["TOTAL MONTHLY IMPACT", "PKR 18,976,007", "PKR 9,488,003"],
            ["ANNUALIZED VALUE", "PKR 227.71M / yr", "PKR 113.86M / yr"],
        ],
        6.98, 1.72, 5.70, row_height=0.48, col_widths=[2.80, 1.45, 1.45], highlight_last_col=False,
    )
    _add_rect(s11, 6.98, 4.48, 5.70, 2.29, fill_color=C_SURFACE, border_color=C_RULE)
    _add_text(s11, "CFO TRANSPARENCY & SENSITIVITY NOTE", 7.18, 4.66, 5.2, 0.25, font_name=FONT_NUM, size_pt=9, color=C_RUST, bold=True)
    _add_text(
        s11,
        "Fuel and COD savings accrue immediately in cash; Fleet Capacity Freed (PKR 8.11M/mo) represents deferred hiring and peak-hour surge resilience rather than immediate layoffs — which is why we model a 50% conservative pilot floor (PKR 9.49M/mo).",
        7.18, 4.98, 5.30, 1.60, font_name=FONT_BODY, size_pt=10.5, color=C_INK,
    )

    # ── SLIDE 12: DARK CLOSING — SWITCHBACK A/B TEST & DEMO HANDOVER ─────────
    s12 = prs.slides.add_slide(blank)
    _set_bg(s12, C_DARK_BG)
    _add_rect(s12, 0.65, 0.72, 0.85, 0.06, fill_color=C_RUST)
    _add_text(
        s12, "11 · PRODUCTION ROLLOUT & 10-MINUTE LIVE DEMO HANDOVER",
        0.65, 0.90, 11.5, 0.28, font_name=FONT_NUM, size_pt=10, color=C_SAND, bold=True,
    )
    _add_text(
        s12, "7-Day Switchback A/B Rollout With Hard SLA Guardrails",
        0.65, 1.30, 11.8, 0.65, font_name=FONT_HEAD, size_pt=28, color=C_CHALK, bold=True,
    )

    cols = [
        (
            "1 · SWITCHBACK EXPERIMENT",
            [
                ("Design", "Cluster-randomized 2-hour switchback across all 12 Lahore hubs."),
                ("Washout", "20-minute buffer between arms prevents rider-pool spillover."),
                ("Statistical Power", "12,631 orders/arm (design effect 2.2x) detects 1.5 pp late-rate MDE in 7 days."),
            ],
        ),
        (
            "2 · GUARDRAILS & ROLLBACK",
            [
                ("Express <1 PM SLA", "Must remain >= 95.0% throughout all treatment windows."),
                ("Calibration & Fairness", "80% ETA coverage >= 78.0% and rider Gini <= 0.15."),
                ("Auto-Rollback", "Instant fallback to Greedy if late rate > +2.0 pp or dispatch p95 > 250 ms."),
            ],
        ),
        (
            "3 · 10-MIN DEMO CHECKLIST",
            [
                ("Live Console View 10", "Runs all 8 required scenarios via REST/WebSockets in 1 click."),
                ("Deployment Stack", "Docker Compose: PostGIS + Redis + Redpanda + OSRM + Prometheus."),
                ("CI Verification", "Ruff (0 err), MyPy (31 files clean), Pytest (30/30 passed)."),
            ],
        ),
    ]
    for i, (heading, bullets) in enumerate(cols):
        x = 0.65 + i * 4.1
        _add_rect(s12, x, 2.25, 3.83, 4.15, fill_color=RGBColor(0x14, 0x35, 0x28), border_color=RGBColor(0x2D, 0x52, 0x42))
        _add_text(s12, heading, x + 0.22, 2.45, 3.4, 0.30, font_name=FONT_NUM, size_pt=9.5, color=C_SAND, bold=True)
        _add_bullets(
            s12, bullets, x + 0.22, 2.90, 3.4, 3.3,
            size_pt=10.5, lead_color=C_CHALK, body_color=RGBColor(0xC9, 0xD3, 0xCC),
        )

    _add_text(
        s12,
        "Live Console: https://raftarexpress-last-mile-logistics.onrender.com   ·   Repo: github.com/UmerSahi/raftarexpress-last-mile-logistics",
        0.65, 6.78, 12.0, 0.30, font_name=FONT_NUM, size_pt=9.5, color=C_SAND,
    )

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(OUT_PATH))
    return OUT_PATH


if __name__ == "__main__":
    out = build_deck()
    print(f"Saved presentation: {out}")
