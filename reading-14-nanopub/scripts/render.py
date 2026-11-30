"""Deterministic SVG figures for a nanopub-claims payload.

Three public functions, all pure standard library:

    nanopub_svg(payload, width=980)        one claim -> one four-graph nanopublication
    claims_strip_svg(payload, width=980)   every claim as an evidence bar, sorted by confidence
    benchmark_svg(report)                  skill vs single-pass baseline, grouped bars

Design rules:
- self-contained SVG 1.1: no scripts, no raster images, no external font files;
- every text node goes through html.escape(), so quotes, ``<``, ``&`` and CJK stay XML-legal;
- the drawing is laid out on a 980-unit canvas and scaled with the viewBox, so ``width`` changes
  the rendered size without moving a single element.
"""

import html
import math
import re

FONT = "Inter, Segoe UI, Helvetica, Arial, sans-serif"

INK = "#101828"
MUTED = "#667085"
FAINT = "#98A2B3"
LINE = "#D0D5DD"
HAIR = "#EAECF0"
PANEL = "#F9FAFB"
BLUE = "#1D4ED8"
GREEN = "#067647"
AMBER = "#B54708"
RED = "#B42318"

DESIGN_W = 980


def _esc(value):
    return html.escape("" if value is None else str(value), quote=True)


def _clean(value):
    return " ".join(str(value or "").split())


def _clip(value, limit):
    text = _clean(value)
    if limit <= 0:
        return ""
    if len(text) <= limit:
        return text
    return text[: max(1, limit - 1)].rstrip() + "…"


def _wrap(value, limit, max_lines):
    text = _clean(value)
    lines = []
    while text and len(lines) < max_lines:
        if len(text) <= limit:
            lines.append(text)
            text = ""
            break
        cut = text.rfind(" ", 0, limit + 1)
        if cut < limit // 2:
            cut = limit
        lines.append(text[:cut].rstrip())
        text = text[cut:].strip()
    if text:
        lines[-1] = _clip(lines[-1] + " " + text, limit)
    return lines or [""]


def _confidence(claim):
    try:
        value = float(claim.get("confidence"))
    except (TypeError, ValueError):
        return 0.0
    return min(1.0, max(0.0, value))


def _locator(claim):
    return ((claim.get("provenance") or {}).get("locator") or {})


def _text(x, y, value, size=11, weight="normal", fill=INK, anchor="start", opacity=None,
          letter_spacing=None):
    extra = ""
    if opacity is not None:
        extra += ' opacity="%s"' % opacity
    if letter_spacing is not None:
        extra += ' letter-spacing="%s"' % letter_spacing
    return (
        '<text x="%.1f" y="%.1f" font-size="%s" font-weight="%s" fill="%s" '
        'text-anchor="%s"%s>%s</text>'
        % (x, y, size, weight, fill, anchor, extra, _esc(value))
    )


def _rect(x, y, w, h, fill="none", rx=0, stroke=None, sw=1, dash=None, opacity=None):
    extra = ""
    if stroke:
        extra += ' stroke="%s" stroke-width="%s"' % (stroke, sw)
    if dash:
        extra += ' stroke-dasharray="%s"' % dash
    if opacity is not None:
        extra += ' opacity="%s"' % opacity
    return (
        '<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="%s" fill="%s"%s/>'
        % (x, y, w, h, rx, fill, extra)
    )


def _line(x1, y1, x2, y2, stroke=LINE, sw=1, dash=None):
    extra = ' stroke-dasharray="%s"' % dash if dash else ""
    return (
        '<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="%s"%s/>'
        % (x1, y1, x2, y2, stroke, sw, extra)
    )


def _arrow(path, color=FAINT, sw=1.4):
    return (
        '<path d="%s" fill="none" stroke="%s" stroke-width="%s" '
        'marker-end="url(#arrow-%s)"/>' % (path, color, sw, color.lstrip("#"))
    )


def _defs():
    markers = "".join(
        '<marker id="arrow-%s" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
        'markerHeight="7" orient="auto-start-reverse">'
        '<path d="M 0 0 L 10 5 L 0 10 z" fill="%s"/></marker>' % (color.lstrip("#"), color)
        for color in (FAINT, BLUE, GREEN, AMBER, INK)
    )
    return "<defs>" + markers + "</defs>"


def _canvas(width, design_h, label, body):
    width = max(320, int(width or DESIGN_W))
    height = int(round(design_h * width / DESIGN_W))
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
        'viewBox="0 0 %d %d" role="img" aria-label="%s">'
        "<title>%s</title>%s"
        '<rect width="%d" height="%d" fill="#FFFFFF"/>'
        '<g font-family="%s">%s</g></svg>'
        % (width, height, DESIGN_W, design_h, _esc(label), _esc(label), _defs(),
           DESIGN_W, design_h, FONT, body)
    )


# --------------------------------------------------------------------------- nanopub


def nanopub_svg(payload, width=980):
    """Paper node -> first three claims -> the four graphs of one nanopublication."""
    payload = payload or {}
    document = payload.get("document") or {}
    claims = [c for c in (payload.get("claims") or []) if isinstance(c, dict)]
    counts = payload.get("counts") or {}
    qa = payload.get("qa") or {}
    nps = payload.get("nanopublications") or {}

    total = counts.get("claims")
    if total is None:
        total = len(claims)
    quads = counts.get("quads")
    if quads is None:
        quads = sum(int((c.get("nanopub") or {}).get("quads") or 0) for c in claims)
    graphs = counts.get("graphs")
    if graphs is None:
        graphs = 4 * int(total or 0)
    verbatim = qa.get("evidence_verbatim_rate")
    if verbatim is None:
        kept = sum(1 for c in claims if (c.get("evidence") or {}).get("verbatim"))
        verbatim = (kept / len(claims)) if claims else 0.0
    roundtrip = "ok" if nps.get("roundtrip_ok") else "fail"

    body = []

    # ---- header
    body.append(_text(28, 42, "From one paper to one nanopublication", 19, "700"))
    body.append(_text(
        28, 64,
        "Each extracted claim becomes a four-graph nanopublication — not a summary paragraph.",
        10.5, fill=MUTED))
    body.append(_text(DESIGN_W - 28, 42, "figure · read left to right", 8.5, fill=FAINT,
                      anchor="end", letter_spacing="0.4"))

    # ---- paper card
    px, py, pw, ph = 28, 232, 180, 176
    body.append(_rect(px, py, pw, ph, "#FFFFFF", 10, LINE))
    body.append(_text(px + 14, py + 22, "DOCUMENT", 8, "700", MUTED, letter_spacing="1.1"))
    body.append(_rect(px + 14, py + 30, 26, 3, BLUE, 1.5))
    title_lines = _wrap(document.get("title") or "untitled paper", 24, 3)
    for i, line in enumerate(title_lines):
        body.append(_text(px + 14, py + 50 + i * 16, line, 11.5, "600"))
    base = py + 50 + len(title_lines) * 16 + 6
    authors = document.get("authors") or []
    body.append(_text(px + 14, base + 8, _clip(", ".join(authors), 32) or "authors not reported",
                      8.5, fill=MUTED))
    meta = []
    if document.get("year"):
        meta.append(str(document["year"]))
    if document.get("pages"):
        meta.append("%s pages" % document["pages"])
    body.append(_text(px + 14, base + 23, " · ".join(meta) or "year not reported", 8.5, fill=MUTED))
    doi = document.get("doi")
    body.append(_text(px + 14, base + 38, "doi: " + (_clip(doi, 24) if doi else "not reported"),
                      8.5, fill=FAINT))

    # ---- claim cards
    body.append(_text(242, 158, "EXTRACTED CLAIMS", 8, "700", MUTED, letter_spacing="1.1"))
    body.append(_text(562, 158, "first %d of %d" % (min(3, len(claims)), total), 8,
                      fill=FAINT, anchor="end"))
    card_x, card_w, card_h = 242, 320, 108
    shown = claims[:3]
    if not shown:
        body.append(_rect(card_x, 168, card_w, card_h, PANEL, 8, HAIR))
        body.append(_text(card_x + 16, 190, "no claims in payload", 9.5, fill=MUTED))
    for index, claim in enumerate(shown):
        y = 168 + index * (card_h + 12)
        body.append(_rect(card_x, y, card_w, card_h, "#FFFFFF", 8, LINE))
        body.append(_rect(card_x + 10, y + 10, 44, 16, "#EFF4FF", 4))
        body.append(_text(card_x + 32, y + 21.5, _clip(claim.get("claim_id") or "claim", 8),
                          7.8, "700", BLUE, anchor="middle"))
        body.append(_text(card_x + card_w - 10, y + 21.5,
                          "confidence %.2f" % _confidence(claim), 7.8, fill=MUTED, anchor="end"))
        for i, line in enumerate(_wrap(claim.get("claim") or "", 50, 2)):
            body.append(_text(card_x + 10, y + 45 + i * 13, line, 10, "500"))
        body.append(_line(card_x + 10, y + 65, card_x + card_w - 10, y + 65, HAIR))
        body.append(_text(card_x + 10, y + 79, "S", 8, "700", BLUE))
        body.append(_text(card_x + 21, y + 79, _clip(claim.get("subject"), 62), 8.5, fill=MUTED))
        body.append(_text(card_x + 10, y + 91, "R", 8, "700", GREEN))
        body.append(_text(card_x + 21, y + 91, _clip(claim.get("relation"), 62), 8.5, fill=MUTED))
        body.append(_text(card_x + 10, y + 103, "O", 8, "700", AMBER))
        body.append(_text(card_x + 21, y + 103, _clip(claim.get("object"), 62), 8.5, fill=MUTED))

    # ---- arrows into the graph block
    body.append(_arrow("M 208 326 H 236", FAINT))
    body.append(_text(222, 318, "read", 7.5, fill=FAINT, anchor="middle"))

    # ---- graph panel
    gx, gy, gw, gh = 604, 140, 348, 282
    body.append(_rect(gx, gy, gw, gh, PANEL, 12, HAIR))
    body.append(_text(gx + 14, gy + 20, "ONE NANOPUBLICATION", 8, "700", MUTED,
                      letter_spacing="1.1"))

    boxes = [
        ("head", "nanopub head", INK),
        ("assertion", "claim triples", BLUE),
        ("provenance", "quote + locator", GREEN),
        ("pubinfo", "created · license", AMBER),
    ]
    box_x0, box_w, box_h, box_gap, box_y = 616, 75, 84, 8, 196
    centers = []
    for i, (name, sub, color) in enumerate(boxes):
        bx = box_x0 + i * (box_w + box_gap)
        centers.append(bx + box_w / 2.0)
        body.append(_rect(bx, box_y, box_w, box_h, "#FFFFFF", 7, LINE))
        body.append(_rect(bx, box_y, 3, box_h, color, 1.5))
        body.append(_text(bx + box_w / 2.0, box_y + 27, name, 10.5, "700", color,
                          anchor="middle"))
        body.append(_text(bx + box_w / 2.0, box_y + 44, sub, 7.5, fill=MUTED,
                          anchor="middle"))
        body.append(_text(bx + box_w / 2.0, box_y + 62, "graph %d" % (i + 1), 7.5,
                          fill=FAINT, anchor="middle"))

    body.append(_arrow("M 562 248 H 598", FAINT))
    body.append(_text(580, 240, "1 claim", 7.5, fill=FAINT, anchor="middle"))

    # head -> assertion / provenance / pubinfo, drawn as a bus plus three up-arrows
    bus_y = 316
    body.append('<path d="M %.1f %.1f V %.1f H %.1f" fill="none" stroke="%s" stroke-width="1.4"/>'
                % (centers[0], box_y + box_h, bus_y, centers[3], FAINT))
    for i, color in ((1, BLUE), (2, GREEN), (3, AMBER)):
        body.append(_arrow("M %.1f %.1f V %.1f" % (centers[i], bus_y, box_y + box_h + 4), color))
        body.append(_text(centers[i], bus_y + 20,
                          ["", "np:hasAssertion", "np:hasProvenance", "np:hasPublicationInfo"][i],
                          7.3, fill=color, anchor="middle"))

    body.append(_text(gx + 14, gy + 214, "%d nanopublications" % int(total or 0), 15, "700"))
    body.append(_text(gx + 14, gy + 234, "%d quads · %d graphs" % (quads, graphs), 9,
                      fill=MUTED))
    body.append(_text(gx + 14, gy + 250, "TriG re-parsed: %s" % roundtrip, 8.5,
                      fill=GREEN if roundtrip == "ok" else RED))

    # ---- footer
    body.append(_line(28, 536, 952, 536, HAIR))
    body.append(_text(
        28, 560,
        "claims=%d · quads=%d · roundtrip=%s · verbatim=%.2f"
        % (total, quads, roundtrip, float(verbatim)),
        11.5, "600"))
    body.append(_text(952, 560, _clip(payload.get("case_id") or "run", 40), 8, fill=FAINT,
                      anchor="end"))

    label = "How one paper becomes nanopublications: claims, four graphs, export totals"
    return _canvas(width, 584, label, "".join(body))


# --------------------------------------------------------------------------- claims strip


def _section_number(claim, order):
    section = _clean(_locator(claim).get("section"))
    match = re.match(r"^(\d+)", section)
    if match:
        return int(match.group(1))
    if section.lower().startswith("abstract"):
        return 0
    key = section.lower() or "?"
    if key not in order:
        order[key] = len(order)
    return order[key]


def _paragraph_labels(claims):
    """'S2-P11 · p0001_b006' — section, paragraph ordinal inside the section, block id."""
    sections = {}
    state = {}
    labels = {}
    for claim in claims:
        loc = _locator(claim)
        sec = _section_number(claim, sections)
        unit = _clean((claim.get("evidence") or {}).get("unit_id") or "")
        key = (sec, unit)
        if key not in state:
            state[key] = len(state) + 1
        block = _clean(loc.get("block_id")) or "block?"
        labels[id(claim)] = "S%d-P%d · %s" % (sec, state[key], _clip(block, 18))
    return labels


def claims_strip_svg(payload, width=980):
    """One row per claim: claim text, a 0-1 confidence bar, a section/block locator."""
    payload = payload or {}
    claims = [c for c in (payload.get("claims") or []) if isinstance(c, dict)]
    total = len(claims)
    ordered = sorted(claims, key=lambda c: -_confidence(c))
    shown = ordered[:20]
    labels = _paragraph_labels(shown)

    row_h = 34
    top = 108
    design_h = top + max(1, len(shown)) * row_h + 54
    body = []

    body.append(_text(28, 40, "Claim evidence strip — how strong, and where", 19, "700"))
    body.append(_text(
        28, 62,
        "%d claims · sorted by confidence · showing %d · bar = confidence · "
        "tail = section-paragraph · page_block" % (total, len(shown)),
        10.5, fill=MUTED))

    track_x, track_w = 470, 350
    ticks = [0.0, 0.25, 0.5, 0.75, 1.0]
    for tick in ticks:
        x = track_x + track_w * tick
        body.append(_text(x, 92, ("%g" % tick), 8, fill=FAINT, anchor="middle"))

    if not shown:
        body.append(_text(28, top + 24, "no claims in payload", 10.5, fill=MUTED))

    for index, claim in enumerate(shown):
        y = top + index * row_h
        confidence = _confidence(claim)
        color = GREEN if confidence >= 0.85 else (BLUE if confidence >= 0.65 else AMBER)
        body.append(_rect(20, y - 4, 944, 30, "#FAFAFA" if index % 2 else "#FFFFFF", 4))
        body.append(_text(28, y + 14, _clip(claim.get("claim_id") or "-", 7), 8.3, "700",
                          FAINT))
        body.append(_text(66, y + 14, _clip(claim.get("claim"), 70), 10))

        body.append(_rect(track_x, y + 7, track_w, 6, HAIR, 3))
        for tick in ticks:
            x = track_x + track_w * tick
            body.append(_line(x, y + 3, x, y + 17, "#F2F4F7", 1))
        if confidence > 0:
            body.append(_rect(track_x, y + 7, max(2.0, track_w * confidence), 6, color, 3))
        body.append('<circle cx="%.1f" cy="%.1f" r="4.5" fill="#FFFFFF" stroke="%s" '
                    'stroke-width="2"/>' % (track_x + track_w * confidence, y + 10, color))
        body.append(_text(track_x + track_w + 8, y + 14, "%.2f" % confidence, 8.8, "700",
                          color))
        body.append(_text(track_x + track_w + 50, y + 14, labels.get(id(claim), "S?-P?"),
                          8.3, fill=MUTED))

    footer_y = top + max(1, len(shown)) * row_h
    body.append(_line(28, footer_y + 2, 952, footer_y + 2, HAIR))
    body.append(_text(
        28, footer_y + 22,
        "Low-confidence claims are not hidden — they are the ones to check first. "
        "Locator jumps to the page/block in assertions.md.",
        8.5, fill=MUTED))

    label = "Each claim with a 0-1 confidence bar and its section/block locator"
    return _canvas(width, design_h, label, "".join(body))


# --------------------------------------------------------------------------- benchmark


def benchmark_svg(report):
    """Grouped bars: claims, atomicity, verbatim, locator, quads (skill vs baseline)."""
    report = report or {}
    rows = report.get("rows") if isinstance(report.get("rows"), list) else None
    if rows is None:
        rows = [report] if report.get("skill") else []
    rows = [r for r in rows if isinstance(r, dict)]

    panel_h = 310
    design_h = 96 + max(1, len(rows)) * panel_h + 40
    body = []

    body.append(_text(28, 40, "A/B benchmark — skill vs a single pass", 19, "700"))
    body.append(_text(28, 60, "%d material%s · every value read from benchmark.json"
                      % (len(rows), "" if len(rows) == 1 else "s"), 10.5, fill=MUTED))
    for i, (name, color) in enumerate((("skill", BLUE), ("baseline", FAINT))):
        x = 760 + i * 96
        body.append(_rect(x, 30, 10, 10, color, 2))
        body.append(_text(x + 16, 39, name, 9.5, fill=MUTED))

    metrics = [
        ("claims", "claims", "count", False),
        ("atomicity_rate", "atomicity", "0–1", True),
        ("evidence_verbatim_rate", "verbatim", "0–1", True),
        ("locator_completeness", "locator", "0–1", True),
        ("quads", "quads", "count", False),
    ]

    if not rows:
        body.append(_text(28, 140, "no benchmark rows in report", 10.5, fill=MUTED))

    for index, row in enumerate(rows):
        y = 88 + index * panel_h
        skill = row.get("skill") or {}
        baseline = row.get("baseline") or {}
        body.append(_rect(28, y, 924, panel_h - 20, "#FFFFFF", 12, HAIR))
        body.append(_text(48, y + 32, _clip(row.get("material") or "material", 58), 13, "700"))
        pages = row.get("pages")
        body.append(_text(932, y + 32, ("%s pages" % pages) if pages else "", 9,
                          fill=FAINT, anchor="end"))

        chart_top = y + 62
        base_y = y + 232
        max_h = 152
        group_w = 166.0
        bar_w = 48
        for m, (key, label, unit, is_rate) in enumerate(metrics):
            center = 70 + (m + 0.5) * group_w
            try:
                s_val = float(skill.get(key) or 0)
            except (TypeError, ValueError):
                s_val = 0.0
            try:
                b_val = float(baseline.get(key) or 0)
            except (TypeError, ValueError):
                b_val = 0.0
            scale = 1.0 if is_rate else max(s_val, b_val, 1.0)
            for offset, value, color in ((-(bar_w / 2 + 4), s_val, BLUE),
                                         (bar_w / 2 + 4, b_val, FAINT)):
                height = max(0.0, min(max_h, value / scale * max_h))
                bx = center + offset - bar_w / 2
                if height > 0:
                    body.append(_rect(bx, base_y - height, bar_w, height, color, 4))
                display = ("%.3f" % value).rstrip("0").rstrip(".") if is_rate else (
                    "%d" % int(round(value)))
                body.append(_text(bx + bar_w / 2, base_y - height - 7, display, 9, "700",
                                  color, anchor="middle"))
            body.append(_line(center - group_w / 2 + 14, base_y + 2, center + group_w / 2 - 14,
                              base_y + 2, HAIR))
            body.append(_text(center, base_y + 22, label, 10, "600", anchor="middle"))
            body.append(_text(center, base_y + 36, unit, 7.5, fill=FAINT, anchor="middle"))
        body.append(_text(48, y + 284,
                          "skill: %s · baseline: %s" % (
                              _clip(skill.get("status") or "n/a", 24),
                              _clip(baseline.get("status") or "n/a", 30)),
                          8.2, fill=MUTED))

    body.append(_text(
        28, design_h - 16,
        "Baseline = one deterministic pass: each paragraph is one claim, no locator, no "
        "verification, no export. Counts are scaled to the larger value; rates use 0–1.",
        8.2, fill=FAINT))

    label = "Grouped bar chart of skill versus single-pass baseline on five metrics"
    return _canvas(DESIGN_W, design_h, label, "".join(body))
