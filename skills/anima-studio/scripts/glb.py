"""Read and write GLB files."""
import json
import os
import struct
from pathlib import Path

NUMBER = {5120: "<i1", 5121: "<u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT2": 4, "MAT3": 9, "MAT4": 16}
CLOSED = {"KHR_draco_mesh_compression": "Draco", "EXT_meshopt_compression": "Meshopt", "KHR_meshopt_compression": "Meshopt", "KHR_texture_basisu": "Basis textures"}


def _head(f, path):
    head = f.read(20)
    if len(head) < 20:
        raise ValueError(f"{path.name} is not a GLB")
    magic, version, total, size, kind = struct.unpack("<4sIII4s", head)
    if magic != b"glTF" or version != 2 or kind != b"JSON":
        raise ValueError(f"{path.name} is not a GLB")
    if total != path.stat().st_size or size > total - 20:
        raise ValueError(f"{path.name} is incomplete")
    g = json.loads(f.read(size))
    if not isinstance(g, dict):
        raise ValueError(f"{path.name} is not a GLB")
    return g


def read_json(path):
    """The JSON part of a GLB. ValueError when the file is not a whole GLB."""
    path = Path(path)
    with path.open("rb") as f:
        return _head(f, path)


def load(path):
    """(JSON, binary part)"""
    path = Path(path)
    with path.open("rb") as f:
        g = _head(f, path)
        rest = f.read()
    for name in g.get("extensionsRequired", []):
        if name in CLOSED:
            raise ValueError(f"{path.name} is compressed with {CLOSED[name]}. Export it again without compression.")
    if len(g.get("buffers", [])) > 1 or any("uri" in b for b in g.get("buffers", [])):
        raise ValueError(f"{path.name} keeps part of its data in other files. Export it as one GLB.")
    return g, rest[8:8 + struct.unpack_from("<I", rest)[0]] if len(rest) >= 8 else b""


def read(g, data, i):
    """One accessor as an array (count, width). Normalized integers become fractions."""
    import numpy as np
    a = g["accessors"][i]
    t, n = np.dtype(NUMBER[a["componentType"]]), WIDTH[a["type"]]
    if "sparse" in a:
        raise ValueError("This GLB uses sparse data, which the studio does not read. Export it again without it.")
    if "bufferView" not in a:
        return np.zeros((a["count"], n), t)
    v = g["bufferViews"][a["bufferView"]]
    start, step = v.get("byteOffset", 0) + a.get("byteOffset", 0), v.get("byteStride", t.itemsize * n)
    x = np.ndarray((a["count"], n), t, data, start, (step, t.itemsize))
    return np.maximum(x / np.iinfo(t).max, -1) if a.get("normalized") else x


class Writer:
    """The binary part of a new file, or of a copy that will receive more."""

    def __init__(self, g=None, data=b""):
        g = g or {}
        self.data, self.views, self.accessors = bytearray(data), list(g.get("bufferViews", [])), list(g.get("accessors", []))

    def view(self, raw):
        self.data += b"\0" * (-len(self.data) % 4)
        self.views.append({"buffer": 0, "byteOffset": len(self.data), "byteLength": len(raw)})
        self.data += raw
        return len(self.views) - 1

    def add(self, x, normalized=False, bounds=False):
        import numpy as np
        x = np.ascontiguousarray(x if x.ndim > 1 else x[:, None])
        kind = {np.dtype(v): k for k, v in NUMBER.items()}[x.dtype]
        a = {"bufferView": self.view(x.tobytes()), "componentType": kind, "count": len(x), "type": {1: "SCALAR", 2: "VEC2", 3: "VEC3", 4: "VEC4", 16: "MAT4"}[x.shape[1]]}
        if normalized:
            a["normalized"] = True
        if bounds:
            a["min"], a["max"] = x.min(0).tolist(), x.max(0).tolist()
        self.accessors.append(a)
        return len(self.accessors) - 1

    def save(self, g, path):
        """Writes beside the final place and moves at the end: nobody ever sees half a file."""
        path = Path(path)
        self.data += b"\0" * (-len(self.data) % 4)
        g = {**g, "accessors": self.accessors, "bufferViews": self.views, "buffers": [{"byteLength": len(self.data)}]}
        text = json.dumps(g, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        text += b" " * (-len(text) % 4)
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(path.name + ".part")
        part.write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(self.data)) + struct.pack("<I4s", len(text), b"JSON") + text
                         + struct.pack("<I4s", len(self.data), b"BIN\0") + bytes(self.data))
        os.replace(part, path)
        return path
