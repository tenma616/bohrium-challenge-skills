"""Pure-stdlib SVG figures for the review report.

Three ideas the numbers alone do not convey: where the files sit relative to the
main document, which file carries which kind of defect, and which defects were
fixed automatically versus deliberately left to a human.
"""

from __future__ import annotations

import html
import math

FONT = "-apple-system, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"
MONO = "'Cascadia Mono', Consolas, 'Courier New', monospace"

SEV_COLOUR = {"high": "#dc2626", "medium": "#d97706", "low": "#64748b"}
KIND_FAMILY = [
    ("structure", "#1d4ed8", {"env_mismatch", "unclosed_env", "end_without_begin", "brace_imbalance",
                              "math_delimiter"}),
    ("refs", "#7c3aed", {"undefined_reference", "duplicate_label"}),
    ("cites", "#0891b2", {"undefined_citation", "missing_bibliography", "unused_bib_entry"}),
    ("packages", "#ea580c", {"package_missing", "package_order", "package_conflict",
                             "comment_env_without_package", "float_H_without_float"}),
    ("tables", "#16a34a", {"table_columns", "table_columns_short"}),
    ("graphics", "#db2777", {"graphics_missing"}),
    ("project", "#475569", {"no_documentclass", "include_cycle", "include_missing", "encoding_error",
                            "deprecated_command"}),
]


def _esc(text):
    return html.escape(str(text))


def _wrap(text, limit):
    words = str(text).split()
    lines, current = [], ""
    for word in words:
        if len(current) + len(word) + 1 <= limit:
            current = f"{current} {word}".strip()
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines or [""]


def _clip(text, limit):
    """Shorten a line to ``limit`` characters, marking the cut with an ellipsis."""
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _family(kind):
    for name, colour, kinds in KIND_FAMILY:
        if kind in kinds:
            return name, colour
    return "other", "#94a3b8"


def include_tree_svg(project, analysis, width=980):
    main = analysis["summary"].get("main_file")
    sources = sorted(project["sources"])
    graph = analysis.get("graph") or {}
    depth = {}
    if main:
        depth[main] = 0
        frontier = [main]
        while frontier:
            node = frontier.pop(0)
            for child in graph.get(node, []):
                if child not in depth:
                    depth[child] = depth[node] + 1
                    frontier.append(child)
    orphans = [rel for rel in sources if rel not in depth]
    findings_by_file = {}
    for finding in analysis["findings"]:
        findings_by_file.setdefault(finding["file"], []).append(finding)

    columns = sorted({0, *depth.values()})
    col_index = {value: index for index, value in enumerate(columns)}
    if orphans:
        col_index["orphan"] = len(col_index)
    box_w, box_h, gap_y = 230, 54, 26
    left_pad, top = 40, 96
    col_step = 300
    rows = {}
    for rel in sorted(depth, key=lambda name: (depth[name], name)):
        rows.setdefault(depth[rel], []).append(rel)
    if orphans:
        rows["orphan"] = orphans
    max_rows = max((len(value) for value in rows.values()), default=1)
    height = top + max_rows * (box_h + gap_y) + 120
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
             f'viewBox="0 0 {width} {height}" font-family="{FONT}">',
             f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
             f'<text x="{left_pad}" y="40" font-size="21" font-weight="700" fill="#0f172a">'
             'How the sources fit together</text>',
             f'<text x="{left_pad}" y="64" font-size="12.5" fill="#475569">'
             'left to right = include depth from the main file · the badge counts findings in that file</text>']

    position = {}
    for column_key, files in rows.items():
        x = left_pad + (col_index.get(column_key, 0) * col_step)
        label = "not reached from main" if column_key == "orphan" else f"depth {column_key}"
        parts.append(f'<text x="{x}" y="{top - 14}" font-size="11" letter-spacing="0.08em" '
                     f'fill="#94a3b8">{_esc(label.upper())}</text>')
        for index, rel in enumerate(files):
            y = top + index * (box_h + gap_y)
            position[rel] = (x, y)
        if column_key == "orphan":
            parts.append(f'<line x1="{x - 26}" y1="{top - 30}" x2="{x - 26}" y2="{height - 70}" '
                         f'stroke="#e2e8f0" stroke-dasharray="4 4"/>')

    for parent, children in graph.items():
        if parent not in position:
            continue
        px, py = position[parent]
        for child in children:
            if child not in position:
                continue
            cx, cy = position[child]
            x1, y1 = px + box_w, py + box_h / 2
            x2, y2 = cx, cy + box_h / 2
            mid = (x1 + x2) / 2
            parts.append(f'<path d="M{x1},{y1} C{mid},{y1} {mid},{y2} {x2 - 6},{y2}" fill="none" '
                         f'stroke="#94a3b8" stroke-width="1.4" marker-end="url(#arrow)"/>')

    parts.insert(2, '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" '
                    'markerHeight="6" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#94a3b8"/></marker></defs>')

    for rel, (x, y) in position.items():
        hits = findings_by_file.get(rel, [])
        worst = "low"
        for finding in hits:
            if finding["severity"] == "high":
                worst = "high"
                break
            if finding["severity"] == "medium":
                worst = "medium"
        border = SEV_COLOUR.get(worst, "#cbd5e1") if hits else "#cbd5e1"
        fill = "#fff7ed" if worst == "high" and hits else ("#fffbeb" if hits else "#f8fafc")
        parts.append(f'<rect x="{x}" y="{y}" width="{box_w}" height="{box_h}" rx="9" fill="{fill}" '
                     f'stroke="{border}" stroke-width="{2 if hits else 1.2}"/>')
        parts.append(f'<text x="{x + 14}" y="{y + 23}" font-size="13" font-family="{MONO}" '
                     f'fill="#0f172a">{_esc(rel)}</text>')
        subtitle = f"{project['sources'][rel]['scan']['lines']} lines"
        if hits:
            subtitle += f" · {len(hits)} finding(s)"
        parts.append(f'<text x="{x + 14}" y="{y + 42}" font-size="11.5" fill="#64748b">{_esc(subtitle)}</text>')
        if hits:
            badge = "#dc2626" if worst == "high" else ("#d97706" if worst == "medium" else "#64748b")
            parts.append(f'<circle cx="{x + box_w - 17}" cy="{y + 17}" r="9" fill="{badge}"/>')
            parts.append(f'<text x="{x + box_w - 17}" y="{y + 21}" font-size="10.5" fill="#ffffff" '
                         f'text-anchor="middle">{len(hits)}</text>')

    legend_y = height - 46
    parts.append(f'<text x="{left_pad}" y="{legend_y}" font-size="11.5" fill="#64748b">'
                 'red border = at least one high-severity defect · dashed divider separates files the main '
                 'file never includes</text>')
    parts.append(f'<text x="{left_pad}" y="{height - 26}" font-size="10.5" fill="#94a3b8">'
                 'generated by scripts/cli.py · deterministic, from the include graph and the rule engine</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def error_map_svg(analysis, width=1000):
    findings = analysis["findings"]
    files = sorted({finding["file"] or "(project)" for finding in findings})
    families = [(name, colour) for name, colour, _kinds in KIND_FAMILY]
    if not files:
        files = ["(none)"]
    counts = {}
    for finding in findings:
        name, _colour = _family(finding["kind"])
        key = (finding["file"] or "(project)", name)
        counts[key] = counts.get(key, 0) + 1
    total_by_file = {rel: sum(1 for finding in findings if (finding["file"] or "(project)") == rel)
                     for rel in files}
    left, top = 250, 118
    cell_w, cell_h = 86, 34
    height = top + len(files) * cell_h + 104
    width = max(width, left + cell_w * len(families) + 120)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
             f'viewBox="0 0 {width} {height}" font-family="{FONT}">',
             f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
             f'<text x="32" y="38" font-size="21" font-weight="700" fill="#0f172a">'
             'Which file carries which kind of defect</text>',
             f'<text x="32" y="62" font-size="12.5" fill="#475569">'
             f'{len(findings)} findings across {len(files)} file(s) · darker cell = more findings of that family</text>']
    for index, (name, colour) in enumerate(families):
        x = left + index * cell_w + cell_w / 2
        parts.append(f'<text x="{x}" y="{top - 12}" font-size="10.5" fill="#64748b" '
                     f'text-anchor="middle">{_esc(name)}</text>')
    parts.append(f'<text x="{left + len(families) * cell_w + 30}" y="{top - 12}" font-size="10.5" '
                 f'fill="#64748b" text-anchor="middle">total</text>')
    for row, rel in enumerate(files):
        y = top + row * cell_h
        parts.append(f'<text x="{left - 16}" y="{y + 22}" font-size="12" font-family="{MONO}" '
                     f'fill="#0f172a" text-anchor="end">{_esc(rel)}</text>')
        for index, (name, colour) in enumerate(families):
            count = counts.get((rel, name), 0)
            x = left + index * cell_w
            if count:
                opacity = min(0.9, 0.28 + 0.2 * count)
                parts.append(f'<rect x="{x + 5}" y="{y + 4}" width="{cell_w - 10}" height="{cell_h - 8}" '
                             f'rx="5" fill="{colour}" fill-opacity="{opacity:.2f}"/>')
                parts.append(f'<text x="{x + cell_w / 2}" y="{y + 23}" font-size="12" fill="#ffffff" '
                             f'text-anchor="middle" font-weight="600">{count}</text>')
            else:
                parts.append(f'<rect x="{x + 5}" y="{y + 4}" width="{cell_w - 10}" height="{cell_h - 8}" '
                             f'rx="5" fill="#f8fafc" stroke="#e2e8f0"/>')
        parts.append(f'<text x="{left + len(families) * cell_w + 30}" y="{y + 23}" font-size="12.5" '
                     f'fill="#0f172a" text-anchor="middle" font-weight="600">{total_by_file[rel]}</text>')
    parts.append(f'<text x="32" y="{height - 46}" font-size="11.5" fill="#64748b">'
                 'families: structure = environments/braces/math · refs = labels and \\ref · cites = '
                 'bibliography keys · packages = loading and order</text>')
    parts.append(f'<text x="32" y="{height - 24}" font-size="10.5" fill="#94a3b8">'
                 'generated by scripts/cli.py · deterministic rule engine, no TeX execution required</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def fix_ledger_svg(ledger, width=1000):
    changes = ledger.get("changes", [])
    refused = ledger.get("refused", [])
    rows = max(len(changes), len(refused), 1)
    row_h = 46
    top = 130
    height = top + rows * row_h + 96
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
             f'viewBox="0 0 {width} {height}" font-family="{FONT}">',
             f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
             f'<text x="32" y="38" font-size="21" font-weight="700" fill="#0f172a">'
             'What the tool changed, and what it refused to change</text>',
             f'<text x="32" y="62" font-size="12.5" fill="#475569">'
             'left = applied edits (each reversible and quoted in changes.json) · right = defects that '
             'need a human decision</text>',
             f'<text x="32" y="{top - 18}" font-size="11" letter-spacing="0.08em" fill="#16a34a">'
             f'APPLIED — {len(changes)}</text>',
             f'<text x="{width / 2 + 20}" y="{top - 18}" font-size="11" letter-spacing="0.08em" fill="#b91c1c">'
             f'REFUSED — {len(refused)}</text>',
             f'<line x1="{width / 2}" y1="{top - 34}" x2="{width / 2}" y2="{height - 60}" stroke="#e2e8f0"/>']
    for index, change in enumerate(changes[:rows]):
        y = top + index * row_h
        parts.append(f'<circle cx="44" cy="{y + 14}" r="6" fill="#16a34a"/>')
        parts.append(f'<text x="60" y="{y + 18}" font-size="12" font-family="{MONO}" fill="#0f172a">'
                     f'{_esc(change["file"])}:{change["line"]}</text>')
        detail = f'{change["kind"]} — {_clip(str(change.get("after") or ""), 58)}'
        parts.append(f'<text x="60" y="{y + 34}" font-size="11" fill="#475569">{_esc(detail)}</text>')
    for index, item in enumerate(refused[:rows]):
        y = top + index * row_h
        x = width / 2 + 20
        parts.append(f'<circle cx="{x}" cy="{y + 14}" r="6" fill="#dc2626"/>')
        parts.append(f'<text x="{x + 16}" y="{y + 18}" font-size="12" font-family="{MONO}" fill="#0f172a">'
                     f'{_esc(item["file"])}:{item["line"]}</text>')
        parts.append(f'<text x="{x + 16}" y="{y + 34}" font-size="11" fill="#475569">'
                     f'{_esc(item["kind"])} — {_esc(_clip(item["reason"], 58))}</text>')
    parts.append(f'<text x="32" y="{height - 30}" font-size="10.5" fill="#94a3b8">'
                 'generated by scripts/cli.py · refused items are listed in diagnosis.json with their reason</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def build_timeline_svg(report, width=1000):
    rounds = report.get("rounds", [])
    available = report.get("available")
    commands = report.get("commands") or []
    top = 132
    row_h = 44
    height = top + max(1, len(rounds)) * row_h + 120
    if not available:
        panel_h = 72 + 22 * max(1, len(commands))
        height = max(height, 86 + panel_h + 90)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
             f'viewBox="0 0 {width} {height}" font-family="{FONT}">',
             f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
             f'<text x="32" y="38" font-size="21" font-weight="700" fill="#0f172a">'
             'Compilation rounds, as recorded</text>']
    if not available:
        parts.append(f'<text x="32" y="62" font-size="12.5" fill="#b45309">'
                     'No TeX engine was found on this machine — nothing below claims a compiled PDF.</text>')
        parts.append(f'<rect x="32" y="86" width="{width - 64}" height="{panel_h}" rx="10" fill="#fffbeb" '
                     f'stroke="#f59e0b"/>')
        parts.append(f'<text x="52" y="118" font-size="12.5" fill="#92400e" font-weight="600">'
                     'Reproduce on a machine with TeX by running, in order:</text>')
        for index, command in enumerate(commands):
            parts.append(f'<text x="52" y="{144 + index * 22}" font-size="12" font-family="{MONO}" '
                         f'fill="#78350f">{index + 1}. {_esc(command)}</text>')
    else:
        engine = report.get("engine") or {}
        parts.append(f'<text x="32" y="62" font-size="12.5" fill="#475569">'
                     f'engine: {_esc(engine.get("name"))} · {_esc(engine.get("version") or "")[:70]}</text>')
        for index, round_info in enumerate(rounds):
            y = top + index * row_h
            ok = round_info["exit"] == 0
            colour = "#16a34a" if ok else "#dc2626"
            parts.append(f'<text x="32" y="{y + 20}" font-size="12" fill="#0f172a">round {round_info["round"]}</text>')
            bar_w = max(30, min(560, round_info["seconds"] * 60))
            parts.append(f'<rect x="110" y="{y + 6}" width="{bar_w}" height="18" rx="4" fill="{colour}" '
                         f'fill-opacity="0.85"/>')
            parts.append(f'<text x="{120 + bar_w}" y="{y + 20}" font-size="11" font-family="{MONO}" '
                         f'fill="#334155">exit {round_info["exit"]} · {round_info["seconds"]}s · '
                         f'{round_info.get("log_errors", 0)} log error(s)</text>')
        pdf = report.get("pdf")
        status = "PDF produced" if pdf else "no PDF"
        parts.append(f'<text x="32" y="{top + len(rounds) * row_h + 18}" font-size="12.5" fill="#0f172a">'
                     f'{_esc(status)}'
                     + (f' · {pdf["bytes"]} bytes · {pdf["pages"]} page(s)' if pdf else '')
                     + f' · converged: {report.get("converged")}</text>')
    parts.append(f'<text x="32" y="{height - 28}" font-size="10.5" fill="#94a3b8">'
                 'generated by scripts/cli.py · each round is a recorded command with its exit code</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def benchmark_svg(report, width=760):
    rows = [
        ("defects reported", report["skill"]["findings"], report["baseline"]["findings"]),
        ("classes covered", len(report["skill"]["classes"]), len(report["baseline"]["classes"])),
        ("edits applied", report["skill"]["applied"], report["baseline"]["applied"]),
        ("refusals justified", report["skill"]["refused_with_reason"], report["baseline"]["refused_with_reason"]),
    ]
    row_h = 46
    top = 116
    height = top + row_h * len(rows) + 84
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
             f'viewBox="0 0 {width} {height}" font-family="{FONT}">',
             f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
             f'<text x="28" y="36" font-size="20" font-weight="700" fill="#0f172a">'
             'One read-through vs the pipeline</text>',
             f'<text x="28" y="58" font-size="12" fill="#475569">'
             'same broken project, deterministic run, no TeX engine needed</text>',
             f'<rect x="28" y="76" width="12" height="12" rx="3" fill="#2563eb"/>',
             f'<text x="48" y="86" font-size="11.5" fill="#334155">this Skill</text>',
             f'<rect x="140" y="76" width="12" height="12" rx="3" fill="#cbd5e1"/>',
             f'<text x="160" y="86" font-size="11.5" fill="#334155">one careful read</text>']
    label_w = 200
    bar_max = width - label_w - 120
    for index, (name, left, right) in enumerate(rows):
        y = top + index * row_h
        peak = max(left, right, 1)
        parts.append(f'<text x="28" y="{y + 14}" font-size="12" fill="#0f172a">{_esc(name)}</text>')
        lw = max(3, bar_max * left / peak)
        rw = max(3, bar_max * right / peak)
        parts.append(f'<rect x="{label_w}" y="{y}" width="{lw}" height="15" rx="4" fill="#2563eb"/>')
        parts.append(f'<text x="{label_w + lw + 8}" y="{y + 12}" font-size="11" fill="#1e40af">{left}</text>')
        parts.append(f'<rect x="{label_w}" y="{y + 20}" width="{rw}" height="15" rx="4" fill="#cbd5e1"/>')
        parts.append(f'<text x="{label_w + rw + 8}" y="{y + 32}" font-size="11" fill="#475569">{right}</text>')
    parts.append(f'<text x="28" y="{height - 26}" font-size="10.5" fill="#94a3b8">'
                 'generated by tools/benchmark.py · refusals carry a reason in changes.json</text>')
    parts.append("</svg>")
    return "\n".join(parts)
