"""Read saved UE 5.8 editor packages directly, without mounting other projects."""

from contextlib import contextmanager
from dataclasses import replace
import re

from tools.voyage_tools import inspection
from tools.voyage_tools.inspection import ExportIssue, PackageInspection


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


class EditorReader:
    def __init__(self, provider, version, assets):
        self.provider = provider
        self.version = version
        self.assets = assets
        self.stubs = []
        self.headers = {}

    def inspect(self, path):
        from CUE4Parse.FileProvider.Objects import OsGameFile
        from Newtonsoft.Json import JsonConvert
        from System import Exception as ClrError
        from System.IO import DirectoryInfo, FileInfo

        source, name = self.assets[path]
        file = OsGameFile(DirectoryInfo(str(source.parent)), FileInfo(str(source)),
                          name.rsplit("/", 1)[0] + "/", self.version)
        errors = (ValueError, ClrError)
        try:
            package = self.provider.LoadPackage(file).__implementation__
            saved = str(package.Summary.PackageName)
            if saved.casefold() != name.casefold():
                raise ValueError(f"Saved package {saved!r} differs from the project path {name!r}")
            if _stub(file, package):
                self.stubs.append(name)
                return PackageInspection(name, 0, {}, (), 0)
            self.headers[name] = list(_references(package))
        except errors as exc:
            issue = ExportIssue(None, type(exc).__name__, str(exc)[:350])
            return PackageInspection(name, None, {}, (issue,), 0)

        result = inspection._inspect(self.provider, file, JsonConvert.SerializeObject, errors)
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
def open_project(project, assets, cue_commit):
    manifest = inspection._load_runtime()
    if manifest["sourceCommit"] != cue_commit:
        raise ValueError("Published CUE4Parse revision changed during project inspection")
    from CUE4Parse import Globals
    from CUE4Parse.FileProvider import DefaultFileProvider
    from CUE4Parse.UE4.Versions import EGame, VersionContainer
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
            yield EditorReader(provider, version, assets)
        finally:
            Globals.FatalObjectSerializationErrors = old
            provider.Dispose()
