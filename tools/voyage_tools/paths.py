"""Resolve workstation-specific paths once per program, independently of cwd."""

from dataclasses import dataclass
import os
from pathlib import Path
import tomllib


REPO = Path(__file__).resolve().parents[2]
CONFIG = "voyage.local.toml"
_EXAMPLES = {
    "blender": ("C:/Program Files/Blender Foundation/Blender 5.2/blender.exe" if os.name == "nt"
                else "/usr/bin/blender", "Blender 5 executable"),
    "game_root": ("D:/SteamLibrary/steamapps/common/Voyage" if os.name == "nt"
                  else "/mnt/SteamLibrary/steamapps/common/Voyage", "contains Voyage/Content/Paks"),
    "engine_root": ("D:/UnrealEngine/UE_5.8" if os.name == "nt"
                    else "/opt/UnrealEngine/UE_5.8", "contains Engine/Binaries"),
}


@dataclass(frozen=True)
class ToolPaths:
    repo: Path
    _paths: dict[str, Path]

    @classmethod
    def load(cls, repo: Path = REPO) -> "ToolPaths":
        repo = repo.resolve()
        config = repo / CONFIG
        try:
            with config.open("rb") as stream:
                data = tomllib.load(stream)
        except FileNotFoundError:
            return cls(repo, {})
        except tomllib.TOMLDecodeError as error:
            raise ValueError(f"{config}: {error}") from error

        if not data:
            return cls(repo, {})
        if set(data) != {"paths"} or not isinstance(data["paths"], dict):
            raise ValueError(f"Expected a single [paths] table in {config}")
        paths = {}
        for name, value in data["paths"].items():
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Expected a nonempty path for {name} in {config}")
            paths[name] = cls._absolute(repo, Path(value))
        return cls(repo, paths)

    @staticmethod
    def _absolute(repo: Path, path: Path) -> Path:
        if path.anchor and not path.is_absolute():
            raise ValueError(f"Ambiguous drive or root in path: {path}")
        return repo / path

    def optional(self, name: str) -> Path | None:
        return self._paths.get(name)

    def require_settings(self, *names: str) -> None:
        missing = [name for name in names if name not in self._paths]
        if not missing:
            return
        config = self.repo / CONFIG
        existing = config.is_file()
        if existing:
            message = [f"Add the missing settings to {config} under [paths] (create the section if missing)."]
        else:
            message = [f"Create {config} in the repository root."]
        message.append("Replace the examples with local paths, then retry.")
        if not existing:
            message.append("[paths]")
        for name in missing:
            example, hint = _EXAMPLES.get(name, ("path/to/directory", "relative to the repository root"))
            message.append(f"{name} = '{example}'  # {hint}")
        raise ValueError("\n".join(message))

    def require(self, name: str, *, override: Path | None = None) -> Path:
        """Resolve a required setting. Its consumer checks the resource itself."""
        if override is not None:
            return self._absolute(self.repo, override)
        self.require_settings(name)
        return self._paths[name]
