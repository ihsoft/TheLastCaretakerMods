"""Exercise the unpublished-page boundary with the ordinary upload transport."""

import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from ..draft import DraftNexus, prepare_draft
from ..release import REPO, Release
from ..targets import publication_path, targets_path
from .test_publish import Server


class DraftServer(Server):
    def __init__(self):
        super().__init__()
        self.page = "1.0"
        self.chains = {}
        self.status = "not_published"
        self.role = "owner"

    def read(self, path):
        if path == "team-mods":
            mod = dict(id="1", game_scoped_id="42", game=dict(id="8289"), status=self.status)
            return dict(data=dict(mods=[dict(mod=mod, affiliation=self.role)]),
                        meta=dict(page=1, total_count=1))
        result = super().read(path)
        if path == "mods/1":
            result["data"].update(status=self.status, game_id="8289", main_file_version=None,
                                  gallery_images=[], primary_image=None)
        return result

    def post(self, path, body):
        if path == "/v2/graphql":
            return dict(data=dict(mod=dict(uid="1", gameId=8289, modId=body["variables"]["page"],
                                           status=self.status, summary=self.summary)))
        if path == "mod-files":
            self.body = body
            self.page = int(body["version"])
            self.chains["b"] = [dict(id="101", file=dict(id="b"), version="1", category="main",
                                     security_scan_status="cleared", supports_mod_managers=True,
                                     is_primary=body["primary_mod_manager_download"],
                                     size_in_bytes=len(self.content), name=body["name"],
                                     description=body["description"],
                                     manifest_url="https://mod-file-manifests.nexusmods.com/manifest")]
            return dict(data=dict(id="101"))
        return super().post(path, body)


class DraftTests(unittest.TestCase):
    def setUp(self):
        folder = REPO / "Tmp" / "Nexus"
        folder.mkdir(parents=True, exist_ok=True)
        tmp = tempfile.TemporaryDirectory(prefix="test-draft-", dir=folder)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        config = targets_path(self.root)
        config.parent.mkdir(parents=True)
        config.write_text("supported_updates = [8]")
        self.binding = publication_path(self.root, "Example")
        self.binding.parent.mkdir(parents=True)
        self.binding.with_name("summary.txt").write_text("New summary")
        self.binding.with_name("description.bbcode").write_text("New description")
        path = self.root / "Example-V1.zip"
        path.write_bytes(b"abc")
        release = Release("Example", 1, 3, hashlib.sha256(b"abc").hexdigest(), ["First."], path)
        self.enterContext(patch("tools.nexus.draft.retained", return_value=release))
        self.api = DraftNexus("test")
        self.api.http = self.server = DraftServer()

    def draft(self, apply=False):
        return prepare_draft(self.api, "Example", page=42, update=8, version=1,
                             apply=apply, root=self.root)

    def test_preview_never_authorizes_a_different_target_or_edit(self):
        self.assertEqual(self.draft()["release"]["action"], "new-file")
        self.server.role = "contributor"
        with self.assertRaisesRegex(ValueError, "owned"):
            self.draft(True)
        self.server.role = "owner"
        self.server.status = "published"
        with self.assertRaisesRegex(ValueError, "unpublished"):
            self.draft(True)
        self.server.status = "not_published"
        self.server.summary = "Manual change"
        with self.assertRaisesRegex(ValueError, "stale"):
            self.draft(True)
        self.server.changes = [dict(version="1", entries=["Manual"])]
        with self.assertRaisesRegex(ValueError, "empty draft"):
            self.draft()
        self.assertEqual(set(self.server.writes), {"/v2/graphql"})

    def test_lost_first_file_response_resumes_without_publishing_or_duplicating(self):
        self.draft()
        self.server.lose = "mod-files"
        with self.assertRaises(TimeoutError):
            self.draft(True)
        self.assertEqual(self.draft()["release"]["action"], "add-changelog")
        self.assertEqual(self.draft(True)["action"], "draft-ready")
        self.assertEqual(self.draft(True)["action"], "draft-ready")
        for path in ("mod-files", "mods/1", "mods/1/changelogs"):
            self.assertEqual(self.server.writes.count(path), 1)
        self.assertFalse(self.binding.exists())
        self.assertEqual(self.server.summary, "New summary")
        self.assertEqual(self.server.body["mod_id"], "1")
        self.assertEqual(self.server.body["version"], "1")

    def test_does_not_adopt_an_unrelated_file(self):
        self.draft()
        self.server.content = b"abc"
        self.server.post("mod-files", dict(version="1", primary_mod_manager_download=True,
                                           description="For Update 8", name="Example V1"))
        with self.assertRaisesRegex(ValueError, "empty draft"):
            self.draft(True)
        self.assertNotIn("mods/1", self.server.writes)
