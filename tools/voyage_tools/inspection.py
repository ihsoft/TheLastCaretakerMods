"""In-process CUE4Parse sessions for stock assets and isolated mod readback."""

from contextlib import contextmanager
from dataclasses import dataclass
import json
from pathlib import Path, PurePosixPath
import re
from threading import RLock

from tools.python_packages import use_local_packages

from .assets import cue_bundle, mappings, stock_containers, stock_path, virtual_path
from .blueprint_import import _class_path, plan_blueprints
from .native_stubs import NativeStubs
from .native import read
from .paths import REPO


# CUE4Parse's serialization policy is process-wide, even across providers.
_read_lock = RLock()


@dataclass(frozen=True)
class StockSource:
    steam_build_id: str
    mapping: Path
    containers: list[Path]
    cue_commit: str
    acl: bool


def stock_source(game) -> StockSource:
    """Check the published reader and inputs without loading .NET or mounting packages."""
    manifest = read(cue_bundle() / "publish-manifest.json")
    return StockSource(game.steam_build_id, mappings(game.steam_build_id),
                       sorted(stock_containers(game)), manifest["sourceCommit"], manifest["nativeBackend"])


@dataclass(frozen=True)
class ExportIssue:
    ordinal: int | None
    error: str
    detail: str


@dataclass(frozen=True)
class PackageInspection:
    """Detached JSON exports keyed by original zero-based index, including gaps."""

    name: str | None
    declared_exports: int | None
    exports: dict[int, dict]
    issues: tuple[ExportIssue, ...]
    json_bytes: int

    def overrides(self, field: str):
        """Yield serialized values only. Absence, null and zero are different results."""
        for ordinal, obj in self.exports.items():
            fields = obj.get("Properties")
            if fields is None:
                continue
            if not isinstance(fields, dict):
                raise ValueError(f"Unexpected Properties in {self.name} export {ordinal}")
            if field in fields:
                yield ordinal, obj.get("Name"), fields[field]

    @property
    def status(self) -> str:
        if self.issues:
            return "partial" if self.exports else "failed"
        return "ok" if self.exports else "empty"


def _issue(path, ordinal, exc):
    cause = exc
    while getattr(cause, "InnerException", None) is not None:
        cause = cause.InnerException
    if type(cause).__name__ == "OutOfMemoryException":
        raise MemoryError(path) from exc
    message = getattr(exc, "Message", None) or str(exc) or type(exc).__name__
    detail = message.splitlines()[0][:350]
    if cause is not exc:
        detail += " | " + str(cause.Message)[:350]
    return ExportIssue(ordinal, type(cause).__name__, detail)


def _decode(payload, count):
    objects = json.loads(payload)
    if not isinstance(objects, list) or len(objects) != count or not all(isinstance(o, dict) for o in objects):
        raise ValueError(f"Expected {count} export records")
    return objects, len(payload.encode("utf-8"))


@contextmanager
def _strict_read():
    from CUE4Parse import Globals

    with _read_lock:
        old = Globals.FatalObjectSerializationErrors
        try:
            Globals.FatalObjectSerializationErrors = True
            yield
        finally:
            Globals.FatalObjectSerializationErrors = old


def _inspect(provider, file, serialize, errors):
    try:
        package = provider.LoadPackage(file)
        name, count = package.Name, package.ExportMapLength
        if not name or not name.startswith("/"):
            raise ValueError(f"Missing virtual package name: {name!r}")
    except errors as exc:
        return PackageInspection(None, None, {}, (_issue(file.Path, None, exc),), 0)

    try:
        objects, size = _decode(serialize(package.GetExports()), count)
        return PackageInspection(name, count, dict(enumerate(objects)), (), size)
    except errors as exc:
        bulk_issue = _issue(file.Path, None, exc)

    # Enumeration stops at the first bad lazy export. Read each slot under
    # the same strict policy, preserving indices used by object references.
    exports = {}
    issues = []
    size = 0
    for ordinal in range(count):
        try:
            objects, length = _decode(serialize(package.GetExports(ordinal, 1)), 1)
            exports[ordinal] = objects[0]
            size += length
        except errors as exc:
            issues.append(_issue(file.Path, ordinal, exc))
    return PackageInspection(name, count, exports, tuple(issues) or (bulk_issue,), size)


@dataclass(frozen=True)
class InspectedAsset:
    package: str
    objects: list[dict]

    @property
    def parent(self) -> str:
        cls, = (o for o in self.objects if o["Type"] == "BlueprintGeneratedClass")
        return _class_path(cls.get("Super") or cls["SuperStruct"])

    @property
    def defaults(self) -> dict:
        """Only the serialized CDO overrides, without inherited values."""
        cdo, = (o for o in self.objects if "RF_ClassDefaultObject" in o.get("Flags", ""))
        return cdo.get("Properties", {})


def _stock_font_key(folder):
    """Read one explicitly selected local key. Never search other folders."""
    if folder is None:
        raise ValueError("No stock key for a mod font")
    if (not isinstance(folder, str) or not re.fullmatch(r"[\w-][\w. -]*", folder)
            or folder.endswith((".", " ")) or re.fullmatch(r"(?:0[xX])?[a-fA-F0-9]{64}", folder)):
        raise ValueError("Expected one PAK key folder name, not a path or key")
    root = (REPO / "tools/keys").resolve()
    path = root / folder / "key.aes"
    if path.resolve() != path:
        raise ValueError("PAK key folder and file must not redirect to another path")
    if not path.is_file():
        raise ValueError(f"No local PAK key in folder '{folder}'")
    from CUE4Parse.Encryption.Aes import FAesKey

    try:
        return FAesKey(path.read_text(encoding="utf-8-sig").strip())
    except OSError:
        raise ValueError(f"Cannot open PAK key file in folder '{folder}'") from None
    except Exception:
        raise ValueError(f"Invalid PAK key format in folder '{folder}'") from None


def _font_sidecar(file, face_name, versions, game_root, key_folder):
    """UE cooks the face's object name beside its owning package, even for nested faces."""
    if not face_name or any(c in face_name for c in "/\\:"):
        raise ValueError(f"Invalid FontFace name in {file.Path}")
    path = PurePosixPath(file.Path).with_name(face_name + ".ufont")
    if path.is_absolute() or ".." in path.parts or any(c in str(path) for c in "\\:"):
        raise ValueError(f"Invalid font path: {path}")

    if file.Vfs.Files.ContainsKey(str(path)):
        entry = file.Vfs.Files[str(path)]
        if entry.IsEncrypted:
            raise ValueError(f"Encrypted font entry: {path}")
        return bytes(entry.Read())
    if game_root and path.parts[:2] == ("Voyage", "Content"):
        loose = (game_root / path).resolve()
        if loose.is_relative_to(game_root / "Voyage/Content") and loose.is_file():
            return loose.read_bytes()

    pak = Path(file.Vfs.Path).with_suffix(".pak")
    if pak.is_file():
        from CUE4Parse.UE4.Pak import PakFileReader
        from CUE4Parse.UE4.Exceptions import InvalidAesKeyException
        from System import Exception as ClrError, StringComparer

        source = PakFileReader(str(pak), versions)
        try:
            if source.IsEncrypted:
                source.AesKey = _stock_font_key(key_folder)
            source.Mount(StringComparer.OrdinalIgnoreCase)
            if source.Files.ContainsKey(str(path)):
                entry = source.Files[str(path)]
                if entry.IsEncrypted and not source.IsEncrypted:
                    source.AesKey = _stock_font_key(key_folder)
                return bytes(entry.Read())
        except InvalidAesKeyException:
            raise ValueError(f"PAK key in folder '{key_folder}' rejected by {pak.name}") from None
        except ClrError:
            # CUE4Parse can include the key in the exception text.
            raise ValueError(f"Cannot read {path} from {pak.name}. Check the archive and local key.") from None
        finally:
            source.Dispose()
    raise ValueError(f"Missing cooked font: {path}")


class AssetReader:
    def __init__(self, game, provider, sources, mapping, containers, *, cue_commit=None, acl=False, mod_container=None):
        self._game = game
        self.steam_build_id = game.steam_build_id
        self._provider = provider
        self._sources = sources
        self.mapping = mapping
        self.containers = containers
        self.mod_container = mod_container
        self.cue_commit = cue_commit
        self.acl = acl

    def inventory(self) -> set[str]:
        """Enumerate just the requested containers, excluding dependency mounts."""
        if self._provider is None:
            raise RuntimeError("Asset reader is closed")
        paths = {f.Path for source in self._sources for f in source.Files.Values if f.IsUePackage}
        if not paths:
            raise ValueError(f"Empty package inventory: {self.containers}")
        return paths

    def find(self, text: str = "") -> list[str]:
        """Return exact inventory paths in deterministic order without loading exports."""
        needle = text.casefold()
        return sorted(path for path in self.inventory() if needle in path.casefold())

    def resolve(self, package: str) -> str:
        """Accept an inventory path or an extensionless Unreal package name."""
        if self._provider is None:
            raise RuntimeError("Asset reader is closed")
        if not package.startswith("/"):
            return self._file(package).Path
        mount, _, tail = package[1:].partition("/")
        if not mount or not tail:
            raise ValueError(f"Expected an exact Unreal package without extension: {package}")
        root = {"Game": "Voyage/Content", "Engine": "Engine/Content"}.get(mount, f"Voyage/Plugins/{mount}/Content")
        paths = [f"{root}/{tail}.{ext}" for ext in ("uasset", "umap")]
        matches = [p for p in paths if any(source.Files.ContainsKey(p) for source in self._sources)]
        if len(matches) != 1:
            raise ValueError(f"Expected exactly one {package} in {self.containers}. Use find for the mounted path.")
        return self._file(matches[0]).Path

    def extract(self, package: str, output: Path) -> Path:
        """Extract an owned legacy package without requiring readable exports or a USMAP."""
        from . import retoc
        from .native import write

        path = self.resolve(package)
        selected = self.containers
        mod = self.mod_container is not None
        if mod:
            # The mod supplies the package. Stock supplies ScriptObjects and imports.
            global_file, *dependencies = stock_containers(self._game)
            selected = [global_file, *selected, *dependencies]
        output.mkdir(parents=True, exist_ok=False)
        header = retoc.extract_path(output / "retoc", selected, path, output / "package")
        write(output / "extraction-manifest.json", dict(
            source="Mod" if mod else "Game", steamBuildId=self.steam_build_id,
            selectedContainers=list(map(str, selected)), virtualPath=path))
        return header

    def pseudocode(self, package: str) -> dict[str, str]:
        """Render Blueprint classes with the same reader and mapping used for inspection."""
        file = self._export_file(self.resolve(package))
        from CUE4Parse.UE4.Objects.UObject import UClass
        from System import Exception as ClrError

        with _strict_read():
            try:
                objects = self._provider.LoadPackage(file).GetExports()
                return {str(o.Name): o.DecompileBlueprintToPseudo() for o in objects if isinstance(o, UClass)}
            except ClrError as error:
                raise ValueError(_issue(file.Path, None, error).detail) from error

    def _file(self, path):
        # Never fall back to a stock package with the same name as a missing patch.
        matches = [s.Files[path] for s in self._sources if s.Files.ContainsKey(path)]
        if len(matches) != 1 or matches[0].Path != path or not matches[0].IsUePackage:
            raise ValueError(f"Expected exactly one {path} in {self.containers}")
        return matches[0]

    def _export_file(self, path):
        if self._provider is None:
            raise RuntimeError("Asset reader is closed")
        if self.mapping is None:
            raise RuntimeError("Cannot load exports in a catalog-only session")
        return self._file(path)

    def blueprint_bases(self, package: str) -> tuple[str, str]:
        """Resolve the packed class and CDO imports without deserializing exports."""
        file = self._export_file(virtual_path(package))
        name = package.rsplit("/", 1)[1] + "_C"
        with _read_lock:
            # pythonnet exposes IPackage. IoPackage owns the actual IoStore export map.
            io = self._provider.LoadPackage(file).__implementation__
            cls, cdo = io.GetExportIndex(name), io.GetExportIndex("Default__" + name)
            if cls < 0 or cdo < 0:
                raise ValueError(f"Missing Blueprint class or default object in {package}")
            parent = io.ResolveObjectIndex(io.ExportMap[cls].SuperIndex)
            template = io.ResolveObjectIndex(io.ExportMap[cdo].TemplateIndex)
            if parent is None or template is None:
                raise ValueError(f"Unresolved Blueprint superclass or template in {package}")
            return str(parent.GetPathName()), str(template.GetPathName())

    def export_classes(self, package: str) -> set[str]:
        """Resolve class identities including the owning script module."""
        file = self._export_file(virtual_path(package))
        with _read_lock:
            io = self._provider.LoadPackage(file).__implementation__
            result = set()
            for entry in io.ExportMap:
                cls = io.ResolveObjectIndex(entry.ClassIndex)
                if cls is None:
                    raise ValueError(f"Unresolved export class in {package}")
                result.add(str(cls.GetPathName()))
            return result

    def public_exports(self, package: str) -> dict[str, tuple[str, str]]:
        """Map package-relative public IoStore paths to their class and template."""
        file = self._export_file(virtual_path(package))
        exports = {}
        with _read_lock:
            io = self._provider.LoadPackage(file).__implementation__

            def resolve(index):
                obj = io.ResolveObjectIndex(index)
                if obj is None:
                    raise ValueError(f"Unresolved public export reference in {package}")
                return str(obj.GetPathName())

            for entry in io.ExportMap:
                if not entry.PublicExportHash:
                    continue
                name = str(io.CreateFNameFromMappedName(entry.ObjectName))
                if not entry.OuterIndex.IsNull:
                    outer = resolve(entry.OuterIndex)
                    if not outer.startswith(package + "."):
                        raise ValueError(f"Unexpected export outer {outer} in {package}")
                    name = outer[len(package) + 1:] + ("." if ":" in outer else ":") + name
                if name in exports:
                    raise ValueError(f"Duplicate public export {package}.{name}")
                exports[name] = resolve(entry.ClassIndex), resolve(entry.TemplateIndex)
        return exports

    def inspect(self, path: str) -> PackageInspection:
        """Read an exact package or inventory path, including maps and plugins."""
        file = self._export_file(self.resolve(path) if path.startswith("/") else path)
        from Newtonsoft.Json import JsonConvert
        from System import Exception as ClrError

        with _strict_read():
            return _inspect(self._provider, file, JsonConvert.SerializeObject, (ValueError, ClrError))

    def font_bytes(self, package: str, *, export: int, key_folder: str = "Latest") -> bytes:
        """Read one FontFace as a standalone TTF/OTF without resolving a composite font."""
        file = self._export_file(self.resolve(package))
        from CUE4Parse.UE4.Assets.Exports.Engine.Font import UFontFace
        from System import Exception as ClrError

        with _strict_read():
            try:
                source = self._provider.LoadPackage(file)
                if type(export) is not int or not 0 <= export < source.ExportMapLength:
                    raise ValueError(f"Invalid export {export} in {package}")
                face, = source.GetExports(export, 1)
                if not isinstance(face, UFontFace):
                    raise ValueError(f"Expected FontFace at {package} export {export}")
                if face.FontFaceData is not None:
                    data = bytes(face.FontFaceData.Data)
                else:
                    root = self._game.root if self.mod_container is None else None
                    raw = _font_sidecar(file, face.Name, self._provider.Versions, root,
                                        key_folder if self.mod_container is None else None)
                    # FFontFaceData starts with TArray<uint8>. Geometry can follow it.
                    size = int.from_bytes(raw[:4], "little", signed=True)
                    if not 0 < size <= len(raw) - 4:
                        raise ValueError(f"Invalid .ufont data length for {package} export {export}")
                    data = raw[4:4 + size]
            except (ClrError, OSError) as error:
                detail = _issue(file.Path, export, error).detail
                raise ValueError(f"Cannot read {package} export {export}: {detail}") from error
        if len(data) < 12 or data[:4] not in (b"\x00\x01\x00\x00", b"OTTO"):
            raise ValueError(f"Expected TTF or OTF data for {package} export {export}")
        return data

    def material(self, package: str):
        """Resolve a named material inside the active asset session."""
        from CUE4Parse.UE4.Assets.Exports.Material import UMaterialInterface

        with _read_lock:
            source = self._provider.LoadPackage(self._export_file(self.resolve(package)))
            index = source.GetExportIndex(package.rsplit("/", 1)[1])
            if source.Name == package and index >= 0:
                obj, = source.GetExports(index, 1)
                if isinstance(obj, UMaterialInterface):
                    return obj
        raise ValueError(f"Missing material in {package}")

    @contextmanager
    def rigid_model(self, package: str, *, decode_nanite=False):
        """Keep the selected export and its component references alive during scene conversion."""
        from CUE4Parse.UE4.Assets.Exports.StaticMesh import UStaticMesh
        from CUE4Parse.UE4.Objects.Engine import UBlueprintGeneratedClass

        file = self._export_file(self.resolve(package))
        with _read_lock:
            previous = self._provider.ReadNaniteData
            try:
                self._provider.ReadNaniteData = decode_nanite
                source = self._provider.LoadPackage(file)
                name = package.rsplit("/", 1)[1]
                for suffix, expected in (("_C", UBlueprintGeneratedClass), ("", UStaticMesh)):
                    index = source.GetExportIndex(name + suffix)
                    if source.Name == package and index >= 0:
                        obj, = source.GetExports(index, 1)
                        if isinstance(obj, expected):
                            yield obj
                            return
                raise ValueError(f"Expected a StaticMesh or generated Blueprint class in {package}")
            finally:
                self._provider.ReadNaniteData = previous

    @contextmanager
    def static_mesh(self, package: str, *, decode_nanite=False):
        """Keep bulk data available during a strict read of the named mesh export."""
        if not package.startswith("/"):
            raise ValueError("Expected an exact virtual StaticMesh package")
        file = self._export_file(self.resolve(package))
        from CUE4Parse import Globals
        from CUE4Parse.UE4.Assets.Exports.StaticMesh import UStaticMesh

        with _read_lock:
            strict, nanite = Globals.FatalObjectSerializationErrors, self._provider.ReadNaniteData
            try:
                Globals.FatalObjectSerializationErrors = True
                self._provider.ReadNaniteData = decode_nanite
                source = self._provider.LoadPackage(file)
                name = package.rsplit("/", 1)[1]
                index = source.GetExportIndex(name)
                if source.Name != package or index < 0:
                    raise ValueError(f"Missing mesh export in {package}")
                mesh, = source.GetExports(index, 1)
                if not isinstance(mesh, UStaticMesh) or mesh.Name != name or not mesh.bCooked or not mesh.RenderData:
                    raise ValueError(f"Expected cooked StaticMesh in {package}")
                yield mesh
            finally:
                self._provider.ReadNaniteData = nanite
                Globals.FatalObjectSerializationErrors = strict

    def mesh_info(self, package: str, *, decode_nanite=False) -> dict:
        """Detach slot, rendering and shipping facts while bulk data is still available."""
        from .static_mesh import mesh_info

        try:
            with self.static_mesh(package, decode_nanite=decode_nanite) as mesh:
                return mesh_info(mesh, decode_nanite=decode_nanite)
        except ValueError:
            raise
        except Exception as error:
            raise ValueError(f"Cannot inspect StaticMesh {package} in {self.containers}: {error}") from error

    def load(self, package: str) -> InspectedAsset:
        path = stock_path(package)
        file = self._export_file(path)
        from Newtonsoft.Json import JsonConvert

        try:
            with _read_lock:
                exports = self._provider.LoadPackage(file).GetExports()
                objects = json.loads(JsonConvert.SerializeObject(exports))
        except Exception as error:
            raise RuntimeError(f"Cannot read {path} from {file.Vfs.Path}: {error}") from error
        if not isinstance(objects, list) or not objects or not all(isinstance(o, dict) for o in objects):
            raise ValueError(f"Expected inspected export objects for {package}")
        return InspectedAsset(package, objects)

    def native_stubs(self, *packages: str, name="VoyageStubs") -> NativeStubs:
        """Return C++ sources in memory. Resolve game parents from the same container set."""
        plan, assets = plan_blueprints(self._game, dict.fromkeys(packages), lambda package, _: self.load(package))
        return NativeStubs.from_import(self._game.reflection, plan, assets, name)


def load_coreclr():
    use_local_packages()
    try:
        from pythonnet import load
    except ModuleNotFoundError as error:
        if error.name != "pythonnet":
            raise
        raise RuntimeError("Asset inspection requires .NET 10 and pythonnet. "
                           "Run python -m tools.voyage_tools.prepare") from error

    try:
        load("coreclr", runtime_config=str(Path(__file__).with_suffix(".runtimeconfig.json")))
    except RuntimeError as error:
        raise RuntimeError(f"Could not start .NET 10 for CUE4Parse: {error}") from error
    from System import Environment

    if Environment.Version.Major != 10:
        raise RuntimeError(f"Expected .NET 10, loaded {Environment.Version}")


def _load_runtime(bundle=None):
    folder = cue_bundle(bundle) if bundle else cue_bundle()
    load_coreclr()
    from System.Reflection import Assembly
    for filename in ("CUE4Parse.dll", "Newtonsoft.Json.dll"):
        path = folder / filename
        assembly = Assembly.LoadFrom(str(path))
        if Path(assembly.Location) != path:
            raise RuntimeError(f"Unexpected assembly location: {assembly.Location}")
    return read(folder / "publish-manifest.json")


@contextmanager
def open_assets(game, container: Path | None = None, *, catalog_only=False, bundle=None):
    if container is not None:
        container = container.resolve(strict=True)
        if not container.is_file() or container.suffix.lower() != ".utoc":
            raise ValueError(f"Expected one mod .utoc: {container}")
    stock = sorted(stock_containers(game))
    if container in stock:
        raise ValueError(f"Expected a mod container, got stock: {container}")
    selected = [container] if container else stock
    mounted = selected if catalog_only else stock + ([container] if container else [])
    mapping = None if catalog_only else mappings(game.steam_build_id)
    manifest = _load_runtime(bundle)
    from System import StringComparer
    from System.IO import DirectoryInfo, FileInfo, SearchOption
    from CUE4Parse.FileProvider import DefaultFileProvider
    from CUE4Parse.MappingsProvider.Usmap import FileUsmapTypeMappingsProvider
    from CUE4Parse.UE4.Versions import EGame, VersionContainer

    provider = DefaultFileProvider(DirectoryInfo(str(mounted[0].parent)), SearchOption.TopDirectoryOnly,
                                   VersionContainer(EGame.GAME_UE5_8), StringComparer.OrdinalIgnoreCase)
    reader = AssetReader(game, provider, [], mapping, selected, cue_commit=manifest["sourceCommit"],
                         acl=manifest["nativeBackend"], mod_container=container)
    try:
        provider.ReadScriptData = True
        if mapping:
            provider.MappingsContainer = FileUsmapTypeMappingsProvider(str(mapping))
        # Initialize() would also discover unrelated installed mods.
        for path in mounted:
            provider.RegisterVfs(FileInfo(str(path)))
        provider.Mount()
        provider.PostMount()
        # global.utoc provides script objects, not a package mount.
        expected = {p for p in mounted if p.name != "global.utoc"}
        actual = {Path(v.Path): v for v in provider.MountedVfs}
        if actual.keys() != expected:
            raise RuntimeError(f"Unexpected container mounts: {sorted(actual.keys() ^ expected)}")
        reader._sources = [actual[p] for p in selected if p.name != "global.utoc"]
        provider.LoadVirtualPaths()
        yield reader
    finally:
        reader._provider = None
        reader._sources.clear()
        provider.Dispose()
