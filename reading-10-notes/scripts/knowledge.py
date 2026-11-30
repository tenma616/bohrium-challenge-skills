"""Knowledge items: normalise, merge, conflict-check, render.

A knowledge item is an atomic, searchable statement: one term, one statement, one
or more evidence quotes.  Items are merged by normalised term so that the same
concept met in Methods and in Discussion becomes one entry with both anchors.
"""

from __future__ import annotations

import re

from notes import normalise_evidence, KP_KINDS

CJK = re.compile("[\u4e00-\u9fa5]")
_PUNCT = re.compile(r"[\s\u3000\"'`“”‘’()\[\]{}<>《》,.;:!?。，、；：！？·…\-–—_/\\|]+")


def norm_term(term):
    text = (term or "").strip().lower()
    text = _PUNCT.sub(" ", text)
    text = " ".join(text.split())
    if not CJK.search(text):
        if text.endswith("ies") and len(text) > 4:
            text = text[:-3] + "y"
        elif text.endswith("ses") and len(text) > 4:
            text = text[:-2]
        elif text.endswith("s") and len(text) > 3 and not text.endswith("ss"):
            text = text[:-1]
    return text


def normalise_items(raw_items, section_id, chunk_id=None):
    out = []
    for item in raw_items or []:
        if not isinstance(item, dict):
            continue
        term = " ".join(str(item.get("term") or "").split())[:120]
        statement = " ".join(str(item.get("statement") or "").split())[:600]
        if not term and not statement:
            continue
        kind = str(item.get("kind") or "concept").strip().lower()
        if kind not in KP_KINDS:
            kind = "concept"
        aliases = [a for a in item.get("aliases") or [] if isinstance(a, str)]
        aliases = [a.strip() for a in aliases if a.strip()][:6]
        ev = item.get("evidence")
        evidence = normalise_evidence([ev] if isinstance(ev, dict) else ev)
        out.append({
            "kind": kind,
            "term": term,
            "aliases": aliases,
            "statement": statement,
            "section_id": section_id,
            "chunk_id": chunk_id,
            "evidence": evidence,
        })
    return out


def merge_items(items):
    """Merge by normalised term; keep the longest statement and union the evidence."""
    merged = []
    by_term = {}
    for item in items:
        key = norm_term(item["term"]) or norm_term(item["statement"])[:40]
        if not key:
            continue
        hit = by_term.get(key)
        if hit is None:
            entry = dict(item)
            entry["merged_from"] = [item["section_id"]] if item.get("section_id") else []
            entry["evidence"] = list(item.get("evidence") or [])
            by_term[key] = entry
            merged.append(entry)
            continue
        if len(item.get("statement") or "") > len(hit.get("statement") or ""):
            hit["statement"] = item["statement"]
            hit["section_id"] = item.get("section_id") or hit.get("section_id")
        alias_pool = {norm_term(a) for a in hit.get("aliases") or []}
        for alias in item.get("aliases") or []:
            if norm_term(alias) not in alias_pool:
                hit.setdefault("aliases", []).append(alias)
        for ev in item.get("evidence") or []:
            if ev not in hit["evidence"]:
                hit["evidence"].append(ev)
        if item.get("section_id") and item["section_id"] not in hit["merged_from"]:
            hit["merged_from"].append(item["section_id"])
    for n, entry in enumerate(merged, start=1):
        entry["kp_id"] = "k%03d" % n
        entry["evidence"] = entry["evidence"][:6]
    return merged


def find_conflicts(items):
    """Same term, different statements, at least one of them without evidence."""
    issues = []
    by_term = {}
    for item in items:
        by_term.setdefault(norm_term(item.get("term") or ""), []).append(item)
    for term, group in by_term.items():
        if len(group) < 2 or not term:
            continue
        statements = {norm_term(i.get("statement"))[:80] for i in group if i.get("statement")}
        if len(statements) > 1 and any(not i.get("evidence") for i in group):
            issues.append({"kind": "kp_conflict", "severity": "medium", "term": term,
                           "detail": "%d statements disagree for %r and one has no evidence"
                                     % (len(statements), term)})
    return issues


def to_markdown(items):
    lines = ["| id | kind | term | statement | anchors |", "|---|---|---|---|---|"]
    for item in items:
        anchors = ", ".join("[p%s | %s]" % (ev["page"], ev["block_id"]) for ev in item.get("evidence") or [])
        statement = (item.get("statement") or "").replace("|", "\\|")
        lines.append("| %s | %s | %s | %s | %s |"
                     % (item["kp_id"], item["kind"], (item.get("term") or "").replace("|", "\\|"),
                        statement, anchors))
    return "\n".join(lines)


def stats(items):
    by_kind = {}
    for item in items:
        by_kind[item["kind"]] = by_kind.get(item["kind"], 0) + 1
    return {"items": len(items), "by_kind": by_kind,
            "without_evidence": sum(1 for i in items if not i.get("evidence")),
            "merged": sum(1 for i in items if len(i.get("merged_from") or []) > 1)}
