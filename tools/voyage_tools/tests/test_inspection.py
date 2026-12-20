"""Strict reader contracts without a game installation or a CLR."""

import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import traceback
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from ..inspection import AssetReader


class FontFace:
    Name = "NestedFace"

    def __init__(self, data=None):
        self.FontFaceData = SimpleNamespace(Data=data) if data is not None else None


class StrictInspectionTests(unittest.TestCase):
    def setUp(self):
        self.settings = SimpleNamespace(FatalObjectSerializationErrors=False)
        serializer = SimpleNamespace(SerializeObject=lambda seq: json.dumps(list(seq)))
        self.enterContext(patch.dict(sys.modules, {
            "CUE4Parse": SimpleNamespace(Globals=self.settings),
            "CUE4Parse.UE4.Assets.Exports.Engine.Font": SimpleNamespace(UFontFace=FontFace),
            "Newtonsoft.Json": SimpleNamespace(JsonConvert=serializer),
            "System": SimpleNamespace(Exception=RuntimeError),
        }))
        self.file = SimpleNamespace(Path="Voyage/Content/A.uasset", IsUePackage=True)
        files = type("Files", (dict,), {"ContainsKey": dict.__contains__})({self.file.Path: self.file})
        self.reader = AssetReader(SimpleNamespace(steam_build_id="42"), self, [SimpleNamespace(Files=files)],
                                  "mapping", ["stock.utoc"])
        self.objects = [{"Type": "A"}, None, {"Type": "C"}]

    def test_font_reads_only_requested_inline_export(self):
        data = bytearray(b"OTTO" + bytes(8))
        self.objects[2] = FontFace(data)
        result = self.reader.font_bytes("/Game/A", export=2)
        self.assertIsInstance(result, bytes)
        self.assertEqual(result, data)
        self.assertFalse(self.settings.FatalObjectSerializationErrors)
        for ordinal in (-1, 0, 1, 3, True):
            with self.subTest(ordinal=ordinal), self.assertRaises(ValueError):
                self.reader.font_bytes("/Game/A", export=ordinal)
            self.assertFalse(self.settings.FatalObjectSerializationErrors)

    def test_font_sidecar_uses_face_name_and_excludes_geometry(self):
        self.Versions = None
        with TemporaryDirectory() as tmp:
            root = self.reader._game.root = Path(tmp)
            self.file.Vfs = self.reader._sources[0]
            self.file.Vfs.Path = str(root / "stock.utoc")
            self.objects[2] = FontFace()
            sidecar = root / "Voyage/Content/NestedFace.ufont"
            sidecar.parent.mkdir(parents=True)
            font = b"\0\1\0\0" + bytes(8)
            sidecar.write_bytes(len(font).to_bytes(4, "little") + font + bytes(4))
            self.assertEqual(self.reader.font_bytes(self.file.Path, export=2), font)
            self.reader.mod_container = root / "Mod.utoc"
            with self.assertRaisesRegex(ValueError, "Missing cooked font"):
                self.reader.font_bytes("/Game/A", export=2)
            self.reader.mod_container = None
            for raw in (b"", b"\xff" * 4, b"\x20\0\0\0" + font, b"\x0c\0\0\0" + bytes(12)):
                sidecar.write_bytes(raw)
                with self.assertRaises(ValueError):
                    self.reader.font_bytes("/Game/A", export=2)

    def test_encrypted_font_entry_is_never_read(self):
        self.Versions = self.reader._game.root = None
        self.file.Vfs = self.reader._sources[0]
        self.file.Vfs.Files["Voyage/Content/NestedFace.ufont"] = SimpleNamespace(IsEncrypted=True)
        self.objects[2] = FontFace()
        with self.assertRaisesRegex(ValueError, "Encrypted font entry"):
            self.reader.font_bytes("/Game/A", export=2)
        self.assertFalse(self.settings.FatalObjectSerializationErrors)

    def test_stock_font_pak_uses_only_the_mapped_version_and_redacts_errors(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch("tools.voyage_tools.inspection.REPO", root))
        self.reader.mapping = root / "mapping.usmap"
        (root / "mapping-manifest.json").write_text(json.dumps({"gameVersion": "1.2.3.4"}))
        self.reader._game.root = root
        self.Versions = None
        self.file.Vfs = self.reader._sources[0]
        self.file.Vfs.Path = str(root / "stock.utoc")
        (root / "stock.pak").touch()
        self.objects[2] = FontFace()
        data = b"OTTO" + bytes(8)
        entry = SimpleNamespace(IsEncrypted=True, Read=lambda: len(data).to_bytes(4, "little") + data)
        archive = Mock(IsEncrypted=True, Files=type(self.file.Vfs.Files)({"Voyage/Content/NestedFace.ufont": entry}))
        sys.modules["System"].StringComparer = SimpleNamespace(OrdinalIgnoreCase=None)
        sys.modules["CUE4Parse.UE4.Pak"] = SimpleNamespace(PakFileReader=lambda *_: archive)
        sys.modules["CUE4Parse.Encryption.Aes"] = SimpleNamespace(FAesKey=str)
        keys = root / "tools/keys"
        other = keys / "v1.2.3.5/key.aes"
        other.parent.mkdir(parents=True)
        other.write_text("other")
        with self.assertRaisesRegex(ValueError, "No local PAK key"):
            self.reader.font_bytes("/Game/A", export=2)
        archive.Mount.assert_not_called()
        archive.Dispose.assert_called_once()

        key = keys / "v1.2.3.4/key.aes"
        key.parent.mkdir()
        key.write_text("test-secret\n")
        self.assertEqual(self.reader.font_bytes("/Game/A", export=2), data)
        self.assertEqual(archive.AesKey, "test-secret")
        archive.Mount.side_effect = RuntimeError("Invalid key: test-secret")
        with self.assertRaisesRegex(ValueError, "Cannot read") as failure:
            self.reader.font_bytes("/Game/A", export=2)
        self.assertNotIn("test-secret", "".join(traceback.format_exception(failure.exception)))
        self.reader.mod_container = root / "stock.utoc"
        with self.assertRaisesRegex(ValueError, "No stock key"):
            self.reader.font_bytes("/Game/A", export=2)
        self.assertEqual(archive.Dispose.call_count, 4)

    def LoadPackage(self, file):
        return SimpleNamespace(Name="/Game/A", ExportMapLength=len(self.objects), GetExports=self.get_exports)

    def get_exports(self, start=0, count=None):
        objects = self.objects[start:start + count] if count is not None else self.objects
        for obj in objects:
            if obj is None and self.settings.FatalObjectSerializationErrors:
                raise RuntimeError("unreadable")
            yield obj or {"Type": "Incomplete"}

    def test_strict_read_preserves_ordinals_and_restores_ordinary_load(self):
        result = self.reader.inspect(self.file.Path)
        self.assertEqual(result.status, "partial")
        self.assertEqual(result.exports, {0: {"Type": "A"}, 2: {"Type": "C"}})
        self.assertEqual([issue.ordinal for issue in result.issues], [1])
        self.assertFalse(self.settings.FatalObjectSerializationErrors)
        self.assertEqual(self.reader.load("/Game/A").objects[1]["Type"], "Incomplete")

    def test_interrupted_read_restores_process_policy(self):
        with patch.object(self, "LoadPackage", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.reader.inspect(self.file.Path)
        self.assertFalse(self.settings.FatalObjectSerializationErrors)

    def test_load_failure_is_distinct_from_empty_package(self):
        self.settings.FatalObjectSerializationErrors = True
        with patch.object(self, "LoadPackage", side_effect=RuntimeError("header")):
            failed = self.reader.inspect(self.file.Path)
        self.assertEqual(failed.status, "failed")
        self.assertIsNone(failed.declared_exports)
        self.assertIsNone(failed.issues[0].ordinal)
        self.objects = []
        empty = self.reader.inspect(self.file.Path)
        self.assertEqual(empty.status, "empty")
        self.assertEqual(empty.declared_exports, 0)
        self.assertTrue(self.settings.FatalObjectSerializationErrors)
