#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""edit_deck.py - apply an instructed, versioned edit to an existing .pptx.

Operations (edits JSON: {"version": "v2", "change_log": "...", "operations": [...]}):
  {"op": "replace_text", "from": "old", "to": "new", "slide": 3}      # slide 0/omitted = all slides
  {"op": "delete_slide", "slide": 5}                                   # 1-based
  {"op": "duplicate_slide", "slide": 2}
  {"op": "reorder", "order": [1, 2, 4, 3]}
  {"op": "set_title", "slide": 2, "text": "..."}
  {"op": "set_notes", "slide": 2, "text": "..."}
  {"op": "set_bullets", "slide": 2, "texts": ["...", ...]}
  {"op": "insert_image", "slide": 3, "image": "fig.png", "box": [l,t,w,h],
   "rel_box": [l,t,w,h], "caption": "Figure 2. ..."}
  {"op": "append_slide", "slide": { ... same schema as build_deck outline item ... }}
  {"op": "set_font_pair", "latin": "...", "east_asian": "..."}

Untouched slides keep their XML; a per-slide diff and a changelog are written. The
previous version is kept to --keep-previous when given. Every failure is recorded in the
report (JSON) and the script exits 0 so a partial-but-honest result.json can still be
written by the caller.
"""
import argparse
import copy
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

try:
    from deck_tools import diff_decks, sha256_file, write_json
except Exception:  # pragma: no cover
    def write_json(path, obj):
        d = os.path.dirname(os.path.abspath(path))
        if d:
            os.makedirs(d, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, ensure_ascii=False, indent=2)

    def diff_decks(a, b):
        return {"error": "deck_tools unavailable"}

    def sha256_file(path):
        return None


def _iter_shapes(shapes):
    for shp in shapes:
        yield shp
        if getattr(shp, "shape_type", None) is not None and hasattr(shp, "shapes"):
            for sub in _iter_shapes(shp.shapes):
                yield sub


def _all_text_frames(slide):
    """Yield (shape_name, text_frame) for shapes, tables, and grouped shapes."""
    for shp in _iter_shapes(slide.shapes):
        try:
            if shp.has_text_frame and shp.text_frame is not None:
                yield shp.name, shp.text_frame
        except Exception:
            pass
        try:
            if getattr(shp, "has_table", False) and shp.has_table:
                for row in shp.table.rows:
                    for cell in row.cells:
                        yield shp.name + " (cell)", cell.text_frame
        except Exception:
            pass


def _replace_in_tf(tf, old, new):
    n = 0
    for p in tf.paragraphs:
        full = "".join(r.text for r in p.runs)
        if old not in full:
            continue
        if len(p.runs) == 1:
            p.runs[0].text = p.runs[0].text.replace(old, new)
            n += 1
            continue
        # split across runs: keep first run's formatting, put the whole replaced text there
        replaced = full.replace(old, new)
        if p.runs:
            p.runs[0].text = replaced
            for r in p.runs[1:]:
                r.text = ""
            n += 1
    return n


def _replace_text_slide(slide, old, new):
    n = 0
    for _, tf in _all_text_frames(slide):
        n += _replace_in_tf(tf, old, new)
    try:
        if slide.has_notes_slide:
            n += _replace_in_tf(slide.notes_slide.notes_text_frame, old, new)
    except Exception:
        pass
    return n


def _find_title(slide):
    try:
        from pptx.enum.shapes import PP_PLACEHOLDER
        for ph in slide.placeholders:
            try:
                t = ph.placeholder_format.type
                if t in (PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE):
                    return ph
            except Exception:
                pass
    except Exception:
        pass
    try:
        return slide.shapes.title
    except Exception:
        return None


def _delete_slide(prs, index):
    """Delete 0-based slide index, removing its sldId and relationship."""
    sldIdLst = prs.slides._sldIdLst
    sld_ids = list(sldIdLst)
    if index < 0 or index >= len(sld_ids):
        raise IndexError("slide index out of range: %d" % index)
    element = sld_ids[index]
    rId = element.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
    sldIdLst.remove(element)
    try:
        prs.part.drop_rel(rId)
    except Exception:
        pass


def _duplicate_slide(prs, index):
    """Duplicate 0-based slide (shapes, image/chart rels, notes) and return new slide."""
    from pptx.util import Emu
    src = prs.slides[index]
    # python-pptx derives the new slide partname from len(sldIdLst)+1, which can
    # collide with an existing slide after a deletion (e.g. delete slide 4 of 6 ->
    # next name slide6.xml already exists). Pick a free partname explicitly.
    want_partname = None
    try:
        want_partname = prs.part.package.next_partname('/ppt/slides/slide%d.xml')
    except Exception:
        pass
    dest = prs.slides.add_slide(src.slide_layout)
    if want_partname is not None and str(dest.part.partname) != str(want_partname):
        dest.part.partname = want_partname
    # remove placeholders cloned from layout so the copy is identical to source
    for shp in list(dest.shapes):
        shp._element.getparent().remove(shp._element)
    # map source rIds -> destination rIds for non-layout relationships
    rMap = {}
    for rId, rel in src.part.rels.items():
        try:
            if rel.reltype.endswith("/slideLayout") or rel.reltype.endswith("/notesSlide"):
                continue
            if rel.is_external:
                new_rId = dest.part.relate_to(rel.target_ref, rel.reltype, is_external=True)
            else:
                new_rId = dest.part.relate_to(rel.target_part, rel.reltype)
            rMap[rId] = new_rId
        except Exception:
            continue
    XML_NS_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
    from lxml import etree
    for shp in src.shapes:
        el = copy.deepcopy(shp._element)
        for node in el.iter():
            for attr in list(node.attrib.keys()):
                if attr.startswith(XML_NS_R):
                    old_r = node.attrib[attr]
                    if old_r in rMap:
                        node.attrib[attr] = rMap[old_r]
        dest.shapes._spTree.insert_element_before(el, "p:extLst")
    try:
        if src.has_notes_slide:
            dest.notes_slide.notes_text_frame.text = src.notes_slide.notes_text_frame.text
    except Exception:
        pass
    return dest


def _reorder(prs, order):
    """order: 1-based list of current slide numbers giving the new order."""
    sldIdLst = prs.slides._sldIdLst
    elements = list(sldIdLst)
    n = len(elements)
    if sorted(order) != list(range(1, n + 1)):
        raise ValueError("reorder must be a permutation of 1..%d, got %r" % (n, order))
    for el in elements:
        sldIdLst.remove(el)
    for i in order:
        sldIdLst.append(elements[i - 1])


def apply_edits(in_path, out_path, edits, report_path=None, keep_previous=None):
    report = {"status": "ok", "in": os.path.abspath(in_path), "out": os.path.abspath(out_path),
              "version": edits.get("version"), "change_log": edits.get("change_log"),
              "applied": [], "warnings": [], "errors": [],
              "in_sha256": None, "out_sha256": None, "diff": None}
    try:
        report["in_sha256"] = sha256_file(in_path)
        from pptx import Presentation
        from deck_tools import estimate_overflow
        import build_deck as bd
    except Exception as exc:
        report.update({"status": "unavailable", "error": repr(exc)})
        if report_path:
            write_json(report_path, report)
        return report
    try:
        if keep_previous:
            d = os.path.dirname(os.path.abspath(keep_previous))
            if d:
                os.makedirs(d, exist_ok=True)
            shutil.copyfile(in_path, keep_previous)
            report["previous_version_kept"] = os.path.abspath(keep_previous)
        prs = Presentation(in_path)
        fp = {"latin": None, "east_asian": None}
        ops = edits.get("operations") or []
        for oi, op in enumerate(ops):
            opname = op.get("op")
            try:
                if opname == "replace_text":
                    old, new = str(op.get("from", "")), str(op.get("to", ""))
                    slide_no = int(op.get("slide", 0) or 0)
                    targets = [prs.slides[slide_no - 1]] if slide_no else list(prs.slides)
                    total = sum(_replace_text_slide(s, old, new) for s in targets)
                    report["applied"].append({"op": opname, "from": old, "to": new,
                                              "slide": slide_no or "all", "count": total})
                elif opname == "delete_slide":
                    _delete_slide(prs, int(op["slide"]) - 1)
                    report["applied"].append({"op": opname, "slide": op["slide"]})
                elif opname == "duplicate_slide":
                    _duplicate_slide(prs, int(op["slide"]) - 1)
                    report["applied"].append({"op": opname, "slide": op["slide"]})
                elif opname == "reorder":
                    _reorder(prs, [int(x) for x in op["order"]])
                    report["applied"].append({"op": opname, "order": op["order"]})
                elif opname == "set_title":
                    slide = prs.slides[int(op["slide"]) - 1]
                    ph = _find_title(slide)
                    if ph is None:
                        report["warnings"].append("set_title: no title placeholder on slide %s"
                                                  % op["slide"])
                    else:
                        tf = ph.text_frame
                        tf.clear()
                        run = tf.paragraphs[0].add_run()
                        run.text = str(op.get("text", ""))
                        report["applied"].append({"op": opname, "slide": op["slide"]})
                elif opname == "set_notes":
                    slide = prs.slides[int(op["slide"]) - 1]
                    slide.notes_slide.notes_text_frame.text = str(op.get("text", ""))
                    report["applied"].append({"op": opname, "slide": op["slide"]})
                elif opname == "set_bullets":
                    slide = prs.slides[int(op["slide"]) - 1]
                    bodies = [ph for ph in slide.placeholders
                              if str(getattr(ph, "placeholder_format", None)) is not None]
                    target = None
                    for ph in slide.placeholders:
                        tname = bd._ph_type(ph)
                        if tname in ("BODY", "OBJECT"):
                            target = ph
                            break
                    if target is None:
                        report["warnings"].append("set_bullets: no body placeholder slide %s"
                                                  % op["slide"])
                    else:
                        from pptx.util import Pt
                        texts = op.get("texts") or []
                        max_pt = float(op.get("max_pt", 20))
                        min_pt = float(op.get("min_pt", 12))
                        tf = target.text_frame
                        tf.clear()
                        first = True
                        for item in texts:
                            if isinstance(item, str):
                                item = {"text": item}
                            p = tf.paragraphs[0] if first else tf.add_paragraph()
                            first = False
                            p.level = int(item.get("level", 0) or 0)
                            run = p.add_run()
                            run.text = str(item.get("text", ""))
                            run.font.size = Pt(max_pt)
                            if item.get("bold") is not None:
                                run.font.bold = bool(item["bold"])
                        size = max_pt
                        est = estimate_overflow(target)
                        while est.get("ratio", 0) > 1.0 and size - 2 >= min_pt:
                            size -= 2
                            for p in tf.paragraphs:
                                for r in p.runs:
                                    r.font.size = Pt(size)
                            est = estimate_overflow(target)
                        report["applied"].append({"op": opname, "slide": op["slide"],
                                                  "items": len(texts), "final_pt": size,
                                                  "final_ratio": est.get("ratio", 0)})
                        if est.get("ratio", 0) > 1.0:
                            report["warnings"].append(
                                "set_bullets slide %s still estimated to overflow at %.1fpt"
                                % (op["slide"], size))
                elif opname == "insert_image":
                    from pptx.util import Inches, Emu
                    slide = prs.slides[int(op["slide"]) - 1]
                    image = op.get("image")
                    if image and not os.path.isfile(image):
                        alt = os.path.join(os.getcwd(), image)
                        image = alt if os.path.isfile(alt) else image
                    if not image or not os.path.isfile(image):
                        report["warnings"].append("insert_image: file not found %r" % op.get("image"))
                    else:
                        W, H = prs.slide_width, prs.slide_height
                        box = op.get("box")
                        rb = op.get("rel_box")
                        if rb:
                            left, top = int(W * rb[0]), int(H * rb[1])
                            w, h = int(W * rb[2]), int(H * rb[3])
                        elif box:
                            left, top = int(float(box[0]) * 914400), int(float(box[1]) * 914400)
                            w, h = int(float(box[2]) * 914400), int(float(box[3]) * 914400)
                        else:
                            left, top = int(W * 0.52), int(H * 0.2)
                            w, h = int(W * 0.44), int(H * 0.62)
                        pic = slide.shapes.add_picture(image, Emu(left), Emu(top))
                        try:
                            pw, ph_ = pic.image.size
                            src_as = pw / float(ph_)
                            box_as = float(w) / float(h)
                            if src_as >= box_as:
                                nw, nh = w, int(w / src_as)
                            else:
                                nh, nw = h, int(h * src_as)
                            pic.width, pic.height = nw, nh
                            pic.left = left + (w - nw) // 2
                            pic.top = top + (h - nh) // 2
                        except Exception:
                            pass
                        caption = op.get("caption")
                        if caption:
                            bottom = pic.top + pic.height
                            if bottom + Inches(0.4) < H - Inches(0.15):
                                tb = slide.shapes.add_textbox(pic.left, bottom, pic.width, Inches(0.4))
                                tb.name = "Figure caption"
                                tb.text_frame.text = str(caption)
                        report["applied"].append({"op": opname, "slide": op["slide"],
                                                  "image": image})
                elif opname == "append_slide":
                    spec = op.get("slide") or {}
                    b = bd.DeckBuilder.__new__(bd.DeckBuilder)
                    b.prs = prs
                    b._Inches = __import__("pptx.util", fromlist=["Inches"]).Inches
                    b.font_pair = None
                    b.log, b.warnings = [], []
                    slide, layout = b.add_slide(spec.get("layout"), spec.get("role") or "bullets",
                                                edits.get("layout_map") or {})
                    if spec.get("title") is not None:
                        b.add_title(slide, spec.get("title"))
                    if spec.get("bullets"):
                        b.add_bullets(slide, spec["bullets"],
                                      max_pt=float(spec.get("max_pt", 20)),
                                      min_pt=float(spec.get("min_pt", 12)))
                    if spec.get("image"):
                        W, H = prs.slide_width, prs.slide_height
                        bbox = bd._box_from_slide(slide, W, H, spec)
                        b.add_image(slide, spec["image"], box=bbox,
                                    caption=spec.get("image_caption"))
                    if spec.get("notes"):
                        b.set_notes(slide, spec["notes"])
                    report["warnings"] += b.warnings
                    report["applied"].append({"op": opname, "layout": layout.name,
                                              "title": spec.get("title", "")})
                elif opname == "set_font_pair":
                    fp["latin"] = op.get("latin") or fp["latin"]
                    fp["east_asian"] = op.get("east_asian") or fp["east_asian"]
                    if fp["latin"]:
                        for slide in prs.slides:
                            for _, tf in _all_text_frames(slide):
                                for p in tf.paragraphs:
                                    for r in p.runs:
                                        r.font.name = fp["latin"]
                                        if fp["east_asian"]:
                                            try:
                                                from pptx.oxml.ns import qn
                                                rPr = r._r.get_or_add_rPr()
                                                el = rPr.find(qn("a:ea"))
                                                if el is None:
                                                    el = rPr.makeelement(qn("a:ea"), {})
                                                    rPr.append(el)
                                                el.set("typeface", fp["east_asian"])
                                            except Exception:
                                                pass
                    report["applied"].append({"op": opname, **fp})
                else:
                    report["warnings"].append("unknown op %r (index %d)" % (opname, oi))
            except Exception as exc:
                report["errors"].append({"op": opname, "index": oi, "error": repr(exc),
                                         "message": str(exc)})
        d = os.path.dirname(os.path.abspath(out_path))
        if d:
            os.makedirs(d, exist_ok=True)
        prs.save(out_path)
        report["out_sha256"] = sha256_file(out_path)
        report["slide_count"] = len(prs.slides)
        try:
            report["diff"] = diff_decks(in_path, out_path)
        except Exception as exc:
            report["warnings"].append("diff unavailable: %r" % (exc,))
        if report["errors"]:
            report["status"] = "partial"
    except Exception as exc:
        report.update({"status": "error", "error": repr(exc)})
    if report_path:
        write_json(report_path, report)
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--in", dest="inp", required=False, help="input deck (required unless "
                    "--new-from-outline is used)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--edits", required=True, help="edits JSON file")
    ap.add_argument("--report", default=None)
    ap.add_argument("--keep-previous", default=None,
                    help="path where the pre-edit deck is copied (rollback copy)")
    ap.add_argument("--template", default=None,
                    help="with --new-from-outline: template .pptx to build from")
    ap.add_argument("--new-from-outline", action="store_true",
                    help="treat --edits as a build_deck outline and create a fresh deck")
    args = ap.parse_args(argv)
    report_path = args.report or (os.path.splitext(args.out)[0] + ".report.json")
    try:
        with open(args.edits, encoding="utf-8") as fh:
            edits = json.load(fh)
    except Exception as exc:
        write_json(report_path, {"status": "error", "error": "edits_unreadable: " + repr(exc)})
        print("edit_deck: edits unreadable (report written) ->", report_path)
        return 0
    if args.new_from_outline:
        import build_deck as bd
        report = bd.build_outline(args.template, args.out, edits, report_path=report_path)
    else:
        if not args.inp:
            write_json(report_path, {"status": "error", "error": "--in is required"})
            print("edit_deck: --in is required")
            return 0
        report = apply_edits(args.inp, args.out, edits, report_path=report_path,
                             keep_previous=args.keep_previous)
    print("edit_deck status=%s applied=%d warnings=%d errors=%d -> %s" % (
        report.get("status"), len(report.get("applied", [])),
        len(report.get("warnings", [])), len(report.get("errors", [])), args.out))
    for e in report.get("errors", [])[:10]:
        print("  error:", e)
    for w in report.get("warnings", [])[:10]:
        print("  warning:", w)
    return 0


if __name__ == "__main__":
    sys.exit(main())
