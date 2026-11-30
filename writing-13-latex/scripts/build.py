"""Compile when a TeX engine exists, and say plainly when it does not.

The value of this module is not "it can call latexmk": it is that every claim
about compilation is backed by a recorded command, a round number, an exit code
and a log excerpt -- or is explicitly marked as not verified.  A skill that
prints "compiled successfully" without an engine is worse than useless.
"""

from __future__ import annotations

import glob
import os
import re
import shutil
import subprocess
import time

ENGINE_ORDER = ("latexmk", "tectonic", "xelatex", "lualatex", "pdflatex")

ERROR_RE = re.compile(r"^! (.+)$", re.M)
FILE_LINE_RE = re.compile(r"^(\.{0,2}/?[^\s:]+\.(?:tex|sty|cls|bib|ltx)):(\d+): (.+)$", re.M)
UNDEF_REF_RE = re.compile(r"LaTeX Warning: Reference `([^']*)' on page (\d+) undefined")
UNDEF_CITE_RE = re.compile(r"(?:LaTeX|Package natbib) Warning: Citation `([^']*)' .*?undefined")
OVERFULL_RE = re.compile(r"Overfull \\hbox \(([\d.]+)pt too wide\)")
MISSING_FILE_RE = re.compile(r"! LaTeX Error: File `([^']+)' not found")
RUNNING_RE = re.compile(r"! Emergency stop|!  == Fatal error occurred")


def _version(path):
    for flag in ("--version", "-version", "-v"):
        try:
            done = subprocess.run([path, flag], capture_output=True, text=True, timeout=20,
                                  errors="replace")
        except (OSError, subprocess.SubprocessError):
            continue
        text = (done.stdout or "") + (done.stderr or "")
        first = next((line.strip() for line in text.splitlines() if line.strip()), "")
        if done.returncode == 0 or first:
            return first[:160]
    return ""


def detect_engine():
    found = []
    for name in ENGINE_ORDER:
        path = shutil.which(name)
        if path:
            found.append({"name": name, "path": path, "version": _version(path)})
    # Windows install locations that are frequently absent from PATH
    patterns = [
        r"C:\texlive\*\bin\windows\latexmk.exe",
        r"C:\texlive\*\bin\windows\xelatex.exe",
        r"C:\Program Files\MiKTeX\miktex\bin\x64\latexmk.exe",
        r"C:\Program Files\MiKTeX\miktex\bin\x64\xelatex.exe",
        r"C:\Users\*\AppData\Local\Programs\MiKTeX\miktex\bin\x64\latexmk.exe",
        r"C:\Users\*\AppData\Local\Programs\MiKTeX\miktex\bin\x64\xelatex.exe",
    ]
    known = {entry["name"] for entry in found}
    for pattern in patterns:
        for path in glob.glob(pattern):
            name = os.path.basename(path).replace(".exe", "")
            if name in known:
                continue
            known.add(name)
            found.append({"name": name, "path": path, "version": _version(path)})
    found.sort(key=lambda entry: ENGINE_ORDER.index(entry["name"]) if entry["name"] in ENGINE_ORDER else 99)
    return found


def plan_commands(engine_name, main_tex, use_bib=True):
    """The exact sequence a human should run, independent of whether we can run it."""
    stem = os.path.splitext(os.path.basename(main_tex))[0]
    if engine_name == "latexmk":
        return [f"latexmk -pdf -interaction=nonstopmode -file-line-error {main_tex}"]
    if engine_name == "tectonic":
        return [f"tectonic --keep-logs {main_tex}"]
    engine = engine_name or "xelatex"
    rounds = [f"{engine} -interaction=nonstopmode -file-line-error {main_tex}"]
    if use_bib:
        rounds.append(f"bibtex {stem}")
    rounds.append(f"{engine} -interaction=nonstopmode -file-line-error {main_tex}")
    rounds.append(f"{engine} -interaction=nonstopmode -file-line-error {main_tex}")
    return rounds


def _run(cmd, cwd, timeout):
    started = time.time()
    try:
        done = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                              errors="replace")
        return {"cmd": " ".join(cmd), "exit": done.returncode,
                "seconds": round(time.time() - started, 2),
                "stdout_tail": (done.stdout or "")[-1500:], "stderr_tail": (done.stderr or "")[-800:]}
    except subprocess.TimeoutExpired:
        return {"cmd": " ".join(cmd), "exit": 124, "seconds": round(time.time() - started, 2),
                "stdout_tail": "", "stderr_tail": f"timeout after {timeout}s"}
    except OSError as exc:
        return {"cmd": " ".join(cmd), "exit": 127, "seconds": round(time.time() - started, 2),
                "stdout_tail": "", "stderr_tail": str(exc)}


def parse_log(log_text):
    errors = []
    for match in ERROR_RE.finditer(log_text):
        message = match.group(1).strip()
        errors.append({"message": message, "context": log_text[match.start():match.start() + 220]})
    located = []
    for match in FILE_LINE_RE.finditer(log_text):
        located.append({"file": match.group(1), "line": int(match.group(2)), "message": match.group(3).strip()})
    return {
        "errors": errors,
        "located": located,
        "undefined_references": sorted({m.group(1) for m in UNDEF_REF_RE.finditer(log_text)}),
        "undefined_citations": sorted({m.group(1) for m in UNDEF_CITE_RE.finditer(log_text)}),
        "missing_files": sorted({m.group(1) for m in MISSING_FILE_RE.finditer(log_text)}),
        "overfull": [float(m.group(1)) for m in OVERFULL_RE.finditer(log_text)],
        "fatal": bool(RUNNING_RE.search(log_text)),
    }


def _pdf_pages(path):
    try:
        with open(path, "rb") as handle:
            data = handle.read()
    except OSError:
        return None
    return max(1, data.count(b"/Type /Page")) if data else None


def build(work_dir, main_tex, timeout=240, max_rounds=4, use_bib=True):
    """Compile ``main_tex`` in ``work_dir``; return a report that never lies."""
    work_dir = os.path.abspath(work_dir)
    main_path = os.path.join(work_dir, main_tex)
    engines = detect_engine()
    commands = plan_commands(engines[0]["name"] if engines else None, main_tex, use_bib)
    report = {
        "main": main_tex,
        "engines_found": engines,
        "engine": engines[0] if engines else None,
        "available": bool(engines),
        "compile_not_verified": not engines,
        "commands": commands,
        "rounds": [],
        "pdf": None,
        "converged": False,
        "first_error": None,
        "log": {"undefined_references": [], "undefined_citations": [], "missing_files": [],
                "overfull": [], "errors": 0},
        "notes": [],
    }
    if not os.path.isfile(main_path):
        report["notes"].append(f"main file {main_tex} not found in the working copy")
        return report
    if not engines:
        report["notes"].append(
            "No TeX engine on this machine (latexmk/tectonic/xelatex/lualatex/pdflatex all missing). "
            "Sources are statically checked and left ready to compile; nothing here claims a PDF was built.")
        report["expected_rounds"] = len(commands)
        return report

    engine = engines[0]
    name = engine["name"]
    if name == "latexmk":
        seq = [["latexmk", "-pdf", "-interaction=nonstopmode", "-file-line-error", main_tex]]
    elif name == "tectonic":
        seq = [["tectonic", "--keep-logs", main_tex]]
    else:
        seq = [[name, "-interaction=nonstopmode", "-file-line-error", main_tex]]
        if use_bib:
            stem = os.path.splitext(main_tex)[0]
            seq.append(["bibtex", stem])
        seq.append([name, "-interaction=nonstopmode", "-file-line-error", main_tex])
        seq.append([name, "-interaction=nonstopmode", "-file-line-error", main_tex])

    log_path = os.path.join(work_dir, os.path.splitext(main_tex)[0] + ".log")
    for index, cmd in enumerate(seq[:max_rounds], start=1):
        result = _run(cmd, work_dir, timeout)
        log_text = ""
        if os.path.isfile(log_path):
            try:
                with open(log_path, "r", encoding="utf-8", errors="replace") as handle:
                    log_text = handle.read()
            except OSError:
                log_text = ""
        parsed = parse_log(log_text) if log_text else {"errors": [], "located": [],
                                                       "undefined_references": [], "undefined_citations": [],
                                                       "missing_files": [], "overfull": [], "fatal": False}
        result.update({"round": index, "log_errors": len(parsed["errors"]), "log_excerpt": log_text[-1200:]})
        report["rounds"].append(result)
        report["log"]["undefined_references"] = parsed["undefined_references"]
        report["log"]["undefined_citations"] = parsed["undefined_citations"]
        report["log"]["missing_files"] = parsed["missing_files"]
        report["log"]["overfull"] = parsed["overfull"][:12]
        report["log"]["errors"] = report["log"]["errors"] + len(parsed["errors"])
        if parsed["errors"] and report["first_error"] is None:
            report["first_error"] = {"round": index, "message": parsed["errors"][0]["message"],
                                     "located": parsed["located"][:3]}
        if result["exit"] not in (0,) and not os.path.isfile(os.path.join(work_dir, os.path.splitext(main_tex)[0] + ".pdf")):
            # a hard failure on round 1 usually will not improve with more rounds
            if index == 1 and parsed["fatal"]:
                break
        pdf = os.path.join(work_dir, os.path.splitext(main_tex)[0] + ".pdf")
        if os.path.isfile(pdf):
            report["pdf"] = {"path": pdf, "bytes": os.path.getsize(pdf), "pages": _pdf_pages(pdf)}
    pdf = report["pdf"]
    report["converged"] = bool(pdf and not report["log"]["undefined_references"]
                               and not report["log"]["undefined_citations"]
                               and not report["first_error"])
    if not pdf:
        report["notes"].append("No PDF was produced; see rounds[].stdout_tail for the engine's own message.")
    return report
