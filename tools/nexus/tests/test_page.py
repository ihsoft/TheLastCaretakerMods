"""Exercise page drafts and PATCH with an in-memory Nexus transport."""

import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from ..__main__ import main
from ..api import Nexus
from ..page import edit_page
from ..targets import REPO


class PageTests(unittest.TestCase):
    def setUp(self):
        folder = REPO / "Tmp" / "Nexus"
        folder.mkdir(parents=True, exist_ok=True)
        temp = tempfile.TemporaryDirectory(dir=folder, prefix="test-page-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.draft = self.root / "draft"
        self.api = Nexus("test")
        self.api.http = self
        self.description = "[b]Heat &amp; charge[/b]\n<br />Voyage&#92;Content °C"
        self.summary = "Old summary"
        self.summary_page = dict(uid=1, mod_id=42, status="published")
        self.tags = [{"id": "12", "name": "Gameplay"}]
        self.writes = []
        self.lose = self.corrupt = self.delay_summary = False
        self.export()

    def open(self, request, timeout):
        self.assertEqual(request.get_header("Apikey"), "test")
        method = request.get_method()
        if request.full_url == "https://api.nexusmods.com/v1/games/thelastcaretaker/mods/42.json":
            self.assertEqual(method, "GET")
            summary = self.summary
            if self.writes and self.delay_summary:
                summary = "Old summary"
                self.delay_summary = False
            return io.BytesIO(json.dumps(dict(self.summary_page, summary=summary)).encode())
        self.assertEqual(request.full_url, "https://api.nexusmods.com/v3/mods/1")
        if method == "PATCH":
            fields = json.loads(request.data)
            self.writes.append(fields)
            if "description" in fields:
                self.description = fields["description"].replace("&", "&amp;").replace(
                    "\\", "&#92;").replace("\n", "\n<br />")
            if "summary" in fields:
                self.summary = "Incorrect" if self.corrupt else fields["summary"]
            if self.lose:
                raise TimeoutError("Lost PATCH response")
            response = io.BytesIO()
            response.status = 204
            return response
        self.assertEqual(method, "GET")
        result = dict(id="1", game_scoped_id="42", name="Example", version="3",
                      description=self.description, tags=self.tags,
                      category={"name": "Utilities"}, status="published")
        return io.BytesIO(json.dumps(dict(data=result)).encode())

    def export(self):
        return edit_page(self.api, "1", "Example", 42, export=self.draft, root=self.root)

    def edit(self, apply=False):
        return edit_page(self.api, "1", "Example", 42, draft=self.draft, apply=apply, root=self.root)

    def test_show_export_and_noop(self):
        shown = edit_page(self.api, "1", "Example", 42)
        self.assertEqual(shown["tags"], self.tags)
        self.assertEqual(shown["summary"], self.summary)
        self.assertEqual(shown["description"], "[b]Heat & charge[/b]\nVoyage\\Content °C")
        with self.assertRaises(FileExistsError):
            self.export()
        self.assertEqual(self.edit(True)["action"], "unchanged")
        self.assertFalse(self.writes)

    def test_local_preview_rejects_stale_edits_and_sends_only_differences(self):
        folder = self.root / "mods" / "Example" / "Nexus"
        folder.mkdir(parents=True)
        (folder / "description.bbcode").write_bytes((self.draft / "description.bbcode").read_bytes())
        summary = folder / "summary.txt"

        def local(apply=False):
            return edit_page(self.api, "1", "Example", 42, local=True, apply=apply, root=self.root)

        summary.write_text("New", encoding="utf-8")
        self.assertEqual(list(local()["diff"]), ["summary"])
        summary.write_text("Revised", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Review page --local"):
            local(True)
        local()
        self.summary = "Other"
        with self.assertRaisesRegex(ValueError, "Review page --local"):
            local(True)
        self.assertFalse(self.writes)
        local()
        self.assertEqual(local(True)["action"], "updated")
        self.assertEqual(local()["action"], "unchanged")
        self.assertEqual(self.writes, [{"summary": "Revised"}])

    def test_only_changed_field_and_keep_independent_remote_edit(self):
        self.description = "Edited elsewhere"
        (self.draft / "summary.txt").write_text(" Short \n text  ", encoding="utf-8")
        preview = self.edit()
        self.assertEqual(list(preview["diff"]), ["summary"])
        self.assertFalse(self.writes)
        self.assertEqual(self.edit(True)["action"], "updated")
        self.assertEqual(self.writes, [{"summary": "Short text"}])
        self.assertEqual(self.description, "Edited elsewhere")
        self.assertEqual(self.edit(True)["action"], "unchanged")
        self.assertEqual(len(self.writes), 1)

    def test_refuse_summary_from_another_or_unpublished_page(self):
        (self.draft / "summary.txt").write_text("New", encoding="utf-8")
        for wrong in (dict(uid=2), dict(mod_id=43), dict(status="hidden")):
            with self.subTest(wrong=wrong), patch.dict(self.summary_page, wrong):
                with self.assertRaisesRegex(ValueError, "mismatched Nexus summary"):
                    self.edit(True)
        self.assertFalse(self.writes)

    def test_delayed_summary_retries_read_without_repeating_patch(self):
        (self.draft / "summary.txt").write_text("New", encoding="utf-8")
        self.delay_summary = True
        with patch("tools.nexus.page.time.sleep"):
            self.assertEqual(self.edit(True)["action"], "updated")
        self.assertEqual(self.writes, [{"summary": "New"}])

    def test_change_both_without_footer_and_reconcile_lost_reply(self):
        text = "[b]Heat & charge[/b]\nVoyage\\Content °C\nNew text"
        (self.draft / "description.bbcode").write_text(text, encoding="utf-8-sig")
        (self.draft / "summary.txt").write_text("New", encoding="utf-8")
        self.lose = True
        self.assertEqual(self.edit(True)["action"], "updated")
        self.assertEqual(self.writes, [dict(description=text, summary="New")])
        self.assertEqual(self.edit(True)["action"], "unchanged")

    def test_refuse_conflict_and_invalid_input(self):
        for value in (" ", "x" * 351):
            (self.draft / "summary.txt").write_text(value, encoding="utf-8")
            with self.assertRaises(ValueError):
                self.edit(True)
        (self.draft / "summary.txt").write_text("New", encoding="utf-8")
        self.summary = "Another edit"
        with self.assertRaisesRegex(ValueError, "changed since export"):
            self.edit(True)
        with self.assertRaisesRegex(ValueError, "Only summary"):
            self.api.update_page("1", {"tags": []})
        self.assertFalse(self.writes)

    def test_reject_wrong_page_and_unconfirmed_patch(self):
        original = self.draft / "original.json"
        saved = original.read_bytes()
        original.write_text('{"id":"2","page":43}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "different Nexus page"):
            self.edit(True)
        self.assertFalse(self.writes)
        original.write_bytes(saved)
        (self.draft / "summary.txt").write_text("New", encoding="utf-8")
        self.corrupt = True
        with self.assertRaisesRegex(ValueError, "not confirmed"):
            self.edit(True)
        self.assertEqual(len(self.writes), 1)

    def test_apply_needs_mod_and_draft(self):
        argv = ["nexus", "--key-file", "unused", "page", "--apply"]
        with patch("sys.argv", argv), patch("sys.stderr"), patch("tools.nexus.__main__.run") as run:
            with self.assertRaises(SystemExit):
                main()
            argv.extend(["--mod", "Railgun"])
            with self.assertRaises(SystemExit):
                main()
            run.assert_not_called()
            argv.extend(["--from", str(self.draft)])
            main()
            self.assertTrue(run.call_args.args[0].apply)
