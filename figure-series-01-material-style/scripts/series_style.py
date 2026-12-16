#!/usr/bin/env python3
"""Style-config validator, optional palette sampler, deterministic prompt builder and
SVG label checker for the figure-series skill. Stdlib only; PIL used only for `palette`.

Subcommands:
  validate <style_config.json>
  palette  <reference_image> [--k 6] [--no-pil]
  prompts  --case <case.json> --style <style_config.json> --content <content_lock.json> --out <prompts.json>
  check-svg <file.svg> --labels-json <labels.json>
"""
from __future__ import annotations
import argparse
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
REQUIRED = ["schema_version", "series_id", "palette", "background", "fonts", "line_widths",
            "markers", "icons", "layout", "drawing_rules", "image_style", "negative_prompt"]
PALETTE_ROLES_BASE = ["background"]


def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def validate_style(cfg):
    errs = []
    if not isinstance(cfg, dict):
        return ["style config is not a JSON object"]
    for k in REQUIRED:
        if k not in cfg:
            errs.append(f"missing top-level key: {k}")
    pal = cfg.get("palette", {})
    if not isinstance(pal, dict):
        errs.append("palette must be an object")
        pal = {}
    for k in PALETTE_ROLES_BASE:
        if k not in pal:
            errs.append(f"palette missing '{k}'")
    for k, v in pal.items():
        if k == "roles":
            if not isinstance(v, dict) or not v:
                errs.append("palette.roles must be a non-empty object")
            else:
                for rk, rv in v.items():
                    if not isinstance(rv, str) or not HEX.match(rv):
                        errs.append(f"palette.roles.{rk} not #RRGGBB: {rv!r}")
        elif not isinstance(v, str) or not HEX.match(v):
            errs.append(f"palette.{k} not #RRGGBB: {v!r}")
    if not isinstance(pal.get("roles"), dict) or not pal.get("roles"):
        errs.append("palette.roles is required and must name semantic roles")
    # collect all palette.<role> references in drawing_rules
    refs = set()

    def collect(obj):
        if isinstance(obj, dict):
            for v in obj.values():
                collect(v)
        elif isinstance(obj, list):
            for v in obj:
                collect(v)
        elif isinstance(obj, str):
            for m in re.finditer(r"palette\.([A-Za-z0-9_]+)", obj):
                refs.add(m.group(1))

    collect(cfg.get("drawing_rules", {}))
    roles = pal.get("roles") if isinstance(pal.get("roles"), dict) else {}
    for r in sorted(refs):
        if r not in roles and r not in pal:
            errs.append(f"drawing_rules references palette.{r} but palette has no such role")
    bg = cfg.get("background")
    if not isinstance(bg, dict) or not HEX.match(str(bg.get("color", ""))):
        errs.append("background.color must be #RRGGBB object")
    lw = cfg.get("line_widths")
    if not isinstance(lw, dict) or not lw:
        errs.append("line_widths must be non-empty object of numeric pt values")
    else:
        for k, v in lw.items():
            if not isinstance(v, (int, float)) or v <= 0:
                errs.append(f"line_widths.{k} must be a positive number, got {v!r}")
    fo = cfg.get("fonts")
    for k in ("family", "label_pt"):
        if not isinstance(fo, dict) or k not in fo:
            errs.append(f"fonts missing '{k}'")
    if isinstance(fo, dict):
        for k in ("title_pt", "label_pt", "min_pt"):
            if k in fo and (not isinstance(fo[k], (int, float)) or fo[k] <= 0):
                errs.append(f"fonts.{k} must be a positive number")
    ic = cfg.get("icons")
    if not isinstance(ic, list) or not ic:
        errs.append("icons must be a non-empty list")
    else:
        for i, icon in enumerate(ic):
            if not isinstance(icon, dict):
                errs.append(f"icons[{i}] must be an object")
                continue
            for k in ("id", "stroke", "fill", "stroke_pt", "drawing"):
                if k not in icon:
                    errs.append(f"icons[{i}] missing '{k}'")
            for k in ("stroke", "fill"):
                if k in icon and not HEX.match(str(icon[k])):
                    errs.append(f"icons[{i}].{k} not #RRGGBB: {icon[k]!r}")
    lay = cfg.get("layout")
    if not isinstance(lay, dict) or not isinstance(lay.get("grid"), dict):
        errs.append("layout.grid object required")
    if isinstance(lay, dict) and "canvas_ratio" not in lay:
        errs.append("layout.canvas_ratio required")
    neg = cfg.get("negative_prompt")
    if not isinstance(neg, list) or not neg:
        errs.append("negative_prompt must be a non-empty list")
    if not isinstance(cfg.get("image_style"), str) or not cfg["image_style"].strip():
        errs.append("image_style must be a non-empty string")
    if not isinstance(cfg.get("drawing_rules"), dict) or not cfg["drawing_rules"]:
        errs.append("drawing_rules must be a non-empty object")
    return errs


def cmd_validate(args):
    cfg = load_json(args.style)
    errs = validate_style(cfg)
    if errs:
        print("STYLE CONFIG FAIL:")
        for e in errs:
            print(" -", e)
        return 1
    print("STYLE CONFIG OK")
    print(f"  series_id={cfg['series_id']} icons={len(cfg['icons'])} roles={len(cfg['palette'].get('roles', {}))}")
    return 0


def cmd_palette(args):
    try:
        from PIL import Image  # type: ignore
    except Exception as e:  # noqa: BLE001
        print(f"PIL unavailable ({e}); cannot sample palette from image. "
              "Use explicit case colours and mark provenance.confidence='low'.")
        return 3
    try:
        img = Image.open(args.image).convert("RGB")
    except Exception as e:  # noqa: BLE001
        print(f"cannot decode reference image {args.image}: {e}")
        return 3
    img = img.resize((128, 128))
    q = img.quantize(colors=max(2, min(16, args.k)), method=2)
    pal = q.getpalette()[: q.getcolors() and args.k * 3 or 48] if q.getpalette() else []
    colors = []
    counts = sorted([(c, n) for n, c in q.getcolors(maxcolors=256) or []], reverse=True)
    for _, (r, g, b) in counts:
        hx = f"#{r:02X}{g:02X}{b:02X}"
        if hx not in colors:
            colors.append(hx)
    print(json.dumps({"candidates": colors[: args.k or 6]}, ensure_ascii=False))
    return 0


def render_style_block(cfg):
    pal = cfg.get("palette", {})
    roles = pal.get("roles", {}) if isinstance(pal.get("roles"), dict) else {}
    pal_parts = " ".join(f"{k}={v}" for k, v in pal.items() if isinstance(v, str))
    if roles:
        pal_parts += " roles(" + ", ".join(f"{k}:{v}" for k, v in roles.items()) + ")"
    fo = cfg.get("fonts", {})
    lw = cfg.get("line_widths", {})
    lay = cfg.get("layout", {})
    grid = lay.get("grid", {})
    icon_lines = []
    for ic in cfg.get("icons", []):
        icon_lines.append(
            f"  - {ic.get('id')}: {ic.get('drawing')}, stroke {ic.get('stroke')}, "
            f"fill {ic.get('fill')}, {ic.get('stroke_pt')} pt"
        )
    lines = [
        "[STYLE TOKENS - identical for every figure in this series]",
        f"style: {cfg.get('style_name', cfg.get('series_id'))}",
        f"palette: {pal_parts}",
        f"background: {cfg.get('background', {}).get('color')}",
        f"fonts: family {fo.get('family')}; label {fo.get('label_pt')} pt; min {fo.get('min_pt', 'n/a')} pt; "
        f"panel label {fo.get('panel_label_family', fo.get('family'))} "
        f"{fo.get('panel_label_weight', 'normal')} {fo.get('title_pt', 'n/a')} pt",
        "lines: " + "; ".join(f"{k} {v} pt" for k, v in lw.items()),
        f"layout: canvas {lay.get('canvas_ratio')}; grid {grid.get('columns', 'n/a')}x"
        f"{grid.get('rows', 'n/a')}, margin {grid.get('margin_pct', 'n/a')}%, "
        f"gutter {grid.get('gutter_pct', 'n/a')}%; panel labels {lay.get('panel_label', {}).get('format', 'A/B/C')} "
        f"at {lay.get('panel_label', {}).get('position', 'top-left')}",
        "icons:",
    ] + icon_lines + [
        f"markers: {cfg.get('markers', {}).get('shapes', [])}",
        "image_style: " + cfg.get("image_style", ""),
        "negative: " + ", ".join(cfg.get("negative_prompt", [])),
    ]
    return "\n".join(lines)


def render_content_block(lock):
    lines = ["[CONTENT LOCK - must be preserved exactly]"]
    lines.append(f"figure_id: {lock.get('figure_id', '?')}")
    if lock.get("title"):
        lines.append(f"title: {lock['title']}")
    if lock.get("orientation"):
        lines.append(f"orientation: {lock['orientation']}")
    lines.append("objects (type x count): " + ", ".join(
        f"{o.get('type')} x{o.get('count', 1)}" for o in lock.get("objects", [])) or "none")
    lines.append("connectors: " + ("; ".join(
        f"{c.get('from')} -> {c.get('to')}" + (f" [{c.get('label')}]" if c.get("label") else "")
        for c in lock.get("connectors", [])) or "none"))
    lines.append("labels (verbatim, no translation, no additions): " + ", ".join(
        json.dumps(l, ensure_ascii=False) for l in lock.get("labels", [])))
    if lock.get("data") not in (None, "", "none"):
        lines.append("data: " + (json.dumps(lock["data"], ensure_ascii=False)
                                 if not isinstance(lock["data"], str) else lock["data"]))
    else:
        lines.append("data: none")
    return "\n".join(lines)


def build_prompt(style_cfg, lock):
    style = render_style_block(style_cfg)
    content = render_content_block(lock)
    assets = ["[ASSETS TO USE]"]
    for a in lock.get("assets", []):
        assets.append(
            f"- {a.get('file', a.get('asset_id'))} -> {a.get('object')} x{a.get('count', 1)}"
            + (f" ({a.get('placement')})" if a.get("placement") else "")
        )
    if len(assets) == 1:
        assets.append("(none specified; draw objects from the style rules and palette)")
    src = lock.get("source")
    out = [
        "[ROLE] Scientific figure illustrator redrawing one figure of an existing series. "
        "Reproduce the provided figure's scientific content EXACTLY; change only visual style "
        "to match the series.",
        style,
        content,
        "\n".join(assets),
    ]
    if src:
        out.append(f"[SOURCE IMAGE] {src} (use as reference; keep all content, layout and labels; change only style)")
    out.append(
        "[OUTPUT] One clean flat-vector figure on the same canvas as the series; editable vector "
        "(SVG) with text as text; do not add captions, watermarks, signatures, extra objects, "
        "extra labels or decorative background."
    )
    return "\n\n".join(out)


def cmd_prompts(args):
    style = load_json(args.style)
    errs = validate_style(style)
    if errs:
        print("STYLE CONFIG FAIL:", "; ".join(errs))
        return 1
    raw = load_json(args.content)
    locks = raw.get("figures", raw) if isinstance(raw, dict) else raw
    if isinstance(locks, dict):
        locks = list(locks.values())
    prompts = {}
    for lock in locks:
        fid = lock.get("figure_id") or lock.get("id") or "figure"
        prompts[fid] = build_prompt(style, lock)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(prompts, f, ensure_ascii=False, indent=2)
    print(f"prompts written: {args.out} ({len(prompts)} figures)")
    # sanity: style block identical across prompts
    blocks = {render_style_block(style) for p in prompts.values() for _ in [0]}
    print("style block byte-identical across prompts:", len({p.split("[CONTENT LOCK")[0] for p in prompts.values()}) == 1)
    return 0


def norm_ws(s):
    return re.sub(r"\s+", " ", s or "").strip()


def svg_texts(svg_path):
    tree = ET.parse(svg_path)
    root = tree.getroot()
    texts = []
    for el in root.iter():
        if el.tag.endswith("text") or el.tag.endswith("tspan"):
            t = "".join(el.itertext())
            if norm_ws(t):
                texts.append(norm_ws(t))
    return texts


def cmd_check_svg(args):
    if not os.path.exists(args.svg):
        print(f"SVG NOT FOUND: {args.svg}")
        return 2
    try:
        texts = svg_texts(args.svg)
    except Exception as e:  # noqa: BLE001
        print(f"SVG NOT PARSEABLE: {args.svg}: {e}")
        return 2
    labels = []
    if args.labels_json and os.path.exists(args.labels_json):
        data = load_json(args.labels_json)
        labels = data if isinstance(data, list) else data.get("labels", [])
    all_text = " || ".join(texts)
    missing = [l for l in labels if norm_ws(l) not in all_text]
    print(f"svg: {args.svg} text_nodes={len(texts)} labels={len(labels)} missing={len(missing)}")
    for m in missing:
        print("  MISSING:", m)
    return 0 if not missing else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("validate"); p.add_argument("style")
    p = sub.add_parser("palette"); p.add_argument("image"); p.add_argument("--k", type=int, default=6)
    p = sub.add_parser("prompts")
    p.add_argument("--case", default="/input/case.json")
    p.add_argument("--style", required=True)
    p.add_argument("--content", required=True)
    p.add_argument("--out", required=True)
    p = sub.add_parser("check-svg"); p.add_argument("svg"); p.add_argument("--labels-json", default="")
    args = ap.parse_args()
    if args.cmd == "validate":
        return cmd_validate(args)
    if args.cmd == "palette":
        return cmd_palette(args)
    if args.cmd == "prompts":
        return cmd_prompts(args)
    if args.cmd == "check-svg":
        return cmd_check_svg(args)
    return 2


if __name__ == "__main__":
    sys.exit(main())
