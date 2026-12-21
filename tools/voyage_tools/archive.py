"""Schema 4 and 5 release layouts shared by the packager and installer."""

from dataclasses import dataclass
from datetime import UTC, datetime
import hashlib
import json
from io import BytesIO
from pathlib import Path
import re
import stat
import subprocess
import tempfile
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED

from .build import _check_path, _unlinked
from .native import read, write
from .paths import REPO


class ArchiveLayoutMismatch(ValueError):
    """The ZIP entries do not match the requested release layout."""


@dataclass(frozen=True)
class Layout:
    name: str
    logic: bool = False
    settings: bool = False
    plugin: str | None = None
    plugin_patch: bool = False
    actor_name: str | None = None

    @property
    def install_plan(self):
        return [dict(archivePath=self.entry(name), installRelativePath=self.destination(name))
                for name in self.files]

    @property
    def archive_entries(self):
        entries = [self.entry(name) for name in self.files]
        if self.kind == "logicmods":
            entries.append(self.prefix)
        if self.kind == "pakalt":
            entries.append("vortex_override_instructions.json")
        return entries

    @classmethod
    def from_manifest(cls, manifest: Path):
        _unlinked(manifest)
        data = read(manifest)
        name, version = data.get("mod"), data.get("version")
        plugin = None
        if data.get("schemaVersion") == 5:
            record = data.get("contentPlugin")
            if not isinstance(record, dict) or not isinstance(record.get("pluginName"), str):
                raise ValueError("Missing content plugin identity")
            plugin = record["pluginName"]
        elif data.get("schemaVersion") != 4:
            raise ValueError("Unsupported release manifest schema")
        if not isinstance(name, str) or not isinstance(version, str) or not re.fullmatch(r"V[1-9][0-9]*", version):
            raise ValueError("Invalid release identity")
        layouts = [cls(name, logic, settings, plugin) for logic in (False, True) for settings in (False, True)]
        if plugin:
            layouts.extend(cls(name, False, settings, plugin, plugin_patch=True) for settings in (False, True))
        if "actorName" in data:
            layouts = [cls(name, True, plugin=plugin, actor_name=data["actorName"])]
        if "installation" in data:
            matches = [layout for layout in layouts if layout.install_plan == data["installation"]]
        else:
            # Retained releases predate the installation record. Recognize only exact supported ZIP layouts.
            path = manifest.parent / f"{name}-{version}.zip"
            _unlinked(path)
            try:
                with ZipFile(path) as archive:
                    entries = sorted(archive.namelist())
            except BadZipFile as error:
                raise ValueError(f"Invalid ZIP: {path}") from error
            matches = [layout for layout in layouts if sorted(layout.archive_entries) == entries]
        if len(matches) != 1:
            raise ValueError(f"Unknown installation layout in {manifest}")
        return matches[0]

    def __post_init__(self):
        if self.actor_name is not None and (
                not self.logic or self.plugin or self.settings or not isinstance(self.actor_name, str)
                or not re.fullmatch(re.escape(self.name) + r"[A-Za-z0-9_]+", self.actor_name)):
            raise ValueError("An alternate LogicMod entry must be a named variant of the owning mod")
        if self.plugin_patch and (not self.plugin or self.logic):
            raise ValueError("A plugin patch requires a standalone content plugin")
        if any(not re.fullmatch(r"[A-Za-z0-9_]+", value) for value in
               ([self.name, self.plugin] if self.plugin is not None else [self.name])):
            raise ValueError(f"Unsupported layout: {self}")

    @property
    def prefix(self):
        if self.plugin or self.logic and self.settings:
            return self.paks + "/"
        return "LogicMods/" if self.logic else ""

    @property
    def payload(self):
        return [self.stem + ext for ext in (".pak", ".ucas", ".utoc")]

    @property
    def stem(self):
        if self.actor_name:
            return self.actor_name
        return self.name if self.logic or (self.plugin and not self.plugin_patch) else self.name + "_P"

    @property
    def paks(self):
        return "Voyage/Content/Paks" + ("/LogicMods" if self.logic else "")

    @property
    def descriptor(self):
        return self.plugin + ".uplugin"

    def destination(self, name):
        if self.plugin and name == self.descriptor:
            return f"Voyage/Mods/{self.plugin}/{name}"
        return self.paks + "/" + name

    def entry(self, name):
        if self.plugin:
            return self.destination(name)
        return self.prefix + name

    @property
    def kind(self):
        if self.plugin or self.logic and self.settings:
            return "root"
        if self.settings:
            return "pakalt"
        return "logicmods" if self.logic else "pak"

    def instructions(self):
        return [dict(type="copy", source=n, destination=n) for n in self.files] + [
            dict(type="setmodtype", value="thelastcaretaker-pakalt")]

    def plugin_record(self, files):
        name = self.descriptor
        data = json.loads(files[name].decode("utf-8-sig"))
        if (data.get("CanContainContent") is not True or data.get("EnabledByDefault") is not True
                or data.get("ExplicitlyLoaded") is not False or data.get("Modules") != []):
            raise ValueError(f"Invalid content plugin descriptor: {name}")
        return dict(type="content-plugin-descriptor", pluginName=self.plugin,
                    artifact=_record(name, files[name]), archivePath=self.entry(name),
                    installRelativePath=self.destination(name))

    @property
    def files(self):
        return (self.payload + ([self.name + ".ini"] if self.settings else [])
                + ([self.descriptor] if self.plugin else []))

    def validate(self, manifest: Path, build: str, allow_dirty: bool):
        version, files, _, _ = self._read_release(manifest, build, allow_dirty)
        return version, files

    def _read_release(self, manifest: Path, build: str | None, allow_dirty: bool):
        _unlinked(manifest)
        original = manifest.read_bytes()
        data = json.loads(original.decode("utf-8-sig"))
        if build is None:
            fingerprint = data.get("gameFingerprint")
            build = fingerprint.get("steamBuildId") if isinstance(fingerprint, dict) else None
            if not isinstance(build, str) or not build.isascii() or not build.isdigit():
                raise ValueError("Missing or invalid Steam build ID")
        version = data.get("version")
        schema = 5 if self.plugin else 4
        if (data.get("schemaVersion") != schema or data.get("mod") != self.name
                or data.get("actorName") != self.actor_name
                or ("contentPlugin" in data) != bool(self.plugin)
                or not isinstance(version, str) or not re.fullmatch(r"V[1-9][0-9]*", version)
                or data.get("gameFingerprint") != {"steamBuildId": build}):
            raise ValueError(f"Expected {self.name} schema {schema} release for Steam build {build}")
        if type(data.get("dirtySource")) is not bool or data["dirtySource"] and not allow_dirty:
            raise ValueError("Missing dirtySource flag or dirty source without --allow-dirty-source")
        root = manifest.parent
        archive = root / f"{self.name}-{version}.zip"
        _unlinked(archive)
        raw = archive.read_bytes()
        if data.get("archive") != _record(archive.name, raw, archive=True):
            raise ValueError(f"ZIP identity mismatch: {archive}")
        if "installation" in data and data["installation"] != self.install_plan:
            raise ArchiveLayoutMismatch(f"Unexpected installation layout: {manifest}")
        try:
            with ZipFile(BytesIO(raw)) as z:
                if sorted(z.namelist()) != sorted(self.archive_entries):
                    raise ArchiveLayoutMismatch(f"Unexpected ZIP inventory: {archive}")
                if any(stat.S_ISLNK(i.external_attr >> 16) for i in z.infolist()):
                    raise ValueError(f"Linked ZIP entry: {archive}")
                files = {name: z.read(self.entry(name)) for name in self.files}
                if self.kind == "pakalt" and json.loads(z.read("vortex_override_instructions.json")) != self.instructions():
                    raise ValueError("Invalid Vortex copy instructions")
        except BadZipFile as error:
            raise ValueError(f"Invalid ZIP: {archive}") from error
        records = data.get("payload")
        if (not all(files.values()) or not isinstance(records, list)
                or [r.get("name") for r in records] != self.payload):
            raise ValueError(f"Manifest payload mismatch: {archive}")
        loose = {r["name"]: _artifact_path(root, r, files[r["name"]]) for r in records}
        if any(p.exists() for p in loose.values()) and not all(p.is_file() for p in loose.values()):
            raise ValueError("Incomplete loose container triplet")
        if self.plugin:
            record = data["contentPlugin"]
            expected_plugin = self.plugin_record(files)
            artifact = record.get("artifact", {})
            if artifact.get("name") != self.descriptor or record != dict(expected_plugin, artifact=artifact):
                raise ValueError("Content plugin manifest differs from archived descriptor")
            loose[self.descriptor] = _artifact_path(root, artifact, files[self.descriptor])
        for name, path in loose.items():
            if path.exists() and path.read_bytes() != files[name]:
                raise ValueError(f"Loose file differs from ZIP: {name}")
        return version, files, raw, original


def retain_release(manifest: Path, *, allow_dirty_source: bool = False):
    """Keep the validated ZIP and original manifest without requiring a local game."""
    layout = Layout.from_manifest(manifest)
    version, _, raw, original = layout._read_release(manifest, None, allow_dirty_source)
    label = f"{layout.name}-{version}"
    destination = REPO / "artifacts/installations" / label
    _check_path(REPO, destination)
    pair = {label + ".zip": raw, "release-manifest.json": original}
    report = dict(mod=layout.name, artifactVersion=version, archivePath=str(destination / (label + ".zip")),
                  releaseManifestPath=str(destination / "release-manifest.json"))

    def matches(directory):
        if not directory.is_dir() or {p.name for p in directory.iterdir()} != pair.keys():
            return False
        for name, expected in pair.items():
            path = directory / name
            _unlinked(path)
            if not path.is_file() or path.read_bytes() != expected:
                return False
        return True

    if destination.exists():
        if matches(destination):
            return dict(report, status="reused")
        raise FileExistsError(f"Conflicting retained release: {destination}")
    mod = REPO / "mods" / layout.name
    if (mod / "version.txt").read_text(encoding="utf-8-sig").strip() != version[1:]:
        raise ValueError(f"Finalize {layout.name} version.txt for {version} before retention")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix=f".{label}-") as tmp:
        staged = Path(tmp) / label
        staged.mkdir()
        for name, content in pair.items():
            (staged / name).write_bytes(content)
        if not matches(staged):
            raise OSError(f"Retained release readback failed: {label}")
        staged.rename(destination)
    return dict(report, status="retained")


def _artifact_path(root, record, content):
    name = record["name"]
    path = record.get("path")
    if (not isinstance(path, str) or Path(path).anchor or "\\" in path
            or any(part in ("", ".", "..") for part in path.split("/")) or Path(path).name != name
            or record != dict(_record(name, content), path=path)):
        raise ValueError(f"Invalid manifest artifact: {name}")
    _check_path(root, root / path)
    return root / path


def _record(name, content, *, archive=False):
    result = dict(name=name, path=name, size=len(content))
    if archive:
        result["sha256"] = hashlib.sha256(content).hexdigest().upper()
    return result


def publish_candidate(run, layout, sources, build, allow_dirty):
    paths = [p.relative_to(REPO).as_posix() for p in sources]
    status = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all", "--", *paths],
                            cwd=REPO, capture_output=True)
    if status.returncode:
        raise RuntimeError(status.stderr.decode(errors="replace"))
    dirty = bool(status.stdout)
    if dirty and not allow_dirty:
        raise ValueError("Uncommitted release inputs require --allow-dirty-source")
    archive = run.output / f"{layout.name}-{run.version}.zip"
    manifest = run.output / "release-manifest.json"
    if manifest.exists():
        raise FileExistsError(manifest)
    with ZipFile(archive, "x", compression=ZIP_DEFLATED, compresslevel=9) as z:
        if layout.kind == "logicmods":
            z.mkdir(layout.prefix)
        for name in layout.files:
            z.write(run.output / name, layout.entry(name))
        if layout.kind == "pakalt":
            z.writestr("vortex_override_instructions.json", json.dumps(layout.instructions(), indent=2))
    pending = run.output / "pending-manifest.json"
    write(pending, dict(
        schemaVersion=5 if layout.plugin else 4, mod=layout.name, version=run.version,
        createdAtUtc=datetime.now(UTC).isoformat(),
        dirtySource=dirty, gameFingerprint=dict(steamBuildId=build),
        installation=layout.install_plan,
        **({"actorName": layout.actor_name} if layout.actor_name else {}),
        sourcePaths=[dict(path=p, type="directory" if (REPO / p).is_dir() else "file") for p in paths],
        payload=[_record(n, (run.output / n).read_bytes()) for n in layout.payload],
        archive=_record(archive.name, archive.read_bytes(), archive=True),
        changelog=dict(path=f"mods/{layout.name}/CHANGELOG.md"),
        **({"contentPlugin": layout.plugin_record({layout.descriptor: (run.output / layout.descriptor).read_bytes()})}
           if layout.plugin else {})))
    _, files = layout.validate(pending, build, allow_dirty)
    if any((run.output / name).read_bytes() != content for name, content in files.items()):
        raise ValueError(f"Archive differs from staged inputs: {archive}")
    pending.rename(manifest)
    return dirty
