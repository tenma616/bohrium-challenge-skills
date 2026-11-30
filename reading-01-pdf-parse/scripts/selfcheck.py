"""Self-verification: prove the output against the source before claiming it.

Every check here answers the question a strict reviewer would ask: "where did
this sentence come from, and can I find it again?" Anything that fails is
downgraded in the report instead of being silently shipped.
"""
from __future__ import annotations

import re

from docmodel import normalise, sha256_text

_SPACE_RE = re.compile(r"\s+")


def _squash(text):
    return _SPACE_RE.sub("", normalise(text or ""))


def check_blocks(doc_info, records, markdown):
    """Each block's text must appear (whitespace-insensitively) on its page."""
    page_text = {}
    import pymupdf
    try:
        doc = pymupdf.open(doc_info["path"])
    except Exception:
        doc = None
    try:
        if doc is not None:
            for p in doc:
                page_text[p.number + 1] = _squash(p.get_text("text"))
    finally:
        if doc is not None:
            doc.close()

    failures = []
    for rec in records:
        if rec["role"] == "furniture" or not rec["text"]:
            continue
        haystack = page_text.get(rec["page"], "")
        needle = _squash(rec["text"])
        if not needle:
            continue
        if needle in haystack:
            continue
        # allow single-line blocks to be split across source lines
        parts = [p for p in needle.replace("\n", "").split() if p]
        if parts and all(p in haystack for p in parts):
            continue
        failures.append({
            "block_id": rec["block_id"],
            "page": rec["page"],
            "reason": "text not found on source page",
            "text_preview": rec["text"][:80],
        })
    return failures


def check_evidence(records, markdown):
    """Every anchor printed in the markdown must exist in blocks.jsonl."""
    ids = {r["block_id"] for r in records}
    anchors = set()
    for page, bid in re.findall(r"\[p(\d+) ([^\]\s]+)", markdown):
        anchors.add((int(page), bid))
    missing = [f"p{p} {b}" for p, b in anchors if b not in ids]
    return {"anchors": len(anchors), "missing": missing}


def check_reading_order(records):
    """Inside a column, y must increase; across columns, x must increase."""
    problems = []
    prev = None
    for rec in records:
        if rec["role"] == "furniture" or not rec.get("bbox"):
            continue
        if prev and prev["page"] == rec["page"]:
            px0, py0, px1, py1 = prev["bbox"]
            x0, y0, x1, y1 = rec["bbox"]
            same_column = abs(x0 - px0) < 8 and abs(x1 - px1) < 40
            if same_column and y0 + 1 < py0:
                problems.append({
                    "block_id": rec["block_id"], "page": rec["page"],
                    "reason": f"y went backwards inside a column ({py0} -> {y0})"})
        prev = rec
    return problems


def check_tables(doc_info, tables):
    problems, cells_checked = [], 0
    import pymupdf
    try:
        doc = pymupdf.open(doc_info["path"])
    except Exception:
        doc = None
    vocab = {}
    try:
        if doc is not None:
            for p in doc:
                vocab[p.number + 1] = _squash(p.get_text("text"))
    finally:
        if doc is not None:
            doc.close()
    for t in tables:
        # a table stitched across pages must be verified against every page it came from
        first = t["page"]
        last = t.get("last_page") or first
        hay = "".join(vocab.get(p, "") for p in range(first, last + 1))
        for row in t["rows"]:
            for cell in row:
                if not cell.strip():
                    continue
                cells_checked += 1
                if _squash(cell) not in hay:
                    problems.append({"table_id": t["table_id"], "page": t["page"],
                                     "reason": "cell text not on source page",
                                     "cell": cell[:60]})
        if t["n_rows"] and t["n_cols"] and len(t["rows"]) != t["n_rows"]:
            problems.append({"table_id": t["table_id"], "reason": "row count drifted"})
    return {"cells_checked": cells_checked, "problems": problems}


def check_formulas(doc_info):
    """Superscript digits must not disappear: compare raw vs structured length."""
    problems = []
    for f in doc_info.get("formulas") or []:
        raw = f.get("text", "")
        structured = f.get("structured", "")
        if not raw:
            continue
        if len(_squash(structured)) < len(_squash(raw)):
            problems.append({"formula_id": f["formula_id"],
                             "reason": "characters lost while structuring",
                             "raw": raw[:60], "structured": structured[:60]})
        if "^{" in structured or "_{" in structured:
            continue
        if re.search(r"[²³⁴]", raw) or re.search(r"[₀₁₂₃₄]", raw):
            problems.append({"formula_id": f["formula_id"],
                             "reason": "unicode script characters left unstructured",
                             "raw": raw[:60]})
    return problems


def run(doc_info, records, markdown, tables):
    block_failures = check_blocks(doc_info, records, markdown)
    evidence = check_evidence(records, markdown)
    order = check_reading_order(records)
    table_check = check_tables(doc_info, tables)
    formula = check_formulas(doc_info)
    checks = {
        "block_text_traceable": not block_failures,
        "anchors_resolve": not evidence["missing"],
        "reading_order_monotonic": not order,
        "table_cells_traceable": not table_check["problems"],
        "formulas_keep_characters": not formula,
    }
    passed = sum(1 for v in checks.values() if v)
    return {
        "checks": checks,
        "score": round(passed / len(checks), 3),
        "block_failures": block_failures[:20],
        "missing_anchors": evidence["missing"][:20],
        "order_problems": order[:20],
        "table_problems": table_check["problems"][:20],
        "formula_problems": formula[:20],
        "counts": {"blocks": len(records), "anchors": evidence["anchors"],
                   "cells": table_check["cells_checked"]},
        "hash": sha256_text(markdown),
    }
