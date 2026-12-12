"""Read and write the safetensors file format with numpy only (no pickle, no code).

Layout: 8-byte little-endian header length, a JSON header naming each tensor's
dtype, shape and byte range, then the raw little-endian data. Files written here
open with the ``safetensors`` library too.
"""

from __future__ import annotations

import json
import struct
from pathlib import Path
from typing import Dict

import numpy as np

_DTYPES = {"F32": np.float32, "F16": np.float16, "I64": np.int64}
_NAMES = {np.dtype(v).str: k for k, v in _DTYPES.items()}
MAX_HEADER = 4 * 1024 * 1024


class TensorFileError(ValueError):
    pass


def save(
    tensors: Dict[str, np.ndarray], path: Path, metadata: Dict[str, str] = None
) -> None:
    header: dict = {}
    if metadata:
        header["__metadata__"] = {str(k): str(v) for k, v in metadata.items()}
    blobs, offset = [], 0
    for name in sorted(tensors):
        a = np.array(tensors[name], order="C", copy=True)  # keeps 0-d shapes
        a = a.astype(a.dtype.newbyteorder("<"), copy=False)
        code = _NAMES.get(a.dtype.str)
        if code is None:
            raise TensorFileError(f"unsupported dtype {a.dtype} for {name}")
        raw = a.tobytes()
        header[name] = {
            "dtype": code,
            "shape": list(a.shape),
            "data_offsets": [offset, offset + len(raw)],
        }
        blobs.append(raw)
        offset += len(raw)
    h = json.dumps(header, separators=(",", ":")).encode("utf-8")
    h += b" " * (-len(h) % 8)
    with open(path, "wb") as f:
        f.write(struct.pack("<Q", len(h)))
        f.write(h)
        for b in blobs:
            f.write(b)


def load(path: Path, max_bytes: int) -> Dict[str, np.ndarray]:
    data = Path(path).read_bytes()
    if len(data) > max_bytes:
        raise TensorFileError("tensor file is larger than allowed")
    if len(data) < 8:
        raise TensorFileError("tensor file is truncated")
    (n,) = struct.unpack("<Q", data[:8])
    if n > MAX_HEADER or 8 + n > len(data):
        raise TensorFileError("bad tensor file header")
    try:
        header = json.loads(data[8 : 8 + n].decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as e:
        raise TensorFileError("bad tensor file header") from e
    body = memoryview(data)[8 + n :]
    out: Dict[str, np.ndarray] = {}
    for name, spec in header.items():
        if name == "__metadata__":
            continue
        try:
            dt = _DTYPES[spec["dtype"]]
            shape = [int(s) for s in spec["shape"]]
            a, b = (int(x) for x in spec["data_offsets"])
        except (KeyError, TypeError, ValueError) as e:
            raise TensorFileError(f"bad entry for {name}") from e
        count = int(np.prod(shape)) if shape else 1
        if not (0 <= a <= b <= len(body)) or b - a != count * np.dtype(dt).itemsize:
            raise TensorFileError(f"bad byte range for {name}")
        out[name] = (
            np.frombuffer(body[a:b], dtype=np.dtype(dt).newbyteorder("<"))
            .reshape(tuple(shape))
            .copy()
        )
    return out
