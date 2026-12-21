import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("update_release", ROOT / "scripts/update-release.py")
updater = importlib.util.module_from_spec(spec)
spec.loader.exec_module(updater)


def release(version="2.9.0", **overrides):
    return {
        "tag_name": f"v{version}", "published_at": "2026-12-17",
        "draft": False, "prerelease": False,
        "assets": [
            {"name": f"logchef_{version}_linux_{arch}.tar.gz", "state": "uploaded",
             "digest": "sha256:" + digit * 64,
             "browser_download_url": f"https://github.com/mr-karan/logchef/releases/download/v{version}/logchef_{version}_linux_{arch}.tar.gz"}
            for arch, digit in [("amd64", "a"), ("arm64", "b")]
        ],
        **overrides,
    }


class ReleaseTests(unittest.TestCase):
    def test_latest_excludes_cli_drafts_and_prereleases(self):
        batch = [release(), release(tag_name="cli-v9.0.0", published_at="2026-12-19"),
                 release("3.0.0", draft=True), release("4.0.0", prerelease=True)]
        with patch.object(updater, "fetch", return_value=batch):
            self.assertEqual(updater.latest_server_release(), "2.9.0")

    def test_latest_paginates(self):
        batch = [release("2.8.2")] * 100
        with patch.object(updater, "fetch", side_effect=[batch, [release(published_at="2026-12-19")]]) as fetch:
            self.assertEqual(updater.latest_server_release(), "2.9.0")
            self.assertEqual(fetch.call_count, 2)

    def test_both_architectures_are_pinned(self):
        with patch.object(updater, "fetch", return_value=release()):
            self.assertEqual(updater.release_pin("2.9.0"), {
                "version": "2.9.0", "hashes": {"amd64": "a" * 64, "arm64": "b" * 64}
            })

    def test_unstable_or_mismatched_release_is_rejected(self):
        for candidate in [release(draft=True), release(prerelease=True), release("2.8.2")]:
            with self.subTest(candidate=candidate), patch.object(updater, "fetch", return_value=candidate):
                with self.assertRaises(ValueError):
                    updater.release_pin("2.9.0")

    def test_missing_duplicate_or_invalid_assets_are_rejected(self):
        for mutation in ["missing", "duplicate", "digest", "url", "state"]:
            candidate = release()
            assets = candidate["assets"]
            if mutation == "missing":
                assets.pop()
            elif mutation == "duplicate":
                assets.append(assets[0])
            elif mutation == "digest":
                assets[1]["digest"] = None
            elif mutation == "url":
                assets[1]["browser_download_url"] = "https://example.com/other"
            else:
                assets[1]["state"] = "new"
            with self.subTest(mutation=mutation), patch.object(updater, "fetch", return_value=candidate):
                with self.assertRaises(ValueError):
                    updater.release_pin("2.9.0")

    def test_invalid_version_has_no_network_request(self):
        with patch.object(updater, "fetch") as fetch:
            with self.assertRaises(ValueError):
                updater.release_pin("cli-v0.6.0")
            fetch.assert_not_called()


class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repo = Path(self.temp.name)
        for name in ["release.json", "README.md", "update.sh"]:
            shutil.copyfile(ROOT / name, self.repo / name)
        for name in ["docs", "scripts", "tests"]:
            shutil.copytree(ROOT / name, self.repo / name, ignore=shutil.ignore_patterns("__pycache__"))

    def snapshot(self):
        return {p: p.read_bytes() for p in self.repo.rglob("*") if p.is_file()}

    def test_docs_sync_and_historical_notes_preserved(self):
        history = self.repo / "docs/02-operations/04-backup-and-upgrade.md"
        before = history.read_bytes()
        with patch.object(updater, "fetch", return_value=release()):
            updater.update(self.repo, "2.9.0")
        self.assertEqual(json.loads((self.repo / "release.json").read_text())["version"], "2.9.0")
        self.assertEqual(history.read_bytes(), before)
        subprocess.run(["bash", "tests/check-version-docs.sh"], cwd=self.repo, check=True)

    def test_missing_asset_never_mutates_files(self):
        candidate = release()
        candidate["assets"].pop()
        before = self.snapshot()
        with patch.object(updater, "fetch", return_value=candidate), self.assertRaises(ValueError):
            updater.update(self.repo, "2.9.0")
        self.assertEqual(self.snapshot(), before)

    def test_changed_existing_digest_never_mutates_files(self):
        version = json.loads((self.repo / "release.json").read_text())["version"]
        before = self.snapshot()
        with patch.object(updater, "fetch", return_value=release(version)), self.assertRaisesRegex(ValueError, "digests changed"):
            updater.update(self.repo, version)
        self.assertEqual(self.snapshot(), before)

    def test_shell_entrypoint_rejects_invalid_version(self):
        before = self.snapshot()
        result = subprocess.run(["bash", "update.sh", "cli-v0.6.0"], cwd=self.repo, capture_output=True)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.snapshot(), before)


if __name__ == "__main__":
    unittest.main()
