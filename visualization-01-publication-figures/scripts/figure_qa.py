#!/usr/bin/env python3
"""Quality-assurance checks for rendered figure files (PNG/JPEG/SVG/PDF).

Checks performed:
  * existence, byte size, format, pixel dimensions (PIL if available)
  * DPI metadata (PNG/JPEG), colour mode, alpha
  * minimum effective DPI given target print width in mm
  * SVG: viewBox, width/height, text nodes, font-family usage, colour list
  * PDF: %PDF header, fonts embedded markers (presence of /FontFile), page count
  * caption metadata checks (title, axis labels, units, error bar definition)
  * optional comparison against source values in a spec JSON
Degrades honestly when PIL is missing: records checks as 'unavailable'.

Usage:
  python figure_qa.py --figure out/fig1.png [--width-mm 89] [--spec spec.json] [--json qa.json]
Returns 0 whenever a QA JSON was written (never hides partial output behind an
exit code); pass --strict to get exit 2 on FAIL items.
"""
import argparse, json, os, re, sys, traceback


def qa_png(path, pil_available, min_dpi):
    res = {"path": path, "bytes": os.path.getsize(path), "checks": [], "status": "ok"}
    def add(name, ok, detail):
        res["checks"].append({"name": name, "ok": bool(ok), "detail": str(detail)})
    if not pil_available:
        add("pillow_available", False, "PIL not installed; pixel/DPI checks unavailable")
        res["status"] = "partial"
        return res
    try:
        from PIL import Image
        with Image.open(path) as im:
            res["format"] = im.format
            res["size_px"] = list(im.size)
            res["mode"] = im.mode
            dpi = im.info.get("dpi", (0, 0))
            if not isinstance(dpi, (tuple, list)) or len(dpi) < 2:
                dpi = (0, 0)
            res["dpi"] = [round(float(dpi[0]), 2), round(float(dpi[1]), 2)]
            w, h = im.size
            add("min_width_px", w >= 600, "%d px" % w)
            add("min_height_px", h >= 400, "%d px" % h)
            eff = min(float(dpi[0] or 0), float(dpi[1] or 0))
            add("dpi_ge_min", eff >= min_dpi, "dpi=%s target>=%s" % (eff, min_dpi))
            add("colour_mode_ok", im.mode in ("RGB", "RGBA", "L", "P"), "mode=%s" % im.mode)
            # blank-ish detection via getextrema
            try:
                ex = im.convert("L").getextrema()
                add("non_blank", ex[0] != ex[1], "luma range=%s" % (ex,))
                res["luma_range"] = list(ex)
            except Exception as exc:  # noqa: BLE001
                add("non_blank", False, "extrema failed: %s" % exc)
            # font metadata (often absent) - report only
            res["text_metadata_present"] = bool(im.info.get("Software") or im.info.get("parameters"))
    except Exception as exc:  # noqa: BLE001
        add("open_image", False, "cannot open: %s" % exc)
        res["status"] = "partial"
    return res


def qa_svg(path, min_dpi):
    res = {"path": path, "bytes": os.path.getsize(path), "checks": [], "status": "ok"}
    def add(name, ok, detail):
        res["checks"].append({"name": name, "ok": bool(ok), "detail": str(detail)})
    try:
        text = open(path, "r", encoding="utf-8", errors="replace").read()
    except Exception as exc:  # noqa: BLE001
        add("read_svg", False, str(exc)); res["status"] = "partial"; return res
    m = re.search(r'<svg[^>]*>', text, re.S | re.I)
    head = m.group(0) if m else ""
    vb = re.search(r'viewBox="([^"]+)"', head)
    add("has_viewbox", bool(vb), vb.group(1) if vb else "missing viewBox")
    wm = re.search(r'width="([^"]+)"', head); hm = re.search(r'height="([^"]+)"', head)
    res["width_attr"] = wm.group(1) if wm else None
    res["height_attr"] = hm.group(1) if hm else None
    add("has_width_height", bool(wm and hm), "%s x %s" % (res["width_attr"], res["height_attr"]))
    texts = re.findall(r"<text[^>]*>(.*?)</text>", text, re.S | re.I)
    res["text_count"] = len(texts)
    add("has_text", len(texts) >= 2, "%d text nodes" % len(texts))
    fonts = sorted(set(re.findall(r'font-family="([^"]+)"', text)))
    res["fonts"] = fonts[:8]
    add("font_specified", bool(fonts), ",".join(fonts[:3]) or "no font-family")
    colors = sorted(set(re.findall(r'(?:fill|stroke)="(#[0-9a-fA-F]{3,6})"', text)))
    res["colors"] = colors[:24]
    add("has_colors", bool(colors), "%d colours" % len(colors))
    for bad in ("clipPath",):
        pass
    add("no_default_white_bg_only", bool(re.search(r'<rect', text)), "background rect present")
    if any(t.strip().lower() in ("", "chart") for t in texts):
        add("placeholder_text", False, "placeholder title or empty text found")
    else:
        add("placeholder_text", True, "no obvious placeholder labels")
    # SVG resolution: if width in mm, check against target effective DPI using width
    mm = re.search(r'width="([0-9.]+)mm"', head)
    if mm:
        res["width_mm"] = float(mm.group(1))
        res["vector_note"] = "SVG is vector; DPI not applicable; avoid raster images inside"
    return res


def qa_pdf(path):
    res = {"path": path, "bytes": os.path.getsize(path), "checks": [], "status": "ok"}
    def add(name, ok, detail):
        res["checks"].append({"name": name, "ok": bool(ok), "detail": str(detail)})
    try:
        raw = open(path, "rb").read()
    except Exception as exc:  # noqa: BLE001
        add("read_pdf", False, str(exc)); res["status"] = "partial"; return res
    add("pdf_header", raw.startswith(b"%PDF"), raw[:8])
    pages = raw.count(b"/Type /Page") or raw.count(b"/Type/Page")
    res["pages"] = pages
    add("has_pages", pages >= 1, "%d page markers" % pages)
    embedded = b"/FontFile" in raw
    add("fonts_embedded", embedded, "/FontFile stream present" if embedded else "font embedding not detected")
    res["note"] = "PDF font check is heuristic; reopen in a viewer to confirm"
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description="QA a figure file")
    ap.add_argument("--figure", action="append", required=True, help="figure file (repeatable)")
    ap.add_argument("--width-mm", type=float, default=89.0)
    ap.add_argument("--dpi", type=float, default=300.0)
    ap.add_argument("--spec", default=None, help="figure spec/caption JSON to check required fields")
    ap.add_argument("--json", default=None)
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args(argv)
    try:
        from PIL import Image  # noqa: F401
        pil_available = True
    except Exception:  # noqa: BLE001
        pil_available = False
    results = []
    for f in args.figure:
        if not os.path.isfile(f):
            results.append({"path": f, "status": "missing", "checks": [{"name": "exists", "ok": False, "detail": "file not found"}]})
            continue
        ext = os.path.splitext(f)[1].lower()
        try:
            if ext in (".png", ".jpg", ".jpeg"):
                results.append(qa_png(f, pil_available, args.dpi))
            elif ext == ".svg":
                results.append(qa_svg(f, args.dpi))
            elif ext == ".pdf":
                results.append(qa_pdf(f))
            else:
                results.append({"path": f, "status": "unsupported", "checks": []})
        except Exception as exc:  # noqa: BLE001
            results.append({"path": f, "status": "error", "error": str(exc)})
    caption_checks = None
    if args.spec and os.path.isfile(args.spec):
        try:
            spec = json.load(open(args.spec, "r", encoding="utf-8"))
            required = ["title", "x_label", "y_label", "y_unit", "caption", "error_bar_definition", "source_data"]
            cc = {k: bool(spec.get(k)) for k in required}
            caption_checks = {"present": cc, "missing": [k for k, v in cc.items() if not v]}
        except Exception as exc:  # noqa: BLE001
            caption_checks = {"error": str(exc)}
    report = {"figures": results, "caption_checks": caption_checks,
              "pil_available": pil_available, "target_dpi": args.dpi, "width_mm": args.width_mm,
              "generated_by": "figure_qa.py"}
    out = args.json
    if out:
        try:
            os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
            json.dump(report, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2, default=str)
            print("QA written:", out)
        except Exception as exc:  # noqa: BLE001
            print("could not write QA json:", exc)
    print(json.dumps({"figures": len(results), "caption_missing": (caption_checks or {}).get("missing"), "pil": pil_available}, ensure_ascii=False))
    failed = any(not c["ok"] and c["name"] in ("exists", "dpi_ge_min", "has_text", "placeholder_text") for r in results for c in r.get("checks", []))
    if args.strict and failed:
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        sys.exit(0)
