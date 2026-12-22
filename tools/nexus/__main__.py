"""Manage Nexus releases and pages. Writes require publish, draft --apply or page --apply."""

import argparse
import json
from http.client import HTTPException
from pathlib import Path

from .api import Nexus, PublicNexus
from .dependencies import requirements
from .draft import DraftNexus, prepare_draft
from .match_images import verify_gallery
from .page import LocalPage, edit_page
from .planner import transition
from .publish import preview_publication, publish
from .register import register
from .release import retained
from .targets import load_config
from .verify import verify


def run(args, config):
    if args.command == "gallery":
        api = PublicNexus()
    else:
        key = args.key_file.read_text(encoding="utf-8-sig").strip()
        if args.command == "draft":
            result = prepare_draft(DraftNexus(key), args.mod, page=args.page, update=args.update,
                                   version=args.version, dependencies=args.dependency, apply=args.apply,
                                   wait=args.wait)
            print(json.dumps(dict(mod=args.mod, **result)), flush=True)
            return int(result["action"] not in ("preview", "draft-ready"))
        api = Nexus(key)
        if args.command == "register":
            try:
                result = register(api, args.mod, page=args.page, update=args.update, apply=args.apply)
            except (OSError, HTTPException, ValueError, KeyError, TypeError) as exc:
                result = dict(action="blocked", reason=str(exc))
            print(json.dumps(dict(mod=args.mod, **result)), flush=True)
            return int(result["action"] == "blocked")
        owners = api.owners()
    primary = config["supported_updates"][0]
    errors = False
    for mod, target in config["mods"].items():
        if args.mod and args.mod != mod:
            continue
        page_status = None
        try:
            if args.command != "gallery":
                if target["page"] not in owners:
                    raise ValueError("Not a published page owned by this account")
                mod_id = owners[target["page"]]
            if args.command in ("publish", "plan", "status"):
                target = dict(target, requirements=requirements(config, mod),
                              supported_updates=config["supported_updates"])
            if args.command == "gallery":
                result = verify_gallery(api, mod, target, api.public_page(target["page"]))
            elif args.command == "page":
                result = edit_page(api, mod_id, mod, target["page"], export=args.export,
                                   draft=args.draft, local=args.local, apply=args.apply)
            elif args.command == "publish":
                release = retained(mod)
                if release.number != args.version:
                    raise ValueError(f"Expected V{args.version}, retained V{release.number}")
                result = publish(api, mod_id, release, target, primary, args.update, wait=args.wait)
            elif args.command == "status":
                comparison = LocalPage(api, mod_id, mod, target["page"])
                page_status = dict(action="different" if comparison.changes else "unchanged",
                                   fields=list(comparison.changes))
                result = verify(api, mod_id, retained(mod), target, primary, args.wait)
                if comparison.changes and result["action"] == "verified":
                    result["action"] = "review-page"
            elif args.command == "transition":
                result = transition(target, api.snapshot(mod_id), primary, args.to)
            else:
                result = preview_publication(api, mod_id, retained(mod), target, primary, args.update)
        except (OSError, HTTPException, ValueError, KeyError, TypeError) as exc:
            result = dict(action="blocked", reason=str(exc))
            errors = True
        if page_status is not None:
            result["page_text"] = page_status
        if ((args.command in ("publish", "status", "gallery") and result["action"] != "verified")
                or result["action"] in ("await-scan", "missing-dependencies", "review-files")):
            errors = True
        print(json.dumps(dict(mod=mod, **result)), flush=True)
    return int(errors)


def main():
    parser = argparse.ArgumentParser(prog="python -m tools.nexus", description=__doc__)
    parser.add_argument("--key-file", type=Path, help="Personal API key file (except for gallery)")
    try:
        config = load_config()
        updates = config["supported_updates"]
        if (not isinstance(updates, list) or not updates
                or any(type(u) is not int or u < 1 for u in updates)
                or len(set(updates)) != len(updates)):
            parser.error("Expected unique active Update numbers, primary first")
        commands = parser.add_subparsers(dest="command", required=True)
        draft = commands.add_parser("draft", help="Prepare the first file on an unpublished page")
        draft.add_argument("--mod", required=True)
        draft.add_argument("--page", type=int, required=True)
        draft.add_argument("--version", type=int, required=True, choices=[1])
        draft.add_argument("--update", type=int, required=True, choices=[updates[0]])
        draft.add_argument("--wait", type=int, default=300, metavar="SECONDS",
                           help="Wait for scan clearance after upload (default: %(default)s)")
        draft.add_argument("--dependency", action="append", default=[],
                           choices=list(config.get("dependencies", {})))
        draft.add_argument("--apply", action="store_true",
                           help="Write reviewed text, V1 and changelog without publishing the page")
        registration = commands.add_parser("register", help="Adopt a manually published mod locally")
        registration.add_argument("--mod", required=True, help="Existing unregistered mod directory name")
        registration.add_argument("--page", type=int, help="Limit ZIP matching to one Nexus page number")
        registration.add_argument("--update", type=int, choices=updates,
                                  help="Game Update for a single unlabeled file")
        registration.add_argument("--apply", action="store_true",
                                  help="Create local settings and missing texts without writing to Nexus")
        for name, help_text in (
            ("gallery", "Compare image content, gallery order and cover with public Nexus pages"),
            ("status", "Compare retained releases, page text and gallery with Nexus"),
            ("plan", "Preview the retained ZIP and local page text for publication"),
            ("publish", "Publish or resume a numbered release and synchronize reviewed page text"),
            ("page", "Read page metadata or edit the summary and full BBCode description"),
            ("transition", "Preview manual primary switch and retirement on Nexus"),
        ):
            command = commands.add_parser(name, help=help_text)
            specific = name in ("plan", "publish")
            command.add_argument("--mod", choices=list(config["mods"]), required=specific or name == "page")
            if name == "page":
                selection = command.add_mutually_exclusive_group()
                selection.add_argument("--local", action="store_true",
                                       help="Compare the mod's Nexus texts and save the review locally")
                selection.add_argument("--export", type=Path, metavar="DIR",
                                       help="Create a new draft with summary.txt, description.bbcode and original.json")
                selection.add_argument("--from", dest="draft", type=Path, metavar="DIR",
                                       help="Preview edits to summary.txt and description.bbcode")
                command.add_argument("--apply", action="store_true",
                                     help="Apply reviewed changes from --local or --from DIR and verify them")
            if name in ("publish", "status"):
                command.add_argument("--wait", type=int, metavar="SECONDS",
                                     default=300 if name == "publish" else 0,
                                     help="Wait for scan and public primary per mod (default: %(default)s)")
            if name == "publish":
                command.add_argument("--version", type=int, required=True,
                                     help="Exact reviewed release number")
            if specific:
                command.add_argument("--update", type=int, choices=updates,
                                     help="Defaults to the mod's sole existing active branch")
            if name == "transition":
                command.add_argument("--to", type=int, required=True, choices=updates[1:] or updates)
        args = parser.parse_args()
        if args.command != "gallery" and args.key_file is None:
            parser.error("--key-file is required except for gallery")
        if args.command == "page" and args.apply and not (args.draft or args.local):
            parser.error("page --apply requires --local or --from DIR")
        if getattr(args, "wait", 0) < 0:
            parser.error("--wait must be non-negative")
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
