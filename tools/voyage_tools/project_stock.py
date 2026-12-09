"""Prepare a maintained project's cooked stock inputs by game build and recipe."""

import json
from pathlib import Path
from uuid import uuid4
from zipfile import BadZipFile, ZipFile

from .assets import extract_packages, virtual_path
from .build import _check_path
from .release import verify_stock


class ProjectStock:
    def __init__(self, run, game, project, edits):
        self.run = run
        self.game = game
        self.project = project
        self.expected = {}
        self.children = {}
        self.changes = []
        self.refreshed = []
        self.pending = []
        self.script_objects = False
        self.marker = project.parent / "StockAssets.json"
        _check_path(run.mod, self.marker)
        self.original = self.marker.read_bytes() if self.marker.exists() else None
        self.state = dict(schema=1, steamBuildId=game.steam_build_id, assets=[])
        for index, edit in enumerate(edits):
            virtual_path(edit.package)
            virtual = virtual_path(edit.destination)
            if edit.child is not None:
                if edit.child.generator:
                    raise ValueError("A maintained project must supply its saved child Blueprint")
                self.children[edit.package] = edit.child
            recipe = json.loads(json.dumps(edit.source_recipe(), allow_nan=False))
            self.state["assets"].append(recipe)
            key = dict(schema=1, steamBuildId=game.steam_build_id, recipe=recipe)
            cache = project.parent / "Intermediate/VoyageTools/Stock" / (virtual + ".zip")
            _check_path(run.mod, cache)
            target = run.stage / virtual
            target.parent.mkdir(parents=True, exist_ok=True)
            result = self._restore(cache, key, target)
            if result is None:
                work = run.scratch / f"stock-input-{index}"
                asset = extract_packages(game, work, [edit.package])[edit.package]
                expected, changes, metadata = edit.write(asset, target.with_suffix(""), work / "edit", game=game)
                result = dict(exports=expected, changes=changes, scriptObjects=metadata)
                candidate = work / "prepared.zip"
                with ZipFile(candidate, "x") as z:
                    z.writestr("source.json", json.dumps(key))
                    z.writestr("verification.json", json.dumps(result))
                    for ext in (".uasset", ".uexp"):
                        z.write(target.with_suffix(ext), ext[1:])
                self.refreshed.append(edit.destination)
                self.pending.append((candidate, cache))
            self.expected[edit.destination] = result["exports"]
            self.changes.extend(dict(c, package=edit.package) for c in result["changes"])
            self.script_objects |= result["scriptObjects"]

    @staticmethod
    def _restore(cache, key, target):
        if not cache.is_file():
            return None
        try:
            with ZipFile(cache) as z:
                if json.loads(z.read("source.json")) != key:
                    return None
                result = json.loads(z.read("verification.json"))
                if not isinstance(result, dict) or type(result.get("scriptObjects")) is not bool:
                    return None
                if not all(isinstance(result.get(field), list) and
                           all(isinstance(item, dict) for item in result[field])
                           for field in ("exports", "changes")):
                    return None
                header, export = z.read("uasset"), z.read("uexp")
        except (BadZipFile, KeyError, ValueError):
            return None
        target.write_bytes(header)
        target.with_suffix(".uexp").write_bytes(export)
        return result

    def verify(self, container):
        return dict(verify_stock(self.run, self.game, container, self.expected, self.children),
                    refreshedStockPackages=self.refreshed)

    def accept(self):
        # All payloads have now been reopened from the candidate. Cache files
        # embed their own key, so a retry can reuse any completed replacement.
        current = self.marker.read_bytes() if self.marker.exists() else None
        if current != self.original:
            raise RuntimeError(f"Stock source state changed during preparation: {self.marker}")
        for candidate, cache in self.pending:
            _check_path(self.run.mod, cache)
            cache.parent.mkdir(parents=True, exist_ok=True)
            candidate.replace(cache)
        if current is not None and json.loads(current) == self.state:
            return
        temp = self.marker.with_name(f".{self.marker.name}.{uuid4().hex}.tmp")
        try:
            with temp.open("x", encoding="utf-8", newline="\n") as stream:
                json.dump(self.state, stream, indent=2, allow_nan=False)
                stream.write("\n")
            temp.replace(self.marker)
        finally:
            temp.unlink(missing_ok=True)
