"""conflicts.py - find disagreements between materials and report them.

Three kinds are detected, matching the competition's "写得准" requirement:

* ``value_conflict``       - one parameter has different values in config,
                             run log, code defaults or the draft. Every side is
                             listed with its provenance; nothing is silently
                             picked. ``resolution`` is always "reported".
* ``condition_mixup``      - training and evaluation conditions are crossed:
                             a test-split number presented as validation, a
                             checkpoint selected on the test split, tuning on
                             test, or a split used in a way the protocol
                             forbids.
* ``number_without_source``- a number in the written draft that cannot be
                             found in any non-draft material.

The module never raises on malformed input: missing drafts simply yield no
draft claims, missing metrics yield no split cross-check.
"""

from __future__ import annotations

import re

import common
import elements
import materials

# Parameter claims that matter for reproduction: their conflicts are "high".
CRITICAL_PARAMS = ("seed", "seeds", "batch_size", "learning_rate", "epochs")

PARAM_TITLES = {
    "seed": "random seed",
    "seeds": "seed set",
    "batch_size": "training batch size",
    "eval_batch_size": "evaluation batch size",
    "learning_rate": "learning rate",
    "epochs": "epochs",
    "weight_decay": "weight decay",
    "warmup_epochs": "warmup epochs",
    "optimizer": "optimizer",
    "num_workers": "data-loader workers",
    "num_classes": "number of classes",
    "gpus": "GPU count",
}

SEVERITY_ORDER = {"high": 3, "medium": 2, "low": 1}

# -- draft prose -> parameter claims -----------------------------------------

_NUM = r"[-+]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][-+]?\d+)?"
_LR_TOKEN = r"(?:\d+(?:\.\d+)?[eE][-+]?\d+|\d*\.\d+|\d+)"

DRAFT_PARAM_PATTERNS = (
    ("batch_size", re.compile(r"batch[\s_-]?size\s*(?:of|=|:|is)?\s*(\d+)", re.I)),
    ("batch_size", re.compile(r"batches\s+of\s+(\d+)", re.I)),
    ("learning_rate", re.compile(r"(?:learning[\s_-]?rate|(?<![a-z])lr(?![a-z]))\s*(?:of|=|:|is)?\s*(%s)" % _LR_TOKEN, re.I)),
    ("epochs", re.compile(r"(\d+)\s*(?:training\s+)?epochs?\b", re.I)),
    ("epochs", re.compile(r"epochs?\s*(?:of|=|:|is)?\s*(\d+)", re.I)),
    ("weight_decay", re.compile(r"weight[\s_-]?decay\s*(?:of|=|:|is)?\s*(%s)" % _LR_TOKEN, re.I)),
    ("seed", re.compile(r"random[\s_-]?seed\s*(?:of|=|:|is)?\s*(\d+)", re.I)),
    ("seed", re.compile(r"(?<![a-z])seed\s*(?:of|=|:|is)?\s*(\d+)", re.I)),
    ("optimizer", re.compile(r"\b(adamw|adam|sgd|rmsprop)\b", re.I)),
    # Chinese draft phrasings
    ("batch_size", re.compile(r"批(?:次|量|大小)(?:大小)?\s*(?:为|=|:|是)?\s*(\d+)")),
    ("learning_rate", re.compile(r"学习率\s*(?:为|=|:|是)?\s*(%s)" % _LR_TOKEN)),
    ("epochs", re.compile(r"(\d+)\s*(?:个)?\s*(?:epoch|轮)")),
    ("seed", re.compile(r"(?:随机)?种子\s*(?:为|=|:|是)?\s*(\d+)")),
)

SELECTION_RE = re.compile(
    r"(?:select|choose|pick|chose|selected|selection|tune|tuned|tuning|optimise|optimize)"
    r"[^.\n]{0,120}?\b(?:best|highest|lowest|optimal)?\b[^.\n]{0,80}?\b(test|validation|val)\b",
    re.I,
)
TEST_FOR_SELECTION_RE = re.compile(
    r"\btest\b[^.\n]{0,80}?\b(?:select|choose|pick|tune|optimise|optimize|early[\s-]?stop)", re.I
)
LABELLED_METRIC_RE = re.compile(
    r"\b(validation|val|test|train)\b[^.\n]{0,40}?"
    r"(accuracy|macro[\s_-]?f1|f1|precision|recall|auc)\b[^.\n]{0,30}?[=:of]*\s*"
    r"(%s\s*(?:%%|‰)?)" % _NUM,
    re.I,
)
CLAIM_SPLIT_RE = re.compile(r"(?<=[.!?。！？])\s+|\n")


def _split_sentences(text):
    out = []
    for chunk in CLAIM_SPLIT_RE.split(text or ""):
        chunk = (chunk or "").strip()
        if chunk:
            out.append(chunk)
    return out


def _line_of(text, needle, fallback=1):
    line = common.find_line(text, needle)
    return line if line else fallback


def draft_claims(materials_state):
    """Parameter values asserted in draft / tex prose, with provenance."""
    claims = []
    for rel in materials.rels_of(materials_state, "draft"):
        text = materials.text_of(materials_state, rel)
        for param, pattern in DRAFT_PARAM_PATTERNS:
            for match in pattern.finditer(text):
                raw = match.group(1)
                value = raw
                if param in ("batch_size", "epochs", "seed") or param == "learning_rate" or param == "weight_decay":
                    try:
                        value = float(raw) if ("." in raw or "e" in raw.lower()) else int(raw)
                    except ValueError:
                        value = raw
                if param == "optimizer":
                    value = raw.lower()
                line = _line_of(text, match.group(0))
                claims.append(
                    {
                        "param": param,
                        "value": value,
                        "raw": match.group(0),
                        "file": rel,
                        "line": line,
                        "quote": common.clean_quote(match.group(0), 120),
                        "source": "%s:%d" % (rel, line),
                        "provenance": common.prov(rel, line, match.group(0)),
                    }
                )
    # De-duplicate byte-identical claims (overlapping regexes).
    seen = set()
    unique = []
    for claim in claims:
        key = (claim["param"], common.canon_key(claim["value"]), claim["file"], claim["line"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(claim)
    return unique


# -- metric tables ------------------------------------------------------------


def metric_tables(materials_state):
    """{split: {canon_key: [ {value, file, line, metric} ] }} from metrics files."""
    tables = {}
    for rel in materials.rels_of(materials_state, "metrics"):
        text = materials.text_of(materials_state, rel)
        headers, rows = materials.parse_csv(text)
        if not headers:
            continue
        lower = [header.lower() for header in headers]

        def cell(row, name, default=""):
            for index, header in enumerate(lower):
                if header == name and index < len(row):
                    return row[index]
            return default

        for row in rows:
            split = (cell(row, "split") or "").lower()
            metric = (cell(row, "metric") or "").lower()
            value_text = cell(row, "value")
            try:
                value = float(value_text)
            except (TypeError, ValueError):
                continue
            if split not in ("train", "validation", "val", "test"):
                continue
            split = "validation" if split == "val" else split
            line = _line_of(text, value_text)
            tables.setdefault(split, {}).setdefault(common.canon_key(value), []).append(
                {
                    "value": value,
                    "metric": metric,
                    "file": rel,
                    "line": line,
                    "row": row,
                }
            )
    return tables


# -- value conflicts ---------------------------------------------------------


def _element_param_candidates(elements_state):
    """Parameter candidates (config / log / code default) from elements."""
    out = {}
    groups = elements_state.get("param_groups") or {}
    items = groups.items() if isinstance(groups, dict) else [
        (group.get("name"), group) for group in groups
    ]
    for name, group in items:
        if not name:
            continue
        for candidate in (group or {}).get("candidates", []):
            value = candidate.get("value")
            if value is None:
                continue
            if isinstance(value, str) and value.strip() in ("", "None", "null"):
                continue
            out.setdefault(name, []).append(
                {
                    "value": value,
                    "origin": candidate.get("origin") or "material",
                    "source": candidate.get("source") or {},
                    "provenance": candidate.get("source"),
                    "raw": candidate.get("value"),
                }
            )
    return out


def _entry_role(entry):
    origin = (entry.get("origin") or "").lower()
    source = entry.get("source") or {}
    rel = source.get("file") or ""
    if origin.startswith("code") or rel.endswith((".py", ".sh")):
        return "code default"
    if origin == "config" or rel.endswith((".yaml", ".yml", ".json", ".toml")):
        return "config"
    if origin in ("log", "run_log"):
        return "run log"
    if origin == "draft":
        return "draft"
    return origin or "material"


def _where(entry):
    source = entry.get("source") or {}
    if source.get("file") and source.get("line"):
        return "%s:%s" % (source["file"], source["line"])
    if source.get("file"):
        return source["file"]
    return str(source.get("path") or "unknown source")


def detect_value_conflicts(elements_state, claims):
    candidates = _element_param_candidates(elements_state)
    for claim in claims:
        candidates.setdefault(claim["param"], []).append(
            {
                "value": claim["value"],
                "origin": "draft",
                "source": claim["provenance"],
                "provenance": claim["provenance"],
                "quote": claim["quote"],
            }
        )
    conflicts = []
    for param, entries in sorted(candidates.items()):
        # Collapse by canonical value, keeping one representative per side.
        by_value = {}
        for entry in entries:
            key = common.canon_key(entry["value"])
            if not key:
                continue
            slot = by_value.setdefault(key, {"value": entry["value"], "sides": []})
            role = _entry_role(entry)
            if any(side["role"] == role and _where(side) == _where(entry) for side in slot["sides"]):
                continue
            slot["sides"].append(
                {
                    "value": entry["value"],
                    "role": role,
                    "where": _where(entry),
                    "provenance": entry.get("provenance") or entry.get("source"),
                    "quote": entry.get("quote") or (entry.get("provenance") or {}).get("quote"),
                }
            )
        if len(by_value) < 2:
            continue
        values = sorted(by_value.values(), key=lambda slot: _role_order(slot["sides"]))
        sides = []
        for slot in values:
            for side in slot["sides"]:
                sides.append(side)
        severity = "high" if param in CRITICAL_PARAMS else "medium"
        conflict = {
            "type": "value_conflict",
            "param": param,
            "severity": severity,
            "title": "%s has different values across materials"
            % PARAM_TITLES.get(param, param),
            "values": [
                {
                    "value": slot["value"],
                    "key": common.canon_key(slot["value"]),
                    "sides": slot["sides"],
                    "sources": [side["where"] for side in slot["sides"]],
                }
                for slot in values
            ],
            "sides": sides,
            "sources": _unique([side["where"] for side in sides]),
            "resolution": "reported, not resolved",
            "detail": "%s is %s. The conflicting values are reported side by side; "
            "the pipeline does not choose one for you." % (
                PARAM_TITLES.get(param, param),
                " vs ".join(_fmt_value(slot["value"]) + " (" + ", ".join(s["where"] for s in slot["sides"]) + ")" for slot in values),
            ),
            "impact": _conflict_impact(param),
            "evidence": [side["provenance"] for side in sides if side.get("provenance")],
        }
        conflicts.append(conflict)
    return conflicts


def _role_order(sides):
    order = {"config": 0, "run log": 1, "code default": 2, "draft": 3}
    return min(order.get(side.get("role"), 4) for side in sides) if sides else 4


def _fmt_value(value):
    if isinstance(value, float):
        return ("%.10g" % value)
    return str(value)


def _unique(items):
    out = []
    for item in items:
        if item and item not in out:
            out.append(item)
    return out


def _conflict_impact(param):
    if param in ("batch_size", "learning_rate", "epochs", "optimizer", "weight_decay", "warmup_epochs"):
        return (
            "a rerun following the config and one following the code defaults would not "
            "train the same model, so the reported metrics cannot be reproduced without "
            "saying which value was actually used"
        )
    if param in ("seed", "seeds"):
        return (
            "different seeds produce different numbers; without agreement the reported "
            "mean/std cannot be reproduced"
        )
    return "reproduction would diverge from the reported numbers"


# -- condition mix-ups --------------------------------------------------------


def detect_condition_mixups(materials_state, elements_state, claims):
    conflicts = []
    tables = metric_tables(materials_state)
    test_values = tables.get("test", {})
    val_values = tables.get("validation", {})

    # 1) Checkpoint / model selection on the test split, in prose.
    for rel in materials.rels_of(materials_state, "draft"):
        text = materials.text_of(materials_state, rel)
        for line_no, line in enumerate(text.splitlines(), 1):
            if not line.strip():
                continue
            select = SELECTION_RE.search(line)
            if not select or select.group(1).lower() not in ("test",):
                continue
            conflicts.append(
                _mixup_record(
                    rel,
                    line_no,
                    line,
                    "the draft selects the checkpoint (or tunes hyper-parameters) on the "
                    "test split",
                    "test-split selection leaks the evaluation set into model choice, so "
                    "the reported test metric is optimistically biased",
                    kind="selection_on_test",
                )
            )
            break
        if conflicts:
            break

    # 2) A test-split number presented with a validation label.
    for rel in materials.rels_of(materials_state, "draft"):
        text = materials.text_of(materials_state, rel)
        for match in LABELLED_METRIC_RE.finditer(text):
            label = match.group(1).lower()
            value = common.canon_number(match.group(3).replace("%", ""))
            if value is None:
                continue
            if match.group(3).strip().endswith("%"):
                value = value / 100.0
            key = common.canon_key(value)
            if label in ("validation", "val") and key in test_values and key not in val_values:
                row = test_values[key][0]
                conflicts.append(
                    {
                        "type": "condition_mixup",
                        "kind": "test_reported_as_validation",
                        "severity": "high",
                        "title": "a test-split result is labelled as validation",
                        "detail": "the draft calls %s a %s metric, but it appears only in the "
                        "test split of %s (line %s); the validation split does not contain it."
                        % (match.group(3).strip(), label, row["file"], row["line"]),
                        "values": [
                            {"value": value, "label": "test", "source": "%s:%d" % (row["file"], row["line"])}
                        ],
                        "sources": _unique(["%s:%d" % (rel, _line_of(text, match.group(0))), "%s:%d" % (row["file"], row["line"])]),
                        "draft_claim": {"label": label, "value": match.group(3).strip()},
                        "resolution": "reported, not resolved",
                        "evidence": [
                            common.prov(rel, _line_of(text, match.group(0)), match.group(0)),
                            common.prov(row["file"], row["line"], "split,metric,value"),
                        ],
                        "impact": "the reported comparison mixes splits; a reader cannot tell "
                        "which number came from which evaluation set",
                    }
                )
            elif label == "test" and key in val_values and key not in test_values:
                row = val_values[key][0]
                conflicts.append(
                    {
                        "type": "condition_mixup",
                        "kind": "validation_reported_as_test",
                        "severity": "high",
                        "title": "a validation result is labelled as test",
                        "detail": "the draft calls %s a test metric, but it appears only in the "
                        "validation split of %s (line %s)." % (match.group(3).strip(), row["file"], row["line"]),
                        "values": [{"value": value, "label": "validation", "source": "%s:%d" % (row["file"], row["line"])}],
                        "sources": _unique(["%s:%d" % (rel, _line_of(text, match.group(0))), "%s:%d" % (row["file"], row["line"])]),
                        "draft_claim": {"label": label, "value": match.group(3).strip()},
                        "resolution": "reported, not resolved",
                        "evidence": [common.prov(row["file"], row["line"], "split,metric,value")],
                        "impact": "test numbers must come from the test split; here the split is mislabelled",
                    }
                )

    # 3) Code that selects on the test split while the written protocol says validation.
    for code_rel in materials.rels_of(materials_state, "code"):
        parsed = elements.parse_code(code_rel, materials.text_of(materials_state, code_rel))
        for hint in parsed.get("selection", []):
            if hint.get("split") != "test":
                continue
            conflicts.append(
                _mixup_record(
                    code_rel,
                    hint["line"],
                    hint.get("quote") or "selection on test",
                    "the training code selects the checkpoint on the test split",
                    "if this code produced the reported numbers, they are test-tuned; the "
                    "protocol must say so or the numbers are not comparable",
                    kind="code_selection_on_test",
                )
            )

    # 4) Test split used during training/tuning in prose (not just selection).
    for rel in materials.rels_of(materials_state, "draft"):
        text = materials.text_of(materials_state, rel)
        for line_no, line in enumerate(text.splitlines(), 1):
            if not line.strip():
                continue
            if TEST_FOR_SELECTION_RE.search(line) and not SELECTION_RE.search(line):
                conflicts.append(
                    _mixup_record(
                        rel,
                        line_no,
                        line,
                        "the test split is used for tuning/early stopping",
                        "tuning on test contaminates the evaluation and inflates the result",
                        kind="test_used_for_tuning",
                    )
                )
    return _dedupe(conflicts)


def _mixup_record(file, line, quote, what, impact, kind):
    return {
        "type": "condition_mixup",
        "kind": kind,
        "severity": "high",
        "title": what,
        "detail": "%s (%s:%d): \"%s\"" % (what, file, line, common.clean_quote(quote, 160)),
        "values": [],
        "sources": ["%s:%d" % (file, line)],
        "resolution": "reported, not resolved",
        "evidence": [common.prov(file, line, quote)],
        "impact": impact,
    }


def _dedupe(conflicts):
    seen = set()
    out = []
    for conflict in conflicts:
        key = (conflict["type"], conflict.get("kind"), tuple(conflict.get("sources") or []))
        if key in seen:
            continue
        seen.add(key)
        out.append(conflict)
    return out


# -- numbers without a source -------------------------------------------------


MODEL_VERSION_RE = re.compile(r"\b[A-Za-z][A-Za-z0-9]*-\d+\b|\bv\d+(?:\.\d+)+\b")


def _mask_structural(text):
    """Blank out model/version names (ResNet-18, v2.1) before number extraction.

    Replacing characters with spaces keeps every offset and line number intact,
    so provenance still points at the right line.
    """

    def blank(match):
        return " " * (match.end() - match.start())

    return MODEL_VERSION_RE.sub(blank, text or "")


ANNOTATION_HINT = re.compile(r"ground[\s_-]?truth|answer|gold|expected|annotation", re.I)


def _is_annotation(rel):
    """Files that describe what should be found are not evidence for a claim."""
    return bool(ANNOTATION_HINT.search(rel))


def detect_unsourced_numbers(materials_state, claims):
    evidence_files = []
    for kind in ("config", "log", "metrics", "dataset_doc", "code", "other"):
        for rel in materials.rels_of(materials_state, kind):
            if _is_annotation(rel):
                continue
            if rel in evidence_files:
                continue
            evidence_files.append(rel)
    corpus = common.number_corpus([materials.text_of(materials_state, rel) for rel in evidence_files])
    claim_keys = set()
    for claim in claims:
        key = common.canon_key(claim["value"])
        if key:
            claim_keys.add(key)
    conflicts = []
    for rel in materials.rels_of(materials_state, "draft"):
        raw_text = materials.text_of(materials_state, rel)
        text = _mask_structural(raw_text)
        for item in common.numbers_in(text, with_context=True):
            key = item["key"]
            if key in corpus:
                continue
            if key in claim_keys:
                # Already reported as a value conflict side; do not double-report.
                continue
            context = item.get("context") or ""
            if _skip_number_token(item["token"], context):
                continue
            severity = "high" if _metric_like(context) else "medium"
            conflicts.append(
                {
                    "type": "number_without_source",
                    "param": None,
                    "severity": severity,
                    "title": "number %s in the draft has no source in the materials"
                    % item["token"],
                    "detail": "the draft says \"%s\" but %s does not appear in any config, "
                    "run log, metrics file, dataset card or code file." % (context, item["token"]),
                    "values": [{"value": item["token"], "source": "%s:%d" % (rel, item["line"])}],
                    "sources": ["%s:%d" % (rel, item["line"])],
                    "resolution": "reported, not resolved",
                    "evidence": [common.prov(rel, item["line"], context, path=None)],
                    "impact": "readers cannot verify this number; it must be sourced or deleted",
                }
            )
    return conflicts


def _skip_number_token(token, context):
    """Numbers that are structural rather than claims (versions, headings, years)."""
    token = (token or "").strip()
    context = context or ""
    if not token:
        return True
    # Version strings such as v2.1 or 3.11.9 in a version context.
    if re.search(r"\bv\d+(?:\.\d+)*\s*$", context[:0] or ""):
        return True
    if token in ("1", "2", "3") and re.match(r"^\s*(?:##+\s*\d+|\d+\.\s)", context):
        return True
    if re.match(r"^\s*#+\s*\d+", context):
        return True
    if re.search(r"(?:\bv|version\s*)\d+(?:\.\d+)+\s*$", context):
        return True
    return False


def _metric_like(context):
    return bool(
        re.search(
            r"accuracy|f1|precision|recall|auc|loss|parameter|params|error|std|mean|score",
            context,
            re.I,
        )
    )


# -- public API ---------------------------------------------------------------


def detect(materials_state, elements_state):
    """Run all three detectors; always returns a JSON-serialisable dict."""
    errors = []
    notes = []
    claims = []
    try:
        claims = draft_claims(materials_state)
    except Exception as exc:  # noqa: BLE001 - degradation over failure
        errors.append({"stage": "draft_claims", "error": "%s: %s" % (type(exc).__name__, exc)})
    value_conflicts = []
    try:
        value_conflicts = detect_value_conflicts(elements_state, claims)
    except Exception as exc:  # noqa: BLE001
        errors.append({"stage": "value_conflict", "error": "%s: %s" % (type(exc).__name__, exc)})
    mixups = []
    try:
        mixups = detect_condition_mixups(materials_state, elements_state, claims)
    except Exception as exc:  # noqa: BLE001
        errors.append({"stage": "condition_mixup", "error": "%s: %s" % (type(exc).__name__, exc)})
    unsourced = []
    try:
        unsourced = detect_unsourced_numbers(materials_state, claims)
    except Exception as exc:  # noqa: BLE001
        errors.append({"stage": "number_without_source", "error": "%s: %s" % (type(exc).__name__, exc)})
    conflicts = value_conflicts + mixups + unsourced
    conflicts.sort(key=lambda c: (-SEVERITY_ORDER.get(c.get("severity"), 0), c["type"], c.get("param") or c.get("title")))
    counts = {
        "value_conflict": len(value_conflicts),
        "condition_mixup": len(mixups),
        "number_without_source": len(unsourced),
        "total": len(conflicts),
        "high": sum(1 for c in conflicts if c.get("severity") == "high"),
    }
    sources = _unique([source for conflict in conflicts for source in (conflict.get("sources") or [])])
    if not conflicts:
        notes.append("no conflicts detected; this is only meaningful if the materials were also complete")
    return {
        "conflicts": conflicts,
        "counts": counts,
        "sources": sources,
        "claims": claims,
        "errors": errors,
        "notes": notes,
    }


def summary(conflict_state):
    counts = (conflict_state or {}).get("counts") or {}
    return {
        "total": counts.get("total", 0),
        "high": counts.get("high", 0),
        "value_conflict": counts.get("value_conflict", 0),
        "condition_mixup": counts.get("condition_mixup", 0),
        "number_without_source": counts.get("number_without_source", 0),
        "sources": (conflict_state or {}).get("sources") or [],
    }


if __name__ == "__main__":  # pragma: no cover - manual probe helper
    import json
    import sys

    state = materials.load(sys.argv[1] if len(sys.argv) > 1 else "fixtures")
    elements_state = elements.extract(state)
    print(json.dumps(detect(state, elements_state), ensure_ascii=False, indent=2)[:6000])
