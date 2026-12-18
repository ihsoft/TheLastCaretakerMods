"""Build the Voyage jmap pair in isolation, or publish a clean build locally."""

import argparse
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.voyage_tools.native import BIN, write

RUST = Path("R:/Codex/ToolCache/rust-retoc-master")
SOURCE = ROOT / ".tools/jmap"
READER = "voyage_primary_assets.exe"


def build(source, output, cargo_home, rustup_home, *, allow_dirty=False):
    source = source.resolve(strict=True)
    output = output.resolve()
    if output.is_relative_to(source):
        raise ValueError("Build outside the source checkout")
    changes = subprocess.check_output(
        ["git", "-C", source, "status", "--porcelain", "--untracked-files=no"])
    if changes and not allow_dirty:
        raise ValueError("Tracked jmap changes. Use --output-root and --allow-dirty for a local test only.")
    shutil.copytree(source, output, ignore=shutil.ignore_patterns(".git", "target"))
    folder = output / "jmap_dumper/src/bin"
    folder.mkdir(exist_ok=True)
    shutil.copy2(ROOT / "tools/voyage_primary_assets.rs", folder)
    env = dict(os.environ, CARGO_HOME=str(cargo_home.resolve()), RUSTUP_HOME=str(rustup_home.resolve()),
               CARGO_TARGET_DIR=str(output / "target"))
    subprocess.run([cargo_home.resolve() / "bin/cargo.exe", "build", "--release", "--locked",
                    "-p", "jmap_dumper"], cwd=output, env=env, check=True)
    release = output / "target/release"
    exe = release / "jmap_dumper.exe"
    version = subprocess.check_output([exe, "--version"], text=True).strip()
    reader_version = subprocess.check_output([release / READER, "--version"], text=True).strip()
    if not version or reader_version != "voyage_primary_assets 2":
        raise ValueError("Invalid jmap pair")
    manifest = dict(kind="Voyage jmap mappings dumper build", executable=str(exe),
                    versionOutput=version, generatedAtUtc=datetime.now(UTC).isoformat(),
                    fixesAfterRelease=["UE5.6+ UStruct.MinAlignment width",
                                       "Nullable Blueprint property metadata",
                                       "PPTH, EATR and ordered enum aliases"])
    write(output / "build-manifest.json", manifest)
    return manifest


def publish(source, destination, cargo_home, rustup_home):
    destination = destination.resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    reader = destination.with_name(READER)
    if reader == destination:
        raise ValueError("Choose separate reader and dumper names")
    scratch = ROOT / "Tmp/mappings"
    scratch.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=scratch) as work, TemporaryDirectory(dir=destination.parent) as stage:
        info = build(source, Path(work) / "build", cargo_home, rustup_home)
        exe = Path(info["executable"])
        manifest = destination.with_suffix(".manifest.json")
        staged = Path(stage)
        for original, target in ((exe, destination), (exe.with_name(READER), reader)):
            copy = staged / target.name
            shutil.copyfile(original, copy)
            if copy.read_bytes() != original.read_bytes():
                raise OSError(f"Copy failed for {target}")
        write(staged / manifest.name, dict(kind="Voyage canonical jmap mappings dumper",
              fixesAfterRelease=info["fixesAfterRelease"], versionOutput=info["versionOutput"],
              executableFile=destination.name, executableLength=exe.stat().st_size,
              primaryAssetReader=READER, publishedAtUtc=datetime.now(UTC).isoformat()))
        replaced = []
        try:
            for target in (reader, destination, manifest):
                backup = staged / (target.name + ".old")
                if target.exists():
                    shutil.copyfile(target, backup)
                (staged / target.name).replace(target)
                replaced.append((target, backup))
        except OSError:
            for target, backup in reversed(replaced):
                if backup.exists():
                    backup.replace(target)
                else:
                    target.unlink()
            raise
    return dict(Path=str(destination), Length=destination.stat().st_size, Rebuilt=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=SOURCE)
    parser.add_argument("--cargo-home", type=Path, default=RUST / "cargo")
    parser.add_argument("--rustup-home", type=Path, default=RUST / "rustup")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--output-root", type=Path, help="Build only, in a new directory")
    mode.add_argument("--output-path", type=Path, default=BIN / "jmap_dumper.exe")
    parser.add_argument("--allow-dirty", action="store_true")
    args = parser.parse_args()
    if args.allow_dirty and not args.output_root:
        parser.error("--allow-dirty requires --output-root")
    try:
        if args.output_root:
            result = build(args.source_root, args.output_root, args.cargo_home, args.rustup_home,
                           allow_dirty=args.allow_dirty)
        else:
            result = publish(args.source_root, args.output_path, args.cargo_home, args.rustup_home)
        print(json.dumps(result))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"jmap build failed: {error}\n")


if __name__ == "__main__":
    main()
