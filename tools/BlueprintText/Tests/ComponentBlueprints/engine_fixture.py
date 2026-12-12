"""Create/check component Blueprints independently of the BPT representation."""
import json
from pathlib import Path
import unreal

root = Path(__file__).parent
request = json.loads((root / 'request.json').read_text())
parents = (unreal.ActorComponent, unreal.SceneComponent, unreal.WidgetComponent)
tools = unreal.AssetToolsHelpers.get_asset_tools()
for parent in parents:
    name = 'BP_' + parent.__name__
    path = '/Game/ComponentBlueprintTests/' + name
    tags = {}
    if parent == unreal.ActorComponent:
        tags = {'BlueprintText.Role': 'stub', 'Example.Id': '00073',
                'Other.Note': 'line 1\n"Привет" /Game/Other.Asset', 'Other.Empty': ''}
    elif parent == unreal.SceneComponent:
        tags = {'Example.Id': 'different'}
    if request['stage'] == 'create':
        factory = unreal.BlueprintFactory()
        factory.set_editor_property('parent_class', parent.static_class())
        bp = tools.create_asset(name, '/Game/ComponentBlueprintTests', unreal.Blueprint, factory)
        assert bp
        # This member belongs to the component, not to an Actor construction tree.
        assert unreal.BlueprintEditorLibrary.add_member_variable(
            bp, 'RootComponent', unreal.BlueprintEditorLibrary.get_basic_type_by_name('string'))
        assert unreal.BlueprintEditorLibrary.add_function_graph(bp, 'InspectComponent')
        unreal.BlueprintEditorLibrary.compile_blueprint(bp)
        cdo = unreal.get_default_object(bp.generated_class())
        cdo.set_editor_property('RootComponent', 'component value')
        cdo.set_editor_property('auto_activate', True)
        if parent != unreal.ActorComponent:
            cdo.set_editor_property('relative_location', unreal.Vector(12, 34, 56))
        if parent == unreal.WidgetComponent:
            cdo.set_editor_property('draw_size', unreal.IntPoint(640, 160))
            cdo.set_editor_property('widget_class', unreal.UserWidget.static_class())
        for key, value in tags.items():
            unreal.EditorAssetLibrary.set_metadata_tag(bp, key, value)
        assert unreal.EditorAssetLibrary.save_loaded_asset(bp)
    else:
        bp = unreal.load_asset(path)
        assert {str(k): v for k, v in unreal.EditorAssetLibrary.get_metadata_tag_values(bp).items()} == tags
        cdo = unreal.get_default_object(bp.generated_class())
        assert isinstance(cdo, parent)
        assert cdo.get_editor_property('RootComponent') == 'edited component value'
        assert not cdo.get_editor_property('auto_activate')
        if parent != unreal.ActorComponent:
            location = cdo.get_editor_property('relative_location')
            assert (location.x, location.y, location.z) == (12, 34, 56)
        if parent == unreal.WidgetComponent:
            size = cdo.get_editor_property('draw_size')
            assert (size.x, size.y) == (640, 160)
            assert cdo.get_editor_property('widget_class') == unreal.UserWidget.static_class()
(root / 'result.json').write_text(json.dumps({'status': 'passed', 'stage': request['stage']}))
