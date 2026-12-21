#!/usr/bin/env nix-shell
#!nix-shell -i bash -p python3

set -euo pipefail
cd "$(dirname "$0")"
python3 scripts/update-release.py "$@"
bash tests/check-version-docs.sh
