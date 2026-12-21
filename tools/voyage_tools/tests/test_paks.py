"""PAK selection, file identity and failure boundaries without an installed game."""

from datetime import UTC, datetime
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import traceback
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from .. import Game, PakEntry, open_pak, paks


class Files(dict):
    ContainsKey = dict.__contains__
    Values = property(dict.values)


class Rejected(RuntimeError):
    pass


def archive(entries, *, protected=False):
    files = Files({path: SimpleNamespace(Path=path, Size=len(data), IsEncrypted=False,
                                        Read=Mock(return_value=data)) for path, data in entries.items()})
    return Mock(IsEncrypted=protected, Files=files)


class PakTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.game = Game(self.root, "42", datetime.now(UTC))
        self.folder = self.root / "Voyage/Content/Paks"
        self.folder.mkdir(parents=True)
        self.main = self.folder / "pakchunk0-Windows.pak"
        self.main.touch()
        self.sources = {}
        self.enterContext(patch.object(paks, "REPO", self.root))
        self.enterContext(patch("tools.voyage_tools.inspection._load_runtime"))
        self.enterContext(patch.dict(sys.modules, {
            "System": SimpleNamespace(Exception=RuntimeError, StringComparer=SimpleNamespace(Ordinal=None)),
            "CUE4Parse.UE4.Pak": SimpleNamespace(PakFileReader=lambda path, versions: self.sources[Path(path)]),
            "CUE4Parse.UE4.Versions": SimpleNamespace(EGame=SimpleNamespace(GAME_UE5_8=0), VersionContainer=int),
            "CUE4Parse.UE4.Exceptions": SimpleNamespace(InvalidAesKeyException=Rejected),
            "CUE4Parse.Encryption.Aes": SimpleNamespace(FAesKey=str),
        }))

    def test_duplicate_paths_require_one_archive_and_exact_case(self):
        optional = self.folder / "pakchunk0optional-Windows.pak"
        optional.touch()
        (self.folder / "Other_P.pak").touch()
        path = "Voyage/Mods/Catalogue/AssetRegistry.bin"
        self.sources[self.main] = archive({path: b"main"})
        self.sources[optional] = archive({path: b"optional"})
        with self.game.open_paks() as reader:
            with self.assertRaisesRegex(ValueError, "one PAK"):
                _ = reader.mount_point
            rows = reader.find("REGISTRY")
            self.assertEqual(rows, [PakEntry(self.main, path, 4), PakEntry(optional, path, 8)])
            self.assertEqual(reader.find("absent"), [])
            for missing in ("AssetRegistry.bin", path.lower()):
                with self.assertRaises(FileNotFoundError):
                    reader.read_bytes(missing)
            with self.assertRaisesRegex(ValueError, "Ambiguous") as error:
                reader.stat(path)
            for container in self.sources:
                self.assertIn(str(container), str(error.exception))
        with self.assertRaises(RuntimeError):
            reader.inventory()
        with self.game.open_paks(optional) as reader:
            self.assertEqual(reader.stat(path), rows[1])
            self.assertEqual(reader.read_bytes(path), b"optional")

    def test_standalone_archive_never_discovers_game_or_uses_stock_keys(self):
        source = self.sources[self.main] = archive({"file": b"data"})
        source.MountPoint = ""
        with (patch.object(paks, "stock_chunks", side_effect=AssertionError),
              patch.object(paks, "_stock_key", side_effect=AssertionError)):
            with open_pak(self.main) as reader:
                self.assertEqual(reader.mount_point, "")
                self.assertEqual(reader.read_bytes("file"), b"data")
                source.Files["file"].IsEncrypted = True
                with self.assertRaisesRegex(ValueError, "No stock key"):
                    reader.read_bytes("file")
        source.Dispose.assert_called_once()

    def test_text_is_strict_and_binary_extraction_never_overwrites(self):
        text = "Привет!"
        samples = {codec: text.encode(codec) for codec in ("utf-8", "utf-8-sig", "utf-16", "utf-32")}
        self.sources[self.main] = archive({**samples, "binary": b"A\0B", "invalid": b"\xff"})
        target = self.root / "out.bin"
        with self.game.open_paks() as reader:
            for path in samples:
                self.assertEqual(reader.read_text(path), text)
            for path in ("invalid", "binary"):
                with self.assertRaises(ValueError):
                    reader.read_text(path)
            self.assertEqual(reader.extract("binary", target), target)
            with self.assertRaises(FileExistsError):
                reader.extract("invalid", target)
        self.assertEqual(target.read_bytes(), b"A\0B")

    def test_mod_with_stock_basename_never_receives_stock_key(self):
        mod = self.root / self.main.name
        mod.touch()
        source = self.sources[mod] = archive({"private": b"bytes"})
        source.Files["private"].IsEncrypted = True
        with patch.object(paks, "_stock_key") as supply:
            with self.game.open_paks(mod, key_folder="Beta") as reader:
                with self.assertRaisesRegex(ValueError, "No stock key"):
                    reader.read_bytes("private")
            source.IsEncrypted = True
            with self.assertRaisesRegex(ValueError, "No stock key"):
                with self.game.open_paks(mod):
                    self.fail("Protected mod index unexpectedly mounted")
            supply.assert_not_called()
        source.Files["private"].Read.assert_not_called()

    def test_failed_mount_releases_all_readers_and_redacts_clr_diagnostics(self):
        other = self.folder / "pakchunk1-Windows.pak"
        other.touch()
        self.sources[other] = archive({})
        source = self.sources[self.main] = archive({}, protected=True)
        self.write_key("Latest", "test-secret")
        for failure, reason in [(Rejected("test-secret"), "folder 'Latest' rejected"),
                                (RuntimeError("test-secret"), "Cannot read PAK")]:
            source.Mount.side_effect = failure
            with self.assertRaisesRegex(ValueError, reason) as error:
                with self.game.open_paks():
                    self.fail("A partial inventory must not be exposed")
            self.assertNotIn("test-secret", "".join(traceback.format_exception(error.exception)))
            for item in self.sources.values():
                item.Dispose.assert_called_once()
                item.Dispose.reset_mock()

    def write_key(self, folder, value):
        path = self.root / "tools/keys" / folder / "key.aes"
        path.parent.mkdir(parents=True)
        path.write_text(value)

    def test_only_selected_folder_used_even_for_encrypted_entry_with_open_index(self):
        self.write_key("Beta", "other")
        source = self.sources[self.main] = archive({"entry": b"data"})
        source.Files["entry"].IsEncrypted = True
        with self.game.open_paks() as reader:
            self.assertEqual(reader.stat("entry").size, 4)
            with self.assertRaisesRegex(ValueError, "No local PAK key in folder 'Latest'"):
                reader.read_bytes("entry")
        with self.game.open_paks(self.main, key_folder="Beta") as reader:
            self.assertEqual(reader.read_bytes("entry"), b"data")
            self.assertEqual(source.AesKey, "other")
        for bad in ("", ".", "..", "../Latest", "a/b", "C:\\path", "Latest.", "a" * 64):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "folder name"):
                with self.game.open_paks(key_folder=bad):
                    self.fail("Invalid folder accepted")
        with patch.object(sys.modules["CUE4Parse.Encryption.Aes"], "FAesKey", side_effect=ValueError("test-secret")):
            with self.game.open_paks(key_folder="Beta") as reader:
                with self.assertRaisesRegex(ValueError, "Invalid PAK key format in folder 'Beta'"):
                    reader.read_bytes("entry")
