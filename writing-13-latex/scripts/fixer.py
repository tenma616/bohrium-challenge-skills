"""Apply only the edits whose correctness can be argued from the text itself.

The fixer is deliberately conservative: it inserts missing declarations, moves a
package that must load later, expands two deprecated switches, closes an
environment or brace that the scanner proved unbalanced, and disambiguates a
duplicate label that only the later definition can lose.  Anything that would
change mathematical meaning is refused and marked ``needs_human``.
"""

from __future__ import annotations

import os
import re
import shutil

import texparse

REFUSED_KINDS = {
    "math_delimiter": "A missing $ changes where math begins; only the author can say which side is math.",
    "undefined_reference": "The target label does not exist yet; inventing one would hide a real missing figure.",
    "undefined_citation": "The bibliography entry must be added with real metadata, not a stub.",
    "missing_bibliography": "No .bib file exists; adding one requires the real records.",
    "graphics_missing": "The figure file is absent; a placeholder would compile but be wrong.",
    "table_columns": "The extra '&' may be a real missing column or a typo; decided by the author.",
    "env_mismatch": "Which side is wrong (the \\begin or the \\end) cannot be inferred safely.",
    "encoding_error": "Re-encoding can silently corrupt characters; needs a human check.",
    "package_conflict": "Choosing natbib or biblatex changes every citation in the paper.",
    "include_cycle": "Breaking the cycle changes document structure.",
    "include_missing": "The missing file's content is unknown.",
    "no_documentclass": "The template and class are a design decision.",
    "package_order": "Only the cleveref-after-hyperref case is mechanical; other orders are judgement.",
}


def _preamble_insert_offset(text: str):
    """Return an offset at the end of the last preamble line, or None."""
    begin = text.find("\\begin{document}")
    head = text if begin < 0 else text[:begin]
    last = None
    for match in re.finditer(r"^\s*\\(usepackage|RequirePackage|documentclass)\b.*$", head, re.M):
        last = match
    if last is None:
        return None
    return last.end()


def _clip(text: str, limit: int = 200) -> str:
    """One-line excerpt no longer than ``limit`` characters, for the change log."""
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _make_hunk(old_text: str, new_text: str):
    """Line-level unified-diff hunk for ONE edit.

    Both strings are whole files around the edit, so the common prefix/suffix
    isolates exactly the region this edit touched (one hunk per edit keeps the
    patch readable and lets ``evidence.py`` replay it against the original).
    The returned line numbers are in the *current* text; the caller shifts the
    old side back to original-file coordinates and records ``delta``.
    """
    old_lines = old_text.splitlines(keepends=True)
    new_lines = new_text.splitlines(keepends=True)
    prefix = 0
    while prefix < len(old_lines) and prefix < len(new_lines) and \
            old_lines[prefix] == new_lines[prefix]:
        prefix += 1
    suffix = 0
    while suffix < len(old_lines) - prefix and suffix < len(new_lines) - prefix and \
            old_lines[len(old_lines) - 1 - suffix] == new_lines[len(new_lines) - 1 - suffix]:
        suffix += 1
    old_block = old_lines[prefix:len(old_lines) - suffix]
    new_block = new_lines[prefix:len(new_lines) - suffix]
    before = 1 if prefix else 0
    after = 1 if suffix else 0
    body = [" " + line for line in old_lines[prefix - before:prefix]]
    body += ["-" + line for line in old_block]
    body += ["+" + line for line in new_block]
    body += [" " + line for line in old_lines[len(old_lines) - suffix:
                                            len(old_lines) - suffix + after]]
    start = prefix - before + 1
    return {
        "old_start": start,
        "old_lines": len(old_block) + before + after,
        "new_start": start,
        "new_lines": len(new_block) + before + after,
        "body": body,
        "delta": len(new_block) - len(old_block),
    }


def _add_edit(edits, edit, old_text, new_text, deltas):
    """Append one applied edit with its diff hunk and rollback metadata."""
    edit.setdefault("reason", edit.get("basis", ""))
    edit["before"] = _clip(edit.get("before", ""))
    edit["after"] = _clip(edit.get("after", ""))
    edit["reversible"] = True
    hunk = _make_hunk(old_text, new_text)
    rel = edit["file"]
    # Edits are applied in file order, so every earlier edit on this file sits
    # before the region: shifting the old side back by that delta yields the
    # hunk's coordinates in the original file (what diff.patch must carry).
    hunk["old_start"] = max(1, hunk["old_start"] - deltas.get(rel, 0))
    hunk["new_start"] = max(1, hunk["new_start"])
    edit["hunk"] = hunk
    deltas[rel] = deltas.get(rel, 0) + hunk["delta"]
    edits.append(edit)


def plan(project, analysis):
    """Translate findings into a list of concrete, offset-based edits."""
    edits = []
    refused = []
    by_file = {}
    for rel, item in project["sources"].items():
        by_file[rel] = item["text"]

    main = analysis["summary"].get("main_file") or texparse.locate_main(project)
    # cumulative line delta per file, needed to express hunks in original
    # coordinates (edits are applied per file in ascending line order)
    deltas = {}

    # ---- cleveref must load after hyperref ---------------------------------
    for finding in analysis["findings"]:
        if finding["kind"] == "package_order" and finding["message"].startswith("cleveref"):
            rel = finding["file"]
            text = by_file.get(rel)
            if text is None:
                continue
            line_re = re.compile(r"^[ \t]*\\usepackage(?:\[[^\]]*\])?\{cleveref\}[ \t]*\r?\n?", re.M)
            target = line_re.search(text)
            hyper = re.search(r"^[ \t]*\\usepackage(?:\[[^\]]*\])?\{hyperref\}.*$", text, re.M)
            if target and hyper:
                removed = target.group(0)
                new_text = text[:target.start()] + text[target.end():]
                hyper_after = re.search(r"^[ \t]*\\usepackage(?:\[[^\]]*\])?\{hyperref\}.*$", new_text, re.M)
                insert_at = hyper_after.end() if hyper_after else None
                if insert_at is not None:
                    new_text = new_text[:insert_at] + "\n" + removed.strip() + new_text[insert_at:]
                    by_file[rel] = new_text
                    _add_edit(edits, {
                        "file": rel, "kind": "move_cleveref", "line": finding["line"],
                        "before": removed.strip(), "after": removed.strip() + " (moved after hyperref)",
                        "basis": "cleveref patches hyperref's reference format; loading it first "
                                 "makes \\cref print raw labels.",
                        "risk": "low",
                    }, text, new_text, deltas)

    # ---- missing packages (one insertion, shared by all missing packages) ----
    packages = []
    for finding in analysis["findings"]:
        if finding["kind"] == "package_missing":
            packages.extend(finding.get("package", "").split(","))
        elif finding["kind"] == "comment_env_without_package":
            packages.append("comment")
        elif finding["kind"] == "float_H_without_float":
            packages.append("float")
    packages = [p for p in dict.fromkeys(packages) if p]
    if packages and main:
        text = by_file[main]
        offset = _preamble_insert_offset(text)
        if offset is not None:
            block = "".join(f"\n\\usepackage{{{p}}}" for p in packages)
            by_file[main] = text[:offset] + block + text[offset:]
            _add_edit(edits, {
                "file": main, "kind": "insert_packages", "line": text[:offset].count("\n") + 1,
                "offset": offset, "insert": block,
                "before": "", "after": block.strip(),
                "basis": "The document uses commands provided by " + ", ".join(packages) +
                         ", but the packages are not loaded in the preamble.",
                "risk": "low",
            }, text, by_file[main], deltas)

    # ---- deprecated two-letter switches ------------------------------------
    for finding in analysis["findings"]:
        if finding["kind"] != "deprecated_command":
            continue
        rel = finding["file"]
        command = finding.get("command") or ""
        text = by_file.get(rel)
        if text is None or not command:
            continue
        replacement = {"\\bf": "\\bfseries", "\\it": "\\itshape", "\\tt": "\\ttfamily",
                       "\\rm": "\\rmfamily", "\\sc": "\\scshape", "\\sl": "\\slshape"}.get(command)
        if not replacement:
            continue
        pattern = re.compile(re.escape(command) + r"(?![A-Za-z])")
        count = len(pattern.findall(text))
        if not count:
            continue
        # NB: a plain string replacement would let re.sub read the leading
        # backslash of e.g. \bfseries as an escape (it becomes a backspace), so
        # the substitution goes through a callable and inserts the text verbatim.
        by_file[rel] = pattern.sub(lambda match: replacement, text)
        _add_edit(edits, {
            "file": rel, "kind": "deprecate_switch", "line": finding["line"],
            "before": command, "after": replacement,
            "basis": f"{command} is a TeX-2 switch; the modern class-agnostic spelling is {replacement}.",
            "risk": "low", "count": count,
        }, text, by_file[rel], deltas)

    # ---- duplicate labels: rename every definition after the first ---------
    for finding in analysis["findings"]:
        if finding["kind"] != "duplicate_label":
            continue
        key = finding.get("key") or ""
        for place in finding.get("places", [])[1:]:
            rel = place["file"]
            text = by_file.get(rel)
            if text is None:
                continue
            pattern = re.compile(r"\\label\s*\{" + re.escape(key) + r"\}")
            matches = list(pattern.finditer(text))
            if len(matches) < 1:
                continue
            # rename the occurrence on the reported line (or the last one)
            chosen = None
            for match in matches:
                if texparse.pos_to_line(texparse.line_starts(text), match.start()) == place["line"]:
                    chosen = match
            if chosen is None:
                chosen = matches[-1]
            new_key = key + ":dup"
            by_file[rel] = text[:chosen.start()] + f"\\label{{{new_key}}}" + text[chosen.end():]
            _add_edit(edits, {
                "file": rel, "kind": "rename_label", "line": place["line"],
                "before": f"\\label{{{key}}}", "after": f"\\label{{{new_key}}}",
                "basis": "Two definitions of the same label means the later one silently wins; "
                         "renaming the later definition keeps every existing \\ref pointing at "
                         "the original target.",
                "risk": "low",
            }, text, by_file[rel], deltas)

    # ---- close unterminated environments and braces ------------------------
    for finding in analysis["findings"]:
        if finding["kind"] == "unclosed_env":
            rel = finding["file"]
            env = finding.get("env") or ""
            text = by_file.get(rel)
            if text is None or not env:
                continue
            suffix = "" if text.endswith("\n") else "\n"
            by_file[rel] = text + suffix + f"\\end{{{env}}}\n"
            _add_edit(edits, {
                "file": rel, "kind": "close_env", "line": finding["line"],
                "before": f"\\begin{{{env}}}", "after": f"\\begin{{{env}}} ... \\end{{{env}}}",
                "basis": "The environment is opened and never closed; appending the matching "
                         "\\end restores balance without touching the body.",
                "risk": "medium",
            }, text, by_file[rel], deltas)
    for finding in analysis["findings"]:
        if finding["kind"] == "brace_imbalance" and finding["message"].startswith("1 unclosed"):
            rel = finding["file"]
            text = by_file.get(rel)
            if text is None:
                continue
            end_doc = text.rfind("\\end{document}")
            if end_doc == -1:
                end_doc = len(text)
            head = text[:end_doc]
            if not head.endswith("\n"):
                head += "\n"
            by_file[rel] = head + "}\n" + text[end_doc:]
            _add_edit(edits, {
                "file": rel, "kind": "close_brace", "line": finding.get("opener_line") or finding["line"],
                "before": "unbalanced '{' (argument never closed)",
                "after": "inserted '}' just before \\end{document}",
                "basis": "A single net-unclosed brace cannot be closed at the opening line without "
                         "cutting the argument short; closing immediately before \\end{document} "
                         "restores balance for all text that follows.",
                "risk": "medium",
            }, text, by_file[rel], deltas)
    # ---- everything the text cannot decide is refused, with a reason -------
    # A finding that produced an edit is not also a refusal: the cleveref case
    # is the one package_order the fixer applies, so it must not appear twice.
    applied_spots = {(edit["kind"], edit["file"], edit["line"]) for edit in edits}
    for finding in analysis["findings"]:
        if finding["kind"] not in REFUSED_KINDS:
            continue
        if finding["kind"] == "package_order" and \
                ("move_cleveref", finding["file"], finding["line"]) in applied_spots:
            continue
        refused.append({
            "file": finding["file"], "line": finding["line"], "kind": finding["kind"],
            "message": finding["message"], "needs_human": True,
            "reason": REFUSED_KINDS[finding["kind"]],
        })

    return {"files": by_file, "edits": edits, "refused": refused}


def apply(project, plan_result, out_dir):
    """Write the fixed project under ``out_dir`` and return the change ledger."""
    out_dir = os.path.abspath(out_dir)
    src_root = os.path.join(out_dir, "src")
    if os.path.isdir(src_root):
        shutil.rmtree(src_root)
    shutil.copytree(project["root"], src_root,
                    ignore=shutil.ignore_patterns("__pycache__", ".git", ".venv"))
    changed = []
    for edit in plan_result["edits"]:
        if edit["kind"] == "move_cleveref":
            changed.append(edit)  # already folded into files
            continue
        changed.append(edit)
    for rel, text in plan_result["files"].items():
        target = os.path.join(src_root, rel)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    ledger = {
        "changes": changed,
        "refused": plan_result["refused"],
        "counts": {
            "applied": len(changed),
            "refused": len(plan_result["refused"]),
            "files_touched": len({edit["file"] for edit in changed}),
        },
        "out_dir": src_root,
    }
    return ledger
