"""Small fixtures for unittest cases running in an Unreal editor copy."""

import math
from pathlib import Path
import struct
from textwrap import dedent
import unittest

import unreal


def blueprint_class(package: str):
    """Resolve a Blueprint package such as /Game/Mods/Example/ModActor."""
    cls = unreal.load_class(None, f"{package}.{package.rsplit('/', 1)[-1]}_C")
    if cls is None:
        raise ValueError(f"Cannot load Blueprint class from {package}")
    return cls


def set_inputs(obj, **fields):
    """Set and verify Blueprint fixture fields that aren't editable on instances."""
    system = unreal.get_default_object(unreal.SystemLibrary)
    # Kismet's double setter also handles single-precision Blueprint properties.
    kinds = {bool: "Bool", float: "Double", int: "Int", str: "String"}
    for field, value in fields.items():
        current = obj.get_editor_property(field)
        if isinstance(current, unreal.EnumBase):
            kind, raw = "Byte", value.value
        elif current is None or isinstance(current, unreal.Object):
            kind, raw = "Object", value
        elif type(current) in kinds:
            kind, raw = kinds[type(current)], value
        else:
            raise TypeError(f"Unsupported fixture field {field} on {obj}: {type(current)}")
        system.call_method(f"Set{kind}PropertyByName", (obj, field, raw))
        actual = obj.get_editor_property(field)
        if actual == value:
            continue
        # Both Unreal float and double read back as Python float. Accept only
        # the exact single-precision conversion, never overflow or loss to zero.
        if kind == "Double" and actual != 0 and math.isfinite(actual):
            if actual == struct.unpack("f", struct.pack("f", value))[0]:
                continue
        raise ValueError(f"Could not set fixture {field} on {obj}: wanted {value}, got {actual}")


class EditorTestCase(unittest.TestCase):
    def write_ini(self, relative: str, text: str) -> Path:
        """Create one Content-relative INI for this test without replacing an existing file."""
        content = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_content_dir())).resolve()
        path = (content / relative).resolve()
        if Path(relative).anchor or not path.is_relative_to(content) or path.suffix.lower() != ".ini":
            raise ValueError(f"Expected an INI path relative to project Content: {relative}")
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8") as stream:
            self.addCleanup(path.unlink, missing_ok=True)
            stream.write(dedent(text))
        return path

    def spawn(self, actor_class):
        """Keep actor lifetime local to this test, including failed setup."""
        actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
        actor = actors.spawn_actor_from_class(actor_class, unreal.Vector())
        if actor is None:
            self.fail(f"Could not spawn {actor_class}")
        self.addCleanup(actors.destroy_actor, actor)
        return actor
