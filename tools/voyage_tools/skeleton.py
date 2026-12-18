"""Create the maintained, documentation-only starting point for a new mod."""

from pathlib import Path
import re

from .build import _unlinked
from .paths import REPO


def create_mod(name: str, summary: str, *, repo: Path = REPO) -> dict:
    """Create the skeleton exactly once. Never overwrite an existing mod."""
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9]{0,63}", name) or re.fullmatch(
            r"CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]", name, re.I):
        raise ValueError("Use a portable mod name of 1–64 ASCII letters and digits starting with a letter")
    goal = summary.strip()
    if not 3 <= len(goal) <= 240 or len(goal.splitlines()) != 1:
        raise ValueError("Summary must be one line of 3 to 240 characters")
    mods = repo / "mods"
    _unlinked(mods)
    target = mods / name
    if any(path.name.casefold() == name.casefold() for path in mods.iterdir()):
        raise FileExistsError(f"Mod name already in use: {name}")
    target.mkdir()
    try:
        for filename, template in _FILES.items():
            with (target / filename).open("x", encoding="utf-8", newline="\n") as output:
                output.write(template.format(name=name, goal=goal))
    except OSError as error:
        error.add_note(f"Inspect the incomplete skeleton at {target} before retrying")
        raise
    return dict(status="created", mod=name, path=str(target), files=list(_FILES))


_FILES = {
    "AGENTS.md": """# {name} index

Start with the [repository index](../../AGENTS.md) for shared rules and
knowledge. For a new mod, follow its
[starting workflow](../../docs/new-mod-rule.md).

- **Read first for every mod task.** [Architecture](ARCHITECTURE.md) records the
  current design and known game contracts. It starts with the planned state.
- [Changelog](CHANGELOG.md) holds player-facing notes for the next Nexus release.
""",
    "ARCHITECTURE.md": """# {name} architecture

## Current state

The mod is planned. No implementation, build, installation, or game validation
exists yet.

## Goal

{goal}

## Established game contracts

None recorded yet. Identify the game object and its owning behavior before
selecting an implementation or pinning a Steam build ID.
""",
    "README.md": """# {name}

Planned mod

{goal}

No candidate build command is available yet.
""",
    "CHANGELOG.md": """# Changelog

## Next

<!-- Add concise player-facing changes for the next numbered release. -->
""",
    "version.txt": "0\n",
}
