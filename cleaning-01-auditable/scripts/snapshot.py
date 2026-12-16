#!/usr/bin/env python3
"""snapshot.py -- copy raw runtime inputs into output evidence and hash them.

Usage:
  python3 snapshot.py --out /app/output/evidence --input /input/case.json /input/task.md

Creates:
  <out>/raw/<basename>              byte-identical copy (input is never modified)
  <out>/input_manifest.json         path, size, sha256, first-seen timestamp, encoding sniff
"""
import argparse
import datetime
import hashlib
import json
import os
import shutil
import sys


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sniff_encoding(raw):
    if raw.startswith(b"\xef\xbb\xbf"):
        return "utf-8-bom"
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return "utf-16"
    try:
        raw.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        return "not-valid-utf8"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="/app/output/evidence")
    ap.add_argument("--input", nargs="+", default=["/input/case.json", "/input/task.md"])
    args = ap.parse_args()
    rawdir = os.path.join(args.out, "raw")
    os.makedirs(rawdir, exist_ok=True)
    manifest = {
        "schema_version": "1.0",
        "created_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "files": [],
    }
    ok = True
    for src in args.input:
        if not os.path.isfile(src):
            manifest["files"].append({"source": src, "exists": False})
            ok = False
            continue
        raw = open(src, "rb").read()
        dest = os.path.join(rawdir, os.path.basename(src))
        if os.path.abspath(dest) != os.path.abspath(src):
            shutil.copyfile(src, dest)
        manifest["files"].append({
            "source": src,
            "snapshot": dest,
            "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "encoding_sniff": sniff_encoding(raw),
            "exists": True,
            "readonly_source_untouched": True,
        })
    mpath = os.path.join(args.out, "input_manifest.json")
    with open(mpath, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(json.dumps({"manifest": mpath, "n_files": len(manifest["files"]), "all_present": ok},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
