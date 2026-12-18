"""Executed by a fresh Unreal process after attaching the same package again."""
import json
from pathlib import Path
import unreal

asset = unreal.load_asset('/Game/Test/DA_Probe')
identity = asset.get_class().get_path_name()
value = asset.get_editor_property('sample_value')
if identity != '/Script/SupportFixture.SupportFixtureAsset' or value != 73:
    raise RuntimeError(f'Unexpected reopened asset: {identity}, value {value}')
saved = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_saved_dir()))
(saved / 'verified-asset.json').write_text(
    json.dumps(dict(nativeIdentity=identity, valueAfterReopen=value)), encoding='utf-8')
