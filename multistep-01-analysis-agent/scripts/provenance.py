"""provenance.py — append-only provenance logger for multistep scientific analysis.

Pure stdlib. Records each pipeline step (inputs, outputs, rules, row counts, status,
error message, software versions, timestamps) to provenance.json and a readable
provenance.md. Also provides file hashing so every artifact can be tied to a digest.

Usage:
    python provenance.py --dir /app/output --demo
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import platform
import sys

SOFTWARE = {
    "python": sys.version.split()[0],
    "platform": platform.platform(),
}


def now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def file_record(path: str) -> dict:
    rec = {"path": path}
    try:
        rec["size_bytes"] = os.path.getsize(path)
        rec["sha256"] = sha256_file(path)
    except OSError as exc:
        rec["error"] = str(exc)
    return rec


class ProvenanceLogger:
    """Logs into a JSON event list; atomic writes keep the file valid after every step."""

    def __init__(self, out_dir: str, case_id=None):
        self.out_dir = out_dir
        os.makedirs(out_dir, exist_ok=True)
        self.json_path = os.path.join(out_dir, "provenance.json")
        self.md_path = os.path.join(out_dir, "provenance.md")
        self.case_id = case_id
        self.software = dict(SOFTWARE)
        self.events = []
        self._load()

    def _load(self) -> None:
        if os.path.exists(self.json_path):
            try:
                with open(self.json_path, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                if isinstance(data, dict) and isinstance(data.get("events"), list):
                    self.events = data["events"]
                    self.software = data.get("software", self.software)
                    if self.case_id is None:
                        self.case_id = data.get("case_id")
            except Exception:
                self.events = []

    def _save(self) -> None:
        payload = {
            "case_id": self.case_id,
            "software": self.software,
            "updated_at": now_iso(),
            "events": self.events,
        }
        tmp = self.json_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, self.json_path)
        lines = [
            "# Provenance log",
            "",
            "- case_id: %s" % self.case_id,
            "- updated_at: %s" % payload["updated_at"],
            "- software: %s" % json.dumps(self.software, ensure_ascii=False),
            "",
            "| # | time | step | status | detail | inputs | outputs |",
            "|---|---|---|---|---|---|---|",
        ]
        for i, ev in enumerate(self.events, 1):
            ins = ", ".join(str(x) for x in ev.get("inputs", [])[:4])
            outs = ", ".join(str(x) for x in ev.get("outputs", [])[:4])
            detail = str(ev.get("detail", "")).replace("|", "/").replace("\n", " ")[:160]
            lines.append("| %d | %s | %s | %s | %s | %s | %s |" % (
                i, ev.get("time", ""), ev.get("step", ""), ev.get("status", ""),
                detail, ins, outs))
        with open(self.md_path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")

    def log(self, step: str, status: str = "ok", detail: str = "",
            inputs=None, outputs=None, rules=None, row_counts=None, error=None) -> dict:
        ev = {
            "index": len(self.events) + 1,
            "time": now_iso(),
            "step": step,
            "status": status,
            "detail": detail,
            "inputs": [file_record(p) if isinstance(p, str) and os.path.isfile(p) else str(p)
                       for p in (inputs or [])],
            "outputs": [file_record(p) if isinstance(p, str) and os.path.isfile(p) else str(p)
                        for p in (outputs or [])],
        }
        if rules:
            ev["rules"] = rules
        if row_counts is not None:
            ev["row_counts"] = row_counts
        if error:
            ev["error"] = str(error)[:2000]
        self.events.append(ev)
        self._save()
        return ev

    def ok(self, step, detail="", **kw):
        return self.log(step, "ok", detail, **kw)

    def warn(self, step, detail="", **kw):
        return self.log(step, "warning", detail, **kw)

    def fail(self, step, detail="", error=None, **kw):
        return self.log(step, "error", detail, error=error, **kw)

    def skip(self, step, detail="", **kw):
        return self.log(step, "skipped", detail, **kw)


def _demo() -> int:
    import tempfile
    d = tempfile.mkdtemp(prefix="prov_demo_")
    lg = ProvenanceLogger(d, case_id="demo-prov")
    lg.ok("inspect", "read 2 files", inputs=[__file__], outputs=[])
    lg.warn("stats", "scipy missing; inferential stats skipped")
    lg.fail("figure", "matplotlib missing", error="ImportError: No module named matplotlib")
    out = os.path.join(d, "x.json")
    with open(out, "w", encoding="utf-8") as fh:
        fh.write('{"ok": true}\n')
    lg.ok("write", "wrote final file", outputs=[out])
    print(json.dumps({"ok": True, "demo_dir": d, "events": len(lg.events),
                      "json_exists": os.path.exists(lg.json_path),
                      "md_exists": os.path.exists(lg.md_path)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dir", default="/app/output", help="directory for provenance.json/.md")
    ap.add_argument("--case-id", default=None)
    ap.add_argument("--demo", action="store_true", help="run a self-test in a temp dir")
    args = ap.parse_args()
    if args.demo:
        sys.exit(_demo())
    lg = ProvenanceLogger(args.dir, case_id=args.case_id)
    path = os.path.join(args.dir, "result.json")
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                r = json.load(fh)
            lg.ok("verify", "result.json parsed", outputs=[path], detail="keys=%d" % len(r))
            print("logged verify event; events=%d" % len(lg.events))
        except Exception as exc:
            lg.fail("verify", "result.json not valid JSON", error=exc)
            print("result.json invalid:", exc)
    else:
        lg.warn("verify", "result.json not found yet")
        print("no result.json in", args.dir)
    sys.exit(0)
