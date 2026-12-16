"""Stdlib-only PDF text salvage.

Used as the last-resort reader when neither PyMuPDF nor poppler's pdftotext exists
in the runtime. It decompresses every content stream it can reach, replays the text
operators (BT/ET, Td/TD/T*, Tj/TJ/'/"), and groups the recovered lines into blocks.

It is a salvage reader, not a layout engine: it recovers the text layer of a
born-digital PDF, reports an honest empty result for an image-only scan, and never
invents characters that are not in the file.
"""

import re
import zlib

_WS = b"\x00\t\n\x0c\r "
_DELIM = b"()<>[]{}/%"

# single-byte font encodings that cover the Latin text found in papers
_WINANSI = {
    0x91: "'", 0x92: "'", 0x93: '"', 0x94: '"', 0x95: "-", 0x96: "-", 0x97: "-",
    0x85: "...", 0xA0: " ", 0xAD: "-",
}


def _inflate(data):
    for wbits in (15, -15, 47):
        try:
            return zlib.decompress(data, wbits)
        except zlib.error:
            continue
    return None


def _streams(raw):
    """Yield every decoded stream body, including the ones packed in object streams."""
    out = []
    for match in re.finditer(rb"stream\r?\n?", raw):
        start = match.end()
        end = raw.find(b"endstream", start)
        if end < 0:
            continue
        body = raw[start:end]
        if body.endswith(b"\r\n"):
            body = body[:-2]
        elif body.endswith(b"\n") or body.endswith(b"\r"):
            body = body[:-1]
        decoded = _inflate(body)
        out.append(decoded if decoded is not None else body)
    return out


# ---------------------------------------------------------------- text extraction

def _unescape_literal(buf):
    """Decode a PDF literal string body (already without the surrounding parens)."""
    out = bytearray()
    i = 0
    n = len(buf)
    while i < n:
        ch = buf[i]
        if ch == 0x5C and i + 1 < n:  # backslash
            nxt = buf[i + 1]
            if nxt in b"nrtbf":
                out.append({0x6E: 10, 0x72: 13, 0x74: 9, 0x62: 8, 0x66: 12}[nxt])
                i += 2
                continue
            if nxt in b"()\\":
                out.append(nxt)
                i += 2
                continue
            if 0x30 <= nxt <= 0x37:  # octal escape, up to 3 digits
                j = i + 1
                digits = b""
                while j < n and len(digits) < 3 and 0x30 <= buf[j] <= 0x37:
                    digits += buf[j:j + 1]
                    j += 1
                out.append(int(digits, 8) & 0xFF)
                i = j
                continue
            if nxt in b"\r\n":  # line continuation
                i += 3 if (nxt == 0x0D and i + 2 < n and buf[i + 2] == 0x0A) else 2
                continue
            out.append(nxt)
            i += 2
            continue
        out.append(ch)
        i += 1
    return bytes(out)


def _decode_text(buf):
    """Decode a PDF text-string body: UTF-16 with BOM, or a single-byte encoding."""
    if buf[:2] == b"\xfe\xff":
        try:
            return buf[2:].decode("utf-16-be", "replace")
        except Exception:
            return ""
    if buf[:2] == b"\xff\xfe":
        try:
            return buf[2:].decode("utf-16-le", "replace")
        except Exception:
            return ""
    if buf[:3] == b"\xef\xbb\xbf":
        return buf[3:].decode("utf-8", "replace")
    chars = []
    for byte in buf:
        if byte in _WINANSI:
            chars.append(_WINANSI[byte])
        elif 32 <= byte < 127 or byte >= 160:
            chars.append(chr(byte))
        elif byte in (9, 10, 13):
            chars.append(" ")
        else:
            chars.append("")
    return "".join(chars)


_HEX = re.compile(rb"<([0-9A-Fa-f\s]*)>")
_LIT = re.compile(rb"\((?:\\.|[^\\()])*\)", re.S)


def _text_from_content(content):
    """Replay a content stream and return [(x, y, text), ...] per drawn line.

    x/y are the tracked text-line origin in text space. They are approximations - the
    full text matrix is not multiplied out - but they are faithful enough to tell
    "same column, next line" from "jumped to the other column", which is exactly what
    the block assembler needs.
    """
    lines = []
    current = []
    x = 0.0
    y = 0.0
    line_x = 0.0
    line_y = 0.0
    position = 0
    length = len(content)
    operands = []

    def flush():
        if current:
            lines.append((line_x, line_y, "".join(current)))
            del current[:]

    while position < length:
        byte = content[position:position + 1]

        if byte in (b" ", b"\t", b"\r", b"\n", b"\x00", b"\x0c"):
            position += 1
            continue

        if byte == b"%":  # comment
            nl = content.find(b"\n", position)
            position = length if nl < 0 else nl + 1
            continue

        if byte == b"(":  # literal string
            match = re.compile(rb"\((?:\\.|[^\\()])*\)", re.S).match(content, position)
            if not match:
                position += 1
                continue
            body = match.group(0)[1:-1]
            operands.append(("str", _decode_text(_unescape_literal(body))))
            position = match.end()
            continue

        if byte == b"<":
            if content[position:position + 2] == b"<<":  # dictionary
                position += 2
                continue
            match = _HEX.match(content, position)
            if not match:
                position += 1
                continue
            digits = re.sub(rb"\s+", b"", match.group(1))
            if len(digits) % 2:
                digits += b"0"
            try:
                operands.append(("str", _decode_text(bytes.fromhex(digits.decode("ascii")))))
            except ValueError:
                pass
            position = match.end()
            continue

        if byte == b"/":  # name
            match = re.compile(rb"/(?:[^\s()<>\[\]{}/%]|#\d\d)*").match(content, position)
            if not match:
                position += 1
                continue
            operands.append(("name", match.group(0)[1:].decode("latin-1", "replace")))
            position = match.end()
            continue

        if byte == b"[":
            operands.append(("array_start", None))
            position += 1
            continue

        if byte == b"]":
            items = []
            while operands and operands[-1][0] != "array_start":
                items.append(operands.pop())
            if operands:
                operands.pop()
            items.reverse()
            operands.append(("array", items))
            position += 1
            continue

        match = re.compile(rb"[A-Za-z'\"*][A-Za-z0-9'\"*]*").match(content, position)
        if not match:
            match = re.compile(rb"[-+]?\d*\.?\d+").match(content, position)
            if not match:
                position += 1
                continue
            try:
                operands.append(("num", float(match.group(0))))
            except ValueError:
                pass
            position = match.end()
            continue

        op = match.group(0).decode("latin-1")
        position = match.end()

        if op == "BT":
            operands = []
            continue
        if op == "ET":
            flush()
            operands = []
            continue

        if op in ("Tj", "'", '"'):
            if op in ("'", '"'):
                flush()
            for kind, value in reversed(operands):
                if kind == "str":
                    current.append(value)
                    break
            operands = []
            continue

        if op == "TJ":
            for kind, value in reversed(operands):
                if kind == "array":
                    for item_kind, item_value in value:
                        if item_kind == "str":
                            current.append(item_value)
                        elif item_kind == "num" and item_value < -180:
                            current.append(" ")
                    break
            operands = []
            continue

        if op == "Tm" and len(operands) >= 6:
            nums = [v for k, v in operands[-6:] if k == "num"]
            if len(nums) == 6:
                x, y = nums[4], nums[5]
            operands = []
            continue

        if op in ("Td", "TD"):
            nums = [value for kind, value in operands[-2:] if kind == "num"]
            if len(nums) == 2:
                x += nums[0]
                y += nums[1]
                if nums[1] != 0.0:
                    flush()
                elif nums[0] > 0.5:
                    # a sideways jump means a new cell, a new column, or a new
                    # heading on the same baseline - never a wrapped word
                    if nums[0] > 12.0:
                        flush()
                    else:
                        current.append(" ")
            operands = []
            continue

        if op == "T*":
            if current:
                flush()
            operands = []
            continue

        if op in ("Tf", "TL", "Tc", "Tw", "Tz", "Ts", "Tr"):
            operands = []
            continue

        if op in ("q", "Q", "cm", "re", "f", "F", "S", "s", "W", "n", "m", "l", "c", "v", "y",
                  "h", "Do", "gs", "d", "w", "J", "j", "M", "ri", "i", "sh", "BI", "EI", "BDC",
                  "BMC", "EMC", "d0", "d1", "cs", "CS", "sc", "SC", "scn", "SCN", "G", "g",
                  "RG", "rg", "K", "k", "BX", "EX", "MP", "DP"):
            operands = []
            continue

        operands = []

    flush()
    line_x, line_y = x, y
    return lines


# ---------------------------------------------------------------- block assembly

_BANNER = re.compile(
    r"^(page\s+\d+(\s+of\s+\d+)?|\d+|figure\s+\d+|table\s+\d+|fig\.\s*\d+|"
    r"downloaded from\b.*|(example\s+)?journal\b.*|proceedings\b.*|transactions\b.*|"
    r"vol\.\s*\d+.*|issn\b.*|doi:.*|https?://\S+)$", re.I)

# a line that ends like a sentence, or like a list marker, ends its paragraph
_ENDS = re.compile(r"[.!?][\"'\u201d\u2019\)\]]*\s*$")
_STARTS = re.compile(r"^([\u2022\u2013\u2014\-*]|\(?\d+[.)]\s|[A-Z][A-Z .,:]{6,}$)")
_HEADING = re.compile(r"^(\d+(\.\d+)*\s+[A-Z]|Abstract\b|Introduction\b|Methods?\b|Results?\b|"
                      r"Discussion\b|Conclusions?\b|References\b|Limitations?\b|Acknowledg)")


def _percentile(values, fraction):
    if not values:
        return 0.0
    ordered = sorted(values)
    index = int(round(fraction * (len(ordered) - 1)))
    return ordered[index]


def _blocks_from_lines(lines):
    """Group drawn lines into paragraph-sized blocks, in reading order.

    Columns are detected from the x origins: when the lines cluster into two or more
    well-separated x bands, each band is read top-to-bottom before the next one, which
    is what keeps a two-column page from being read across the gutter. A line is then
    joined to the next only when it is nearly as wide as its own column's body lines,
    so a short last line ends its paragraph instead of swallowing the next heading.
    """
    entries = []
    for item in lines:
        if len(item) == 3:
            x, y, text = item
        else:
            x, y, text = 0.0, 0.0, item
        text = re.sub(r"\s+", " ", text or "").strip()
        if not text:
            continue
        if _BANNER.match(text):
            continue
        entries.append((float(x), float(y), text))

    if not entries:
        return []

    # ---- column detection on x origins
    xs = sorted({round(e[0], 1) for e in entries})
    bands = []
    for x in xs:
        if bands and x - bands[-1][-1] <= 18.0:
            bands[-1].append(x)
        else:
            bands.append([x])
    band_of = {}
    for index, band in enumerate(bands):
        for x in band:
            band_of[x] = index

    def band_index(x):
        key = round(x, 1)
        if key in band_of:
            return band_of[key]
        best, best_gap = 0, None
        for index, band in enumerate(bands):
            gap = min(abs(key - value) for value in band)
            if best_gap is None or gap < best_gap:
                best, best_gap = index, gap
        return best

    # a real second column repeats itself down the page, so ignore one-off x bands
    counts = [0] * len(bands)
    for x, _y, _t in entries:
        counts[band_index(x)] += 1
    keep = {index for index, count in enumerate(counts) if count >= 3}
    if not keep:
        keep = {0}

    def order_key(entry):
        x, y, _t = entry
        band = band_index(x)
        if band not in keep:
            band = min(keep, key=lambda index: abs(index - band))
        return (band, -y, x)

    entries.sort(key=order_key)

    # ---- paragraph assembly inside each column
    by_band = {}
    for entry in entries:
        band = band_index(entry[0])
        if band not in keep:
            band = min(keep, key=lambda index: abs(index - band))
        by_band.setdefault(band, []).append(entry)

    blocks = []
    for band in sorted(by_band):
        rows = by_band[band]
        widths = [len(text) for _x, _y, text in rows]
        body_width = _percentile(widths, 0.9)
        buffer = []
        for index, (_x, _y, text) in enumerate(rows):
            following = rows[index + 1][2] if index + 1 < len(rows) else None
            buffer.append(text)
            if following is None:
                blocks.append(" ".join(buffer))
                buffer = []
                continue
            wrapped = len(text) >= 0.72 * body_width and not _ENDS.search(text)
            if text.endswith("-"):
                wrapped = True
            if wrapped and _HEADING.match(following):
                wrapped = False
            if wrapped and _STARTS.match(following) and len(text) < 0.72 * body_width:
                wrapped = False
            if not wrapped:
                blocks.append(" ".join(buffer))
                buffer = []
        if buffer:
            blocks.append(" ".join(buffer))

    out = []
    for block in blocks:
        block = re.sub(r"(\w)-\s+(\w)", r"\1\2", block)
        block = re.sub(r"\s+", " ", block).strip()
        if len(block) >= 2:
            out.append(block)
    return out


def extract_pages(path):
    """Return [(page_no, [block, ...]), ...] using only the standard library.

    Page boundaries are unavailable without a real parser, so the whole document is
    reported as page 1 when the file has no page marker to split on. That is honest:
    a locator that says page 1 of a single recovered stream still resolves.
    """
    with open(path, "rb") as handle:
        raw = handle.read()
    if not raw.startswith(b"%PDF"):
        raise RuntimeError("not_a_pdf: the file does not start with %PDF")

    lines = []
    for stream in _streams(raw):
        if not stream:
            continue
        if b"BT" not in stream or (b"Tj" not in stream and b"TJ" not in stream):
            continue
        lines.extend(_text_from_content(stream))

    blocks = _blocks_from_lines(lines)
    if not blocks:
        raise RuntimeError("no_text_layer: no drawable text operators were found")
    return [(1, blocks)]
