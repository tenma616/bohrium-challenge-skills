"""Tiny SVG builder used by :mod:`figures`.

Standard library only.  Every attribute is inline (no ``<style>`` element, no
external asset, no web font), so each file renders identically in a browser,
in a headless screenshot and in an HTML preview.  Text width is measured with
:func:`common.text_width`, which knows that CJK glyphs are one em wide; the
layout therefore stays inside the canvas for both English and Chinese cases.
"""

from __future__ import annotations

import hashlib
from xml.sax.saxutils import escape

import common

FONT = "-apple-system,Segoe UI,Helvetica,Arial"
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"

INK = "#1f2937"
MUTED = "#5b6673"
FAINT = "#8a949f"
RULE = "#dfe4ea"
PAPER = "#ffffff"
WASH = "#f7f9fb"
ACCENT = "#123b5d"
BLUE = "#1d4ed8"
GREEN = "#1c7c4a"
GREEN_BG = "#e9f7ef"
AMBER = "#a35f00"
AMBER_BG = "#fff6e2"
RED = "#b42318"
RED_BG = "#fdeceb"
SLATE_BG = "#eef2f7"

ARROW_DEFS = (
    '<defs>'
    '<marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
    'markerHeight="7" orient="auto-start-reverse">'
    '<path d="M 0 0 L 10 5 L 0 10 z" fill="#7a8794"/></marker>'
    '<marker id="arrow-dark" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
    'markerHeight="7" orient="auto-start-reverse">'
    '<path d="M 0 0 L 10 5 L 0 10 z" fill="#123b5d"/></marker>'
    '</defs>'
)


def esc(text):
    return escape("" if text is None else str(text), {'"': "&quot;"})


def _num(value):
    """Format a coordinate without trailing zero noise."""
    if isinstance(value, int):
        return str(value)
    return ("%.2f" % float(value)).rstrip("0").rstrip(".")


class Canvas:
    """Accumulates SVG elements, then renders a titled, footered document."""

    def __init__(self, width):
        self.width = int(width)
        self.parts = []

    # -- primitives ----------------------------------------------------
    def add(self, markup):
        self.parts.append(markup)
        return self

    def rect(self, x, y, w, h, fill="none", stroke="none", sw=1.0, rx=0, opacity=None, dash=None):
        attrs = ['x="%s"' % _num(x), 'y="%s"' % _num(y), 'width="%s"' % _num(w), 'height="%s"' % _num(h)]
        if fill and fill != "none":
            attrs.append('fill="%s"' % fill)
        else:
            attrs.append('fill="none"')
        if stroke and stroke != "none":
            attrs.append('stroke="%s"' % stroke)
            attrs.append('stroke-width="%s"' % _num(sw))
            if dash:
                attrs.append('stroke-dasharray="%s"' % dash)
        if rx:
            attrs.append('rx="%s"' % _num(rx))
        if opacity is not None:
            attrs.append('fill-opacity="%s"' % _num(opacity))
        self.parts.append("<rect %s/>" % " ".join(attrs))
        return self

    def line(self, x1, y1, x2, y2, stroke=RULE, sw=1.0, dash=None, opacity=None):
        attrs = [
            'x1="%s"' % _num(x1), 'y1="%s"' % _num(y1),
            'x2="%s"' % _num(x2), 'y2="%s"' % _num(y2),
            'stroke="%s"' % stroke, 'stroke-width="%s"' % _num(sw),
        ]
        if dash:
            attrs.append('stroke-dasharray="%s"' % dash)
        if opacity is not None:
            attrs.append('stroke-opacity="%s"' % _num(opacity))
        self.parts.append("<line %s/>" % " ".join(attrs))
        return self

    def circle(self, cx, cy, r, fill="none", stroke="none", sw=1.0):
        attrs = ['cx="%s"' % _num(cx), 'cy="%s"' % _num(cy), 'r="%s"' % _num(r), 'fill="%s"' % fill]
        if stroke and stroke != "none":
            attrs.append('stroke="%s"' % stroke)
            attrs.append('stroke-width="%s"' % _num(sw))
        self.parts.append("<circle %s/>" % " ".join(attrs))
        return self

    def path(self, d, fill="none", stroke=ACCENT, sw=1.6, marker=None, opacity=None, dash=None):
        attrs = ['d="%s"' % d, 'fill="%s"' % fill]
        if stroke and stroke != "none":
            attrs.append('stroke="%s"' % stroke)
            attrs.append('stroke-width="%s"' % _num(sw))
        if marker:
            attrs.append('marker-end="url(#%s)"' % marker)
        if opacity is not None:
            attrs.append('stroke-opacity="%s"' % _num(opacity))
        if dash:
            attrs.append('stroke-dasharray="%s"' % dash)
        self.parts.append("<path %s/>" % " ".join(attrs))
        return self

    def text(self, x, y, value, size=14, fill=INK, weight="normal", anchor="start",
             family=FONT, opacity=None, letter_spacing=None):
        attrs = [
            'x="%s"' % _num(x), 'y="%s"' % _num(y),
            'font-family="%s"' % family, 'font-size="%s"' % _num(size),
            'fill="%s"' % fill,
        ]
        if weight != "normal":
            attrs.append('font-weight="%s"' % weight)
        if anchor != "start":
            attrs.append('text-anchor="%s"' % anchor)
        if opacity is not None:
            attrs.append('fill-opacity="%s"' % _num(opacity))
        if letter_spacing:
            attrs.append('letter-spacing="%s"' % _num(letter_spacing))
        self.parts.append("<text %s>%s</text>" % (" ".join(attrs), esc(value)))
        return self

    def block(self, x, y, lines, size=13, line_height=None, fill=MUTED, weight="normal",
              anchor="start", family=FONT):
        """Draw wrapped lines; returns the y coordinate after the last line."""
        line_height = line_height or round(size * 1.45, 1)
        cursor = y
        for line in lines:
            self.text(x, cursor, line, size=size, fill=fill, weight=weight, anchor=anchor, family=family)
            cursor += line_height
        return cursor

    def badge(self, x, y, w, h, label, size=12, fill=SLATE_BG, ink=MUTED, stroke="none"):
        self.rect(x, y, w, h, fill=fill, stroke=stroke, sw=1, rx=h / 2.0)
        self.text(x + w / 2.0, y + h / 2.0 + size * 0.36, label, size=size, fill=ink, anchor="middle")
        return self

    # -- document ------------------------------------------------------
    def document(self, height, title, subtitle, footer, legend=(), legend_y=None, accent=ACCENT):
        head = []
        head.append(
            '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" '
            'role="img" aria-label="%s">' % (self.width, int(height), self.width, int(height), esc(title))
        )
        head.append(ARROW_DEFS)
        head.append('<rect x="0" y="0" width="%d" height="%d" fill="%s"/>' % (self.width, int(height), PAPER))
        head.append('<rect x="0" y="0" width="%d" height="6" fill="%s"/>' % (self.width, accent))
        body = []
        body.append(
            '<text x="56" y="54" font-family="%s" font-size="27" font-weight="700" fill="%s">%s</text>'
            % (FONT, INK, esc(title))
        )
        subtitle_lines = common.wrap_text(subtitle, 13.5, self.width - 112)
        if len(subtitle_lines) > 2:
            subtitle_lines = subtitle_lines[:2]
        subtitle_y = 82
        for index, line in enumerate(subtitle_lines):
            body.append(
                '<text x="56" y="%s" font-family="%s" font-size="13.5" fill="%s">%s</text>'
                % (_num(subtitle_y + index * 17), FONT, MUTED, esc(line))
            )
        default_legend_y = 112 + max(0, len(subtitle_lines) - 1) * 17
        if legend:
            body.append(self._legend(legend, legend_y if legend_y is not None and legend_y >= default_legend_y else default_legend_y))
        foot_y = int(height) - 30
        body.append(self._footer(foot_y, footer))
        return "\n".join(head + body + self.parts + ["</svg>"]) + "\n"

    def _legend(self, items, y):
        parts = []
        x = 56
        for color, label in items:
            parts.append(
                '<rect x="%s" y="%s" width="12" height="12" rx="3" fill="%s"/>'
                % (_num(x), _num(y - 10), color)
            )
            parts.append(
                '<text x="%s" y="%s" font-family="%s" font-size="12.5" fill="%s">%s</text>'
                % (_num(x + 18), _num(y), FONT, MUTED, esc(label))
            )
            x += 30 + common.text_width(str(label), 12.5)
        return "".join(parts)

    def _footer(self, y, text):
        return (
            '<line x1="56" y1="%s" x2="%d" y2="%s" stroke="%s" stroke-width="1"/>'
            '<text x="56" y="%s" font-family="%s" font-size="11.5" fill="%s">%s</text>'
            '<text x="%d" y="%s" font-family="%s" font-size="11.5" fill="%s" text-anchor="end">'
            'methods-experiments-writer · deterministic, standard-library render</text>'
            % (
                _num(y - 14), self.width - 56, _num(y - 14), RULE,
                _num(y), FONT, FAINT, esc(text),
                self.width - 56, _num(y), FONT, FAINT,
            )
        )


def source_digest(materials_state):
    """Stable short digest of the material texts, used in every footer."""
    hasher = hashlib.sha256()
    for entry in materials_state.get("files") or []:
        hasher.update(str(entry.get("rel") or "").encode("utf-8"))
        hasher.update(b"\0")
    texts = materials_state.get("texts") or {}
    for rel in sorted(texts):
        hasher.update(str(rel).encode("utf-8"))
        hasher.update(b"\0")
        hasher.update(str(texts[rel])[:4000].encode("utf-8", "replace"))
        hasher.update(b"\1")
    return hasher.hexdigest()[:12]


def count_files(materials_state):
    return len(materials_state.get("files") or [])


def wrap(value, size, width, limit=None):
    """Wrap text with a hard cap on the number of returned lines."""
    lines = common.wrap_text(value, size, width)
    if limit and len(lines) > limit:
        lines = lines[:limit]
        lines[-1] = common.truncate_to_width(lines[-1] + " …", size, width)
    return lines


def join_values(values, limit=4):
    """Render a list of values as a compact comma list."""
    if not isinstance(values, (list, tuple)):
        return str(values)
    shown = [str(value) for value in list(values)[:limit]]
    if len(list(values)) > limit:
        shown.append("…")
    return ", ".join(shown)
