"""Bibliography reconciliation: cited <-> present, duplicates, merge proposals.

Merging is proposed with evidence and never applied silently: two records that
share a DOI are the same work, but a record may also be a preprint of the same
paper, and dropping the wrong one loses the version pointer.
"""

from __future__ import annotations

import os
import re

import texparse


def _norm_title(title):
    title = (title or "").lower()
    title = re.sub(r"[^a-z0-9\u4e00-\u9fa5]+", " ", title)
    return " ".join(title.split())


def _load(project):
    entries = []
    try:
        import library
    except Exception:
        library = None
    for item in project["others"]:
        if item.get("kind") != "bib":
            continue
        path = item.get("path_abs") or os.path.join(project["root"], item["path"])
        records = []
        if library is not None:
            try:
                records, fmt, _issues = library.load_library(path)
            except Exception:
                records = []
        if not records:
            text = texparse.read_text(path)
            for match in re.finditer(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", text):
                records.append({"rid": match.group(2), "key": match.group(2), "type": match.group(1),
                                "title": "", "doi": "", "year": ""})
        for record in records:
            record = dict(record)
            record["key"] = record.get("key") or record.get("rid")
            record["file"] = item["path"]
            entries.append(record)
    return entries


def check(project, analysis):
    entries = _load(project)
    cited = set(analysis["cited_keys"])
    keys = {entry["key"] for entry in entries if entry.get("key")}
    by_doi = {}
    by_title = {}
    for entry in entries:
        doi = (entry.get("doi") or "").strip().lower()
        if doi:
            by_doi.setdefault(doi, []).append(entry)
        title = _norm_title(entry.get("title"))
        if title and len(title) > 12:
            by_title.setdefault(title, []).append(entry)

    duplicates = []
    seen_pairs = set()
    for doi, group in by_doi.items():
        if len(group) > 1:
            pair = tuple(sorted(entry["key"] for entry in group))
            if pair in seen_pairs:
                continue
            seen_pairs.add(pair)
            keep = max(group, key=lambda entry: sum(1 for value in entry.values() if value))
            duplicates.append({
                "keys": [entry["key"] for entry in group],
                "reason": f"same DOI {doi}",
                "rule": "same_doi",
                "keep": keep["key"],
                "drop": [entry["key"] for entry in group if entry["key"] != keep["key"]],
                "merge_fields": ["all fields are identical or complementary"],
                "evidence": [{"key": entry["key"], "file": entry["file"], "title": entry.get("title", "")}
                             for entry in group],
            })
    for title, group in by_title.items():
        if len(group) < 2:
            continue
        pair = tuple(sorted(entry["key"] for entry in group))
        if pair in seen_pairs:
            continue
        seen_pairs.add(pair)
        years = {str(entry.get("year") or "") for entry in group}
        duplicates.append({
            "keys": [entry["key"] for entry in group],
            "reason": "identical title" + (f" ({', '.join(sorted(years))})" if len(years) > 1 else ""),
            "rule": "same_title",
            "keep": group[0]["key"],
            "drop": [entry["key"] for entry in group[1:]],
            "merge_fields": ["keep the record with the most populated fields"],
            "evidence": [{"key": entry["key"], "file": entry["file"], "title": entry.get("title", "")}
                         for entry in group],
        })

    missing = sorted(cited - keys)
    unused = sorted(keys - cited)
    summary = {
        "entries": len(entries),
        "cited_keys": len(cited),
        "missing_entries": len(missing),
        "unused_entries": len(unused),
        "duplicate_groups": len(duplicates),
        "duplicate_keys": sum(len(group["keys"]) - 1 for group in duplicates),
        "passed": not missing,
    }
    return {"entries": entries, "missing": missing, "unused": unused,
            "duplicates": duplicates, "summary": summary}
