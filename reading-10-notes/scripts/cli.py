"""CLI: probe → prepare → next → apply → (card) → check → finalize.

Deterministic work (layout, section split, anchors, verification) is done by scripts;
the model is only asked to fill notes and the card, one chunk at a time.  All state
lives under --work so a run can resume after a timeout.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import apply as apply_mod
import card as card_mod
import finalize as finalize_mod
import knowledge as knowledge_mod
import prompts
import readers
import sections as sections_mod
import verify as verify_mod
from docmodel import (Paths, find_contract, read_json, write_json, write_text)

EXIT_OK, EXIT_QA, EXIT_NO_MATERIALS, EXIT_NO_SECTIONS, EXIT_ERROR = 0, 2, 3, 4, 5


def _paths(args):
    return Paths(input_dir=args.input, work_dir=args.work, out_dir=args.out)


def _case(input_dir):
    for name in ("case.json", "input.json", "case.jsonc"):
        path = os.path.join(input_dir, name)
        if os.path.exists(path):
            try:
                return read_json(path)
            except Exception:
                continue
    return {}


def _materials(input_dir):
    found = [p for p in readers.find_materials(input_dir) if readers.supported(p)]
    return found


def _load_doc(paths, args, materials):
    path = materials[0]
    doc = readers.read_document(path, work_dir=paths.work, ocr_on=not args.no_ocr)
    return doc


def _slim_doc(doc):
    pages = []
    for page in doc.get("pages", []) or []:
        page_no = page.get("page") or page.get("page_no") or 1
        blocks = [{"block_id": b.get("block_id"), "text": b.get("text") or "",
                   "role": b.get("role") or "body", "page": page_no}
                  for b in page.get("blocks", []) or [] if b.get("block_id")]
        pages.append({"page": page_no, "blocks": blocks,
                      "width": page.get("width"), "height": page.get("height"),
                      "text_layer": page.get("text_layer")})
    return {"pages": pages, "title": doc.get("title"),
            "authors": doc.get("meta", {}).get("authors") or [],
            "pages_count": len(pages), "path": doc.get("path"),
            "text_layer": doc.get("text_layer"), "encrypted": bool(doc.get("encrypted")),
            "tables": doc.get("tables") or [], "formulas": doc.get("formulas") or [],
            "issues": doc.get("issues") or [], "structure": doc.get("structure")}


def _work_json(paths, name, default=None):
    path = os.path.join(paths.work, name)
    if not os.path.exists(path):
        return default
    try:
        return read_json(path)
    except Exception:
        return default


def _state(paths):
    return _work_json(paths, "state.json", {"done": [], "card": False})


def _save_state(paths, state):
    write_json(os.path.join(paths.work, "state.json"), state)


def cmd_probe(args):
    paths = _paths(args)
    case = _case(paths.input)
    mode, spec, contract_path = find_contract(case or {})
    materials = _materials(paths.input)
    info = {
        "input": paths.input,
        "case_id": (case or {}).get("case_id") or (case or {}).get("id"),
        "materials": [os.path.basename(m) for m in materials],
        "contract": {"mode": mode, "path": contract_path},
    }
    print(json.dumps(info, ensure_ascii=False, indent=1))
    return EXIT_OK if materials else EXIT_NO_MATERIALS


def cmd_prepare(args):
    paths = _paths(args)
    os.makedirs(paths.work, exist_ok=True)
    os.makedirs(paths.out, exist_ok=True)
    materials = _materials(paths.input)
    if not materials:
        print("no readable materials under %s" % paths.input, file=sys.stderr)
        return EXIT_NO_MATERIALS
    doc = _load_doc(paths, args, materials)
    sec = sections_mod.build_sections(doc, max_section_tokens=args.max_tokens,
                                      max_sections=args.max_sections)
    if not sec.get("sections"):
        print("no sections could be derived", file=sys.stderr)
        return EXIT_NO_SECTIONS
    write_json(os.path.join(paths.work, "doc.json"), _slim_doc(doc))
    case_copy = _case(paths.input)
    if case_copy:
        write_json(os.path.join(paths.work, "case.json"), case_copy)
    write_json(os.path.join(paths.work, "sections.json"), sec)
    prompts_dir = Path(paths.work) / "prompts"
    prompts_dir.mkdir(parents=True, exist_ok=True)
    doc_meta = {"title": doc.get("title"), "authors": doc.get("meta", {}).get("authors") or [],
                "pages": len(doc.get("pages", []) or [])}
    index = {"chunks": [], "sections": []}
    auto_notes = {}
    for section in sec["sections"]:
        index["sections"].append({"section_id": section["section_id"], "title": section["title"],
                                  "path": section["path"], "pages": [section["page_from"], section["page_to"]],
                                  "chunks": [c["chunk_id"] for c in section["chunks"]]})
        # Front matter is metadata, not prose: fill it from the source instead of
        # spending a model request (and instead of inviting invented purpose text).
        if str(section.get("title") or "").lower().startswith("front matter"):
            auto_notes[section["section_id"]] = _front_matter_note(section, doc_meta)
            continue
        for n, chunk in enumerate(section["chunks"], start=1):
            prompt = prompts.build_section_prompt(section, chunk, doc_meta, part=n,
                                                  parts=len(section["chunks"]),
                                                  target_language=args.lang)
            write_text(str(prompts_dir / (chunk["chunk_id"] + ".md")), prompt)
            index["chunks"].append({"chunk_id": chunk["chunk_id"], "section_id": section["section_id"],
                                    "tokens": chunk["tokens"]})
    if auto_notes:
        existing = _work_json(paths, "notes.json", {}) or {}
        existing.update(auto_notes)
        write_json(os.path.join(paths.work, "notes.json"), existing)
    write_json(os.path.join(paths.work, "chunks.json"), index)
    _save_state(paths, {"done": [], "card": False})
    print(json.dumps({"sections": sec["stats"]["sections"], "chunks": sec["stats"]["chunks"],
                      "synthetic": sec["stats"]["synthetic"],
                      "prompts": str(prompts_dir)}, ensure_ascii=False))
    return EXIT_OK


def _front_matter_note(section, doc_meta):
    """Metadata note for the material above the first heading (title, authors, venue)."""
    authors = ", ".join(doc_meta.get("authors") or [])
    chunks = section.get("chunks") or []
    evidence = []
    quote = ""
    if chunks:
        block_ids = chunks[0].get("block_ids") or []
        first_line = (chunks[0].get("text") or "").splitlines()[0]
        if block_ids and first_line:
            quote = first_line.split("] ", 1)[-1][:160]
            evidence.append({"page": section.get("page_from") or 1, "block_id": block_ids[0],
                             "quote": quote})
    return {
        "purpose": "", "approach": "",
        "results": "",
        "conclusions": "",
        "data": ("Authors: %s. " % authors if authors else "") + ("Source: %s." % (doc_meta.get("title") or "")),
        "key_numbers": [], "preconditions": [], "limitations": [],
        "evidence": evidence, "auto": "front_matter",
    }


def _pending(paths):
    state = _state(paths)
    index = _work_json(paths, "chunks.json", {"chunks": []})
    done = set(state.get("done") or [])
    return [c for c in index["chunks"] if c["chunk_id"] not in done]


def cmd_next(args):
    paths = _paths(args)
    pending = _pending(paths)
    if args.chunk:
        pending = [c for c in pending if c["chunk_id"] == args.chunk]
    if not pending:
        print("all chunks are done", file=sys.stderr)
        return EXIT_OK
    chunk = pending[0]
    path = os.path.join(paths.work, "prompts", chunk["chunk_id"] + ".md")
    text = Path(path).read_text(encoding="utf-8")
    if args.out_prompt:
        write_text(args.out_prompt, text)
        print(json.dumps({"chunk_id": chunk["chunk_id"], "section_id": chunk["section_id"],
                          "prompt": args.out_prompt, "remaining": len(pending)}, ensure_ascii=False))
    else:
        print(text)
    return EXIT_OK


def cmd_apply(args):
    paths = _paths(args)
    answer = args.text or ""
    if args.file:
        answer = Path(args.file).read_text(encoding="utf-8")
    if not answer.strip():
        print("empty answer", file=sys.stderr)
        return EXIT_ERROR
    sec = _work_json(paths, "sections.json")
    section = next((s for s in sec["sections"] if s["section_id"] == args.section), None)
    if not section:
        print("unknown section %s" % args.section, file=sys.stderr)
        return EXIT_ERROR
    chunk = next((c for c in section["chunks"] if c["chunk_id"] == args.chunk), None)
    if not chunk:
        print("unknown chunk %s" % args.chunk, file=sys.stderr)
        return EXIT_ERROR

    note, items, issues = apply_mod.apply_section_answer(section, chunk, answer)
    notes = _work_json(paths, "notes.json", {})
    kstore = _work_json(paths, "knowledge.json", {"items": [], "issues": []})
    if note is not None:
        existing = notes.get(args.section)
        if existing:
            merged = apply_mod.merge_chunk_notes([existing, note])
            notes[args.section] = merged
        else:
            notes[args.section] = note
        write_json(os.path.join(paths.work, "notes.json"), notes)
    kstore["items"] = knowledge_mod.merge_items(list(kstore.get("items") or []) + items)
    kstore["issues"] = list(kstore.get("issues") or []) + issues
    write_json(os.path.join(paths.work, "knowledge.json"), kstore)
    state = _state(paths)
    if args.chunk not in (state.get("done") or []):
        state.setdefault("done", []).append(args.chunk)
    _save_state(paths, state)
    print(json.dumps({"chunk": args.chunk, "note": bool(note), "knowledge": len(items),
                      "issues": len(issues), "remaining": len(_pending(paths))}, ensure_ascii=False))
    return EXIT_OK if note is not None else EXIT_QA


def cmd_card(args):
    paths = _paths(args)
    answer = args.text or ""
    if args.file:
        answer = Path(args.file).read_text(encoding="utf-8")
    card, issues = apply_mod.apply_card(answer)
    if card is None:
        print(json.dumps({"card": False, "issues": issues}, ensure_ascii=False), file=sys.stderr)
        return EXIT_QA
    write_json(os.path.join(paths.work, "card.json"), card)
    state = _state(paths)
    state["card"] = True
    _save_state(paths, state)
    print(json.dumps({"card": True, "missing": card_mod.missing_fields(card),
                      "issues": len(issues)}, ensure_ascii=False))
    return EXIT_OK


def _prepare_inputs(paths, args):
    sec = _work_json(paths, "sections.json")
    doc = _work_json(paths, "doc.json")
    if not sec or not doc:
        print("run prepare first", file=sys.stderr)
        return None
    notes = _work_json(paths, "notes.json", {})
    kstore = _work_json(paths, "knowledge.json", {"items": []})
    card = _work_json(paths, "card.json", {})
    return sec, doc, notes, kstore, card


def cmd_check(args):
    paths = _paths(args)
    prepared = _prepare_inputs(paths, args)
    if not prepared:
        return EXIT_ERROR
    sec, doc, notes, kstore, card = prepared
    qa = verify_mod.run(doc, sec["sections"], notes, card, kstore.get("items") or [],
                        threshold=args.threshold)
    write_json(os.path.join(paths.work, "qa.json"), qa)
    print(json.dumps(qa["summary"], ensure_ascii=False))
    return EXIT_OK if qa["summary"]["passed"] else EXIT_QA


def cmd_finalize(args):
    paths = _paths(args)
    prepared = _prepare_inputs(paths, args)
    if not prepared:
        return EXIT_ERROR
    sec, doc, notes, kstore, card = prepared
    if _work_json(paths, "qa.json") is None:
        qa = verify_mod.run(doc, sec["sections"], notes, card, kstore.get("items") or [],
                            threshold=args.threshold)
    else:
        qa = _work_json(paths, "qa.json")
    case = _case(paths.input) or _work_json(paths, "case.json") or {}
    mode, spec, _ = find_contract(case or {})
    result = finalize_mod.build_result(paths, doc, sec["sections"], notes, card,
                                       kstore.get("items") or [], qa, case, mode, spec,
                                       task_text=args.task or "")
    notes_md = finalize_mod.build_notes_md(doc, sec["sections"], notes, card,
                                           kstore.get("items") or [], qa,
                                           result["case_id"])
    written = finalize_mod.write_outputs(paths, result, notes_md, qa, sec["sections"],
                                         kstore.get("items") or [], card)
    print(json.dumps({"status": result["status"], "score": qa["summary"]["score"],
                      "outputs": written}, ensure_ascii=False))
    return EXIT_OK


def cmd_all(args):
    code = cmd_prepare(args)
    if code != EXIT_OK:
        return code
    return cmd_check(args)


def build_parser():
    parser = argparse.ArgumentParser(prog="paper-notes",
                                     description="Turn a paper into anchored, section-aligned notes.")
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p):
        p.add_argument("--input", default=os.environ.get("NOTES_INPUT", "/input"))
        p.add_argument("--work", default=os.environ.get("NOTES_WORK", "/app/work"))
        p.add_argument("--out", default=os.environ.get("NOTES_OUT", "/app/output"))
        p.add_argument("--lang", default=os.environ.get("NOTES_LANG", "English"))
        p.add_argument("--no-ocr", action="store_true")
        p.add_argument("--max-tokens", type=int, default=1600)
        p.add_argument("--max-sections", type=int, default=40)
        p.add_argument("--threshold", type=float, default=0.8)

    for name in ("probe", "prepare", "next", "apply", "card", "check", "finalize", "all"):
        p = sub.add_parser(name)
        common(p)
        if name == "next":
            p.add_argument("--chunk", default=None)
            p.add_argument("--out-prompt", dest="out_prompt", default=None)
        if name == "apply":
            p.add_argument("--section", required=True)
            p.add_argument("--chunk", required=True)
            p.add_argument("--file", default=None)
            p.add_argument("--text", default=None)
        if name == "card":
            p.add_argument("--file", default=None)
            p.add_argument("--text", default=None)
        if name == "finalize":
            p.add_argument("--task", default="")
    # next --out conflicts with common --out; rename to --out-prompt
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "next":
        args.out_prompt = getattr(args, "out_prompt", None)
    handlers = {"probe": cmd_probe, "prepare": cmd_prepare, "next": cmd_next,
                "apply": cmd_apply, "card": cmd_card, "check": cmd_check,
                "finalize": cmd_finalize, "all": cmd_all}
    try:
        return handlers[args.command](args)
    except Exception as exc:  # keep the contract: exit 5 with a readable message
        print("error: %s: %s" % (type(exc).__name__, exc), file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
