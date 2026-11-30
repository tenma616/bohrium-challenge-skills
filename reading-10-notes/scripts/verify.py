"""Deterministic verification of notes against the source document.

Nothing here trusts the model.  Each check answers a question a human reviewer would
ask: is every section covered, does every quote exist at the cited page and block,
does every number come from the paper, is the note specific to this section rather
than a generic template.
"""

from __future__ import annotations

import re
import unicodedata

_CJK = re.compile("[\u4e00-\u9fa5]")
_WORD = re.compile(r"[A-Za-z][A-Za-z'\-]{2,}|[\u4e00-\u9fa5]{2,}")
_NUMBER = re.compile(r"(?<![\w.])[-+]?\d+(?:[.,]\d+)*(?:\s?[×x]\s?10\^?[-+]?\d+)?\s?%?")
_TEMPLATE_WORDS = (
    "this paper", "this study", "in this section", "the authors", "we",
    "本文", "该研究", "作者", "本节", "综上所述", "总体而言",
)


def norm_text(text):
    text = unicodedata.normalize("NFKC", text or "")
    text = text.replace("\u00ad", "").replace("\u200b", "")
    return " ".join(text.split()).lower()


def block_index(doc_info):
    index = {}
    for page in doc_info.get("pages", []) or []:
        page_no = page.get("page") or page.get("page_no") or 1
        for block in page.get("blocks", []) or []:
            bid = block.get("block_id")
            if not bid:
                continue
            index[bid] = {"page": page_no, "text": block.get("text") or "",
                          "norm": norm_text(block.get("text") or ""),
                          "role": block.get("role")}
    return index


def _quote_pieces(quote):
    pieces = [p.strip() for p in re.split(r"…|\.\.\.|\u2026", quote) if p.strip()]
    return pieces or [quote]


def check_anchor(ev, index):
    """Return an issue dict when the quote cannot be located at the cited block."""
    bid = ev.get("block_id")
    hit = index.get(bid)
    if not hit:
        return {"kind": "unknown_block", "severity": "high", "page": ev.get("page"),
                "block_id": bid, "detail": "block %s does not exist in the source" % bid}
    if int(ev.get("page") or 0) != hit["page"]:
        return {"kind": "page_mismatch", "severity": "medium", "page": ev.get("page"),
                "block_id": bid,
                "detail": "block %s is on page %s, quote cites page %s"
                          % (bid, hit["page"], ev.get("page"))}
    quote_norm = norm_text(ev.get("quote"))
    if not quote_norm:
        return {"kind": "empty_quote", "severity": "medium", "block_id": bid,
                "detail": "evidence quote is empty"}
    for piece in _quote_pieces(ev.get("quote")):
        if norm_text(piece) not in hit["norm"]:
            return {"kind": "quote_not_found", "severity": "high", "page": ev.get("page"),
                    "block_id": bid,
                    "detail": "quote not found verbatim in block %s: %r"
                              % (bid, piece[:120])}
    return None


def section_source_text(section, index):
    return " ".join(index[b]["text"] for b in section.get("block_ids") or [] if b in index)


def check_numbers(note, section, index):
    source_norm = norm_text(section_source_text(section, index))
    quote_norm = norm_text(" ".join(ev.get("quote", "") for ev in note.get("evidence") or []))
    haystack = source_norm + " " + quote_norm
    issues = []
    seen = set()
    for key in ("purpose", "approach", "results", "conclusions", "data"):
        for match in _NUMBER.finditer(note.get(key) or ""):
            value = match.group(0).strip()
            if value in seen or not any(ch.isdigit() for ch in value):
                continue
            seen.add(value)
            if norm_text(value) not in haystack:
                issues.append({"kind": "number_not_grounded", "severity": "medium",
                               "section_id": section["section_id"], "field": key,
                               "detail": "number %r in %s does not appear in the section source"
                                         % (value, key)})
    for value in note.get("key_numbers") or []:
        digits = re.sub(r"[^\d.]", "", value)
        if digits and norm_text(value) not in haystack and norm_text(digits) not in haystack:
            issues.append({"kind": "key_number_not_grounded", "severity": "medium",
                           "section_id": section["section_id"], "field": "key_numbers",
                           "detail": "key number %r not found in source" % value})
    return issues


def check_specificity(note, section, index):
    """A generic template note reuses words that are not in this section."""
    note_text = " ".join([note.get(k) or "" for k in ("purpose", "approach", "results", "conclusions")]
                         + list(note.get("preconditions") or []) + list(note.get("limitations") or []))
    words = [w.lower() for w in _WORD.findall(note_text)]
    if len(words) < 15:
        return []
    source = norm_text(section_source_text(section, index))
    hits = sum(1 for w in words if norm_text(w) in source)
    ratio = hits / float(len(words))
    if ratio < 0.45:
        return [{"kind": "low_specificity", "severity": "medium", "section_id": section["section_id"],
                 "detail": "only %.0f%% of the note's content words occur in this section" % (ratio * 100)}]
    return []


def check_template_phrases(note, section):
    text = " ".join(str(note.get(k) or "") for k in ("purpose", "approach", "results", "conclusions")).lower()
    hits = [w for w in _TEMPLATE_WORDS if w in text]
    if len(hits) >= 3 and len(text) < 400:
        return [{"kind": "template_phrasing", "severity": "low", "section_id": section["section_id"],
                 "detail": "note reads like a generic template (%s)" % ", ".join(hits)}]
    return []


def check_card(card, index):
    issues = []
    if not card:
        return [{"kind": "card_missing", "severity": "high", "detail": "no paper card produced"}]
    for key in ("research_question", "data", "method_conditions", "main_findings", "limitations"):
        value = card.get(key)
        if not value:
            issues.append({"kind": "card_missing_field", "severity": "medium",
                           "detail": "card.%s is empty" % key})
    for ev in card.get("evidence") or []:
        issue = check_anchor(ev, index)
        if issue:
            issue["where"] = "card"
            issues.append(issue)
    return issues


def run(doc_info, sections, notes_by_section, card, knowledge_items, threshold=0.8):
    index = block_index(doc_info)
    issues = []
    covered = 0
    anchor_total = anchor_bad = 0

    for section in sections:
        sid = section["section_id"]
        note = notes_by_section.get(sid)
        has_prose = any(note.get(k) for k in ("purpose", "approach", "results", "conclusions")) if note else False
        if not note or not (has_prose or note.get("auto")):
            issues.append({"kind": "section_not_covered", "severity": "high", "section_id": sid,
                           "detail": "section %s has no note" % sid})
            continue
        covered += 1
        for ev in note.get("evidence") or []:
            anchor_total += 1
            issue = check_anchor(ev, index)
            if issue:
                anchor_bad += 1
                issue["section_id"] = sid
                issues.append(issue)
        if note.get("auto"):
            # a metadata note (front matter) has no prose to judge; its anchors still count
            continue
        issues.extend(check_numbers(note, section, index))
        issues.extend(check_specificity(note, section, index))
        issues.extend(check_template_phrases(note, section))
        if not note.get("evidence"):
            issues.append({"kind": "no_evidence", "severity": "high", "section_id": sid,
                           "detail": "section %s cites nothing" % sid})

    issues.extend(check_card(card, index))

    for item in knowledge_items or []:
        if not item.get("evidence"):
            issues.append({"kind": "kp_without_evidence", "severity": "low",
                           "kp_id": item.get("kp_id"), "detail": "knowledge item has no anchor"})
        for ev in item.get("evidence") or []:
            anchor_total += 1
            issue = check_anchor(ev, index)
            if issue:
                anchor_bad += 1
                issue["kp_id"] = item.get("kp_id")
                issues.append(issue)

    coverage = covered / float(len(sections)) if sections else 0.0
    anchor_validity = 1.0 - (anchor_bad / float(anchor_total)) if anchor_total else 0.0
    weights = {"high": 3.0, "medium": 1.0, "low": 0.4}
    penalty = sum(weights.get(i.get("severity"), 1.0) for i in issues)
    base = max(1, len(sections))
    score = max(0.0, 1.0 - penalty / (3.0 * base))
    if coverage < 1.0:
        score *= 0.6 + 0.4 * coverage
    score = round(score, 3)

    by_kind = {}
    for issue in issues:
        by_kind[issue["kind"]] = by_kind.get(issue["kind"], 0) + 1
    summary = {
        "sections": len(sections), "covered": covered,
        "coverage": round(coverage, 3),
        "anchors": anchor_total, "anchor_validity": round(anchor_validity, 3),
        "issues": len(issues), "by_kind": by_kind,
        "by_severity": {sev: sum(1 for i in issues if i.get("severity") == sev)
                        for sev in ("high", "medium", "low")},
        "knowledge_items": len(knowledge_items or []),
        "score": score, "threshold": threshold, "passed": score >= threshold,
    }
    return {"summary": summary, "issues": issues[:400]}
