#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_deck.py - build an editable academic deck from a JSON outline using a template.

python-pptx is required for the actual build. If it is missing, this script writes an
honest report (status='unavailable') and exits 0 - it never crashes without a report.

Outline schema (all keys optional except slides):
{
  "slide_size": [13.333, 7.5],             # inches; only applied when building from scratch
  "layout_map": {"title": "...", "section": "...", "bullets": "...", "two_content": "...",
                 "title_only": "...", "blank": "...", "picture": "..."},
  "font_pair": {"latin": "Arial", "east_asian": "Noto Sans CJK SC"},
  "slides": [
    {
      "role": "title|section|bullets|two_content|picture|closing",
      "layout": "exact layout name (overrides role)",
      "title": "...", "subtitle": "...",
      "bullets": ["point 1", {"text": "sub point", "level": 1, "bold": false}],
      "columns": [{"bullets": [...]}, {"bullets": [...]}],
      "image": "path/to/figure.png", "image_box": [l, t, w, h],
      "image_rel_box": [l, t, w, h],     # fractions of slide, alternative to image_box
      "image_caption": "Figure 2. ...",
      "table": {"data": [[...], [...]], "box": [l,t,w,h], "font_pt": 12, "col_widths": [2,3]},
      "notes": "speaker notes ...",
      "max_pt": 24, "min_pt": 12,
      "claim": "...", "source_locators": ["Fig. 2 (p.5)", "Sec. 3.2"]
    }
  ]
}

The builder never stretches images (contain fit, aspect preserved), uses template
layouts/placeholders first, substitutes a geometry-matched textbox when a placeholder is
missing, shrinks fonts on a ladder to avoid overflow (never below min_pt), and writes
speaker notes. It records every substitution and font-ladder action in the report.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

try:
    from deck_tools import estimate_overflow, write_json, write_text, emu_to_in  # noqa
except Exception:  # pragma: no cover
    def write_json(path, obj):
        d = os.path.dirname(os.path.abspath(path))
        if d:
            os.makedirs(d, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, ensure_ascii=False, indent=2)

    def write_text(path, text):
        d = os.path.dirname(os.path.abspath(path))
        if d:
            os.makedirs(d, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)

    def estimate_overflow(shape, safety=1.04):
        return {"ratio": 0.0}

    def emu_to_in(v):
        return None if v is None else round(v / 914400, 3)

ROLE_ALIASES = {
    "title": ["Title Slide", "Title", "标题幻灯片", "标题"],
    "closing": ["Title Slide", "Title Only", "Title", "标题幻灯片"],
    "section": ["Section Header", "Section", "节标题"],
    "bullets": ["Title and Content", "Title and Content 1", "Content", "内容与标题"],
    "two_content": ["Two Content", "Two Content 1", "Comparison", "两栏内容"],
    "title_only": ["Title Only", "仅标题"],
    "blank": ["Blank", "空白"],
    "picture": ["Picture with Caption", "Content with Caption", "图片与标题"],
}
TITLE_TYPES = ("TITLE", "CENTER_TITLE")
BODY_TYPES = ("BODY", "OBJECT", "SUBTITLE")
PIC_TYPES = ("PICTURE",)


def _enum_name(v):
    return str(v).split(".")[-1].split(" ")[0].upper()


def _ph_type(ph):
    try:
        return _enum_name(ph.placeholder_format.type)
    except Exception:
        return ""


class DeckBuilder:
    def __init__(self, template=None, slide_size=None):
        from pptx import Presentation
        from pptx.util import Inches
        self._Inches = Inches
        self.template = template
        self.prs = Presentation(template) if template else Presentation()
        if slide_size and len(slide_size) == 2:
            self.prs.slide_width = Inches(float(slide_size[0]))
            self.prs.slide_height = Inches(float(slide_size[1]))
        self.have_template = bool(template)
        self.log = []
        self.warnings = []
        self.font_pair = None

    # ------------------------------------------------------------ layouts
    def resolve_layout(self, name=None, role=None, layout_map=None):
        aliases = []
        if name:
            aliases.append(name)
        if layout_map and role and role in layout_map:
            aliases.append(layout_map[role])
        if role in ROLE_ALIASES:
            aliases += ROLE_ALIASES[role]
        layouts = list(self.prs.slide_layouts)
        if not layouts:
            raise RuntimeError("template has no slide layouts")

        def score(layout, need_title):
            names = []
            for ph in layout.placeholders:
                t = _ph_type(ph)
                if t in TITLE_TYPES:
                    names.append("title")
                elif t in BODY_TYPES:
                    names.append("body")
                elif t in PIC_TYPES:
                    names.append("pic")
            s = 0
            if need_title and "title" in names:
                s += 4
            if role in ("bullets", "two_content") and "body" in names:
                s += 2
            if role == "picture" and "pic" in names:
                s += 3
            return s

        need_title = role not in ("blank",)
        # exact / case-insensitive / substring match on requested names first
        for want in aliases:
            for layout in layouts:
                if layout.name == want and (score(layout, need_title) > 0 or role == "blank"):
                    return layout
            for layout in layouts:
                if layout.name.lower() == want.lower() and \
                        (score(layout, need_title) > 0 or role == "blank"):
                    return layout
            for layout in layouts:
                if want.lower() in layout.name.lower() and \
                        (score(layout, need_title) > 0 or role == "blank"):
                    return layout
        # fallback: best scoring layout
        ranked = sorted(layouts, key=lambda lo: (-score(lo, need_title), layouts.index(lo)))
        chosen = ranked[0]
        self.log.append({"event": "layout_substitution", "requested": name or role,
                         "chosen": chosen.name})
        self.warnings.append("layout %r not found; used layout %r" % (name or role, chosen.name))
        return chosen

    def add_slide(self, layout_name=None, role=None, layout_map=None):
        layout = self.resolve_layout(layout_name, role or "bullets", layout_map)
        return self.prs.slides.add_slide(layout), layout

    # ------------------------------------------------------------ placeholders
    @staticmethod
    def _placeholders(slide):
        return list(slide.placeholders)

    def _find_title(self, slide):
        phs = self._placeholders(slide)
        for ph in phs:
            if _ph_type(ph) in TITLE_TYPES:
                return ph
        try:
            t = slide.shapes.title
            if t is not None:
                return t
        except Exception:
            pass
        return None

    def _body_phs(self, slide):
        out = []
        for ph in self._placeholders(slide):
            t = _ph_type(ph)
            if t in ("BODY", "OBJECT"):
                out.append(ph)
        return sorted(out, key=lambda p: (p.placeholder_format.idx or 0))

    def _layout_placeholder_box(self, slide, want_types, ord_index=0, default=None):
        try:
            layout = slide.slide_layout
        except Exception:
            return default
        cands = []
        for ph in layout.placeholders:
            if _ph_type(ph) in want_types and ph.width and ph.height:
                cands.append(ph)
        cands.sort(key=lambda p: (p.placeholder_format.idx or 0))
        if len(cands) > ord_index:
            ph = cands[ord_index]
            return (ph.left, ph.top, ph.width, ph.height)
        return default

    def _default_box(self, kind="body"):
        W, H = self.prs.slide_width, self.prs.slide_height
        I = self._Inches
        if kind == "title":
            return (I(0.6), I(0.3), W - I(1.2), I(1.0))
        return (I(0.6), I(1.45), W - I(1.2), H - I(2.05))

    # ------------------------------------------------------------ text helpers
    def _set_run_font(self, run):
        if self.font_pair:
            if self.font_pair.get("latin"):
                run.font.name = self.font_pair["latin"]
            ea = self.font_pair.get("east_asian")
            if ea:
                from pptx.oxml.ns import qn
                rPr = run._r.get_or_add_rPr()
                el = rPr.find(qn("a:ea"))
                if el is None:
                    el = rPr.makeelement(qn("a:ea"), {})
                    rPr.append(el)
                el.set("typeface", ea)

    def _write_text(self, tf, text, size=None, bold=None, color=None, italic=None,
                    font_pair=True):
        from pptx.util import Pt
        from pptx.dml.color import RGBColor
        lines = (text or "").split("\n")
        tf.clear()
        for i, line in enumerate(lines):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            run = p.add_run()
            run.text = line
            if size:
                run.font.size = Pt(float(size))
            if bold is not None:
                run.font.bold = bool(bold)
            if italic is not None:
                run.font.italic = bool(italic)
            if color:
                try:
                    run.font.color.rgb = RGBColor.from_string(str(color).lstrip("#"))
                except Exception:
                    pass
            if font_pair:
                self._set_run_font(run)

    def _write_bullets(self, tf, bullets, size=None, max_pt=20, min_pt=12, apply_ladder=True):
        """Write bullets (str or dict) into a text frame; run the font ladder."""
        from pptx.util import Pt
        from pptx.dml.color import RGBColor
        if not isinstance(bullets, list):
            bullets = [bullets]
        tf.clear()
        if size is None:
            size = max_pt
        first = True
        for item in bullets:
            if isinstance(item, str):
                item = {"text": item}
            p = tf.paragraphs[0] if first else tf.add_paragraph()
            first = False
            p.level = int(item.get("level", 0) or 0)
            txt = str(item.get("text", ""))
            lines = txt.split("\n")
            for li, line in enumerate(lines):
                if li > 0:
                    p = tf.add_paragraph()
                    p.level = int(item.get("level", 0) or 0)
                run = p.add_run()
                run.text = line
                try:
                    run.font.size = Pt(float(item.get("size_pt", size)))
                except Exception:
                    run.font.size = Pt(float(size))
                if item.get("bold") is not None:
                    run.font.bold = bool(item["bold"])
                if item.get("italic") is not None:
                    run.font.italic = bool(item["italic"])
                if item.get("color"):
                    try:
                        run.font.color.rgb = RGBColor.from_string(str(item["color"]).lstrip("#"))
                    except Exception:
                        pass
                self._set_run_font(run)
        return size

    def _apply_size_all(self, shape, pt):
        from pptx.util import Pt
        for p in shape.text_frame.paragraphs:
            if p.runs:
                for r in p.runs:
                    r.font.size = Pt(float(pt))
            else:
                p.font.size = Pt(float(pt))

    def fit_shape(self, shape, max_pt, min_pt, slide_index=None, step=2):
        """Shrink (never below min_pt) until heuristic overflow ratio <= 1.0."""
        max_pt = float(max_pt)
        min_pt = float(min_pt)
        size = max_pt
        self._apply_size_all(shape, size)
        est = estimate_overflow(shape)
        tried = [round(size, 1)]
        while est.get("ratio", 0) > 1.0 and size - step >= min_pt:
            size -= step
            tried.append(round(size, 1))
            self._apply_size_all(shape, size)
            est = estimate_overflow(shape)
        action = {"event": "font_ladder", "slide": slide_index, "shape": shape.name,
                  "sizes_tried": tried, "final_pt": size,
                  "final_ratio": est.get("ratio", 0),
                  "unresolved_overflow": est.get("ratio", 0) > 1.0}
        self.log.append(action)
        if est.get("ratio", 0) > 1.0:
            self.warnings.append(
                "slide %s shape %r still estimated to overflow at min %.1fpt (ratio %.2f); "
                "reduce content or enlarge the box" % (slide_index, shape.name, min_pt,
                                                       est.get("ratio", 0)))
        return size

    def _fallback_textbox(self, slide, box, role_hint):
        left, top, w, h = box
        tb = slide.shapes.add_textbox(left, top, w, h)
        tb.name = "Fallback %s" % role_hint
        self.log.append({"event": "placeholder_substitution", "slide": slide.slide_id,
                         "role": role_hint, "box_in": [emu_to_in(left), emu_to_in(top),
                                                       emu_to_in(w), emu_to_in(h)]})
        self.warnings.append("no %s placeholder on slide; added geometry-matched textbox"
                             % role_hint)
        return tb

    # ------------------------------------------------------------ content ops
    def add_title(self, slide, text, size=None, slide_index=None):
        ph = self._find_title(slide)
        if ph is None:
            box = self._layout_placeholder_box(slide, TITLE_TYPES, 0, self._default_box("title"))
            ph = self._fallback_textbox(slide, box, "title")
            size = size or 28
        if text is not None:
            self._write_text(ph.text_frame, str(text), size=size, bold=None)
        return ph

    def add_subtitle(self, slide, text, size=None):
        phs = self._placeholders(slide)
        sub = None
        for ph in phs:
            if _ph_type(ph) in ("SUBTITLE", "BODY", "OBJECT"):
                sub = ph
                break
        if sub is None:
            box = self._layout_placeholder_box(slide, ("SUBTITLE", "BODY", "OBJECT"), 0,
                                               self._default_box("body"))
            sub = self._fallback_textbox(slide, box, "subtitle")
            size = size or 18
        self._write_text(sub.text_frame, str(text), size=size)
        return sub

    def add_bullets(self, slide, bullets, column=0, max_pt=20, min_pt=12,
                    slide_index=None, box=None, font_scale=True):
        bodies = self._body_phs(slide)
        ph = bodies[column] if len(bodies) > column else None
        if ph is None:
            if box is None:
                box = self._layout_placeholder_box(
                    slide, ("BODY", "OBJECT"), column,
                    self._default_box("body"))
                if len(bodies) > 0 and column == 0 and box is None:
                    box = self._default_box("body")
            ph = self._fallback_textbox(slide, box, "body[%d]" % column)
        self._write_bullets(ph.text_frame, bullets, max_pt=max_pt, min_pt=min_pt)
        if font_scale:
            self.fit_shape(ph, max_pt, min_pt, slide_index=slide_index)
        return ph

    def set_notes(self, slide, text):
        if text is None:
            return None
        slide.notes_slide.notes_text_frame.text = str(text)
        return slide.notes_slide.notes_text_frame

    def add_image(self, slide, image_path, box=None, slide_index=None, caption=None):
        from pptx.util import Emu
        if not image_path or not os.path.isfile(image_path):
            self.warnings.append("image not found: %r (slide %s)" % (image_path, slide_index))
            self.log.append({"event": "image_missing", "slide": slide_index,
                             "path": image_path})
            return None
        pic_ph = None
        for ph in self._placeholders(slide):
            if _ph_type(ph) in PIC_TYPES:
                pic_ph = ph
                break
        if box is None and pic_ph is not None and pic_ph.width and pic_ph.height:
            box = (pic_ph.left, pic_ph.top, pic_ph.width, pic_ph.height)
            if pic_ph.text_frame is not None and pic_ph.text_frame.text.strip():
                self._write_text(pic_ph.text_frame, "", size=12)  # clear prompt text
        if box is None:
            W = self.prs.slide_width
            H = self.prs.slide_height
            I = self._Inches
            box = (W / 2 + I(0.1), I(1.45), W / 2 - I(0.7), H - I(2.1))
        left, top, w, h = [Emu(int(x)) if not isinstance(x, Emu) else x for x in box]
        # Contain fit: read true pixel size, preserve aspect ratio
        pic = slide.shapes.add_picture(image_path, left, top)
        try:
            pw, ph_ = pic.image.size
            if pw and ph_:
                src_aspect = pw / float(ph_)
                box_aspect = float(w) / float(h)
                if src_aspect >= box_aspect:
                    new_w = w
                    new_h = int(w / src_aspect)
                else:
                    new_h = h
                    new_w = int(h * src_aspect)
                pic.width = int(new_w)
                pic.height = int(new_h)
                pic.left = int(left + (float(w) - new_w) / 2.0)
                pic.top = int(top + (float(h) - new_h) / 2.0)
                self.log.append({"event": "image_contain_fit", "slide": slide_index,
                                 "box_in": [emu_to_in(left), emu_to_in(top),
                                            emu_to_in(w), emu_to_in(h)],
                                 "placed_in": [emu_to_in(pic.left), emu_to_in(pic.top),
                                               emu_to_in(pic.width), emu_to_in(pic.height)],
                                 "source_px": [pw, ph_],
                                 "aspect_distortion": 0.0})
        except Exception as exc:
            self.warnings.append("image aspect fit failed: %r" % (exc,))
        if caption:
            cap_h = self._Inches(0.4)
            bottom = int(pic.top + pic.height)
            H = self.prs.slide_height
            if bottom + cap_h < H - self._Inches(0.2):
                tb = slide.shapes.add_textbox(
                    int(pic.left), bottom + self._Inches(0.02),
                    int(pic.width), cap_h)
                tb.name = "Figure caption"
                self._write_text(tb.text_frame, caption, size=10)
            else:
                self.log.append({"event": "caption_skipped_no_room", "slide": slide_index})
        return pic

    def add_table(self, slide, spec, slide_index=None):
        from pptx.util import Inches, Pt, Emu
        data = spec.get("data") or []
        if not data:
            return None
        rows, cols = len(data), max(len(r) for r in data)
        box = spec.get("box") or [0.6, 1.5, 8.4, 4.5]
        left, top = Inches(float(box[0])), Inches(float(box[1]))
        width, height = Inches(float(box[2])), Inches(float(box[3]))
        gf = slide.shapes.add_table(rows, cols, left, top, width, height)
        table = gf.table
        col_widths = spec.get("col_widths")
        if col_widths and len(col_widths) == cols:
            total = sum(float(c) for c in col_widths)
            for i, cw in enumerate(col_widths):
                table.columns[i].width = Emu(int(width * float(cw) / total))
        font_pt = float(spec.get("font_pt", 12))
        for ri, row in enumerate(data):
            for ci in range(cols):
                cell = table.cell(ri, ci)
                val = str(row[ci]) if ci < len(row) else ""
                cell.text = val
                for p in cell.text_frame.paragraphs:
                    for r in p.runs:
                        r.font.size = Pt(font_pt)
                        if ri == 0:
                            r.font.bold = True
        self.log.append({"event": "table_added", "slide": slide_index, "rows": rows,
                         "cols": cols, "font_pt": font_pt})
        return gf

    # ------------------------------------------------------------ save
    def save(self, path):
        d = os.path.dirname(os.path.abspath(path))
        if d:
            os.makedirs(d, exist_ok=True)
        self.prs.save(path)
        return path

    def stats(self):
        return {"slides": len(self.prs.slides), "warnings": len(self.warnings),
                "font_ladder_events": sum(1 for x in self.log
                                          if x.get("event") == "font_ladder"),
                "substitutions": sum(1 for x in self.log
                                     if x.get("event") == "placeholder_substitution"),
                "layout_substitutions": sum(1 for x in self.log
                                            if x.get("event") == "layout_substitution")}


def _box_from_slide(slide, W, H, item):
    I = 914400
    if item.get("image_rel_box"):
        rb = item["image_rel_box"]
        return (int(W * float(rb[0])), int(H * float(rb[1])),
                int(W * float(rb[2])), int(H * float(rb[3])))
    if item.get("image_box"):
        b = item["image_box"]
        return (int(float(b[0]) * I), int(float(b[1]) * I),
                int(float(b[2]) * I), int(float(b[3]) * I))
    return None


def build_outline(template, out_path, outline, slides_out=None, report_path=None):
    report = {"status": "ok", "template": template, "out": os.path.abspath(out_path),
              "builder": "build_deck.py", "slides": [], "warnings": [], "log": [],
              "slide_count": 0}
    try:
        from pptx import Presentation  # noqa
    except Exception as exc:
        report.update({"status": "unavailable",
                       "error": "python_pptx_missing: " + repr(exc),
                       "note": "Install python-pptx (pip install python-pptx) and re-run; or "
                               "author the deck with another available tool and still verify "
                               "with deck_tools.py inspect/audit."})
        if report_path:
            write_json(report_path, report)
        return report
    try:
        b = DeckBuilder(template=template, slide_size=outline.get("slide_size"))
        b.font_pair = outline.get("font_pair")
        layout_map = outline.get("layout_map") or {}
        slides_spec = outline.get("slides") or []
        evidence = []
        for i, item in enumerate(slides_spec, 1):
            role = item.get("role") or "bullets"
            slide, layout = b.add_slide(item.get("layout"), role, layout_map)
            if item.get("title") is not None:
                b.add_title(slide, item.get("title"), slide_index=i)
            elif role not in ("blank",):
                ph = b._find_title(slide)
                if ph is not None:
                    b.log.append({"event": "title_placeholder_left_empty", "slide": i,
                                  "layout": layout.name})
            if item.get("subtitle") is not None:
                b.add_subtitle(slide, item.get("subtitle"))
            max_pt = float(item.get("max_pt", 20 if role != "title" else 28))
            min_pt = float(item.get("min_pt", 12))
            if item.get("bullets"):
                b.add_bullets(slide, item["bullets"], column=0, max_pt=max_pt,
                              min_pt=min_pt, slide_index=i)
            cols = item.get("columns")
            if cols:
                for ci, col in enumerate(cols):
                    bl = col.get("bullets") if isinstance(col, dict) else col
                    if bl:
                        b.add_bullets(slide, bl, column=ci, max_pt=max_pt, min_pt=min_pt,
                                      slide_index=i)
            if item.get("image"):
                W, H = b.prs.slide_width, b.prs.slide_height
                box = _box_from_slide(slide, W, H, item)
                b.add_image(slide, item["image"], box=box, slide_index=i,
                            caption=item.get("image_caption"))
            if item.get("table"):
                b.add_table(slide, item["table"], slide_index=i)
            if item.get("notes"):
                b.set_notes(slide, item["notes"])
            report["slides"].append({"slide": i, "role": role, "layout_used": layout.name,
                                     "title": item.get("title", ""),
                                     "shape_count": len(slide.shapes)})
            evidence.append({
                "slide": i, "role": role, "title": item.get("title", ""),
                "claim": item.get("claim", ""),
                "layout": layout.name,
                "bullets": item.get("bullets", []),
                "columns": item.get("columns", []),
                "image": item.get("image"),
                "table_rows": (item.get("table") or {}).get("data", [])[:30],
                "notes": item.get("notes", ""),
                "source_locators": item.get("source_locators", []),
            })
        b.save(out_path)
        report["slide_count"] = len(b.prs.slides)
        report["warnings"] = b.warnings
        report["log"] = b.log
        report["stats"] = b.stats()
        report["output_sha256"] = None
        try:
            from deck_tools import sha256_file
            report["output_sha256"] = sha256_file(out_path)
        except Exception:
            pass
        if slides_out:
            write_json(slides_out, {"slides": evidence})
    except Exception as exc:
        report.update({"status": "error", "error": repr(exc)})
    if report_path:
        write_json(report_path, report)
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--outline", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--template", default=None,
                    help="template/starting .pptx; omit to build from python-pptx default")
    ap.add_argument("--slides-out", default=None,
                    help="write per-slide evidence mapping JSON here")
    ap.add_argument("--report", default=None, help="build report JSON (default <out>.report.json)")
    args = ap.parse_args(argv)
    report_path = args.report or (os.path.splitext(args.out)[0] + ".report.json")
    try:
        with open(args.outline, encoding="utf-8") as fh:
            outline = json.load(fh)
    except Exception as exc:
        write_json(report_path, {"status": "error", "error": "outline_unreadable: " + repr(exc)})
        print("build_deck: outline unreadable (report written) ->", report_path)
        return 0
    report = build_outline(args.template, args.out, outline, args.slides_out, report_path)
    print("build_deck status=%s slides=%s warnings=%s -> %s" % (
        report.get("status"), report.get("slide_count", 0), len(report.get("warnings", [])),
        args.out))
    for w in report.get("warnings", []):
        print("  warning:", w)
    if report.get("error"):
        print("  error:", report["error"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
