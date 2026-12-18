"""Read the exact numbered local handoff, without rebuilding it."""

from dataclasses import dataclass
import hashlib
import json
import re
from pathlib import Path

from tools.voyage_tools.paths import REPO


@dataclass(frozen=True)
class Release:
    mod: str
    number: int
    size: int
    sha256: str
    notes: list[str]
    path: Path | None = None

    def content(self):
        if self.size > 100 * 1024 * 1024:
            raise ValueError("ZIP exceeds the 100 MiB single-part limit")
        if self.path is None:
            raise ValueError("Missing retained ZIP path")
        data = self.path.read_bytes()
        if len(data) != self.size or hashlib.sha256(data).hexdigest() != self.sha256:
            raise ValueError("Retained ZIP changed before upload")
        return data


def entries(text):
    return [" ".join(item.split()) for item in re.split(r"(?m)^- +", text) if item.strip()]


def retained(mod, root=REPO):
    source = root / "mods" / mod
    number = (source / "version.txt").read_text(encoding="utf-8-sig").strip()
    if not re.fullmatch("[1-9][0-9]*", number):
        raise ValueError("No numbered local release")
    version = "V" + number
    folder = root / "artifacts/installations" / f"{mod}-{version}"
    manifest = json.loads((folder / "release-manifest.json").read_text(encoding="utf-8-sig"))
    archive = manifest["archive"]
    path = folder / f"{folder.name}.zip"
    if (manifest["mod"] != mod or manifest["version"] != version
            or archive["name"] != path.name or archive.get("path", path.name) != path.name
            or path.stat().st_size != archive["size"]):
        raise ValueError("Local release metadata mismatch")
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != archive["sha256"].lower():
        raise ValueError("Local ZIP differs from release manifest")
    text = (source / "CHANGELOG.md").read_text(encoding="utf-8-sig")
    sections = re.findall(rf"^## {version}[ \t]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    if len(sections) != 1 or not (notes := entries(sections[0])):
        raise ValueError(f"Expected one nonempty changelog for {version}")
    return Release(mod, int(number), archive["size"], digest, notes, path)
