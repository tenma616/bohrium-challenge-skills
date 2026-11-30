#!/usr/bin/env bash
# smallest useful call; run from the directory that holds scripts/
set -euo pipefail
python3 scripts/cli.py all --input "${1:-/input}" --work "${2:-/app/work}" --out "${3:-/app/output}"
