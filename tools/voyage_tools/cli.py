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


def _install_parser(description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--release-manifest", type=Path, required=True)
    parser.add_argument("--game-root", type=Path)
    parser.add_argument("--allow-dirty-source", action="store_true")
    parser.add_argument("--validate-only", action="store_true")
    return parser


def _install_options(args):
    return InstallOptions(args.release_manifest, args.game_root, args.allow_dirty_source)


def parse_install_args():
    args = _install_parser("Install a Voyage candidate from its release manifest").parse_args()
    return _install_options(args), args.validate_only


def parse_patch_args():
    parser = _install_parser("Install a validated Voyage patch")
    parser.add_argument("--expected-mod", required=True)
    args = parser.parse_args()
    return args.expected_mod, _install_options(args), args.validate_only


@contextmanager
def no_arguments():
    """Reject obsolete switches before an unintended build can start."""
    argparse.ArgumentParser().parse_args()
    with report_errors():
        yield
