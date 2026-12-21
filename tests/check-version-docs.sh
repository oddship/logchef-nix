#!/usr/bin/env bash

set -euo pipefail

version="$(python3 -c 'import json; print(json.load(open("release.json"))["version"])')"
if [[ ! "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  echo "could not read a stable Logchef version from release.json" >&2
  exit 1
fi

if ! grep -Fq "The flake pins Logchef **v${version}**" README.md; then
  echo "README.md does not identify Logchef v${version} as the pinned release" >&2
  exit 1
fi

if ! grep -Fq "The package installs the upstream Logchef v${version}." docs/01-getting-started/01-install.md; then
  echo "installation docs do not identify Logchef v${version} as the packaged release" >&2
  exit 1
fi

# Configuration references describe the packaged version. Historical changelog
# links intentionally describe earlier releases and must not be rewritten.
stale_release_links="$({
  grep -RhoE 'mr-karan/logchef/blob/v[0-9]+\.[0-9]+\.[0-9]+/config\.toml' README.md docs \
    || true
} | grep -Fv "mr-karan/logchef/blob/v${version}/" || true)"
if [[ -n "$stale_release_links" ]]; then
  echo "documentation links to a Logchef release other than v${version}:" >&2
  echo "$stale_release_links" >&2
  exit 1
fi
