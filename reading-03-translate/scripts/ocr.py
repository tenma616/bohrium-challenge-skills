"""Scanned / image-only pages.

Policy: never guess. A page without a text layer is rendered at high DPI, OCR is
attempted with whatever engine is available, and the result is rebuilt into the
same block/line/span structure as a born-digital page so layout analysis, column
order and evidence anchors work identically. Anything the engine cannot read is
listed in `unreadable` with the page image, never filled in by hand.

Recognised engines (first available wins): RapidOCR (pip, ONNX, works offline),
tesseract on PATH, pytesseract.
"""
from __future__ import annotations

import os
import shutil
import statistics
import subprocess
from pathlib import Path

from docmodel import normalise

RENDER_DPI = int(os.environ.get("PDF_PARSE_RENDER_DPI", "200"))
LOW_CONFIDENCE = 0.60

FULLWIDTH_PUNCT = "，。、；：？！“”‘’（）《》【】…—"


def _text_from_chars(char_boxes, chars, gap_ratio=0.38):
    """Rebuild a line from per-character boxes, restoring word spaces from gaps."""
    if not chars:
        return ""
    widths = []
    for box in char_boxes:
        xs = [p[0] for p in box]
        widths.append(max(1.0, max(xs) - min(xs)))
    char_w = statistics.median(widths) if widths else 6.0
    out = []
    prev_right = None
    for box, ch in zip(char_boxes, chars):
        xs = [p[0] for p in box]
        left, right = min(xs), max(xs)
        if prev_right is not None and ch.strip():
            gap = left - prev_right
            if gap > char_w * 0.38:
                last = out[-1] if out else ""
                if last.strip():
                    out.append(" ")
        if ch.strip() or ch == " ":
            out.append(ch)
        prev_right = right
    return normalise("".join(out)).strip()


def ocr_engine():
    """Return (name, callable(image_path) -> list[dict(bbox, text, confidence)])."""
    try:
        from rapidocr_onnxruntime import RapidOCR
        engine = RapidOCR()

        def run(png):
            result, _ = engine(str(png), return_word_box=True)
            out = []
            for item in result or []:
                box, raw_text, score = item[0], item[1], item[2]
                text = normalise(str(raw_text))
                if len(item) > 4 and item[3] and item[4]:
                    # the recogniser emits per-character rows; when it gave us no
                    # spaces at all, gaps larger than a word break can restore them
                    cjk = sum(1 for ch in text if _is_cjk(ch))
                    if " " not in text and len(text) > 12 and cjk < 0.3 * len(text):
                        rebuilt = _text_from_chars(item[3], item[4], gap_ratio=0.62)
                        if rebuilt.count(" ") <= max(1, len(text) // 5):
                            text = rebuilt
                if not text.strip():
                    continue
                xs = [p[0] for p in box]
                ys = [p[1] for p in box]
                out.append({"bbox": [min(xs), min(ys), max(xs), max(ys)],
                            "text": text, "confidence": float(score)})
            return out

        return "rapidocr", run
    except Exception:
        pass
    exe = shutil.which("tesseract")
    if exe:
        def run_tess(png):
            # TSV gives one row per word with pixel boxes; the caller scales
            # pixels -> points, so real geometry has to come from here.
            proc = subprocess.run([exe, str(png), "stdout", "-l", "eng+chi_sim", "tsv"],
                                  capture_output=True, text=True, timeout=300)
            words = []
            for row in proc.stdout.splitlines()[1:]:
                cols = row.split("\t")
                if len(cols) < 12:
                    continue
                try:
                    level, left, top, width, height, conf = (
                        int(cols[0]), int(cols[6]), int(cols[7]), int(cols[8]),
                        int(cols[9]), float(cols[10]))
                except ValueError:
                    continue
                text = cols[11].strip()
                if level != 5 or not text or conf < 0:
                    continue
                words.append({"bbox": [float(left), float(top),
                                       float(left + width), float(top + height)],
                              "text": text, "confidence": max(0.0, min(1.0, conf / 100.0))})
            # group word boxes into lines by vertical centre, then order by x
            lines = []
            for word in sorted(words, key=lambda w: ((w["bbox"][1] + w["bbox"][3]) / 2, w["bbox"][0])):
                centre = (word["bbox"][1] + word["bbox"][3]) / 2
                height = max(1.0, word["bbox"][3] - word["bbox"][1])
                if lines and abs(centre - lines[-1]["centre"]) <= 0.55 * height:
                    line = lines[-1]
                    line["words"].append(word)
                    line["centre"] = (line["centre"] + centre) / 2
                    line["bbox"] = [min(line["bbox"][0], word["bbox"][0]),
                                    min(line["bbox"][1], word["bbox"][1]),
                                    max(line["bbox"][2], word["bbox"][2]),
                                    max(line["bbox"][3], word["bbox"][3])]
                else:
                    lines.append({"centre": centre, "bbox": list(word["bbox"]),
                                  "words": [word]})
            out = []
            for line in lines:
                words = sorted(line["words"], key=lambda w: w["bbox"][0])
                text = ""
                for word in words:
                    if not text:
                        text = word["text"]
                    elif _is_cjk(text[-1]) and _is_cjk(word["text"][0]):
                        text += word["text"]
                    else:
                        text += " " + word["text"]
                if not text.strip():
                    continue
                conf = sum(w["confidence"] for w in words) / len(words)
                out.append({"bbox": line["bbox"], "text": text.strip(), "confidence": conf})
            return out

        return "tesseract", run_tess
    return None, None


def render_page(pdf_path, page_index, out_dir, page_no, dpi=RENDER_DPI):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"page_{page_no:04d}.png"
    if target.exists() and target.stat().st_size > 0:
        return str(target)
    try:
        import pymupdf
    except Exception:
        exe = shutil.which("pdftoppm")
        if not exe:
            raise RuntimeError("cannot render page: neither PyMuPDF nor pdftoppm available")
        subprocess.run([exe, "-png", "-r", str(dpi), "-f", str(page_no), "-l", str(page_no),
                        str(pdf_path), str(out_dir / f"page_{page_no:04d}")],
                       check=True, capture_output=True, timeout=600)
        produced = out_dir / f"page_{page_no:04d}-{page_no}.png"
        if produced.exists():
            produced.replace(target)
        elif (out_dir / f"page_{page_no:04d}-{page_no:02d}.png").exists():
            (out_dir / f"page_{page_no:04d}-{page_no:02d}.png").replace(target)
        return str(target)
    doc = pymupdf.open(pdf_path)
    try:
        page = doc[page_index]
        pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB)
        pix.save(str(target))
    finally:
        doc.close()
    return str(target)


def _is_cjk(ch):
    return ("\u4e00" <= ch <= "\u9fff") or ch in FULLWIDTH_PUNCT


def _join_tokens(tokens):
    """Join OCR tokens of one visual line, restoring word spaces."""
    if not tokens:
        return ""
    widths = [max(1.0, t["bbox"][2] - t["bbox"][0]) / max(1, len(t["text"].strip())) for t in tokens]
    char_width = statistics.median(widths) if widths else 6.0
    out = []
    prev = None
    for tok in tokens:
        text = tok["text"].strip()
        if not text:
            continue
        if prev is not None:
            gap = tok["bbox"][0] - prev["bbox"][2]
            last_ch = out[-1][-1] if out and out[-1] else ""
            first_ch = text[0]
            cjk_pair = _is_cjk(last_ch) or _is_cjk(first_ch)
            if gap > char_width * 0.45 and not cjk_pair:
                out.append(" ")
            elif gap > char_width * 0.09 and cjk_pair:
                out.append(" ")
        out.append(text)
        prev = tok
    return "".join(out).strip()


def _to_lines(tokens):
    """Cluster tokens into visual lines by vertical overlap, then left-to-right."""
    rows = []
    for tok in sorted(tokens, key=lambda t: ((t["bbox"][1] + t["bbox"][3]) / 2.0, t["bbox"][0])):
        cy = (tok["bbox"][1] + tok["bbox"][3]) / 2.0
        height = max(1.0, tok["bbox"][3] - tok["bbox"][1])
        placed = False
        for row in rows:
            if abs(row["cy"] - cy) <= 0.55 * max(height, row["height"]):
                row["tokens"].append(tok)
                row["cy"] = (row["cy"] * (len(row["tokens"]) - 1) + cy) / len(row["tokens"])
                row["height"] = max(row["height"], height)
                placed = True
                break
        if not placed:
            rows.append({"cy": cy, "height": height, "tokens": [tok]})
    rows.sort(key=lambda r: r["cy"])
    lines = []
    for row in rows:
        toks = sorted(row["tokens"], key=lambda t: t["bbox"][0])
        text = _join_tokens(toks)
        if not text:
            continue
        bbox = [min(t["bbox"][0] for t in toks), min(t["bbox"][1] for t in toks),
                max(t["bbox"][2] for t in toks), max(t["bbox"][3] for t in toks)]
        conf = sum(t["confidence"] for t in toks) / len(toks)
        lines.append({"bbox": bbox, "text": text, "confidence": conf, "tokens": len(toks)})
    return lines


def _spans_of(line, size):
    bbox = line["bbox"]
    return {"text": line["text"], "size": round(size, 2), "font": "ocr",
            "origin": [bbox[0], bbox[3]], "bbox": bbox}


def _make_block(lines, page_no, idx):
    bbox = [min(l["bbox"][0] for l in lines), min(l["bbox"][1] for l in lines),
            max(l["bbox"][2] for l in lines), max(l["bbox"][3] for l in lines)]
    heights = [l["bbox"][3] - l["bbox"][1] for l in lines]
    size = max(6.0, statistics.median(heights) * 0.72)
    conf = sum(l["confidence"] for l in lines) / len(lines)
    return {
        "block_id": f"p{page_no:04d}_o{idx:03d}",
        "page": page_no,
        "bbox": bbox,
        "text": "\n".join(l["text"] for l in lines),
        "lines": [{"bbox": l["bbox"], "text": l["text"], "spans": [_spans_of(l, size)]}
                  for l in lines],
        "confidence": round(conf, 3),
        "ocr": True,
    }


def _blocks_from_lines(lines, page_no, page_height, page_width=None):
    """Group OCR lines into column-aware paragraph blocks.

    Image-only pages have no block structure, so one-block-per-line leaves layout
    analysis to guess column order from single lines and it reads row by row. Group
    lines into columns first (full-width lines act as band separators) so the same
    fragment/band logic as born-digital pages applies.
    """
    if not lines:
        return []
    width = page_width or max(l["bbox"][2] for l in lines) or 1.0
    lines = sorted(lines, key=lambda l: (l["bbox"][1], l["bbox"][0]))
    widths = [l["bbox"][2] - l["bbox"][0] for l in lines]
    full_ratio = 0.60
    blocks = []
    idx = 0

    def flush(bucket):
        nonlocal idx
        for column in sorted(bucket.keys(), key=lambda k: bucket[k][0]["bbox"][0]):
            run_lines = []
            prev_bottom = None
            for line in sorted(bucket[column], key=lambda l: l["bbox"][1]):
                h = max(1.0, line["bbox"][3] - line["bbox"][1])
                if run_lines and prev_bottom is not None and line["bbox"][1] - prev_bottom > 1.7 * h:
                    idx += 1
                    blocks.append(_make_block(run_lines, page_no, idx))
                    run_lines = []
                run_lines.append(line)
                prev_bottom = line["bbox"][3]
            if run_lines:
                idx += 1
                blocks.append(_make_block(run_lines, page_no, idx))
        bucket.clear()

    bucket = {}
    for line in lines:
        lw = line["bbox"][2] - line["bbox"][0]
        if lw >= full_ratio * width:
            flush(bucket)
            idx += 1
            blocks.append(_make_block([line], page_no, idx))
            continue
        key = round(line["bbox"][0] / (0.05 * width))
        bucket.setdefault(key, []).append(line)
    flush(bucket)
    return blocks


def process_image_pages(doc_info, image_dir, ocr=True):
    """Render text-less pages, OCR them, and hand the result to layout."""
    name, engine = ocr_engine() if ocr else (None, None)
    report = {"engine": name, "rendered_dpi": RENDER_DPI, "pages": [], "handoff": "vision"}
    for page in doc_info.get("pages", []):
        if page.get("text_layer") != "absent":
            continue
        png = render_page(doc_info["path"], page["page_index"], image_dir, page["page"])
        page["render"] = png
        record = {"page": page["page"], "image": png, "engine": name,
                  "chars": 0, "confidence": 0.0}
        lines = []
        if engine:
            try:
                tokens = engine(png)
                lines = _to_lines(tokens)
            except Exception as exc:
                record["error"] = f"{type(exc).__name__}: {exc}"
                lines = []
        if lines:
            # OCR boxes are in rendered pixels; layout works in PDF points
            scale = 72.0 / float(RENDER_DPI)
            for line in lines:
                line["bbox"] = [round(v * scale, 2) for v in line["bbox"]]
            page["ocr_lines"] = [{k: v for k, v in l.items() if k != "tokens"} for l in lines]
            page["blocks"] = _blocks_from_lines(lines, page["page"], page["height"],
                                                page.get("width"))
            page["text_layer"] = "ocr"
            page["char_count"] = sum(len(l["text"]) for l in lines)
            conf = sum(l["confidence"] for l in lines) / len(lines)
            record.update({"chars": page["char_count"], "confidence": round(conf, 3),
                           "lines": len(lines)})
            page.setdefault("issues", []).append({
                "level": "info", "code": "ocr_text_used",
                "message": f"{name} transcribed {len(lines)} lines (mean confidence {conf:.2f}); "
                           "OCR text is machine-read and may contain character errors"})
            low = [l for l in lines if l["confidence"] < LOW_CONFIDENCE]
            if low:
                page.setdefault("issues", []).append({
                    "level": "warn", "code": "ocr_low_confidence",
                    "message": f"{len(low)} line(s) below confidence {LOW_CONFIDENCE}: "
                               + "; ".join(l["text"][:40] for l in low[:3])})
                page["text_layer"] = "ocr_low_confidence"
        else:
            page.setdefault("issues", []).append({
                "level": "warn", "code": "no_text_layer" if not engine else "ocr_empty",
                "message": ("page has no text layer; image rendered for visual reading at " + png
                            if not engine else f"{name} produced no text at {png}")})
            doc_info.setdefault("unreadable", []).append(
                {"page": page["page"], "reason": "no_text_layer", "image": png,
                 "how_to_read": "open the image and transcribe it; mark uncertain words"})
        report["pages"].append(record)
    doc_info["ocr"] = report
    return report
