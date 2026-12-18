"""Encode a GLB 2 container without changing the caller's buffer."""
import json
import struct


def encode_glb(doc, binary):
    header = json.dumps(doc, allow_nan=False, separators=(",", ":")).encode()
    header += b" " * (-len(header) % 4)
    pad = b"\0" * (-len(binary) % 4)
    size = len(binary) + len(pad)
    return b"".join((struct.pack("<4sII", b"glTF", 2, 28 + len(header) + size),
                     struct.pack("<I4s", len(header), b"JSON"), header,
                     struct.pack("<I4s", size, b"BIN\0"), binary, pad))
