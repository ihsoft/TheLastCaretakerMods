"""Run the template and all compiled Blueprint checks in one editor session."""
import os
from pathlib import Path
import runpy

output = Path(os.environ["VOYAGE_EDITOR_TEST_RUN"])
mod = Path(os.environ["VOYAGE_EDITOR_TEST_MOD"])
os.environ["SMARTOUTLET_TEST_OUTPUT"] = str(output)
validate = runpy.run_path(str(mod / "Settings/validate_template.py"))["validate"]
validate(mod / "Assets/SmartOutlet.ini")
runpy.run_path(str(Path(__file__).with_name("RunAll.py")), run_name="__main__")
(output / "checks-validation.json").replace(output / "editor-validation.json")
