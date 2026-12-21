"""Prepare external Voyage build tools without starting the game or editor."""

from contextlib import contextmanager
from datetime import UTC, datetime
from importlib import metadata
from importlib.machinery import PathFinder
from importlib.util import find_spec
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
from xml.etree import ElementTree as ET

from tools.python_packages import local_packages, use_local_packages
from tools.unreal_coordination import try_lock
from tools.UnrealEditorSupport.host import current_host
from tools.voyage_save import ENGINE_OODLE

from . import viewer_assets
from .assets import BCL_MEMORY, CUE_ORIGIN, CUE_UPSTREAM, cue_bundle
from .build import _check_path, _check_tree
from .inspection import load_coreclr
from .native import BIN, executable_name, published_binary, read, write
from .package_header import LIBRARY as HEADER_LIBRARY, MANIFEST as HEADER_MANIFEST, published_header_library
from .paths import REPO, ToolPaths


# Input revisions for Git. Never build a moving default branch or patch a developer checkout.
RETOC_ORIGIN = "https://github.com/ihsoft/retoc.git"
RETOC_UPSTREAM = "https://github.com/trumank/retoc.git"
RETOC_REF = "refs/tags/v0.1.5-rc4"
# UE 5.8 reader and public glTF mesh/material builders.
CUE_REF = "3cebac1524a06d2df1dd0655ad06663845025ec8"
CUE_BASE = "90b49aa7e6e350efc5cc031fff69d8d06fbf9592"


_RUST_MANIFESTS = {"retoc": HEADER_MANIFEST, "retoc-cli": "retoc.manifest.json"}
_TARGETS = {"retoc": (HEADER_LIBRARY, HEADER_MANIFEST),
            "retoc-cli": (executable_name("retoc"), "retoc.manifest.json"),
            "cue4parse": ("CUE4Parse",), "viewer": (viewer_assets.BUNDLE,)}


def require_build_tools() -> None:
    """Report incomplete setup before allocating a build or waiting for Unreal."""
    use_local_packages()
    missing = [name for name in ("psutil", "pythonnet") if find_spec(name) is None]
    try:
        cue_bundle(BIN / "CUE4Parse")
    except (FileNotFoundError, ValueError, KeyError, TypeError, AttributeError):
        missing.append("CUE4Parse")
    if missing:
        raise RuntimeError(
            f"Missing or invalid build dependencies: {', '.join(missing)}.\n"
            "From the repository root, run the following command, then retry the build.\n"
            "python -m tools.voyage_tools.prepare")


def _run(work: Path, *args, env=None, timeout=None) -> str:
    try:
        result = subprocess.run(args, cwd=work, env=env, timeout=timeout, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    except FileNotFoundError as error:
        raise RuntimeError(f"Required program not found: {args[0]}") from error
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(f"{args[0]} {args[1]} did not finish in {timeout}s") from error
    if result.returncode:
        log = work / "failure.log"
        log.write_text(result.stdout, encoding="utf-8")
        raise RuntimeError(f"{args[0]} {args[1]} failed ({result.returncode}). See {log}\n{result.stdout.strip()[-900:]}")
    return result.stdout.strip()


def _local_revision(work, repo, origin, upstream):
    """Resolve HEAD once. Build only tracked content from that exact commit."""
    def git(*args):
        return _run(work, "git", "-c", f"safe.directory={repo.as_posix()}", "--no-optional-locks",
                    "-C", repo, *args)

    if (git("remote", "get-url", "origin") != origin or
            git("remote", "get-url", "upstream") != upstream):
        raise ValueError(f"Expected {origin} and {upstream} as origin and upstream in {repo}")
    revision = git("rev-parse", "HEAD")
    if git("status", "--porcelain", "-uno"):
        raise ValueError(f"Tracked changes in {repo}. Commit or set them aside before publication.")
    base = git("merge-base", revision, "upstream/master") if origin == CUE_ORIGIN else None
    return revision, base


def _checkout(folder: Path, origin: str, upstream: str, revision: str, *, local=None):
    """Use a private checkout so updates never disturb local fork work or consume untracked files."""
    folder.mkdir()
    _run(folder, "git", "init", "--quiet")
    _run(folder, "git", "remote", "add", "origin", origin)
    _run(folder, "git", "remote", "add", "upstream", upstream)
    for name, url in (("origin", origin), ("upstream", upstream)):
        if _run(folder, "git", "remote", "get-url", name) != url:
            raise RuntimeError(f"Unexpected {name} URL for {folder.name}")
    options = ("-c", f"safe.directory={local.as_posix()}") if local else ()
    _run(folder, "git", *options, "fetch", "--quiet", "--no-tags", "--depth=1", local or "origin", revision)
    _run(folder, "git", "checkout", "--quiet", "--detach", "FETCH_HEAD")
    if _run(folder, "git", "status", "--porcelain"):
        raise RuntimeError(f"Unexpected changes in fresh {folder.name} checkout")


@contextmanager
def _replace(pairs, backup: Path):
    """Publish only staged entries, restoring the entire selection if validation fails."""
    backup.mkdir()
    saved, installed = [], []
    try:
        for source, target in pairs:
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                old = backup / target.name
                target.rename(old)
                saved.append((old, target))
            source.rename(target)
            installed.append((target, source))
        yield
    except BaseException:
        for target, source in reversed(installed):
            target.rename(source)
        for old, target in reversed(saved):
            old.rename(target)
        raise
    else:
        shutil.rmtree(backup)


def _python_packages(work: Path, group="inspection"):
    folder = local_packages(group)
    _check_path(REPO, folder)
    requirements = Path(__file__).with_name(f"requirements-{group}.txt")
    files = [requirements]
    if group == "inspection":
        files.append(requirements.parents[1] / "requirements-processes.txt")
    pins = [line.split("==") for path in files
            for line in path.read_text(encoding="utf-8").splitlines() if "==" in line]

    def matches(directory):
        path = [str(directory)]
        installed = {dist.name.lower(): dist.version for dist in metadata.distributions(path=path)}
        return all(installed.get(name.lower()) == version and
                   PathFinder.find_spec("PIL" if name == "Pillow" else name, path) is not None
                   for name, version in pins)

    if matches(folder):
        use_local_packages(group)
        return "reused"
    candidate = work / group
    print(f"Installing local Python dependencies for {group}", file=sys.stderr, flush=True)
    _run(work, sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--only-binary=:all:",
         "--target", candidate, "-r", requirements)
    if not matches(candidate):
        raise RuntimeError("pip did not install the requested Voyage Python dependencies")
    _check_tree(folder)
    with _replace([(candidate, folder)], work / f"previous-{group}"):
        use_local_packages(group)
    return "installed"


def _retoc_version(exe, work):
    version = _run(work, exe, "--version", timeout=30)
    if not version.startswith("retoc_cli "):
        raise RuntimeError(f"Unexpected retoc version output: {version}")
    return version


def _build_retoc(work: Path, stage: Path, paths: ToolPaths, targets, *, local=None):
    source = work / "retoc"
    env = os.environ.copy()
    for variable in ("CARGO_HOME", "RUSTUP_HOME"):
        override = paths.optional(variable.lower())
        if override:
            env[variable] = str(override)
    if env.get("CARGO_HOME"):
        env["PATH"] = str(Path(env["CARGO_HOME"]) / "bin") + os.pathsep + env.get("PATH", "")
    cargo = shutil.which("cargo", path=env.get("PATH"))
    if not cargo:
        raise RuntimeError("Install Rust with Cargo on PATH or set [paths].cargo_home in voyage.local.toml")
    revision = _local_revision(work, local, RETOC_ORIGIN, RETOC_UPSTREAM)[0] if local else RETOC_REF
    print(f"Building retoc from {local or revision}", file=sys.stderr, flush=True)
    _checkout(source, RETOC_ORIGIN, RETOC_UPSTREAM, revision, local=local)
    target = work / "target"
    provenance = dict(localSource=bool(local), sourceRef=revision, publishedAtUtc=datetime.now(UTC).isoformat())
    if "retoc-cli" in targets:
        _run(source, cargo, "build", "--release", "--locked", "--package", "retoc_cli",
             "--target-dir", target, env=env)
        exe = stage / executable_name("retoc")
        shutil.copy2(target / "release" / exe.name, exe)
        write(stage / "retoc.manifest.json", dict(kind="Voyage canonical retoc binary", **provenance,
              versionOutput=_retoc_version(exe, work), executableFile=exe.name, executableLength=exe.stat().st_size))
    if "retoc" not in targets:
        return
    # Resolve only the reader's dependencies from a private copy of the fork lock.
    bridge = work / "retoc_header"
    for name in ("Cargo.toml", "lib.rs", "container.rs", "extract.rs",
                 "oodle_loader/Cargo.toml", "oodle_loader/lib.rs"):
        (bridge / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Path(__file__).with_name("retoc_header") / name, bridge / name)
    shutil.copyfile(source / "Cargo.lock", bridge / "Cargo.lock")
    _run(bridge, cargo, "fetch", "--target", "host-tuple", env=env)
    _run(bridge, cargo, "build", "--release", "--frozen", "--target-dir", target, env=env)
    library = stage / HEADER_LIBRARY
    shutil.copy2(target / "release" / HEADER_LIBRARY, library)
    write(stage / HEADER_MANIFEST, dict(kind="Voyage retoc library", **provenance,
          headerLibrary=dict(file=library.name, length=library.stat().st_size, abi=1)))


def _assembly_version(folder: Path):
    from System.Diagnostics import FileVersionInfo
    from System.Reflection import AssemblyName

    try:
        assembly = AssemblyName.GetAssemblyName(str(folder / "CUE4Parse.dll"))
        memory = FileVersionInfo.GetVersionInfo(str(folder / "Microsoft.Bcl.Memory.dll"))
    except Exception as error:
        raise ValueError(f"Cannot read published .NET metadata in {folder}: {error}") from error
    if assembly.Name != "CUE4Parse" or not str(memory.ProductVersion).startswith(BCL_MEMORY + "+"):
        raise ValueError(f"Expected CUE4Parse with Microsoft.Bcl.Memory {BCL_MEMORY} in {folder}")
    return str(assembly.Version)


def _acl_environment(source: Path):
    if os.name != "nt":
        raise RuntimeError("The optional ACL backend currently requires Windows x64")
    cmake = shutil.which("cmake")
    if not cmake:
        vs = Path(os.environ["ProgramFiles"]) / "Microsoft Visual Studio"
        cmake = next(vs.glob("*/*/Common7/IDE/CommonExtensions/Microsoft/CMake/CMake/bin/cmake.exe"), None)
    if not cmake:
        raise RuntimeError("Install CMake and Visual Studio C++ tools to build the ACL backend")
    # The native project detects optional codecs by their populated submodules.
    # Select only the two gitlinks needed for ACL, at the revisions recorded by their parents.
    acl = "CUE4Parse-Natives/ACL/external/acl"
    for parent, child in ((source, acl), (source / acl, "external/rtm")):
        _run(parent, "git", "submodule", "update", "--init", "--depth=1", "--", child)
    return dict(os.environ, PATH=str(Path(cmake).parent) + os.pathsep + os.environ["PATH"])


def _build_cue(work: Path, stage: Path, *, acl, local, revision):
    if not shutil.which("dotnet"):
        raise RuntimeError("Install the .NET 10 SDK and make dotnet available on PATH")
    print("Building CUE4Parse for .NET 10" + (" with ACL" if acl else ""), file=sys.stderr, flush=True)
    source = work / "CUE4Parse"
    _checkout(source, CUE_ORIGIN, CUE_UPSTREAM, revision[0], local=local)
    env = _acl_environment(source) if acl else None
    project = ET.Element("Project", Sdk="Microsoft.NET.Sdk")
    ET.SubElement(ET.SubElement(project, "PropertyGroup"), "TargetFramework").text = "net10.0"
    references = ET.SubElement(project, "ItemGroup")
    ET.SubElement(references, "ProjectReference", Include=str(source / "CUE4Parse/CUE4Parse.csproj"))
    conversion = source / "CUE4Parse-Conversion"
    ET.SubElement(references, "ProjectReference", Include=str(conversion / "CUE4Parse-Conversion.csproj"))
    ET.SubElement(references, "PackageReference", Include="SkiaSharp.NativeAssets.Linux.NoDependencies",
                  Version="2.88.9")
    ET.SubElement(references, "PackageReference", Include="Microsoft.Bcl.Memory", Version=BCL_MEMORY)
    # The host's default compile glob must not include the dependency sources.
    host = work / "host/Cue4ParsePublishHost.csproj"
    host.parent.mkdir()
    ET.ElementTree(project).write(host, encoding="utf-8")
    output = work / "publish"
    _run(host.parent, "dotnet", "publish", host, "-c", "Release", "--no-self-contained",
         f"-p:CUE4PARSE_SKIP_NATIVE={'false' if acl else 'true'}",
         "-p:GeneratePackageOnBuild=false", "-o", output, env=env)
    if acl:
        # The upstream build can succeed even if CMake failed. Probe the staged
        # library out of process to avoid locking it during publication.
        _run(work, sys.executable, "-B", "-c",
             "import ctypes, sys; lib = ctypes.CDLL(sys.argv[1]); "
             "lib.IsFeatureAvailable.restype = ctypes.c_bool; "
             "sys.exit(0 if lib.IsFeatureAvailable(b'ACL') else 'CUE4Parse was built without ACL')",
             output / "CUE4Parse-Natives.dll", timeout=30)
    folder = stage / "CUE4Parse"
    folder.mkdir()
    # pythonnet loads the flat bundle without a .deps.json runtime resolver.
    rid, library = ("win-x64", "libSkiaSharp.dll") if sys.platform == "win32" else ("linux-x64", "libSkiaSharp.so")
    shutil.copy2(output / "runtimes" / rid / "native" / library, folder / library)
    for path in output.iterdir():
        if path.is_file() and not path.name.startswith(host.stem + "."):
            shutil.copy2(path, folder / path.name)
    write(folder / "publish-manifest.json", dict(
        kind="Voyage canonical CUE4Parse bundle", sourceRepository=CUE_ORIGIN, upstreamRepository=CUE_UPSTREAM,
        sourceCommit=revision[0], upstreamBaseCommit=revision[1],
        targetFramework="net10.0", assemblyVersion=_assembly_version(folder), nativeBackend=acl,
        microsoftBclMemoryVersion=BCL_MEMORY, publishedAtUtc=datetime.now(UTC).isoformat(),
        files=[dict(path=p.name, length=p.stat().st_size) for p in sorted(folder.iterdir())]))
    cue_bundle(folder)


def _validate(name: str, folder: Path, work: Path, *, cue_revision=(CUE_REF, CUE_BASE)):
    if name == "retoc-cli":
        exe = published_binary("retoc", folder=folder)
        if _retoc_version(exe, work) != read(folder / "retoc.manifest.json")["versionOutput"]:
            raise ValueError(f"Wrong retoc version: {exe}")
    elif name == "retoc":
        library = published_header_library(folder)
        # Loading it here would lock the file during rollback on Windows.
        _run(work, sys.executable, "-I", "-c",
             "import ctypes, sys; dll = ctypes.CDLL(sys.argv[1]); "
             "dll.voyage_header_v1; dll.voyage_verify_v1; dll.voyage_extract_v1",
             library, timeout=15)
    elif name == "viewer":
        viewer_assets.validate(folder)
    else:
        bundle = cue_bundle(folder / "CUE4Parse")
        manifest = read(bundle / "publish-manifest.json")
        if (manifest["sourceCommit"], manifest["upstreamBaseCommit"]) != cue_revision:
            raise ValueError(f"CUE4Parse revision differs from the selected fork or upstream base: {bundle}")
        native = "libSkiaSharp.dll" if sys.platform == "win32" else "libSkiaSharp.so"
        for dependency in ("CUE4Parse-Conversion.dll", "SharpGLTF.Core.dll", "SharpGLTF.Toolkit.dll",
                           "SkiaSharp.dll", native):
            if not (bundle / dependency).is_file():
                raise ValueError(f"Missing conversion dependency: {bundle / dependency}")
        if _assembly_version(bundle) != manifest["assemblyVersion"]:
            raise ValueError(f"Wrong CUE4Parse assembly version: {bundle}")


def _check_inspection(work, paths):
    from .check_inspection import REVIEWED_BUILDS
    from .game import Game

    if paths.optional("game_root") is None:
        print("Skipping inspection controls: no configured game installation", file=sys.stderr)
        return
    try:
        build = Game.open(paths).steam_build_id
    except FileNotFoundError as error:
        print(f"Skipping inspection controls: {error}", file=sys.stderr)
        return
    if build not in REVIEWED_BUILDS:
        print(f"Skipping inspection controls: review sample for Steam build {build}", file=sys.stderr)
        return
    # An in-process assembly load would lock the new DLL during rollback on Windows.
    # Exclude work/CUE4Parse from Python's namespace packages. It shadows the CLR namespace.
    output = _run(work, sys.executable, "-P", "-B", "-m", "tools.voyage_tools.check_inspection",
                  env=dict(os.environ, PYTHONPATH=str(REPO)), timeout=60)
    print(output, file=sys.stderr)


def _can_reuse(name, work, *, acl):
    try:
        _validate(name, BIN, work)
        if name == "viewer":
            return True
        if name in _RUST_MANIFESTS:
            manifest = read(BIN / _RUST_MANIFESTS[name])
            return not manifest.get("localSource") and manifest.get("sourceRef") == RETOC_REF
        reader = read(BIN / "CUE4Parse/publish-manifest.json")
        return not acl or reader["nativeBackend"]
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, AttributeError):
        return False


def _prepare(work, requested, rebuild, *, acl=False, sources=None, output=None):
    if "viewer" in requested:
        _python_packages(work, "images")
    if set(requested) != {"viewer"}:
        paths = ToolPaths.load()
        _python_packages(work)
    if "cue4parse" in requested:
        load_coreclr()
    stage = work / "bin"
    stage.mkdir()
    result = {}
    local_cue = sources / "CUE4Parse" if sources else None
    cue_revision = (CUE_REF, CUE_BASE)
    if local_cue and "cue4parse" in requested:
        cue_revision = _local_revision(work, local_cue, CUE_ORIGIN, CUE_UPSTREAM)
    for name, files in _TARGETS.items():
        if name not in requested:
            continue
        if not output:
            for filename in files:
                target = BIN / filename
                _check_tree(target)
                if target.exists() and target.is_dir() != (name not in _RUST_MANIFESTS):
                    raise ValueError(f"Unexpected installation target: {target}")
        if not (rebuild or sources or output) and _can_reuse(name, work, acl=acl):
            result[name] = "reused"
            continue
        if name == "viewer":
            viewer_assets.prepare(stage)
        elif name == "cue4parse":
            _build_cue(work, stage, acl=acl, local=local_cue, revision=cue_revision)
        result[name] = "built"
    rust = {name for name in _RUST_MANIFESTS if result.get(name) == "built"}
    if rust:
        _build_retoc(work, stage, paths, rust, local=sources / "retoc" if sources else None)
    if output:
        for name in requested:
            _validate(name, stage, work, cue_revision=cue_revision)
        output.parent.mkdir(parents=True, exist_ok=True)
        stage.rename(output)
        return result
    entries = [(path, BIN / path.name) for path in stage.iterdir()]
    if entries:
        with _replace(entries, work / "previous-tools"):
            for name in requested:
                _validate(name, BIN, work, cue_revision=cue_revision)
            if result.get("cue4parse") == "built":
                _check_inspection(work, paths)
    return result


def _remove_readonly(function, path, error):
    # Git pack files may be read-only. Python 3.11 has no TemporaryDirectory(delete=False).
    if os.name != "nt" or not isinstance(error[1], PermissionError) or not Path(path).is_file():
        raise error[1]
    os.chmod(path, stat.S_IWRITE)
    function(path)


def prepare_tools(*names: str, rebuild: bool = False, acl: bool = False,
                  sources: Path | None = None, output: Path | None = None) -> dict[str, str]:
    """Publish the selected tools, defaulting to CUE4Parse.

    sources selects clean local forks instead of the pinned remote sources.
    output builds a private set under Tmp without replacing shared binaries.
    """
    requested = tuple(dict.fromkeys(names or ("cue4parse",)))
    if requested == ("python",):
        if rebuild or acl or sources or output:
            raise ValueError("Use prepare python alone without native build options")
        with preparation_work() as work:
            return {group: _python_packages(work, group) for group in ("inspection", "images")}
    if acl and "cue4parse" not in requested:
        raise ValueError("The ACL backend requires cue4parse in the requested tools")
    if set(requested) - _TARGETS.keys():
        raise ValueError(f"Unknown Voyage tools: {requested}")
    if set(requested) != {"viewer"}:
        engine = ToolPaths.load().require("engine_root")
        unreal_pak = current_host().unreal_pak(engine)
        if not unreal_pak.is_file():
            raise FileNotFoundError(f"Check engine_root for UE 5.8: {unreal_pak}")
        if "retoc" in requested and not (engine / ENGINE_OODLE).is_file():
            raise FileNotFoundError(f"Missing engine Oodle decoder: {engine / ENGINE_OODLE}")
    if sources is not None:
        sources = Path(sources).resolve(strict=True)
    if output is not None:
        output = Path(os.path.abspath(output))
        if REPO / "Tmp" not in output.parents:
            raise ValueError("Choose a fresh directory below Tmp for private tool builds")
        _check_path(REPO, output)
    with preparation_work() as work:
        if output and output.exists():
            raise FileExistsError(f"Choose a fresh private output directory: {output}")
        return _prepare(work, requested, rebuild, acl=acl, sources=sources, output=output)


@contextmanager
def preparation_work():
    """Serialize tool publication and changes to the shared Python environment."""
    owner = REPO / "Tmp/VoyageTools"
    _check_path(REPO, owner)
    _check_path(REPO, BIN)
    owner.mkdir(parents=True, exist_ok=True)
    lock_path = owner / "prepare.lock"
    _check_path(REPO, lock_path)
    lock = try_lock(lock_path)
    if lock is None:
        raise RuntimeError("Another Voyage tool preparation is running")
    with lock:
        work = Path(tempfile.mkdtemp(prefix="prepare-", dir=owner))
        try:
            yield work
        except BaseException as error:
            error.add_note(f"Tool preparation failed: {work}")
            raise
        shutil.rmtree(work, onerror=_remove_readonly)
