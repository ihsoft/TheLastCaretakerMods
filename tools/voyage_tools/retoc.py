"""UE 5.8 container operations backed by the published retoc tools."""

import ctypes
import json
from pathlib import Path
import re

from tools.runtime.commands import run_tool
from tools.runtime.oodle import ENGINE_OODLE

from .native import published_binary
from .package_header import published_header_library
from .paths import ToolPaths


def _reader(symbol, receive):
    engine = ToolPaths.load().require("engine_root")
    decoder = (engine / ENGINE_OODLE).resolve(strict=True)
    library = ctypes.CDLL(str(published_header_library()))
    try:
        function = getattr(library, symbol)
    except AttributeError as error:
        raise ValueError("Update the reader with python -m tools.voyage_tools.prepare retoc") from error
    function.argtypes = [ctypes.c_char_p, ctypes.c_size_t, receive]
    function.restype = ctypes.c_bool
    return function, decoder


def verified_packages(container: Path, compare: Path | None = None) -> list[str]:
    """Read every chunk and return package paths from the same mounted container."""
    receive = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_size_t)
    verify, decoder = _reader("voyage_verify_v1", receive)
    request = json.dumps([str(container), str(decoder), str(compare) if compare else None]).encode()
    result = []
    ok = verify(request, len(request), receive(lambda p, n: result.append(ctypes.string_at(p, n))))
    data, = result
    if not ok:
        raise ValueError(f"Cannot verify {container}: {data.decode('utf-8')}")
    return json.loads(data)


def _run(log: Path, *args, binary=None) -> str:
    return run_tool(log, binary or published_binary("retoc"), *args).stdout


def _convert(containers, paths):
    receive = ctypes.CFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_size_t,
                               ctypes.c_void_p, ctypes.c_size_t)
    extract, decoder = _reader("voyage_extract_v1", receive)
    request = json.dumps([list(map(str, containers)), str(decoder), paths]).encode()
    files = {}
    errors = []

    @receive
    def copy(name, length, data, size):
        # ctypes cannot propagate exceptions through a native callback.
        try:
            if not length:
                raise ValueError(ctypes.string_at(data, size).decode("utf-8"))
            path = ctypes.string_at(name, length).decode("utf-8")
            if path in files:
                raise ValueError(f"Duplicate output {path}")
            files[path] = ctypes.string_at(data, size)
            return True
        except BaseException as error:
            errors.append(error)
            return False

    ok = extract(request, len(request), copy)
    if errors:
        raise errors[0]
    if not ok:
        raise ValueError(f"Extraction failed for {paths}")
    return files


def extract_paths(containers: list[Path], outputs: dict[str, Path]) -> None:
    """Convert one batch with shared imports. Publish only the requested split packages."""
    paths = list(outputs)
    if not containers or not paths or len(set(map(str.casefold, paths))) != len(paths):
        raise ValueError("Expected mounted containers and distinct package paths")
    allowed = set()
    required = {"scriptobjects.bin"}
    for path, folder in outputs.items():
        if (not path.endswith((".uasset", ".umap")) or "/" not in path
                or any(part in ("", ".", "..") or ":" in part or "\\" in part or "\0" in part
                       for part in path.split("/"))):
            raise ValueError(f"Expected a mounted package path: {path}")
        if folder.exists() or folder.is_symlink():
            raise FileExistsError(folder)
        stem = path.rsplit(".", 1)[0]
        required.update((path, stem + ".uexp"))
        allowed.update(stem + ext for ext in (".ubulk", ".uptnl", ".m.ubulk"))
    files = _convert(containers, paths)
    unexpected = files.keys() - required - allowed
    missing = {p for p in required if not files.get(p)}
    if missing or unexpected:
        raise ValueError(f"Invalid split packages: missing {sorted(missing)}, unexpected {sorted(unexpected)}")
    for path, folder in outputs.items():
        header = folder / path
        folder.mkdir(parents=True, exist_ok=False)
        header.parent.mkdir(parents=True)
        header.write_bytes(files[path])
        for ext in (".uexp", ".ubulk", ".uptnl", ".m.ubulk"):
            name = path.rsplit(".", 1)[0] + ext
            if name in files:
                header.with_suffix(ext).write_bytes(files[name])
        (folder / "scriptobjects.bin").write_bytes(files["scriptobjects.bin"])


def extract_cli(log: Path, containers: list[Path], path: str, output: Path, *,
                binary: Path, version: str) -> Path:
    """Exercise the external CLI for fork compatibility controls only."""
    if not containers or not path.endswith((".uasset", ".umap")) or any(
            part in ("", ".", "..") or ":" in part or "\\" in part for part in path.split("/")):
        raise ValueError(f"Expected a mounted package path: {path}")
    # retoc takes a substring. Include the mount root and extension to exclude
    # same-named assets in another mount and longer names such as BP_X_Child.
    selection = [arg for source in containers for arg in ("--include-container", source)]
    _run(log, "to-legacy", "--version", version, "--filter", path,
         "--no-shaders", *selection, containers[0].parent, output, binary=binary)
    header = output / path
    headers = [p for p in output.rglob("*") if p.suffix in (".uasset", ".umap")]
    if headers != [header] or not all(p.is_file() and p.stat().st_size
                                      for p in (header, header.with_suffix(".uexp"))):
        raise ValueError(f"Expected only {path} and its export stream in {output}")
    return header


def encode(log: Path, stage: Path, container: Path, *, binary=None) -> None:
    _run(log, "to-zen", "--version", "UE5_8", stage, container, binary=binary)
    for ext in (".pak", ".ucas", ".utoc"):
        if not container.with_suffix(ext).stat().st_size:
            raise ValueError(f"Empty companion {ext} for {container}")


def verify(log: Path, container: Path) -> None:
    if _run(log, "verify", container).strip() != "verified":
        raise ValueError(f"Container did not verify: {container}")


def list_packages(log: Path, container: Path) -> list[str]:
    """Return mounted paths, preserving duplicates so callers can reject them."""
    entries = []
    for row in _run(log, "list", "--path", container).splitlines():
        match = re.fullmatch(r".*?\s+[0-9a-fA-F]{22,24}\s+(\w+)\s+(.+?)\s*", row)
        if not match:
            raise ValueError(f"Unknown container row: {row}")
        if match[1] == "ExportBundleData":
            entries.append(match[2].replace("\\", "/").removeprefix("../../../"))
    return entries
