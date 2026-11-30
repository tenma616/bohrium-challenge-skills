"""Shared helpers for the methods/experiments writer.

Standard library only. Everything here is deterministic: no clock reads, no
randomness, no network. The same input bytes always give the same output bytes,
which is what makes the self-checks and the A/B comparison reproducible.
"""

from __future__ import annotations

import hashlib
import json
import os
import re

MAX_FILE_BYTES = 2_000_000
MAX_FILES = 400
MAX_TEXT_TOTAL = 8_000_000

# ---------------------------------------------------------------------------
# Files
# ---------------------------------------------------------------------------

SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "__pycache__",
    "node_modules",
    ".pytest_cache",
    ".venv",
    ".idea",
    ".mypy_cache",
}


def read_text(path, max_bytes=MAX_FILE_BYTES):
    """Read a UTF-8 text file, tolerating BOMs and undecodable bytes."""
    try:
        with open(path, "rb") as fh:
            raw = fh.read(max_bytes + 1)
    except OSError:
        return ""
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    return raw.decode("utf-8", errors="replace")


def is_binary(raw):
    if not raw:
        return False
    return b"\x00" in raw[:4096]


def relpath(path, root):
    return os.path.relpath(path, root).replace("\\", "/")


def iter_files(root):
    """Yield text-ish files under *root*, sorted, with bounded count/size."""
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith("."))
        for name in sorted(filenames):
            if name.startswith("."):
                continue
            found.append(os.path.join(dirpath, name))
            if len(found) >= MAX_FILES:
                return found
    return found


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()


def stable_json(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=False) + "\n"


def write_text(path, text):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


# ---------------------------------------------------------------------------
# Provenance
# ---------------------------------------------------------------------------


def prov(file, line=None, quote=None, path=None):
    """A provenance record: file + line (or config path) + short quote."""
    out = {"file": str(file)}
    if line is not None:
        try:
            out["line"] = int(line)
        except (TypeError, ValueError):
            pass
    if path:
        out["path"] = str(path)
    if quote:
        out["quote"] = clean_quote(quote)
    return out


def clean_quote(text, limit=200):
    text = re.sub(r"\s+", " ", str(text)).strip()
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return text


def find_line(text, needle, start=0, occurrence=0):
    """1-based line number of the n-th occurrence of *needle*, or None."""
    if not needle:
        return None
    seen = -1
    pos = max(0, start)
    while True:
        pos = text.find(needle, pos)
        if pos < 0:
            return None
        seen += 1
        if seen >= occurrence:
            return text.count("\n", 0, pos) + 1
        pos += max(1, len(needle))


def line_text(text, line_no):
    lines = text.splitlines()
    if 1 <= line_no <= len(lines):
        return lines[line_no - 1]
    return ""


def prov_for(text, file, needle, path=None):
    """Convenience: line-anchored provenance for the first occurrence."""
    ln = find_line(text, needle)
    return prov(file, ln, needle, path)


# ---------------------------------------------------------------------------
# Numbers
# ---------------------------------------------------------------------------

# A number token: standalone 12, 3.5, 3e-4, -0.01, 84.12 %, 11.2M, 0.5‰.
# Dates (2026-03-02) are deliberately not split into three tokens.
NUM_RE = re.compile(
    r"(?<![\w.])[-+]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][-+]?\d+)?"
    r"(?:%|‰|[kKmMbB](?![\w-]))?"
)

MULTIPLIERS = {"k": 1e3, "m": 1e6, "b": 1e9}


def canon_number(token):
    """Canonical float for a number token (percent -> fraction, k/m/b -> scale)."""
    if token is None:
        return None
    t = str(token).strip().replace(" ", "")
    mult = 1.0
    if t.endswith("%"):
        t = t[:-1]
        mult = 0.01
    elif t.endswith("‰"):
        t = t[:-1]
        mult = 0.001
    elif t and t[-1].lower() in MULTIPLIERS and (len(t) > 1 and (t[-2].isdigit() or t[-2] == ".")):
        mult = MULTIPLIERS[t[-1].lower()]
        t = t[:-1]
    try:
        return float(t) * mult
    except ValueError:
        return None


def canon_key(value):
    """Stable string key for numeric comparison (handles 3e-4 vs 0.0003)."""
    if value is None:
        return ""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if abs(number - round(number)) < 1e-12 and abs(number) < 1e15:
        return str(int(round(number)))
    return "%.10g" % number


def numbers_in(text, with_context=False):
    """All numeric tokens in *text* with 1-based line and context."""
    out = []
    for match in NUM_RE.finditer(text):
        token = match.group(0)
        value = canon_number(token)
        if value is None:
            continue
        line_no = text.count("\n", 0, match.start()) + 1
        item = {"token": token, "value": value, "key": canon_key(value), "line": line_no}
        if with_context:
            line_start = text.rfind("\n", 0, match.start()) + 1
            line_end = text.find("\n", match.end())
            if line_end < 0:
                line_end = len(text)
            item["context"] = clean_quote(text[line_start:line_end], 240)
        out.append(item)
    return out


def number_corpus(texts):
    """Set of canonical keys found anywhere in the evidence texts."""
    keys = set()
    for text in texts:
        if not text:
            continue
        for item in numbers_in(text):
            keys.add(item["key"])
    return keys


# ---------------------------------------------------------------------------
# Text shaping (used by the SVG figures and by the checks)
# ---------------------------------------------------------------------------

CJK_RANGES = (
    (0x2E80, 0x9FFF),
    (0xA000, 0xA4CF),
    (0xAC00, 0xD7AF),
    (0xF900, 0xFAFF),
    (0xFE30, 0xFE4F),
    (0xFF00, 0xFFEF),
)


def is_wide(ch):
    code = ord(ch)
    return any(lo <= code <= hi for lo, hi in CJK_RANGES)


def char_width(ch, size):
    if ch == "\t":
        return size * 2.0
    if is_wide(ch):
        return size * 1.0
    if ch == " ":
        return size * 0.30
    if ch in "ilI.,:;'|!":
        return size * 0.28
    if ch in "mwMW":
        return size * 0.86
    if ch.isdigit():
        return size * 0.58
    if ch.isupper():
        return size * 0.66
    return size * 0.53


def text_width(text, size):
    return sum(char_width(ch, size) for ch in str(text))


def wrap_text(text, size, max_width):
    """Greedy wrap; breaks on spaces for latin, anywhere for CJK."""
    text = "" if text is None else str(text)
    if max_width <= 0:
        return [text]
    out = []
    for paragraph in text.split("\n"):
        if paragraph == "":
            out.append("")
            continue
        current = ""
        current_w = 0.0
        last_break = -1
        for ch in paragraph:
            w = char_width(ch, size)
            if current_w + w > max_width and current:
                if last_break > 0 and not is_wide(ch):
                    head, tail = current[:last_break], current[last_break:].strip()
                    out.append(head.rstrip())
                    current = tail
                    current_w = text_width(current, size)
                else:
                    out.append(current.rstrip())
                    current = ""
                    current_w = 0.0
                last_break = -1
            current += ch
            current_w += w
            if ch == " ":
                last_break = len(current)
            elif is_wide(ch):
                last_break = len(current)
        if current.strip():
            out.append(current.rstrip())
    return out or [""]


def truncate_to_width(text, size, max_width):
    if text_width(text, size) <= max_width:
        return text
    out = ""
    for ch in str(text):
        if text_width(out + ch + "…", size) > max_width:
            break
        out += ch
    return out + "…"


# ---------------------------------------------------------------------------
# Language and phrase policy
# ---------------------------------------------------------------------------

FILLER_PATTERNS = [
    "in recent years",
    "it is worth noting",
    "plays a crucial role",
    "plays an important role",
    "with the rapid development",
    "a growing interest",
    "in today's",
    "has attracted much attention",
    "it is well known",
    "needless to say",
]

LIMIT_BOILERPLATE = [
    "may fail in some cases",
    "might fail in some cases",
    "future work should",
    "further investigation is needed",
    "has some limitations",
    "there are some limitations",
    "not perfect",
    "can not be guaranteed",
    "cannot be guaranteed",
]

# Words that make a limitation sentence concrete rather than a slogan.
LIMIT_CONCRETE_MARKERS = [
    "when ",
    "if ",
    "only ",
    "outside ",
    "unseen ",
    "beyond ",
    "below ",
    "above ",
    "single ",
    "one ",
    "no ",
    "not ",
    "without ",
    "does not",
    "cannot",
    "%",
]

ZH_CHARS_RE = re.compile(r"[\u4e00-\u9fff]")


def detect_language(case, task_text=""):
    for key in ("language", "lang", "locale"):
        value = case.get(key)
        if isinstance(value, str):
            low = value.lower()
            if low.startswith(("zh", "cn", "chinese")):
                return "zh"
            if low.startswith(("en", "english")):
                return "en"
    blob = task_text or ""
    if ZH_CHARS_RE.search(blob):
        return "zh"
    title = str(case.get("title", "")) + " " + str(case.get("task", ""))
    if ZH_CHARS_RE.search(title):
        return "zh"
    return "en"


# ---------------------------------------------------------------------------
# Markdown helpers
# ---------------------------------------------------------------------------


def md_table(headers, rows):
    """Render a markdown table; cells are stringified, None -> '—'."""
    def cell(value):
        if value is None or value == "":
            return "—"
        return str(value).replace("|", "\\|").replace("\n", " ")

    lines = ["| " + " | ".join(cell(h) for h in headers) + " |"]
    lines.append("|" + "|".join([" --- "] * len(headers)) + "|")
    for row in rows:
        lines.append("| " + " | ".join(cell(c) for c in row) + " |")
    return "\n".join(lines)


def strip_markdown(text):
    text = re.sub(r"`[^`]*`", " ", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[*_#>|]+", " ", text)
    return text


def slug(text, fallback="item"):
    out = re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")
    return out or fallback


def clip(text, limit=400):
    text = "" if text is None else str(text)
    return text if len(text) <= limit else text[: limit - 1] + "…"
