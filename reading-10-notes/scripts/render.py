"""Rendering: the coverage picture a reviewer looks at before reading any note.

One deterministic SVG, no plotting dependency: sections down the side, note fields
across the top, so a gap is visible as a hole instead of something you discover in
paragraph nine.
"""
from __future__ import annotations

import html

FONT = "Inter, Segoe UI, Helvetica, Arial, sans-serif"
FIELDS = (
    ("purpose", "purpose"),
    ("approach", "approach"),
    ("results", "results"),
    ("conclusions", "conclusions"),
    ("data", "data"),
    ("key_numbers", "numbers"),
    ("preconditions", "preconds"),
    ("limitations", "limits"),
)
PRESENT = "#2563eb"
LIST_PRESENT = "#60a5fa"
EMPTY = "#e2e8f0"
MISSING = "#fecaca"
AUTO = "#a7f3d0"


def _clip(text, limit):
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


NOT_REPORTED_COLOR = "#fef3c7"
NOT_REPORTED = ("not reported", "not stated", "n/a", "unknown", "none reported")


def _filled(note, key):
    if not note:
        return None
    value = note.get(key)
    if isinstance(value, list):
        return "list" if value else "empty"
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return "empty"
        return "not_reported" if text.lower() in NOT_REPORTED else "present"
    return "empty"


def coverage_svg(sections, notes_by_section, qa=None, width=1000, max_rows=14):
    summary = (qa or {}).get("summary") or {}
    rows = list(sections)[:max_rows]
    hidden = max(0, len(sections) - len(rows))

    label_w, col_w, row_h, top = 320, 62, 26, 104
    grid_w = col_w * len(FIELDS)
    height = top + row_h * (len(rows) + 1) + 96

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="{FONT}" role="img" aria-label="note coverage">',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="32" y="34" font-size="18" font-weight="600" fill="#0f172a">Note coverage, section by section</text>',
        f'<text x="32" y="54" font-size="12" fill="#475569">'
        f'{summary.get("covered", 0)}/{summary.get("sections", len(sections))} sections covered · '
        f'{summary.get("anchors", 0)} anchors · anchor validity {summary.get("anchor_validity")} · '
        f'score {summary.get("score")}</text>',
        f'<text x="32" y="74" font-size="11" fill="#64748b">'
        f'a filled cell means the section note states that field; a red cell means the section has no note at all; '
        f'"auto" means it was filled from metadata without a model call</text>',
    ]

    # header row
    for index, (key, label) in enumerate(FIELDS):
        x = label_w + index * col_w + col_w / 2
        parts.append(
            f'<text x="{x}" y="{top - 12}" font-size="10.5" fill="#334155" text-anchor="middle">{html.escape(label)}</text>'
        )
    parts.append(
        f'<text x="{label_w + grid_w + 52}" y="{top - 12}" font-size="10.5" fill="#334155" text-anchor="middle">filled</text>'
    )

    for row, section in enumerate(rows):
        y = top + row * row_h
        note = notes_by_section.get(section.get("section_id"))
        title = _clip(section.get("path") and " > ".join(section["path"]) or section.get("title") or "", 42)
        parts.append(
            f'<text x="32" y="{y + 17}" font-size="11" fill="#0f172a">{html.escape(title)}</text>'
        )
        parts.append(
            f'<text x="32" y="{y + 17}" font-size="11" fill="#0f172a" opacity="0"></text>'
        )
        filled = 0
        for index, (key, _label) in enumerate(FIELDS):
            state = _filled(note, key)
            if state is None:
                colour = MISSING
            elif state in ("present", "list"):
                colour = PRESENT if state == "present" else LIST_PRESENT
                filled += 1
                if note.get("auto"):
                    colour = AUTO
            elif state == "not_reported":
                colour = NOT_REPORTED_COLOR
            else:
                colour = EMPTY
            x = label_w + index * col_w
            parts.append(
                f'<rect x="{x + 3}" y="{y + 3}" width="{col_w - 6}" height="{row_h - 6}" rx="4" fill="{colour}"/>'
            )
        parts.append(
            f'<text x="{label_w + grid_w + 52}" y="{y + 17}" font-size="10.5" fill="#334155" '
            f'text-anchor="middle">{filled}/8</text>'
        )

    if hidden:
        parts.append(
            f'<text x="32" y="{top + len(rows) * row_h + 16}" font-size="10.5" fill="#64748b">'
            f'+{hidden} more sections (truncated in this figure, present in notes.md and sections.json)</text>'
        )

    legend_y = height - 44
    items = [
        (PRESENT, "stated"),
        (LIST_PRESENT, "list stated"),
        (NOT_REPORTED_COLOR, "explicitly not reported"),
        (MISSING, "no note for this section"),
        (AUTO, "auto from metadata"),
    ]
    x = 32
    for colour, label in items:
        parts.append(f'<rect x="{x}" y="{legend_y - 10}" width="12" height="12" rx="3" fill="{colour}"/>')
        parts.append(f'<text x="{x + 18}" y="{legend_y}" font-size="11" fill="#334155">{label}</text>')
        x += 30 + len(label) * 6.3

    parts.append(
        f'<text x="32" y="{height - 18}" font-size="10.5" fill="#64748b">'
        f'generated by scripts/cli.py all · deterministic from notes.json and sections.json</text>'
    )
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def mermaid_coverage(sections, notes_by_section, max_sections=8):
    lines = ["```mermaid", "graph LR"]
    for index, section in enumerate(sections[:max_sections], 1):
        note = notes_by_section.get(section.get("section_id")) or {}
        fields = sum(1 for key, _label in FIELDS if note.get(key))
        title = (section.get("title") or section.get("section_id") or "").replace('"', "'")
        colour = "#dcfce7" if fields >= 5 else ("#fef9c3" if fields >= 3 else "#fee2e2")
        lines.append(f'  s{index}["{title}<br/><small>{fields}/8 fields · {len(note.get("evidence") or [])} quotes</small>"]')
        lines.append(f"  style s{index} fill:{colour},stroke:#334155")
    for index in range(1, min(len(sections), max_sections)):
        lines.append(f"  s{index} --> s{index + 1}")
    lines.append("```")
    return "\n".join(lines) + "\n"


def benchmark_svg(report, width=760):
    metrics = [
        ("section coverage", "section_coverage"),
        ("anchor validity", "anchor_validity"),
        ("field presence", "field_presence"),
    ]
    skill, baseline = report["skill"], report["baseline"]
    row_h, top, label_w = 46, 84, 190
    height = top + row_h * len(metrics) + 46
    bar_max = width - label_w - 110
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" font-family="{FONT}">',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="24" y="34" font-size="16" font-weight="600" fill="#0f172a">Same verifier, same paper</text>',
        f'<text x="24" y="52" font-size="12" fill="#475569">section-by-section notes vs one whole-paper summary pass</text>',
        f'<rect x="{label_w}" y="{top - 26}" width="10" height="10" rx="2" fill="#2563eb"/>',
        f'<text x="{label_w + 16}" y="{top - 17}" font-size="11" fill="#334155">this skill</text>',
        f'<rect x="{label_w + 78}" y="{top - 26}" width="10" height="10" rx="2" fill="#cbd5e1"/>',
        f'<text x="{label_w + 94}" y="{top - 17}" font-size="11" fill="#334155">baseline</text>',
    ]
    for index, (title, key) in enumerate(metrics):
        y = top + index * row_h
        parts.append(f'<text x="24" y="{y + 16}" font-size="12" fill="#334155">{html.escape(title)}</text>')
        for bar_index, (source, colour) in enumerate(((skill, "#2563eb"), (baseline, "#cbd5e1"))):
            value = float(source.get(key) or 0)
            bar_y = y + bar_index * 16
            parts.append(f'<rect x="{label_w}" y="{bar_y}" width="{max(min(value,1.0) * bar_max, 2)}" height="12" rx="6" fill="{colour}"/>')
            parts.append(f'<text x="{label_w + min(value,1.0) * bar_max + 8}" y="{bar_y + 10}" font-size="10.5" fill="#475569">{value:.2f}</text>')
    parts.append("</svg>")
    return "\n".join(parts) + "\n"
