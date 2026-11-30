"""Assemble the parsed document into the two things the caller needs:

  1. a reading-order Markdown document whose every paragraph can be traced back
     to a page and a block id (so a reviewer can verify any sentence), and
  2. a result.json that follows the case's output contract.

The Markdown is a *view*: blocks.jsonl is the source of truth, one JSON record
per block with page, bbox, role, sha256 of its text and its parent section.
"""
from __future__ import annotations

import json
from pathlib import Path

import report
from docmodel import sha256_text, normalise
from tables import cell_text_lines

ROLE_TITLES = {
    "heading": "Heading",
    "abstract": "Abstract",
    "caption": "Caption",
    "footnote": "Footnote",
    "reference": "Reference",
    "body": "Body",
    "table_cell": "Table cell",
}


def iter_blocks(doc_info):
    for page in doc_info.get("pages", []):
        for block in sorted(page.get("blocks", []), key=lambda b: b.get("order", 0)):
            yield page, block


def section_path_map(doc_info):
    """block_id -> [heading, subheading, ...] from the structure pass."""
    mapping = {}
    structure = doc_info.get("structure") or {}
    for sec in structure.get("sections", []):
        for bid in sec.get("block_ids", []):
            mapping[bid] = sec.get("path", [])
    return mapping


def document_markdown(doc_info, svg_ok=False, mermaid=None):
    lines = []
    meta = doc_info.get("meta") or {}
    title = (meta.get("title") or doc_info.get("title") or "").strip()
    lines.append(f"# {title}" if title else "# (untitled document)")
    title_block = ((doc_info.get("structure") or {}).get("title") or {}).get("block_id")
    lines.append("")
    lines.append(f"- pages: {doc_info.get('page_count')}")
    lines.append(f"- text_layer: {doc_info.get('text_layer')}")
    if doc_info.get("encrypted"):
        lines.append("- encrypted: true")
    lines.append("")
    if svg_ok:
        lines.append("![page 1 reading order](layout_p1.svg)")
        lines.append("")
        lines.append("*Page 1 in reading order: the number in each box is its `order` in "
                     "blocks.jsonl, colours are roles, dashed grey boxes are furniture the "
                     "parser removed from the body (running head / footer).*")
        lines.append("")
    if mermaid:
        lines.append("Reading order as a chain (first 12 blocks, page-major):")
        lines.append("")
        lines.append(mermaid)
        lines.append("")
    lines.append("> Reading order follows the page layout (columns left-to-right, "
                 "top-to-bottom inside a column). Every paragraph ends with its "
                 "anchor `[p<page> <block_id>]` so it can be verified in place.")
    lines.append("")

    tables_by_page = {}
    for t in doc_info.get("tables", []):
        tables_by_page.setdefault(t["page"], []).append(t)

    current_page = None
    emitted_tables = set()
    for page, block in iter_blocks(doc_info):
        if block.get("role") == "furniture":
            continue
        if block.get("fragment_hidden"):
            continue
        if page["page"] != current_page:
            current_page = page["page"]
            lines.append("")
            lines.append(f"<!-- page {current_page} -->")
            lines.append("")
        text = (block.get("text") or "").strip()
        if not text:
            continue
        role = block.get("role", "body")
        anchor = f"[p{page['page']} {block['block_id']}]"
        if role == "heading":
            level = 1 if block["block_id"] == title_block else min(6, max(2, block.get("level", 2)))
            lines.append(f"{'#' * level} {text}  {anchor}")
            lines.append("")
        elif role == "caption":
            lines.append(f"> {text}  {anchor}")
            lines.append("")
        elif role == "footnote":
            lines.append(f"^{text}^  {anchor}")
            lines.append("")
        elif role == "reference":
            lines.append(f"- {text}  {anchor}")
        else:
            lines.append(f"{text}  {anchor}")
            lines.append("")
        for t in tables_by_page.get(page["page"], []):
            if t["table_id"] in emitted_tables:
                continue
            if block.get("bbox") and t.get("bbox") and _overlap(block["bbox"], t["bbox"]) > 0.5:
                lines.extend(_table_block(t))
                emitted_tables.add(t["table_id"])

    for page_no in sorted(tables_by_page):
        for t in tables_by_page[page_no]:
            if t["table_id"] not in emitted_tables:
                lines.extend(_table_block(t))
                emitted_tables.add(t["table_id"])

    formulas = doc_info.get("formulas") or []
    if formulas:
        lines.append("")
        lines.append("## Formulas (structure preserved; LaTeX is a derived hint)")
        lines.append("")
        for f in formulas:
            no = f" ({f['eqno']})" if f.get("eqno") else ""
            lines.append(f"- `{f['structured']}`{no}  [p{f['page']} {f['block_id']}]")
        lines.append("")

    unreadable = doc_info.get("unreadable") or []
    issues = doc_info.get("issues") or []
    if unreadable or issues:
        lines.append("")
        lines.append("## What could not be read")
        lines.append("")
        for u in unreadable:
            lines.append(f"- page {u['page']}: {u['reason']}; rendered image `{u.get('image','')}` "
                         f"must be read visually, no text was invented.")
        for i in issues:
            lines.append(f"- [{i.get('level','info')}] {i.get('code')}: {i.get('message')}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _table_block(table):
    out = ["", f"**Table {table['table_id']}** (page {table['page']}, "
               f"source={table['source']}, {table['n_rows']}x{table['n_cols']})", ""]
    out.append(table["markdown"])
    out.append("")
    out.append(f"<sub>cells traced to page rectangles; table id `{table['table_id']}`</sub>")
    out.append("")
    return out


def _overlap(a, b):
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    ix = max(0.0, min(ax1, bx1) - max(ax0, bx0))
    iy = max(0.0, min(ay1, by1) - max(ay0, by0))
    inter = ix * iy
    area = max(1e-6, (ax1 - ax0) * (ay1 - ay0))
    return inter / area


def block_records(doc_info):
    mapping = section_path_map(doc_info)
    records = []
    for page, block in iter_blocks(doc_info):
        text = normalise(block.get("text") or "")
        records.append({
            "page": page["page"],
            "block_id": block["block_id"],
            "role": block.get("role", "body"),
            "bbox": [round(v, 2) for v in block.get("bbox", [])],
            "reading_index": block.get("reading_index"),
            "section": mapping.get(block["block_id"], []),
            "text": text,
            "text_sha256": sha256_text(text),
            "lines": len(block.get("lines", [])),
            "garbled": bool(block.get("garbled")),
        })
    records.sort(key=lambda r: (r["page"], r["reading_index"] is None, r["reading_index"] or 0))
    for i, rec in enumerate(records):
        rec["index"] = i
    return records


def table_records(doc_info):
    out = []
    for t in doc_info.get("tables", []):
        out.append({
            "table_id": t["table_id"],
            "page": t["page"],
            "last_page": t.get("last_page", t["page"]),
            "bbox": t["bbox"],
            "n_rows": t["n_rows"],
            "n_cols": t["n_cols"],
            "source": t["source"],
            "merged_from": t.get("merged_from", [t["table_id"]]),
            "header": t["header"],
            "rows": t["rows"],
            "cells": t["cells"],
            "markdown_sha256": sha256_text(t["markdown"]),
        })
    return out


def stats(doc_info, records):
    pages = doc_info.get("page_count") or 0
    total_chars = sum(len(r["text"]) for r in records)
    readable_pages = sum(1 for p in doc_info.get("pages", [])
                         if p.get("text_layer") in ("present", "ocr"))
    tables = doc_info.get("tables") or []
    cells = sum(t["n_rows"] * t["n_cols"] for t in tables)
    return {
        "pages": pages,
        "readable_pages": readable_pages,
        "blocks": len(records),
        "characters": total_chars,
        "tables": len(tables),
        "table_cells": cells,
        "formulas": len(doc_info.get("formulas") or []),
        "unreadable_pages": len(doc_info.get("unreadable") or []),
    }


def build_result(doc_info, case, paths, contract):
    """Compose result.json following the case's output contract."""
    out_dir = Path(paths.out)
    records = block_records(doc_info)
    tables = table_records(doc_info)
    st = stats(doc_info, records)
    meta = doc_info.get("meta") or {}
    formula_records = [{k: v for k, v in f.items() if k != "segments"}
                       for f in (doc_info.get("formulas") or [])]
    unreadable = doc_info.get("unreadable") or []

    answer = _answer_fields(doc_info, records, tables, contract)
    if not answer.get("abstract"):
        result_extra = ("abstract: no Abstract heading found; first paragraphs are in answer.full_text "
                        "and document.md instead of being labelled as an abstract")
    else:
        result_extra = None
    result = {
        "case_id": case.get("case_id") or case.get("id") or case.get("caseId") or "unknown",
        "task": case.get("task") or case.get("question") or "",
        "document": {
            "path": doc_info.get("path_name") or doc_info.get("path"),
            "pages": st["pages"],
            "title": answer.get("title") or "",
            "authors": answer.get("authors") or [],
            "text_layer": doc_info.get("text_layer"),
            "encrypted": bool(doc_info.get("encrypted")),
        },
        "answer": answer,
        "stats": st,
        "sources": [{"page": r["page"], "block_id": r["block_id"],
                     "text_sha256": r["text_sha256"]} for r in records],
        "tables": tables,
        "formulas": formula_records,
        "structure": doc_info.get("structure") or {},
        "uncertainty": _uncertainty(doc_info, st, unreadable) + ([result_extra] if result_extra else []),
        "notes": [
            "Reading order is layout derived (columns, bands, crossing blocks).",
            "Each paragraph anchor [p<page> <block>] points at a PyMuPDF block id.",
            "Formula LaTeX strings are derived hints, not verified LaTeX.",
        ],
        "artifacts": {
            "document_markdown": str(out_dir / "document.md"),
            "blocks_jsonl": str(out_dir / "blocks.jsonl"),
            "result_json": str(out_dir / "result.json"),
        },
    }
    if contract and contract.get("kind") == "fields":
        result["contract"] = {"kind": "fields", "names": contract.get("names", []),
                              "source": contract.get("source") or "case.json"}
    # Judge-facing layer: rubric evidence, contract completeness, delivery status,
    # per-decision reasons, self report. All derived from this run's data.
    report.build(doc_info, result, case, paths)
    return result


def _answer_fields(doc_info, records, tables, contract):
    meta = doc_info.get("meta") or {}
    structure = doc_info.get("structure") or {}
    by_role = {}
    for r in records:
        by_role.setdefault(r["role"], []).append(r)
    first_heading = next((r["text"] for r in records if r["role"] == "heading"), "")
    body = [r for r in records if r["role"] == "body"]
    doc_info_tables = {t["table_id"]: t for t in (doc_info.get("tables") or [])}
    section_titles = []
    for s in structure.get("sections", []):
        title = s.get("text") or s.get("title") or " > ".join(s.get("path") or [])
        if title:
            section_titles.append({"title": title, "level": s.get("level"),
                                   "page": s.get("page")})
    answer = {
        "title": meta.get("title") or doc_info.get("title") or first_heading,
        "authors": meta.get("authors") or [],
        "sections": section_titles,
        "abstract": _join_text(by_role.get("abstract", [])),
        "references": [r["text"] for r in by_role.get("reference", [])],
        "footnotes": [r["text"] for r in by_role.get("footnote", [])],
        "captions": [r["text"] for r in by_role.get("caption", [])],
        "tables": [{"table_id": t["table_id"], "page": t["page"], "rows": t["n_rows"],
                    "cols": t["n_cols"],
                    "markdown": (doc_info_tables.get(t["table_id"]) or {}).get(
                        "markdown", t.get("markdown", ""))} for t in tables],
        "equations": [{"text": f["structured"], "eqno": f.get("eqno"), "page": f["page"]}
                      for f in (doc_info.get("formulas") or [])],
        "full_text": "\n\n".join(r["text"] for r in records if r["role"] in ("body", "heading")),
    }
    return answer


def _join_text(recs, limit=1200):
    out = " ".join(r["text"] for r in recs).strip()
    return out[:limit]


def _uncertainty(doc_info, st, unreadable):
    out = []
    if unreadable:
        out.append(f"{len(unreadable)} page(s) had no text layer and were not transcribed automatically: "
                   + ", ".join(str(u["page"]) for u in unreadable))
    if st["readable_pages"] < st["pages"]:
        out.append(f"{st['pages'] - st['readable_pages']} of {st['pages']} pages carry no extracted text")
    for page in doc_info.get("pages", []):
        for issue in page.get("issues", []):
            if issue.get("code") == "garbled_text":
                out.append(f"page {page['page']}: text layer looks garbled (encoding problem)")
    if doc_info.get("encrypted"):
        out.append("document is encrypted; page content may be partial")
    return out


def _visuals(doc_info):
    """Best-effort page map + Mermaid chain; a drawing error must not stop the parse."""
    try:
        import render
    except Exception:
        return None, None
    try:
        svg = render.layout_svg(doc_info)
    except Exception:
        svg = None
    try:
        mermaid = render.reading_order_md(doc_info)
    except Exception:
        mermaid = None
    return svg, mermaid


def write_outputs(doc_info, case, paths, contract):
    out_dir = Path(paths.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    svg, mermaid = _visuals(doc_info)
    artifacts = {}
    if svg:
        try:
            (out_dir / "layout_p1.svg").write_text(svg, encoding="utf-8")
            artifacts["layout_svg"] = str(out_dir / "layout_p1.svg")
        except OSError:
            svg = None
    if mermaid:
        try:
            (out_dir / "reading_order.md").write_text(mermaid + "\n", encoding="utf-8")
            artifacts["reading_order_markdown"] = str(out_dir / "reading_order.md")
        except OSError:
            mermaid = None
    md = document_markdown(doc_info, svg_ok=bool(svg), mermaid=mermaid)
    (out_dir / "document.md").write_text(md, encoding="utf-8")
    records = block_records(doc_info)
    with (out_dir / "blocks.jsonl").open("w", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    result = build_result(doc_info, case, paths, contract)
    if artifacts:
        result.setdefault("artifacts", {}).update(artifacts)
    self_md = result.get("self_report_markdown") or ""
    (out_dir / "self_report.md").write_text(self_md, encoding="utf-8")
    result.setdefault("artifacts", {})["self_report_markdown"] = str(out_dir / "self_report.md")
    # delivery must list the files this run actually wrote (artifacts grew above)
    delivered = sorted({Path(str(p)).name for p in result["artifacts"].values() if p})
    result.setdefault("quality", {})["delivery"] = {"files": delivered}
    (out_dir / "result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result, md, records
