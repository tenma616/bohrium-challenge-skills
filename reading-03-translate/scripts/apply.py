"""Applying a model answer to a chunk: placeholder restore, audit, glossary enforcement."""
from __future__ import annotations

import re

import chunks as chunks_mod
import protect as protect_mod
import terms as terms_mod

CJK_RE = re.compile(r"[\u4e00-\u9fa5]")
LATIN_RE = re.compile(r"[A-Za-z]{2,}")
SENTENCE_END = "。！？.!?…"


def _ratio(source, target):
    """Length ratio in information units (CJK chars + latin words), not raw chars."""
    s = max(1.0, float(chunks_mod.token_cost(source)))
    return round(float(chunks_mod.token_cost(target)) / s, 3)


def _leftover_english(source, target):
    """Long English spans that survived into the translation untouched."""
    if not target:
        return []
    left = []
    words = re.findall(r"[A-Za-z]{4,}(?:\s+[A-Za-z]{2,}){3,}", target)
    for phrase in words:
        if phrase.lower() in (source or "").lower():
            left.append(phrase[:120])
    return left[:5]


def _normalise(issue, unit_id, severity="high"):
    """Unify protect.py issue dicts ({code, message}) into the QA issue shape."""
    out = dict(issue)
    out.setdefault("unit_id", unit_id)
    out.setdefault("severity", severity)
    out["protect_kind"] = out.get("kind")
    out["kind"] = out.get("code") or out.get("kind") or "protection"
    out["detail"] = out.get("detail") or out.get("message") or ""
    return out


def apply_answer(units_index, chunk, answer, tokens_map, glossary, target_lang="zh"):
    """Returns {"units": {unit_id: record}, "issues": [...], "missing": [...]}."""
    parsed = chunks_mod.parse_translation(answer)
    issues, units, seen = [], {}, []
    for unit_id in chunk["unit_ids"]:
        unit = units_index.get(unit_id)
        source = (unit or {}).get("text", "")
        if unit_id not in parsed:
            issues.append({"unit_id": unit_id, "kind": "missing_unit", "severity": "high",
                           "detail": "chunk answer did not contain this unit id"})
            continue
        raw = parsed[unit_id].strip()
        seen.append(unit_id)
        restored, restore_issues = protect_mod.restore(raw, tokens_map.get(unit_id, []))
        for issue in restore_issues:
            issues.append(_normalise(issue, unit_id))
        audit_issues, counts = protect_mod.audit(source, restored)
        for issue in audit_issues:
            issues.append(_normalise(issue, unit_id))
        for violation in terms_mod.find_violations(glossary, source, restored):
            violation = dict(violation)
            violation["unit_id"] = unit_id
            violation["kind"] = "glossary_violation"
            issues.append(violation)
        length = _ratio(source, restored)
        role = (unit or {}).get("role", "body")
        long_enough = len(source) >= 60 and role in ("body", "abstract", "footnote", "reference")
        if long_enough and (length < 0.35 or length > 2.6):
            issues.append({"unit_id": unit_id, "kind": "length_outlier", "severity": "medium",
                           "detail": f"target/source length ratio {length}"})
        if source and not re.search(r"[\u4e00-\u9fa5]", restored) and target_lang.startswith("zh"):
            issues.append({"unit_id": unit_id, "kind": "no_target_language", "severity": "high",
                           "detail": "no CJK characters in the translation"})
        for phrase in _leftover_english(source, restored):
            issues.append({"unit_id": unit_id, "kind": "untranslated_span", "severity": "medium",
                           "detail": phrase})
        units[unit_id] = {
            "unit_id": unit_id,
            "page": (unit or {}).get("page"),
            "role": (unit or {}).get("role"),
            "spans": (unit or {}).get("spans"),
            "source": source,
            "source_sha256": (unit or {}).get("text_sha256"),
            "target": restored,
            "raw_target": raw,
            "counts": counts,
            "issues": [i for i in issues if i.get("unit_id") == unit_id],
        }
    extra = [uid for uid in parsed if uid not in chunk["unit_ids"]]
    if extra:
        issues.append({"kind": "unknown_unit_ids", "severity": "low",
                       "detail": "answer contained unit ids not in this chunk: " + ", ".join(extra[:10])})
    return {"units": units, "issues": issues, "missing": [u for u in chunk["unit_ids"] if u not in seen]}


def dedupe_check(translations):
    """Units translated with byte-identical text are suspicious (copy/paste answers)."""
    seen, issues = {}, []
    for unit_id, record in translations.items():
        text = (record.get("target") or "").strip()
        if len(text) < 40:
            continue
        key = text
        if key in seen:
            issues.append({"unit_id": unit_id, "kind": "duplicate_translation", "severity": "high",
                           "detail": f"identical to {seen[key]}"})
        else:
            seen[key] = unit_id
    return issues
