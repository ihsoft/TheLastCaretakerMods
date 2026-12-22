"""Declarative project dependencies and source-aware reuse of ready plugins.

Engine callers hold the shared queue. The generic binary tool owns installation
and recovery; this layer only composes owner inputs and selects build or reuse.
"""
import base64
from pathlib import Path

from . import editor_support as support
from . import provider_cache


def source_tree(source, overlays=()):
    source = support.unlinked(source).resolve()
    support.descriptor(source)
    ignored = {'Binaries', 'Intermediate', 'Saved', '.git'}
    files = {name: value for name, value in support.tree(source.parent).items()
             if not any(part in ignored for part in Path(name).parts)}
    support.require(not any(Path(name).parts[0] == 'Content' for name in files), 'Support source cannot contain assets')
    names = {name.casefold() for name in files}
    support.require(len(names) == len(files), 'Case-insensitive source ownership collision')
    for overlay in overlays:
        support.require(set(overlay) == {'source', 'destination'}, 'Overlay needs source and destination only')
        relative = Path(overlay['destination'])
        support.require(not relative.is_absolute() and relative.parts and relative.parts[0] == 'Source'
                        and '..' not in relative.parts, 'Overlay destination must be below Source')
        origin = support.unlinked(source.parent / overlay['source']).resolve()
        support.require(origin.is_dir(), 'Overlay source directory is missing: ' + str(origin))
        for name, value in support.tree(origin).items():
            target = (relative / name).as_posix()
            support.require(target.casefold() not in names, 'Source ownership collision: ' + target)
            names.add(target.casefold())
            files[target] = value
    return source, files


def _resolve_provider(project, engine, output, source, overlays, builder):
    support.require(not output.exists(), 'Provider output already exists')
    support.require(output.is_relative_to(support.ROOT / 'Tmp'), 'Provider output must be below repository Tmp')
    source, files = source_tree(source, overlays)
    name = source.stem
    support.require(not support.recovery_path(project).exists(), 'Interrupted preparation requires --recover')
    identity = support.engine_identity(engine)
    snapshot = dict(schema=1, packageSchema=support.PACKAGE_SCHEMA, buildRecipe=support.BUILD_RECIPE, engineBuildId=identity,
                    editorPlatform=support.current_host().value,
                    files={key: base64.b64encode(value).decode('ascii') for key, value in files.items()})
    cache = support.unlinked(project.parent / 'Saved/UnrealEditorSupport/inputs' / (name + '.json'))
    installed = project.parent / 'Plugins' / name
    output.mkdir(parents=True)
    local = support.read(cache) if cache.is_file() else {}
    reused = installed.is_dir() and {k: v for k, v in local.items() if k != 'packageKey'} == snapshot
    if reused:
        reused = support.read(installed / support.MANIFEST).get('schema') == support.PACKAGE_SCHEMA
    if reused:
        _, _, installed_files = support.package_info(installed, identity)
        reused = provider_cache.package_key(installed_files) == local.get('packageKey')
    package = installed if reused else provider_cache.find(snapshot)
    reuse = 'installed' if reused else 'shared' if package is not None else None
    built = package is None
    if built:
        composed = output / 'provider'
        for relative, value in files.items():
            path = composed / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(value)
        package = builder(composed / source.name, engine, output)
    return snapshot, package, reuse


def prepare_provider(project, engine, output, source, overlays=(), *, builder=None, loader=None, disabled_plugins=()):
    project, engine, output = map(support.unlinked, (project, engine, output))
    snapshot, package, reuse = _resolve_provider(project, engine, output, source, overlays, builder or support.build_package)
    identity = snapshot['engineBuildId']
    name = Path(source).stem
    cache = project.parent / 'Saved/UnrealEditorSupport/inputs' / (name + '.json')
    installed = project.parent / 'Plugins' / name
    built = reuse is None
    status = support.attach(project, package, engine, output, loader or support.probe, disabled_plugins=disabled_plugins)
    if built:
        provider_cache.publish(snapshot, installed, output)
    # Never mark changed sources current after a failed build, attach or load.
    temporary = cache.with_suffix('.writing')
    # Package mode may have replaced this installation since its input snapshot.
    # Bind local reuse to the package bytes that actually passed this load.
    installed_info, _, installed_files = support.package_info(installed, identity)
    support.write(temporary, dict(snapshot, packageKey=provider_cache.package_key(installed_files)))
    temporary.replace(cache)
    if built:
        support.remove_owned(output / 'provider', output)
    provider_cache.prune()
    # Cache entries may be evicted later; return the consumer-owned installation
    # instead of exposing a shared-cache path as a reusable public artifact.
    result = dict(status=status, plugin=name, package=str(installed if reuse == 'shared' else package), built=built, reuse=reuse,
                  project=str(project), engineBuildId=identity,
                  loadedModules=installed_info['modules'], evidence=str(output))
    support.write(output / 'result.json', result)
    return result


def _project_entries(project):
    """An absent declaration means no owner-supplied native dependencies."""
    project = support.unlinked(project)
    declaration = support.unlinked(project.parent / 'EditorSupport.json')
    if not declaration.exists():
        return []
    data = support.read(declaration)
    support.require(set(data) == {'schema', 'plugins'} and data['schema'] == 1
                    and isinstance(data['plugins'], list), 'Invalid EditorSupport.json')
    entries, names, modules = [], set(), set()
    # Validate the complete declaration before changing any plugin.
    for entry in data['plugins']:
        support.require(isinstance(entry, dict) and set(entry) <= {'source', 'overlays'} and 'source' in entry,
                        'Project support entries need source and optional overlays')
        source, _ = source_tree(project.parent / entry['source'], entry.get('overlays', []))
        _, provided = support.descriptor(source)
        support.require(source.stem.casefold() not in names, 'Duplicate project support plugin')
        support.require(not modules.intersection(n.casefold() for n in provided), 'Duplicate project support module')
        names.add(source.stem.casefold()); modules.update(n.casefold() for n in provided)
        entries.append((source, entry.get('overlays', [])))
    return entries


def prepare_project(project, engine, output, *, disabled_plugins=()):
    entries = _project_entries(project)
    return [prepare_provider(project, engine, Path(output) / source.stem, source, overlays,
                             disabled_plugins=disabled_plugins)
            for source, overlays in entries]


def run_in_fresh_project(project, engine, output, providers, script, arguments, *, before_load=None):
    """Attach providers, optionally prepare inputs, then load and run the consumer."""
    project, engine, output = map(support.unlinked, (project, engine, output))
    plugins = project.parent / 'Plugins'
    support.require(project.is_relative_to(support.ROOT / 'Tmp') and not plugins.exists()
                    and not (project.parent / 'Saved').exists(), 'Expected a fresh temporary project')
    entries = _project_entries(project) + [(source, ()) for source in providers]
    original = project.read_bytes()
    modules, installed = [], {}

    def collect(project, engine, names, output):
        modules.extend(names)

    try:
        for source, overlays in entries:
            name = source.stem
            folder = output / name
            snapshot, package, reuse = _resolve_provider(project, engine, folder, source, overlays, support.build_package)
            support.attach(project, package, engine, folder, collect)
            installed[name] = snapshot, package, reuse
        if before_load:
            before_load()
        support.probe(project, engine, modules, output, plugin=','.join(installed),
                      after_load=script, arguments=arguments)
        for name, (snapshot, package, reuse) in installed.items():
            support.require(support.tree(package) == support.tree(plugins / name),
                            'Installed support changed during editor load')
            if reuse is None:
                provider_cache.publish(snapshot, package, output / name)
        provider_cache.prune()
    except BaseException:
        if not support.recovery_path(project).exists():
            project.write_bytes(original)
            for name in installed:
                support.remove_owned(plugins / name, plugins)
        raise
