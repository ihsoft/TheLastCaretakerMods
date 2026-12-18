"""Repository commands backed by the Voyage Tools API."""
import argparse
from pathlib import Path

from tools.AssetPackaging.pak_files import mappings

from . import asset_query, executable, materials
from .exporters import MODES
from .native import read
from .paths import REPO
from . import (Game, InstallOptions, ValidatedRelease, cli, create_mod, create_pak, declare, diagnose_tool,
               recover_installation, retain_release, verify_container,
               installation_status, preview_model, validate_settings)


def main():
    parser = argparse.ArgumentParser(prog="python -m tools.voyage_tools", description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    asset_query.arguments(actions)
    executable.arguments(actions)
    declarations = actions.add_parser("declare", help="Manage local editor declarations for Blueprint graphs")
    declarations.add_argument("mod", help="Directory name under mods/")
    declarations.add_argument("members", metavar="Owner.Member", nargs="*",
                              help="Members to add. Omit to regenerate the current header.")
    declarations.add_argument("--prune", action="store_true",
                              help="Remove unused declarations after compiling a disposable project copy")
    declarations.add_argument("--preview", action="store_true", help="Write proposed changes only under Tmp")
    diagnostic = actions.add_parser("diagnose", help="Run one native diagnostic with time and tree memory limits")
    diagnostic.add_argument("--memory-mib", type=int, default=1024)
    diagnostic.add_argument("--timeout", type=float, default=60)
    diagnostic.add_argument("--cwd", type=Path, default=REPO)
    diagnostic.add_argument("executable", type=Path)
    diagnostic.add_argument("arguments", nargs=argparse.REMAINDER)
    pak = actions.add_parser("pak", help="Pack mapped files and verify the PAK")
    pak.add_argument("manifest", type=Path)
    pak.add_argument("--output", type=Path, required=True)
    verify = actions.add_parser("verify-container", help="Check a mod IoStore with retoc")
    verify.add_argument("container", type=Path)
    verify.add_argument("--expect", type=Path, help="Exact package set, one package per line")
    retain = actions.add_parser("retain", help="Keep the finalized ZIP and original release manifest")
    retain.add_argument("manifest", type=Path)
    retain.add_argument("--allow-dirty-source", action="store_true")
    recover = actions.add_parser("recover", help="Preview rollback of an interrupted installation")
    recover.add_argument("transaction", type=Path)
    recover.add_argument("--game-root", type=Path)
    recover.add_argument("--apply", action="store_true", help="Restore files after checking the whole plan")
    preview = actions.add_parser("preview-model", help="Create an offline interactive HTML from a rigid GLB")
    preview.add_argument("glb", type=Path)
    preview.add_argument("--output", type=Path, required=True)
    preview.add_argument("--title")
    samples = actions.add_parser("materials", help="Export material samples, a contact sheet, pack or bundle")
    samples.add_argument("packages", nargs="*", help="Exact virtual material packages")
    samples.add_argument("--file", type=Path, help="A JSON array of packages in place of positional arguments")
    samples.add_argument("--output", type=Path, required=True)
    samples.add_argument("--material-mode", choices=MODES, required=True)
    samples.add_argument("--profile", choices=materials.PROFILES, help="Single material pack only")
    new = actions.add_parser("new-mod", help="Create a documentation-only mod skeleton")
    new.add_argument("name")
    new.add_argument("--summary", required=True)
    settings = actions.add_parser("validate-settings", help="Check a flat schema and distributed INI")
    settings.add_argument("--schema", type=Path, required=True)
    settings.add_argument("--ini", type=Path, required=True)
    status = actions.add_parser("status", help="Inspect installed packages without writing to the game")
    status.add_argument("--game-root", type=Path)
    status.add_argument("--summary", action="store_true")
    compare = status.add_mutually_exclusive_group()
    compare.add_argument("--install-manifest", type=Path, help="Completed legacy installation record")
    compare.add_argument("--release-manifest", type=Path, help="Voyage Tools candidate and its ZIP")
    status.add_argument("--allow-dirty-source", action="store_true")
    args = parser.parse_args()
    if hasattr(args, "operation"):
        result = args.operation(Game.open(), args)
    elif args.action == "declare":
        result = declare(REPO / "mods" / args.mod / "Project/Voyage.uproject", *args.members,
                         preview=args.preview, prune=args.prune)
    elif args.action == "diagnose":
        result = diagnose_tool(args.executable, *args.arguments, memory_mib=args.memory_mib,
                               timeout=args.timeout, cwd=args.cwd)
    elif args.action == "pak":
        result = create_pak(mappings(args.manifest), args.output)
    elif args.action == "verify-container":
        expected = None
        if args.expect:
            expected = [line.strip() for line in args.expect.read_text(encoding="utf-8-sig").splitlines()
                        if line.strip()]
        result = verify_container(args.container, expected)
        del result["packages"]
    elif args.action == "retain":
        result = retain_release(args.manifest, allow_dirty_source=args.allow_dirty_source)
    elif args.action == "recover":
        result = recover_installation(args.transaction, game_root=args.game_root, apply=args.apply)
    elif args.action == "preview-model":
        result = preview_model(args.glb, args.output, title=args.title)
    elif args.action == "materials":
        if bool(args.packages) == bool(args.file):
            samples.error("Supply packages or --file")
        packages = read(args.file) if args.file else args.packages
        if not isinstance(packages, list):
            samples.error("Expected a JSON array of packages")
        result = materials.export_materials(packages, args.output, args.material_mode, profile=args.profile)
    elif args.action == "new-mod":
        result = create_mod(args.name, args.summary)
    elif args.action == "validate-settings":
        result = validate_settings(args.schema.resolve(), args.ini.resolve())
    elif args.release_manifest:
        options = InstallOptions(args.release_manifest, args.game_root, args.allow_dirty_source)
        result = ValidatedRelease.from_manifest(options).installation_status(summary=args.summary)
    else:
        if args.allow_dirty_source:
            parser.error("--allow-dirty-source requires --release-manifest")
        result = installation_status(Game.open(game_root=args.game_root), install_manifest=args.install_manifest,
                                     summary=args.summary)
    cli.print_result(result)
    if args.action == "diagnose" and result["status"] != "passed":
        raise SystemExit(1)
    if args.action == "inspect" and result.get("status") in ("partial", "failed"):
        raise SystemExit(1)


if __name__ == "__main__":
    with cli.report_errors():
        main()
