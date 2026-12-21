"""Read-only diagnostic: decode PE functions containing requested member offsets.

Usage: python -B -m tools.native_access members EXE OUTPUT --offset 0x778
Requires pefile and capstone. Output is game-derived and must stay in ignored Tmp/.
Byte-pattern candidates are bounded by PE exception function ranges, then
filtered by decoded memory operands. Matches are evidence, not owner proof.
"""
import bisect
from pathlib import Path
import struct
from tools.runtime.packages import use_local_packages
from .image import inspect_image


def inspect_native_members(exe, *, offsets=(), start_va=None, size=512):
    use_local_packages()
    import capstone
    import pefile

    raw = Path(exe).read_bytes()
    pe = pefile.PE(data=raw, fast_load=True)
    base = pe.OPTIONAL_HEADER.ImageBase
    directory = pe.OPTIONAL_HEADER.DATA_DIRECTORY[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_EXCEPTION']]
    table = pe.get_data(directory.VirtualAddress, directory.Size)
    funcs = sorted((start, end) for start, end, unwind in struct.iter_unpack('<III', table) if start < end)
    starts = [x[0] for x in funcs]
    candidates = set()
    if start_va is not None:
        if not 1 <= size <= 65536:
            raise ValueError('Exact window size must be 1..65536')
        candidates.add((start_va-base, start_va-base+size))
    elif not offsets:
        raise ValueError('Supply --offset or --start-va')
    for s in pe.sections:
        if not s.Characteristics & 0x20000000:
            continue
        data = s.get_data()
        for offset in offsets:
            pat = struct.pack('<I', offset)
            pos = data.find(pat)
            while pos >= 0:
                rva = s.VirtualAddress + pos
                ix = bisect.bisect_right(starts, rva) - 1
                if ix >= 0 and funcs[ix][0] <= rva < funcs[ix][1]:
                    candidates.add(funcs[ix])
                pos = data.find(pat, pos + 1)
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md.detail = True
    records = []
    for start, end in sorted(candidates):
        if end - start > 200000:
            continue
        instructions = list(md.disasm(pe.get_data(start, end-start), base+start))
        matches = []
        for i in instructions:
            for op in i.operands:
                if op.type == capstone.x86.X86_OP_MEM and op.mem.disp in offsets:
                    matches.append({'va': hex(i.address), 'offset': hex(op.mem.disp), 'instruction': i.mnemonic+' '+i.op_str})
        if matches or start_va is not None:
            records.append({'start': hex(base+start), 'end': hex(base+end), 'matches': matches,
                            'assembly': [hex(i.address)+' '+i.mnemonic+' '+i.op_str for i in instructions]})
    return {"functions": records, "candidates": len(candidates)}
