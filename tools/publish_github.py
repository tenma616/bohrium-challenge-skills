"""Publish the staged skill folders to a public GitHub repo through the REST API.

Usage:
    set GH_TOKEN=<token with contents:write and administration:write>
    python tools/publish_github.py --owner <login> --repo bohrium-challenge-skills --dir D:\\DSH-work\\playground\\gh-repo

Why REST and not git: this host cannot reach github.com:443 (only api.github.com answers).
Every path is created with one PUT /contents call; existing files are updated by sending the
current blob sha, so the script is idempotent and can be re-run after a partial failure.
"""
import argparse
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request

API = "https://api.github.com"


def call(method, path, token, payload=None, retries=6):
    url = API + path
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    for attempt in range(retries):
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Authorization", "Bearer " + token)
        req.add_header("Accept", "application/vnd.github+json")
        req.add_header("X-GitHub-Api-Version", "2022-11-28")
        req.add_header("User-Agent", "dsh-publish")
        if data:
            req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                body = resp.read().decode("utf-8")
                return resp.status, (json.loads(body) if body.strip() else {})
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")
            if exc.code in (409, 422, 500, 502, 503) and attempt + 1 < retries:
                time.sleep(2 * (attempt + 1))
                continue
            return exc.code, {"error": body[:500]}
        except Exception as exc:  # network hiccup
            if attempt + 1 < retries:
                time.sleep(2 * (attempt + 1))
                continue
            return 0, {"error": str(exc)}
    return 0, {"error": "retries exhausted"}


def ensure_repo(owner, repo, token, private=False):
    status, body = call("GET", "/repos/%s/%s" % (owner, repo), token)
    if status == 200:
        return "exists"
    status, body = call("POST", "/user/repos", token, {
        "name": repo,
        "description": ("Agent skills submitted to the Bohrium (Playground) campus challenge: "
                        "paper reading, literature translation, structured notes, nanopublications, "
                        "knowledge graphs, references, intro/related work, methods sections, LaTeX builds."),
        "private": private,
        "has_issues": False,
        "has_wiki": False,
        "auto_init": False,
    })
    if status in (200, 201):
        return "created"
    return "failed %s %s" % (status, body)


def iter_files(root):
    for base, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in {".git", "__pycache__", ".venv"})
        for name in sorted(names):
            full = os.path.join(base, name)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            yield rel, full


def remote_sha(owner, repo, path, token):
    status, body = call("GET", "/repos/%s/%s/contents/%s" % (owner, repo, path), token)
    if status == 200:
        return body.get("sha")
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--owner", required=True)
    ap.add_argument("--repo", default="bohrium-challenge-skills")
    ap.add_argument("--dir", default=r"D:\DSH-work\playground\gh-repo")
    ap.add_argument("--private", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        print("GH_TOKEN is not set", file=sys.stderr)
        return 2

    print("repo: %s" % ensure_repo(args.owner, args.repo, token, args.private))
    files = list(iter_files(args.dir))
    if args.limit:
        files = files[: args.limit]
    print("files to publish: %d" % len(files))
    ok = failed = 0
    for rel, full in files:
        with open(full, "rb") as fh:
            raw = fh.read()
        payload = {"message": "add %s" % rel, "content": base64.b64encode(raw).decode("ascii")}
        sha = remote_sha(args.owner, args.repo, rel, token)
        if sha:
            payload["sha"] = sha
            payload["message"] = "update %s" % rel
        status, body = call("PUT", "/repos/%s/%s/contents/%s" % (args.owner, args.repo, rel), token, payload)
        if status in (200, 201):
            ok += 1
            if ok % 25 == 0:
                print("  %d/%d done" % (ok, len(files)))
        else:
            failed += 1
            print("  FAILED %s: %s %s" % (rel, status, body.get("error", body)), file=sys.stderr)
            if status in (401, 403):
                print("token rejected — stopping", file=sys.stderr)
                return 3
    print("published ok=%d failed=%d" % (ok, failed))
    print("repo url: https://github.com/%s/%s" % (args.owner, args.repo))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
