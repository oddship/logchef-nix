#!/usr/bin/env python3
"""Check whether the versioned update PR is awaiting a maintainer decision."""

import argparse
import json
import re
import subprocess


def update_held(version, repository):
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("expected a stable server version")
    result = subprocess.run(
        ["gh", "pr", "list", "--repo", repository,
         "--head", f"automation/logchef-{version}", "--state", "open",
         "--json", "isDraft"],
        check=True, capture_output=True, text=True,
    )
    return any(pr["isDraft"] for pr in json.loads(result.stdout))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version")
    parser.add_argument("repository")
    args = parser.parse_args()
    print("true" if update_held(args.version, args.repository) else "false")
