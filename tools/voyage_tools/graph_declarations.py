"""Sparse /Script/Voyage mirrors for authored Blueprints and tagged DataAssets."""

from collections import defaultdict
from dataclasses import replace

from .blueprint_header import _BlueprintHeader, blueprint_writable
from .native_stubs import _Declarations, _Header, _identifier
from .native_defaults import for_profile
from .reflection import Properties


def _weak_array(prop):
    return prop.type.kind == "Array" and prop.type.arguments[0].kind == "WeakObject"


def _member(key):
    if not isinstance(key, str) or key.count(".") > 1:
        raise ValueError(f"Expected Type or Owner.Member: {key!r}")
    owner, dot, name = key.partition(".")
    return _identifier(owner), _identifier(name) if dot else None


OPTIONS = {"exposeCallbacks": True, "writes": True, "stored": True, "serialized": False,
           "spawnable": False, "named": False, "subobjects": True}


def _root(spec):
    """Actor.Field binds a property. Actor.Instance=Type has no property binding."""
    if not isinstance(spec, str):
        raise ValueError(f"Expected Actor.Field or Actor.Instance=Type: {spec!r}")
    key, sep, target = spec.partition("=")
    owner, name = _member(key)
    if not name:
        raise ValueError(f"Expected Actor.Field or Actor.Instance=Type: {spec}")
    return owner, name, _identifier(target) if sep else None


def root_members(roots):
    required = set()
    owners = set()
    for spec in roots:
        owner, name, target = _root(spec)
        if owner in owners:
            raise ValueError(f"Multiple root components for {owner}")
        owners.add(owner)
        if target:
            required.update((owner, target))
        else:
            required.add(f"{owner}.{name}")
    return required


def validate_profile(profile):
    if (not isinstance(profile, dict) or profile.get("schema") != 1
            or set(profile) - OPTIONS.keys() - {"roots"} != {"schema", "members"}):
        raise ValueError("Expected schema 1 and members with supported declaration options")
    members = profile["members"]
    if not isinstance(members, list) or not all(isinstance(k, str) for k in members):
        raise ValueError("Expected a list of Type or Owner.Member declarations")
    if len(set(members)) != len(members):
        raise ValueError("Expected unique declarations in members")
    for key in members:
        _member(key)
    roots = profile.get("roots", [])
    if not isinstance(roots, list) or not root_members(roots).issubset(members):
        raise ValueError("Expected root components with selected declarations")
    for option, qualified in OPTIONS.items():
        values = profile.get(option, [])
        if (not isinstance(values, list) or any(k not in members or ("." in k) != qualified for k in values)
                or len(set(values)) != len(values)):
            raise ValueError(f"Expected unique selected declarations in {option}")


def _layout_checks(cpp, schema, size, alignment, offsets):
    # Shipping FName has two words. Editor builds also retain the display index.
    # Primary IDs and soft paths each embed two names. Container elements live
    # outside the enclosing struct and contribute no inline name adjustment.
    names = 0
    checks = []

    def adjusted(value):
        return f"{value} + {names} * (sizeof(FName) - 8)" if names else str(value)

    for prop in schema.properties:
        field = _identifier(prop.name)
        checks.append(f"static_assert(STRUCT_OFFSET({cpp}, {field}) == {adjusted(offsets[field])});")
        if prop.type.kind == "Name":
            names += 1
        elif prop.type.kind == "SoftObject" or str(prop.type) == "Struct<PrimaryAssetId>":
            names += 2
    checks.append(f"static_assert(sizeof({cpp}) == {adjusted(size)} && alignof({cpp}) == {alignment});")
    return checks


class _GraphHeader(_BlueprintHeader):
    engine_structs = _Header.engine_structs | {"Vector2D", "Rotator", "PrimaryAssetType", "HitResult", "InputActionInstance"}
    engine_classes = dict(_Header.engine_classes, Character="GameFramework/Character.h",
                          PrimitiveComponent="Components/PrimitiveComponent.h",
                          GameInstanceSubsystem="Subsystems/GameInstanceSubsystem.h",
                          SaveGame="GameFramework/SaveGame.h", PlayerState="GameFramework/PlayerState.h",
                          PrimaryDataAsset="Engine/DataAsset.h", InputAction="InputAction.h",
                          PlayerController="GameFramework/PlayerController.h", TextBlock="Components/TextBlock.h",
                          PanelWidget="Components/PanelWidget.h", Border="Components/Border.h",
                          Pawn="GameFramework/Pawn.h", HUD="GameFramework/HUD.h",
                          BlueprintFunctionLibrary="Kismet/BlueprintFunctionLibrary.h",
                          UserWidget="Blueprint/UserWidget.h", ProgressBar="Components/ProgressBar.h",
                          Widget="Components/Widget.h", TickableWorldSubsystem="Subsystems/WorldSubsystem.h",
                          Texture2D="Engine/Texture2D.h", StreamableRenderAsset="Engine/StreamableRenderAsset.h",
                          MaterialInterface="Materials/MaterialInterface.h",
                          PhysicalMaterial="PhysicalMaterials/PhysicalMaterial.h", VoyageBaseDataAsset="VoyagePrimaryAsset.h",
                          SoundCue="Sound/SoundCue.h", Image="Components/Image.h",
                          World="Engine/World.h", Controller="GameFramework/Controller.h",
                          DamageType="GameFramework/DamageType.h", CameraComponent="Camera/CameraComponent.h",
                          PawnComponent="Components/PawnComponent.h", SoundBase="Sound/SoundBase.h",
                          InputMappingContext="InputMappingContext.h",
                          ProjectileMovementComponent="GameFramework/ProjectileMovementComponent.h",
                          GameUserSettings="GameFramework/GameUserSettings.h",
                          DeveloperSettings="Engine/DeveloperSettings.h")

    def __init__(self, mappings, profile, functions, targets, delegates=None, layouts=None, interfaces=None, *, supplied=()):
        # Project selected members onto a private view. The existing writer still
        # checks its complete local layout and orders declarations by dependency.
        super().__init__(replace(mappings, types=mappings.types.copy()), _Declarations(),
                         targets=targets, callbacks=profile.get("exposeCallbacks", []))
        self.supplied = set(supplied)
        self.interfaces = interfaces or {}
        self.hints.spawnable.update(profile.get("spawnable", []))
        self.named = set(profile.get("named", []))
        self.inline_targets = set()
        self.delegates = delegates or {}
        self.layouts = dict(layouts or {})
        self.checked = set()
        self.exposed = set(profile["members"])
        self.writes = set(profile.get("writes", []))
        self.stored = set(profile.get("stored", []))
        self.weak_arrays = defaultdict(set)
        self.serialized = set(profile.get("serialized", []))
        for key in profile.get("subobjects", []):
            self.add_subobject(key)
        for spec in profile.get("roots", []):
            owner, name, target = _root(spec)
            self.add_subobject(f"{owner}.{name}", root=True, component=target)
        self.config = set()
        self.primary = set()
        self.abstract_targets = set()
        selected = defaultdict(set)
        for key in sorted(self.exposed):
            owner, field = _member(key)
            schema = mappings.types.get(owner)
            if schema is None or schema.package != "/Script/Voyage":
                raise ValueError(f"Unknown Voyage declaration owner: {owner}")
            if owner in self.engine_classes:
                raise ValueError(f"Declaration is already supplied by {self.engine_classes[owner]}: {key}")
            if owner in mappings.classes:
                self.roots.add(owner)
                if any(s.name == "VoyageBaseDataAsset" for s in mappings.lineage(owner)):
                    self.primary.add(owner)
            if key in self.stored and (field not in schema.properties or key in self.writes
                                       or schema.properties[field].type.kind == "MulticastDelegate"):
                raise ValueError(f"Expected a storage-only property: {key}")
            if key in self.stored and schema.properties[field].instanced:
                self.inline_targets.add(self.instanced_target(key, schema.properties[field]))
            if field in schema.properties and key not in self.stored and _weak_array(schema.properties[field]):
                if owner not in mappings.classes or key in self.writes or schema.parent == "Interface":
                    raise ValueError(f"Only read-only weak arrays on classes can be exposed to Blueprint: {key}")
                self.weak_arrays[owner].add(field)
            if key in self.callbacks and field in schema.properties:
                raise ValueError(f"Expected a private callback, got a property: {key}")
            if key in self.writes and (field not in schema.properties or
                                       schema.properties[field].type.kind == "MulticastDelegate"):
                raise ValueError(f"Expected a writable property: {key}")
            if field is None:
                if owner in self.named and owner in mappings.classes:
                    raise ValueError(f"Expected a value struct: {key}")
                if owner in self.serialized and owner not in mappings.classes:
                    raise ValueError(f"Expected a class: {key}")
                selected[owner].add(None)
                continue
            if field not in schema.properties:
                if key in self.delegates or owner not in mappings.classes:
                    raise ValueError(f"Unknown field: {key}")
                self.select_method(key, functions)
            elif schema.properties[field].type.kind in ("Delegate", "MulticastDelegate"):
                if key not in self.delegates:
                    raise ValueError(f"Missing registered delegate signature for {key}")
            elif key in self.delegates:
                raise ValueError(f"Expected a delegate: {key}")
            selected[owner].add(field)

        # Classes expose only requested properties. For named reads of a
        # struct retain the prefix through the last requested field. Referenced
        # value types without an explicit projection keep their entire layout.
        for name, schema in mappings.types.items():
            if schema.package != "/Script/Voyage":
                continue
            fields = selected.get(name, set())
            props = [p for p in schema.properties if p.name in fields]
            if name in mappings.classes:
                if name in self.serialized:
                    continue
                props = [replace(p, index=i) for i, p in enumerate(props)]
                if any((p.flags or 0) & 0x4000 for p in props):
                    self.config.add(name)
            elif name in self.named:
                if not props:
                    raise ValueError(f"Select fields for named struct {name}")
                props = [replace(p, index=i) for i, p in enumerate(props)]
                self.layouts.pop(name, None)
            elif None in fields:
                if name not in self.layouts:
                    raise ValueError(f"Missing registered value layout: {name}")
                continue
            elif props and all(f"{name}.{p.name}" in self.stored for p in props):
                # Tagged payloads can project fields by name. Do not materialize
                # intervening defaults in every element of an array or map.
                props = [replace(p, index=i) for i, p in enumerate(props)]
                self.layouts.pop(name, None)
            elif props:
                props = [p for p in schema.properties if p.index <= props[-1].index]
            else:
                continue
            self.mappings.types[name] = replace(schema, properties=Properties(props), slots=len(props))
        self.struct_roots = selected.keys() - self.roots

    def add_subobject(self, key, *, root=False, component=None):
        owner, field = _member(key)
        schema = self.mappings.classes.get(owner)
        if not schema or not any(s.name == "Actor" for s in self.mappings.lineage(owner)):
            raise ValueError(f"Expected an actor to own {key}")
        members = self.hints.constructors.setdefault(owner, {})
        if component:
            if any(instance.casefold() == field.casefold() for _, instance, _, _ in members.values()):
                raise ValueError(f"Duplicate component instance: {key}")
            target = component
        else:
            # Use the declared class even if a child overrides the type.
            if field not in schema.properties:
                raise ValueError(f"Missing component property: {key}")
            target = self.instanced_target(key, schema.properties[field])
        if (target not in self.mappings.classes
                or (self.mappings.types[target].flags or 0) & 1  # CLASS_Abstract
                or not any(s.name == "ActorComponent" for s in self.mappings.lineage(target))):
            raise ValueError(f"Expected a concrete component for {key}, found {target}")
        if root and not any(s.name == "SceneComponent" for s in self.mappings.lineage(target)):
            raise ValueError(f"Expected a scene component for root {key}, found {target}")
        members[None if component else field] = (target, field, root, None)

    def declare(self, name, *, is_class):
        if name == "AnchorData" and not is_class:
            self.includes.add("Components/CanvasPanelSlot.h")
            return "FAnchorData"
        if name in self.supplied:
            self.includes.add("VoyageItemMirrors.h")
            if name in self.roots or name in self.struct_roots:
                raise ValueError(f"Already generated by the item importer: {name}")
            return ("U" if is_class else "F") + name
        if name not in (self.engine_classes if is_class else self.engine_structs):
            schema = self.mappings.types.get(name)
            if not schema or schema.package != "/Script/Voyage":
                raise ValueError(f"Missing engine include or unsupported native type: {name}")
        if is_class and name not in self.engine_classes and self.mappings.types[name].parent == "Interface":
            return self.declare_interface(name)
        result = super().declare(name, is_class=is_class)
        if not is_class and name in self.layouts and name in self.blocks:
            size, alignment, offsets = self.layouts[name]
            schema = self.mappings.types[name]
            if len(schema.properties) == len(offsets) and name not in self.checked:
                self.checked.add(name)
                checks = _layout_checks(result, schema, size, alignment, offsets)
                self.blocks[name] += "\n" + "\n".join(checks)
        return result

    def declare_interface(self, name):
        cpp = "U" + _identifier(name)
        if name not in self.blocks and name not in self.visiting:
            self.includes.add("UObject/Interface.h")
            self.visiting.append(name)
            methods = list(self.methods(name, cpp))
            self.visiting.pop()
            self.blocks[name] = "\n".join([
                "UINTERFACE(BlueprintType)", f"class VOYAGE_API {cpp} : public UInterface",
                "{", "    GENERATED_BODY()", "};", "", f"class VOYAGE_API I{name}",
                "{", "    GENERATED_BODY()", "public:", *methods, "};",
            ])
        return cpp

    def class_bases(self, name, parent):
        interfaces = sorted(self.interfaces.get(name, set()) & self.roots)
        for interface in interfaces:
            self.declare_interface(interface)
        return ", public ".join([parent, *("I" + interface for interface in interfaces)])

    def class_macro(self, name, meta):
        tags = ["BlueprintType"]
        if name in self.config:
            tags.append("Config=Game")
        flags = self.mappings.types[name].flags or 0
        if name in self.inline_targets and self.inline_class(name):
            tags += ["EditInlineNew", "Blueprintable"]
        if flags & 1:  # CLASS_Abstract
            tags.append("Abstract")
        if self.mappings.types[name].parent == "DamageType":
            tags.append("Const")
        return f"UCLASS({', '.join(tags)}{meta})"

    def struct_base(self, schema):
        if schema.parent == "InputActionInstance":
            self.includes.add("InputAction.h")
            return " : public FInputActionInstance"
        if schema.parent and self.mappings.types[schema.parent].package == "/Script/Voyage":
            return " : public " + self.declare(schema.parent, is_class=False)
        return super().struct_base(schema)

    def struct_macro(self, name):
        return "USTRUCT(BlueprintType)"

    def enum(self, name, *, scoped=True):
        if name in self.supplied:
            self.includes.add("VoyageItemMirrors.h")
            return name if scoped else f"TEnumAsByte<{name}>"
        if name == "EMouseLockMode":
            return super().enum(name)
        definitions = [e for e in self.mappings.enum_definitions if e.name == name]
        if len(definitions) != 1 or definitions[0].package != "/Script/Voyage":
            raise ValueError(f"Expected one native Voyage enum: {name}")
        return super().enum(name, blueprint=True, scoped=scoped)

    def cpp(self, t, key, *, nested=False):
        # Unselected storage slots need serialization identity only. Use the
        # same opaque references as the complete native Blueprint mirrors.
        owner = key.split(".", 1)[0]
        if key not in self.exposed and (owner in self.serialized or owner not in self.layouts):
            if t.kind in ("Object", "WeakObject", "SoftObject", "MulticastDelegate"):
                return super().cpp(t, key, nested=nested)
        if t.kind in ("Object", "SoftObject", "WeakObject"):
            kind, target = self.registered_target(t, key)
            if owner in self.named and target in self.roots and kind == "Object":
                # The referenced class can itself implement an interface whose
                # methods take this struct. Its full definition follows the value.
                prefix = "A" if any(t.name == "Actor" for t in self.mappings.lineage(target)) else "U"
                cpp = prefix + _identifier(target)
                self.forward.add(cpp)
                return f"TObjectPtr<{cpp}>"
            result = self.object_reference(kind, target)
            if kind == "Class" and (self.mappings.types[target].flags or 0) & 1:
                self.abstract_targets.add(key)
            return result
        if t.kind in ("Delegate", "MulticastDelegate"):
            name, spec = self.delegates[key]
            if (spec["signature"] != "decoded" or spec["returnType"] != "void"
                    or not isinstance(spec.get("parameters"), list)):
                raise ValueError(f"Unsupported delegate signature for {key}")
            multicast = t.kind == "MulticastDelegate"
            params = [self.parameter(arg, key, delegate=t.kind) for arg in spec["parameters"]]
            # A delegate is declared before its owner, even with a self parameter.
            if any(arg["type"] == f"Object<{owner}>" for arg in spec["parameters"]):
                self.forward.add(self.declare(owner, is_class=True))
            return self.dynamic_delegate(name, params, multicast=multicast)
        return super().cpp(t, key, nested=nested)

    def field(self, owner, name, ctype, suffix):
        key = f"{owner}.{name}"
        prop = self.mappings.types[owner].properties[name]
        if suffix and (owner not in self.serialized or key in self.exposed):
            raise ValueError(f"Unsupported static array: {key}")
        tags = []
        if owner in self.config and (prop.flags or 0) & 0x4000:
            tags.append("Config")
        if key in self.stored or owner in self.primary and (prop.flags or 0) & 1:  # CPF_Edit
            tags.append("EditAnywhere")
            if key in self.stored and prop.instanced:
                tags.append("Instanced")
            if key in self.abstract_targets:
                tags.append('meta=(AllowAbstract="true")')
        if key in self.stored:
            tags.append('Category="Voyage"')
        elif key in self.exposed and name not in self.weak_arrays[owner]:
            access = "BlueprintReadOnly"
            if prop.type.kind == "MulticastDelegate":
                access = "BlueprintAssignable"
            elif key in self.writes or blueprint_writable(prop):
                access = "BlueprintReadWrite"
            tags += [access, 'Category="Voyage"']
        default = " = 0" if not suffix and ctype in ("int32", "int64", "uint32", "float", "bool") else ""
        # UObjects are zero-filled by Unreal. Native structs are also
        # constructed in ordinary C++ storage, including Make Struct defaults.
        if owner not in self.mappings.classes and not suffix:
            if prop.type.kind == "Enum" or ctype in ("uint8", "int8", "int16", "uint16", "uint64", "double"):
                default = "{}"
            elif ctype == "FLinearColor":
                default = " = FLinearColor::Transparent"
            elif ctype in ("FVector", "FVector3f", "FVector2D"):
                default = f" = {ctype}::ZeroVector"
            elif ctype == "FRotator":
                default = " = FRotator::ZeroRotator"
        line = f"    UPROPERTY({', '.join(tags)}) {ctype} {name}{suffix}{default};"
        if owner in self.layouts and prop.index:
            offsets = self.layouts[owner][2]
            previous = list(self.mappings.types[owner].properties)[prop.index - 1]
            # A native-only field can sit between reflected fields. Keep its
            # footprint without inventing a UPROPERTY or a serialization slot.
            width = {"WeakObject": 8, "Object": 8, "Int": 4, "Float": 4, "Bool": 1}.get(previous.type.kind)
            if width and offsets[name] - offsets[previous.name] >= width + 8:
                gap = offsets[name] - offsets[previous.name] - width
                line = f"    uint8 PaddingBefore{name}[{gap}]{{}};\n" + line
        if owner in self.layouts and prop.type.kind in ("Map", "Set"):
            # The Win64 game can store native-only state after the final
            # reflected container. Preserve it without adding a reflected slot.
            size, alignment, offsets = self.layouts[owner]
            if name == next(reversed(offsets)) and alignment == 8 and size - offsets[name] > 80:
                line += f"\n    uint8 NativeTail[{size - offsets[name]} - sizeof({name})]{{}};"
        return line

    def methods(self, name, cpp):
        # UHT accepts a weak member, but the array requires its element to
        # also be a valid Blueprint parameter. Set visibility after linking.
        if arrays := self.weak_arrays.get(name):
            self.includes.add("UObject/UnrealType.h")
            yield "    virtual void PostCDOContruct() override"
            yield "    {"
            yield "        Super::PostCDOContruct();"
            yield "        if (GetClass() != StaticClass()) return;"
            for member in sorted(arrays):
                yield "        {"
                yield "            auto* Array = FindFProperty<FArrayProperty>("
                yield f"                StaticClass(), GET_MEMBER_NAME_CHECKED({cpp}, {_identifier(member)}));"
                yield "            check(Array && CastField<FWeakObjectProperty>(Array->Inner));"
                yield "            Array->SetPropertyFlags(CPF_BlueprintVisible | CPF_BlueprintReadOnly);"
                yield "        }"
            yield "    }"
        yield from super().methods(name, cpp)


def render_selection(mappings, profile, evidence, *, supplied=(), defaults=None):
    """Return the mirror and its generated type closure for one member selection."""
    if not profile["members"]:
        return "#pragma once\n", set()
    writer = _GraphHeader(mappings, profile, *evidence, supplied=supplied)
    header = writer.render_inline("RuntimeContracts", sorted(writer.roots),
                                  structs=sorted(writer.struct_roots), defaults=defaults)
    types = {name if not name.startswith("$") else name[1:] + "__DelegateSignature"
             for name in writer.blocks}
    return header, types


def generate_header(game, profile, *, supplied=(), defaults=None):
    from .editor_reflection import declarations

    validate_profile(profile)
    if defaults is None:
        defaults = for_profile(game, profile)
    evidence = declarations(game, profile["members"]) if profile["members"] else ()
    return render_selection(game.reflection, profile, evidence, supplied=supplied, defaults=defaults)[0]
