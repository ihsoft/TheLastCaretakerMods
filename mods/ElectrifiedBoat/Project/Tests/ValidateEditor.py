"""Exercise the compiled weak-array read with two distinct actors and a null slot."""
import json
import os
from pathlib import Path
import unreal

actor = unreal.get_default_object(unreal.load_class(None, "/Game/Mods/ElectrifiedBoat/ModActor.ModActor_C"))
component = unreal.new_object(unreal.VoyageLevelInstanceComponent)
expected = [unreal.get_default_object(unreal.Actor), None, unreal.get_default_object(unreal.VoyageBoatPawn)]
component.set_editor_property("OwnedActors", expected)
for index, wanted in enumerate(expected):
    actual = actor.call_method("ReadOwnedActorAt", args=(component, index))
    if actual != wanted:
        raise ValueError(f"Unexpected weak actor at {index}: {actual}")
report = Path(os.environ["VOYAGE_EDITOR_TEST_RUN"]) / "editor-validation.json"
report.write_text(json.dumps(dict(status="passed", weakActorSlots=len(expected))), encoding="utf-8")
