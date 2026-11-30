"""Four figures a reviewer can read in a minute.

Plain SVG, standard library only.  The figures show the *reasoning*, not decoration:
which work covers which dimension, which gap came from which evidence, which
contribution can be pointed at a figure, and what part of the library went uncited.
"""
from __future__ import annotations

import html

FONT = "font-family='Segoe UI, Helvetica, Arial, sans-serif'"
INK = "#0f172a"
MUTED = "#64748b"
LINE = "#cbd5e1"
GROUP_COLOR = {
    "review": "#94a3b8", "theory": "#a78bfa", "data": "#38bdf8", "system": "#fb923c",
    "learning": "#2563eb", "model": "#059669", "other": "#a3a3a3",
}
STATUS_COLOR = {"mapped": "#2563eb", "section_only": "#f59e0b", "author_judgment": "#ef4444"}
KIND_COLOR = {"figure": "#2563eb", "table": "#7c3aed", "results": "#059669", "section": "#94a3b8"}


def _head(width, height, title, subtitle):
    return [
        f"<svg xmlns='http://www.w3.org/2000/svg' width='{width}' height='{height}' "
        f"viewBox='0 0 {width} {height}'>",
        f"<rect width='{width}' height='{height}' fill='#ffffff'/>",
        f"<text x='24' y='30' {FONT} font-size='17' font-weight='600' fill='{INK}'>"
        f"{html.escape(title)}</text>",
        f"<text x='24' y='50' {FONT} font-size='11' fill='{MUTED}'>"
        f"{html.escape(subtitle)}</text>",
    ]


def _text(x, y, value, size=11, color=INK, anchor="start", weight="400"):
    return (f"<text x='{x}' y='{y}' {FONT} font-size='{size}' fill='{color}' "
            f"text-anchor='{anchor}' font-weight='{weight}'>{html.escape(str(value))}</text>")


def _chip(x, y, label, color, width=None, height=18):
    width = width or max(34, 6.4 * len(label) + 16)
    return [
        f"<rect x='{x}' y='{y}' width='{width:.1f}' height='{height}' rx='9' "
        f"fill='{color}' fill-opacity='0.14' stroke='{color}' stroke-width='1'/>",
        _text(x + width / 2, y + 12.6, label, 10, color, "middle", "500"),
    ], width


def _short(text, limit):
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[: limit - 1].rsplit(" ", 1)[0] + "…"


def matrix_svg(matrix, width=1000):
    axes = [("problem", "problem"), ("method", "method"), ("data", "data"), ("metric", "metric")]
    label_w, col_w, row_h, top = 300, 132, 26, 96
    rows = [(group, rid) for group in matrix["groups"] for rid in group["works"]]
    height = top + row_h * (len(rows) + len(matrix["groups"])) + 80
    parts = _head(width, height, "Which work covers which dimension",
                  "one row per work, grouped by approach; a hollow cell means the record does not report that dimension")
    for index, (axis, label) in enumerate(axes):
        parts.append(_text(label_w + index * col_w + col_w / 2, top - 10, label, 10, MUTED, "middle"))
    y = top
    current_group = None
    for group, rid in rows:
        work = matrix["works"][rid]
        if group["group"] != current_group:
            current_group = group["group"]
            color = GROUP_COLOR.get(current_group, "#94a3b8")
            parts.append(f"<rect x='20' y='{y - 16}' width='{label_w - 24}' height='19' rx='4' "
                         f"fill='{color}' fill-opacity='0.10'/>")
            parts.append(_text(28, y, group["label"], 10.5, color, "start", "600"))
            y += row_h
        parts.append(_text(label_w - 8, y + 4, f"{work['label']} · {_short(work['title'], 34)}",
                           10, INK, "end"))
        filled = 0
        for index, (axis, _label) in enumerate(axes):
            value = work["dimensions"].get(axis)
            x = label_w + index * col_w
            if value:
                filled += 1
                parts.append(f"<rect x='{x + 6}' y='{y - 10}' width='{col_w - 12}' height='{16}' rx='4' "
                             f"fill='{GROUP_COLOR.get(work['group'], '#94a3b8')}' fill-opacity='0.22'/>")
                parts.append(_text(x + col_w / 2, y + 1.5, _short(value, 20), 9.5, INK, "middle"))
            else:
                parts.append(f"<rect x='{x + 6}' y='{y - 10}' width='{col_w - 12}' height='{16}' rx='4' "
                             f"fill='none' stroke='{LINE}' stroke-dasharray='3 3'/>")
        parts.append(_text(width - 40, y + 4, f"{filled}/4", 10, MUTED, "end"))
        y += row_h
    parts.append(_text(20, height - 30,
                       "hollow cell = the record does not report that dimension (the table says the same, "
                       "so the gap in section 3 can be re-derived).", 10, MUTED))
    parts.append("</svg>")
    return "\n".join(parts)


def gap_svg(gaps, contributions, width=1000):
    row_h = 62
    height = 96 + row_h * max(1, len(gaps)) + 40
    parts = _head(width, height, "How each gap was derived, and who answers it",
                  "left: the gap and the records it came from; right: the contribution that addresses it")
    parts.append(_text(24, 76, "gap", 10, MUTED, "start", "600"))
    parts.append(_text(430, 76, "evidence in the library", 10, MUTED, "start", "600"))
    parts.append(_text(760, 76, "addressed by", 10, MUTED, "start", "600"))
    y = 96
    for gap in gaps or []:
        color = "#ef4444" if gap["kind"] == "conflicting_result" else "#0ea5e9"
        parts.append(f"<rect x='20' y='{y - 18}' width='{width - 40}' height='{row_h - 8}' rx='8' "
                     f"fill='{color}' fill-opacity='0.05'/>")
        parts.append(_text(28, y - 2, gap["gap_id"], 11, color, "start", "700"))
        parts.append(_text(64, y - 2, gap["kind"], 10.5, MUTED))
        parts.append(_text(64, y + 14, _short(gap["statement"], 58), 10, INK))
        x = 430
        for item in gap["evidence"][:3]:
            chips, used = _chip(x, y - 14, item["label"], "#475569")
            parts.extend(chips)
            x += used + 8
        answering = [c["cid"] for c in contributions if gap["gap_id"] in c["addresses_gaps"]]
        if answering:
            chips, _used = _chip(760, y - 14, "contribution " + ", ".join(answering), "#059669")
            parts.extend(chips)
        else:
            chips, _used = _chip(760, y - 14, "no contribution yet", "#ef4444")
            parts.extend(chips)
        y += row_h
    if not gaps:
        parts.append(_text(28, y, "no gap could be derived from the library", 11, MUTED))
    parts.append(_text(20, height - 18,
                       "'no contribution yet' is kept on purpose: the draft does not claim to close a gap "
                       "it has no evidence for.", 10, MUTED))
    parts.append("</svg>")
    return "\n".join(parts)


def contribution_svg(contributions, width=1000):
    row_h = 58
    height = 96 + row_h * max(1, len(contributions)) + 44
    parts = _head(width, height, "Each contribution, and where the paper shows it",
                  "blue = figure / table / results item, amber = section only, red = author judgment")
    y = 96
    for item in contributions or []:
        color = STATUS_COLOR.get(item["status"], MUTED)
        parts.append(f"<circle cx='30' cy='{y - 4}' r='5' fill='{color}'/>")
        parts.append(_text(44, y - 1, item["cid"], 11, color, "start", "700"))
        parts.append(_text(84, y - 1, _short(item["text"], 74), 10.5, INK))
        parts.append(_text(84, y + 15, item["status"].replace("_", " "), 10, color))
        x = 640
        for entry in item["evidence"][:3]:
            chips, used = _chip(x, y - 12, entry.get("label") or entry["id"], KIND_COLOR.get(entry["kind"], MUTED))
            parts.extend(chips)
            x += used + 6
        if item.get("scope"):
            parts.append(_text(84, y + 30, "scope: " + _short(item["scope"][0], 96), 9.5, MUTED))
        y += row_h
    parts.append(_text(20, height - 18,
                       "a contribution with no pointer is visible here instead of being silently upgraded.",
                       10, MUTED))
    parts.append("</svg>")
    return "\n".join(parts)


def coverage_svg(matrix, cited_rids, records_by_rid, width=1000):
    groups = matrix["groups"]
    row_h = 30
    height = 96 + row_h * max(1, len(groups)) + 60
    parts = _head(width, height, "What the draft cites, group by group",
                  "filled = cited in the draft; pale = present in the library but not cited")
    y = 96
    total = max(1, len(matrix["works"]))
    parts.append(_text(width - 30, 76, f"{len(cited_rids)}/{total} works cited", 10, MUTED, "end"))
    for group in groups:
        rids = group["works"]
        cited = [rid for rid in rids if rid in cited_rids]
        parts.append(_text(24, y + 4, group["label"], 10.5, INK))
        x = 250
        for rid in rids:
            work = matrix["works"][rid]
            filled = rid in cited_rids
            color = GROUP_COLOR.get(work["group"], "#94a3b8")
            parts.append(f"<rect x='{x}' y='{y - 10}' width='16' height='16' rx='4' "
                         f"fill='{color}' fill-opacity='{0.85 if filled else 0.18}'/>")
            x += 24
        parts.append(_text(width - 200, y + 4, f"{len(cited)}/{len(rids)}", 10, MUTED))
        y += row_h
    years = sorted({work["year"] for work in matrix["works"].values() if work.get("year")})
    if years:
        parts.append(_text(24, height - 22, "library years: " + ", ".join(str(year) for year in years),
                           10, MUTED))
    parts.append("</svg>")
    return "\n".join(parts)


def mermaid_flow(matrix, gaps):
    lines = ["```mermaid", "flowchart LR"]
    for index, group in enumerate(matrix["groups"], start=1):
        lines.append(f"  G{index}[\"{group['label']} ({len(group['works'])})\"]")
    for index, gap in enumerate(gaps or [], start=1):
        lines.append(f"  P{index}{{\"{gap['kind']}\"}}")
    for index in range(1, len(matrix["groups"])):
        lines.append(f"  G{index} --> G{index + 1}")
    lines.append("```")
    return "\n".join(lines)
