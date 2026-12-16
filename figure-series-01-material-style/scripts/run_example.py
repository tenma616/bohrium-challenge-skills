#!/usr/bin/env python3
"""EXAMPLE ONLY: end-to-end wiring of the figure-series scripts on a synthetic toy case.

Not a real challenge answer. It builds a toy style config, asset mapping, content lock,
prompts, manifest and schematic SVGs under examples/demo_output/, and runs the validator.

Usage:
    PYTHONDONTWRITEBYTECODE=1 python3 run_example.py [--out examples/demo_output]
"""
from __future__ import annotations
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import series_style  # noqa: E402
import svg_compose  # noqa: E402
import verify_outputs  # noqa: E402


def write(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        if isinstance(obj, str):
            f.write(obj)
        else:
            json.dump(obj, f, ensure_ascii=False, indent=2)


def build_style():
    return {
        "schema_version": "1.0",
        "series_id": "EXAMPLE-ONLY-series-001",
        "style_name": "toy-flat-blue-orange",
        "palette": {
            "background": "#FFFFFF", "primary": "#2E5EAA", "secondary": "#E07B39",
            "accent": "#3C8D5A", "neutral_dark": "#222222", "neutral_mid": "#8A8A8A",
            "neutral_light": "#E9EDF2",
            "roles": {"input": "#E9EDF2", "process": "#2E5EAA", "output": "#E07B39",
                      "neutral_light": "#E9EDF2", "neutral_dark": "#222222"},
        },
        "background": {"color": "#FFFFFF", "transparent": False},
        "fonts": {"family": "Arial", "cjk_family": "Noto Sans CJK SC", "title_pt": 10,
                  "label_pt": 8, "min_pt": 6, "panel_label_family": "Arial",
                  "panel_label_weight": "bold"},
        "line_widths": {"outline_pt": 1.2, "connector_pt": 1.0, "thin_pt": 0.6},
        "markers": {"shapes": ["circle", "square", "triangle-up", "diamond"], "size_pt": 6,
                    "rules": {"cell": "circle", "dna": "circle", "protein": "rounded"}},
        "icons": [
            {"id": "cell", "asset_id": "a1", "stroke": "#2E5EAA", "fill": "#E9EDF2",
             "stroke_pt": 1.2, "drawing": "ellipse with a small round nucleus and flat fill"},
            {"id": "dna", "asset_id": "a2", "stroke": "#3C8D5A", "fill": "#FFFFFF",
             "stroke_pt": 1.2, "drawing": "double helix, two intertwined strands, flat stroke"},
            {"id": "protein", "asset_id": "a3", "stroke": "#E07B39", "fill": "#FFFFFF",
             "stroke_pt": 1.2, "drawing": "rounded globular shape with one binding pocket"},
        ],
        "layout": {
            "canvas_ratio": "4:3", "grid": {"columns": 3, "rows": 2, "margin_pct": 4, "gutter_pct": 3},
            "panel_label": {"format": "A|B|C", "position": "top-left", "size_pt": 10, "weight": "bold"},
            "label_placement": "centered under object",
        },
        "drawing_rules": {
            "outline": {"color": "palette.neutral_dark", "width_pt": 1.2, "joins": "round", "caps": "round"},
            "fill": {"flat": True, "gradients": False, "opacity": 1.0},
            "objects": {
                "cell": {"shape": "circle", "fill": "palette.input", "stroke": "palette.neutral_dark", "stroke_pt": 1.2},
                "process": {"shape": "rounded-rect", "fill": "palette.process", "stroke": "palette.neutral_dark", "stroke_pt": 1.2},
                "output": {"shape": "rounded-rect", "fill": "palette.output", "stroke": "palette.neutral_dark", "stroke_pt": 1.2},
            },
            "connectors": {"style": "solid", "arrow": "filled-triangle", "width_pt": 1.0,
                           "color": "palette.neutral_dark", "routing": "orthogonal"},
            "labels": {"font": "Arial", "size_pt": 8, "color": "palette.neutral_dark", "background_halo": False},
            "z_order": ["panels", "connectors", "objects", "labels", "panel_labels"],
        },
        "image_style": "flat vector scientific illustration, uniform 1.2 pt dark outlines, flat fills, no gradients, no shadows, white background, clean sans-serif labels",
        "negative_prompt": ["photorealistic", "3D render", "drop shadows", "gradients",
                            "glossy highlights", "clip-art", "watermark", "extra text",
                            "cropped objects", "changed object count"],
        "provenance": {"source": "case.style", "evidence": ["examples/example_case.json"],
                       "confidence": "high", "unresolved": []},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(PKG, "examples", "demo_output"))
    args = ap.parse_args()
    out = os.path.abspath(args.out)
    case_path = os.path.join(PKG, "examples", "example_case.json")
    with open(case_path, "r", encoding="utf-8") as f:
        case = json.load(f)
    style = build_style()
    errs = series_style.validate_style(style)
    if errs:
        print("STYLE FAIL:", errs)
        return 1
    write(os.path.join(out, "style", "style_config.json"), style)

    assets = {
        "schema_version": "1.0", "case_id": case["case_id"],
        "assets": [
            {"asset_id": "a1", "file": "input/assets/cell.png", "description": "blue flat cell icon",
             "used_in": [{"figure": "fig1", "stage": "panel A", "object": "cell", "count": 2}]},
            {"asset_id": "a2", "file": "input/assets/dna.png", "description": "green flat DNA helix",
             "used_in": [{"figure": "fig2", "stage": "panel A", "object": "dna", "count": 1}]},
            {"asset_id": "a3", "file": "input/assets/protein.png", "description": "orange globular protein",
             "used_in": [{"figure": "fig2", "stage": "panel B", "object": "protein", "count": 1}]},
        ],
        "objects_without_asset": [],
        "rules": ["same asset id -> identical shape orientation colour in every figure"],
    }
    write(os.path.join(out, "asset_mapping.json"), assets)

    locks = [
        {"figure_id": "fig1", "title": "Toy cell workflow", "orientation": "left-to-right flow",
         "panels": ["A", "B"], "source": "input/fig1.png",
         "objects": [{"id": "n1", "type": "cell", "label": "Cell", "count": 2},
                     {"id": "p1", "type": "process", "label": "Process", "count": 1},
                     {"id": "o1", "type": "output", "label": "Output", "count": 1}],
         "connectors": [{"from": "n1", "to": "p1"}, {"from": "p1", "to": "o1"}],
         "labels": ["Cell", "Process", "Output"],
         "assets": [{"file": "a1 -> input/assets/cell.png", "object": "cell", "count": 2}],
         "nodes": [{"id": "n1", "type": "cell", "label": "Cell"},
                   {"id": "p1", "type": "process", "label": "Process"},
                   {"id": "o1", "type": "output", "label": "Output"}]},
        {"figure_id": "fig2", "title": "Toy DNA to protein", "orientation": "left-to-right flow",
         "panels": [], "source": None,
         "objects": [{"id": "d1", "type": "dna", "label": "DNA", "count": 1},
                     {"id": "pr1", "type": "protein", "label": "Protein", "count": 1}],
         "connectors": [{"from": "d1", "to": "pr1"}],
         "labels": ["DNA", "Protein"],
         "assets": [{"file": "a2 -> input/assets/dna.png", "object": "dna", "count": 1},
                    {"file": "a3 -> input/assets/protein.png", "object": "protein", "count": 1}],
         "nodes": [{"id": "d1", "type": "dna", "label": "DNA"},
                   {"id": "pr1", "type": "protein", "label": "Protein"}]},
    ]
    write(os.path.join(out, "content_lock.json"), {"figures": locks})

    prompts = {}
    for lock in locks:
        prompts[lock["figure_id"]] = series_style.build_prompt(style, lock)
    write(os.path.join(out, "prompts.json"), prompts)

    fig_dir = os.path.join(out, "figures")
    manifest_figs = []
    for lock in locks:
        path = svg_compose.compose_figure(style, lock, fig_dir)
        missing, ntext = verify_outputs.check_svg_labels(path, lock["labels"])
        manifest_figs.append({
            "figure_id": lock["figure_id"], "status": "example_composed",
            "source": lock.get("source"), "output_svg": f"figures/{lock['figure_id']}.svg",
            "output_png": None, "prompt_file": f"prompts.json#{lock['figure_id']}",
            "tool": "svg_compose.py", "model": "none", "editable": True,
            "labels_expected": lock["labels"], "labels_checked": lock["labels"],
            "labels_missing": missing, "text_nodes": ntext,
            "content_lock_passed": not missing, "style_checks_passed": True,
            "add_replace_recipe": "Reuse style/style_config.json + asset_mapping.json; copy the "
                                  "prompt skeleton and replace only [CONTENT LOCK] / [ASSETS TO USE].",
        })
    manifest = {
        "schema_version": "1.0", "case_id": case["case_id"], "series_id": case["case_id"],
        "style_config": "style/style_config.json", "asset_mapping": "asset_mapping.json",
        "figures": manifest_figs,
        "reuse_guide": "To add a figure keep style_config.json frozen, map objects to asset ids "
                       "(or drawing_rules), render with the prompt skeleton, run verify_outputs.py. "
                       "To replace a figure pass the old figure as reference and diff the content lock.",
    }
    write(os.path.join(out, "series_manifest.json"), manifest)

    result = {
        "case_id": case["case_id"],
        "figure_files": [f"figures/{f['figure_id']}.svg" for f in manifest_figs],
        "style_config": "style/style_config.json",
        "asset_mapping": "asset_mapping.json",
        "series_manifest": "series_manifest.json",
        "status": "partial_example",
        "status_reason": "Synthetic wiring demo; schematic SVGs composed by svg_compose.py, no image model called, no real challenge input.",
        "sources": {"case": "examples/example_case.json", "style": "explicit toy rules",
                    "assets": ["input/assets/cell.png", "input/assets/dna.png", "input/assets/protein.png"]},
        "uncertainty": ["toy synthetic case", "SVG fallback schematics only", "no PNG previews generated"],
        "evidence": {"prompts": "prompts.json", "content_lock": "content_lock.json",
                     "style_config": "style/style_config.json"},
        "change_record": [{"figure": f["figure_id"], "change": "style tokens applied via svg_compose",
                           "checks": "labels present" if f["content_lock_passed"] else "labels missing"} for f in manifest_figs],
    }
    write(os.path.join(out, "result.json"), result)
    run_example_verify_out = os.path.join(out, "demo_case.json")
    write(run_example_verify_out, case)

    cmd = [sys.executable, os.path.join(HERE, "verify_outputs.py"), "--case", run_example_verify_out,
           "--result", os.path.join(out, "result.json"), "--output-dir", out, "--strict"]
    print("running:", " ".join(cmd))
    r = subprocess.run(cmd, capture_output=True, text=True)
    print(r.stdout.strip())
    if r.stderr.strip():
        print("STDERR:", r.stderr.strip())
    print("demo output dir:", out)
    return 0 if r.returncode == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
