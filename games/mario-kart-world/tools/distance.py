"""Optional host-side LOD experiment adapted from PR #1's byml.py/ldpatch.py.

Walk only v7 little-endian BYML containers in the requested geometry archives.
Keep every array, object and Ratio. Only patch existing finite distance floats.
"""

import itertools
import math
import struct

from o2n_agl import sarc_members
from textures import require


def scale(byml, rate):
    require(
        0.5 <= rate <= 1.0 and byml[:4] == b"YB\x07\x00",
        "unsupported BYML version or scale",
    )
    keys, _, root = struct.unpack_from("<III", byml, 4)
    if not root or not keys:
        return None

    def word(at):
        return struct.unpack_from("<I", byml, at)[0]

    def node_size(at):
        return word(at) >> 8

    count = node_size(keys)
    require(
        byml[keys] == 0xC2 and keys + 8 + 4 * count <= len(byml),
        "invalid BYML key table",
    )
    offsets = [keys + word(keys + 4 + 4 * i) for i in range(count + 1)]
    require(
        offsets[0] >= keys + 8 + 4 * count and offsets[-1] <= len(byml),
        "invalid BYML names",
    )
    wanted = set()
    for i, (a, b) in enumerate(itertools.pairwise(offsets)):
        require(a < b and byml[b - 1] == 0, "invalid BYML key")
        if byml[a:b] in (b"LoadDist\0", b"FarModelLoadDist\0"):
            wanted.add(i)
    if not wanted:
        return None
    todo = [(root, byml[root])]
    seen = set()
    out = bytearray(byml)
    changed = 0
    while todo:
        pos, kind = todo.pop()
        require(
            pos >= 16 and byml[pos] == kind and kind in (0xC0, 0xC1),
            "invalid BYML container",
        )
        if pos in seen:
            continue
        seen.add(pos)
        n = node_size(pos)
        base = pos + 4
        if kind == 0xC0:
            base += (n + 3) & ~3
        require(
            base + n * (8 if kind == 0xC1 else 4) <= len(byml), "truncated BYML node"
        )
        for i in range(n):
            if kind == 0xC1:
                tag = word(base + 8 * i)
                typ, key, at = tag >> 24, tag & 0xFFFFFF, base + 8 * i + 4
                require(key < count, "BYML key outside table")
            else:
                typ, key, at = byml[pos + 4 + i], None, base + 4 * i
            if typ in (0xC0, 0xC1):
                todo.append((word(at), typ))
            elif typ == 0xD2 and key in wanted:
                (value,) = struct.unpack_from("<f", byml, at)
                if math.isfinite(value) and value >= 1000 and rate < 1:
                    struct.pack_into("<f", out, at, value * rate)
                    changed += 1
    return bytes(out) if changed else None


def archive(data, rate):
    require(data[6:8] == b"\xff\xfe", "unsupported Gyml byte order")
    members = list(sarc_members(data))
    head, _, size, base = struct.unpack_from("<HHII", data, 4)
    table = head + struct.unpack_from("<H", data, head + 4)[0]
    out = bytearray(data)
    changed = 0
    for i, (name, member) in enumerate(members):
        if member[:4] != b"YB\x07\x00":
            continue
        updated = scale(member, rate)
        if updated:
            at = base + struct.unpack_from("<I", data, table + 16 * i + 8)[0]
            out[at : at + len(member)] = updated
            members[i] = (name, updated)
            changed += 1
    if changed:
        require(
            len(data) == size and list(sarc_members(bytes(out))) == members,
            "Gyml SARC round trip",
        )
        return bytes(out)
    return None
