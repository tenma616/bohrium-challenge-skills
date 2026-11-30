"""Map each contribution statement to the place in the paper that actually shows it.

A contribution that cannot be pointed at a figure, table or results item is not
dropped and not silently reworded: it is kept and marked `author_judgment`, which
is exactly the status the reader needs to see.
"""
from __future__ import annotations

import re

from materials import numbers_in, sentences

CLAIM_RE = re.compile(
    r"\b(we (?:propose|present|introduce|develop|design|show|demonstrate|report|achieve|"
    r"reduce|improve|find)|this (?:paper|work) (?:proposes|presents|introduces|shows))\b", re.I)
FIG_RE = re.compile(r"\b(?:Fig(?:ure)?\.?|图)\s*(\d+[A-Za-z]?)", re.I)
TAB_RE = re.compile(r"\b(?:Table|表)\s*(\d+[A-Za-z]?)", re.I)
SETTING_WORDS = re.compile(r"\b(low-cost|urban|rural|indoor|outdoor|real-time|embedded|"
                           r"single-frequency|multi-constellation|dataset|simulat\w+)\b", re.I)
RESULT_WORDS = re.compile(r"\b(results?|experiments?|evaluations?|trials?|measurements?)\b|结果|实验|评估", re.I)


def _tokens(text):
    return {word for word in re.findall(r"[a-z]{4,}", (text or "").lower())}


def _overlap(a, b):
    left, right = _tokens(a), _tokens(b)
    if not left or not right:
        return 0.0
    return len(left & right) / min(len(left), len(right))


def candidates(paper):
    found = list(paper.get("contributions") or [])
    for section in paper.get("sections") or []:
        title = (section.get("title") or "").lower()
        if not any(word in title for word in ("method", "approach", "result", "experiment",
                                              "contribution", "methodology")):
            continue
        for sentence in sentences(section.get("text") or ""):
            if CLAIM_RE.search(sentence) or (numbers_in(sentence) and len(sentence) > 60):
                found.append({"text": sentence, "section": section.get("id"),
                              "section_title": section.get("title")})
    seen, unique = set(), []
    for item in found:
        key = re.sub(r"\W+", "", (item["text"] if isinstance(item, dict) else str(item)).lower())[:120]
        if key in seen:
            continue
        seen.add(key)
        unique.append(item if isinstance(item, dict) else {"text": item, "section": None})
    return unique


def _figure_tables(paper):
    figures = {item["id"].lower(): item for item in paper.get("figures") or []}
    tables = {item["id"].lower(): item for item in paper.get("tables") or []}
    return figures, tables


def build(paper, gaps=None):
    figures, tables = _figure_tables(paper)
    sections = {section["id"]: section for section in paper.get("sections") or []}
    results = paper.get("results") or []
    limitations = paper.get("limitations") or []
    contributions, issues = [], []
    for index, item in enumerate(candidates(paper), start=1):
        text = re.sub(r"\s+", " ", item.get("text") or "").strip()
        evidence, status = [], "author_judgment"
        for number in FIG_RE.findall(text):
            key = f"fig{number}".lower()
            if key in figures:
                evidence.append({"kind": "figure", "id": key, "label": f"Figure {number}",
                                 "caption": figures[key].get("caption", ""),
                                 "found_in_material": True})
            else:
                issues.append({"kind": "figure_missing", "detail": f"Figure {number} cited but not in material",
                               "severity": "high", "cid": f"c{index:02d}"})
        for number in TAB_RE.findall(text):
            key = f"tab{number}".lower()
            if key in tables:
                evidence.append({"kind": "table", "id": key, "label": f"Table {number}",
                                 "caption": tables[key].get("caption", ""),
                                 "found_in_material": True})
            else:
                issues.append({"kind": "table_missing", "detail": f"Table {number} cited but not in material",
                               "severity": "high", "cid": f"c{index:02d}"})
        section = sections.get(item.get("section"))
        if section:
            evidence.append({"kind": "section", "id": section["id"], "label": section["title"],
                             "found_in_material": True})
        for result in results:
            if _overlap(text, result.get("text", "")) >= 0.34:
                evidence.append({"kind": "results", "id": result.get("id", "results"),
                                 "label": f"results item {result.get('id', '')}".strip(),
                                 "quote": result.get("text", ""), "found_in_material": True})
        if any(entry["kind"] in ("figure", "table", "results") for entry in evidence):
            status = "mapped"
        elif section:
            status = "section_only"
        numbers = numbers_in(text)
        support_text = " ".join(str(entry.get("caption") or "") + " " + str(entry.get("quote") or "")
                                for entry in evidence) + " " + (section.get("text") if section else "")
        for number in numbers:
            if number not in support_text:
                issues.append({"kind": "number_not_in_evidence", "detail": number,
                               "severity": "medium", "cid": f"c{index:02d}"})
        scope = []
        has_results = any(entry["kind"] == "results" for entry in evidence)
        for sentence in limitations:
            if not SETTING_WORDS.search(sentence):
                continue
            if _overlap(text, sentence) >= 0.18:
                scope.append(sentence)
            elif has_results and RESULT_WORDS.search(sentence):
                scope.append(sentence)
        scope = scope[:2]
        contributions.append({
            "cid": f"c{index:02d}", "text": text, "evidence": evidence, "status": status,
            "numbers": numbers, "scope": scope, "addresses_gaps": [],
            "supported": status == "mapped" and not any(
                issue["cid"] == f"c{index:02d}" and issue["kind"] == "number_not_in_evidence"
                for issue in issues),
        })
    for gap in gaps or []:
        best, score = None, 0.0
        blob = gap["statement"] + " " + " ".join(item.get("quote", "") for item in gap["evidence"])
        for contribution in contributions:
            value = _overlap(blob, contribution["text"])
            if value > score:
                best, score = contribution, value
        if best is not None and score >= 0.12:
            best["addresses_gaps"].append(gap["gap_id"])
        else:
            issues.append({"kind": "unaddressed_gap", "detail": gap["gap_id"], "severity": "medium"})
    return contributions, issues


def summarise(contributions):
    mapped = sum(1 for item in contributions if item["status"] == "mapped")
    section_only = sum(1 for item in contributions if item["status"] == "section_only")
    judgment = sum(1 for item in contributions if item["status"] == "author_judgment")
    addressed = sum(1 for item in contributions if item["addresses_gaps"])
    return {"contributions": len(contributions), "mapped": mapped, "section_only": section_only,
            "author_judgment": judgment, "addressing_gaps": addressed}
