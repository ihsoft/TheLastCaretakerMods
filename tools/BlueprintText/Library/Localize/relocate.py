"""Relocate the two saved Localize assets together in a disposable library project."""
import json
from pathlib import Path

import unreal

root = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
source, dest = json.loads((root / "relocate.json").read_text(encoding="utf-8"))
editor = unreal.EditorAssetLibrary
registry = unreal.AssetRegistryHelpers.get_asset_registry()
registry.wait_for_completion()
if not editor.rename_directory(source, dest):
    raise RuntimeError(f"Cannot move {source} to {dest}")
library = editor.load_asset(dest + "/BFL_Localize")
unreal.BlueprintEditorLibrary.compile_blueprint(library)
if library.get_editor_property("status") != unreal.BlueprintStatus.BS_UP_TO_DATE:
    raise RuntimeError(f"Could not compile {library}")
if not editor.save_directory(dest, only_if_is_dirty=False):
    raise RuntimeError(f"Failed to save {dest}")
