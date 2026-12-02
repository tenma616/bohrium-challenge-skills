#!/usr/bin/env python3
"""Preservation and ledger checker for academic-polish-minimal (stdlib only).

Proves that a polish pass did not move what must not move, and that every
changed sentence is accounted for in the ledger.

Exit codes: 0 = all checks pass, 1 = at least one violation, 2 = bad usage.
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

CITATION_PATTERNS = [
    re.compile(r"\[[0-9][0-9,\-\u2013\s]*\]"),
    re.compile(r"\((?:[A-Z][A-Za-z\-]+(?:\s+et\s+al\.)?(?:\s*(?:&|and)\s*[A-Z][A-Za-z\-]+)?),?\s*\d{4}[a-z]?\)"),
]

XREF_PATTERN = re.compile(
    r"(?i)\b(?:fig(?:ure)?s?\.?|tables?|tab\.?|eq(?:uation)?s?\.?)\s*\(?\d+[A-Za-z]?"
    r"|(?:图|表|式)\s*\(?\d+[A-Za-z]?"
)

NUMBER_PATTERN = re.compile(r"(?<![\w.])[0-9]+(?:[.,][0-9]+)?")

UNITS = [
    "%", "\u2030", "\u00b0C", "mg", "g", "kg", "\u03bcg", "\u00b5g", "ng",
    "mL", "L", "\u03bcL", "\u00b5L", "mM", "\u03bcM", "\u00b5M", "nM", "nm",
    "\u03bcm", "\u00b5m", "mm", "cm", "km", "s", "min", "h", "d", "Da", "kDa",
    "bp", "kb", "Hz", "kHz", "MHz", "GHz", "mol", "mmol", "\u03bcmol",
    "\u00b5mol", "umol", "U", "IU", "rpm", "\u00d7", "x",
]
UNIT_PATTERN = re.compile(
    r"(?<![\w.])([0-9]+(?:[.,][0-9]+)?)\s*(" + "|".join(re.escape(u) for u in UNITS) + r")\b"
)

HEDGES = [
    "may", "might", "could", "would", "suggest", "suggests", "suggested",
    "indicate", "indicates", "appear", "appears", "likely", "possibly",
    "probably", "tend", "tends", "seems", "seem", "consistent", "approximately",
    "\u53ef\u80fd", "\u6216\u8bb8", "\u4e5f\u8bb8", "\u63a8\u6d4b", "\u63d0\u793a",
    "\u8868\u660e", "\u4f3c\u4e4e", "\u5927\u81f4", "\u503e\u5411\u4e8e", "\u521d\u6b65",
]
HEDGE_PATTERN = re.compile(
    r"(?i)\b(?:" + "|".join(re.escape(h) for h in HEDGES[:18]) + r")\b"
    + r"|" + "|".join(re.escape(h) for h in HEDGES[18:])
)

ABBR_STOP = {"A", "I", "OK", "AI", "NO", "YES", "TODO", "NOTE", "N", "ID"}


def read(path: Path) -> str:
    return unicodedata.normalize("NFC", path.read_text(encoding="utf-8-sig", errors="replace"))


def norm_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def numbers(text: str) -> Counter:
    return Counter(m.group(0).replace(",", "") for m in NUMBER_PATTERN.finditer(text))


def unit_pairs(text: str) -> Counter:
    return Counter((m.group(1).replace(",", ""), m.group(2)) for m in UNIT_PATTERN.finditer(text))


def citations(text: str) -> Counter:
    found = []
    for pattern in CITATION_PATTERNS:
        found.extend(m.group(0) for m in pattern.finditer(text))
    return Counter(norm_ws(item) for item in found)


def xrefs(text: str) -> Counter:
    return Counter(norm_ws(m.group(0)) for m in XREF_PATTERN.finditer(text))


HEDGE_LEMMA = {
    "suggests": "suggest", "suggested": "suggest", "suggesting": "suggest",
    "indicates": "indicate", "indicated": "indicate", "indicating": "indicate",
    "appears": "appear", "appeared": "appear", "appearing": "appear",
    "tends": "tend", "tended": "tend", "tending": "tend",
    "seems": "seem", "seemed": "seem", "seeming": "seem",
    "could": "can", "would": "will", "might": "may",
}


def hedges(text: str) -> Counter:
    counts = Counter()
    for match in HEDGE_PATTERN.finditer(text):
        surface = match.group(0).lower()
        counts[HEDGE_LEMMA.get(surface, surface)] += 1
    return counts


def abbreviations(text: str) -> set:
    return {m.group(0) for m in re.finditer(r"\b[A-Z]{2,6}\b", text)} - ABBR_STOP


def headings(text: str) -> list:
    return [line.strip() for line in text.splitlines() if line.lstrip().startswith("#")]


ABBREV_PROTECT = [
    "Fig.", "Figs.", "Eq.", "Eqs.", "Tab.", "et al.", "e.g.", "i.e.",
    "vs.", "cf.", "No.", "Ref.", "Refs.",
]


def split_sentences(text: str) -> list:
    guarded = text
    for index, token in enumerate(ABBREV_PROTECT):
        guarded = guarded.replace(token, f"\u0001{index}\u0001")
    parts = re.split(r"(?<=[.!?\u3002\uff01\uff1f])\s+|\n{2,}", guarded)
    restored = []
    for part in parts:
        for index, token in enumerate(ABBREV_PROTECT):
            part = part.replace(f"\u0001{index}\u0001", token)
        restored.append(part)
    return [p for p in (norm_ws(item) for item in restored) if p]


def compare_counter(name: str, before: Counter, after: Counter, failures: list, limit: int = 12) -> dict:
    missing = sorted((before - after).elements())[:limit]
    added = sorted((after - before).elements())[:limit]
    ok = not missing and not added
    if not ok:
        failures.append({
            "check": name,
            "missing": missing,
            "added": added,
        })
    return {"ok": ok, "missing": missing, "added": added}


def load_ledger(path: Path, failures: list) -> list:
    rows = []
    if not path.exists():
        failures.append({"check": "ledger", "error": f"ledger not found: {path}"})
        return rows
    for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            failures.append({"check": "ledger", "error": f"line {lineno}: {exc}"})
            continue
        missing = [k for k in ("id", "original", "revised", "type", "reason") if not row.get(k)]
        if missing:
            failures.append({"check": "ledger", "error": f"line {lineno}: missing {missing}"})
            continue
        if row.get("protected_tokens_touched"):
            failures.append({
                "check": "ledger",
                "error": f"row {row['id']}: protected tokens touched: {row['protected_tokens_touched']}",
            })
        rows.append(row)
    return rows


def changed_sentences(original: str, polished: str) -> list:
    a = split_sentences(original)
    b = split_sentences(polished)
    matcher = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    changed = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        left, right = a[i1:i2], b[j1:j2]
        if len(left) == len(right):
            for old, new in zip(left, right):
                changed.append({"tag": tag, "original": [old], "revised": [new]})
        else:
            changed.append({"tag": tag, "original": left, "revised": right})
    return changed


def check(original_path: Path, polished_path: Path, ledger_path: Path) -> dict:
    original = read(original_path)
    polished = read(polished_path)
    failures: list = []

    checks = {
        "numbers": compare_counter("numbers", numbers(original), numbers(polished), failures),
        "units": compare_counter("units", unit_pairs(original), unit_pairs(polished), failures),
        "citations": compare_counter("citations", citations(original), citations(polished), failures),
        "cross_references": compare_counter("cross_references", xrefs(original), xrefs(polished), failures),
        "hedges": compare_counter("hedges", hedges(original), hedges(polished), failures),
    }

    abbr_before, abbr_after = abbreviations(original), abbreviations(polished)
    abbr_ok = abbr_before == abbr_after
    if not abbr_ok:
        failures.append({
            "check": "abbreviations",
            "missing": sorted(abbr_before - abbr_after),
            "added": sorted(abbr_after - abbr_before),
        })
    checks["abbreviations"] = {
        "ok": abbr_ok,
        "missing": sorted(abbr_before - abbr_after),
        "added": sorted(abbr_after - abbr_before),
    }

    head_before, head_after = headings(original), headings(polished)
    head_ok = head_before == head_after
    if not head_ok:
        failures.append({"check": "headings", "before": head_before, "after": head_after})
    checks["headings"] = {"ok": head_ok}

    rows = load_ledger(ledger_path, failures)
    ledger_ok = bool(rows) or not failures
    originals = {norm_ws(row["original"]) for row in rows}
    revised = {norm_ws(row["revised"]) for row in rows}
    flat_original = norm_ws(original)
    flat_polished = norm_ws(polished)

    bad_originals = [row["id"] for row in rows if norm_ws(row["original"]) not in flat_original]
    bad_revised = [row["id"] for row in rows if norm_ws(row["revised"]) not in flat_polished]
    if bad_originals:
        failures.append({"check": "ledger", "error": "original text not found in input", "rows": bad_originals})
        ledger_ok = False
    if bad_revised:
        failures.append({"check": "ledger", "error": "revised text not found in output", "rows": bad_revised})
        ledger_ok = False

    diffs = changed_sentences(original, polished)
    uncovered = []
    for diff in diffs:
        for sentence in diff["original"] or [""]:
            if not sentence:
                continue
            if not any(sentence == item or sentence in item or item in sentence for item in originals):
                uncovered.append(sentence[:160])
    if uncovered:
        failures.append({"check": "ledger_coverage", "changed_but_not_logged": uncovered[:10], "count": len(uncovered)})
        ledger_ok = False
    checks["ledger"] = {
        "ok": ledger_ok,
        "rows": len(rows),
        "changed_sentences": len(diffs),
        "uncovered": uncovered[:10],
    }

    return {
        "ok": not failures,
        "checks": checks,
        "failures": failures,
        "stats": {
            "original_chars": len(original),
            "polished_chars": len(polished),
            "sentences_original": len(split_sentences(original)),
            "sentences_polished": len(split_sentences(polished)),
            "changed_sentences": len(diffs),
        },
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Check that a polish pass preserved protected content.")
    parser.add_argument("--original", required=True, type=Path)
    parser.add_argument("--polished", required=True, type=Path)
    parser.add_argument("--ledger", required=True, type=Path)
    parser.add_argument("--json", type=Path, default=None, help="write the full report here")
    args = parser.parse_args(argv)

    for path in (args.original, args.polished):
        if not path.exists():
            print(f"error: not found: {path}", file=sys.stderr)
            return 2

    report = check(args.original, args.polished, args.ledger)

    if args.json:
        args.json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    stats = report["stats"]
    print(f"preservation: {'PASS' if report['ok'] else 'FAIL'}")
    print(f"  sentences: {stats['sentences_original']} -> {stats['sentences_polished']}, "
          f"changed: {stats['changed_sentences']}")
    for name, item in report["checks"].items():
        print(f"  {name:<18} {'ok' if item['ok'] else 'FAIL'}")
    for failure in report["failures"]:
        print(f"  ! {failure['check']}: "
              f"{ {k: v for k, v in failure.items() if k != 'check'} }")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
