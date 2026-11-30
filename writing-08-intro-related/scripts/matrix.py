"""Group the library by approach and put the groups on a common set of dimensions.

The point of the comparison matrix is that two works can be compared *on the same
axis* instead of being described one after another.  When a cell is empty that is
information, not a failure: an empty cell is what a research gap looks like.
"""
from __future__ import annotations

import re

from materials import abstract_sentences, record_label

# Ordered: the first group whose pattern hits wins, so put narrow before broad.
GROUPS = [
    ("review", "surveys and taxonomies",
     r"\b(review|survey|taxonomy|overview|meta-analysis)\b|综述|进展"),
    ("theory", "theory and bounds",
     r"\b(theory|theoretical|bound|proof|lemma|convergence analysis|error analysis)\b|理论|界"),
    ("data", "data and benchmarks",
     r"\b(dataset|benchmark|corpus|annotation|annotation scheme|leaderboard)\b|数据集|基准|标注"),
    ("system", "systems and deployment",
     r"\b(system|platform|prototype|hardware|field trial|deployment|real-time|embedded)\b|系统|部署|硬件"),
    ("learning", "learned models",
     r"\b(neural|deep learning|transformer|cnn|lstm|attention|self-supervised|"
     r"reinforcement learning|learned model|network)\b|神经网络|深度学习|学习模型"),
    ("model", "model-based methods",
     r"\b(model-based|kalman|particle filter|convex|optimisation|optimization|"
     r"physical model|simulation|least squares|regression)\b|建模|仿真|滤波|优化"),
]
GROUP_LABEL = {group: label for group, label, _pattern in GROUPS} | {"other": "other methods"}

DIMENSIONS = [
    ("problem", "problem setting"),
    ("method", "method route"),
    ("data", "data and evaluation setting"),
    ("metric", "reported metric"),
]

METHOD_WORDS = [
    "kalman filter", "particle filter", "convex optimisation", "convex optimization",
    "least squares", "transformer", "cnn", "lstm", "attention", "self-supervised",
    "reinforcement learning", "regression", "simulation", "model-based", "deep learning",
]
METRIC_WORDS = ["rmse", "mae", "accuracy", "f1", "auc", "latency", "error", "precision",
                "recall", "throughput", "drift", "bias"]
DATASET_RE = re.compile(
    r"\b(?:the\s+)?([A-Z][\w\-]{2,}(?:\s+[A-Z][\w\-]{2,})?)\s+(?:dataset|benchmark|corpus)\b")
SETTING_WORDS = ("open-field", "suburban", "urban", "indoor", "outdoor", "chamber",
                 "field trial", "fleet", "handheld", "low-cost", "embedded")
STOP_LEAD = {"the", "we", "our", "this", "these", "a", "an", "it", "they", "report", "reported"}
SETTING_RE = re.compile(
    r"\b(?:in|under|for)\s+((?:low-cost|urban|rural|indoor|outdoor|open-field|"
    r"high-latitude|real-time|embedded|multi-constellation|single-frequency)"
    r"(?:[\s\-](?:[a-z]{3,12})){0,2})", re.I)
PROBLEM_RE = re.compile(r"\b(?:the\s+)?(?:problem|task|challenge)\s+of\s+([\w\s\-]{4,60})", re.I)


def _blob(record):
    return " ".join([record.get("title") or "", record.get("abstract") or "",
                     record.get("note") or "", " ".join(record.get("keywords") or [])])


def _title_blob(record):
    """Grouping reads the title and the keywords, not the abstract: an abstract that
    mentions a dataset should not turn a learned model into a benchmark paper."""
    return " ".join([record.get("title") or "", " ".join(record.get("keywords") or [])])


def classify(record):
    if record.get("group"):
        return record["group"]
    for blob in (_title_blob(record).lower(), (record.get("abstract") or "").lower()):
        for group, _label, pattern in GROUPS:
            if re.search(pattern, blob):
                return group
    return "other"


def blob_lower(record):
    return _blob(record).lower()


def _clean(value):
    value = re.split(r"[.;:,]", value or "")[0]
    value = re.sub(r"\s+", " ", value).strip(" -")
    words = value.split()
    value = " ".join(words[:4])
    if len(value) < 4:
        return ""
    if words and words[0].lower() in STOP_LEAD:
        return ""
    if re.search(r"\b(we|our|this|these)\b", value, re.I):
        return ""
    return value


def _first(pattern, text, default=""):
    match = pattern.search(text or "")
    return match.group(1).strip() if match else default


def dimensions(record):
    blob = _blob(record)
    lower = blob.lower()
    methods = [word for word in METHOD_WORDS if word in lower]
    metrics = [word for word in METRIC_WORDS if re.search(rf"\b{word}\b", lower)]
    dataset = _clean(_first(DATASET_RE, blob))
    setting = _clean(_first(SETTING_RE, blob))
    problem = _clean(_first(PROBLEM_RE, blob))
    if not problem:
        found = [word for word in SETTING_WORDS if word in blob.lower()]
        problem = found[0] if found else ""
    data = dataset or setting
    if not data:
        found = [word for word in ("chamber", "field trial", "fleet", "chamber test")
                 if word in blob_lower(record)]
        data = found[0] if found else ""
    return {
        "problem": problem,
        "method": ", ".join(methods) or "",
        "data": data,
        "metric": ", ".join(metrics) or "",
    }


def build(records):
    works = {}
    for record in records:
        works[record["rid"]] = {
            "rid": record["rid"], "label": record_label(record),
            "title": record.get("title") or "", "year": record.get("year"),
            "group": classify(record), "dimensions": dimensions(record),
        }
    groups = {}
    for rid, work in works.items():
        groups.setdefault(work["group"], []).append(rid)
    ordered = []
    for group, _label, _pattern in GROUPS + [("other", "other methods", "")]:
        members = sorted(groups.get(group, []), key=lambda rid: (
            works[rid]["year"] or 0, works[rid]["label"]))
        if not members:
            continue
        ordered.append({
            "group": group, "label": GROUP_LABEL.get(group, group),
            "works": members,
            "years": sorted({works[rid]["year"] for rid in members if works[rid]["year"]}),
        })
    coverage = {}
    for axis, _label in DIMENSIONS:
        coverage[axis] = {item["group"]: sum(1 for rid in item["works"] if works[rid]["dimensions"].get(axis))
                          for item in ordered}
    issues = []
    for item in ordered:
        if len(item["works"]) == 1 and item["group"] not in ("review", "other"):
            issues.append({"kind": "single_work_group", "group": item["group"],
                           "detail": "a group with one work cannot be compared on any axis",
                           "severity": "low"})
    return {"works": works, "groups": ordered, "coverage": coverage, "issues": issues}


def empty_cells(matrix):
    """Group/axis pairs nothing in that group covers."""
    cells = []
    for axis, _label in DIMENSIONS:
        for group, count in (matrix.get("coverage") or {}).get(axis, {}).items():
            if count == 0:
                cells.append({"axis": axis, "group": group})
    return cells


def compare_sentence(work_a, work_b, axis):
    """One sentence that compares two works on one axis.  Values are quoted, never invented."""
    left = work_a["dimensions"].get(axis) or "not reported"
    right = work_b["dimensions"].get(axis) or "not reported"
    axis_phrase = dict(DIMENSIONS).get(axis, axis)
    return (f"{work_a['label']} and {work_b['label']} differ on {axis_phrase}: "
            f"the former uses {left}, the latter {right}.")


def summarise(matrix):
    return {
        "works": len(matrix["works"]),
        "groups": len(matrix["groups"]),
        "group_labels": [item["label"] for item in matrix["groups"]],
        "covered_axes": sum(1 for axis in matrix["coverage"]
                            if any(matrix["coverage"][axis].values())),
        "empty_cells": empty_cells(matrix),
        "issues": matrix["issues"],
    }
