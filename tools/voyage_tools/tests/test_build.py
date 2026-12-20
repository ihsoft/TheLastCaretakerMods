"""Offline tests for local configuration and build ownership boundaries."""

import os
from pathlib import Path
import tempfile
import tomllib
import unittest
from unittest.mock import patch

from .. import BuildOptions, BuildRun, ToolPaths
from ..paths import CONFIG, REPO
from ..project import copy_project


class BuildTests(unittest.TestCase):
    def setUp(self):
        parent = REPO / "Tmp" / "VoyageTools"
        parent.mkdir(parents=True, exist_ok=True)
        temp = tempfile.TemporaryDirectory(dir=parent, prefix="test-build-")
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name)
        self.mod = self.repo / "mods" / "Example"
        self.mod.mkdir(parents=True)
        self.version = self.mod / "version.txt"
        self.version.write_text("0\n", encoding="utf-8")
        self.owner = self.repo / "Tmp" / "Example"

    def build(self, root=None):
        return BuildRun.create(self.mod, repo=self.repo, output_root=root)

    def test_retire_retries_only_transient_sharing_violations(self):
        import shutil
        remove = shutil.rmtree
        locked = PermissionError("editor console log in use")
        locked.winerror = 32
        with patch("tools.voyage_tools.build.time.sleep") as sleep, patch(
                "tools.voyage_tools.build.shutil.rmtree", side_effect=[locked, None]) as retry:
            with self.build() as run:
                pass
            self.assertEqual(retry.call_count, 2)
            sleep.assert_called_once()
        remove(run.scratch)
        with patch("tools.voyage_tools.build.shutil.rmtree", side_effect=PermissionError) as denied:
            with self.assertRaises(PermissionError), self.build():
                pass
            denied.assert_called_once()

    def test_linux_editor_still_needs_windows_cook_modules(self):
        import json
        from tools.UnrealEditorSupport.host import EditorHost
        from ..project import COOK_TARGET
        from ..project_mod import _cook_flags

        host = EditorHost.LINUX
        binary = self.repo / "Engine/Binaries/Linux"
        binary.mkdir(parents=True)
        (binary / "UnrealEditor").touch()
        modules = {name: f"libUnrealEditor-{name}.so" for name in (
            "WindowsTargetPlatform", "WindowsTargetPlatformControls", "WindowsTargetPlatformSettings")}
        (binary / "UnrealEditor.modules").write_text(json.dumps({"Modules": modules}))
        with self.assertRaisesRegex(RuntimeError, "cannot cook for Windows"):
            host.require_cook_target(self.repo, COOK_TARGET)
        for filename in modules.values():
            (binary / filename).touch()
        host.require_cook_target(self.repo, COOK_TARGET)
        self.assertIn("-targetplatform=Windows", _cook_flags())
        self.assertIn("Linux", host.build_editor(self.repo, "VoyageEditor", self.repo / "Voyage.uproject"))

    def test_project_copy_preserves_sources_and_rebases_only_owned_dependencies(self):
        import json
        project = self.mod / "Project"
        (project / "Content").mkdir(parents=True)
        (project / "Intermediate").mkdir()
        (project / "Voyage.uproject").write_bytes(b"{}\r\n")
        (project / "Content/Owned.uasset").write_bytes(b"uncommitted")
        plugin = dict(source="EditorSupport/Test.uplugin",
                      overlays=[dict(source="Source"), dict(source="../../../Shared")])
        (project / "EditorSupport.json").write_text(json.dumps(dict(schema=1, plugins=[plugin])))
        target = self.owner / "copy/Project"
        descriptor = copy_project(self.mod, target)
        self.assertEqual(descriptor.read_bytes(), b"{}\r\n")
        self.assertEqual((target / "Content/Owned.uasset").read_bytes(), b"uncommitted")
        self.assertFalse((target / "Intermediate").exists())
        copied, = json.loads((target / "EditorSupport.json").read_text())["plugins"]
        self.assertEqual(Path(copied["source"]), target / "EditorSupport/Test.uplugin")
        self.assertEqual(Path(copied["overlays"][0]["source"]), target / "EditorSupport/Source")
        self.assertEqual(Path(copied["overlays"][1]["source"]), self.repo / "mods/Shared")
        with self.assertRaises(FileExistsError):
            copy_project(self.mod, target)
        with self.assertRaises(ValueError):
            copy_project(self.mod, self.owner / "../Other/Project")
        (project / "Saved").mkdir()
        with self.assertRaisesRegex(ValueError, "Unexpected maintained"):
            copy_project(self.mod, self.owner / "another")

    def test_primary_assets_join_only_the_consuming_voyage_module(self):
        import json
        from tools.UnrealEditorSupport.project_support import source_tree

        project = self.mod / "Project"
        (project / "Content").mkdir(parents=True)
        (project / "Voyage.uproject").write_text("{}")
        plugins = []
        for owner, module_name in (("Catalogue", "Voyage"), ("Other", "Other")):
            source = project / "EditorSupport" / owner / (owner + ".uplugin")
            module = source.parent / "Source" / module_name
            module.mkdir(parents=True)
            source.write_text(json.dumps({"FileVersion": 3, "Modules": [{"Name": module_name, "Type": "Runtime"}]}))
            plugins.append({"source": source.relative_to(project).as_posix()})
        for header in ("Item", "Skill"):
            path = project / "EditorSupport/Catalogue/Source/Voyage" / (header + ".h")
            path.write_text('#include "VoyagePrimaryAsset.h"\n')
        declaration = project / "EditorSupport.json"
        declaration.write_text(json.dumps({"schema": 1, "plugins": plugins}))
        target = self.owner / "copy/Project"
        with patch("tools.voyage_tools.project.editor_source", return_value="// profile") as render:
            from types import SimpleNamespace
            copy_project(self.mod, target, game=SimpleNamespace(steam_build_id="123"))
            render.assert_called_once_with("123")
        catalogue, other = json.loads((target / "EditorSupport.json").read_text())["plugins"]
        self.assertNotIn("overlays", other)
        self.assertEqual(len(catalogue["overlays"]), 2)
        _, files = source_tree(Path(catalogue["source"]), catalogue["overlays"])
        self.assertIn("Source/Voyage/VoyagePrimaryProfile.inl", files)
        for ext in ("h", "cpp"):
            name = f"Source/Voyage/VoyagePrimaryAsset.{ext}"
            self.assertIn(name, files)
            self.assertFalse((project / "EditorSupport/Catalogue" / name).exists())
        self.assertEqual(json.loads(declaration.read_text())["plugins"], plugins)

    def test_missing_header_is_staged_before_selecting_primary_asset_support(self):
        import json
        from types import SimpleNamespace
        from ..declarations import DeclarationPlan, HEADER

        project = self.mod / "Project"
        (project / HEADER.parent).mkdir(parents=True)
        (project / "Content").mkdir()
        descriptor = project / "Voyage.uproject"
        descriptor.write_text("{}")
        plugin = {"source": "EditorSupport/Test.uplugin"}
        (project / "EditorSupport.json").write_text(json.dumps({"schema": 1, "plugins": [plugin]}))
        (project / plugin["source"]).write_text("{}")
        plan = DeclarationPlan(descriptor, "123", {HEADER: None}, {HEADER: b'#include "VoyagePrimaryAsset.h"\n'})
        target = self.owner / "restored/Project"
        with patch("tools.voyage_tools.project.editor_source", return_value="// profile"):
            copy_project(self.mod, target, game=SimpleNamespace(steam_build_id="123"), declarations=plan)
        self.assertTrue((target / "Intermediate/VoyagePrimaryAssets/VoyagePrimaryProfile.inl").is_file())
        self.assertFalse((project / HEADER).exists())

    def test_missing_path_examples_are_usable_and_specific_to_the_build(self):
        config = self.repo / CONFIG
        for engine in (False, True):
            with patch.object(ToolPaths, "load", return_value=ToolPaths.load(self.repo)):
                with self.assertRaises(ValueError) as failure:
                    BuildOptions().load_paths(needs_engine=engine)
            message = str(failure.exception)
            self.assertIn(str(config), message)
            example = message[message.index("[paths]"):]
            expected = {"game_root", "engine_root"} if engine else {"game_root"}
            self.assertEqual(set(tomllib.loads(example)["paths"]), expected)
            self.assertFalse(config.exists())

        config.write_text("[paths]\ngame_root = 'My Game'\n", encoding="utf-8")
        with patch.object(ToolPaths, "load", return_value=ToolPaths.load(self.repo)):
            with self.assertRaises(ValueError) as failure:
                BuildOptions().load_paths(needs_engine=True)
            message = str(failure.exception)
            self.assertNotIn("game_root", message)
            self.assertNotIn("[paths]", message.splitlines())
            self.assertIn("engine_root =", message)
            paths = BuildOptions(engine_root=Path("UE")).load_paths(needs_engine=True)
            self.assertEqual(paths.require("game_root"), self.repo / "My Game")

    def test_paths_are_local_to_each_checkout_and_override_is_per_call(self):
        config = self.repo / CONFIG
        empty = ToolPaths.load(self.repo)
        with self.assertRaisesRegex(ValueError, CONFIG):
            empty.require("game_root")
        config.write_text("[paths]\ngame_root = 'Game Files'\n", encoding="utf-8")
        paths = ToolPaths.load(self.repo)
        self.assertEqual(paths.require("game_root", override=self.mod), self.mod)
        self.assertEqual(paths.require("game_root"), self.repo / "Game Files")
        self.assertEqual(empty.require("game_root", override=Path("alt")), self.repo / "alt")
        for invalid in ("[paths]\ngame_root = 7", "[paths]\ngame_root = ''", "[path]", "["):
            config.write_text(invalid, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, CONFIG):
                ToolPaths.load(self.repo)

    def test_only_scratch_is_removed_and_existing_run_cannot_be_reused(self):
        with self.build(Path("Tmp/Example/nested/run")) as run:
            self.assertEqual(run.version, "V1")
            self.assertFalse(run.output.exists())
            run.output.mkdir()
            (run.output / "result").touch()
            (run.stage / "temporary").touch()
        self.assertFalse(run.stage.parent.exists())
        with self.assertRaises(FileExistsError), self.build(run.root):
            self.fail("Reused a build directory")
        self.assertTrue((run.output / "result").is_file())

    def test_failure_keeps_diagnostics_and_reports_the_run(self):
        with self.assertRaises(RuntimeError) as failure, self.build() as run:
            (run.stage / "diagnostic").touch()
            raise RuntimeError("Packaging failed")
        self.assertIn(str(run.root), failure.exception.__notes__[0])
        self.assertTrue((run.stage / "diagnostic").is_file())

    def test_rejects_invalid_version_before_creating_the_run(self):
        for value in ("", "03", "-1", "1.0", "V3"):
            self.version.write_text(value, encoding="utf-8")
            with self.assertRaises(ValueError), self.build():
                self.fail("Accepted an invalid version")
        self.assertFalse(self.owner.exists())

    def test_rejects_escapes_before_creating_directories(self):
        for root in (self.owner, self.owner / "../other", self.repo / "Tmp/Example2/run"):
            with self.assertRaises(ValueError), self.build(root):
                self.fail("Accepted a foreign output path")
        self.assertFalse((self.repo / "Tmp").exists())

    def test_rejects_redirected_output_and_redirected_cleanup(self):
        def link(path):
            if os.name == "nt":
                import _winapi
                _winapi.CreateJunction(str(self.mod), str(path))
            else:
                path.symlink_to(self.mod, target_is_directory=True)

        self.owner.mkdir(parents=True)
        link(self.owner / "redirect")
        with self.assertRaisesRegex(ValueError, "Linked"), self.build(self.owner / "redirect/run"):
            self.fail("Created a run through a link")
        self.assertFalse((self.mod / "run").exists())
        with self.assertRaisesRegex(ValueError, "Linked"), self.build() as run:
            link(run.stage / "redirect")
        self.assertTrue(self.version.is_file())
        self.assertTrue(run.stage.is_dir())
