"""Build or query the Voyage stock graph and selected cooked mod snapshots."""

import argparse
import json
import sqlite3
import sys

from . import shared
from .catalog import build, index_mod, index_project, stderr
from .operations import OPERATIONS, positive, request_from_args
from .paks import index_pak
from .queries import query


def _add_query(commands, action, spec):
    cmd = commands.add_parser(action, help=spec.description, description=spec.description)
    if spec.names:
        cmd.add_argument("names", nargs=len(spec.names), metavar="NAME", help=" ".join(spec.names))
    groups = {}
    for key, param in spec.parameters.items():
        if param.group and param.group not in groups:
            groups[param.group] = cmd.add_mutually_exclusive_group()
        target = groups.get(param.group, cmd)
        if param.positional:
            options = {} if param.required else {"nargs": "?"}
            if param.repeat:
                options["nargs"] = 1
            target.add_argument(key, type=param.type, help=param.help, **options)
            continue
        name = "--" + key.replace("_", "-")
        if param.type is bool:
            target.add_argument(name, action="store_true", help=param.help)
        elif param.repeat:
            target.add_argument(name, action="append", metavar="ID", help=param.help)
        else:
            target.add_argument(name, type=param.type, choices=param.choices, default=param.default, help=param.help)


def arguments(argv):
    parser = argparse.ArgumentParser(prog="python -m tools.asset_nav", description=__doc__,
                                     epilog="With no command, resume the build.")
    parser.add_argument("--direct", action="store_true", default=argparse.SUPPRESS,
                        help="run a query in this process without the shared server")
    commands = parser.add_subparsers(dest="action", required=True)
    server = commands.add_parser("server", help="check or stop the shared query server without starting it")
    server.add_argument("control", choices=("status", "stop"))

    def maintenance(action, description):
        cmd = commands.add_parser(action, help=description, description=description)
        cmd.add_argument("--run", help="use a named temporary catalog for this Steam build")
        return cmd

    build_cmd = maintenance("build", "Build or resume the stock catalog")
    build_cmd.add_argument("--limit", type=positive, help="maximum packages to attempt")
    mode = build_cmd.add_mutually_exclusive_group()
    mode.add_argument("--retry", action="store_true", help="include failed and partial packages after pending work")
    mode.add_argument("--rebuild", action="store_true", help="start a fresh replacement, discarding any staged pass")
    add = maintenance("index-mod", "Index or replace one cooked mod snapshot")
    add.add_argument("name", metavar="ID")
    add.add_argument("containers", nargs="+", metavar="FILE.utoc")
    pak = maintenance("index-pak", "Register extra or standalone mod PAKs for file queries")
    pak.add_argument("name", metavar="ID")
    pak.add_argument("containers", nargs="*", metavar="FILE.pak")
    pak.add_argument("--clear", action="store_true", help="forget only this ID's explicit PAK paths")
    project = maintenance("index-project", "Index saved editor assets without building a mod")
    scope = project.add_mutually_exclusive_group(required=True)
    scope.add_argument("name", nargs="?", metavar="ID")
    scope.add_argument("--all", action="store_true", help="index all local mod projects")
    for action, spec in OPERATIONS.items():
        _add_query(commands, action, spec)

    # Preserve the original commandless build and leading --run/--limit options.
    prefix = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    prefix.add_argument("--run")
    prefix.add_argument("--limit", type=positive)
    common, tail = prefix.parse_known_args(argv)
    if not tail or tail[0] in ("--retry", "--rebuild"):
        tail.insert(0, "build")
    for key, value in vars(common).items():
        if value is not None:
            tail.append(f"--{key}={value}")
    parser.set_defaults(limit=None, kind=None, depth=None, full=False)
    return parser.parse_args(tail)


def _run_query(args):
    if not getattr(args, "direct", False):
        try:
            return shared.execute(request_from_args(args), progress=stderr)
        except shared.NotConnected as error:
            stderr(f"AssetNav: {error}. Running this query directly.")
    return query(args, progress=stderr)


def main():
    args = arguments(sys.argv[1:])
    try:
        if args.action == "server":
            result = shared.control(args.control)
        elif args.action == "build":
            result = build(args.run, args.limit, args.retry, args.rebuild)
        elif args.action == "index-mod":
            result = index_mod(args)
        elif args.action == "index-pak":
            result = index_pak(args)
        elif args.action == "index-project":
            result = index_project(args)
        else:
            result = _run_query(args)
            if args.action != "mod-users" and getattr(args, "all_mods", False) and result.get("excludedStale"):
                print("AssetNav: excluding stale snapshots " + ", ".join(result["excludedStale"]), file=sys.stderr)
    except shared.Unavailable as exc:
        stderr(f"AssetNav: {exc}")
        return 1
    except (OSError, RuntimeError, ValueError, sqlite3.Error) as exc:
        print(f"AssetNav: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 2 if args.action in ("build", "index-mod", "index-project") and result["state"] != "complete" else 0
