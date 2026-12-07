import importlib.util
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch


spec = importlib.util.spec_from_file_location(
    "update_held", Path(__file__).resolve().parents[1] / "scripts/update-held.py"
)
held = importlib.util.module_from_spec(spec)
spec.loader.exec_module(held)


class DraftUpdateTests(unittest.TestCase):
    def lookup(self, prs):
        result = subprocess.CompletedProcess([], 0, json.dumps(prs))
        with patch.object(held.subprocess, "run", return_value=result) as query:
            actual = held.update_held("2.8.3", "oddship/logchef-nix")
        return actual, query.call_args

    def test_draft_holds_update(self):
        actual, _ = self.lookup([{"isDraft": True}])
        self.assertTrue(actual)

    def test_ready_pr_allows_refresh(self):
        actual, _ = self.lookup([{"isDraft": False}])
        self.assertFalse(actual)

    def test_missing_pr_allows_new_update(self):
        actual, _ = self.lookup([])
        self.assertFalse(actual)

    def test_any_matching_draft_holds_update(self):
        actual, _ = self.lookup([{"isDraft": False}, {"isDraft": True}])
        self.assertTrue(actual)

    def test_query_is_scoped_to_repository_version_and_open_state(self):
        _, call = self.lookup([])
        self.assertEqual(call.args[0], [
            "gh", "pr", "list", "--repo", "oddship/logchef-nix",
            "--head", "automation/logchef-2.8.3", "--state", "open",
            "--json", "isDraft",
        ])
        self.assertTrue(call.kwargs["check"])

    def test_failed_lookup_does_not_authorize_refresh(self):
        with patch.object(held.subprocess, "run", side_effect=
                          subprocess.CalledProcessError(1, ["gh"])):
            with self.assertRaises(subprocess.CalledProcessError):
                held.update_held("2.8.3", "oddship/logchef-nix")

    def test_invalid_server_version_does_not_query_github(self):
        with patch.object(held.subprocess, "run") as query:
            with self.assertRaises(ValueError):
                held.update_held("cli-v2.8.3", "oddship/logchef-nix")
            query.assert_not_called()
