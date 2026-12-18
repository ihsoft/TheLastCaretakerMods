"""Focused package views for an open reader, independent of a persistent catalog."""

from dataclasses import asdict
from pathlib import Path

from .cli import inspection_output
from .native import write


def _functions(package, name=None):
    for ordinal, obj in package.exports.items():
        if obj.get("Type") == "Function" and (name is None or obj.get("Name") == name):
            yield ordinal, obj


def operations(package, function=None):
    """Reuse AssetNav's Kismet decoder on a single detached inspection."""
    from tools.asset_nav import kismet

    entries = kismet.entry_points(package)
    functions = list(_functions(package, function))
    if function is not None and len(functions) != 1:
        raise ValueError(f"Expected one readable function {function}, found {len(functions)}")
    for ordinal, obj in functions:
        script = obj.get("ScriptBytecode")
        if not isinstance(script, list) or any(not isinstance(n, dict) or not n.get("Token") for n in script):
            yield dict(ordinal=ordinal, function=obj["Name"], kind="unavailable")
            continue
        for offset, path, token, site in kismet.instructions(script, entries.get(ordinal, ())):
            yield dict(ordinal=ordinal, function=obj["Name"], offset=offset, field=path, token=token,
                       **{k: v for k, v in asdict(site).items() if v is not None})


def view(package, focus="exports", *, function=None):
    if focus not in ("exports", "functions", "components", "references", "logic"):
        raise ValueError(f"Unknown package view: {focus}")
    if focus == "references":
        from tools.asset_nav.graph import references
        for ordinal, field, kind, target, suffix in references(package):
            yield dict(ordinal=ordinal, field=field, kind=kind, target=target, suffix=suffix)
    elif focus == "logic":
        yield from operations(package, function)
    else:
        for ordinal, obj in package.exports.items():
            kind = obj.get("Type") or ""
            if focus == "functions" and kind != "Function":
                continue
            if focus == "components" and not (kind.endswith("Component") or kind == "SCS_Node"):
                continue
            row = dict(ordinal=ordinal, name=obj.get("Name"), type=kind)
            if kind.endswith("GeneratedClass"):
                row["parent"] = obj.get("Super") or obj.get("SuperStruct")
            if kind == "SCS_Node":
                props = obj.get("Properties") or {}
                row.update(variable=props.get("InternalVariableName"), template=props.get("ComponentTemplate"))
            yield row


def declarations(mapping, name=None, field=None):
    """Find original declarations across all owners, including duplicate short names."""
    if not name and not field:
        raise ValueError("Expected a type name or --field")
    for schema in mapping.schemas:
        if (name and schema.name != name) or (field and field not in schema.properties):
            continue
        fields = [dict(name=p.name, type=str(p.type), index=p.index, arraySize=p.array_size)
                  for p in schema.properties if not field or p.name == field]
        yield dict(package=schema.package, name=schema.name, parent=schema.parent, fields=fields)
    if not field:
        for enum in mapping.enum_definitions:
            if enum.name == name:
                yield dict(package=enum.package, name=enum.name, entries=enum.entries)


def schema(game, args):
    rows = list(declarations(game.reflection, args.name, args.field))
    return dict(steamBuildId=game.steam_build_id, count=len(rows), declarations=rows)


def arguments(actions):
    mesh = actions.add_parser("mesh", help="Inspect a cooked StaticMesh and check its shipping buffers")
    mesh.add_argument("package", help="Exact Unreal package name")
    mesh.add_argument("--container", type=Path, help="Require the mesh in this mod .utoc")
    mesh.add_argument("--decode-nanite", action="store_true", help="Require and decode Nanite triangles")
    mesh.set_defaults(operation=inspect_mesh)
    types = actions.add_parser("schema", help="Read USMAP type or enum declarations or find owners of a field")
    types.add_argument("name", nargs="?")
    types.add_argument("--field", help="Exact declared field name")
    types.set_defaults(operation=schema)
    for action, help_text in (("find", "Search the live package inventory without loading exports"),
                              ("inspect", "Inspect one package from the game or an exact mod"),
                              ("extract", "Extract one split package with retoc")):
        parser = actions.add_parser(action, help=help_text)
        parser.add_argument("--container", type=Path, help="Only packages owned by this mod .utoc")
        if action == "find":
            parser.add_argument("text", nargs="?", default="", help="Case-insensitive path fragment")
        else:
            parser.add_argument("package", help="Exact Unreal package name or inventory path")
        if action != "extract":
            parser.add_argument("--limit", type=int, default=25)
            parser.add_argument("--save", action="store_true", help="Save the complete result under Tmp")
        if action == "inspect":
            selection = parser.add_mutually_exclusive_group()
            selection.add_argument("--view", choices=("exports", "functions", "components", "references", "logic"))
            selection.add_argument("--function", help="Calls and field accesses in one function")
            selection.add_argument("--field", help="Serialized values of one field across readable exports")
            selection.add_argument("--export", type=int, help="Read one original export ordinal")
            parser.add_argument("--pseudo", action="store_true", help="Also render Blueprint pseudocode under Tmp")
        parser.set_defaults(operation=run)


def inspect_mesh(game, args):
    with game.open_assets(args.container) as reader:
        return dict(steamBuildId=game.steam_build_id, containers=list(map(str, reader.containers)),
                    package=args.package, **reader.mesh_info(args.package, decode_nanite=args.decode_nanite))


def run(game, args):
    if args.action != "extract" and args.limit < 1:
        raise ValueError("Expected a positive limit")
    folder = inspection_output(args.action)
    with game.open_assets(args.container, catalog_only=args.action != "inspect") as reader:
        identity = dict(steamBuildId=game.steam_build_id, containers=list(map(str, reader.containers)))
        if args.action == "extract":
            header = reader.extract(args.package, folder)
            return dict(**identity, header=str(header), manifest=str(folder / "extraction-manifest.json"))
        if args.action == "find":
            paths = reader.find(args.text)
            result = dict(**identity, count=len(paths), paths=paths[:args.limit])
            if args.save:
                folder.mkdir(parents=True)
                write(folder / "inventory.json", dict(**identity, paths=paths))
                result["inventoryPath"] = str(folder / "inventory.json")
            return result

        path = reader.resolve(args.package)
        package = reader.inspect(path)
        result = dict(**identity, path=path, package=package.name, status=package.status,
                      declared=package.declared_exports, readable=len(package.exports),
                      issues=[asdict(i) for i in package.issues])
        if args.save or args.pseudo:
            folder.mkdir(parents=True)
            write(folder / "inspection.json", dict(**result, exports=package.exports))
            result["jsonPath"] = str(folder / "inspection.json")
        if args.pseudo:
            try:
                classes = reader.pseudocode(path)
            except ValueError as error:
                result["pseudoError"] = str(error)
            else:
                result["pseudocode"] = {}
                for i, (name, code) in enumerate(classes.items()):
                    output = folder / f"class-{i}.pseudo.cpp"
                    output.write_text(code, encoding="utf-8")
                    result["pseudocode"][name] = str(output)
        if args.export is not None:
            if args.export not in package.exports:
                raise ValueError(f"Export {args.export} unavailable in {path}: {package.issues}")
            result["export"] = package.exports[args.export]
        elif args.field:
            rows = [dict(ordinal=i, name=name, value=value) for i, name, value in package.overrides(args.field)]
            result.update(field=args.field, count=len(rows), rows=rows[:args.limit])
        elif package.exports:
            focus = "logic" if args.function else args.view or "exports"
            rows = list(view(package, focus, function=args.function))
            result.update(view=focus, count=len(rows), rows=rows[:args.limit])
        return result
