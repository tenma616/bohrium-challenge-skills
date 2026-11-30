"""check.py - score the composition against the four review criteria.

The score formula (also documented in ``docs/03-contract.md``) is::

    score = 1 - penalty / (3 * number_of_checks)

where each failed check contributes its severity weight (high=3, medium=1,
low=0.4). A composition passes only when ``score >= threshold`` **and** no
high-severity issue remains, so a handful of cosmetic warnings can never buy
back a missing split or an uncited number.

Every check is deterministic: the same materials always produce the same
score, which is what makes the A/B benchmark reproducible.
"""

from __future__ import annotations

import re

import common
import compose
import elements
import materials

SEVERITY_WEIGHT = {"high": 3.0, "medium": 1.0, "low": 0.4}

# Numbers that are structural rather than claims: file:line references, step
# numbers, conflict ids and version strings. Masked before the traceability
# scan so "draft.md:7" does not count as an unsourced number.
STRUCTURAL_PATTERNS = (
    re.compile(r"\b[\w.\-]+\.(?:md|markdown|yaml|yml|json|jsonl|log|csv|tsv|py|txt|tex):\d+\b"),
    re.compile(r"\bStep \d+\b"),
    re.compile(r"\bC\d+\b"),
    re.compile(r"\bv\d+(?:\.\d+)+\b"),
    re.compile(r"\b\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}:\d{2}Z?)?\b"),
)
MARKER_RE = re.compile(r"\^\[(?:src|conflict|calc):[^\]]*\]")
CALC_RE = re.compile(r"\^\[calc:([^\]]*)\]")

OVERCLAIM_PATTERNS = (
    (r"\bproves?\b", "claims a proof"),
    (r"\bdemonstrat(?:e|es|ed|ing) that\b", "claims demonstration"),
    (r"\bcauses?\b", "states causation"),
    (r"\bcaus(?:al|ally) (?:effect|impact|link|relationship)\b", "states causation"),
    (r"\bsignificant(?:ly)?\b", "claims statistical significance"),
    (r"\bguarantee(?:s|d)?\b", "guarantees an outcome"),
    (r"\bstate-of-the-art\b", "comparative superlative"),
    (r"\bcutting-edge\b", "comparative superlative"),
    (r"\boutperforms? all\b", "comparative superlative"),
)


class Check:
    """One named, weighted self-check."""

    def __init__(self, check_id, title, severity):
        self.id = check_id
        self.title = title
        self.severity = severity
        self.status = "pass"
        self.detail = ""
        self.items = []

    def fail(self, detail, items=None):
        self.status = "fail"
        self.detail = detail
        if items:
            self.items.extend(items)
        return self

    def to_dict(self):
        return {
            "id": self.id,
            "title": self.title,
            "severity": self.severity,
            "status": self.status,
            "detail": self.detail,
            "items": self.items,
        }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _evidence_texts(materials_state):
    """(rel, text) pairs that may legitimately back a number."""
    pairs = []
    for rel, text in materials.all_texts(materials_state):
        base = rel.rsplit("/", 1)[-1].lower()
        if re.search(r"ground[\s_-]?truth|answer|gold|expected|annotation", base):
            continue
        pairs.append((rel, text))
    return pairs


def _mask(text):
    masked = MARKER_RE.sub(" ", text)
    for pattern in STRUCTURAL_PATTERNS:
        masked = pattern.sub(" ", masked)
    return masked


def _scan_numbers(text, corpus):
    """Split composed text into cited / uncited / derived / fabricated numbers."""
    total = 0
    cited = 0
    uncited = []
    fabricated = []
    derived = []
    for line_no, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith("#"):
            continue
        if re.match(r"^\|[\s\-:|]+\|$", stripped):
            continue
        has_marker = bool(MARKER_RE.search(line))
        has_calc = bool(CALC_RE.search(line))
        calc_file = CALC_RE.search(line).group(1) if has_calc else ""
        masked = _mask(line)
        for number in common.numbers_in(masked):
            total += 1
            in_corpus = number["key"] in corpus
            if not in_corpus and has_calc:
                derived.append({"value": number["token"], "line": line_no, "calc": calc_file})
            elif not in_corpus:
                fabricated.append({"value": number["token"], "line": line_no, "context": stripped[:120]})
            if has_marker:
                cited += 1
            else:
                uncited.append({"value": number["token"], "line": line_no, "context": stripped[:120]})
    return {"total": total, "cited": cited, "uncited": uncited, "fabricated": fabricated, "derived": derived}


def _contract_field_names(materials_state):
    contract = (materials_state or {}).get("contract") or {}
    fields = contract.get("fields") or []
    names = []
    for field in fields:
        if isinstance(field, str):
            names.append(field)
        elif isinstance(field, dict) and field.get("name"):
            names.append(field["name"])
    return names


def _text_contains(text, needle):
    return (needle or "").lower() in (text or "").lower()


# ---------------------------------------------------------------------------
# Individual checks
# ---------------------------------------------------------------------------


def check_materials(materials_state):
    check = Check("C01", "Materials are present and readable", "high")
    issues = [issue for issue in (materials_state.get("issues") or []) if issue.get("severity") == "high"]
    files = materials_state.get("files") or []
    if not materials_state.get("exists"):
        check.fail("input directory is missing", ["no material directory"])
    elif not materials_state.get("case"):
        check.fail("case.json is missing or unparsable", ["case.json"])
    elif issues:
        check.fail(
            "%d required material(s) missing" % len(issues),
            ["%s: %s" % (issue.get("kind"), issue.get("detail")) for issue in issues],
        )
    else:
        check.detail = "%d material file(s) read; case_id=%s" % (len(files), materials_state.get("case_id"))
    return check


def check_coverage(elements_state, conflict_state):
    check = Check("C02", "Seven element categories are filled (coverage matrix)", "high")
    try:
        coverage = elements.coverage(elements_state, conflict_state)
    except Exception as exc:  # noqa: BLE001
        return check.fail("coverage failed: %s: %s" % (type(exc).__name__, exc))
    rows = coverage.get("rows") or {}
    missing = []
    for category, row in rows.items():
        for item in row.get("missing_items") or []:
            missing.append("%s.%s" % (category, item))
    if not rows:
        check.fail("no element categories extracted")
    elif missing:
        check.fail("%d required item(s) missing" % len(missing), missing)
    else:
        check.detail = "coverage %.3f over %d required fields" % (
            coverage.get("overall", 0.0),
            sum(int(row.get("required") or 0) for row in rows.values()),
        )
    return check


def check_numbers(materials_state, composition):
    check = Check("C03", "Every number carries a source marker", "high")
    corpus_texts = [text for _, text in _evidence_texts(materials_state)]
    corpus = common.number_corpus(corpus_texts)
    methods = composition.get("methods_markdown") or ""
    experiments = composition.get("experiments_markdown") or ""
    scan = _scan_numbers(methods + "\n" + experiments, corpus)
    check.items = [
        "line %s: %s (%s)" % (item["line"], item["value"], item["context"])
        for item in scan["uncited"][:12]
    ]
    if scan["total"] == 0:
        check.fail("no numbers in the composition, so nothing can be verified")
    elif scan["uncited"]:
        check.fail(
            "%d of %d numbers have no source marker" % (len(scan["uncited"]), scan["total"]),
            check.items,
        )
    else:
        check.detail = "%d numbers, all with a source marker (%d pipeline-computed)" % (
            scan["total"],
            len(scan["derived"]),
        )
    return check


def check_traceability(materials_state, composition):
    check = Check("C04", "No fabricated numbers (every number is in the materials)", "high")
    corpus_texts = [text for _, text in _evidence_texts(materials_state)]
    corpus = common.number_corpus(corpus_texts)
    methods = composition.get("methods_markdown") or ""
    experiments = composition.get("experiments_markdown") or ""
    scan = _scan_numbers(methods + "\n" + experiments, corpus)
    check.items = [
        "line %s: %s (%s)" % (item["line"], item["value"], item["context"]) for item in scan["fabricated"][:12]
    ]
    known_files = {str(entry.get("rel") or "").rsplit("/", 1)[-1] for entry in materials_state.get("files") or []}
    bad_calc = sorted(
        {
            item["calc"]
            for item in scan["derived"]
            if item["calc"] and item["calc"].rsplit("/", 1)[-1] not in known_files
        }
    )
    if scan["fabricated"]:
        check.fail(
            "%d number(s) do not appear anywhere in the materials" % len(scan["fabricated"]),
            check.items,
        )
    elif bad_calc:
        check.fail("pipeline-computed numbers cite an unknown material file: %s" % ", ".join(bad_calc))
    else:
        check.detail = "%d numbers traceable to a material line; %d pipeline-computed with calc marker" % (
            scan["total"] - len(scan["derived"]),
            len(scan["derived"]),
        )
    return check


def check_splits(conflict_state, composition):
    check = Check("C05", "Train/validation/test conditions do not mix", "high")
    conflicts_list = (conflict_state or {}).get("conflicts") or []
    mixups = [conflict for conflict in conflicts_list if conflict.get("type") == "condition_mixup"]
    text = (composition.get("methods_markdown") or "") + "\n" + (composition.get("experiments_markdown") or "")
    missing_ids = 0
    for position, conflict in enumerate(conflicts_list, 1):
        if conflict.get("type") == "condition_mixup" and ("C%d" % position) not in text:
            missing_ids += 1
    if mixups and missing_ids:
        check.fail(
            "%d split mix-up(s) detected but not reported in the text" % missing_ids,
            ["C%d: %s" % (index, conflict.get("title")) for index, conflict in enumerate(mixups, 1)],
        )
    elif mixups:
        check.detail = "%d split mix-up(s) detected and reported with conflict ids" % len(mixups)
    else:
        # No mix-up in the inputs: the composition must still state the
        # selection / evaluation split discipline explicitly.
        if _text_contains(text, "validation") and _text_contains(text, "test"):
            check.detail = "no mix-up in the materials; train/validation/test roles stated"
        else:
            check.fail("no split mix-up detected, but the composition does not separate the splits")
    return check


def check_seeds(elements_state, composition):
    check = Check("C06", "Random seeds and repeats are stated", "medium")
    settings = (elements_state.get("categories") or {}).get("settings") or {}
    fields = settings.get("fields") or {}
    seeds_field = fields.get("seeds") or {}
    repeats_field = fields.get("repeats") or {}
    text = (composition.get("methods_markdown") or "") + "\n" + (composition.get("experiments_markdown") or "")
    problems = []
    if seeds_field.get("value") in (None, "", [], {}):
        problems.append("seed list is missing from the materials")
    if repeats_field.get("value") in (None, "", [], {}):
        problems.append("repeat count is missing from the materials")
    if problems:
        check.fail("; ".join(problems), problems)
    elif not _text_contains(text, "seed"):
        check.fail("seeds are in the materials but the composition never mentions them")
    else:
        check.detail = "seeds=%s, repeats=%s" % (seeds_field.get("value"), repeats_field.get("value"))
    return check


def check_limitations(elements_state, composition):
    check = Check("C07", "Limitations name concrete failure scenarios", "high")
    items = [
        item
        for item in ((elements_state.get("categories") or {}).get("limits") or {}).get("items") or []
        if isinstance(item, dict)
    ]
    text = (composition.get("methods_markdown") or "") + "\n" + (composition.get("experiments_markdown") or "")
    concrete = [item for item in items if item.get("concrete")]
    boilerplate = []
    for item in items:
        scenario = str(item.get("scenario") or "")
        for phrase in common.LIMIT_BOILERPLATE:
            if phrase in scenario.lower():
                boilerplate.append(scenario)
                break
    missing = []
    if len(concrete) < 2:
        missing.append("fewer than two limitations name a concrete failure scenario")
    if boilerplate:
        missing.append("generic limitation wording: %s" % "; ".join(boilerplate[:3]))
    if not _text_contains(text, "limitation"):
        missing.append("composition has no limitations section")
    if missing:
        check.fail("; ".join(missing), missing)
    else:
        check.detail = "%d concrete limitation(s), no boilerplate" % len(concrete)
    return check


def check_filler(composition):
    check = Check("C08", "No filler sentences and no overclaiming", "high")
    methods = composition.get("methods_markdown") or ""
    experiments = composition.get("experiments_markdown") or ""
    text = methods + "\n" + experiments
    hits = compose.detect_filler(text)
    overclaims = []
    for pattern, reason in OVERCLAIM_PATTERNS:
        for match in re.finditer(pattern, text, re.IGNORECASE):
            overclaims.append("%s: %s" % (reason, _context(text, match.start())))
    if hits:
        check.fail("filler phrase(s) found: %s" % ", ".join(hits), hits)
    elif overclaims:
        check.fail("%d overclaim(s) found" % len(overclaims), overclaims[:8])
    else:
        check.detail = "no filler phrases, no overclaiming"
    return check


def _context(text, position, width=48):
    start = max(0, position - width)
    return text[start:position + width].replace("\n", " ")


def check_structure(composition, conflict_state):
    check = Check("C09", "Both sections exist and the marker convention is explained", "medium")
    methods = composition.get("methods_markdown") or ""
    experiments = composition.get("experiments_markdown") or ""
    problems = []
    if "## Methods" not in methods:
        problems.append("Methods heading missing")
    if "## Experiments" not in experiments:
        problems.append("Experiments heading missing")
    if "^[src:" not in methods:
        problems.append("source marker convention not explained in Methods")
    conflicts_list = (conflict_state or {}).get("conflicts") or []
    if conflicts_list and "Material conflicts" not in methods:
        problems.append("conflicts exist but no conflict section")
    if "Metric" not in experiments and "metric" not in experiments:
        problems.append("Experiments does not define the metrics")
    if problems:
        check.fail("; ".join(problems), problems)
    else:
        check.detail = "sections present, marker convention explained, metrics defined"
    return check


def check_contract(materials_state, contract_names, composition):
    check = Check("C10", "output_contract fields can all be filled", "medium")
    known = {
        "methods": "methods_markdown",
        "methods_markdown": "methods_markdown",
        "experiments": "experiments_markdown",
        "experiments_markdown": "experiments_markdown",
        "parameters": "param_table",
        "param_table": "param_table",
        "elements": "elements",
        "evidence": "evidence_index",
        "evidence_index": "evidence_index",
        "checks": "checks",
        "gaps": "gaps",
        "artifacts": "artifacts",
        "sources": "sources",
        "uncertainty": "uncertainty",
        "notes": "notes",
    }
    unknown = [name for name in contract_names if name not in known]
    if not contract_names:
        check.fail("case.json declares no output_contract.fields")
    elif unknown:
        check.fail("field(s) with no producer will be null: %s" % ", ".join(unknown), unknown)
    else:
        check.detail = "%d contract field(s) all have a producer" % len(contract_names)
    return check


def check_degradation(materials_state, composition):
    check = Check("C11", "Missing information is disclosed, not invented", "medium")
    methods = composition.get("methods_markdown") or ""
    experiments = composition.get("experiments_markdown") or ""
    text = methods + "\n" + experiments
    issues = materials_state.get("issues") or []
    problems = []
    if not issues:
        check.detail = "materials complete; nothing to disclose"
        return check
    if not (_text_contains(text, "not stated") or _text_contains(text, "missing")):
        check.fail("materials are incomplete but the text never says what is missing")
        return check
    check.detail = "%d material gap(s) disclosed as not stated" % len(issues)
    return check

# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def run(materials_state, elements_state, conflict_state, composition, threshold=0.8):
    """Run every check, compute the score, and decide pass/fail."""
    checks = [
        check_materials(materials_state),
        check_coverage(elements_state, conflict_state),
        check_numbers(materials_state, composition),
        check_traceability(materials_state, composition),
        check_splits(conflict_state, composition),
        check_seeds(elements_state, composition),
        check_limitations(elements_state, composition),
        check_filler(composition),
        check_structure(composition, conflict_state),
        check_contract(materials_state, _contract_field_names(materials_state), composition),
        check_degradation(materials_state, composition),
    ]
    penalty = 0.0
    issues = []
    counts = {"high": 0, "medium": 0, "low": 0, "failed": 0}
    for check in checks:
        if check.status == "fail":
            weight = SEVERITY_WEIGHT.get(check.severity, 1.0)
            penalty += weight
            counts["failed"] += 1
            counts[check.severity] = counts.get(check.severity, 0) + 1
            for item in check.items or [check.detail]:
                issues.append(
                    {
                        "check": check.id,
                        "title": check.title,
                        "severity": check.severity,
                        "message": item,
                    }
                )
    score = max(0.0, 1.0 - penalty / (3.0 * len(checks)))
    passed = score >= threshold and counts["high"] == 0
    return {
        "summary": {
            "score": round(score, 4),
            "passed": passed,
            "threshold": threshold,
            "issues": issues,
            "counts": counts,
            "checks": len(checks),
            "penalty": penalty,
        },
        "checks": [check.to_dict() for check in checks],
        "sources": sorted({prov.get("file") for prov in _collect_provenance(elements_state) if prov.get("file")}),
        "errors": [],
        "notes": [] if passed else ["self-check did not pass; see issues"],
    }


def _collect_provenance(elements_state):
    out = []
    for category in ((elements_state.get("categories") or {}).values()):
        items = category.get("items")
        if isinstance(items, dict):
            items = list(items.values())
        for item in items or []:
            if not isinstance(item, dict):
                continue
            for prov in item.get("provenance") or []:
                if isinstance(prov, dict):
                    out.append(prov)
    return out


def summary(check_state):
    summary_dict = (check_state or {}).get("summary") or {}
    return {
        "score": summary_dict.get("score", 0.0),
        "passed": bool(summary_dict.get("passed")),
        "issues": len(summary_dict.get("issues") or []),
        "counts": summary_dict.get("counts") or {},
    }
