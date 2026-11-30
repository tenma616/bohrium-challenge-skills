"""Compose the four-part introduction: background, related work, gap, contributions.

Every sentence that makes a claim about *someone else's* work carries a numeric
citation that is allocated on first use.  Sentences about the present paper carry an
evidence pointer (figure / table / results item) instead, or are marked as author
judgment.  The composer never adds a fact that is not in the input material.
"""
from __future__ import annotations

import re

import styles
from materials import record_label
from matrix import DIMENSIONS

FILLER = "近年来受到广泛关注"


class Citations:
    def __init__(self, records):
        self.records = {record["rid"]: record for record in records}
        self.order = []

    def number(self, rid):
        if rid not in self.order:
            self.order.append(rid)
        return self.order.index(rid) + 1

    def mark(self, rids):
        numbers = sorted({self.number(rid) for rid in rids if rid in self.records})
        if not numbers:
            return ""
        if len(numbers) == 1:
            return f"[{numbers[0]}]"
        return "[" + ",".join(str(number) for number in numbers) + "]"

    def reference_list(self, style="gbt7714"):
        lines = []
        for index, rid in enumerate(self.order, start=1):
            record = self.records[rid]
            rendered = (styles.gbt_reference(record, index) if style == "gbt7714"
                        else styles.apa_reference(record))
            lines.append(rendered)
        return "\n".join(lines)


def _work_label(matrix, rid):
    return matrix["works"][rid]["label"]


def _axis_values(matrix, rids, axis):
    return {rid: matrix["works"][rid]["dimensions"].get(axis) for rid in rids}


def _background(matrix, records_by_rid, citations, paper):
    groups = matrix["groups"]
    paragraphs = []
    records = list(records_by_rid.values())
    settings = set()
    for record in records:
        for match in re.finditer(r"\b(low-cost|urban|rural|indoor|outdoor|real-time|embedded|"
                                 r"single-frequency|multi-constellation)\b", (record.get("abstract") or ""), re.I):
            settings.add(match.group(1).lower())
    problem_works = [work["rid"] for group in groups for work in
                     (matrix["works"][rid] for rid in group["works"])
                     if work["dimensions"].get("problem")]
    if not problem_works:
        problem_works = [rid for group in groups for rid in group["works"]][:3]
    abstract = (paper.get("abstract") or "").strip()
    first_sentence = abstract.split(". ")[0].strip() if abstract else ""
    if first_sentence and not first_sentence.endswith("."):
        first_sentence += "."
    topic = first_sentence or (paper.get("title") or "the problem addressed here").strip()
    lead = (f"{topic} Work on this problem reports results under "
            f"{', '.join(sorted(settings)) if settings else 'several settings'} "
            f"{citations.mark(problem_works[:3])}.")
    paragraphs.append(lead)
    metric_rows = []
    for axis in ("data", "metric"):
        values = _axis_values(matrix, problem_works, axis)
        for rid, value in values.items():
            if value:
                metric_rows.append((rid, axis, value))
    if metric_rows:
        pieces = [f"{_work_label(matrix, rid)} reports {value} {citations.mark([rid])}"
                  for rid, _axis, value in metric_rows[:4]
                  if value and 4 <= len(value) <= 42]
        paragraphs.append("Reported settings differ: " + "; ".join(pieces) + ".")
    labels = [group["label"] for group in groups]
    if len(labels) <= 4:
        group_sentence = "the groups are " + ", ".join(labels[:-1]) + " and " + labels[-1]
    else:
        group_sentence = (", ".join(labels[:3]) + f" and {len(labels) - 3} more (listed in section 2)")
    paragraphs.append(
        f"The cited material falls into {len(groups)} approach groups: {group_sentence}. "
        f"Section 2 compares them on the same axes rather than one work at a time."
    )
    return paragraphs


def _related(matrix, records_by_rid, citations):
    """Compare inside each group on the axis where the group actually differs.

    Every sentence that compares two works is also recorded as a decision: the
    sentence, *why* it was written, and machine-readable evidence (which works, which
    dimension, which empty cell).  The draft text and the decision log are built from
    the same loop so they cannot drift apart.
    """
    blocks, rows, decisions = [], [], []
    priority = ["method", "data", "metric", "problem"]
    informative = {axis for axis, counts in matrix["coverage"].items()
                   if sum(1 for value in counts.values() if value) >= 2}
    for group in matrix["groups"]:
        rids = group["works"]
        lines = [f"### {group['label']} ({len(rids)} work{'s' if len(rids) != 1 else ''})"]
        axis = None
        if len(rids) >= 2:
            for candidate in priority:
                if candidate not in informative:
                    continue
                values = [matrix["works"][rid]["dimensions"].get(candidate) for rid in rids]
                filled = [value for value in values if value]
                if len(filled) >= 2 and len(set(filled)) >= 2:
                    axis = candidate
                    break
        if axis and len(rids) >= 2:
            pairs = []
            for left, right in zip(rids, rids[1:]):
                left_value = matrix["works"][left]["dimensions"].get(axis) or ""
                right_value = matrix["works"][right]["dimensions"].get(axis) or ""
                if not left_value or not right_value:
                    continue
                if left_value == right_value:
                    sentence = f"{_work_label(matrix, left)} and " \
                               f"{_work_label(matrix, right)} both use {left_value}"
                    why = (f"{_work_label(matrix, left)} and {_work_label(matrix, right)} are both "
                           f"in the {group['label']} group and both report the same "
                           f"{dict(DIMENSIONS)[axis]} ({left_value!r}), so this axis does not "
                           f"separate them")
                else:
                    sentence = f"{_work_label(matrix, left)} uses {left_value} " \
                               f"whereas {_work_label(matrix, right)} uses {right_value}"
                    why = (f"both works are in the {group['label']} group and both report the "
                           f"{dict(DIMENSIONS)[axis]}, but with different values "
                           f"({left_value!r} vs {right_value!r}), so a one-axis comparison is "
                           f"possible")
                pairs.append(sentence)
                decisions.append({
                    "kind": "comparison", "group": group["group"],
                    "group_label": group["label"], "sentence": sentence, "why": why,
                    "evidence": {"works": [left, right], "dimension": axis,
                                 "values": [left_value, right_value], "empty_cell": None},
                })
            if pairs:
                lines.append("; ".join(pairs) + f" — one comparable difference on "
                             f"{dict(DIMENSIONS)[axis]} ({citations.mark(rids)}).")
            else:
                lines.append("The works in this group report the same values on every shared "
                             f"axis, so the library itself does not separate them ({citations.mark(rids)}).")
                decisions.append({
                    "kind": "no_axis", "group": group["group"],
                    "group_label": group["label"],
                    "sentence": "the works in this group report the same values on every shared axis",
                    "why": f"no priority axis has two filled, differing values across the "
                           f"{len(rids)} members of {group['label']}",
                    "evidence": {"works": list(rids), "dimension": axis,
                                 "values": None, "empty_cell": None},
                })
        elif len(rids) == 1:
            dims = matrix["works"][rids[0]]["dimensions"]
            what = dims.get("problem") or dims.get("data") or "this problem"
            sentence = (f"{_work_label(matrix, rids[0])} addresses {what} "
                        f"({citations.mark(rids)}), and the library holds no second work "
                        f"in this group to compare it with.")
            lines.append(sentence)
            decisions.append({
                "kind": "single_work", "group": group["group"],
                "group_label": group["label"], "sentence": sentence,
                "why": f"the {group['label']} group holds a single work, so no pair of works "
                       f"exists to compare on any axis",
                "evidence": {"works": list(rids), "dimension": None,
                             "values": None, "empty_cell": None},
            })
        else:
            sentence = ("The works in this group share an approach and the library reports no "
                        f"axis on which they differ ({citations.mark(rids)}).")
            lines.append(sentence)
            decisions.append({
                "kind": "no_axis", "group": group["group"],
                "group_label": group["label"], "sentence": sentence,
                "why": f"no priority axis is reported by two members of {group['label']} with "
                       f"differing values, so the group is described but not split",
                "evidence": {"works": list(rids), "dimension": None,
                             "values": None, "empty_cell": None},
            })
        open_axes = [axis_name for axis_name in priority
                     if axis_name in informative
                     and not any(matrix["works"][rid]["dimensions"].get(axis_name) for rid in rids)]
        if len(rids) >= 2 and open_axes:
            lines.append("What no work in this group reports: "
                         + ", ".join(dict(DIMENSIONS)[name] for name in open_axes)
                         + " — treated as a gap in section 3.")
            for axis_name in open_axes:
                decisions.append({
                    "kind": "unreported_axis", "group": group["group"],
                    "group_label": group["label"],
                    "sentence": f"no work in {group['label']} reports "
                                f"{dict(DIMENSIONS)[axis_name]}",
                    "why": f"coverage[{axis_name}][{group['group']}] == 0: none of the "
                           f"{len(rids)} works in this group reports the "
                           f"{dict(DIMENSIONS)[axis_name]}, so the cell is empty and becomes a "
                           f"gap candidate instead of a comparison",
                    "evidence": {"works": list(rids), "dimension": axis_name, "values": None,
                                 "empty_cell": {"group": group["group"], "axis": axis_name}},
                })
        blocks.append("\n\n".join(lines))
        for rid in rids:
            dims = matrix["works"][rid]["dimensions"]
            rows.append((_work_label(matrix, rid), matrix["works"][rid]["year"],
                         group["label"], dims.get("problem") or "—", dims.get("method") or "—",
                         dims.get("data") or "—", dims.get("metric") or "—"))
    table = ["| work | year | group | problem | method | data | metric |",
             "|---|---|---|---|---|---|---|"]
    for row in rows:
        table.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return blocks, "\n".join(table), decisions


def _gap_paragraphs(gaps, citations):
    paragraphs = []
    for gap in gaps:
        rids = [item["rid"] for item in gap["evidence"]]
        quote = (gap["evidence"][0].get("quote") or "").strip()
        suffix = f" (for example: “{quote}”)" if quote else ""
        paragraphs.append(f"{gap['statement']}{suffix} ({citations.mark(rids)})")
    return paragraphs


def _contribution_lines(contributions):
    lines = []
    for item in contributions:
        evidence = [entry["label"] for entry in item["evidence"]
                    if entry["kind"] in ("figure", "table", "results")]
        if item["status"] == "mapped":
            pointer = ", ".join(evidence) if evidence else "results"
            line = f"- {item['text']} — shown in {pointer}."
        elif item["status"] == "section_only":
            line = f"- {item['text']} — stated in the section, not yet shown in a figure or table."
        else:
            line = f"- Author judgment: {item['text']} — no figure, table or results item yet."
        if item["scope"]:
            line += f" Scope: {item['scope'][0]}"
        lines.append(line)
    return lines


def build(data, matrix, gaps, contributions, style="gbt7714"):
    paper = data["paper"] or {}
    records = data["records"]
    records_by_rid = {record["rid"]: record for record in records}
    citations = Citations(records)
    background = _background(matrix, records_by_rid, citations, paper)
    related_blocks, table, comparisons = _related(matrix, records_by_rid, citations)
    gap_paragraphs = _gap_paragraphs(gaps, citations)
    contribution_lines = _contribution_lines(contributions)

    title = paper.get("title") or "Untitled"
    parts = [f"# Introduction and related work — {title}", "",
             "## 1 Background", ""]
    parts += background
    parts += ["", "## 2 Related work", "",
              "The table is generated from the library records; a dash means the record "
              "does not report that dimension, not that the work did not do it.", "", table, ""]
    for block in related_blocks:
        parts += [block, ""]
    parts += ["", "## 3 Research gap", ""]
    parts += gap_paragraphs if gap_paragraphs else ["The cited material shows no derivable gap; "
                                                    "this is reported as a limitation of the draft."]
    parts += ["", "## 4 Contributions", ""]
    parts += contribution_lines if contribution_lines else ["No contribution statement could be "
                                                           "mapped to the material."]
    parts += ["", "## References", "", citations.reference_list(style) if citations.order else "(none cited)"]
    draft = "\n".join(parts) + "\n"

    cited = [{"rid": rid, "number": index + 1, "label": record_label(records_by_rid[rid]),
              "title": records_by_rid[rid].get("title"), "year": records_by_rid[rid].get("year")}
             for index, rid in enumerate(citations.order)]
    return {
        "draft_markdown": draft,
        "sections": {"background": background, "related_work": related_blocks,
                     "comparison_table": table, "gap": gap_paragraphs,
                     "contributions": contribution_lines},
        "comparisons": comparisons,
        "citations": cited,
        "reference_list": citations.reference_list(style),
        "cited_rids": list(citations.order),
        "uncited_rids": [rid for rid in records_by_rid if rid not in citations.order],
        "title": title,
    }
