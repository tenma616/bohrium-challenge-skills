"""Minimal TriG writer/parser for Nanopublication-shaped documents.

The skill must not depend on rdflib being installed in the evaluation image, so
this module implements exactly the subset of TriG that the exporter emits:

    @prefix p: <iri> .
    <graph> {
      <subject> a <Class> ;
        <predicate> "literal"^^xsd:integer , <other> ;
        .
    }

If rdflib happens to be available the CLI cross-checks with it, but the round
trip that gates a submission is done here, with no optional dependency.
"""

import hashlib
import re

PREFIXES = {
    "np": "http://www.nanopub.org/nschema#",
    "npv": "https://w3id.org/np/local/vocab#",
    "prov": "http://www.w3.org/ns/prov#",
    "dct": "http://purl.org/dc/terms/",
    "pav": "http://purl.org/pav/",
    "npx": "http://purl.org/nanopub/x/",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
    "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
    "foaf": "http://xmlns.com/foaf/0.1/",
}

IRI_RE = re.compile(r"<([^<>\"{}|^`\\\s]*)>")
PNAME_RE = re.compile(r"^([A-Za-z][\w\-]*)!:?(.+)$")


def iri(value):
    return ("iri", value)


def lit(value, datatype=None, lang=None):
    return ("lit", str(value), datatype, lang)


def _escape_literal(text):
    out = []
    for ch in str(text):
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        else:
            out.append(ch)
    return "".join(out)


def _unescape_literal(text):
    out = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "\\" and i + 1 < len(text):
            nxt = text[i + 1]
            mapping = {"n": "\n", "r": "\r", "t": "\t", '"': '"', "\\": "\\"}
            if nxt in mapping:
                out.append(mapping[nxt])
                i += 2
                continue
        out.append(ch)
        i += 1
    return "".join(out)


def _term_to_trig(term, prefixes):
    if isinstance(term, str):
        term = ("iri", term)
    kind = term[0]
    if kind == "iri":
        value = term[1]
        for prefix, base in prefixes.items():
            if value.startswith(base):
                local = value[len(base):]
                if local and re.fullmatch(r"[A-Za-z_][\w\-.]*", local):
                    return f"{prefix}:{local}"
        return f"<{value}>"
    _, value, datatype, lang = term
    body = f'"{_escape_literal(value)}"'
    if lang:
        return body + "@" + lang
    if datatype:
        if datatype.startswith(PREFIXES["xsd"]):
            return body + "^^xsd:" + datatype[len(PREFIXES["xsd"]):]
        return body + f"^^<{datatype}>"
    return body


def _group(quads):
    """(subject, predicate) -> ordered objects, preserving first-seen order."""
    grouped = {}
    order = []
    for s, p, o, _g in quads:
        key = (s, p)
        if key not in grouped:
            grouped[key] = []
            order.append(key)
        if o not in grouped[key]:
            grouped[key].append(o)
    by_subject = {}
    subject_order = []
    for key in order:
        s, p = key
        if s not in by_subject:
            by_subject[s] = []
            subject_order.append(s)
        by_subject[s].append((p, grouped[key]))
    return subject_order, by_subject


def write_trig(quads, graph_order=None, extra_prefixes=None):
    prefixes = dict(PREFIXES)
    if extra_prefixes:
        prefixes.update(extra_prefixes)
    graphs = list(graph_order or [])
    for _s, _p, _o, g in quads:
        if g not in graphs:
            graphs.append(g)

    lines = ["@prefix %s: <%s> ." % (k, v) for k, v in prefixes.items()]
    lines.append("")
    for graph in graphs:
        selected = [q for q in quads if q[3] == graph]
        if not selected:
            continue
        subject_order, by_subject = _group(selected)
        body = []
        for subject in subject_order:
            pieces = []
            for predicate, objects in by_subject[subject]:
                rendered = " , ".join(_term_to_trig(o, prefixes) for o in objects)
                pieces.append(f"    {_term_to_trig(predicate, prefixes)} {rendered}")
            body.append(f"  {_term_to_trig(subject, prefixes)}\n" + " ;\n".join(pieces))
        lines.append(f"{_term_to_trig(('iri', graph), prefixes)} {{")
        lines.append(" .\n".join(body) + " .")
        lines.append("}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def write_nquads(quads):
    lines = []
    for s, p, o, g in quads:
        parts = [f"<{s}>", f"<{p}>"]
        if o[0] == "iri":
            parts.append(f"<{o[1]}>")
        else:
            _, value, datatype, lang = o
            body = f'"{_escape_literal(value)}"'
            if lang:
                body += "@" + lang
            elif datatype:
                body += f"^^<{datatype}>"
            parts.append(body)
        parts.append(f"<{g}>")
        lines.append(" ".join(parts) + " .")
    return "\n".join(sorted(lines)) + ("\n" if lines else "")


class TrigError(ValueError):
    pass


class _Scanner:
    def __init__(self, text, prefixes):
        self.text = text
        self.pos = 0
        self.prefixes = prefixes

    def eof(self):
        return self.pos >= len(self.text)

    def skip_ws(self):
        while self.pos < len(self.text) and self.text[self.pos] in " \t\r\n":
            self.pos += 1

    def peek(self):
        self.skip_ws()
        return self.text[self.pos] if not self.eof() else ""

    def expect(self, ch):
        self.skip_ws()
        if self.eof() or self.text[self.pos] != ch:
            got = "" if self.eof() else self.text[self.pos]
            raise TrigError(f"expected {ch!r} at {self.pos}, got {got!r}")
        self.pos += 1

    def term(self):
        self.skip_ws()
        if self.eof():
            raise TrigError("unexpected end of input")
        ch = self.text[self.pos]
        if ch == "<":
            match = IRI_RE.match(self.text, self.pos)
            if not match:
                raise TrigError(f"bad IRI at {self.pos}")
            self.pos = match.end()
            return iri(_unescape_iri(match.group(1)))
        if ch == '"':
            return self._literal()
        match = re.match(r"[A-Za-z][\w\-]*:[^\s;,\.\)\}]*", self.text[self.pos:])
        if match:
            token = match.group(0)
            self.pos += len(token)
            if token == "a":
                return iri("http://www.w3.org/1999/02/22-rdf-syntax-ns#type")
            prefix, _, local = token.partition(":")
            base = self.prefixes.get(prefix)
            if base is None:
                raise TrigError(f"unknown prefix {prefix!r}")
            return iri(base + local)
        if self.text.startswith("a", self.pos) and re.match(r"a[\s;,\.]", self.text[self.pos:]):
            self.pos += 1
            return iri("http://www.w3.org/1999/02/22-rdf-syntax-ns#type")
        match = re.match(r"[^\s;,\.\}\{]+", self.text[self.pos:])
        if not match:
            raise TrigError(f"bad term at {self.pos}: {self.text[self.pos:self.pos + 20]!r}")
        token = match.group(0)
        self.pos += len(token)
        raise TrigError(f"unsupported term {token!r}")

    def _literal(self):
        self.pos += 1
        buf = []
        while self.pos < len(self.text):
            ch = self.text[self.pos]
            if ch == "\\":
                buf.append(self.text[self.pos:self.pos + 2])
                self.pos += 2
                continue
            if ch == '"':
                self.pos += 1
                value = _unescape_literal("".join(buf))
                datatype = None
                lang = None
                if self.text.startswith("^^", self.pos):
                    self.pos += 2
                    dt = self.term()
                    datatype = dt[1]
                elif self.text.startswith("@", self.pos):
                    match = re.match(r"@([A-Za-z\-]+)", self.text[self.pos:])
                    if not match:
                        raise TrigError("bad language tag")
                    lang = match.group(1)
                    self.pos += len(match.group(0))
                return lit(value, datatype, lang)
            buf.append(ch)
            self.pos += 1
        raise TrigError("unterminated literal")


def _unescape_iri(value):
    return value.replace("\\u003C", "<").replace("\\u003E", ">").replace("\\u0022", '"')


def parse_trig(text):
    """Parse the TriG subset emitted by write_trig; returns a list of quads."""
    prefixes = dict(PREFIXES)
    quads = []
    pos = 0
    length = len(text)
    while pos < length:
        match = re.match(r"\s*@prefix\s+([A-Za-z][\w\-]*):\s*<([^>]*)>\s*\.", text[pos:])
        if match:
            prefixes[match.group(1)] = match.group(2)
            pos += match.end()
            continue
        match = re.match(r"\s*(?:PREFIX\s+)?([A-Za-z][\w\-]*):\s*<([^>]*)>\s*", text[pos:])
        if match and not text[pos:].lstrip().startswith("<") and "{" not in match.group(0):
            # SPARQL-style PREFIX without a dot; only accept when followed by '{' or '<'
            prefixes[match.group(1)] = match.group(2)
            pos += match.end()
            continue
        break

    scanner = _Scanner(text, prefixes)
    scanner.pos = pos
    while True:
        scanner.skip_ws()
        if scanner.eof():
            break
        graph = scanner.term()[1]
        scanner.expect("{")
        while True:
            if scanner.peek() == "}":
                scanner.expect("}")
                break
            subject = scanner.term()
            while True:
                predicate = scanner.term()
                while True:
                    obj = scanner.term()
                    quads.append((subject[1], predicate[1], obj, graph))
                    scanner.skip_ws()
                    if scanner.peek() == ",":
                        scanner.expect(",")
                        continue
                    break
                scanner.skip_ws()
                if scanner.peek() == ";":
                    scanner.expect(";")
                    scanner.skip_ws()
                    if scanner.peek() in ("}", "."):
                        break
                    continue
                break
            scanner.skip_ws()
            if scanner.peek() == ".":
                scanner.expect(".")
            else:
                raise TrigError(f"expected '.' after statements at {scanner.pos}")
    return quads


def canonical(quads):
    return write_nquads(quads)


def hash_quads(quads):
    return hashlib.sha256(canonical(quads).encode("utf-8")).hexdigest()


def roundtrip(quads, graph_order=None):
    """Write, re-parse and compare; returns (ok, info)."""
    text = write_trig(quads, graph_order=graph_order)
    parsed = parse_trig(text)
    want = sorted((s, p, str(o), g) for s, p, o, g in quads)
    got = sorted((s, p, str(o), g) for s, p, o, g in parsed)
    ok = want == got
    info = {
        "ok": ok,
        "quads_written": len(quads),
        "quads_parsed": len(parsed),
        "trig_chars": len(text),
        "trig_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
    }
    if not ok:
        missing = [q for q in want if q not in got][:3]
        info["first_missing"] = [str(q) for q in missing]
    return ok, info


def trusty_like(value_hash):
    """RA-shaped identifier (43 base64url chars) derived from a sha256 hex digest."""
    import base64
    raw = bytes.fromhex(value_hash)
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    return "RA" + b64[:43]
