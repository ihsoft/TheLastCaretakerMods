"""Argument parsing and console output for Voyage programs."""

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import sys
from uuid import uuid4

from .build import _check_path
from .installation import InstallOptions
from .paths import REPO


def inspection_output(action):
    folder = REPO / "Tmp/inspection" / f"{action}-{uuid4().hex}"
    _check_path(REPO, folder)
    return folder


@contextmanager
def report_errors():
    try:
        yield
    except (ValueError, RuntimeError, OSError) as error:
        print(error, *getattr(error, "__notes__", []), sep="\n", file=sys.stderr)
        sys.exit(1)


def print_result(result):
    print(json.dumps(result) if isinstance(result, dict) else result)


def parse_install_args():
    parser = argparse.ArgumentParser(description="Install a Voyage candidate from its release manifest")
    parser.add_argument("--release-manifest", type=Path, required=True)
    parser.add_argument("--game-root", type=Path)
    parser.add_argument("--allow-dirty-source", action="store_true")
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args()
    return InstallOptions(args.release_manifest, args.game_root, args.allow_dirty_source), args.validate_only


@contextmanager
def no_arguments():
    """Reject obsolete switches before an unintended build can start."""
    argparse.ArgumentParser().parse_args()
    with report_errors():
        yield
