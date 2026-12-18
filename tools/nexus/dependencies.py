"""Explicit Nexus file requirements, independent of previous releases."""


def requirements(config, mod):
    names = config["mods"][mod]["dependencies"]
    if not isinstance(names, list) or len(names) != len(set(names)):
        raise ValueError(f"Expected unique dependency names for {mod}")
    result = {}
    for name in names:
        item = config["dependencies"][name]
        if (not item.keys() <= {"min_version_id", "max_version_id"}
                or "min_version_id" not in item
                or not all(isinstance(v, str) and v.isdecimal() for v in item.values())):
            raise ValueError(f"Invalid Nexus version range for {name}")
        result[name] = {"max_version_id": None, **item}
    return result


def definitions_for(api, path):
    data = api.get(path)
    if data["dlc_dependency_definitions"]:
        raise ValueError("Unexpected DLC requirements on Nexus")
    return data["dependency_definitions"]


def check_dependencies(api, result, expected, *, write=False):
    result["dependencies"] = list(expected)
    if "version_id" not in result:
        return
    path = f"mod-file-versions/{result['version_id']}/dependencies"
    definitions = definitions_for(api, path)
    if not definitions and expected:
        if not write:
            result["action"] = "missing-dependencies"
            return
        api.set_dependencies(path + "/ranges", [{"ranges": [v]} for v in expected.values()])
        definitions = definitions_for(api, path)
    # Every configured requirement is mandatory. Never flatten alternatives
    # or silently replace a different set already present on Nexus.
    actual = []
    for definition in definitions:
        if len(definition["ranges"]) != 1:
            raise ValueError("Review alternative dependency ranges on Nexus")
        r = definition["ranges"][0]
        actual.append((r["min_version"]["id"], (r["max_version"] or {}).get("id")))
    desired = [(v["min_version_id"], v["max_version_id"]) for v in expected.values()]
    if len(actual) != len(desired) or set(actual) != set(desired):
        raise ValueError(f"Nexus requirements differ: expected {desired}, found {actual}")
