"""Read the four arguments of Voyage's Early Access version formatter on disk."""

import argparse
import json
from pathlib import Path
import re
import struct
import subprocess
import sys


TOOLS = Path(__file__).resolve().parent
TEMPLATE = "Early Access - {0}.{1}.{2}.{3}"
SHIPPING_EXE = Path("Voyage/Binaries/Win64/VoyageSteam-Win64-Shipping.exe")


def formatter_arguments(body, last_reference):
    """Follow number-conversion results into the four Windows x64 format arguments."""
    calls = [i for i, ins in enumerate(body) if ins.address > last_reference and ins.mnemonic == "call"]
    for n in range(len(calls) - 5):
        conversions = calls[n:n + 4]
        targets = {body[i].op_str for i in conversions}
        if len(targets) != 1 or not body[conversions[0]].op_str.startswith("0x"):
            continue
        if not all(body[i].op_str.startswith("0x") for i in calls[n + 4:n + 6]):
            continue
        # Each conversion starts by zeroing its formatting options.
        starts = [i for i in range(calls[n - 1] + 1 if n else 0, conversions[0])
                  if body[i].mnemonic == "xorps"]
        if not starts:
            continue
        values = {}
        converted = []
        for i in range(starts[-1], calls[n + 5]):
            op = body[i]
            args = op.op_str.split(", ")
            if i in conversions or i == calls[n + 4]:
                value = values.get("edx")
                if i in conversions and not isinstance(value, int):
                    break
                for reg in ("rax", "rcx", "rdx", "edx", "r8", "r9", "r10", "r11"):
                    values.pop(reg, None)
                if i in conversions:
                    values["rax"] = ("number", len(converted))
                    converted.append(value)
            elif op.mnemonic == "mov":
                dst, src = args
                # Accept the observed 64-bit pointer moves and integer writes.
                # Reject a new partial-register write that might corrupt a saved argument.
                if not re.fullmatch(r"r(?:[abcd]x|[sb]p|[sd]i|[89]|1[0-5])|edx|r8b|qword ptr \[rsp \+ 0x(?:20|28)\]", dst):
                    break
                if dst in ("rdx", "edx", "r8b"):
                    values.pop({"rdx": "edx", "edx": "rdx", "r8b": "r8"}[dst], None)
                values[dst] = int(src, 0) if re.fullmatch(r"0x[0-9a-f]+|[0-9]+", src) else values.get(src)
            elif op.mnemonic == "xor" and args == ["edx", "edx"]:
                values["edx"] = 0
                values.pop("rdx", None)
            elif op.mnemonic == "lea":
                values.pop(args[0], None)
                if args[0] == "rdx":
                    values.pop("edx", None)
            elif op.mnemonic not in ("xorps", "movdqu"):
                break
        else:
            slots = ("r8", "r9", "qword ptr [rsp + 0x20]", "qword ptr [rsp + 0x28]")
            order = [values.get(slot) for slot in slots]
            if set(order) == {("number", i) for i in range(4)}:
                yield ".".join(str(converted[index]) for _, index in order)


def read_version(executable):
    # The same libraries are used by Inspect-VoyageNativeMemberAccess.py.
    local_packages = str(TOOLS.parent / ".tools/energy-inspection-python")
    if local_packages not in sys.path:
        sys.path.append(local_packages)
    import capstone
    import pefile

    try:
        image = pefile.PE(str(executable), fast_load=True)
    except pefile.PEFormatError as error:
        raise ValueError(f"Invalid shipping executable: {error}") from error
    with image as pe:
        if pe.FILE_HEADER.Machine != 0x8664:
            raise ValueError("Expected an x64 Voyage shipping executable.")
        sections = {section.Name.rstrip(b"\0"): section for section in pe.sections}
        literal = (TEMPLATE + "\0").encode("utf-16le")
        data = sections[b".rdata"]
        locations = [m.start() for m in re.finditer(re.escape(literal), data.get_data())]
        if len(locations) != 1:
            raise ValueError("Expected one Early Access version format string.")
        target = data.VirtualAddress + locations[0]
        code = sections[b".text"]
        text = code.get_data()
        # Both branches load the template through a RIP-relative LEA.
        refs = set()
        for m in re.finditer(rb"\x48\x8d\x15|\x4c\x8d\x0d", text):
            at = code.VirtualAddress + m.start()
            if at + 7 + struct.unpack_from("<i", text, m.end())[0] == target:
                refs.add(at)
        directory = pe.OPTIONAL_HEADER.DATA_DIRECTORY[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_EXCEPTION"]]
        table = pe.get_data(directory.VirtualAddress, directory.Size)
        decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
        versions = []
        for start, end, _ in struct.iter_unpack("<III", table):
            local_refs = [ref for ref in refs if start <= ref < end]
            if local_refs:
                body = list(decoder.disasm(pe.get_data(start, end - start), start))
                versions.extend(formatter_arguments(body, max(local_refs)))
        if len(versions) != 1:
            raise ValueError("Could not uniquely decode four version arguments. Check the installed game's main menu.")
        return versions[0]


def installed_version(game_root=None, expected_build=None):
    command = [sys.executable, "-B", str(TOOLS / "run_powershell.py"), str(TOOLS / "Get-VoyageBuildFingerprint.ps1")]
    if game_root:
        command.extend(["-GameRoot", str(game_root)])

    def fingerprint():
        return json.loads(subprocess.check_output(command, encoding="utf-8-sig"))

    installation = fingerprint()
    build = installation["steam"]["buildId"]
    if not build or (expected_build is not None and build != expected_build):
        raise ValueError(f"Installed Steam build {build} does not match the required build {expected_build}.")
    version = read_version(Path(installation["gameRoot"]) / SHIPPING_EXE)
    if fingerprint()["steam"]["buildId"] != build:
        raise ValueError("Steam build changed while reading the game version.")
    return {"steamBuildId": build, "gameVersion": version,
            "gameVersionBasis": f"{SHIPPING_EXE.name} Early Access formatter arguments for Steam build {build}."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-root", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(installed_version(args.game_root)))
    except (OSError, ValueError, KeyError, ImportError, subprocess.SubprocessError, struct.error) as error:
        parser.exit(1, f"Game version extraction failed: {error}\n")
