"""Explore dependencies among repository tools using Graphify."""

import argparse
import subprocess
import sys

from . import LOOKUPS, QUERIES, query, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--read-only", action="store_true",
                        help="Use the existing snapshot only for " + ", ".join(LOOKUPS))
    parser.add_argument("operation", choices=(*QUERIES, "report"))
    parser.add_argument("args", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.operation == "report":
        if args.args or args.read_only:
            parser.error("report writes output and takes no arguments")
        return report()
    return query(args.operation, *args.args, read_only=args.read_only)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Tools graph unavailable: {exc}")
