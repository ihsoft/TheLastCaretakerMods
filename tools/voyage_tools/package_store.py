"""Read loose Cook manifests and append explicitly staged stock packages (UE 5.8)."""

from collections import Counter
from pathlib import Path

from .assets import virtual_path
from .inspection import _load_runtime


def _serialization(engine):
    _load_runtime()
    from System.Reflection import Assembly

    folder = engine / "Engine/Binaries/DotNET/UnrealBuildTool"
    for dll in ("EpicGames.Core.dll", "EpicGames.Serialization.dll"):
        path = folder / dll
        if not path.is_file():
            raise FileNotFoundError(path)
        assembly = Assembly.LoadFrom(str(path))
        if Path(assembly.Location) != path:
            raise RuntimeError(f"Unexpected assembly location: {assembly.Location}")
    from EpicGames import Serialization
    return Serialization


def _package_id(package):
    from CUE4Parse.UE4.IO.Objects import EIoChunkType5, FPackageId

    # FIoChunkId: little-endian package ID, segment zero, padding and type.
    return (int(FPackageId.FromName(package).id).to_bytes(8, "little")
            + bytes((0, 0, 0, int(EIoChunkType5.ExportBundleData)))).hex()


def _read_entries(data, name):
    from EpicGames.Serialization import CbField
    from System import Array, Byte, ReadOnlyMemory

    root = CbField(ReadOnlyMemory[Byte](Array[Byte](data)))
    oplog = root[name("oplog")]
    entries = oplog[name("entries")]
    if (root.GetSize() != len(data) or not root.IsObject() or [str(f.Name) for f in root] != ["oplog"]
            or not oplog.IsObject() or [str(f.Name) for f in oplog] != ["entries"] or not entries.IsArray()):
        raise ValueError("Expected a loose Cook package store with only oplog.entries")
    return list(entries)


def _index(rows, name):
    packages, paths, ids = set(), set(), set()
    index = {}
    for row in rows:
        if Counter(str(f.Name) for f in row) != Counter(("packagestoreentry", "packagedata", "bulkdata")):
            raise ValueError("Unexpected loose Cook entry fields")
        package = row[name("packagestoreentry")][name("packagename")].AsString()
        header, bulk = row[name("packagedata")], row[name("bulkdata")]
        if not package or package.casefold() in packages:
            raise ValueError(f"Empty or duplicate Cook package: {package}")
        packages.add(package.casefold())
        if not header.IsArray() or len(list(header)) != 1 or not bulk.IsArray():
            raise ValueError(f"Unsupported Cook segments for {package}")
        files = {}
        for chunk in [*header, *bulk]:
            path = chunk[name("filename")].AsString()
            key = chunk[name("id")]
            cid = str(key.AsObjectId()).lower()
            if not path or path.casefold() in paths or not key.IsObjectId() or cid in ids:
                raise ValueError(f"Missing or duplicate Cook path or chunk ID: {path} ({cid})")
            paths.add(path.casefold())
            ids.add(cid)
            files[path] = cid
        index[package.casefold()] = (package, files)
    return index


def _append(api, name, rows, additions):
    writer = api.CbWriter()
    fields = api.CbWriterExtensions
    fields.BeginObject(writer)
    writer.BeginObject(name("oplog"))
    fields.BeginArray(writer, name("entries"))
    for row in rows:
        fields.WriteFieldValue(writer, row)
    for package in sorted(additions):
        fields.BeginObject(writer)
        writer.BeginObject(name("packagestoreentry"))
        fields.WriteString(writer, name("packagename"), package)
        writer.EndObject()
        fields.BeginArray(writer, name("packagedata"))
        fields.BeginObject(writer)
        fields.WriteObjectId(writer, name("id"), api.CbObjectId.Parse(_package_id(package)))
        fields.WriteString(writer, name("filename"), virtual_path(package))
        writer.EndObject()
        writer.EndArray()
        fields.BeginArray(writer, name("bulkdata"))
        writer.EndArray()
        writer.EndObject()
    writer.EndArray()
    writer.EndObject()
    writer.EndObject()
    return bytes(writer.ToByteArray())


def manifest(engine: Path, work: Path, metadata: Path | None, packages, additions, files):
    """Cook owns all original rows, even when only a subset goes in the response."""
    api = _serialization(engine)
    name = api.CbFieldName.op_Implicit
    source = metadata / "packagestore.manifest" if metadata else None
    rows = _read_entries(source.read_bytes(), name) if source else []
    index = _index(rows, name)
    if not additions <= set(packages):
        raise ValueError("Unselected stock additions")
    for package in additions:
        if package.casefold() in index:
            raise ValueError(f"Stock addition already in Cook: {package}")
    if additions:
        source = work / "packagestore.manifest"
        source.write_bytes(_append(api, name, rows, additions))
        index = _index(_read_entries(source.read_bytes(), name), name)

    selected = {}
    for package in packages:
        saved, chunks = index.get(package.casefold(), (None, {}))
        header = virtual_path(package)
        if header not in files:
            header = header.removesuffix(".uasset") + ".umap"
        if saved != package or chunks.get(header) != _package_id(package):
            raise ValueError(f"Missing or mismatched Cook package, path or ID: {package}")
        selected.update(chunks)
    if set(selected) != files:
        raise ValueError(f"Cook and stage differ: {sorted(files ^ selected.keys())}")
    return source, selected


def stock_script_objects(game, work):
    from CUE4Parse.UE4.IO import IoStoreReader
    from CUE4Parse.UE4.IO.Objects import EIoChunkType5, FIoChunkId

    reader = IoStoreReader(str(game.root / "Voyage/Content/Paks/global.utoc"))
    try:
        data = bytes(reader.Read(FIoChunkId(0, 0, EIoChunkType5.ScriptObjects)))
    finally:
        reader.Dispose()
    if not data:
        raise ValueError("Empty game ScriptObjects")
    path = work / "scriptobjects.bin"
    path.write_bytes(data)
    return path
