"""Decide which library records describe the same work — with evidence, and with refusals.

The ladder is deliberately ordered from strongest to weakest evidence:

    D1  identical DOI
    D2  preprint vs published version (different DOIs are expected here)
    D3  near-identical title + year/author agreement
    D4  Chinese/English title pair backed by explicit shared metadata

Anything that looks similar but lacks the evidence is recorded in ``refused`` together with
the reason, so a reviewer can see the merges we deliberately did NOT make.
"""
from __future__ import annotations

import re
import unicodedata

CJK_RE = re.compile(r"[\u3400-\u9fff]")
STOPWORDS = {
    "a", "an", "the", "of", "for", "and", "or", "in", "on", "with", "to", "by", "from", "at",
    "as", "is", "are", "be", "via", "using", "based", "study", "analysis", "new", "novel",
    "toward", "towards", "into", "their", "its", "this", "these", "we", "our",
}
PREPRINT_HOST_RE = re.compile(r"arxiv|biorxiv|medrxiv|ssrn|research\s*square|chemrxiv|techrxiv|preprints\.org|psyarxiv", re.I)


def tokens(value):
    text = unicodedata.normalize("NFKC", value or "").lower()
    text = re.sub(r"[^\w\u3400-\u9fff]+", " ", text)
    words = [w for w in text.split() if len(w) > 1 and w not in STOPWORDS]
    if CJK_RE.search(text):
        cjk = "".join(ch for ch in text if CJK_RE.match(ch))
        words.extend(cjk[i:i + 2] for i in range(max(0, len(cjk) - 1)))
    return words


def jaccard(a, b):
    set_a, set_b = set(a), set(b)
    if not set_a or not set_b:
        return 0.0
    return len(set_a & set_b) / len(set_a | set_b)


def dice(a, b):
    set_a, set_b = set(a), set(b)
    if not set_a or not set_b:
        return 0.0
    return 2 * len(set_a & set_b) / (len(set_a) + len(set_b))


def title_similarity(left, right):
    """Return (score, metric) using the metric that fits the script of the titles."""
    a, b = left or "", right or ""
    if not a or not b:
        return 0.0, "none"
    cjk_a, cjk_b = bool(CJK_RE.search(a)), bool(CJK_RE.search(b))
    if cjk_a and cjk_b:
        return dice(tokens(a), tokens(b)), "dice-cjk"
    return jaccard(tokens(a), tokens(b)), "jaccard"


def author_families(record):
    families = set()
    for author in record.get("authors") or []:
        family = (author.get("family") or author.get("name") or "").strip().lower()
        family = re.sub(r"[^\w\u3400-\u9fff]+", "", family)
        if family:
            families.add(family)
    return families


def norm_container(value):
    text = unicodedata.normalize("NFKC", value or "").lower()
    text = re.sub(r"[^\w\u3400-\u9fff]+", "", text)
    return text


def _versions_of(record):
    if record.get("preprint"):
        return True
    return record.get("type") == "preprint" or bool(PREPRINT_HOST_RE.search(f"{record.get('container','')} {record.get('url','')}"))


class Union:
    def __init__(self, size):
        self.parent = list(range(size))

    def find(self, index):
        while self.parent[index] != index:
            self.parent[index] = self.parent[self.parent[index]]
            index = self.parent[index]
        return index

    def union(self, left, right):
        root_left, root_right = self.find(left), self.find(right)
        if root_left != root_right:
            self.parent[root_right] = root_left


def _pick_primary(members):
    """Primary record: most complete, published version preferred over preprint."""
    def score(record):
        filled = sum(1 for field in ("title", "year", "container", "volume", "pages", "doi", "authors")
                     if record.get(field))
        return (0 if _versions_of(record) else 1, filled, len(str(record.get("title") or "")))
    return max(members, key=score)


def merge_fields(members):
    """Field-by-field choice, recorded so a reviewer can see where each value came from."""
    primary = _pick_primary(members)
    choices = {}
    merged = dict(primary)
    merged["issues"] = []
    for field in ("title", "title_zh", "title_en", "container", "volume", "issue", "pages",
                  "doi", "url", "publisher"):
        value = primary.get(field) or ""
        source = primary["rid"] if value else ""
        if not value:
            for member in members:
                if member.get(field):
                    value, source = member[field], member["rid"]
                    break
        merged[field] = value
        if source:
            choices[field] = source
    if not merged.get("year"):
        for member in members:
            if member.get("year"):
                merged["year"], choices["year"] = member["year"], member["rid"]
                break
    authors, author_source = primary.get("authors") or [], primary["rid"]
    if not authors:
        for member in members:
            if member.get("authors"):
                authors, author_source = member["authors"], member["rid"]
                break
    merged["authors"] = authors
    if authors:
        choices["authors"] = author_source
    merged["merged_from"] = [m["rid"] for m in members]
    merged["preprint"] = all(_versions_of(m) for m in members)
    merged["field_choices"] = choices
    return merged


def cluster(records):
    """Group records into works.  Returns groups, merges and the refusals we made."""
    size = len(records)
    union = Union(size)
    evidence = {}

    def link(i, j, rule, confidence, detail):
        key = (min(i, j), max(i, j))
        if key in evidence:
            return
        evidence[key] = {"rule": rule, "confidence": round(confidence, 3), "rationale": detail}
        union.union(i, j)

    # D1 — identical DOI
    by_doi = {}
    for index, record in enumerate(records):
        doi = (record.get("doi") or "").lower()
        if not doi:
            continue
        if doi in by_doi:
            link(by_doi[doi], index, "D1-doi", 1.0, f"same DOI {doi}")
        else:
            by_doi[doi] = index

    # D2 — preprint / published version (different DOIs are expected)
    warned_pairs = set()
    for i in range(size):
        for j in range(i + 1, size):
            if union.find(i) == union.find(j):
                continue
            left, right = records[i], records[j]
            if _versions_of(left) == _versions_of(right):
                continue
            score, metric = title_similarity(left.get("title"), right.get("title"))
            families_left, families_right = author_families(left), author_families(right)
            if score >= 0.80 and families_left & families_right:
                years = [y for y in (left.get("year"), right.get("year")) if y]
                if len(years) < 2 or abs(int(years[0]) - int(years[1])) <= 2:
                    link(i, j, "D2-version", score,
                         f"{metric}={score:.2f} and shared author, one side is a preprint host")

    # D3 — near-identical title with agreeing metadata
    for i in range(size):
        for j in range(i + 1, size):
            if union.find(i) == union.find(j):
                continue
            left, right = records[i], records[j]
            score, metric = title_similarity(left.get("title"), right.get("title"))
            if score < 0.90:
                continue
            years = [y for y in (left.get("year"), right.get("year")) if y]
            year_ok = len(years) < 2 or abs(int(years[0]) - int(years[1])) <= 1
            families_left, families_right = author_families(left), author_families(right)
            author_ok = bool(families_left & families_right) or not (families_left and families_right)
            if year_ok and author_ok:
                link(i, j, "D3-title", score,
                     f"{metric}={score:.2f} title match with compatible year/author")
            else:
                warned_pairs.add(((i, j), "D3-title", "year_gap" if not year_ok else "author_mismatch"))

    # D4 — Chinese/English pair only with explicit shared metadata
    for i in range(size):
        for j in range(i + 1, size):
            if union.find(i) == union.find(j):
                continue
            left, right = records[i], records[j]
            if not ((left.get("title_zh") and right.get("title_en")) or (right.get("title_zh") and left.get("title_en"))):
                continue
            families_left, families_right = author_families(left), author_families(right)
            same_author = bool(families_left & families_right)
            same_year = left.get("year") and left.get("year") == right.get("year")
            same_pages = left.get("pages") and left.get("pages") == right.get("pages")
            same_vi = (left.get("volume") and left.get("volume") == right.get("volume")
                       and left.get("issue") == right.get("issue"))
            if same_author and same_year and (same_pages or same_vi):
                link(i, j, "D4-bilingual", 0.95,
                     "Chinese and English title pair share author, year and volume/pages")
            else:
                warned_pairs.add(((i, j), "D4-bilingual", "insufficient_shared_metadata"))

    # refusals: similar-looking pairs that the guards kept apart
    refusals = []
    for i in range(size):
        for j in range(i + 1, size):
            if union.find(i) == union.find(j):
                continue
            left, right = records[i], records[j]
            score, metric = title_similarity(left.get("title"), right.get("title"))
            if score < 0.72:
                continue
            doi_left, doi_right = left.get("doi") or "", right.get("doi") or ""
            reason, detail = None, ""
            if doi_left and doi_right and doi_left != doi_right and not (_versions_of(left) != _versions_of(right) and score >= 0.80):
                reason, detail = "different_doi", f"{doi_left} vs {doi_right}"
            elif author_families(left) and author_families(right) and not (author_families(left) & author_families(right)):
                reason, detail = "author_mismatch", "no shared author family"
            elif left.get("year") and right.get("year") and abs(int(left["year"]) - int(right["year"])) > 2:
                reason, detail = "year_gap", f"{left['year']} vs {right['year']}"
            else:
                reason, detail = "below_merge_threshold", f"{metric}={score:.2f} (<0.90)"
            refusals.append({"a": left["rid"], "b": right["rid"],
                             "a_title": left.get("title"), "b_title": right.get("title"),
                             "similarity": round(score, 3), "rule_not_applied": "D3-title",
                             "reason": reason, "detail": detail})

    # build groups
    groups = {}
    for index in range(size):
        groups.setdefault(union.find(index), []).append(index)
    works, merges = [], []
    for group_index, member_indexes in enumerate(sorted(groups.values(), key=lambda g: min(g))):
        members = [records[i] for i in sorted(member_indexes)]
        work_id = f"w{group_index + 1:03d}"
        if len(members) == 1:
            single = dict(members[0])
            single["work_id"] = work_id
            single["merged_from"] = [single["rid"]]
            single["field_choices"] = {}
            works.append(single)
            continue
        merged = merge_fields(members)
        merged["work_id"] = work_id
        works.append(merged)
        pairs = [key for (i, j), key in
                 (((min(a["rid"], b["rid"]), max(a["rid"], b["rid"])), None)
                  for a in members for b in members if a is not b)]
        applied = []
        for first in members:
            for second in members:
                if first is second:
                    continue
                key = (records.index(first), records.index(second))
                key = (min(key), max(key))
                if key in evidence and evidence[key] not in applied:
                    applied.append(evidence[key])
        merges.append({"work_id": work_id, "members": [m["rid"] for m in members],
                       "titles": [m.get("title") for m in members],
                       "rules": sorted({e["rule"] for e in applied}),
                       "evidence": applied,
                       "field_choices": merged["field_choices"]})

    issues = []
    for record in records:
        if len([w for w in works if record["rid"] in w.get("merged_from", [])]) > 1:
            issues.append({"kind": "record_in_two_works", "detail": record["rid"], "severity": "high"})
    # same author, different paper — worth naming so nobody "fixes" it by merging
    seen_pairs = {(r.get("a"), r.get("b")) for r in refusals}
    owner = {}
    for work in works:
        for rid in work.get("merged_from") or []:
            owner[rid] = work["work_id"]
    for i in range(len(records)):
        for j in range(i + 1, len(records)):
            left, right = records[i], records[j]
            if owner.get(left.get("rid")) == owner.get(right.get("rid")):
                continue
            key = (left.get("rid"), right.get("rid"))
            if key in seen_pairs:
                continue
            shared = author_families(left) & author_families(right)
            if not shared:
                continue
            years = [y for y in (left.get("year"), right.get("year")) if y]
            if len(years) == 2 and abs(int(years[0]) - int(years[1])) < 1:
                continue
            score, _ = title_similarity(left.get("title"), right.get("title"))
            refusals.append({"a": left["rid"], "b": right["rid"], "a_title": left.get("title"),
                             "b_title": right.get("title"), "similarity": round(score, 3),
                             "rule_not_applied": "D3-title",
                             "reason": "same author, different work",
                             "detail": f"shared author {sorted(shared)[0]}"})
            seen_pairs.add(key)

    return {"works": works, "merges": merges, "refused": refusals, "issues": issues,
            "stats": {"records": len(records), "works": len(works), "merged_away": len(records) - len(works),
                      "refused": len(refusals)}}


def work_by_id(works):
    return {work["work_id"]: work for work in works}
