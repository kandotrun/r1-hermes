#!/usr/bin/env bash
# Resolve using the active Python 3.10 environment, then audit exact versions
# with an isolated, supported pip-audit interpreter.
set -euo pipefail
audit_python=${1:?Pass the Python executable of the audit environment}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

python -m pip install --dry-run --ignore-installed --report "$tmp/project.json" .
python - "$tmp/project.json" >"$tmp/runtime.txt" <<'PYTHON'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as report:
    for item in json.load(report)["install"]:
        package = item["metadata"]
        if package["name"] != "r1-hermes":
            print(f'{package["name"]}=={package["version"]}')
PYTHON
python -m pip list --format=freeze --exclude-editable >"$tmp/installed.txt"
for requirements in "$tmp/runtime.txt" "$tmp/installed.txt"; do
    test -s "$requirements"
    "$audit_python" -m pip_audit -r "$requirements" --strict --no-deps --disable-pip --progress-spinner off
done
"$audit_python" -m pip_audit --local --progress-spinner off
