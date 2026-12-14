"""Offline Ounc BNTX mip cuts and half-size layout archives.

Adapted from RalphElMurr's PR #1 (s2bntx, cutmulti, shrink256, shrink64,
shrinklay and recode), MIT. Work on a byte copy and reject unsupported
structures before passing anything to the compressor.
"""

import itertools
import struct

from o2n_agl import sarc_members


def require(ok, message):
    if not ok:
        raise ValueError(message)


def parse(data):
    require(
        len(data) >= 0x38 and data[:4] == b"BNTX" and data[0x20:0x24] == b"Ounc",
        "BNTX header",
    )
    rlt, size = struct.unpack_from("<II", data, 0x18)
    count, table, block = struct.unpack_from("<IQQ", data, 0x24)
    require(
        size == len(data)
        and 0 < count <= 16384
        and 0x38 <= table
        and table + 8 * count <= block,
        "BNTX size or count",
    )
    require(
        block + 16 < rlt <= size - 16
        and data[block : block + 4] == b"BRTD"
        and block + struct.unpack_from("<Q", data, block + 8)[0] == rlt,
        "BRTD span",
    )
    require(
        data[rlt : rlt + 4] == b"_RLT"
        and struct.unpack_from("<I", data, rlt + 4)[0] == rlt,
        "relocation offset",
    )
    sections = struct.unpack_from("<I", data, rlt + 8)[0]
    require(0 < sections <= (size - rlt - 16) // 24, "relocation section count")
    sec = [
        16 + i * 24
        for i in range(sections)
        if struct.unpack_from("<I", data, rlt + 24 + i * 24)[0] == block
    ]
    require(len(sec) == 1, "missing or ambiguous data section")
    tex = []
    spans = [(table, table + 8 * count)]
    for i in range(count):
        (bo,) = struct.unpack_from("<Q", data, table + 8 * i)
        require(
            0x38 <= bo <= block - 0x78 and data[bo : bo + 4] == b"BRTI",
            "texture offset",
        )
        t = {"off": bo}
        fields = [
            "flags",
            "dim",
            "tile",
            "swz",
            "mips",
            "samples",
            "fmt",
            "access",
            "w",
            "h",
            "depth",
            "arr",
            "layout",
            "extra",
        ]
        t.update(zip(fields, struct.unpack_from("<BBHHH9I", data, bo + 0x10)))
        t["imgsize"], t["align"] = struct.unpack_from("<II", data, bo + 0x50)
        (mp,) = struct.unpack_from("<Q", data, bo + 0x70)
        t["mipptr"] = mp
        m = t["mips"]
        require(
            0 < m <= 32
            and 0x38 <= mp <= block - 8 * m
            and t["imgsize"]
            and 0 < t["w"] <= 16384
            and 0 < t["h"] <= 16384,
            "invalid mip table",
        )
        spans.extend([(bo, bo + 0x78), (mp, mp + 8 * m)])
        mo = struct.unpack_from(f"<{m}Q", data, mp)
        require(
            block + 16 <= mo[0]
            and mo[0] + t["imgsize"] <= rlt
            and mo[-1] < mo[0] + t["imgsize"]
            and all(a < b for a, b in itertools.pairwise(mo)),
            "mip span",
        )
        t["mo"] = mo
        alignment = max(t["align"], 1)
        require(
            alignment <= 65536
            and not alignment & (alignment - 1)
            and not mo[0] % alignment,
            "image alignment",
        )
        tex.append(t)
    spans.sort()
    require(
        all(a[1] <= b[0] for a, b in itertools.pairwise(spans)),
        "overlapping BNTX metadata",
    )
    tex.sort(key=lambda t: t["mo"][0])
    require(
        tex[0]["mo"][0] == block + 16
        and all(
            a["mo"][0] + a["imgsize"] <= b["mo"][0] for a, b in itertools.pairwise(tex)
        ),
        "overlapping images or leading gap",
    )
    return block, rlt, sec[0], tex


def bntx(data, limit=None, *, menu=False):
    block, rlt, section, textures = parse(data)
    # Mip-tail offsets in array/cube storage describe the first layer only.
    # Moving any of those requires new per-layer layouts.
    if any(
        t["arr"] != 1 or t["dim"] != 2 or t["depth"] != 1 or t["samples"] != 1
        for t in textures
    ):
        return None
    hdr = bytearray(data[: block + 16])
    out = bytearray()
    changed = 0
    old_end = block + 16
    for t in textures:
        mo, bo = t["mo"], t["off"]
        if any(data[old_end : mo[0]]):
            return None
        old_end = mo[0] + t["imgsize"]
        image = data[mo[0] : old_end]
        first = 0
        if menu:
            from menu_codec import recode_tex

            result = recode_tex(t, image)
            if result and len(result[4]) < len(image):
                fmt, w, h, layout, image = result
                struct.pack_into("<I", hdr, bo + 0x1C, fmt)
                struct.pack_into("<II", hdr, bo + 0x24, w, h)
                struct.pack_into("<I", hdr, bo + 0x34, layout)
                changed += 1
        elif limit and not t["tile"]:
            while first + 1 < len(mo) and max(t["w"], t["h"]) >> first > limit:
                first += 1
            if first:
                image = data[mo[first] : old_end]
                struct.pack_into("<H", hdr, bo + 0x16, len(mo) - first)
                struct.pack_into(
                    "<II",
                    hdr,
                    bo + 0x24,
                    max(1, t["w"] >> first),
                    max(1, t["h"] >> first),
                )
                changed += 1
        out.extend(bytes(-(len(hdr) + len(out)) % max(t["align"], 1)))
        base = len(hdr) + len(out)
        struct.pack_into("<I", hdr, bo + 0x50, len(image))
        # Retain pointer-array length for the original relocation entries.
        for j in range(len(mo)):
            ptr = base + mo[min(first + j, len(mo) - 1)] - mo[first]
            struct.pack_into("<Q", hdr, t["mipptr"] + 8 * j, ptr)
        out.extend(image)
    if not changed:
        return None
    out.extend(data[old_end:rlt])
    new = len(hdr) + len(out)
    if new >= rlt or (rlt - new) % 8:
        return None
    rel = bytearray(data[rlt:])
    (old,) = struct.unpack_from("<I", rel, section + 12)
    require(old >= rlt - new, "relocation size underflow")
    struct.pack_into("<I", rel, section + 12, old - (rlt - new))
    struct.pack_into("<I", rel, 4, new)
    struct.pack_into("<Q", hdr, block + 8, new - block)
    struct.pack_into("<II", hdr, 0x18, new, new + len(rel))
    result = bytes(hdr + out + rel)
    parse(result)
    return result


def layout(data):
    require(
        data[:4] == b"SARC" and data[6:8] == b"\xff\xfe", "unsupported layout archive"
    )
    members = list(sarc_members(data))
    header, _, size, base = struct.unpack_from("<HHII", data, 4)
    require(size == len(data), "trailing SARC bytes")
    table = header + struct.unpack_from("<H", data, header + 4)[0]
    out = bytearray(data[:base])
    expected = members.copy()
    cursor = base
    changed = 0
    for index in sorted(
        range(len(members)),
        key=lambda i: struct.unpack_from("<I", data, table + i * 16 + 8)[0],
    ):
        name, original = members[index]
        at = table + index * 16 + 8
        start, end = struct.unpack_from("<II", data, at)
        start += base
        require(
            start >= cursor and not any(data[cursor:start]),
            "overlap or nonzero SARC padding",
        )
        cursor = base + end
        payload = original
        if name.endswith(".bntx") and original[:4] == b"BNTX":
            candidate = bntx(original, menu=True)
            if candidate:
                payload = candidate
                expected[index] = (name, payload)
                changed += 1
        align = min(0x2000, start & -start)
        out.extend(bytes(-len(out) % align))
        rel = len(out) - base
        struct.pack_into("<II", out, at, rel, rel + len(payload))
        out.extend(payload)
    if not changed:
        return None
    out.extend(data[cursor:])
    struct.pack_into("<I", out, 8, len(out))
    result = bytes(out)
    require(list(sarc_members(result)) == expected, "SARC round trip")
    return result
