"""Prepare native Localize assets for a mod without editing its project."""

import argparse
import json
from pathlib import Path
import re
import shutil
import tempfile

from tools.coordination.unreal import engine_slot
from tools.UnrealEditorSupport.host import current_host
from tools.voyage_tools.native import run_tool, write
from tools.voyage_tools.paths import REPO, ToolPaths


def prepare(mod: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_]+", mod):
        raise ValueError("Expected the mod directory name, not a path")
    engine = ToolPaths.load().require("engine_root")
    source = Path(__file__).parent / "Library/Localize"
    work = REPO / "Tmp/BlueprintText"
    work.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix="localize-", dir=work))
    project = run / "Project"
    shutil.copytree(source / "Project", project, ignore=shutil.ignore_patterns("Intermediate"))
    folder = f"Mods/{mod}/Localization"
    write(project / "relocate.json", ["/Game/BlueprintTextLibrary/Localize", "/Game/" + folder])
    with engine_slot(f"Prepare Localize for {mod}"):
        run_tool(run / "relocate", current_host().editor(engine), project / "Localize.uproject",
                 "-EnablePlugins=PythonScriptPlugin,EditorScriptingUtilities", "-run=pythonscript",
                 f"-script={source / 'relocate.py'}", "-unattended", "-nullrhi", "-nop4", timeout=180)
    assets = project / "Content" / folder
    for name in ("BFL_Localize.uasset", "ST_Localize.uasset"):
        if not (assets / name).is_file():
            raise RuntimeError(f"Missing {name} after relocation. See {run / 'relocate'}")
    return assets


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mod")
    print(json.dumps({"assets": str(prepare(parser.parse_args().mod))}))
