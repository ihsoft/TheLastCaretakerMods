"""Argument parsing and console output for Voyage programs."""

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import sys

from .installation import InstallOptions


@contextmanager
def report_errors():
    try:
        yield
    except (ValueError, RuntimeError, OSError) as error:
        print(error, *getattr(error, "__notes__", []), sep="\n", file=sys.stderr)
        sys.exit(1)


def print_result(result):
    print(json.dumps(result) if isinstance(result, dict) else result)


def parse_copy_args(mod):
    parser = argparse.ArgumentParser(description=f"Copy the maintained {mod.name} project")
    parser.add_argument("--destination", required=True, type=Path)
    return parser.parse_args()


def parse_test_args(mod):
    parser = argparse.ArgumentParser(description=f"Run {mod.name} editor tests")
    parser.add_argument("--engine-root", type=Path)
    parser.add_argument("--output-root", type=Path)
    return parser.parse_args()


def _install_parser(description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--release-manifest", type=Path, required=True)
    parser.add_argument("--game-root", type=Path)
    parser.add_argument("--allow-dirty-source", action="store_true")
    parser.add_argument("--validate-only", action="store_true")
    return parser


def _install_options(args):
    return InstallOptions(args.release_manifest, args.game_root, args.allow_dirty_source)


def parse_install_args(mod):
    args = _install_parser(f"Install a validated {mod.name} candidate").parse_args()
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
