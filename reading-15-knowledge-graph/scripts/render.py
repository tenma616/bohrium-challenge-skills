"""Rendering: a graph a human can actually look at.

Reviewers read pictures before tables.  Everything here is deterministic SVG and
Mermaid text — no plotting library, no browser, so the same bytes come out of
``cli.py all`` on any machine.
"""
from __future__ import annotations

import html
import re

TYPE_ORDER = ("system", "material", "method", "dataset", "task", "metric", "finding", "researcher")
TYPE_COLOR = {
    "system": "#2563eb",
    "material": "#0f766e",
    "method": "#7c3aed",
    "dataset": "#b45309",
    "task": "#be123c",
    "metric": "#475569",
    "finding": "#a16207",
    "researcher": "#0e7490",
    "unknown": "#6b7280",
}
TYPE_FILL = {
    "system": "#dbeafe",
    "material": "#ccfbf1",
    "method": "#ede9fe",
    "dataset": "#fef3c7",
    "task": "#ffe4e6",
    "metric": "#f1f5f9",
    "finding": "#fef9c3",
    "researcher": "#cffafe",
    "unknown": "#f3f4f6",
}

FONT = "Inter, Segoe UI, Helvetica, Arial, sans-serif"


def _columns(nodes):
    groups = {}
    for node in nodes:
        groups.setdefault(node.get("type") or "unknown", []).append(node)
    ordered = [t for t in TYPE_ORDER if t in groups] + [t for t in groups if t not in TYPE_ORDER]
    return [(type_name, sorted(groups[type_name], key=lambda n: (n.get("label") or "").lower())) for type_name in ordered]


def _wrap(label, width=22):
    words, lines, current = (label or "").split(), [], ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if len(candidate) <= width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines[:2] or [""]


def graph_svg(graph, conflicts=None, width=1100):
    """Layered SVG: linked entities by type on the left, isolated mentions parked apart."""
    conflicts = conflicts or []
    conflict_ids = set()
    for conflict in conflicts:
        for member in conflict.get("members") or []:
            conflict_ids.add((member.get("source_id"), (member.get("label") or "").lower()))

    degree = {}
    for edge in graph["edges"]:
        degree[edge["subject"]] = degree.get(edge["subject"], 0) + 1
        degree[edge["object"]] = degree.get(edge["object"], 0) + 1
    linked = [n for n in graph["nodes"] if degree.get(n["entity_id"])]
    isolated = [n for n in graph["nodes"] if not degree.get(n["entity_id"])]

    box_w, gap_x, top = 168, 300, 78
    line_h, base_h, gap_y = 14, 40, 16

    def box_for(node):
        lines = _wrap(node.get("label") or "", 24)
        return box_w, base_h + line_h * (len(lines) - 1), lines

    columns = []
    for type_name in [t for t in TYPE_ORDER if any(n.get("type") == t for n in linked)] + [
        t for t in {n.get("type") for n in linked} if t not in TYPE_ORDER
    ]:
        group = sorted((n for n in linked if n.get("type") == type_name), key=lambda n: (n.get("label") or "").lower())
        if group:
            columns.append((type_name, group))

    positions, cursor_y = {}, {}
    for index, (_type_name, group) in enumerate(columns):
        x = 40 + index * gap_x
        y = top
        for node in group:
            _w, height, _lines = box_for(node)
            positions[node["entity_id"]] = (x, y, height)
            y += height + gap_y
        cursor_y[index] = y
    linked_bottom = max((y for _x, y, h in positions.values()), default=top) + 30

    # isolated entities: compact grid under the linked part, never hidden
    iso_x0, iso_y0 = 40, linked_bottom + 34
    per_row = max(1, (width - 80) // (box_w + 12))
    for index, node in enumerate(isolated):
        _w, height, _lines = box_for(node)
        col, row = index % per_row, index // per_row
        positions[node["entity_id"]] = (iso_x0 + col * (box_w + 12), iso_y0 + 34 + row * (height + 12), height)

    content_bottom = max((y + h for _x, y, h in positions.values()), default=320)
    height = max(360, content_bottom + 62)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="{FONT}" role="img" aria-label="knowledge graph">',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="40" y="30" font-size="18" font-weight="600" fill="#0f172a">Evidence-anchored knowledge graph</text>',
        f'<text x="40" y="50" font-size="12" fill="#475569">'
        f'{graph["stats"]["nodes"]} entities · {graph["stats"]["edges"]} relations · '
        f'{graph["stats"]["papers"]} papers · every edge carries a paragraph id and a verbatim quote</text>',
        '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
        'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#334155"/></marker></defs>',
    ]

    edge_parts = []
    used_labels = []
    for index, edge in enumerate(graph["edges"]):
        if edge["subject"] not in positions or edge["object"] not in positions:
            continue
        sx, sy, sh = positions[edge["subject"]]
        ox, oy, oh = positions[edge["object"]]
        x1, y1 = sx + box_w, sy + sh / 2
        x2, y2 = ox, oy + oh / 2
        mx = (x1 + x2) / 2
        weak = edge.get("support") != "direct"
        colour = "#94a3b8" if weak else "#334155"
        dash = ' stroke-dasharray="6 4"' if weak else ""
        edge_parts.append(
            f'<path d="M{x1},{y1} C{mx},{y1} {mx},{y2} {x2},{y2}" fill="none" stroke="{colour}" '
            f'stroke-width="{1.2 if weak else 1.8}"{dash} marker-end="url(#arrow)"/>'
        )
        label_x, label_y = (x1 + x2) / 2, (y1 + y2) / 2
        while any(abs(label_y - used) < 13 for used in used_labels):
            label_y += 13
        used_labels.append(label_y)
        text_w = 6.1 * len(edge["relation"]) + 10
        edge_parts.append(
            f'<rect x="{label_x - text_w / 2}" y="{label_y - 10}" width="{text_w}" height="14" rx="7" '
            f'fill="#ffffff" fill-opacity="0.92"/>'
        )
        edge_parts.append(
            f'<text x="{label_x}" y="{label_y}" font-size="10" fill="{colour}" '
            f'text-anchor="middle">{html.escape(edge["relation"])}</text>'
        )

    for node in graph["nodes"]:
        if node["entity_id"] not in positions:
            continue
        x, y, box_h = positions[node["entity_id"]]
        _w, _height, lines = box_for(node)
        type_name = node.get("type") or "unknown"
        stroke = TYPE_COLOR.get(type_name, TYPE_COLOR["unknown"])
        fill = TYPE_FILL.get(type_name, TYPE_FILL["unknown"])
        dashed = any(
            (source, (node.get("label") or "").lower()) in conflict_ids for source in node.get("sources") or []
        )
        dash = ' stroke-dasharray="5 3"' if dashed else ""
        isolated_node = not degree.get(node["entity_id"])
        opacity = ' opacity="0.85"' if isolated_node else ""
        parts.append(
            f'<rect x="{x}" y="{y}" width="{box_w}" height="{box_h}" rx="10" fill="{fill}" '
            f'stroke="{stroke}" stroke-width="{2 if dashed else 1.4}"{dash}{opacity}/>'
        )
        for line_index, line in enumerate(lines):
            parts.append(
                f'<text x="{x + box_w / 2}" y="{y + 18 + line_index * line_h}" font-size="11.5" fill="#0f172a" '
                f'text-anchor="middle">{html.escape(line)}</text>'
            )
        meta = f'{type_name} · {",".join(node.get("sources") or [])} · x{node.get("mentions", 0)}'
        parts.append(
            f'<text x="{x + box_w / 2}" y="{y + box_h - 7}" font-size="9" fill="#64748b" '
            f'text-anchor="middle">{html.escape(meta)}</text>'
        )

    parts.extend(edge_parts)

    if isolated:
        parts.append(
            f'<line x1="40" y1="{iso_y0}" x2="{width - 40}" y2="{iso_y0}" stroke="#e2e8f0" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="40" y="{iso_y0 + 20}" font-size="11" fill="#64748b">'
            f'mentioned but not related — kept as nodes, no relation invented for them</text>'
        )

    legend_y = height - 22
    x = 40
    for type_name in [t for t in TYPE_ORDER if any(n.get("type") == t for n in graph["nodes"])]:
        parts.append(f'<rect x="{x}" y="{legend_y - 9}" width="12" height="12" rx="3" fill="{TYPE_COLOR[type_name]}" fill-opacity="0.22" stroke="{TYPE_COLOR[type_name]}" stroke-width="1.4"/>')
        parts.append(f'<text x="{x + 18}" y="{legend_y}" font-size="11" fill="#334155">{type_name}</text>')
        x += 30 + len(type_name) * 6.4
    parts.append(f'<line x1="{x}" y1="{legend_y - 3}" x2="{x + 26}" y2="{legend_y - 3}" stroke="#334155" stroke-width="1.8"/>')
    parts.append(f'<text x="{x + 32}" y="{legend_y}" font-size="11" fill="#334155">direct</text>')
    parts.append(f'<line x1="{x + 78}" y1="{legend_y - 3}" x2="{x + 104}" y2="{legend_y - 3}" stroke="#94a3b8" stroke-dasharray="6 4" stroke-width="1.2"/>')
    parts.append(f'<text x="{x + 110}" y="{legend_y}" font-size="11" fill="#334155">weak</text>')
    if conflicts:
        parts.append(f'<text x="{width - 40}" y="{legend_y}" font-size="11" fill="#b91c1c" text-anchor="end">dashed box = same label, different object (kept separate)</text>')

    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def _mermaid_id(entity_id):
    return "n" + re.sub(r"[^0-9A-Za-z]", "", entity_id)[-12:]


def mermaid(graph):
    """Mermaid block for markdown hosts that render it (GitHub, many wikis)."""
    lines = ["```mermaid", "graph LR"]
    for node in graph["nodes"]:
        label = (node.get("label") or "").replace('"', "'")
        nid = _mermaid_id(node["entity_id"])
        lines.append(f'  {nid}["{label}<br/><small>{node.get("type")} · {",".join(node.get("sources") or [])}</small>"]')
    for edge in graph["edges"]:
        arrow = "-->" if edge.get("support") == "direct" else "-.->"
        lines.append(f'  {_mermaid_id(edge["subject"])} {arrow}|{edge["relation"]}| {_mermaid_id(edge["object"])}')
    lines.append("```")
    return "\n".join(lines) + "\n"


def benchmark_svg(report, width=720):
    """Grouped bars for the three metrics a reviewer should compare."""
    metrics = [
        ("entity anchor rate", "entity_anchor_rate"),
        ("edge direct rate", "edge_direct_rate"),
        ("answers with evidence", "answers_with_evidence"),
    ]
    skill, baseline = report["skill"], report["baseline"]
    totals = {"answers_with_evidence": max(skill.get("queries_total") or 1, baseline.get("queries_total") or 1, 1)}
    rows = []
    for title, key in metrics:
        total = totals.get(key, 1)
        a = float(skill.get(key) or 0) / (total if key == "answers_with_evidence" else 1)
        b = float(baseline.get(key) or 0) / (total if key == "answers_with_evidence" else 1)
        rows.append((title, min(a, 1.0), min(b, 1.0)))

    row_h, top, label_w = 44, 64, 170
    height = top + row_h * len(rows) + 40
    bar_max = width - label_w - 120
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" font-family="{FONT}">',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="24" y="32" font-size="16" font-weight="600" fill="#0f172a">Same verifier, same corpus</text>',
        f'<text x="24" y="50" font-size="12" fill="#475569">this skill vs a one-shot extraction pass</text>',
        f'<rect x="{label_w}" y="{top - 22}" width="10" height="10" rx="2" fill="#2563eb"/>',
        f'<text x="{label_w + 16}" y="{top - 13}" font-size="11" fill="#334155">skill</text>',
        f'<rect x="{label_w + 70}" y="{top - 22}" width="10" height="10" rx="2" fill="#cbd5e1"/>',
        f'<text x="{label_w + 86}" y="{top - 13}" font-size="11" fill="#334155">baseline</text>',
    ]
    for index, (title, a, b) in enumerate(rows):
        y = top + index * row_h
        parts.append(f'<text x="24" y="{y + 16}" font-size="12" fill="#334155">{html.escape(title)}</text>')
        for bar_index, (value, colour) in enumerate(((a, "#2563eb"), (b, "#cbd5e1"))):
            bar_y = y + bar_index * 16
            parts.append(
                f'<rect x="{label_w}" y="{bar_y}" width="{max(value * bar_max, 2)}" height="12" rx="6" fill="{colour}"/>'
            )
            parts.append(
                f'<text x="{label_w + max(value * bar_max, 2) + 8}" y="{bar_y + 10}" font-size="10.5" fill="#475569">'
                f"{value:.2f}</text>"
            )
    parts.append("</svg>")
    return "\n".join(parts) + "\n"
