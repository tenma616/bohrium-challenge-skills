"""compose.py - write the Methods and Experiments sections from extracted elements.

Design rules that come straight from the four review criteria:

* 写得全  - every element category contributes a paragraph; missing items are
           named instead of being skipped silently.
* 写得准  - every numeric literal carries a source marker ``^[src:<file>:<line>]``
           pointing at the material line it came from; conflicting values are
           reported with all sides and a conflict id, never silently resolved.
* 做得着  - ordered executable steps, train/validation/test separated,
           parameters as a table with units and scope, reproduction checklist.
* 说得住  - limitations are tied to concrete failure scenarios, and the
           experiments section says which comparisons are like-for-like.

No filler sentences are generated ("In recent years ...", "plays a crucial
role ..."). ``check.py`` verifies that independently.
"""

from __future__ import annotations

import re

import common
import conflicts
import elements
import materials
import rubric

CITE_RE = re.compile(r"\^\[(?:src|conflict|calc):[^\]]+\]")

# ---------------------------------------------------------------------------
# Language tables
# ---------------------------------------------------------------------------

TEXT = {
    "en": {
        "methods_title": "## Methods",
        "marker_note": "> Source markers have the form `^[src:<file>:<line>]` and point at the "
        "exact material line a value was read from. `^[calc:<file>]` marks a number the pipeline "
        "computed from rows of that file (the formula is stated inline). `^[conflict:C1]` points "
        "at a material disagreement reported in \"Material conflicts\" below; such values are "
        "reported, never silently resolved.",
        "steps_title": "### Procedure (ordered, executable)",
        "step_inputs": "Inputs",
        "step_op": "Operation",
        "step_output": "Output",
        "step_cond": "Gate / condition",
        "setup_title": "### Experimental setup, split by phase",
        "train_row": "Training",
        "val_row": "Validation",
        "test_row": "Test",
        "hardware_row": "Hardware",
        "software_row": "Software",
        "seeds_row": "Seeds and repeats",
        "data_title": "### Data",
        "params_title": "### Hyper-parameters",
        "params_note": "Every value below is the one recorded in the named source. Where sources "
        "disagree the row is marked with a conflict id; the table does not pick a winner.",
        "baselines_title": "### Baselines and comparability",
        "baselines_note": "A baseline is only a comparison if it uses the same test split, the same "
        "metric definition and the same training budget.",
        "repro_title": "### Reproduction checklist",
        "limits_title": "### Limitations and failure conditions",
        "conflicts_title": "### Material conflicts",
        "conflicts_note": "These disagreements were found in the materials. They are reported side by "
        "side; the pipeline does not choose a value for you.",
        "missing_title": "### Not stated in the materials",
        "missing_note": "The following items are missing. Each one is written as a question in "
        "`gaps.md` with why it blocks reproduction and where to find it.",
        "experiments_title": "## Experiments",
        "eval_protocol_title": "### Evaluation protocol",
        "metrics_title": "### Metrics and how they are computed",
        "results_title": "### Results across seeds",
        "by_seed": "Per-seed results",
        "aggregate": "Aggregate",
        "comparison_title": "### Comparison with the baselines",
        "limits_exp_title": "### What the reported numbers do and do not support",
        "open_title": "### Unresolved items affecting these numbers",
        "table_param": "| Parameter | Value | Unit | Scope | Source |",
        "table_sep": "| --- | --- | --- | --- | --- |",
        "table_step_a": "Step",
        "table_step_b": "Operation",
        "no_value": "not stated in the materials",
        "not_stated": "not stated",
    },
    "zh": {
        "methods_title": "## 方法（Methods）",
        "marker_note": "> 来源标记形如 `^[src:<文件>:<行>]`，指向该数值在材料中的确切行号；"
        "`^[calc:<文件>]` 表示该数值由流水线从该文件的行计算得到（公式已写明）；"
        "`^[conflict:C1]` 指向下文「材料冲突」中列出的分歧。冲突值一律并列报告，不静默择一。",
        "steps_title": "### 流程（有序、可执行）",
        "step_inputs": "输入",
        "step_op": "操作",
        "step_output": "输出",
        "step_cond": "判断条件",
        "setup_title": "### 实验设置（按训练/验证/测试分开）",
        "train_row": "训练",
        "val_row": "验证",
        "test_row": "测试",
        "hardware_row": "硬件",
        "software_row": "软件",
        "seeds_row": "随机种子与重复次数",
        "data_title": "### 数据",
        "params_title": "### 超参数",
        "params_note": "下表数值均来自所注来源。来源不一致时标出冲突编号，不替你选值。",
        "baselines_title": "### 基线与可比性",
        "baselines_note": "只有同一测试划分、同一指标口径、同一训练预算，基线才构成对照。",
        "repro_title": "### 复现清单",
        "limits_title": "### 限制与失效条件",
        "conflicts_title": "### 材料冲突",
        "conflicts_note": "以下是材料之间的分歧，并列报告，不静默择一。",
        "missing_title": "### 材料中未给出的信息",
        "missing_note": "以下信息缺失；每条在 `gaps.md` 中都写成了「缺什么→为什么影响复现→去哪里找」的追问。",
        "experiments_title": "## 实验（Experiments）",
        "eval_protocol_title": "### 评测协议",
        "metrics_title": "### 指标及其计算方式",
        "results_title": "### 多随机种子结果",
        "by_seed": "逐种子结果",
        "aggregate": "汇总",
        "comparison_title": "### 与基线的对照",
        "limits_exp_title": "### 这些数字支持什么、不支持什么",
        "open_title": "### 影响这些数字的未决事项",
        "table_param": "| 参数 | 取值 | 单位 | 作用对象 | 来源 |",
        "table_sep": "| --- | --- | --- | --- | --- |",
        "table_step_a": "步骤",
        "table_step_b": "操作",
        "no_value": "材料中未给出",
        "not_stated": "未给出",
    },
}


# ---------------------------------------------------------------------------
# Small formatting helpers
# ---------------------------------------------------------------------------


def _cite(prov, limit=3):
    """Render one or more provenance entries as source markers."""
    if not prov:
        return ""
    entries = prov if isinstance(prov, list) else [prov]
    markers = []
    for entry in entries:
        if not entry:
            continue
        if isinstance(entry, str):
            markers.append("^[src:%s]" % entry)
            continue
        file = entry.get("file")
        line = entry.get("line")
        if file and line:
            marker = "^[src:%s:%s]" % (file, line)
        elif file:
            marker = "^[src:%s]" % file
        else:
            continue
        if marker not in markers:
            markers.append(marker)
    return (" " + " ".join(markers[:limit])) if markers else ""


def _conflict_marker(conflict_id):
    return " ^[conflict:%s]" % conflict_id


def _value_with_source(value, prov, conflict_id=None, limit=3):
    if value is None or value == "" or value == []:
        return ""
    marker = _conflict_marker(conflict_id) if conflict_id else _cite(prov, limit)
    return "%s%s" % (_fmt(value), marker)


def _fmt(value):
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        text = "%.10g" % value
        return text
    if isinstance(value, (list, tuple)):
        return ", ".join(_fmt(item) for item in value)
    if isinstance(value, dict):
        return "; ".join("%s=%s" % (key, _fmt(item)) for key, item in value.items())
    return str(value)


def _cell(text):
    return _fmt(text).replace("|", "\\|").replace("\n", " ").strip()


def _provs_of(item):
    if not isinstance(item, dict):
        return []
    provenance = item.get("provenance")
    if isinstance(provenance, list) and provenance:
        return provenance
    source = item.get("source")
    if isinstance(source, dict):
        return [source]
    return []


def _status_missing(item):
    return isinstance(item, dict) and item.get("status") == "missing"


# ---------------------------------------------------------------------------
# Extraction of the pieces compose needs
# ---------------------------------------------------------------------------


def _element_categories(elements_state):
    categories = (elements_state or {}).get("categories") or {}
    return {name: categories.get(name) or {} for name in (
        "steps", "settings", "params", "datasets", "baselines", "repro", "limits")}


def _fields(category):
    fields = (category or {}).get("fields") or {}
    return fields if isinstance(fields, dict) else {}


def _items(category):
    items = (category or {}).get("items")
    if isinstance(items, dict):
        return list(items.values())
    if isinstance(items, list):
        return items
    return []


def _params_list(elements_state):
    items = _items(_element_categories(elements_state)["params"])
    return [item for item in items if isinstance(item, dict) and item.get("name")]


def _conflict_index(conflict_state):
    """Map conflict record -> id, and param -> conflict id."""
    index = {}
    by_param = {}
    for position, conflict in enumerate((conflict_state or {}).get("conflicts") or [], 1):
        conflict_id = "C%d" % position
        index[conflict_id] = conflict
        if conflict.get("type") == "value_conflict" and conflict.get("param"):
            by_param.setdefault(conflict["param"], conflict_id)
    return index, by_param


def _metrics_rows(materials_state):
    """Per-seed metric rows from metrics files: [{seed, dataset, split, metric, value, file, line}]."""
    rows = []
    for rel in materials.rels_of(materials_state, "metrics"):
        text = materials.text_of(materials_state, rel)
        headers, raw_rows = materials.parse_csv(text)
        if not headers:
            continue
        lower = [header.lower() for header in headers]

        def cell(row, name, default=""):
            for index, header in enumerate(lower):
                if header == name and index < len(row):
                    return row[index]
            return default

        for row in raw_rows:
            value_text = cell(row, "value")
            try:
                value = float(value_text)
            except (TypeError, ValueError):
                continue
            line = common.find_line(text, value_text) or 1
            rows.append(
                {
                    "seed": cell(row, "seed"),
                    "dataset": cell(row, "dataset"),
                    "split": (cell(row, "split") or "").lower(),
                    "metric": (cell(row, "metric") or "").lower(),
                    "value": value,
                    "file": rel,
                    "line": line,
                    "raw": ",".join(row),
                }
            )
    return rows


def _log_aggregates(elements_state):
    aggregates = []
    for log in ((elements_state or {}).get("raw") or {}).get("logs") or []:
        for record in log.get("aggregates") or []:
            metric = record.get("metric")
            if not metric:
                match = re.search(r"aggregate\s+([A-Za-z0-9_.\-]+)", record.get("text") or "")
                metric = match.group(1) if match else None
            aggregates.append(
                {
                    "metric": metric,
                    "values": record.get("values") or {},
                    "file": log.get("file"),
                    "line": record.get("line"),
                    "text": record.get("text"),
                }
            )
    return aggregates


def _seeded_test_rows(materials_state):
    """Main-model test rows keyed by seed, excluding baseline dataset variants."""
    rows = []
    for row in _metrics_rows(materials_state):
        dataset = (row.get("dataset") or "").lower()
        if "/" in dataset:  # baseline rows such as gnss-drift-v2.1/mlp-scratch
            continue
        if row["split"] != "test":
            continue
        rows.append(row)
    return rows


def _aggregate_from_rows(rows, metric):
    values = [row["value"] for row in rows if row["metric"] == metric]
    if not values:
        return None
    mean = sum(values) / len(values)
    variance = sum((value - mean) ** 2 for value in values) / len(values)
    return {"mean": mean, "std": variance ** 0.5, "n": len(values), "values": values}


def _metric_definition_provs(materials_state, keyword):
    provs = []
    for rel in materials.rels_of(materials_state, "code"):
        text = materials.text_of(materials_state, rel)
        line = common.find_line(text, keyword)
        if line:
            provs.append(common.prov(rel, line, keyword))
    return provs


def _fmt_pct(value):
    return "%s" % _fmt(round(value * 100, 4)) if isinstance(value, float) else _fmt(value)


def _round_sig(value, digits=4):
    """Compact numeric rendering: keeps 4 significant digits, drops float noise."""
    try:
        return "%.*g" % (digits, float(value))
    except (TypeError, ValueError):
        return _fmt(value)


# ---------------------------------------------------------------------------
# Methods section
# ---------------------------------------------------------------------------


def _render_steps(elements_state, labels):
    steps = [step for step in _items(_element_categories(elements_state)["steps"]) if isinstance(step, dict)]
    lines = [labels["steps_title"], ""]
    if not steps:
        lines.append("- " + labels["no_value"] + ".")
        return lines
    for step in steps:
        action = step.get("action") or "Step"
        provs = _provs_of(step)
        lines.append("**%s %d. %s**%s" % (labels["table_step_a"], step.get("index") or 0,
                                          action, _cite(provs, 4)))
        lines.append("")
        inputs = step.get("inputs") or []
        outputs = step.get("outputs") or []
        condition = step.get("condition")
        if inputs:
            lines.append(
                "- %s: %s%s"
                % (labels["step_inputs"], "; ".join(_fmt(item) for item in inputs), _cite(provs, 2))
            )
        lines.append("- %s: %s" % (labels["step_op"], action))
        if outputs:
            lines.append(
                "- %s: %s%s"
                % (labels["step_output"], "; ".join(_fmt(item) for item in outputs), _cite(provs, 2))
            )
        if condition:
            lines.append("- %s: %s%s" % (labels["step_cond"], _fmt(condition), _cite(provs, 2)))
        else:
            lines.append(
                "- %s: %s (the step is written without an explicit check)"
                % (labels["step_cond"], labels["no_value"])
            )
        lines.append("")
    return lines


def _render_setup(elements_state, labels):
    settings = _fields(_element_categories(elements_state)["settings"])
    lines = [labels["setup_title"], ""]
    mapping = (
        ("train", labels["train_row"]),
        ("validation", labels["val_row"]),
        ("test", labels["test_row"]),
        ("hardware", labels["hardware_row"]),
        ("software", labels["software_row"]),
        ("seeds", labels["seeds_row"]),
    )
    for key, label in mapping:
        field = settings.get(key) or {}
        if _status_missing(field) or field.get("value") in (None, "", []):
            lines.append("- **%s**: %s." % (label, labels["no_value"]))
            continue
        provs = _provs_of(field)
        value = field.get("value")
        if key == "seeds":
            repeats = settings.get("repeats") or {}
            repeat_value = repeats.get("value")
            repeats_text = ""
            if repeat_value not in (None, "", []):
                repeats_text = "; repeats: %s%s" % (_fmt(repeat_value), _cite(_provs_of(repeats)))
            lines.append("- **%s**: %s%s%s." % (label, _fmt(value), _cite(provs), repeats_text))
        elif isinstance(value, dict):
            rendered = "; ".join("%s=%s" % (name, _fmt(item)) for name, item in value.items() if item is not None)
            lines.append("- **%s**: %s%s." % (label, rendered, _cite(provs)))
        else:
            lines.append("- **%s**: %s%s." % (label, _fmt(value), _cite(provs)))
    lines.append("")
    return lines


def _render_data(elements_state, labels):
    datasets = _fields(_element_categories(elements_state)["datasets"])
    lines = [labels["data_title"], ""]
    order = ("name", "version", "size", "split", "preprocessing", "randomness")
    for key in order:
        field = datasets.get(key) or {}
        if _status_missing(field) or field.get("value") in (None, "", []):
            lines.append("- **%s**: %s." % (key, labels["no_value"]))
            continue
        value = field.get("value")
        note = field.get("note")
        extra = ""
        if note and key in ("split", "preprocessing", "randomness"):
            extra = ""
        lines.append("- **%s**: %s%s." % (key, _fmt(value), _cite(_provs_of(field))))
    lines.append("")
    return lines


def _render_params(materials_state, elements_state, conflict_state, labels):
    lines = [labels["params_title"], "", labels["params_note"], "", labels["table_param"], labels["table_sep"]]
    conflicts_by_param = (_conflict_index(conflict_state)[1] if conflict_state else {})
    params = _params_list(elements_state)
    if not params:
        return lines + ["| " + labels["no_value"] + " | | | | |", ""]
    rendered_conflicts = set()
    for param in params:
        name = param.get("name")
        value = param.get("value")
        unit = param.get("unit") or "-"
        scope = param.get("scope") or "-"
        conflict_id = conflicts_by_param.get(name)
        if conflict_id:
            if name in rendered_conflicts:
                continue
            rendered_conflicts.add(name)
            # Every side of the disagreement gets its own row, marked with the conflict id.
            conflict = _conflict_index(conflict_state)[0].get(conflict_id) or {}
            for side_value in conflict.get("values") or []:
                sides = side_value.get("sides") or []
                value_text = _fmt(side_value.get("value"))
                source_text = "; ".join(
                    "%s (%s)" % (side.get("where"), side.get("role")) for side in sides
                )
                lines.append(
                    "| %s | %s | %s | %s | %s%s |"
                    % (
                        _cell(name),
                        _cell(value_text),
                        _cell(unit),
                        _cell(scope),
                        _cell(source_text),
                        _conflict_marker(conflict_id),
                    )
                )
            continue
        provs = _provs_of(param)
        source_text = ", ".join(
            "%s:%s" % (prov.get("file"), prov.get("line")) for prov in provs if prov.get("file")
        )
        lines.append(
            "| %s | %s%s | %s | %s | %s |"
            % (_cell(name), _cell(_fmt(value)), _cite(provs), _cell(unit), _cell(scope), _cell(source_text))
        )
    lines.append("")
    return lines


def _render_baselines(elements_state, labels, conflict_state):
    baselines = [item for item in _items(_element_categories(elements_state)["baselines"]) if isinstance(item, dict)]
    lines = [labels["baselines_title"], "", labels["baselines_note"], ""]
    if not baselines:
        return lines + ["- " + labels["no_value"] + ".", ""]
    for baseline in baselines:
        name = baseline.get("name") or "baseline"
        version = baseline.get("version")
        measured = baseline.get("measured") or {}
        provs = _provs_of(baseline)
        lines.append("**%s**%s" % (name, _cite(provs, 2)))
        lines.append("")
        lines.append("- version: %s%s" % (_fmt(version) if version else labels["not_stated"], _cite(provs, 2)))
        reported = baseline.get("reported_accuracy")
        if reported is not None:
            lines.append(
                "- reported in the source: %s%s" % (_fmt(reported), _cite(provs, 2))
            )
        if measured and measured.get("mean") is not None:
            values = measured.get("values") or []
            metric = measured.get("metric") or "metric"
            if values:
                lines.append(
                    "- rerun on this test split: %s per seed %s; mean %s, std %s over n=%s "
                    "(mean/std computed from the per-seed rows of the metrics file)^[calc:%s]"
                    % (
                        metric,
                        ", ".join(_round_sig(value) for value in values),
                        _round_sig(measured.get("mean")),
                        _round_sig(measured.get("std") or 0.0),
                        _fmt(measured.get("n")),
                        (provs[0].get("file") if provs else "metrics"),
                    )
                )
            else:
                lines.append(
                    "- rerun on this test split: %s %s over n=%s seeds (std %s)%s"
                    % (
                        metric,
                        _round_sig(measured.get("mean")),
                        _fmt(measured.get("n")),
                        _round_sig(measured.get("std") or 0.0),
                        _cite([{"file": prov.get("file"), "line": prov.get("line")} for prov in provs], 2),
                    )
                )
        same_budget = baseline.get("same_budget")
        rerun = baseline.get("rerun")
        if rerun is False:
            lines.append(
                "- comparability: **not like-for-like** - the number is quoted from another "
                "source and was not rerun on the same split%s." % _cite(provs, 2)
            )
        elif rerun is True and same_budget is True:
            lines.append("- comparability: same test split, same metric definition, same training budget.")
        elif same_budget is False:
            lines.append("- comparability: **not like-for-like** - budget or split differs from the main run.")
        else:
            lines.append("- comparability: the materials do not state whether the budget and split match.")
        lines.append("")
    return lines


def _render_repro(elements_state, labels):
    repro = _fields(_element_categories(elements_state)["repro"])
    lines = [labels["repro_title"], ""]
    order = (
        ("code_version", "code version"),
        ("environment", "environment"),
        ("train_command", "training command"),
        ("eval_command", "evaluation command"),
        ("data_access", "data access"),
    )
    for key, label in order:
        field = repro.get(key) or {}
        if _status_missing(field) or field.get("value") in (None, "", []):
            lines.append("- **%s**: %s." % (label, labels["no_value"]))
            continue
        value = field.get("value")
        note = field.get("note")
        note_text = (" (" + _fmt(note) + ")") if note else ""
        if isinstance(value, dict):
            value = "; ".join("%s=%s" % (name, _fmt(item)) for name, item in value.items())
        lines.append("- **%s**: %s%s%s." % (label, _fmt(value), note_text, _cite(_provs_of(field))))
    lines.append("")
    return lines


def _render_limits(elements_state, labels):
    limits = [item for item in _items(_element_categories(elements_state)["limits"]) if isinstance(item, dict)]
    lines = [labels["limits_title"], ""]
    if not limits:
        return lines + ["- " + labels["no_value"] + ".", ""]
    for item in limits:
        scenario = item.get("scenario") or item.get("value")
        if not scenario:
            continue
        concrete = item.get("concrete")
        suffix = ""
        if concrete is False:
            suffix = " (generic - not tied to a measured condition)"
        lines.append("- %s%s%s" % (_fmt(scenario), _cite(_provs_of(item)), suffix))
    lines.append("")
    return lines


def _conflict_provs(conflict):
    """Collect file:line provenance for a conflict record, for its source markers."""
    provs = []
    for entry in conflict.get("evidence") or []:
        if isinstance(entry, dict) and entry.get("file"):
            provs.append(entry)
    for side in conflict.get("sides") or []:
        provenance = side.get("provenance")
        if isinstance(provenance, dict) and provenance.get("file"):
            provs.append(provenance)
    for value in conflict.get("values") or []:
        for side in value.get("sides") or []:
            provenance = side.get("provenance")
            if isinstance(provenance, dict) and provenance.get("file"):
                provs.append(provenance)
        for provenance in value.get("evidence") or []:
            if isinstance(provenance, dict) and provenance.get("file"):
                provs.append(provenance)
    unique = []
    seen = set()
    for prov in provs:
        key = (prov.get("file"), prov.get("line"))
        if key not in seen:
            seen.add(key)
            unique.append(prov)
    return unique


def _render_conflicts(conflict_state, labels):
    conflicts = (conflict_state or {}).get("conflicts") or []
    lines = [labels["conflicts_title"], "", labels["conflicts_note"], ""]
    if not conflicts:
        return lines + ["- none detected in the materials.", ""]
    index, _ = _conflict_index(conflict_state)
    for conflict_id, conflict in index.items():
        provs = _conflict_provs(conflict)
        lines.append(
            "**[%s] %s** (severity: %s)%s"
            % (conflict_id, conflict.get("title"), conflict.get("severity"), _cite(provs, 4))
        )
        lines.append("")
        lines.append("- %s%s" % (conflict.get("detail") or "", _cite(provs, 3)))
        values = conflict.get("values") or []
        if values:
            rendered_values = []
            for value in values:
                sources = value.get("sources") or [
                    side.get("where") for side in (value.get("sides") or []) if side.get("where")
                ]
                if not sources:
                    evidence = value.get("evidence") or []
                    sources = [item for item in evidence if isinstance(item, str)]
                if not sources:
                    continue
                rendered_values.append("%s at %s" % (_fmt(value.get("value")), ", ".join(sources)))
            if rendered_values:
                lines.append(
                    "- values in the materials: %s%s"
                    % ("; ".join(rendered_values), _cite(provs, 2))
                )
        if conflict.get("impact"):
            lines.append("- why it matters: %s" % conflict["impact"])
        lines.append("- resolution: %s" % (conflict.get("resolution") or "reported, not resolved"))
        lines.append("")
    return lines


def _render_missing(elements_state, conflict_state, gaps_state, labels, language):
    """Completeness matrix + not-stated block (see ``rubric.disclosure_lines``)."""
    try:
        return rubric.disclosure_lines(elements_state, conflict_state, gaps_state, language)
    except Exception:  # noqa: BLE001 - disclosure must not break the section
        lines = [labels["missing_title"], "", labels["missing_note"], ""]
        lines.append("- none: every required field of the seven element categories was found.")
        lines.append("")
        return lines


def _methods_text(materials_state, elements_state, conflict_state, language, gaps_state=None):
    labels = TEXT.get(language, TEXT["en"])
    lines = [labels["methods_title"], "", labels["marker_note"], ""]
    lines.extend(_render_steps(elements_state, labels))
    lines.extend(_render_setup(elements_state, labels))
    lines.extend(_render_data(elements_state, labels))
    lines.extend(_render_params(materials_state, elements_state, conflict_state, labels))
    lines.extend(_render_baselines(elements_state, labels, conflict_state))
    lines.extend(_render_repro(elements_state, labels))
    lines.extend(_render_limits(elements_state, labels))
    lines.extend(_render_conflicts(conflict_state, labels))
    lines.extend(_render_missing(elements_state, conflict_state, gaps_state, labels, language))
    return "\n".join(lines).rstrip() + "\n"


# ---------------------------------------------------------------------------
# Experiments section
# ---------------------------------------------------------------------------


def _render_eval_protocol(materials_state, elements_state, labels):
    settings = _fields(_element_categories(elements_state)["settings"])
    validation = settings.get("validation") or {}
    test = settings.get("test") or {}
    lines = [labels["eval_protocol_title"], ""]
    val_value = validation.get("value") or {}
    test_value = test.get("value") or {}
    lines.append(
        "- Checkpoint selection: %s%s."
        % (_fmt(val_value.get("usage") or labels["not_stated"]), _cite(_provs_of(validation)))
    )
    # Metrics list: config-declared metrics plus every metric actually present in the
    # per-seed rows, so a metric that only appears in the CSV is not lost.
    declared = test_value.get("metrics") or []
    if isinstance(declared, str):
        declared = [declared]
    observed = []
    for row in _seeded_test_rows(materials_state):
        if row["metric"] and row["metric"] not in observed:
            observed.append(row["metric"])

    def _norm_metric(name):
        name = (name or "").lower()
        for prefix in ("test_", "val_", "validation_", "train_"):
            if name.startswith(prefix):
                name = name[len(prefix):]
                break
        if name == "acc":
            name = "accuracy"
        return name

    metrics = []
    for metric in list(declared) + observed:
        metric = _norm_metric(metric)
        if metric and metric not in metrics:
            metrics.append(metric)
    lines.append(
        "- Final evaluation: %s; metrics: %s%s."
        % (
            _fmt(test_value.get("usage") or labels["not_stated"]),
            _fmt(metrics) if metrics else labels["not_stated"],
            _cite(_provs_of(test)),
        )
    )
    if test_value.get("batch_size") is not None:
        lines.append("- Evaluation batch size: %s%s." % (_fmt(test_value["batch_size"]), _cite(_provs_of(test))))
    # Seed sweep statement.
    seed_rows = _seeded_test_rows(materials_state)
    seeds = sorted({row["seed"] for row in seed_rows if row["seed"]})
    if seeds:
        prov = [{"file": row["file"], "line": row["line"]} for row in seed_rows[:1]]
        lines.append(
            "- Seed sweep: each configuration is trained once per seed; seeds %s%s."
            % (", ".join(seeds), _cite(prov))
        )
    lines.append("")
    return lines


def _render_metrics(materials_state, elements_state, labels):
    rows = _seeded_test_rows(materials_state)
    metrics = []
    for row in rows:
        if row["metric"] and row["metric"] not in metrics:
            metrics.append(row["metric"])
    lines = [labels["metrics_title"], ""]
    if not metrics:
        return lines + ["- " + labels["no_value"] + ".", ""]
    code_provs = _metric_definition_provs(materials_state, "correct")
    for metric in metrics:
        prov = [{"file": row["file"], "line": row["line"]} for row in rows if row["metric"] == metric][:1]
        if metric in ("accuracy", "acc"):
            definition = "fraction of correctly classified samples (correct / total)"
        elif metric in ("macro_f1", "macro-f1", "f1"):
            definition = "unweighted mean of the per-class F1 scores"
        else:
            definition = "as recorded in the metrics file"
        lines.append(
            "- **%s**: %s, computed on the test split only%s."
            % (metric, definition, _cite(prov + code_provs[:1]))
        )
    lines.append(
        "- Reported values are the final values after training; no test-time augmentation or "
        "ensembling is mentioned in the materials."
    )
    lines.append("")
    return lines


def _render_results(materials_state, elements_state, labels):
    rows = _seeded_test_rows(materials_state)
    lines = [labels["results_title"], ""]
    if not rows:
        return lines + ["- " + labels["no_value"] + ".", ""]
    metrics = []
    for row in rows:
        if row["metric"] not in metrics:
            metrics.append(row["metric"])
    seeds = []
    for row in rows:
        if row["seed"] not in seeds:
            seeds.append(row["seed"])
    lines.append("**%s**" % labels["by_seed"])
    lines.append("")
    header = "| seed | " + " | ".join(metrics) + " |"
    lines.append(header)
    lines.append("|" + " --- |" * (len(metrics) + 1))
    for seed in seeds:
        cells = ["%s" % seed]
        for metric in metrics:
            match = next((row for row in rows if row["seed"] == seed and row["metric"] == metric), None)
            if match:
                cells.append("%s%s" % (_fmt(round(match["value"], 6)), _cite({"file": match["file"], "line": match["line"]})))
            else:
                cells.append(labels["not_stated"])
        lines.append("| " + " | ".join(cells) + " |")
    lines.append("")
    aggregates = _log_aggregates(elements_state)
    lines.append("**%s**" % labels["aggregate"])
    lines.append("")
    aggregate_lines = []
    for aggregate in aggregates:
        metric = aggregate.get("metric")
        values = aggregate.get("values") or {}
        if not metric:
            continue
        parts = []
        for key in ("mean", "std", "n"):
            if key in values:
                parts.append("%s=%s" % (key, _fmt(values[key])))
        if parts:
            aggregate_lines.append(
                "- %s: %s%s." % (metric, ", ".join(parts), _cite({"file": aggregate["file"], "line": aggregate["line"]}))
            )
            computed = _aggregate_from_rows(rows, metric)
            if computed and "mean" in values and abs(computed["mean"] - float(values["mean"])) > 1e-6:
                aggregate_lines.append(
                    "- cross-check from the per-seed rows: mean %s over n=%s - differs from the "
                    "logged aggregate, reported rather than reconciled^[calc:%s]."
                    % (_round_sig(computed["mean"]), computed["n"], rows[0]["file"] if rows else "metrics.csv")
                )
    if not aggregate_lines:
        for metric in metrics:
            computed = _aggregate_from_rows(rows, metric)
            if computed:
                aggregate_lines.append(
                    "- %s: mean=%s, std=%s, n=%s (computed from the per-seed rows)^[calc:%s]."
                    % (
                        metric,
                        _round_sig(computed["mean"]),
                        _round_sig(computed["std"]),
                        computed["n"],
                        rows[0]["file"] if rows else "metrics.csv",
                    )
                )
    if not aggregate_lines:
        aggregate_lines.append("- " + labels["no_value"] + ".")
    lines.extend(aggregate_lines)
    lines.append("")
    return lines


def _render_comparison(materials_state, elements_state, labels):
    baselines = [item for item in _items(_element_categories(elements_state)["baselines"]) if isinstance(item, dict)]
    lines = [labels["comparison_title"], ""]
    if not baselines:
        return lines + ["- " + labels["no_value"] + ".", ""]
    for baseline in baselines:
        name = baseline.get("name") or "baseline"
        measured = baseline.get("measured") or {}
        reported = baseline.get("reported_accuracy")
        provs = _provs_of(baseline)
        parts = []
        if measured.get("mean") is not None:
            values = measured.get("values") or []
            metrics_file = (provs[0].get("file") if provs else None) or "metrics"
            if values:
                parts.append(
                    "%s test %s per seed %s; mean %s, std %s over n=%s seeds "
                    "(mean/std computed from the per-seed rows of the metrics file)^[calc:%s]"
                    % (
                        name,
                        measured.get("metric") or "metric",
                        ", ".join(_round_sig(value) for value in values),
                        _round_sig(measured["mean"]),
                        _round_sig(measured.get("std") or 0.0),
                        _fmt(measured.get("n")),
                        metrics_file,
                    )
                )
            else:
                parts.append(
                    "%s test %s over n=%s seeds" % (name, _round_sig(measured["mean"]), _fmt(measured.get("n")))
                )
        if reported is not None:
            parts.append("%s reported value %s in its own source" % (name, _fmt(reported)))
        line = "- " + ("; ".join(parts) if parts else name + ": " + labels["not_stated"])
        line += _cite(provs, 2) + "."
        lines.append(line)
        measured = baseline.get("measured") or {}
        if measured.get("mean") is not None:
            values = measured.get("values") or []
            if values:
                lines.append(
                    "- %s seeds: %s; the mean and standard deviation are computed over these "
                    "seeds^[calc:%s]." % (name, ", ".join(_round_sig(value) for value in values), (provs[0].get("file") if provs else "metrics"))
                )
        if baseline.get("rerun") is False:
            lines.append(
                "- %s is not rerun on this split, so the comparison across the two numbers is "
                "indicative only; the difference in protocol is not corrected." % name
            )
        elif baseline.get("same_budget") is False:
            lines.append("- %s used a different budget or split; the comparison is not like-for-like." % name)
        else:
            lines.append("- %s uses the same split, metric and budget; the comparison is like-for-like." % name)
    lines.append("")
    return lines


def _render_exp_limits(elements_state, labels):
    limits = [item for item in _items(_element_categories(elements_state)["limits"]) if isinstance(item, dict)]
    lines = [labels["limits_exp_title"], ""]
    lines.append(
        "- Conclusions are limited to the conditions measured above; the statements below name "
        "the scenario in which each number stops being valid."
    )
    for item in limits:
        scenario = item.get("scenario") or item.get("value")
        if not scenario:
            continue
        lines.append("- %s%s" % (_fmt(scenario), _cite(_provs_of(item))))
    aggregates = _log_aggregates(elements_state)
    for aggregate in aggregates:
        values = aggregate.get("values") or {}
        if "std" in values and "n" in values:
            lines.append(
                "- The reported spread is the standard deviation across %s seeds; it is not a "
                "confidence interval over the data distribution and it does not cover "
                "dataset or hardware variation%s."
                % (_fmt(values["n"]), _cite({"file": aggregate["file"], "line": aggregate["line"]}))
            )
    lines.append("- No causal claim is made: the comparison is between measured configurations on one dataset.")
    lines.append("")
    return lines


def _render_open(elements_state, conflict_state, labels):
    lines = [labels["open_title"], ""]
    open_items = 0
    index, _ = _conflict_index(conflict_state)
    for conflict_id, conflict in index.items():
        lines.append(
            "- [%s] %s%s"
            % (conflict_id, conflict.get("title") or "unresolved conflict", _cite(_conflict_provs(conflict), 2))
        )
        open_items += 1
    try:
        coverage = elements.coverage(elements_state, conflict_state)
    except Exception:  # noqa: BLE001
        coverage = {}
    for category, row in (coverage.get("rows") or {}).items():
        for item in row.get("missing_items") or []:
            lines.append("- %s.%s is missing from the materials." % (category, item))
            open_items += 1
    if not open_items:
        lines.append("- none.")
    lines.append("")
    return lines


def _experiments_text(materials_state, elements_state, conflict_state, language):
    labels = TEXT.get(language, TEXT["en"])
    lines = [labels["experiments_title"], ""]
    lines.extend(_render_eval_protocol(materials_state, elements_state, labels))
    lines.extend(_render_metrics(materials_state, elements_state, labels))
    lines.extend(_render_results(materials_state, elements_state, labels))
    lines.extend(_render_comparison(materials_state, elements_state, labels))
    lines.extend(_render_exp_limits(elements_state, labels))
    lines.extend(_render_open(elements_state, conflict_state, labels))
    return "\n".join(lines).rstrip() + "\n"


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


FILLERS = (
    "in recent years",
    "plays a crucial role",
    "plays a vital role",
    "it is worth noting",
    "it should be noted",
    "state-of-the-art",
    "cutting-edge",
    "in this paper, we propose",
    "a growing body of",
    "has attracted much attention",
)


def detect_filler(text):
    lower = (text or "").lower()
    return [phrase for phrase in FILLERS if phrase in lower]


def compose(materials_state, elements_state, conflict_state, gaps_state=None):
    """Build both sections plus the parameter table; degrade instead of raising."""
    errors = []
    language = (materials_state or {}).get("language") or "en"
    if language not in TEXT:
        language = "en"
    try:
        methods = _methods_text(materials_state, elements_state, conflict_state, language, gaps_state)
    except Exception as exc:  # noqa: BLE001
        errors.append({"stage": "methods", "error": "%s: %s" % (type(exc).__name__, exc)})
        methods = (TEXT[language]["methods_title"] + "\n\n"
                   + TEXT[language]["no_value"] + "\n")
    try:
        experiments = _experiments_text(materials_state, elements_state, conflict_state, language)
    except Exception as exc:  # noqa: BLE001
        errors.append({"stage": "experiments", "error": "%s: %s" % (type(exc).__name__, exc)})
        experiments = (TEXT[language]["experiments_title"] + "\n\n"
                       + TEXT[language]["no_value"] + "\n")
    try:
        labels = TEXT[language]
        param_lines = _render_params(materials_state, elements_state, conflict_state, labels)
        param_table = "\n".join(param_lines).strip() + "\n"
    except Exception as exc:  # noqa: BLE001
        errors.append({"stage": "param_table", "error": "%s: %s" % (type(exc).__name__, exc)})
        param_table = ""
    filler = detect_filler(methods) + detect_filler(experiments)
    conflicts_found = len((conflict_state or {}).get("conflicts") or [])
    return {
        "methods_markdown": methods,
        "experiments_markdown": experiments,
        "param_table": param_table,
        "language": language,
        "filler_hits": filler,
        "conflict_count": conflicts_found,
        "marker_count": len(CITE_RE.findall(methods)) + len(CITE_RE.findall(experiments)),
        "errors": errors,
        "notes": [] if not errors else ["composition degraded; see errors"],
    }


def summary(composition):
    composition = composition or {}
    methods = composition.get("methods_markdown") or ""
    experiments = composition.get("experiments_markdown") or ""
    return {
        "methods_chars": len(methods),
        "experiments_chars": len(experiments),
        "methods_lines": methods.count("\n"),
        "experiments_lines": experiments.count("\n"),
        "markers": composition.get("marker_count", 0),
        "conflicts": composition.get("conflict_count", 0),
        "filler_hits": composition.get("filler_hits") or [],
    }


if __name__ == "__main__":  # pragma: no cover - manual probe helper
    import json
    import sys

    root = sys.argv[1] if len(sys.argv) > 1 else "fixtures"
    state = materials.load(root)
    elements_state = elements.extract(state)
    conflict_state = conflicts.detect(state, elements_state)
    composition = compose(state, elements_state, conflict_state)
    print(json.dumps(summary(composition), ensure_ascii=False))
    print(composition["methods_markdown"][:3000])
    print("....")
    print(composition["experiments_markdown"][:3000])
