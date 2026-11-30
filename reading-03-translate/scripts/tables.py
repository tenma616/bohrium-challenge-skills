"""Table extraction: lattice (ruled) tables first, text-grid fallback second.

Output is structural: rows of cells, each cell carrying its page rectangle, the
row/column it belongs to and its normalised text. Markdown and HTML views are
derived from the same matrix, so they can never disagree with the evidence.
"""
from __future__ import annotations

import html
import re

from docmodel import normalise


def _cell_matrix(table, page):
    try:
        raw = table.extract()
    except Exception:
        raw = []
    rows = [[normalise(str(c)) if c is not None else "" for c in row] for row in raw]
    n_rows = len(rows)
    n_cols = max((len(r) for r in rows), default=0)
    for r in rows:
        while len(r) < n_cols:
            r.append("")
    cells_bbox = []
    try:
        cells_bbox = list(table.cells)
    except Exception:
        cells_bbox = []
    cells = []
    for r in range(n_rows):
        for c in range(n_cols):
            idx = r * n_cols + c
            bbox = cells_bbox[idx] if idx < len(cells_bbox) else None
            cells.append({
                "row": r, "col": c,
                "text": rows[r][c],
                "bbox": [round(v, 2) for v in bbox] if bbox else None,
                "empty": rows[r][c] == "",
            })
    return rows, cells, n_rows, n_cols


def _rows_to_markdown(rows):
    if not rows:
        return ""
    out = []
    header = rows[0]
    out.append("| " + " | ".join(_md_cell(c) for c in header) + " |")
    out.append("|" + "|".join(["---"] * len(header)) + "|")
    for row in rows[1:]:
        out.append("| " + " | ".join(_md_cell(c) for c in row) + " |")
    return "\n".join(out)


def _md_cell(text):
    return str(text).replace("|", "\\|").replace("\n", " ").strip()


def _rows_to_html(rows):
    parts = ["<table>"]
    if rows:
        parts.append("<thead><tr>" + "".join(f"<th>{html.escape(c)}</th>" for c in rows[0]) + "</tr></thead>")
        parts.append("<tbody>")
        for row in rows[1:]:
            parts.append("<tr>" + "".join(f"<td>{html.escape(c)}</td>" for c in row) + "</tr>")
        parts.append("</tbody>")
    parts.append("</table>")
    return "\n".join(parts)


def _drawings_grid(page):
    """Rebuild a grid from ruling lines when no table structure was detected."""
    try:
        drawings = page.get_drawings()
    except Exception:
        return None
    hs, vs = [], []
    for d in drawings:
        for item in d.get("items", []):
            if item[0] == "l":
                p1, p2 = item[1], item[2]
                if abs(p1.y - p2.y) < 1.0:
                    hs.append((min(p1.x, p2.x), max(p1.x, p2.x), (p1.y + p2.y) / 2))
                elif abs(p1.x - p2.x) < 1.0:
                    vs.append((min(p1.y, p2.y), max(p1.y, p2.y), (p1.x + p2.x) / 2))
            elif item[0] == "re":
                rect = item[1]
                hs.extend([(rect.x0, rect.x1, rect.y0), (rect.x0, rect.x1, rect.y1)])
                vs.extend([(rect.y0, rect.y1, rect.x0), (rect.y0, rect.y1, rect.x1)])
    if len(hs) < 2 or len(vs) < 2:
        return None
    ys = sorted({round(h[2], 1) for h in hs})
    xs = sorted({round(v[2], 1) for v in vs})
    if len(ys) < 2 or len(xs) < 2:
        return None
    grid = [["" for _ in xs[:-1]] for _ in ys[:-1]]
    for b in page.get_text("blocks"):
        text = normalise(b[4])
        if not text:
            continue
        cx, cy = (b[0] + b[2]) / 2.0, (b[1] + b[3]) / 2.0
        ci = max([i for i, x in enumerate(xs[:-1]) if x <= cx], default=-1)
        ri = max([i for i, y in enumerate(ys[:-1]) if y <= cy], default=-1)
        if ri < 0 or ci < 0:
            continue
        grid[ri][ci] = (grid[ri][ci] + " " + text).strip()
    return {"bbox": [xs[0], ys[0], xs[-1], ys[-1]], "rows": grid}


def detect_tables(doc_info, page_png_hook=None):
    """Attach page['tables'] and return a flat list for document level merging."""
    import pymupdf

    all_tables = []
    abs_path = doc_info.get("path")
    try:
        doc = pymupdf.open(abs_path)
    except Exception:
        doc = None
    try:
        for page_dict in doc_info.get("pages", []):
            page_dict["tables"] = []
            if doc is None or page_dict.get("text_layer") == "absent":
                continue
            # find_tables() is expensive on long documents: a page with fewer
            # than three ruling strokes cannot hold a ruled table, and a page
            # with no strokes at all is left to the text-grid fallback only when
            # it has enough structure to justify a grid.
            if page_dict.get("drawings", 0) < 3:
                continue
            try:
                page = doc[page_dict["page_index"]]
                records = []
                try:
                    finder = page.find_tables()
                    tables = list(getattr(finder, "tables", []))
                except Exception:
                    tables = []
                for t in tables:
                    rows, cells, n_rows, n_cols = _cell_matrix(t, page)
                    if not any(any(r) for r in rows):
                        continue
                    records.append(_record(page_dict, [round(v, 2) for v in t.bbox], rows, cells,
                                           n_rows, n_cols, "lattice"))
                if not records:
                    grid = _drawings_grid(page)
                    if grid and len(grid["rows"]) >= 2 and len(grid["rows"][0]) >= 2:
                        rows = grid["rows"]
                        cells = [{"row": r, "col": c, "text": rows[r][c], "bbox": None, "empty": not rows[r][c]}
                                 for r in range(len(rows)) for c in range(len(rows[r]))]
                        records.append(_record(page_dict, grid["bbox"], rows, cells,
                                               len(rows), max(len(r) for r in rows), "text_grid"))
                for i, rec in enumerate(records):
                    rec["table_id"] = f"p{page_dict['page']:04d}_t{i + 1:02d}"
                    page_dict["tables"].append(rec)
                    all_tables.append(rec)
            except Exception as exc:
                page_dict.setdefault("issues", []).append({
                    "level": "warn", "code": "table_detection_failed",
                    "message": f"{type(exc).__name__}: {exc}"})
    finally:
        if doc is not None:
            try:
                doc.close()
            except Exception:
                pass
    return all_tables


def _record(page_dict, bbox, rows, cells, n_rows, n_cols, source):
    return {
        "table_id": None,
        "page": page_dict["page"],
        "bbox": bbox,
        "rows": rows,
        "cells": cells,
        "n_rows": n_rows,
        "n_cols": n_cols,
        "markdown": _rows_to_markdown(rows),
        "html": _rows_to_html(rows),
        "source": source,
        "header": rows[0] if rows else [],
    }


def merge_cross_page(tables):
    """Join tables with identical headers that continue on the following page."""
    merged, by_id = [], {}
    for t in sorted(tables, key=lambda t: (t["page"], t["bbox"][1])):
        prev = merged[-1] if merged else None
        if (prev and t["page"] == prev.get("last_page", prev["page"]) + 1
                and t["header"] == prev["header"] and t["n_cols"] == prev["n_cols"]
                and prev.get("n_rows", 0) >= 2):
            prev["rows"].extend(t["rows"][1:])
            prev["cells"].extend({**c, "row": c["row"] + prev["n_rows"] - 1} for c in t["cells"])
            prev["n_rows"] = len(prev["rows"])
            prev["last_page"] = t["page"]
            prev["continued"] = True
            prev["markdown"] = _rows_to_markdown(prev["rows"])
            prev["html"] = _rows_to_html(prev["rows"])
            prev["source"] = prev["source"] + "+" + t["source"]
            by_id[t["table_id"]] = prev["table_id"]
            continue
        item = dict(t)
        item["last_page"] = t["page"]
        merged.append(item)
        by_id[t["table_id"]] = t["table_id"]
    for t in merged:
        t["merged_from"] = [k for k, v in by_id.items() if v == t["table_id"]]
    return merged


def table_boxes_by_page(tables):
    boxes = {}
    for t in tables:
        for p in range(t["page"], t.get("last_page", t["page"]) + 1):
            boxes.setdefault(p, []).append(t["bbox"])
    return boxes


def cell_text_lines(table):
    out = []
    for row in table["rows"]:
        out.append(" | ".join(c for c in row))
    return "\n".join(out)
