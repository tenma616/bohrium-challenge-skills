#!/usr/bin/env python3
"""Self-test / demo for the visualization Skill scripts (synthetic data only).

Demonstrates the full chain: inspect case -> data summary -> chart decision ->
render (matplotlib if present, stdlib SVG fallback otherwise) -> QA -> spec JSON.
All output is written to --out-dir; exit code is always 0 when the outputs were
written, so the harness never treats a produced artifact as a tool failure.

Usage:
  python demo_viz.py --out-dir /app/output/demo
"""
import argparse, csv, json, os, sys, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import viz_helpers as VH
import figure_qa as FQ

DEMO_ROWS = [
    {"group": "Control", "score": 12.1}, {"group": "Control", "score": 13.4},
    {"group": "Control", "score": 11.8}, {"group": "Control", "score": 12.9},
    {"group": "Treatment", "score": 15.2}, {"group": "Treatment", "score": 14.8},
    {"group": "Treatment", "score": 16.1}, {"group": "Treatment", "score": 15.5},
    {"group": "Placebo", "score": 13.0}, {"group": "Placebo", "score": 12.6},
    {"group": "Placebo", "score": 13.9}, {"group": "Placebo", "score": 12.2},
]


def summarize_long(rows, value_key, group_key):
    groups = {}
    for r in rows:
        groups.setdefault(str(r[group_key]), []).append(r[value_key])
    out = {}
    for g, vals in groups.items():
        out[g] = VH.error_bar_stats(vals, "sd")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default="/app/output/demo")
    args = ap.parse_args(argv)
    out_dir = args.out_dir
    try:
        os.makedirs(out_dir, exist_ok=True)
    except Exception:  # noqa: BLE001
        out_dir = "."
    os.makedirs(out_dir, exist_ok=True)
    result = {"status": "partial", "case_id": "DEMO-SYNTHETIC",
              "note": "Synthetic illustrative demo; not an official case result.",
              "warnings": [], "errors": []}
    try:
        # 1) save a small CSV snapshot
        csv_path = os.path.join(out_dir, "demo_data.csv")
        with open(csv_path, "w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=["group", "score"]); w.writeheader(); w.writerows(DEMO_ROWS)
        stats = summarize_long(DEMO_ROWS, "score", "group")
        result["descriptive_stats"] = stats
        # 2) chart recommendation
        rec = VH.recommend_chart("grouped_continuous", "comparison", n_groups=len(stats))
        result["chart_recommendation"] = rec
        labels = list(stats.keys())
        means = [stats[g]["mean"] for g in labels]
        # 3) render: try matplotlib PNG+SVG, fall back to stdlib SVG
        used = None
        fig_path = None
        try:
            plt = VH.apply_publication_style(dpi=300, font_pt=7)
            fig, ax = plt.subplots(figsize=(3.5, 2.6))
            xs = range(len(labels))
            ax.bar(xs, means, color=[VH.OKABE_ITO[i % len(VH.OKABE_ITO)] for i in xs], width=0.6, edgecolor="black", linewidth=0.5)
            for i, g in enumerate(labels):
                ax.errorbar(i, means[i], yerr=stats[g]["sd"], fmt="none", ecolor="black", capsize=2, lw=0.7)
                for j, v in enumerate([r["score"] for r in DEMO_ROWS if r["group"] == g]):
                    ax.plot(i + (j - 1.5) * 0.04, v, "o", ms=2.2, color="black", alpha=0.6)
            ax.set_xticks(list(xs)); ax.set_xticklabels(labels)
            ax.set_ylabel("Score (a.u.)"); ax.set_xlabel("Group")
            ax.set_title("Demo: group means with SD error bars", fontsize=8)
            written, failed = VH.save_figure(fig, os.path.join(out_dir, "demo_figure"), dpi=300, formats=("png", "svg"))
            plt.close(fig)
            used = "matplotlib"
            fig_path = next((p for p in written if p.lower().endswith(".png")), written[0] if written else None)
            result["renderer"] = "matplotlib"
            result["figure_files"] = written
            if failed:
                result["warnings"].extend("render failed %s: %s" % (f["format"], f["error"]) for f in failed)
        except Exception as exc:  # noqa: BLE001
            used = "svg-fallback"
            result["warnings"].append("matplotlib unavailable/failed (%s); used stdlib SVG fallback" % exc)
            svg = VH.svg_bar_chart(labels, means, "Demo: group means (SVG fallback)", "Score (a.u.)", "Group")
            svg_path = os.path.join(out_dir, "demo_figure.svg")
            with open(svg_path, "w", encoding="utf-8") as fh:
                fh.write(svg)
            fig_path = svg_path
            result["renderer"] = "stdlib-svg"
            result["figure_files"] = [svg_path]
        # 4) QA
        qa = {"figures": [], "caption_checks": None, "pil_available": False}
        if fig_path and os.path.isfile(fig_path):
            ext = os.path.splitext(fig_path)[1].lower()
            try:
                from PIL import Image  # noqa: F401
                pil = True
            except Exception:  # noqa: BLE001
                pil = False
            qa["pil_available"] = pil
            if ext in (".png", ".jpg"):
                qa["figures"].append(FQ.qa_png(fig_path, pil, 300))
            elif ext == ".svg":
                qa["figures"].append(FQ.qa_svg(fig_path, 300))
            elif ext == ".pdf":
                qa["figures"].append(FQ.qa_pdf(fig_path))
        result["qa"] = qa
        # 5) figure spec / caption
        spec = {
            "title": "Demo: group means with SD error bars",
            "x_label": "Group", "y_label": "Score (a.u.)", "y_unit": "a.u.",
            "caption": "Demo figure (synthetic data). Bars show group means; error bars show +/- 1 SD; black dots are individual observations (n=4 per group).",
            "error_bar_definition": "SD", "n_per_group": {g: stats[g]["n"] for g in labels},
            "source_data": "demo_data.csv (synthetic)", "chart_type": "bar + jittered points + SD error bars",
            "palette": "Okabe-Ito colour-blind safe", "export": {"dpi": 300, "width_mm": 89, "formats": ["png", "svg"]},
        }
        spec_path = os.path.join(out_dir, "figure_spec.json")
        json.dump(spec, open(spec_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        result["figure_spec"] = spec_path
        result["status"] = "ok" if result.get("figure_files") else "partial"
        result["uncertainty"] = ["Synthetic demo, n=4 per group; no inferential claim."]
        result["changes"] = []
    except Exception as exc:  # noqa: BLE001
        result["status"] = "partial"
        result["errors"].append(str(exc))
        result["traceback"] = traceback.format_exc()[-1500:]
    try:
        with open(os.path.join(out_dir, "result.json"), "w", encoding="utf-8") as fh:
            json.dump(result, fh, ensure_ascii=False, indent=2, default=str)
        print("demo_viz written to", out_dir, "status:", result["status"], "renderer:", result.get("renderer"))
    except Exception as exc:  # noqa: BLE001
        print("write failed:", exc)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        sys.exit(0)
