"""Inspect and publish retained Nexus releases. Only publish performs writes."""

import argparse
import json
from pathlib import Path
import tomllib
from http.client import HTTPException

from .api import Nexus
from .dependencies import check_dependencies, requirements
from .planner import plan, transition
from .publish import publish
from .release import retained
from .targets import targets_path


def run(args, config):
    api = Nexus(args.key_file.read_text(encoding="utf-8-sig").strip())
    owners = api.owners()
    primary = config["supported_updates"][0]
    errors = False
    for mod, target in config["mods"].items():
        if args.mod and args.mod != mod:
            continue
        try:
            if target["page"] not in owners:
                raise ValueError("Not a published page owned by this account")
            mod_id = owners[target["page"]]
            target = dict(target, requirements=requirements(config, mod),
                          supported_updates=config["supported_updates"])
            if args.command == "publish":
                release = retained(mod)
                if release.number != args.version:
                    raise ValueError(f"Expected V{args.version}, retained V{release.number}")
                result = publish(api, mod_id, release, target, primary, args.update)
            else:
                snapshot = api.snapshot(mod_id)
                if args.command == "transition":
                    result = transition(target, snapshot, primary, args.to)
                else:
                    result = plan(retained(mod), target, snapshot, api.archive, primary,
                                  getattr(args, "update", None))
                    check_dependencies(api, result, target["requirements"])
        except (OSError, HTTPException, ValueError, KeyError, TypeError) as exc:
            result = dict(action="blocked", reason=str(exc))
            errors = True
        if result["action"] in ("await-scan", "missing-dependencies", "review-files"):
            errors = True
        print(json.dumps(dict(mod=mod, **result)), flush=True)
    return int(errors)


def main():
    parser = argparse.ArgumentParser(prog="python -m tools.nexus", description=__doc__)
    parser.add_argument("--key-file", type=Path, required=True, help="Path to personal API key")
    try:
        config = tomllib.loads(targets_path().read_text(encoding="utf-8"))
        updates = config["supported_updates"]
        if (not isinstance(updates, list) or not updates
                or any(type(u) is not int or u < 1 for u in updates)
                or len(set(updates)) != len(updates)):
            parser.error("Expected unique active Update numbers, primary first")
        commands = parser.add_subparsers(dest="command", required=True)
        for name, help_text in (
            ("status", "Compare the latest retained release with Nexus"),
            ("plan", "Preview publication of the retained ZIP"),
            ("publish", "Write one numbered release to Nexus or resume it"),
            ("transition", "Preview manual primary switch and retirement on Nexus"),
        ):
            command = commands.add_parser(name, help=help_text)
            specific = name in ("plan", "publish")
            command.add_argument("--mod", choices=list(config["mods"]), required=specific)
            if name == "publish":
                command.add_argument("--version", type=int, required=True,
                                     help="Exact reviewed release number")
            if specific:
                command.add_argument("--update", type=int, choices=updates,
                                     help="Defaults to the mod's sole existing active branch")
            if name == "transition":
                command.add_argument("--to", type=int, required=True, choices=updates[1:] or updates)
        args = parser.parse_args()
        if args.command in ("plan", "publish") and args.update is None:
            files = config["mods"][args.mod]["files"]
            if len(files) != 1:
                parser.error(f"{args.mod}: specify --update to select the publication branch")
            args.update = int(next(iter(files)))
            if args.update not in updates:
                parser.error(f"{args.mod}: Update {args.update} is inactive. "
                             "Specify --update for the new branch")
        return run(args, config)
    except (OSError, HTTPException, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
