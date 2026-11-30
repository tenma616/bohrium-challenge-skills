"""Terminology locking: candidate extraction, glossary file, prompt table, enforcement.

The glossary is the contract that makes translations consistent across chunks that
are translated in separate model calls.  Deterministic code owns the file; the model
only proposes translations, which are then *locked* with evidence.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re

STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "were", "was", "are", "has",
    "have", "been", "which", "these", "those", "such", "than", "then", "also", "into",
    "their", "there", "where", "when", "while", "using", "used", "use", "can", "may",
    "our", "its", "not", "but", "all", "any", "each", "more", "most", "some", "other",
    "however", "therefore", "thus", "figure", "fig", "table", "equation", "section",
    "et", "al", "figs", "tables", "eq", "supplementary", "data", "study", "results",
    "introduction", "methods", "conclusion", "abstract", "references", "we", "show",
    "shown", "based", "between", "within", "under", "over", "after", "before",
}

CJK_STOP = {
    "我们", "本文", "可以", "因此", "但是", "如果", "由于", "以及", "进行", "通过",
    "所示", "如表", "如图", "其中", "这个", "这些", "研究", "结果", "方法", "结论",
}

ACRONYM_RE = re.compile(r"\b[A-Z][A-Z0-9]{1,7}s?\b")
CAP_PHRASE_RE = re.compile(r"\b(?:[A-Z][a-z]{2,}|[A-Z]{2,})(?:[ -](?:[A-Z][a-z]{2,}|[A-Z]{2,})){0,3}\b")
CJK_TERM_RE = re.compile(r"[\u4e00-\u9fa5]{2,6}")


def _now():
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()


def empty_glossary(source_lang="en", target_lang="zh"):
    return {"meta": {"source_lang": source_lang, "target_lang": target_lang,
                     "created": _now(), "policy": "locked terms must be used verbatim"},
            "terms": []}


def load(path):
    if not path or not os.path.exists(path):
        return empty_glossary()
    with open(path, "r", encoding="utf-8-sig") as handle:
        data = json.load(handle)
    data.setdefault("meta", {})
    data.setdefault("terms", [])
    return data


def save(glossary, path):
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(glossary, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    return path


def _clean(term):
    return re.sub(r"\s+", " ", term).strip(" \t\n.,;:()[]{}\"'")


def candidates(units, limit=60, min_count=2):
    """Ranked candidate terms from unit text plus headings (model then confirms)."""
    if isinstance(units, dict):
        units = units.get("units", [])
    counts = {}
    headings = set()

    def bump(term, weight=1):
        term = _clean(term)
        if not term:
            return
        low = term.lower()
        if low in STOPWORDS or term in CJK_STOP:
            return
        if len(term) < 3 or len(term) > 60:
            return
        counts[low] = counts.get(low, 0) + weight

    for unit in units:
        text = unit.get("text") or ""
        if unit.get("role") == "heading":
            for phrase in CAP_PHRASE_RE.findall(text):
                headings.add(_clean(phrase).lower())
            for cjk in CJK_TERM_RE.findall(text):
                headings.add(cjk)
        for match in ACRONYM_RE.findall(text):
            bump(match, weight=2)
        for phrase in CAP_PHRASE_RE.findall(text):
            words = phrase.split()
            if len(words) >= 2:
                bump(phrase)
        for cjk in CJK_TERM_RE.findall(text):
            bump(cjk)

    scored = []
    for term, count in counts.items():
        base = term[0].isupper() or ACRONYM_RE.fullmatch(term) is not None
        if count < min_count and not (base and len(term) <= 8):
            continue
        score = count * (1.0 + 0.25 * min(len(term), 24))
        if term in headings:
            score *= 1.4
        scored.append((score, term, count))
    scored.sort(key=lambda item: (-item[0], item[1]))
    out = []
    for score, term, count in scored[:limit]:
        out.append({"source": term, "count": count, "score": round(score, 2),
                    "in_heading": term in headings})
    return out


def merge(glossary, entries, evidence_unit=None):
    """Add or update terms.  entries: [{source, target, kind?, note?}]."""
    existing = {t["source"].lower(): t for t in glossary.get("terms", [])}
    added, updated, rejected = [], [], []
    for entry in entries:
        source = _clean(str(entry.get("source", "")))
        target = str(entry.get("target", "")).strip()
        if not source or not target:
            rejected.append({"entry": entry, "reason": "empty source or target"})
            continue
        key = source.lower()
        if key in existing:
            term = existing[key]
            if term.get("target") != target:
                term.setdefault("variants", [])
                if term["target"] not in term["variants"]:
                    term["variants"].append(term["target"])
                term["target"] = target
                term["locked_at"] = _now()
                updated.append(source)
            if evidence_unit:
                ev = term.setdefault("evidence", [])
                if evidence_unit not in ev:
                    ev.append(evidence_unit)
            continue
        term = {"source": source, "target": target,
                "kind": entry.get("kind") or ("acronym" if ACRONYM_RE.fullmatch(source) else "term"),
                "locked_at": _now(), "variants": [], "evidence": [], "note": entry.get("note", "")}
        if evidence_unit:
            term["evidence"].append(evidence_unit)
        glossary.setdefault("terms", []).append(term)
        existing[key] = term
        added.append(source)
    return {"added": added, "updated": updated, "rejected": rejected}


def mapping(glossary):
    out = {}
    for term in glossary.get("terms", []):
        if term.get("target"):
            out[term["source"]] = term["target"]
    return out


def prompt_table(glossary, max_chars=1500):
    """Compact `source => target` table injected into every translation prompt."""
    lines, total = [], 0
    for term in sorted(glossary.get("terms", []), key=lambda t: -len(t.get("source", ""))):
        if not term.get("target"):
            continue
        line = f"{term['source']} => {term['target']}"
        if total + len(line) + 1 > max_chars:
            break
        lines.append(line)
        total += len(line) + 1
    return "\n".join(lines)


def find_violations(glossary, source_text, translated_text):
    """Locked source terms present in source must show their target in the translation."""
    violations = []
    low_translation = translated_text or ""
    for term in glossary.get("terms", []):
        source, target = term.get("source"), term.get("target")
        if not source or not target:
            continue
        pattern = re.escape(source)
        if source[:1].isascii():
            pattern = r"(?i)\b" + pattern + r"\b"
        if not re.search(pattern, source_text or ""):
            continue
        if target in low_translation:
            continue
        variants = term.get("variants") or []
        hit = next((v for v in variants if v and v in low_translation), None)
        if hit:
            violations.append({"source": source, "expected": target,
                              "found_variant": hit, "severity": "low"})
        else:
            violations.append({"source": source, "expected": target,
                              "found_variant": None, "severity": "high"})
    return violations


def stats(glossary):
    terms = glossary.get("terms", [])
    return {"terms": len(terms),
            "locked": sum(1 for t in terms if t.get("locked_at")),
            "with_evidence": sum(1 for t in terms if t.get("evidence")),
            "chars": len(prompt_table(glossary, max_chars=10 ** 9))}
