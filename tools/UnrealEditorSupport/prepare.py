"""Prepare native editor support on a working copy and verify it in Unreal."""
import argparse
import json
from pathlib import Path
import sys
import uuid

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.coordination.unreal import engine_slot
from tools.UnrealEditorSupport import editor_support as support
from tools.UnrealEditorSupport.project_support import prepare_project, prepare_provider


def selected_engine(engine=None):
    if engine is None:
        from tools.voyage_tools.paths import ToolPaths
        engine = ToolPaths.load().require('engine_root')
    return support.unlinked(engine)


def fresh_output(output, prefix):
    tmp = support.ROOT / 'Tmp'
    path = support.unlinked(output or tmp / 'UnrealEditorSupport' / (prefix + '-' + uuid.uuid4().hex))
    support.require(path.is_relative_to(tmp) and path != tmp and not path.exists(),
                    f'Use a fresh directory below repository Tmp: {path}')
    return path


def prepare(project, *, engine=None, output=None, source=None, package=None,
            recover=False, loader=support.probe):
    """Attach one source or package, recover an interrupted update, or prepare declared dependencies."""
    support.require(sum((source is not None, package is not None, recover)) <= 1,
                    'Select at most one of source, package and recovery')
    project = support.unlinked(project)
    support.require(project.is_file() and project.suffix == '.uproject', 'Expected an existing .uproject')
    with engine_slot('Prepare Unreal editor support'):
        if recover:
            return dict(status='recovered' if support.recover(project) else 'no-recovery-needed',
                        project=str(project))
        engine = selected_engine(engine)
        output = fresh_output(output, 'prepare')
        try:
            support.require(not support.recovery_path(project).exists(), 'Interrupted preparation requires --recover')
            if source is not None:
                return prepare_provider(project, engine, output, Path(source), loader=loader)
            output.mkdir(parents=True)
            if package is None:
                result = dict(status='prepared', project=str(project), evidence=str(output),
                              providers=prepare_project(project, engine, output))
            else:
                package = support.unlinked(package)
                status = support.attach(project, package, engine, output, loader)
                result = dict(status=status, project=str(project), plugin=support.read(package / support.MANIFEST)['plugin'],
                              package=str(package), built=False, engineBuildId=support.engine_identity(engine),
                              loadedModules=support.read(output / 'loaded.json')['modules'], evidence=str(output))
            support.write(output / 'result.json', result)
            return result
        except Exception as error:
            support.write(output / 'failure.json', dict(status='failed', reason=str(error), evidence=str(output)))
            raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', type=Path, required=True)
    parser.add_argument('--engine', type=Path)
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument('--source', type=Path)
    choice.add_argument('--package', type=Path)
    choice.add_argument('--recover', action='store_true')
    choice.add_argument('--project-dependencies', action='store_true', help='Prepare EditorSupport.json (default)')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    try:
        result = prepare(args.project, engine=args.engine, output=args.output, source=args.source,
                         package=args.package, recover=args.recover)
    except (ValueError, RuntimeError, OSError, KeyError) as error:
        print(json.dumps(dict(status='failed', reason=str(error))))
        return 1
    print(json.dumps(result))
    return 0


if __name__ == '__main__':
    sys.exit(main())
