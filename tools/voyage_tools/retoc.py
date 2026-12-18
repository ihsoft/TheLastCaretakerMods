"""UE 5.8 container operations backed by the published retoc CLI."""

from pathlib import Path
import re

from .native import published_binary, run_tool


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


def extract_script_objects(log: Path, container: Path, output: Path) -> Path:
    output.mkdir(parents=True)
    _run(log, "to-legacy", "--version", "UE5_8", "--no-assets", "--no-shaders", container, output)
    files = [path for path in output.rglob("*") if path.is_file()]
    if len(files) != 1 or files[0].name != "scriptobjects.bin" or not files[0].stat().st_size:
        raise ValueError(f"Invalid script object extraction: {output}")
    return files[0]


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
