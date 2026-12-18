"""Offline regression checks for the optional fork tools."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools.voyage_tools.native import write
from tools.voyage_tools.paths import REPO
from .. import diagnostics, prepare, uasset_api_bundle
from ..prepare import API, GUI


class MaintenanceTests(unittest.TestCase):
    def setUp(self):
        parent = REPO / "Tmp/tools"
        parent.mkdir(parents=True, exist_ok=True)
        self.root = Path(self.enterContext(TemporaryDirectory(dir=parent)))

    def test_gui_source_checks_the_gitlink_before_exporting(self):
        responses = [GUI.origin, GUI.upstream, GUI.revision, "", "160000 commit other UAssetAPI"]
        with patch.object(prepare, "_run", side_effect=responses), self.assertRaisesRegex(ValueError, API.revision):
            prepare._snapshot(self.root, GUI, self.root / "out", self.root)

    def test_dirty_checkout_cannot_enter_a_publication(self):
        responses = [API.origin, API.upstream, API.revision, "M UAssetAPI/UAsset.cs"]
        with patch.object(prepare, "_run", side_effect=responses), self.assertRaisesRegex(ValueError, "clean"):
            prepare._snapshot(self.root, API, self.root / "out", self.root)

    def test_api_reuse_requires_provenance_and_complete_file_list(self):
        folder = self.root / API.name
        folder.mkdir()
        files = []
        for name in ("UAssetAPI.dll", "Newtonsoft.Json.dll", "ZstdSharp.dll"):
            (folder / name).write_bytes(b"x")
            files.append(dict(path=name, length=1))
        meta = dict(kind="Voyage canonical UAssetAPI bundle", targetFramework="net10.0",
                    assemblyVersion="2.0.0.0", files=files)
        manifest = folder / "publish-manifest.json"
        write(manifest, meta)
        self.assertEqual(uasset_api_bundle(folder), folder)
        with patch.object(prepare, "_writer_version", return_value="2.0.0.0"):
            with self.assertRaisesRegex(ValueError, "revision"):
                prepare._validate(API, self.root)
            write(manifest, dict(meta, **API.metadata()))
            prepare._validate(API, self.root)
            (folder / "ZstdSharp.dll").unlink()
            with self.assertRaisesRegex(ValueError, "tools.uasset prepare api"):
                prepare._validate(API, self.root)

    def test_mismatched_gui_api_restores_both_publications(self):
        stage = self.root / "stage"
        out = self.root / "out"
        for directory in (stage, out):
            (directory / API.name).mkdir(parents=True)
            (directory / API.name / "UAssetAPI.dll").write_text(directory.name)
            (directory / "UAssetGUI.exe").write_text(directory.name)
        manifest = "UAssetGUI.manifest.json"
        (out / manifest).write_text("previous")
        write(stage / manifest, dict(**GUI.metadata(), kind=prepare.GUI_KIND,
                                     executableLength=5, apiCommit="wrong"))
        with self.assertRaisesRegex(ValueError, "Invalid UAssetGUI"):
            prepare._publish(stage, out, self.root / "backup", [GUI])
        self.assertEqual((out / API.name / "UAssetAPI.dll").read_text(), "out")
        self.assertEqual((out / "UAssetGUI.exe").read_text(), "out")
        self.assertEqual((out / manifest).read_text(), "previous")

    def test_gui_mapping_preserves_a_different_previous_copy(self):
        mapping = self.root / "Mappings.usmap"
        mapping.write_bytes(b"new")
        write(self.root / "mapping-manifest.json", dict(mappingFile=mapping.name))
        target = self.root / "UAssetGUI/Mappings/Voyage-123.usmap"
        target.parent.mkdir(parents=True)
        target.write_bytes(b"old")
        with (patch.dict(os.environ, LOCALAPPDATA=str(self.root)), patch.object(diagnostics, "_windows"),
              patch.object(diagnostics, "validate_mapping", return_value=dict(steamBuildId="123"))):
            for _ in range(2):
                self.assertEqual(diagnostics.install_mapping(mapping), str(target))
        self.assertEqual(target.read_bytes(), b"new")
        self.assertEqual([p.read_bytes() for p in target.parent.glob("*.backup-*.usmap")], [b"old"])
