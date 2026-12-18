"""Publication safety without a network, .NET SDK or Rust toolchain."""

from contextlib import nullcontext
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from .. import DmlMod, PatchMod, toolchain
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
        with (patch.object(toolchain, "_python_packages", side_effect=AssertionError("native dependencies")),
              patch.object(ToolPaths, "load", side_effect=AssertionError("workstation paths")),
              patch.object(toolchain, "_can_reuse", return_value=True)):
            self.assertEqual(toolchain._prepare(work, ("viewer",), False), {"viewer": "reused"})

    def test_unprepared_build_reports_one_command_before_paths_or_unreal(self):
        with (patch.object(toolchain, "BIN", self.bin), patch.object(toolchain, "find_spec", return_value=None),
              patch.object(ToolPaths, "load", side_effect=AssertionError("configuration read too soon"))):
            for mod in (PatchMod.from_stock("Example"), PatchMod("Example"), DmlMod("Example")):
                with self.subTest(mod=type(mod).__name__), self.assertRaises(RuntimeError) as failure:
                    mod.build()
                message = str(failure.exception)
                for dependency in ("psutil", "pythonnet", "retoc", "CUE4Parse"):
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
        def build(work, stage, paths, *, local):
            exe = stage / executable_name("retoc")
            exe.write_bytes(b"retoc")
            (stage / toolchain.HEADER_LIBRARY).write_bytes(b"codec")
            write(stage / "retoc.manifest.json", dict(kind="Voyage canonical retoc binary",
                  headerLibrary=dict(file=toolchain.HEADER_LIBRARY, length=5, abi=1),
                  versionOutput=version, executableFile=exe.name, executableLength=5))

        with (patch.object(toolchain, "BIN", self.bin), patch.object(toolchain, "_python_packages"),
              patch.object(toolchain, "_run", return_value=version) as run,
              patch.object(toolchain, "_build_retoc", side_effect=build) as compiler,
              patch.object(ToolPaths, "load", return_value=ToolPaths(self.root, {}))):
            for i, expected in enumerate(("built", "reused", "built", "built")):
                work = self.root / f"work{i}"
                work.mkdir()
                if i == 2:
                    (self.bin / executable_name("retoc")).write_bytes(b"bad")
                if i == 3:
                    (self.bin / toolchain.HEADER_LIBRARY).unlink()
                self.assertEqual(toolchain._prepare(work, ("retoc",), False), {"retoc": expected})
            self.assertEqual(compiler.call_count, 3)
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
            self.assertIn("--locked" if work == source else "--offline", args)
            self.assertEqual((work / "Cargo.lock").read_text(), "pinned")
            self.assertEqual(env["RUSTUP_HOME"], str(paths.require("rustup_home")))
            self.assertEqual(env["PATH"].split(toolchain.os.pathsep)[0], str(cargo / "bin"))
            filename = executable_name("retoc") if work == source else toolchain.HEADER_LIBRARY
            exe = Path(args[-1]) / "release" / filename
            exe.parent.mkdir(parents=True, exist_ok=True)
            exe.write_bytes(b"test")

        # Rewriting the real environment loses empty Git config values on Windows.
        env = dict(toolchain.os.environ, CARGO_HOME=str(cargo))
        with (patch.object(toolchain.os, "environ", env),
              patch.object(toolchain.shutil, "which", return_value="cargo"),
              patch.object(toolchain, "_checkout"), patch.object(toolchain, "_run", side_effect=run),
              patch.object(toolchain, "_retoc_version", return_value="retoc_cli test")):
            toolchain._build_retoc(self.root, stage, paths)
        self.assertTrue((stage / executable_name("retoc")).exists())
        self.assertEqual(toolchain.published_header_library(stage), stage / toolchain.HEADER_LIBRARY)

    def test_private_selection_uses_staged_reader_even_when_exporter_requested_first(self):
        output = self.root / "candidate"
        (self.bin / "keep").write_text("installed")

        def build_reader(work, stage, **kwargs):
            (stage / "CUE4Parse").mkdir()
            (stage / "CUE4Parse/marker").write_text("candidate")

        def build_exporter(work, stage, name, reader, **kwargs):
            self.assertEqual((reader / "marker").read_text(), "candidate")
            (stage / toolchain.EXPORTERS[name]).mkdir()

        with (patch.object(toolchain, "BIN", self.bin), patch.object(toolchain, "_python_packages"),
              patch.object(toolchain, "preparation_work", return_value=nullcontext(self.root)),
              patch.object(toolchain, "load_coreclr"), patch.object(toolchain, "_validate"),
              patch.object(toolchain, "cue_bundle", side_effect=lambda path: path),
              patch.object(toolchain, "_build_cue", side_effect=build_reader),
              patch.object(toolchain, "_build_exporter", side_effect=build_exporter),
              patch.object(toolchain, "_check_inspection") as check):
            result = toolchain.prepare_tools("model", "cue4parse", output=output)
            self.assertEqual(result, {"cue4parse": "built", "model": "built"})
            self.assertEqual({p.name for p in output.iterdir()}, {"CUE4Parse", "VoyageModelExporter"})
            self.assertEqual(list(self.bin.iterdir()), [self.bin / "keep"])
            check.assert_not_called()
            with self.assertRaises(FileExistsError):
                toolchain.prepare_tools("model", output=output)

    def test_conversion_must_match_reader_before_compiling(self):
        reader = self.bin / "CUE4Parse"
        reader.mkdir()
        write(reader / "publish-manifest.json", dict(sourceCommit=toolchain.CUE_REF))
        with (patch.object(toolchain, "_local_revision", return_value=("other", "base")),
              patch.object(toolchain, "_checkout") as checkout,
              self.assertRaisesRegex(ValueError, "Prepare cue4parse and model together")):
            toolchain._build_exporter(self.root, self.bin, "model", reader, local=self.root / "fork")
        checkout.assert_not_called()

    def test_dirty_checkout_is_rejected_before_build(self):
        with (patch.object(toolchain, "_run", side_effect=[
                toolchain.RETOC_ORIGIN, toolchain.RETOC_UPSTREAM, "head", "M Cargo.toml"]),
              self.assertRaisesRegex(ValueError, "Tracked changes")):
            toolchain._local_revision(self.root, self.root, toolchain.RETOC_ORIGIN, toolchain.RETOC_UPSTREAM)

    def test_exporter_reuse_checks_reader_and_nested_native_dependencies(self):
        bundle = self.bin / "VoyageModelExporter"
        (bundle / "runtimes").mkdir(parents=True)
        names = [executable_name(bundle.name), bundle.name + ".dll", bundle.name + ".runtimeconfig.json",
                 "CUE4Parse.dll", "runtimes/native"]
        for name in names:
            (bundle / name).write_bytes(b"ok")
        write(bundle / "publish-manifest.json", dict(kind=bundle.name, cueCommit="one", nativeBackend=False,
              files=[dict(path=name, length=2) for name in names]))
        reader = self.bin / "CUE4Parse"
        reader.mkdir()
        with patch.object(toolchain, "BIN", self.bin):
            for revision, native, reuse in [("two", False, False), ("one", True, False), ("one", False, True)]:
                write(reader / "publish-manifest.json", dict(sourceCommit=revision, nativeBackend=native))
                self.assertEqual(toolchain._can_reuse("model", self.root, acl=False), reuse)
            (bundle / "runtimes/native").write_bytes(b"truncated")
            with self.assertRaisesRegex(ValueError, "prepare model"):
                toolchain.published_exporter("model", folder=self.bin)
