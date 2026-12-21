"""Schema-1 Blueprint commandlet and offline catalog search."""
import argparse
import json
from pathlib import Path
import re
import shutil
import sys
import uuid

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.BlueprintText.asset_text import owned
from tools.BlueprintText.blueprint_workspace import HERE, Workspace, closed, read, write
from tools.UnrealEditorSupport.prepare import selected_engine
from tools.UnrealEditorSupport.host import current_host
from tools.coordination.unreal import engine_slot

CATALOG = HERE / '.cache/catalog.json'
SIMULATIONS = dict(SimulateEdit='engine-edit', SimulateUnsupportedGraph='unsupported-graph',
                   SimulateNonzeroDefault='nonzero-default', SimulateConstructionLogic='construction-logic')


def search(query, *, limit=10, format='compact'):
    if not query or not query.strip() or not 1 <= limit <= 50:
        raise ValueError('SearchCatalog requires --query and a limit between 1 and 50')
    if not CATALOG.is_file():
        raise FileNotFoundError('Run RefreshCatalog to populate ' + str(CATALOG))
    data = read(CATALOG)
    keys = ['identity', 'kind', 'title', 'keywords', 'pins',
            'nativeInsertion' if format == 'native' else 'compactTemplate']
    entries = []
    for row in data['entries']:
        haystack = ' '.join(str(row.get(key, '')) for key in ('identity', 'title', 'keywords')).casefold()
        if all(term in haystack for term in query.casefold().split()):
            entries.append({key: row.get(key) for key in keys})
            if len(entries) == limit:
                break
    return dict(status='catalog-results', entries=entries, returned=len(entries), format=format,
                query=query, engineVersion=data['engineVersion'], coverage=data['coverage'],
                refresh='python -B tools/BlueprintText/blueprint_text.py RefreshCatalog --project <prepared project> --force')


def run(action, *, engine=None, project=None, source=None, output=None, asset=None, format='compact',
        query=None, limit=10, variable=None, force=False):
    if action == 'SearchCatalog':
        return search(query, limit=limit, format=format)
    engine = selected_engine(engine)
    host = current_host()
    with engine_slot('BlueprintText ' + action):
        closed()
        if action == 'Prepare':
            root = owned(output)
            root.mkdir(parents=True)
            folder = root / 'Project'
            shutil.copytree(HERE / 'ProjectTemplate', folder)
            work = Workspace(root, engine)
            work.run = root
            work.command(host.build_editor(engine, 'BlueprintTextEditor', folder / 'BlueprintText.uproject'), 'build')
            return dict(status='prepared', projectRoot=str(folder), buildLog=str(root / 'build.log'),
                        contentRoot=str(folder / 'Content'))
        folder = owned(project)
        project = next((p for p in (folder / 'BlueprintText.uproject', folder / 'BlueprintTextPrototype.uproject')
                        if p.is_file()), None)
        if not project:
            raise FileNotFoundError('Missing prepared BlueprintText project in ' + str(folder))
        evidence = folder.parent / f'evidence-{action.lower()}-{uuid.uuid4().hex[:8]}'
        work = Workspace(evidence, engine)
        work.run = evidence
        name = action.lower()
        result = {}
        if action == 'RefreshCatalog':
            if CATALOG.exists() and not force:
                raise ValueError('RefreshCatalog requires --force to overwrite the cache')
            name = 'catalog'
            fields = dict(Mode='Catalog', Output=evidence / 'catalog.json')
        elif action == 'Import':
            fields = dict(Mode=action, Input=Path(source).resolve(strict=True))
            result.update(status='imported', input=str(fields['Input']), projectRoot=str(folder),
                          contentRoot=str(folder / 'Content'))
        else:
            if not re.fullmatch(r'/Game/[A-Za-z0-9_/]+', asset or ''):
                raise ValueError('Expected one /Game asset package')
            fields = dict(Mode=action, Asset=asset)
            if action == 'Export':
                output = owned(output)
                output.parent.mkdir(parents=True, exist_ok=True)
                fields.update(Output=output, Format=format)
                result.update(status='exported', asset=asset, format=format, output=str(output))
            else:
                result.update(status=SIMULATIONS[action] + '-simulated', asset=asset, headlessSimulation=True)
                if action in ('SimulateEdit', 'SimulateNonzeroDefault'):
                    if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', variable or ''):
                        raise ValueError('Expected a variable name')
                    fields['Variable'] = result['variable'] = variable
                if action == 'SimulateNonzeroDefault':
                    result['value'] = 12
        work.command([host.editor(engine), project, '-run=BlueprintText', '-unattended', '-nop4',
                      '-nosplash', '-nullrhi', f'-abslog={evidence / (name + "-unreal.log")}',
                      *(f'-{k}={v}' for k, v in fields.items())], name)
        if action == 'RefreshCatalog':
            catalog = read(fields['Output'])
            write(CATALOG, catalog)
            result.update(status='catalog-refreshed', catalog=str(CATALOG), context=catalog['coverage'])
        return dict(result, log=str(evidence / (name + '.log')))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['Prepare', 'RefreshCatalog', 'SearchCatalog', 'Import', 'Export', *SIMULATIONS])
    parser.add_argument('--engine', type=Path)
    parser.add_argument('--project', help='Prepared project directory')
    parser.add_argument('--input', dest='source')
    parser.add_argument('--output')
    parser.add_argument('--asset')
    parser.add_argument('--query')
    parser.add_argument('--format', choices=('compact', 'native'), default='compact')
    parser.add_argument('--limit', type=int, default=10)
    parser.add_argument('--variable')
    parser.add_argument('--force', action='store_true')
    args = parser.parse_args()
    if args.action not in ('Prepare', 'SearchCatalog') and not args.project:
        parser.error('--project is required')
    if args.action in ('Prepare', 'Export') and not args.output:
        parser.error('--output is required')
    if args.action == 'Import' and not args.source:
        parser.error('--input is required')
    print(json.dumps(run(**vars(args))))


if __name__ == '__main__':
    main()
