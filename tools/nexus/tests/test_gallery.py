"""Exercise public gallery comparisons without requests or release archives."""

import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, call, patch

from ..__main__ import main
from ..gallery import bindings, check_gallery
from ..match_images import verify_gallery
from ..targets import REPO, publication_path


class GalleryTests(unittest.TestCase):
    def setUp(self):
        folder = REPO / "Tmp" / "Nexus"
        folder.mkdir(parents=True, exist_ok=True)
        tmp = tempfile.TemporaryDirectory(dir=folder, prefix="test-gallery-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = publication_path(self.root, "Example").parent / "Slideshow"
        self.folder.mkdir(parents=True)
        self.images = {"Detail.jpg": "10", "Cover.png": "30", "Last.png": "20"}
        self.target = dict(page=42, gallery=dict(images=self.images, local_only=["Alternate.png"]))
        for name in [*self.images, "Alternate.png"]:
            (self.folder / name).touch()
        self.page = dict(game_scoped_id="42", status="published", primary_image=dict(url="b"),
                         gallery_images=[dict(id=i, url=u) for i, u in zip(self.images.values(), "abc")])

    def check(self):
        return check_gallery("Example", self.target, self.page, self.root)

    def test_cover_by_filename_independent_of_position_and_numeric_id_order(self):
        result = self.check()
        self.assertEqual(result["action"], "verified")
        self.assertEqual(result["cover_id"], "30")
        self.assertEqual(result["image_ids"], ["10", "30", "20"])
        self.page["gallery_images"].reverse()
        self.assertEqual(self.check()["differences"], {"expected_order": ["10", "30", "20"]})
        self.page["gallery_images"].reverse()
        self.page["primary_image"] = dict(url="a")
        self.assertEqual(self.check()["differences"], {"cover": dict(expected="30", actual="10")})
        self.page["primary_image"] = None
        self.assertEqual(self.check()["action"], "review-gallery")

    def test_inventory_differences_do_not_imply_reordering(self):
        (self.folder / "Detail.jpg").unlink()
        (self.folder / "New.png").touch()
        self.page["gallery_images"][-1] = dict(id="99", url="d")
        self.assertEqual(self.check()["differences"], dict(missing_local=["Detail.jpg"],
                         unbound_local=["New.png"], missing_remote={"Last.png": "20"},
                         unbound_remote=["99"]))

    def test_invalid_bindings_and_wrong_page(self):
        for changed in ({"Second.jpg": "10"}, {"Cover.jpg": "11"}, {"../Bad.png": "11"},
                        {"Alternate.png": "11"}, {"detail.jpg": "11"}):
            with self.subTest(changed=changed), patch.dict(self.images, changed):
                with self.assertRaises(ValueError):
                    bindings(self.target)
        self.page["game_scoped_id"] = "43"
        with self.assertRaisesRegex(ValueError, "Unexpected Nexus gallery"):
            self.check()

    def test_compares_by_bound_id_with_recompression_and_reports_all_changes(self):
        api = Mock()
        api.gallery_image.side_effect = lambda page, url: {"a": b"A", "b": b"B", "c": b"C"}[url]
        self.page["gallery_images"].reverse()
        (self.folder / "Detail.jpg").write_bytes(b"F")
        (self.folder / "Cover.png").write_bytes(b"X")
        (self.folder / "Last.png").write_bytes(b"CC")

        def samples(source):
            data = source.read() if isinstance(source, io.BytesIO) else source.read_bytes()
            return (len(data), 1), data

        with patch("tools.nexus.match_images.samples", side_effect=samples):
            result = verify_gallery(api, "Example", self.target, self.page, self.root)
        self.assertEqual(result["content_checked"], 3)
        self.assertEqual(result["differences"]["content"], {
            "Cover.png": dict(id="30", mean_rgb_difference=22),
            "Last.png": dict(id="20", local_size=(2, 1), remote_size=(1, 1))})
        self.assertIn("expected_order", result["differences"])

    def test_missing_and_unbound_images_are_not_downloaded(self):
        (self.folder / "Detail.jpg").unlink()
        self.page["gallery_images"][-1] = dict(id="99", url="d")
        api = Mock()
        api.gallery_image.return_value = b"image"
        with patch("tools.nexus.match_images.samples", return_value=((1, 1), b"A")):
            result = verify_gallery(api, "Example", self.target, self.page, self.root)
        self.assertEqual(result["content_checked"], 1)
        self.assertEqual(api.gallery_image.call_args_list, [call("42", "b")])
        self.assertEqual(result["action"], "review-gallery")

    def test_read_failure_identifies_the_image_and_cannot_pass_as_a_match(self):
        api = Mock()
        api.gallery_image.side_effect = TimeoutError("No response")
        with patch("tools.nexus.match_images.samples", return_value=((1, 1), b"A")):
            with self.assertRaisesRegex(ValueError, "Detail.jpg .*10.*No response"):
                verify_gallery(api, "Example", self.target, self.page, self.root)

    def test_gallery_without_key_filters_mod_and_reports_drift(self):
        config = dict(supported_updates=[8], mods={"Other": {}, "Example": self.target})
        output = io.StringIO()
        with patch("sys.argv", ["nexus", "gallery", "--mod", "Example"]), \
                patch("tools.nexus.__main__.load_config", return_value=config), \
                patch("tools.nexus.gallery.publication_path", return_value=self.folder.parent / "publication.toml"), \
                patch("tools.nexus.match_images.samples", side_effect=[
                    ((1, 1), value) for value in (b"A", b"A", b"B", b"X", b"C", b"C")]), \
                patch("tools.nexus.__main__.PublicNexus") as public, \
                patch("tools.nexus.__main__.Nexus") as authenticated, patch("sys.stdout", output):
            public.return_value.public_page.return_value = self.page
            public.return_value.gallery_image.return_value = b"image"
            self.assertEqual(main(), 1)
            authenticated.assert_not_called()
            public.return_value.public_page.assert_called_once_with(42)
        result = json.loads(output.getvalue())
        self.assertEqual(result["action"], "review-gallery")
        self.assertEqual(list(result["differences"]), ["content"])
        self.assertEqual(result["differences"]["content"]["Cover.png"]["id"], "30")
