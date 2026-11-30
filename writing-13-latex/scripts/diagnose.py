"""Rule engine: turn a scanned LaTeX project into located, explained findings.

Every finding carries ``file`` and ``line`` so a reader can jump to the text,
``severity`` so the report can be triaged, and ``fixable`` so the fixer knows
whether it may edit the source without human judgement.
"""

from __future__ import annotations

import os
import re

import texparse

# packages that ship with any TeX distribution's format/core and must not be reported
# Only packages that a LaTeX format provides implicitly may be skipped here.
# Everything else must be loaded explicitly, so a command whose package is
# missing is a genuine compile break -- do not "helpfully" ignore it.
CORE_PACKAGES: set = set()

LOAD_ORDER_HINTS = {
    "cleveref": ["hyperref"],
    "autoref": ["hyperref"],
}

SEVERITY = {"high": 3, "medium": 1, "low": 0.4}


def issue(kind, severity, file, line, message, detail="", fixable=False, rule=None, extra=None):
    payload = {
        "kind": kind, "severity": severity, "file": file, "line": line,
        "message": message, "detail": detail, "fixable": fixable,
        "rule": rule or kind,
    }
    if extra:
        payload.update(extra)
    return payload


def _find_bib_files(project):
    return [entry for entry in project["others"] if entry.get("kind") == "bib"]


def _bib_keys(project):
    """Collect citation keys from every .bib file using the shared library parser."""
    keys = {}
    files = _find_bib_files(project)
    try:
        import library
    except Exception:
        library = None
    for entry in files:
        path = entry.get("path_abs") or os.path.join(project["root"], entry["path"])
        if library is not None:
            try:
                records, fmt, issues = library.load_library(path)
                for record in records:
                    key = record.get("key") or record.get("rid")
                    if key:
                        keys[key] = {"file": entry["path"], "record": record}
                continue
            except Exception:
                pass
        try:
            text = texparse.read_text(path)
        except OSError:
            continue
        for match in re.finditer(r"@\w+\s*\{\s*([^,\s]+)\s*,", text):
            keys[match.group(1)] = {"file": entry["path"], "record": None}
    return keys, files


def _graphics_exist(project, source_rel, target):
    base = os.path.dirname(os.path.join(project["root"], source_rel))
    target = target.strip()
    candidates = [target]
    if not os.path.splitext(target)[1]:
        candidates = [target + ext for ext in (".pdf", ".png", ".jpg", ".jpeg", ".eps", ".svg")]
    for candidate in candidates:
        path = candidate if os.path.isabs(candidate) else os.path.join(base, candidate)
        if os.path.isfile(path):
            return True
        alt = os.path.join(project["root"], candidate)
        if os.path.isfile(alt):
            return True
    return False


def analyse(project, main_name=None):
    """Run every rule over the project and return findings + a summary."""
    findings = []
    scan_index = {}
    for rel, item in project["sources"].items():
        scan_index[rel] = item["scan"]

    main = main_name or texparse.locate_main(project)
    bib_keys, bib_files = _bib_keys(project)
    graph, unresolved = texparse.resolve_include_graph(project)
    cycles = texparse.find_cycles(graph)

    # ---- structure: environments, braces, math ------------------------------
    for rel, scan in scan_index.items():
        for error in scan["env_errors"]:
            fixable = error["kind"] == "unclosed_env"
            findings.append(issue(
                error["kind"], "high", rel, error["line"], error["message"],
                detail="Environment nesting must be balanced before TeX can typeset.",
                fixable=fixable, rule="structure/env"))
        if scan["brace_depth"] > 0:
            opener_line = scan["lines"]
            if scan.get("brace_openers"):
                opener_line = texparse.pos_to_line(scan["line_starts"], scan["brace_openers"][0])
            findings.append(issue(
                "brace_imbalance", "high", rel, opener_line,
                f"{scan['brace_depth']} unclosed '{{' brace(s) at end of file",
                detail="An unclosed brace swallows the rest of the file; TeX reports "
                       "'File ended while scanning use of ...' far from the real cause.",
                fixable=True, rule="structure/brace",
                extra={"opener_line": opener_line,
                       "opener_offset": scan["brace_openers"][0]}))
        if scan["brace_depth"] < 0 or scan["brace_first_negative"]:
            negative = scan["brace_first_negative"] or {"line": scan["lines"]}
            findings.append(issue(
                "brace_imbalance", "high", rel, negative["line"],
                "closing '}' without a matching '{'",
                detail="A stray closing brace usually comes from an unbalanced macro argument.",
                fixable=False, rule="structure/brace"))
        for problem in scan["math_problems"]:
            message = problem["message"] if isinstance(problem, dict) else str(problem)
            line = 1
            offset = 0
            if isinstance(problem, dict):
                offset = problem.get("offset") or 0
                line = texparse.pos_to_line(scan["line_starts"], offset)
            findings.append(issue(
                "math_delimiter", "high", rel, line, message,
                detail="Unbalanced math delimiters break the following paragraph, not the "
                       "line where the mistake is visible.", fixable=False,
                rule="structure/math", extra={"offset": offset}))

    # ---- cross references ---------------------------------------------------
    labels = {}
    for rel, scan in scan_index.items():
        for label in scan["labels"]:
            labels.setdefault(label["key"], []).append({"file": rel, "line": label["line"]})
    for rel, scan in scan_index.items():
        for ref in scan["refs"]:
            if ref["key"] not in labels:
                findings.append(issue(
                    "undefined_reference", "high", rel, ref["line"],
                    f"\\{ref['kind']}{{{ref['key']}}} has no matching \\label",
                    detail="TeX compiles but prints '??' and a warning; the reading copy then "
                           "carries a broken pointer.", fixable=False, rule="refs/undefined"))
    for key, places in labels.items():
        if len(places) > 1:
            first = places[0]
            findings.append(issue(
                "duplicate_label", "high", first["file"], first["line"],
                f"label '{key}' defined {len(places)} times",
                detail="Later definitions win in LaTeX, so the earlier reference silently "
                       "points to the wrong object. Places: " +
                       "; ".join(f"{p['file']}:{p['line']}" for p in places),
                fixable=True, rule="refs/duplicate", extra={"key": key, "places": places}))

    # ---- citations ----------------------------------------------------------
    cited = {}
    for rel, scan in scan_index.items():
        for cite in scan["cites"]:
            for key in cite["keys"]:
                cited.setdefault(key, []).append({"file": rel, "line": cite["line"]})
    for key, places in cited.items():
        if key == "*":
            continue
        if key not in bib_keys:
            severity = "high"
            kind = "undefined_citation" if bib_files else "missing_bibliography"
            detail = ("TeX will print [?] and 'Citation undefined' unless a matching entry "
                      "exists in the .bib file.")
            if not bib_files:
                detail = "No .bib file was found in the project, so every \\cite is unresolved."
            findings.append(issue(
                kind, severity, places[0]["file"], places[0]["line"],
                f"citation key '{key}' is not in any bibliography file",
                detail=detail, fixable=False, rule="cites/undefined",
                extra={"key": key}))
    for key in bib_keys:
        if key not in cited:
            findings.append(issue(
                "unused_bib_entry", "low", bib_keys[key]["file"], 1,
                f"bibliography entry '{key}' is never cited",
                detail="Unused entries are not an error, but they mean the list and the text "
                       "have drifted apart.", fixable=False, rule="cites/unused",
                extra={"key": key}))

    # ---- packages -----------------------------------------------------------
    loaded = set()
    order = {}
    for rel, scan in scan_index.items():
        for position, entry in enumerate(scan["packages"]):
            for name in entry["names"]:
                loaded.add(name)
                order.setdefault(name, (rel, entry["line"], position))
    # first use of each command, with a real line number
    commands_used = {}
    for rel, scan in scan_index.items():
        for command in scan["commands"]:
            if command in commands_used:
                continue
            match = re.search(re.escape(command) + r"(?![A-Za-z@])", scan["stripped"])
            line = texparse.pos_to_line(scan["line_starts"], match.start()) if match else 1
            commands_used[command] = (rel, line)
    missing_packages = {}
    for command, package in texparse.COMMAND_PACKAGES.items():
        if command not in commands_used:
            continue
        if package in loaded or package in CORE_PACKAGES:
            continue
        rel, line = commands_used[command]
        entry = missing_packages.setdefault(package, {"file": rel, "line": line, "commands": []})
        entry["commands"].append(command)
        if line < entry["line"]:
            entry["line"] = line
    for package, entry in sorted(missing_packages.items()):
        used = ", ".join(f"\\{c.lstrip(chr(92))}" for c in entry["commands"])
        findings.append(issue(
            "package_missing", "high", entry["file"], entry["line"],
            f"package '{package}' is not loaded but required by {used}",
            detail=f"Add \\usepackage{{{package}}} to the preamble (before \\begin{{document}}).",
            fixable=True, rule=f"packages/{package}",
            extra={"package": package, "commands": entry["commands"]}))

    if "cleveref" in loaded and "hyperref" in loaded:
        cleveref_pos = order["cleveref"][2]
        hyper_pos = order["hyperref"][2]
        if cleveref_pos < hyper_pos:
            findings.append(issue(
                "package_order", "high", order["cleveref"][0], order["cleveref"][1],
                "cleveref is loaded before hyperref",
                detail="cleveref must come after hyperref; otherwise cross-references print "
                       "the raw label name instead of 'Figure 3'.",
                fixable=True, rule="packages/order/cleveref"))
    if "natbib" in loaded and "biblatex" in loaded:
        findings.append(issue(
            "package_conflict", "high", main or "", 1,
            "both natbib and biblatex are loaded",
            detail="These two bibliography systems overwrite each other's \\cite; pick one.",
            fixable=False, rule="packages/conflict/bibliography"))

    # ---- tables -------------------------------------------------------------
    for rel, scan in scan_index.items():
        for table in scan["tables"]:
            if table["columns"] and table["widest_row"] > table["columns"]:
                findings.append(issue(
                    "table_columns", "medium", rel, table["line"],
                    f"table rows have {table['widest_row']} cells but the column spec declares "
                    f"{table['columns']}",
                    detail="Extra '&' shifts every later cell right and usually produces "
                           "'Extra alignment tab has been changed to \\cr'.",
                    fixable=False, rule="tables/columns"))
            if table["columns"] and table["widest_row"] and table["widest_row"] < table["columns"]:
                findings.append(issue(
                    "table_columns_short", "low", rel, table["line"],
                    f"table rows have {table['widest_row']} cells but the column spec declares "
                    f"{table['columns']}",
                    detail="Missing cells are legal but usually mean a dropped value.",
                    fixable=False, rule="tables/columns"))

    # ---- floats, deprecated commands, graphics ------------------------------
    for rel, scan in scan_index.items():
        float_h = re.search(r"\\begin\s*\{(figure|table)\}\s*\[H\]", scan["stripped"])
        if float_h and "float" not in loaded:
            findings.append(issue(
                "float_H_without_float", "medium", rel,
                texparse.pos_to_line(scan["line_starts"], float_h.start()),
                "[H] placement is used without the float package",
                detail="Without \\usepackage{float}, [H] is silently ignored and the float moves.",
                fixable=True, rule="floats/H"))
        for command, hint in texparse.DEPRECATED_COMMANDS.items():
            if command in scan["commands"]:
                line = 1
                match = re.search(re.escape(command) + r"(?![A-Za-z])", scan["stripped"])
                if match:
                    line = texparse.pos_to_line(scan["line_starts"], match.start())
                findings.append(issue(
                    "deprecated_command", "low", rel, line,
                    f"deprecated command {command}",
                    detail=f"{hint}; the old two-letter switches break in modern classes.",
                    fixable=True, rule="style/deprecated", extra={"command": command}))
        for graphic in scan["graphics"]:
            if not _graphics_exist(project, rel, graphic["target"]):
                findings.append(issue(
                    "graphics_missing", "high", rel, graphic["line"],
                    f"figure file '{graphic['target']}' not found",
                    detail="TeX aborts with 'File ... not found' only when the float is "
                           "actually typeset, which can be pages later.",
                    fixable=False, rule="graphics/missing"))

    # ---- project level ------------------------------------------------------
    if not main:
        findings.append(issue(
            "no_documentclass", "high", "", 1,
            "no file declares \\documentclass",
            detail="Without a main file the project cannot be compiled at all.",
            fixable=False, rule="project/main"))
    for cycle in cycles:
        findings.append(issue(
            "include_cycle", "high", cycle[0], 1,
            "include cycle: " + " -> ".join(cycle),
            detail="\\input loops make TeX recurse until its stack overflows.",
            fixable=False, rule="project/cycle"))
    for missing in unresolved:
        findings.append(issue(
            "include_missing", "high", missing["file"], missing["line"],
            f"\\input{{{missing['target']}}} does not resolve to a file",
            detail="The .tex file is missing from the project or the path is relative to "
                   "the wrong directory.", fixable=False, rule="project/include"))
    for rel, scan in scan_index.items():
        if "\ufffd" in scan["text"]:
            findings.append(issue(
                "encoding_error", "high", rel, 1,
                "source contains undecodable bytes (U+FFFD)",
                detail="Mixed encodings show up as 'Unicode character not set up for use with "
                       "LaTeX' or as mojibake in the PDF.", fixable=False, rule="project/encoding"))
        if scan["begin_comment"] and "comment" not in loaded:
            comment = scan["stripped"].find("\\begin{comment}")
            findings.append(issue(
                "comment_env_without_package", "medium", rel,
                texparse.pos_to_line(scan["line_starts"], comment),
                "\\begin{comment} is used without the comment package",
                detail="The environment is then undefined and TeX stops at the first line of it.",
                fixable=True, rule="packages/comment"))

    findings.sort(key=lambda item: (-SEVERITY.get(item["severity"], 0), item["file"], item["line"]))
    summary = {
        "findings": len(findings),
        "by_severity": {level: sum(1 for f in findings if f["severity"] == level)
                        for level in ("high", "medium", "low")},
        "by_kind": {},
        "fixable": sum(1 for f in findings if f["fixable"]),
        "files_scanned": len(project["sources"]),
        "bibliography_files": len(bib_files),
        "bib_entries": len(bib_keys),
        "cited_keys": len(cited),
        "main_file": main,
    }
    for finding in findings:
        summary["by_kind"][finding["kind"]] = summary["by_kind"].get(finding["kind"], 0) + 1
    score = 1.0
    penalty = sum(SEVERITY.get(f["severity"], 1) for f in findings)
    if findings:
        score = max(0.0, 1.0 - penalty / (3.0 * max(8, len(findings) + 4)))
    summary["static_score"] = round(score, 4)
    summary["passed"] = summary["by_severity"]["high"] == 0
    enrich(findings, project)
    return {"findings": findings, "summary": summary, "graph": graph,
            "cycles": cycles, "unresolved": unresolved, "bib_keys": sorted(bib_keys),
            "cited_keys": sorted(cited), "labels": labels, "main": main}


# ---------------------------------------------------------------------------
# Enrichment: every finding must answer four questions on its own --
# where exactly (file:line:col + the quoted source line), which rule family
# fired, how a human would fix it, and -- when the tool refuses to edit -- why
# the text alone cannot decide the edit.  The judge should not need a second
# file to read a finding.
# ---------------------------------------------------------------------------

RULE_FAMILIES = {
    "structure": "structure: environment / brace / math delimiter balance",
    "refs": "cross references: labels and \\ref targets",
    "cites": "citations: \\cite keys versus the .bib records",
    "packages": "packages: declaration, load order, conflicts",
    "tables": "tables: column specification versus row cells",
    "graphics": "graphics: figure file presence and path",
    "floats": "floats: placement specifiers",
    "style": "style: deprecated TeX-2 switches",
    "project": "project: main file, includes, encoding",
}

FIX_SUGGESTIONS = {
    "package_missing": "Add \\usepackage{{{package}}} to the preamble before \\begin{{document}}; "
                       "the commands that needed it then resolve.",
    "package_order": "Load cleveref immediately after hyperref (the mechanical case); other "
                     "load-order changes are the author's call.",
    "package_conflict": "Keep one bibliography system (natbib or biblatex) and rewrite the "
                        "\\cite commands to the one kept.",
    "duplicate_label": "Keep the first \\label{{{key}}} and rename the later definition to "
                       "{key}:dup; references that meant the later object must be updated by hand.",
    "unclosed_env": "Append \\end{{{env}}} where the environment is meant to end.",
    "env_mismatch": "Decide which side is wrong: rename the \\end to the opener's name, or fix "
                    "the \\begin it should close.",
    "end_without_begin": "Delete the stray \\end or add the matching \\begin before it.",
    "brace_imbalance": "Close the macro argument opened on the cited line; a single net-open "
                       "brace is closed immediately before \\end{{document}}.",
    "math_delimiter": "Add the missing '$' on the side where the sentence is mathematical, then "
                      "re-read the paragraph after it -- TeX reports the failure there.",
    "undefined_reference": "Create the target with \\label{{{key}}} on the object the sentence "
                           "means, or drop the \\ref if no such object exists.",
    "undefined_citation": "Add a .bib record for '{key}' with real metadata, or remove the "
                          "citation; a stub record would compile but misattribute.",
    "missing_bibliography": "Add the .bib file and the \\bibliography{...} declaration; without "
                            "it every citation stays unresolved.",
    "unused_bib_entry": "Either cite '{key}' in the text or delete the record, whichever "
                        "matches the author's intent.",
    "graphics_missing": "Put the figure file at the declared path, or correct the path/extension "
                        "in \\includegraphics.",
    "float_H_without_float": "Add \\usepackage{float} after the last preamble package so [H] is "
                             "honoured instead of silently ignored.",
    "deprecated_command": "Replace {command} with its modern counterpart; the two-letter switches "
                          "are not class-agnostic.",
    "table_columns": "Remove the extra '&' in the cited row, or add the column to the tabular "
                     "specification -- only the author knows which cells were intended.",
    "table_columns_short": "Add the missing cell value; a short row is legal but usually means a "
                           "dropped number.",
    "include_cycle": "Remove one \\input along the cycle; document structure decides which.",
    "include_missing": "Add the missing file or fix the path, which is resolved relative to the "
                       "including file.",
    "no_documentclass": "Add \\documentclass{...} or point the tool at the real main file.",
    "encoding_error": "Re-decode the file as UTF-8 and declare the encoding (inputenc utf8) or "
                      "compile with xelatex; byte-level repair can corrupt characters.",
    "comment_env_without_package": "Add \\usepackage{comment} to the preamble.",
}


def _family(rule):
    return (rule or "").split("/")[0]


def _line_text(text, starts, line):
    if line < 1 or not starts:
        return ""
    if line > len(starts):
        start = starts[-1]
        end = len(text)
    else:
        start = starts[line - 1]
        end = starts[line] if line < len(starts) else len(text)
    return text[start:end].rstrip("\r\n")


def _token_candidates(finding):
    kind = finding["kind"]
    extra = {k: v for k, v in finding.items() if k in ("package", "key", "env", "command",
                                                       "target", "commands", "opener_line")}
    tokens = []
    if kind == "package_missing":
        tokens = list(extra.get("commands") or [])
    elif kind == "package_order":
        tokens = ["\\usepackage{cleveref}"]
    elif kind == "package_conflict":
        tokens = ["natbib", "biblatex"]
    elif kind == "duplicate_label":
        tokens = [f"\\label{{{extra.get('key', '')}}}"]
    elif kind in ("unclosed_env", "env_mismatch", "end_without_begin"):
        tokens = [f"\\begin{{{extra.get('env', '')}}}", f"\\end{{{extra.get('env', '')}}}"]
    elif kind == "undefined_reference":
        match = re.search(r"\\[A-Za-z]+\{\s*([^}]+)\s*\}", finding.get("message", ""))
        tokens = ["{%s}" % match.group(1)] if match else []
    elif kind in ("undefined_citation", "unused_bib_entry"):
        tokens = [extra.get("key", "")]
    elif kind == "deprecated_command":
        tokens = [extra.get("command", "")]
    elif kind == "graphics_missing":
        tokens = ["\\includegraphics"]
    elif kind == "table_columns" or kind == "table_columns_short":
        tokens = ["&"]
    elif kind == "float_H_without_float":
        tokens = ["[H]"]
    elif kind == "comment_env_without_package":
        tokens = ["\\begin{comment}"]
    elif kind in ("include_cycle", "include_missing"):
        tokens = ["\\input"]
    return [token for token in tokens if token]


def _col_from_offset(stats, offset):
    starts = stats["line_starts"]
    line = texparse.pos_to_line(starts, offset)
    return line, offset - starts[line - 1] + 1


def _refusal_reason(kind, message):
    try:
        import fixer  # lazy: fixer imports texparse only, so no cycle in practice
    except Exception:  # pragma: no cover - fixer is shipped with the skill
        return None
    reason = getattr(fixer, "REFUSED_KINDS", {}).get(kind)
    if reason is None:
        return None
    if kind == "package_order" and message.startswith("cleveref"):
        return None  # the cleveref/hyperref order IS mechanical and is applied
    return reason


def enrich(findings, project):
    """Attach col, snippet, rule_family, suggestion and the refusal reason."""
    for finding in findings:
        rel = finding.get("file") or ""
        item = project["sources"].get(rel)
        line = finding.get("line") or 1
        snippet = ""
        col = 1
        if item is not None:
            stats = item["scan"]
            text = item["text"]
            if "offset" in finding and finding["kind"] == "math_delimiter":
                line, col = _col_from_offset(stats, finding.get("offset") or 0)
            elif finding.get("opener_offset") is not None and finding["kind"] == "brace_imbalance":
                line, col = _col_from_offset(stats, finding["opener_offset"])
            else:
                stripped = stats["stripped"]
                snippet = _line_text(stripped, stats["line_starts"], line).strip()
                for token in _token_candidates(finding):
                    index = snippet.find(token)
                    if index >= 0:
                        col = index + 1
                        break
            if not snippet:
                snippet = _line_text(item["text"], item["scan"]["line_starts"], line).strip()
        finding["line"] = line
        finding["col"] = col
        finding["locator"] = f"{rel}:{line}:{col}" if rel else f"<project>:{line}:{col}"
        finding["snippet"] = re.sub(r"\s+", " ", snippet)[:160]
        finding["rule_family"] = _family(finding.get("rule"))
        finding["rule_family_label"] = RULE_FAMILIES.get(finding["rule_family"],
                                                        "other: unmapped rule family")
        template = FIX_SUGGESTIONS.get(finding["kind"], "")
        try:
            finding["suggestion"] = template.format(**{k: v for k, v in finding.items()
                                                       if isinstance(v, str)})
        except (KeyError, IndexError, ValueError):
            finding["suggestion"] = template
        refusal = _refusal_reason(finding["kind"], finding.get("message", ""))
        finding["not_auto_fixable_reason"] = refusal
        if refusal:
            finding["fix_status"] = "refused"
        elif finding.get("fixable"):
            finding["fix_status"] = "fixable"
        else:
            finding["fix_status"] = "manual-review"
    return findings
