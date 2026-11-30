"""Protected spans: numbers, units, formulas, citations and cross references.

Translation must not paraphrase these away. Instead of asking the model to keep
them (prompt-level hope), the scheduler replaces each one with a placeholder
token, keeps the mapping, and restores it afterwards. Restoration is verified as
a multiset, so a dropped citation or a mangled unit fails loudly.
"""

import re

from docmodel import normalise

OPEN, CLOSE = "\u27e6", "\u27e7"          # ⟦ ⟧ — not used in scientific text
TOKEN_RE = re.compile(OPEN + r"([A-Z])(\d+)" + CLOSE)

UNITS = (
    "%|‰|‱|°C|°F|°|K|mM|μM|uM|nM|pM|fM|mol/L|mmol/L|μmol/L|mg/mL|μg/mL|ng/mL|pg/mL|"
    "mg/dL|g/dL|mg|g|kg|μg|ng|pg|mL|μL|uL|dL|L|nm|μm|um|mm|cm|m|km|Å|"
    "Hz|kHz|MHz|GHz|THz|s|ms|μs|us|ns|ps|min|h|hr|d|wk|yr|"
    "Da|kDa|MDa|Pa|kPa|MPa|GPa|bar|atm|Torr|psi|"
    "eV|keV|MeV|GeV|TeV|V|mV|kV|mA|μA|A|W|kW|mW|J|kJ|cal|kcal|Wh|kWh|"
    "dBm|dBW|dBc|dB/km|dB/cm|dB/m|dB/Hz|dB|"
    "Ω|kΩ|MΩ|mΩ|mS|μS|pF|nF|μF|mH|μH|Wb|lm|lx|Gy|Sv|Bq|kat|cps|dpi|ppi|fps|"
    "kbps|Mbps|Gbps|rpm|g-force|M|mM|N|kN|pN|nN|T|mT|"
    "wt%|vol%|at%|mol%|ppm|ppb|ppt|cfu|CFU|IU|U/mL|U|S/m|S/cm|mol|mmol|μmol|"
    "bp|kb|Mb|Gb|nt|aa|Å2|Å3|cm-1|cm−1"
)

UNIT_RE = re.compile(r"(?:" + UNITS + r")(?![A-Za-z])")
NUMBER_RE = re.compile(
    r"[-+±−]?\d+(?:[.,]\d+)*\s*[×x]\s*10\s*(?:\^|\*\*)?\s*[-−+]?\d+"
    r"|[-+±−]?\d+(?:[.,]\d+)?\s*[–—-]\s*\d+(?:[.,]\d+)?"
    r"|[-+±−]?\d+(?:[.,]\d+)*")
CITATION_RE = re.compile(
    r"\[\s*\d+(?:\s*[,;–—-]\s*\d+)*\s*\]"
    r"|\([A-Z][A-Za-z'\-]+(?:\s+(?:et\s+al\.?|and\s+[A-Z][A-Za-z'\-]+))?,?\s*\d{4}[a-z]?\)")
FIGREF_RE = re.compile(
    r"(?i)\(\s*(?:Fig(?:ure)?s?|Tab(?:le)?|Eq(?:uation)?s?|Sec(?:tion)?s?|Scheme|"
    r"Algorithm)\.?\s*\(?\d+[A-Za-z]?(?:\s*[–—-]\s*\d+[A-Za-z]?)?\s*\)"
    r"|\b(?:Fig(?:ure)?s?|Tab(?:le)?|Eq(?:uation)?s?|Sec(?:tion)?s?|Scheme|Algorithm)\.?\s*"
    r"\d+[A-Za-z]?(?:\s*[–—-]\s*\d+[A-Za-z]?)?"
    r"|(?:图|表|公式|式|章节)\s*\(?\d+(?:\.\d+)*[）)]?")
FORMULA_RE = re.compile(
    r"\$\$[^$]{1,400}\$\$|\$[^$\n]{1,200}\$"
    r"|\\\([^)]{1,200}\\\)|\\\[[^\]]{1,400}\\\]"
    r"|\\begin\{[A-Za-z*]+\}.*?\\end\{[A-Za-z*]+\}",
    re.S)
URL_RE = re.compile(r"https?://[^\s)>\]]+|10\.\d{4,9}/[-._;()/:A-Za-z0-9]+|[\w.+-]+@[\w-]+\.[\w.-]+")

KIND_CODE = (("formula", "F"), ("citation", "C"), ("figure", "R"),
             ("url", "W"), ("quantity", "N"), ("number", "N"))


MATH_SYMBOLS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
                   "^_{}()[]\\/*+-·×=<>≤≥±′."
                   "αβγδεζηθικλμνξοπρστυφχψωΑΒΓΔΕΖΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩ")


def _equation_spans(text):
    """Spans for inline equations written as plain text (`E = mc^2`)."""
    spans = []
    for match in re.finditer(r"=", text):
        start, end = match.start(), match.end()
        if start > 0 and text[start - 1] == " ":
            start -= 1
        while start > 0 and text[start - 1] in MATH_SYMBOLS and match.start() - start < 40:
            start -= 1
        if end < len(text) and text[end] == " ":
            end += 1
        while end < len(text) and text[end] in MATH_SYMBOLS and end - match.end() < 40:
            end += 1
        while end > match.end() and text[end - 1] == "." and (end == len(text) or text[end].isspace()):
            end -= 1
        left = text[start:match.start()].strip()
        right = text[match.end():end].strip()
        if not left or not right:
            continue
        segment = text[start:end]
        strong = bool(re.search(r"[\^_\\α-ωΑ-Ω]", segment))
        if not strong:
            # only a bare "symbol = number" is worth protecting whole
            if len(segment) > 24 or not re.search(r"\d", right):
                continue
        spans.append((start, end, "formula", segment))
    return spans


def _spans(text):
    """(start, end, kind, raw) for non-overlapping protected spans."""
    taken = []
    for start, end, kind, raw in _equation_spans(text):
        if any(start < t_end and end > t_start for t_start, t_end in taken):
            continue
        taken.append((start, end))
        yield start, end, kind, raw
    for kind, regex in (("formula", FORMULA_RE), ("url", URL_RE), ("citation", CITATION_RE),
                        ("figure", FIGREF_RE)):
        for match in regex.finditer(text):
            start, end = match.span()
            if start == end:
                continue
            if any(start < t_end and end > t_start for t_start, t_end in taken):
                continue
            taken.append((start, end))
            yield start, end, kind, match.group(0)
    # quantities (number + unit) before bare numbers, left to right
    occupied = list(taken)
    for match in NUMBER_RE.finditer(text):
        start, end = match.span()
        if any(start < t_end and end > t_start for t_start, t_end in occupied):
            continue
        tail = text[end:end + 12]
        unit = UNIT_RE.match(tail.lstrip())
        if unit and unit.start() == 0:
            end2 = end + len(tail) - len(tail.lstrip()) + unit.end()
            occupied.append((start, end2))
            yield start, end2, "quantity", text[start:end2]
        else:
            occupied.append((start, end))
            yield start, end, "number", match.group(0)


def _looks_math(text):
    body = text.strip()
    if body.startswith("$") or body.startswith("\\"):
        return True
    if re.search(r"[=^_\\]", body):
        return True
    return text != body  # padded


def protect(text):
    """Replace protected spans with placeholders.

    Returns (masked_text, tokens) where tokens[i] = {kind, raw, token}.
    """
    spans = sorted(_spans(text or ""), key=lambda s: s[0])
    masked = []
    tokens = []
    cursor = 0
    counters = {}
    for start, end, kind, raw in spans:
        if start < cursor:
            continue
        code = dict(KIND_CODE).get(kind, "N")
        counters[code] = counters.get(code, 0) + 1
        token = "%s%s%d%s" % (OPEN, code, counters[code], CLOSE)
        masked.append(text[cursor:start])
        masked.append(token)
        cursor = end
        tokens.append({"kind": kind, "raw": raw, "token": token, "code": code,
                       "index": counters[code]})
    masked.append(text[cursor:])
    return "".join(masked), tokens


def restore(translated, tokens):
    """Put protected spans back and verify every token round-trips exactly once."""
    text = translated or ""
    issues = []
    used = {}
    for match in TOKEN_RE.finditer(text):
        used[match.group(0)] = used.get(match.group(0), 0) + 1
    for token in tokens:
        count = used.get(token["token"], 0)
        if count == 1:
            continue
        if count == 0:
            issues.append({"code": "token_missing", "token": token["token"],
                           "kind": token["kind"], "raw": token["raw"],
                           "message": "protected %s %r is absent from the translation"
                                      % (token["kind"], token["raw"])})
        else:
            issues.append({"code": "token_duplicated", "token": token["token"],
                           "kind": token["kind"], "raw": token["raw"],
                           "message": "protected %s %r appears %d times"
                                      % (token["kind"], token["raw"], count)})
    known = {t["token"] for t in tokens}
    for token_text in used:
        if token_text not in known:
            issues.append({"code": "token_unknown", "token": token_text,
                           "message": "placeholder %s was not produced by this unit"
                                      % token_text})
    for token in tokens:
        text = text.replace(token["token"], token["raw"])
    return text, issues


def placeholders_in(text):
    return [match.group(0) for match in TOKEN_RE.finditer(text or "")]


def audit(source, translated):
    """Compare protected content of source and (restored) translation."""
    issues = []
    src_numbers = _numbers(source)
    dst_numbers = _numbers(translated)
    missing = _multiset_diff(src_numbers, dst_numbers)
    for value, count in missing.items():
        issues.append({"code": "number_missing", "value": value, "count": count,
                       "message": "number %r occurs %d time(s) in the source but fewer times "
                                  "in the translation" % (value, count)})
    src_cites = CITATION_RE.findall(source)
    dst_cites = CITATION_RE.findall(translated)
    for value, count in _multiset_diff([_norm(c) for c in src_cites],
                                       [_norm(c) for c in dst_cites]).items():
        issues.append({"code": "citation_missing", "value": value, "count": count,
                       "message": "citation %r lost" % value})
    src_figs = [_norm(f) for f in FIGREF_RE.findall(source)]
    dst_figs = [_norm(f) for f in FIGREF_RE.findall(translated)]
    for value, count in _multiset_diff(src_figs, dst_figs).items():
        issues.append({"code": "figref_missing", "value": value, "count": count,
                       "message": "figure/table reference %r lost" % value})
    return issues, {"numbers": len(src_numbers), "citations": len(src_cites),
                    "figrefs": len(src_figs)}


def _norm(value):
    return re.sub(r"\s+", "", normalise(value)).lower()


def _numbers(text):
    out = []
    for match in NUMBER_RE.finditer(text or ""):
        raw = match.group(0).replace("−", "-").replace(" ", "")
        try:
            out.append("%.10g" % float(raw.replace(",", ".")) if re.fullmatch(
                r"[-+]?\d+(?:[.,]\d+)*", raw) else raw)
        except ValueError:
            out.append(raw)
    return out


def _multiset_diff(expected, actual):
    remaining = {}
    for value in actual:
        remaining[value] = remaining.get(value, 0) + 1
    diff = {}
    for value in expected:
        if remaining.get(value, 0) > 0:
            remaining[value] -= 1
        else:
            diff[value] = diff.get(value, 0) + 1
    return diff
