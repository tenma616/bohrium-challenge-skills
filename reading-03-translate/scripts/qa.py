"""Quality gate over a finished translation: coverage, placeholders, terms, ordering."""
from __future__ import annotations

import re

import apply as apply_mod
import protect as protect_mod
import terms as terms_mod

SEVERITY_WEIGHT = {"high": 3, "medium": 1, "low": 0.4}


def _coverage(units, translations):
    missing = [u["unit_id"] for u in units if u["unit_id"] not in translations]
    empty = [uid for uid, rec in translations.items() if not (rec.get("target") or "").strip()]
    return missing, empty


def _order_issues(units, translations):
    order = [u["unit_id"] for u in units]
    present = [uid for uid in order if uid in translations]
    issues = []
    if present != sorted(present, key=order.index):
        issues.append({"kind": "unit_order_changed", "severity": "medium",
                       "detail": "translation order does not follow source order"})
    return issues


def _placeholder_summary(units, translations, tokens_by_unit):
    total = missing = extra = 0
    issues = []
    for unit in units:
        uid = unit["unit_id"]
        record = translations.get(uid)
        if not record:
            continue
        expected = tokens_by_unit.get(uid, [])
        total += len(expected)
        text = record.get("raw_target")
        if text is None:
            text = record.get("target") or ""
        found = protect_mod.placeholders_in(text)
        exp_ids = [t["token"] for t in expected]
        for pid in exp_ids:
            if pid not in found:
                missing += 1
        extra += max(0, len(found) - len(exp_ids))
        if found != exp_ids and exp_ids:
            issues.append({"unit_id": uid, "kind": "placeholder_order", "severity": "low",
                           "detail": f"expected {' '.join(exp_ids)} got {' '.join(found)}"})
    return {"placeholders_expected": total, "placeholders_missing": missing,
            "placeholders_extra": extra, "issues": issues[:20]}


def _structure_issues(units, translations):
    issues = []
    for unit in units:
        record = translations.get(unit["unit_id"])
        if not record:
            continue
        if unit.get("role") == "heading" and len(record["target"].strip()) > 3 * max(8, len(unit["text"].strip())) + 40:
            issues.append({"unit_id": unit["unit_id"], "kind": "heading_expanded", "severity": "low",
                           "detail": "heading translation much longer than source heading"})
    return issues


def run(units, translations, tokens_by_unit, glossary, max_issues=400):
    missing, empty = _coverage(units, translations)
    issues = []
    for uid in missing:
        issues.append({"unit_id": uid, "kind": "missing_unit", "severity": "high",
                       "detail": "no translation for this unit"})
    for uid in empty:
        issues.append({"unit_id": uid, "kind": "empty_translation", "severity": "high",
                       "detail": "translation is empty"})
    for record in translations.values():
        for issue in record.get("issues", []):
            if issue.get("kind") not in ("missing_unit", "empty_translation"):
                issues.append(issue)
    issues.extend(apply_mod.dedupe_check(translations))
    issues.extend(_order_issues(units, translations))
    issues.extend(_structure_issues(units, translations))
    placeholders = _placeholder_summary(units, translations, tokens_by_unit)
    issues.extend(placeholders.pop("issues"))
    term_violations = 0
    for unit in units:
        record = translations.get(unit["unit_id"])
        if not record:
            continue
        term_violations += len(terms_mod.find_violations(glossary, unit["text"], record.get("target", "")))
    penalty = 0.0
    for issue in issues:
        penalty += SEVERITY_WEIGHT.get(issue.get("severity"), 1.0)
    denominator = max(1, len(units) * 3)
    score = max(0.0, min(1.0, 1.0 - penalty / denominator))
    summary = {
        "units": len(units),
        "translated": len([u for u in units if u["unit_id"] in translations]),
        "missing": len(missing),
        "empty": len(empty),
        "issues": len(issues),
        "by_severity": {sev: sum(1 for i in issues if i.get("severity") == sev)
                        for sev in ("high", "medium", "low")},
        "by_kind": {},
        "placeholders": {k: v for k, v in placeholders.items()},
        "glossary_violations": term_violations,
        "glossary_terms": len(glossary.get("terms", [])),
        "score": round(score, 3),
    }
    for issue in issues:
        kind = issue.get("kind", "other")
        summary["by_kind"][kind] = summary["by_kind"].get(kind, 0) + 1
    return {"summary": summary, "issues": issues[:max_issues]}
