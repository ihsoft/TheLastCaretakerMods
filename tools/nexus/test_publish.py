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

from .api import Nexus
from .dependencies import requirements
from .publish import publish
from .release import Release, REPO
from .targets import bind_file, targets_path
from .test_planner import version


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

    def open(self, request, timeout):
        url = urlsplit(request.full_url)
        path = url.path.removeprefix("/v3/")
        method = request.get_method()
        key = request.get_header("Apikey")
        expected_key = "test" if url.hostname == "api.nexusmods.com" else None
        if key != expected_key:
            raise AssertionError("Incorrect API key scope")
        if method == "GET":
            result = self.read(path)
        else:
            self.writes.append(path)
            if method == "PUT" and path.endswith("/dependencies/ranges"):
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
        response.status = 204 if method == "PUT" and path.endswith("/dependencies/ranges") else 200
        return response

    def read(self, path):
        if path.endswith("/dependencies/ranges"):
            return dict(dependency_definitions=[
                dict(ranges=[dict(min_version=dict(id=r["min_version_id"]), max_version=None)
                             for r in d["ranges"]]) for d in self.dependencies])
        if path == "mods/1":
            return dict(data=dict(id="1", status="published", version=str(self.page)))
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
            row.update(name=body["name"], size_in_bytes=len(self.content),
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
        self.config = targets_path(self.root)
        self.config.parent.mkdir(parents=True)
        self.config.write_bytes(b'supported_updates = [7, 8]\r\n\r\n'
                                b'[dependencies.DML]\r\nmin_version_id = "123"\r\n'
                                b'[mods.Example]\r\ndependencies = []\r\npage = 42\r\nfiles = { 7 = "a" } # keep\r\n')
        self.journal = self.root / "Tmp/Nexus/Example.json"

    def send(self, update=7):
        target = self.target()
        return publish(self.api, "1", self.release, target, 7, update, self.root)

    def target(self):
        config = tomllib.loads(self.config.read_text())
        return dict(config["mods"]["Example"], requirements=requirements(config, "Example"),
                    supported_updates=config["supported_updates"])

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
        other = b'\r\n[mods.Other]\r\npage = 57\r\nfiles = { 7 = "c" }\r\n'
        self.config.write_bytes(self.config.read_bytes().replace(b"[7, 8]", b"[8]") + other)
        target = self.target()
        self.assertEqual(target["files"], {"7": "a"})
        result = publish(self.api, "1", self.release, target, 8, 8, self.root)
        self.assertEqual(result["registered_update"], 8)
        self.assertEqual(result["primary_update"], 8)
        self.assertEqual(result["retire_updates"], [7])
        self.assertEqual(self.target()["files"], {"8": "b"})
        self.assertTrue(self.config.read_bytes().endswith(other))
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
        self.assertTrue(self.server.body["update_mod_version"])
        self.assertFalse(self.server.body["primary_mod_manager_download"])
        self.assertTrue(self.server.chains["a"][0]["is_primary"])
        self.assertEqual(tomllib.loads(self.config.read_text())["mods"]["Example"]["files"],
                         {"7": "a", "8": "b"})
        writes = self.server.writes.copy()
        self.send(8)
        self.assertFalse(self.journal.exists())
        self.assertEqual(self.server.writes, writes)
        self.assertEqual(self.server.writes.count("mod-files"), 1)

    def test_registration_preserves_other_edits_and_line_endings(self):
        original = self.config.read_bytes()
        other = b'\r\n[mods.Other]\r\npage = 57\r\nfiles = { 7 = "c" }\r\n'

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
        with patch("tools.nexus.targets.try_lock", return_value=None):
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
