"""Exercise the real request builder against an in-memory Nexus transport."""

import base64
import hashlib
import io
import json
from pathlib import Path
import tempfile
import tomllib
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from ..api import Nexus
from ..dependencies import requirements
from ..publish import preview_publication, publish
from ..release import Release, REPO
from ..targets import bind_file, load_config, publication_path, targets_path
from .test_planner import version
from ..verify import verify


class Server:
    def __init__(self):
        self.page = 9
        self.chains = {"a": [version(9, "a", True)]}
        self.changes = []
        self.writes = []
        self.lose = None
        self.available = False
        self.manifest_delay = 0
        self.dependencies = []
        self.dlc = []
        self.description = "[b]Example[/b]"
        self.summary = "Example"
        self.public_delay = 0
        self.scans = []

    def open(self, request, timeout):
        url = urlsplit(request.full_url)
        path = url.path.removeprefix("/v3/")
        method = request.get_method()
        key = request.get_header("Apikey")
        signed = url.hostname == "api.nexusmods.com" and not path.startswith("games/")
        expected_key = "test" if signed else None
        if key != expected_key:
            raise AssertionError("Incorrect API key scope")
        if method == "GET":
            result = self.read(path)
        else:
            self.writes.append(path)
            if method == "PATCH" and path == "mods/1":
                self.patch = json.loads(request.data)
                self.summary = self.patch.get("summary", self.summary)
                self.description = self.patch.get("description", self.description)
                result = {}
            elif method == "PUT" and path.endswith("/dependencies/ranges"):
                self.dependencies = json.loads(request.data)["dependency_definitions"]
                result = {}
            elif method == "PUT":
                self.content = request.data
                self.headers = dict(request.header_items())
                result = {}
            else:
                result = self.post(path, json.loads(request.data))
            if path == self.lose:
                self.lose = None
                raise TimeoutError("Lost response")
        response = io.BytesIO(json.dumps(result).encode())
        response.status = 204 if method in ("PATCH", "PUT") else 200
        return response

    def read(self, path):
        if path == "games/thelastcaretaker/mods/42":
            primary = next(v for chain in self.chains.values() for v in chain if v["is_primary"])
            if self.public_delay:
                self.public_delay -= 1
                primary = version(8, "a", True)
            return dict(data=dict(id="1", status="published", version=str(self.page),
                                  game_scoped_id="42", gallery_images=[], primary_image=None,
                                  description=self.description, main_file_version=primary))
        if path == "mod-file-versions/110":
            row = next(v for chain in self.chains.values() for v in chain if v["id"] == "110")
            if self.scans:
                row["security_scan_status"] = self.scans.pop(0)
            return dict(data=row)
        if path.endswith("/dependencies"):
            return dict(dlc_dependency_definitions=self.dlc, dependency_definitions=[
                dict(ranges=[dict(min_version=dict(id=r["min_version_id"]), max_version=None)
                             for r in d["ranges"]]) for d in self.dependencies])
        if path == "/v1/games/thelastcaretaker/mods/42.json":
            return dict(uid=1, mod_id=42, status="published", summary=self.summary)
        if path == "mods/1":
            return dict(data=dict(id="1", status="published", version=str(self.page),
                                  game_scoped_id=42, description=self.description,
                                  name="Example", category={}, tags=[]))
        if path == "mods/1/files":
            return dict(data=dict(mod_files=[dict(id=f, versions_count=len(v))
                                             for f, v in self.chains.items()]))
        if path.endswith("/versions"):
            return dict(data=dict(versions=self.chains[path.split("/")[1]]))
        if path == "uploads/session":
            return dict(data=dict(id="session", state="available" if self.available else "created"))
        if path == "mods/1/changelogs":
            return dict(data=self.changes, meta=dict(page=1, total_count=len(self.changes)))
        if path == "/manifest":
            if self.manifest_delay:
                self.manifest_delay -= 1
                from urllib.error import HTTPError
                raise HTTPError(path, 404, "Processing", {}, None)
            return dict(archive=dict(size=len(self.content),
                                     hashes=dict(SHA256=hashlib.sha256(self.content).hexdigest())))
        raise AssertionError(path)

    def post(self, path, body):
        if path == "uploads":
            self.session = body
            return dict(data=dict(id="session", presigned_url="https://storage.example/zip?secret"))
        if path == "uploads/session/finalise":
            self.available = True
            return dict(data=dict(state="available"))
        if path in ("mod-files", "mod-files/a/versions"):
            self.body = body
            if path == "mod-files":
                fid = "b"
                self.chains[fid] = []
                if body["primary_mod_manager_download"]:
                    self.chains["a"][0]["is_primary"] = False
                response = dict(id="110")
            else:
                fid = "a"
                self.chains[fid][0].update(category="archived", is_primary=False)
                response = dict(file=dict(id=fid), version=dict(id="110"))
            self.page = int(body["version"])
            row = version(self.page, fid, body["primary_mod_manager_download"])
            row.update(name=body["name"], description=body["description"], size_in_bytes=len(self.content),
                       manifest_url="https://mod-file-manifests.nexusmods.com/manifest")
            self.chains[fid].append(row)
            return dict(data=response)
        if path == "mods/1/changelogs":
            self.changes.append(dict(version=body["version"], entries=body["changelog"].splitlines()))
            return dict(data={})
        raise AssertionError(path)


class PublicationRecovery(unittest.TestCase):
    def setUp(self):
        folder = REPO / "Tmp" / "Nexus"
        folder.mkdir(parents=True, exist_ok=True)
        tmp = tempfile.TemporaryDirectory(prefix="test-publication-", dir=folder)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        path = self.root / "Example-V10.zip"
        path.write_bytes(b"abc")
        self.release = Release("Example", 10, 3, hashlib.sha256(b"abc").hexdigest(),
                               ["One.", "Two."], path)
        self.api = Nexus("test")
        self.api.http = self.server = Server()
        self.shared = targets_path(self.root)
        self.shared.parent.mkdir(parents=True)
        self.shared.write_bytes(b'supported_updates = [7, 8]\r\n\r\n'
                                b'[dependencies.DML]\r\nmin_version_id = "123"\r\n')
        self.config = publication_path(self.root, "Example")
        self.config.parent.mkdir(parents=True)
        self.config.write_bytes(b'dependencies = []\r\npage = 42\r\nfiles = { 7 = "a" } # keep\r\n')
        self.summary = self.config.with_name("summary.txt")
        self.summary.write_text(self.server.summary, encoding="utf-8")
        self.config.with_name("description.bbcode").write_text(self.server.description, encoding="utf-8")
        self.journal = self.root / "Tmp/Nexus/Example.json"

    def send(self, update=7, wait=0):
        target = self.target()
        return publish(self.api, "1", self.release, target, 7, update, self.root, wait=wait)

    def preview(self, update=7):
        return preview_publication(self.api, "1", self.release, self.target(), 7, update, self.root)

    def target(self):
        config = load_config(self.root)
        return dict(config["mods"]["Example"], requirements=requirements(config, "Example"),
                    supported_updates=config["supported_updates"])

    def test_only_configured_mods_and_unique_pages(self):
        other = publication_path(self.root, "Unpublished")
        other.parent.mkdir(parents=True)
        other.with_name("summary.txt").write_text("Draft", encoding="utf-8")
        self.assertEqual(list(load_config(self.root)["mods"]), ["Example"])
        other.write_bytes(self.config.read_bytes())
        with self.assertRaisesRegex(ValueError, "duplicate Nexus page"):
            load_config(self.root)

    def test_review_binds_both_texts_and_update_before_upload(self):
        self.summary.write_text("New summary", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Review plan"):
            self.send()
        self.assertEqual(list(self.preview()["page_text"]["diff"]), ["summary"])
        with self.assertRaisesRegex(ValueError, "Review plan"):
            self.send(8)
        self.server.description = "Manual change"
        with self.assertRaisesRegex(ValueError, "Review plan"):
            self.send()
        self.assertFalse(self.server.writes)

    def test_lost_page_response_after_upload_never_repeats_writes(self):
        self.summary.write_text("New summary\n", encoding="utf-8")
        self.preview()
        self.server.lose = "mods/1"
        result = self.send()
        self.assertEqual(result["page_text"], dict(action="updated", fields=["summary"]))
        self.assertEqual(self.server.patch, {"summary": "New summary"})
        writes = self.server.writes.copy()
        self.assertEqual(self.send()["page_text"]["action"], "unchanged")
        self.assertEqual(self.server.writes, writes)

    def test_page_conflict_after_file_registration_can_resume_without_upload(self):
        self.summary.write_text("New", encoding="utf-8")
        self.preview(8)

        def edit_during_upload(*args):
            bind_file(*args)
            self.server.summary = "Edited elsewhere"

        with patch("tools.nexus.publish.bind_file", side_effect=edit_during_upload):
            with self.assertRaisesRegex(ValueError, "recorded.*Page changed"):
                self.send(8)
        self.assertEqual(self.target()["files"]["8"], "b")
        self.assertEqual(self.server.summary, "Edited elsewhere")
        writes = self.server.writes.copy()
        self.assertEqual(self.preview(8)["action"], "update-page")
        self.assertEqual(self.send(8)["action"], "verified")
        self.assertEqual(self.server.writes, writes + ["mods/1"])

    def test_replan_after_new_chain_created_before_binding(self):
        self.interrupt("mod-files", 8)
        writes = self.server.writes.copy()
        self.summary.write_text("Updated", encoding="utf-8")
        self.assertEqual(self.preview(8)["file_id"], "b")
        self.assertEqual(self.server.writes, writes)
        self.assertNotIn("8", self.target()["files"])
        self.assertEqual(self.send(8)["action"], "verified")
        self.assertEqual(self.server.writes.count("mod-files"), 1)
        self.assertEqual(self.server.summary, "Updated")

    def test_explicit_dependency_after_lost_put_response(self):
        self.config.write_bytes(self.config.read_bytes().replace(b"dependencies = []",
                                                                 b'dependencies = ["DML"]'))
        path = "mod-file-versions/110/dependencies/ranges"
        self.interrupt(path, 8)
        self.assertTrue(self.server.body["show_requirements_pop_up"])
        self.assertEqual(self.send(8)["dependencies"], ["DML"])
        self.assertEqual(self.server.writes.count(path), 1)
        self.assertEqual(self.server.dependencies, [{"ranges": [
            {"min_version_id": "123", "max_version_id": None}]}])

    def test_unexpected_dependency_is_not_overwritten(self):
        self.server.dependencies = [{"ranges": [{"min_version_id": "999"}]}]
        with self.assertRaisesRegex(ValueError, "requirements differ"):
            self.send()
        self.assertFalse(self.server.body["show_requirements_pop_up"])
        self.assertFalse(any(p.endswith("/dependencies/ranges") for p in self.server.writes))

    def interrupt(self, path, update=7):
        self.server.lose = path
        with self.assertRaisesRegex(ValueError, "Recovery state"):
            self.send(update)

    def test_existing_chain_and_signed_request(self):
        self.assertEqual(self.send()["action"], "verified")
        s = self.server
        self.assertEqual(s.session["md5"], "900150983cd24fb0d6963f7d28e17f72")
        self.assertEqual(s.headers["Content-md5"], base64.b64encode(bytes.fromhex(s.session["md5"])).decode())
        self.assertEqual(s.headers["Content-disposition"], 'attachment; filename="Example-V10.zip"')
        self.assertEqual(s.headers["Content-type"], "application/octet-stream")
        self.assertEqual(s.body["previous_version_id"], "109")
        self.assertTrue(s.body["archive_existing_file"])
        self.assertEqual(s.body["upload_id"], "session")
        writes = s.writes.copy()
        self.send()
        self.assertEqual(s.writes, writes)

    def test_resume_finalisation(self):
        self.interrupt("uploads/session/finalise")
        self.send()
        self.assertEqual(self.server.writes.count("uploads/session/finalise"), 1)

    def test_first_release_after_game_cutover(self):
        other = publication_path(self.root, "Other")
        other.parent.mkdir(parents=True)
        data = b'dependencies = []\npage = 57\nfiles = { 7 = "c" }\n'
        other.write_bytes(data)
        shared = self.shared.read_bytes().replace(b"[7, 8]", b"[8]")
        self.shared.write_bytes(shared)
        target = self.target()
        self.assertEqual(target["files"], {"7": "a"})
        result = publish(self.api, "1", self.release, target, 8, 8, self.root)
        self.assertEqual(result["registered_update"], 8)
        self.assertEqual(result["primary_update"], 8)
        self.assertEqual(result["retire_updates"], [7])
        self.assertEqual(result["action"], "review-files")
        self.assertEqual(result["unexpected_files"], {"a": "9"})
        self.assertEqual(self.target()["files"], {"8": "b"})
        self.assertEqual(other.read_bytes(), data)
        self.assertEqual(self.shared.read_bytes(), shared)
        self.assertEqual(self.server.chains["a"][0]["category"], "main")
        self.assertNotIn("archive_existing_file", self.server.body)
        self.assertTrue(self.server.body["primary_mod_manager_download"])

    def test_delayed_manifest_retries_only_reads(self):
        self.server.manifest_delay = 2
        with patch("tools.nexus.publish.time.sleep"):
            self.assertEqual(self.send()["action"], "verified")
        self.assertEqual(self.server.writes.count("mod-files/a/versions"), 1)

    def test_removed_is_not_archived(self):
        self.interrupt("mod-files/a/versions")
        self.server.chains["a"][0]["category"] = "removed"
        with self.assertRaisesRegex(ValueError, "not archived"):
            self.send()
        self.assertFalse(self.server.changes)

    def test_recover_new_chain_without_replacing_primary(self):
        self.interrupt("mod-files", 8)
        result = self.send(8)
        self.assertEqual(result["registered_update"], 8)
        self.assertEqual(result["file_id"], "b")
        self.assertEqual(result["public_primary_id"], "109")
        self.assertEqual(result["action"], "verified")
        self.assertTrue(self.server.body["update_mod_version"])
        self.assertFalse(self.server.body["primary_mod_manager_download"])
        self.assertTrue(self.server.chains["a"][0]["is_primary"])
        self.assertEqual(tomllib.loads(self.config.read_text())["files"],
                         {"7": "a", "8": "b"})
        writes = self.server.writes.copy()
        self.send(8)
        self.assertFalse(self.journal.exists())
        self.assertEqual(self.server.writes, writes)
        self.assertEqual(self.server.writes.count("mod-files"), 1)

    def test_registration_preserves_other_edits_and_line_endings(self):
        original = self.config.read_bytes()
        other = b'\r\n# Later comment\r\n'

        def save_after_edit(*args):
            self.config.write_bytes(original + other)
            bind_file(*args)

        with patch("tools.nexus.publish.bind_file", side_effect=save_after_edit):
            self.send(8)
        expected = original.replace(b'7 = "a"', b'7 = "a", 8 = "b"') + other
        self.assertEqual(self.config.read_bytes(), expected)
        self.assertFalse(self.journal.exists())

    def test_competing_registration_is_not_overwritten(self):
        changed = self.config.read_bytes().replace(b'7 = "a"', b'7 = "a", 8 = "other"')

        def save_after_edit(*args):
            self.config.write_bytes(changed)
            bind_file(*args)

        with patch("tools.nexus.publish.bind_file", side_effect=save_after_edit):
            with self.assertRaisesRegex(ValueError, "Conflicting file binding"):
                self.send(8)
        self.assertEqual(self.config.read_bytes(), changed)
        self.assertTrue(self.journal.exists())

    def test_failed_registration_retries_without_more_posts(self):
        original = self.config.read_bytes()
        with patch("tools.nexus.publish.bind_file", side_effect=OSError("Busy")):
            with self.assertRaisesRegex(ValueError, "Recovery state"):
                self.send(8)
        self.assertEqual(self.config.read_bytes(), original)
        self.assertTrue(self.journal.exists())
        writes = self.server.writes.copy()
        self.assertEqual(self.send(8)["registered_update"], 8)
        self.assertFalse(self.journal.exists())
        self.assertEqual(self.server.writes, writes)

    def test_lost_version_response(self):
        self.interrupt("mod-files/a/versions")
        self.assertEqual(self.send()["action"], "verified")
        self.assertEqual(self.server.writes.count("mod-files/a/versions"), 1)

    def test_unverified_version_records_notes_but_does_not_claim_availability(self):
        self.interrupt("mod-files", 8)
        row = self.server.chains["b"][0]
        row["security_scan_status"] = "unverified"
        self.assertEqual(self.send(8)["action"], "await-scan")
        self.assertEqual(self.server.writes.count("mods/1/changelogs"), 1)
        writes = self.server.writes.copy()
        row["security_scan_status"] = "cleared"
        self.assertEqual(self.send(8)["action"], "verified")
        self.assertEqual(self.server.writes, writes)

    def test_wait_for_scan_then_public_primary_only_repeats_reads(self):
        self.interrupt("mod-files/a/versions")
        self.server.chains["a"][-1]["security_scan_status"] = "unverified"
        self.server.scans = ["pending", "cleared"]
        self.server.public_delay = 1
        with patch("tools.nexus.verify.time.sleep") as sleep:
            result = self.send(wait=90)
        self.assertEqual(sleep.call_count, 3)
        self.assertEqual(result["action"], "verified")
        self.assertEqual(result["public_primary_id"], "110")
        self.assertTrue(result["has_description"])
        self.assertEqual(self.server.writes.count("mod-files/a/versions"), 1)
        self.assertEqual(self.server.writes.count("mods/1/changelogs"), 1)

    def test_public_timeout_and_read_only_resume(self):
        self.server.public_delay = 2
        with patch("tools.nexus.verify.time.monotonic", side_effect=[0, 0, 5]), \
                patch("tools.nexus.verify.time.sleep") as sleep:
            self.assertEqual(self.send(wait=5)["action"], "await-public")
        sleep.assert_called_once_with(5)
        self.assertFalse(self.journal.exists())
        writes = self.server.writes.copy()
        result = verify(self.api, "1", self.release, self.target(), 7, 0)
        self.assertEqual(result["action"], "verified")
        self.assertEqual(self.server.writes, writes)

    def test_scan_timeout_then_status_waits_without_republishing(self):
        self.interrupt("mod-files", 8)
        self.server.chains["b"][0]["security_scan_status"] = "unverified"
        self.server.scans = ["pending", "cleared"]
        with patch("tools.nexus.verify.time.monotonic", side_effect=[0, 0, 10]), \
                patch("tools.nexus.verify.time.sleep"):
            result = self.send(8, wait=10)
        self.assertEqual(result["action"], "await-scan")
        self.assertEqual(result["scan"], "pending")
        self.assertFalse(self.journal.exists())
        writes = self.server.writes.copy()
        with patch("tools.nexus.verify.time.sleep"):
            final = verify(self.api, "1", self.release, self.target(), 7, 30)
        self.assertEqual(final["action"], "verified")
        self.assertEqual(final["public_primary_id"], "109")
        self.assertEqual(final["version_id"], "110")
        self.assertEqual(self.server.writes, writes)

    def test_scan_quarantine_is_terminal(self):
        self.interrupt("mod-files", 8)
        self.server.chains["b"][0]["security_scan_status"] = "pending"
        self.server.scans = ["quarantined"]
        with patch("tools.nexus.verify.time.sleep") as sleep:
            with self.assertRaisesRegex(ValueError, "quarantined"):
                self.send(8, wait=30)
        sleep.assert_called_once()
        self.assertEqual(self.target()["files"]["8"], "b")

    def test_status_reports_changed_cover_even_when_id_and_release_match(self):
        self.send()
        writes = self.server.writes.copy()
        folder = self.config.parent / "Slideshow"
        folder.mkdir()
        (folder / "Cover.png").touch()
        target = dict(self.target(), gallery={"images": {"Cover.png": "55"}})
        page = self.api.public_page(42)
        page.update(primary_image=dict(url="cover"), gallery_images=[dict(id="55", url="cover")])
        with patch.object(self.api, "public_page", return_value=page), \
                patch.object(self.api, "gallery_image", return_value=b"image"), \
                patch("tools.nexus.gallery.publication_path", return_value=self.config), \
                patch("tools.nexus.match_images.samples", side_effect=[((1, 1), b"A"), ((1, 1), b"Z")]):
            result = verify(self.api, "1", self.release, target, 7, 0)
        self.assertEqual(result["action"], "review-gallery")
        self.assertEqual(result["gallery"]["differences"]["content"]["Cover.png"]["id"], "55")
        self.assertEqual(self.server.writes, writes)

    def test_status_checks_file_description_and_dlc_without_writes(self):
        self.send()
        writes = self.server.writes.copy()
        row = self.server.chains["a"][-1]
        for obj, key, value, error in [
                (row, "description", "For Update 8", "file description"),
                (self.server.__dict__, "dlc", [{"id": "1"}], "DLC")]:
            with self.subTest(key=error), patch.dict(obj, {key: value}):
                with self.assertRaisesRegex(ValueError, error):
                    verify(self.api, "1", self.release, self.target(), 7, 0)
        self.assertEqual(self.server.writes, writes)

    def test_unresolved_file_creation(self):
        self.interrupt("mod-files/a/versions")
        self.server.page = 9
        self.server.chains = {"a": [version(9, "a", True)]}
        with self.assertRaisesRegex(ValueError, "unresolved"):
            self.send()
        self.assertEqual(self.server.writes.count("mod-files/a/versions"), 1)

    def test_lost_changelog_response(self):
        self.interrupt("mods/1/changelogs")
        saved = self.server.changes
        self.server.changes = []
        with self.assertRaisesRegex(ValueError, "unresolved"):
            self.send()
        self.server.changes = saved
        self.assertEqual(self.send()["action"], "verified")
        self.assertEqual(self.server.writes.count("mods/1/changelogs"), 1)

    def test_changed_archive_stops_before_upload(self):
        self.release.path.write_bytes(b"def")
        with self.assertRaisesRegex(ValueError, "changed"):
            self.send()
        self.assertFalse(self.server.writes)
