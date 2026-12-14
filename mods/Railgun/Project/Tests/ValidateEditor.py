"""Exercise the saved settings loader in the disposable editor project."""
import os
from pathlib import Path

import unreal

run = Path(os.environ["VOYAGE_EDITOR_TEST_RUN"])
schema = Path(os.environ["VOYAGE_EDITOR_TEST_MOD"]) / "Settings/Railgun.settings.json"
project = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
if not project.samefile(run / "Project"):
    raise RuntimeError("Expected the editor test working copy")
if unreal.RailgunSettingsTest.validate_settings(str(schema), str(run / "editor-validation.json")):
    raise RuntimeError("Railgun settings validation failed")
