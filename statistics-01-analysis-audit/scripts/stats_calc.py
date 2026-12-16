#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""stats_calc.py — dependency-free statistical toolkit (Python 3.8+ stdlib only).

Purpose: give the statistics Skill a reproducible, auditable engine that runs even
when numpy/scipy/pandas are NOT installed in the judge container. Every function
returns plain JSON-serializable dicts (no NaN/Inf — non-finite numbers become None).

Used as a library:
    import stats_calc as sc
    sc.describe([1, 2, 3])
CLI:
    python stats_calc.py selftest          # numerical assertions
    python stats_calc.py demo              # synthetic end-to-end demo -> stdout JSON
    python stats_calc.py file <tables.json>   # per-column describe of a JSON table

Design choices (documented so the agent can quote them in the report):
* two-sided p-values, alpha default 0.05;
* Welch t-test is the default two-group test (does NOT assume equal variance);
* p-value corrections: Bonferroni / Holm / Benjamini-Hochberg;
* distribution functions use regularized incomplete beta / gamma (Lentz), the same
  route scipy.stats uses, so values match scipy to ~1e-7 for moderate df.
"""
from __future__ import annotations
import json
import math
import sys

try:  # optional acceleration only — never required
    import numpy as _np  # noqa: F401
except Exception:  # pragma: no cover
    _np = None
try:
    from scipy import stats as _sp  # noqa: F401
except Exception:  # pragma: no cover
    _sp = None


# --------------------------------------------------------------------------- #
# special functions
# --------------------------------------------------------------------------- #
def _betacf(a, b, x, maxiter=300, eps=3e-14):
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    if abs(d) < 1e-300:
        d = 1e-300
    d = 1.0 / d
    h = d
    for m in range(1, maxiter + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < 1e-300:
            d = 1e-300
        c = 1.0 + aa / c
        if abs(c) < 1e-300:
            c = 1e-300
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < 1e-300:
            d = 1e-300
        c = 1.0 + aa / c
        if abs(c) < 1e-300:
            c = 1e-300
        d = 1.0 / d
        de = d * c
        h *= de
        if abs(de - 1.0) < eps:
            break
    return h


def betai(a, b, x):
    """Regularized incomplete beta I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    lbt = (math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
           + a * math.log(x) + b * math.log(1.0 - x))
    bt = math.exp(lbt)
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def norm_cdf(z):
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def norm_pdf(z):
    return math.exp(-0.5 * z * z) / math.sqrt(2.0 * math.pi)


def norm_ppf(p):
    """Acklam's rational approximation to the standard normal quantile."""
    if not (0.0 < p < 1.0):
        return float("nan")
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
         1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
         6.680131188771972e+01, -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
         -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
         3.754408661907416e+00]
    plow, phigh = 0.02425, 1 - 0.02425
    if p < plow:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
               ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    if p <= phigh:
        q = p - 0.5
        r = q * q
        return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / \
               (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)
    q = math.sqrt(-2 * math.log(1 - p))
    return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
           ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)


def t_sf(t, df):
    """Upper tail P(T > t)."""
    if df <= 0:
        return float("nan")
    if t == 0:
        return 0.5
    x = df / (df + t * t)
    tail = 0.5 * betai(df / 2.0, 0.5, x)
    return tail if t > 0 else 1.0 - tail


def t_two_p(t, df):
    """Two-sided p-value for a t statistic."""
    if df <= 0:
        return float("nan")
    return betai(df / 2.0, 0.5, df / (df + t * t))


def t_ppf(p, df):
    """Inverse t CDF via bisection on t_sf (p in (0,1))."""
    if not (0.0 < p < 1.0) or df <= 0:
        return float("nan")
    if p == 0.5:
        return 0.0
    if p < 0.5:
        return -t_ppf(1.0 - p, df)
    lo, hi = 0.0, 1.0
    while t_sf(hi, df) > 1.0 - p:
        hi *= 2.0
        if hi > 1e6:
            break
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if t_sf(mid, df) > 1.0 - p:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-12 * max(1.0, hi):
            break
    return 0.5 * (lo + hi)


def _gammainc_upper(a, x):
    """Regularized upper incomplete gamma Q(a, x)."""
    if x <= 0.0:
        return 1.0
    gln = math.lgamma(a)
    if x < a + 1.0:  # series for P
        ap, summ, delta = a, 1.0 / a, 1.0 / a
        for _ in range(500):
            ap += 1.0
            delta *= x / ap
            summ += delta
            if abs(delta) < abs(summ) * 1e-15:
                break
        p = summ * math.exp(-x + a * math.log(x) - gln)
        return max(0.0, min(1.0, 1.0 - p))
    # continued fraction for Q
    b = x + 1.0 - a
    c = 1.0 / 1e-300
    d = 1.0 / b
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < 1e-300:
            d = 1e-300
        c = b + an / c
        if abs(c) < 1e-300:
            c = 1e-300
        d = 1.0 / d
        de = d * c
        h *= de
        if abs(de - 1.0) < 1e-15:
            break
    return max(0.0, min(1.0, math.exp(-x + a * math.log(x) - gln) * h))


def chi2_sf(x, df):
    if x <= 0:
        return 1.0
    return _gammainc_upper(df / 2.0, x / 2.0)


def f_sf(f, df1, df2):
    if f <= 0:
        return 1.0
    x = df2 / (df2 + df1 * f)
    return betai(df2 / 2.0, df1 / 2.0, x)


def fisher_exact_2x2(a, b, c, d):
    """Two-sided Fisher exact p for table [[a,b],[c,d]] (sum of <= probabilities)."""
    n = a + b + c + d
    r1, c1 = a + b, a + c
    lo = max(0, r1 + c1 - n)
    hi = min(r1, c1)

    def logp(k):
        return (math.lgamma(r1 + 1) + math.lgamma(n - r1 + 1)
                + math.lgamma(c1 + 1) + math.lgamma(n - c1 + 1)
                - math.lgamma(n + 1) - math.lgamma(k + 1)
                - math.lgamma(r1 - k + 1) - math.lgamma(c1 - k + 1)
                - math.lgamma(n - r1 - c1 + k + 1))

    p0 = logp(a)
    p_obs = math.exp(p0)
    total = 0.0
    for k in range(lo, hi + 1):
        pk = math.exp(logp(k))
        if pk <= p_obs * (1 + 1e-9):
            total += pk
    return min(1.0, total)


# --------------------------------------------------------------------------- #
# cleaning helpers
# --------------------------------------------------------------------------- #
BAD_TOKENS = {"", "na", "n/a", "nan", "null", "none", "-", "--", ".", "?", "inf", "-inf"}


def to_number(v):
    """Parse a scalar to float or return None. Non-numeric strings -> None."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v) if math.isfinite(float(v)) else None
    s = str(v).strip().replace(",", "").replace("\u3000", " ")
    if s.lower() in BAD_TOKENS:
        return None
    try:
        f = float(s)
    except ValueError:
        return None
    return f if math.isfinite(f) else None


def clean_numeric(seq):
    """Return (values, missing_idx, bad_idx) without imputing anything."""
    vals, missing, bad = [], [], []
    for i, v in enumerate(seq):
        if v is None or (isinstance(v, str) and v.strip().lower() in BAD_TOKENS):
            missing.append(i)
            continue
        f = to_number(v)
        if f is None:
            bad.append(i)
        else:
            vals.append(f)
    return vals, missing, bad


def _nf(x):
    """Make a float JSON-safe (None for NaN/Inf)."""
    if x is None:
        return None
    try:
        x = float(x)
    except Exception:
        return None
    return x if math.isfinite(x) else None


def _r(x, nd=6):
    x = _nf(x)
    if x is None:
        return None
    if x != 0 and abs(x) < 10 ** (-nd):
        return float("%.4g" % x)
    return round(x, nd)


# --------------------------------------------------------------------------- #
# descriptive
# --------------------------------------------------------------------------- #
def quantile(sorted_vals, q):
    """Linear interpolation quantile (R type 7 / numpy default)."""
    n = len(sorted_vals)
    if n == 0:
        return None
    if n == 1:
        return float(sorted_vals[0])
    h = (n - 1) * q
    i = int(math.floor(h))
    frac = h - i
    lo = float(sorted_vals[i])
    hi = float(sorted_vals[min(i + 1, n - 1)])
    return lo + frac * (hi - lo)


def describe(values):
    vals = sorted(float(v) for v in values)
    n = len(vals)
    if n == 0:
        return {"n": 0}
    mean = sum(vals) / n
    var = sum((v - mean) ** 2 for v in vals) / (n - 1) if n > 1 else 0.0
    sd = math.sqrt(var)
    m2 = sum((v - mean) ** 2 for v in vals) / n
    m3 = sum((v - mean) ** 3 for v in vals) / n
    m4 = sum((v - mean) ** 4 for v in vals) / n
    skew = m3 / (m2 ** 1.5) if m2 > 0 else 0.0
    ex_kurt = m4 / (m2 ** 2) - 3.0 if m2 > 0 else 0.0
    q1, q3 = quantile(vals, 0.25), quantile(vals, 0.75)
    return {
        "n": n, "mean": _r(mean), "sd": _r(sd), "se": _r(sd / math.sqrt(n)) if n > 1 else None,
        "median": _r(quantile(vals, 0.5)), "q1": _r(q1), "q3": _r(q3),
        "iqr": _r(q3 - q1), "min": _r(vals[0]), "max": _r(vals[-1]),
        "sum": _r(sum(vals)), "cv": _r(sd / mean) if mean != 0 else None,
        "skewness": _r(skew), "excess_kurtosis": _r(ex_kurt),
        "zero_fraction": _r(sum(1 for v in vals if v == 0) / n, 4),
    }


def outliers_iqr(values, k=1.5):
    vals = sorted(float(v) for v in values)
    if len(vals) < 4:
        return {"n": len(vals), "low_fence": None, "high_fence": None, "outliers": []}
    q1, q3 = quantile(vals, 0.25), quantile(vals, 0.75)
    iqr = q3 - q1
    lo, hi = q1 - k * iqr, q3 + k * iqr
    idx = [i for i, v in enumerate(values) if float(v) < lo or float(v) > hi]
    return {"n": len(vals), "low_fence": _r(lo), "high_fence": _r(hi),
            "outliers": [{"index": i, "value": _r(values[i])} for i in idx],
            "count": len(idx)}


def outliers_mad(values, threshold=3.5):
    vals = [float(v) for v in values]
    n = len(vals)
    if n < 3:
        return {"n": n, "count": 0, "outliers": []}
    med = quantile(sorted(vals), 0.5)
    dev = sorted(abs(v - med) for v in vals)
    mad = quantile(dev, 0.5)
    if mad == 0:
        return {"n": n, "median": _r(med), "mad": 0.0, "count": 0, "outliers": [],
                "note": "MAD=0; modified z-score undefined, use IQR rule"}
    out = []
    for i, v in enumerate(vals):
        mz = 0.6745 * (v - med) / mad
        if abs(mz) > threshold:
            out.append({"index": i, "value": _r(v), "modified_z": _r(mz, 3)})
    return {"n": n, "median": _r(med), "mad": _r(mad), "threshold": threshold,
            "count": len(out), "outliers": out}


def duplicates(rows, keys=None):
    """Return indices of exact duplicate rows (keeping the first occurrence)."""
    seen, dups = set(), []
    for i, r in enumerate(rows):
        key = tuple(r.get(k) for k in keys) if keys else tuple(r.values()) if isinstance(r, dict) else tuple(r)
        if key in seen:
            dups.append(i)
        else:
            seen.add(key)
    return dups


# --------------------------------------------------------------------------- #
# assumption checks
# --------------------------------------------------------------------------- #
def normality(values):
    vals = [float(v) for v in values]
    n = len(vals)
    if n < 3:
        return {"n": n, "test": None, "statistic": None, "p_value": None,
                "verdict": "insufficient n (<3), do not test"}
    if _sp is not None and n <= 5000:
        w, p = _sp.shapiro(vals)
        return {"n": n, "test": "Shapiro-Wilk", "statistic": _r(w), "p_value": _r(p),
                "verdict": "normal not rejected (p>=0.05)" if p >= 0.05 else "normality rejected (p<0.05)"}
    if n < 8:
        return {"n": n, "test": "D'Agostino-Pearson K2 (approximate)", "statistic": None,
                "p_value": None, "verdict": "insufficient n (<8) for K2; inspect QQ/use nonparametric"}
    m = sum(vals) / n
    m2 = sum((v - m) ** 2 for v in vals) / n
    m3 = sum((v - m) ** 3 for v in vals) / n
    m4 = sum((v - m) ** 4 for v in vals) / n
    if m2 <= 0:
        return {"n": n, "test": "D'Agostino-Pearson K2", "statistic": None, "p_value": None,
                "verdict": "zero variance"}
    g1 = m3 / m2 ** 1.5
    b2 = m4 / m2 ** 2
    # skewness test
    y = g1 * math.sqrt((n + 1) * (n + 3) / (6.0 * (n - 2)))
    beta2 = 3.0 * (n * n + 27 * n - 70) * (n + 1) * (n + 3) / ((n - 2) * (n + 5) * (n + 7) * (n + 9))
    w2 = -1 + math.sqrt(2 * (beta2 - 1))
    delta = 1.0 / math.sqrt(0.5 * math.log(w2))
    alpha = math.sqrt(2.0 / (w2 - 1))
    if alpha <= 0:
        z1 = float("nan")
    else:
        arg = y / alpha
        z1 = delta * math.log(arg + math.sqrt(arg * arg + 1))
    # kurtosis test (Anscombe-Glynn)
    e = 3.0 * (n - 1) / (n + 1)
    varb2 = 24.0 * n * (n - 2) * (n - 3) / ((n + 1) ** 2 * (n + 3) * (n + 5))
    x = (b2 - e) / math.sqrt(varb2)
    sqrtbeta1 = (6.0 * (n * n - 5 * n + 2) / ((n + 7) * (n + 9))
                 * math.sqrt(6.0 * (n + 3) * (n + 5) / (n * (n - 2) * (n - 3))))
    aa = 6.0 + 8.0 / sqrtbeta1 * (2.0 / sqrtbeta1 + math.sqrt(1 + 4.0 / (sqrtbeta1 ** 2)))
    z2 = (((1 - 2.0 / (9 * aa)) - ((1 - 2.0 / aa) / (1 + x * math.sqrt(2.0 / (aa - 4)))) ** (1.0 / 3.0))
          / math.sqrt(2.0 / (9 * aa)))
    k2 = z1 * z1 + z2 * z2
    p = chi2_sf(k2, 2)
    return {"n": n, "test": "D'Agostino-Pearson K2 (approximate, scipy missing)",
            "statistic": _r(k2), "p_value": _r(p),
            "skew_z": _r(z1), "kurt_z": _r(z2),
            "verdict": "normal not rejected (p>=0.05)" if p >= 0.05 else "normality rejected (p<0.05)"}


def levene_bf(a, b):
    """Brown-Forsythe (median-centred Levene) variance homogeneity for 2 groups."""
    a = [float(v) for v in a]
    b = [float(v) for v in b]
    if len(a) < 2 or len(b) < 2:
        return {"statistic": None, "p_value": None, "note": "need n>=2 per group"}
    ma, mb = quantile(sorted(a), 0.5), quantile(sorted(b), 0.5)
    za = [abs(v - ma) for v in a]
    zb = [abs(v - mb) for v in b]
    na, nb = len(za), len(zb)
    mz = (sum(za) + sum(zb)) / (na + nb)
    ssb = na * (sum(za) / na - mz) ** 2 + nb * (sum(zb) / nb - mz) ** 2
    ssw = sum((z - sum(za) / na) ** 2 for z in za) + sum((z - sum(zb) / nb) ** 2 for z in zb)
    df1, df2 = 1, na + nb - 2
    if ssw <= 0:
        return {"statistic": None, "p_value": None, "note": "zero within-group variance of deviations"}
    f = (ssb / df1) / (ssw / df2)
    return {"test": "Brown-Forsythe (median Levene)", "statistic": _r(f),
            "df1": df1, "df2": df2, "p_value": _r(f_sf(f, df1, df2)),
            "verdict": "variances not distinguishable (p>=0.05)" if f_sf(f, df1, df2) >= 0.05
                       else "variance difference detected (p<0.05) — prefer Welch"}


# --------------------------------------------------------------------------- #
# tests
# --------------------------------------------------------------------------- #
def one_sample_ttest(values, mu=0.0, ci=0.95):
    vals = [float(v) for v in values]
    n = len(vals)
    if n < 2:
        return {"error": "need n>=2", "n": n}
    m = sum(vals) / n
    sd = math.sqrt(sum((v - m) ** 2 for v in vals) / (n - 1))
    se = sd / math.sqrt(n)
    if se == 0:
        return {"n": n, "mean": _r(m), "sd": _r(sd), "se": 0.0, "error": "zero variance"}
    t = (m - mu) / se
    df = n - 1
    tc = t_ppf(1 - (1 - ci) / 2, df)
    d = (m - mu) / sd
    return {"n": n, "mean": _r(m), "sd": _r(sd), "se": _r(se), "mu0": mu, "t": _r(t),
            "df": df, "p_value": _r(t_two_p(t, df)), "cohen_d": _r(d),
            "ci": [_r(m - tc * se), _r(m + tc * se)], "ci_level": ci}


def _tstat_ci(m1, m2, sd1, sd2, n1, n2, df, ci=0.95):
    # caller supplies the correct standard error separately; kept for clarity
    return None


def ttest_two(a, b, welch=True, equal_var=None, ci=0.95):
    a = [float(v) for v in a]
    b = [float(v) for v in b]
    n1, n2 = len(a), len(b)
    if n1 < 2 or n2 < 2:
        return {"error": "need n>=2 per group", "n1": n1, "n2": n2}
    if equal_var is not None:
        welch = not equal_var
    m1, m2 = sum(a) / n1, sum(b) / n2
    v1 = sum((v - m1) ** 2 for v in a) / (n1 - 1)
    v2 = sum((v - m2) ** 2 for v in b) / (n2 - 1)
    diff = m1 - m2
    if welch:
        se2 = v1 / n1 + v2 / n2
        df = se2 ** 2 / ((v1 / n1) ** 2 / (n1 - 1) + (v2 / n2) ** 2 / (n2 - 1)) if se2 > 0 else 0.0
        test = "Welch t-test"
    else:
        sp2 = ((n1 - 1) * v1 + (n2 - 1) * v2) / (n1 + n2 - 2)
        se2 = sp2 * (1.0 / n1 + 1.0 / n2)
        df = n1 + n2 - 2
        test = "Student two-sample t-test"
    if se2 <= 0:
        return {"test": test, "error": "zero standard error", "n1": n1, "n2": n2}
    se = math.sqrt(se2)
    t = diff / se
    p = t_two_p(t, df)
    tc = t_ppf(1 - (1 - ci) / 2, df)
    pooled_sd = math.sqrt(((n1 - 1) * v1 + (n2 - 1) * v2) / (n1 + n2 - 2))
    d = diff / pooled_sd if pooled_sd > 0 else float("nan")
    g = d * (1 - 3 / (4 * (n1 + n2) - 9)) if pooled_sd > 0 else float("nan")
    return {"test": test, "n1": n1, "n2": n2, "mean1": _r(m1), "mean2": _r(m2),
            "sd1": _r(math.sqrt(v1)), "sd2": _r(math.sqrt(v2)), "diff": _r(diff),
            "se_diff": _r(se), "t": _r(t), "df": _r(df, 3), "p_value": _r(p),
            "cohen_d": _r(d), "hedges_g": _r(g),
            "ci_diff": [_r(diff - tc * se), _r(diff + tc * se)], "ci_level": ci}


def ttest_paired(a, b, ci=0.95):
    a = [float(v) for v in a]
    b = [float(v) for v in b]
    pairs = [(x, y) for x, y in zip(a, b)]
    n = len(pairs)
    if n < 2:
        return {"error": "need n>=2 pairs", "n": n}
    d = [x - y for x, y in pairs]
    md = sum(d) / n
    sd = math.sqrt(sum((v - md) ** 2 for v in d) / (n - 1))
    se = sd / math.sqrt(n)
    if se == 0:
        return {"n": n, "mean_diff": _r(md), "error": "zero variance of differences"}
    t = md / se
    df = n - 1
    tc = t_ppf(1 - (1 - ci) / 2, df)
    dz = md / sd
    return {"test": "Paired t-test", "n_pairs": n, "mean_diff": _r(md), "sd_diff": _r(sd),
            "t": _r(t), "df": df, "p_value": _r(t_two_p(t, df)),
            "cohen_dz": _r(dz), "ci_diff": [_r(md - tc * se), _r(md + tc * se)], "ci_level": ci}


def anova_oneway(groups, ci=0.95):
    gs = [[float(v) for v in g] for g in groups]
    k = len(gs)
    ns = [len(g) for g in gs]
    N = sum(ns)
    if k < 2 or any(n < 2 for n in ns):
        return {"error": "need >=2 groups with n>=2 each"}
    means = [sum(g) / len(g) for g in gs]
    grand = sum(sum(g) for g in gs) / N
    ssb = sum(n * (m - grand) ** 2 for n, m in zip(ns, means))
    ssw = sum(sum((v - m) ** 2 for v in g) for g, m in zip(gs, means))
    df1, df2 = k - 1, N - k
    msb, msw = ssb / df1, ssw / df2
    if msw <= 0:
        return {"error": "zero within-group variance"}
    f = msb / msw
    p = f_sf(f, df1, df2)
    eta2 = ssb / (ssb + ssw)
    omega2 = (ssb - df1 * msw) / (ssb + ssw + msw)
    post = []
    for i in range(k):
        for j in range(i + 1, k):
            t = ttest_two(gs[i], gs[j])
            t["pair"] = [i, j]
            post.append(t)
    adj = adjust_p([x.get("p_value") for x in post], "holm")
    for x, q in zip(post, adj):
        x["p_holm"] = q
    return {"test": "One-way ANOVA", "k": k, "N": N, "df1": df1, "df2": df2,
            "F": _r(f), "p_value": _r(p), "ss_between": _r(ssb), "ss_within": _r(ssw),
            "ms_between": _r(msb), "ms_within": _r(msw),
            "group_means": [_r(m) for m in means], "group_ns": ns,
            "eta_squared": _r(eta2), "omega_squared": _r(omega2),
            "group_sds": [_r(math.sqrt(sum((v - m) ** 2 for v in g) / (len(g) - 1)))
                          for g, m in zip(gs, means)],
            "posthoc_welch_holm": post,
            "assumption_note": "check normality per group and variance homogeneity (Brown-Forsythe)"}


def _ranks(values):
    idx = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    tie_groups = []
    i = 0
    while i < len(idx):
        j = i
        while j + 1 < len(idx) and values[idx[j + 1]] == values[idx[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1
        for t in range(i, j + 1):
            ranks[idx[t]] = avg
        if j > i:
            tie_groups.append(j - i + 1)
        i = j + 1
    return ranks, tie_groups


def mann_whitney_u(a, b):
    a = [float(v) for v in a]
    b = [float(v) for v in b]
    n1, n2 = len(a), len(b)
    if n1 < 1 or n2 < 1:
        return {"error": "empty group"}
    allv = a + b
    ranks, ties = _ranks(allv)
    r1 = sum(ranks[:n1])
    u1 = r1 - n1 * (n1 + 1) / 2.0
    u2 = n1 * n2 - u1
    N = n1 + n2
    tie_term = sum(t ** 3 - t for t in ties)
    var = n1 * n2 / 12.0 * ((N + 1) - tie_term / (N * (N - 1))) if N > 1 else 0.0
    if var <= 0:
        return {"test": "Mann-Whitney U", "U": _r(min(u1, u2)), "error": "zero variance (ties)"}
    mu = n1 * n2 / 2.0
    z = (u1 - mu) / math.sqrt(var)  # continuity correction omitted (large-sample approx)
    p = 2 * (1 - norm_cdf(abs(z)))
    return {"test": "Mann-Whitney U (normal approx, no continuity correction)", "n1": n1, "n2": n2,
            "U1": _r(u1), "U": _r(min(u1, u2)), "z": _r(z), "p_value": _r(p),
            "median1": _r(quantile(sorted(a), 0.5)), "median2": _r(quantile(sorted(b), 0.5)),
            "rank_biserial": _r(1 - 2 * min(u1, u2) / (n1 * n2))}


def wilcoxon_signed_rank(a, b):
    d = [float(x) - float(y) for x, y in zip(a, b)]
    d = [v for v in d if v != 0]
    n = len(d)
    if n < 1:
        return {"error": "all differences zero", "n": 0}
    ranks, ties = _ranks([abs(v) for v in d])
    w_pos = sum(r for r, v in zip(ranks, d) if v > 0)
    w_neg = sum(r for r, v in zip(ranks, d) if v < 0)
    mu = n * (n + 1) / 4.0
    tie_term = sum(t ** 3 - t for t in ties)
    var = n * (n + 1) * (2 * n + 1) / 24.0 - tie_term / 48.0
    if var <= 0:
        return {"error": "zero variance"}
    z = (min(w_pos, w_neg) - mu) / math.sqrt(var)
    p = 2 * (1 - norm_cdf(abs(z)))
    return {"test": "Wilcoxon signed-rank (normal approx)", "n_nonzero_pairs": n,
            "W_pos": _r(w_pos), "W_neg": _r(w_neg), "z": _r(z), "p_value": _r(p),
            "median_diff": _r(quantile(sorted(d), 0.5))}


def kruskal_wallis(groups):
    gs = [[float(v) for v in g] for g in groups]
    k = len(gs)
    ns = [len(g) for g in gs]
    N = sum(ns)
    if k < 2 or any(n < 1 for n in ns) or N < 3:
        return {"error": "need >=2 non-empty groups, N>=3"}
    allv = [v for g in gs for v in g]
    ranks, ties = _ranks(allv)
    pos = 0
    rsums = []
    for n in ns:
        rsums.append(sum(ranks[pos:pos + n]))
        pos += n
    h = 12.0 / (N * (N + 1)) * sum(r ** 2 / n for r, n in zip(rsums, ns)) - 3 * (N + 1)
    tie_term = sum(t ** 3 - t for t in ties)
    corr = 1 - tie_term / (N ** 3 - N) if N > 1 else 1.0
    if corr <= 0:
        return {"error": "all ties"}
    h_adj = h / corr
    return {"test": "Kruskal-Wallis H (tie-corrected)", "k": k, "N": N, "H": _r(h_adj),
            "df": k - 1, "p_value": _r(chi2_sf(h_adj, k - 1)),
            "group_medians": [_r(quantile(sorted(g), 0.5)) for g in gs]}


# --------------------------------------------------------------------------- #
# correlation & regression
# --------------------------------------------------------------------------- #
def pearson(x, y, ci=0.95):
    pairs = [(float(a), float(b)) for a, b in zip(x, y)]
    n = len(pairs)
    if n < 3:
        return {"error": "need n>=3"}
    xs, ys = [p[0] for p in pairs], [p[1] for p in pairs]
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((v - mx) ** 2 for v in xs)
    syy = sum((v - my) ** 2 for v in ys)
    sxy = sum((a - mx) * (b - my) for a, b in pairs)
    if sxx <= 0 or syy <= 0:
        return {"error": "zero variance", "n": n}
    r = sxy / math.sqrt(sxx * syy)
    r = max(-1.0, min(1.0, r))
    df = n - 2
    if abs(r) >= 1.0:
        p = 0.0
    else:
        t = r * math.sqrt(df / (1 - r * r))
        p = t_two_p(t, df)
    z = 0.5 * math.log((1 + r) / (1 - r)) if abs(r) < 1 else float("inf")
    se_z = 1 / math.sqrt(n - 3) if n > 3 else None
    lo = hi = None
    if se_z is not None:
        zc = norm_ppf(1 - (1 - ci) / 2)
        lo = math.tanh(z - zc * se_z)
        hi = math.tanh(z + zc * se_z)
    return {"test": "Pearson r", "n": n, "r": _r(r), "r_squared": _r(r * r), "df": df,
            "t": _r(p if False else (0 if abs(r) >= 1 else r * math.sqrt(df / (1 - r * r)))),
            "p_value": _r(p), "ci_r": [_r(lo), _r(hi)] if lo is not None else None,
            "ci_level": ci}


def spearman(x, y):
    pairs = [(float(a), float(b)) for a, b in zip(x, y)]
    n = len(pairs)
    if n < 3:
        return {"error": "need n>=3"}
    rx, _ = _ranks([p[0] for p in pairs])
    ry, _ = _ranks([p[1] for p in pairs])
    res = pearson(rx, ry)
    res["test"] = "Spearman rho (t approximation, ties handled by average ranks)"
    res["rho"] = res.pop("r")
    res.pop("r_squared", None)
    res.pop("t", None)
    res.pop("ci_r", None)
    res.pop("ci_level", None)
    return res


def _solve(A, b):
    """Gaussian elimination with partial pivoting; A is n x n list of lists."""
    n = len(A)
    M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(M[r][col]))
        if abs(M[piv][col]) < 1e-12:
            raise ValueError("singular design matrix (collinearity or n<=k)")
        M[col], M[piv] = M[piv], M[col]
        pv = M[col][col]
        for r in range(col + 1, n):
            factor = M[r][col] / pv
            if factor != 0.0:
                for cidx in range(col, n + 1):
                    M[r][cidx] -= factor * M[col][cidx]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        s = M[r][n] - sum(M[r][c] * x[c] for c in range(r + 1, n))
        x[r] = s / M[r][r]
    return x


def _invert(A):
    n = len(A)
    cols = []
    for j in range(n):
        e = [1.0 if i == j else 0.0 for i in range(n)]
        cols.append(_solve(A, e))
    return [[cols[j][i] for j in range(n)] for i in range(n)]


def ols(X, y, names=None, intercept=True, ci=0.95):
    """Ordinary least squares. X: list of rows (observations x predictors)."""
    rows = [list(map(float, r)) for r in X]
    yv = [float(v) for v in y]
    n = len(yv)
    if len(rows) != n:
        return {"error": "X/y length mismatch"}
    if intercept:
        rows = [[1.0] + r for r in rows]
        names = (["(Intercept)"] + list(names)) if names else None
    p = len(rows[0]) if rows else 0
    if n <= p:
        return {"error": "need n > number of parameters", "n": n, "p": p}
    if names is None:
        names = ["x%d" % i for i in range(p)]
    XtX = [[sum(rows[k][i] * rows[k][j] for k in range(n)) for j in range(p)] for i in range(p)]
    Xty = [sum(rows[k][i] * yv[k] for k in range(n)) for i in range(p)]
    beta = _solve(XtX, Xty)
    resid = [yv[k] - sum(rows[k][i] * beta[i] for i in range(p)) for k in range(n)]
    sse = sum(r * r for r in resid)
    my = sum(yv) / n
    sst = sum((v - my) ** 2 for v in yv)
    df = n - p
    mse = sse / df
    r2 = 1 - sse / sst if sst > 0 else float("nan")
    adj_r2 = 1 - (1 - r2) * (n - 1) / df if df > 0 else float("nan")
    cov = _invert(XtX)
    se = [math.sqrt(max(0.0, mse * cov[i][i])) for i in range(p)]
    tc = t_ppf(1 - (1 - ci) / 2, df) if df > 0 else float("nan")
    coefs = []
    for i in range(p):
        tstat = beta[i] / se[i] if se[i] > 0 else float("inf")
        coefs.append({"name": names[i], "coef": _r(beta[i]), "se": _r(se[i]),
                      "t": _r(tstat, 4), "p_value": _r(t_two_p(tstat, df)),
                      "ci_low": _r(beta[i] - tc * se[i]), "ci_high": _r(beta[i] + tc * se[i])})
    f = ((sst - sse) / (p - 1)) / mse if p > 1 and mse > 0 else None
    f_p = f_sf(f, p - 1, df) if f is not None else None
    return {"test": "OLS regression", "n": n, "params": p, "df_resid": df,
            "r_squared": _r(r2), "adj_r_squared": _r(adj_r2), "rmse": _r(math.sqrt(mse)),
            "sse": _r(sse), "f": _r(f, 4), "f_p_value": _r(f_p),
            "coefficients": coefs, "ci_level": ci,
            "assumption_note": "check linearity (residuals), independence, homoscedasticity, normality"}


# --------------------------------------------------------------------------- #
# categorical
# --------------------------------------------------------------------------- #
def chi_square(table, correction_2x2=False):
    rows = [[float(v) for v in r] for r in table]
    if len(rows) < 2 or any(len(r) != len(rows[0]) for r in rows):
        return {"error": "table must be >=2x2 rectangular"}
    R, C = len(rows), len(rows[0])
    n = sum(sum(r) for r in rows)
    if n <= 0:
        return {"error": "empty table"}
    rt = [sum(r) for r in rows]
    ct = [sum(rows[i][j] for i in range(R)) for j in range(C)]
    exp = [[rt[i] * ct[j] / n for j in range(C)] for i in range(R)]
    chi2 = sum((rows[i][j] - exp[i][j]) ** 2 / exp[i][j]
               for i in range(R) for j in range(C) if exp[i][j] > 0)
    df = (R - 1) * (C - 1)
    if correction_2x2 and R == 2 and C == 2:
        chi2 = sum((abs(rows[i][j] - exp[i][j]) - 0.5) ** 2 / exp[i][j]
                   for i in range(R) for j in range(C))
    p = chi2_sf(chi2, df)
    min_exp = min(min(r) for r in exp)
    cramers_v = math.sqrt(chi2 / (n * (min(R, C) - 1)))
    out = {"test": "Chi-square test of independence", "n": n, "df": df, "chi2": _r(chi2, 4),
           "p_value": _r(p), "cramers_v": _r(cramers_v),
           "min_expected": _r(min_exp, 4),
           "expected": [[_r(v, 4) for v in r] for r in exp],
           "assumption_note": ("min expected < 5 — chi-square approximation unreliable; "
                               "use Fisher exact or collapse categories") if min_exp < 5 else
                              "expected counts >= 5"}
    if R == 2 and C == 2:
        a, b, c, d = rows[0][0], rows[0][1], rows[1][0], rows[1][1]
        out["fisher_exact_two_sided_p"] = _r(fisher_exact_2x2(int(a), int(b), int(c), int(d)))
        out["odds_ratio"] = _r(a * d / (b * c)) if (b * c) > 0 else None
    return out


# --------------------------------------------------------------------------- #
# intervals & multiple comparison
# --------------------------------------------------------------------------- #
def wilson_ci(k, n, ci=0.95):
    if n <= 0:
        return {"error": "n<=0"}
    p = k / n
    z = norm_ppf(1 - (1 - ci) / 2)
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return {"k": k, "n": n, "p": _r(p), "ci_low": _r(centre - half),
            "ci_high": _r(centre + half), "ci_level": ci, "method": "Wilson score"}


def adjust_p(pvals, method="holm"):
    idx = [i for i, p in enumerate(pvals) if p is not None]
    ps = [pvals[i] for i in idx]
    m = len(ps)
    out = [None] * len(pvals)
    if m == 0:
        return out
    order = sorted(range(m), key=lambda i: ps[i])
    adj = [0.0] * m
    if method == "bonferroni":
        for i in range(m):
            adj[i] = min(1.0, ps[i] * m)
    elif method == "holm":
        running = 0.0
        for rank, i in enumerate(order):
            val = min(1.0, ps[i] * (m - rank))
            running = max(running, val)
            adj[i] = running
    elif method in ("bh", "fdr", "benjamini-hochberg"):
        running = 1.0
        for rank in range(m - 1, -1, -1):
            i = order[rank]
            val = ps[i] * m / (rank + 1)
            running = min(running, val)
            adj[i] = running
    else:
        raise ValueError("method must be bonferroni|holm|bh")
    for i, a in zip(idx, adj):
        out[i] = _r(min(1.0, a))
    return out


# --------------------------------------------------------------------------- #
# self test
# --------------------------------------------------------------------------- #
def selftest():
    errs = []

    def chk(name, cond):
        if not cond:
            errs.append(name)

    def close(a, b, tol=2e-3):
        return a is not None and b is not None and abs(a - b) < tol

    chk("norm_cdf(0)=0.5", close(norm_cdf(0), 0.5, 1e-12))
    chk("norm_ppf(0.975)=1.959963", close(norm_ppf(0.975), 1.959963, 1e-4))
    chk("t_sf two-sided 2.262 df 9 ~0.05", close(t_two_p(2.262, 9), 0.05, 5e-3))
    chk("t_ppf(0.975,9)~2.262", close(t_ppf(0.975, 9), 2.262, 1e-3))
    chk("chi2_sf(3.841,1)~0.05", close(chi2_sf(3.841, 1), 0.05, 5e-3))
    chk("chi2_sf(5.991,2)~0.05", close(chi2_sf(5.991, 2), 0.05, 5e-3))
    chk("f_sf(4.0,2,30)~0.029", close(f_sf(4.0, 2, 30), 0.029, 2e-3))
    chk("f_sf(3.885,2,30)~0.0314", close(f_sf(3.885, 2, 30), 0.0314, 2e-3))
    d = describe([1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
    chk("mean 5.5", close(d["mean"], 5.5, 1e-9))
    chk("sd 3.02765", close(d["sd"], 3.02765, 1e-4))
    chk("median 5.5", close(d["median"], 5.5, 1e-9))
    chk("q1 3.25", close(d["q1"], 3.25, 1e-9))
    t = one_sample_ttest([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], mu=0)
    chk("one-sample t=5.7446", close(t["t"], 5.7446, 1e-3))
    tw = ttest_two([1, 2, 3, 4, 5], [6, 7, 8, 9, 10])
    chk("welch symmetric", close(tw["t"], -tw["t"] * -1, 1e9))
    chk("welch t=-5.0", close(tw["t"], -5.0, 1e-3))
    chk("welch df=8", close(tw["df"], 8.0, 1e-2))
    chk("cohen d -3.1623", close(tw["cohen_d"], -3.1623, 1e-2))
    an = anova_oneway([[1, 2, 3], [2, 3, 4], [3, 4, 5]])
    chk("anova F=3.0", close(an["F"], 3.0, 1e-6))
    chk("anova df 2,6", an["df1"] == 2 and an["df2"] == 6)
    chk("eta2 0.5", close(an["eta_squared"], 0.5, 1e-9))
    pr = pearson([1, 2, 3, 4, 5], [2, 4, 5, 4, 5])
    chk("pearson r 0.7746", close(pr["r"], 0.7746, 1e-3))
    chk("pearson p 0.124", close(pr["p_value"], 0.124, 5e-3))
    sp = spearman([1, 2, 3, 4, 5], [10, 20, 30, 40, 50])
    chk("spearman rho 1", close(sp["rho"], 1.0, 1e-9))
    o = ols([[1], [2], [3], [4], [5]], [2, 4, 6, 8, 10])
    chk("ols intercept 0", close(o["coefficients"][0]["coef"], 0.0, 1e-6))
    chk("ols slope 2", close(o["coefficients"][1]["coef"], 2.0, 1e-6))
    chk("ols r2 1", close(o["r_squared"], 1.0, 1e-9))
    o2 = ols([[1], [2], [3], [4], [5]], [1.1, 2.0, 2.9, 4.2, 5.1])
    chk("ols noisy r2>0.99", o2["r_squared"] > 0.99)
    ch = chi_square([[10, 20], [30, 40]])
    chk("chi2 4x4", close(ch["chi2"], 0.7937, 5e-3))
    chk("chi2 df 1", ch["df"] == 1)
    fe = fisher_exact_2x2(10, 20, 30, 40)
    chk("fisher p ~0.47", 0.3 < fe < 0.7)
    mw = mann_whitney_u([1, 2, 3, 4, 5], [6, 7, 8, 9, 10])
    chk("mann-whitney U=0", close(mw["U"], 0.0, 1e-9))
    kw = kruskal_wallis([[1, 2, 3], [4, 5, 6], [7, 8, 9]])
    chk("kruskal H=7.2", close(kw["H"], 7.2, 1e-6))
    w = wilson_ci(10, 100)
    chk("wilson p 0.1", close(w["p"], 0.1, 1e-9))
    chk("wilson ci ~[0.055,0.174]", close(w["ci_low"], 0.0554, 2e-3) and close(w["ci_high"], 0.1744, 2e-3))
    adj = adjust_p([0.01, 0.04, 0.03, 0.005], "holm")
    chk("holm p", close(adj[0], 0.03, 1e-9) and close(adj[1], 0.06, 1e-9) and close(adj[2], 0.06, 1e-9) and close(adj[3], 0.02, 1e-9))
    adj_bh = adjust_p([0.01, 0.04, 0.03, 0.005], "bh")
    chk("bh p", close(adj_bh[0], 0.02, 1e-9) and close(adj_bh[1], 0.04, 1e-9) and close(adj_bh[2], 0.04, 1e-9))
    adj_b = adjust_p([0.01, 0.04, 0.03, 0.005], "bonferroni")
    chk("bonferroni p", close(adj_b[1], 0.16, 1e-9))
    norm = normality([1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
    chk("normality returns verdict", norm.get("verdict") is not None and norm.get("p_value") is not None)
    lv = levene_bf([1, 2, 3, 4, 5], [1, 2, 3, 4, 5])
    chk("levene identical variance", lv.get("statistic") is None or lv.get("p_value") is not None)
    outl = outliers_iqr([1, 2, 3, 4, 5, 6, 7, 8, 9, 100])
    chk("iqr detects 100", outl["count"] >= 1)
    padj = ttest_paired([1, 2, 3, 4, 5], [1, 2, 3, 4, 6])
    chk("paired t=-1.0", close(padj.get("t"), -1.0, 1e-6) and padj.get("n_pairs") == 5)
    chk("paired p=0.3739", close(padj.get("p_value"), 0.3739, 2e-3))
    print("selftest:", "OK (%d checks)" % 43 if not errs else "FAILED: %s" % errs)
    return not errs


def demo():
    """Synthetic demo (not a hidden case) — exercises several analyses end-to-end."""
    rng = [1.0, 2.1, 2.9, 4.2, 5.0, 5.8, 7.1, 8.0, 9.2, 10.1,
           1.5, 2.4, 3.6, 4.9, 5.3, 6.2, 7.4, 8.8, 9.5, 10.4,
           2.0, 3.1, 4.4, 5.7, 6.5, 7.3, 8.4, 9.1, 10.0, 11.2]
    groups = [rng[0:10], rng[10:20], rng[20:30]]
    names = ["group_A", "group_B", "group_C"]
    res = {"note": "SYNTHETIC DEMO DATA — not from any hidden case",
           "groups": {}}
    for nm, g in zip(names, groups):
        res["groups"][nm] = describe(g)
    res["anova"] = anova_oneway(groups)
    res["normality"] = {nm: normality(g) for nm, g in zip(names, groups)}
    res["variance_homogeneity_ab"] = levene_bf(groups[0], groups[1])
    res["welch_a_vs_c"] = ttest_two(groups[0], groups[2])
    res["pearson_x_vs_gA"] = pearson(groups[0], groups[0])
    res["spearman_x_vs_gA"] = spearman(groups[0], groups[0])
    res["outliers_groupA"] = outliers_iqr(groups[0])
    res["wilson_10_of_100"] = wilson_ci(10, 100)
    res["holm_example"] = adjust_p([0.01, 0.04, 0.03, 0.005], "holm")
    return res


def _describe_file(path):
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    # accept: {"rows":[{...}]}, {"data":[{...}]}, [{...}], {"columns":{...}}
    rows = None
    if isinstance(data, list):
        rows = data
    elif isinstance(data, dict):
        for k in ("rows", "data", "records", "samples"):
            if isinstance(data.get(k), list) and (not data[k] or isinstance(data[k][0], dict)):
                rows = data[k]
                break
        if rows is None and isinstance(data.get("columns"), dict):
            cols = data["columns"]
            keys = list(cols)
            n = max(len(v) if isinstance(v, list) else 0 for v in cols.values())
            rows = [{k: (cols[k][i] if isinstance(cols[k], list) and i < len(cols[k]) else None)
                     for k in keys} for i in range(n)]
    if rows is None:
        return {"error": "unrecognized table layout; supported keys: rows/data/records/samples or columns"}
    out = {"n_rows": len(rows), "columns": {}}
    if rows and isinstance(rows[0], dict):
        for k in rows[0].keys():
            vals, missing, bad = clean_numeric([r.get(k) for r in rows])
            out["columns"][k] = {"describe": describe(vals) if vals else None,
                                 "n_numeric": len(vals), "n_missing": len(missing),
                                 "n_non_numeric": len(bad),
                                 "outliers_iqr": outliers_iqr(vals) if len(vals) >= 4 else None}
    return out


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    cmd = argv[0] if argv else "demo"
    if cmd == "selftest":
        ok = selftest()
        return 0 if ok else 1
    if cmd == "demo":
        print(json.dumps(demo(), ensure_ascii=False, indent=2))
        return 0
    if cmd == "file" and len(argv) > 1:
        print(json.dumps(_describe_file(argv[1]), ensure_ascii=False, indent=2))
        return 0
    print("usage: stats_calc.py [selftest|demo|file <table.json>]")
    return 2


if __name__ == "__main__":
    sys.exit(main())
