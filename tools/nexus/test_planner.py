import unittest
from unittest.mock import patch

from .__main__ import main
from .planner import plan, transition
from .release import Release


class UpdateSelection(unittest.TestCase):
    def parse(self, command, updates, *extra):
        argv = ["nexus", "--key-file", "unused", command, "--mod", "Example", *extra]
        if command == "publish":
            argv.extend(["--version", "11"])
        with patch("sys.argv", argv), patch("sys.stderr"), patch(
                "tools.nexus.__main__.targets_path") as path, patch(
                "tools.nexus.__main__.run") as run:
            path.return_value.read_text.return_value = f"supported_updates = {updates}\n[mods.Example]"
            main()
            return run.call_args.args[0].update

    def test_single_update_defaults_and_inactive_is_rejected(self):
        for command in ("plan", "publish"):
            self.assertEqual(self.parse(command, [8]), 8)
            with self.assertRaises(SystemExit):
                self.parse(command, [8], "--update", "7")

    def test_multiple_updates_require_an_explicit_choice(self):
        for command in ("plan", "publish"):
            with self.assertRaises(SystemExit):
                self.parse(command, [8, 9])
            self.assertEqual(self.parse(command, [8, 9], "--update", "9"), 9)


def version(n, fid, primary=False):
    return dict(id=str(100 + n), file=dict(id=fid), version=str(n), category="main",
                security_scan_status="cleared", supports_mod_managers=True,
                is_primary=primary, size_in_bytes=42)


class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.target = dict(files={"7": "a", "8": "b"})
        self.chains = {"a": [version(9, "a", True)], "b": [version(10, "b")]}
        self.release = Release("Example", 11, 42, "abcdef", ["Fix one.", "Fix two."])

    def preview(self, page, update=None, changes=None, digest="ABCDEF"):
        def archive(v):
            return dict(size=42, hashes={"SHA256": digest})
        return plan(self.release, self.target, (page, self.chains, changes or []),
                    archive, 7, update)

    def test_parallel_patch_updates_page_but_preserves_primary(self):
        for update, fid in [(7, "a"), (8, "b")]:
            result = self.preview(10, update)
            self.assertEqual(result["file_id"], fid)
            self.assertEqual(result["primary_mod_manager_download"], update == 7)
            self.assertTrue(result["update_mod_version"])
            self.assertTrue(result["archive_existing_file"])

    def test_first_alternative_never_archives_primary(self):
        del self.target["files"]["8"], self.chains["b"]
        self.chains["a"] = [version(10, "a", True)]
        result = self.preview(10, 8)
        self.assertEqual(result["action"], "new-file")
        self.assertFalse(result["primary_mod_manager_download"])
        self.assertNotIn("archive_existing_file", result)

    def test_promoting_older_release_preserves_page_number(self):
        self.chains["a"] = [version(11, "a", True)]
        result = transition(self.target, (11, self.chains, []), 7, 8)
        self.assertEqual(result["preserve_page_version"], 11)
        self.assertIn("Promote Update 8 V10", result["steps"][0])
        self.assertIn("Archive Update 7 V11", result["steps"][1])
        self.chains["a"][0].update(category="archived", is_primary=False)
        self.chains["b"][0]["is_primary"] = True
        changes = [dict(version="11", entries=self.release.notes)]
        status = plan(self.release, self.target, (11, self.chains, changes),
                      lambda v: dict(size=42, hashes={"SHA256": "abcdef"}), 8)
        self.assertEqual(status["action"], "verified")
        self.assertEqual(status["active"], {"8": "10"})
        self.assertEqual(status["category"], "archived")

    def test_resume_after_file_creation(self):
        self.chains["b"] = [version(11, "b")]
        self.assertEqual(self.preview(11)["action"], "add-changelog")
        changes = [dict(version="11", entries=["- Fix\n  one.", "- Fix two."])]
        self.assertEqual(self.preview(11, changes=changes)["action"], "verified")
        changes[0]["entries"] = ["Fix one.", "Fix two."]
        self.assertEqual(self.preview(11, changes=changes)["action"], "verified")
        with self.assertRaisesRegex(ValueError, "Different ZIP"):
            self.preview(11, digest="different")
        with self.assertRaisesRegex(ValueError, "outside"):
            self.preview(11, 7)
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            self.preview(11, changes=changes * 2)

    def test_archived_duplicate_blocks_retry(self):
        self.chains["b"] = [version(11, "b"), dict(version(11, "b"), category="archived")]
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            self.preview(11)

    def test_missing_primary_is_not_a_default(self):
        self.chains["a"][0]["is_primary"] = False
        with self.assertRaisesRegex(ValueError, "primary"):
            self.preview(10, 8)

    def test_retirement_after_policy_change_never_archives_successor(self):
        self.chains["a"][0]["is_primary"] = False
        self.chains["b"][0]["is_primary"] = True
        result = transition(self.target, (10, self.chains, []), 8, 8)
        self.assertEqual(len(result["steps"]), 1)
        self.assertIn("Archive Update 7", result["steps"][0])
        self.chains["a"][0]["category"] = "archived"
        self.assertEqual(transition(self.target, (10, self.chains, []), 8, 8)["steps"], [])
