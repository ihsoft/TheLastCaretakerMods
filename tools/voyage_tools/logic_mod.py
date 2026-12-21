"""LogicMods entry point and cooked Blueprint checks."""

from dataclasses import dataclass, replace
import re

from .project_mod import ProjectMod


def _superclass(export):
    parent = export.get("SuperStruct")
    imported = export.get("Super")
    if parent and imported and parent != imported:
        raise ValueError(f"Conflicting cooked superclass references: {export.get('Name')}")
    return parent or imported


@dataclass(frozen=True)
class LogicMod(ProjectMod):
    """Package a ModActor for a compatible LogicMods loader."""

    logic = True
    actor_name: str | None = None

    def __post_init__(self):
        super().__post_init__()
        if self.actor_name is not None:
            object.__setattr__(self, "layout", replace(self.layout, actor_name=self.actor_name))

    @property
    def entry(self):
        return f"/Game/Mods/{self.layout.stem}/ModActor"

    @property
    def entry_class(self):
        return self.entry + ".ModActor_C"

    def _verify_entry(self, run, game, container, packages):
        if self.entry not in packages:
            raise ValueError(f"Missing LogicMod entry: {self.entry}")

        with game.open_assets(container) as reader:
            def read_package(package):
                return reader.load(package).objects

            self._check_actor(read_package(self.entry), packages, read_package)
        return dict(entryClass=self.entry_class)

    def _check_actor(self, objects, packages=(), read_package=None):
        entry = self.entry
        classes = [o for o in objects if o.get("Name") == "ModActor_C"]
        defaults = [(i, o) for i, o in enumerate(objects) if o.get("Name") == "Default__ModActor_C"]
        if len(classes) != 1 or len(defaults) != 1:
            raise ValueError(f"Expected one ModActor class and default object in {entry}")
        actor = classes[0]
        index, cdo = defaults[0]
        if (actor.get("Type") != "BlueprintGeneratedClass" or actor.get("Package") != entry
                or actor.get("bCooked") is not True or "CLASS_Abstract" in actor.get("ClassFlags", "")
                or actor.get("ClassDefaultObject", {}).get("ObjectPath") != f"{entry}.{index}"
                or cdo.get("Package") != entry or cdo.get("Type") != "ModActor_C"
                or cdo.get("Class") != f"BlueprintGeneratedClass'{self.entry_class}'"
                or "RF_ClassDefaultObject" not in cdo.get("Flags", "")):
            raise ValueError(f"Invalid cooked ModActor: {self.entry_class}")
        parent = _superclass(actor)
        visited = {entry}
        while parent != dict(ObjectName="Class'Actor'", ObjectPath="/Script/Engine"):
            match = re.fullmatch(r"(/Game/[^.]+)\.(\d+)", (parent or {}).get("ObjectPath", ""))
            if not match or match[1] not in packages or match[1] in visited:
                raise ValueError(f"Cannot verify actor ancestry of {self.entry_class}: {parent}")
            package, index = match[1], int(match[2])
            visited.add(package)
            exports = read_package(package)
            if index >= len(exports):
                raise ValueError(f"Missing cooked parent export: {parent}")
            base = exports[index]
            if (base.get("Package") != package or base.get("Type") != "BlueprintGeneratedClass"
                    or parent.get("ObjectName") != f"BlueprintGeneratedClass'{base.get('Name')}'"):
                raise ValueError(f"Invalid cooked parent: {parent}")
            parent = _superclass(base)
