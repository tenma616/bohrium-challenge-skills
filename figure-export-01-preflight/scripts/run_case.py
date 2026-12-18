#!/usr/bin/env python3
"""One-command runner for S06 (规范导出与文件检查).

Use this when the evaluation harness provides a case directory (typically
/input with case.json, a requirements JSON and a figure script) and wants the
whole export + preflight + unified result.json flow done in one shot.

    python3 run_case.py                      # auto-detect /input, write /app/output
    python3 run_case.py --input-dir /input --output-dir /app/output
    python3 run_case.py --requirements req.json --script figure.py --output-dir out

The script only orchestrates: all export logic lives in export_artwork.py.
It never modifies the input files and always exits 0 after attempting the run.
"""
import argparse
import glob
import json
import os
import subprocess
import sys


def _load_json(path):
    with open(path, "r", encoding="utf-8-sig") as fh:
        return json.load(fh)


def _maybe_path(value, base_dir):
    """Return an absolute existing file path for a string value, else None."""
    if not isinstance(value, str) or not value.strip():
        return None
    s = value.strip()
    cands = [s]
    if not os.path.isabs(s):
        cands = [os.path.join(base_dir, s), s]
    for c in cands:
        if os.path.isfile(c):
            return os.path.abspath(c)
    return None


def _looks_like_requirements(obj):
    if not isinstance(obj, dict):
        return False
    keys = {str(k).lower() for k in obj.keys()}
    # check nested one level too ({"technical": {...}})
    for v in obj.values():
        if isinstance(v, dict):
            keys |= {str(k).lower() for k in v.keys()}
    hints = ("format", "file_name", "filename", "dpi", "width_mm", "height_mm",
             "color_mode", "compression", "transparency", "embed_fonts", "line_width")
    return sum(1 for h in hints if h in keys) >= 2


def _find_case(input_dir, explicit=None):
    cands = []
    if explicit:
        cands.append(explicit)
    cands += [
        os.environ.get("FIGEXPORT_CASE_JSON"),
        "/input/case.json",
        os.path.join(input_dir, "case.json"),
        os.path.join(input_dir, "input", "case.json"),
        os.path.join(os.getcwd(), "case.json"),
    ]
    for c in cands:
        if c and os.path.isfile(c):
            return os.path.abspath(c)
    return None


def _extract_requirements(case, case_path, input_dir, explicit=None):
    """Return (requirements_path, work_dir_requirements_or_None)."""
    if explicit and os.path.isfile(explicit):
        return os.path.abspath(explicit), None
    base = os.path.dirname(case_path) if case_path else input_dir
    # 1) inline requirement object inside case.json under common keys
    if isinstance(case, dict):
        for key in ("requirements", "requirement", "technical_requirements",
                    "export_requirements", "output_spec", "spec", "config",
                    "technical", "parameters"):
            for k, v in case.items():
                if str(k).lower() != key:
                    continue
                if isinstance(v, dict) and _looks_like_requirements(v):
                    return None, v
                p = _maybe_path(v, base)
                if p and p != os.path.abspath(case_path):
                    return p, None
    # 2) scan JSON files in input dir
    cands = []
    for pat in ("*.json", "*/*.json"):
        cands.extend(glob.glob(os.path.join(input_dir, pat)))
    best = None
    for p in cands:
        p = os.path.abspath(p)
        if case_path and p == os.path.abspath(case_path):
            continue
        if os.path.basename(p).lower() in ("result.json", "preflight.json"):
            continue
        try:
            obj = _load_json(p)
        except Exception:
            continue
        if not _looks_like_requirements(obj):
            continue
        # score by filename clue
        score = 0
        name = os.path.basename(p).lower()
        for clue in ("requirement", "spec", "config", "export", "figure"):
            if clue in name:
                score += 1
        best = (score, p)
        if score >= 1:
            break
    if best:
        return best[1], None
    return None, None


def _extract_script(case, case_path, input_dir, explicit=None):
    if explicit and os.path.isfile(explicit):
        return os.path.abspath(explicit)
    base = os.path.dirname(case_path) if case_path else input_dir
    if isinstance(case, dict):
        for key in ("figure_script", "plot_script", "script", "figure_script_path",
                    "make_figure_script", "plot_file", "code_file"):
            for k, v in case.items():
                if str(k).lower() != key:
                    continue
                p = _maybe_path(v, base)
                if p:
                    return p
    cands = []
    for pat in ("*.py", "*/*.py"):
        cands.extend(glob.glob(os.path.join(input_dir, pat)))
    py = [os.path.abspath(p) for p in cands
          if os.path.basename(p).lower() not in ("run_case.py", "export_artwork.py")
          and (not case_path or os.path.abspath(p) != os.path.abspath(case_path))]
    # prefer files defining make_figure
    for p in py:
        try:
            with open(p, "r", encoding="utf-8", errors="replace") as fh:
                if "make_figure" in fh.read():
                    return p
        except Exception:
            pass
    return py[0] if py else None


def main(argv=None):
    ap = argparse.ArgumentParser(description="Run the S06 export skill on a case directory.")
    ap.add_argument("--input-dir", default=None)
    ap.add_argument("--output-dir", default=None)
    ap.add_argument("--requirements", default=None)
    ap.add_argument("--script", default=None)
    ap.add_argument("--case", default=None)
    ap.add_argument("--work-dir", default=None)
    args = ap.parse_args(argv)

    here = os.path.dirname(os.path.abspath(__file__))
    export_script = os.path.join(here, "export_artwork.py")

    input_dir = args.input_dir or os.environ.get("FIGEXPORT_INPUT_DIR")
    if not input_dir:
        for cand in ("/input", "/app/input", os.path.join(os.getcwd(), "input"), os.getcwd()):
            if os.path.isdir(cand):
                input_dir = cand
                break
    input_dir = os.path.abspath(input_dir or os.getcwd())

    def _writable_dir(p):
        try:
            os.makedirs(p, exist_ok=True)
            probe = os.path.join(p, ".write_probe")
            with open(probe, "w") as fh:
                fh.write("ok")
            os.remove(probe)
            return True
        except Exception:
            return False

    output_dir = args.output_dir or os.environ.get("FIGEXPORT_OUTPUT_DIR")
    if not output_dir:
        canonical_out = "/app/output" if os.path.isdir("/app") else None
        if canonical_out and _writable_dir(canonical_out):
            output_dir = canonical_out
        else:
            output_dir = os.path.join(os.getcwd(), "output")
    output_dir = os.path.abspath(output_dir)
    os.makedirs(output_dir, exist_ok=True)
    work_dir = args.work_dir or os.environ.get("FIGEXPORT_WORK_DIR")
    if not work_dir:
        canonical_work = "/app/work" if os.path.isdir("/app") else None
        work_dir = canonical_work if (canonical_work and _writable_dir(canonical_work)) else os.path.join(os.getcwd(), "work")
    work_dir = os.path.abspath(work_dir)
    os.makedirs(work_dir, exist_ok=True)

    case_path = _find_case(input_dir, args.case)
    case = {}
    if case_path:
        try:
            loaded = _load_json(case_path)
            if isinstance(loaded, dict):
                case = loaded
        except Exception as exc:
            print("warning: cannot parse case.json: %s" % exc, file=sys.stderr)

    req_path, inline_req = _extract_requirements(case, case_path, input_dir, args.requirements)
    if req_path is None and inline_req is not None:
        req_path = os.path.join(work_dir, "requirements.json")
        with open(req_path, "w", encoding="utf-8") as fh:
            json.dump(inline_req, fh, ensure_ascii=False, indent=2)
    fig_script = _extract_script(case, case_path, input_dir, args.script)

    print("input_dir  :", input_dir)
    print("case_json  :", case_path)
    print("requirements:", req_path)
    print("figure_script:", fig_script)
    print("output_dir :", output_dir)

    if not req_path or not fig_script:
        # Write an honest failure record so the harness always gets a result.json
        res = {
            "case_id": (case.get("case_id") or case.get("id")) if isinstance(case, dict) else None,
            "status": "failed",
            "errors": ["could not locate requirements JSON or figure script "
                       "(requirements=%r, figure_script=%r)" % (req_path, fig_script)],
            "sources": [{"type": "run_case", "input_dir": input_dir}],
            "uncertainty": ["run_case.py auto-detection failed; check --requirements/--script"],
            "change_records": [],
        }
        with open(os.path.join(output_dir, "result.json"), "w", encoding="utf-8") as fh:
            json.dump(res, fh, ensure_ascii=False, indent=2)
        print("ERROR: cannot locate requirements JSON or figure script")
        return 0

    env = dict(os.environ)
    if case_path:
        env["FIGEXPORT_CASE_JSON"] = case_path
    env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    proc = subprocess.run([sys.executable, export_script, req_path, fig_script, output_dir],
                          env=env)
    print("export_artwork exit code:", proc.returncode)

    # Post-check and complete missing contract fields if export_artwork could not.
    result_path = os.path.join(output_dir, "result.json")
    try:
        with open(result_path, "r", encoding="utf-8") as fh:
            result = json.load(fh)
    except Exception as exc:
        result = {"status": "failed", "errors": ["result.json missing or invalid: %s" % exc],
                  "case_id": None}
        with open(result_path, "w", encoding="utf-8") as fh:
            json.dump(result, fh, ensure_ascii=False, indent=2)

    pf_path = os.path.join(output_dir, "preflight.json")
    all_pass = None
    preflight_obj = None
    try:
        with open(pf_path, "r", encoding="utf-8") as fh:
            preflight_obj = json.load(fh)
            all_pass = preflight_obj.get("all_pass")
    except Exception:
        pass

    if isinstance(case, dict) and result.get("case_id") in (None, ""):
        cid = case.get("case_id") or case.get("caseId") or case.get("id")
        if cid is not None:
            result["case_id"] = cid
    # ensure every output_contract field exists at top level
    oc = None
    for src in (case,):
        if isinstance(src, dict):
            for key in ("output_contract", "outputContract", "contract"):
                if src.get(key) is not None:
                    oc = src.get(key)
                    break
    fields = []
    if isinstance(oc, dict):
        if any(str(k).lower() in ("required", "fields", "properties", "optional") for k in oc.keys()):
            for k, v in oc.items():
                if str(k).lower() in ("required", "fields", "optional") and isinstance(v, (list, tuple)):
                    fields += [str(x) for x in v if isinstance(x, str)]
                elif str(k).lower() == "properties" and isinstance(v, dict):
                    fields += [str(x) for x in v.keys()]
        else:
            fields += [str(x) for x in oc.keys()]
    elif isinstance(oc, (list, tuple)):
        fields += [str(x) for x in oc if isinstance(x, str)]
    for f in fields:
        if f not in result:
            result[f] = None
    # Backfill commonly referenced contract fields that export_artwork may leave empty.
    def _norm_key(k):
        return "".join(ch for ch in str(k).lower() if ch.isalnum())
    for f in list(result.keys()):
        nk = _norm_key(f)
        if nk in ("allpass",) and result.get(f) in (None, ""):
            result[f] = all_pass
        elif nk in ("preflight", "preflightjson", "preflightreport", "preflightpath") and result.get(f) in (None, "", "preflight.json") and preflight_obj is not None:
            result[f] = preflight_obj if nk in ("preflight", "preflightreport") else pf_path
        elif nk in ("preflightsummary",) and result.get(f) in (None, "") and isinstance(result.get("preflight_summary"), dict):
            result[f] = result["preflight_summary"]
    with open(result_path, "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)

    print("status=%s all_pass=%s output_file=%s format=%s" % (
        result.get("status"), all_pass, result.get("output_file"), result.get("format")))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception:
        import traceback
        print("UNEXPECTED ERROR in run_case.py:\n" + traceback.format_exc(), file=sys.stderr)
        sys.exit(0)
