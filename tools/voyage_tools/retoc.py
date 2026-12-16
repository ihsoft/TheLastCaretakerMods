"""UE 5.8 container operations backed by the published retoc CLI."""

from pathlib import Path
import re

from .native import published_binary, run_tool


def _run(log: Path, *args) -> str:
    return run_tool(log, published_binary("retoc"), *args)


def extract_package(log: Path, containers: list[Path], package: str, output: Path) -> None:
    """Limit lookup to the stock mounts selected by the asset reader."""
    from .assets import stock_path
    if not containers:
        raise ValueError("Expected stock containers")
    relative = stock_path(package).split("/Content/", 1)[1].removesuffix(".uasset")
    selection = [arg for path in containers for arg in ("--include-container", path)]
    _run(log, "to-legacy", "--version", "UE5_8", "--filter", relative,
         "--no-shaders", *selection, containers[0].parent, output)


def extract_script_objects(log: Path, container: Path, output: Path) -> Path:
    output.mkdir(parents=True)
    _run(log, "to-legacy", "--version", "UE5_8", "--no-assets", "--no-shaders", container, output)
    files = [path for path in output.rglob("*") if path.is_file()]
    if len(files) != 1 or files[0].name != "scriptobjects.bin" or not files[0].stat().st_size:
        raise ValueError(f"Invalid script object extraction: {output}")
    return files[0]


def encode(log: Path, stage: Path, container: Path) -> None:
    _run(log, "to-zen", "--version", "UE5_8", stage, container)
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
