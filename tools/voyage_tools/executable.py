"""Read-only name and address evidence in the installed Voyage shipping image."""

from contextlib import contextmanager
from dataclasses import dataclass
import re
import struct

from .cli import inspection_output
from .native import write


@contextmanager
def open_image(game):
    """Use the mapping generator's PE sections and build-relative address space."""
    from . import mapping_exe
    try:
        pe, decoder = mapping_exe.open_executable(game)
    except ImportError as error:
        raise RuntimeError("Native queries need pefile and capstone. See tools/mappings.md.") from error
    with pe:
        yield mapping_exe.Image(pe, decoder)


@dataclass(frozen=True)
class Name:
    address: int
    encoding: str
    text: str


def names(image, queries):
    """Look up a batch of identifiers once, retaining the start of the containing string."""
    if not queries or any(not q.strip() or not q.isascii() or "\0" in q for q in queries):
        raise ValueError("Expected nonempty ASCII identifiers")
    for section in (image.ro, image.rw):
        for encoding, step in (("ascii", 1), ("utf-16-le", 2)):
            pattern = re.compile(b"|".join(re.escape(q.encode(encoding)) for q in queries), re.I)
            end = 0
            for match in pattern.finditer(section.data):
                start = match.start()
                if start < end or (step == 2 and start % 2):
                    continue
                def printable(i):
                    return (0 <= i <= len(section.data) - step and 32 <= section.data[i] < 127 and
                            (step == 1 or section.data[i + 1] == 0))
                while start >= step and printable(start - step):
                    start -= step
                end = match.end()
                while printable(end):
                    end += step
                yield Name(section.base + start, encoding, section.data[start:end].decode(encoding))


def references(image, targets):
    """Candidate references for several names or addresses in one scan, grouped by target."""
    result = {address: [] for address in targets}
    if not result:
        return result
    for address in result:
        if not any(s.contains(address) for s in (image.code, image.ro, image.rw)):
            raise ValueError(f"Address outside Voyage code and data sections: {address:#x}")
    pointers = re.compile(b"|".join(re.escape(struct.pack("<Q", a)) for a in result))
    for section in (image.ro, image.rw):
        for match in pointers.finditer(section.data):
            address, = struct.unpack("<Q", match[0])
            result[address].append(dict(kind="pointer", rva=image.rva(section.base + match.start())))

    from .mapping_exe import RIP_LEA
    # Use the same RIP-relative address convention as the reflection reader.
    code = image.code.data
    for pattern, displacement in ((RIP_LEA, 3),
                                  (re.compile(rb"[\x48\x4c]\x8b[\x05\x0d\x15\x1d\x25\x2d\x35\x3d]"), 3),
                                  (re.compile(rb"[\xe8\xe9]"), 1)):
        for match in pattern.finditer(code, 0, len(code) - 4):
            target = image.relative(match.start() + displacement)
            if target not in result:
                continue
            site = image.code.base + match.start()
            row = next(image.instructions(site, displacement + 4), None)
            if row and row[1] == displacement + 4:
                result[target].append(dict(kind=row[2], rva=image.rva(site)))
    return result


def _number(text):
    return int(text, 0)


def arguments(actions):
    command = actions.add_parser("native", help="Check names and address references in the installed game image")
    command.add_argument("names", nargs="*")
    command.add_argument("--rva", type=_number, action="append", default=[], help="Build-relative target address")
    command.add_argument("--limit", type=int, default=25)
    command.add_argument("--references", action="store_true", help="Include candidate references to matching strings")
    command.add_argument("--save", action="store_true", help="Keep all matching names and references under Tmp")
    command.set_defaults(operation=run)


def run(game, args):
    if not args.names and not args.rva:
        raise ValueError("Pass a name fragment or --rva")
    if not 1 <= args.limit <= 100:
        raise ValueError("Expected a limit between 1 and 100")
    with open_image(game) as image:
        matches = sorted(names(image, args.names), key=lambda m: m.address) if args.names else []
        selected = matches if args.save else matches[:args.limit]
        targets = [image.base + rva for rva in args.rva]
        if args.references:
            targets.extend(m.address for m in selected)
        if len(set(targets)) > 100:
            raise ValueError("Narrow the name search before looking up more than 100 targets")
        sites = references(image, targets)
        result = dict(steamBuildId=game.steam_build_id, imageBase=hex(image.base), matches=len(matches))
        rows = [dict(rva=image.rva(m.address), name=m.text, encoding=m.encoding) for m in selected]
        if args.save:
            folder = inspection_output("native")
            folder.mkdir(parents=True)
            path = folder / "evidence.json"
            write(path, dict(**result, names=rows, references={image.rva(k): v for k, v in sites.items()}))
            result["reportPath"] = str(path)
        result["names"] = rows[:args.limit]
        result["references"] = {image.rva(k): dict(count=len(v), sites=v[:args.limit]) for k, v in sites.items()}
        return result
