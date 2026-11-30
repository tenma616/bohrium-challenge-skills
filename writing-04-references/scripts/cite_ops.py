"""Citation numbering, placement and edit operations (work-level).

The invariant this module guarantees: in-text markers and the reference list are both derived
from the *same* ordered list of works, so after any insert/delete/reorder they cannot drift apart.
Works, not raw records, are the unit: duplicates were already merged by ``identity.cluster``.
"""
from __future__ import annotations

import math
import re

import manuscript as ms
from library import norm_title

STOP_TERMS = set("the of and for with from that this these those study results method using based "
                 "paper article we our they their it is are was were be been has have had not can may "
                 "研究 方法 结果 分析 本文 我们 以及 通过 进行 表明".split())


def _terms(text):
    words = re.findall(r"[A-Za-z][A-Za-z\-]+|[\u3400-\u9fff]{2,}", text or "")
    return [w.lower() for w in words if w.lower() not in STOP_TERMS and len(w) > 2]


def bibliography_entries(parsed):
    entries = []
    for block in parsed["blocks"]:
        if block["kind"] != "bibliography":
            continue
        cursor = 0
        for line in block["text"].split("\n"):
            match = re.match(r"^\s*\[(\d{1,4})\]\s*(.+)$", line)
            if match:
                entries.append({"number": int(match.group(1)), "text": match.group(2).strip(),
                                "block_id": block["block_id"],
                                "char_start": block["char_start"] + cursor,
                                "char_end": block["char_start"] + cursor + len(line)})
            cursor += len(line) + 1
    return entries


def resolve_bibliography(parsed, works):
    """Map the delivered list numbers onto works by DOI or title evidence (never by position)."""
    entries = bibliography_entries(parsed)
    number_to_work, issues = {}, []
    for entry in entries:
        best, best_score = None, 0.0
        entry_doi = re.search(r"10\.\d{4,9}/[^\s.]+", entry["text"])
        for work in works:
            if entry_doi and work.get("doi") and entry_doi.group(0).lower() == work["doi"].lower():
                best, best_score = work, 1.0
                break
            score = _title_overlap(entry["text"], norm_title(work.get("title")))
            if score > best_score:
                best, best_score = work, score
        if best is not None and best_score >= 0.55:
            number_to_work[entry["number"]] = best["work_id"]
        else:
            issues.append({"kind": "reference_not_matched", "detail": entry["text"][:120],
                           "number": entry["number"], "severity": "medium"})
    return number_to_work, entries, issues


def _title_overlap(text, record_title):
    blob = norm_title(text)
    if not record_title:
        return 0.0
    if record_title[:60] in blob:
        return 1.0
    words = [w for w in record_title.split() if len(w) > 3]
    if not words:
        return 0.0
    hits = sum(1 for word in words if word in blob)
    return hits / len(words)


def marker_targets(parsed, number_to_work, works_by_id, work_by_rid):
    """Resolve every in-text marker to work ids across numeric / key / author-date styles."""
    resolved, issues = [], []
    by_author_year = {}
    for work in works_by_id.values():
        for author in work.get("authors") or []:
            family = (author.get("family") or "").lower()
            if family:
                by_author_year[(family, str(work.get("year")))] = work["work_id"]
    for sentence in parsed["sentences"]:
        for marker in sentence["markers"]:
            work_ids = []
            if marker["kind"] in ("numeric", "superscript"):
                for number in marker["numbers"]:
                    work_id = number_to_work.get(number)
                    if work_id:
                        work_ids.append(work_id)
                    else:
                        issues.append({"kind": "citation_number_unresolved", "number": number,
                                       "sid": sentence["sid"], "severity": "high"})
            elif marker["kind"] == "key":
                work_id = work_by_rid.get(marker["key"]) or (marker["key"] if marker["key"] in works_by_id else None)
                if work_id:
                    work_ids.append(work_id)
                else:
                    issues.append({"kind": "citation_key_unresolved", "key": marker["key"],
                                   "sid": sentence["sid"], "severity": "high"})
            elif marker["kind"] == "author-date":
                key = (marker["author"].split()[0].lower().strip(",."), str(marker["year"]))
                work_id = by_author_year.get(key)
                if work_id:
                    work_ids.append(work_id)
                else:
                    issues.append({"kind": "citation_author_date_unresolved",
                                   "detail": marker["raw"], "sid": sentence["sid"], "severity": "medium"})
            resolved.append({"sid": sentence["sid"], "marker": marker, "work_ids": work_ids})
    return resolved, issues


def numbering_plan(parsed, resolved, works_by_id):
    """Numeric styles order by first appearance; uncited works are appended and flagged."""
    order, seen = [], set()
    for item in resolved:
        for work_id in item["work_ids"]:
            if work_id not in seen:
                seen.add(work_id)
                order.append(work_id)
    uncited = [work_id for work_id in works_by_id if work_id not in seen]
    uncited.sort(key=lambda work_id: (works_by_id[work_id].get("year") or 9999,
                                      norm_title(works_by_id[work_id].get("title"))))
    order.extend(uncited)
    return {"order": order, "uncited": uncited,
            "number_of": {work_id: index + 1 for index, work_id in enumerate(order)}}


def rewrite_markers(parsed, resolved, plan, works_by_id, style="gbt7714"):
    """Replacements for every in-text marker, formatted for the target style.

    Each ledger entry says why the marker changed: the list is ordered by first mention, so a
    marker must carry the rank of the sentence where its work first appears.  That sentence is
    recorded as evidence so a reviewer can re-derive the number without trusting this function.
    """
    replacements, ledger = [], []
    first_mention = {}
    for item in resolved:
        for work_id in item["work_ids"]:
            first_mention.setdefault(work_id, item["sid"])
    by_sid = {}
    for item in resolved:
        by_sid.setdefault(item["sid"], []).append(item)
    for sentence in parsed["sentences"]:
        items = by_sid.get(sentence["sid"], [])
        if not items:
            continue
        merged = []
        for item in items:
            merged.extend(item["work_ids"])
        if not merged:
            continue
        numbers = [plan["number_of"][work_id] for work_id in merged if work_id in plan["number_of"]]
        if style.startswith("apa"):
            new_text = _author_date_text(merged, works_by_id)
        else:
            new_text = "[" + ms.format_numbers(numbers) + "]"
        first, last = items[0]["marker"], items[-1]["marker"]
        replacements.append({"char_start": sentence["char_start"] + first["char_start"],
                             "char_end": sentence["char_start"] + last["char_end"],
                             "new_text": new_text, "kind": "marker_renumbered",
                             "detail": {"old": [item["marker"]["raw"] for item in items], "new": new_text,
                                        "work_ids": merged}})
        old_numbers = sorted({number for item in items for number in (item["marker"].get("numbers") or [])})
        firsts = {work_id: first_mention.get(work_id) for work_id in merged}
        why = ("the reference list is ordered by first mention, so this marker carries the rank of "
               + ", ".join(f"{work_id} (first at {sid})" for work_id, sid in firsts.items()))
        ledger.append({"op": "renumber", "sid": sentence["sid"],
                       "old": [item["marker"]["raw"] for item in items], "new": new_text,
                       "work_ids": merged, "old_numbers": old_numbers, "new_numbers": numbers,
                       "why": why,
                       "evidence": {"rule": "R1-first-mention", "first_mention": firsts,
                                    "old_numbers": old_numbers, "new_numbers": numbers}})
    return replacements, ledger


def _author_date_text(work_ids, works_by_id):
    pieces = []
    for work_id in work_ids:
        work = works_by_id.get(work_id) or {}
        authors = work.get("authors") or []
        family = (authors[0].get("family") if authors else "") or "Anon"
        if len(authors) > 2:
            family += " et al."
        elif len(authors) == 2:
            second = (authors[1].get("family") or "")
            family += f" & {second}" if second else ""
        pieces.append(f"{family}, {work.get('year') or 'n.d.'}")
    return "(" + "; ".join(pieces) + ")"


def rebuild_reference_block(parsed, plan, works_by_id, style="gbt7714", renderer=None):
    """Replace the delivered bibliography block with a freshly rendered list in plan order."""
    block = next((b for b in parsed["blocks"] if b["kind"] == "bibliography"), None)
    if block is None:
        return None, None
    if renderer is None:
        import styles
        renderer = lambda works, numbered=True: styles.numbered_list(works, style=style, numbered=numbered)  # noqa: E731
    works = [works_by_id[work_id] for work_id in plan["order"] if work_id in works_by_id]
    body = renderer(works, True)
    heading = "References\n\n" if style.startswith("apa") else "参考文献\n\n"
    replacement = {"char_start": block["char_start"], "char_end": block["char_end"],
                   "new_text": heading + body + "\n", "kind": "reference_list_rebuilt",
                   "detail": {"entries": len(works)}}
    return replacement, {"op": "rebuild_references", "entries": len(works),
                         "uncited": plan["uncited"]}


# ---------------------------------------------------------------- placement
def idf_table(works_by_id):
    documents = [set(_terms(f"{w.get('title','')} {w.get('container','')} {w.get('publisher','')}"))
                 for w in works_by_id.values()]
    total = max(1, len(documents))
    counts = {}
    for terms in documents:
        for term in terms:
            counts[term] = counts.get(term, 0) + 1
    return {term: math.log((total + 1) / (count + 0.5)) for term, count in counts.items()}


def place_candidates(sentence, works_by_id, limit=5):
    """Score works against a sentence: IDF cosine over title/venue plus acronym and year hits."""
    idf = idf_table(works_by_id)
    terms = set(_terms(sentence))
    if not terms:
        return []
    acronyms = {token.upper() for token in re.findall(r"\b[A-Z]{2,6}\b", sentence)}
    scored = []
    for work_id, work in works_by_id.items():
        title_terms = set(_terms(f"{work.get('title','')} {work.get('container','')}"))
        if not title_terms:
            continue
        shared = terms & title_terms
        numerator = sum(idf.get(term, 1.0) for term in shared)
        denominator = math.sqrt(sum(idf.get(t, 1.0) for t in terms) * sum(idf.get(t, 1.0) for t in title_terms))
        cosine = numerator / denominator if denominator else 0.0
        acronym_hit = bool(acronyms & {token.upper() for token in title_terms})
        year_hit = bool(work.get("year") and str(work["year"]) in sentence)
        score = cosine + (0.18 if acronym_hit else 0) + (0.05 if year_hit else 0)
        if shared and (acronym_hit or cosine >= 0.18 or len(shared) >= 2):
            scored.append({"work_id": work_id, "score": round(score, 3), "cosine": round(cosine, 3),
                           "shared_terms": sorted(shared)[:8], "acronym_hit": acronym_hit,
                           "title": work.get("title"),
                           "reason": "acronym_in_title" if acronym_hit else "title_term_overlap"})
    scored.sort(key=lambda item: -item["score"])
    return scored[:limit]


def insertion_offset(sentence_text, sentence_start):
    """Put the marker after the clause that carries the claim, not at the paragraph end."""
    text = sentence_text.rstrip()
    end = len(text)
    while end > 0 and text[end - 1] in ms.SENT_END + ".!?":
        end -= 1
    best = end
    breakpoints = [m.start() for m in re.finditer(r"[，,；;]\s*(?=(?:which|while|whereas|but|而|但|同时|因此))", text)]
    breakpoints += [m.start() for m in re.finditer(r"[，,]", text)]
    for position in breakpoints:
        head = text[:position]
        if ms.NUMERIC_CLAIM_RE.search(head) or ms.CLAIM_VERB_RE.search(head) or ms.CLAIM_VERB_CJK_RE.search(head):
            best = position
            break
    return sentence_start + best


def insert_citations(parsed, selected, key_marker=None):
    """selected: [{sid, work_id, ...}] -> replacements inserting a resolvable key marker."""
    key_marker = key_marker or (lambda work_id: f"[@{work_id}]")
    replacements, ledger = [], []
    for item in selected:
        sentence = next((s for s in parsed["sentences"] if s["sid"] == item["sid"]), None)
        if sentence is None:
            continue
        position = insertion_offset(sentence["text"], sentence["char_start"])
        relative = position - sentence["char_start"]
        body = sentence["text"].rstrip()
        tail = body.rstrip(ms.SENT_END + ".!?")
        # a paragraph-end dump would append one marker after the block's last sentence;
        # this writer never does that, so the only two outcomes are the clause boundary
        # and the end of the sentence that states the claim
        placement = "sentence_end" if relative >= len(tail) else "claim_clause"
        replacements.append({"char_start": position, "char_end": position,
                             "new_text": key_marker(item["work_id"]), "kind": "citation_inserted",
                             "detail": {"work_id": item["work_id"], "sid": item["sid"],
                                        "needs_confirmation": item.get("needs_confirmation", True)}})
        ledger.append({"op": "insert_citation", "sid": item["sid"], "work_id": item["work_id"],
                       "needs_confirmation": item.get("needs_confirmation", True),
                       "reason": item.get("reason", ""), "score": item.get("score"),
                       "placement": placement,
                       "why": item.get("why") or item.get("reason") or
                              "the sentence states a claim but carried no citation",
                       "evidence": item.get("evidence") or {"rule": "unspecified"}})
    return replacements, ledger


def delete_markers(parsed, predicate):
    """Remove markers where predicate(marker, sentence) is true."""
    replacements, ledger = [], []
    for sentence in parsed["sentences"]:
        for marker in sentence["markers"]:
            if predicate(marker, sentence):
                replacements.append({"char_start": sentence["char_start"] + marker["char_start"],
                                     "char_end": sentence["char_start"] + marker["char_end"],
                                     "new_text": "", "kind": "citation_deleted",
                                     "detail": {"raw": marker["raw"]}})
                ledger.append({"op": "delete_citation", "sid": sentence["sid"], "old": marker["raw"]})
    return replacements, ledger


SECTION_RE = re.compile(r"^\s{0,3}(#{1,6})\s+(.+)$")


def split_sections(text):
    lines = text.splitlines()
    preamble, sections, current = [], [], None
    for line in lines:
        match = SECTION_RE.match(line)
        if match:
            current = {"title": match.group(2).strip(), "level": len(match.group(1)), "lines": [line]}
            sections.append(current)
        elif current is None:
            preamble.append(line)
        else:
            current["lines"].append(line)
    return ("\n".join(preamble),
            [{"title": s["title"], "level": s["level"], "body": "\n".join(s["lines"])} for s in sections])


def reorder_sections(text, order):
    """Move sections into the requested order; unmentioned sections keep relative position after."""
    preamble, sections = split_sections(text)
    by_title = {section["title"]: section for section in sections}
    ordered, used = [], set()
    for title in order:
        section = by_title.get(title)
        if section is not None and title not in used:
            ordered.append(section)
            used.add(title)
    for section in sections:
        if section["title"] not in used:
            ordered.append(section)
    body = "\n\n".join(section["body"].rstrip("\n") for section in ordered)
    return (preamble.rstrip("\n") + "\n\n" + body + "\n") if preamble.strip() else body + "\n"
