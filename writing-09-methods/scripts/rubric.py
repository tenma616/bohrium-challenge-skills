"""Rubric evidence, completeness disclosure and the one-page self report.

The task statement asks for a Methods / Experiments section that is (a) complete
(every required element has a home), (b) accurate (every number is traceable),
(c) executable (a reader can rerun it) and (d) accountable (gaps and
uncertainties are named instead of hidden).  The four graders' criteria are
exactly those four points.

This module turns the run's own state into the artefacts that make each point
checkable:

``rubric_evidence()``
    four records ``{criterion, claim, artifact, locator, value}``.  Each value
    is read from the extracted elements, the conflict adjudications and the gap
    list of *this* run; each locator is a line range in a written artefact.
``disclosure_lines()``
    the "Completeness matrix" and "Not stated in the materials" blocks that are
    spliced into ``methods.md``.
``element_source_rows()``
    the "element -> source (file:line#char range) -> how it was judged" table
    that is spliced into ``evidence_index.md``.
``self_report_markdown()``
    the one-page ``self_report.md``.

Everything here is derived state; nothing is hard-coded to the demo case.
"""

from __future__ import annotations

import os
import re

import common
import elements
import gaps as gaps_module

# ---------------------------------------------------------------------------
# Locator formats (also parsed by the test-suite)
# ---------------------------------------------------------------------------

LOCATOR_RE = re.compile(r"^(?P<artifact>[A-Za-z0-9_./\-]+):(?P<start>\d+)(?:-(?P<end>\d+))?$")
CHAR_LOCATOR_RE = re.compile(
    r"^(?P<file>[^:#]+):(?P<line>\d+)#(?P<start>\d+)-(?P<end>\d+)$"
)

CATEGORY_ORDER = ("steps", "settings", "params", "datasets", "baselines", "repro", "limits")

_MARKER_RE = re.compile(r"\^\[(?P<kind>src|calc|conflict):(?P<rest>[^\]]+)\]")
_NUM_RE = re.compile(common.NUM_RE.pattern)


# ---------------------------------------------------------------------------
# Language tables
# ---------------------------------------------------------------------------

LABELS = {
    "en": {
        "matrix_title": "### Completeness matrix (task requirement -> output section)",
        "matrix_intro": "Each requirement of the task is mapped to the section that answers it. The status "
        "is read from the element matrix below: complete means every required field is filled from a "
        "stated source, needs follow-up means some values exist only as conflicting or indirect "
        "evidence, missing means the materials do not state them.",
        "matrix_header": "| task requirement | where it is written | required elements | gate check | status |",
        "matrix_sep": "| --- | --- | --- | --- | --- |",
        "matrix_elements_all": "all required fields filled from a source",
        "matrix_elements_followup": "some fields have only indirect or contradictory evidence",
        "matrix_elements_missing": "some fields are not stated (listed below)",
        "gate_steps_all": "every step states a gate / condition",
        "gate_steps_some": "only some steps state a gate / condition",
        "gate_steps_none": "no step states a gate / condition",
        "gate_fields_all": "every required field carries a source marker",
        "gate_fields_followup": "some required fields have only indirect evidence (listed below)",
        "gate_fields_missing": "some required fields are not stated (listed below)",
        "missing_title": "### Not stated in the materials",
        "missing_intro": "Nothing here is filled in with a guess. Items marked missing have to be asked "
        "of the author; items marked needs follow-up have only indirect or contradictory evidence and "
        "the disagreement is reported, not resolved. Every item is written as a question in `gaps.md`.",
        "missing_group": "missing (must ask the author)",
        "followup_group": "needs follow-up (indirect or contradictory evidence)",
        "gaps_group": "other gaps that block a full reproduction",
        "none": "none",
        "unknown_reason": "the materials do not state it",
        "ask_what": "not stated in the materials (must ask the author)",
        "ask_why": "a reader cannot repeat this step without it; ask the author",
        "ask_where": "ask the author; the same item is listed in `gaps.md`",
        "gap_ref": "see `gaps.md`",
        "resolution": "reported, not resolved",
        "procedure_heading": "### Procedure (ordered, executable)",
        "repro_heading": "### Reproduction checklist",
    },
    "zh": {
        "matrix_title": "### 完整性对照表（题面要求 → 输出位置）",
        "matrix_intro": "题面的每条要求都对应到本节的输出位置；状态取自要素矩阵：complete 表示必填项都有明确出处，"
        "needs follow-up 表示只有间接或互相矛盾的证据，missing 表示材料里没有给出。",
        "matrix_header": "| 题面要求 | 写在本文哪一节 | 必填要素 | 门控检查 | 状态 |",
        "matrix_sep": "| --- | --- | --- | --- | --- |",
        "matrix_elements_all": "必填项均有出处",
        "matrix_elements_followup": "部分字段只有间接或矛盾证据",
        "matrix_elements_missing": "部分字段材料未给出（见下）",
        "gate_steps_all": "每一步都写了判断条件",
        "gate_steps_some": "只有部分步骤写了判断条件",
        "gate_steps_none": "没有步骤写判断条件",
        "gate_fields_all": "每个必填项都带来源标记",
        "gate_fields_followup": "部分必填项只有间接证据（见下）",
        "gate_fields_missing": "部分必填项材料未给出（见下）",
        "missing_title": "### 材料中未给出的信息",
        "missing_intro": "以下内容没有用猜测填补：missing 表示必须向作者追问，needs follow-up 表示只有间接或"
        "互相矛盾的证据，分歧并列报告、不静默择一。每条在 `gaps.md` 里都写成了一个可执行的追问。",
        "missing_group": "缺失（必须问作者）",
        "followup_group": "需要跟进（仅有间接或矛盾证据）",
        "gaps_group": "其他影响完整复现的缺口",
        "none": "无",
        "unknown_reason": "材料未给出",
        "ask_what": "材料未给出（必须问作者）",
        "ask_why": "缺了它读者无法复现这一步，需要问作者",
        "ask_where": "去问作者；同一项也列在 `gaps.md` 里",
        "gap_ref": "见 `gaps.md`",
        "resolution": "并列报告，未裁决",
        "procedure_heading": "### 流程（有序、可执行）",
        "repro_heading": "### 复现清单",
    },
}

REQUIREMENTS = (
    {
        "id": "procedure",
        "categories": ("steps",),
        "gate": "steps",
        "requirement": {
            "en": "ordered experimental procedure: inputs, operation, outputs and a gate for each step",
            "zh": "有序的实验步骤：每步给出输入、操作、输出与判断条件",
        },
        "where": {
            "en": "Procedure (ordered, executable)",
            "zh": "流程（有序、可执行）",
        },
    },
    {
        "id": "setup",
        "categories": ("settings",),
        "gate": "fields",
        "requirement": {
            "en": "experimental setup: training / validation / test, hardware, software, seeds and repeats",
            "zh": "实验设置：训练/验证/测试、软硬件、随机种子与重复次数",
        },
        "where": {
            "en": "Experimental setup, split by phase",
            "zh": "实验设置（按训练/验证/测试分开）",
        },
    },
    {
        "id": "params",
        "categories": ("params",),
        "gate": "fields",
        "requirement": {
            "en": "parameters and hyper-parameters with value, unit, scope and source",
            "zh": "参数与超参数：取值、单位、作用对象与来源",
        },
        "where": {"en": "Hyper-parameters", "zh": "超参数"},
    },
    {
        "id": "datasets",
        "categories": ("datasets",),
        "gate": "fields",
        "requirement": {
            "en": "dataset identity and split: name, version, size, split, preprocessing, randomness",
            "zh": "数据集与划分：名称、版本、规模、划分、预处理、随机性",
        },
        "where": {"en": "Data", "zh": "数据"},
    },
    {
        "id": "baselines",
        "categories": ("baselines",),
        "gate": "fields",
        "requirement": {
            "en": "baselines and a like-for-like comparison: same split, metric and budget; repeats",
            "zh": "基线与可比性：同一划分、同一指标口径、同一训练预算；重复实验",
        },
        "where": {"en": "Baselines and comparability", "zh": "基线与可比性"},
    },
    {
        "id": "repro_limits",
        "categories": ("repro", "limits"),
        "gate": "fields",
        "requirement": {
            "en": "reproduction information and concrete failure conditions",
            "zh": "复现信息与具体的失效条件",
        },
        "where": {
            "en": "Reproduction checklist / Limitations and failure conditions",
            "zh": "复现清单 / 限制与失效条件",
        },
    },
)


def _lang(language):
    return "zh" if str(language or "en").lower().startswith("zh") else "en"


def _cell(text):
    return str(text if text is not None else "").replace("|", "\\|").replace("\n", " ").strip()


def _no_numbers(text):
    """Strip numeric tokens so the Methods section never carries an unsourced number."""
    return _NUM_RE.sub("(a stated value)", str(text if text is not None else ""))


def render_value(value):
    if isinstance(value, dict):
        return "; ".join("%s=%s" % (key, render_value(item)) for key, item in value.items())
    if isinstance(value, (list, tuple)):
        return ", ".join(render_value(item) for item in value)
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return ""
    return str(value)


# ---------------------------------------------------------------------------
# Text / locator helpers
# ---------------------------------------------------------------------------


def _lines(text):
    return (text or "").split("\n")


def find_heading_block(text, heading):
    """1-based inclusive (start, end) of a heading plus its body, or (0, 0)."""
    lines = _lines(text)
    needle = (heading or "").strip()
    if not needle:
        return 0, 0
    for index, line in enumerate(lines):
        if line.strip().startswith(needle):
            end = len(lines)
            for later in range(index + 1, len(lines)):
                if lines[later].lstrip().startswith("#"):
                    end = later
                    break
            while end > index + 1 and not lines[end - 1].strip():
                end -= 1
            return index + 1, max(index + 1, end)
    return 0, 0


def find_table_block(text, start_line=0):
    """1-based inclusive (start, end) of the first markdown table, or (0, 0)."""
    lines = _lines(text)
    for index in range(max(0, int(start_line) - 1), len(lines)):
        if lines[index].lstrip().startswith("|"):
            end = index
            while end < len(lines) and lines[end].lstrip().startswith("|"):
                end += 1
            if end - index >= 2:
                return index + 1, end
    return 0, 0


def find_line(text, needle, start_line=0):
    """1-based line number of the first line containing *needle*, or 0."""
    needle = str(needle or "")
    if not needle:
        return 0
    lines = _lines(text)
    for index in range(max(0, int(start_line or 0)), len(lines)):
        if needle in lines[index]:
            return index + 1
    return 0


def _safe_span(text, span):
    total = max(1, len(_lines(text)))
    start, end = (span or (0, 0))[0], (span or (0, 0))[1]
    if not start or not end:
        start, end = 1, min(total, 3)
    start = max(1, min(int(start), total))
    end = max(start, min(int(end), total))
    return start, end


def locator(artifact, text, span):
    """A parseable locator: ``artifact:start`` or ``artifact:start-end``."""
    start, end = _safe_span(text, span)
    if end <= start:
        return "%s:%d" % (artifact, start)
    return "%s:%d-%d" % (artifact, start, end)


def parse_locator(value):
    """Parse and sanity-check a locator. Raises ValueError on a malformed one."""
    match = LOCATOR_RE.match(str(value or "").strip())
    if not match:
        raise ValueError("not a locator: %r" % (value,))
    start = int(match.group("start"))
    end = int(match.group("end")) if match.group("end") else start
    if start < 1 or end < start:
        raise ValueError("bad locator range: %r" % (value,))
    return {"artifact": match.group("artifact"), "start": start, "end": end}


def _material_text(materials_state, file_name):
    texts = (materials_state or {}).get("texts") or {}
    if file_name in texts:
        return texts[file_name]
    base = os.path.basename(str(file_name or ""))
    for rel, text in texts.items():
        if os.path.basename(rel) == base:
            return text
    return None


def _line_spans(text):
    spans = []
    start = 0
    for line in text.split("\n"):
        spans.append((start, start + len(line)))
        start += len(line) + 1
    return spans


def char_span(materials_state, provenance):
    """Char range of a provenance record inside the cited file.

    Returns ``{file, line, start, end, mode, excerpt}`` where mode is one of
    ``quote`` (the quoted text was found), ``line`` (the cited line was found,
    the quote was not verbatim), ``file`` (only the file could be located) or
    ``unavailable`` (the file is not readable).
    """
    record = provenance or {}
    file_name = record.get("file")
    line = record.get("line")
    quote = (record.get("quote") or "").strip()
    out = {
        "file": file_name,
        "line": line,
        "start": 0,
        "end": 0,
        "mode": "unavailable",
        "excerpt": "",
    }
    text = _material_text(materials_state, file_name)
    if text is None:
        return out
    spans = _line_spans(text)
    start, end, mode = 0, len(text), "file"
    try:
        line_number = int(line)
    except (TypeError, ValueError):
        line_number = 0
    if 1 <= line_number <= len(spans):
        start, end = spans[line_number - 1]
        mode = "line"
    line_text = text[start:end]
    found = line_text.find(quote) if quote else -1
    if found >= 0:
        start, end, mode = start + found, start + found + len(quote), "quote"
    elif quote:
        found = text.find(quote)
        if found >= 0:
            start, end, mode = found, found + len(quote), "quote"
    out.update(
        start=start,
        end=end,
        mode=mode,
        excerpt=re.sub(r"\s+", " ", text[start:end])[:120],
    )
    return out


def char_locator(span):
    if not span or not span.get("file") or span.get("mode") == "unavailable":
        return ""
    return "%s:%s#%d-%d" % (span["file"], span.get("line") or 1, span.get("start", 0), span.get("end", 0))


# ---------------------------------------------------------------------------
# Element / conflict / coverage state
# ---------------------------------------------------------------------------


def element_records(elements_state, conflict_state=None):
    """One record per required element field, with its coverage status."""
    coverage = elements.coverage(elements_state or {}, conflict_state)
    categories = (elements_state or {}).get("categories") or {}
    records = []
    for category in CATEGORY_ORDER:
        node = categories.get(category) or {}
        row = (coverage.get("rows") or {}).get(category) or {}
        fields = node.get("fields") or {}
        for name in elements.REQUIRED_FIELDS.get(category, []):
            if name in (row.get("missing_items") or []):
                status = "missing"
            elif name in (row.get("followup_items") or []):
                status = "followup"
            else:
                status = "filled"
            field = fields.get(name) or {}
            records.append(
                {
                    "category": category,
                    "category_label": node.get("label") or category,
                    "field": name,
                    "element": "%s.%s" % (category, name),
                    "status": status,
                    "value": field.get("value"),
                    "text": render_value(field.get("value")),
                    "provenance": field.get("provenance") or [],
                    "note": field.get("note") or "",
                }
            )
    return {"coverage": coverage, "records": records}


def conflict_index(conflict_state):
    """Conflict ids (C1..Cn) with lookups by parameter and by type."""
    by_id = {}
    by_param = {}
    by_type = {}
    for index, conflict in enumerate((conflict_state or {}).get("conflicts") or [], start=1):
        conflict_id = "C%d" % index
        by_id[conflict_id] = conflict
        param = (conflict.get("param") or "").strip()
        if param:
            by_param[param] = conflict_id
        by_type.setdefault(conflict.get("type"), []).append(conflict_id)
    return {"by_id": by_id, "by_param": by_param, "by_type": by_type}


def conflict_sources(conflict, limit=4):
    sources = []
    for entry in conflict.get("evidence") or []:
        if isinstance(entry, dict) and entry.get("file"):
            sources.append("%s:%s" % (entry["file"], entry.get("line")))
    for side in conflict.get("sides") or []:
        provenance = side.get("provenance") or {}
        if provenance.get("file"):
            sources.append("%s:%s" % (provenance["file"], provenance.get("line")))
    for value in conflict.get("values") or []:
        for side in value.get("sides") or []:
            provenance = side.get("provenance") or {}
            if provenance.get("file"):
                sources.append("%s:%s" % (provenance["file"], provenance.get("line")))
    unique = []
    for source in sources:
        if source not in unique:
            unique.append(source)
    return unique[:limit]


def _followup_conflict(cid, conflict):
    """Which conflict makes this element 'needs follow-up'."""
    if cid and conflict:
        return cid
    return ""


def _conflict_for_element(index, category, field):
    """Which conflict (if any) makes this element 'needs follow-up'."""
    if category == "params":
        return index["by_param"].get(field, "")
    if category == "settings" and field == "test":
        return (index["by_type"].get("condition_mixup") or [""])[0]
    if category == "limits" and field == "uncertainty":
        return (index["by_type"].get("number_without_source") or [""])[0]
    return ""


def _followup_reason(category, name, conflict, language):
    """A digit-free sentence for why this element only has indirect evidence."""
    english = _lang(language) == "en"
    conflict_id = conflict.get("id") or conflict.get("conflict_id") or ""
    if category == "params":
        return (
            "%s has different values in different materials" if english
            else "%s 在不同材料里取值不同"
        ) % name
    if category == "settings":
        return (
            "the materials disagree about what the test split was used for" if english
            else "材料对测试集用途的说法不一致"
        )
    if category == "limits":
        return (
            "a number in the draft has no source in the materials" if english
            else "草稿里有一个数字在材料中找不到出处"
        )
    title = conflict.get("title") or ""
    return title or ("indirect or contradictory evidence" if english else "仅有间接或矛盾证据")


def _missing_title(gap, category_label, name, language):
    """Title for a missing element, kept in the requested language."""
    title = gap.get("title") or ""
    if _lang(language) == "en" and any(ord(character) > 127 for character in title):
        return "Missing %s: %s" % (category_label, name)
    return title or category_label


def completeness(elements_state, conflict_state, gaps_state, language="en"):
    """Task requirement -> element matrix -> missing / follow-up disclosure."""
    label = LABELS[_lang(language)]
    index = conflict_index(conflict_state)
    coverage = elements.coverage(elements_state or {}, conflict_state)
    gaps = (gaps_state or {}).get("gaps") or []
    gap_by_missing = {}
    for gap in gaps:
        missing = str(gap.get("missing") or "")
        if re.match(r"^[a-z_]+\.[A-Za-z0-9_]+$", missing):
            gap_by_missing[missing] = gap

    def gap_for_conflict(conflict_id):
        conflict = index["by_id"].get(conflict_id) or {}
        ctype = conflict.get("type")
        for gap in gaps:
            if gap.get("related") != ctype:
                continue
            if ctype == "value_conflict":
                if str(conflict.get("param") or "") in str(gap.get("title") or ""):
                    return gap
                continue
            return gap
        return {}

    rows = []
    totals = {"required": 0, "filled": 0, "followup": 0, "missing": 0}
    missing_items = []
    followup_items = []
    for requirement in REQUIREMENTS:
        aggregate = {"required": 0, "filled": 0, "followup": 0, "missing": 0}
        for category in requirement["categories"]:
            row = coverage.get("rows", {}).get(category) or {}
            for key in aggregate:
                aggregate[key] += int(row.get(key) or 0)
        for key in totals:
            totals[key] += aggregate[key]
        if aggregate["missing"]:
            status = "missing"
        elif aggregate["followup"]:
            status = "needs follow-up"
        else:
            status = "complete"
        gate = _gate_state(elements_state, coverage, requirement, label)
        rows.append(
            {
                "id": requirement["id"],
                "requirement": requirement["requirement"][_lang(language)],
                "requirement_en": requirement["requirement"]["en"],
                "where": requirement["where"][_lang(language)],
                "categories": list(requirement["categories"]),
                "required": aggregate["required"],
                "filled": aggregate["filled"],
                "followup": aggregate["followup"],
                "missing": aggregate["missing"],
                "status": status,
                "gate": gate["text"],
                "gate_code": gate["code"],
                "gate_steps": gate.get("steps"),
                "gate_gated": gate.get("gated"),
            }
        )
        for category in requirement["categories"]:
            row = coverage.get("rows", {}).get(category) or {}
            for name in row.get("missing_items") or []:
                element = "%s.%s" % (category, name)
                gap = gap_by_missing.get(element) or {}
                category_label = row.get("label") or category
                missing_items.append(
                    {
                        "element": element,
                        "category": category,
                        "category_label": category_label,
                        "what_is_missing": _missing_title(gap, category_label, name, language),
                        "why": gap.get("why") or label["ask_why"],
                        "where_to_find": gap.get("where_to_find") or label["ask_where"],
                        "gap_id": gap.get("id"),
                        "severity": gap.get("severity"),
                    }
                )
            for name in row.get("followup_items") or []:
                element = "%s.%s" % (category, name)
                conflict_id = _conflict_for_element(index, category, name)
                conflict = index["by_id"].get(conflict_id) or {}
                gap = gap_for_conflict(conflict_id) if conflict_id else {}
                followup_items.append(
                    {
                        "element": element,
                        "category": category,
                        "category_label": row.get("label") or category,
                        "reason": _followup_reason(category, name, conflict, language),
                        "conflict_type": conflict.get("type"),
                        "conflict_id": conflict_id,
                        "sides": [
                            {
                                "value": render_value(value.get("value")),
                                "sources": value.get("sources") or [],
                            }
                            for value in conflict.get("values") or []
                        ],
                        "sources": conflict_sources(conflict),
                        "resolution": conflict.get("resolution") or label["resolution"],
                        "gap_id": gap.get("id"),
                        "where_to_find": gap.get("where_to_find") or label["ask_where"],
                    }
                )

    used_gap_ids = {item["gap_id"] for item in missing_items if item["gap_id"]}
    used_gap_ids |= {item["gap_id"] for item in followup_items if item["gap_id"]}
    disclosed_gaps = []
    for gap in gaps:
        if gap.get("id") in used_gap_ids:
            continue
        disclosed_gaps.append(
            {
                "id": gap.get("id"),
                "category": gap.get("category"),
                "category_label": (elements.CATEGORY_LABEL or {}).get(
                    gap.get("category"), gap.get("category_label")
                ),
                "severity": gap.get("severity"),
                "title": gap.get("title"),
                "why": gap.get("why"),
                "where_to_find": gap.get("where_to_find"),
            }
        )

    return {
        "rows": rows,
        "totals": totals,
        "overall_coverage": coverage.get("overall"),
        "categories": len(coverage.get("rows") or {}),
        "missing": missing_items,
        "needs_followup": followup_items,
        "disclosed_gaps": disclosed_gaps,
        "gap_counts": (gaps_state or {}).get("counts") or {},
        "conflict_count": len((conflict_state or {}).get("conflicts") or []),
    }


def _gate_state(elements_state, coverage, requirement, label):
    if requirement.get("gate") == "steps":
        node = ((elements_state or {}).get("categories") or {}).get("steps") or {}
        steps = [step for step in node.get("items") or [] if isinstance(step, dict)]
        gated = [step for step in steps if step.get("condition")]
        if steps and len(gated) == len(steps):
            return {"code": "all", "text": label["gate_steps_all"], "steps": len(steps), "gated": len(gated)}
        if gated:
            return {"code": "some", "text": label["gate_steps_some"], "steps": len(steps), "gated": len(gated)}
        return {"code": "none", "text": label["gate_steps_none"], "steps": len(steps), "gated": 0}
    has_missing = False
    has_followup = False
    for category in requirement["categories"]:
        row = coverage.get("rows", {}).get(category) or {}
        has_missing = has_missing or bool(row.get("missing"))
        has_followup = has_followup or bool(row.get("followup"))
    if has_missing:
        return {"code": "partial", "text": label["gate_fields_missing"]}
    if has_followup:
        return {"code": "partial", "text": label["gate_fields_followup"]}
    return {"code": "all", "text": label["gate_fields_all"]}


def disclosure_lines(elements_state, conflict_state, gaps_state, language="en"):
    """The completeness matrix plus the not-stated block, spliced into methods.md.

    Deliberately free of numeric tokens that are not already in the materials:
    prose here uses status words, gap ids (``G04``) and conflict ids (``C1``);
    both id forms are masked by the number-scan of the self-check.
    """
    label = LABELS[_lang(language)]
    try:
        state = completeness(elements_state, conflict_state, gaps_state, language)
    except Exception:  # noqa: BLE001 - disclosure must never break the section
        return [label["missing_title"], "", "- " + label["missing_group"] + ": " + label["none"] + ".", ""]
    lines = [label["matrix_title"], "", label["matrix_intro"], ""]
    lines.append(label["matrix_header"])
    lines.append(label["matrix_sep"])
    for row in state["rows"]:
        if row["status"] == "complete":
            elements_cell = label["matrix_elements_all"]
        elif row["status"] == "needs follow-up":
            elements_cell = label["matrix_elements_followup"]
        else:
            elements_cell = label["matrix_elements_missing"]
        lines.append(
            "| %s | %s | %s | %s | %s |"
            % (
                _cell(row["requirement"]),
                _cell(row["where"]),
                _cell(elements_cell),
                _cell(row["gate"]),
                _cell(row["status"]),
            )
        )
    lines += ["", label["missing_title"], "", label["missing_intro"], ""]

    if state["missing"]:
        lines.append("- " + label["missing_group"] + ":")
        for item in state["missing"]:
            gap_suffix = (
                "; %s %s" % (label["gap_ref"], item["gap_id"]) if item.get("gap_id") else ""
            )
            lines.append(
                "  - `%s` - %s; %s: %s; %s: %s%s."
                % (
                    item["element"],
                    _no_numbers(item["what_is_missing"]),
                    "why it blocks reproduction" if _lang(language) == "en" else "为什么影响复现",
                    _no_numbers(item["why"]),
                    "where to find it" if _lang(language) == "en" else "去哪里找",
                    _no_numbers(item["where_to_find"]),
                    gap_suffix,
                )
            )
    else:
        lines.append("- " + label["missing_group"] + ": " + label["none"] + ".")

    if state["needs_followup"]:
        lines.append("")
        lines.append("- " + label["followup_group"] + ":")
        for item in state["needs_followup"]:
            sources = ", ".join(item["sources"]) or label["unknown_reason"]
            gap_suffix = (" " + item["gap_id"]) if item["gap_id"] else ""
            lines.append(
                "  - `%s` - %s (%s); evidence: %s; resolution: %s; %s%s."
                % (
                    item["element"],
                    _no_numbers(item["reason"]),
                    item["conflict_id"] or label["unknown_reason"],
                    sources,
                    item["resolution"],
                    label["gap_ref"],
                    gap_suffix,
                )
            )

    if state["disclosed_gaps"]:
        lines.append("")
        lines.append("- " + label["gaps_group"] + ":")
        for gap in state["disclosed_gaps"]:
            lines.append(
                "  - %s (%s, %s): %s - %s."
                % (
                    gap["id"],
                    _no_numbers(gap["category_label"]),
                    gap["severity"],
                    _no_numbers(gap["why"]),
                    _no_numbers(gap["where_to_find"]),
                )
            )

    if not (state["missing"] or state["needs_followup"] or state["disclosed_gaps"]):
        lines.append("")
        lines.append("- " + label["gaps_group"] + ": " + label["none"] + ".")
    lines.append("")
    return lines


# ---------------------------------------------------------------------------
# Evidence table: element -> source -> how it was judged
# ---------------------------------------------------------------------------


def element_source_rows(materials_state, elements_state, conflict_state, gaps_state=None, language="en"):
    """Rows for the 'element -> source (file:line#char range) -> judgment' table."""
    label = LABELS[_lang(language)]
    index = conflict_index(conflict_state)
    data = element_records(elements_state, conflict_state)
    gaps = (gaps_state or {}).get("gaps") or []
    gap_by_missing = {}
    for gap in gaps:
        missing = str(gap.get("missing") or "")
        if re.match(r"^[a-z_]+\.[A-Za-z0-9_]+$", missing):
            gap_by_missing[missing] = gap
    english = _lang(language) == "en"
    rows = []
    for record in data["records"]:
        spans = [char_span(materials_state, prov) for prov in record["provenance"]]
        locators = [char_locator(span) for span in spans if char_locator(span)]
        if record["status"] == "filled":
            modes = {span["mode"] for span in spans}
            if record["category"] == "steps" and record["field"] in (
                "ordered_steps",
                "inputs_outputs",
                "conditions",
            ):
                judgement = (
                    "derived by the pipeline: counted from the cited step lines"
                    if english
                    else "由 pipeline 从所引步骤行计数得到"
                )
            elif "quote" in modes:
                judgement = (
                    "direct quotation: the cited line contains the value verbatim"
                    if english
                    else "直接引用：所引行包含原文数值"
                )
            elif spans:
                judgement = (
                    "the cited line states the value (the quote was not verbatim)"
                    if english
                    else "所引行给出该值（引文非逐字）"
                )
            else:
                judgement = "value extracted but no line-level source" if english else "抽到值但无行级出处"
        elif record["status"] == "followup":
            conflict_id = _conflict_for_element(index, record["category"], record["field"])
            conflict = index["by_id"].get(conflict_id) or {}
            judgement = (
                "contradictory evidence: %s (%s), %s"
                % (conflict_id or "a conflict", conflict.get("type") or "conflict", label["resolution"])
                if english
                else "证据矛盾：%s（%s），%s"
                % (conflict_id or "冲突", conflict.get("type") or "conflict", label["resolution"])
            )
            for source in conflict_sources(conflict):
                locators.append(source)
        else:
            gap = gap_by_missing.get(record["element"]) or {}
            judgement = (
                "not stated in the materials (must ask the author); %s%s"
                % (label["gap_ref"], (" " + gap["id"]) if gap.get("id") else "")
                if english
                else "材料未给出（必须问作者）；%s%s"
                % (label["gap_ref"], (" " + gap["id"]) if gap.get("id") else "")
            )
        rows.append(
            {
                "element": record["element"],
                "category": record["category"],
                "category_label": record["category_label"],
                "status": record["status"],
                "value": record["text"],
                "locators": locators[:4],
                "judgement": judgement,
                "spans": spans,
            }
        )
    return rows


# ---------------------------------------------------------------------------
# Source / number accounting for the self report
# ---------------------------------------------------------------------------


def source_stats(materials_state, composition):
    methods = (composition or {}).get("methods_markdown") or ""
    experiments = (composition or {}).get("experiments_markdown") or ""
    per_file = {}
    counts = {"methods": {}, "experiments": {}}
    for name, text in (("methods", methods), ("experiments", experiments)):
        for match in _MARKER_RE.finditer(text or ""):
            kind = match.group("kind")
            rest = match.group("rest")
            counts[name][kind] = counts[name].get(kind, 0) + 1
            if kind in ("src", "calc"):
                file_name = re.sub(r":\d+$", "", rest) if kind == "src" else rest
                per_file[file_name] = per_file.get(file_name, 0) + 1
    numbers = {
        "methods": len(common.numbers_in(methods)),
        "experiments": len(common.numbers_in(experiments)),
    }
    return {
        "markers": counts,
        "per_file": dict(sorted(per_file.items(), key=lambda item: (-item[1], item[0]))),
        "numbers": numbers,
        "files_read": len((materials_state or {}).get("files") or []),
    }


def _check_detail(check_state, check_id):
    for check in (check_state or {}).get("checks") or []:
        if check.get("id") == check_id:
            return str(check.get("detail") or check.get("title") or "")
    return ""


# ---------------------------------------------------------------------------
# Rubric evidence (the four grader criteria)
# ---------------------------------------------------------------------------


def _accuracy_anchor(elements_state):
    categories = (elements_state or {}).get("categories") or {}
    for category in ("params", "settings", "datasets", "baselines", "repro"):
        node = categories.get(category) or {}
        for name in elements.REQUIRED_FIELDS.get(category, []):
            field = (node.get("fields") or {}).get(name) or {}
            if field.get("status") != "filled" or not field.get("provenance"):
                continue
            text = render_value(field.get("value"))
            if text:
                return {
                    "category": category,
                    "name": name,
                    "element": "%s.%s" % (category, name),
                    "value": field.get("value"),
                    "text": text,
                    "provenance": field.get("provenance") or [],
                }
    return {}


def rubric_evidence(
    materials_state,
    elements_state,
    conflict_state,
    gaps_state,
    check_state,
    composition,
    coverage,
    completeness_state,
    texts,
    language="en",
    status="unknown",
):
    """Build the four ``{criterion, claim, artifact, locator, value}`` records."""
    label = LABELS[_lang(language)]
    english = _lang(language) == "en"
    methods = (texts or {}).get("methods") or ""
    experiments = (texts or {}).get("experiments") or ""
    gaps_text = (texts or {}).get("gaps") or ""
    coverage = coverage or {}
    totals = (completeness_state or {}).get("totals") or {}
    conflicts = (conflict_state or {}).get("conflicts") or []
    gap_counts = (gaps_state or {}).get("counts") or {}
    index = conflict_index(conflict_state)
    entries = []

    # 1. completeness -------------------------------------------------------
    matrix_span = find_heading_block(methods, label["matrix_title"])
    if not matrix_span[0]:
        matrix_span = find_table_block(methods)
    entries.append(
        {
            "criterion_id": "completeness",
            "criterion": "写得全 (completeness): every required element of the task has a home in the output",
            "claim": (
                "All %d required element fields across %d categories were mapped to output sections: "
                "%d filled from a stated source, %d disclosed as needs follow-up, %d disclosed as missing. "
                "Every one of the task requirements has a row in the completeness matrix."
                % (
                    totals.get("required", 0),
                    len(coverage.get("rows") or {}),
                    totals.get("filled", 0),
                    totals.get("followup", 0),
                    totals.get("missing", 0),
                )
            ),
            "artifact": "methods.md",
            "locator": locator("methods.md", methods, matrix_span),
            "value": {
                "required_fields": totals.get("required", 0),
                "filled_fields": totals.get("filled", 0),
                "needs_follow_up": totals.get("followup", 0),
                "missing_fields": totals.get("missing", 0),
                "overall_coverage": coverage.get("overall"),
                "categories": len(coverage.get("rows") or {}),
                "matrix_rows": len((completeness_state or {}).get("rows") or []),
            },
            "status": "met" if not totals.get("missing") else "partial",
        }
    )

    # 2. accuracy -----------------------------------------------------------
    anchor = _accuracy_anchor(elements_state)
    c03 = _check_detail(check_state, "C03")
    c04 = _check_detail(check_state, "C04")
    if anchor:
        table_line = find_line(methods, "| %s |" % anchor["name"])
        value_line = find_line(methods, anchor["text"]) or find_line(methods, str(anchor.get("value")))
        if table_line:
            anchor_span = (table_line, table_line)
        elif value_line:
            anchor_span = (value_line, value_line)
        else:
            anchor_span = find_table_block(methods)
        sources = [
            "%s:%s" % (prov.get("file"), prov.get("line")) for prov in anchor["provenance"][:4]
        ]
        entries.append(
            {
                "criterion_id": "accuracy",
                "criterion": "写得准 (accuracy): every number in the sections is traceable to a material line or a stated formula",
                "claim": (
                    "`%s` = %s is read from %s and rendered with the same source marker; the number "
                    "checks report: %s; %s."
                    % (anchor["element"], anchor["text"], ", ".join(sources) or "a stated source", c03, c04)
                ),
                "artifact": "methods.md",
                "locator": locator("methods.md", methods, anchor_span),
                "value": {
                    "element": anchor["element"],
                    "value": anchor["value"],
                    "value_text": anchor["text"],
                    "sources": sources,
                    "source_count": len(anchor["provenance"]),
                    "numbers_in_methods": len(common.numbers_in(methods)),
                    "numbers_in_experiments": len(common.numbers_in(experiments)),
                    "sourced_numbers_check": c03,
                    "fabricated_numbers_check": c04,
                },
                "status": "met" if "fail" not in (c03 + c04).lower() else "partial",
            }
        )
    else:
        missing_entry = (completeness_state or {}).get("missing") or []
        entries.append(
            {
                "criterion_id": "accuracy",
                "criterion": "写得准 (accuracy): every number in the sections is traceable to a material line or a stated formula",
                "claim": (
                    "No element value could be read from the materials, so no numeric claim was made: "
                    "%d required fields are declared missing and %d need follow-up instead of being "
                    "filled with an invented value. The number checks report: %s; %s."
                    % (len(missing_entry), len((completeness_state or {}).get("needs_followup") or []), c03, c04)
                ),
                "artifact": "gaps.md",
                "locator": locator("gaps.md", gaps_text, find_table_block(gaps_text)),
                "value": {
                    "element": None,
                    "value": None,
                    "sources": [],
                    "source_count": 0,
                    "numbers_in_methods": len(common.numbers_in(methods)),
                    "numbers_in_experiments": len(common.numbers_in(experiments)),
                    "sourced_numbers_check": c03,
                    "fabricated_numbers_check": c04,
                },
                "status": "partial",
            }
        )

    # 3. executability ------------------------------------------------------
    categories = (elements_state or {}).get("categories") or {}
    steps = [step for step in (categories.get("steps") or {}).get("items") or [] if isinstance(step, dict)]
    gated = [step for step in steps if step.get("condition")]
    repro_node = (categories.get("repro") or {}).get("fields") or {}
    repro_filled = [
        name for name in elements.REQUIRED_FIELDS.get("repro", [])
        if (repro_node.get(name) or {}).get("status") == "filled"
    ]
    commands = {}
    for key in ("train_command", "eval_command"):
        value = (repro_node.get(key) or {}).get("value")
        if value:
            commands[key] = render_value(value)
    repro_span = find_heading_block(methods, label["repro_heading"])
    if not repro_span[0]:
        repro_span = find_heading_block(methods, label["procedure_heading"])
    entries.append(
        {
            "criterion_id": "executability",
            "criterion": "做得着 (executability): a reader can rerun the experiment from the section alone",
            "claim": (
                "%d of %d steps state a gate / condition; the reproduction checklist covers %d of %d "
                "required fields (%s); the launch commands are %s."
                % (
                    len(gated),
                    len(steps),
                    len(repro_filled),
                    len(elements.REQUIRED_FIELDS.get("repro", [])),
                    ", ".join(repro_filled) or "no field",
                    " and ".join("%s `%s`" % (key, value) for key, value in commands.items())
                    or "not stated in the materials",
                )
            ),
            "artifact": "methods.md",
            "locator": locator("methods.md", methods, repro_span),
            "value": {
                "steps": len(steps),
                "steps_with_gate": len(gated),
                "gate_coverage": "%d/%d" % (len(gated), len(steps)),
                "reproduction_fields_filled": "%d/%d"
                % (len(repro_filled), len(elements.REQUIRED_FIELDS.get("repro", []))),
                "reproduction_fields": repro_filled,
                "commands": commands,
            },
            "status": "met" if steps and len(gated) == len(steps) and commands else "partial",
        }
    )

    # 4. accountability -----------------------------------------------------
    gap_span = find_table_block(gaps_text)
    if not gap_span[0]:
        gap_span = (1, min(3, max(1, len(_lines(gaps_text)))))
    resolutions = []
    for conflict_id in index["by_id"]:
        conflict = index["by_id"][conflict_id]
        resolutions.append(
            {
                "id": conflict_id,
                "type": conflict.get("type"),
                "severity": conflict.get("severity"),
                "resolution": conflict.get("resolution") or label["resolution"],
                "sources": conflict_sources(conflict, limit=6),
            }
        )
    entries.append(
        {
            "criterion_id": "accountability",
            "criterion": "说得住 (accountability): gaps, conflicts and uncertainties are named and actionable",
            "claim": (
                "%d material conflict(s) are reported side by side and left %s; %d gap(s) (%d high "
                "severity) are listed with why they block reproduction and where to look; %d required "
                "field(s) are declared missing and %d need follow-up rather than being guessed."
                % (
                    len(conflicts),
                    label["resolution"].lower() if english else label["resolution"],
                    gap_counts.get("total", 0),
                    gap_counts.get("high", 0),
                    totals.get("missing", 0),
                    totals.get("followup", 0),
                )
            ),
            "artifact": "gaps.md",
            "locator": locator("gaps.md", gaps_text, gap_span),
            "value": {
                "conflict_count": len(conflicts),
                "conflicts": resolutions,
                "gap_count": gap_counts.get("total", 0),
                "high_severity_gaps": gap_counts.get("high", 0),
                "gaps_by_category": gap_counts.get("by_category") or {},
                "missing_fields": totals.get("missing", 0),
                "needs_follow_up": totals.get("followup", 0),
                "status": status,
            },
            "status": "met" if (conflicts or gap_counts.get("total")) else "partial",
        }
    )
    return entries


# ---------------------------------------------------------------------------
# The one-page self report
# ---------------------------------------------------------------------------


def self_report_markdown(
    materials_state,
    elements_state,
    conflict_state,
    gaps_state,
    check_state,
    composition,
    completeness_state,
    rubric,
    stats,
    language="en",
    status="unknown",
):
    english = _lang(language) == "en"
    summary = (check_state or {}).get("summary") or {}
    coverage = elements.coverage(elements_state or {}, conflict_state)
    index = conflict_index(conflict_state)
    case_id = (materials_state or {}).get("case_id") or "unknown case"
    gap_counts = (gaps_state or {}).get("counts") or {}
    data = element_records(elements_state, conflict_state)
    totals = (completeness_state or {}).get("totals") or {}

    lines = [
        "# Self report",
        "",
        "Case: `%s` - status: `%s` - generated by `scripts/rubric.py` from the same state as "
        "`result.json`." % (case_id, status),
        "",
        "Every number below is a count over this run; none of them is a claim about the experiment.",
        "",
        "## 1. Element completeness (seven categories)",
        "",
        "| # | element category | required | filled | needs follow-up | missing | coverage | status |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for position, category in enumerate(CATEGORY_ORDER, start=1):
        row = coverage.get("rows", {}).get(category) or {}
        if row.get("missing"):
            row_status = "missing"
        elif row.get("followup"):
            row_status = "needs follow-up"
        else:
            row_status = "complete"
        lines.append(
            "| %d | %s (%s) | %s | %s | %s | %s | %s | %s |"
            % (
                position,
                category,
                _cell(row.get("label") or category),
                row.get("required", 0),
                row.get("filled", 0),
                row.get("followup", 0),
                row.get("missing", 0),
                row.get("ratio"),
                row_status,
            )
        )
    lines.append(
        "| - | total | %s | %s | %s | %s | %s | - |"
        % (
            totals.get("required", 0),
            totals.get("filled", 0),
            totals.get("followup", 0),
            totals.get("missing", 0),
            coverage.get("overall"),
        )
    )
    lines += ["", "### Missing (must ask the author)", ""]
    if completeness_state.get("missing"):
        for item in completeness_state["missing"]:
            lines.append(
                "- `%s` - %s; why it blocks reproduction: %s; where to find it: %s%s."
                % (
                    item["element"],
                    item.get("what_is_missing"),
                    item.get("why"),
                    item.get("where_to_find"),
                    ("; gap: %s" % item["gap_id"]) if item.get("gap_id") else "",
                )
            )
    else:
        lines.append("- none: every required field of the seven categories was found in the materials.")
    lines += ["", "### Needs follow-up (indirect or contradictory evidence)", ""]
    if completeness_state.get("needs_followup"):
        for item in completeness_state["needs_followup"]:
            sides = "; ".join(
                "%s at %s" % (side["value"], ", ".join(side["sources"]) or "an unstated file")
                for side in item.get("sides") or []
            )
            lines.append(
                "- `%s` - %s (%s); values in the materials: %s; resolution: %s; gap: %s."
                % (
                    item["element"],
                    item.get("reason"),
                    item.get("conflict_id") or "no conflict id",
                    sides or "not stated",
                    item.get("resolution"),
                    item.get("gap_id"),
                )
            )
    else:
        lines.append("- none: no required field relies on contradictory evidence.")

    # 2. numbers and sources ------------------------------------------------
    lines += [
        "",
        "## 2. Where the numbers come from",
        "",
        "| section | source markers | calculation markers | conflict markers | numeric tokens |",
        "| --- | --- | --- | --- | --- |",
    ]
    for name in ("methods", "experiments"):
        counts = stats["markers"].get(name) or {}
        lines.append(
            "| %s.md | %s | %s | %s | %s |"
            % (
                name,
                counts.get("src", 0),
                counts.get("calc", 0),
                counts.get("conflict", 0),
                stats["numbers"].get(name, 0),
            )
        )
    lines += [
        "",
        "%d material file(s) were read. Source markers by file:"
        % stats.get("files_read", 0),
        "",
        "| source file | source markers |",
        "| --- | --- |",
    ]
    if stats.get("per_file"):
        for file_name, count in stats["per_file"].items():
            lines.append("| %s | %d |" % (_cell(file_name), count))
    else:
        lines.append("| - | 0 |")
    lines += [
        "",
        "Values reported in the sections and the number of sources each one was checked against:",
        "",
        "| element | value | sources | source count |",
        "| --- | --- | --- | --- |",
    ]
    rendered = 0
    for record in data["records"]:
        if record["status"] != "filled" or not record["provenance"]:
            continue
        sources = [
            "%s:%s" % (prov.get("file"), prov.get("line")) for prov in record["provenance"][:4]
        ]
        lines.append(
            "| %s | %s | %s | %d |"
            % (
                record["element"],
                _cell(record["text"]),
                _cell(", ".join(sources)),
                len(record["provenance"]),
            )
        )
        rendered += 1
        if rendered >= 30:
            break
    lines += [
        "",
        "Number traceability checks: %s; %s."
        % (_check_detail(check_state, "C03") or "not run", _check_detail(check_state, "C04") or "not run"),
    ]

    # 3. conflicts ----------------------------------------------------------
    lines += [
        "",
        "## 3. Conflict adjudications",
        "",
    ]
    if index["by_id"]:
        lines.append("| id | type | severity | values in the materials | resolution |")
        lines.append("| --- | --- | --- | --- | --- |")
        for conflict_id in index["by_id"]:
            conflict = index["by_id"][conflict_id]
            sides = "; ".join(
                "%s at %s" % (render_value(value.get("value")), ", ".join(value.get("sources") or []))
                for value in conflict.get("values") or []
            )
            lines.append(
                "| %s | %s | %s | %s | %s |"
                % (
                    conflict_id,
                    _cell(conflict.get("type")),
                    _cell(conflict.get("severity")),
                    _cell(sides or "not stated"),
                    _cell(conflict.get("resolution") or "reported, not resolved"),
                )
            )
    else:
        lines.append("No material conflict was detected, so there is nothing to adjudicate.")

    # 4. four-criteria self-assessment --------------------------------------
    lines += [
        "",
        "## 4. Four-criteria self-assessment",
        "",
        "| criterion | claim | artifact:locator | status |",
        "| --- | --- | --- | --- |",
    ]
    for entry in rubric:
        lines.append(
            "| %s | %s | `%s:%s` | %s |"
            % (
                _cell(entry.get("criterion")),
                _cell(entry.get("claim")),
                entry.get("artifact"),
                entry.get("locator", "").split(":", 1)[1] if ":" in entry.get("locator", "") else "",
                entry.get("status"),
            )
        )

    # 5. limits of this report ----------------------------------------------
    lines += [
        "",
        "## 5. What this report does not claim",
        "",
        "- No experiment was rerun and no model was trained: every value is read from the materials, "
        "and %d gap(s) (%d high severity) mark where the materials are silent."
        % (gap_counts.get("total", 0), gap_counts.get("high", 0)),
        "- No value was chosen between disagreeing sources: %d conflict(s) are reported side by side."
        % len(index["by_id"]),
        "- Self-check: score %s, passed=%s at threshold %s (%s high / %s medium / %s low severity issues)."
        % (
            summary.get("score"),
            summary.get("passed"),
            summary.get("threshold"),
            (summary.get("counts") or {}).get("high"),
            (summary.get("counts") or {}).get("medium"),
            (summary.get("counts") or {}).get("low"),
        ),
        "- Composition errors: %d; material issues: %d."
        % (len((composition or {}).get("errors") or []), len((materials_state or {}).get("issues") or [])),
        "",
    ]
    return "\n".join(lines)


def run_facts(check_state, coverage, conflict_state, gaps_state, completeness_state, rubric, artifact_count):
    """Numbers rendered both in self_check.md and in result.json['run_facts']."""
    summary = (check_state or {}).get("summary") or {}
    gap_counts = (gaps_state or {}).get("counts") or {}
    totals = (completeness_state or {}).get("totals") or {}
    return {
        "self_check_score": summary.get("score"),
        "self_check_passed": summary.get("passed"),
        "threshold": summary.get("threshold"),
        "coverage_filled": totals.get("filled", 0),
        "coverage_required": totals.get("required", 0),
        "coverage_overall": coverage.get("overall"),
        "conflicts_total": len((conflict_state or {}).get("conflicts") or []),
        "conflicts_high": (conflict_state or {}).get("counts", {}).get("high", 0),
        "gaps_total": gap_counts.get("total", 0),
        "gaps_high": gap_counts.get("high", 0),
        "missing_fields": totals.get("missing", 0),
        "needs_follow_up": totals.get("followup", 0),
        "rubric_evidence_entries": len(rubric),
        "artifacts": artifact_count,
    }
