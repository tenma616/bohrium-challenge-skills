"""gaps.py - turn what the materials do not say into specific follow-up questions.

Every gap answers three questions, because "missing" alone is not actionable:

1. ``missing``      - exactly what is absent.
2. ``why``          - why that absence blocks reproduction (a reader cannot rerun
                      or cannot trust the number, stated concretely).
3. ``where_to_find``- where the answer normally lives (config key, log line,
                      command, file, or "ask the author").

Gaps come from three places: the element-coverage matrix, the reported conflicts
(an unresolved conflict is itself a gap), and explicit probes for what a methods
section needs but no schema can infer (evaluation command, statistical
uncertainty, per-class metrics, ...). Missing materials degrade to "cannot
assess" instead of raising.
"""

from __future__ import annotations

import re

import common
import elements
import materials

CATEGORY_ORDER = ("repro", "settings", "params", "datasets", "baselines", "limits", "steps")
CATEGORY_LABEL = {
    "repro": "复现信息 / reproduction",
    "settings": "流程与设置 / setup",
    "params": "参数与超参 / parameters",
    "datasets": "数据与划分 / data",
    "baselines": "基线与对照 / baselines",
    "limits": "限制与失效 / limitations",
    "steps": "流程 / steps",
}

# Why an absent field blocks reproduction, in concrete terms.
WHY = {
    ("repro", "code_version"): "without a commit or tag the code may change after the run and the numbers cannot be tied to a code state",
    ("repro", "environment"): "library and CUDA versions change numerics and operator behaviour; a different version can shift the metric",
    ("repro", "train_command"): "without the exact command a reader cannot tell which config, seed or overrides produced the results",
    ("repro", "eval_command"): "without the evaluation command a reader cannot tell whether the reported number was produced by the same protocol (same split, same batch size, same checkpoint)",
    ("repro", "data_access"): "if the data cannot be obtained, no number can be recomputed; the access path must be stated",
    ("settings", "train"): "training-time settings decide what the model is; if they are absent the run cannot be repeated",
    ("settings", "validation"): "the validation split decides which checkpoint is reported; if its use is unstated the number's selection protocol is unknown",
    ("settings", "test"): "the test split must be described (touched how often, which batch size) or the reported number is not reproducible",
    ("settings", "hardware"): "GPU model and count change throughput and sometimes numerics; resources cannot be planned",
    ("settings", "software"): "framework and CUDA versions pin the numerical behaviour",
    ("settings", "seeds"): "without seeds the run cannot be repeated and the reported variance cannot be checked",
    ("settings", "repeats"): "one run cannot distinguish a real gain from seed noise",
    ("params", "seed"): "the seed controls every random draw; a missing seed makes the result a one-off",
    ("params", "learning_rate"): "the learning rate is the single parameter most likely to change the reported accuracy",
    ("params", "batch_size"): "the batch size changes effective optimization and must match what was run",
    ("params", "epochs"): "the number of epochs decides the training budget; without it the number is not comparable",
    ("params", "optimizer"): "optimizer choice and its defaults (beta, eps) affect convergence",
    ("params", "weight_decay"): "regularization strength changes the result and must be reported for a like-for-like comparison",
    ("datasets", "name"): "without the dataset identity the number cannot be located in the literature",
    ("datasets", "version"): "dataset revisions change labels and splits; a version is required to reproduce",
    ("datasets", "size"): "the sample count is the denominator of every metric and must be stated",
    ("datasets", "split"): "sizes and proportions of train/val/test determine what the metric is computed on",
    ("datasets", "preprocessing"): "preprocessing fitted on the wrong split leaks information; the fit/apply boundary must be stated",
    ("datasets", "randomness"): "the split procedure and random state decide which rows are in which split",
    ("baselines", "name"): "without naming the comparator there is no comparison",
    ("baselines", "version"): "a baseline version change can move its score by more than the claimed gain",
    ("baselines", "budget"): "a baseline trained with a different budget is not a like-for-like comparison",
    ("baselines", "metric"): "the baseline must be scored with the same metric definition",
    ("baselines", "statistics"): "a single baseline number has no spread; the comparison needs its seed variance or protocol",
    ("limits", "dataset_shift"): "a limitation that is not tied to a concrete data condition cannot guide a user",
    ("limits", "scope_coverage"): "unstated scope invites claims beyond the evidence",
    ("limits", "uncertainty"): "without stating what the spread does and does not cover, the numbers are read as confidence intervals",
}

WHERE = {
    ("repro", "code_version"): "run `git rev-parse HEAD` in the training repository and add a `git_commit`/`git_tag` line to the run log",
    ("repro", "environment"): "export the environment (`pip freeze` / `conda env export`) or log python/torch/cuda versions at run start",
    ("repro", "train_command"): "copy the launch command into the run log or the README",
    ("repro", "eval_command"): "add the evaluation entry point (script or `python -m ...`) and the flags it was called with",
    ("repro", "data_access"): "state the download URL, request process or internal path, and the license",
    ("settings", "train"): "config file training section and the run-log start line",
    ("settings", "validation"): "the code path that selects the checkpoint, plus the run log",
    ("settings", "test"): "the evaluation code path and the metrics file",
    ("settings", "hardware"): "the run log's hardware line, or `nvidia-smi` output saved with the run",
    ("settings", "software"): "the environment dump shipped with the run",
    ("settings", "seeds"): "the config's seed list and the run log",
    ("settings", "repeats"): "the number of runs per configuration in the run log or metrics file",
    ("params", "seed"): "the config file (`seed`) or the argparse default",
    ("params", "learning_rate"): "the config's optimizer section or the argparse default",
    ("params", "batch_size"): "the config's training section or the argparse default",
    ("params", "epochs"): "the config's training section or the run-log start line",
    ("params", "optimizer"): "the config's optimizer section or the code that builds it",
    ("params", "weight_decay"): "the config's optimizer section or the code that builds it",
    ("datasets", "name"): "the dataset card (DATASET.md) or the data loader",
    ("datasets", "version"): "the dataset card release line or the data root path (usually contains the version)",
    ("datasets", "size"): "the dataset card, or a row count from the data loader",
    ("datasets", "split"): "the dataset card split section and the split index file",
    ("datasets", "preprocessing"): "the dataset card, or the transform pipeline in the code",
    ("datasets", "randomness"): "the dataset card's split procedure, or the split script's random seed",
    ("baselines", "name"): "the config's baselines list, or the results table",
    ("baselines", "version"): "the baseline's citation, checkpoint name or repository tag",
    ("baselines", "budget"): "the baseline's training config: epochs, data, compute",
    ("baselines", "metric"): "the evaluation code used for the baseline",
    ("baselines", "statistics"): "the baseline's per-seed numbers or the script that produced them",
    ("limits", "dataset_shift"): "the dataset card's known-limitation section and the split construction",
    ("limits", "scope_coverage"): "the results table: which datasets/models/hardware the numbers cover",
    ("limits", "uncertainty"): "the metrics file: what the reported std is computed over",
}


def _gap(gap_id, category, title, missing, why, where, severity="medium", provenance=None, related=None):
    return {
        "id": gap_id,
        "category": category,
        "category_label": CATEGORY_LABEL.get(category, category),
        "title": title,
        "missing": missing,
        "why": why,
        "where_to_find": where,
        "severity": severity,
        "provenance": provenance,
        "related": related,
    }


def _iter_items(node):
    """Element items come as a list (datasets/baselines/limits) or a dict (repro/settings)."""
    items = (node or {}).get("items")
    if isinstance(items, list):
        return items
    if isinstance(items, dict):
        return list(items.values())
    return []


ANNOTATION_HINT = re.compile(r"ground[\s_-]?truth|answer|gold|expected|annotation", re.I)


def _evidence_texts(materials_state):
    """Texts that may document the experiment: excludes instructions and answer keys."""
    kind_of = {}
    for kind, rels in (materials_state.get("kinds") or {}).items():
        for rel in rels:
            kind_of.setdefault(rel, kind)
    out = []
    for rel, text in materials.all_texts(materials_state):
        if ANNOTATION_HINT.search(rel):
            continue
        if kind_of.get(rel) in ("case", "task"):
            continue
        out.append((rel, text))
    return out


def _has_any(texts, pattern):
    regex = re.compile(pattern, re.I)
    for item in texts:
        text = item[1] if isinstance(item, (tuple, list)) and len(item) > 1 else item
        if regex.search(text or ""):
            return True
    return False


def _coverage_gaps(materials_state, elements_state, conflicts_state):
    gaps = []
    try:
        cov = elements.coverage(elements_state, conflicts_state)
    except Exception:  # noqa: BLE001 - coverage must not break gap detection
        return gaps
    for category in CATEGORY_ORDER:
        row = (cov.get("rows") or {}).get(category)
        if not row:
            continue
        for item in row.get("missing_items") or []:
            why = WHY.get((category, item))
            where = WHERE.get((category, item))
            gaps.append(
                _gap(
                    None,
                    category,
                    "Missing %s: %s" % (CATEGORY_LABEL.get(category, category), item),
                    "%s.%s" % (category, item),
                    why or "a methods section without %s leaves the reader unable to repeat this step" % item,
                    where or "the config, run log or code for this element",
                    severity="high" if category in ("repro", "params", "datasets") else "medium",
                )
            )
    return gaps


def _conflict_gaps(conflicts_state):
    gaps = []
    for conflict in (conflicts_state or {}).get("conflicts") or []:
        ctype = conflict.get("type")
        if ctype == "value_conflict":
            values = ", ".join(
                "%s (%s)" % (common.canon_key(value.get("value")), "; ".join(value.get("sources") or []))
                for value in conflict.get("values") or []
            )
            gaps.append(
                _gap(
                    None,
                    "params",
                    "Decide which %s value is authoritative" % (conflict.get("param") or "parameter"),
                    "the materials disagree: %s" % values,
                    "a reader cannot tell which value produced the reported numbers; following "
                    "the config and following the code default give different runs",
                    "the experiment owner (which command was actually used?), then correct the "
                    "config/code/draft so all three agree",
                    severity="high",
                    provenance=(conflict.get("evidence") or [None])[0],
                    related=conflict.get("type"),
                )
            )
        elif ctype == "condition_mixup":
            gaps.append(
                _gap(
                    None,
                    "settings",
                    "Resolve the split mix-up: %s" % (conflict.get("title") or "condition mix-up"),
                    conflict.get("detail") or "training and evaluation conditions are crossed",
                    conflict.get("impact") or "the reported number is not comparable across splits",
                    "the run log / metrics file show which split each number came from; "
                    "re-label the draft or rerun the protocol as written",
                    severity="high",
                    provenance=(conflict.get("evidence") or [None])[0],
                    related=conflict.get("type"),
                )
            )
        elif ctype == "number_without_source":
            gaps.append(
                _gap(
                    None,
                    "limits",
                    "Source or delete the number %s"
                    % ", ".join(str(value.get("value")) for value in conflict.get("values") or []),
                    conflict.get("detail") or "a number in the draft has no source",
                    "an unsourced number cannot be verified and will be read as a measurement",
                    "add the measurement (log/csv/config) that produced it, or remove the claim",
                    severity="medium",
                    provenance=(conflict.get("evidence") or [None])[0],
                    related=conflict.get("type"),
                )
            )
    return gaps


def _probe_gaps(materials_state, elements_state):
    gaps = []
    all_texts = _evidence_texts(materials_state)
    drafts = [materials.text_of(materials_state, rel) for rel in materials.rels_of(materials_state, "draft")]
    datasets = (elements_state.get("categories") or {}).get("datasets") or {}
    baselines = (elements_state.get("categories") or {}).get("baselines") or {}
    repro = (elements_state.get("categories") or {}).get("repro") or {}
    settings = (elements_state.get("categories") or {}).get("settings") or {}
    limits = (elements_state.get("categories") or {}).get("limits") or {}

    # -- statistical treatment of the reported numbers
    if not _has_any(all_texts, r"confidence interval|significan|p-?value|bootstrap|t-test|wilcoxon|paired test"):
        gaps.append(
            _gap(
                None,
                "baselines",
                "No statistical comparison with the baselines",
                "no confidence interval, significance test or paired comparison appears in the "
                "materials; the only spread is the seed standard deviation",
                "with only a few seeds and a small gap, a reader cannot tell whether the improvement "
                "over the baseline exceeds run-to-run noise",
                "compute per-seed differences and report a paired test or CI; the per-seed "
                "numbers are in the metrics file",
                severity="medium",
            )
        )

    # -- per-class / disaggregated metrics
    if not _has_any(all_texts, r"per-class|per class|confusion matrix|precision|recall|class-wise"):
        gaps.append(
            _gap(
                None,
                "baselines",
                "Only aggregate metrics are reported",
                "no per-class accuracy/F1 or confusion matrix in the materials",
                "an aggregate macro-F1 can hide a class that fails completely; a reader cannot "
                "see whether the gain is uniform across classes",
                "evaluate once with `classification_report` on the test split and add the table",
                severity="medium",
            )
        )

    # -- separate evaluation entry point
    repro_items = repro.get("items") or {}
    eval_field = (repro_items.get("eval_command") or {}) if isinstance(repro_items, dict) else {}
    eval_note = str(eval_field.get("note") or "") if isinstance(eval_field, dict) else ""
    if "same script" in eval_note or "inside the" in eval_note or "training script" in eval_note:
        gaps.append(
            _gap(
                None,
                "repro",
                "No standalone evaluation command",
                "no command or evaluation code turns a saved checkpoint into the reported "
                "metric; evaluation only happens inside the training script",
                "reported numbers cannot be recomputed from released checkpoints without "
                "retraining, and the evaluation protocol (split, batch size, aggregation) is "
                "only implicit in the code",
                "add `python eval.py --checkpoint <path> --split test` (or document the exact "
                "in-process call and its flags) to the run log",
                severity="high",
            )
        )

    # -- environment lockfile
    if not _has_any(
        all_texts,
        r"requirements\.txt|environment\.ya?ml|pip freeze|pyproject\.toml|conda env|lockfile|lock file",
    ):
        gaps.append(
            _gap(
                None,
                "repro",
                "No dependency lockfile",
                "versions are mentioned in the log but no environment file is shipped",
                "a reader rebuilding the environment cannot reproduce exact versions, and "
                "framework drift can change the metric",
                "ship the environment dump next to the training code",
                severity="medium",
            )
        )

    # -- data access
    if not _has_any(all_texts, r"download|access|licen[cs]e|redistribut|request|url|http"):
        gaps.append(
            _gap(
                None,
                "datasets",
                "Data access path is not stated",
                "no download URL, request process or license information",
                "if the dataset cannot be obtained the reported numbers cannot be recomputed",
                "add the dataset URL/request process and license to the dataset card",
                severity="high",
            )
        )

    # -- preprocessing promised but not described (in the written draft)
    for text in drafts:
        if re.search(r"preprocess", text, re.I) and re.search(
            r"will be added|later|TBD|to be determined|details.*(?:omitted|missing)", text, re.I
        ):
            gaps.append(
                _gap(
                    None,
                    "datasets",
                    "Preprocessing is promised but not described",
                    "the draft says more preprocessing details will be added later",
                    "a reader cannot rebuild the transform pipeline; if normalization is fitted "
                    "on the wrong split, the metric is inflated",
                    "copy the fit/apply steps (and the split each statistic is fitted on) from "
                    "the dataset card into the section",
                    severity="medium",
                )
            )
            break

    # -- baselines not rerun
    for item in _iter_items(baselines):
        if not isinstance(item, dict):
            continue
        if item.get("rerun") is False:
            gaps.append(
                _gap(
                    None,
                    "baselines",
                    "Baseline %s was not rerun on this split" % (item.get("name") or "?"),
                    "%s is quoted from another source (%s), not measured on the same test split"
                    % (item.get("name") or "the baseline", item.get("version") or "unknown version"),
                    "a number computed on a different split/budget is not a like-for-like comparison",
                    "rerun the baseline on the same split with the same evaluation script, or "
                    "state the difference explicitly in the text (the draft does not)",
                    severity="high" if item.get("same_budget") is not True else "medium",
                )
            )

    # -- limitations are generic
    limit_values = " ".join(
        str(item.get("value") or item.get("scenario") or "")
        for item in _iter_items(limits)
        if isinstance(item, dict)
    )
    if limit_values and not re.search(
        r"season|split|covariate|shift|domain|class|coverage|hardware|CUDA|seed|n=|scope", limit_values, re.I
    ):
        gaps.append(
            _gap(
                None,
                "limits",
                "Limitations are generic",
                "the limitations section does not name a concrete failure scenario",
                "generic limitations (\"may fail in some cases\") do not tell a user when the "
                "method breaks",
                "tie each limitation to a condition in the data or protocol (e.g. seasonal shift, "
                "the seed spread, single-GPU scope)",
                severity="medium",
            )
        )

    # -- seeds / repeats
    seed_field = (settings.get("fields") or {}).get("seeds") or {}
    if isinstance(seed_field, dict) and seed_field.get("status") != "filled":
        gaps.append(
            _gap(
                None,
                "settings",
                "Seed set is missing",
                "no seed list and no repeat count",
                "one run cannot separate a real gain from randomness",
                "record the seed list in the config and run each configuration at least twice",
                severity="high",
            )
        )

    # -- materials-level issues (missing files)
    for issue in materials_state.get("issues") or []:
        kind = issue.get("kind") or "material"
        severity = "high" if kind in ("missing_config", "missing_log", "missing_case") else "low"
        category = "repro" if kind in (
            "missing_config",
            "missing_log",
            "missing_case",
            "missing_code",
        ) else "datasets"
        gaps.append(
            _gap(
                None,
                category,
                "Material unavailable: %s" % kind,
                issue.get("detail") or kind,
                issue.get("impact") or "the missing file weakens every claim it would support",
                issue.get("where_to_find") or "the run directory: config, run log, metrics export, dataset card",
                severity=severity,
            )
        )
    return gaps


def detect(materials_state, elements_state, conflicts_state=None):
    errors = []
    gaps = []
    try:
        gaps.extend(_coverage_gaps(materials_state, elements_state, conflicts_state))
    except Exception as exc:  # noqa: BLE001
        errors.append({"stage": "coverage_gaps", "error": "%s: %s" % (type(exc).__name__, exc)})
    try:
        gaps.extend(_conflict_gaps(conflicts_state or {}))
    except Exception as exc:  # noqa: BLE001
        errors.append({"stage": "conflict_gaps", "error": "%s: %s" % (type(exc).__name__, exc)})
    try:
        gaps.extend(_probe_gaps(materials_state, elements_state))
    except Exception as exc:  # noqa: BLE001
        errors.append({"stage": "probe_gaps", "error": "%s: %s" % (type(exc).__name__, exc)})

    # Stable order: category, then severity, then title.
    severity_rank = {"high": 0, "medium": 1, "low": 2}
    category_rank = {name: index for index, name in enumerate(CATEGORY_ORDER)}
    gaps.sort(
        key=lambda gap: (
            category_rank.get(gap.get("category"), 99),
            severity_rank.get(gap.get("severity"), 3),
            gap.get("title") or "",
        )
    )
    for index, gap in enumerate(gaps, 1):
        gap["id"] = "G%02d" % index
    by_category = {}
    for gap in gaps:
        by_category[gap["category"]] = by_category.get(gap["category"], 0) + 1
    return {
        "gaps": gaps,
        "counts": {
            "total": len(gaps),
            "high": sum(1 for gap in gaps if gap.get("severity") == "high"),
            "medium": sum(1 for gap in gaps if gap.get("severity") == "medium"),
            "low": sum(1 for gap in gaps if gap.get("severity") == "low"),
            "by_category": by_category,
        },
        "errors": errors,
        "notes": [] if gaps else ["no gaps detected - verify the materials were complete before believing this"],
    }


def to_markdown(gaps_state, language="en"):
    """Render the follow-up list as the markdown body of gaps.md."""
    gaps = (gaps_state or {}).get("gaps") or []
    english = not str(language or "en").lower().startswith("zh")
    if not gaps:
        if language == "zh":
            return "# 追问清单\n\n材料中没有发现缺口。这只有在材料确实完整时才有意义。\n"
        return "# Follow-up questions\n\nNo gaps detected. This is only meaningful if the materials were complete.\n"
    if language == "zh":
        lines = [
            "# 追问清单（缺失项 → 为什么影响复现 → 去哪里找）",
            "",
            "共 %d 条，其中 high %d 条。每条都指向一个可执行动作。"
            % (len(gaps), sum(1 for gap in gaps if gap.get("severity") == "high")),
            "",
            "| ID | 类别 | 严重度 | 缺什么 | 为什么影响复现 | 去哪里找 |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        for gap in gaps:
            lines.append(
                "| %s | %s | %s | %s | %s | %s |"
                % (
                    gap["id"],
                    gap.get("category_label"),
                    gap.get("severity"),
                    _cell(gap.get("title")),
                    _cell(gap.get("why")),
                    _cell(gap.get("where_to_find")),
                )
            )
        lines.append("")
        return "\n".join(lines)
    lines = [
        "# Follow-up questions (what is missing → why it blocks reproduction → where to find it)",
        "",
        "%d gaps, %d of them high severity. Each line names an action."
        % (len(gaps), sum(1 for gap in gaps if gap.get("severity") == "high")),
        "",
        "| ID | Category | Severity | What is missing | Why it blocks reproduction | Where to find it |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for gap in gaps:
        lines.append(
            "| %s | %s | %s | %s | %s | %s |"
            % (
                gap["id"],
                _label(gap, english),
                gap.get("severity"),
                _cell(gap.get("title")),
                _cell(gap.get("why")),
                _cell(gap.get("where_to_find")),
            )
        )
    lines.append("")
    return "\n".join(lines)


CATEGORY_LABEL_EN = {
    "steps": "flow and setup / steps",
    "settings": "flow and setup / settings",
    "params": "parameters and hyper-parameters",
    "datasets": "data and splits",
    "baselines": "baselines and comparisons",
    "repro": "reproduction information",
    "limits": "limitations and failure modes",
}


def _label(gap, english):
    """English cases get an English category label; Chinese cases keep the bilingual one."""
    if not english:
        return gap.get("category_label")
    return CATEGORY_LABEL_EN.get(gap.get("category"), gap.get("category_label"))


def _cell(text):
    return str(text or "").replace("|", "\\|").replace("\n", " ").strip()


def summary(gaps_state):
    counts = (gaps_state or {}).get("counts") or {}
    return {
        "total": counts.get("total", 0),
        "high": counts.get("high", 0),
        "by_category": counts.get("by_category") or {},
    }


if __name__ == "__main__":  # pragma: no cover - manual probe helper
    import json
    import sys

    root = sys.argv[1] if len(sys.argv) > 1 else "fixtures"
    state = materials.load(root)
    elements_state = elements.extract(state)
    import conflicts as conflicts_module

    conflict_state = conflicts_module.detect(state, elements_state)
    result = detect(state, elements_state, conflict_state)
    print(json.dumps(result["counts"], ensure_ascii=False))
    for gap in result["gaps"]:
        print(gap["id"], gap["category"], gap["severity"], "|", gap["title"])
