#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""extract_sources.py - read source material (paper PDF, DOCX, PPTX, TXT/MD) into a
plain-text digest with page/section anchors, so every slide can carry a truthful locator.

Usage:
  python extract_sources.py --in /app/work/paper.pdf --out /app/work/source_text.txt
  python extract_sources.py --in /app/work/notes.docx --out ... --json ...
  python extract_sources.py --case /input/case.json --work /app/work

PDF extraction order:
  1. PyMuPDF (fitz) if installed
  2. pdftotext (poppler) if on PATH
  3. pdflite.py (pure standard library, bundled with this skill)
A scanned PDF with no text layer reports "no_text_layer" honestly; do not invent text.
Exit code is 0 unless --strict is given.
"""
import argparse
import glob
import json
import os
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)


def _read_pdf(path):
    """Return (pages_text, anchors, method, warnings); pages_text is a single string."""
    warnings = []
    try:
        import fitz  # PyMuPDF
        doc = fitz.open(path)
        out = []
        anchors = []
        for i, page in enumerate(doc, 1):
            txt = page.get_text("text") or ""
            anchors.append("=== PAGE %d ===" % i)
            out.append("=== PAGE %d ===\n%s" % (i, txt))
        if not "".join(out).strip():
            raise RuntimeError("no_text_layer: PDF pages contain no extractable text")
        return "\n".join(out), anchors, "pymupdf", warnings
    except ImportError:
        pass
    except Exception as exc:
        warnings.append("pymupdf failed: %r" % (exc,))
    import shutil
    exe = shutil.which("pdftotext")
    if exe:
        try:
            proc = subprocess.run([exe, "-layout", path, "-"], capture_output=True,
                                  text=True, timeout=120)
            if proc.returncode == 0 and proc.stdout.strip():
                pages = proc.stdout.split("\f")
                out = []
                anchors = []
                for i, page in enumerate(pages, 1):
                    if i == len(pages) and not page.strip():
                        continue
                    anchors.append("=== PAGE %d ===" % i)
                    out.append("=== PAGE %d ===\n%s" % (i, page))
                return "\n".join(out), anchors, "pdftotext", warnings
            warnings.append("pdftotext failed rc=%s" % proc.returncode)
        except Exception as exc:
            warnings.append("pdftotext failed: %r" % (exc,))
    try:
        import pdflite
        pages = pdflite.extract_pages(path)
        out = []
        anchors = []
        for pno, blocks in pages:
            anchors.append("=== PAGE %s ===" % pno)
            text = "\n\n".join(
                (b.get("text") if isinstance(b, dict) else str(b)) for b in blocks)
            out.append("=== PAGE %s ===\n%s" % (pno, text))
        body = "\n".join(out)
        if not body.strip():
            raise RuntimeError("no_text_layer: PDF pages contain no extractable text")
        return body, anchors, "pdflite", warnings
    except ImportError:
        warnings.append("pdflite not bundled")
    except Exception as exc:
        warnings.append("pdflite failed: %r" % (exc,))
    return "", [], "none", warnings + ["no_text_layer: no PDF text extractor available"]


def _read_docx(path):
    try:
        import docx
        d = docx.Document(path)
        paras = [p.text for p in d.paragraphs if p.text.strip()]
        tables = []
        for t in d.tables:
            rows = [" | ".join(c.text.strip() for c in r.cells) for r in t.rows]
            tables.append("\n".join(rows))
        body = "\n".join(paras)
        for i, t in enumerate(tables, 1):
            body += "\n\n=== TABLE %d ===\n%s" % (i, t)
        return body, ["=== PARAGRAPHS ==="] + ["=== TABLE %d ===" % i for i in
                                               range(1, len(tables) + 1)], "python-docx", []
    except ImportError:
        pass
    except Exception as exc:
        return "", [], "none", ["docx read failed: %r" % (exc,)]
    # stdlib fallback: unzip document.xml and strip tags
    try:
        with zipfile.ZipFile(path) as z:
            import re
            xml = z.read("word/document.xml").decode("utf-8", "replace")
        paras = re.findall(r"<w:t[^>]*>([^<]*)</w:t>", xml)
        text = "".join(paras)
        return text, ["=== WORD XML ==="], "stdlib-docx", ["python-docx missing; text stripped from XML"]
    except Exception as exc:
        return "", [], "none", ["docx stdlib fallback failed: %r" % (exc,)]


def _read_pptx(path):
    try:
        from pptx import Presentation
        prs = Presentation(path)
        out = []
        anchors = []
        for i, slide in enumerate(prs.slides, 1):
            anchors.append("=== SLIDE %d ===" % i)
            buf = ["=== SLIDE %d ===" % i]
            for shp in slide.shapes:
                if getattr(shp, "has_text_frame", False) and shp.has_text_frame:
                    txt = shp.text_frame.text.strip()
                    if txt:
                        buf.append("[%s] %s" % (shp.name, txt))
                if getattr(shp, "has_table", False) and shp.has_table:
                    rows = [" | ".join(c.text.strip() for c in r.cells) for r in shp.table.rows]
                    buf.append("[TABLE] " + "\n".join(rows))
            try:
                if slide.has_notes_slide and slide.notes_slide.notes_text_frame.text.strip():
                    buf.append("[NOTES] " + slide.notes_slide.notes_text_frame.text.strip())
            except Exception:
                pass
            out.append("\n".join(buf))
        return "\n\n".join(out), anchors, "python-pptx", []
    except ImportError:
        return "", [], "none", ["python-pptx missing; cannot extract pptx"]
    except Exception as exc:
        return "", [], "none", ["pptx read failed: %r" % (exc,)]


def _read_text(path):
    for enc in ("utf-8", "utf-8-sig", "gb18030", "latin-1"):
        try:
            with open(path, encoding=enc) as fh:
                return fh.read(), ["=== FILE ==="], "text", []
        except UnicodeDecodeError:
            continue
    return "", [], "none", ["text decode failed"]


def extract_file(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        return _read_pdf(path)
    if ext == ".docx":
        return _read_docx(path)
    if ext == ".pptx":
        return _read_pptx(path)
    if ext in (".txt", ".md", ".markdown", ".json", ".yaml", ".yml", ".csv", ".tex", ".bib"):
        return _read_text(path)
    return "", [], "none", ["unsupported file type: %s" % ext]


def collect_inputs(case_path=None, input_dir="/input", work_dir=None):
    """List candidate input files (recursive) from an input dir, filtered for data files."""
    exts = (".pdf", ".docx", ".pptx", ".txt", ".md", ".json", ".csv", ".tex", ".bib")
    found = []
    roots = [input_dir] if input_dir and os.path.isdir(input_dir) else []
    if case_path:
        try:
            case = json.load(open(case_path, encoding="utf-8"))
        except Exception:
            case = {}
        # follow common path fields if they point to real files
        def walk_paths(obj):
            if isinstance(obj, dict):
                for k, v in obj.items():
                    if isinstance(v, str) and (v.startswith("/") or v.startswith("./")) \
                            and v.lower().endswith(exts):
                        if os.path.isfile(v):
                            found.append(v)
                    else:
                        walk_paths(v)
            elif isinstance(obj, list):
                for it in obj:
                    walk_paths(it)
        walk_paths(case)
        for root in roots:
            for p in glob.glob(os.path.join(root, "**", "*"), recursive=True):
                if os.path.isfile(p) and p.lower().endswith(exts) and p not in found:
                    found.append(p)
    seen = set()
    uniq = []
    for p in found:
        ap = os.path.abspath(p)
        if ap not in seen:
            seen.add(ap)
            uniq.append(ap)
    return uniq


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--in", dest="inp", default=None, help="single input file")
    ap.add_argument("--out", default=None, help="combined plain-text output")
    ap.add_argument("--json", dest="json_out", default=None, help="per-file report JSON")
    ap.add_argument("--case", default=None, help="case.json (to discover referenced inputs)")
    ap.add_argument("--input-dir", default="/input")
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args(argv)
    files = [args.inp] if args.inp else collect_inputs(args.case, args.input_dir)
    report = {"files": [], "warnings": []}
    chunks = []
    for p in files:
        if not p or not os.path.isfile(p):
            report["files"].append({"path": p, "status": "missing"})
            continue
        try:
            text, anchors, method, warnings = extract_file(p)
        except Exception as exc:
            text, anchors, method, warnings = "", [], "none", [repr(exc)]
        entry = {"path": p, "method": method, "chars": len(text),
                 "pages": len(anchors), "anchors": anchors,
                 "status": "ok" if text.strip() else "no_text",
                 "warnings": warnings}
        report["files"].append(entry)
        report["warnings"] += warnings
        if text.strip():
            chunks.append("# SOURCE: %s\n%s\n" % (os.path.basename(p), text))
        else:
            chunks.append("# SOURCE: %s\n[NO EXTRACTABLE TEXT - do not invent content]\n"
                          % os.path.basename(p))
    combined = "\n".join(chunks)
    if args.out:
        d = os.path.dirname(os.path.abspath(args.out))
        if d:
            os.makedirs(d, exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(combined)
        print("extract_sources: %d file(s), %d chars -> %s" % (len(files), len(combined),
                                                              args.out))
    else:
        print(combined[:20000])
    if args.json_out:
        d = os.path.dirname(os.path.abspath(args.json_out))
        if d:
            os.makedirs(d, exist_ok=True)
        with open(args.json_out, "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=2)
        print("extract_sources: report ->", args.json_out)
    failed = [f for f in report["files"] if f.get("status") != "ok"]
    for f in failed:
        print("  WARN no text:", f.get("path"), f.get("warnings"))
    if args.strict and failed and args.inp:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
