"""Executed by Unreal after the initial module load."""
import unreal

factory = unreal.DataAssetFactory()
factory.set_editor_property('data_asset_class', unreal.SupportFixtureAsset.static_class())
asset = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
    'DA_Probe', '/Game/Test', unreal.SupportFixtureAsset, factory)
if not asset or asset.get_editor_property('sample_value') != 42:
    raise RuntimeError('Expected a new support asset with default value 42')
asset.set_editor_property('sample_value', 73)
if not unreal.EditorAssetLibrary.save_loaded_asset(asset):
    raise RuntimeError('Could not save the support asset')
