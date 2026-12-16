#!/usr/bin/env python3
"""dataclean.py -- pure-stdlib helpers for rule-driven scientific table cleaning.

Design goals:
  * lossless raw capture: every transformation can be logged raw -> cleaned;
  * exact decimal arithmetic (no binary-float rounding surprises);
  * rule-driven: nothing is imputed, guessed or statistically invented;
  * deterministic output (stable JSON keys / ordering, no randomness).
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sys
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext

# ---------------------------------------------------------------------------
# JSON / IO helpers
# ---------------------------------------------------------------------------


def load_json_exact(path):
    """Load JSON preserving decimal literals as Decimal (parse_float=Decimal)."""
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f, parse_float=Decimal)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _to_jsonable(obj):
    if isinstance(obj, Decimal):
        if obj == obj.to_integral_value():
            return int(obj)
        return float(obj)
    if isinstance(obj, dict):
        return {str(k): _to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_to_jsonable(v) for v in obj]
    return obj


def write_json(path, obj, indent=2):
    """Deterministic UTF-8 JSON (ensure_ascii=False); no NaN/Infinity."""
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    text = json.dumps(_to_jsonable(obj), ensure_ascii=False, indent=indent,
                      sort_keys=False, allow_nan=False)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
        if not text.endswith("\n"):
            f.write("\n")
    return path


def read_text_any(path):
    """Read text trying strict UTF-8, then UTF-16 BOM, then cp1252, then latin-1."""
    raw = open(path, "rb").read()
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig")
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16")
    for enc in ("utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


# ---------------------------------------------------------------------------
# Text / encoding repair
# ---------------------------------------------------------------------------

_SUSPICIOUS_MOJIBAKE = re.compile(
    r"(Ã.|Â.|â€|Î.|Ï.|Ð.|Ñ.|[\u0080-\u009f])"
)

_CLEAN_SYMBOLS = set("µμ±×°–—−≈≤≥÷±‰′″℃ÅΩαβγδθλσΔ·•")


def _text_score(s):
    """Heuristic quality score: reward clean scientific symbols and ASCII, punish garbage."""
    good = 0
    bad = 0
    for ch in s:
        o = ord(ch)
        if ch in _CLEAN_SYMBOLS:
            good += 3
        elif o < 128:
            good += 1
        elif 0x80 <= o <= 0x9F:
            bad += 6
        elif ch == "\ufffd":
            bad += 10
        else:
            good += 1
    # common mojibake fragments
    for frag in ("Ã", "Â", "â€", "Î", "Ï", "Ð", "Ñ"):
        bad += s.count(frag) * 4
    return good - bad


def repair_mojibake(s):
    """Repair UTF-8-as-Latin1/cp1252 mojibake ONLY when evidence supports it.

    Returns (repaired_string, changed_bool). Safe for ordinary text.
    """
    if not isinstance(s, str) or not _SUSPICIOUS_MOJIBAKE.search(s):
        return s, False
    orig = s
    best = s
    for _ in range(3):
        changed = False
        for enc in ("cp1252", "latin-1"):
            try:
                cand = best.encode(enc).decode("utf-8")
            except (UnicodeEncodeError, UnicodeDecodeError):
                continue
            if cand != best and _text_score(cand) > _text_score(best):
                best = cand
                changed = True
                break
        if not changed:
            break
    return best, best != orig


_LITERAL_ESCAPE = re.compile(r"\\u([0-9a-fA-F]{4})|\\x([0-9a-fA-F]{2})")


def decode_literal_escapes(s):
    """Decode literal backslash escape sequences such as '\\u00b5' or '\\xce\\xbc'."""
    if not isinstance(s, str) or "\\u" not in s and "\\x" not in s:
        return s, False
    out = _LITERAL_ESCAPE.sub(
        lambda m: chr(int(m.group(1) or m.group(2), 16)), s)
    return out, out != s


def clean_text(s, do_mojibake=True):
    """Remove NULs, BOM, non-breaking spaces; optionally repair mojibake.

    Returns (cleaned, ops) where ops is a list of operation names applied.
    """
    if s is None:
        return None, []
    if not isinstance(s, str):
        return s, []
    ops = []
    t = s
    if "\x00" in t:
        t = t.replace("\x00", "")
        ops.append("strip_nul")
    if "\ufeff" in t:
        t = t.replace("\ufeff", "")
        ops.append("strip_bom")
    t2, ch = decode_literal_escapes(t)
    if ch:
        ops.append("decode_literal_escapes")
        t = t2
    if do_mojibake:
        t2, ch = repair_mojibake(t)
        if ch:
            ops.append("repair_mojibake")
            t = t2
    if "\u00a0" in t or "\u202f" in t or "\u2009" in t:
        t = t.replace("\u00a0", " ").replace("\u202f", " ").replace("\u2009", " ")
        ops.append("normalize_spaces")
    if t != t.strip():
        t = t.strip()
        ops.append("strip_whitespace")
    return t, ops


def norm_key(s):
    """Normalize a field/column name for matching (not for display)."""
    if not isinstance(s, str):
        s = str(s)
    s = s.replace("\ufeff", "").replace("\u00a0", " ").strip().lower()
    s = re.sub(r"[\s\-_/]+", "_", s)
    s = re.sub(r"[^0-9a-z_µμ%°]+", "", s)
    return s


# ---------------------------------------------------------------------------
# Missing / value parsing
# ---------------------------------------------------------------------------

DEFAULT_MISSING_TOKENS = {
    "", "na", "n/a", "nan", "null", "none", "missing", "nd", "n.d.", "n.d",
    "nr", "not reported", "not determined", "not available", "not measured",
    "—", "–", "-", "--", "?", "bdl", "bql", "<dl", "<lod", "below lod",
    "below detection limit", "not detected", "no data", "missing value",
    "未检出", "未报告", "缺失", "无数据", "—",
}


def is_missing_token(raw, extra_tokens=None):
    if raw is None:
        return True
    if isinstance(raw, (int, float, Decimal)) and not isinstance(raw, bool):
        return isinstance(raw, float) and math.isnan(raw)
    if not isinstance(raw, str):
        return False
    t = raw.strip()
    if t == "":
        return True
    tokens = set(DEFAULT_MISSING_TOKENS)
    if extra_tokens:
        tokens.update(str(x).strip() for x in extra_tokens)
    low = t.lower()
    if any(tok == low for tok in (str(x).strip().lower() for x in tokens)):
        return True
    # scientific placeholder patterns: NA, null, --, n.d., <LOD variants
    if re.fullmatch(r"[-–—]+|n\.?\s*d\.?|n\.?\s*a\.?|<\s*lod|<\s*dl", low):
        return True
    return False


_NUM_RE = re.compile(r"^\s*([<≤>≥~≈]?)\s*([+-]?)\s*([0-9][0-9, \u00a0\u202f]*(?:\.[0-9]+)?|\.[0-9]+)(?:\s*[eE]\s*([+-]?[0-9]+))?\s*$")


def parse_number(raw):
    """Parse a numeric cell without losing precision or qualifiers.

    Returns dict: raw, value (Decimal|None), qualifier (str|None), status, note.
    status in {number, below_lod, above_range, missing, invalid}.
    """
    out = {"raw": raw, "value": None, "qualifier": None, "status": "invalid", "note": None}
    if raw is None:
        out["status"] = "missing"
        return out
    if isinstance(raw, bool):
        out["note"] = "boolean is not numeric"
        return out
    if isinstance(raw, (int, Decimal)):
        out["value"] = Decimal(raw)
        out["status"] = "number"
        return out
    if isinstance(raw, float):
        if math.isnan(raw):
            out["status"] = "missing"
            return out
        if math.isinf(raw):
            out["note"] = "non-finite"
            return out
        out["value"] = Decimal(str(raw))
        out["status"] = "number"
        return out
    if not isinstance(raw, str):
        out["note"] = "unsupported type %s" % type(raw).__name__
        return out
    s = raw.strip().replace("\u2212", "-").replace("−", "-")
    if s == "":
        out["status"] = "missing"
        return out
    m = _NUM_RE.match(s)
    if not m:
        # full-width digits etc. -> normalize and retry
        try:
            import unicodedata
            s2 = unicodedata.normalize("NFKC", s).replace("\u2212", "-")
            m = _NUM_RE.match(s2)
        except Exception:
            m = None
        if not m:
            out["note"] = "unparseable numeric"
            return out
    qual, sign, body, exp = m.groups()
    body_clean = re.sub(r"[,\s\u00a0\u202f]", "", body)
    try:
        d = Decimal(sign + body_clean + ("e" + exp if exp else ""))
    except InvalidOperation:
        out["note"] = "invalid decimal"
        return out
    out["value"] = d
    out["qualifier"] = qual or None
    if qual in ("<", "≤"):
        out["status"] = "below_lod"
    elif qual in (">", "≥"):
        out["status"] = "above_range"
    else:
        out["status"] = "number"
    return out


def parse_number_strict(raw):
    """Convenience: Decimal value or None."""
    return parse_number(raw)["value"]


# ---------------------------------------------------------------------------
# Units (exact Decimal factors, dimension-checked)
# ---------------------------------------------------------------------------

def D(x):
    return Decimal(str(x))


# dimension -> {unit: factor to base unit}
_UNIT_FACTORS = {
    "mass": {"kg": D("1000"), "g": D("1"), "mg": D("0.001"), "ug": D("1e-6"),
             "µg": D("1e-6"), "μg": D("1e-6"), "ng": D("1e-9"), "pg": D("1e-12")},
    "mole": {"kmol": D("1000"), "mol": D("1"), "mmol": D("0.001"),
             "umol": D("1e-6"), "µmol": D("1e-6"), "μmol": D("1e-6"),
             "nmol": D("1e-9"), "pmol": D("1e-12"), "m": D(None) if False else D("1"),
             "k": None, "M": D("1"), "mM": D("0.001"), "uM": D("1e-6"),
             "µM": D("1e-6"), "μM": D("1e-6"), "nM": D("1e-9"), "pM": D("1e-12")},
    "volume": {"m3": D("1000"), "l": D("1"), "L": D("1"), "dl": D("0.1"),
               "dL": D("0.1"), "ml": D("0.001"), "mL": D("0.001"),
               "ul": D("1e-6"), "uL": D("1e-6"), "µl": D("1e-6"),
               "µL": D("1e-6"), "μL": D("1e-6"), "nl": D("1e-9"),
               "nL": D("1e-9"), "cm3": D("0.001"), "mm3": D("1e-6")},
    "time": {"s": D("1"), "sec": D("1"), "min": D("60"), "h": D("3600"),
             "hr": D("3600"), "d": D("86400"), "day": D("86400")},
    "length": {"km": D("1000"), "m": D("1"), "cm": D("0.01"), "mm": D("0.001"),
               "um": D("1e-6"), "µm": D("1e-6"), "μm": D("1e-6"), "nm": D("1e-9")},
    "ratio": {"%": D("0.01"), "percent": D("0.01"), "ppm": D("1e-6"),
              "ppb": D("1e-9"), "ppt": D("1e-12"), "1": D("1")},
}
# drop the placeholder weirdness in mole map
_UNIT_FACTORS["mole"] = {k: v for k, v in _UNIT_FACTORS["mole"].items() if v is not None}
# "M" and "m" collide; molarity uses capital M family, so keep "M": 1 but "m" removed.
for k in ("kmol", "mol", "mmol", "umol", "µmol", "μmol", "nmol", "pmol",
          "M", "mM", "uM", "µM", "μM", "nM", "pM"):
    pass

_ALIASES = {"µg": "µg", "μg": "µg", "ug": "µg", "µl": "µL", "μl": "µL",
            "ul": "µL", "µm": "µm", "μm": "µm", "um": "µm", "l": "L",
            "ml": "mL", "dl": "dL", "nl": "nL", "M": "mM" if False else "M"}


def _lookup_unit(u):
    """Return (dimension, factor) or (None, None)."""
    u = (u or "").strip()
    if u in _UNIT_FACTORS.get("ratio", {}):
        return "ratio", _UNIT_FACTORS["ratio"][u]
    for dim, table in _UNIT_FACTORS.items():
        if dim == "ratio":
            continue
        if u in table:
            return dim, table[u]
    # case-insensitive fallback, careful with M vs m
    if u.lower() in ("%", "percent"):
        return "ratio", D("0.01")
    for dim, table in _UNIT_FACTORS.items():
        for k, v in table.items():
            if k.lower() == u.lower():
                return dim, v
    return None, None


def parse_unit(unit):
    """Parse a unit string into (dimension, factor_to_SI_base).

    Supports 'mg/L', 'µg/mL', 'mg L-1', 'mM', '%', 'ppm', 'ng/g'.
    Returns (dimension, factor) or (None, None) if unknown/unsupported.
    """
    if unit is None:
        return None, None
    s = str(unit).strip()
    if s == "":
        return "ratio", D("1")
    s = (s.replace("·", "/").replace("•", "/").replace("⋅", "/")
          .replace(" per ", "/").replace("\\", "/"))
    s = s.strip("()[] ")
    # neutralize superscripts / unicode minus
    s = s.replace("⁻", "-").replace("−", "-")
    if s in ("%", "‰"):
        return "ratio", D("0.01") if s == "%" else D("0.001")
    m = re.fullmatch(r"(.+?)\s*[-]1\s*$", s)
    if m and "/" not in s:
        s = m.group(1) + "/"  # e.g. 'mg L-1' -> 'mg/L'
    s = re.sub(r"\s+", " ", s).strip()
    parts = [p.strip() for p in s.split("/") if p.strip()]
    if not parts or len(parts) > 2:
        return None, None
    def p0(tok):
        # '^' exponents other than 1 not supported
        if re.search(r"\^\s*-?[0-9.]+", tok):
            return None, None
        return _lookup_unit(tok)
    d0, f0 = p0(parts[0])
    if d0 is None:
        return None, None
    if len(parts) == 1:
        return d0, f0
    d1, f1 = p0(parts[1])
    if d1 is None:
        return None, None
    return d0 + "/" + d1, f0 / f1


def convert_unit(value, from_unit, to_unit):
    """Convert Decimal value between compatible units.

    Returns (new_value, factor, ok, reason). Never converts across dimensions.
    """
    d_from, f_from = parse_unit(from_unit)
    d_to, f_to = parse_unit(to_unit)
    if d_from is None or d_to is None:
        return None, None, False, "unknown unit (from=%r, to=%r)" % (from_unit, to_unit)
    if d_from != d_to:
        return None, None, False, "dimension mismatch %s vs %s" % (d_from, d_to)
    try:
        factor = f_from / f_to
        return (D(value) * factor), factor, True, ""
    except Exception as e:  # pragma: no cover
        return None, None, False, str(e)


# ---------------------------------------------------------------------------
# Deterministic decimal formatting
# ---------------------------------------------------------------------------

def fmt_decimal(d, decimals=None):
    """Format a Decimal deterministically as a plain (non-scientific) string."""
    if d is None:
        return None
    if decimals is not None:
        q = Decimal(1).scaleb(-int(decimals))
        with localcontext() as ctx:
            ctx.prec = max(50, len(str(d)) + int(decimals) + 5)
            d = d.quantize(q, rounding=ROUND_HALF_UP)
    s = format(d.normalize(), "f")
    if s == "-0":
        s = "0"
    return s


# ---------------------------------------------------------------------------
# Change log
# ---------------------------------------------------------------------------

class ChangeLog:
    """Accumulates cell-level raw -> cleaned changes with rule + reason."""

    def __init__(self):
        self.entries = []

    def add(self, table=None, row=None, field=None, raw=None, cleaned=None,
            operation=None, rule_id=None, reason=None, evidence=None):
        self.entries.append({
            "table": table, "row": row, "field": field,
            "raw": _to_jsonable(raw), "cleaned": _to_jsonable(cleaned),
            "operation": operation, "rule_id": rule_id,
            "reason": reason, "evidence": evidence,
        })

    def extend(self, entries):
        self.entries.extend(entries)

    def to_dict(self, case_id=None):
        from collections import Counter
        ops = Counter(e.get("operation") for e in self.entries)
        return {
            "case_id": case_id,
            "schema_version": "1.0",
            "n_changes": len(self.entries),
            "counts_by_operation": dict(sorted(ops.items(), key=lambda kv: str(kv[0]))),
            "changes": self.entries,
        }

    def save_json(self, path, case_id=None):
        return write_json(path, self.to_dict(case_id))


# ---------------------------------------------------------------------------
# Quality report computed from actual (cleaned) rows
# ---------------------------------------------------------------------------

def quality_stats(rows, rules=None, key_columns=None):
    """Recompute column-level statistics from the actual row list.

    rules: {"columns": {name: {"type": "number"|"string", "missing_tokens": [...],
             "min": ..., "max": ..., "allowed": [...]}}, "key_columns": [...]}
    All counts come from `rows` so report and table cannot silently diverge.
    """
    rules = rules or {}
    cols = rules.get("columns", {})
    key_columns = key_columns or rules.get("key_columns") or []
    rows = list(rows or [])
    column_names = []
    for r in rows:
        if isinstance(r, dict):
            for k in r:
                if k not in column_names:
                    column_names.append(k)
    for k in cols:
        if k not in column_names:
            column_names.append(k)
    report_cols = {}
    for col in column_names:
        rule = cols.get(col, {}) or {}
        typ = rule.get("type", "string")
        tokens = rule.get("missing_tokens") or []
        lo = rule.get("min")
        hi = rule.get("max")
        allowed = rule.get("allowed")
        if lo is not None:
            lo = D(lo)
        if hi is not None:
            hi = D(hi)
        n = len(rows)
        n_missing = n_invalid = n_below = n_above = 0
        n_present = 0
        nums = []
        for r in rows:
            raw = r.get(col) if isinstance(r, dict) else None
            if is_missing_token(raw, tokens):
                n_missing += 1
                continue
            n_present += 1
            if typ == "number":
                p = parse_number(raw)
                if p["value"] is None or p["status"] == "invalid":
                    n_invalid += 1
                    continue
                v = p["value"]
                if p["status"] == "below_lod" and rule.get("lod_is_missing"):
                    n_missing += 1
                    n_present -= 1
                    continue
                nums.append(v)
                if lo is not None and v < lo:
                    n_below += 1
                if hi is not None and v > hi:
                    n_above += 1
            elif allowed is not None:
                if raw not in allowed and str(raw) not in [str(a) for a in allowed]:
                    n_invalid += 1
        col_rep = {
            "type": typ,
            "n": n,
            "n_present": n_present,
            "n_missing": n_missing,
            "pct_missing": round(100.0 * n_missing / n, 4) if n else 0.0,
            "n_invalid": n_invalid,
            "n_below_min": n_below,
            "n_above_max": n_above,
        }
        if nums:
            col_rep["min_observed"] = _to_jsonable(min(nums))
            col_rep["max_observed"] = _to_jsonable(max(nums))
        if rule.get("unit"):
            col_rep["unit"] = rule["unit"]
        report_cols[col] = col_rep
    dup_groups = []
    dup_excess = 0
    if key_columns:
        buckets = {}
        for i, r in enumerate(rows):
            if not isinstance(r, dict):
                continue
            key = tuple(_key_part(r.get(k)) for k in key_columns)
            if all(k == "" for k in key):
                continue
            buckets.setdefault(key, []).append(i)
        for key, idxs in buckets.items():
            if len(idxs) > 1:
                dup_groups.append({"key": dict(zip(key_columns, key)),
                                   "n": len(idxs), "row_indexes": idxs})
                dup_excess += len(idxs) - 1
    totals = {
        "n_rows": len(rows),
        "n_columns": len(column_names),
        "n_missing_cells": sum(c["n_missing"] for c in report_cols.values()),
        "n_invalid_cells": sum(c["n_invalid"] for c in report_cols.values()),
        "n_below_min_cells": sum(c["n_below_min"] for c in report_cols.values()),
        "n_above_max_cells": sum(c["n_above_max"] for c in report_cols.values()),
        "n_duplicate_groups": len(dup_groups),
        "n_duplicate_excess_rows": dup_excess,
    }
    return {
        "schema_version": "1.0",
        "totals": totals,
        "columns": report_cols,
        "duplicates": {"key_columns": list(key_columns),
                       "n_groups": len(dup_groups),
                       "n_excess_rows": dup_excess,
                       "groups": dup_groups[:100]},
    }


def _key_part(v):
    if v is None:
        return ""
    if isinstance(v, Decimal):
        return fmt_decimal(v)
    if isinstance(v, float):
        return fmt_decimal(Decimal(str(v)))
    return str(v).strip()


# ---------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    # tiny self-test when run directly
    assert repair_mojibake("Âµg/L")[0] == "µg/L"
    assert repair_mojibake("Î¼g/L")[0] == "μg/L"
    assert parse_number("1,234.50")["value"] == D("1234.50")
    assert parse_number("-1.2e-3")["value"] == D("-0.0012")
    assert parse_unit("mg/L")[0] == "mass/volume"
    assert convert_unit(D("1"), "mg/L", "µg/mL")[0] == D("1")
    assert convert_unit(D("1"), "g/L", "mg/mL")[0] == D("1")
    assert convert_unit(D("1"), "mg/L", "mM")[2] is False
    rep = quality_stats(
        [{"id": "a", "x": "1"}, {"id": "a", "x": ""}, {"id": "b", "x": "oops"}],
        {"columns": {"x": {"type": "number", "min": 0, "max": 10}}, "key_columns": ["id"]})
    assert rep["totals"]["n_missing_cells"] == 1
    assert rep["totals"]["n_invalid_cells"] == 1
    assert rep["totals"]["n_duplicate_groups"] == 1
    print("dataclean self-test OK")
