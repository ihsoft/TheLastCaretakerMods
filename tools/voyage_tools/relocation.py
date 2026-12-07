"""Same-directory relocation of a cooked Blueprint class and its default object."""

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Relocation:
    source: str
    new_name: str

    def __post_init__(self):
        if not re.fullmatch(r"/Game/(?:[A-Za-z0-9_]+/)*[A-Za-z0-9_]+", self.source):
            raise ValueError(f"Expected a /Game package: {self.source}")
        if not re.fullmatch(r"[A-Za-z0-9_]+", self.new_name) or self.name.casefold() == self.new_name.casefold():
            raise ValueError(f"Expected a different asset name: {self.new_name}")

    @property
    def name(self):
        return self.source.rsplit("/", 1)[1]

    @property
    def destination(self):
        return self.source.rsplit("/", 1)[0] + "/" + self.new_name

    @property
    def exports(self):
        return {self.name + "_C": self.new_name + "_C",
                "Default__" + self.name + "_C": "Default__" + self.new_name + "_C"}

    def rename_document(self, document: dict) -> None:
        """Change exact identities in a private UAssetGUI document, preserving indices."""
        names = document["NameMap"]
        replacements = {self.source: self.destination, **self.exports}
        if document["FolderName"] != self.source:
            raise ValueError(f"Expected package {self.source}")
        occupied = {n.casefold() for n in names}
        for old, new in replacements.items():
            if names.count(old) != 1 or new.casefold() in occupied:
                raise ValueError(f"Missing, ambiguous or occupied name: {old} -> {new}")
        exports = document["Exports"]
        for old in self.exports:
            if sum(obj["ObjectName"] == old for obj in exports) != 1:
                raise ValueError(f"Expected one Blueprint export named {old}")
        document["FolderName"] = self.destination
        document["NameMap"] = [replacements.get(n, n) for n in names]
        for obj in exports:
            obj["ObjectName"] = self.exports.get(obj["ObjectName"], obj["ObjectName"])

    def expected_exports(self, objects: list[dict]) -> None:
        """Describe the destination in the independent inspector's object model."""
        names = self.exports
        old_class = f"BlueprintGeneratedClass'{self.source}.{self.name}_C'"
        new_class = f"BlueprintGeneratedClass'{self.destination}.{self.new_name}_C'"

        def references(node):
            if isinstance(node, list):
                for item in node:
                    references(item)
            elif isinstance(node, dict):
                path = node.get("ObjectPath")
                if isinstance(path, str) and path.startswith(self.source + "."):
                    index = path[len(self.source) + 1:]
                    if not index.isdecimal():
                        raise ValueError(f"Unsupported local object reference: {path}")
                    node["ObjectPath"] = f"{self.destination}.{index}"
                    kind, quote, body = node["ObjectName"].partition("'")
                    if not quote or not body.endswith("'"):
                        raise ValueError(f"Invalid local object reference: {node['ObjectName']}")
                    owner, separator, suffix = body[:-1].partition(":")
                    node["ObjectName"] = (f"{names.get(kind, kind)}'{names.get(owner, owner)}"
                                          f"{separator}{suffix}'")
                for value in node.values():
                    references(value)

        for old, new in names.items():
            matches = [o for o in objects if o.get("Name") == old and o.get("Package") == self.source]
            if len(matches) != 1:
                raise ValueError(f"Expected one owned Blueprint export: {old}")
            matches[0].update(Name=new, Package=self.destination)
        for obj in objects:
            if obj.get("Class") == old_class:
                obj.update(Class=new_class, Type=self.new_name + "_C")
            references(obj)
