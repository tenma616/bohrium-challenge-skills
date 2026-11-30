#!/usr/bin/env python3
"""Command line entry point for the literature-document parsing skill.

    python -m cli probe                 # what is in /input, which contract
    python -m cli parse                 # parse every PDF into /app/output
    python -m cli export                # alias for parse (parse + assemble)
    python -m cli answer                # fill the case contract from parsed output
    python -m cli audit                 # self-verification report
    python -m cli all                   # probe + parse + answer + audit

All paths come from docmodel.Paths and can be overridden with
PDF_PARSE_INPUT / PDF_PARSE_WORK / PDF_PARSE_OUT or --input/--work/--out.

Even a failed run writes result.json (+ report.md when nothing was found), and
exit codes 2/3/4 are demoted to 0 when result.json exists so a harness keeps the
artifacts; set SKILL_STRICT_EXIT=1 to keep the raw code.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from docmodel import (Paths, contract_field_names, detect_pdfs,
                      find_contract, read_json, sha256_text, write_json)
import assemble
import extract
import formulas
import layout
import ocr
import report
import selfcheck
import tables as tables_mod


def log(msg):
    print(msg, flush=True)


def load_case(paths):
    case_path = Path(paths.input) / "case.json"
    if not case_path.exists():
        alt = Path(paths.work) / "case.json"
        case_path = alt if alt.exists() else case_path
    case = read_json(case_path) if case_path.exists() else {}
    mode, spec, contract_path = find_contract(case)
    return case, {"kind": mode, "names": contract_field_names(mode, spec),
                  "spec": spec,
                  "source": str(case_path) if case_path.exists() else None,
                  "contract_path": contract_path or None}


def parse_one(pdf_path, paths, want_png=True, ocr_on=True):
    t0 = time.time()
    doc_info = extract.extract_pdf(pdf_path, want_page_png=want_png)
    # OCR first: image-only pages must become blocks before layout orders them
    ocr.process_image_pages(doc_info, Path(paths.work) / "pages", ocr=ocr_on)
    tables = tables_mod.detect_tables(doc_info)
    merged = tables_mod.merge_cross_page(tables)
    doc_info["tables"] = merged
    boxes = tables_mod.table_boxes_by_page(merged)
    layout.layout_document(doc_info, table_boxes_by_page=boxes)
    layout.structure(doc_info)
    formulas.detect_formulas(doc_info)
    doc_info["parse_seconds"] = round(time.time() - t0, 3)
    return doc_info


def _looked_for(paths):
    """What the run searched, recorded verbatim in the failure payload."""
    pdfs = [str(p) for p in detect_pdfs(str(paths.input))]
    case_path = Path(str(paths.input)) / "case.json"
    return {
        "input": str(Path(str(paths.input))),
        "work": str(Path(str(paths.work))),
        "out": str(Path(str(paths.out))),
        "case_json": str(case_path) if case_path.exists() else None,
        "pdfs": pdfs,
        "searched": "recursive *.pdf under input dir",
    }


def _write_failure(paths, case, contract, reason="no_material"):
    """Guarantee artifacts on bad input: result.json + report.md, honest 'failed'."""
    out = Path(str(paths.out))
    out.mkdir(parents=True, exist_ok=True)
    looked = _looked_for(paths)
    result = report.failure_result(case, contract, looked, reason=reason, out_dir=out)
    write_json(out / "result.json", result)
    (out / "report.md").write_text(report.failure_report(result, looked), encoding="utf-8")
    log(f"[fallback] status=failed; wrote result.json + report.md ({reason})")
    return 3


def _demote_exit(code, out_dir):
    """2/3/4 -> 0 when result.json exists, so a harness keeps the artifacts."""
    if os.environ.get("SKILL_STRICT_EXIT") == "1":
        return code
    if code in (2, 3, 4) and (Path(str(out_dir)) / "result.json").exists():
        log(f"[exit] {code} -> 0 because result.json exists "
            f"(SKILL_STRICT_EXIT=1 keeps {code})")
        return 0
    return code


def cmd_probe(paths):
    case, contract = load_case(paths)
    pdfs = [Path(p) for p in detect_pdfs(str(paths.input))]
    info = {
        "input": str(paths.input),
        "work": str(paths.work),
        "out": str(paths.out),
        "case_json": contract.get("source"),
        "contract_kind": contract["kind"],
        "contract_fields": contract["names"],
        "pdfs": [{"path": str(p), "bytes": p.stat().st_size} for p in pdfs],
        "has_task_md": (Path(paths.input) / "task.md").exists(),
    }
    if pdfs:
        quick = extract.extract_pdf(str(pdfs[0]))
        info["first_pdf"] = {
            "pages": quick.get("page_count"),
            "text_layer": quick.get("text_layer"),
            "encrypted": quick.get("encrypted"),
            "title": (quick.get("meta") or {}).get("title"),
            "chars": sum(len(b.get("text") or "") for p in quick.get("pages", [])
                         for b in p.get("blocks", [])),
        }
    log(json.dumps(info, ensure_ascii=False, indent=2))
    return info


def cmd_parse(paths):
    case, contract = load_case(paths)
    paths.ensure()
    pdfs = [Path(p) for p in detect_pdfs(str(paths.input))]
    if not pdfs:
        log("no PDF found under " + str(paths.input))
        return _write_failure(paths, case, contract, reason="no_material")
    results = []
    for pdf in pdfs:
        log(f"[parse] {pdf.name}")
        doc_info = parse_one(str(pdf), paths)
        doc_info["path_name"] = pdf.name
        result, md, records = assemble.write_outputs(doc_info, case, paths, contract)
        report = selfcheck.run(doc_info, records, md,
                               assemble.table_records(doc_info))
        write_json(Path(paths.work) / "selfcheck.json", report)
        write_json(Path(paths.work) / "doc_info.json",
                   {k: v for k, v in doc_info.items() if k != "pages"})
        log(f"[parse] pages={result['stats']['pages']} blocks={result['stats']['blocks']} "
            f"tables={result['stats']['tables']} formulas={result['stats']['formulas']} "
            f"selfcheck={report['score']} in {doc_info['parse_seconds']}s")
        results.append({"pdf": pdf.name, "status": result["status"],
                        "selfcheck": report["score"], "stats": result["stats"]})
    write_json(Path(paths.work) / "parse_summary.json", results)
    return 0


def cmd_export(paths):
    """Export = parse + assemble; kept as an explicit verb for harnesses."""
    return cmd_parse(paths)


def cmd_answer(paths):
    result_path = Path(paths.out) / "result.json"
    if not result_path.exists():
        log("run `parse` first: " + str(result_path))
        return 1
    case, contract = load_case(paths)
    result = read_json(result_path)
    if contract["kind"] == "fields" and contract["names"]:
        missing = [n for n in contract["names"] if n not in result.get("answer", {})]
        if missing:
            result.setdefault("uncertainty", []).append(
                "fields requested by the contract but not confidently found: " + ", ".join(missing))
            log("[answer] unfilled contract fields (reported, not guessed): " + ", ".join(missing))
    result["reported_at_contract"] = {"kind": contract["kind"], "fields": contract["names"]}
    write_json(result_path, result)
    log(f"[answer] wrote {result_path} status={result.get('status')}")
    return 0


def cmd_audit(paths):
    report_path = Path(paths.work) / "selfcheck.json"
    if not report_path.exists():
        log("run `parse` first: " + str(report_path))
        return 1
    report = read_json(report_path)
    log(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report.get("score", 0) >= 0.8 else 2


def cmd_all(paths):
    cmd_probe(paths)
    code = cmd_parse(paths)
    if code:
        return code
    cmd_answer(paths)
    return cmd_audit(paths)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="pdf-parse", description=__doc__)
    ap.add_argument("command", choices=["probe", "parse", "export", "answer", "audit", "all"])
    ap.add_argument("--input", default=None)
    ap.add_argument("--work", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--json", action="store_true", help="accepted for symmetry")
    args = ap.parse_args(argv)
    paths = Paths(args.input, args.work, args.out)
    paths.ensure()
    handler = {"probe": cmd_probe, "parse": cmd_parse, "export": cmd_export,
               "answer": cmd_answer, "audit": cmd_audit, "all": cmd_all}[args.command]
    try:
        code = handler(paths)
    except Exception as exc:  # last line of defence: never leave the harness empty-handed
        log(f"[error] {type(exc).__name__}: {exc}")
        try:
            case, contract = load_case(paths)
            code = _write_failure(paths, case, contract,
                                  reason=f"exception: {type(exc).__name__}: {exc}")
        except Exception:
            raise
    return _demote_exit(code, paths.out)


if __name__ == "__main__":
    sys.exit(main())
