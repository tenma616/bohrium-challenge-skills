"""Shared data model, path resolution and text normalisation for the PDF skill.

Design rules:
  * no dependency beyond the Python standard library at import time (pymupdf is
    imported lazily inside the modules that parse PDFs), so that `--help` and
    config errors still work on a bare interpreter;
  * every emitted string is normalised exactly once, here, so that the evidence
    check (substring proof) and the extraction agree byte for byte;
  * paths are never hard-coded to a platform: they come from flags or from the
    documented environment variables, defaulting to the evaluation container
    layout (/input, /app/work, /app/output).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import unicodedata

SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DEFAULT_INPUT = os.environ.get("PDF_PARSE_INPUT", "/input")
DEFAULT_WORK = os.environ.get("PDF_PARSE_WORK", "/app/work")
DEFAULT_OUT = os.environ.get("PDF_PARSE_OUT", "/app/output")

SKILL_VERSION = "1.0.0"

# characters that PDF producers emit inside words; they are layout, not content
_SOFT = {
    "\u00a0": " ",   # nbsp
    "\u00ad": "",    # soft hyphen
    "\u200b": "",    # zero width space
    "\u200c": "",
    "\u200d": "",
    "\ufeff": "",
    "\u2028": " ",
    "\u2029": " ",
}


def normalise(text: str) -> str:
    """Canonical text form used for storage, comparison and hashing."""
    if not text:
        return ""
    text = unicodedata.normalize("NFC", text)
    for bad, good in _SOFT.items():
        text = text.replace(bad, good)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" ?\n ?", "\n", text)
    return text.strip()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_json(path: str):
    # utf-8-sig: case.json is produced by other people's tools; a BOM must not
    # turn into a hard failure for the whole run.
    with open(path, "r", encoding="utf-8-sig") as fh:
        return json.load(fh)


def write_json(path: str, obj) -> None:
    path = os.fspath(path)
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1, sort_keys=False)
        fh.write("\n")
    os.replace(tmp, path)


def write_text(path: str, text: str) -> None:
    path = os.fspath(path)
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


class Paths:
    """Resolved directories plus the plan for where artefacts go."""

    def __init__(self, input_dir=None, work_dir=None, out_dir=None):
        self.input = os.path.abspath(input_dir or DEFAULT_INPUT)
        self.work = os.path.abspath(work_dir or DEFAULT_WORK)
        self.out = os.path.abspath(out_dir or DEFAULT_OUT)

    def ensure(self):
        for d in (self.work, self.out):
            os.makedirs(d, exist_ok=True)
        return self

    # artefact locations (all under the work dir so they survive a crash)
    @property
    def doc_json(self):
        return os.path.join(self.work, "doc.json")

    @property
    def pages_json(self):
        return os.path.join(self.work, "pages.json")

    def page_png(self, page_index: int):
        return os.path.join(self.work, "pages", f"page_{page_index + 1:04d}.png")

    @property
    def result_json(self):
        return os.path.join(self.out, "result.json")

    @property
    def report_json(self):
        return os.path.join(self.out, "report.json")

    def __repr__(self):
        return f"Paths(input={self.input!r}, work={self.work!r}, out={self.out!r})"


def find_contract(case: dict):
    """Locate the output contract inside an arbitrary case.json.

    Returns (mode, spec, contract_path) where mode is one of
    'schema' | 'fields' | 'questions' | 'freeform' | 'none'.
    """
    candidates = []

    def walk(node, path, depth=0):
        if depth > 4:
            return
        if isinstance(node, dict):
            for key, value in node.items():
                low = str(key).lower()
                here = f"{path}.{key}" if path else str(key)
                if any(tag in low for tag in ("contract", "required_output", "output_schema",
                                              "answer_schema", "deliverable")):
                    candidates.append((here, value))
                walk(value, here, depth + 1)
        elif isinstance(node, list):
            for i, value in enumerate(node):
                walk(value, f"{path}[{i}]", depth + 1)

    walk(case, "")
    for path, value in candidates:
        mode = classify_contract(value)
        if mode != "none":
            return mode, value, path
    # heuristics when nothing is named 'contract'
    for key in ("questions", "tasks", "asks", "answer_questions", "queries"):
        if isinstance(case.get(key), list) and case[key]:
            return "questions", case[key], key
    if isinstance(case.get("fields"), list) and case["fields"]:
        return "fields", case["fields"], "fields"
    return "none", None, ""


def classify_contract(spec) -> str:
    if isinstance(spec, dict):
        if "properties" in spec and isinstance(spec["properties"], dict):
            return "schema"
        if "fields" in spec and isinstance(spec["fields"], (list, dict)):
            return "fields"
        if "questions" in spec and isinstance(spec["questions"], list):
            return "questions"
        # a bare mapping of field -> description/type also counts as fields
        if spec and all(isinstance(v, (str, dict)) for v in spec.values()):
            return "fields"
    if isinstance(spec, list):
        if spec and all(isinstance(v, str) for v in spec):
            return "questions" if any(s.rstrip().endswith(("?", "？")) for s in spec) else "fields"
        if spec and all(isinstance(v, dict) for v in spec):
            if any("question" in {str(k).lower() for k in v} for v in spec):
                return "questions"
            return "fields"
    if isinstance(spec, str) and spec.strip():
        return "freeform"
    return "none"


def contract_field_names(mode, spec):
    """Best-effort list of field names (or question ids) for a contract."""
    names = []
    if mode == "schema":
        names = list(spec.get("properties", {}).keys())
    elif mode == "fields":
        if isinstance(spec, dict):
            inner = spec.get("fields", spec)
            if isinstance(inner, dict):
                names = list(inner.keys())
            else:
                names = [str(x.get("name", x)) if isinstance(x, dict) else str(x) for x in inner]
        elif isinstance(spec, list):
            names = [str(x.get("name", x.get("id", ""))) if isinstance(x, dict) else str(x) for x in spec]
    elif mode == "questions":
        for i, x in enumerate(spec):
            if isinstance(x, dict):
                names.append(str(x.get("id") or x.get("name") or x.get("question") or f"q{i + 1}"))
            else:
                names.append(f"q{i + 1}")
    return [n for n in names if n]


def detect_pdfs(input_dir: str):
    """All PDFs in the input dir, shallow-first, deterministic order."""
    found = []
    for root, dirs, files in os.walk(input_dir):
        dirs.sort()
        for name in sorted(files):
            if name.lower().endswith(".pdf"):
                found.append(os.path.join(root, name))
        if len(root) - len(input_dir) > 3:
            dirs[:] = []
    return found
