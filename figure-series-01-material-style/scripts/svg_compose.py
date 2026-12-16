#!/usr/bin/env python3
"""Fallback renderer: compose an editable schematic SVG per figure from
style_config.json + content_lock.json when no image-generation tool is available.

The renderer draws nodes (boxes / circles / rounded boxes) laid on the style grid,
connectors with arrowheads, labels as real <text> elements, and panel labels.
It is palette- and token-driven, so the series stays visually consistent, but it is
a schematic, not illustrative artwork. It never invents objects or labels beyond
what is in the content lock.

Usage:
    python3 svg_compose.py --style style_config.json --content content_lock.json --out-dir figures
"""
from __future__ import annotations
import argparse
import json
import os
import sys
import xml.etree.ElementTree as ET

SVG_NS = "http://www.w3.org/2000/svg"


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def parse_ratio(ratio):
    try:
        w, h = str(ratio).split(":")
        return float(w), float(h)
    except Exception:  # noqa: BLE001
        return 4.0, 3.0


def resolve_color(cfg, value, default):
    pal = cfg.get("palette", {})
    roles = pal.get("roles", {}) if isinstance(pal.get("roles"), dict) else {}
    if not isinstance(value, str):
        return default
    if value.startswith("#") and len(value) == 7:
        return value
    if value.startswith("palette."):
        key = value[len("palette."):]
        if key in roles:
            return roles[key]
        if key in pal and isinstance(pal[key], str):
            return pal[key]
    return default


def draw_node(parent, node, x, y, w, h, cfg):
    dr = cfg.get("drawing_rules", {})
    obj_rules = (dr.get("objects", {}) or {}).get(str(node.get("type", "")), {})
    outline = dr.get("outline", {}) if isinstance(dr.get("outline"), dict) else {}
    stroke = resolve_color(cfg, obj_rules.get("stroke", outline.get("color", "palette.neutral_dark")),
                           "#222222")
    fill = resolve_color(cfg, obj_rules.get("fill", "palette.neutral_light"), "#E9EDF2")
    sw = obj_rules.get("stroke_pt", cfg.get("line_widths", {}).get("outline_pt", 1.2))
    shape = str(node.get("shape") or obj_rules.get("shape") or "rect").lower()
    if shape in ("circle", "ellipse"):
        el = ET.SubElement(parent, f"{{{SVG_NS}}}ellipse", {
            "cx": f"{x + w / 2:.1f}", "cy": f"{y + h / 2:.1f}",
            "rx": f"{w / 2:.1f}", "ry": f"{h / 2:.1f}",
            "fill": fill, "stroke": stroke, "stroke-width": str(sw)})
    elif shape in ("rounded", "roundrect", "rounded-rect"):
        el = ET.SubElement(parent, f"{{{SVG_NS}}}rect", {
            "x": f"{x:.1f}", "y": f"{y:.1f}", "width": f"{w:.1f}", "height": f"{h:.1f}",
            "rx": f"{min(w, h) * 0.15:.1f}", "fill": fill, "stroke": stroke,
            "stroke-width": str(sw)})
    else:
        el = ET.SubElement(parent, f"{{{SVG_NS}}}rect", {
            "x": f"{x:.1f}", "y": f"{y:.1f}", "width": f"{w:.1f}", "height": f"{h:.1f}",
            "fill": fill, "stroke": stroke, "stroke-width": str(sw)})
    label = node.get("label") or node.get("id") or ""
    fonts = cfg.get("fonts", {})
    color = resolve_color(cfg, dr.get("labels", {}).get("color", "palette.neutral_dark"), "#222222")
    t = ET.SubElement(parent, f"{{{SVG_NS}}}text", {
        "x": f"{x + w / 2:.1f}", "y": f"{y + h / 2 + 4:.1f}",
        "text-anchor": "middle", "font-family": str(fonts.get("family", "Arial")),
        "font-size": str(fonts.get("label_pt", 8)), "fill": color})
    t.text = str(label)
    return el


def compose_figure(style_cfg, lock, out_dir):
    fid = str(lock.get("figure_id") or lock.get("id") or "figure")
    layout = style_cfg.get("layout", {}) if isinstance(style_cfg.get("layout"), dict) else {}
    rw, rh = parse_ratio(layout.get("canvas_ratio", "4:3"))
    W = 1000.0
    H = W * rh / rw
    grid = layout.get("grid", {}) if isinstance(layout.get("grid"), dict) else {}
    cols = int(grid.get("columns", 2)) or 2
    rows = int(grid.get("rows", 1)) or 1
    margin = W * float(grid.get("margin_pct", 4)) / 100.0
    gutter = W * float(grid.get("gutter_pct", 3)) / 100.0
    bg = style_cfg.get("background", {}).get("color", "#FFFFFF")

    nodes = list(lock.get("nodes") or [])
    panels = lock.get("panels") or []
    # distribute nodes: explicit x/y (0..1) if present, else on the grid
    n = max(1, len(nodes))
    max_rows = max(rows, (n + cols - 1) // cols)
    cell_w = (W - 2 * margin - gutter * (cols - 1)) / cols
    cell_h = (H - 2 * margin - gutter * (max_rows - 1)) / max_rows
    node_w = cell_w * 0.72
    node_h = cell_h * 0.42

    svg = ET.Element(f"{{{SVG_NS}}}svg", {
        "xmlns": SVG_NS, "width": f"{W:.0f}", "height": f"{H:.0f}",
        "viewBox": f"0 0 {W:.0f} {H:.0f}"})
    ET.SubElement(svg, f"{{{SVG_NS}}}rect", {"x": "0", "y": "0", "width": f"{W:.0f}",
                                             "height": f"{H:.0f}", "fill": bg})
    dr = style_cfg.get("drawing_rules", {})
    conn_rules = dr.get("connectors", {}) if isinstance(dr.get("connectors"), dict) else {}
    outline = dr.get("outline", {}) if isinstance(dr.get("outline"), dict) else {}
    c_color = resolve_color(style_cfg, conn_rules.get("color", "palette.neutral_dark"), "#222222")
    c_w = conn_rules.get("width_pt", style_cfg.get("line_widths", {}).get("connector_pt", 1.0))
    fonts = style_cfg.get("fonts", {})
    label_color = resolve_color(style_cfg, dr.get("labels", {}).get("color", "palette.neutral_dark"),
                                "#222222")
    label_pt = fonts.get("label_pt", 8)

    # panel labels only when panels are present
    if panels:
        pl = layout.get("panel_label", {}) if isinstance(layout.get("panel_label"), dict) else {}
        for i, p in enumerate(panels):
            pname = p if isinstance(p, str) else (p.get("id") or p.get("label") or chr(65 + i))
            ET.SubElement(svg, f"{{{SVG_NS}}}text", {
                "x": f"{margin + (i % cols) * (cell_w + gutter):.1f}",
                "y": f"{margin - 6 + (i // cols) * (cell_h + gutter):.1f}",
                "font-family": str(fonts.get("panel_label_family", fonts.get("family", "Arial"))),
                "font-weight": str(pl.get("weight", "bold")),
                "font-size": str(pl.get("size_pt", 10)), "fill": label_color}).text = str(pname)

    node_pos = {}
    layer = ET.SubElement(svg, f"{{{SVG_NS}}}g", {"id": "objects"})
    for i, node in enumerate(nodes):
        r, c = divmod(i, cols)
        x = margin + c * (cell_w + gutter) + (cell_w - node_w) / 2
        y = margin + r * (cell_h + gutter) + (cell_h - node_h) / 2
        if isinstance(node.get("x"), (int, float)) and isinstance(node.get("y"), (int, float)):
            x = node["x"] * W if node["x"] <= 1 else node["x"]
            y = node["y"] * H if node["y"] <= 1 else node["y"]
        node_pos[str(node.get("id", node.get("label", i)))] = (x, y, node_w, node_h)
        draw_node(layer, node, x, y, node_w, node_h, style_cfg)

    # connectors between node centers with arrowheads
    defs = ET.SubElement(svg, f"{{{SVG_NS}}}defs")
    marker = ET.SubElement(defs, f"{{{SVG_NS}}}marker", {
        "id": "arrow", "viewBox": "0 0 10 10", "refX": "9", "refY": "5",
        "markerWidth": "6", "markerHeight": "6", "orient": "auto-start-reverse"})
    ET.SubElement(marker, f"{{{SVG_NS}}}path", {"d": "M 0 0 L 10 5 L 0 10 z", "fill": c_color})
    conn_layer = ET.SubElement(svg, f"{{{SVG_NS}}}g", {"id": "connectors"})
    extra_labels = []
    for c in lock.get("connectors", []) or []:
        a = node_pos.get(str(c.get("from")))
        b = node_pos.get(str(c.get("to")))
        if not a or not b:
            continue
        x1, y1 = a[0] + a[2], a[1] + a[3] / 2
        x2, y2 = b[0], b[1] + b[3] / 2
        ET.SubElement(conn_layer, f"{{{SVG_NS}}}line", {
            "x1": f"{x1:.1f}", "y1": f"{y1:.1f}", "x2": f"{x2:.1f}", "y2": f"{y2:.1f}",
            "stroke": c_color, "stroke-width": str(c_w),
            "stroke-dasharray": "5 3" if conn_rules.get("style") == "dashed" else "none",
            "marker-end": "url(#arrow)"})
        if c.get("label"):
            extra_labels.append(c["label"])

    # any labels in the content lock not already drawn on nodes/connectors are placed
    # as standalone <text> so no label is silently dropped
    drawn = set()
    for el in svg.iter():
        if el.tag.endswith("text"):
            drawn.add((el.text or "").strip())
    for node in nodes:
        if node.get("label"):
            drawn.add(str(node["label"]).strip())
    leftovers = [l for l in (lock.get("labels") or []) if str(l).strip() not in drawn]
    if leftovers:
        lgrp = ET.SubElement(svg, f"{{{SVG_NS}}}g", {"id": "labels"})
        y = H - margin + 12
        for j, l in enumerate(leftovers):
            ET.SubElement(lgrp, f"{{{SVG_NS}}}text", {
                "x": f"{margin + j * (W - 2 * margin) / max(1, len(leftovers)):.1f}",
                "y": f"{y:.1f}", "font-family": str(fonts.get("family", "Arial")),
                "font-size": str(label_pt), "fill": label_color}).text = str(l)

    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"{fid}.svg")
    tree = ET.ElementTree(svg)
    try:
        ET.indent(tree, space="  ")
    except AttributeError:
        pass
    tree.write(path, encoding="utf-8", xml_declaration=True)
    return path


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--style", required=True)
    ap.add_argument("--content", required=True)
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()
    with open(args.style, "r", encoding="utf-8") as f:
        style = json.load(f)
    with open(args.content, "r", encoding="utf-8") as f:
        raw = json.load(f)
    locks = raw.get("figures", raw) if isinstance(raw, dict) else raw
    if isinstance(locks, dict):
        locks = list(locks.values())
    written = []
    for lock in locks:
        written.append(compose_figure(style, lock, args.out_dir))
    print("composed:", ", ".join(os.path.basename(p) for p in written))
    return 0 if written else 2


if __name__ == "__main__":
    sys.exit(main())
