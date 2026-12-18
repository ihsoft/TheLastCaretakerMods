"""Commit only the named repository files under one Git transaction lock."""

import argparse
import json
import sys

if __package__:
    from .repository_coordination import git_transaction
else:
    from repository_coordination import git_transaction


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--message", "-m", required=True)
    parser.add_argument("--owner")
    parser.add_argument("--expected-head")
    parser.add_argument("--wait-seconds", type=float, default=300)
    parser.add_argument("--use-existing-index", action="store_true",
                        help="Recover an already staged exact file set")
    parser.add_argument("paths", nargs="+", help="Exact file paths relative to the repository root")
    args = parser.parse_args()
    try:
        operation = f"Commit: {args.message.splitlines()[0]}" if args.message else "Commit"
        with git_transaction(operation, owner=args.owner, wait_seconds=args.wait_seconds) as tx:
            result = tx.commit(args.paths, args.message, expected_head=args.expected_head,
                               use_existing_index=args.use_existing_index)
        print(json.dumps(result))
    except (ValueError, OSError, RuntimeError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
