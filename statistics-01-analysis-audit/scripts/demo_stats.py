#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""demo_stats.py — SYNTHETIC local demo for the statistics Skill (not a hidden case).

Builds a small toy dataset (3 groups x 10, with a clear group effect and an added
value-scale variable), runs the full analysis chain of the Skill through
stats_calc.py, writes an illustrative result.json, and verifies it against the
toy case.json's output_contract. Used to produce evidence/authoring_evidence.md.

Usage:
    python demo_stats.py --out <dir> [--case examples/example_case.json]
"""
from __future__ import annotations
import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stats_calc as sc  # noqa: E402
import verify_result as vr  # noqa: E402


def _clean(d):
    return d


def synthetic_rows():
    rows = []
    # group A ~ N(5, 1.2), group B ~ N(6.2, 1.3), group C ~ N(8.0, 1.1)
    a = [4.1, 5.2, 5.9, 3.8, 6.4, 4.9, 5.5, 6.1, 4.6, 5.0]
    b = [6.0, 7.1, 5.5, 6.8, 7.6, 5.9, 6.2, 5.2, 6.6, 7.0]
    c = [7.9, 8.4, 9.1, 7.2, 8.8, 8.0, 9.3, 7.5, 8.6, 8.2]
    for i, (g, v) in enumerate([("A", x) for x in a] + [("B", x) for x in b] + [("C", x) for x in c]):
        rows.append({"id": i + 1, "group": g, "score": v, "dose": round(0.5 * v + 0.3 * (i % 3), 3)})
    return rows


def build_result(rows):
    groups = {}
    for r in rows:
        groups.setdefault(r["group"], []).append(r["score"])
    desc = {g: sc.describe(v) for g, v in groups.items()}
    an = sc.anova_oneway(list(groups.values()))
    t_ab = sc.ttest_two(groups["A"], groups["B"])
    norm = {g: sc.normality(v) for g, v in groups.items()}
    var_ab = sc.levene_bf(groups["A"], groups["B"])
    pear = sc.pearson([r["dose"] for r in rows], [r["score"] for r in rows])
    spear = sc.spearman([r["dose"] for r in rows], [r["score"] for r in rows])
    reg = sc.ols([[r["dose"]] for r in rows], [r["score"] for r in rows], names=["dose"])
    out_groups = sc.outliers_iqr(groups["A"])
    # categorical: count high-score (>=7) by group
    cat = [[sum(1 for v in groups[g] if v >= 7), sum(1 for v in groups[g] if v < 7)]
           for g in sorted(groups)]
    chi = sc.chi_square(cat)
    post = an["posthoc_welch_holm"]
    gnames = sorted(groups)
    ph = [{"pair": "%s_vs_%s" % (gnames[x["pair"][0]], gnames[x["pair"][1]]),
           "t": x["t"], "p": x["p_value"], "p_holm": x["p_holm"], "cohen_d": x["cohen_d"]}
          for x in post]
    return {
        "case_id": "TOY-STATS-001",
        "status": "ok",
        "descriptives": desc,
        "assumptions": {"normality": norm, "variance_homogeneity_A_B": var_ab},
        "inference": {"anova_oneway": {k: an[k] for k in ("test", "k", "N", "df1", "df2", "F", "p_value",
                                                          "eta_squared", "omega_squared")},
                      "posthoc_welch_holm": ph,
                      "welch_t_A_vs_B": t_ab},
        "relationships": {"pearson_dose_score": pear, "spearman_dose_score": spear, "ols": reg},
        "categorical": {"high_score_by_group": {"table": cat, "chi_square": chi}},
        "outlier_checks": {"group_A_iqr": out_groups},
        "sources": ["synthetic_demo_rows (30 rows, generated in scripts/demo_stats.py)"],
        "uncertainty": {"note": "synthetic toy data; p-values are not evidence about any real system"},
        "change_records": [{"step": "demo", "action": "generated synthetic rows; no imputation, no deletion"}],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=".")
    ap.add_argument("--case", default=None, help="toy case.json with output_contract (optional)")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    rows = synthetic_rows()
    result = build_result(rows)
    with open(os.path.join(args.out, "result.json"), "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2, allow_nan=False)
    with open(os.path.join(args.out, "data_rows.json"), "w", encoding="utf-8") as fh:
        json.dump(rows, fh, ensure_ascii=False, indent=1)
    case_path = args.case
    if case_path is None:
        case_path = os.path.join(args.out, "_auto_case.json")
        toy_case = {"case_id": "TOY-STATS-001", "task": "Synthetic demo",
                    "output_contract": {k: "required" for k in result.keys() if k != "case_id"}}
        with open(case_path, "w", encoding="utf-8") as fh:
            json.dump(toy_case, fh, ensure_ascii=False, indent=1)
    rep = vr.verify(case_path, os.path.join(args.out, "result.json"), args.out)
    print("demo cases: 30 rows, 3 groups")
    print("ANOVA F=%.3f p=%.4g eta2=%.3f" % (result["inference"]["anova_oneway"]["F"],
                                              result["inference"]["anova_oneway"]["p_value"],
                                              result["inference"]["anova_oneway"]["eta_squared"]))
    print("Welch A vs B: t=%.3f p=%.4g d=%.3f" % (result["inference"]["welch_t_A_vs_B"]["t"],
                                                  result["inference"]["welch_t_A_vs_B"]["p_value"],
                                                  result["inference"]["welch_t_A_vs_B"]["cohen_d"]))
    print("PASS" if rep["verdict"].startswith("PASS") else "VERDICT: %s" % rep["verdict"],
          "missing_contract_fields=%s" % rep.get("missing_contract_fields"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
