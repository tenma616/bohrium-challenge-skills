"""Read every material in the input directory and classify it.

The output is a plain dict (JSON-serialisable) so that every later stage can
run from the persisted state and the whole pipeline stays inspectable.

Nothing here may throw on bad input: a malformed config, a binary blob or an
empty directory is reported as an ``issue`` and the pipeline continues with
whatever exists.
"""

from __future__ import annotations

import json
import os
import re

import common

TEXT_EXTS = {
    ".md",
    ".markdown",
    ".rst",
    ".tex",
    ".txt",
    ".log",
    ".json",
    ".jsonl",
    ".yaml",
    ".yml",
    ".csv",
    ".tsv",
    ".py",
    ".sh",
    ".bash",
    ".js",
    ".ts",
    ".ipynb",
    ".r",
    ".java",
    ".c",
    ".cpp",
    ".toml",
    ".ini",
}

CASE_NAMES = {"case.json", "task_case.json", "input_case.json", "case.yaml", "case.yml"}

LOG_LINE_RE = re.compile(r"(?:\b20\d\d-\d\d-\d\d[T ][0-9:]|\bINFO\b|\bWARN(?:ING)?\b|\bERROR\b|\bDEBUG\b)")


def _ext(name):
    return os.path.splitext(name)[1].lower()


def looks_like_log(text):
    lines = [line for line in text.splitlines() if line.strip()][:40]
    if len(lines) < 4:
        return False
    hits = sum(1 for line in lines if LOG_LINE_RE.search(line[:200]))
    return hits >= max(2, len(lines) // 3)


def classify(rel, text):
    """Return one of: case, task, config, log, metrics, dataset_doc, draft, code, other."""
    base = os.path.basename(rel).lower()
    ext = _ext(base)
    if base in CASE_NAMES:
        return "case"
    # Ground-truth / answer files belong to evaluation harnesses, never to the
    # material set the writer is allowed to use; classify them as "other".
    if any(marker in base for marker in ("ground_truth", "ground-truth", "expected", "answer_key", "gold")):
        return "other"
    if ext in (".py", ".sh", ".bash", ".js", ".ts", ".ipynb", ".r", ".java", ".c", ".cpp"):
        return "code"
    if ext in (".yaml", ".yml"):
        return "config"
    if ext == ".json":
        return "config"
    if ext == ".jsonl":
        return "log" if looks_like_log(text) else "config"
    if ext in (".csv", ".tsv"):
        return "metrics"
    if ext == ".log":
        return "log"
    if ext in (".md", ".markdown", ".rst", ".tex", ".txt"):
        hint = base
        if hint.startswith("task") or "instruction" in hint or hint in ("prompt.md", "readme_task.md"):
            return "task"
        if any(k in hint for k in ("dataset", "data-card", "datacard", "datasheet", "data_card")):
            return "dataset_doc"
        if any(
            k in hint
            for k in (
                "draft",
                "manuscript",
                "paper",
                "section",
                "method",
                "experiment",
                "writeup",
                "article",
                "chapter",
            )
        ):
            return "draft"
        if looks_like_log(text):
            return "log"
        return "other"
    if looks_like_log(text):
        return "log"
    return "other"


def parse_json(text):
    """Parse JSON, tolerating a UTF-8 BOM and a trailing junk line."""
    if text is None:
        return None
    try:
        return json.loads(text)
    except (ValueError, TypeError):
        pass
    stripped = text.strip()
    if stripped.startswith("{") and stripped.endswith("}"):
        try:
            return json.loads(stripped)
        except (ValueError, TypeError):
            return None
    # Last resort: the first balanced object, for files with a header line.
    start = stripped.find("{")
    if start >= 0:
        depth = 0
        for index in range(start, len(stripped)):
            ch = stripped[index]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(stripped[start : index + 1])
                    except ValueError:
                        return None
    return None


def parse_csv(text):
    """Parse a small CSV/TSV into (headers, rows); tolerant of ragged rows."""
    import csv
    import io

    if not text:
        return [], []
    sample = text[:4096]
    delimiter = "\t" if sample.count("\t") > sample.count(",") else ","
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    rows = []
    for row in reader:
        cells = [cell.strip() for cell in row]
        if not any(cells):
            continue
        rows.append(cells)
    if not rows:
        return [], []
    headers = [h.strip().lower().replace(" ", "_") for h in rows[0]]
    body = []
    for row in rows[1:]:
        if len(row) < len(headers):
            row = row + [""] * (len(headers) - len(row))
        body.append(row[: len(headers)])
    return headers, body


def _normalise_fields(raw):
    if raw is None:
        return []
    if isinstance(raw, str):
        raw = [raw]
    fields = []
    if isinstance(raw, dict):
        raw = [raw]
    for entry in raw if isinstance(raw, list) else []:
        if isinstance(entry, str):
            name = entry.strip()
            fields.append({"name": name, "description": ""})
        elif isinstance(entry, dict):
            name = ""
            for key in ("name", "field", "id", "key"):
                if isinstance(entry.get(key), str) and entry.get(key).strip():
                    name = entry[key].strip()
                    break
            description = ""
            for key in ("description", "desc", "requirement", "detail"):
                if isinstance(entry.get(key), str) and entry.get(key).strip():
                    description = entry[key].strip()
                    break
            if name:
                fields.append({"name": name, "description": description})
    # Stable de-duplication.
    seen = set()
    unique = []
    for field in fields:
        if field["name"] in seen:
            continue
        seen.add(field["name"])
        unique.append(field)
    return unique


def _issue(issues, kind, detail, severity="medium", impact=""):
    issues.append({"kind": kind, "severity": severity, "detail": detail, "impact": impact})


def load(input_dir):
    """Load and classify every material under *input_dir*."""
    input_dir = os.path.abspath(input_dir or ".")
    out = {
        "input_dir": input_dir,
        "exists": os.path.isdir(input_dir),
        "case": {},
        "case_id": "",
        "contract": {
            "fields": [],
            "status_values": ["ok", "partial", "failed"],
            "require_sources": True,
            "require_uncertainty": True,
            "raw": {},
        },
        "language": "en",
        "task_text": "",
        "task_source": "",
        "files": [],
        "texts": {},
        "kinds": {},
        "notes": [],
        "issues": [],
    }
    issues = out["issues"]

    if not out["exists"]:
        _issue(issues, "input_missing", "input directory does not exist: %s" % input_dir, "high",
               "there is no material to write from; every section would be invented")
        return out

    paths = common.iter_files(input_dir)
    if not paths:
        _issue(issues, "input_empty", "input directory contains no readable files", "high",
               "nothing can be extracted or verified")
        return out

    total_text = 0
    for path in paths:
        rel = common.relpath(path, input_dir)
        try:
            size = os.path.getsize(path)
        except OSError:
            size = 0
        entry = {"rel": rel, "bytes": size, "kind": "other", "lines": 0, "read": False}
        if _ext(rel) not in TEXT_EXTS:
            entry["kind"] = "binary"
            out["files"].append(entry)
            _issue(issues, "binary_input", "%s is not a text material and was skipped" % rel, "low",
                   "binary material cannot be quoted or verified")
            continue
        if size > common.MAX_FILE_BYTES:
            entry["kind"] = "too_large"
            out["files"].append(entry)
            _issue(issues, "file_too_large", "%s is larger than %d bytes and was skipped" % (rel, common.MAX_FILE_BYTES),
                   "medium", "content of this material is not covered")
            continue
        text = common.read_text(path)
        if not text.strip():
            entry["kind"] = "empty"
            out["files"].append(entry)
            _issue(issues, "empty_file", "%s is empty" % rel, "low", "no facts available from it")
            continue
        kind = classify(rel, text)
        entry["kind"] = kind
        entry["lines"] = text.count("\n") + 1
        entry["read"] = True
        out["files"].append(entry)
        out["texts"][rel] = text
        out["kinds"].setdefault(kind, []).append(rel)
        total_text += len(text)
        if total_text > common.MAX_TEXT_TOTAL:
            _issue(issues, "text_budget", "stopped reading after %d characters" % common.MAX_TEXT_TOTAL,
                   "medium", "later materials are not covered")
            break

    # case.json ------------------------------------------------------------
    case_rel = None
    for candidate in sorted(out["kinds"].get("case", []), key=len):
        case_rel = candidate
        break
    if case_rel:
        case = parse_json(out["texts"].get(case_rel, ""))
        if isinstance(case, dict):
            out["case"] = case
        else:
            _issue(issues, "case_json_invalid", "%s is not a JSON object" % case_rel, "high",
                   "case_id and output_contract cannot be read")
    else:
        _issue(issues, "case_json_missing", "no case.json found under input", "high",
               "case_id and output_contract are unknown; the result cannot be matched to the case")

    case = out["case"]
    contract_raw = case.get("output_contract") if isinstance(case, dict) else None
    if isinstance(contract_raw, dict):
        out["contract"]["raw"] = contract_raw
        out["contract"]["fields"] = _normalise_fields(contract_raw.get("fields"))
        if isinstance(contract_raw.get("status_values"), list) and contract_raw["status_values"]:
            out["contract"]["status_values"] = [str(v) for v in contract_raw["status_values"]]
        for key in ("require_sources", "require_uncertainty"):
            if key in contract_raw:
                out["contract"][key] = bool(contract_raw[key])
    elif contract_raw is not None:
        out["contract"]["fields"] = _normalise_fields(contract_raw)
        out["contract"]["raw"] = {"fields": contract_raw}
    if not out["contract"]["fields"]:
        _issue(issues, "contract_missing",
               "case.json has no usable output_contract.fields", "high",
               "the deliverable cannot be shaped to the requested contract")

    # case_id --------------------------------------------------------------
    case_id = ""
    if isinstance(case, dict):
        for key in ("case_id", "id", "caseId", "case"):
            value = case.get(key)
            if isinstance(value, (str, int)) and str(value).strip():
                case_id = str(value).strip()
                break
    if not case_id:
        case_id = os.path.basename(input_dir.rstrip("\\/")) or "unknown-case"
        _issue(issues, "case_id_missing", "case_id absent from case.json; used directory name %r" % case_id,
               "medium", "the platform may not match the result to its case")
    out["case_id"] = case_id

    # task text ------------------------------------------------------------
    task_rels = sorted(out["kinds"].get("task", []))
    if task_rels:
        out["task_text"] = "\n\n".join(out["texts"][rel] for rel in task_rels)
        out["task_source"] = task_rels[0]
    else:
        task_inline = case.get("task") or case.get("instructions") if isinstance(case, dict) else None
        if isinstance(task_inline, str) and task_inline.strip():
            out["task_text"] = task_inline.strip()
            out["task_source"] = "case.json:task"
        else:
            _issue(issues, "task_missing", "no task.md and no task field in case.json", "medium",
                   "the requested section scope and audience are unknown")

    # declared materials ---------------------------------------------------
    declared = []
    if isinstance(case, dict):
        for key in ("materials", "attachments", "files", "inputs", "documents"):
            value = case.get(key)
            if isinstance(value, list):
                declared.extend(str(item) for item in value if isinstance(item, (str, int)))
    for item in declared:
        if any(os.path.basename(rel).lower() == os.path.basename(item).lower() for rel in out["texts"]):
            continue
        _issue(issues, "declared_material_missing",
               "case.json references %r but it is not in the input" % item, "high",
               "facts claimed in that material cannot be verified")

    # Expected material classes -------------------------------------------
    expectations = [
        ("config", "no configuration file (yaml/json) found", "parameter values cannot be sourced"),
        ("log", "no experiment log found", "hardware, versions and the exact command cannot be sourced"),
        ("metrics", "no metrics table (csv) found", "reported numbers have no tabular source"),
        ("dataset_doc", "no dataset description found", "dataset version, split and preprocessing are unknown"),
        ("draft", "no existing draft found", "there is no author text to align against"),
        ("code", "no training code found", "argparse defaults and checkpoint-selection logic are unknown"),
    ]
    for kind, detail, impact in expectations:
        if not out["kinds"].get(kind):
            _issue(issues, "missing_material_" + kind, detail, "medium", impact)

    out["language"] = common.detect_language(case if isinstance(case, dict) else {}, out["task_text"])
    out["notes"].append(
        "read %d files, classified as %s"
        % (
            sum(1 for entry in out["files"] if entry.get("read")),
            ", ".join("%s=%d" % (kind, len(rels)) for kind, rels in sorted(out["kinds"].items())),
        )
    )
    return out


# ---------------------------------------------------------------------------
# Convenience accessors used by later stages
# ---------------------------------------------------------------------------


def rels_of(materials, kind):
    return list(materials.get("kinds", {}).get(kind, []))


def text_of(materials, rel):
    return materials.get("texts", {}).get(rel, "")


def first_of(materials, kind, fallback=None):
    rels = rels_of(materials, kind)
    return rels[0] if rels else fallback


def all_texts(materials, kinds=None):
    """Concatenated (rel, text) pairs, optionally filtered by material kind."""
    out = []
    for rel, text in materials.get("texts", {}).items():
        kind = None
        for k, rels in materials.get("kinds", {}).items():
            if rel in rels:
                kind = k
                break
        if kinds is None or kind in kinds:
            out.append((rel, text))
    return out


def by_kind(materials, kind):
    """Return [(rel, text)] for one kind, in stable order."""
    return [(rel, materials["texts"][rel]) for rel in rels_of(materials, kind) if rel in materials["texts"]]


def issues_of(materials, min_severity=None):
    order = {"low": 0, "medium": 1, "high": 2}
    floor = order.get(min_severity or "low", 0)
    return [issue for issue in materials.get("issues", []) if order.get(issue.get("severity"), 0) >= floor]


def summarize(materials):
    """Small dict printed by ``cli.py probe``."""
    return {
        "input_dir": materials.get("input_dir"),
        "case_id": materials.get("case_id"),
        "language": materials.get("language"),
        "files": len(materials.get("files", [])),
        "readable": sum(1 for entry in materials.get("files", []) if entry.get("read")),
        "kinds": {kind: len(rels) for kind, rels in sorted(materials.get("kinds", {}).items())},
        "contract_fields": [field["name"] for field in materials.get("contract", {}).get("fields", [])],
        "issues": len(materials.get("issues", [])),
        "notes": materials.get("notes", []),
    }
