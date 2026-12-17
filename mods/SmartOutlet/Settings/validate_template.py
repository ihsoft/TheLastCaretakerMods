"""Check the distributed profile syntax without reading user settings."""
import re


def validate(path):
    sections = {"": {}}
    section = sections[""]
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        text = line.partition("#")[0].strip()
        if not text:
            continue
        if text.startswith("[") and text.endswith("]"):
            name = text[1:-1].strip()
            if not re.fullmatch(r"[^\[\]]+\.[^\[\]]+:(Input|Output)", name) or name in sections:
                raise ValueError(f"Invalid or duplicate profile at {path}:{number}")
            section = sections[name] = {}
        else:
            key, sep, value = text.partition("=")
            key = key.strip()
            if not sep or key in section:
                raise ValueError(f"Invalid or duplicate assignment at {path}:{number}")
            section[key] = value.strip()
    settings = sections.pop("")
    if settings.keys() != {"UnlockSaltWaterTank"} or settings["UnlockSaltWaterTank"].lower() not in ("true", "false"):
        raise ValueError("Expected global UnlockSaltWaterTank boolean")
    keys = ("EnablePortAtPercent", "DisablePortAtPercent", "GlowMaterialSlot")
    for name, values in sections.items():
        if values.keys() != set(keys) or not all(
                re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", v)
                for v in values.values()):
            raise ValueError(f"Expected three numeric settings in [{name}]")
        enable, disable, slot = (float(values[k]) for k in keys)
        low, high = (enable, disable) if name.endswith(":Input") else (disable, enable)
        if not (0 <= low < high <= 100 and -1 <= slot <= 31 and slot.is_integer()):
            raise ValueError(f"Invalid thresholds or material slot in [{name}]")
