import unittest
from unittest.mock import patch

from .__main__ import main
from .planner import plan, transition
from .release import Release


class UpdateSelection(unittest.TestCase):
    def parse(self, command, updates, *extra, branches=None):
        argv = ["nexus", "--key-file", "unused", command, "--mod", "Example", *extra]
        if command == "publish":
            argv.extend(["--version", "11"])
        with patch("sys.argv", argv), patch("sys.stderr"), patch(
                "tools.nexus.__main__.targets_path") as path, patch(
                "tools.nexus.__main__.run") as run:
            branches = updates if branches is None else branches
            files = ", ".join(f'{u} = "file{u}"' for u in branches)
            path.return_value.read_text.return_value = (
                f"supported_updates = {updates}\n[mods.Example]\nfiles = {{ {files} }}")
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

    def test_default_uses_mod_branch_not_global_primary(self):
        for command in ("plan", "publish"):
            self.assertEqual(self.parse(command, [7, 8], branches=[7]), 7)
            self.assertEqual(self.parse(command, [7, 8], branches=[8]), 8)
            with self.assertRaises(SystemExit):
                self.parse(command, [8], branches=[7, 8])
            with self.assertRaises(SystemExit):
                self.parse(command, [8], branches=[7])
            self.assertEqual(self.parse(command, [8], "--update", "8", branches=[7]), 8)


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

    def test_cutover_can_update_an_existing_alternative(self):
        target = dict(self.target, supported_updates=[8])
        result = plan(self.release, target, (10, self.chains, []), None, 8, 8)
        self.assertEqual(result["file_id"], "b")
        self.assertTrue(result["primary_mod_manager_download"])
        self.assertEqual(result["retire_updates"], [7])
        self.chains["b"] = [version(11, "b")]
        with self.assertRaisesRegex(ValueError, "Expected primary"):
            plan(self.release, target, (11, self.chains, []), None, 8, 8)

    def test_promoting_older_release_preserves_page_number(self):
        self.chains["a"] = [version(11, "a", True)]
        result = transition(self.target, (11, self.chains, []), 7, 8)
        self.assertEqual(result["preserve_page_version"], 11)
        self.assertIn("Promote Update 8 V10", result["steps"][0])
        self.assertIn("Archive Update 7 V11", result["steps"][1])
        self.chains["a"][0].update(category="archived", is_primary=False)
        del self.target["files"]["7"]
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
        del self.target["files"]["7"]
        self.chains["a"][0]["is_primary"] = False
        self.chains["b"][0]["is_primary"] = True
        result = transition(self.target, (10, self.chains, []), 8, 8)
        self.assertEqual(len(result["steps"]), 1)
        self.assertIn("Archive unbound file a", result["steps"][0])
        self.chains["a"][0]["category"] = "archived"
        self.assertEqual(transition(self.target, (10, self.chains, []), 8, 8)["steps"], [])

    def test_new_chain_cannot_claim_an_unbound_alternative(self):
        del self.target["files"]["8"]
        with self.assertRaisesRegex(ValueError, "unbound active file"):
            self.preview(10, 8)

    def test_old_primary_without_bindings_is_not_current(self):
        self.target["files"] = {}
        self.chains = {"a": [version(11, "a", True)]}
        changes = [dict(version="11", entries=self.release.notes)]
        result = self.preview(11, changes=changes)
        self.assertEqual(result["action"], "review-files")
        self.assertIsNone(result["primary_update"])
        self.assertEqual(result["unexpected_files"], {"a": "11"})

    def test_archived_chain_is_not_an_expected_active_file(self):
        self.chains["b"][0]["category"] = "archived"
        with self.assertRaisesRegex(ValueError, "not live"):
            self.preview(10, 7)
