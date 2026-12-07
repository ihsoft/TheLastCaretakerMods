"""Resolve workstation-specific paths once per program, independently of cwd."""

from dataclasses import dataclass
from pathlib import Path
import tomllib


REPO = Path(__file__).resolve().parents[2]
CONFIG = "voyage.local.toml"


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

    def require(self, name: str, *, override: Path | None = None) -> Path:
        """Resolve a required setting. Its consumer checks the resource itself."""
        if override is not None:
            return self._absolute(self.repo, override)
        if name not in self._paths:
            raise ValueError(f"Set {name} under [paths] in {self.repo / CONFIG}")
        return self._paths[name]
