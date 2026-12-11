"""Inspect compressed Voyage world slots (.sav) read-only. See tools/voyage-save.md."""

import argparse
import ctypes
import json
from pathlib import Path
import struct
from tempfile import NamedTemporaryFile


DEFAULT_ENGINE = Path("P:/UnrealEngine/UE_5.8")
ENGINE_OODLE = Path("Engine/Binaries/DotNET/UnrealBuildTool/runtimes/win-x64/native/oo2core.dll")
CHUNK = struct.Struct("<QQBQQQQ")
ARCHIVE_V2 = 0x222222229E2A83C1


def load_decoder(engine_root):
    path = engine_root / ENGINE_OODLE
    library = ctypes.CDLL(str(path.resolve(strict=True)))
    decode = library.OodleLZ_Decompress
    ptr, size, integer = ctypes.c_void_p, ctypes.c_ssize_t, ctypes.c_int
    decode.argtypes = [ptr, size, ptr, size, integer, integer, integer,
                       ptr, size, ptr, ptr, ptr, size, integer]
    decode.restype = size
    return decode


def unpack_save(path, decode):
    data = bytearray()
    with path.open("rb") as source:
        while header := source.read(CHUNK.size):
            offset = source.tell() - len(header)
            if len(header) != CHUNK.size:
                raise ValueError(f"truncated archive header at {offset:#x}")
            magic, limit, codec, packed, raw, block_packed, block_raw = CHUNK.unpack(header)
            if (magic, limit, codec) != (ARCHIVE_V2, 131072, 2):
                raise ValueError(f"unsupported archive header or codec at {offset:#x}")
            if ((packed, raw) != (block_packed, block_raw) or not 0 < raw <= limit
                    or not 0 < packed <= limit + 1024):
                raise ValueError(f"invalid block sizes at {offset:#x}")
            block = source.read(packed)
            if len(block) != packed:
                raise ValueError(f"truncated compressed block at {offset:#x}")
            output = ctypes.create_string_buffer(raw)
            if decode(block, packed, output, raw, 1, 0, 0, None, 0, None, None, None, 0, 3) != raw:
                raise ValueError(f"Oodle decompression failed at {offset:#x}")
            data.extend(output.raw)
    if len(data) < 8 or data[4:8] != b"GVAS" or struct.unpack_from("<I", data)[0] != len(data) - 4:
        raise ValueError("expected a length-prefixed GVAS payload")
    return memoryview(data)[4:]


def write_gvas(output, payload):
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise FileExistsError(f"output already exists: {output}")
    temp = NamedTemporaryFile(dir=output.parent, delete=False)
    staged = Path(temp.name)
    try:
        with temp:
            temp.write(payload)
        # Windows rename publishes the complete file and rejects an existing destination.
        staged.rename(output)
    finally:
        staged.unlink(missing_ok=True)


class Reader:
    """A cursor bounded by the containing serialized field."""

    def __init__(self, data):
        self.data = data
        self.pos = 0

    def take(self, size):
        start = self.pos
        if size < 0 or size > len(self.data) - start:
            raise ValueError(f"invalid length {size} at field offset {start:#x}")
        self.pos += size
        return self.data[start:self.pos]

    def i32(self):
        return struct.unpack("<i", self.take(4))[0]

    def count(self):
        count = self.i32()
        if count < 0:
            raise ValueError("negative element count")
        return count

    def u64(self):
        return struct.unpack("<Q", self.take(8))[0]

    def string(self):
        length = self.i32()
        if not length:
            return ""
        width, encoding = (2, "utf-16-le") if length < 0 else (1, "utf-8")
        value = self.take(abs(length) * width)
        if value[-width:] != bytes(width):
            raise ValueError("unterminated Unreal string")
        return bytes(value[:-width]).decode(encoding)

    def properties(self):
        fields = {}
        while (name := self.string()) != "None":
            # UE5 serializes a type tree as (name, child count) in preorder.
            pending = 1
            types = []
            while pending:
                types.append(self.string())
                pending += self.count() - 1
            size = self.i32()
            flags = self.take(1)[0]
            if flags & ~0x19:
                raise ValueError(f"unsupported tag flags {flags:#x} on {name}")
            if flags & 0x01:  # UE HasArrayIndex, e.g. cable SpawnedAttachments
                name = f"{name}[{self.count()}]"
            fields[name] = (types, self.take(size))
        return fields

    def map_entries(self):
        if self.i32() != 0:
            raise ValueError("unsupported map with removed default keys")
        return range(self.count())

    def finish(self):
        if self.pos != len(self.data):
            raise ValueError(f"{len(self.data) - self.pos} unconsumed bytes in field")


def field(fields, name, kind):
    if name not in fields:
        raise ValueError(f"missing required field {name}")
    types, data = fields[name]
    if types[0] != kind:
        raise ValueError(f"expected {kind} for {name}, got {types[0]}")
    return Reader(data)


def object_fields(reader):
    if reader.take(1)[0] != 0:
        raise ValueError("unsupported UObject serialization control flags")
    return reader.properties()


def world_states(payload):
    header = Reader(payload)
    if header.take(4) != b"GVAS" or header.i32() != 3:
        raise ValueError("actor lookup requires GVAS version 3")
    header.take(18)  # UE4/UE5 package versions and FEngineVersion numeric members
    header.string()  # engine branch
    if header.i32() != 3:
        raise ValueError("unsupported custom-version container format")
    header.take(header.count() * 20)  # FGuid and int32 per entry
    if header.string() != "/Script/Voyage.VoyageSaveGame":
        raise ValueError("expected a Voyage world save")
    progress = field(object_fields(header), "GameProgress", "MapProperty")
    for _ in progress.map_entries():
        yield progress.string(), progress.properties()
    progress.finish()


def byte_data(fields):
    reader = field(fields, "ByteData", "ArrayProperty")
    payload = reader.take(reader.count())
    reader.finish()
    return Reader(payload)


def actor_items(fields):
    if "ByteData" not in fields:
        return []
    raw = byte_data(fields)
    if not raw.data:
        return []
    properties = object_fields(raw)
    if "Items" not in properties:
        return []
    types, data = properties["Items"]
    if types != ["MapProperty", "SoftObjectProperty", "IntProperty"]:
        return []
    reader = Reader(data)
    items = []
    for _ in reader.map_entries():
        package, asset, subpath = reader.string(), reader.string(), reader.string()
        items.append(dict(package=package, asset=asset, subpath=subpath, count=reader.i32()))
    reader.finish()
    return items


def persistent_actors(world, cell_filter=None):
    cells = field(world, "PersistentActors", "MapProperty")
    for _ in cells.map_entries():
        cell = cells.string()
        actors = field(cells.properties(), "actors", "MapProperty")
        if cell_filter is not None and cell != cell_filter:
            continue
        for _ in actors.map_entries():
            actor_id = actors.u64()
            yield cell, actor_id, actors.properties()
        actors.finish()
    cells.finish()


def actor_record(cell, fields):
    return dict(
        cell=cell,
        actorClass=field(fields, "ActorClass", "ObjectProperty").string(),
        actorName=field(fields, "ActorName", "NameProperty").string(),
        items=actor_items(fields),
    )


def find_actor(world, target):
    records = [actor_record(cell, fields)
               for cell, key, fields in persistent_actors(world) if key == target]
    return sorted(records, key=lambda record: record["cell"])


def search_actors(payload, *, item, actor_class, cell, limit):
    matches = []
    total = 0
    for world, state in world_states(payload):
        for location, key, fields in persistent_actors(state, cell):
            record = actor_record(location, fields)
            if actor_class and actor_class not in record["actorClass"].casefold():
                continue
            assets = [entry["asset"] for entry in record["items"]]
            if item and not any(item in asset.casefold() for asset in assets):
                continue
            total += 1
            if len(matches) < limit:
                matches.append(dict(
                    world=world, id=hex(key), cell=location,
                    actorClass=record["actorClass"].rsplit(".", 1)[-1],
                    actorName=record["actorName"], assets=assets,
                ))
    return dict(total=total, matches=matches)


def replacement_links(world, target):
    links = []
    if "PersistentSubsystems" not in world:
        return links
    wrapper = field(world, "PersistentSubsystems", "StructProperty")
    systems = field(wrapper.properties(), "Subsystems", "MapProperty")
    for _ in systems.map_entries():
        system = systems.string()
        fields = systems.properties()
        if system.rsplit(".", 1)[-1] != "BP_VoyagePersistentSubsystem_C":
            continue
        state = object_fields(byte_data(fields))
        for name in ("ReplacedActorReferences", "ReplacedActorRuntimeIdMap", "UnloadedReplacementActors"):
            if name not in state:
                continue
            mapping = field(state, name, "MapProperty")
            for _ in mapping.map_entries():
                key = mapping.u64()
                if name == "ReplacedActorReferences":
                    array = field(mapping.properties(), "actors", "ArrayProperty")
                    values = [array.u64() for _ in range(array.count())]
                    array.finish()
                else:
                    values = [mapping.u64()]
                if key == target or target in values:
                    links.append(dict(map=name, key=hex(key), values=[hex(v) for v in values]))
            mapping.finish()
    systems.finish()
    return sorted(links, key=lambda link: (link["map"], link["key"]))


def inspect(payload, target):
    worlds = {}
    for name, state in world_states(payload):
        worlds[name] = dict(records=find_actor(state, target), links=replacement_links(state, target))
    return worlds


def compare(before, after):
    changes = {}
    for name in sorted(before.keys() | after.keys()):
        old, new = before.get(name, {}), after.get(name, {})
        for key in ("records", "links"):
            left, right = old.get(key), new.get(key)
            if left != right:
                changes.setdefault(name, {})[key] = dict(before=left, after=right)
    return changes


def actor_id(text):
    try:
        value = int(text, 16 if text.lower().startswith("0x") else 10)
    except ValueError:
        raise argparse.ArgumentTypeError("expected a decimal or 0x-prefixed ID") from None
    if not 0 <= value < 2**64:
        raise argparse.ArgumentTypeError("expected an unsigned 64-bit ID")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine-root", type=Path, default=DEFAULT_ENGINE,
                        help=f"Unreal Engine installation (default: {DEFAULT_ENGINE})")
    commands = parser.add_subparsers(dest="command", required=True)
    unpack = commands.add_parser("unpack", help="write the uncompressed GVAS to a new file")
    unpack.add_argument("save", type=Path, help="compressed world slot (.sav)")
    unpack.add_argument("output", type=Path, help="new GVAS path, e.g. Tmp/voyage-save/before.gvas")
    find = commands.add_parser("find", help="find persistent IDs by item, class or cell",
                               description="Combine filters to narrow the search. At least one is required.")
    find.add_argument("save", type=Path, help="compressed world slot (.sav)")
    find.add_argument("--item", type=str.casefold, help="case-insensitive asset name substring")
    find.add_argument("--class", dest="actor_class", type=str.casefold,
                      help="case-insensitive actor class path substring")
    find.add_argument("--cell", help="exact saved cell, e.g. 80:5 or --cell=-2:5")
    find.add_argument("--limit", type=int, default=20, help="maximum matches shown (default 20)")
    actor = commands.add_parser("actor", help="look up a persistent ID and its replacement links")
    actor.add_argument("save", type=Path, help="compressed world slot (.sav)")
    actor.add_argument("id", type=actor_id, help="decimal or 0x-prefixed uint64 from find or a link")
    actor.add_argument("--compare", type=Path, metavar="LATER_SAVE",
                       help="show changed records and links in a later .sav from the same world")
    args = parser.parse_args()
    if args.command == "find":
        if not (args.item or args.actor_class or args.cell):
            find.error("supply --item, --class or --cell")
        if args.limit < 1:
            find.error("--limit must be positive")
    source = args.save
    try:
        decode = load_decoder(args.engine_root)
        if args.command == "unpack":
            payload = unpack_save(source, decode)
            write_gvas(args.output, payload)
            result = dict(output=str(args.output.resolve()), bytes=len(payload))
        elif args.command == "find":
            result = search_actors(unpack_save(source, decode), item=args.item,
                                   actor_class=args.actor_class, cell=args.cell, limit=args.limit)
        else:
            before = inspect(unpack_save(source, decode), args.id)
            result = dict(id=hex(args.id), save=str(source), worlds=before)
            if args.compare:
                source = args.compare
                after = inspect(unpack_save(source, decode), args.id)
                result.update(compare=str(source), changes=compare(before, after))
        print(json.dumps(result, indent=2))
    except (OSError, ValueError, AttributeError) as error:
        parser.exit(1, f"{args.command}: {source}: {error}\n")


if __name__ == "__main__":
    main()
