"""Template adaptation checks: does the project satisfy the class it declares?"""

from __future__ import annotations

import os
import re

STANDARD_CLASSES = {
    "article", "report", "book", "letter", "beamer", "minimal",
    "revtex4-1", "revtex4-2", "elsarticle", "IEEEtran", "IEEEtranS", "acmart",
    "llncs", "svjour3", "aaai", "aaai24", "cvpr", "neurips_2023", "neurips_2024",
    "icml", "iclr", "mscs", "amsart", "scrartcl", "memoir",
}
KEYWORD_CLASSES = {"acmart", "llncs", "elsarticle", "svjour3", "aaai", "cvpr", "neurips_2023", "neurips_2024"}
REQUIRED_MARKERS = {
    "\\title": "\\title{...} is missing; the template's title block will show an empty slot",
    "\\author": "\\author{...} is missing",
    "\\maketitle": "\\maketitle is missing; the title block is never typeset",
    "\\begin{abstract}": "no abstract environment",
}


def check(project, analysis, hints=None):
    hints = hints or {}
    findings = []
    main = analysis["summary"].get("main_file")
    main_scan = project["sources"].get(main, {}).get("scan") if main else None
    class_files = {entry["path"].rsplit("/", 1)[-1].lower()
                   for entry in project["others"] if entry.get("kind") in ("cls", "sty")}

    if main_scan is None:
        return {"findings": [{"kind": "template_no_main", "severity": "high", "file": "", "line": 1,
                              "message": "no main .tex file with \\documentclass was found",
                              "detail": "The template cannot be checked without a document entry point."}],
                "summary": {"class": None, "class_file_present": False, "findings": 1,
                            "required_missing": 1, "passed": False}}

    docclass = main_scan.get("documentclass") or {}
    class_name = (docclass.get("name") or "").strip()
    main_text = main_scan["stripped"]
    class_file_present = bool(class_name) and f"{class_name.lower()}.cls" in class_files

    if class_name and class_name not in STANDARD_CLASSES and not class_file_present:
        findings.append({
            "kind": "template_class_missing", "severity": "high", "file": main,
            "line": docclass.get("line", 1),
            "message": f"class '{class_name}' is declared but {class_name}.cls is not in the project",
            "detail": "TeX stops with 'File `" + class_name + ".cls' not found'; the template must "
                      "ship with the submission or be installed on the evaluation image.",
        })
    if not class_name:
        findings.append({
            "kind": "template_no_documentclass", "severity": "high", "file": main, "line": 1,
            "message": "the main file has no \\documentclass",
            "detail": "Without a class nothing can be typeset.",
        })

    missing_required = []
    for marker, message in REQUIRED_MARKERS.items():
        if marker not in main_text:
            missing_required.append(marker)
            findings.append({
                "kind": "template_required_missing", "severity": "medium", "file": main, "line": 1,
                "message": message, "detail": f"required marker {marker} not found in the main file",
            })

    if class_name in KEYWORD_CLASSES and not re.search(r"\\keywords\s*\{|\\begin\{keywords\}", main_text):
        findings.append({
            "kind": "template_required_missing", "severity": "medium", "file": main, "line": 1,
            "message": f"class '{class_name}' expects a keywords block",
            "detail": "Many conference classes refuse to build the title block without \\keywords{}.",
        })

    has_bib = bool(re.search(r"\\bibliography\s*\{|\\addbibresource\s*\{", main_text))
    if not has_bib:
        findings.append({
            "kind": "template_bibliography_missing", "severity": "medium", "file": main, "line": 1,
            "message": "no bibliography declaration (\\bibliography or \\addbibresource)",
            "detail": "Citations then typeset as [?] with no list at the end.",
        })

    expected = hints.get("expected_class")
    if expected and class_name and expected != class_name:
        findings.append({
            "kind": "template_class_mismatch", "severity": "medium", "file": main,
            "line": docclass.get("line", 1),
            "message": f"task asks for class '{expected}' but the file declares '{class_name}'",
            "detail": "Switch the \\documentclass line and re-check the class-specific macros.",
        })

    summary = {
        "class": class_name or None,
        "class_file_present": class_file_present,
        "expected_class": expected,
        "findings": len(findings),
        "required_missing": len(missing_required),
        "bibliography_declared": has_bib,
        "passed": not any(f["severity"] == "high" for f in findings),
    }
    return {"findings": findings, "summary": summary}
