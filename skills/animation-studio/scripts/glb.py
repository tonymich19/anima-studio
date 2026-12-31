"""Read GLB files."""
import json
import struct
from pathlib import Path


def read_json(path):
    """The JSON part of a GLB. ValueError when the file is not a whole GLB."""
    path = Path(path)
    with path.open("rb") as f:
        head = f.read(20)
        if len(head) < 20:
            raise ValueError(f"{path.name} is not a GLB")
        magic, version, total, size, kind = struct.unpack("<4sIII4s", head)
        if magic != b"glTF" or version != 2 or kind != b"JSON":
            raise ValueError(f"{path.name} is not a GLB")
        if total != path.stat().st_size or size > total - 20:
            raise ValueError(f"{path.name} is incomplete")
        return json.loads(f.read(size))
