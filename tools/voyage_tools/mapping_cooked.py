"""Discover schema exports from stock IoStore headers using only fresh native mappings."""

from collections import Counter

from .inspection import open_assets, _read_lock
from .mapping_attributes import HASH, NO_DTOR, POD, ZERO
from .mapping_coverage import HeaderCoverage
from .mapping_engine import supplement
from .mapping_exe import ALIASES
from .reflection import EnumDefinition, Properties, Property, PropertyType, Schema
from .usmap_writer import mapping


def _reference(index):
    if index is None or index.IsNull:
        return None
    target = index.ResolvedObject
    if target is None:
        raise ValueError(f"Unresolved cooked object reference {index}")
    return str(target.Name)


def _type(field):
    kind = str(field.GetType().Name).removeprefix("F").removesuffix("Property")
    if kind == "Struct":
        return PropertyType(kind, _reference(field.Struct))
    if kind in ("Enum", "Byte"):
        name = _reference(field.Enum)
        if kind == "Enum" or name:
            inner = _type(field.UnderlyingProp) if kind == "Enum" else PropertyType("Byte")
            return PropertyType("Enum", name, (inner,))
    args = ()
    if kind == "Array":
        args = (_type(field.Inner),)
    elif kind == "Set":
        args = (_type(field.ElementProp),)
    elif kind == "Map":
        args = (_type(field.KeyProp), _type(field.ValueProp))
    elif kind == "Optional":
        args = (_type(field.ValueProperty),)
    if kind in ("MulticastInlineDelegate", "MulticastSparseDelegate"):
        kind = "MulticastDelegate"
    return PropertyType(ALIASES.get(kind, kind), arguments=args)


def _schema(obj, package, is_class, attrs):
    fields = []
    index = 0
    for field in obj.ChildProperties:
        size = int(field.ArrayDim)
        t = _type(field)
        name = str(field.Name)
        key = package, str(obj.Name), name
        flags = int(field.PropertyFlags)
        if t.kind == "Bool" and not field.bIsNativeBool:
            # FBoolProperty::SetBoolSize and LinkInternal clear both bits for packed bools.
            flags &= ~(POD | ZERO)
            attrs.overrides[key] = HASH | NO_DTOR
        fields.append(Property(name, t, index, size, flags))
        # USMAP stores a short reference, but linking a struct field's flags
        # requires the actual target even when another package uses that name.
        inner = field.ValueProperty if t.kind == "Optional" else field
        if str(inner.GetType().Name) == "FStructProperty":
            path = str(inner.Struct.ResolvedObject.GetPathName())
            if not path.startswith("/Script/"):
                # Generated animation structs can be subobjects of the class.
                attrs.references[key] = (path.partition(".")[0], str(inner.Struct.ResolvedObject.Name))
        index += size
    flags = int(obj.ClassFlags) | 0x400000 if is_class else int(obj.StructFlags)
    return Schema(str(obj.Name), _reference(obj.SuperStruct), Properties(fields), index,
                  package, 2 if is_class else 1, flags & 0xffffffff)


def _collect(reader, headers, attrs):
    provider = reader._provider
    schemas, enums, counts = [], [], Counter()
    inventory = sorted(reader.inventory())
    for path in inventory:
        try:
            package = provider.LoadPackage(reader._file(path))
            io = package.__implementation__
            for ordinal, kind in headers.scan(io):
                is_class = kind.endswith(("GeneratedClass", "GeneratorClass"))
                if not is_class and kind not in ("ScriptStruct", "UserDefinedStruct", "UserDefinedEnum"):
                    continue
                obj = next(iter(package.GetExports(ordinal, 1)))
                if kind == "UserDefinedEnum":
                    entries = tuple((int(pair.Item2), str(pair.Item1).split("::")[-1]) for pair in obj.Names)
                    enums.append(EnumDefinition(str(obj.Name), entries, io.Name, 0))
                else:
                    schemas.append(_schema(obj, io.Name, is_class, attrs))
                counts[kind] += 1
        except Exception as error:
            raise ValueError(f"Cannot read cooked reflection in {path}: {error}") from error
    if not all(counts[k] for k in ("BlueprintGeneratedClass", "UserDefinedStruct", "UserDefinedEnum")):
        raise ValueError(f"Incomplete cooked reflection: {counts}")
    return schemas, enums, dict(packages=len(inventory), exports=dict(counts),
                               cueCommit=reader.cue_commit,
                               containers=[p.name for p in reader.containers])


def collect(game, native_path, native, attrs, engine):
    headers = HeaderCoverage(native)
    # catalog_only avoids the registry lookup. Do not call Initialize(), which
    # also discovers user-installed containers.
    with _read_lock, open_assets(game, catalog_only=True) as reader:
        from CUE4Parse import Globals
        from CUE4Parse.MappingsProvider.Usmap import FileUsmapTypeMappingsProvider
        reader._provider.MappingsContainer = FileUsmapTypeMappingsProvider(str(native_path))
        previous = Globals.FatalObjectSerializationErrors
        try:
            Globals.FatalObjectSerializationErrors = True
            schemas, enums, summary = _collect(reader, headers, attrs)
        finally:
            Globals.FatalObjectSerializationErrors = previous
    linked = tuple(attrs.link(schemas))
    extra, summary["engineEnums"] = supplement(native, headers.imports, engine)
    result = mapping(native.schemas + linked, native.enum_definitions + extra + tuple(enums))
    return result, summary, headers
