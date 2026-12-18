"""Offline checks for new mod skeletons."""
from pathlib import Path
import tempfile
import unittest

from .. import create_mod
from ..paths import REPO


class AuthoringTests(unittest.TestCase):
    def test_create_skeleton_once(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=REPO / "Tmp")))
        (root / "mods").mkdir()
        result = create_mod("Example", "Sample mod", repo=root)
        mod = root / "mods/Example"
        self.assertEqual(set(result["files"]), {"AGENTS.md", "ARCHITECTURE.md", "README.md",
                                               "CHANGELOG.md", "version.txt"})
        self.assertEqual((mod / "version.txt").read_bytes(), b"0\n")
        for name in ("Example", "example", "CON", "../Test", "a" * 65, "1st"):
            with self.subTest(name=name), self.assertRaises((FileExistsError, ValueError)):
                create_mod(name, "Invalid mod", repo=root)
        with self.assertRaises(ValueError):
            create_mod("Second", "two\nlines", repo=root)
        self.assertIn("Sample mod", (mod / "ARCHITECTURE.md").read_text())
