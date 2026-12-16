#!/usr/bin/env python3
"""Visualization decision rules, palettes, export specs and fallback SVG rendering.

Pure stdlib for all decision / export logic. Matplotlib is imported lazily only
inside apply_publication_style()/save_figure() so the module always imports in
a minimal runtime.

Run `python viz_helpers.py --demo` for a self-test.
"""
import json
import math

# ---------------------------------------------------------------------------
# Palette (Okabe-Ito, colour-blind safe; distinguishable in grayscale by
# luminance ordering: #000000, #0072B2 (blue), #D55E00 (vermillion),
# #009E73 (green), #CC79A7 (purple), #E69F00 (orange), #56B4E9 (sky),
# #F0E442 (yellow, low contrast on white -- use as fill only)).
# ---------------------------------------------------------------------------
OKABE_ITO = ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#000000", "#F0E442"]
GRAYSCALE_SAFE = ["#000000", "#4D4D4D", "#808080", "#B3B3B3", "#D9D9D9", "#1A1A1A", "#666666", "#999999"]

# Journal column widths in mm (Nature-style: single 89 mm, double 183 mm;
# Science single 55 mm, double 120 mm; generic one-column 85 mm, two 170 mm).
EXPORT_PRESETS = {
    "nature_single": {"width_mm": 89, "height_mm": 110, "dpi": 600, "min_pt": 5, "max_pt": 7, "formats": ["pdf", "svg"]},
    "nature_double": {"width_mm": 183, "height_mm": 120, "dpi": 600, "min_pt": 5, "max_pt": 7, "formats": ["pdf", "svg"]},
    "science_single": {"width_mm": 55, "height_mm": 70, "dpi": 600, "min_pt": 5, "max_pt": 7, "formats": ["pdf", "svg"]},
    "ieee_single": {"width_mm": 88.9, "height_mm": 80, "dpi": 600, "min_pt": 8, "max_pt": 10, "formats": ["pdf", "eps"]},
    "generic_single": {"width_mm": 85, "height_mm": 70, "dpi": 300, "min_pt": 7, "max_pt": 9, "formats": ["png", "svg", "pdf"]},
    "generic_double": {"width_mm": 170, "height_mm": 110, "dpi": 300, "min_pt": 7, "max_pt": 9, "formats": ["png", "svg", "pdf"]},
    "slide": {"width_mm": 254, "height_mm": 142.9, "dpi": 150, "min_pt": 12, "max_pt": 18, "formats": ["png", "svg"]},
}


def recommend_chart(data_kind, purpose, n_categories=None, n_rows=None, n_groups=None):
    """Return a ranked recommendation with reasons and explicit anti-patterns.

    data_kind: 'continuous' | 'categorical' | 'timeseries' | 'multivariate' |
               'grouped_continuous' | 'composition' | 'paired'
    purpose:   'distribution' | 'comparison' | 'correlation' | 'trend' | 'composition' | 'association'
    """
    recs = []
    reasons = []
    anti = []
    if purpose == "distribution":
        if data_kind in ("continuous", "grouped_continuous"):
            if n_rows is not None and n_rows > 30:
                recs = ["histogram with KDE overlay", "box plot", "violin plot"]
                reasons = ["histogram/KDE shows shape for n>30", "box/violin compare distributions across groups"]
            else:
                recs = ["strip/jitter plot + mean or median marker", "box plot with overlaid points"]
                reasons = ["n<=30: display individual observations, never bars of mean only"]
                anti = ["bar chart of means hiding individual points for n<10"]
        else:
            recs = ["horizontal bar chart of counts", "ordered dot plot"]
            reasons = ["categorical counts read better horizontally"]
        if data_kind == "grouped_continuous":
            recs = ["grouped strip plot", "box plot with jitter", "raincloud plot"]
            reasons = ["show raw points + summary per group"]
    elif purpose == "comparison":
        if data_kind == "grouped_continuous":
            if n_groups is not None and n_groups >= 6:
                recs = ["dot plot with CI", "box plots in small multiples"]
                reasons = ["many groups: avoid overplotting", "small multiples prevent occlusion"]
            else:
                recs = ["dot plot with CI (recommended)", "box/violin plot with jitter, zero in range"]
                reasons = ["position encoding is most accurate", "show zero or label the truncated axis"]
                anti = ["truncated y-axis that exaggerates differences", "3D bars", "pie charts for group comparison"]
        elif data_kind == "paired":
            recs = ["paired slope plot", "paired before/after dot plot", "Bland-Altman for agreement"]
            reasons = ["show within-subject change", "do not draw independent group bars"]
        else:
            recs = ["bar chart with individual points and error bars", "dot plot with error bars"]
            reasons = ["bars for means are acceptable only with points and error definition"]
        if n_categories is not None and n_categories > 12:
            anti.append("more than 12 categories in one panel: split or facet")
    elif purpose == "correlation":
        recs = ["scatter plot with fitted line and band", "scatter with marginal histograms"]
        reasons = ["scatter shows relationship and outliers", "report r or rho and CI; axes on raw scale, log only if justified"]
        anti = ["connecting scatter points with a line", "dual y-axes to imply correlation"]
    elif purpose == "trend":
        recs = ["line plot with markers and error band", "small multiples by series"]
        reasons = ["line implies ordered time axis", "band must state SD/SEM/CI"]
        anti = ["bar chart over time", "categorical grouping as line without time order"]
    elif purpose == "composition":
        if n_categories is None or n_categories <= 4:
            recs = ["stacked bar chart (100% or absolute)", "dot plot of shares"]
            reasons = ["parts-of-whole with few categories"]
        else:
            recs = ["stacked bar chart in small multiples", "heatmap of shares", "bar chart per category"]
            reasons = ["many categories are unreadable as pie"]
        anti = ["pie chart with >4 categories", "3D pie"]
    elif purpose == "association":
        recs = ["heatmap with annotated values", "mosaic plot", "grouped bar with CIs"]
        reasons = ["two categorical variables; annotate cell counts"]
    else:
        recs = ["inspect actual data types first"]
    if data_kind == "timeseries" and purpose in ("comparison",):
        anti.append("parallel bars instead of a line over time")
    return {"recommended": recs, "reasons": reasons, "avoid": anti,
            "encoding": {
                "position": "meaningful numeric quantitative variables on position axes",
                "color": "categorical group; use Okabe-Ito, check grayscale luminance",
                "shape": "secondary categorical identity (not color alone)",
                "facet": "when >4 series or many categories; share axes when comparable",
                "error_bar": "label SD vs SEM vs 95% CI in caption; n per group reported",
            }}


def theme_rcparams(dpi=300, font_pt=7):
    """matplotlib rcParams for publication-ready figures (call inside try)."""
    return {
        "figure.dpi": dpi, "savefig.dpi": dpi, "font.size": font_pt,
        "axes.labelsize": font_pt, "axes.titlesize": font_pt + 1,
        "xtick.labelsize": font_pt - 1, "ytick.labelsize": font_pt - 1,
        "legend.fontsize": font_pt - 1, "axes.linewidth": 0.6,
        "xtick.major.width": 0.6, "ytick.major.width": 0.6,
        "xtick.major.size": 2.5, "ytick.major.size": 2.5,
        "axes.spines.top": False, "axes.spines.right": False,
        "lines.linewidth": 1.0, "lines.markersize": 3.5,
        "savefig.bbox": "tight", "savefig.pad_inches": 0.02,
        "font.family": "DejaVu Sans", "pdf.fonttype": 42, "ps.fonttype": 42,
        "svg.fonttype": "none", "axes.prop_cycle": __import__("cycler").cycler(color=OKABE_ITO),
    }


def apply_publication_style(dpi=300, font_pt=7):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update(theme_rcparams(dpi=dpi, font_pt=font_pt))
    return plt


def save_figure(fig, path, dpi=300, formats=("png", "svg", "pdf"), transparent=False):
    """Save a matplotlib figure; return list of written paths and failures."""
    written, failed = [], []
    os_path = __import__("os").path
    for ext in formats:
        out = path if path.lower().endswith("." + ext) else path + "." + ext
        try:
            fig.savefig(out, dpi=dpi, bbox_inches="tight", pad_inches=0.02, transparent=transparent)
            written.append(out)
        except Exception as exc:  # noqa: BLE001
            failed.append({"format": ext, "error": str(exc)})
    return written, failed


def error_bar_stats(values, kind="sd"):
    """Return dict with mean, sd, sem, ci95 for a list of floats (stdlib)."""
    clean = [float(v) for v in values if v is not None and not (isinstance(v, float) and math.isnan(v))]
    n = len(clean)
    if n == 0:
        return {"n": 0, "mean": None, "sd": None, "sem": None, "ci95": None, "label": kind}
    mean = sum(clean) / n
    if n > 1:
        sd = math.sqrt(sum((x - mean) ** 2 for x in clean) / (n - 1))
        sem = sd / math.sqrt(n)
        t = 1.96 if n > 30 else {2: 12.706, 3: 4.303, 4: 3.182, 5: 2.776, 6: 2.571, 7: 2.447, 8: 2.365, 9: 2.306,
                                 10: 2.262, 11: 2.228, 12: 2.201, 13: 2.179, 14: 2.160, 15: 2.145, 16: 2.131,
                                 17: 2.120, 18: 2.110, 19: 2.093, 20: 2.086, 21: 2.080, 22: 2.074, 23: 2.069,
                                 24: 2.064, 25: 2.060, 26: 2.056, 27: 2.052, 28: 2.048, 29: 2.045, 30: 2.042}.get(n, 1.96)
        ci95 = t * sem
    else:
        sd = sem = ci95 = None
    return {"n": n, "mean": mean, "sd": sd, "sem": sem, "ci95": ci95, "label": kind}


# ---------------------------------------------------------------------------
# Pure-stdlib SVG fallback (bar chart) so a figure can still be produced when
# matplotlib is unavailable. Not publication-grade typography, but honest and
# inspectable: width/height in mm, axes, labels, colour-blind palette.
# ---------------------------------------------------------------------------
def svg_bar_chart(labels, values, title, ylabel, xlabel, width_mm=170, height_mm=105, palette=None):
    palette = palette or OKABE_ITO
    esc = lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    n = len(values)
    vals = [float(v) if v is not None else 0.0 for v in values]
    vmax = max(vals) if vals else 1.0
    vmin = min(vals + [0.0]) if vals else 0.0
    span = (vmax - vmin) or 1.0
    W, H = 170.0, 105.0
    ml, mr, mt, mb = 18.0, 4.0, 9.0, 16.0
    pw, ph = W - ml - mr, H - mt - mb
    def y(v):
        return mt + ph - (v - vmin) / span * ph
    def x(i):
        bw = pw / max(n, 1)
        return ml + i * bw + bw * 0.15
    bw = pw / max(n, 1) * 0.7
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="%gmm" height="%gmm" viewBox="0 0 %g %g">' % (width_mm, height_mm, W, H),
             '<rect width="100%" height="100%" fill="white"/>',
             '<text x="%g" y="5.5" font-family="DejaVu Sans, Arial, sans-serif" font-size="4.2" font-weight="bold">%s</text>' % (ml, esc(title)),
             '<line x1="%g" y1="%g" x2="%g" y2="%g" stroke="#000" stroke-width="0.25"/>' % (ml, mt, ml, mt + ph),
             '<line x1="%g" y1="%g" x2="%g" y2="%g" stroke="#000" stroke-width="0.25"/>' % (ml, mt + ph, ml + pw, mt + ph)]
    for i, (lab, v) in enumerate(zip(labels, vals)):
        bx = x(i)
        by = y(v)
        parts.append('<rect x="%g" y="%g" width="%g" height="%g" fill="%s" stroke="#000" stroke-width="0.15"/>' % (bx, by, bw, max(mt + ph - by, 0.05), palette[i % len(palette)]))
        parts.append('<text x="%g" y="%g" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-size="3.2">%s</text>' % (bx + bw / 2, mt + ph + 4.5, esc(lab)))
        parts.append('<text x="%g" y="%g" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-size="2.8">%.2f</text>' % (bx + bw / 2, by - 1.2, v))
    parts.append('<text x="%g" y="%g" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-size="3.4">%s</text>' % (ml + pw / 2, mt + ph + 9.5, esc(xlabel)))
    parts.append('<text x="%g" y="%g" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-size="3.4" transform="rotate(-90 %g %g)">%s</text>' % (4.0, mt + ph / 2, 4.0, mt + ph / 2, esc(ylabel)))
    parts.append('<text x="%g" y="%g" font-family="DejaVu Sans, Arial, sans-serif" font-size="2.4" fill="#555">Data values plotted as given; error bars not shown.</text>' % (ml, H - 1.5))
    parts.append('</svg>')
    return "\n".join(parts)


def _demo():
    print("chart recommendation:", json.dumps(recommend_chart("grouped_continuous", "comparison", n_groups=3), ensure_ascii=False))
    print("error stats:", json.dumps(error_bar_stats([1.0, 2.0, 3.0])))
    svg = svg_bar_chart(["A", "B", "C"], [1.0, 2.5, 2.0], "Demo title", "Metric (unit)", "Group")
    print("svg chars:", len(svg), "has viewBox:", "viewBox" in svg)


if __name__ == "__main__":
    import sys
    if "--demo" in sys.argv:
        _demo()
    else:
        print(__doc__)
