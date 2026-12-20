"""Exercise class selection and capacity lookup without starting the game services."""
import json
import os
from pathlib import Path

import unreal


def defaults(package):
    return unreal.get_default_object(unreal.load_class(None, package + '.' + package.rsplit('/', 1)[1] + '_C'))


manager = defaults('/Game/Mods/ContainerLidLabel/ModActor')
types = defaults('/Game/Mods/ContainerLidLabel/BFL_ContainerTypes')
box = '/Game/Blueprints/Interactives/Containers/BP_Inventory_PlayerBox'
sizes = {'Small': defaults(box + '_Small'), 'Medium': defaults(box), 'Large': defaults(box + '_Large')}

# Small inherits Medium. Only the exact class may select a capacity.
for expected, actor in [*sizes.items(), (None, None), (None, manager)]:
    matched = [size for size in sizes if types.call_method('Is' + size, (actor, manager))]
    assert matched == ([expected] if expected else []), (expected, matched)
    if expected:
        weight = manager.call_method('GetConfiguredWeight', (actor,))
        assert weight == manager.get_editor_property(expected + 'Capacity'), (expected, weight)

report = Path(os.environ['VOYAGE_EDITOR_TEST_RUN']) / 'editor-validation.json'
report.write_text(json.dumps({'status': 'passed', 'checks': ['exact container class', 'capacity by size']}))
