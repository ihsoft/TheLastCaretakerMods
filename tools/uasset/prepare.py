"""Publish tracked snapshots of the two maintained forks as one compatible selection."""

from dataclasses import dataclass
from datetime import UTC, datetime
import os
from pathlib import Path
from zipfile import ZipFile

from tools.voyage_tools.build import _check_path, _check_tree
from tools.voyage_tools.inspection import load_coreclr
from tools.voyage_tools.native import BIN, read, write
from tools.voyage_tools.paths import REPO
from tools.voyage_tools.toolchain import _checkout, _python_packages, _replace, _run, preparation_work
from . import uasset_api_bundle


@dataclass(frozen=True)
class Fork:
    name: str
    revision: str
    base: str

    @property
    def origin(self):
        return f"https://github.com/ihsoft/{self.name}.git"

    @property
    def upstream(self):
        return f"https://github.com/atenfyr/{self.name}.git"

    def metadata(self):
        return dict(sourceRepository=self.origin, sourceCommit=self.revision,
                    upstreamRepository=self.upstream, upstreamBaseCommit=self.base)


API = Fork("UAssetAPI", "09b2faa30d283b4e2cfa9f732ecb362a0fe3ee5f", "3228c1e86261aa08131f7ec0ff1a395f5d0b2a84")
GUI = Fork("UAssetGUI", "6becfa67bca4933e01f2636133dda8b155c6f859", "6b9dcf3daa128cd84a29006ccb29aec72b191939")
GUI_KIND = "Voyage canonical UAssetGUI binary"


def _snapshot(work, fork, target, sources):
    repo = (sources or work).resolve() / fork.name
    if not sources:
        _checkout(repo, fork.origin, fork.upstream, fork.revision)

    def git(*args):
        return _run(work, "git", "-C", repo, *args)

    if (git("remote", "get-url", "origin") != fork.origin or
            git("remote", "get-url", "upstream") != fork.upstream or
            git("rev-parse", "HEAD") != fork.revision or git("status", "--porcelain", "-uno")):
        raise ValueError(f"Expected a clean {fork.name} fork at {fork.revision} with reviewed remotes: {repo}")
    if fork == GUI:
        link = git("ls-tree", fork.revision, "UAssetAPI").split()
        if link != ["160000", "commit", API.revision, "UAssetAPI"]:
            raise ValueError(f"UAssetGUI must reference UAssetAPI {API.revision}, found {link}")

    archive = work / (fork.name + ".zip")
    git("archive", "--format=zip", "-o", archive, fork.revision, "--", fork.name, "README.md", "NOTICE.md", "LICENSE")
    with ZipFile(archive) as bundle:
        bundle.extractall(target)


def _output(path, *, canonical=False):
    path = Path(os.path.abspath(path))
    _check_path(REPO, path)
    if not ((canonical and path == BIN) or REPO / "Tmp" in path.parents):
        raise ValueError(f"Use a dedicated directory below Tmp: {path}")
    return path


def source(output: Path, *, sources=None):
    output = _output(output)
    with preparation_work() as work:
        if output.exists():
            raise FileExistsError(output)
        target = work / "source"
        _snapshot(work, API, target, sources)
        write(target / "compatibility-manifest.json", dict(
            kind="Voyage UE 5.8 UAssetAPI compatibility source", **API.metadata(),
            generatedAtUtc=datetime.now(UTC).isoformat()))
        output.parent.mkdir(parents=True, exist_ok=True)
        target.rename(output)
    return str(output)


def _writer_version(folder: Path) -> str:
    from System.Reflection import AssemblyName

    try:
        assembly = AssemblyName.GetAssemblyName(str(folder / "UAssetAPI.dll"))
    except Exception as error:
        raise ValueError(f"Cannot read published writer metadata in {folder}: {error}") from error
    if assembly.Name != "UAssetAPI":
        raise ValueError(f"Unexpected writer assembly in {folder}")
    return str(assembly.Version)


def _validate(fork, output):
    if fork == API:
        folder = uasset_api_bundle(output / API.name)
        meta = read(folder / "publish-manifest.json")
        if _writer_version(folder) != meta["assemblyVersion"]:
            raise ValueError(f"Wrong UAssetAPI assembly version: {folder}")
    else:
        meta = read(output / "UAssetGUI.manifest.json")
        length = (output / "UAssetGUI.exe").stat().st_size
        if (not length or meta["kind"] != GUI_KIND or meta["executableLength"] != length or
                meta["apiCommit"] != API.revision):
            raise ValueError(f"Invalid UAssetGUI publication: {output}")
    if any(meta.get(k) != v for k, v in fork.metadata().items()):
        raise ValueError(f"Unverified {fork.name} revision at {output}")


def _build(work, stage, fork, source):
    dest = stage / API.name if fork == API else work / "gui-publish"
    project = source / fork.name / (fork.name + ".csproj")
    flags = [] if fork == API else ["-r", "win-x64", "-p:PublishSingleFile=true"]
    _run(work, "dotnet", "publish", project, "-c", "Release", "--no-self-contained",
         "-p:GeneratePackageOnBuild=false", *flags, "-o", dest)
    meta = dict(**fork.metadata(), publishedAtUtc=datetime.now(UTC).isoformat())
    if fork == API:
        write(dest / "publish-manifest.json", dict(
            **meta, kind="Voyage canonical UAssetAPI bundle", targetFramework="net10.0",
            assemblyVersion=_writer_version(dest),
            files=[dict(path=p.name, length=p.stat().st_size) for p in sorted(dest.iterdir()) if p.is_file()]))
    else:
        exe = stage / "UAssetGUI.exe"
        (dest / exe.name).rename(exe)
        write(exe.with_suffix(".manifest.json"), dict(
            **meta, kind=GUI_KIND, apiCommit=API.revision, executableLength=exe.stat().st_size))
    _validate(fork, stage)


def _publish(stage, output, backup, forks):
    for path in stage.iterdir():
        target = output / path.name
        if target.is_dir():
            for item in target.iterdir():
                if not item.is_file() or not (path / item.name).is_file():
                    raise ValueError(f"Refusing to replace an unrelated entry: {item}")
    with _replace([(p, output / p.name) for p in stage.iterdir()], backup):
        for fork in forks:
            _validate(fork, output)


def prepare(selection="api", *, output=BIN, sources=None, rebuild=False):
    forks = {"api": [API], "gui": [GUI], "both": [API, GUI]}[selection]
    if GUI in forks and os.name != "nt":
        raise RuntimeError("UAssetGUI requires Windows x64 with .NET 10 Desktop")
    output = _output(output, canonical=True)
    with preparation_work() as work:
        _python_packages(work)
        if API in forks:
            load_coreclr()
        pending = []
        result = {}
        for fork in forks:
            names = [API.name] if fork == API else ["UAssetGUI.exe", "UAssetGUI.manifest.json"]
            for name in names:
                target = output / name
                _check_tree(target)
                if target.exists() and target.is_dir() != (fork == API):
                    raise ValueError(f"Unexpected publication target: {target}")
            if not rebuild:
                try:
                    _validate(fork, output)
                except (OSError, ValueError, KeyError, TypeError):
                    pass
                else:
                    result[fork.name] = "reused"
                    continue
            pending.append(fork)

        if pending:
            stage = work / "bin"
            stage.mkdir()
            src = work / "source"
            if GUI in pending:
                _snapshot(work, GUI, src, sources)
            _snapshot(work, API, src / API.name, sources)
            for fork in pending:
                _build(work, stage, fork, src / API.name if fork == API else src)
                result[fork.name] = "built"
            _publish(stage, output, work / "previous", forks)
        return result
