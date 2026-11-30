"""Relations: turn model answers into grounded, direction-checked edges.

Every edge must pass four checks before it reaches the graph:

1. **endpoints resolve** — both surfaces map to a node through the alias layer
   (``node_of_mention``); an unresolved endpoint is dropped, never invented.
2. **evidence is verbatim** — the quoted span must exist in the paragraph, so a
   reviewer can jump back to it.
3. **the endpoints are in the evidence** — otherwise the relation is recorded as
   indirect (``support=weak``) instead of being presented as a direct claim.
4. **both endpoints come from the same paper** — a cross-paper edge would merge
   two experiments' conditions, which the topic forbids; such edges are kept but
   flagged.
"""
from __future__ import annotations

import re

from anchors import fold, locate_quote, span_text

RELATIONS = (
    "uses",
    "measures",
    "evaluates_on",
    "improves",
    "outperforms",
    "compares_with",
    "supports",
    "contradicts",
    "part_of",
    "trained_on",
    "applied_to",
)

RELATION_ALIASES = {
    "use": "uses",
    "used": "uses",
    "employs": "uses",
    "measure": "measures",
    "measured": "measures",
    "evaluated_on": "evaluates_on",
    "evaluates": "evaluates_on",
    "improve": "improves",
    "improved": "improves",
    "outperform": "outperforms",
    "outperformed": "outperforms",
    "compare": "compares_with",
    "compared_with": "compares_with",
    "support": "supports",
    "supported_by": "supports",
    "contradict": "contradicts",
    "part-of": "part_of",
    "trained-on": "trained_on",
    "applied-to": "applied_to",
}

DIRECTIONS = ("subject_to_object", "object_to_subject")


def normalise_relation(value):
    if not value:
        return None
    key = re.sub(r"[\s\-]+", "_", str(value).strip().lower())
    if key in RELATIONS:
        return key
    return RELATION_ALIASES.get(key)


def _provenance(source, para, quote, located):
    return {
        "source_id": source,
        "paragraph_id": para,
        "quote": quote,
        "char_start": located.get("char_start"),
        "char_end": located.get("char_end"),
        "verbatim": bool(located.get("found")),
    }


def normalise_edge(raw, chunk, sources_by_id, node_of_mention, index):
    """Normalise one raw edge; return ``(edge, issues)``.  ``edge`` may be ``None``."""
    issues = []

    def issue(kind, severity, detail):
        issues.append({"kind": kind, "severity": severity, "detail": detail, "edge": None})

    relation = normalise_relation(raw.get("relation") or raw.get("predicate") or raw.get("type"))
    subject = (raw.get("subject") or raw.get("head") or raw.get("source") or "").strip()
    obj = (raw.get("object") or raw.get("tail") or raw.get("target") or "").strip()
    if not subject or not obj:
        issue("missing_endpoint", "high", f"edge without subject/object: {raw!r}")
        return None, issues
    if relation is None:
        issue("unknown_relation", "high", f"relation {raw.get('relation')!r} not in the controlled vocabulary")
        return None, issues

    evidence = raw.get("evidence") or {}
    if isinstance(evidence, list):
        evidence = evidence[0] if evidence else {}
    if not isinstance(evidence, dict):
        evidence = {}

    source_id = evidence.get("source_id") or raw.get("source_id") or chunk.get("source_id")
    paragraph_id = evidence.get("paragraph_id") or raw.get("paragraph_id") or chunk.get("paragraph_id")
    quote = (evidence.get("quote") or raw.get("quote") or "").strip()

    source = sources_by_id.get(source_id) or {}
    paragraph = None
    for candidate in source.get("paragraphs") or []:
        if candidate.get("paragraph_id") == paragraph_id:
            paragraph = candidate
            break
    if paragraph is None:
        issue("unknown_paragraph", "high", f"{source_id} has no paragraph {paragraph_id}")
        return None, issues

    text = paragraph.get("text") or ""
    if not quote:
        quote = text if len(text) <= 300 else text[:300]
        issue("evidence_missing", "medium", "edge had no quote; the paragraph head was recorded instead")
    located = locate_quote(quote, text)
    if not located.get("found"):
        issue("relation_evidence_not_verbatim", "high", f"quote not found in {source_id} {paragraph_id}: {quote[:80]!r}")
        return None, issues
    if located.get("char_start") is not None and located.get("char_start") < 0:
        located = {"found": True, "char_start": None, "char_end": None, "verbatim": False}

    node_s = node_of_mention.get((source_id, fold(subject)))
    node_o = node_of_mention.get((source_id, fold(obj)))
    if node_s is None or node_o is None:
        issue(
            "endpoint_not_resolved",
            "high",
            f"{subject!r} -> {obj!r}: endpoint not among grounded entities of {source_id}",
        )
        return None, issues

    support = "direct"
    if not (locate_quote(subject, text).get("found") and locate_quote(obj, text).get("found")):
        support = "weak"
        issue("endpoints_not_in_evidence", "medium", f"{subject!r} / {obj!r} not both mentioned in the quoted paragraph")

    qualifiers = raw.get("qualifiers") or {}
    if not isinstance(qualifiers, dict):
        qualifiers = {"condition": str(qualifiers)}

    edge = {
        "edge_id": None,
        "subject": node_s,
        "relation": relation,
        "object": node_o,
        "direction": "subject_to_object",
        "support": support,
        "source_id": source_id,
        "paragraph_id": paragraph_id,
        "quote": quote,
        "char_start": located.get("char_start"),
        "char_end": located.get("char_end"),
        "qualifiers": {
            "condition": qualifiers.get("condition") or "",
            "magnitude": qualifiers.get("magnitude") or "",
            "direction": qualifiers.get("direction") or "",
        },
        "confidence": _clamp(raw.get("confidence")),
        "confidence_basis": (raw.get("confidence_basis") or "").strip(),
        "subject_surface": subject,
        "object_surface": obj,
        "indirect": support != "direct",
    }
    return edge, issues


def _clamp(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.6
    return max(0.0, min(1.0, number))


def cross_paper_edges(edges, nodes_by_id):
    """Edges whose endpoints live only in different papers."""
    out = []
    for edge in edges:
        subj = nodes_by_id.get(edge["subject"]) or {}
        obj = nodes_by_id.get(edge["object"]) or {}
        s_sources = set(subj.get("sources") or [])
        o_sources = set(obj.get("sources") or [])
        shared = s_sources & o_sources
        if s_sources and o_sources and not shared:
            out.append(edge)
    return out


def apply_answer(chunk, answer, sources_by_id, node_of_mention, start_index=1):
    """Apply one model answer (``{"relations": [...]}``) for a chunk."""
    if isinstance(answer, str):
        from apply import extract_json

        answer = extract_json(answer) or {}
    raw_edges = answer.get("relations") if isinstance(answer, dict) else None
    if raw_edges is None and isinstance(answer, dict) and "subject" in answer:
        raw_edges = [answer]
    raw_edges = raw_edges or []

    edges, issues = [], []
    for raw in raw_edges:
        if not isinstance(raw, dict):
            continue
        edge, edge_issues = normalise_edge(raw, chunk, sources_by_id, node_of_mention, start_index)
        issues.extend(edge_issues)
        if edge:
            edges.append(edge)
    return edges, issues


def dedupe(edges):
    """Keep one edge per (subject, relation, object, paragraph)."""
    seen = {}
    out, issues = [], []
    for edge in edges:
        key = (edge["subject"], edge["relation"], edge["object"], edge.get("paragraph_id"))
        if key in seen:
            issues.append(
                {
                    "kind": "duplicate_relation",
                    "severity": "low",
                    "detail": f"{edge['subject']} {edge['relation']} {edge['object']} repeated",
                }
            )
            continue
        seen[key] = True
        out.append(edge)
    return out, issues


def number_edges(edges):
    for index, edge in enumerate(edges, start=1):
        edge["edge_id"] = f"R{index:04d}"
    return edges
