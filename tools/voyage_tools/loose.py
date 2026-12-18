"""Read split UE 5.8 cooked packages without mounting the game or scanning a project."""

from dataclasses import dataclass
from pathlib import Path

from .inspection import _decode, _issue, _load_runtime, _strict_read


@dataclass(frozen=True)
class CookedImport:
    name: str
    outer: int


@dataclass(frozen=True)
class CookedExport:
    name: str
    outer: int
    template: int
    data: dict


@dataclass(frozen=True)
class CookedPackage:
    """Detached CUE4Parse data and package tables in their original order."""

    name: str
    names: tuple[str, ...]
    imports: tuple[CookedImport, ...]
    exports: tuple[CookedExport, ...]

    def export(self, name: str) -> CookedExport:
        matches = [row for row in self.exports if row.name == name]
        if len(matches) != 1:
            raise ValueError(f"Expected one {name!r} in {self.name}, found {len(matches)}")
        return matches[0]

    def reference(self, index: int) -> tuple[str, ...]:
        """Follow a signed Unreal package index through its outers. Zero means null."""
        names = []
        seen = set()
        while index:
            if index in seen or not -len(self.imports) <= index <= len(self.exports):
                raise ValueError(f"Invalid object reference {index} in {self.name}")
            seen.add(index)
            row = self.exports[index - 1] if index > 0 else self.imports[-index - 1]
            names.append(row.name)
            index = row.outer
        return tuple(reversed(names))


def _read_exports(package, size):
    from CUE4Parse.UE4.Assets import IPackage
    from Newtonsoft.Json import JsonConvert

    start = package.Summary.TotalHeaderSize
    for row in package.ExportMap:
        offset = row.SerialOffset - start
        if offset < 0 or row.SerialSize < 0 or offset + row.SerialSize > size:
            raise ValueError(f"Export {row.ObjectName} outside .uexp in {package.Name}")

    # CUE4Parse can catch a Kismet error even under strict object serialization.
    # Check the native array because JSON omits an empty, failed script.
    objects = IPackage(package).GetExports()
    for obj in objects:
        code = getattr(obj, "ScriptBytecode", None)
        if code is not None and (not len(code) or str(code[-1].Token) != "EX_EndOfScript"):
            raise ValueError(f"Incomplete bytecode in {package.Name}.{obj.Name}")
    data, _ = _decode(JsonConvert.SerializeObject(objects), package.ExportMapLength)
    return tuple(CookedExport(str(row.ObjectName), row.OuterIndex.Index, row.TemplateIndex.Index, obj)
                 for row, obj in zip(package.ExportMap, data, strict=True))


def read_cooked(header: Path, *, mapping: Path | None = None) -> CookedPackage:
    """Read a cooked header and its .uexp. Unversioned properties require an explicit USMAP."""
    header = Path(header).absolute()
    if header.suffix.lower() not in (".uasset", ".umap"):
        raise ValueError(f"Expected a .uasset or .umap header: {header}")
    payload = header.with_suffix(".uexp")
    for path in (header, payload):
        if not path.is_file():
            raise FileNotFoundError(path)
    if mapping is not None:
        mapping = Path(mapping).resolve(strict=True)

    _load_runtime()
    from CUE4Parse.FileProvider import DefaultFileProvider
    from CUE4Parse.MappingsProvider.Usmap import FileUsmapTypeMappingsProvider
    from CUE4Parse.UE4.Assets import Package
    from CUE4Parse.UE4.Objects.UObject import EPackageFlags, FPackageFileSummary
    from CUE4Parse.UE4.Readers import FByteArchive
    from CUE4Parse.UE4.Versions import EGame, VersionContainer
    from System import Exception as ClrError, StringComparer
    from System.IO import DirectoryInfo, File, SearchOption

    version = VersionContainer(EGame.GAME_UE5_8)
    with _strict_read():
        provider = DefaultFileProvider(DirectoryInfo(str(header.parent)), SearchOption.TopDirectoryOnly,
                                       version, StringComparer.OrdinalIgnoreCase)
        try:
            # Keep the provider empty. The summary owns the virtual name, even in a scratch folder.
            provider.ReadScriptData = True
            content = File.ReadAllBytes(str(header))
            summary = FPackageFileSummary(FByteArchive(header.name, content, version))
            name = summary.PackageName
            if (not summary.PackageFlags.HasFlag(EPackageFlags.PKG_Cooked)
                    or not name or not name.startswith("/") or summary.TotalHeaderSize != len(content)):
                raise ValueError(f"Expected a split cooked package: {header}")
            if summary.PackageFlags.HasFlag(EPackageFlags.PKG_UnversionedProperties):
                if mapping is None:
                    raise ValueError(f"Unversioned properties in {name} require mapping=<matching .usmap>")
                provider.MappingsContainer = FileUsmapTypeMappingsProvider(str(mapping))
            source = FByteArchive(name + header.suffix, content, version)
            body = FByteArchive(name + ".uexp", File.ReadAllBytes(str(payload)), version)
            package = Package(source, body, None, None, provider, True)
            return CookedPackage(name, tuple(row.Name for row in package.NameMap),
                                 tuple(CookedImport(str(row.ObjectName), row.OuterIndex.Index)
                                       for row in package.ImportMap),
                                 _read_exports(package, body.Length))
        except ClrError as exc:
            issue = _issue(str(header), None, exc)
            raise ValueError(f"Cannot read {header}: {issue.detail}") from exc
        finally:
            provider.Dispose()
