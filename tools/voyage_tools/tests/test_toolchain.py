"""Publication safety without a network, .NET SDK or Rust toolchain."""

from contextlib import nullcontext
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from .. import LogicMod, PatchMod, toolchain
from ..native import executable_name, write
from ..paths import REPO, ToolPaths


class ToolchainTests(unittest.TestCase):
    def setUp(self):
        owner = REPO / "Tmp/VoyageTools"
        owner.mkdir(parents=True, exist_ok=True)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=owner)))
        self.bin = self.root / "installed"
        self.bin.mkdir()

    def test_viewer_preparation_does_not_require_game_or_native_build_tools(self):
        work = self.root / "viewer"
        work.mkdir()
        with (patch.object(toolchain, "_python_packages") as packages,
              patch.object(ToolPaths, "load", side_effect=AssertionError("workstation paths")),
              patch.object(toolchain, "_can_reuse", return_value=True)):
            self.assertEqual(toolchain._prepare(work, ("viewer",), False), {"viewer": "reused"})
            packages.assert_called_once_with(work, "images")

    def test_python_only_prepares_both_groups_without_engine_or_native_tools(self):
        with (patch.object(ToolPaths, "load", side_effect=AssertionError("workstation paths")),
              patch.object(toolchain, "preparation_work", return_value=nullcontext(self.root)),
              patch.object(toolchain, "_python_packages", side_effect=["reused", "installed"]) as packages):
            self.assertEqual(toolchain.prepare_tools("python"), {"inspection": "reused", "images": "installed"})
            self.assertEqual([call.args for call in packages.call_args_list],
                             [(self.root, "inspection"), (self.root, "images")])

    def test_default_setup_does_not_request_rust_tools(self):
        engine = toolchain.current_host().unreal_pak(self.root)
        engine.parent.mkdir(parents=True)
        engine.touch()
        with (patch.object(ToolPaths, "load", return_value=ToolPaths(self.root, {"engine_root": self.root})),
              patch.object(toolchain, "preparation_work", return_value=nullcontext(self.root)),
              patch.object(toolchain, "_prepare") as prepare):
            toolchain.prepare_tools()
            self.assertEqual(prepare.call_args.args[1], ("cue4parse",))

    def test_incomplete_engine_fails_before_preparing_tools(self):
        with (patch.object(ToolPaths, "load", return_value=ToolPaths(self.root, {"engine_root": self.root})),
              self.assertRaisesRegex(FileNotFoundError, "UnrealPak")):
            toolchain.prepare_tools()

    def test_unprepared_build_reports_one_command_before_paths_or_unreal(self):
        with (patch.object(toolchain, "BIN", self.bin), patch.object(toolchain, "find_spec", return_value=None),
              patch.object(ToolPaths, "load", side_effect=AssertionError("configuration read too soon"))):
            for mod in (PatchMod.from_stock("Example"), PatchMod("Example"), LogicMod("Example")):
                with self.subTest(mod=type(mod).__name__), self.assertRaises(RuntimeError) as failure:
                    mod.build()
                message = str(failure.exception)
                self.assertNotIn("retoc", message)
                for dependency in ("psutil", "pythonnet", "CUE4Parse"):
                    self.assertIn(dependency, message)
                self.assertEqual(message.splitlines().count("python -m tools.voyage_tools.prepare"), 1)

    def test_failed_publish_restores_executable_manifest_and_bundle(self):
        stage = self.root / "new"
        for where, version in ((stage, "new"), (self.bin, "old")):
            (where / "CUE4Parse").mkdir(parents=True)
            for rel in ("retoc", "CUE4Parse/CUE4Parse.dll"):
                (where / rel).write_text(version)
        (stage / "retoc.manifest.json").write_text("new")
        entries = [(p, self.bin / p.name) for p in stage.iterdir()]
        with self.assertRaisesRegex(RuntimeError, "invalid bundle"):
            with toolchain._replace(entries, self.root / "backup"):
                self.assertEqual((self.bin / "retoc").read_text(), "new")
                raise RuntimeError("invalid bundle")
        self.assertEqual((self.bin / "retoc").read_text(), "old")
        self.assertEqual((self.bin / "CUE4Parse/CUE4Parse.dll").read_text(), "old")
        self.assertFalse((self.bin / "retoc.manifest.json").exists())

    def test_rejected_reader_restores_previous_bundle(self):
        bundle = self.bin / "CUE4Parse"
        bundle.mkdir()
        (bundle / "marker").write_text("old")

        def build(work, stage, *, acl, local, revision):
            self.assertFalse(acl)
            (stage / "CUE4Parse").mkdir()
            (stage / "CUE4Parse/marker").write_text("new")

        def reject(work, paths):
            self.assertEqual((bundle / "marker").read_text(), "new")
            raise ValueError("hidden export error")

        work = self.root / "work"
        work.mkdir()
        with (patch.object(toolchain, "BIN", self.bin), patch.object(toolchain, "_python_packages"),
              patch.object(toolchain, "load_coreclr"), patch.object(toolchain, "_validate"),
              patch.object(toolchain, "_build_cue", side_effect=build),
              patch.object(toolchain, "_check_inspection", side_effect=reject),
              self.assertRaisesRegex(ValueError, "hidden export error")):
            toolchain._prepare(work, ("cue4parse",), True)
        self.assertEqual((bundle / "marker").read_text(), "old")

    def test_reuse_checks_fork_revision_even_if_assembly_version_is_unchanged(self):
        folder = self.bin / "CUE4Parse"
        folder.mkdir()
        with (patch.object(toolchain, "cue_bundle", return_value=folder),
              patch.object(toolchain, "_assembly_version", return_value="1.2.2.0")):
            write(folder / "publish-manifest.json", dict(sourceCommit="previous",
                  upstreamBaseCommit=toolchain.CUE_BASE, assemblyVersion="1.2.2.0"))
            with self.assertRaisesRegex(ValueError, "revision"):
                toolchain._validate("cue4parse", self.bin, self.root)

    def test_requesting_acl_upgrades_managed_only_and_reuses_an_acl_bundle(self):
        def build(work, stage, *, acl, local, revision):
            self.assertTrue(acl)
            (stage / "CUE4Parse").mkdir()
            write(stage / "CUE4Parse/publish-manifest.json", {"nativeBackend": True})

        (self.bin / "CUE4Parse").mkdir()
        write(self.bin / "CUE4Parse/publish-manifest.json", {"nativeBackend": False})
        with (patch.object(toolchain, "BIN", self.bin), patch.object(toolchain, "_python_packages"),
              patch.object(toolchain, "load_coreclr"), patch.object(toolchain, "_validate"),
              patch.object(toolchain, "_build_cue", side_effect=build) as compile_reader,
              patch.object(toolchain, "_check_inspection") as check):
            for i, (acl, status) in enumerate(((True, "built"), (True, "reused"), (False, "reused"))):
                work = self.root / str(i)
                work.mkdir()
                self.assertEqual(toolchain._prepare(work, ("cue4parse",), False, acl=acl), {"cue4parse": status})
            compile_reader.assert_called_once()
            check.assert_called_once()

    def test_reuse_without_compilers_and_repair_only_invalid_selection(self):
        version = "retoc_cli 0.1.5"
        def build(work, stage, paths, targets, *, local):
            if "retoc-cli" in targets:
                exe = stage / executable_name("retoc")
                exe.write_bytes(b"retoc")
                write(stage / "retoc.manifest.json", dict(kind="Voyage canonical retoc binary",
                      sourceRef=toolchain.RETOC_REF, versionOutput=version, executableFile=exe.name,
                      executableLength=5))
            if "retoc" in targets:
                (stage / toolchain.HEADER_LIBRARY).write_bytes(b"codec")
                write(stage / toolchain.HEADER_MANIFEST, dict(sourceRef=toolchain.RETOC_REF,
                      headerLibrary=dict(file=toolchain.HEADER_LIBRARY, length=5, abi=1)))

        with (patch.object(toolchain, "BIN", self.bin), patch.object(toolchain, "_python_packages"),
              patch.object(toolchain, "_run", return_value=version) as run,
              patch.object(toolchain, "_build_retoc", side_effect=build) as compiler,
              patch.object(ToolPaths, "load", return_value=ToolPaths(self.root, {}))):
            both = ("retoc", "retoc-cli")
            for i, expected in enumerate((("built", "built"), ("reused", "reused"),
                                          ("reused", "built"), ("built", "reused"))):
                work = self.root / f"work{i}"
                work.mkdir()
                if i == 2:
                    (self.bin / executable_name("retoc")).write_bytes(b"bad")
                if i == 3:
                    (self.bin / toolchain.HEADER_LIBRARY).unlink()
                self.assertEqual(toolchain._prepare(work, both, False), dict(zip(both, expected)))
            self.assertEqual([c.args[3] for c in compiler.call_args_list], [set(both), {"retoc-cli"}, {"retoc"}])
            self.assertTrue(all(c.args[-1] in ("--version", self.bin / toolchain.HEADER_LIBRARY)
                                for c in run.call_args_list))

    def test_inherited_cargo_home_and_local_rustup_override(self):
        paths = ToolPaths(self.root, {"rustup_home": self.root / "rustup"})
        cargo = self.root / "cargo-home"
        stage = self.root / "stage"
        stage.mkdir()
        source = self.root / "retoc"
        source.mkdir()
        (source / "Cargo.lock").write_text("pinned")

        def run(work, *args, env):
            self.assertNotEqual(work, source, "Library preparation must not build the CLI workspace")
            self.assertEqual((work / "Cargo.lock").read_text(), "pinned")
            self.assertEqual(env["RUSTUP_HOME"], str(paths.require("rustup_home")))
            self.assertEqual(env["PATH"].split(toolchain.os.pathsep)[0], str(cargo / "bin"))
            if args[1] == "fetch":
                return
            self.assertIn("--frozen", args)
            exe = Path(args[-1]) / "release" / toolchain.HEADER_LIBRARY
            exe.parent.mkdir(parents=True, exist_ok=True)
            exe.write_bytes(b"test")

        # Rewriting the real environment loses empty Git config values on Windows.
        env = dict(toolchain.os.environ, CARGO_HOME=str(cargo))
        with (patch.object(toolchain.os, "environ", env),
              patch.object(toolchain.shutil, "which", return_value="cargo"),
              patch.object(toolchain, "_checkout"), patch.object(toolchain, "_run", side_effect=run),
              patch.object(toolchain, "_retoc_version", return_value="retoc_cli test")):
            toolchain._build_retoc(self.root, stage, paths, {"retoc"})
        self.assertEqual({p.name for p in stage.iterdir()}, {toolchain.HEADER_LIBRARY, toolchain.HEADER_MANIFEST})
        self.assertEqual(toolchain.published_header_library(stage), stage / toolchain.HEADER_LIBRARY)

    def test_reader_without_conversion_is_not_reused_for_export(self):
        folder = self.bin / "CUE4Parse"
        folder.mkdir()
        write(folder / "publish-manifest.json", dict(sourceCommit=toolchain.CUE_REF,
              upstreamBaseCommit=toolchain.CUE_BASE))
        with (patch.object(toolchain, "cue_bundle", return_value=folder),
              self.assertRaisesRegex(ValueError, "CUE4Parse-Conversion")):
            toolchain._validate("cue4parse", self.bin, self.root)

    def test_dirty_checkout_is_rejected_before_build(self):
        with (patch.object(toolchain, "_run", side_effect=[
                toolchain.RETOC_ORIGIN, toolchain.RETOC_UPSTREAM, "head", "M Cargo.toml"]),
              self.assertRaisesRegex(ValueError, "Tracked changes")):
            toolchain._local_revision(self.root, self.root, toolchain.RETOC_ORIGIN, toolchain.RETOC_UPSTREAM)
