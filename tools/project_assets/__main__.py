"""Work on disposable Unreal project assets through the editor."""
import argparse
import json
from pathlib import Path

from . import resources, import_glb, read_data_asset


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    for name, function, options in (
        ('resources', resources, ('action', 'request')),
        ('import-glb', import_glb, ('source', 'destination')),
        ('read-data-asset', read_data_asset, ('package', 'expected-class')),
    ):
        command = commands.add_parser(name)
        command.set_defaults(function=function)
        command.add_argument('--engine', type=Path)
        for option in ('project', 'output', *options):
            choices = ('Inspect', 'Export', 'Import') if option == 'action' else None
            command.add_argument('--' + option, required=True, choices=choices)
    args = vars(parser.parse_args())
    operation = args.pop('function')
    print(json.dumps(operation(**args)))


if __name__ == '__main__':
    main()
