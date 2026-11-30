"""Lightweight, dependency-free LaTeX scanner.

The goal is not to be a TeX engine: it is to recover *just enough* structure
(environments, braces, math delimiters, packages, labels/refs/cites, include
graph, tables) to make compile failures predictable and locatable without
running TeX.  Everything reported carries a file and a line so that a human
can jump straight to the offending text.
"""

from __future__ import annotations

import os
import re

TEX_SUFFIXES = (".tex", ".ltx", ".cls", ".sty", ".bib", ".bbl")
MATH_ENVS = {
    "equation", "equation*", "align", "align*", "gather", "gather*",
    "multline", "multline*", "eqnarray", "eqnarray*", "displaymath", "math",
    "split", "aligned", "cases", "matrix", "pmatrix", "bmatrix", "vmatrix",
}
FLOAT_ENVS = {"figure", "figure*", "table", "table*", "wrapfigure", "subfigure"}
LIST_ENVS = {"itemize", "enumerate", "description"}

BEGIN_RE = re.compile(r"\\(begin|end)\s*\{([^}]*)\}")
LABEL_RE = re.compile(r"\\label\s*\{([^}]*)\}")
REF_RE = re.compile(r"\\(ref|eqref|autoref|cref|Cref|pageref|nameref)\s*\{([^}]*)\}")
CITE_RE = re.compile(r"\\(cite|citep|citet|citealp|citeauthor|citeyear|parencite|textcite|autocite)\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}")
USEPKG_RE = re.compile(r"\\(?:usepackage|RequirePackage)\s*(?:\[([^\]]*)\])?\s*\{([^}]*)\}")
DOCCLASS_RE = re.compile(r"\\documentclass\s*(?:\[([^\]]*)\])?\s*\{([^}]*)\}")
INPUT_RE = re.compile(r"\\(input|include|subfile|import)\s*\{([^}]*)\}")
GRAPHICS_RE = re.compile(r"\\includegraphics\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}")
NEWCMD_RE = re.compile(r"\\(?:newcommand|renewcommand|providecommand|DeclareMathOperator)\*?\s*\{?\s*(\\[A-Za-z@]+)")
TABULAR_RE = re.compile(r"\\begin\s*\{(tabular\*?|tabularx|longtable|array)\}\s*(?:\[[^\]]*\])?\s*(\{[^}]*\}|\[[^\]]*\])?")
ROW_END_RE = re.compile(r"\\\\")
EQNO_RE = re.compile(r"\\tag\s*\{([^}]*)\}|\\tag\*?\s*\{([^}]*)\}")

# command -> package that provides it (only commands whose package is not core)
COMMAND_PACKAGES = {
    r"\toprule": "booktabs", r"\midrule": "booktabs", r"\bottomrule": "booktabs",
    r"\cmidrule": "booktabs", r"\addlinespace": "booktabs",
    r"\includegraphics": "graphicx", r"\rotatebox": "graphicx", r"\scalebox": "graphicx",
    r"\href": "hyperref", r"\url": "hyperref", r"\hypersetup": "hyperref", r"\autoref": "hyperref",
    r"\cref": "cleveref", r"\Cref": "cleveref",
    r"\SI": "siunitx", r"\si": "siunitx", r"\num": "siunitx", r"\qty": "siunitx",
    r"\textcolor": "xcolor", r"\colorbox": "xcolor", r"\definecolor": "xcolor",
    r"\multirow": "multirow", r"\multicolumn": "multicolumn",
    r"\ce": "mhchem", r"\chemfig": "chemfig",
    r"\bm": "bm", r"\mathbb": "amssymb", r"\mathbbm": "bbm",
    r"\makecell": "makecell", r"\diagbox": "diagbox",
    r"\todo": "todonotes", r"\missingfigure": "todonotes",
    r"\captionsetup": "caption", r"\subcaptionbox": "subcaption",
    r"\begin{adjustbox}": "adjustbox",
    r"\tikz": "tikz", r"\draw": "tikz", r"\node": "tikz",
    r"\lstinline": "listings", r"\lstinputlisting": "listings",
    r"\begin{lstlisting}": "listings",
    r"\begin{algorithm}": "algorithm", r"\begin{algorithmic}": "algpseudocode",
    r"\printbibliography": "biblatex", r"\addbibresource": "biblatex",
    r"\bibliographystyle": "natbib", r"\citep": "natbib",
    r"\begin{theorem}": "amsthm", r"\begin{proof}": "amsthm",
    r"\begin{comment}": "comment",
    r"\begin{multicols}": "multicol",
    r"\begin{landscape}": "lscape", r"\begin{sidewaystable}": "rotating",
    r"\begin{longtable}": "longtable",
    r"\begin{tabularx}": "tabularx",
    r"\begin{threeparttable}": "threeparttable",
}

DEPRECATED_COMMANDS = {
    r"\bf": "use \\bfseries{} instead",
    r"\it": "use \\itshape{} instead",
    r"\tt": "use \\ttfamily{} instead",
    r"\rm": "use \\rmfamily{} instead",
    r"\sc": "use \\scshape{} instead",
    r"\sl": "use \\slshape{} instead",
    r"\centerline": "use \\centering instead",
    r"\over": "use \\frac{}{} instead",
}


def strip_comments(text: str) -> str:
    """Blank out comments but keep every other character at its offset."""
    out = []
    for line in text.splitlines(keepends=True):
        cut = len(line)
        i = 0
        while i < len(line):
            ch = line[i]
            if ch == "\\":
                i += 2
                continue
            if ch == "%":
                cut = i
                break
            i += 1
        body = line.rstrip("\r\n")
        newline = line[len(body):]
        out.append(body[:cut] + " " * (len(body) - cut) + newline)
    return "".join(out)


def line_starts(text: str):
    starts = [0]
    for i, ch in enumerate(text):
        if ch == "\n":
            starts.append(i + 1)
    return starts


def pos_to_line(starts, offset: int) -> int:
    lo, hi = 0, len(starts) - 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if starts[mid] <= offset:
            lo = mid
        else:
            hi = mid - 1
    return lo + 1


def read_text(path: str) -> str:
    with open(path, "rb") as handle:
        raw = handle.read()
    for encoding in ("utf-8", "utf-8-sig", "gb18030", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def brace_balance(text: str):
    """Return (final_depth, first_negative_offset, first_negative_kind, unmatched_openers)."""
    depth = 0
    i = 0
    first_neg = None
    kind = None
    openers = []
    while i < len(text):
        ch = text[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "{":
            depth += 1
            openers.append(i)
        elif ch == "}":
            depth -= 1
            if openers:
                openers.pop()
            if depth < 0 and first_neg is None:
                first_neg = i
                kind = "closing brace without opener"
                depth = 0
        i += 1
    return depth, first_neg, kind, openers


def math_balance(text: str):
    r"""Count display/inline math delimiters, ignoring \$ and comments."""
    inline = 0
    inline_positions = []
    problems = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "\\":
            nxt = text[i + 1] if i + 1 < len(text) else ""
            if nxt == "$":
                i += 2
                continue
            if nxt in "[]()":
                # \[ \] , \( \) handled by env-ish counting below
                pass
            i += 2
            continue
        if ch == "$":
            if i + 1 < len(text) and text[i + 1] == "$":
                inline += 2  # $$ ... $$ counts as a pair marker
                i += 2
                continue
            inline += 1
            inline_positions.append(i)
        i += 1
    if inline % 2:
        problems.append({"message": "odd number of $ delimiters (unclosed inline math)",
                         "offset": inline_positions[-1] if inline_positions else 0})
    for opener, closer in (("\\[", "\\]"), ("\\(", "\\)")):
        if text.count(opener) != text.count(closer):
            problems.append({"message": f"{opener} {text.count(opener)} vs {closer} {text.count(closer)}",
                             "offset": text.find(opener)})
    return problems


def env_scan(text: str, starts):
    """Walk \\begin/\\end and return (stack_final, events, errors)."""
    stack = []
    events = []
    errors = []
    for match in BEGIN_RE.finditer(text):
        kind, name = match.group(1), match.group(2).strip()
        line = pos_to_line(starts, match.start())
        events.append({"kind": kind, "env": name, "line": line, "offset": match.start()})
        if kind == "begin":
            stack.append((name, line, match.start()))
        else:
            if not stack:
                errors.append({"env": name, "line": line, "kind": "end_without_begin",
                               "message": f"\\end{{{name}}} at line {line} has no matching \\begin"})
                continue
            opener, oline, _ = stack.pop()
            if opener != name:
                errors.append({"env": name, "line": line, "kind": "env_mismatch",
                               "message": f"\\end{{{name}}} at line {line} closes \\begin{{{opener}}} opened at line {oline}",
                               "opener": opener, "opener_line": oline})
    for name, line, _ in stack:
        errors.append({"env": name, "line": line, "kind": "unclosed_env",
                       "message": f"\\begin{{{name}}} at line {line} is never closed"})
    return stack, events, errors


def parse_colspec(spec: str) -> int:
    """Count columns in a tabular column specification."""
    spec = spec.strip()
    if spec.startswith("[") and spec.endswith("]"):
        spec = spec[1:-1]
    if spec.startswith("{") and spec.endswith("}"):
        spec = spec[1:-1]
    count = 0
    i = 0
    while i < len(spec):
        ch = spec[i]
        if ch in "lcrLCRX":
            count += 1
            i += 1
        elif ch in "pmbPMB":
            count += 1
            if i + 1 < len(spec) and spec[i + 1] == "{":
                depth = 0
                j = i + 1
                while j < len(spec):
                    if spec[j] == "{":
                        depth += 1
                    elif spec[j] == "}":
                        depth -= 1
                        if depth == 0:
                            break
                    j += 1
                i = j + 1
            else:
                i += 1
        elif ch == "*":
            # *{n}{spec}
            match = re.match(r"\*\{(\d+)\}\{", spec[i:])
            if match:
                repeat = int(match.group(1))
                start = i + match.end()
                depth = 1
                j = start
                while j < len(spec) and depth:
                    if spec[j] == "{":
                        depth += 1
                    elif spec[j] == "}":
                        depth -= 1
                    j += 1
                count += repeat * parse_colspec(spec[start:j - 1])
                i = j
            else:
                i += 1
        elif ch == "@":
            if i + 1 < len(spec) and spec[i + 1] == "{":
                depth = 0
                j = i + 1
                while j < len(spec):
                    if spec[j] == "{":
                        depth += 1
                    elif spec[j] == "}":
                        depth -= 1
                        if depth == 0:
                            break
                    j += 1
                i = j + 1
            else:
                i += 1
        elif ch == "!":
            i += 1
            if i < len(spec) and spec[i] == "{":
                depth = 0
                while i < len(spec):
                    if spec[i] == "{":
                        depth += 1
                    elif spec[i] == "}":
                        depth -= 1
                        if depth == 0:
                            i += 1
                            break
                    i += 1
        elif ch in ">|<":
            i += 1
            if i < len(spec) and spec[i] == "{":
                depth = 0
                while i < len(spec):
                    if spec[i] == "{":
                        depth += 1
                    elif spec[i] == "}":
                        depth -= 1
                        if depth == 0:
                            i += 1
                            break
                    i += 1
        else:
            i += 1
    return count


def tables(text: str, starts):
    """Extract tabular-like environments with their column count and row cells."""
    found = []
    for match in TABULAR_RE.finditer(text):
        env = match.group(1)
        spec = match.group(2) or ""
        if not spec.strip():
            continue
        end_re = re.compile(r"\\end\s*\{" + re.escape(env) + r"\}")
        end = end_re.search(text, match.end())
        if not end:
            continue
        body = text[match.start():end.end()]
        begin_line = pos_to_line(starts, match.start())
        cols = parse_colspec(spec)
        rows = []
        current = []
        depth = 0
        cell = []
        i = match.end()
        while i < end.start():
            ch = text[i]
            if ch == "\\" and i + 1 < len(text) and text[i + 1] == "\\":
                current.append("".join(cell).strip())
                cell = []
                rows.append(current)
                current = []
                i += 2
                continue
            if ch == "&" and depth == 0:
                current.append("".join(cell).strip())
                cell = []
                i += 1
                continue
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth = max(0, depth - 1)
            cell.append(ch)
            i += 1
        if cell or current:
            current.append("".join(cell).strip())
            if any(part for part in current):
                rows.append(current)
        rows = [row for row in rows if any(cell for cell in row)]
        widest = max((len(row) for row in rows), default=0)
        found.append({
            "env": env, "line": begin_line, "columns": cols, "rows": len(rows),
            "widest_row": widest, "spec": spec.strip(), "body_lines": body.count("\n") + 1,
        })
    return found


def scan_tex(text: str, path_label: str = ""):
    """Scan one .tex source and return everything the diagnosers need."""
    stripped = strip_comments(text)
    starts = line_starts(stripped)
    stack, events, env_errors = env_scan(stripped, starts)
    depth, first_neg, neg_kind, openers = brace_balance(stripped)
    labels = []
    for match in LABEL_RE.finditer(stripped):
        labels.append({"key": match.group(1).strip(),
                       "line": pos_to_line(starts, match.start()), "file": path_label})
    refs = []
    for match in REF_RE.finditer(stripped):
        refs.append({"kind": match.group(1), "key": match.group(2).strip(),
                     "line": pos_to_line(starts, match.start()), "file": path_label,
                     "raw": match.group(0)})
    cites = []
    for match in CITE_RE.finditer(stripped):
        keys = [key.strip() for key in match.group(2).split(",") if key.strip()]
        cites.append({"kind": match.group(1), "keys": keys,
                      "line": pos_to_line(starts, match.start()), "file": path_label,
                      "raw": match.group(0)})
    packages = []
    for match in USEPKG_RE.finditer(stripped):
        names = [name.strip() for name in match.group(2).split(",") if name.strip()]
        packages.append({"names": names, "options": (match.group(1) or "").strip(),
                         "line": pos_to_line(starts, match.start())})
    docclass = None
    match = DOCCLASS_RE.search(stripped)
    if match:
        docclass = {"name": match.group(2).strip(), "options": (match.group(1) or "").strip(),
                    "line": pos_to_line(starts, match.start())}
    includes = []
    for match in INPUT_RE.finditer(stripped):
        includes.append({"kind": match.group(1), "target": match.group(2).strip(),
                         "line": pos_to_line(starts, match.start())})
    graphics = []
    for match in GRAPHICS_RE.finditer(stripped):
        graphics.append({"target": match.group(1).strip(),
                         "line": pos_to_line(starts, match.start())})
    newcommands = [{"name": m.group(1), "line": pos_to_line(starts, m.start())}
                   for m in NEWCMD_RE.finditer(stripped)]
    present_commands = {m.group(0) for m in re.finditer(r"\\[A-Za-z@]+", stripped)}
    return {
        "text": text,
        "stripped": stripped,
        "line_starts": starts,
        "lines": stripped.count("\n") + 1,
        "env_stack": stack,
        "env_events": events,
        "env_errors": env_errors,
        "brace_depth": depth,
        "brace_openers": openers,
        "brace_first_negative": (
            {"line": pos_to_line(starts, first_neg), "reason": neg_kind} if first_neg is not None else None
        ),
        "math_problems": math_balance(stripped),
        "labels": labels,
        "refs": refs,
        "cites": cites,
        "packages": packages,
        "package_names": [name for entry in packages for name in entry["names"]],
        "documentclass": docclass,
        "includes": includes,
        "graphics": graphics,
        "newcommands": newcommands,
        "commands": present_commands,
        "tables": tables(stripped, starts),
        "begin_comment": "\\begin{comment}" in stripped,
    }


def resolve_include(base_dir: str, target: str):
    """Resolve an \\input / \\include target to an existing path, or None."""
    target = target.strip()
    candidates = [target]
    if not os.path.splitext(target)[1]:
        candidates = [target + ".tex", target + ".ltx"]
    for candidate in candidates:
        path = candidate if os.path.isabs(candidate) else os.path.join(base_dir, candidate)
        if os.path.isfile(path):
            return os.path.normpath(path)
    return None


def load_project(root: str):
    """Load every TeX-ish source under root (recursively), plus project facts."""
    root = os.path.abspath(root)
    sources = {}
    others = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in {"__pycache__", ".git", ".venv", "node_modules"}]
        for name in sorted(filenames):
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, root).replace("\\", "/")
            lower = name.lower()
            if lower.endswith((".tex", ".ltx")):
                try:
                    text = read_text(path)
                except OSError as exc:
                    others.append({"path": rel, "error": str(exc)})
                    continue
                sources[rel] = {"path": path, "rel": rel, "text": text, "scan": scan_tex(text, rel)}
            elif lower.endswith((".cls", ".sty")):
                others.append({"path": rel, "kind": lower.rsplit(".", 1)[1], "size": os.path.getsize(path)})
            elif lower.endswith((".bib",)):
                others.append({"path": rel, "kind": "bib", "size": os.path.getsize(path), "path_abs": path})
            elif lower.endswith((".png", ".jpg", ".jpeg", ".pdf", ".eps", ".svg")):
                others.append({"path": rel, "kind": "figure", "size": os.path.getsize(path)})
    return {"root": root, "sources": sources, "others": others}


def locate_main(project):
    """Pick the file that carries \\documentclass; prefer main.tex, then shallowest."""
    candidates = [(rel, item) for rel, item in project["sources"].items()
                  if item["scan"]["documentclass"]]
    if not candidates:
        return None
    candidates.sort(key=lambda pair: (os.path.basename(pair[0]).lower() not in ("main.tex", "paper.tex"),
                                      pair[0].count("/"), len(pair[0])))
    return candidates[0][0]


def resolve_include_graph(project):
    """Return {file: [resolved includes]} and the list of unresolved targets."""
    graph = {}
    unresolved = []
    for rel, item in project["sources"].items():
        base = os.path.dirname(os.path.abspath(item["path"]))
        edges = []
        for include in item["scan"]["includes"]:
            target = resolve_include(base, include["target"])
            if target is None:
                unresolved.append({"file": rel, "line": include["line"], "target": include["target"]})
            else:
                real = os.path.relpath(target, project["root"]).replace("\\", "/")
                edges.append(real)
        graph[rel] = edges
    return graph, unresolved


def find_cycles(graph):
    """Depth-first search for include cycles; returns list of cycles with their path."""
    cycles = []
    visiting = []
    done = set()

    def visit(node):
        if node in visiting:
            start = visiting.index(node)
            cycles.append(visiting[start:] + [node])
            return
        if node in done:
            return
        visiting.append(node)
        for child in graph.get(node, []):
            visit(child)
        visiting.pop()
        done.add(node)

    for node in list(graph):
        visit(node)
    return cycles
