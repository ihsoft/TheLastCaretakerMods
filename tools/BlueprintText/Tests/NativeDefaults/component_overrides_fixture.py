"""Independent native class/instance checks and explicit BPT fixture edits."""
import json
import os
import sys
from pathlib import Path


def edit(workspace, stage):
    manifest = json.loads((workspace / 'workspace.json').read_text())
    path = workspace / manifest['assets'][0]['source']
    doc = json.loads(path.read_text())
    row = next(r for r in doc['nativeDefaults']['objects'] if r['name'] == 'ModuleComponent')
    nested = next(r for r in doc['nativeDefaults']['objects'] if r['name'] == 'Nested')
    if stage == 'override':
        cls = '/Script/BPTNativeDefaults.BPTCustomNativeComponent'
        doc['componentClassOverrides'] = [{'name': 'ModuleComponent', 'class': cls}]
        row['class'] = cls
        row['properties']['ConsumptionsOn'] = '(("Electricity", 120.000000),("FreshWater", 80.000000))'
        # A new component class uses its own class archetype; preserve the actor
        # constructor's 17/23 initialization as explicit deltas against it.
        row['properties']['ConfigData'] = '(bAutoStartModule=False,ResourceBandwidthInput=17.000000,MaxResourceAmount=5)'
        nested['properties']['Value'] = '23'
        doc['defaults']['ModuleComponent'] = doc['defaults']['ModuleComponent'].replace('.BPTNativeComponent', '.BPTCustomNativeComponent')
    elif stage == 'invalid':
        doc['componentClassOverrides'][0]['class'] = '/Script/Engine.SceneComponent'
    elif stage == 'remove':
        doc.pop('componentClassOverrides')
        row['class'] = '/Script/BPTNativeDefaults.BPTNativeComponent'
        row['properties'].pop('ConsumptionsOn')
        row['properties'].pop('ConfigData')
        nested['properties'].pop('Value')
        doc['defaults']['ModuleComponent'] = doc['defaults']['ModuleComponent'].replace('.BPTCustomNativeComponent', '.BPTNativeComponent')
    elif stage == 'child':
        row['properties']['ConsumptionsOn'] = '(("Electricity", 90.000000),("FreshWater", 60.000000))'
    path.write_text(json.dumps(doc, indent=2) + '\n')


def engine():
    import unreal
    stage = os.environ['BPT_OVERRIDE_STAGE']
    output = Path(os.environ['BPT_OVERRIDE_OUTPUT'])
    asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
    def create(name, parent):
        factory = unreal.BlueprintFactory()
        factory.set_editor_property('parent_class', parent)
        bp = asset_tools.create_asset(name, '/Game', unreal.Blueprint, factory)
        unreal.BlueprintEditorLibrary.compile_blueprint(bp)
        assert unreal.EditorAssetLibrary.save_loaded_asset(bp)
        return bp
    if stage == 'create':
        create('BP_OverrideBase', unreal.BPTNativeActor.static_class())
    elif stage == 'create-child':
        parent = unreal.load_asset('/Game/BP_OverrideBase')
        create('BP_OverrideChild', parent.generated_class())
    else:
        child = stage == 'check-child'
        bp = unreal.load_asset('/Game/BP_OverrideChild' if child else '/Game/BP_OverrideBase')
        # An ordinary editor recompile/save followed by the next fresh process must work.
        unreal.BlueprintEditorLibrary.compile_blueprint(bp)
        assert unreal.EditorAssetLibrary.save_loaded_asset(bp)
        actor = unreal.EditorLevelLibrary.spawn_actor_from_class(bp.generated_class(), unreal.Vector())
        assert actor
        expected = unreal.BPTNativeComponent if stage == 'check-removed' else unreal.BPTCustomNativeComponent
        checks = []
        for obj in (unreal.get_default_object(bp.generated_class()), actor):
            component = obj.get_editor_property('module_component')
            assert component.get_class() == expected.static_class(), component.get_class()
            assert component.get_editor_property('nested').get_editor_property('value') == 23
            assert component.get_editor_property('peer') == obj.get_editor_property('other_component')
            if expected == unreal.BPTCustomNativeComponent:
                values = {str(k): v for k, v in component.get_editor_property('consumptions_on').items()}
                assert values == ({'Electricity': 90, 'FreshWater': 60} if child else {'Electricity': 120, 'FreshWater': 80}), values
            checks.append(component.get_class().get_path_name())
        (output / (stage + '.json')).write_text(json.dumps({'status': 'passed', 'classes': checks}))
        unreal.EditorLevelLibrary.destroy_actor(actor)


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'edit': edit(Path(sys.argv[2]), sys.argv[3])
    else: engine()
