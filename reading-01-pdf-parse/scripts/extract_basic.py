"""Fallback extraction when PyMuPDF is unavailable.

Uses the poppler tools that judge images ship as "pdf-text-tool" /
"pdf-render-tool": `pdftotext -bbox-layout` gives word boxes, which is enough to
rebuild blocks, lines and spans — and therefore reading order, anchors and the
block ledger — without any Python PDF dependency.

Everything here is deliberately conservative: fonts and sizes are unknown, so
roles fall back to geometry and the document is marked `engine: pdftotext`.
"""
from __future__ import annotations

import html
import os
import re
import shutil
import subprocess

WORD_RE = re.compile(
    r'<word xMin="(?P<x0>[-\d.]+)" yMin="(?P<y0>[-\d.]+)" '
    r'xMax="(?P<x1>[-\d.]+)" yMax="(?P<y1>[-\d.]+)">(?P<text>.*?)</word>', re.S)
PAGE_RE = re.compile(r'<page width="(?P<w>[-\d.]+)" height="(?P<h>[-\d.]+)">(?P<body>.*?)</page>', re.S)
LINE_RE = re.compile(r"<line[^>]*>(?P<body>.*?)</line>", re.S)
BLOCK_RE = re.compile(r"<block[^>]*>(?P<body>.*?)</block>", re.S)


def available():
    return shutil.which("pdftotext") is not None


def _words(fragment):
    out = []
    for m in WORD_RE.finditer(fragment):
        text = html.unescape(m.group("text"))
        if not text.strip():
            continue
        out.append({"text": text,
                    "bbox": [float(m.group("x0")), float(m.group("y0")),
                             float(m.group("x1")), float(m.group("y1"))]})
    return out


def _lines_of(fragment):
    lines = []
    for m in LINE_RE.finditer(fragment):
        words = _words(m.group("body"))
        if not words:
            continue
        lines.append(words)
    return lines


def extract_with_pdftotext(path, dpi_note=None):
    """Return a document dict shaped like extract.extract_pdf()."""
    xml = subprocess.run(["pdftotext", "-bbox-layout", str(path), "-"],
                         capture_output=True, text=True, timeout=600).stdout
    pages = []
    for page_no, m in enumerate(PAGE_RE.finditer(xml), start=1):
        width, height = float(m.group("w")), float(m.group("h"))
        body = m.group("body")
        blocks = []
        idx = 0
        for bm in BLOCK_RE.finditer(body):
            lines = _lines_of(bm.group("body"))
            if not lines:
                continue
            idx += 1
            line_records, sizes = [], []
            for words in lines:
                x0 = min(w["bbox"][0] for w in words)
                y0 = min(w["bbox"][1] for w in words)
                x1 = max(w["bbox"][2] for w in words)
                y1 = max(w["bbox"][3] for w in words)
                text = " ".join(w["text"] for w in words)
                size = round(max(1.0, (y1 - y0) * 0.72), 2)
                sizes.append(size)
                line_records.append({
                    "bbox": [round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)],
                    "text": text,
                    "spans": [{"text": text, "size": size, "font": "pdftotext",
                               "origin": [round(x0, 2), round(y1, 2)],
                               "bbox": [round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)]}],
                })
            bbox = [min(l["bbox"][0] for l in line_records), min(l["bbox"][1] for l in line_records),
                    max(l["bbox"][2] for l in line_records), max(l["bbox"][3] for l in line_records)]
            blocks.append({
                "block_id": f"p{page_no:04d}_b{idx:03d}",
                "page": page_no,
                "bbox": bbox,
                "text": "\n".join(l["text"] for l in line_records),
                "lines": line_records,
                "font": "pdftotext",
            })
        pages.append({
            "page": page_no,
            "page_index": page_no - 1,
            "width": width,
            "height": height,
            "blocks": blocks,
            "text_layer": "present" if blocks else "absent",
            "char_count": sum(len(b["text"]) for b in blocks),
            "issues": [],
        })
    return {
        "path": os.path.abspath(str(path)),
        "name": os.path.basename(str(path)),
        "page_count": len(pages),
        "pages": pages,
        "meta": {},
        "engine": "pdftotext -bbox-layout",
        "encrypted": False,
        "issues": [{"level": "warn", "code": "fallback_engine",
                    "message": "PyMuPDF missing; extracted with pdftotext -bbox-layout "
                               "(no font names or exact sizes, roles are geometry-based)"}],
        "text_layer": "present",
    }
