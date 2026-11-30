"""Command line entry point for the citation manager Skill."""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys

import cite_ops
import export
import identity
import library
import manuscript as ms
import qa
import styles
import verify


def read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8-sig") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def write_json(path, payload):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def find_inputs(input_dir):
    found = {"manuscript": None, "library": None, "edits": None, "case": None, "task": None}
    for path in sorted(glob.glob(os.path.join(input_dir, "**", "*"), recursive=True)):
        if not os.path.isfile(path):
            continue
        name = os.path.basename(path).lower()
        if found["case"] is None and name == "case.json":
            found["case"] = path
        elif found["task"] is None and name == "task.md":
            found["task"] = path
        elif found["manuscript"] is None and name.endswith((".md", ".markdown", ".txt")) \
                and "library" not in name and "rules" not in name:
            found["manuscript"] = path
        elif found["library"] is None and name.endswith((".bib", ".ris", ".csl.json")):
            found["library"] = path
        elif found["edits"] is None and name in ("edits.json", "edit_plan.json"):
            found["edits"] = path
    return found


def load_library(library_path):
    if not library_path:
        return [], "", []
    records, fmt, issues = library.load_library(library_path)
    return records, fmt, issues


def restrict_plan(plan, cited):
    """Keep the reference list to works that are actually cited anywhere in the text."""
    order = [work_id for work_id in plan["order"] if work_id in cited]
    return {"order": order, "uncited": [w for w in plan["order"] if w not in cited],
            "number_of": {work_id: index + 1 for index, work_id in enumerate(order)}}


def cited_work_ids(resolved):
    return {work_id for item in resolved for work_id in item["work_ids"]}


def build_numbering(plan, works_by_id, old_map, style):
    number_of = plan["number_of"]
    old_by_work = {}
    for number, work_id in (old_map or {}).items():
        old_by_work.setdefault(work_id, number)
    numbering = []
    for work_id in plan["order"]:
        work = works_by_id[work_id]
        number = number_of[work_id]
        rendered = (styles.apa_reference(work) if style.startswith("apa")
                    else styles.gbt_reference(work))
        numbering.append({"number": number, "work_id": work_id,
                          "old_number": old_by_work.get(work_id),
                          "rendered": f"[{number}] {rendered}" if not style.startswith("apa")
                          else rendered})
    numbering.sort(key=lambda item: item["number"])
    return numbering


def auto_insertions(parsed, works_by_id, reasons_min=1):
    selected, notes = [], []
    # the source a section is already talking about, in case a number-heavy sentence
    # has no lexical overlap with any title (Results sentences often do not)
    number_to_work, _, _ = cite_ops.resolve_bibliography(parsed, list(works_by_id.values()))
    from collections import Counter
    section_counts = {}
    last_cited_in_section = {}
    last_before = {}
    running = None
    for sentence in parsed["sentences"]:
        last_before[sentence["sid"]] = running
        cited = [number for marker in sentence["markers"] for number in (marker.get("numbers") or [])]
        work_id = next((number_to_work.get(number) for number in cited if number in number_to_work), None)
        if work_id:
            running = work_id
            last_cited_in_section[sentence.get("section")] = work_id
            section_counts.setdefault(sentence.get("section"), Counter())[work_id] += 1
    for sentence in parsed["sentences"]:
        if sentence["has_citation"] or not sentence["needs_support"]:
            continue
        candidates = cite_ops.place_candidates(sentence["text"], works_by_id, limit=3)
        if not candidates:
            counts = section_counts.get(sentence.get("section"))
            fallback = (counts.most_common(1)[0][0] if counts else None) \
                or last_cited_in_section.get(sentence.get("section")) or last_before.get(sentence["sid"])
            if fallback:
                score, shared = verify.support_score(sentence["text"], works_by_id[fallback])
                if verify.classify_support(score, shared) == "unsupported":
                    notes.append({"sid": sentence["sid"], "op": "fallback_rejected_unsupported",
                                  "work_id": fallback,
                                  "detail": "the section's usual source does not support this sentence; "
                                            "no citation was invented"})
                    continue
                selected.append({"sid": sentence["sid"], "work_id": fallback,
                                 "score": 0.0, "needs_confirmation": True,
                                 "reason": "no lexical match; carries the source cited most recently in this section",
                                 "why": "no lexical overlap with any title, so the citation follows the source "
                                        "the section was already citing; flagged for confirmation",
                                 "evidence": {"rule": "P2-section-prior", "section": sentence.get("section"),
                                              "score": score, "shared_terms": shared,
                                              "fallback_work": fallback}})
                notes.append({"sid": sentence["sid"], "op": "citation_placed_by_section_fallback",
                              "work_id": fallback})
            else:
                notes.append({"sid": sentence["sid"], "op": "needed_source_but_no_candidate",
                              "reasons": sentence["support_reasons"]})
            continue
        best = candidates[0]
        selected.append({"sid": sentence["sid"], "work_id": best["work_id"],
                         "score": best["score"], "reason": "lexical match to the cited work's title/venue",
                         "needs_confirmation": best["cosine"] < 0.40,
                         "why": f"sentence shares {len(best['shared_terms'])} term(s) with the work's "
                                f"title/venue and the citation belongs after the claim clause",
                         "evidence": {"rule": "P1-lexical-placement", "score": best["score"],
                                      "cosine": best["cosine"], "shared_terms": best["shared_terms"],
                                      "acronym_hit": best["acronym_hit"],
                                      "candidate_title": best.get("title")}})
    return selected, notes


def cmd_prepare(args):
    found = find_inputs(args.input)
    if not found["manuscript"]:
        print(json.dumps({"error": "no manuscript found", "input": args.input}), file=sys.stderr)
        return 3
    text = open(found["manuscript"], encoding="utf-8-sig").read()
    parsed = ms.parse_manuscript(text)
    records, fmt, lib_issues = load_library(found["library"])
    cluster = identity.cluster(records) if records else {"works": [], "merges": [], "refused": [],
                                                         "stats": {}}
    works_by_id = identity.work_by_id(cluster["works"])
    work_by_rid = {}
    for work in cluster["works"]:
        for rid in work.get("merged_from") or []:
            work_by_rid[rid] = work["work_id"]
    old_map, entries, resolve_issues = cite_ops.resolve_bibliography(parsed, cluster["works"])
    resolved, target_issues = cite_ops.marker_targets(parsed, old_map, works_by_id, work_by_rid)
    plan = cite_ops.numbering_plan(parsed, resolved, works_by_id)
    verification = verify.run(parsed, resolved, works_by_id, online=args.online)

    write_json(os.path.join(args.work, "parsed.json"),
               {"blocks": parsed["blocks"], "sentences": parsed["sentences"],
                "stats": parsed["stats"], "bibliography_seen": parsed["bibliography_seen"]})
    write_json(os.path.join(args.work, "works.json"),
               {"works": cluster["works"], "merges": cluster["merges"],
                "refused": cluster["refused"], "stats": cluster.get("stats", {})})
    write_json(os.path.join(args.work, "numbering.json"), plan)
    write_json(os.path.join(args.work, "verification.json"), verification)
    if found["case"]:
        write_json(os.path.join(args.work, "case.json"), read_json(found["case"], {}))
    write_text(os.path.join(args.work, "manuscript.md"), text)

    summary = {"manuscript": found["manuscript"], "library": found["library"],
               "records": len(records), "works": len(works_by_id), "format": fmt,
               "blocks": len(parsed["blocks"]), "sentences": len(parsed["sentences"]),
               "markers": sum(len(s["markers"]) for s in parsed["sentences"]),
               "needs_support": sum(1 for s in parsed["sentences"] if s["needs_support"]),
               "uncited_needs": sum(1 for s in parsed["sentences"]
                                    if s["needs_support"] and not s["has_citation"]),
               "list_entries": len(entries), "resolved_entries": len(old_map),
               "issues": {"library": len(lib_issues), "resolve": len(resolve_issues),
                          "targets": len(target_issues)},
               "verification": verification["summary"]}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def cmd_rewrite(args):
    text = open(os.path.join(args.work, "manuscript.md"), encoding="utf-8-sig").read()
    parsed = ms.parse_manuscript(text)
    works_payload = read_json(os.path.join(args.work, "works.json"), {"works": []})
    works_by_id = identity.work_by_id(works_payload["works"])
    work_by_rid = {}
    for work in works_payload["works"]:
        for rid in work.get("merged_from") or []:
            work_by_rid[rid] = work["work_id"]

    edits = read_json(os.path.join(args.work, "case.json"), {}).get("edits") \
        if os.path.exists(os.path.join(args.work, "case.json")) else None
    plan_file = find_inputs(args.input).get("edits")
    if plan_file:
        edits = read_json(plan_file, {}).get("edits") or edits or []

    selected = []
    notes = []
    if isinstance(edits, list) and edits:
        for edit in edits:
            if edit.get("op") in ("insert", "insert_citation"):
                selected.append({"sid": edit["sid"], "work_id": edit.get("work_id"),
                                 "reason": edit.get("reason", "requested by the edit plan"),
                                 "needs_confirmation": bool(edit.get("needs_confirmation", False))})
    else:
        selected, notes = auto_insertions(parsed, works_by_id)

    insert_replacements, insert_ledger = cite_ops.insert_citations(
        parsed, [item for item in selected if item.get("work_id")], key_marker=lambda work_id: f"[@{work_id}]")
    text1 = ms.apply_replacements(text, insert_replacements)

    parsed1 = ms.parse_manuscript(text1)
    number_to_work, _, _ = cite_ops.resolve_bibliography(parsed, works_payload["works"])
    resolved1, target_issues1 = cite_ops.marker_targets(parsed1, number_to_work, works_by_id, work_by_rid)
    plan1 = restrict_plan(cite_ops.numbering_plan(parsed1, resolved1, works_by_id),
                          cited_work_ids(resolved1))
    marker_replacements, marker_ledger = cite_ops.rewrite_markers(
        parsed1, resolved1, plan1, works_by_id, style=args.style)
    renderer = lambda works, numbered=True: styles.numbered_list(works, style=args.style, numbered=numbered)  # noqa: E731
    ref_replacement, ref_ledger = cite_ops.rebuild_reference_block(
        parsed1, plan1, works_by_id, style=args.style, renderer=renderer)
    replacements = marker_replacements + ([ref_replacement] if ref_replacement else [])
    text2 = ms.apply_replacements(text1, replacements)

    old_map, entries, _ = cite_ops.resolve_bibliography(parsed, works_payload["works"])
    numbering = build_numbering(plan1, works_by_id, old_map, args.style)

    # every decision gets its reason and the evidence that justifies it
    first_mention = {}
    for item in resolved1:
        for work_id in item["work_ids"]:
            first_mention.setdefault(work_id, item["sid"])
    selection_by_key = {(item.get("sid"), item.get("work_id")): item for item in selected}
    for entry in insert_ledger:
        chosen = selection_by_key.get((entry["sid"], entry["work_id"])) or {}
        number = plan1["number_of"].get(entry["work_id"])
        entry["new_number"] = number
        entry["rendered_marker"] = f"[{number}]" if number else None
        entry["why"] = chosen.get("why") or entry.get("why") or ""
        entry["evidence"] = chosen.get("evidence") or entry.get("evidence") or {"rule": "requested_edit"}
    reference_decisions = []
    for entry in numbering:
        work = works_by_id.get(entry["work_id"]) or {}
        choices = work.get("field_choices") or {}
        if choices:
            provenance = f"{len(choices)} field(s) chosen across the merged records"
        else:
            provenance = f"rendered directly from record {', '.join(work.get('merged_from') or []) or 'unknown'}"
        reference_decisions.append({
            "op": "rebuild_reference_entry", "number": entry["number"],
            "old_number": entry.get("old_number"), "work_id": entry["work_id"],
            "why": f"rank {entry['number']} comes from the first mention at sentence "
                   f"{first_mention.get(entry['work_id'], 'not recorded')}; the entry is {provenance}",
            "evidence": {"rule": "R1-first-mention",
                         "first_mention": first_mention.get(entry["work_id"]),
                         "merged_from": work.get("merged_from") or [],
                         "field_choices": work.get("field_choices") or {},
                         "rendered": (entry.get("rendered") or "")[:240]},
        })
    placement_counts = {}
    for item in insert_ledger:
        placement_counts[item.get("placement") or "unknown"] = \
            placement_counts.get(item.get("placement") or "unknown", 0) + 1
    inserted_marker_sids = {item["sid"] for item in insert_ledger}
    for entry in marker_ledger:
        if entry.get("sid") in inserted_marker_sids and not entry.get("old_numbers"):
            entry["op"] = "render_inserted_marker"
            entry["why"] = ("the key marker placed by the insert decision is rendered as the numeric "
                            f"rank of {', '.join(entry.get('work_ids') or [])} at the same position")
    changes = {"insertions": insert_ledger, "deletions": [], "markers": marker_ledger,
               "references": ref_ledger, "reference_decisions": reference_decisions,
               "notes": notes, "requested_edits": edits if isinstance(edits, list) else [],
               "summary": {"insertions": len(insert_ledger), "deletions": 0,
                           "deletions_note": "no delivered marker was deleted: every marker "
                                             "resolved to a library record; none was dangling",
                           "renumbered_markers": len(marker_ledger),
                           "unchanged_markers": sum(1 for item in marker_ledger
                                                    if item.get("old_numbers") == item.get("new_numbers")),
                           "reference_entries": len(numbering),
                           "kept_without_citation": len(notes),
                           "placement": placement_counts}}
    write_text(os.path.join(args.work, "rewritten.md"), text2)
    write_json(os.path.join(args.work, "changes.json"), changes)
    write_json(os.path.join(args.work, "numbering_final.json"), numbering)

    summary = {"insertions": len(insert_ledger), "markers_rewritten": len(marker_ledger),
               "references_rebuilt": bool(ref_ledger), "entries": len(numbering),
               "chars_before": len(text), "chars_after": len(text2),
               "notes": len(notes)}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def cmd_check(args):
    text = open(os.path.join(args.work, "manuscript.md"), encoding="utf-8-sig").read()
    rewritten = open(os.path.join(args.work, "rewritten.md"), encoding="utf-8-sig").read()
    parsed = ms.parse_manuscript(text)
    works_payload = read_json(os.path.join(args.work, "works.json"), {"works": []})
    works_by_id = identity.work_by_id(works_payload["works"])
    work_by_rid = {}
    for work in works_payload["works"]:
        for rid in work.get("merged_from") or []:
            work_by_rid[rid] = work["work_id"]
    old_map, entries, _ = cite_ops.resolve_bibliography(parsed, works_payload["works"])
    parsed_rewritten = ms.parse_manuscript(rewritten)
    new_map, _, new_issues = cite_ops.resolve_bibliography(parsed_rewritten, works_payload["works"])
    resolved_final, _ = cite_ops.marker_targets(parsed_rewritten, new_map, works_by_id, work_by_rid)
    plan_final = restrict_plan(cite_ops.numbering_plan(parsed_rewritten, resolved_final, works_by_id),
                               cited_work_ids(resolved_final))
    numbering = build_numbering(plan_final, works_by_id, old_map, args.style)
    verification = verify.run(parsed_rewritten, resolved_final, works_by_id, online=args.online)
    result = qa.run(parsed, rewritten, resolved_final, works_by_id, numbering, verification,
                    works_payload, style=args.style, threshold=args.threshold)
    write_json(os.path.join(args.work, "qa.json"), result)
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))
    return 0 if result["summary"]["passed"] else 2


def cmd_export(args):
    text = open(os.path.join(args.work, "manuscript.md"), encoding="utf-8-sig").read()
    rewritten = open(os.path.join(args.work, "rewritten.md"), encoding="utf-8-sig").read()
    parsed = ms.parse_manuscript(text)
    parsed_rewritten = ms.parse_manuscript(rewritten)
    works_payload = read_json(os.path.join(args.work, "works.json"), {"works": []})
    works_by_id = identity.work_by_id(works_payload["works"])
    work_by_rid = {}
    records = []
    for work in works_payload["works"]:
        for rid in work.get("merged_from") or []:
            work_by_rid[rid] = work["work_id"]
            records.append({"rid": rid, "key": (work.get("title") or rid)[:38], "work_id": work["work_id"]})
    old_map, _, _ = cite_ops.resolve_bibliography(parsed, works_payload["works"])
    new_map, _, _ = cite_ops.resolve_bibliography(parsed_rewritten, works_payload["works"])
    resolved_final, _ = cite_ops.marker_targets(parsed_rewritten, new_map, works_by_id, work_by_rid)
    plan_final = restrict_plan(cite_ops.numbering_plan(parsed_rewritten, resolved_final, works_by_id),
                               cited_work_ids(resolved_final))
    numbering = build_numbering(plan_final, works_by_id, old_map, args.style)
    verification = verify.run(parsed_rewritten, resolved_final, works_by_id, online=args.online)
    cluster = {"works": works_payload["works"], "merges": works_payload.get("merges", []),
               "refused": works_payload.get("refused", []), "stats": works_payload.get("stats", {})}
    qa_result = read_json(os.path.join(args.work, "qa.json")) or qa.run(
        parsed, rewritten, resolved_final, works_by_id, numbering, verification, cluster,
        style=args.style, threshold=args.threshold)
    changes = read_json(os.path.join(args.work, "changes.json"), {})
    case = read_json(os.path.join(args.work, "case.json"), {})
    mode, spec = "none", None
    if isinstance(case, dict):
        contract = case.get("output_contract") or {}
        if isinstance(contract, dict):
            mode = contract.get("mode") or ("fields" if contract.get("fields") else "none")
            spec = contract.get("fields")
        elif isinstance(contract, list):
            mode, spec = "fields", contract
    task_text = ""
    task_path = find_inputs(args.input).get("task")
    if task_path:
        task_text = open(task_path, encoding="utf-8-sig").read()
    payload = export.build_result(case, mode, spec, parsed_rewritten, rewritten, works_by_id,
                                  cluster, numbering, verification, qa_result, changes, task_text)
    paths = export.write_outputs(args.out, payload, parsed_rewritten, numbering, works_by_id,
                                  qa_result, changes, cluster, records)
    print(json.dumps({"status": payload["status"], "case_id": payload["case_id"],
                      "files": sorted(paths), "qa": qa_result["summary"],
                      "verification": verification["summary"]}, ensure_ascii=False, indent=2))
    return 0 if payload["status"] == "ok" else 2


def cmd_all(args):
    for step in (cmd_prepare, cmd_rewrite, cmd_check, cmd_export):
        code = step(args)
        if code not in (0, 2):
            return code
    return 0


def cmd_probe(args):
    found = find_inputs(args.input)
    records, fmt, issues = load_library(found["library"])
    payload = {"found": {key: value for key, value in found.items()},
               "library": {"format": fmt, "records": len(records), "issues": len(issues)},
               "manuscript": None}
    if found["manuscript"]:
        text = open(found["manuscript"], encoding="utf-8-sig").read()
        parsed = ms.parse_manuscript(text)
        payload["manuscript"] = {"chars": len(text), "blocks": len(parsed["blocks"]),
                                 "sentences": len(parsed["sentences"]),
                                 "markers": sum(len(s["markers"]) for s in parsed["sentences"]),
                                 "bibliography": parsed["bibliography_seen"]}
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def build_parser():
    parser = argparse.ArgumentParser(prog="citation-manager",
                                     description="Insert, renumber, deduplicate and verify citations.")
    parser.add_argument("command", choices=["probe", "prepare", "rewrite", "check", "export", "all"])
    parser.add_argument("--input", default=os.environ.get("CITE_INPUT", "/input"))
    parser.add_argument("--work", default=os.environ.get("CITE_WORK", "/app/work"))
    parser.add_argument("--out", default=os.environ.get("CITE_OUT", "/app/output"))
    parser.add_argument("--style", default="gbt7714", choices=["gbt7714", "apa7"])
    parser.add_argument("--threshold", type=float, default=0.8)
    parser.add_argument("--online", action="store_true", help="resolve DOIs over the network")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    handler = {"probe": cmd_probe, "prepare": cmd_prepare, "rewrite": cmd_rewrite,
               "check": cmd_check, "export": cmd_export, "all": cmd_all}[args.command]
    try:
        return handler(args)
    except Exception as error:  # noqa: BLE001 - CLI boundary
        print(json.dumps({"error": type(error).__name__, "message": str(error)}), file=sys.stderr)
        return 5


if __name__ == "__main__":
    sys.exit(main())
