"""In-process binding to retoc's UE 5.8 split-package header codec."""

import ctypes
import json
from pathlib import Path
import sys

from .native import BIN, read


LIBRARY = {"win32": "voyage_header.dll", "darwin": "libvoyage_header.dylib"}.get(
    sys.platform, "libvoyage_header.so")
MANIFEST = "voyage_header.manifest.json"
_Receive = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_size_t)


def published_header_library(folder: Path = BIN) -> Path:
    path = folder / LIBRARY
    manifest = folder / MANIFEST
    hint = "Run python -m tools.voyage_tools.prepare retoc"
    if not path.is_file() or not manifest.is_file():
        raise FileNotFoundError(f"Missing retoc header library at {path}. {hint}")
    if read(manifest).get("headerLibrary") != dict(file=LIBRARY, length=path.stat().st_size, abi=1):
        raise ValueError(f"Invalid retoc header library at {path}. {hint}")
    return path


class HeaderCodec:
    def __init__(self, library: Path):
        self._process = ctypes.CDLL(str(library)).voyage_header_v1
        self._process.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.c_char_p, ctypes.c_size_t, _Receive]
        self._process.restype = ctypes.c_bool

    def _call(self, header: bytes, request: bytes) -> bytes:
        result = []
        receive = _Receive(lambda ptr, size: result.append(ctypes.string_at(ptr, size)))
        success = self._process(header, len(header), request, len(request), receive)
        data, = result
        if not success:
            raise ValueError(f"retoc header: {data.decode('utf-8')}")
        return data

    def describe(self, header: bytes) -> dict:
        return json.loads(self._call(header, b""))

    def rename(self, header: bytes, changes: dict[str, str]) -> bytes:
        return self._call(header, json.dumps(changes).encode())
