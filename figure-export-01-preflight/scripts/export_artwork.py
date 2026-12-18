#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""export_artwork.py - S06 规范导出与文件检查 (publication-grade export + real file preflight).

Usage:
    python export_artwork.py <requirements.json> <figure_script.py> <output_dir>

Reads the technical requirements JSON, imports the user-supplied figure script
(which must define ``make_figure()`` returning a matplotlib Figure), saves the
figure as the requested TIFF/PDF/EPS/PNG into <output_dir> under the requested
file_name, then measures the *actual* generated file and writes:

    <output_dir>/preflight.json   per-check required / measured / pass + all_pass
    <output_dir>/result.json      case_id + echoed output_contract fields + status

Design rules:
  * Never fake resolution: DPI / pixel size are written through the real
    matplotlib -> PIL save path; the preflight reads metadata back from the file.
  * Never silently upscale or rewrite DPI tags after the fact.
  * Never modify scientific content (data, axes limits, labels). Only technical
    export settings (size, DPI, line width, fonts, transparency, compression,
    colour space) are applied as requested.
  * Honest degradation: if matplotlib is unavailable or the figure script fails,
    a result.json with status "failed" and a clear error message is still
    written and the process exits 0 so the harness keeps the artifacts.
"""

import glob
import json
import os
import re
import shutil
import sys
import tempfile
import time
import traceback
import zlib

# --------------------------------------------------------------------------- #
# Requirement parsing helpers
# --------------------------------------------------------------------------- #

def _norm(s):
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def _walk(obj, path=()):
    """Yield (path_tuple, value) for every node including dicts/lists."""
    yield path, obj
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _walk(v, path + (str(k),))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _walk(v, path + (str(i),))


def _flat(obj):
    """Return {normalized_dotted_path: scalar_value} for scalar leaves."""
    out = {}
    for path, v in _walk(obj):
        if isinstance(v, (dict, list)) or v is None:
            continue
        out[_norm(".".join(path))] = v
    return out


def _find(req, aliases, parent_hints=()):
    """Find first scalar whose leaf key matches one of aliases (normalized)."""
    al = {_norm(a) for a in aliases}
    best = None
    for path, v in _walk(req):
        if isinstance(v, (dict, list)) or v is None:
            continue
        leaf = _norm(path[-1])
        if leaf not in al:
            continue
        score = 0
        if len(path) > 1 and parent_hints:
            parent = _norm(path[-2])
            if any(_norm(h) in parent for h in parent_hints):
                score += 2
            else:
                score -= 1
        key = (score, -len(path))
        if best is None or key > best[0]:
            best = (key, path, v)
    return best[2] if best else None


def _to_bool(v):
    if isinstance(v, bool):
        return v
    if v is None:
        return None
    s = str(v).strip().lower()
    if s in ("true", "yes", "y", "1", "on", "required", "embed", "embedded", "enable", "enabled"):
        return True
    if s in ("false", "no", "n", "0", "off", "none", "disable", "disabled", "not_required"):
        return False
    return None


def _to_number(v):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    if v is None:
        return None
    m = re.search(r"-?\d+(?:\.\d+)?", str(v))
    return float(m.group(0)) if m else None


UNIT_TO_MM = {
    "mm": 1.0, "millimeter": 1.0, "millimeters": 1.0,
    "cm": 10.0, "centimeter": 10.0, "centimeters": 10.0,
    "in": 25.4, "inch": 25.4, "inches": 25.4, "inch": 25.4, "inh": 25.4,
    "pt": 25.4 / 72.0, "point": 25.4 / 72.0, "points": 25.4 / 72.0,
}


def _parse_size(req):
    """Return (width_mm, height_mm, source_note) or (None, None, note)."""
    flat = _flat(req)

    def pick(axis):
        # explicit unit suffixes: widthmm, figurewidthmm, widthin, etc.
        cands = []
        for k, v in flat.items():
            if axis not in k:
                continue
            # reject unrelated keys
            if axis == "width" and ("linewidth" in k or "dpi" in k):
                continue
            if axis == "height" and ("dpi" in k):
                continue
            n = _to_number(v)
            if n is None:
                continue
            # pixel-valued keys are converted through the requested DPI
            if ("px" in k or "pixel" in k) and (k.endswith("px") or k.endswith("pixels") or "pixel" in k):
                dpi = _parse_dpi(req)[0]
                if dpi:
                    cands.append((n / dpi * 25.4, k, 1))
                continue
            for unit, factor in UNIT_TO_MM.items():
                if k.endswith(unit) and ("width" in k if axis == "width" else "height" in k):
                    cands.append((n * factor, k, 0))
        if cands:
            # prefer real physical-unit keys over pixel-derived ones
            cands.sort(key=lambda c: c[2])
            return cands[0]
        return None

    # list/tuple sizes like {"size": [180, 120], "unit": "mm"} or "figure_size_px": [1417, 944]
    size_keys = {_norm(x) for x in ("size", "figsize", "figure_size", "dimensions", "dimension",
                                    "width_height", "canvas_size", "output_size",
                                    "figure_size_px", "size_px", "pixels")}
    for k, v in flat.items():
        if k in size_keys:
            pass
    for path, v in _walk(req):
        if not path:
            continue
        leaf = _norm(path[-1])
        if leaf not in size_keys:
            continue
        if isinstance(v, (list, tuple)) and len(v) == 2:
            wv, hv = _to_number(v[0]), _to_number(v[1])
            if wv is None or hv is None:
                continue
            if "px" in leaf or "pixel" in leaf:
                dpi = _parse_dpi(req)[0] or _parse_dpi(req)[1]
                if dpi:
                    return wv / dpi * 25.4, hv / dpi * 25.4, "pixel list %s / %s @ %s dpi" % (leaf, path, dpi)
                continue
            if leaf.endswith("in") or "inch" in leaf:
                return wv * 25.4, hv * 25.4, "list size in inches"
            if leaf.endswith("cm"):
                return wv * 10.0, hv * 10.0, "list size in cm"
            unit = str(_find(req, ["unit", "units", "unit_name"]) or "").strip().lower()
            f = UNIT_TO_MM.get(unit, 1.0)
            return wv * f, hv * f, "list size unit=%s" % (unit or "mm (assumed)")

    w = pick("width")
    h = pick("height")
    if w and h:
        return w[0], h[0], "explicit unit keys: %s / %s" % (w[1], h[1])

    # nested dict like {"size": {"width": 180, "height": 120, "unit": "mm"}}
    for path, v in _walk(req):
        if isinstance(v, dict):
            keys = {_norm(k): k for k in v.keys()}
            if "width" in keys and "height" in keys:
                unit = None
                for uk in ("unit", "units", "unit_name"):
                    if uk in keys:
                        unit = str(v[keys[uk]]).strip().lower()
                        break
                wv = _to_number(v[keys["width"]])
                hv = _to_number(v[keys["height"]])
                if wv is None or hv is None:
                    continue
                if unit in UNIT_TO_MM:
                    return wv * UNIT_TO_MM[unit], hv * UNIT_TO_MM[unit], "nested dict unit=%s" % unit
                # try to infer unit from the parent path name
                pnorm = _norm(".".join(path))
                for u, f in UNIT_TO_MM.items():
                    if pnorm.endswith(u):
                        return wv * f, hv * f, "nested dict unit from parent path"
                # fall back to explicit flat "unit" key
                unit2 = flat.get("unit") or flat.get("units")
                if unit2 and str(unit2).strip().lower() in UNIT_TO_MM:
                    f = UNIT_TO_MM[str(unit2).strip().lower()]
                    return wv * f, hv * f, "nested dict + flat unit=%s" % unit2
                # last resort: assume mm (documented in notes/uncertainty)
                return wv, hv, "nested dict without unit -> assumed mm"
    # string like "180 x 120 mm" or "3.5 x 2.5 in"
    for k, v in flat.items():
        if isinstance(v, str) and ("x" in v.lower()) and ("width" in k or "size" in k or "dimension" in k):
            m = re.search(r"(-?\d+(?:\.\d+)?)\s*[x×*]\s*(-?\d+(?:\.\d+)?)\s*([a-z]+)?", v.lower())
            if m:
                unit = (m.group(3) or "mm").strip()
                if unit in UNIT_TO_MM:
                    return (float(m.group(1)) * UNIT_TO_MM[unit],
                            float(m.group(2)) * UNIT_TO_MM[unit],
                            "string size %r" % v)
    # flat width/height with separate unit key
    wv = _to_number(flat.get("width") or flat.get("figwidth") or flat.get("imagewidth"))
    hv = _to_number(flat.get("height") or flat.get("figheight") or flat.get("imageheight"))
    if wv is not None and hv is not None:
        unit = str(flat.get("unit") or flat.get("units") or "").strip().lower()
        if unit in UNIT_TO_MM:
            return wv * UNIT_TO_MM[unit], hv * UNIT_TO_MM[unit], "flat width/height unit=%s" % unit
        # Unit may be given as a suffix on the key
        for k, v in flat.items():
            if k in ("width", "height") or k.endswith("width") or k.endswith("height"):
                for u, f in UNIT_TO_MM.items():
                    if k.endswith(u):
                        unit = u
                        break
        if unit in UNIT_TO_MM:
            f = UNIT_TO_MM[unit]
            return wv * f, hv * f, "flat width/height unit from key"
        return wv, hv, "flat width/height without unit -> assumed mm"
    return None, None, "no physical size requirement found"


def _parse_dpi(req):
    flat = _flat(req)
    dx = dy = None
    # axis-suffixed scalar keys (dpi_x / dpi_y / horizontal_dpi / ...)
    for k, v in flat.items():
        if "dpi" in k or "resolution" in k or "ppi" in k:
            if "x" in k and ("y" not in k):
                n = _to_number(v)
                if n:
                    dx = n
            elif "y" in k and ("x" not in k):
                n = _to_number(v)
                if n:
                    dy = n
    # main keys may carry a scalar, a list [x, y] or a dict {x, y} / {value, unit}
    aliases = {_norm(a) for a in ("dpi", "resolution", "resolution_dpi", "dpi_value",
                                  "image_dpi", "ppi", "pixels_per_inch", "print_resolution")}
    for path, v in _walk(req):
        if not path:
            continue
        leaf = _norm(path[-1])
        if leaf not in aliases:
            continue
        if isinstance(v, (list, tuple)):
            nums = [_to_number(e) for e in v if _to_number(e) is not None]
            if len(nums) >= 2:
                dx = dx if dx is not None else nums[0]
                dy = dy if dy is not None else nums[1]
                break
            if len(nums) == 1:
                dx = dx if dx is not None else nums[0]
                dy = dy if dy is not None else nums[0]
                break
        elif isinstance(v, dict):
            d = {_norm(k): _to_number(x) for k, x in v.items()}
            x = d.get("x") or d.get("horizontal") or d.get("dpix")
            y = d.get("y") or d.get("vertical") or d.get("dpiy")
            if x is None and y is None:
                n = _to_number(v.get("value") or v.get("dpi") or v.get("value_dpi"))
                if n is not None:
                    x = y = n
            if x is not None or y is not None:
                dx = dx if dx is not None else (x if x is not None else y)
                dy = dy if dy is not None else (y if y is not None else x)
                break
        elif v is not None and not isinstance(v, bool):
            n = _to_number(v)
            if n is not None:
                dx = dx if dx is not None else n
                dy = dy if dy is not None else n
                break
    if dx is None and dy is None:
        return None, None, None
    if dx is None:
        dx = dy
    if dy is None:
        dy = dx
    return dx, dy, "explicit dpi" if dx == dy else "explicit dpi_x/dpi_y"


def _parse_color_mode(req):
    raw = _find(req, ["color_mode", "colour_mode", "colorspace", "color_space", "colour_space",
                      "color", "colour", "mode", "color_mode_tiff", "output_color_mode"])
    if raw is None:
        return None, None
    s = _norm(raw)
    if s in ("auto", "default", "any", "na", "n/a"):
        return None, str(raw)
    if "rgba" in s:
        return "RGBA", str(raw)
    if "cmyk" in s:
        return "CMYK", str(raw)
    if "rgb" in s or "truecolor" in s:
        return "RGB", str(raw)
    if s in ("1", "bit1", "1bit", "bilevel", "mono", "monochrome", "bw", "blackandwhite"):
        return "1", str(raw)
    if ("gray" in s or "grey" in s or s in ("l", "singlegray", "8bitgray", "8bitgrayscale")):
        return "L", str(raw)
    return str(raw).upper(), str(raw)


def _parse_compression(req):
    raw = _find(req, ["compression", "tiff_compression", "compress", "compression_method",
                      "compression_type", "tiff_compression_type", "image_compression"])
    if raw is None:
        return None, None
    s = _norm(raw)
    mapping = {
        "none": "none", "raw": "none", "uncompressed": "none", "no": "none",
        "lzw": "lzw", "deflate": "deflate", "zip": "deflate", "adobedeflate": "deflate",
        "tiffadobedeflate": "deflate", "flate": "deflate", "zlib": "deflate",
        "tiffdeflate": "deflate", "gzip": "deflate", "tiffzip": "deflate",
        "jpeg": "jpeg", "jpg": "jpeg", "jpegorjpeg": "jpeg", "tiffjpeg": "jpeg",
        "packbits": "packbits", "tiffpackbits": "packbits",
        "group4": "group4", "ccittgroup4": "group4", "g4": "group4", "tiffgroup4": "group4",
        "ccittgroup3": "group3", "g3": "group3", "fax": "group3", "tiffgroup3": "group3",
        "auto": "deflate",
    }
    return mapping.get(s, s), str(raw)


def _parse_max_size_bytes(req):
    flat = _flat(req)
    for k, v in flat.items():
        if "size" in k and ("max" in k or "limit" in k or "limit" in k or "maximum" in k or "upper" in k):
            n = _to_number(v)
            if n is None:
                continue
            unit = "kb" if k.endswith("kb") or "kilobyte" in k else ("byte" if (k.endswith("bytes") or k.endswith("byte")) else "mb")
            if isinstance(v, str):
                vs = v.lower()
                if "kb" in vs:
                    unit = "kb"
                elif "byte" in vs:
                    unit = "byte"
                elif "mb" in vs:
                    unit = "mb"
            factor = {"mb": 1024 * 1024, "kb": 1024, "byte": 1}[unit]
            return n * factor, k
    return None, None


def _parse_font(req):
    embed = _to_bool(_find(req, ["embed_fonts", "font_embedding", "embed_font", "fonts_embedded",
                                 "font_embedded", "embed_fonts_true", "font_embed", "embedded_fonts"]))
    if embed is None:
        for k, v in _flat(req).items():
            if "font" in k and ("embed" in k):
                embed = _to_bool(v)
                if embed is not None:
                    break
    family = _find(req, ["font_family", "font_name", "font", "fonts", "family"],
                   parent_hints=("font",))
    if isinstance(family, (dict, list)):
        family = None
    size = _to_number(_find(req, ["font_size", "fontsize", "base_font_size", "font_size_pt",
                                  "base_fontsize", "text_size"], parent_hints=("font", "text")))
    return embed, (str(family) if family is not None else None), size


def _parse_transparency(req):
    raw = _to_bool(_find(req, ["transparent", "transparency", "alpha", "transparent_background",
                               "background_transparent", "alpha_channel", "transparent_bg",
                               "figure_transparent", "savefig_transparent"]))
    if raw is None:
        bg = _find(req, ["background", "bg_color", "backgroundColor", "facecolor"])
        if isinstance(bg, str):
            s = _norm(bg)
            if s in ("transparent", "none", "alpha"):
                raw = True
    return raw


def _parse_line_width(req):
    foot = {}
    v = _find(req, ["line_width", "linewidth", "line_width_pt", "line_width_points",
                    "axes_linewidth", "stroke_width", "line_width_pt_"])
    if v is None:
        # look for keys containing linewidth
        for k, val in _flat(req).items():
            if "linewidth" in k or "line_width" in k or "linewidth" in k:
                v = val
                break
    if v is None:
        return None
    if isinstance(v, dict):
        n = _to_number(v.get("value") or v.get("pt") or v.get("mm"))
        unit = str(v.get("unit", "pt")).lower()
    else:
        n = _to_number(v)
        unit = "pt"
        if isinstance(v, str):
            m = re.search(r"([a-z]+)\s*$", v.lower())
            if m and m.group(1) in UNIT_TO_MM:
                unit = m.group(1)
    if n is None:
        return None
    if unit in ("mm", "cm", "in", "inch", "inches"):
        n = n * UNIT_TO_MM[unit] / (25.4 / 72.0)
    return n


def _parse_file_name(req):
    raw = _find(req, ["file_name", "filename", "output_file", "output_filename", "target_file",
                      "name", "file", "export_file_name", "output_name"])
    if raw is not None and isinstance(raw, str) and raw.strip():
        return raw.strip()
    return None


def _parse_format(req, file_name):
    raw = _find(req, ["format", "file_format", "target_format", "output_format", "export_format",
                      "type", "file_type", "image_format"])
    if isinstance(raw, str) and raw.strip():
        f = _norm(raw)
        if f in ("tif", "tiff"):
            return "TIFF"
        if f in ("pdf",):
            return "PDF"
        if f in ("eps", "epsf", "epsi", "postscript", "ps"):
            return "EPS"
        if f == "png":
            return "PNG"
    if file_name:
        ext = os.path.splitext(file_name)[1].lower().lstrip(".")
        if ext in ("tif", "tiff"):
            return "TIFF"
        if ext == "pdf":
            return "PDF"
        if ext in ("eps", "epsf", "epsi"):
            return "EPS"
        if ext == "png":
            return "PNG"
    return None


def parse_requirements(req):
    fn = _parse_file_name(req)
    fmt = _parse_format(req, fn)
    if fn is None:
        fn = "figure." + {"TIFF": "tiff", "PDF": "pdf", "EPS": "eps", "PNG": "png"}.get(fmt or "", fmt.lower() if fmt else "out")
    elif os.path.splitext(fn)[1] == "" and fmt:
        fn = fn + "." + fmt.lower()
    w_mm, h_mm, size_note = _parse_size(req)
    dpi_x, dpi_y, dpi_note = _parse_dpi(req)
    color_mode, color_raw = _parse_color_mode(req)
    compression, comp_raw = _parse_compression(req)
    max_bytes, max_key = _parse_max_size_bytes(req)
    embed_fonts, font_family, font_size = _parse_font(req)
    transparency = _parse_transparency(req)
    line_width = _parse_line_width(req)
    return {
        "file_name": fn, "format": fmt,
        "width_mm": w_mm, "height_mm": h_mm, "size_note": size_note,
        "dpi_x": dpi_x, "dpi_y": dpi_y, "dpi_note": dpi_note,
        "color_mode": color_mode, "color_raw": color_raw,
        "compression": compression, "compression_raw": comp_raw,
        "max_bytes": max_bytes, "max_size_key": max_key,
        "embed_fonts": embed_fonts, "font_family": font_family, "font_size": font_size,
        "transparency": transparency, "line_width_pt": line_width,
    }


# --------------------------------------------------------------------------- #
# Requirement application (matplotlib rcParams + save)
# --------------------------------------------------------------------------- #

def _apply_style(rc, spec, warnings):
    rc["pdf.fonttype"] = 42
    rc["ps.fonttype"] = 42
    rc["pdf.use14corefonts"] = False
    rc["ps.useafm"] = False
    rc["svg.fonttype"] = "none"
    if spec["font_family"]:
        rc["font.family"] = "sans-serif"
        existing = list(rc.get("font.sans-serif", []))
        fam = spec["font_family"]
        if isinstance(fam, str):
            rc["font.sans-serif"] = [fam] + [f for f in existing if f != fam]
            try:
                from matplotlib import font_manager
                path = font_manager.findfont(font_manager.FontProperties(family=fam), fallback_to_default=True)
                base = os.path.basename(path).lower()
                if _norm(fam) not in _norm(base) and _norm(fam) not in _norm(path):
                    warnings.append("requested font family %r not found; matplotlib falls back to %s (embedded font is the fallback)" % (fam, base))
            except Exception:
                pass
    if spec["font_size"]:
        rc["font.size"] = float(spec["font_size"])
    if spec["line_width_pt"] is not None:
        lw = float(spec["line_width_pt"])
        rc["lines.linewidth"] = lw
        rc["axes.linewidth"] = lw
        rc["patch.linewidth"] = lw
    if spec["dpi_x"]:
        rc["figure.dpi"] = spec["dpi_x"]
        rc["savefig.dpi"] = spec["dpi_x"]


def _post_apply(fig, spec, warnings):
    """Force line width / transparency / size on the already-built figure."""
    if spec["width_mm"] and spec["height_mm"]:
        fig.set_size_inches(spec["width_mm"] / 25.4, spec["height_mm"] / 25.4, forward=True)
    elif spec["width_mm"] or spec["height_mm"]:
        pass
    if spec["dpi_x"]:
        fig.set_dpi(spec["dpi_x"])
    lw = spec["line_width_pt"]
    if lw is not None:
        lw = float(lw)
        for ax in list(fig.axes) + list(getattr(fig, "axes", [])):
            for line in ax.get_lines():
                line.set_linewidth(lw)
            for sp in ax.spines.values():
                sp.set_linewidth(lw)
            for coll in ax.collections:
                try:
                    coll.set_linewidths(lw)
                except Exception:
                    pass
            for patch in ax.patches:
                try:
                    patch.set_linewidth(lw)
                except Exception:
                    pass
            try:
                ax.tick_params(width=lw)
            except Exception:
                pass
    if spec["transparency"] is False:
        # opaque output requested: make sure figure/axes backgrounds are opaque
        try:
            fig.patch.set_alpha(1.0)
            for ax in fig.axes:
                ax.patch.set_alpha(1.0)
        except Exception:
            pass


_PIL_COMP = {
    "none": "raw", "raw": "raw",
    "lzw": "tiff_lzw",
    "deflate": "tiff_adobe_deflate", "zip": "tiff_adobe_deflate",
    "jpeg": "jpeg", "jpg": "jpeg",
    "packbits": "packbits",
    "group4": "group4", "group3": "group3",
}


def _flatten_to_rgb(im):
    """Composite any alpha/palette image onto an opaque white RGB canvas."""
    from PIL import Image
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        rgba = im.convert("RGBA")
        bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        bg.alpha_composite(rgba)
        return bg.convert("RGB")
    return im.convert("RGB")


def _replace_with_retry(src, dst, attempts=30, delay=0.2):
    """os.replace with retries.

    On Windows an antivirus / indexer can briefly hold a freshly written file
    open, which makes the immediate replace fail with PermissionError.  Retry
    for a few seconds so a transient scanner lock never turns a good export
    into a partial one.  On POSIX this succeeds on the first attempt.
    """
    last = None
    for _ in range(attempts):
        try:
            os.replace(src, dst)
            return True
        except PermissionError as exc:
            last = exc
            time.sleep(delay)
        except OSError as exc:
            last = exc
            time.sleep(delay)
    if last is not None:
        raise last
    return False


def _finalize_raster(path, fmt, spec, warnings):
    """Apply colour mode / compression / DPI metadata with PIL and re-save.

    The source file is fully read into memory and closed before the re-save so
    overwriting the same path always works on Windows.  Every raster export is
    rewritten (DPI metadata, TIFF compression, colour mode / alpha handling)
    through an atomic temp-file replace.
    """
    try:
        from PIL import Image
    except Exception as exc:
        warnings.append("PIL unavailable, raster post-processing skipped: %s" % exc)
        return
    # Never open the final output path with PIL: some Windows storage filters
    # keep a read-opened file in a state where later truncation/replace of that
    # path fails (Errno 22 / WinError 5). Read from a private copy instead; the
    # destination is then only touched by our own save/replace.
    work_copy = None
    try:
        with tempfile.NamedTemporaryFile(prefix=".finalize_in_", suffix=".img",
                                         dir=os.path.dirname(os.path.abspath(path)),
                                         delete=False) as tmp_in:
            work_copy = tmp_in.name
        shutil.copyfile(path, work_copy)
        with Image.open(work_copy) as src:
            src.load()
            info = dict(src.info)
            cur = src.copy()
    except Exception as exc:
        warnings.append("cannot reopen raster for finalize: %s" % exc)
        return
    finally:
        if work_copy and os.path.exists(work_copy):
            try:
                os.remove(work_copy)
            except Exception:
                pass
    try:
        want = spec.get("color_mode")
        transparency = spec.get("transparency")
        mode = cur.mode
        target_mode = want if want in ("RGB", "RGBA", "L", "CMYK", "1") else None
        if target_mode is None:
            # No explicit colour mode: honour transparency request.
            if transparency is False and mode in ("RGBA", "LA", "P"):
                target_mode = "RGB"
            elif transparency is True and mode not in ("RGBA", "LA") and fmt in ("TIFF", "PNG"):
                target_mode = "RGBA"
        if target_mode and (mode != target_mode or (target_mode == "RGB" and mode in ("RGBA", "LA", "P"))):
            try:
                if target_mode == "RGB":
                    cur = _flatten_to_rgb(cur)
                elif target_mode == "RGBA" and cur.mode in ("RGB", "L", "CMYK", "1", "P"):
                    cur = cur.convert("RGBA")
                else:
                    cur = cur.convert(target_mode)
                mode = cur.mode
            except Exception as exc:
                warnings.append("cannot convert colour mode %s -> %s: %s" % (cur.mode, target_mode, exc))
        dpi_x = spec.get("dpi_x") or _to_number((info.get("dpi") or (None,))[0])
        dpi_info = info.get("dpi") or (None, None)
        dpi_y = spec.get("dpi_y") or (dpi_info[1] if len(dpi_info) > 1 else None) or dpi_x
        save_kwargs = {}
        if dpi_x:
            save_kwargs["dpi"] = (float(dpi_x), float(dpi_y or dpi_x))
        if fmt == "TIFF":
            comp = spec.get("compression")
            if comp:
                pil_comp = _PIL_COMP.get(_norm(comp))
                if pil_comp:
                    save_kwargs["compression"] = pil_comp
                else:
                    warnings.append("unknown TIFF compression %r ignored" % comp)
            # TIFF must always be rewritten so PIL writes proper DPI tags and
            # the requested compression (matplotlib's tiff writer defaults to
            # uncompressed raw and may not carry all tags).
            # Write in place first: the source file handle is already closed
            # and PIL truncates + rewrites the same path, which avoids
            # Windows replace locks on freshly written TIFF files.
            try:
                cur.save(path, format="TIFF", **save_kwargs)
            except OSError:
                with tempfile.NamedTemporaryFile(prefix=".finalize_", suffix=".tiff",
                                                 dir=os.path.dirname(os.path.abspath(path)),
                                                 delete=False) as tmp:
                    tmp_path = tmp.name
                try:
                    cur.save(tmp_path, format="TIFF", **save_kwargs)
                    _replace_with_retry(tmp_path, path)
                finally:
                    if os.path.exists(tmp_path):
                        try:
                            os.remove(tmp_path)
                        except Exception:
                            pass
        else:  # PNG
            try:
                cur.save(path, format="PNG", **save_kwargs)
            except OSError:
                with tempfile.NamedTemporaryFile(prefix=".finalize_", suffix=".png",
                                                 dir=os.path.dirname(os.path.abspath(path)),
                                                 delete=False) as tmp:
                    tmp_path = tmp.name
                try:
                    cur.save(tmp_path, format="PNG", **save_kwargs)
                    _replace_with_retry(tmp_path, path)
                finally:
                    if os.path.exists(tmp_path):
                        try:
                            os.remove(tmp_path)
                        except Exception:
                            pass
    finally:
        try:
            cur.close()
        except Exception:
            pass


# --------------------------------------------------------------------------- #
# Real file preflight
# --------------------------------------------------------------------------- #

def _close(a, b, tol):
    if a is None or b is None:
        return False
    return abs(float(a) - float(b)) <= tol


def _norm_color_for_compare(s):
    if s is None:
        return None
    n = _norm(s)
    if n in ("gray", "grey", "grayscale", "greyscale", "l"):
        return "L"
    if n in ("rgb",):
        return "RGB"
    if n in ("rgba",):
        return "RGBA"
    if n in ("cmyk",):
        return "CMYK"
    if n in ("1", "bilevel", "mono", "monochrome"):
        return "1"
    return n.upper()


def preflight_raster(path, fmt, spec):
    checks = []
    warnings = []
    try:
        from PIL import Image
    except Exception as exc:
        return {"file": os.path.basename(path), "checks": [
            {"name": "readable", "required": True, "measured": None, "pass": False,
             "note": "PIL unavailable: %s" % exc}], "all_pass": False,
            "warnings": ["PIL unavailable"], "format": fmt}, ["PIL unavailable: %s" % exc]
    try:
        with Image.open(path) as im:
            im.load()
            file_format = im.format
            px_w, px_h = im.size
            mode = im.mode
            info = dict(im.info)
    except Exception as exc:
        return {"file": os.path.basename(path), "checks": [
            {"name": "readable", "required": True, "measured": None, "pass": False,
             "note": "cannot read raster file: %s" % exc}], "all_pass": False,
            "warnings": [], "format": fmt}, warnings

    def add(name, required, measured, ok, note=""):
        checks.append({"name": name, "required": required, "measured": measured,
                       "pass": bool(ok), "note": note})

    add("readable", True, True, True)
    add("format", fmt, file_format, _norm(file_format) == _norm(fmt))

    # DPI metadata
    dpi_info = info.get("dpi")
    dpi_x = dpi_y = None
    if isinstance(dpi_info, (tuple, list)) and len(dpi_info) >= 2:
        try:
            dpi_x, dpi_y = float(dpi_info[0]), float(dpi_info[1])
        except Exception:
            pass
    add("dpi_x", spec["dpi_x"], round(dpi_x, 2) if dpi_x else None,
        _close(spec["dpi_x"], dpi_x, 0.5) if spec["dpi_x"] else True,
        "" if dpi_x else "no dpi metadata found in file")
    add("dpi_y", spec["dpi_y"], round(dpi_y, 2) if dpi_y else None,
        _close(spec["dpi_y"], dpi_y, 0.5) if spec["dpi_y"] else True,
        "" if dpi_y else "no dpi metadata found in file")

    # physical size from pixel dimensions and measured dpi (honest: from metadata)
    if dpi_x and dpi_y:
        w_mm = px_w / dpi_x * 25.4
        h_mm = px_h / dpi_y * 25.4
    else:
        w_mm = h_mm = None
    add("width_mm", spec["width_mm"], round(w_mm, 2) if w_mm else None,
        _close(spec["width_mm"], w_mm, 0.6) if spec["width_mm"] else True)
    add("height_mm", spec["height_mm"], round(h_mm, 2) if h_mm else None,
        _close(spec["height_mm"], h_mm, 0.6) if spec["height_mm"] else True)
    if spec["dpi_x"] and spec["width_mm"]:
        exp_w = int(round(spec["width_mm"] / 25.4 * spec["dpi_x"]))
        add("pixel_width", exp_w, px_w, abs(px_w - exp_w) <= 2)
    if spec["dpi_y"] and spec["height_mm"]:
        exp_h = int(round(spec["height_mm"] / 25.4 * spec["dpi_y"]))
        add("pixel_height", exp_h, px_h, abs(px_h - exp_h) <= 2)

    # colour mode
    if spec["color_mode"]:
        add("color_mode", spec["color_mode"], mode,
            _norm_color_for_compare(spec["color_mode"]) == _norm_color_for_compare(mode))
    else:
        add("color_mode", None, mode, True)

    # compression (TIFF)
    if fmt == "TIFF":
        comp_code = None
        comp_name = None
        try:
            comp_code = int(im.tag_v2.get(259)) if im.tag_v2 is not None and 259 in im.tag_v2 else None
            comp_name = {1: "none", 5: "lzw", 6: "jpeg_old", 7: "jpeg", 8: "deflate",
                         32773: "packbits", 4: "group4", 3: "group3", 32946: "deflate"}.get(comp_code)
        except Exception:
            pass
        if comp_name is None and "compression" in info:
            comp_name = str(info["compression"])
        if spec["compression"]:
            add("compression", spec["compression"], comp_name,
                _norm(spec["compression"]) == _norm(comp_name or ""))
        else:
            add("compression", None, comp_name, True)
    elif fmt == "PNG":
        if spec["compression"]:
            add("compression", spec["compression"], "png-deflate (native)",
                _norm(spec["compression"]) in ("deflate", "zip", "zlib", "none", "auto"))
        else:
            add("compression", None, "png-deflate (native)", True)
    else:
        if spec["compression"]:
            add("compression", spec["compression"], "n/a for %s" % fmt, False,
                "compression not applicable")

    # transparency
    has_alpha = mode in ("RGBA", "LA", "PA") or (info.get("transparency") is not None)
    if spec["transparency"] is not None:
        meas = "alpha" if has_alpha else "opaque"
        add("transparency", "alpha" if spec["transparency"] else "opaque", meas,
            has_alpha == bool(spec["transparency"]))
    else:
        add("transparency", None, "alpha" if has_alpha else "opaque", True)

    # file size
    size_bytes = os.path.getsize(path)
    if spec["max_bytes"]:
        add("file_size_max_bytes", int(spec["max_bytes"]), size_bytes,
            size_bytes <= spec["max_bytes"],
            "limit key: %s" % spec["max_size_key"])
    else:
        add("file_size_max_bytes", None, size_bytes, True)

    preflight = {
        "file": os.path.basename(path),
        "format": fmt,
        "file_size_bytes": size_bytes,
        "pixel_width": px_w, "pixel_height": px_h,
        "dpi_measured": [dpi_x, dpi_y],
        "color_mode_measured": mode,
        "checks": checks,
        "all_pass": all(c["pass"] for c in checks),
        "warnings": warnings,
    }
    return preflight, warnings


def _pdf_streams(raw_bytes):
    """Best-effort stdlib decompression of every FlateDecode stream."""
    chunks = []
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", raw_bytes, re.S):
        blob = m.group(1)
        for wbits in (zlib.MAX_WBITS, -zlib.MAX_WBITS):
            try:
                data = zlib.decompress(blob, wbits)
            except Exception:
                continue
            if len(data) <= 50_000_000:
                chunks.append(data.decode("latin-1", "replace"))
            break
    return chunks


def _inflate_streams(raw_bytes):
    """Best-effort stdlib decompression of FlateDecode content streams."""
    return "\n".join(_pdf_streams(raw_bytes))


def _pdf_path_bbox(stream, w_pt, h_pt):
    """Token-level scan of a PDF content stream for a full-page fill path.

    Parses path construction operators (m/l/c/v/y/re) instead of collecting
    every number in the stream, so line-width/colour/CTM operands do not
    corrupt the bounding box.  Returns True when a filled path covers nearly
    the whole page (an opaque background rectangle).
    """
    token_re = re.compile(r"-?\d*\.?\d+(?:[eE][-+]?\d+)?|[A-Za-z*']+")
    stack = []
    pts = []
    for m in token_re.finditer(stream):
        tok = m.group(0)
        if re.match(r"-?\d", tok):
            stack.append(float(tok))
            continue
        op = tok
        try:
            if op == "m" and len(stack) >= 2:
                pts.append((stack[-2], stack[-1]))
            elif op == "l" and len(stack) >= 2:
                pts.append((stack[-2], stack[-1]))
            elif op == "c" and len(stack) >= 6:
                pts.extend([(stack[i], stack[i + 1]) for i in range(-6, 0, 2)])
            elif op in ("v", "y") and len(stack) >= 4:
                pts.extend([(stack[i], stack[i + 1]) for i in range(-4, 0, 2)])
            elif op == "re" and len(stack) >= 4:
                x, y, w, h = stack[-4:]
                pts.extend([(x, y), (x + w, y), (x, y + h), (x + w, y + h)])
            elif op in ("f", "f*", "F", "b", "b*", "B", "B*", "S", "s", "n"):
                is_fill = op not in ("S", "s", "n")
                if is_fill and pts and w_pt and h_pt:
                    xs = [p[0] for p in pts]
                    ys = [p[1] for p in pts]
                    if (max(xs) - min(xs)) >= 0.9 * w_pt and (max(ys) - min(ys)) >= 0.9 * h_pt:
                        return True
                pts = []
        except Exception:
            pts = []
        if op in ("BT",):
            break
        stack = []
    return False


def _pdf_background_opaque(raw_bytes, w_pt, h_pt):
    """Detect whether the first PDF page paints an opaque full-page background.

    matplotlib's PDF backend emits a full-page fill rectangle when the figure
    background is opaque (transparent=False); with transparent=True no such
    rectangle is painted.  Legend/artist alpha (ExtGState /ca 0.8) must not be
    confused with a transparent canvas.
    """
    for stream in _pdf_streams(raw_bytes):
        # only look at content streams (path / text operators present)
        if not re.search(r"\b(BT|ET|re|m|l|f|S|q|Q)\b", stream):
            continue
        head = stream[:4000]
        bt = head.find("BT")
        if bt != -1:
            head = head[:bt]
        if _pdf_path_bbox(head, w_pt, h_pt):
            return True
    return False


def _scan_pdf_text(raw_bytes):
    """Best-effort stdlib scan of a PDF: dictionary strings + inflated streams."""
    text = raw_bytes.decode("latin-1", "replace")
    inflated = _inflate_streams(raw_bytes)
    if inflated:
        text = text + "\n" + inflated
    return text


def preflight_pdf(path, spec):
    checks = []
    warnings = []
    size_bytes = os.path.getsize(path)
    with open(path, "rb") as fh:
        raw = fh.read()
    text = _scan_pdf_text(raw)

    def add(name, required, measured, ok, note=""):
        checks.append({"name": name, "required": required, "measured": measured,
                       "pass": bool(ok), "note": note})

    is_pdf = raw[:5] == b"%PDF-"
    add("readable", True, is_pdf, is_pdf, "" if is_pdf else "missing %PDF- header")
    add("format", "PDF", "PDF" if is_pdf else "unknown", is_pdf)
    # page count
    n_pages = len(re.findall(r"/Type\s*/Page\b", text))
    add("page_count", ">=1", n_pages, n_pages >= 1)
    # MediaBox
    mb = re.search(r"/MediaBox\s*\[\s*([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s*\]", text)
    w_pt = h_pt = None
    if mb:
        x0, y0, x1, y1 = (float(x) for x in mb.groups())
        w_pt, h_pt = x1 - x0, y1 - y0
        add("width_mm", spec["width_mm"], round(w_pt / 72.0 * 25.4, 2),
            _close(spec["width_mm"], w_pt / 72.0 * 25.4, 0.5) if spec["width_mm"] else True)
        add("height_mm", spec["height_mm"], round(h_pt / 72.0 * 25.4, 2),
            _close(spec["height_mm"], h_pt / 72.0 * 25.4, 0.5) if spec["height_mm"] else True)
    else:
        add("width_mm", spec["width_mm"], None, spec["width_mm"] is None,
            "MediaBox not found in uncompressed PDF dictionaries")
        add("height_mm", spec["height_mm"], None, spec["height_mm"] is None)
    # fonts
    n_font_objs = len(re.findall(r"/Type\s*/Font\b", text))
    n_font_files = len(re.findall(r"/FontFile[23]?\b", text))
    if spec["embed_fonts"] is not None:
        if n_font_objs == 0:
            add("font_embedded", True, "no fonts in document", True,
                "no text/fonts present; embedding vacuously satisfied")
        else:
            add("font_embedded", True, {"font_objects": n_font_objs, "embedded_font_files": n_font_files},
                (n_font_files >= 1) if spec["embed_fonts"] else True,
                "" if n_font_files else "no /FontFile entries found (font may not be embedded)")
    else:
        add("font_embedded", None, {"font_objects": n_font_objs, "embedded_font_files": n_font_files}, True)
    # colour space (heuristic presence of operators)
    if spec["color_mode"]:
        want = _norm_color_for_compare(spec["color_mode"])
        present = []
        if "/DeviceRGB" in text or " rg" in text or " RG" in text:
            present.append("RGB")
        if "/DeviceCMYK" in text or " k" in text or " K" in text:
            present.append("CMYK")
        if "/DeviceGray" in text or " g\n" in text or "/CalGray" in text:
            present.append("L")
        measured = present[0] if present else None
        # pass if required colourspace operator appears, or RGB requested & present
        ok = measured == want or (want == "L" and "L" in present) or (want == "RGB" and "RGB" in present) or (want == "CMYK" and "CMYK" in present)
        add("color_mode", spec["color_mode"], present or None, ok,
            "PDF colour operators scanned textually")
    else:
        add("color_mode", None, "see PDF", True)
    # compression
    has_flate = "/FlateDecode" in text or "/Fl" in text
    has_filter = "/Filter" in text
    if spec["compression"]:
        want = _norm(spec["compression"])
        if want in ("deflate", "zip", "zlib", "auto"):
            ok = has_flate
        elif want in ("none", "raw", "uncompressed"):
            ok = not has_filter
        else:
            ok = has_filter
        add("compression", spec["compression"], "flate" if has_flate else ("other" if has_filter else "none"), ok)
    else:
        add("compression", None, "flate" if has_flate else ("other" if has_filter else "none"), True)
    # transparency: judge the page background, not incidental artist alpha
    # (a legend framealpha=0.8 writes /ca 0.8 into ExtGState but the canvas is
    # still opaque).  A full-page opaque fill rectangle marks an opaque page.
    if w_pt and h_pt:
        bg_opaque = _pdf_background_opaque(raw, w_pt, h_pt)
        has_trans = not bg_opaque
        meas_trans = "opaque" if bg_opaque else "alpha (no full-page background fill)"
    else:
        has_trans = bool(re.search(r"/SMask", text) or re.search(r"/ca\s+0?\.\d+", text))
        meas_trans = "alpha/transparency operators present" if has_trans else "opaque"
    if spec["transparency"] is not None:
        add("transparency", "alpha" if spec["transparency"] else "opaque", meas_trans,
            has_trans == bool(spec["transparency"]))
    else:
        add("transparency", None, meas_trans, True)
    if spec["max_bytes"]:
        add("file_size_max_bytes", int(spec["max_bytes"]), size_bytes, size_bytes <= spec["max_bytes"])
    preflight = {
        "file": os.path.basename(path),
        "format": "PDF",
        "file_size_bytes": size_bytes,
        "page_count": n_pages,
        "mediabox_pt": [w_pt, h_pt] if mb else None,
        "checks": checks,
        "all_pass": all(c["pass"] for c in checks),
        "warnings": warnings,
    }
    return preflight, warnings


def preflight_eps(path, spec):
    checks = []
    warnings = []
    size_bytes = os.path.getsize(path)
    with open(path, "rb") as fh:
        raw = fh.read()
    text = raw.decode("latin-1", "replace")

    def add(name, required, measured, ok, note=""):
        checks.append({"name": name, "required": required, "measured": measured,
                       "pass": bool(ok), "note": note})

    is_eps = text.startswith("%!PS") and ("EPSF" in text[:200] or "EPS" in text[:200])
    add("readable", True, is_eps, is_eps, "" if is_eps else "not a PostScript/EPS header")
    add("format", "EPS", "EPS" if is_eps else "unknown", is_eps)
    bb = re.search(r"%%(?:HiRes)?BoundingBox:\s*([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)", text)
    w_pt = h_pt = None
    if bb:
        x0, y0, x1, y1 = (float(x) for x in bb.groups())
        w_pt, h_pt = x1 - x0, y1 - y0
        add("width_mm", spec["width_mm"], round(w_pt / 72.0 * 25.4, 2),
            _close(spec["width_mm"], w_pt / 72.0 * 25.4, 0.5) if spec["width_mm"] else True)
        add("height_mm", spec["height_mm"], round(h_pt / 72.0 * 25.4, 2),
            _close(spec["height_mm"], h_pt / 72.0 * 25.4, 0.5) if spec["height_mm"] else True)
    else:
        add("width_mm", spec["width_mm"], None, spec["width_mm"] is None, "BoundingBox not found")
        add("height_mm", spec["height_mm"], None, spec["height_mm"] is None)
    # fonts: matplotlib EPS with ps.fonttype=42 writes embedded Type 42 TrueType
    # resources and draws glyphs with selectfont/glyphshow (not Tj/TJ/Tf).
    markers = len(re.findall(
        r"(?:BeginResource:\s*font|FontDefinition|BeginFont|/FontType|%%!PS-TrueTypeFont|TrueTypeFont|FontName\s+/)",
        text, re.I))
    show_ops = len(re.findall(r"\bT[jJ]\b|\bshow\b|\bTf\b|\bglyphshow\b|\bselectfont\b", text))
    if spec["embed_fonts"] is not None:
        if show_ops == 0:
            add("font_embedded", True, "no text operators found", True,
                "document contains no text drawing operators")
        else:
            add("font_embedded", True, {"font_embedding_markers": markers, "text_operators": show_ops},
                (markers >= 1) if spec["embed_fonts"] else True,
                "" if markers else "no PostScript font embedding markers found")
    else:
        add("font_embedded", None, {"font_embedding_markers": markers, "text_operators": show_ops}, True)
    if spec["color_mode"]:
        want = _norm_color_for_compare(spec["color_mode"])
        # PostScript setrgbcolor / setcmykcolor / setgray
        present = []
        if re.search(r"\b(rg|RG|setrgbcolor)\b", text):
            present.append("RGB")
        if re.search(r"\b(k|K|setcmykcolor)\b", text):
            present.append("CMYK")
        if re.search(r"\b(g|G|setgray)\b", text):
            present.append("L")
        measured = present if present else None
        # EPS from matplotlib is RGB; only pass if RGB required (or auto)
        ok = want in present if present else False
        add("color_mode", spec["color_mode"], measured, ok,
            "EPS PostScript colour operators scanned")
    else:
        add("color_mode", None, None, True)
    if spec["compression"]:
        add("compression", spec["compression"], "PostScript (not compressed/uncompressed concept)",
            _norm(spec["compression"]) in ("none", "raw", "uncompressed", "auto"),
            "EPS does not support stream compression in the same way as TIFF/PDF")
    else:
        add("compression", None, "flat PostScript", True)
    if spec["transparency"] is not None:
        add("transparency", "alpha" if spec["transparency"] else "opaque", "opaque (EPS has no alpha)",
            spec["transparency"] is False,
            "EPS format does not support alpha transparency")
    else:
        add("transparency", None, "opaque (EPS has no alpha)", True)
    if spec["max_bytes"]:
        add("file_size_max_bytes", int(spec["max_bytes"]), size_bytes, size_bytes <= spec["max_bytes"])
    preflight = {
        "file": os.path.basename(path),
        "format": "EPS",
        "file_size_bytes": size_bytes,
        "boundingbox_pt": [w_pt, h_pt] if bb else None,
        "checks": checks,
        "all_pass": all(c["pass"] for c in checks),
        "warnings": warnings,
    }
    return preflight, warnings


# --------------------------------------------------------------------------- #
# Main export pipeline
# --------------------------------------------------------------------------- #

def _load_json(path):
    with open(path, "r", encoding="utf-8-sig") as fh:
        return json.load(fh)


def _read_case_meta(req_path):
    """Read case_id / output_contract / title from /input/case.json or siblings."""
    cands = []
    # An explicit case path (set by run_case.py or the harness) wins.
    if os.environ.get("FIGEXPORT_CASE_JSON"):
        cands.append(os.environ["FIGEXPORT_CASE_JSON"])
    # Then the platform's canonical /input/case.json, cwd, and siblings.
    cands += [os.path.join("/input", "case.json"), os.path.join(os.getcwd(), "case.json"),
              os.path.join(os.getcwd(), "input", "case.json")]
    if os.path.isabs(req_path):
        cands.append(os.path.join(os.path.dirname(os.path.abspath(req_path)), "case.json"))
        cands.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(req_path))), "case.json"))
    seen = set()
    for c in cands:
        c = os.path.abspath(c)
        if c in seen or not os.path.isfile(c):
            continue
        seen.add(c)
        try:
            meta = _load_json(c)
            if isinstance(meta, dict):
                return meta
        except Exception:
            continue
    return {}


def _normalize_contract(oc):
    """Return ordered list of (field_name, description_or_value_or_None)."""
    out = []
    if isinstance(oc, dict):
        # {"required": [...], "fields": [...], "properties": {...}, ...}
        recognized = False
        for nk in ("required", "fields", "optional", "properties"):
            v = None
            for k2, v2 in oc.items():
                if _norm(k2) == nk:
                    v = v2
                    break
            if v is None:
                continue
            recognized = True
            if isinstance(v, (list, tuple)):
                for e in v:
                    if isinstance(e, str):
                        out.append((e, None))
                    elif isinstance(e, dict):
                        name = e.get("name") or e.get("field") or e.get("key")
                        if name:
                            out.append((str(name), e.get("description")))
            elif isinstance(v, dict):
                for k3, v3 in v.items():
                    out.append((str(k3), v3 if isinstance(v3, str) else None))
        if not recognized:
            for k, v in oc.items():
                out.append((str(k), v if isinstance(v, str) else None))
    elif isinstance(oc, (list, tuple)):
        for e in oc:
            if isinstance(e, str):
                out.append((e, None))
            elif isinstance(e, dict):
                name = e.get("name") or e.get("field") or e.get("key")
                if name:
                    out.append((str(name), e.get("description")))
    elif isinstance(oc, str):
        out.append((oc, None))
    # de-dup preserving order
    seen = set()
    uniq = []
    for name, desc in out:
        n = _norm(name)
        if not n or n in seen:
            continue
        seen.add(n)
        uniq.append((name, desc))
    return uniq


def _contract_value(name, hint_value, spec, status, case_id, result):
    hint = _norm(name)
    if "preflight" in hint:
        return "preflight.json"
    if any(h in hint for h in ("file", "artwork", "figure", "export", "image", "output", "tiff", "pdf", "eps", "plot", "render")) \
            and not any(h in hint for h in ("check", "result", "format", "path", "file_size", "size")):
        if hint_value:
            return hint_value
        return spec.get("file_name")
    if "format" in hint:
        return spec.get("format")
    if "status" in hint or hint in ("state", "result_status"):
        return status
    if "case" in hint and "id" in hint:
        return case_id
    if "source" in hint:
        return hint_value if hint_value is not None else result.get("sources")
    if "uncertain" in hint:
        return hint_value if hint_value is not None else result.get("uncertainty")
    if "change" in hint or "record" in hint:
        return hint_value if hint_value is not None else result.get("change_records")
    if hint in ("error", "errors"):
        return hint_value if hint_value is not None else result.get("errors")
    if "width" in hint and "mm" in hint:
        return spec.get("width_mm")
    if "height" in hint and "mm" in hint:
        return spec.get("height_mm")
    if "dpi" in hint:
        return hint_value if hint_value is not None else [spec.get("dpi_x"), spec.get("dpi_y")]
    if "color" in hint or "colour" in hint:
        return hint_value if hint_value is not None else spec.get("color_mode")
    if "compress" in hint:
        return hint_value if hint_value is not None else spec.get("compression")
    if "transparen" in hint or hint == "alpha":
        return hint_value if hint_value is not None else spec.get("transparency")
    if "line" in hint and "width" in hint:
        return spec.get("line_width_pt")
    if "font" in hint and "embed" in hint:
        return spec.get("embed_fonts")
    if "font" in hint and "family" in hint:
        return spec.get("font_family")
    if "font" in hint and "size" in hint:
        return spec.get("font_size")
    if "size" in hint and "max" in hint:
        return spec.get("max_bytes")
    return hint_value


def _build_result(req, case_meta, spec, output_dir, preflight, status, errors, warnings,
                  changes, sources, uncertainty, case_id):
    result = {
        "case_id": case_id,
        "status": status,
        "format": spec.get("format"),
        "output_file": spec.get("file_name"),
        "outputs": {
            "artwork": spec.get("file_name"),
            "preflight": "preflight.json",
            "result": "result.json",
        },
        "preflight_summary": {
            "all_pass": bool(preflight.get("all_pass")) if preflight else False,
            "checks_total": len(preflight.get("checks", [])) if preflight else 0,
            "checks_passed": sum(1 for c in preflight.get("checks", []) if c.get("pass")) if preflight else 0,
            "checks_failed": sum(1 for c in preflight.get("checks", []) if not c.get("pass")) if preflight else 0,
        },
        "sources": sources,
        "uncertainty": uncertainty,
        "change_records": changes,
        "errors": errors,
        "warnings": warnings,
    }
    # Echo every output_contract field from requirements and case metadata,
    # accepting dict/list/{required|fields|properties} shapes and aliases.
    for source in (req, case_meta):
        if not isinstance(source, dict):
            continue
        oc = None
        for key in ("output_contract", "outputContract", "contract", "contract_fields",
                    "required_fields", "required_outputs"):
            if source.get(key) is not None:
                oc = source.get(key)
                break
        if oc is None:
            continue
        for k, desc in _normalize_contract(oc):
            if k in result:
                continue
            result[k] = _contract_value(k, desc, spec, status, case_id, result)
    return result


def main(argv):
    errors = []
    warnings = []
    changes = []
    sources = []
    uncertainty = []
    preflight = None
    spec = {}
    case_meta = {}
    case_id = None
    output_dir = None
    rc_file = None
    if len(argv) < 4:
        # still try to write a minimal result.json if output dir is given
        if len(argv) >= 4 - 1 and len(argv) == 3:
            output_dir = argv[2]
        msg = "usage: export_artwork.py <requirements.json> <figure_script.py> <output_dir>"
        errors.append(msg)
        if output_dir:
            try:
                os.makedirs(output_dir, exist_ok=True)
                with open(os.path.join(output_dir, "result.json"), "w", encoding="utf-8") as fh:
                    json.dump({"case_id": None, "status": "failed", "errors": errors,
                               "sources": [], "uncertainty": [], "change_records": []}, fh, ensure_ascii=False, indent=2)
            except Exception:
                pass
        print(msg, file=sys.stderr)
        return 0

    req_path, figure_script, output_dir = argv[1], argv[2], argv[3]
    output_dir = os.path.abspath(output_dir)
    os.makedirs(output_dir, exist_ok=True)
    req = {}
    try:
        req = _load_json(req_path)
        if not isinstance(req, dict):
            req = {"requirements": req}
        sources.append({"type": "requirements", "path": os.path.abspath(req_path)})
    except Exception as exc:
        errors.append("cannot read requirements JSON %r: %s" % (req_path, exc))
    try:
        case_meta = _read_case_meta(req_path)
        if case_meta:
            sources.append({"type": "case_metadata", "path": "/input/case.json or sibling case.json"})
    except Exception:
        case_meta = {}
    case_id = (req.get("case_id") if isinstance(req, dict) else None) or \
              (case_meta.get("case_id") if isinstance(case_meta, dict) else None) or \
              (case_meta.get("id") if isinstance(case_meta, dict) else None)
    if case_id is None:
        case_id = os.path.splitext(os.path.basename(req_path))[0]
        uncertainty.append("case_id not found in requirements/case.json; derived from requirements filename %r" % case_id)

    try:
        spec = parse_requirements(req if isinstance(req, dict) else {})
    except Exception as exc:
        errors.append("requirement parsing failed: %s" % exc)
        spec = parse_requirements({})

    result_path = os.path.join(output_dir, "result.json")
    preflight_path = os.path.join(output_dir, "preflight.json")

    def finish(status):
        pf = preflight if preflight is not None else {
            "file": spec.get("file_name"), "format": spec.get("format"),
            "checks": [], "all_pass": False,
            "warnings": warnings}
        try:
            with open(preflight_path, "w", encoding="utf-8") as fh:
                json.dump(pf, fh, ensure_ascii=False, indent=2)
        except Exception as exc:
            errors.append("cannot write preflight.json: %s" % exc)
        result = _build_result(req if isinstance(req, dict) else {}, case_meta, spec,
                               output_dir, pf, status, errors, warnings, changes,
                               sources, uncertainty, case_id)
        try:
            with open(result_path, "w", encoding="utf-8") as fh:
                json.dump(result, fh, ensure_ascii=False, indent=2)
        except Exception as exc:
            print("FATAL: cannot write result.json: %s" % exc, file=sys.stderr)
        # Also mirror artifacts to the platform's canonical /app/output dir.
        try:
            canonical = os.path.abspath("/app/output")
            if os.path.isdir(canonical) and canonical != output_dir:
                os.makedirs(canonical, exist_ok=True)
                for fname in ("result.json", "preflight.json", spec.get("file_name")):
                    if not fname:
                        continue
                    src = os.path.join(output_dir, fname)
                    dst = os.path.join(canonical, fname)
                    if os.path.isfile(src) and os.path.abspath(src) != os.path.abspath(dst):
                        try:
                            shutil.copyfile(src, dst)
                        except Exception:
                            pass
        except Exception:
            pass
        return 0

    # --- read requirements sanity ---
    if spec.get("format") not in ("TIFF", "PDF", "EPS", "PNG"):
        errors.append("unsupported or missing target format (got %r); supported: TIFF, PDF, EPS, PNG" % spec.get("format"))
        return finish("failed")

    # --- import matplotlib and the figure script ---
    os.environ.setdefault("MPLBACKEND", "Agg")
    try:
        import matplotlib
        try:
            matplotlib.use("Agg", force=True)
        except Exception:
            pass
        from matplotlib import rcParams
        matplotlib_version = matplotlib.__version__
    except Exception as exc:
        errors.append("matplotlib is not available: %s" % exc)
        uncertainty.append("No export was performed because matplotlib could not be imported; preflight has no checks.")
        return finish("failed")

    if not os.path.isfile(figure_script):
        errors.append("figure script not found: %r" % figure_script)
        return finish("failed")
    fig_script_abs = os.path.abspath(figure_script)

    # style rcParams before importing the figure script
    try:
        _apply_style(rcParams, spec, warnings)
        changes.append({"type": "rcParams", "applied": {
            "pdf.fonttype": 42, "ps.fonttype": 42,
            "font.family": spec.get("font_family"), "font.size": spec.get("font_size"),
            "linewidth": spec.get("line_width_pt"),
            "dpi": spec.get("dpi_x")}})
    except Exception as exc:
        warnings.append("could not apply all rcParams: %s" % exc)

    import importlib.util
    mod = None
    old_cwd = os.getcwd()
    try:
        script_dir = os.path.dirname(fig_script_abs)
        if script_dir not in sys.path:
            sys.path.insert(0, script_dir)
        os.chdir(script_dir)
        mod_name = "_figure_script_%s" % re.sub(r"\W", "_", os.path.splitext(os.path.basename(fig_script_abs))[0])
        mspec = importlib.util.spec_from_file_location(mod_name, fig_script_abs)
        mod = importlib.util.module_from_spec(mspec)
        sys.modules[mod_name] = mod
        mspec.loader.exec_module(mod)
        if not hasattr(mod, "make_figure"):
            errors.append("figure script %r does not define make_figure()" % figure_script)
            return finish("failed")
        fig = mod.make_figure()
        if fig is None:
            errors.append("make_figure() returned None")
            return finish("failed")
        if not hasattr(fig, "savefig"):
            errors.append("make_figure() did not return a matplotlib Figure (got %s)" % type(fig).__name__)
            return finish("failed")
    except Exception as exc:
        errors.append("figure script failed: %s: %s" % (type(exc).__name__, exc))
        uncertainty.append("traceback: " + traceback.format_exc()[-1500:])
        return finish("failed")
    finally:
        try:
            os.chdir(old_cwd)
        except Exception:
            pass

    # --- apply technical export settings on the built figure ---
    try:
        _post_apply(fig, spec, warnings)
        changes.append({"type": "figure_settings", "applied": {
            "size_mm": [spec.get("width_mm"), spec.get("height_mm")],
            "dpi": [spec.get("dpi_x"), spec.get("dpi_y")],
            "line_width_pt": spec.get("line_width_pt"),
            "transparent": spec.get("transparency")}})
    except Exception as exc:
        warnings.append("some figure settings could not be applied: %s" % exc)

    # --- save ---
    out_file = os.path.join(output_dir, spec["file_name"])
    fmt_lower = {"TIFF": "tiff", "PDF": "pdf", "EPS": "eps", "PNG": "png"}[spec["format"]]
    save_kwargs = {"format": fmt_lower, "dpi": spec.get("dpi_x") or 300}
    transparent = spec.get("transparency")
    if transparent is True:
        save_kwargs["transparent"] = True
    elif transparent is False:
        save_kwargs["transparent"] = False
        save_kwargs["facecolor"] = "white"
    # Avoid clipped labels/edges: let matplotlib fit the layout before saving.
    # Never use bbox_inches='tight', which would change the required physical size.
    try:
        fig.tight_layout()
        changes.append({"type": "layout", "applied": {"tight_layout": True}})
    except Exception as exc:
        warnings.append("tight_layout skipped: %s" % exc)
    # Ensure deterministic, embeddable TrueType fonts on PDF/EPS
    try:
        rcParams["pdf.fonttype"] = 42
        rcParams["ps.fonttype"] = 42
    except Exception:
        pass
    try:
        fig.savefig(out_file, **save_kwargs)
    except Exception as exc:
        errors.append("savefig failed for format %s: %s" % (fmt_lower, exc))
        return finish("failed")

    if not os.path.isfile(out_file):
        errors.append("savefig reported success but output file does not exist: %r" % out_file)
        return finish("failed")

    # Release matplotlib figure state before PIL rewrites a raster file in place.
    # On some backends (e.g. TIFF through Pillow) the figure keeps the file locked
    # while it is alive, making a same-path save fail with OSError(22)/WinError 5.
    if spec["format"] in ("TIFF", "PNG"):
        try:
            import matplotlib.pyplot as _plt
            _plt.close(fig)
        except Exception:
            pass

    # raster post-processing (colour mode / TIFF compression / dpi)
    if spec["format"] in ("TIFF", "PNG"):
        try:
            _finalize_raster(out_file, spec["format"], spec, warnings)
            changes.append({"type": "raster_finalize", "applied": {
                "color_mode": spec.get("color_mode"), "compression": spec.get("compression")}})
        except Exception as exc:
            warnings.append("raster post-processing failed: %s" % exc)

    # --- real measured preflight ---
    try:
        if spec["format"] in ("TIFF", "PNG"):
            preflight, warn = preflight_raster(out_file, spec["format"], spec)
        elif spec["format"] == "PDF":
            preflight, warn = preflight_pdf(out_file, spec)
        else:
            preflight, warn = preflight_eps(out_file, spec)
        warnings.extend(warn or [])
    except Exception as exc:
        errors.append("preflight failed: %s" % exc)
        preflight = {"file": os.path.basename(out_file), "format": spec["format"],
                     "checks": [], "all_pass": False, "warnings": warnings}
        return finish("partial")

    changes.append({"type": "export", "applied": {
        "file_name": spec["file_name"], "format": spec["format"],
        "saved_by": "matplotlib %s + PIL finalize" % matplotlib_version}})
    status = "complete" if preflight.get("all_pass") else "partial"
    return finish(status)


if __name__ == "__main__":
    try:
        rc = main(sys.argv)
    except Exception:
        # Last-resort: never crash without artifacts if output dir is known.
        tb = traceback.format_exc()
        print("UNEXPECTED ERROR:\n" + tb, file=sys.stderr)
        try:
            if len(sys.argv) >= 4:
                od = os.path.abspath(sys.argv[3]); os.makedirs(od, exist_ok=True)
                p = os.path.join(od, "result.json")
                if not os.path.exists(p):
                    with open(p, "w", encoding="utf-8") as fh:
                        json.dump({"case_id": None, "status": "failed",
                                   "errors": [tb[-1500:]],
                                   "sources": [], "uncertainty": [], "change_records": []},
                                  fh, ensure_ascii=False, indent=2)
        except Exception:
            pass
    sys.exit(0)
