"""A deliberately small YAML subset parser.

Supported: comments, nested block mappings, block sequences (including
``- key: value`` items), inline ``[a, b]`` lists, quoted scalars, ints, floats,
bools, null, and literal/folded block scalars. That is enough for experiment
configs without pulling PyYAML into the image.

``parse()`` also returns a dotted-path -> line-number map, so every extracted
parameter can point back at the exact config line that set it.
"""

from __future__ import annotations

import re


class YamlError(ValueError):
    pass


def _strip_comment(line):
    out = []
    quote = None
    escaped = False
    for i, ch in enumerate(line):
        if quote:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\" and quote == '"':
                escaped = True
            elif ch == quote:
                quote = None
            continue
        if ch in "\"'":
            quote = ch
            out.append(ch)
            continue
        if ch == "#" and (i == 0 or line[i - 1] in " \t"):
            break
        out.append(ch)
    return "".join(out)


def _split_pair(content):
    """Split ``key: value`` at the first colon outside quotes."""
    quote = None
    for i, ch in enumerate(content):
        if quote:
            if ch == quote:
                quote = None
            continue
        if ch in "\"'":
            quote = ch
            continue
        if ch == ":":
            return content[:i].strip(), content[i + 1 :].strip()
    return None, None


def _unquote(text):
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        body = text[1:-1]
        if text[0] == '"':
            body = (
                body.replace('\\"', '"')
                .replace("\\n", "\n")
                .replace("\\t", "\t")
                .replace("\\\\", "\\")
            )
        else:
            body = body.replace("''", "'")
        return body
    return text


def _split_inline_list(text):
    body = text.strip()[1:-1].strip()
    if not body:
        return []
    items = []
    quote = None
    current = []
    depth = 0
    for ch in body:
        if quote:
            current.append(ch)
            if ch == quote:
                quote = None
            continue
        if ch in "\"'":
            quote = ch
            current.append(ch)
        elif ch in "[{":
            depth += 1
            current.append(ch)
        elif ch in "]}":
            depth -= 1
            current.append(ch)
        elif ch == "," and depth == 0:
            items.append("".join(current).strip())
            current = []
        else:
            current.append(ch)
    if "".join(current).strip():
        items.append("".join(current).strip())
    return [_parse_scalar(item) for item in items]


def _parse_scalar(text):
    text = text.strip()
    if text == "" or text.lower() in ("null", "~", "none"):
        return None
    if text.lower() in ("true", "false"):
        return text.lower() == "true"
    if text.startswith("[") and text.endswith("]"):
        return _split_inline_list(text)
    if text.startswith("{") and text.endswith("}"):
        inner = text[1:-1].strip()
        out = {}
        if inner:
            for part in inner.split(","):
                key, value = _split_pair(part)
                if key is None:
                    raise YamlError("bad inline mapping: " + text)
                out[_unquote(key)] = _parse_scalar(value or "")
        return out
    if text[:1] in "\"'":
        return _unquote(text)
    if re.fullmatch(r"[-+]?\d+", text):
        try:
            return int(text)
        except ValueError:
            pass
    if re.fullmatch(r"[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?", text):
        try:
            return float(text)
        except ValueError:
            pass
    if text.lower() in ("yes", "no", "on", "off"):
        # Keep these as strings; experiment configs often use them as values.
        return text
    return text


def parse(text):
    """Parse YAML subset. Returns (data, path_lines)."""
    raw_lines = text.splitlines()
    tokens = []  # [indent, content, line_no]
    for line_no, raw in enumerate(raw_lines, start=1):
        stripped = _strip_comment(raw.replace("\t", "    ")).rstrip()
        if not stripped.strip():
            continue
        if stripped.strip() in ("---", "..."):
            continue
        indent = len(stripped) - len(stripped.lstrip(" "))
        tokens.append([indent, stripped.strip(), line_no])

    path_lines = {}
    index = [0]
    total = len(tokens)

    def parse_block(indent, path, first_pair=None):
        """Parse a mapping block; first_pair allows an inline list-item key."""
        result = {}
        if first_pair is not None:
            key, rest, line_no = first_pair
            full = path + "." + key if path else key
            path_lines[full] = line_no
            if rest:
                result[key] = _parse_scalar(rest)
            else:
                result[key] = None
        while index[0] < total:
            ind, content, line_no = tokens[index[0]]
            if ind < indent:
                break
            if ind > indent:
                raise YamlError("unexpected indent at line %d" % line_no)
            if content.startswith("- ") or content == "-":
                break
            key, rest = _split_pair(content)
            if key is None:
                raise YamlError("expected 'key: value' at line %d" % line_no)
            if key.startswith("- "):
                break
            full = path + "." + key if path else key
            path_lines[full] = line_no
            index[0] += 1
            if rest in ("|", ">", "|-", ">-"):
                folded = rest.startswith(">")
                parts = []
                while index[0] < total and tokens[index[0]][0] > ind:
                    parts.append(tokens[index[0]][1])
                    index[0] += 1
                result[key] = (" " if folded else "\n").join(parts)
                continue
            if rest == "":
                if index[0] < total and tokens[index[0]][0] > ind:
                    child_indent = tokens[index[0]][0]
                    if tokens[index[0]][1].startswith("- "):
                        result[key] = parse_sequence(child_indent, full)
                    else:
                        result[key] = parse_block(child_indent, full)
                else:
                    result[key] = None
            else:
                result[key] = _parse_scalar(rest)
        return result

    def parse_sequence(indent, path):
        out = []
        while index[0] < total:
            ind, content, line_no = tokens[index[0]]
            if ind < indent:
                break
            if ind > indent:
                raise YamlError("unexpected indent in list at line %d" % line_no)
            if not (content.startswith("- ") or content == "-"):
                break
            item_path = "%s[%d]" % (path, len(out))
            item = content[1:].strip()
            index[0] += 1
            if item == "":
                if index[0] < total and tokens[index[0]][0] > ind:
                    child_indent = tokens[index[0]][0]
                    if tokens[index[0]][1].startswith("- "):
                        out.append(parse_sequence(child_indent, item_path))
                    else:
                        out.append(parse_block(child_indent, item_path))
                else:
                    out.append(None)
                continue
            key, rest = _split_pair(item)
            if key is not None and key and len(key) <= 64 and not key.startswith(("[", "{")):
                # Keys that follow on their own lines are indented under the
                # item text, i.e. two columns past the dash.
                mapping = parse_block(ind + 2, item_path, first_pair=(key, rest, line_no))
                out.append(mapping)
            else:
                out.append(_parse_scalar(item))
        return out

    if not tokens:
        return {}, {}
    first_indent, first_content, _ = tokens[0]
    if first_content.startswith("- "):
        data = parse_sequence(first_indent, "")
    else:
        key, _ = _split_pair(first_content)
        if key is None:
            # Bare scalar document.
            return _parse_scalar(first_content), {}
        data = parse_block(first_indent, "")
    if index[0] < total:
        ind, content, line_no = tokens[index[0]]
        raise YamlError("trailing content at line %d" % line_no)
    return data, path_lines


def loads(text):
    return parse(text)[0]


def dump(value, indent=0):
    """Minimal YAML dump, used only for documentation snippets and tests."""
    pad = "  " * indent
    if isinstance(value, dict):
        lines = []
        for key, item in value.items():
            if isinstance(item, (dict, list)):
                lines.append("%s%s:" % (pad, key))
                lines.append(dump(item, indent + 1))
            else:
                lines.append("%s%s: %s" % (pad, key, _fmt(item)))
        return "\n".join(lines)
    if isinstance(value, list):
        lines = []
        for item in value:
            if isinstance(item, (dict, list)):
                lines.append("%s-" % pad)
                lines.append(dump(item, indent + 1))
            else:
                lines.append("%s- %s" % (pad, _fmt(item)))
        return "\n".join(lines)
    return pad + _fmt(value)


def _fmt(value):
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)
