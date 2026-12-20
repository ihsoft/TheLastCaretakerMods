"""Check compiled SmartOutlet decisions without running game services."""
import json
import os
from pathlib import Path
import runpy

import unreal


def blueprint(name):
    return unreal.load_class(None, f"/Game/Mods/SmartOutlet/{name}.{name.rsplit('/', 1)[-1]}_C")


actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
normal = unreal.ModuleSocketType.ST_ANY
inlet = unreal.ModuleSocketType.ST_INPUT
outlet = unreal.ModuleSocketType.ST_OUTPUT


def set_input(obj, field, value, kind="Object"):
    # Blueprint variables are not editable in the Details panel on instances.
    system = unreal.get_default_object(unreal.SystemLibrary)
    system.call_method(f"Set{kind}PropertyByName", (obj, field, value))


def check_modes(controller, storage):
    profile = unreal.new_object(blueprint("Settings/BP_StorageProfile"))
    rule_class = blueprint("Settings/BP_OutletRule")
    for mode, field, low, high in [(inlet, "InputRule", .15, .90), (outlet, "OutputRule", .125, .875)]:
        rule = unreal.new_object(rule_class)
        set_input(rule, "IsInput", mode == inlet, "Bool")
        set_input(rule, "Direction", mode.value, "Byte")
        set_input(rule, "LowFraction", low, "Double")
        set_input(rule, "HighFraction", high, "Double")
        set_input(profile, field, rule)

    set_input(controller, "Profile", profile)
    set_input(controller, "Storage", storage)
    set_input(controller, "SocketName", "PortA", "String")
    for current, following, hint in [
        (normal, inlet, "Set smart input 15/90 (now: normal)"),
        (inlet, outlet, "Set smart output 87.5/12.5 (now: smart input 15/90)"),
        (outlet, normal, "Set normal (now: smart output 87.5/12.5)"),
    ]:
        set_input(controller, "Mode", current.value, "Byte")
        assert controller.call_method("GetNextMode") == following, current
        assert controller.call_method("GetModeHint") == hint, current

    # Remembering the selected mode must not affect another socket.
    other = "SmartOutlet.Mode.v1.PortB.output"
    storage.set_editor_property("tags", [other, "Unrelated"])
    controller.call_method("RestoreMode")
    set_input(controller, "Mode", inlet.value, "Byte")
    controller.call_method("RememberMode")
    set_input(controller, "Mode", normal.value, "Byte")
    controller.call_method("RestoreMode")
    assert controller.get_editor_property("Mode") == inlet

    set_input(controller, "Rule", profile.get_editor_property("InputRule"))
    controller.call_method("RestoreLatch")
    for enabled in (False, True):
        set_input(controller, "Enabled", enabled, "Bool")
        controller.call_method("RememberLatch")
        set_input(controller, "Enabled", not enabled, "Bool")
        controller.call_method("RestoreLatch")
        assert controller.get_editor_property("Enabled") == enabled

    # A saved mode removed from settings should fall back to normal.
    set_input(profile, "InputRule", None)
    controller.call_method("RestoreMode")
    assert controller.get_editor_property("Mode") == normal
    assert controller.call_method("GetNextMode") == outlet
    set_input(profile, "OutputRule", None)
    assert controller.call_method("GetNextMode") == normal
    assert {other, "Unrelated"} <= {str(tag) for tag in storage.get_editor_property("tags")}


def check_port_restore(controller):
    port = unreal.new_object(unreal.VoyageModuleSocketViewComponent)
    set_input(controller, "Port", port)
    # ReleasePort also notifies the module. Only the restored port data is under test.
    set_input(controller, "Module", unreal.new_object(unreal.VoyageModuleComponent))
    data = port.get_editor_property("Port")
    data.type = normal
    data.bandwidth = unreal.ModuleSocketBandwidth(input=42, output=73, item_bandwidth_in_kg=9)
    port.set_editor_property("Port", data)
    controller.call_method("CapturePortSettings")
    set_input(controller, "OwnsPort", True, "Bool")
    data.type = outlet
    data.bandwidth = unreal.ModuleSocketBandwidth(input=0, output=0, item_bandwidth_in_kg=9)
    port.set_editor_property("Port", data)
    controller.call_method("ReleasePort")
    restored = port.get_editor_property("Port")
    assert restored.type == normal
    assert (restored.bandwidth.input, restored.bandwidth.output, restored.bandwidth.item_bandwidth_in_kg) == (42, 73, 9)


def check_research(manager):
    skill = unreal.new_object(unreal.VoyageSkill)
    parent = unreal.new_object(unreal.VoyageSkill)
    methods = unreal.VoyageSkillUnlockMethod
    data = skill.get_editor_property("Unlock")
    data.unlock_method, data.requirement, data.cost, data.parent_skill = methods.NEVER, 30, 2, parent
    skill.set_editor_property("Unlock", data)
    assert not manager.call_method("ApplyResearchTier", (None,))
    for _ in range(2):
        assert manager.call_method("ApplyResearchTier", (skill,))
        applied = skill.get_editor_property("Unlock")
        assert (applied.unlock_method, applied.requirement) == (methods.TIER, 11)
        assert (applied.cost, applied.parent_skill) == (2, parent)
    manager.call_method("RestoreResearchTier")
    restored = skill.get_editor_property("Unlock")
    assert (restored.unlock_method, restored.requirement) == (methods.NEVER, 30)

    # A later change by another owner takes precedence over restoration.
    assert manager.call_method("ApplyResearchTier", (skill,))
    data = skill.get_editor_property("Unlock")
    data.requirement = 7
    skill.set_editor_property("Unlock", data)
    manager.call_method("RestoreResearchTier")
    assert skill.get_editor_property("Unlock").requirement == 7


mod = Path(os.environ["VOYAGE_EDITOR_TEST_MOD"])
validate = runpy.run_path(str(mod / "Settings/validate_template.py"))["validate"]
validate(mod / "Assets/SmartOutlet.ini")
controller = actors.spawn_actor_from_class(blueprint("BP_OutletController"), unreal.Vector())
storage = actors.spawn_actor_from_class(unreal.VoyageModuleActor, unreal.Vector())
manager = actors.spawn_actor_from_class(blueprint("ModActor"), unreal.Vector())
try:
    check_modes(controller, storage)
    check_port_restore(controller)
    check_research(manager)
finally:
    for actor in (controller, storage, manager):
        actors.destroy_actor(actor)

report = Path(os.environ["VOYAGE_EDITOR_TEST_RUN"]) / "editor-validation.json"
report.write_text(json.dumps({"status": "passed", "checks": ["template", "modes and tags", "release", "research"]}))
