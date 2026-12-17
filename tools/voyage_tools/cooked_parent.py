"""Keep a relocated cooked Blueprint as the real parent of a project class."""

from dataclasses import dataclass
from pathlib import Path

from .assets import load_uasset_api, virtual_path
from . import retoc


@dataclass(frozen=True)
class CookedParent:
    package: str
    destination: str
    preserve_instances: bool = False

    def __post_init__(self):
        virtual_path(self.package)
        virtual_path(self.destination)
        if type(self.preserve_instances) is not bool:
            raise ValueError("preserve_instances must be a boolean")
        if self.name.casefold() == self.parent_name.casefold():
            raise ValueError("The parent needs a distinct Blueprint name to avoid an ubergraph override")

    @property
    def name(self):
        return self.package.rsplit("/", 1)[1]

    @property
    def parent_name(self):
        return self.destination.rsplit("/", 1)[1]

    def source_recipe(self):
        # Template overrides affect the child at cook time only.
        return dict(package=self.package, cookedParent=self.destination)

    def renames(self, names, exports):
        # Names are referenced by index throughout the bytecode. Keep all indices.
        old, new = self.name, self.parent_name
        changes = {self.package: self.destination}
        for pattern in ("{}_C", "Default__{}_C", "ExecuteUbergraph_{}"):
            source = pattern.format(old)
            if pattern.startswith("ExecuteUbergraph_") and source not in exports:
                continue  # A data-only Blueprint can have no event graph.
            if exports.count(source) != 1:
                raise ValueError(f"Expected one {source} export in {self.package}")
            changes[source] = pattern.format(new)
        occupied = {name.casefold() for name in names}
        for source, target in changes.items():
            if names.count(source) != 1 or target.casefold() in occupied:
                raise ValueError(f"Ambiguous Blueprint rename: {source} -> {target}")
        return changes

    def extract(self, game, work: Path, target: Path):
        with game.open_assets() as reader:
            retoc.extract_package(work / "extract", reader.containers, self.package, work / "stock")
        source = work / "stock" / virtual_path(self.package)
        if not source.is_file() or not source.with_suffix(".uexp").is_file():
            raise ValueError(f"Missing cooked Blueprint pair for {self.package}")
        if any(source.with_suffix(ext).exists() for ext in (".ubulk", ".uptnl", ".m.ubulk")):
            raise ValueError(f"Cooked parents with bulk sidecars are unsupported: {self.package}")
        load_uasset_api()
        from UAssetAPI import CustomSerializationFlags, UAsset
        from UAssetAPI.UnrealTypes import EngineVersion, FString

        def read(path):
            return UAsset(str(path), EngineVersion.VER_UE5_8, None, CustomSerializationFlags.SkipParsingExports)

        asset = read(source)
        if str(asset.FolderName) != self.package:
            raise ValueError(f"Unexpected cooked package identity: {asset.FolderName}")
        names = [str(n) for n in asset.GetNameMapIndexList()]
        exports = [str(e.ObjectName) for e in asset.Exports]
        changes = self.renames(names, exports)
        payload = source.with_suffix(".uexp").read_bytes()
        if not payload or any(self.package.encode(enc) in payload for enc in ("ascii", "utf-16-le")):
            raise ValueError(f"Cannot relocate opaque payload with embedded package path: {self.package}")
        unchanged = work / "roundtrip.uasset"
        asset.Write(str(unchanged))
        if (source.read_bytes() != unchanged.read_bytes()
                or payload != unchanged.with_suffix(".uexp").read_bytes()):
            raise ValueError(f"Cooked parent did not round-trip: {self.package}")

        asset.FolderName = FString(self.destination)
        for old, new in changes.items():
            asset.SetNameReference(names.index(old), FString(new))
        asset.Write(str(target))
        result = read(target)
        if (payload != target.with_suffix(".uexp").read_bytes()
                or str(result.FolderName) != self.destination
                or [str(n) for n in result.GetNameMapIndexList()] != [changes.get(n, n) for n in names]
                or [str(e.ObjectName) for e in result.Exports] != [changes.get(n, n) for n in exports]):
            raise ValueError(f"Unexpected changes to cooked parent {self.destination}")

    def verify(self, reader):
        parent = self.destination + "." + self.parent_name + "_C"
        template = self.destination + ".Default__" + self.parent_name + "_C"
        if reader.blueprint_bases(self.package) != (parent, template):
            raise ValueError(f"Expected {self.package} to inherit {parent} and use its default object")
        if self.preserve_instances:
            self._verify_instances(reader)

    def _verify_instances(self, reader):
        # A streamed map imports the original public paths directly. An inherited
        # component is insufficient unless it is exported again on the child.
        original = reader.public_exports(self.destination)
        child = reader.public_exports(self.package)
        parent_name = self.parent_name + "_C"
        child_name = self.name + "_C"
        roots = {parent_name: child_name, "Default__" + parent_name: "Default__" + child_name}
        if not roots.keys() <= original.keys():
            raise ValueError(f"Missing public parent class or default object in {self.destination}")
        for old, (kind, _) in original.items():
            root, sep, nested = old.partition(":")
            if root not in roots:
                continue
            new = roots[root] + sep + nested
            if new not in child:
                raise ValueError(f"Missing public instance export {self.package}.{new}")
            actual_kind, template = child[new]
            if kind == self.destination + "." + parent_name:
                kind = self.package + "." + child_name
            if actual_kind != kind:
                raise ValueError(f"Unexpected class for {self.package}.{new}: {actual_kind}")
            if new != child_name and template != self.destination + "." + old:
                raise ValueError(f"Unexpected template for {self.package}.{new}: {template}")
