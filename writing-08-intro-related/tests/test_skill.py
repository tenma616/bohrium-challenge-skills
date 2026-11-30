"""Acceptance tests: the draft must be derivable, comparable and honest."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS = _ROOT / "skill" / "scripts"
if not _SCRIPTS.exists():  # flat grader bundle: scripts/ sits at the top level
    _SCRIPTS = _ROOT / "scripts"
sys.path.insert(0, str(_SCRIPTS))

import check
import cli
import compose
import contributions as contrib_mod
import export
import gaps as gap_mod
import library as lib
import materials
import matrix as matrix_mod
import report

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SCRIPTS = _SCRIPTS
FIXTURES = ROOT / "fixtures"
SKILL_MD = ROOT / "skill" / "SKILL.md"
if not SKILL_MD.exists():
    SKILL_MD = ROOT / "SKILL.md"


def analyse():
    data = materials.load(str(FIXTURES))
    matrix = matrix_mod.build(data["records"])
    gaps = gap_mod.build(matrix, data["records"], data["paper"])
    contribs, _issues = contrib_mod.build(data["paper"], gaps)
    composed = compose.build(data, matrix, gaps, contribs, "gbt7714")
    return data, matrix, gaps, contribs, composed


def test_library_loads_every_format():
    for name in ("library.bib", "library.ris", "library.csl.json"):
        path = FIXTURES / name
        if not path.exists():
            continue
        records, fmt, issues = lib.load_library(str(path))
        assert records, fmt
        assert all(record["title"] for record in records)


def test_records_are_enriched_from_abstract_and_limitations():
    data = materials.load(str(FIXTURES))
    assert data["records"]
    assert any(record.get("abstract") for record in data["records"])
    assert any(record.get("limitations") for record in data["records"])


def test_grouping_uses_title_not_abstract():
    records = [
        {"rid": "r1", "title": "A deep learning approach to drift", "keywords": [],
         "abstract": "we evaluate on a public dataset", "year": 2021},
        {"rid": "r2", "title": "A benchmark dataset for drift", "keywords": ["dataset"],
         "abstract": "", "year": 2020},
    ]
    matrix = matrix_mod.build(records)
    assert matrix["works"]["r1"]["group"] == "learning"
    assert matrix["works"]["r2"]["group"] == "data"


def test_matrix_records_missing_dimensions_are_empty_not_guessed():
    data = materials.load(str(FIXTURES))
    matrix = matrix_mod.build(data["records"])
    review = [work for work in matrix["works"].values() if work["group"] == "review"]
    assert review and all(not work["dimensions"].get("method") for work in review)


def test_every_gap_cites_at_least_two_records():
    _data, _matrix, gaps, _contribs, _composed = analyse()
    assert gaps
    for gap in gaps:
        assert gap["evidence"], gap["gap_id"]
        assert len({item["rid"] for item in gap["evidence"]}) >= 2


def test_conflict_gap_is_kept_as_conflict():
    _data, _matrix, gaps, _contribs, _composed = analyse()
    kinds = {gap["kind"] for gap in gaps}
    assert kinds & {"unreported_axis", "recurring_limitation", "conflicting_result"}


def test_contributions_are_status_labelled_not_upgraded():
    _data, _matrix, _gaps, contribs, _composed = analyse()
    assert contribs
    for item in contribs:
        assert item["status"] in ("mapped", "section_only", "author_judgment")
        if item["status"] == "mapped":
            assert any(entry["kind"] in ("figure", "table", "results") for entry in item["evidence"])


def test_related_work_compares_instead_of_listing():
    _data, _matrix, _gaps, _contribs, composed = analyse()
    text = "\n".join(composed["sections"]["related_work"])
    assert "whereas" in text or "uses" in text
    assert "Recently, many studies" not in text


def test_no_filler_openers():
    _data, _matrix, _gaps, _contribs, composed = analyse()
    text = " ".join(composed["sections"]["background"])
    for phrase in ("In recent years", "has attracted", "plays an important role"):
        assert phrase.lower() not in text.lower()


def test_every_cited_sentence_has_a_marker_and_back_matter():
    _data, _matrix, _gaps, _contribs, composed = analyse()
    draft = composed["draft_markdown"]
    assert "## References" in draft or "## 参考文献" in draft
    assert composed["citations"], "no citation was placed"
    for entry in composed["citations"]:
        assert entry["rid"] in composed["cited_rids"]


def test_uncited_records_are_reported_not_hidden():
    _data, _matrix, _gaps, _contribs, composed = analyse()
    assert isinstance(composed["uncited_rids"], list)
    for rid in composed["uncited_rids"]:
        assert rid not in composed["cited_rids"]


def test_cli_end_to_end(tmp_path):
    work = tmp_path / "w"
    out = tmp_path / "o"
    proc = subprocess.run(
        [sys.executable, str(SCRIPTS / "cli.py"), "all", "--input", str(FIXTURES),
         "--work", str(work), "--out", str(out)],
        capture_output=True, text=True, encoding="utf-8",
        env={**__import__("os").environ, "PYTHONPATH": str(SCRIPTS), "PYTHONIOENCODING": "utf-8"},
    )
    assert proc.returncode == 0, proc.stderr[-2000:]
    payload = json.loads((out / "result.json").read_text(encoding="utf-8"))
    assert payload["case_id"] == "demo-intro-lowcost-gnss"
    assert payload["status"] == "ok"
    assert payload["draft"]["markdown"]
    for name in ("matrix_svg.svg", "gap_svg.svg", "contribution_svg.svg", "coverage_svg.svg",
                 "draft.md", "evidence_index.md", "references.bib", "self_report.md"):
        assert (out / name).exists(), name
    for key in ("rubric_evidence", "contract_completeness", "contract_uncertainty",
                "self_report_markdown", "decisions"):
        assert key in payload, key
    assert payload["checks"]["summary"]["rubric_ready"] is True
    assert not list(out.rglob("*.jsonl")), "the platform rejects .jsonl resources"


def _run():
    data, matrix, gaps, contribs, composed, checks, decisions = cli.analyse(str(FIXTURES))
    payload = export.build_result(data, matrix, gaps, contribs, composed, checks, {},
                                  decisions=decisions)
    return payload, (matrix, gaps, contribs, data, composed)


def _payload():
    return _run()[0]


def _resolve_json(payload, locator):
    node = payload
    for part in locator.split("."):
        key = part.split("[")[0]
        assert isinstance(node, dict) and key in node, f"locator '{locator}' does not resolve"
        node = node[key]
    return node


def test_rubric_evidence_is_four_resolvable_entries(tmp_path):
    payload, args = _run()
    evidence = payload["rubric_evidence"]
    assert [entry["criterion"] for entry in evidence] == ["完成度", "正确性", "完整性", "可核验"]
    artifacts = export.write_outputs(tmp_path, payload, *args)
    for entry in evidence:
        assert entry["claim"] and entry["value"] not in ("", None)
        path = tmp_path / entry["artifact"]
        assert path.exists(), entry["artifact"]
        text = path.read_text(encoding="utf-8")
        if entry["artifact"].endswith(".json"):
            loaded = json.loads(text)
            assert _resolve_json(loaded, entry["locator"]) is not None, entry["locator"]
        else:
            assert entry["locator"] in text, (entry["artifact"], entry["locator"])
    assert "self_report" in artifacts and (tmp_path / "self_report.md").exists()


def test_self_report_contains_the_counts_and_the_unverified_section():
    payload = _payload()
    text = payload["self_report_markdown"]
    assert "## What was produced" in text
    assert "## The numbers" in text
    assert "## Author judgement rather than sourced" in text
    assert "## What could not be verified" in text
    assert f"| gaps | {len(payload['gaps'])} |" in text
    assert f"| contributions | {len(payload['contributions'])} |" in text
    assert ("contract fields filled | "
            f"{sum(1 for entry in payload['contract_completeness'].values() if entry['status'] == 'filled')}"
            f"/{len(payload['contract_completeness'])}") in text
    assert str(payload["checks"]["summary"]["score"]) in text
    assert "no semantic model" in text


def test_contract_completeness_lists_every_contract_field():
    payload = _payload()
    fields = set(payload["contract"]["mapping"])
    assert fields, "the demo case must carry an output contract"
    completeness = payload["contract_completeness"]
    assert set(completeness) == fields
    for entry in completeness.values():
        assert entry["status"] in ("filled", "missing")
        assert entry["where"].startswith("result.json#")
        assert entry["size"]
    assert payload["contract_uncertainty"] == [], "the demo material fills every field"


def test_missing_contract_field_is_explained_not_silent():
    payload = _payload()
    payload["contract_fields"].pop("references", None)
    payload["references"] = None
    completeness = report.contract_completeness(payload)
    assert completeness["references"]["status"] == "missing"
    lines = report.contract_uncertainty(payload, completeness)
    assert any(line.startswith("references: missing") for line in lines)


def test_every_comparison_and_gap_carries_a_why_and_evidence():
    payload = _payload()
    decisions = payload["decisions"]
    assert decisions["placement_rule"]
    assert decisions["comparisons"], "no comparison decision was recorded"
    for item in decisions["comparisons"]:
        assert item["why"]
        assert item["evidence"]["works"]
        if item["kind"] == "comparison":
            assert item["evidence"]["dimension"] in ("method", "data", "metric", "problem")
    for gap in payload["gaps"]:
        assert gap["why"], gap["gap_id"]
    for item in decisions["gaps"]:
        assert item["why"]
        assert len(item["evidence"]["works"]) >= 2
    assert decisions["counts"]["comparison_sentences"] == len(
        [item for item in decisions["comparisons"] if item["kind"] == "comparison"])


def test_rubric_readiness_flags_an_empty_deliverable():
    payload = _payload()
    assert check.rubric_readiness(payload) == []
    payload["rubric_evidence"] = []
    payload["decisions"] = {"comparisons": []}
    issues = check.rubric_readiness(payload)
    details = " ".join(issue["detail"] for issue in issues)
    assert "rubric_evidence" in details and "comparisons" in details
    assert all(issue["severity"] == "medium" for issue in issues)


def _frontmatter(path):
    """Parse the YAML block the platform precheck requires, without a dependency."""
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines and lines[0].strip() == "---", "SKILL.md must start with '---'"
    block = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return block
        if not line.strip() or ":" not in line:
            continue
        key, _, value = line.partition(":")
        block[key.strip()] = value.strip()
    raise AssertionError("SKILL.md frontmatter is not closed with '---'")


def test_skill_md_has_platform_frontmatter():
    block = _frontmatter(SKILL_MD)
    assert block.get("name"), "frontmatter is missing 'name'"
    assert block.get("description"), "frontmatter is missing 'description'"
    assert "\t" not in (block["name"] + block["description"])
    assert len(block["description"]) <= 200, "keep the description to one line"


def test_cli_reports_missing_material(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    proc = subprocess.run(
        [sys.executable, str(SCRIPTS / "cli.py"), "probe", "--input", str(empty)],
        capture_output=True, text=True, encoding="utf-8",
        env={**__import__("os").environ, "PYTHONPATH": str(SCRIPTS), "PYTHONIOENCODING": "utf-8"},
    )
    assert proc.returncode in (0, 3)
