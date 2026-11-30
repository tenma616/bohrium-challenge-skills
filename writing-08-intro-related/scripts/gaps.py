"""Turn the comparison matrix into research gaps that are *derived*, not asserted.

A gap is only emitted when the library itself shows it: an axis nothing in a group
reports, a limitation that recurs across independent works, two works that disagree
on the same axis, or a library that simply stops at some year.  Every gap keeps the
quotes it came from, so a reviewer can re-derive it.
"""
from __future__ import annotations

import re

from materials import abstract_sentences, is_limitation
from matrix import DIMENSIONS, empty_cells

AXIS_PHRASE = dict(DIMENSIONS)

TOPICS = [
    ("receiver-class", r"low-cost|single-frequency|receiver model|handheld receiver"),
    ("cost", r"\b(cost|expensive|budget|hardware cost|affordab)\b"),
    ("real-time", r"\b(real-time|latency|throughput|online)\b"),
    ("coverage", r"\b(coverage|occlusion|shadow|urban canyon|multipath)\b"),
    ("generalisation", r"\b(generalisation|generalization|transfer|domain shift|"
                       r"different cities|unseen)\b"),
    ("scale", r"\b(scale|scalab|large-scale|long sequences?)\b"),
    ("supervision", r"\b(supervis|label|annotation|ground truth)\b"),
    ("robustness", r"\b(robust|noise|outlier|adverse)\b"),
]
TOPIC_RE = [(name, re.compile(pattern, re.I)) for name, pattern in TOPICS]

POSITIVE_RE = re.compile(r"\b(improve|reduc|outperform|higher accuracy|better|lower error)\b", re.I)
NEGATIVE_RE = re.compile(r"\b(degrad|worse|fail|increase[sd]?\s+(?:the\s+)?error|"
                         r"does not improve|no improvement)\b", re.I)


def topic_of(text):
    for name, pattern in TOPIC_RE:
        if pattern.search(text or ""):
            return name
    return "other"


def _quote(text, limit=180):
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= limit else text[: limit - 1].rsplit(" ", 1)[0] + "…"


def _work_evidence(works, rid):
    work = works[rid]
    return {"rid": rid, "label": work["label"], "title": work["title"], "where": "library record"}


SKIP_GROUPS = {"review", "theory", "other"}


def from_empty_cells(matrix, records_by_rid, max_gaps=3):
    """Only groups with something to compare, and only axes that are worth reporting."""
    gaps = []
    informative = {axis for axis, counts in (matrix.get("coverage") or {}).items()
                   if sum(1 for value in counts.values() if value) >= 2}
    cells = [cell for cell in empty_cells(matrix)
             if cell["group"] not in SKIP_GROUPS
             and cell["axis"] in informative
             and len(next((g["works"] for g in matrix["groups"]
                           if g["group"] == cell["group"]), [])) >= 2]
    seen_groups = set()
    cells = [cell for cell in cells if not (cell["group"] in seen_groups or seen_groups.add(cell["group"]))]
    for cell in cells[:max_gaps]:
        group = next((item for item in matrix["groups"] if item["group"] == cell["group"]), None)
        if not group:
            continue
        members = [rid for rid in group["works"]]
        if not members:
            continue
        evidence = []
        for rid in members:
            record = records_by_rid.get(rid, {})
            evidence.append({**_work_evidence(matrix["works"], rid),
                             "quote": _quote(record.get("abstract") or record.get("title") or "")})
        gaps.append({
            "gap_id": "", "kind": "unreported_axis", "axis": cell["axis"], "group": cell["group"],
            "statement": (f"None of the {len(members)} {group['label']} work(s) in this library "
                          f"report the {AXIS_PHRASE[cell['axis']]}, so no comparison across that "
                          f"axis is possible from the cited material."),
            "evidence": evidence,
            "derivation": f"coverage[{cell['axis']}][{cell['group']}] == 0",
        })
    return gaps


def from_limitations(matrix, records_by_rid, min_works=2):
    buckets = {}
    for rid, work in matrix["works"].items():
        record = records_by_rid.get(rid, {})
        for sentence in abstract_sentences(record):
            if not is_limitation(sentence):
                continue
            topic = topic_of(sentence)
            buckets.setdefault(topic, []).append((rid, sentence))
    gaps = []
    for topic, items in sorted(buckets.items()):
        if len({rid for rid, _ in items}) < min_works or topic == "other":
            continue
        rids = sorted({rid for rid, _ in items})
        evidence = [{**_work_evidence(matrix["works"], rid), "quote": _quote(sentence)}
                    for rid, sentence in items[:4]]
        labels = ", ".join(matrix["works"][rid]["label"] for rid in rids[:4])
        gaps.append({
            "gap_id": "", "kind": "recurring_limitation", "axis": topic, "group": "",
            "statement": (f"{len(rids)} cited works ({labels}) report the same "
                          f"{topic} limitation, which none of them removes within its own scope."),
            "evidence": evidence,
            "derivation": f"limitation topic '{topic}' appears in {len(rids)} independent records",
        })
    return gaps


def from_conflicts(matrix, records_by_rid):
    gaps = []
    for group in matrix["groups"]:
        positives, negatives = [], []
        for rid in group["works"]:
            record = records_by_rid.get(rid, {})
            text = record.get("abstract") or ""
            if POSITIVE_RE.search(text):
                positives.append(rid)
            if NEGATIVE_RE.search(text):
                negatives.append(rid)
        if positives and negatives:
            pos, neg = positives[0], negatives[0]
            gaps.append({
                "gap_id": "", "kind": "conflicting_result", "axis": "metric", "group": group["group"],
                "statement": (f"Within {group['label']}, {matrix['works'][pos]['label']} and "
                              f"{matrix['works'][neg]['label']} report opposite directions of effect, "
                              f"and the library offers no reconciliation."),
                "evidence": [
                    {**_work_evidence(matrix["works"], pos),
                     "quote": _quote(records_by_rid[pos].get("abstract") or "")},
                    {**_work_evidence(matrix["works"], neg),
                     "quote": _quote(records_by_rid[neg].get("abstract") or "")},
                ],
                "derivation": "polarity: one record reports improvement, another reports degradation",
            })
    return gaps


def from_recency(matrix, records_by_rid, paper_year=None, slack=1):
    years = [work["year"] for work in matrix["works"].values() if work.get("year")]
    if not years:
        return []
    newest = max(years)
    reference = paper_year or newest
    if reference - newest <= slack:
        return []
    evidence = [{**_work_evidence(matrix["works"], rid),
                 "quote": _quote(records_by_rid[rid].get("title") or "")}
                for rid, work in matrix["works"].items() if work.get("year") == newest]
    return [{
        "gap_id": "", "kind": "recency_gap", "axis": "year", "group": "",
        "statement": (f"The most recent work in the cited library is from {newest}, "
                      f"so progress after {newest} is not represented by the citations available."),
        "evidence": evidence,
        "derivation": f"max(year) == {newest} < {reference} - {slack}",
    }]


def build(matrix, records, paper=None):
    records_by_rid = {record["rid"]: record for record in records}
    gaps = []
    gaps += from_empty_cells(matrix, records_by_rid)
    gaps += from_limitations(matrix, records_by_rid)
    gaps += from_conflicts(matrix, records_by_rid)
    gaps += from_recency(matrix, records_by_rid, (paper or {}).get("year"))
    gaps = gaps[:6]
    for index, gap in enumerate(gaps, start=1):
        gap["gap_id"] = f"g{index:02d}"
    return gaps


def cited_rids(gaps):
    rids = []
    for gap in gaps:
        for item in gap["evidence"]:
            if item["rid"] not in rids:
                rids.append(item["rid"])
    return rids


def summarise(gaps):
    kinds = {}
    for gap in gaps:
        kinds[gap["kind"]] = kinds.get(gap["kind"], 0) + 1
    return {"gaps": len(gaps), "by_kind": kinds,
            "cited_works": len(cited_rids(gaps))}
