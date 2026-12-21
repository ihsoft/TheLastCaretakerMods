"""UE 5.8 container operations backed by the published retoc tools."""

import ctypes
import json
from pathlib import Path
import re

from tools.voyage_save import ENGINE_OODLE

from .native import published_binary, run_tool
from .package_header import published_header_library
from .paths import ToolPaths


def verified_packages(container: Path, compare: Path | None = None) -> list[str]:
    """Read every chunk and return package paths from the same mounted container."""
    engine = ToolPaths.load().require("engine_root")
    decoder = (engine / ENGINE_OODLE).resolve(strict=True)
    library = ctypes.CDLL(str(published_header_library()))
    try:
        verify = library.voyage_verify_v1
    except AttributeError as error:
        raise ValueError("Update the reader with python -m tools.voyage_tools.prepare retoc") from error
    receive = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_size_t)
    verify.argtypes = [ctypes.c_char_p, ctypes.c_size_t, receive]
    verify.restype = ctypes.c_bool
    request = json.dumps([str(container), str(decoder), str(compare) if compare else None]).encode()
    result = []
    ok = verify(request, len(request), receive(lambda p, n: result.append(ctypes.string_at(p, n))))
    data, = result
    if not ok:
        raise ValueError(f"Cannot verify {container}: {data.decode('utf-8')}")
    return json.loads(data)


def _run(log: Path, *args, binary=None) -> str:
    return run_tool(log, binary or published_binary("retoc"), *args)


def extract_package(log: Path, containers: list[Path], package: str, output: Path) -> None:
    from .assets import stock_path
    extract_path(log, containers, stock_path(package), output)


def extract_path(log: Path, containers: list[Path], path: str, output: Path, *,
                 binary=None, version="UE5_8") -> Path:
    """Convert one exact mounted header, including its bulk files and ScriptObjects."""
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
