#!/usr/bin/env python3
"""Pin the two upstream server release assets, without building Logchef."""

import argparse
import json
import os
from pathlib import Path
import re
import urllib.request

API = "https://api.github.com/repos/mr-karan/logchef/releases"
ARCHES = ("amd64", "arm64")
VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")


def fetch(url):
    headers = {"User-Agent": "logchef-nix-updater", "Accept": "application/vnd.github+json"}
    if token := os.environ.get("GH_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def stable(release):
    return (not release["draft"] and not release["prerelease"]
            and re.fullmatch(r"v" + VERSION.pattern, release["tag_name"]))


def latest_server_release():
    releases = []
    page = 1
    while True:
        batch = fetch(f"{API}?per_page=100&page={page}")
        releases.extend(item for item in batch if stable(item))
        if len(batch) < 100:
            break
        page += 1
    if not releases:
        raise ValueError("No stable Logchef server release found")
    return max(releases, key=lambda item: item["published_at"])["tag_name"][1:]


def release_pin(version):
    if not VERSION.fullmatch(version):
        raise ValueError(f"Invalid stable server version: {version}")
    release = fetch(f"{API}/tags/v{version}")
    if not stable(release) or release["tag_name"] != f"v{version}":
        raise ValueError("Requested release is not a matching stable server release")

    hashes = {}
    for arch in ARCHES:
        name = f"logchef_{version}_linux_{arch}.tar.gz"
        matches = [asset for asset in release["assets"] if asset["name"] == name]
        if len(matches) != 1:
            raise ValueError(f"Expected exactly one asset: {name}")
        asset = matches[0]
        url = f"https://github.com/mr-karan/logchef/releases/download/v{version}/{name}"
        digest = asset.get("digest") or ""
        if (asset.get("state") != "uploaded" or asset.get("browser_download_url") != url
                or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest)):
            raise ValueError(f"Missing or invalid release asset metadata: {name}")
        hashes[arch] = digest.removeprefix("sha256:")
    return {"version": version, "hashes": hashes}


def update(repo, version):
    pin = release_pin(version)
    pin_path = repo / "release.json"
    current = json.loads(pin_path.read_text())
    if current["version"] == version and current != pin:
        raise ValueError("Existing release asset digests changed; require manual review")

    # Prepare all edits after both digests have passed validation.
    edits = {pin_path: json.dumps(pin, indent=2) + "\n"}
    for path in [repo / "README.md", *sorted((repo / "docs").rglob("*.md"))]:
        body = path.read_text()
        body = re.sub(r"(The flake pins Logchef \*\*v)" + VERSION.pattern + r"(\*\*)",
                      lambda m: m[1] + version + m[2], body)
        body = re.sub(r"(The package installs the upstream Logchef v)" + VERSION.pattern,
                      lambda m: m[1] + version, body)
        body = re.sub(r"(mr-karan/logchef/blob/v)" + VERSION.pattern + r"(/config\.toml)",
                      lambda m: m[1] + version + m[2], body)
        if body != path.read_text():
            edits[path] = body

    for path, body in edits.items():
        path.write_text(body)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", nargs="?")
    parser.add_argument("--latest", action="store_true")
    args = parser.parse_args()
    if args.latest and args.version is not None:
        parser.error("--latest cannot be combined with a version")
    if args.version is not None and not VERSION.fullmatch(args.version):
        parser.error("version must be a stable server version (X.Y.Z)")
    try:
        version = args.version or latest_server_release()
        if args.latest:
            print(version)
        else:
            update(Path(__file__).resolve().parents[1], version)
    except (ValueError, OSError, KeyError, TypeError) as error:
        parser.exit(1, f"Release update failed: {error}\n")


if __name__ == "__main__":
    main()
