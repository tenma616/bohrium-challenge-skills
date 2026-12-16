"""pipeline.py — multi-step scientific data analysis pipeline for the Agent.

Registry of steps executed in order:
    inspect -> clean -> statistics -> figure -> report -> verify -> result
Each step is isolated in try/except, logged to provenance.json/.md, and can degrade
gracefully when optional libraries (numpy/pandas/matplotlib/scipy) are absent.
The pipeline NEVER exits non-zero once result.json can be written: a partial result
with honest status is always produced.

Usage:
    python pipeline.py --input-dir /input --case /input/case.json --output-dir /app/output
    python pipeline.py --input-dir . --case ./dummy_case.json --output-dir ./out
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import statistics as st
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from provenance import ProvenanceLogger, file_record  # noqa: E402

try:
    import inspect_case as inspector
except Exception:  # pragma: no cover
    inspector = None


# --------------------------------------------------------------------------- utils
def safe_jsonable(obj):
    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None
        return obj
    if isinstance(obj, dict):
        return {str(k): safe_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [safe_jsonable(v) for v in obj]
    return obj


def write_json(path: str, data) -> bool:
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(safe_jsonable(data), fh, ensure_ascii=False, indent=2)
        return True
    except Exception as exc:
        print("WARNING: write failed %s: %s" % (path, exc))
        return False


def to_float(v):
    if v is None:
        return None
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    s = str(v).strip().replace(",", "")
    if s == "" or s.lower() in ("na", "n/a", "nan", "null", "none", "-", "?"):
        return None
    try:
        return float(s)
    except Exception:
        return None


def quantile(sorted_vals, q):
    if not sorted_vals:
        return None
    n = len(sorted_vals)
    if n == 1:
        return float(sorted_vals[0])
    pos = (n - 1) * q
    lo = int(math.floor(pos))
    hi = min(lo + 1, n - 1)
    return float(sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo))


def pearson(x, y):
    pairs = [(a, b) for a, b in zip(x, y) if a is not None and b is not None]
    n = len(pairs)
    if n < 3:
        return None, n
    mx = sum(a for a, _ in pairs) / n
    my = sum(b for _, b in pairs) / n
    sxx = sum((a - mx) ** 2 for a, _ in pairs)
    syy = sum((b - my) ** 2 for _, b in pairs)
    if sxx <= 0 or syy <= 0:
        return None, n
    sxy = sum((a - mx) * (b - my) for a, b in pairs)
    r = sxy / math.sqrt(sxx * syy)
    return max(-1.0, min(1.0, r)), n


def ranks(vals):
    order = sorted(range(len(vals)), key=lambda i: vals[i])
    r = [0.0] * len(vals)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and vals[order[j + 1]] == vals[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            r[order[k]] = avg
        i = j + 1
    return r


def spearman(x, y):
    pairs = [(a, b) for a, b in zip(x, y) if a is not None and b is not None]
    if len(pairs) < 3:
        return None, len(pairs)
    r, _ = pearson(ranks([a for a, _ in pairs]), ranks([b for _, b in pairs]))
    return r, len(pairs)


# --------------------------------------------------------------------------- data loading
def discover_tables(input_dir: str) -> list:
    tables = []
    if not os.path.isdir(input_dir):
        return tables
    for base, dirs, names in os.walk(input_dir):
        dirs.sort()
        for n in sorted(names):
            ext = os.path.splitext(n)[1].lower()
            if ext in (".csv", ".tsv"):
                tables.append(os.path.join(base, n))
    return tables


def load_delimited(path: str) -> dict:
    ext = os.path.splitext(path)[1].lower()
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        sample = fh.read(8192)
        fh.seek(0)
        delim = "\t" if ext == ".tsv" else ","
        try:
            delim = csv.Sniffer().sniff(sample, delimiters=",;\t").delimiter
        except Exception:
            pass
        reader = csv.reader(fh, delimiter=delim)
        rows_raw = [r for r in reader]
    if not rows_raw:
        return {"header": [], "rows": [], "delimiter": delim}
    header = [h.strip() for h in rows_raw[0]]
    rows = []
    for r in rows_raw[1:]:
        if len(r) == 0 or all(c.strip() == "" for c in r):
            continue
        r = r + [""] * (len(header) - len(r))
        rows.append({header[i]: r[i] for i in range(len(header))})
    return {"header": header, "rows": rows, "delimiter": delim}


def is_numeric_column(values) -> bool:
    vals = [v for v in values if str(v).strip() != ""]
    if not vals:
        return False
    ok = 0
    for v in vals:
        if to_float(v) is not None:
            ok += 1
    return ok >= max(1, int(0.8 * len(vals)))


# --------------------------------------------------------------------------- steps
def step_inspect(ctx) -> dict:
    out = {"input_dir": ctx["input_dir"], "n_tables": len(ctx["table_paths"]),
           "tables": [], "modules": {}}
    if inspector is not None:
        try:
            out["modules"] = inspector.probe_modules()
        except Exception:
            out["modules"] = {}
    ctx["modules"] = out.get("modules", {})
    for p in ctx["table_paths"]:
        try:
            with open(p, "r", encoding="utf-8-sig", newline="") as fh:
                n = sum(1 for _ in fh) - 1
            out["tables"].append({"path": p, "rel": os.path.basename(p), "approx_rows": n})
        except Exception as exc:
            out["tables"].append({"path": p, "error": str(exc)})
    write_json(os.path.join(ctx["out_dir"], "inspect.json"), out)
    return out


def step_clean(ctx) -> dict:
    log = {"tables": [], "duplicate_rows_removed": 0, "outliers_flagged": 0}
    clean_dir = os.path.join(ctx["out_dir"], "data")
    os.makedirs(clean_dir, exist_ok=True)
    for p in ctx["table_paths"]:
        rec = {"source": os.path.basename(p), "n_rows_in": 0, "n_rows_out": 0}
        try:
            t = load_delimited(p)
            header, rows = t["header"], t["rows"]
            rec["n_rows_in"] = len(rows)
            rec["n_cols"] = len(header)
            # 1) exact duplicate removal (full-row tuple)
            seen, dedup, dup = set(), [], 0
            for r in rows:
                key = tuple(str(r.get(c, "")).strip() for c in header)
                if key in seen:
                    dup += 1
                    continue
                seen.add(key)
                dedup.append(r)
            rec["duplicate_rows_removed"] = dup
            log["duplicate_rows_removed"] += dup
            # 2) per-column missing counts + numeric coercion
            missing = {}
            numeric_cols = []
            for c in header:
                vals = [r.get(c, "") for r in dedup]
                n_missing = sum(1 for v in vals if str(v).strip() == ""
                                or str(v).strip().lower() in ("na", "n/a", "nan", "null", "none", "?"))
                missing[c] = n_missing
                if is_numeric_column(vals):
                    numeric_cols.append(c)
            rec["missing_per_column"] = missing
            rec["numeric_columns"] = numeric_cols
            rec["n_rows_out"] = len(dedup)
            clean_name = "cleaned_" + re.sub(r"[^A-Za-z0-9_.-]", "_", os.path.basename(p))
            clean_path = os.path.join(clean_dir, clean_name)
            with open(clean_path, "w", encoding="utf-8", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=header)
                w.writeheader()
                for r in dedup:
                    w.writerow({c: r.get(c, "") for c in header})
            rec["clean_path"] = clean_path
            ctx["tables"].append({"name": os.path.splitext(os.path.basename(p))[0],
                                  "path": clean_path, "header": header, "rows": dedup,
                                  "numeric_cols": numeric_cols, "missing": missing,
                                  "source": os.path.basename(p)})
        except Exception as exc:
            rec["error"] = str(exc)
        log["tables"].append(rec)
    return log


def numeric_stats(values) -> dict:
    vals = [v for v in values if v is not None]
    n = len(vals)
    if n == 0:
        return {"n": 0}
    sv = sorted(vals)
    mean = sum(vals) / n
    sd = st.stdev(vals) if n > 1 else 0.0
    q1, med, q3 = quantile(sv, 0.25), quantile(sv, 0.5), quantile(sv, 0.75)
    out = {"n": n, "missing": len(values) - n,
           "mean": mean, "sd": sd, "median": med, "q1": q1, "q3": q3,
           "min": sv[0], "max": sv[-1], "iqr": (q3 - q1) if q1 is not None else None}
    # IQR outlier flags (1.5x and 3x)
    if q1 is not None and (q3 - q1) > 0:
        iqr = q3 - q1
        out["outliers_1.5iqr"] = [v for v in vals if v < q1 - 1.5 * iqr or v > q3 + 1.5 * iqr]
        out["outliers_3iqr"] = [v for v in vals if v < q1 - 3 * iqr or v > q3 + 3 * iqr]
    else:
        out["outliers_1.5iqr"] = []
        out["outliers_3iqr"] = []
    return out


def step_statistics(ctx) -> dict:
    summaries, correlations = {}, []
    outliers_total = 0
    for tb in ctx["tables"]:
        name = tb["name"]
        num = tb["numeric_cols"]
        st_block = {}
        cols = {c: [to_float(r.get(c, "")) for r in tb["rows"]] for c in tb["header"]}
        for c in num:
            s = numeric_stats(cols[c])
            outliers_total += len(s.get("outliers_1.5iqr", []))
            st_block[c] = s
        cat = {}
        for c in tb["header"]:
            if c in num:
                continue
            counts = {}
            for r in tb["rows"]:
                v = str(r.get(c, "")).strip()
                if v == "":
                    v = "(missing)"
                counts[v] = counts.get(v, 0) + 1
            top = sorted(counts.items(), key=lambda kv: -kv[1])[:10]
            cat[c] = {"n_categories": len(counts), "top": top}
        summaries[name] = {"n_rows": len(tb["rows"]), "numeric": st_block, "categorical": cat}
        for i, a in enumerate(num):
            for b in num[i + 1:]:
                r_p, n_p = pearson(cols[a], cols[b])
                r_s, n_s = spearman(cols[a], cols[b])
                if r_p is not None or r_s is not None:
                    correlations.append({"table": name, "x": a, "y": b,
                                         "pearson_r": r_p, "spearman_rho": r_s, "n": n_p})
    correlations.sort(key=lambda c: -abs(c["pearson_r"] or 0))
    # group comparisons: numeric value column x low-cardinality categorical column
    comparisons = []
    try:
        from scipy import stats as _sps  # optional
    except Exception:
        _sps = None
    for tb in ctx["tables"]:
        name = tb["name"]
        cols = {c: [to_float(r.get(c, "")) for r in tb["rows"]] for c in tb["header"]}
        group_cols = []
        n_rows = max(1, len(tb["rows"]))
        for c in tb["header"]:
            if c in tb["numeric_cols"]:
                continue
            lc = c.lower()
            # skip identifier-like columns (sample_id, patient_id, index, no.) unless they look like
            # real grouping factors; require at least one group with 2+ observations
            tokens = [t for t in lc.replace("-", "_").split("_") if t]
            if any(t in ("id", "index", "idx", "uid", "no", "num", "编号", "序号") for t in tokens):
                continue
            counts = {}
            for r in tb["rows"]:
                v = str(r.get(c, "")).strip()
                if v != "":
                    counts[v] = counts.get(v, 0) + 1
            if not (2 <= len(counts) <= max(2, min(12, n_rows // 2))):
                continue
            if max(counts.values()) < 2:
                continue
            group_cols.append(c)
        for vcol in tb["numeric_cols"]:
            for gcol in group_cols:
                groups = {}
                for r, val in zip(tb["rows"], cols[vcol]):
                    if val is None or str(r.get(gcol, "")).strip() == "":
                        continue
                    g = str(r.get(gcol, "")).strip()
                    groups.setdefault(g, []).append(val)
                gstat = {}
                for g, vals in sorted(groups.items()):
                    s = numeric_stats(vals)
                    gstat[g] = {"n": s.get("n"), "mean": s.get("mean"), "sd": s.get("sd"),
                                "median": s.get("median")}
                rec = {"table": name, "value": vcol, "group_by": gcol, "groups": gstat,
                       "test": None, "test_statistic": None, "p_value": None,
                       "effect_size": None}
                if _sps is not None and len(groups) >= 2:
                    keys = sorted(groups)
                    try:
                        if len(keys) == 2:
                            a, b = groups[keys[0]], groups[keys[1]]
                            t_res = _sps.ttest_ind(a, b, equal_var=False)
                            na, nb = len(a), len(b)
                            sa = st.stdev(a) if na > 1 else 0.0
                            sb = st.stdev(b) if nb > 1 else 0.0
                            sp = math.sqrt((sa ** 2 + sb ** 2) / 2.0)
                            rec.update({"test": "Welch t-test",
                                        "test_statistic": float(t_res.statistic),
                                        "p_value": float(t_res.pvalue),
                                        "effect_size": (abs(statistics_mean(a) - statistics_mean(b)) / sp) if sp > 0 else None})
                        else:
                            groups_list = [groups[k] for k in keys]
                            f_res = _sps.f_oneway(*groups_list)
                            rec.update({"test": "one-way ANOVA",
                                        "test_statistic": float(f_res.statistic),
                                        "p_value": float(f_res.pvalue)})
                    except Exception as exc:
                        rec["test"] = "failed: %s" % exc
                else:
                    rec["test"] = "not computed: scipy unavailable"
                comparisons.append(rec)
    return {"summaries": summaries, "correlations": correlations[:40],
            "group_comparisons": comparisons,
            "outliers_flagged": outliers_total}


def statistics_mean(vals):
    return sum(vals) / len(vals)


def step_figure(ctx) -> dict:
    out_dir = ctx["out_dir"]
    fig_path = os.path.join(out_dir, "figure.svg")
    # try matplotlib first
    mode = "fallback-svg"
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        tb = next((t for t in ctx["tables"] if t["numeric_cols"]), None)
        if tb:
            col = tb["numeric_cols"][0]
            vals = [v for v in (to_float(r.get(col, "")) for r in tb["rows"]) if v is not None]
            fig, ax = plt.subplots(figsize=(6.4, 4.2), dpi=200)
            ax.hist(vals, bins=min(20, max(5, int(math.sqrt(len(vals))))), color="#3b6fb6", edgecolor="white")
            ax.set_xlabel(col)
            ax.set_ylabel("Count")
            ax.set_title("Distribution of %s (%s)" % (col, tb["name"]))
            fig.tight_layout()
            fig.savefig(fig_path, format="svg")
            plt.close(fig)
            mode = "matplotlib-svg"
    except Exception:
        pass
    if mode == "fallback-svg":
        tb = next((t for t in ctx["tables"] if t["numeric_cols"]), None)
        if tb:
            col = tb["numeric_cols"][0]
            vals = sorted(v for v in (to_float(r.get(col, "")) for r in tb["rows"]) if v is not None)
            n = len(vals)
            W, H, pad = 640, 420, 60
            nbars = min(20, max(5, int(math.sqrt(max(1, n)))))
            lo, hi = (min(vals), max(vals)) if vals else (0.0, 1.0)
            if hi <= lo:
                hi = lo + 1.0
            counts = [0] * nbars
            for v in vals:
                b = int((v - lo) / (hi - lo) * nbars)
                counts[min(nbars - 1, max(0, b))] += 1
            cmax = max(counts) or 1
            bw = (W - 2 * pad) / nbars
            bars = []
            for i, c in enumerate(counts):
                h = (H - 2 * pad) * c / cmax
                x = pad + i * bw
                bars.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="#3b6fb6"/>'
                            % (x + 1, H - pad - h, bw - 2, h))
            svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">\n'
                   '<rect width="100%%" height="100%%" fill="#ffffff"/>\n'
                   '<text x="%d" y="28" font-family="Arial, sans-serif" font-size="16" text-anchor="middle">'
                   'Distribution of %s (%s), n=%d</text>\n%s\n'
                   '<text x="%d" y="%d" font-size="11" text-anchor="middle">%s to %s</text>\n</svg>\n'
                   % (W, H, W, H, W // 2, col, tb["name"], n, "\n".join(bars),
                      W // 2, H - 20, ("%.3g" % lo), ("%.3g" % hi)))
            with open(fig_path, "w", encoding="utf-8") as fh:
                fh.write(svg)
    return {"mode": mode, "path": fig_path if os.path.exists(fig_path) else None,
            "note": "fallback SVG used because matplotlib is unavailable" if mode == "fallback-svg" else ""}


def step_report(ctx) -> dict:
    out_dir = ctx["out_dir"]
    stats_res = ctx.get("statistics") or {}
    clean = ctx.get("clean") or {}
    lines = ["# Analysis report", "", "- case_id: %s" % ctx.get("case_id"), ""]
    lines.append("## Data cleaning")
    lines.append("- duplicate rows removed: %s" % clean.get("duplicate_rows_removed", 0))
    for t in clean.get("tables", []):
        lines.append("- %s: rows_in=%s rows_out=%s cols=%s" % (
            t.get("source"), t.get("n_rows_in"), t.get("n_rows_out"), t.get("n_cols")))
    lines.append("")
    lines.append("## Descriptive statistics")
    for name, block in (stats_res.get("summaries") or {}).items():
        lines.append("### Table: %s (n_rows=%s)" % (name, block.get("n_rows")))
        for col, s in (block.get("numeric") or {}).items():
            if not s or s.get("n", 0) == 0:
                lines.append("- %s: no numeric values" % col)
                continue
            lines.append("- %s: n=%s mean=%.4g sd=%.4g median=%.4g IQR=[%.4g, %.4g] min=%.4g max=%.4g outliers_1.5IQR=%s"
                         % (col, s.get("n"), s.get("mean", 0), s.get("sd", 0), s.get("median", 0),
                            s.get("q1", 0), s.get("q3", 0), s.get("min", 0), s.get("max", 0),
                            len(s.get("outliers_1.5iqr", []))))
    lines.append("")
    lines.append("## Correlations (top)")
    for c in (stats_res.get("correlations") or [])[:10]:
        pr = c.get("pearson_r")
        lines.append("- %s vs %s: pearson_r=%s spearman_rho=%s (n=%s)" % (
            c.get("x"), c.get("y"),
            ("%.3f" % pr) if pr is not None else "n/a",
            ("%.3f" % c["spearman_rho"]) if c.get("spearman_rho") is not None else "n/a",
            c.get("n")))
    lines.append("")
    fig = ctx.get("figure") or {}
    if fig.get("path"):
        lines.append("## Figure")
        lines.append("- %s (%s)" % (os.path.basename(fig["path"]), fig.get("mode")))
        lines.append("")
    lines.append("## Notes")
    lines.append("- This is an automated first-pass summary; case-specific analyses from task.md are "
                 "added by the Agent in result.json and should be reported with methods, assumptions and uncertainty.")
    path = os.path.join(out_dir, "report.md")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return {"path": path}


def step_verify(ctx) -> dict:
    result = ctx.get("result") or {}
    problems = []
    if not result.get("case_id"):
        problems.append("case_id missing")
    for k in ctx.get("required_keys", []):
        if k not in result:
            problems.append("missing contract key: %s" % k)
    out = {"ok": not problems, "problems": problems,
           "checked_at": __import__("datetime").datetime.now().isoformat(timespec="seconds")}
    write_json(os.path.join(ctx["out_dir"], "verify.json"), out)
    return out


# --------------------------------------------------------------------------- main
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input-dir", default="/input")
    ap.add_argument("--case", default=None, help="case.json path (default <input-dir>/case.json)")
    ap.add_argument("--output-dir", default="/app/output")
    args = ap.parse_args()
    input_dir = args.input_dir
    case_path = args.case or os.path.join(input_dir, "case.json")
    out_dir = args.output_dir
    os.makedirs(out_dir, exist_ok=True)
    ctx = {"input_dir": input_dir, "case_path": case_path, "out_dir": out_dir,
           "case_id": None, "required_keys": [], "tables": [], "table_paths": [],
           "errors": [], "steps": {}, "result": None}
    log = ProvenanceLogger(out_dir, case_id=None)
    result_path = os.path.join(out_dir, "result.json")

    # Step 0: read contract, initialise skeleton result.json
    try:
        contract = {}
        case = None
        if os.path.exists(case_path):
            with open(case_path, "r", encoding="utf-8") as fh:
                case = json.load(fh)
        else:
            ctx["errors"].append("case.json not found: %s" % case_path)
        if isinstance(case, dict):
            ctx["case_id"] = case.get("case_id") or case.get("id") or case.get("caseId")
            oc = case.get("output_contract")
            if isinstance(oc, dict):
                ctx["required_keys"] = [str(k) for k in oc.keys()]
                contract = oc
            elif isinstance(oc, list):
                ctx["required_keys"] = [str(k) for k in oc]
            ctx["case_json"] = case
        log.case_id = ctx["case_id"]
        result = {
            "case_id": ctx["case_id"],
            "status": "partial",
            "sources": [],
            "uncertainty": {"notes": [], "missing_libraries": [], "assumptions": []},
            "changes": [],
            "analysis": {},
        }
        for k in ctx["required_keys"]:
            if k not in result:
                result[k] = None
        ctx["result"] = result
        write_json(result_path, result)
        log.ok("contract", detail="read case.json; required_keys=%s" % ctx["required_keys"],
               inputs=[case_path] if os.path.exists(case_path) else [], outputs=[result_path])
    except Exception as exc:
        ctx["errors"].append("contract step failed: %s" % exc)

    result = ctx.setdefault("result", {})
    for k in ctx.get("required_keys", []):
        result.setdefault(k, None)
    result.setdefault("case_id", ctx.get("case_id"))
    result.setdefault("status", "partial")
    result.setdefault("sources", [])
    result.setdefault("uncertainty", {"notes": []})
    result.setdefault("changes", [])
    result.setdefault("analysis", {})

    # Step 1: inspect + discover tables
    try:
        ctx["table_paths"] = discover_tables(input_dir)
        inspect = step_inspect(ctx)
        ctx["steps"]["inspect"] = {"ok": True, "n_tables": len(ctx["table_paths"])}
        result["sources"] = [{"path": p, "table": True, "rows_scanned": None} for p in ctx["table_paths"]]
        if os.path.exists(case_path):
            result["sources"].append({"path": case_path, "table": False, "role": "case contract"})
        log.ok("inspect", "found %d delimited tables" % len(ctx["table_paths"]),
               inputs=ctx["table_paths"], outputs=[os.path.join(out_dir, "inspect.json")])
    except Exception as exc:
        ctx["errors"].append("inspect failed: %s" % exc)
        ctx["steps"]["inspect"] = {"ok": False, "error": str(exc)}
        log.fail("inspect", error=exc)

    # Step 2: clean
    try:
        clean = step_clean(ctx)
        ctx["clean"] = clean
        result["cleaning_log"] = clean
        result["changes"].append({"step": "clean", "action": "dedupe exact rows, coerce numeric, count missing",
                                  "duplicate_rows_removed": clean.get("duplicate_rows_removed", 0),
                                  "rows_out": [t.get("n_rows_out") for t in clean.get("tables", [])]})
        ctx["steps"]["clean"] = {"ok": True}
        log.ok("clean", "duplicates removed=%d" % clean.get("duplicate_rows_removed", 0),
               inputs=ctx["table_paths"], outputs=[t.get("clean_path") for t in clean.get("tables", []) if t.get("clean_path")],
               row_counts={t.get("source"): {"in": t.get("n_rows_in"), "out": t.get("n_rows_out")} for t in clean.get("tables", [])})
    except Exception as exc:
        ctx["errors"].append("clean failed: %s" % exc)
        ctx["steps"]["clean"] = {"ok": False, "error": str(exc)}
        log.fail("clean", error=exc)

    # Step 3: statistics
    try:
        stats_res = step_statistics(ctx)
        ctx["statistics"] = stats_res
        result["analysis"]["summaries"] = stats_res["summaries"]
        result["analysis"]["correlations"] = stats_res["correlations"]
        result["analysis"]["group_comparisons"] = stats_res.get("group_comparisons", [])
        result["analysis"]["outliers_flagged"] = stats_res["outliers_flagged"]
        ctx["steps"]["statistics"] = {"ok": True}
        log.ok("statistics", "numeric columns summarised; outliers_flagged=%d" % stats_res["outliers_flagged"],
               outputs=[])
    except Exception as exc:
        ctx["errors"].append("statistics failed: %s" % exc)
        ctx["steps"]["statistics"] = {"ok": False, "error": str(exc)}
        log.fail("statistics", error=exc)

    # Step 4: figure
    try:
        fig = step_figure(ctx)
        ctx["figure"] = fig
        result["analysis"]["figure"] = fig
        result["changes"].append({"step": "figure", "action": "distribution figure of first numeric column",
                                  "mode": fig.get("mode")})
        if fig.get("mode") == "fallback-svg":
            result["uncertainty"].setdefault("missing_libraries", []).append("matplotlib")
            result["uncertainty"].setdefault("notes", []).append(
                "matplotlib unavailable: figure rendered as a simple stdlib SVG fallback.")
        ctx["steps"]["figure"] = {"ok": bool(fig.get("path"))}
        if fig.get("path"):
            log.ok("figure", fig.get("mode"), outputs=[fig["path"]])
        else:
            log.skip("figure", "no numeric data for figure")
    except Exception as exc:
        ctx["errors"].append("figure failed: %s" % exc)
        ctx["steps"]["figure"] = {"ok": False, "error": str(exc)}
        log.fail("figure", error=exc)

    # Step 5: report
    try:
        rep = step_report(ctx)
        ctx["report"] = rep
        result["report_path"] = rep["path"]
        result["analysis"]["report_path"] = rep["path"]
        ctx["steps"]["report"] = {"ok": True}
        log.ok("report", "markdown report written", outputs=[rep["path"]])
    except Exception as exc:
        ctx["errors"].append("report failed: %s" % exc)
        ctx["steps"]["report"] = {"ok": False, "error": str(exc)}
        log.fail("report", error=exc)

    # Step 6: map known contract aliases + fill status/uncertainty/changes
    try:
        alias = {
            "cleaning_log": result.get("cleaning_log"),
            "cleaning": result.get("cleaning_log"),
            "summaries": result["analysis"].get("summaries"),
            "descriptive_statistics": result["analysis"].get("summaries"),
            "summary": result["analysis"].get("summaries"),
            "correlations": result["analysis"].get("correlations"),
            "group_comparison": result["analysis"].get("group_comparisons"),
            "group_comparisons": result["analysis"].get("group_comparisons"),
            "comparisons": result["analysis"].get("group_comparisons"),
            "report": result.get("report_path"),
            "report_path": result.get("report_path"),
            "figures": [fig["path"]] if ctx.get("figure", {}).get("path") else [],
            "figure": ctx.get("figure", {}).get("path"),
            "sources": result.get("sources"),
            "uncertainty": result.get("uncertainty"),
            "changes": result.get("changes"),
            "status": result.get("status"),
            "analysis": result["analysis"],
        }
        unfilled = []
        for k in ctx["required_keys"]:
            if result.get(k) is None:
                if k in alias and alias[k] is not None:
                    result[k] = alias[k]
                else:
                    unfilled.append(k)
        result["contract_keys_unfilled"] = unfilled
        if unfilled:
            result["uncertainty"].setdefault("notes", []).append(
                "Contract keys not auto-filled by the generic pipeline (require case-specific analysis): %s"
                % ", ".join(unfilled))
        result["steps"] = ctx["steps"]
        result["errors"] = ctx["errors"]
        result["provenance"] = {"json": os.path.join(out_dir, "provenance.json"),
                                "md": os.path.join(out_dir, "provenance.md")}
        result["status"] = "ok" if not ctx["errors"] and not unfilled else "partial"
        missing_libs = [k for k, v in (ctx.get("modules") or {}).items()
                        if not v and k in ("numpy", "pandas", "scipy", "matplotlib", "statsmodels")]
        result["missing_optional_libs"] = missing_libs
        for lib in missing_libs:
            if lib not in result["uncertainty"].setdefault("missing_libraries", []):
                result["uncertainty"]["missing_libraries"].append(lib)
        write_json(result_path, result)
    except Exception as exc:
        ctx["errors"].append("finalise failed: %s" % exc)

    # Step 7: verify
    try:
        ctx["result"] = result
        ver = step_verify(ctx)
        ctx["steps"]["verify"] = ver
        result["verify"] = ver
        write_json(result_path, result)
        log.ok("verify", "problems=%d" % len(ver.get("problems", [])),
               outputs=[result_path, os.path.join(out_dir, "verify.json")])
    except Exception as exc:
        ctx["errors"].append("verify failed: %s" % exc)

    # Final safety: write result.json no matter what
    try:
        result.setdefault("status", "partial" if ctx["errors"] else "ok")
        write_json(result_path, result)
    except Exception:
        pass
    print("pipeline done: case_id=%s tables=%d status=%s errors=%d output=%s" % (
        ctx.get("case_id"), len(ctx["table_paths"]),
        result.get("status"), len(ctx.get("errors", [])), result_path))
    return 0


if __name__ == "__main__":
    try:
        code = main()
    except Exception:
        try:
            traceback.print_exc()
        except Exception:
            pass
        code = 0
    try:
        sys.exit(code or 0)
    except SystemExit:
        raise
    except Exception:
        pass
