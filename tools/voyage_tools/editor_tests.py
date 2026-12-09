"""Run a maintained project's editor checks on a disposable copy."""

import argparse
from pathlib import Path

from . import cli
from .project_mod import ProjectMod


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--engine-root", type=Path)
    parser.add_argument("--output-root", type=Path)
    args = parser.parse_args()
    project = ProjectMod(args.project)
    cli.print_result(project.run_editor_tests(engine_root=args.engine_root, output_root=args.output_root))


if __name__ == "__main__":
    with cli.report_errors():
        main()
