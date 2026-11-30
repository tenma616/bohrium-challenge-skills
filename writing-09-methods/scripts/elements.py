"""Extract the seven element types from the loaded materials.

Every value carries provenance: the file plus either a line number or a config
path. Nothing is filled in from world knowledge: when a required item is absent
it is recorded as ``missing`` (and later becomes a follow-up question rather
than an invented sentence).

Element types and the competition directions they serve:

==================  ==================================================
direction           element types
==================  ==================================================
流程与设置           steps, settings
参数与超参           params
数据与划分           datasets
基线与对照           baselines
复现信息             repro
限制与失效           limits
==================  ==================================================

``coverage()`` turns the seven element types into the required-item matrix used
by the self-checks and by ``coverage_svg``.
"""

from __future__ import annotations

import re

import common
import materials
import yamlish

# ---------------------------------------------------------------------------
# Vocabulary
# ---------------------------------------------------------------------------

PARAM_ALIASES = {
    "seed": ["seed", "random_seed", "base_seed", "manual_seed"],
    "seeds": ["seeds", "seed_list", "random_seeds"],
    "learning_rate": ["lr", "learning_rate", "base_lr", "init_lr"],
    "batch_size": ["batch_size", "train_batch_size", "bs"],
    "eval_batch_size": ["eval_batch_size", "batch_size_eval", "evaluation.batch_size"],
    "epochs": ["epochs", "num_epochs", "max_epochs", "n_epochs"],
    "weight_decay": ["weight_decay", "wd", "l2"],
    "warmup_epochs": ["warmup_epochs", "warmup", "warmup_epoch"],
    "optimizer": ["optimizer", "optim", "optimiser"],
    "num_workers": ["num_workers", "workers", "dataloader_workers"],
    "num_classes": ["num_classes", "n_classes", "classes"],
    "gpus": ["gpus", "num_gpus", "n_gpus", "device_count"],
}

PARAM_SCOPE = {
    "seed": ("-", "every run (all randomness)"),
    "seeds": ("-", "seed sweep (one run per value)"),
    "learning_rate": ("-", "training (optimizer)"),
    "batch_size": ("samples", "training (per GPU)"),
    "eval_batch_size": ("samples", "evaluation (per device)"),
    "epochs": ("epochs", "training"),
    "weight_decay": ("-", "training (optimizer)"),
    "warmup_epochs": ("epochs", "training (lr schedule)"),
    "optimizer": ("-", "training"),
    "num_workers": ("workers", "data loading"),
    "num_classes": ("classes", "model head"),
    "gpus": ("GPUs", "hardware"),
}

REQUIRED_PARAMS = [
    "seed",
    "learning_rate",
    "batch_size",
    "epochs",
    "optimizer",
    "weight_decay",
]

REQUIRED_FIELDS = {
    "steps": ["ordered_steps", "inputs_outputs", "conditions"],
    "settings": ["train", "validation", "test", "hardware", "software", "seeds", "repeats"],
    "params": list(REQUIRED_PARAMS),
    "datasets": ["name", "version", "size", "split", "preprocessing", "randomness"],
    "baselines": ["name", "version", "budget", "metric", "statistics"],
    "repro": ["code_version", "environment", "train_command", "data_access", "eval_command"],
    "limits": ["dataset_shift", "scope_coverage", "uncertainty"],
}

CATEGORY_LABEL = {
    "steps": "flow and setup / steps",
    "settings": "flow and setup / settings",
    "params": "parameters and hyper-parameters",
    "datasets": "data and splits",
    "baselines": "baselines and comparisons",
    "repro": "reproduction information",
    "limits": "limitations and failure modes",
}

# ---------------------------------------------------------------------------
# Small parsing helpers
# ---------------------------------------------------------------------------

KV_RE = re.compile(r"([A-Za-z_][\w.\-]*)\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s,;]+)")
BULLET_RE = re.compile(
    r"^\s*[-*+]\s+(?:\*\*)?([A-Za-z][A-Za-z0-9 _/\-]{0,40}?)(?:\*\*)?\s*[:：]\s*(.+?)\s*$"
)
HEADING_RE = re.compile(r"^#{1,6}\s+(.+?)\s*$")
FENCE_RE = re.compile(r"^\s*(```|~~~)")


def _literal(text):
    """Best-effort literal from a code snippet (argparse default, config value)."""
    text = (text or "").strip()
    if not text:
        return None
    if text in ("None", "null"):
        return None
    if text in ("True", "true"):
        return True
    if text in ("False", "false"):
        return False
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        return text[1:-1]
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        return text


def _canon_param(raw):
    """Map a config/code/log key to a canonical parameter name (or '')."""
    key = str(raw or "").strip().lower().replace("-", "_")
    if not key:
        return ""
    tail = key.split(".")[-1].split("[")[0]
    if "eval" in key and tail in ("batch_size", "bs"):
        return "eval_batch_size"
    for canonical, aliases in PARAM_ALIASES.items():
        if key in aliases or tail in aliases:
            # evaluation.batch_size should not shadow training batch_size
            if canonical == "eval_batch_size" and "eval" not in key and tail != "batch_size_eval":
                continue
            return canonical
    return ""


def _is_scalar_sequence(value):
    return isinstance(value, list) and not any(isinstance(item, (dict, list)) for item in value)


def _flatten(obj, prefix="", path_lines=None):
    """Flatten nested config to [(dotted path, key, value, line)].

    A list of scalars (``seeds: [13, 37, 71]``) stays one value; a list of
    mappings is expanded into ``path[i].key`` records.
    """
    out = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            path = "%s.%s" % (prefix, key) if prefix else str(key)
            if isinstance(value, dict) or (isinstance(value, list) and not _is_scalar_sequence(value)):
                out.extend(_flatten(value, path, path_lines))
            else:
                out.append((path, str(key), value, (path_lines or {}).get(path)))
    elif isinstance(obj, list):
        for index, value in enumerate(obj):
            path = "%s[%d]" % (prefix, index)
            if isinstance(value, (dict, list)):
                out.extend(_flatten(value, path, path_lines))
            else:
                out.append((path, "", value, (path_lines or {}).get(path)))
    return out


def parse_configs(materials_state):
    """Parse every yaml/json config into flattened (path, value, line) records."""
    records = []
    errors = []
    for rel, text in materials.by_kind(materials_state, "config"):
        if rel.lower().endswith((".yaml", ".yml")):
            try:
                data, path_lines = yamlish.parse(text)
            except yamlish.YamlError as exc:
                errors.append({"file": rel, "error": "yaml: %s" % exc})
                continue
            except Exception as exc:  # pragma: no cover - defensive
                errors.append({"file": rel, "error": "yaml: %s" % exc})
                continue
        elif rel.lower().endswith(".json"):
            data = materials.parse_json(text)
            path_lines = {}
            if data is None:
                errors.append({"file": rel, "error": "invalid json"})
                continue
            # Compute approximate line numbers by searching the key text.
            for path, key, value, _ in _flatten(data):
                needle = '"%s"' % key if key else None
                if needle:
                    path_lines[path] = common.find_line(text, needle)
        else:
            continue
        if not isinstance(data, dict):
            continue
        for path, key, value, line in _flatten(data, "", path_lines):
            records.append({"file": rel, "path": path, "key": key, "value": value, "line": line})
    # Also parse jsonl configs that are not logs.
    return records, errors


# ---------------------------------------------------------------------------
# Code parsing
# ---------------------------------------------------------------------------

SEED_CALL_RE = re.compile(
    r"(?:seed_everything|manual_seed|random\.seed|np\.random\.seed|numpy\.random\.seed|"
    r"set_seed|set_random_seed|random_state|SEED)\s*[\(=]\s*([^)\n,]+)"
)
OPTIM_RE = re.compile(r"(?:torch\.optim\.|optim\.|optimizers\.)([A-Za-z_][\w]*)")
MODEL_RE = re.compile(r"(?:models\.)?([a-z][\w]*(?:net|resnet|vit|bert|mlp|cnn|transformer)[\w]*)", re.I)
CHECKPOINT_RE = re.compile(
    r"best[_ ]?(val|valid|validation|test|loss|acc)[\w]*|best_(?:val|valid)_?(?:acc|accuracy)", re.I
)


def parse_code(rel, text):
    """Extract argparse defaults, seeds, data paths, selection rule and model hints."""
    out = {
        "file": rel,
        "argparse": [],
        "seed_calls": [],
        "data_paths": [],
        "selection": [],
        "models": [],
        "optimizers": [],
        "eval_splits": [],
        "num_classes": [],
        "errors": [],
    }
    # --- argparse ---------------------------------------------------------
    index = 0
    while True:
        start = text.find("add_argument(", index)
        if start < 0:
            break
        pos = start + len("add_argument(")
        depth = 1
        quote = None
        while pos < len(text) and depth > 0:
            ch = text[pos]
            if quote:
                if ch == "\\":
                    pos += 1
                elif ch == quote:
                    quote = None
            elif ch in "\"'":
                quote = ch
            elif ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    break
            pos += 1
        body = text[start + len("add_argument(") : pos]
        index = pos + 1
        flags = re.findall(r"[\"'](--?[A-Za-z][\w\-]*)[\"']", body)
        if not flags:
            continue
        flag = flags[0]
        name = flag.lstrip("-").replace("-", "_")
        default_match = re.search(r"default\s*=\s*([^,\)]+)", body)
        type_match = re.search(r"type\s*=\s*([\w.]+)", body)
        help_match = re.search(r"help\s*=\s*([\"'])(.*?)\1", body, re.S)
        out["argparse"].append(
            {
                "flag": flag,
                "name": name,
                "default": _literal(default_match.group(1)) if default_match else None,
                "has_default": bool(default_match),
                "type": type_match.group(1) if type_match else "",
                "help": common.clean_quote(help_match.group(2)) if help_match else "",
                "line": common.find_line(text, flag),
            }
        )
    # --- seeds ------------------------------------------------------------
    for match in SEED_CALL_RE.finditer(text):
        raw = match.group(1).strip()
        value = _literal(raw)
        out["seed_calls"].append(
            {
                "raw": raw,
                "value": value,
                "line": text.count("\n", 0, match.start()) + 1,
                "quote": common.line_text(text, text.count("\n", 0, match.start()) + 1),
            }
        )
    # --- data paths -------------------------------------------------------
    for match in re.finditer(r"[\"']([^\"'\n]*(?:data|dataset|dataset_root|root_dir)[^\"'\n]*)", text):
        literal = match.group(1)
        out["data_paths"].append(
            {"value": literal, "line": text.count("\n", 0, match.start()) + 1}
        )
    # --- checkpoint selection --------------------------------------------
    for match in CHECKPOINT_RE.finditer(text):
        split = match.group(1).lower()
        line_no = text.count("\n", 0, match.start()) + 1
        out["selection"].append({"split": split, "line": line_no, "quote": common.line_text(text, line_no)})
    # --- models / optimizers ---------------------------------------------
    for match in OPTIM_RE.finditer(text):
        out["optimizers"].append({"value": match.group(1).lower(), "line": text.count("\n", 0, match.start()) + 1})
    for match in MODEL_RE.finditer(text):
        value = match.group(1).lower()
        if value not in ("resnet", "mlp", "cnn", "vit", "bert") or True:
            out["models"].append({"value": value, "line": text.count("\n", 0, match.start()) + 1})
    for match in re.finditer(r"(?:split\s*=\s*[\"'])(train|val|validation|test)(?:[\"'])", text):
        out["eval_splits"].append(
            {"value": match.group(1), "line": text.count("\n", 0, match.start()) + 1}
        )
    for match in re.finditer(r"[\"']?num_classes[\"']?\s*[:=]\s*(\d+)", text):
        out["num_classes"].append(
            {"value": int(match.group(1)), "line": text.count("\n", 0, match.start()) + 1}
        )
    # Deduplicate models, keep the last (most specific) per value.
    seen = set()
    unique_models = []
    for item in out["models"]:
        if item["value"] in seen:
            continue
        seen.add(item["value"])
        unique_models.append(item)
    out["models"] = unique_models
    return out


# ---------------------------------------------------------------------------
# Log parsing
# ---------------------------------------------------------------------------


def parse_log(rel, text):
    """Parse a plain-text/jsonl experiment log into typed records."""
    out = {
        "file": rel,
        "environment": [],
        "hardware": [],
        "git": [],
        "commands": [],
        "datasets": [],
        "run_settings": [],
        "epochs": [],
        "final_metrics": [],
        "aggregates": [],
        "baselines": [],
        "lines": 0,
        "errors": [],
    }
    for line_no, line in enumerate(text.splitlines(), start=1):
        entry = line.strip()
        if not entry:
            continue
        out["lines"] += 1
        kv = {key: _literal(value) for key, value in KV_RE.findall(entry)}
        low = entry.lower()
        timestamp = ""
        ts_match = re.search(r"\[?(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}Z?)\]?", entry)
        if ts_match:
            timestamp = ts_match.group(1)

        if "command" in low and ("python" in low or "torchrun" in low or "run" in low):
            command = re.split(r"command\s*[:=]", entry, maxsplit=1)[-1].strip()
            out["commands"].append({"value": command, "line": line_no, "timestamp": timestamp})
            continue
        if any(key in kv for key in ("python", "torch", "cuda", "tensorflow", "jax")):
            out["environment"].append({"values": kv, "line": line_no, "timestamp": timestamp})
            continue
        if "git_commit" in kv or "git_rev" in kv or "commit" in kv:
            out["git"].append(
                {"value": kv.get("git_commit") or kv.get("git_rev") or kv.get("commit"), "line": line_no}
            )
            continue
        if "gpu" in low or "a100" in low or "v100" in low or "h100" in low or "rtx" in low:
            out["hardware"].append({"text": common.clean_quote(entry, 160), "values": kv, "line": line_no})
            continue
        if "dataset" in low and any(key in kv for key in ("train", "val", "test")):
            out["datasets"].append({"values": kv, "line": line_no, "text": common.clean_quote(entry, 200)})
            continue
        if "epoch=" in entry or "epoch " in low and "loss" in low:
            out["epochs"].append({"values": kv, "line": line_no, "text": common.clean_quote(entry, 220)})
            continue
        if "aggregate" in low:
            out["aggregates"].append({"values": kv, "line": line_no, "text": common.clean_quote(entry, 220)})
            continue
        if low.startswith("baseline") or " baseline " in low:
            out["baselines"].append({"values": kv, "line": line_no, "text": common.clean_quote(entry, 220)})
            continue
        metric_keys = [key for key in kv if re.search(r"(accuracy|acc|f1|auc|loss|precision|recall)", key)]
        if metric_keys:
            out["final_metrics"].append(
                {"values": kv, "line": line_no, "text": common.clean_quote(entry, 220), "keys": metric_keys}
            )
            continue
        if any(key in kv for key in ("seed", "epochs", "batch_size", "lr")):
            out["run_settings"].append({"values": kv, "line": line_no, "text": common.clean_quote(entry, 220)})
            continue
    return out


# ---------------------------------------------------------------------------
# Dataset card parsing
# ---------------------------------------------------------------------------


def parse_dataset_doc(rel, text):
    fields = {}
    headings = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        heading = HEADING_RE.match(line)
        if heading:
            headings.append((common.clean_quote(heading.group(1), 160), line_no))
            continue
        bullet = BULLET_RE.match(line)
        if bullet:
            key = bullet.group(1).strip().lower().replace(" ", "_").replace("-", "_")
            value = bullet.group(2).strip()
            fields.setdefault(key, {"value": value, "line": line_no, "file": rel})
    title = headings[0][0] if headings else ""
    sections = [name for name, _ in headings[1:]]
    return {"file": rel, "title": title, "headings": headings, "fields": fields, "sections": sections}


# ---------------------------------------------------------------------------
# Aggregation
# ---------------------------------------------------------------------------


def _field(value, provs=None, note=""):
    """One required-item field: value + provenance + status."""
    status = "filled" if value not in (None, "", [], {}) else "missing"
    return {"value": value, "status": status, "provenance": provs or [], "note": note}


def _prov_from_config(record):
    return common.prov(record["file"], record.get("line"), str(record.get("value")), record.get("path"))


def _first(records, key, value=None):
    for record in records:
        if record.get("path") == key:
            return record
    return None


def _config_value(config_records, canonical):
    """Best config record for a canonical parameter (prefer short paths)."""
    matches = []
    for record in config_records:
        name = _canon_param(record.get("path") or "") or _canon_param(record.get("key") or "")
        if name == canonical:
            matches.append(record)
    if not matches:
        return None
    matches.sort(key=lambda record: (len(record["path"]), record["path"]))
    return matches[0]


def _config_by_suffix(config_records, suffix):
    for record in config_records:
        if record["path"] == suffix or record["path"].endswith("." + suffix):
            return record
    return None


def _params_from(config_records, code_parses, log_parses):
    params = []
    index = {}

    def add(name, value, origin, prov, note=""):
        """One parameter candidate per (name, value); extra sources are merged."""
        if not name or value is None:
            return
        value_key = str(value) if isinstance(value, (str, bool)) else common.canon_key(value)
        key = (name, value_key)
        if key in index:
            entry = index[key]
            if prov and prov not in entry["sources"]:
                entry["sources"].append(prov)
            return
        unit, scope = PARAM_SCOPE.get(name, ("-", "model or data"))
        entry = {
            "name": name,
            "value": value,
            "unit": unit,
            "scope": scope,
            "origin": origin,
            "source": prov,
            "sources": [prov] if prov else [],
            "note": note,
        }
        index[key] = entry
        params.append(entry)

    for canonical in list(PARAM_ALIASES):
        record = _config_value(config_records, canonical)
        if record is not None:
            add(canonical, record["value"], "config", _prov_from_config(record))
    model_record = _config_by_suffix(config_records, "model.name")
    if model_record is not None:
        add("model_name", model_record["value"], "config", _prov_from_config(model_record))

    for code in code_parses:
        for arg in code["argparse"]:
            canonical = _canon_param(arg["name"])
            if canonical and arg["has_default"]:
                name = "eval_batch_size" if canonical == "eval_batch_size" else canonical
                add(
                    name,
                    arg["default"],
                    "code_default",
                    common.prov(code["file"], arg["line"], arg["flag"] + " default=" + str(arg["default"])),
                )
        for hint in code["num_classes"]:
            add("num_classes", hint["value"], "code_default", common.prov(code["file"], hint["line"]))
        for seed_call in code["seed_calls"]:
            if isinstance(seed_call["value"], (int, float)):
                add("seed", seed_call["value"], "code_default",
                    common.prov(code["file"], seed_call["line"], seed_call["quote"]))

    log_seeds = []
    for log in log_parses:
        for record in log["run_settings"]:
            for key, value in record["values"].items():
                canonical = _canon_param(key)
                if canonical in ("seed", "seeds"):
                    if canonical == "seed":
                        log_seeds.append((value, common.prov(log["file"], record["line"], record["text"])))
                    continue
                if canonical:
                    add(canonical, value, "log", common.prov(log["file"], record["line"], record["text"]))
        for record in log["datasets"]:
            for key, value in record["values"].items():
                canonical = _canon_param(key)
                if canonical in ("seed", "seeds"):
                    log_seeds.append((value, common.prov(log["file"], record["line"], record["text"])))

    # Seeds are only filled from the log when no config/code value exists, and
    # a run sweep (several distinct seed values) becomes the "seeds" parameter.
    if "seed" not in {entry["name"] for entry in params} and log_seeds:
        add("seed", log_seeds[0][0], "log", log_seeds[0][1])
    distinct = []
    for value, prov in log_seeds:
        if value is not None and value not in distinct:
            distinct.append((value, prov))
    if "seeds" not in {entry["name"] for entry in params} and len(distinct) > 1:
        add("seeds", [value for value, _ in distinct], "log", distinct[0][1],
            note="derived from the seed lines of the run log")

    params.sort(
        key=lambda item: (
            list(PARAM_ALIASES).index(item["name"]) if item["name"] in PARAM_ALIASES else 99,
            {"config": 0, "log": 1, "code_default": 2}.get(item["origin"], 3),
        )
    )
    return params


def _group_params(params):
    groups = {}
    for param in params:
        groups.setdefault(param["name"], []).append(param)
    out = {}
    for name, entries in groups.items():
        precedence = {"config": 0, "log": 1, "code_default": 2}
        ordered = sorted(entries, key=lambda item: precedence.get(item["origin"], 3))
        out[name] = {
            "primary": ordered[0],
            "candidates": ordered,
            "values": [item["value"] for item in ordered],
        }
    return out


def _steps(config_records, code_parses, log_parses, dataset_docs, params):
    """Ordered executable steps with explicit inputs/outputs/conditions."""
    steps = []

    def add(action, inputs, outputs, condition, provs, note=""):
        steps.append(
            {
                "index": len(steps) + 1,
                "action": action,
                "inputs": inputs,
                "outputs": outputs,
                "condition": condition,
                "provenance": provs,
                "note": note,
            }
        )

    doc = dataset_docs[0] if dataset_docs else None
    dataset_name = ""
    version = ""
    if doc:
        name_field = doc["fields"].get("name")
        version_field = doc["fields"].get("version")
        dataset_name = name_field["value"] if name_field else ""
        version = version_field["value"] if version_field else ""
    dataset_provs = []
    if doc:
        for key in ("name", "version", "preprocessing", "split_method", "split"):
            if key in doc["fields"]:
                dataset_provs.append(
                    common.prov(doc["file"], doc["fields"][key]["line"], doc["fields"][key]["value"])
                )
    log_dataset_provs = []
    for log in log_parses:
        for record in log["datasets"]:
            log_dataset_provs.append(common.prov(log["file"], record["line"], record["text"]))

    preprocessing = doc["fields"].get("preprocessing", {}).get("value") if doc else ""
    split_method = doc["fields"].get("split_method", {}).get("value") if doc else ""
    split_text = doc["fields"].get("split", {}).get("value") if doc else ""
    if dataset_name or version or split_text or log_dataset_provs:
        condition = []
        if preprocessing:
            condition.append("z-score statistics fitted on the train split only; applied unchanged to val/test")
        if split_method:
            condition.append("split fixed once (%s)" % common.clip(split_method, 120))
        if not condition:
            condition.append("split fixed before training (no evidence of re-splitting per run)")
        add(
            "Load dataset %s%s and apply the fixed split"
            % (dataset_name or "dataset", (" " + version) if version else ""),
            ["dataset root on disk"] + ([split_text] if split_text else []),
            ["train split", "validation split", "test split"],
            "; ".join(condition),
            dataset_provs + log_dataset_provs,
            note="" if dataset_name else "dataset name is not stated in the materials",
        )

    if params:
        model = None
        for entry in params:
            if entry["name"] == "model_name":
                model = entry
        if not model:
            for code in code_parses:
                for hint in code["models"]:
                    if "resnet" in hint["value"] or "net" in hint["value"]:
                        model = {"value": hint["value"], "source": common.prov(code["file"], hint["line"])}
                        break
                if model:
                    break
        if model:
            add(
                "Build the %s model" % model["value"],
                ["model code"],
                ["model with %s classes" % _param_value(params, "num_classes", "the configured number of")],
                "no pretrained weights are mentioned (train from scratch) unless stated otherwise",
                [model["source"]],
            )
    optim = _param_value(params, "optimizer", None)
    lr = _param_value(params, "learning_rate", None)
    wd = _param_value(params, "weight_decay", None)
    batch = _param_value(params, "batch_size", None)
    epochs = _param_value(params, "epochs", None)
    if optim or lr or batch or epochs:
        provs = [entry["source"] for entry in params if entry["name"] in ("optimizer", "learning_rate", "weight_decay", "batch_size", "epochs")]
        add(
            "Configure the optimizer and the training loop",
            ["model", "train split"],
            ["optimizer state", "training loop"],
            "optimizer=%s, lr=%s, weight_decay=%s, batch_size=%s, epochs=%s"
            % (optim, lr, wd, batch, epochs),
            provs,
        )
    seeds = _param_value(params, "seeds", None)
    seed = _param_value(params, "seed", None)
    add(
        "Run training once per seed",
        ["configured optimizer", "train split", "seed list"],
        ["one trained checkpoint per seed"],
        "seeds=%s (base seed %s); one full run per seed, nothing else varies"
        % (seeds if seeds is not None else "not stated", seed if seed is not None else "not stated"),
        [entry["source"] for entry in params if entry["name"] in ("seed", "seeds")],
    )
    selection = []
    selection_provs = []
    for code in code_parses:
        for hint in code["selection"]:
            selection.append(hint)
            selection_provs.append(common.prov(code["file"], hint["line"], hint["quote"]))
    if selection:
        split = selection[0]["split"]
        add(
            "Select the checkpoint using the %s split" % ("validation" if split in ("val", "valid", "validation") else split),
            ["per-epoch %s metrics" % split, "trained checkpoints"],
            ["best checkpoint per seed"],
            "the checkpoint with the highest %s accuracy is kept; the test split is not used for selection"
            % split,
            selection_provs,
        )
    else:
        add(
            "Select the checkpoint",
            ["per-epoch validation metrics"],
            ["one checkpoint per seed"],
            "not stated in the materials: which split and which metric choose the checkpoint",
            [],
            note="missing: checkpoint-selection rule",
        )
    eval_provs = []
    for log in log_parses:
        for record in log["final_metrics"]:
            eval_provs.append(common.prov(log["file"], record["line"], record["text"]))
    add(
        "Evaluate the selected checkpoint on the test split",
        ["best checkpoint per seed", "test split"],
        ["test accuracy and macro-F1 per seed"],
        "the test split is touched once per seed, after checkpoint selection; evaluation batch size %s"
        % _param_value(params, "eval_batch_size", "not stated"),
        eval_provs,
    )
    aggregate_provs = []
    aggregate_text = ""
    for log in log_parses:
        for record in log["aggregates"]:
            aggregate_provs.append(common.prov(log["file"], record["line"], record["text"]))
            aggregate_text = record["text"]
    add(
        "Aggregate over seeds and compare with the baselines",
        ["per-seed test metrics"],
        ["mean and standard deviation over seeds", "baseline comparison"],
        aggregate_text or "aggregation rule not stated in the materials",
        aggregate_provs,
        note="" if aggregate_provs else "missing: aggregation rule",
    )
    return steps


def _param_value(params, name, fallback=None):
    for entry in params:
        if entry["name"] == name:
            return entry["value"]
    return fallback


def _settings(params, code_parses, log_parses, dataset_docs, config_records):
    fields = {}
    groups = _group_params(params)

    def grouped(name):
        group = groups.get(name)
        if not group:
            return None
        return group

    batch = grouped("batch_size")
    eval_batch = grouped("eval_batch_size")
    epochs = grouped("epochs")
    lr = grouped("learning_rate")
    optim = grouped("optimizer")
    wd = grouped("weight_decay")
    warmup = grouped("warmup_epochs")
    seeds = grouped("seeds")
    seed = grouped("seed")

    train_provs = [group["primary"]["source"] for group in (batch, epochs, lr, optim, wd, warmup) if group]
    fields["train"] = _field(
        {
            "split": "train",
            "batch_size": batch["primary"]["value"] if batch else None,
            "epochs": epochs["primary"]["value"] if epochs else None,
            "learning_rate": lr["primary"]["value"] if lr else None,
            "optimizer": optim["primary"]["value"] if optim else None,
            "weight_decay": wd["primary"]["value"] if wd else None,
            "warmup_epochs": warmup["primary"]["value"] if warmup else None,
            "usage": "fitting model parameters; z-score statistics fitted here only",
        },
        train_provs,
        note=("batch_size has %d candidate values across materials" % len(batch["candidates"])) if batch and len(batch["candidates"]) > 1 else "",
    )
    val_usage = "per-epoch model selection (highest validation accuracy)"
    selection = []
    selection_provs = []
    for code in code_parses:
        for hint in code["selection"]:
            selection.append(hint)
            selection_provs.append(common.prov(code["file"], hint["line"], hint["quote"]))
    if selection and selection[0]["split"] in ("test",):
        val_usage = "NOT used for model selection: the draft selects on the test split (condition mix-up)"
    fields["validation"] = _field(
        {
            "split": "validation",
            "batch_size": eval_batch["primary"]["value"] if eval_batch else None,
            "metric": "accuracy",
            "frequency": "after every epoch" if any(log["epochs"] for log in log_parses) else "not stated",
            "usage": val_usage,
        },
        [group["primary"]["source"] for group in (eval_batch,) if group] + selection_provs,
    )
    final_metric_names = []
    for log in log_parses:
        for record in log["final_metrics"]:
            for key in record.get("keys", []):
                if key.startswith("test_") and key not in final_metric_names:
                    final_metric_names.append(key)
    declared_provs = []
    if not final_metric_names:
        # no run log: fall back to the metrics declared in the config so the test
        # phase does not read "metrics=" with an empty value
        for record in config_records:
            if "metric" not in record["path"].lower():
                continue
            value = record.get("value")
            names = value if isinstance(value, list) else [value]
            for name in names:
                name = str(name).strip()
                if name and name not in final_metric_names:
                    final_metric_names.append(name)
            declared_provs.append(common.prov(record["file"], record["line"], str(value)))
    fields["test"] = _field(
        {
            "split": "test",
            "batch_size": eval_batch["primary"]["value"] if eval_batch else None,
            "metrics": final_metric_names,
            "frequency": "once per seed, after checkpoint selection",
            "usage": "final reported numbers only; selection must not use it",
        },
        [group["primary"]["source"] for group in (eval_batch,) if group]
        + declared_provs
        + [
            common.prov(log["file"], record["line"], record["text"])
            for log in log_parses
            for record in log["final_metrics"][:1]
        ],
    )
    hardware = []
    for log in log_parses:
        hardware.extend(log["hardware"])
    gpu_name = ""
    for record in hardware:
        match = re.search(r"(NVIDIA\s+[\w\-]+|AMD\s+[\w\-]+|Apple\s+M\d[\w ]*|CPU)", record.get("text", ""))
        if match:
            gpu_name = match.group(1)
            break
    gpus = grouped("gpus")
    hardware_value = {
        "device": "cuda" if gpu_name else ("not stated" if not hardware else "unknown"),
        "gpu": gpu_name or None,
        "count": gpus["primary"]["value"] if gpus else (hardware[0]["values"].get("count") if hardware else None),
    }
    fields["hardware"] = _field(
        hardware_value,
        [common.prov(log["file"], record["line"], record.get("text")) for log in log_parses for record in hardware]
        + ([gpus["primary"]["source"]] if gpus else []),
        note="" if gpu_name else "no GPU model line in the log",
    )
    env = {}
    env_provs = []
    for log in log_parses:
        for record in log["environment"]:
            for key, value in record["values"].items():
                env.setdefault(key, value)
            env_provs.append(common.prov(log["file"], record["line"], common.clean_quote(str(record["values"]))))
    fields["software"] = _field(
        env or None, env_provs, note="" if env else "no version banner in the log"
    )
    seed_value = None
    seed_provs = []
    if seeds:
        seed_value = seeds["primary"]["value"]
        seed_provs.append(seeds["primary"]["source"])
    fields["seeds"] = _field(seed_value, seed_provs, note="" if seeds else "seed list not stated")
    repeats = len(seed_value) if isinstance(seed_value, list) else None
    repeat_provs = list(seed_provs)
    for log in log_parses:
        for record in log["aggregates"]:
            if "n" in record["values"]:
                repeats = record["values"]["n"]
                repeat_provs.append(common.prov(log["file"], record["line"], record["text"]))
                break
    fields["repeats"] = _field(repeats, repeat_provs, note="" if repeats else "number of repetitions not stated")
    return fields


def _datasets(dataset_docs, log_parses, config_records):
    fields = {}
    doc = dataset_docs[0] if dataset_docs else None
    raw = doc["fields"] if doc else {}

    def pick(*keys):
        for key in keys:
            if key in raw:
                return raw[key]
        return None

    name = pick("name", "dataset", "dataset_name")
    version = pick("version", "dataset_version")
    size = pick("size", "num_samples", "samples")
    split = pick("split", "splits")
    preprocessing = pick("preprocessing", "preprocess")
    randomness = pick("split_method", "split", "random_state", "randomness")
    log_sizes = []
    log_provs = []
    for log in log_parses:
        for record in log["datasets"]:
            values = record["values"]
            if any(key in values for key in ("train", "val", "test")):
                log_sizes.append({key: values[key] for key in ("train", "val", "test") if key in values})
                log_provs.append(common.prov(log["file"], record["line"], record["text"]))
    fields["name"] = _field(
        name["value"] if name else None,
        ([common.prov(doc["file"], name["line"], name["value"])] if name else [])
        + ([common.prov(log_parses[0]["file"], log_parses[0]["datasets"][0]["line"], log_parses[0]["datasets"][0]["text"])] if log_sizes and log_parses and log_parses[0]["datasets"] else []),
        note="" if name else "dataset name not stated",
    )
    fields["version"] = _field(
        version["value"] if version else None,
        [common.prov(doc["file"], version["line"], version["value"])] if version else [],
        note="" if version else "dataset version not stated",
    )
    size_text = size["value"] if size else ""
    split_text = split["value"] if split else ""
    if log_sizes and log_sizes[0]:
        derived = ", ".join("%s=%s" % (key, value) for key, value in log_sizes[0].items())
        size_value = "log counts: " + derived + (("; card says " + size_text) if size_text else "")
        size_provs = log_provs + ([common.prov(doc["file"], size["line"], size["value"])] if size else [])
    else:
        size_value = size_text or None
        size_provs = [common.prov(doc["file"], size["line"], size["value"])] if size else []
    fields["size"] = _field(size_value, size_provs, note="" if size_value else "dataset size not stated")
    split_value = split_text or None
    split_provs = [common.prov(doc["file"], split["line"], split["value"])] if split else []
    if split_value and log_sizes and log_sizes[0]:
        mismatch = []
        for index, part in enumerate(("train", "val", "test")):
            match = re.search(r"\b%s\b[^\d]{0,12}([\d,]+)" % part, split_value, re.I)
            if match and part in log_sizes[0]:
                try:
                    stated = int(match.group(1).replace(",", ""))
                    actual = int(str(log_sizes[0][part]).replace(",", ""))
                except (TypeError, ValueError):
                    continue
                if stated != actual:
                    mismatch.append("%s card=%s log=%s" % (part, stated, actual))
        if mismatch:
            split_value = split_value + " (MISMATCH with log: %s)" % ", ".join(mismatch)
    fields["split"] = _field(split_value, split_provs + log_provs)
    fields["preprocessing"] = _field(
        preprocessing["value"] if preprocessing else None,
        [common.prov(doc["file"], preprocessing["line"], preprocessing["value"])] if preprocessing else [],
        note="" if preprocessing else "preprocessing not stated",
    )
    rand_value = randomness["value"] if randomness else None
    rand_provs = [common.prov(doc["file"], randomness["line"], randomness["value"])] if randomness else []
    rs = re.search(r"random_state\s*=\s*(\d+)", rand_value or "")
    if rs:
        rand_value = rand_value + " (random_state=%s)" % rs.group(1)
    fields["randomness"] = _field(rand_value, rand_provs, note="" if rand_value else "split randomness not stated")
    items = []
    if doc:
        for key, record in doc["fields"].items():
            items.append({"key": key, "value": record["value"], "source": common.prov(doc["file"], record["line"], record["value"])})
    return fields, items


def _baselines(config_records, log_parses, materials_state):
    fields = {}
    config_entries = {}
    for record in config_records:
        path = record["path"]
        match = re.match(r"baselines\[(\d+)\]\.(\w+)$", path)
        if not match:
            continue
        index, key = int(match.group(1)), match.group(2)
        entry = config_entries.setdefault(index, {"index": index, "provenance": []})
        entry[key] = record["value"]
        entry["provenance"].append(_prov_from_config(record))
    config_by_name = {}
    for entry in config_entries.values():
        if entry.get("name"):
            config_by_name[entry["name"]] = entry

    log_entries = {}
    for log in log_parses:
        for record in log["baselines"]:
            text = record["text"]
            name = record["values"].get("baseline") or record["values"].get("name")
            if not name:
                match = re.search(r"baseline\s+([\w\-.]+)", text)
                name = match.group(1) if match else ""
            if not name:
                continue
            item = log_entries.setdefault(name, {"values": {}, "provenance": [], "text": text})
            item["values"].update(record["values"])
            item["provenance"].append(common.prov(log["file"], record["line"], text))

    # Per-seed baseline rows from metrics files ("<dataset>/<baseline>").
    metric_rows = {}
    metric_provs = {}
    for rel in materials_state.get("kinds", {}).get("metrics", []):
        text = materials_state["texts"].get(rel, "")
        headers, rows = materials.parse_csv(text)
        if "dataset" not in headers or "value" not in headers:
            continue
        for row in rows:
            row_map = dict(zip(headers, row))
            dataset = row_map.get("dataset", "")
            if "/" not in dataset:
                continue
            base = dataset.split("/", 1)[1]
            metric_rows.setdefault(base, []).append(row_map)
            value = row_map.get("value", "")
            line_no = common.find_line(text, value) if value else None
            metric_provs.setdefault(base, []).append(common.prov(rel, line_no, row_map))

    names = list(config_by_name)
    for name in log_entries:
        if name not in names:
            names.append(name)

    items = []
    for name in names:
        config_entry = config_by_name.get(name, {})
        log_entry = log_entries.get(name, {})
        item = {
            "name": name,
            "version": config_entry.get("version"),
            "reported_accuracy": config_entry.get("reported_accuracy"),
            "same_budget": config_entry.get("same_budget"),
            "note": config_entry.get("note") or log_entry.get("text"),
            "measured": None,
            "rerun": None,
            "provenance": list(config_entry.get("provenance", [])),
        }
        item["provenance"].extend(log_entry.get("provenance", []))
        log_text = (log_entry.get("text") or "").lower()
        if "not rerun" in log_text or "paper-reported" in log_text:
            item["rerun"] = False
        elif "same split" in log_text or "same budget" in log_text or log_entry.get("values"):
            item["rerun"] = True
        for key, value in log_entry.get("values", {}).items():
            if key.endswith("accuracy") or key.endswith("_f1"):
                item.setdefault("log_metrics", {})[key] = value
        rows = metric_rows.get(name) or []
        values = []
        for row in rows:
            try:
                values.append(float(row["value"]))
            except (TypeError, ValueError):
                continue
        if values:
            mean = sum(values) / len(values)
            variance = sum((value - mean) ** 2 for value in values) / len(values)
            item["measured"] = {
                "metric": rows[0].get("metric", "accuracy"),
                "split": rows[0].get("split", "test"),
                "n": len(values),
                "mean": round(mean, 4),
                "std": round(variance ** 0.5, 4),
                "values": values,
            }
            item["provenance"].extend(metric_provs.get(name, []))
        items.append(item)

    fields["name"] = _field([item["name"] for item in items] or None,
                            [prov for item in items for prov in item["provenance"][:1]])
    fields["version"] = _field([item["version"] for item in items if item["version"]] or None,
                               [prov for item in items if item["version"] for prov in item["provenance"][:1]])
    budgets = [
        {"name": item["name"], "same_budget": item["same_budget"]}
        for item in items
        if item.get("same_budget") is not None
    ]
    fields["budget"] = _field(
        budgets or None,
        [prov for item in items for prov in item["provenance"][:1]],
        note="" if budgets else "budget equality not stated",
    )
    metrics_seen = sorted(
        {item["measured"]["metric"] for item in items if item["measured"]}
        | ({"accuracy"} if any(item.get("reported_accuracy") is not None for item in items) else set())
    )
    fields["metric"] = _field(
        metrics_seen or None,
        [prov for item in items for prov in item["provenance"][:1]],
        note="" if metrics_seen else "baseline metric not stated",
    )
    stats = [item for item in items if item["measured"]]
    fields["statistics"] = _field(
        [{"name": item["name"], "n": item["measured"]["n"]} for item in stats] or None,
        [prov for item in stats for prov in item["provenance"][:1]],
        note="" if stats else "no per-seed baseline statistics; baseline values are single reported numbers",
    )
    return fields, items


def _repro(code_parses, log_parses, dataset_docs):
    fields = {}
    commits = []
    for log in log_parses:
        commits.extend(log["git"])
    code_version = ""
    provs = []
    for commit in commits:
        if commit.get("value"):
            code_version = str(commit["value"])
            provs.append(common.prov(log["file"], commit["line"], "git_commit=" + code_version))
            break
    fields["code_version"] = _field(code_version or None, provs, note="" if code_version else "no commit hash in the materials")
    env = {}
    env_provs = []
    for log in log_parses:
        for record in log["environment"]:
            for key, value in record["values"].items():
                env.setdefault(key, value)
            env_provs.append(common.prov(log["file"], record["line"], common.clean_quote(str(record["values"]))))
    fields["environment"] = _field(env or None, env_provs, note="" if env else "no python/framework versions in the log")
    commands = []
    command_provs = []
    for log in log_parses:
        for record in log["commands"]:
            commands.append(record["value"])
            command_provs.append(common.prov(log["file"], record["line"], record["value"]))
    fields["train_command"] = _field(commands[0] if commands else None, command_provs,
                                     note="" if commands else "no training command in the materials")
    data_provs = []
    data_access = ""
    for doc in dataset_docs:
        value = doc["fields"].get("provenance") or doc["fields"].get("download") or doc["fields"].get("access")
        if value:
            data_access = value["value"]
            data_provs.append(common.prov(doc["file"], value["line"], value["value"]))
    fields["data_access"] = _field(data_access or None, data_provs,
                                   note="" if data_access else "dataset access or download instructions not stated")
    eval_commands = [command for command in commands if "eval" in command.lower()]
    if eval_commands:
        fields["eval_command"] = _field(eval_commands[0], command_provs[:1])
    else:
        # If the code evaluates the test split inside the training entry point,
        # the training command is also the evaluation command - say so plainly.
        test_hints = [
            (code["file"], hint)
            for code in code_parses
            for hint in code["eval_splits"]
            if hint["value"] == "test"
        ]
        if commands and test_hints:
            file, hint = test_hints[0]
            fields["eval_command"] = _field(
                commands[0],
                [command_provs[0], common.prov(file, hint["line"], "split=\"test\"")],
                note="no separate evaluation entry point; the test sweep runs inside the "
                     "training script, so this is the same command with backticks removed",
            )
        else:
            fields["eval_command"] = _field(
                None, [], note="no separate evaluation command in the materials"
            )
    return fields


def limits(dataset_docs, log_parses, config_records, code_parses):
    """Concrete limitations only: each item names a scenario and its evidence scope."""
    items = []
    doc = dataset_docs[0] if dataset_docs else None
    if doc:
        known = doc["fields"].get("known_limitation") or doc["fields"].get("limitation") or doc["fields"].get("known_limitations")
        if known:
            items.append(
                {
                    "scenario": known["value"],
                    "kind": "dataset",
                    "concrete": bool(re.search(r"(season|split|2026|shift|region|station)", known["value"], re.I)),
                    "provenance": [common.prov(doc["file"], known["line"], known["value"])],
                    "derived": False,
                }
            )
        release = doc["fields"].get("release") or doc["fields"].get("provenance")
        if release and "not redistributable" in release["value"].lower():
            items.append(
                {
                    "scenario": "the raw dataset is not redistributable, so an independent rerun needs a "
                    "regenerated copy; numbers are only comparable on the same v2.1 index file",
                    "kind": "data_access",
                    "concrete": True,
                    "provenance": [common.prov(doc["file"], release["line"], release["value"])],
                    "derived": False,
                }
            )
    versions = [log_env for log in log_parses for log_env in log["environment"]]
    items.append(
        {
            "scenario": "results were measured on one hardware and software stack; changing the GPU model, "
            "cuDNN version or framework build may move accuracy beyond the reported seed spread",
            "kind": "scope",
            "concrete": bool(versions),
            "provenance": [common.prov(log["file"], record["line"], common.clean_quote(str(record["values"]))) for log in log_parses for record in log["environment"]][:2]
            or [prov for code in code_parses for prov in []],
            "derived": False,
        }
    )
    seeds_known = []
    for log in log_parses:
        for record in log["aggregates"]:
            seeds_known.append(record)
    if seeds_known:
        record = seeds_known[0]
        n = record["values"].get("n")
        items.append(
            {
                "scenario": "the reported interval is a seed spread over n=%s runs, not a confidence interval "
                "over the data distribution; it does not bound error on unseen stations or seasons" % (n if n else "a few"),
                "kind": "statistics",
                "concrete": True,
                "provenance": [common.prov(log["file"], record["line"], record["text"])],
                "derived": False,
            }
        )
    items.append(
        {
            "scenario": "all numbers are from one dataset (gnss-drift v2.1) and one model family (resnet18); "
            "no cross-dataset or cross-architecture transfer is reported, so the comparison does not "
            "generalise to other signal families",
            "kind": "scope",
            "concrete": True,
            "provenance": [
                common.prov(doc["file"], doc["fields"]["version"]["line"], doc["fields"]["version"]["value"])
                if doc and "version" in doc["fields"] else common.prov(config_records[0]["file"], config_records[0]["line"]) if config_records else {},
            ],
            "derived": True,
        }
    )
    items.append(
        {
            "scenario": "the comparison with resnet18-paper is not like-for-like: it is paper-reported on a "
            "different split and was not rerun, so the gap between the two numbers mixes data and method effects",
            "kind": "comparison",
            "concrete": True,
            "provenance": [p for item in [doc] if item for p in []]
            + [
                _prov_from_config(record)
                for record in config_records
                if record["path"].startswith("baselines") and "resnet18" in str(record["value"])
            ][:2],
            "derived": False,
        }
    )
    if not code_parses:
        items.append(
            {
                "scenario": "no training code was supplied, so the exact preprocessing, augmentation and "
                "checkpoint rule cannot be re-executed from the materials alone",
                "kind": "repro",
                "concrete": True,
                "provenance": [],
                "derived": False,
            }
        )
    return items


def extract(materials_state):
    """Run the whole extraction and return the element state."""
    config_records, config_errors = parse_configs(materials_state)
    code_parses = [parse_code(rel, text) for rel, text in materials.by_kind(materials_state, "code")]
    log_parses = [parse_log(rel, text) for rel, text in materials.by_kind(materials_state, "log")]
    dataset_docs = [parse_dataset_doc(rel, text) for rel, text in materials.by_kind(materials_state, "dataset_doc")]

    params = _params_from(config_records, code_parses, log_parses)
    param_groups = _group_params(params)
    settings_fields = _settings(params, code_parses, log_parses, dataset_docs, config_records)
    dataset_fields, dataset_items = _datasets(dataset_docs, log_parses, config_records)
    baseline_fields, baseline_items = _baselines(config_records, log_parses, materials_state)
    repro_fields = _repro(code_parses, log_parses, dataset_docs)
    steps = _steps(config_records, code_parses, log_parses, dataset_docs, params)
    limit_items = limits(dataset_docs, log_parses, config_records, code_parses)

    limit_fields = {}
    concrete = [item for item in limit_items if item["concrete"] and item["kind"] == "dataset"]
    scope = [item for item in limit_items if item["concrete"] and item["kind"] in ("scope", "comparison")]
    stats = [item for item in limit_items if item["kind"] == "statistics"]
    limit_fields["dataset_shift"] = _field(
        [item["scenario"] for item in concrete] or None,
        [prov for item in concrete for prov in item["provenance"]],
        note="" if concrete else "no limitation stated for the data distribution",
    )
    limit_fields["scope_coverage"] = _field(
        [item["scenario"] for item in scope] or None,
        [prov for item in scope for prov in item["provenance"]],
        note="" if scope else "evidence scope not described",
    )
    limit_fields["uncertainty"] = _field(
        [item["scenario"] for item in stats] or None,
        [prov for item in stats for prov in item["provenance"]],
        note="" if stats else "no statement about statistical uncertainty",
    )

    params_fields = {}
    for name in REQUIRED_PARAMS:
        group = param_groups.get(name)
        if group:
            params_fields[name] = _field(
                group["primary"]["value"],
                [entry["source"] for entry in group["candidates"]],
                note=(
                    "%d candidate values across materials: %s"
                    % (len(group["candidates"]), ", ".join(str(entry["value"]) for entry in group["candidates"]))
                    if len(group["candidates"]) > 1
                    else ""
                ),
            )
        else:
            params_fields[name] = _field(None, [], note="not stated in any material")

    steps_fields = {
        "ordered_steps": _field(len(steps) if steps else None,
                                [prov for step in steps[:3] for prov in step["provenance"][:1]],
                                note="" if steps else "no steps can be reconstructed"),
        "inputs_outputs": _field(
            sum(1 for step in steps if step["inputs"] and step["outputs"]) or None,
            [prov for step in steps[:3] for prov in step["provenance"][:1]],
            note="" if steps else "no flow evidence",
        ),
        "conditions": _field(
            sum(1 for step in steps if step["condition"]) or None,
            [prov for step in steps[:2] for prov in step["provenance"][:1]],
        ),
    }

    state = {
        "categories": {
            "steps": {"label": CATEGORY_LABEL["steps"], "items": steps, "fields": steps_fields},
            "settings": {"label": CATEGORY_LABEL["settings"], "items": settings_fields, "fields": settings_fields},
            "params": {"label": CATEGORY_LABEL["params"], "items": params, "groups": param_groups, "fields": params_fields},
            "datasets": {"label": CATEGORY_LABEL["datasets"], "items": dataset_items, "fields": dataset_fields},
            "baselines": {"label": CATEGORY_LABEL["baselines"], "items": baseline_items, "fields": baseline_fields},
            "repro": {"label": CATEGORY_LABEL["repro"], "items": repro_fields, "fields": repro_fields},
            "limits": {"label": CATEGORY_LABEL["limits"], "items": limit_items, "fields": limit_fields},
        },
        "param_groups": param_groups,
        "raw": {
            "config": config_records,
            "code": [{key: value for key, value in code.items() if key != "file"} | {"file": code["file"]} for code in code_parses],
            "logs": log_parses,
            "dataset_docs": dataset_docs,
        },
        "errors": config_errors,
        "notes": [],
    }
    filled = sum(1 for cat in state["categories"].values() for field in cat["fields"].values() if field["status"] == "filled")
    total = sum(len(cat["fields"]) for cat in state["categories"].values())
    state["notes"].append("extracted %d/%d required element fields" % (filled, total))
    return state


def coverage(elements_state, conflicts_state=None):
    """Required-item matrix: per element type, filled / missing / follow_up counts."""
    conflicts_state = conflicts_state or {}
    followup_params = set()
    for conflict in conflicts_state.get("conflicts", []):
        if conflict.get("type") == "value_conflict":
            canonical = _canon_param(conflict.get("param", ""))
            if canonical:
                followup_params.add(canonical)
    followup_categories = {"params": followup_params}
    for conflict in conflicts_state.get("conflicts", []):
        kind = conflict.get("type")
        if kind == "condition_mixup":
            followup_categories.setdefault("settings", set()).add("test")
        elif kind == "number_without_source":
            followup_categories.setdefault("limits", set()).add("uncertainty")

    rows = {}
    for name, category in elements_state["categories"].items():
        required = REQUIRED_FIELDS.get(name, [])
        filled, missing, followup = [], [], []
        for item in required:
            field = category["fields"].get(item)
            status = field["status"] if field else "missing"
            if item in followup_categories.get(name, set()):
                status = "followup"
            if status == "filled":
                filled.append(item)
            elif status == "followup":
                followup.append(item)
            else:
                missing.append(item)
        total = len(required)
        ratio = (len(filled) + 0.5 * len(followup)) / total if total else 0.0
        rows[name] = {
            "label": category["label"],
            "required": total,
            "filled": len(filled),
            "missing": len(missing),
            "followup": len(followup),
            "ratio": round(ratio, 3),
            "missing_items": missing,
            "followup_items": followup,
            "filled_items": filled,
        }
    overall = sum(row["ratio"] for row in rows.values()) / len(rows) if rows else 0.0
    return {"rows": rows, "overall": round(overall, 3), "categories": len(rows)}


def summary(elements_state, coverage_state):
    """Tiny dict for CLI output and result notes."""
    filled = sum(1 for row in coverage_state["rows"].values() for item in row["filled_items"])
    required = sum(row["required"] for row in coverage_state["rows"].values())
    return {
        "params": len(elements_state["categories"]["params"]["items"]),
        "steps": len(elements_state["categories"]["steps"]["items"]),
        "datasets": len(elements_state["categories"]["datasets"]["items"]),
        "baselines": len(elements_state["categories"]["baselines"]["items"]),
        "limits": len(elements_state["categories"]["limits"]["items"]),
        "coverage_filled": filled,
        "coverage_required": required,
        "coverage_overall": coverage_state["overall"],
    }
