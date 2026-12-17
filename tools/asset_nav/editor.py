"""Read editor assets and isolated split cooked parents from a saved project."""

from contextlib import contextmanager, ExitStack
from dataclasses import replace
import re

from tools.voyage_tools import inspection
from tools.voyage_tools.inspection import PackageInspection


def _stub(file, package):
    """Read the object metadata map. An occurrence of 'stub' elsewhere has no meaning."""
    from CUE4Parse.UE4.Assets.Readers import FAssetArchive
    from System import Int32

    offset = package.Summary.MetaDataOffset
    if offset <= 0:
        return False
    leaf = package.Name.rsplit("/", 1)[1]
    asset = f"{package.Name}.{leaf}".casefold()
    archive = FAssetArchive(file.CreateReader(), package)
    try:
        archive.Position = offset
        objects = archive.Read[Int32]()
        archive.Read[Int32]()  # root entries follow the object maps
        if not 0 <= objects <= len(package.SoftObjectPaths):
            raise ValueError("Invalid editor metadata object count")
        for _ in range(objects):
            index = archive.Read[Int32]()
            count = archive.Read[Int32]()
            if not 0 <= index < len(package.SoftObjectPaths) or not 0 <= count <= archive.Length // 12:
                raise ValueError("Invalid editor metadata entry")
            path = package.SoftObjectPaths[index]
            primary = not path.SubPathString and str(path.AssetPathName).casefold() == asset
            for _ in range(count):
                name, value = str(archive.ReadFName()), archive.ReadFString()
                if primary and name.casefold() == "blueprinttext.role" and value == "stub":
                    return True
        return False
    finally:
        archive.Dispose()


def _references(package):
    for i, item in enumerate(package.ImportMap):
        if str(item.ClassName) == "Package":
            yield f"/ImportMap/{i}/ObjectName", "import", str(item.ObjectName)
    for i, item in enumerate(package.SoftObjectPaths):
        yield f"/SoftObjectPaths/{i}/AssetPathName", "soft-path", str(item.AssetPathName)


def _class_links(exports):
    # Loose imports supply the package and generated class name separately.
    # Only combine an explicit class selector, never infer an export ordinal.
    for obj in exports.values():
        parent = obj.get("Super") or obj.get("SuperStruct")
        if not isinstance(parent, dict):
            continue
        path = parent.get("ObjectPath") or ""
        match = re.fullmatch(r"\w*BlueprintGeneratedClass'([^'.:]+)'", parent.get("ObjectName") or "")
        if match and path.startswith("/") and not path.startswith("/Script/") and "." not in path:
            parent["ObjectPath"] = path + "." + match[1]


def _loose(source, name, version):
    from CUE4Parse.FileProvider.Objects import OsGameFile
    from System.IO import DirectoryInfo, FileInfo

    return OsGameFile(DirectoryInfo(str(source.parent)), FileInfo(str(source)),
                      name.rsplit("/", 1)[0] + "/", version)


class EditorReader:
    def __init__(self, provider, version, assets):
        self.provider = provider
        self.version = version
        self.assets = assets
        self.stubs = []
        self.headers = {}
        self.parents = {}
        self.cooked = None

    def mount_parents(self, stack, game, parents):
        from CUE4Parse.FileProvider.Objects import GameFile
        from CUE4Parse.MappingsProvider.Usmap import FileUsmapTypeMappingsProvider
        from System import String, StringComparer
        from System.Collections.Generic import Dictionary

        self.parents = {row["package"]: row for row in parents}
        payloads = Dictionary[String, GameFile](StringComparer.OrdinalIgnoreCase)
        for source, name in self.assets.values():
            row = self.parents.get(name)
            if not row or "error" in row:
                continue
            # StockAssets.json owns a single build for the entire project.
            # Never apply its mapping to ordinary editor packages.
            if self.cooked is None:
                stock = stack.enter_context(game.open_assets())
                self.cooked = stock._provider
                self.cooked.MappingsContainer = FileUsmapTypeMappingsProvider(row["mapping"]["path"])
            payload = _loose(source.with_suffix(".uexp"), name, self.version)
            payloads.Add(payload.Path, payload)
        if self.cooked is not None:
            self.cooked.Files.AddFiles(payloads)

    def inspect(self, path):
        from CUE4Parse.UE4.Objects.UObject import EPackageFlags
        from Newtonsoft.Json import JsonConvert
        from System import Exception as ClrError

        source, name = self.assets[path]
        parent = self.parents.get(name)
        provider = self.cooked if parent else self.provider
        errors = (ValueError, ClrError)
        try:
            if parent and "error" in parent:
                raise ValueError(parent["error"])
            file = _loose(source, name, self.version)
            package = provider.LoadPackage(file).__implementation__
            if package.Summary.PackageFlags.HasFlag(EPackageFlags.PKG_Cooked) != bool(parent):
                raise ValueError(f"Cooked flag disagrees with StockAssets.json for {name}")
            saved = str(package.Summary.PackageName)
            if saved.casefold() != name.casefold():
                raise ValueError(f"Saved package {saved!r} differs from the project path {name!r}")
            if not parent and _stub(file, package):
                self.stubs.append(name)
                return PackageInspection(name, 0, {}, (), 0)
            self.headers[name] = list(_references(package))
        except errors as exc:
            issue = inspection._issue(path, None, exc)
            return PackageInspection(name, None, {}, (issue,), 0)

        result = inspection._inspect(provider, file, JsonConvert.SerializeObject, errors)
        _class_links(result.exports)
        return replace(result, name=name)

    def finish(self, db):
        # Stubs have no stored exports or edges. Leave their stock providers visible.
        with db:
            db.executemany("DELETE FROM packages WHERE name=?", ((s,) for s in self.stubs))
            for name, items in self.headers.items():
                key, = db.execute("SELECT id FROM packages WHERE name=?", (name,)).fetchone()
                seen = {t.casefold() for t, in db.execute("SELECT target FROM refs WHERE src=?", (key,))}
                seen.add(name.casefold())
                for field, kind, ref in items:
                    target = ref.partition(".")[0]
                    if not target.startswith("/") or target.startswith("/Script/") or target.casefold() in seen:
                        continue
                    db.execute("INSERT INTO refs VALUES (?,-1,?,?,?,?)",
                               (key, field, kind, target, ref[len(target):]))
                    seen.add(target.casefold())


@contextmanager
def open_project(project, assets, cue_commit, *, game, parents):
    manifest = inspection._load_runtime()
    if manifest["sourceCommit"] != cue_commit:
        raise ValueError("Published CUE4Parse revision changed during project inspection")
    from CUE4Parse import Globals
    from CUE4Parse.FileProvider import DefaultFileProvider
    from CUE4Parse.UE4.Versions import EGame, VersionContainer
    from System import Exception as ClrError
    from System import StringComparer
    from System.IO import DirectoryInfo, SearchOption

    version = VersionContainer(EGame.GAME_UE5_8)
    provider = DefaultFileProvider(DirectoryInfo(str(project)), SearchOption.TopDirectoryOnly,
                                   version, StringComparer.OrdinalIgnoreCase)
    with inspection._read_lock:
        old = Globals.FatalObjectSerializationErrors
        try:
            Globals.FatalObjectSerializationErrors = True
            provider.ReadScriptData = True
            with ExitStack() as stack:
                reader = EditorReader(provider, version, assets)
                if parents:
                    try:
                        reader.mount_parents(stack, game, parents)
                    except ClrError as exc:
                        issue = inspection._issue(str(project), None, exc)
                        raise ValueError(f"Cannot mount cooked parents in {project}: {issue.detail}") from exc
                yield reader
        finally:
            Globals.FatalObjectSerializationErrors = old
            provider.Dispose()
