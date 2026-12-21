"""First publication discovery and local-only registration in a disposable checkout."""

from io import BytesIO, StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from ..__main__ import main
from ..api import Nexus
from ..register import dependency_names, file_bindings, register
from ..release import Release, REPO
from ..targets import load_config, publication_path, targets_path
from .test_planner import version


class RegistrationTests(unittest.TestCase):
    def setUp(self):
        folder = REPO / "Tmp" / "Nexus"
        folder.mkdir(parents=True, exist_ok=True)
        temp = tempfile.TemporaryDirectory(dir=folder, prefix="test-register-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        shared = targets_path(self.root)
        shared.parent.mkdir(parents=True)
        shared.write_text('supported_updates = [8]\n[dependencies.DML]\nmin_version_id = "123"\n')
        self.path = publication_path(self.root, "Example")
        self.photos = self.path.parent / "Slideshow"
        self.photos.mkdir(parents=True)
        for name, color in [("Cover.png", 10), ("View.jpg", 50), ("Extra.png", 100)]:
            (self.photos / name).write_bytes(bytes([color]))

        self.release = Release("Example", 1, 42, "abc", ["First release"])
        self.api = Mock(spec=Nexus)
        self.api.owners.return_value = {42: "500"}
        item = dict(version(1, "11", True), description="For Update 8")
        self.api.snapshot.return_value = (1, {"11": [item], "12": [dict(item, category="archived",
                                           version="0")]}, [dict(version="1", entries=self.release.notes)])
        self.api.archive.return_value = dict(size=42, hashes=dict(SHA256="ABC"))
        self.page = dict(id="500", game_scoped_id="42", version="1", status="published",
                         description="Manual text", name="Original title", category={}, tags=[],
                         main_file_version=item, primary_image=dict(url="b"),
                         gallery_images=[dict(id="8", url="a"), dict(id="9", url="b")])
        self.api.public_page.return_value = self.page
        self.api.page_summary.return_value = "Manual summary"
        self.api.gallery_image.side_effect = lambda page, url: {"a": b"1", "b": b"\x0b"}[url]
        self.definitions = [dict(ranges=[dict(min_version=dict(id="123"), max_version=None)])]
        self.api.get.side_effect = lambda path: (dict(data=self.page) if path == "mods/500" else
            dict(dependency_definitions=self.definitions, dlc_dependency_definitions=[]))

    def run_registration(self, **options):
        def samples(source):
            return (1, 1), source.read() if isinstance(source, BytesIO) else source.read_bytes()

        with patch("tools.nexus.register.retained", return_value=self.release), \
                patch("tools.nexus.match_images.samples", side_effect=samples):
            return register(self.api, "Example", root=self.root, **options)

    def test_preview_and_apply_keep_drafts_and_use_chain_not_version_id(self):
        summary = self.path.with_name("summary.txt")
        summary.write_text("Local edit")
        preview = self.run_registration()
        self.assertEqual(preview["action"], "preview")
        self.assertEqual(preview["different_text"], ["summary"])
        self.assertFalse(self.path.exists())
        self.assertFalse(self.path.with_name("description.bbcode").exists())
        self.assertEqual(self.run_registration(apply=True)["action"], "registered")
        target = load_config(self.root)["mods"]["Example"]
        self.assertEqual(target, preview["publication"])
        self.assertEqual(target["files"], {"8": "11"})
        self.assertEqual(target["dependencies"], ["DML"])
        self.assertEqual(list(target["gallery"]["images"].items()), [("View.jpg", "8"), ("Cover.png", "9")])
        self.assertEqual(target["gallery"]["local_only"], ["Extra.png"])
        self.assertEqual(summary.read_text(), "Local edit")
        self.assertEqual(self.path.with_name("description.bbcode").read_text(), "Manual text")
        with self.assertRaisesRegex(ValueError, "already registered"):
            self.run_registration(apply=True)
        for method in ("post", "update_page", "upload", "set_dependencies"):
            getattr(self.api, method).assert_not_called()

    def test_ambiguous_or_different_archive_never_binds(self):
        self.api.owners.return_value[43] = "501"
        with self.assertRaisesRegex(ValueError, "Ambiguous ZIP"):
            self.run_registration(apply=True)
        with self.assertRaisesRegex(ValueError, "owned"):
            self.run_registration(page=99, apply=True)
        self.api.archive.return_value["hashes"]["SHA256"] = "def"
        with self.assertRaisesRegex(ValueError, "No unregistered"):
            self.run_registration(page=42, apply=True)
        self.assertFalse(self.path.exists())

    def test_command_accepts_an_unregistered_mod_and_defaults_to_preview(self):
        key = self.root / "key.txt"
        key.write_text("test")
        output = StringIO()
        argv = ["nexus", "--key-file", str(key), "register", "--mod", "Example"]
        with patch("sys.argv", argv), patch("sys.stdout", output), \
                patch("tools.nexus.__main__.Nexus", return_value=self.api), \
                patch("tools.nexus.__main__.register", return_value={"action": "preview"}) as invoke:
            self.assertEqual(main(), 0)
        invoke.assert_called_once_with(self.api, "Example", page=None, update=None, apply=False)
        self.assertEqual(json.loads(output.getvalue())["action"], "preview")

    def test_unlabeled_manual_file_reports_the_required_description_before_apply(self):
        item = self.page["main_file_version"]
        item["description"] = ""
        result = self.run_registration()
        self.assertEqual(result["release_action"], "review-file-description")
        self.assertEqual(result["review_file_descriptions"]["11"]["expected"], "For Update 8")
        self.assertFalse(self.path.exists())
        item["name"] = "Example V1 (Update 7)"
        with self.assertRaisesRegex(ValueError, "Update"):
            self.run_registration(apply=True)
        self.assertFalse(self.path.exists())

    def test_uncertain_gallery_or_unrecognized_dependency_preserves_local_state(self):
        self.definitions[0]["ranges"][0]["min_version"]["id"] = "888"
        with self.assertRaisesRegex(ValueError, "dependency range"):
            self.run_registration(apply=True)
        self.definitions.clear()
        (self.photos / "Other.png").write_bytes(b"2")
        with self.assertRaisesRegex(ValueError, "unique Slideshow"):
            self.run_registration(apply=True)
        self.assertFalse(self.path.exists())
        self.assertFalse(self.path.with_name("summary.txt").exists())

    def test_multiple_branches_require_unambiguous_labels_and_shared_requirements(self):
        files = {"11": dict(id="101", description="For Update 7"),
                 "12": dict(id="102", description="For Update 8")}
        self.assertEqual(file_bindings(files, [8, 7], None), {"7": "11", "8": "12"})
        self.api.get.side_effect = [dict(dependency_definitions=items, dlc_dependency_definitions=[])
                                    for items in [self.definitions, []]]
        with self.assertRaisesRegex(ValueError, "different dependencies"):
            dependency_names(self.api, files, load_config(self.root))
        for label in ("", "For Update 7", "For Update 9"):
            files["12"]["description"] = label
            with self.assertRaisesRegex(ValueError, "Update"):
                file_bindings(files, [8, 7], None)
        only = {"11": dict(description="")}
        self.assertEqual(file_bindings(only, [8], None), {"8": "11"})
        self.assertEqual(file_bindings(only, [8, 7], 8), {"8": "11"})

    def test_gallery_download_scoped_to_public_origin_without_key(self):
        api = Nexus("secret")
        api.http = Mock()
        api.http.open.return_value = BytesIO(b"public")
        url = "https://staticdelivery.nexusmods.com/mods/8289/images/42/cover.png"
        self.assertEqual(api.gallery_image(42, url), b"public")
        self.assertFalse(api.http.open.call_args.args[0].has_header("Apikey"))
        for invalid in (url.replace("42/", "420/"), url.replace("nexusmods.com", "example.org")):
            with self.assertRaisesRegex(ValueError, "Unexpected"):
                api.gallery_image(42, invalid)
        api.http.open.assert_called_once()
