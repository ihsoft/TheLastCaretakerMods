"""Export or rebuild schema-2 Blueprint assets and compare a fresh editor readback."""
import argparse
import json
from pathlib import Path
import sys
import uuid

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.BlueprintText.blueprint_workspace import (LEGACY_OWNER, OWNER, Workspace, codec,
                                                      project_operation, read, write)
from tools.UnrealEditorSupport.prepare import selected_engine
from tools.BlueprintText.render_widget import bundle_fonts


def owned(path):
    path = Path(path).resolve()
    if not any(owner in path.parents for owner in (OWNER, LEGACY_OWNER)):
        raise ValueError('Project and output must stay below Tmp/BlueprintText')
    return path


def rebuild(work, source, output, batch):
    if source == output:
        raise ValueError('Output must not overwrite source')
    data = read(source)
    if batch and any((source.parent / p).resolve() == output for p in data['assets']):
        raise ValueError('Output must not overwrite a batch source')
    sources = codec.batch_sources(data, source.parent) if batch else [data]
    native = work.run / 'import.native.json'
    documents = [codec.native(doc) for doc in sources]
    write(native, {'assets': documents} if batch else documents[0])
    work.engine_run('ImportBatch' if batch else 'Import', 'import', Input=native)
    reopened = work.run / 'reopened'
    reopened.mkdir()
    if batch:
        work.engine_run('ExportBatch', 'reopen', Input=native, Output=reopened)
    else:
        work.engine_run('Export', 'reopen', Asset=data['asset'], Output=reopened / '0.native.json')
    rows = []
    for index, expected in enumerate(sources):
        actual = codec.compact(read(reopened / f'{index}.native.json'))
        write(reopened / f'{index}.json' if batch else output, actual)
        diffs = codec.compare_materialized(expected, actual)
        rows.append(dict(asset=expected['asset'], equal=not diffs, differences=diffs))
    equal = all(row['equal'] for row in rows)
    comparison = output if batch else work.run / 'comparison.json'
    write(comparison, dict(equal=equal, assets=rows) if batch else rows[0])
    if not equal:
        raise ValueError(f'Asset text differences after reopening: {comparison}')
    return None if batch else data['asset']


def run(action, project, output, *, source=None, asset=None, preview_resources=False, engine=None, key_folder=None):
    project, output = owned(project), owned(output)
    if not project.is_file() or project.suffix != '.uproject':
        raise ValueError('Expected a prepared .uproject')
    if preview_resources and action != 'Export':
        raise ValueError('--preview-resources requires Export')
    if key_folder is not None and not preview_resources:
        raise ValueError('--key-folder requires --preview-resources')
    warnings = []
    evidence = output.parent / f'asset-text-{action.lower()}-{uuid.uuid4().hex[:8]}'
    work = Workspace(evidence, selected_engine(engine))
    work.project, work.run = project, evidence
    with project_operation(project):
        if action == 'ExportLabels':
            work.engine_run('Labels', 'labels', Output=output)
        elif action == 'Export' and asset:
            native = evidence / 'export.native.json'
            options = dict(PreviewResources=output.with_suffix('.resources')) if preview_resources else {}
            work.engine_run('Export', 'export', Asset=asset, Output=native, **options)
            document = codec.compact(read(native))
            write(output, document)
            if preview_resources:
                warnings = bundle_fonts(document, output.with_suffix('.resources') / 'manifest.json', key_folder=key_folder)
        elif action in ('Import', 'ImportBatch') and source:
            asset = rebuild(work, Path(source).resolve(), output, action == 'ImportBatch')
        else:
            raise ValueError('Export requires --asset, Import and ImportBatch require --input')
    result = dict(status='passed', action=action, asset=asset, output=str(output), evidence=str(evidence))
    if warnings:
        result['fontWarnings'] = warnings
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('Export', 'ExportLabels', 'Import', 'ImportBatch'))
    parser.add_argument('--project', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--input', dest='source')
    parser.add_argument('--asset')
    parser.add_argument('--preview-resources', action='store_true')
    parser.add_argument('--key-folder', help='Local PAK key folder for game fonts (default Latest)')
    parser.add_argument('--engine', type=Path)
    print(json.dumps(run(**vars(parser.parse_args()))))


if __name__ == '__main__':
    main()
