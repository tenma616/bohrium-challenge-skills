"""Low-level PDF extraction: pages, blocks, lines, spans.

Only pymupdf is required at runtime; every diagnostic goes into the returned
dict instead of raising, because a partial, honestly-labelled result is worth
more than a traceback.

Block ids are stable and semantic: p{page:04d}_b{index:03d} where page is
1-based (human facing) and index is the block ordinal on that page.
"""
from __future__ import annotations

import os
import unicodedata

from docmodel import normalise, sha256_text, write_json


def _dominant(values, default=None):
    counts = {}
    for v in values:
        if v is None:
            continue
        counts[v] = counts.get(v, 0) + 1
    if not counts:
        return default
    return max(counts.items(), key=lambda kv: (kv[1], str(kv[0])))[0]


def _is_garbled(text: str) -> bool:
    if not text:
        return False
    bad = sum(1 for ch in text if ch == "\ufffd" or (ord(ch) < 32 and ch not in "\n\t"))
    return bad / max(len(text), 1) > 0.15


def _span_record(span):
    return {
        "text": span.get("text", ""),
        "size": round(float(span.get("size", 0.0)), 2),
        "font": span.get("font", ""),
        "flags": int(span.get("flags", 0)),
        "bbox": [round(v, 2) for v in span.get("bbox", (0, 0, 0, 0))],
        "origin": [round(v, 2) for v in span.get("origin", (0, 0))],
        "color": int(span.get("color", 0)) if isinstance(span.get("color"), int) else 0,
    }


def extract_pdf(path: str, want_page_png: bool = False, png_max_side: int = 1700):
    """Return a document dict: metadata, issues, pages[blocks[]]."""
    try:
        import pymupdf  # imported here so the module imports without the dependency
    except Exception:
        import extract_basic
        if extract_basic.available():
            return extract_basic.extract_with_pdftotext(path)
        return {"path": os.path.abspath(str(path)), "name": os.path.basename(str(path)),
                "ok": False, "page_count": 0, "pages": [], "text_layer": "absent",
                "encrypted": False, "meta": {},
                "issues": [{"level": "error", "code": "no_pdf_engine",
                            "message": "neither PyMuPDF nor pdftotext is available; "
                                       "install pymupdf or poppler-utils"}]}

    try:  # keep corrupt-file warnings off stderr; they are reported structurally
        pymupdf.TOOLS.mupdf_display_errors(False)
        pymupdf.TOOLS.mupdf_display_warnings(False)
    except Exception:
        pass

    doc_info = {
        "path": os.path.abspath(path),
        "name": os.path.basename(path),
        "ok": False,
        "issues": [],
        "meta": {},
        "pages": [],
        "encrypted": False,
        "engine": "pymupdf",
        "engine_version": getattr(pymupdf, "__version__", None) or getattr(pymupdf, "VersionBind", ""),
    }
    try:
        doc = pymupdf.open(path)
    except Exception as exc:  # corrupt / not a pdf / permission
        doc_info["issues"].append({
            "level": "error", "code": "open_failed",
            "message": f"{type(exc).__name__}: {exc}"})
        return doc_info

    try:
        doc_info["encrypted"] = bool(doc.needs_pass)
        if doc.needs_pass:
            doc_info["issues"].append({
                "level": "error", "code": "password_required",
                "message": "PDF is encrypted and no password was supplied; text cannot be extracted."})
            doc_info["page_count"] = doc.page_count
            return doc_info
        if doc.page_count == 0:
            doc_info["issues"].append({
                "level": "error", "code": "no_pages", "message": "PDF contains no pages."})
            return doc_info

        doc_info["meta"] = {k: v for k, v in (doc.metadata or {}).items() if v}
        doc_info["page_count"] = doc.page_count
        doc_info["toc"] = [list(t) for t in (doc.get_toc() or [])]

        for pno in range(doc.page_count):
            page = doc[pno]
            page_dict = {
                "page": pno + 1,
                "page_index": pno,
                "label": page.get_label() or str(pno + 1),
                "width": round(float(page.rect.width), 2),
                "height": round(float(page.rect.height), 2),
                "rotation": int(page.rotation),
                "blocks": [],
                "images": [],
                "drawings": 0,
                "char_count": 0,
                "issues": [],
            }
            try:
                raw = page.get_text("dict")
            except Exception as exc:
                page_dict["issues"].append({
                    "level": "error", "code": "page_text_failed",
                    "message": f"{type(exc).__name__}: {exc}"})
                doc_info["pages"].append(page_dict)
                continue

            bidx = 0
            for block in raw.get("blocks", []):
                btype = block.get("type", 0)
                bbox = [round(v, 2) for v in block.get("bbox", (0, 0, 0, 0))]
                if btype == 1:  # image block
                    page_dict["images"].append({
                        "bbox": bbox,
                        "width": block.get("width"),
                        "height": block.get("height"),
                        "ext": block.get("ext"),
                    })
                    continue
                if btype != 0:
                    continue
                lines = []
                for line in block.get("lines", []):
                    spans = [_span_record(s) for s in line.get("spans", [])]
                    text_raw = "".join(s["text"] for s in spans)
                    if not text_raw.strip():
                        continue
                    lines.append({
                        "text": text_raw,
                        "bbox": [round(v, 2) for v in line.get("bbox", (0, 0, 0, 0))],
                        "wmode": line.get("wmode", 0),
                        "dir": line.get("dir", (1, 0)),
                        "spans": spans,
                    })
                if not lines:
                    continue
                text_raw = "\n".join(l["text"] for l in lines)
                text = normalise(text_raw)
                if not text:
                    continue
                spans_all = [s for l in lines for s in l["spans"]]
                sizes = [s["size"] for s in spans_all if s["size"]]
                fonts = [s["font"] for s in spans_all]
                flags = [s["flags"] for s in spans_all]
                block_rec = {
                    "block_id": f"p{pno + 1:04d}_b{bidx:03d}",
                    "page": pno + 1,
                    "page_index": pno,
                    "bbox": bbox,
                    "text": text,
                    "text_raw": text_raw,
                    "text_sha256": sha256_text(text),
                    "lines": [
                        {
                            "text": normalise(l["text"]),
                            "bbox": l["bbox"],
                            "spans": [
                                {
                                    "text": normalise(s["text"]) if s["text"].strip() else s["text"],
                                    "size": s["size"],
                                    "font": s["font"],
                                    "flags": s["flags"],
                                    "bbox": s["bbox"],
                                    "origin": s["origin"],
                                }
                                for s in l["spans"]
                            ],
                        }
                        for l in lines
                    ],
                    "size": round(sum(sizes) / len(sizes), 2) if sizes else 0.0,
                    "max_size": round(max(sizes), 2) if sizes else 0.0,
                    "font": _dominant(fonts, ""),
                    "flags": _dominant(flags, 0),
                    "line_count": len(lines),
                }
                if _is_garbled(text):
                    block_rec["garbled"] = True
                    page_dict["issues"].append({
                        "level": "warn", "code": "garbled_text",
                        "message": f"block {block_rec['block_id']} contains undecodable glyphs",
                        "block_id": block_rec["block_id"]})
                page_dict["blocks"].append(block_rec)
                bidx += 1

            page_dict["char_count"] = sum(len(b["text"]) for b in page_dict["blocks"])
            try:
                page_dict["drawings"] = len(page.get_drawings())
            except Exception:
                page_dict["drawings"] = 0

            # rotation is worth flagging: reading order logic assumes upright text
            if page_dict["rotation"] % 360 != 0:
                page_dict["issues"].append({
                    "level": "warn", "code": "page_rotated",
                    "message": f"page rotation={page_dict['rotation']}; coordinates follow the rotated view"})

            if page_dict["char_count"] < 20:
                page_dict["text_layer"] = "absent"
                if page_dict["images"] or page_dict["drawings"] > 20:
                    page_dict["issues"].append({
                        "level": "warn", "code": "no_text_layer",
                        "message": "page has almost no extractable text; OCR or visual reading required"})
            else:
                page_dict["text_layer"] = "present"

            if want_page_png and page_dict["text_layer"] == "absent":
                try:
                    zoom = min(png_max_side / max(page_dict["width"], 1),
                               png_max_side / max(page_dict["height"], 1), 3.0)
                    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom))
                    page_dict["_png_bytes"] = pix.tobytes("png")
                    page_dict["png_size"] = [pix.width, pix.height]
                except Exception as exc:
                    page_dict["issues"].append({
                        "level": "warn", "code": "render_failed",
                        "message": f"{type(exc).__name__}: {exc}"})

            doc_info["pages"].append(page_dict)

        # document level sanity
        total_chars = sum(p["char_count"] for p in doc_info["pages"])
        doc_info["total_chars"] = total_chars
        present = sum(1 for p in doc_info["pages"] if p.get("text_layer") == "present")
        if present == len(doc_info["pages"]) and present:
            doc_info["text_layer"] = "present"
        elif present == 0:
            doc_info["text_layer"] = "absent"
        else:
            doc_info["text_layer"] = "mixed"
        if total_chars == 0:
            doc_info["issues"].append({
                "level": "error", "code": "empty_text_layer",
                "message": "No extractable text on any page (scanned PDF or image-only)."})
        doc_info["ok"] = True
        return doc_info
    finally:
        try:
            doc.close()
        except Exception:
            pass


def save_page_pngs(doc_info, work_dir):
    """Persist rendered PNGs collected during extraction."""
    made = []
    pdir = os.path.join(work_dir, "pages")
    for page in doc_info.get("pages", []):
        blob = page.pop("_png_bytes", None)
        if not blob:
            continue
        os.makedirs(pdir, exist_ok=True)
        out = os.path.join(pdir, f"page_{page['page_index'] + 1:04d}.png")
        with open(out, "wb") as fh:
            fh.write(blob)
        page["png"] = out
        made.append(out)
    return made


def extract_to_file(pdf_path, work_dir, want_page_png=True):
    info = extract_pdf(pdf_path, want_page_png=want_page_png)
    pngs = save_page_pngs(info, work_dir)
    info["rendered_pages"] = pngs
    return info
