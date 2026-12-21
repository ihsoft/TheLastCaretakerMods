"""Check native component ownership and inherited defaults after cook."""

import json
from pathlib import Path
import sys

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[5]))

from tools.BlueprintText.tests.check_cooked_blueprints import read_fixture


def check(folder):
    content = folder / "cooked/NativeDefaults/Content"
    expected_config = {"bAutoStartModule": True, "ResourceBandwidthInput": 1000.0, "MaxResourceAmount": 1}
    for side, suffix, nested_value in (("parent", "", 41), ("child", "Child", 47)):
        header = content / f"BP_NativeDefaults{suffix}.uasset"
        package = read_fixture(header, folder / f"cooked-{side}.json")
        component = package.export("ModuleComponent")
        nested = package.export("Nested")
        other = package.export("OtherComponent")
        cdo = f"Default__BP_NativeDefaults{suffix}_C"
        if package.reference(component.outer) != (cdo,) or other.outer != component.outer:
            raise ValueError(f"Unexpected component owner in {package.name}")
        if package.reference(nested.outer) != (cdo, component.name):
            raise ValueError(f"Nested object is outside ModuleComponent in {package.name}")
        if nested.data["Properties"]["Value"] != nested_value:
            raise ValueError(f"Expected Nested.Value={nested_value} in {package.name}")
        values = component.data["Properties"]
        # Local CUE4Parse object paths use the zero-based export ordinal.
        if values["Nested"]["ObjectPath"] != f"{package.name}.{package.exports.index(nested)}":
            raise ValueError(f"Wrong Nested reference in {package.name}")
        if side == "parent":
            item = values["ItemAsset"]
            if item["ObjectPath"] != "/Game/DA_NativeItem" or item["ObjectName"] != "CurveFloat'DA_NativeItem'":
                raise ValueError(f"Unexpected parent ItemAsset: {item}")
            if values["ConfigData"] != expected_config:
                raise ValueError(f"Unexpected parent ConfigData: {values['ConfigData']}")
        else:
            template = package.reference(component.template)
            if template != ("/Game/BP_NativeDefaults", "Default__BP_NativeDefaults_C", "ModuleComponent"):
                raise ValueError(f"Unexpected child template: {template}")
            if "ItemAsset" in values or "ConfigData" in values:
                raise ValueError("Child serialized defaults that should be inherited")

    result = dict(status="passed", assets=2, reader="CUE4Parse", itemAsset="/Game/DA_NativeItem.DA_NativeItem",
                  configData=expected_config, nestedValues=[41, 47])
    (folder / "cooked-checked.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
