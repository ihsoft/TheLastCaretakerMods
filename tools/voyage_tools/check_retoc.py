"""Check filtered legacy import layouts against a live, isolated stock package."""

import argparse
from pathlib import Path
import tempfile
import shutil

from . import Game, cli, retoc
from .build import _check_path
from .native import BIN, published_binary
from .paths import REPO


SAMPLE = "/Game/Blueprints/Equipment/ToolAbilities/BP_ToolAbility_Maintenance_Dismantle"


def check(game, candidate=BIN):
    """Use both writer profiles, then read each rebuilt container through the game API."""
    binary = published_binary("retoc", folder=Path(candidate).resolve())
    owner = REPO / "Tmp/VoyageTools"
    _check_path(REPO, owner)
    owner.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="check-retoc-", dir=owner))
    try:
        with game.open_assets() as stock:
            path = stock.resolve(SAMPLE)
            original = stock.inspect(path)
            if original.status != "ok":
                raise ValueError(f"Review stock fixture {SAMPLE}: {original.issues}")
            containers = stock.containers

        sizes = {}
        payload = None
        for version in ("UE5_7", "UE5_8"):
            root = work / version
            stage = root / "legacy"
            header = retoc.extract_path(root / "extract", containers, path, stage,
                                        binary=binary, version=version)
            sizes[version] = header.stat().st_size
            stream = header.with_suffix(".uexp").read_bytes()
            if payload is not None and payload != stream:
                raise ValueError("Changing import layout also changed the export stream")
            payload = stream
            container = root / "Probe_P.utoc"
            retoc.encode(root / "pack", stage, container, binary=binary)
            retoc.verify(root / "verify", container)
            if retoc.list_packages(root / "inventory", container) != [path]:
                raise ValueError(f"Unexpected package inventory in {container}")
            with game.open_assets(container) as rebuilt:
                restored = rebuilt.inspect(path)
                if (restored.status != "ok" or restored.name != original.name or
                        restored.exports != original.exports):
                    raise ValueError(f"Stock export readback differs for {version}: {restored.issues}")
        if sizes["UE5_8"] <= sizes["UE5_7"]:
            raise ValueError(f"Fixture no longer exercises expanded imports: {sizes}")
        shutil.rmtree(work)
        return dict(steamBuildId=game.steam_build_id, package=path, headerBytes=sizes,
                    exports=len(original.exports), candidate=str(binary))
    except BaseException as error:
        error.add_note(f"retoc diagnostics: {work}")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path, default=BIN, help="Private retoc publication directory")
    args = parser.parse_args()
    with cli.report_errors():
        cli.print_result(check(Game.open(), args.candidate))
