"""Run one isolated BlueprintText engine integration case under the Unreal queue."""
import argparse
import json
from pathlib import Path

from tools.BlueprintText.blueprint_workspace import OWNER, write
from tools.UnrealEditorSupport.prepare import selected_engine
from tools.coordination.unreal import engine_slot
from .case import Case


def main():
    if not __debug__:
        raise RuntimeError("Run acceptance checks without -O or PYTHONOPTIMIZE")
    from .acceptance_defaults import defaults
    from .acceptance_graphs import graphs
    from .acceptance_projects import projects
    from .acceptance_schema1 import schema1
    cases = {**defaults, **graphs, **projects, **schema1}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', choices=sorted(cases))
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--engine', type=Path)
    parser.add_argument('--project', type=Path, help='Prepared .uproject for IniParser or BlueprintObjects, project directory for schema 1')
    args = parser.parse_args()
    output = args.output.resolve()
    if OWNER not in output.parents or output.exists():
        parser.error('Use a fresh output directory below Tmp/BlueprintText')
    if args.project and (args.case not in ('IniParser', 'BlueprintObjects', *schema1) or OWNER not in args.project.resolve().parents):
        parser.error('Reuse requires an IniParser, BlueprintObjects or schema-1 project under Tmp/BlueprintText')
    test = Case(args.case, output, selected_engine(args.engine))
    with engine_slot('BPT ' + args.case):
        output.mkdir(parents=True)
        result = cases[args.case](test, args.project.resolve()) if args.project else cases[args.case](test)
        result = {'status': 'passed', 'evidence': str(output), **(result or {})}
        write(output / 'result.json', result)
        print(json.dumps(result))


if __name__ == '__main__':
    main()
