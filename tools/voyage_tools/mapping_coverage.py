"""Audit the finished USMAP against stock IoStore headers, without reading object bodies."""


def _path(io, ref):
    obj = io.ResolveObjectIndex(ref)
    if obj is None:
        raise ValueError(f"Unresolved header reference {ref} in {io.Name}")
    return str(obj.GetPathName())


def _qualified(row):
    return f"{row.package}.{row.name}"


def _check(label, expected, actual):
    missing = sorted(expected - actual)
    if missing:
        raise ValueError(f"Missing {len(missing)} {label} in USMAP: {missing[:10]}")
    return len(expected)


class HeaderCoverage:
    def __init__(self, native):
        self.objects = 0
        self.classes = set()
        self.imports = set()
        self.declarations = {}
        self.parents = {}
        self._scripts = {}
        self._data_assets = set()
        self._metaclasses = {}
        # Unlike the body reader, discover declaration kinds by inheritance.
        roots = {"/Script/CoreUObject.Class": 2, "/Script/CoreUObject.ScriptStruct": 1,
                 "/Script/CoreUObject.Enum": 0}
        for row in native.schemas:
            if row.kind != 2:
                continue
            for base in native.lineage(row.name):
                path = _qualified(base)
                if path in roots:
                    self._metaclasses[_qualified(row)] = roots[path]
                    break
                if path == "/Script/Engine.DataAsset":
                    self._data_assets.add(_qualified(row))
                    break

    def _script(self, io, ref):
        if ref.TypeAndId not in self._scripts:
            self._scripts[ref.TypeAndId] = _path(io, ref)
        return self._scripts[ref.TypeAndId]

    def scan(self, io):
        if io.ExportMapLength != len(io.ExportMap):
            raise ValueError(f"Uncovered optional exports in {io.Name}")
        for ref in io.ImportMap:
            if ref.IsScriptImport:
                path = self._script(io, ref)
                # Only direct children of a script package, excluding CDOs and delegate functions.
                if (path.count(".") == 1 and ":" not in path and ".Default__" not in path
                        and not path.endswith("__DelegateSignature")):
                    self.imports.add(path)

        local, script_exports = {}, []
        self.objects += len(io.ExportMap)
        for i, entry in enumerate(io.ExportMap):
            ref = entry.ClassIndex
            if ref.IsScriptImport:
                cls = self._script(io, ref)
                script_exports.append((i, cls.rsplit(".", 1)[-1]))
            else:
                # Value alone aliases local export 0 with package import (0, 0).
                if ref.TypeAndId not in local:
                    local[ref.TypeAndId] = _path(io, ref)
                cls = local[ref.TypeAndId]
            self.classes.add(cls)
            if cls in self._metaclasses:
                key = f"{io.Name}.{io.CreateFNameFromMappedName(entry.ObjectName)}"
                if key in self.declarations:
                    raise ValueError(f"Duplicate cooked declaration {key}")
                kind = self._metaclasses[cls]
                self.declarations[key] = kind
                if kind == 2:
                    self.parents[key] = _path(io, entry.SuperIndex)
        return script_exports

    def verify(self, parsed):
        actual = {_qualified(s): s.kind for s in parsed.schemas}
        actual.update((_qualified(e), 0) for e in parsed.enum_definitions)
        classes = {key for key, kind in actual.items() if kind == 2}
        assets = set(self._data_assets)
        while more := {key for key, parent in self.parents.items() if parent in assets} - assets:
            assets.update(more)
        missing = sorted(self.imports - actual.keys())
        return dict(objects=self.objects,
                    declarations=_check("cooked declarations", self.declarations.items(), actual.items()),
                    objectClasses=_check("object classes", self.classes, classes),
                    blueprintDataAssets=_check("Blueprint data assets", assets - self._data_assets, classes),
                    nativeImports=len(self.imports), mappedNativeImports=len(self.imports) - len(missing),
                    missingNativeImports=missing)
