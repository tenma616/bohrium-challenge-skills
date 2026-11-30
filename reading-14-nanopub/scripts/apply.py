"""Turn a model answer into normalised claim records.

Everything here is defensive: models return fenced code blocks, extra prose,
slightly different key names, or evidence attached to the wrong unit.  A rejected
claim is better than a silently wrong one, so repairs are recorded as issues and
kept visible in the output.
"""

import json
import re

from docmodel import normalise

CLAIM_ALIASES = ("claim", "claim_text", "statement", "assertion", "text", "sentence")
SUBJECT_ALIASES = ("subject", "subject_entity", "entity")
OBJECT_ALIASES = ("object", "object_entity", "value")
RELATION_ALIASES = ("relation", "predicate", "relation_type", "type")
EVIDENCE_ALIASES = ("evidence", "evidences", "support", "supporting")
QUOTE_ALIASES = ("quote", "text", "span", "evidence_quote", "excerpt")

TYPE_VALUES = {"empirical", "methodological", "definitional", "theoretical",
               "conceptual", "method", "finding", "limitation", "quantitative"}
TYPE_ALIASES = {
    "empiric": "empirical",
    "experimental": "empirical",
    "quantitative": "empirical",
    "method": "methodological",
    "methods": "methodological",
    "definition": "definitional",
    "conceptual": "theoretical",
    "theory": "theoretical",
    "finding": "empirical",
    "result": "empirical",
    "limitation": "theoretical",
}
ROLES = {"direct", "indirect"}
QUALIFIER_KEYS = ("condition", "population", "setting", "magnitude", "direction", "timeframe")


def _first(mapping, keys, default=None):
    for key in keys:
        if isinstance(mapping, dict) and key in mapping and mapping[key] not in (None, ""):
            return mapping[key]
    return default


def _text(value):
    if value is None:
        return ""
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        return "; ".join(_text(v) for v in value if v not in (None, ""))
    if isinstance(value, dict):
        return "; ".join(f"{k}: {_text(v)}" for k, v in value.items() if v not in (None, ""))
    return normalise(str(value))


def _list(value):
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return [_text(v) for v in value if _text(v)]
    return [_text(value)]


def extract_json(text):
    """Best-effort JSON object extraction from a model answer."""
    if not text:
        raise ValueError("empty answer")
    raw = str(text).strip()
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)
    start = raw.find("{")
    if start < 0:
        raise ValueError("no JSON object in answer")
    depth = 0
    in_str = False
    escape = False
    for i in range(start, len(raw)):
        ch = raw[i]
        if in_str:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                candidate = raw[start:i + 1]
                try:
                    return json.loads(candidate)
                except json.JSONDecodeError:
                    fixed = re.sub(r",(\s*[}\]])", r"\1", candidate)
                    return json.loads(fixed)
    raise ValueError("unbalanced JSON object in answer")


def normalise_relation(value):
    rel = _text(value).strip().lower()
    rel = rel.replace("-", "_").replace(" ", "_")
    rel = re.sub(r"[^a-z_]", "", rel)
    return rel


def normalise_qualifiers(value):
    out = {}
    if isinstance(value, dict):
        for key, val in value.items():
            low = str(key).strip().lower().replace(" ", "_")
            text = _text(val)
            if text:
                out[low] = text
    elif value:
        out["condition"] = _text(value)
    return out


def _flat(text):
    """Matching form: whitespace collapsed, the same form the offsets are reported against.

    ``normalise`` keeps line breaks, which made a quote that spans a line in the PDF look
    absent from the unit that contains it.
    """
    return " ".join(normalise(text or "").split())


def _find_unit_for_quote(quote, chunk, units_by_id):
    """Locate the unit whose text contains the quote; prefer the declared one."""
    target = _flat(quote)
    if not target:
        return None, False
    hits = []
    for unit_id in chunk.get("unit_ids") or []:
        unit = units_by_id.get(unit_id) or {}
        if target in _flat(unit.get("text") or ""):
            hits.append(unit_id)
    if hits:
        return hits[0], True
    return None, False


def normalise_claim(raw, chunk, units_by_id, index):
    issues = []
    if not isinstance(raw, dict):
        return None, [{"kind": "claim_not_object", "detail": type(raw).__name__, "severity": "high"}]

    claim_text = _text(_first(raw, CLAIM_ALIASES))
    subject = _text(_first(raw, SUBJECT_ALIASES))
    obj = _text(_first(raw, OBJECT_ALIASES))
    relation = normalise_relation(_first(raw, RELATION_ALIASES, ""))

    evidence_raw = _first(raw, EVIDENCE_ALIASES, {})
    if isinstance(evidence_raw, list):
        evidence_raw = evidence_raw[0] if evidence_raw else {}
    if not isinstance(evidence_raw, dict):
        evidence_raw = {"quote": _text(evidence_raw)}
    quote = _text(_first(evidence_raw, QUOTE_ALIASES))
    unit_id = _text(_first(evidence_raw, ("unit_id", "unit", "block", "anchor")))
    role = _text(_first(evidence_raw, ("role", "evidence_role"), "direct")).lower()
    if role not in ROLES:
        role = "direct"

    if not claim_text:
        issues.append({"kind": "empty_claim", "severity": "high", "detail": f"claim #{index}"})
        return None, issues
    if not quote:
        issues.append({"kind": "missing_quote", "severity": "high", "detail": claim_text[:80]})

    if quote:
        if unit_id and unit_id in units_by_id:
            declared = _flat(units_by_id[unit_id].get("text") or "")
            if _flat(quote) not in declared:
                found, _ = _find_unit_for_quote(quote, chunk, units_by_id)
                if found:
                    issues.append({
                        "kind": "unit_repaired", "severity": "low",
                        "detail": f"quote found in {found}, declared {unit_id}",
                    })
                    unit_id = found
                else:
                    issues.append({
                        "kind": "quote_not_in_declared_unit", "severity": "high",
                        "detail": claim_text[:80],
                    })
        else:
            found, _ = _find_unit_for_quote(quote, chunk, units_by_id)
            if found:
                unit_id = found
            else:
                issues.append({"kind": "quote_not_found", "severity": "high", "detail": claim_text[:80]})

    claim_type = _text(_first(raw, ("claim_type", "type"), "empirical")).lower()
    claim_type = TYPE_ALIASES.get(claim_type, claim_type)
    if claim_type not in TYPE_VALUES:
        issues.append({"kind": "unknown_claim_type", "severity": "low", "detail": claim_type})
        claim_type = "empirical"

    try:
        confidence = float(raw.get("confidence", 0.7))
    except (TypeError, ValueError):
        confidence = 0.7
        issues.append({"kind": "bad_confidence", "severity": "low", "detail": str(raw.get("confidence"))})
    confidence = max(0.0, min(1.0, confidence))

    claim = {
        "claim_id": f"a{index:04d}",
        "claim": claim_text,
        "subject": subject,
        "relation": relation,
        "object": obj,
        "claim_type": claim_type,
        "qualifiers": normalise_qualifiers(raw.get("qualifiers")),
        "evidence": {
            "unit_id": unit_id,
            "quote": quote,
            "role": role,
        },
        "chunk_id": chunk.get("chunk_id"),
        "confidence": round(confidence, 3),
        "confidence_basis": _text(raw.get("confidence_basis")),
        "uncertainty": _list(raw.get("uncertainty")),
    }
    if not subject or not obj:
        issues.append({"kind": "missing_subject_or_object", "severity": "medium", "detail": claim_text[:80]})
    return claim, issues


def apply_answer(chunk, answer, units_by_id, start_index=1):
    """Parse one chunk answer into claims.  Returns (claims, issues)."""
    if isinstance(answer, str):
        payload = extract_json(answer)
    else:
        payload = answer
    if isinstance(payload, dict):
        raw_claims = payload.get("claims") or payload.get("assertions") or payload.get("items") or []
    elif isinstance(payload, list):
        raw_claims = payload
    else:
        raise ValueError("answer is not a JSON object or list")

    claims = []
    issues = []
    for offset, raw in enumerate(raw_claims):
        claim, claim_issues = normalise_claim(raw, chunk, units_by_id, start_index + offset)
        issues.extend(claim_issues)
        if claim is not None:
            claims.append(claim)
    return claims, issues
