"""Four deterministic SVG figures for the Methods/Experiments skill.

Figures
-------
``pipeline_svg``     ordered steps: inputs -> operation -> outputs -> gate
``coverage_svg``     7 element categories x (filled / needs follow-up / missing)
``provenance_svg``   parameter values on the left, source files on the right
``design_svg``       dataset x split x seeds x repeats

All layout is computed from the data; each figure gets a title, a subtitle, a
legend, and a footer with the material digest, so a screenshot alone shows
what was drawn and where it came from.  No external asset, font file or
JavaScript is referenced.
"""

from __future__ import annotations

import re

import common
import svgkit
from svgkit import (
    ACCENT, AMBER, AMBER_BG, BLUE, FAINT, GREEN, GREEN_BG, INK, MUTED, PAPER,
    RED, RED_BG, RULE, SLATE_BG, WASH, Canvas,
)

WIDTH = 1100
LEFT = 56
RIGHT = WIDTH - 56
CONTENT = RIGHT - LEFT
CHROME_TOP = 160
FILE_COLORS = ("#123b5d", "#1d4ed8", "#1c7c4a", "#a35f00", "#7e22ce", "#b42318", "#0f766e", "#475569")


# ---------------------------------------------------------------------------
# small data accessors (elements_state is plain JSON, so stay defensive)
# ---------------------------------------------------------------------------
def _categories(elements_state):
    return (elements_state or {}).get("categories") or {}


def _items(elements_state, category):
    entry = _categories(elements_state).get(category) or {}
    items = entry.get("items")
    if isinstance(items, dict):
        return list(items.values())
    return [item for item in (items or []) if isinstance(item, dict)]


def _fields(elements_state, category):
    entry = _categories(elements_state).get(category) or {}
    fields = entry.get("fields")
    if isinstance(fields, dict):
        return fields
    items = entry.get("items")
    if isinstance(items, dict):
        return items
    return {}


def _setting(elements_state, key):
    item = _fields(elements_state, "settings").get(key) or {}
    if isinstance(item, dict):
        return item.get("value")
    return None


def _dataset_map(elements_state):
    mapping = {}
    items = _fields(elements_state, "datasets").get("items")
    if items is None:
        items = (_categories(elements_state).get("datasets") or {}).get("items")
    for item in items or []:
        if isinstance(item, dict) and item.get("key"):
            mapping[str(item["key"])] = item.get("value")
    return mapping


def _fmt_value(value):
    if isinstance(value, dict):
        return ", ".join("%s=%s" % (key, value[key]) for key in value)
    if isinstance(value, (list, tuple)):
        return svgkit.join_values(value)
    return str(value)


def _footer(materials_state, extra=""):
    digest = svgkit.source_digest(materials_state)
    files = svgkit.count_files(materials_state)
    text = "%d material file(s) · source digest %s" % (files, digest)
    if extra:
        text = extra + " · " + text
    return text


def _digest_note(materials_state):
    texts = materials_state.get("texts") or {}
    return len(materials_state.get("files") or []), svgkit.source_digest(materials_state)


def _file_of(prov):
    if isinstance(prov, dict):
        return prov.get("file")
    if isinstance(prov, str):
        return prov.split(":")[0]
    return None


# ---------------------------------------------------------------------------
# 1. pipeline
# ---------------------------------------------------------------------------
def pipeline_svg(materials_state, elements_state):
    """Vertical step flow; each card carries inputs, operation, outputs, gate."""
    steps = [item for item in _items(elements_state, "steps") if item.get("action")]
    title = "Pipeline: ordered, executable steps"
    subtitle = (
        "Each step states what goes in, what happens, what comes out and the gate-condition that "
        "must hold before the next step runs. Read top to bottom."
    )
    canvas = Canvas(WIDTH)
    y = CHROME_TOP + 10
    gap = 26

    for position, step in enumerate(steps, start=1):
        action = str(step.get("action") or "")
        inputs = " · ".join(str(value) for value in step.get("inputs") or []) or "not stated"
        outputs = " · ".join(str(value) for value in step.get("outputs") or []) or "not stated"
        condition = str(step.get("condition") or "").strip()
        label_size = 12
        action_lines = svgkit.wrap(action, 16, CONTENT - 80, limit=3)
        in_lines = svgkit.wrap(inputs, label_size, CONTENT - 120, limit=3)
        out_lines = svgkit.wrap(outputs, label_size, CONTENT - 120, limit=3)
        gate_lines = svgkit.wrap(condition, label_size, CONTENT - 130, limit=3) if condition else []

        height = 20 + len(action_lines) * 22 + 6
        height += 16 + len(in_lines) * 17
        height += 10 + len(out_lines) * 17
        if gate_lines:
            height += 10 + len(gate_lines) * 17
        height += 18

        accent = ACCENT if condition else MUTED
        canvas.rect(LEFT, y, CONTENT, height, fill=WASH, stroke=RULE, sw=1, rx=10)
        canvas.rect(LEFT, y, 5, height, fill=accent, rx=2)
        canvas.circle(LEFT + 36, y + 32, 16, fill=accent)
        canvas.text(LEFT + 36, y + 32 + 5, str(position), size=14, fill=PAPER, weight="700", anchor="middle")
        canvas.block(LEFT + 66, y + 30, action_lines, size=16, line_height=22, fill=INK, weight="600")

        cursor = y + 20 + len(action_lines) * 22 + 4
        label_w = 34
        canvas.text(LEFT + 66, cursor + 12, "IN", size=11.5, fill=GREEN, weight="700", letter_spacing="0.6")
        cursor = canvas.block(LEFT + 66 + label_w, cursor + 12, in_lines, size=12, line_height=17, fill=MUTED)
        cursor += 2
        canvas.text(LEFT + 66, cursor + 12, "OUT", size=11.5, fill=BLUE, weight="700", letter_spacing="0.6")
        cursor = canvas.block(LEFT + 66 + label_w + 8, cursor + 12, out_lines, size=12, line_height=17, fill=MUTED)
        if gate_lines:
            cursor += 2
            canvas.text(LEFT + 66, cursor + 12, "GATE", size=11.5, fill=AMBER, weight="700", letter_spacing="0.6")
            cursor = canvas.block(LEFT + 66 + label_w + 16, cursor + 12, gate_lines, size=12, line_height=17, fill=AMBER)

        bottom = y + height
        if position <= len(steps) - 1:
            canvas.line(LEFT + 36, bottom + 3, LEFT + 36, bottom + gap - 4, stroke="#9aa7b4", sw=1.6)
            canvas.path(
                "M %s %s L %s %s" % (LEFT + 36, bottom + gap - 5, LEFT + 36, bottom + gap - 3),
                stroke="#9aa7b4", sw=1.6, marker="arrow",
            )
        y = bottom + gap

    height = y - gap + 74
    legend = [(GREEN, "input"), (BLUE, "operation"), (AMBER, "output gate")]
    footer = _footer(materials_state, "%d ordered step(s)" % len(steps))
    return canvas.document(
        height, title, subtitle, footer,
        legend=[(ACCENT, "step (accent = has a gate-condition)")] + legend,
        legend_y=112,
    )


# ---------------------------------------------------------------------------
# 2. coverage matrix
# ---------------------------------------------------------------------------
STATUS_COLUMNS = (
    ("filled", "Filled", GREEN, GREEN_BG),
    ("followup", "Needs follow-up", AMBER, AMBER_BG),
    ("missing", "Missing", RED, RED_BG),
)


def coverage_svg(materials_state, elements_state, conflict_state=None):
    """7 element categories x three states, one coloured cell per state."""
    import elements as elements_module

    try:
        coverage = elements_module.coverage(elements_state, conflict_state)
    except Exception:  # noqa: BLE001 - a figure must never break the pipeline
        coverage = {}
    rows = coverage.get("rows") or {}
    title = "Element coverage: what is written, what needs a follow-up, what is missing"
    subtitle = (
        "Seven element categories checked against their required fields. A field is 'needs follow-up' "
        "when a material conflict makes its value uncertain; it is 'missing' when no material states it."
    )
    canvas = Canvas(WIDTH)
    top = CHROME_TOP + 8
    label_w = 176
    col_w = 252
    col_x = [LEFT + label_w + 20 + index * (col_w + 12) for index in range(3)]

    # header row
    canvas.text(LEFT, top + 18, "Category", size=13, fill=INK, weight="700")
    for (status, label, color, _bg), x in zip(STATUS_COLUMNS, col_x):
        canvas.text(x, top + 18, label, size=13, fill=color, weight="700")
    canvas.text(RIGHT, top + 18, "required fields filled", size=11.5, fill=FAINT, anchor="end")
    header_bottom = top + 30
    canvas.line(LEFT, header_bottom, RIGHT, header_bottom, stroke=RULE, sw=1.2)

    band_y = header_bottom + 10
    band = 0
    for category, row in rows.items():
        names = {
            "filled": [str(value) for value in row.get("filled_items") or []],
            "followup": [str(value) for value in row.get("followup_items") or []],
            "missing": [str(value) for value in row.get("missing_items") or []],
        }
        wrapped = {}
        label_lines = svgkit.wrap(str(row.get("label") or category), 12.5, label_w - 26)
        max_lines = max(1, len(label_lines))
        for status in ("filled", "followup", "missing"):
            lines = []
            for name in names[status] or ["none"]:
                lines.extend(svgkit.wrap(name, 11.5, col_w - 24))
            wrapped[status] = lines or ["none"]
            max_lines = max(max_lines, len(wrapped[status]))
        row_h = max(62, 26 + max_lines * 15 + 14)
        bg = PAPER if band % 2 == 0 else WASH
        canvas.rect(LEFT, band_y, CONTENT, row_h, fill=bg, rx=8)
        canvas.line(LEFT, band_y + row_h, RIGHT, band_y + row_h, stroke=RULE, sw=0.8)
        canvas.block(LEFT + 14, band_y + 24, label_lines, size=12.5, line_height=16, fill=INK, weight="600")
        ratio = row.get("ratio")
        ratio_text = "%.0f%%" % (float(ratio or 0) * 100) if ratio is not None else "-"
        canvas.text(
            LEFT + 14, band_y + 24 + len(label_lines) * 16 + 2,
            "%s of %s required · %s" % (row.get("filled", 0), row.get("required", 0), ratio_text),
            size=11, fill=FAINT,
        )
        for (status, label, color, cell_bg), x in zip(STATUS_COLUMNS, col_x):
            cell_h = row_h - 14
            canvas.rect(x, band_y + 7, col_w, cell_h, fill=cell_bg if names[status] else PAPER, stroke=RULE, sw=0.8, rx=7)
            canvas.text(x + 12, band_y + 26, "%d %s" % (len(names[status]), label.lower()), size=11.5, fill=color, weight="700")
            canvas.block(x + 12, band_y + 43, wrapped[status], size=11.5, line_height=15, fill=MUTED)
        band_y += row_h + 8
        band += 1

    table_bottom = band_y
    if not rows:
        canvas.rect(LEFT, header_bottom + 10, CONTENT, 80, fill=WASH, rx=8)
        canvas.text(LEFT + 16, header_bottom + 56, "no element categories were extracted", size=13, fill=MUTED)
        table_bottom = header_bottom + 90

    overall = coverage.get("overall")
    overall_text = ("overall coverage %.0f%%" % (float(overall) * 100)) if overall is not None else "coverage not computed"
    legend = [(GREEN_BG, "filled from materials"), (AMBER_BG, "needs follow-up (conflict)"), (RED_BG, "missing (must be asked)")]
    height = table_bottom + 96
    return canvas.document(
        height, title, subtitle,
        _footer(materials_state, "%s across %d categories" % (overall_text, len(rows))),
        legend=legend, legend_y=112,
    )


# ---------------------------------------------------------------------------
# 3. provenance
# ---------------------------------------------------------------------------
def _param_sources(item):
    sources = []
    for key in ("sources", "provenance"):
        for entry in item.get(key) or []:
            file = _file_of(entry)
            if file:
                sources.append((file, entry.get("line") if isinstance(entry, dict) else None))
    file = _file_of(item.get("source"))
    if file:
        sources.append((file, item["source"].get("line") if isinstance(item.get("source"), dict) else None))
    unique = []
    seen = set()
    for entry in sources:
        if entry[0] not in seen:
            seen.add(entry[0])
            unique.append(entry)
    return unique


def provenance_svg(materials_state, elements_state):
    """Bipartite diagram: each parameter value points at the file that states it."""
    params = [item for item in _items(elements_state, "params") if item.get("name")]
    title = "Provenance: every parameter value points at the file that states it"
    subtitle = (
        "Left: parameter and the value used by the main run. Right: material files. An arrow means "
        "'this file states this value'; values with two arrows are stated twice in the materials."
    )
    canvas = Canvas(WIDTH)
    top = CHROME_TOP + 10
    row_h = 40
    param_x, param_w = LEFT, 430
    file_x, file_w = 752, 292
    shown = params[:18]
    truncated = len(params) - len(shown)

    files = []
    links = []  # (param_index, file_name)
    for index, item in enumerate(shown):
        for file, line in _param_sources(item):
            if file not in files:
                files.append(file)
            links.append((index, file, line))

    param_ys = [top + index * row_h for index in range(len(shown))]
    bottom_params = (param_ys[-1] + 34) if param_ys else top
    file_slot_h = 40
    desired = {}
    for file in files:
        ys = [param_ys[index] for index, name, _line in links if name == file]
        desired[file] = sum(ys) / float(len(ys)) if ys else top
    ordered = sorted(files, key=lambda name: desired[name])
    min_gap = file_slot_h + 12
    file_ys = {}
    cursor = max(top, bottom_params / 2.0 - min_gap * (len(ordered) - 1) / 2.0)
    for file in ordered:
        cursor = max(cursor, desired[file])
        file_ys[file] = cursor
        cursor += min_gap
    # shift up if the stack runs past the parameters
    overflow = (file_ys[ordered[-1]] + file_slot_h - bottom_params) if ordered else 0
    if overflow > 0:
        shift = min(overflow, max(0.0, file_ys.get(ordered[0], top) - top))
        for file in ordered:
            file_ys[file] -= shift
    colors = {file: FILE_COLORS[index % len(FILE_COLORS)] for index, file in enumerate(files)}

    # arrows first, so cards sit on top
    for index, file, line in links:
        y1 = param_ys[index] + 17
        y2 = file_ys[file] + 17
        mid = (param_x + param_w + file_x) / 2.0
        canvas.path(
            "M %s %s C %s %s, %s %s, %s %s"
            % (param_x + param_w, y1, mid, y1, mid, y2, file_x - 6, y2),
            stroke="#8fa0b0", sw=1.3, marker="arrow", opacity=0.65,
        )

    for index, item in enumerate(shown):
        y = param_ys[index]
        canvas.rect(param_x, y, param_w, 34, fill=WASH, stroke=RULE, sw=1, rx=8)
        name = str(item.get("name"))
        value = _fmt_value(item.get("value"))
        unit = item.get("unit")
        unit_text = "" if not unit or unit == "-" else "  [%s]" % unit
        label = "%s = %s%s" % (name, value, unit_text)
        canvas.text(param_x + 12, y + 21, common.truncate_to_width(label, 13, param_w - 24), size=13, fill=INK, weight="600")
        origin = item.get("origin")
        if origin:
            canvas.text(param_x + param_w - 12, y + 21, str(origin), size=10.5, fill=FAINT, anchor="end")

    for file in files:
        y = file_ys[file]
        count = sum(1 for _index, name, _line in links if name == file)
        color = colors[file]
        canvas.rect(file_x, y, file_w, 34, fill=PAPER, stroke=color, sw=1.2, rx=8)
        canvas.text(file_x + 12, y + 21, common.truncate_to_width(file, 12.5, file_w - 70), size=12.5, fill=INK, weight="600")
        canvas.text(file_x + file_w - 12, y + 21, "%d value(s)" % count, size=10.5, fill=FAINT, anchor="end")

    legend = [(ACCENT, "parameter card"), ("#8fa0b0", "arrow = source link")]
    total = max(bottom_params, (file_ys[ordered[-1]] + 34) if ordered else top)
    note = ""
    if truncated:
        note = " · %d parameter(s) not shown (canvas cap)" % truncated
    height = total + 84
    return canvas.document(
        height, title, subtitle,
        _footer(materials_state, "%d parameter(s) -> %d file(s)%s" % (len(shown), len(files), note)),
        legend=legend, legend_y=112,
    )


# ---------------------------------------------------------------------------
# 4. design
# ---------------------------------------------------------------------------
SPLIT_COLORS = (("train", GREEN), ("validation", AMBER), ("test", BLUE))
SPLIT_RE = re.compile(r"(train|validation|val|test)\s*[:=]?\s*(\d+)\s*(?:\((\d+)%\))?", re.I)


def design_svg(materials_state, elements_state):
    """Dataset card, proportional split bar, seed sweep and repeat count."""
    dataset = _dataset_map(elements_state)
    train = _setting(elements_state, "train") or {}
    validation = _setting(elements_state, "validation") or {}
    test = _setting(elements_state, "test") or {}
    hardware = _setting(elements_state, "hardware") or {}
    software = _setting(elements_state, "software") or {}
    seeds = _setting(elements_state, "seeds") or []
    repeats = _setting(elements_state, "repeats")
    split_text = str(dataset.get("split") or "split not stated")
    randomness = str(dataset.get("randomness") or dataset.get("split_method") or "randomness not stated")
    preprocessing = str(dataset.get("preprocessing") or "preprocessing not stated")

    title = "Design: dataset, split, seed sweep and repeats"
    subtitle = (
        "What the reported numbers are computed on. The split bar is drawn from the counts stated in "
        "the dataset card; the seed row shows how many independent runs back the mean and std."
    )
    canvas = Canvas(WIDTH)
    y = CHROME_TOP + 8

    # dataset card
    name = dataset.get("name") or "dataset"
    version = dataset.get("version") or ""
    size = dataset.get("size") or ""
    card_h = 108
    canvas.rect(LEFT, y, CONTENT, card_h, fill=WASH, stroke=RULE, sw=1, rx=10)
    canvas.rect(LEFT, y, 5, card_h, fill=ACCENT, rx=2)
    canvas.text(LEFT + 18, y + 30, "%s %s" % (name, version), size=17, fill=INK, weight="700")
    canvas.text(LEFT + 18, y + 54, "size: %s" % (size or "not stated"), size=12.5, fill=MUTED)
    canvas.text(LEFT + 18, y + 76, "license: %s" % (dataset.get("license") or "not stated"), size=12, fill=FAINT)
    canvas.text(LEFT + 18, y + 94, "preprocessing: %s" % common.truncate_to_width(preprocessing, 12, 700), size=12, fill=FAINT)
    y += card_h + 22

    # split bar
    counts = {}
    for match in SPLIT_RE.finditer(split_text):
        key = match.group(1).lower()
        key = "validation" if key in ("validation", "val") else key
        counts[key] = int(match.group(2))
    total = sum(counts.values()) or 0
    bar_h = 46
    canvas.text(LEFT, y + 4, "Split (proportional to the stated sample counts)", size=13.5, fill=INK, weight="600")
    y += 14
    if total:
        cursor = LEFT
        labels = []
        for key, color in SPLIT_COLORS:
            count = counts.get(key, 0)
            if not count:
                continue
            width = CONTENT * count / float(total)
            canvas.rect(cursor, y, max(width - 2, 2), bar_h, fill=color, rx=6)
            percent = 100.0 * count / total
            label = "%s %d (%.0f%%)" % (key, count, percent)
            labels.append((cursor + width / 2.0, label, width))
            cursor += width
        # stagger the labels of narrow segments so they cannot overlap
        row_y = [y + bar_h + 20, y + bar_h + 38]
        row_end = [-1e9, -1e9]
        for center, label, width in labels:
            text_w = common.text_width(label, 12.5)
            left_edge = center - text_w / 2.0
            row = 0 if left_edge >= row_end[0] + 8 else 1
            row_end[row] = center + text_w / 2.0
            canvas.text(center, row_y[row], label, size=12.5, fill=MUTED, anchor="middle")
    else:
        canvas.rect(LEFT, y, CONTENT, bar_h, fill=SLATE_BG, rx=6)
        canvas.text(LEFT + 14, y + 29, "split not stated in a machine-readable form", size=12.5, fill=MUTED)
    y += bar_h + 64
    canvas.text(LEFT, y, "Randomness: %s" % common.truncate_to_width(randomness, 12.5, CONTENT - 10), size=12.5, fill=MUTED)
    y += 34

    # seeds row
    canvas.text(LEFT, y, "Seed sweep", size=13.5, fill=INK, weight="600")
    y += 16
    if seeds:
        cursor = LEFT + 6
        for seed in seeds:
            canvas.circle(cursor + 22, y + 24, 22, fill=PAPER, stroke=BLUE, sw=1.6)
            canvas.text(cursor + 22, y + 29, str(seed), size=14, fill=BLUE, weight="700", anchor="middle")
            cursor += 74
        repeat_text = "%s repeat(s) over %d seed(s)" % (repeats if repeats is not None else "?", len(seeds))
        canvas.text(cursor + 16, y + 20, repeat_text, size=13, fill=INK, weight="600")
        canvas.text(
            cursor + 16, y + 40,
            "mean and std are computed over these runs only; they are not a confidence interval",
            size=11.5, fill=FAINT,
        )
    else:
        canvas.text(LEFT, y + 24, "seeds not stated: the run cannot be repeated", size=12.5, fill=RED)
    y += 66

    # protocol row
    rows = [
        ("training", "batch %s · lr %s · %s epoch(s) · %s" % (
            train.get("batch_size", "?"), train.get("learning_rate", "?"),
            train.get("epochs", "?"), train.get("optimizer", "?"))),
        ("model selection", "per-epoch on the validation split, metric %s" % (validation.get("metric") or "accuracy")),
        ("final evaluation", "on the test split, metric(s) %s, once per seed" % svgkit.join_values(test.get("metrics") or [])),
        ("machine", "%s · %s GPU(s)" % (hardware.get("gpu") or "GPU not stated", hardware.get("count", "?"))),
        ("software", ", ".join("%s %s" % (key, value) for key, value in software.items()) or "versions not stated"),
    ]
    canvas.rect(LEFT, y, CONTENT, len(rows) * 22 + 18, fill=WASH, stroke=RULE, sw=1, rx=10)
    cursor = y + 26
    for label, value in rows:
        canvas.text(LEFT + 16, cursor, label, size=11.5, fill=FAINT, weight="700")
        canvas.text(LEFT + 150, cursor, common.truncate_to_width(value, 12.5, CONTENT - 180), size=12.5, fill=MUTED)
        cursor += 22
    y += len(rows) * 22 + 18

    legend = [(GREEN, "train"), (AMBER, "validation"), (BLUE, "test / seeds")]
    height = y + 84
    return canvas.document(
        height, title, subtitle,
        _footer(materials_state, "%d seed(s) · %s repeat(s)" % (len(seeds), repeats)),
        legend=legend, legend_y=112,
    )


# ---------------------------------------------------------------------------
# public entry point
# ---------------------------------------------------------------------------
def render_all(materials_state, elements_state, conflict_state, out_dir):
    """Write the four SVG files; returns {name: {path, bytes}}."""
    import os

    builders = (
        ("pipeline.svg", lambda: pipeline_svg(materials_state, elements_state)),
        ("coverage.svg", lambda: coverage_svg(materials_state, elements_state, conflict_state)),
        ("provenance.svg", lambda: provenance_svg(materials_state, elements_state)),
        ("design.svg", lambda: design_svg(materials_state, elements_state)),
    )
    os.makedirs(out_dir, exist_ok=True)
    written = {}
    for name, build in builders:
        try:
            markup = build()
        except Exception as error:  # noqa: BLE001 - degradation over crash
            markup = (
                '<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="200">'
                '<rect width="1100" height="200" fill="#ffffff"/>'
                '<text x="56" y="100" font-family="-apple-system,Segoe UI,Helvetica,Arial" font-size="16" '
                'fill="#b42318">figure unavailable: %s</text></svg>\n' % svgkit.esc(type(error).__name__)
            )
        path = os.path.join(out_dir, name)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(markup)
        written[name] = {"path": path, "bytes": len(markup.encode("utf-8"))}
    return written


if __name__ == "__main__":  # tiny manual renderer for demos
    import argparse
    import json
    import os
    import sys

    parser = argparse.ArgumentParser(description="render the four figures from a material directory")
    parser.add_argument("--input", default=os.environ.get("METH_INPUT", "fixtures"))
    parser.add_argument("--out", default=os.environ.get("METH_OUT", "demo/out"))
    args = parser.parse_args()
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import materials
    import elements as elements_module

    state = materials.load(args.input)
    parsed = elements_module.extract(state)
    print(json.dumps(render_all(state, parsed, None, os.path.join(args.out, "figures")), indent=1))
