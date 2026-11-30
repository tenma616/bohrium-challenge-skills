"""Make the parse inspectable at a glance: page maps, an order chain, an A/B chart.

Everything here is plain standard library (``html``, ``json``) and emits
self-contained SVG / Mermaid text.  Nothing in this module is allowed to be
load-bearing for the parse itself: callers wrap every entry point in
``try/except`` and keep writing the real artifacts when a drawing fails.

Three public functions:

  ``layout_svg(doc_info, page_no=1, width=900)``
      The page's blocks drawn at their PDF bboxes (y axis down), one colour per
      role, the reading-order number in each box's top-left corner, furniture as
      dashed grey boxes, plus a legend and ``blocks=/columns=/furniture=`` stats.
      This is the fastest way to see whether a two-column page was read down
      column 1 before column 2.

  ``reading_order_md(doc_info)``
      A Mermaid ``graph TD`` chain of the first blocks, for Markdown viewers.

  ``benchmark_svg(report)``
      Grouped bars for the benchmark report: order LCS / table exact / formula
      carets, skill next to the naive-text baseline.
"""
from __future__ import annotations

import html

# role -> stroke colour; the fill is the same colour at low opacity.
ROLE_COLORS = {
    "heading": "#2f6fb2",
    "body": "#4f9160",
    "abstract": "#8a63a8",
    "caption": "#d08a2e",
    "table_cell": "#b04f4a",
    "footnote": "#b08c1f",
    "reference": "#3d8a8f",
    "furniture": "#8d939c",
}
LEGEND_ORDER = ["heading", "body", "abstract", "caption", "table_cell",
                "footnote", "reference", "furniture"]

BG = "#fbfbfd"
INK = "#1d2733"
MUTED = "#6c7786"
RULE = "#dde3ec"

MARGIN = 24
HEADER_H = 96
FOOTER_H = 40
MAX_MAP_H = 680
LEGEND_W = 292


def _esc(value):
    return html.escape(str(value), quote=True)


def _num(value, digits=1):
    try:
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return "0"


def _message_svg(text, width=900, height=180):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="Segoe UI, Noto Sans SC, Arial, sans-serif">\n'
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>\n'
        f'<text x="24" y="56" font-size="16" fill="{INK}">{_esc(text)}</text>\n'
        "</svg>"
    )


def page_blocks(page):
    """Blocks of one page in reading order (furniture is not in this list)."""
    return sorted(page.get("blocks") or [], key=lambda b: b.get("order") or 0)


def _column_bands(page):
    """Horizontal extents of each column, from the detected gutters."""
    pw = float(page.get("width") or 612)
    gutters = page.get("gutters") or []
    edges = [0.0]
    for gutter in gutters:
        if len(gutter) >= 2:
            edges.extend([float(gutter[0]), float(gutter[1])])
    edges.append(pw)
    bands = []
    for i in range(0, len(edges) - 1, 2):
        left, right = edges[i], edges[i + 1]
        if right - left > 1:
            bands.append((left, right))
    return bands or [(0.0, pw)]


def _column_notes(page, blocks):
    """Short 'col 1: #0-#5 (6 blocks)' lines for the legend."""
    per_col = {}
    for block in blocks:
        col = block.get("column")
        try:
            col = int(col)
        except (TypeError, ValueError):
            col = -1
        per_col.setdefault(col, []).append(block.get("order"))
    notes = []
    for col in sorted(c for c in per_col if c >= 0):
        orders = [o for o in per_col[col] if isinstance(o, int)]
        if orders:
            span = f"#{min(orders)}-{max(orders)}" if min(orders) != max(orders) else f"#{min(orders)}"
            notes.append(f"col {col + 1}: {span} ({len(orders)} blocks)")
    wide = per_col.get(-1) or []
    if wide:
        notes.append(f"full width: {len(wide)} block(s)")
    return notes


def _blank_bands(page, blocks, furniture, min_gap=90.0):
    """Vertical stretches of the page that carry no block at all (paper, not a bug)."""
    ph = float(page.get("height") or 792)
    spans = []
    for box in list(furniture) + list(blocks):
        bbox = box.get("bbox") or []
        if len(bbox) >= 4:
            spans.append((float(bbox[1]), float(bbox[3])))
    if not spans:
        return []
    spans.sort()
    merged = [list(spans[0])]
    for start, end in spans[1:]:
        if start <= merged[-1][1] + 1:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    gaps = [(a[1], b[0]) for a, b in zip(merged, merged[1:]) if b[0] - a[1] >= min_gap]
    if merged[0][0] >= min_gap:
        gaps.insert(0, (0.0, merged[0][0]))
    if ph - merged[-1][1] >= min_gap:
        gaps.append((merged[-1][1], ph))
    return gaps


def layout_svg(doc_info, page_no=1, width=900):
    """SVG map of one page: bbox rectangles, role colours, reading-order numbers."""
    pages = doc_info.get("pages") or []
    if not pages:
        return _message_svg("no pages were parsed")
    page = next((p for p in pages if p.get("page") == page_no), None)
    if page is None:
        return _message_svg(f"page {page_no} is not in this document ({len(pages)} pages)")
    if page.get("width") is None or page.get("height") is None:
        return _message_svg(f"page {page_no} has no page geometry")

    blocks = page_blocks(page)
    furniture = page.get("furniture_boxes") or []
    pw, ph = float(page["width"]), float(page["height"])
    columns = page.get("column_count") or len(_column_bands(page))
    notes = _column_notes(page, blocks)

    avail = width - 2 * MARGIN
    legend_w = LEGEND_W if width >= 720 else 0
    gap = 30 if legend_w else 0
    scale = min((avail - legend_w - gap) / pw, MAX_MAP_H / ph)
    map_w, map_h = pw * scale, ph * scale

    legend_need = 20 + 20 * len(LEGEND_ORDER) + 24 + 17 * (len(notes) + 1) + 46
    height = int(round(HEADER_H + max(map_h, legend_need) + FOOTER_H))
    map_x, map_y = MARGIN, HEADER_H

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="Segoe UI, Noto Sans SC, Arial, sans-serif">',
        f'<rect width="{width}" height="{height}" fill="{BG}"/>',
    ]

    label = str(page.get("label") or "").strip()
    heading = f"Page {page_no} reading order"
    if label and label != str(page_no):
        heading += f" (printed label {label})"
    heading += f" · {columns} column{'s' if columns > 1 else ''}"
    out.append(f'<text x="{MARGIN}" y="38" font-size="21" font-weight="700" fill="{INK}">'
               f'{_esc(heading)}</text>')
    stats = f"blocks={len(blocks)}, columns={columns}, furniture={len(furniture)}"
    out.append(f'<text x="{MARGIN}" y="63" font-size="13" font-family="Consolas, monospace" '
               f'fill="#3d4b5c">{_esc(stats)}</text>')
    out.append(f'<text x="{MARGIN}" y="83" font-size="11.5" fill="{MUTED}">'
               f'Number in a box = its position in reading order (the `order` field in '
               f'blocks.jsonl).  Colour = role.  Dashed grey = furniture, removed from the '
               f'body.  Coordinates are PDF points, y down.</text>')

    # page sheet
    out.append(f'<rect x="{_num(map_x + 3)}" y="{_num(map_y + 3)}" width="{_num(map_w)}" '
               f'height="{_num(map_h)}" fill="#dfe4ec"/>')
    out.append(f'<rect x="{_num(map_x)}" y="{_num(map_y)}" width="{_num(map_w)}" '
               f'height="{_num(map_h)}" fill="#ffffff" stroke="#a9b2bf" stroke-width="1"/>')

    for start, end in _blank_bands(page, blocks, furniture):
        band_y = map_y + start * scale
        band_h = (end - start) * scale
        out.append(f'<rect x="{_num(map_x + 1)}" y="{_num(band_y)}" width="{_num(map_w - 2)}" '
                   f'height="{_num(band_h)}" fill="#f1f4f8"/>')
        out.append(f'<rect x="{_num(map_x + map_w / 2 - 108)}" y="{_num(band_y + band_h / 2 - 11)}" '
                   f'width="216" height="16" fill="#f1f4f8"/>')
        out.append(f'<text x="{_num(map_x + map_w / 2)}" y="{_num(band_y + band_h / 2 + 3)}" '
                   f'font-size="10" font-style="italic" fill="#9aa4b2" text-anchor="middle">'
                   f'blank area — no text (y {int(start)}-{int(end)} pt)</text>')

    bands = _column_bands(page)
    for i, (left, right) in enumerate(bands):
        if columns > 1 and len(bands) > 1:
            cx = map_x + (left + right) / 2 * scale
            out.append(f'<text x="{_num(cx)}" y="{_num(map_y + 13)}" font-size="9.5" '
                       f'fill="#7c8796" text-anchor="middle" letter-spacing="1">'
                       f'col {i + 1}</text>')
    for gutter in page.get("gutters") or []:
        if len(gutter) < 2:
            continue
        gx = map_x + (float(gutter[0]) + float(gutter[1])) / 2 * scale
        out.append(f'<line x1="{_num(gx)}" y1="{_num(map_y)}" x2="{_num(gx)}" '
                   f'y2="{_num(map_y + map_h)}" stroke="#8fb3d0" stroke-width="1" '
                   f'stroke-dasharray="4 4" opacity="0.8"/>')

    for fallback, block in enumerate(blocks):
        bbox = block.get("bbox") or []
        if len(bbox) < 4:
            continue
        x = map_x + float(bbox[0]) * scale
        y = map_y + float(bbox[1]) * scale
        w = max((float(bbox[2]) - float(bbox[0])) * scale, 1.0)
        h = max((float(bbox[3]) - float(bbox[1])) * scale, 1.0)
        role = block.get("role") or "body"
        color = ROLE_COLORS.get(role, ROLE_COLORS["body"])
        out.append(f'<rect x="{_num(x)}" y="{_num(y)}" width="{_num(w)}" height="{_num(h)}" '
                   f'fill="{color}" fill-opacity="0.30" stroke="{color}" stroke-width="1.1" rx="2"/>')
        order = block.get("order")
        order = order if isinstance(order, int) else fallback
        text = str(order)
        badge_w = 6.2 * len(text) + 7
        out.append(f'<rect x="{_num(x + 1.5)}" y="{_num(y + 1.5)}" width="{_num(badge_w)}" '
                   f'height="11" rx="2" fill="#1c2733" opacity="0.82"/>')
        out.append(f'<text x="{_num(x + 1.5 + badge_w / 2)}" y="{_num(y + 10.2)}" '
                   f'font-size="8.5" font-family="Consolas, monospace" fill="#ffffff" '
                   f'text-anchor="middle">{_esc(text)}</text>')

    for box in furniture:
        bbox = box.get("bbox") or []
        if len(bbox) < 4:
            continue
        x = map_x + float(bbox[0]) * scale
        y = map_y + float(bbox[1]) * scale
        w = max((float(bbox[2]) - float(bbox[0])) * scale, 1.0)
        h = max((float(bbox[3]) - float(bbox[1])) * scale, 1.0)
        out.append(f'<rect x="{_num(x)}" y="{_num(y)}" width="{_num(w)}" height="{_num(h)}" '
                   f'fill="#eef1f5" fill-opacity="0.65" stroke="#8d939c" stroke-width="1" '
                   f'stroke-dasharray="5 3" rx="2"/>')
        # A furniture strip is often only a few points tall: inside text would be
        # cut by the dashed border, so a short box puts its label beside it.
        tag_font = 8.5 if h >= 12 else 7.8
        if h >= 12:
            tag_x, anchor = x + w - 4, "end"
            tag_y = y + h / 2 + tag_font * 0.35
        else:
            page_right = map_x + map_w
            if x + w + 46 <= page_right:
                tag_x, anchor = x + w + 4, "start"
                tag_y = y + h / 2 + 3
            elif x - 46 >= map_x:
                tag_x, anchor = x - 4, "end"
                tag_y = y + h / 2 + 3
            else:  # full-width strip: caption it from above, at the left end
                tag_x, anchor = x + 2, "start"
                tag_y = y - 5
        out.append(f'<text x="{_num(tag_x)}" y="{_num(tag_y)}" '
                   f'font-size="{tag_font}" font-style="italic" fill="#6f7885" '
                   f'text-anchor="{anchor}">furniture</text>')

    # legend
    if legend_w:
        lx = map_x + map_w + gap
        out.append(f'<text x="{_num(lx)}" y="{_num(map_y + 12)}" font-size="12.5" '
                   f'font-weight="700" fill="{INK}">Role → colour</text>')
        row = map_y + 30
        for role in LEGEND_ORDER:
            color = ROLE_COLORS[role]
            count = (page.get("role_counts") or {}).get(role, 0)
            if role == "furniture":
                count = len(furniture)
            if role == "furniture":
                out.append(f'<rect x="{_num(lx)}" y="{_num(row - 9)}" width="13" height="10" rx="2" '
                           f'fill="#eef1f5" stroke="{color}" stroke-width="1" '
                           f'stroke-dasharray="3 2"/>')
            else:
                out.append(f'<rect x="{_num(lx)}" y="{_num(row - 9)}" width="13" height="10" rx="2" '
                           f'fill="{color}" fill-opacity="0.30" stroke="{color}" stroke-width="1"/>')
            text = role if not count else f"{role} ({count})"
            out.append(f'<text x="{_num(lx + 20)}" y="{_num(row)}" font-size="11.5" '
                       f'fill="#39434f">{_esc(text)}</text>')
            row += 20
        row += 10
        out.append(f'<text x="{_num(lx)}" y="{_num(row)}" font-size="11.5" font-weight="700" '
                   f'fill="#39434f">Detected columns</text>')
        row += 17
        if notes:
            for note in notes:
                out.append(f'<text x="{_num(lx)}" y="{_num(row)}" font-size="11" '
                           f'font-family="Consolas, monospace" fill="#4a5664">{_esc(note)}</text>')
                row += 17
        else:
            out.append(f'<text x="{_num(lx)}" y="{_num(row)}" font-size="11" fill="{MUTED}">'
                       f'no column split detected</text>')
            row += 17
        row += 8
        out.append(f'<text x="{_num(lx)}" y="{_num(row)}" font-size="10.5" fill="{MUTED}">'
                   f'A correct 2-column read runs down col 1,</text>')
        out.append(f'<text x="{_num(lx)}" y="{_num(row + 14)}" font-size="10.5" fill="{MUTED}">'
                   f'then col 2 — never left-right zig-zag.</text>')

    out.append(f'<text x="{MARGIN}" y="{height - 14}" font-size="10" fill="{MUTED}">'
               f'generated by skill/scripts/render.py from the layout pass · '
               f'page {page_no} of {len(pages)}</text>')
    out.append("</svg>")
    return "\n".join(out)


def _mermaid_label(text, limit=64):
    cleaned = str(text)
    for bad in ('"', "[", "]", "{", "}", "(", ")", "|", "<", ">"):
        cleaned = cleaned.replace(bad, " ")
    cleaned = " ".join(cleaned.split())
    return cleaned[:limit]


def reading_order_md(doc_info, limit=12):
    """Mermaid chain of the first ``limit`` blocks, page-major, in reading order."""
    ordered = []
    for page in doc_info.get("pages") or []:
        for block in page_blocks(page):
            if block.get("role") == "furniture":
                continue
            ordered.append((page, block))
    lines = ["```mermaid", "graph TD"]
    if not ordered:
        lines.append('  n0["no blocks on any page"]')
        lines.append("```")
        return "\n".join(lines)
    nodes = []
    for i, (page, block) in enumerate(ordered[:limit], start=1):
        block_id = str(block.get("block_id") or "?").split("#")[0]
        label = _mermaid_label(f"p{page.get('page')} {block_id} {block.get('role') or 'body'}")
        nodes.append((f"n{i}", label))
    for node, label in nodes:
        lines.append(f'  {node}["{label}"]')
    for (left, _), (right, _) in zip(nodes, nodes[1:]):
        lines.append(f"  {left} --> {right}")
    if len(ordered) > limit:
        lines.append(f"  %% {len(ordered) - limit} further blocks continue in blocks.jsonl order")
    lines.append("```")
    return "\n".join(lines)


def _rate(numerator, denominator):
    try:
        numerator, denominator = float(numerator or 0), float(denominator or 0)
    except (TypeError, ValueError):
        return 0.0
    return numerator / denominator if denominator else 0.0


def benchmark_svg(report, width=820, height=470):
    """Grouped bars: order LCS, table exact, formula carets — skill vs baseline."""
    summary = (report or {}).get("summary") or {}
    fixtures = (report or {}).get("fixtures") or {}
    tables = summary.get("tables")
    if tables is None:
        tables = sum(int(f.get("tables") or 0) for f in fixtures.values())
    tables_exact = summary.get("tables_exact")
    if tables_exact is None:
        tables_exact = sum(int(f.get("tables_exact") or 0) for f in fixtures.values())
    formulas = sum(int(f.get("formulas") or 0) for f in fixtures.values())
    carets = summary.get("formula_carets")
    if carets is None:
        carets = sum(int(f.get("formula_carets") or 0) for f in fixtures.values())
    order_skill = summary.get("order_skill_mean") or 0.0
    order_base = summary.get("order_baseline_file_mean") or 0.0

    groups = [
        {"title": "order LCS", "skill": float(order_skill), "baseline": float(order_base),
         "skill_text": f"{float(order_skill):.3f}", "baseline_text": f"{float(order_base):.3f}",
         "note": "mean block-order agreement"},
        {"title": "table exact", "skill": _rate(tables_exact, tables), "baseline": 0.0,
         "skill_text": f"{int(tables_exact)}/{int(tables)}", "baseline_text": "0",
         "note": f"{int(tables_exact)} of {int(tables)} grids exact"},
        {"title": "formula carets", "skill": _rate(carets, formulas), "baseline": 0.0,
         "skill_text": f"{int(carets)}/{int(formulas)}", "baseline_text": "0",
         "note": f"{int(carets)} of {int(formulas)} keep ^{{}}/_{{}}"},
    ]

    left, right = 76, width - 40
    top, bottom = 120, 372
    span = bottom - top
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="Segoe UI, Noto Sans SC, Arial, sans-serif">',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="{left}" y="40" font-size="20" font-weight="700" fill="{INK}">'
        f'Measured A/B: skill vs. naive text dump</text>',
        f'<text x="{left}" y="63" font-size="11.5" fill="{MUTED}">'
        f'source: benchmark.json · 0-1 scale, higher is better · same fixtures for both sides</text>',
    ]

    # legend
    out.append(f'<rect x="{width - 226}" y="30" width="14" height="11" rx="2" fill="#2f6fb2"/>')
    out.append(f'<text x="{width - 206}" y="40" font-size="11.5" fill="#39434f">skill</text>')
    out.append(f'<rect x="{width - 150}" y="30" width="14" height="11" rx="2" fill="#c1554d"/>')
    out.append(f'<text x="{width - 130}" y="40" font-size="11.5" fill="#39434f">baseline</text>')

    for i in range(5):
        value = i / 4
        y = bottom - value * span
        out.append(f'<line x1="{left}" y1="{_num(y)}" x2="{right}" y2="{_num(y)}" '
                   f'stroke="{RULE}" stroke-width="1"/>')
        out.append(f'<text x="{left - 10}" y="{_num(y + 4)}" font-size="10.5" fill="{MUTED}" '
                   f'text-anchor="end">{value:.2f}</text>')
    out.append(f'<line x1="{left}" y1="{bottom}" x2="{right}" y2="{bottom}" '
               f'stroke="#9aa4b2" stroke-width="1"/>')

    band = (right - left) / len(groups)
    bar_w = min(52.0, band * 0.22)
    gap = 10.0
    for i, group in enumerate(groups):
        center = left + (i + 0.5) * band
        skill_x = center - bar_w - gap / 2
        base_x = center + gap / 2
        for x, value, text, color in (
            (skill_x, group["skill"], group["skill_text"], "#2f6fb2"),
            (base_x, group["baseline"], group["baseline_text"], "#c1554d"),
        ):
            value = max(0.0, min(1.0, float(value)))
            h = max(value * span, 1.5)
            y = bottom - h
            out.append(f'<rect x="{_num(x)}" y="{_num(y)}" width="{_num(bar_w)}" '
                       f'height="{_num(h)}" rx="2" fill="{color}"/>')
            out.append(f'<text x="{_num(x + bar_w / 2)}" y="{_num(y - 6)}" font-size="11" '
                       f'font-family="Consolas, monospace" fill="#2b3642" text-anchor="middle">'
                       f'{_esc(text)}</text>')
        out.append(f'<text x="{_num(center)}" y="{bottom + 24}" font-size="12.5" '
                   f'font-weight="700" fill="{INK}" text-anchor="middle">'
                   f'{_esc(group["title"])}</text>')
        out.append(f'<text x="{_num(center)}" y="{bottom + 41}" font-size="10.5" '
                   f'fill="{MUTED}" text-anchor="middle">{_esc(group["note"])}</text>')

    out.append(f'<text x="{left}" y="{height - 42}" font-size="10.5" fill="{MUTED}">'
               f'Table and formula baselines are 0 by construction: a plain text dump has no '
               f'table grid and no ^{{}}/_{{}} notation.</text>')
    out.append(f'<text x="{left}" y="{height - 26}" font-size="10.5" fill="{MUTED}">'
               f'Order LCS compares the emitted block sequence with the PDF text order; '
               f'f03/f04/f05/f07/f08/f11 have no order score (no comparable text).</text>')
    out.append(f'<text x="{left}" y="{height - 10}" font-size="10.5" fill="{MUTED}">'
               f'generated by tools/benchmark.py via skill/scripts/render.py</text>')
    out.append("</svg>")
    return "\n".join(out)
