#!/usr/bin/env python3
"""Build a private, compact alternative RomFS image for MKW update 917504.

Adapted from RalphElMurr's PR #1 tools. Rebuild the raw file table with the
existing image builder so the game reads the exact compressed lengths.
"""

import argparse
import re
import struct
import sys
import tempfile
import zlib
from collections import Counter
from pathlib import Path

import zstandard as zstd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [
    str(HERE),
    str(ROOT / "tools/host"),
    str(ROOT / "tools/shaders"),
    str(ROOT / "scripts"),
]
import distance
import o2n_romfs_image as image
import verify_mkw_identity as identity
from textures import bntx, layout, require

TABLE = b"System/Resource/ResourceSizeTable.Product.180.Nin_Ounce_NVN2.rsizetable.zs"
WORLD = (b"Tex/Piece_", b"Tex/Shadow_Game", b"Tex/RBake_Scene_World")
GYML = re.compile(
    rb"System/GymlArchive/(?:actorinfo_)?general_format\.Product_180\.sarc\.zs"
)
MAX_INPUT = 256 << 20


def resource_bytes(size):
    return ((size + 127) & ~127) + 8192


class Resources:
    def __init__(self, data):
        self.data = bytearray(data)
        require(data[:6] == b"RESTBL" and len(data) >= 22, "invalid RESTBL header")
        width, ncrc, nnames = struct.unpack_from("<III", data, 10)
        base = 22 + 8 * ncrc
        require(
            0 < width <= 1024 and base + (width + 4) * nnames <= len(data),
            "invalid RESTBL record spans",
        )
        self.crcs = {}
        self.names = {}
        for at in range(22, base, 8):
            (key,) = struct.unpack_from("<I", data, at)
            require(key not in self.crcs, "ambiguous resource CRC")
            self.crcs[key] = at + 4
        for i in range(nnames):
            at = base + (width + 4) * i
            name = data[at : at + width].split(b"\0")[0]
            require(name and name not in self.names, "ambiguous named resource")
            self.names[name] = at + width

    def offset(self, path):
        key = path.removesuffix(b".zs")
        return self.names.get(key, self.crcs.get(zlib.crc32(key)))

    def lower(self, at, original, new):
        # Unknown overhead on this build? Leave both file and slot alone.
        if at is None or struct.unpack_from("<I", self.data, at)[0] != resource_bytes(
            original
        ):
            return False
        if new > original:
            return False
        struct.pack_into("<I", self.data, at, resource_bytes(new))
        return True


def decompress(buf):
    require(0 < len(buf) <= MAX_INPUT, "compressed resource outside limit")
    size = zstd.frame_content_size(buf)
    require(
        size in (-1, zstd.CONTENTSIZE_UNKNOWN) or size <= MAX_INPUT,
        "declared size outside limit",
    )
    return zstd.ZstdDecompressor().decompress(
        buf, max_output_size=MAX_INPUT, allow_extra_data=False
    )


def compress(data):
    blob = zstd.ZstdCompressor(level=9, write_content_size=True).compress(data)
    require(decompress(blob) == data, "compression round trip")
    return blob


def select(path, opts):
    if opts.menus and path.startswith(b"Layout/") and path.endswith(b".blarc.zs"):
        return "menu", layout
    if opts.distance < 1 and GYML.fullmatch(path):
        return "distance", lambda d: distance.archive(d, opts.distance)
    if not path.startswith(b"Tex/") or not path.endswith(b".bntx.zs"):
        return None
    if opts.world and path.startswith(WORLD):
        return "world", lambda d: bntx(d, opts.world)
    if opts.textures:
        return "texture", lambda d: bntx(d, opts.textures)


def prepare(root, stage, opts):
    _, files = image.inventory(root)
    markers = [
        p for p in files if p.startswith(b"System/Resource/ResourceSizeTable.Product.")
    ]
    require(markers == [TABLE], "expected only the MKW Product.180 resource table")
    require(files[TABLE] <= MAX_INPUT, "resource table outside limit")
    table = Resources(decompress((root / TABLE.decode()).read_bytes()))
    # Collisions with another compressed asset must never lower both budgets.
    usage = Counter(table.offset(path) for path in files if path.endswith(b".zs"))
    replacements = {}
    counts = Counter()
    for path in sorted(files):
        selected = select(path, opts)
        if not selected:
            continue
        kind, transform = selected
        counts[kind + "_examined"] += 1
        at = table.offset(path)
        if at is None or usage[at] != 1 or files[path] > MAX_INPUT:
            counts["unknown_or_ambiguous"] += 1
            continue
        source = root / path.decode()
        raw = source.read_bytes()
        require(len(raw) == files[path], "resource changed while reading")
        try:
            original = decompress(raw)
            new = transform(original)
        except (ValueError, IndexError, struct.error, zstd.ZstdError):
            counts["unsupported_layout"] += 1
            continue
        if not new or len(new) > len(original):
            counts["unchanged"] += 1
            continue
        blob = compress(new)
        if len(blob) >= len(raw) and kind != "distance":
            counts["not_smaller"] += 1
            continue
        if not table.lower(at, len(original), len(new)):
            counts["budget_mismatch"] += 1
            continue
        dest = stage / str(len(replacements))
        dest.write_bytes(blob)
        replacements[path] = dest
        counts[kind + "_changed"] += 1
        counts["compressed_bytes_saved"] += len(raw) - len(blob)
        counts["decoded_bytes_saved"] += len(original) - len(new)
    if replacements:
        dest = stage / "table.zs"
        dest.write_bytes(compress(bytes(table.data)))
        counts["compressed_bytes_saved"] += files[TABLE] - dest.stat().st_size
        replacements[TABLE] = dest
    return replacements, dict(counts)


def run(exefs, output, opts):
    import json

    identity.verify_profile_identity(HERE.parent, exefs)
    root = (exefs.parent / "romfs").resolve()
    output = output.resolve()
    require(
        not output.exists()
        and not any(
            a == output or a in output.parents for a in (root, exefs.resolve())
        ),
        "new output outside RomFS and ExeFS required",
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".romfs-build-") as tmp:
        stage = Path(tmp)
        replacements, counts = prepare(root, stage, opts)
        print(json.dumps(counts, sort_keys=True, indent=2))
        require(replacements, "no verified reductions, no image written")
        if opts.distance < 1:
            require(
                counts.get("distance_changed", 0) > 0,
                "no eligible Product_180 Gyml archives",
            )
        if opts.plan:
            return
        packed = stage / "image"
        image.build(root, packed, identity.VERSION, replacements=replacements)
        image.verify(packed)
        packed.rename(output)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("exefs", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument(
        "--plan",
        action="store_true",
        help="measure reductions without writing an image",
    )
    cli.add_argument(
        "--menus", action="store_true", help="halve eligible embedded single-mip images"
    )
    cli.add_argument(
        "--textures",
        type=int,
        choices=[128, 256, 512],
        help="maximum edge for mip cuts",
    )
    cli.add_argument(
        "--world", type=int, choices=[64, 128, 256], help="override the world tile cap"
    )
    cli.add_argument(
        "--distance",
        type=float,
        default=1.0,
        help="experimental geometry load multiplier 0.5 to 1",
    )
    opts = cli.parse_args()
    if not 0.5 <= opts.distance <= 1 or not (
        opts.menus or opts.textures or opts.world or opts.distance < 1
    ):
        cli.error("choose a reduction and keep --distance in [0.5, 1]")
    try:
        run(opts.exefs.resolve(), opts.output, opts)
    except (ValueError, struct.error, zstd.ZstdError, OSError) as exc:
        cli.error(str(exc))
