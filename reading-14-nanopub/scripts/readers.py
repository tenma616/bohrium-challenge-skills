"""Document readers that produce the same doc_info shape for every input type.

PDF goes through the layout pipeline (text layer, OCR for image pages, tables,
reading order, running-head removal). DOCX and Markdown/plain text are turned
into a synthetic single-page doc_info so segmentation and verification work
unchanged.
"""

import os
import re
import zipfile
from xml.etree import ElementTree as ET

import docmodel

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _block(page_no, index, text, role="body", level=None, bbox=None):
    return {
        "block_id": "p%04d_b%03d" % (page_no, index),
        "source_block": "p%04d_b%03d" % (page_no, index),
        "page": page_no,
        "bbox": list(bbox or [72.0, 72.0 + index * 14.0, 523.0, 86.0 + index * 14.0]),
        "lines": [],
        "text": text,
        "role": role,
        "level": level,
        "order": index,
        "reading_index": index,
        "column": -1,
        "max_size": 12.0 if not level else 12.0 + 2.0 * (4 - min(level, 3)),
        "median_size": 12.0,
    }


def _synthetic(pages_blocks, path, meta=None, issues=None):
    pages = []
    for page_no, blocks in pages_blocks:
        for i, block in enumerate(blocks):
            block["order"] = i
            block["reading_index"] = i
            block["page"] = page_no
        pages.append({
            "page": page_no,
            "page_index": page_no - 1,
            "width": 595.0,
            "height": 842.0,
            "blocks": blocks,
            "text_layer": "present",
            "issues": [],
            "label": "",
        })
    return {
        "path": path,
        "pages": pages,
        "meta": meta or {},
        "issues": list(issues or []),
        "encrypted": False,
        "text_layer": "present",
    }


def _docx_paragraph_text(p):
    parts = []
    for node in p.iter():
        if node.tag == W + "t" and node.text:
            parts.append(node.text)
        elif node.tag == W + "tab":
            parts.append("\t")
        elif node.tag in (W + "br", W + "cr"):
            parts.append("\n")
    return re.sub(r"[ \t]+", " ", "".join(parts)).strip()


def _docx_style(p):
    style = p.find(W + "pPr/" + W + "pStyle")
    if style is None:
        return None, None
    value = style.get(W + "val") or ""
    match = re.match(r"(?i)^(?:heading|标题)\s*([1-9])$", value)
    if match:
        return "heading", int(match.group(1))
    if value.lower() in ("title", "subtitle"):
        return "heading", 1
    if "caption" in value.lower() or "题注" in value:
        return "caption", None
    return None, None


def _docx_table_rows(tbl):
    rows = []
    for tr in tbl.findall(W + "tr"):
        cells = []
        for tc in tr.findall(W + "tc"):
            text = " ".join(_docx_paragraph_text(p) for p in tc.findall(W + "p"))
            cells.append(re.sub(r"\s+", " ", text).strip())
        if cells:
            rows.append(cells)
    return rows


def read_docx(path):
    with zipfile.ZipFile(path) as zf:
        with zf.open("word/document.xml") as fh:
            tree = ET.parse(fh)
    body = tree.getroot().find(W + "body")
    blocks = []
    index = 0
    title = None
    for child in list(body) if body is not None else []:
        if child.tag == W + "p":
            text = _docx_paragraph_text(child)
            if not text:
                continue
            role, level = _docx_style(child)
            if role is None and re.match(r"^\d+(\.\d+)*\s+\S", text) and len(text) < 90:
                role, level = "heading", text.split()[0].count(".") + 1
            if role == "heading" and title is None:
                title = text
            blocks.append(_block(1, index, text, role or "body", level))
            index += 1
        elif child.tag == W + "tbl":
            rows = _docx_table_rows(child)
            if rows:
                block = _block(1, index, " | ".join(rows[0]), "table_cell")
                block["table"] = {"rows": rows, "source": "docx"}
                blocks.append(block)
                index += 1
    if not blocks:
        raise ValueError("docx contains no paragraphs")
    return _synthetic([(1, blocks)], path, meta={"title": title})


def _md_blocks(lines):
    blocks = []
    in_code = False
    index = 0
    buffer = []
    title = None

    def flush(role="body"):
        nonlocal index, buffer
        text = " ".join(x.strip() for x in buffer).strip()
        buffer = []
        if text:
            blocks.append(_block(1, index, text, role))
            index += 1

    for raw in lines:
        line = raw.rstrip("\n")
        if line.strip().startswith("```"):
            if in_code:
                flush("code")
                in_code = False
            else:
                flush()
                in_code = True
            continue
        if in_code:
            buffer.append(line)
            continue
        if not line.strip():
            flush()
            continue
        heading = re.match(r"^(#{1,6})\s+(.*)$", line)
        if heading:
            flush()
            level = len(heading.group(1))
            text = heading.group(2).strip()
            if title is None:
                title = text
            blocks.append(_block(1, index, text, "heading", level))
            index += 1
            continue
        if line.strip().startswith("|") and line.strip().endswith("|"):
            flush()
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
                block = _block(1, index, " | ".join(cells), "table_cell")
                block["table"] = {"rows": [cells], "source": "markdown"}
                blocks.append(block)
                index += 1
            continue
        buffer.append(line)
    flush()
    return blocks, title


def read_markdown(path):
    with open(path, "r", encoding="utf-8-sig", errors="replace") as fh:
        lines = fh.read().splitlines()
    blocks, title = _md_blocks(lines)
    if not blocks:
        raise ValueError("no text found")
    return _synthetic([(1, blocks)], path, meta={"title": title})


def read_text(path):
    with open(path, "r", encoding="utf-8-sig", errors="replace") as fh:
        text = fh.read()
    chunks = [c.strip() for c in re.split(r"\n\s*\n", text) if c.strip()]
    blocks = []
    title = None
    for i, chunk in enumerate(chunks):
        one_line = re.sub(r"\s+", " ", chunk)
        role = "body"
        level = None
        if len(one_line) <= 90 and not one_line.endswith((".", "。", "!", "?", "！", "？")):
            role, level = "heading", 1
            if title is None:
                title = one_line
        blocks.append(_block(1, i, one_line, role, level))
    if not blocks:
        raise ValueError("no text found")
    return _synthetic([(1, blocks)], path, meta={"title": title})


def read_pdf(path, work_dir=None, ocr_on=True, want_png=False):
    import extract
    import layout
    import ocr
    import tables
    import formulas

    doc_info = extract.extract_pdf(path, want_page_png=want_png)
    if doc_info.get("status") == "failed":
        return doc_info
    if ocr_on:
        try:
            if not doc_info.get("unreadable"):
                ocr.process_image_pages(doc_info, os.path.join(work_dir or ".", "pages"))
        except Exception as exc:  # OCR is an enhancement, never a hard failure
            doc_info.setdefault("issues", []).append({
                "level": "warn", "code": "ocr_failed",
                "message": "%s: %s" % (type(exc).__name__, exc)})
    try:
        table_list = tables.detect_tables(doc_info)
        table_list = tables.merge_cross_page(table_list)
        doc_info["tables"] = table_list or []
    except Exception as exc:
        doc_info.setdefault("issues", []).append({
            "level": "warn", "code": "tables_failed",
            "message": "%s: %s" % (type(exc).__name__, exc)})
    try:
        layout.layout_document(doc_info, table_boxes_by_page=tables.table_boxes_by_page(doc_info.get("tables") or []))
    except TypeError:
        layout.layout_document(doc_info)
    layout.structure(doc_info)
    try:
        formulas.detect_formulas(doc_info)
    except Exception as exc:
        doc_info.setdefault("issues", []).append({
            "level": "warn", "code": "formulas_failed",
            "message": "%s: %s" % (type(exc).__name__, exc)})
    return doc_info


SUFFIXES = {".pdf": read_pdf, ".docx": read_docx, ".md": read_markdown,
            ".markdown": read_markdown, ".txt": read_text, ".text": read_text}


def supported(path):
    return os.path.splitext(path)[1].lower() in SUFFIXES


def find_materials(input_dir, depth=3):
    """All supported documents under input_dir, deterministic order."""
    found = []
    base = os.path.abspath(input_dir)
    for root, dirs, files in os.walk(base):
        dirs.sort()
        for name in sorted(files):
            if supported(name):
                found.append(os.path.join(root, name))
        rel = os.path.relpath(root, base)
        if rel != "." and rel.count(os.sep) + 1 >= depth:
            dirs[:] = []
    return found


def read_document(path, work_dir=None, ocr_on=True):
    ext = os.path.splitext(path)[1].lower()
    reader = SUFFIXES.get(ext)
    if reader is None:
        raise ValueError("unsupported input type: %s" % ext)
    if reader is read_pdf:
        return reader(path, work_dir=work_dir, ocr_on=ocr_on)
    return reader(path)


def read_case_input(input_dir, work_dir=None, ocr_on=True):
    """Pick the primary material for a case and read it."""
    materials = find_materials(input_dir)
    if not materials:
        raise FileNotFoundError("no supported material under %s" % input_dir)
    primary = materials[0]
    doc_info = read_document(primary, work_dir=work_dir, ocr_on=ocr_on)
    doc_info["materials"] = materials
    doc_info["primary"] = primary
    return doc_info
