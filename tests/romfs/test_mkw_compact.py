"""Synthetic texture, archive and private image generation tests. No original assets."""

import random
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "games/mario-kart-world/tools"), str(ROOT / "tools/shaders")]
import distance
import menu_codec as codec
import optimize as opt
import switch_image as install
import textures


def make_texture(levels=(8192, 2048), fmt=0x1D01, dim=256, arr=1):
    data = bytearray(512)
    data[:4] = b"BNTX"
    data[32:36] = b"Ounc"
    struct.pack_into("<IQQ", data, 36, 1, 64, 496)
    struct.pack_into("<Q", data, 64, 80)
    data[80:84] = b"BRTI"
    struct.pack_into(
        "<BBHHH9I", data, 96, 0, 2, 0, 0, len(levels), 1, fmt, 0, dim, dim, 1, arr, 0, 0
    )
    struct.pack_into("<II", data, 80 + 80, sum(levels), 512)
    struct.pack_into("<Q", data, 80 + 112, 256)
    struct.pack_into("<4sIQ", data, 496, b"BRTD", 0, sum(levels) + 16)
    for i, n in enumerate(levels):
        struct.pack_into("<Q", data, 256 + 8 * i, len(data))
        data.extend(random.Random(42 + i).randbytes(n))
    pos = len(data)
    data.extend(struct.pack("<4sIIIQIIII", b"_RLT", pos, 1, 0, 0, 496, pos - 496, 0, 0))
    struct.pack_into("<II", data, 24, pos, len(data))
    return bytes(data)


def archive(payload):
    b = bytearray(256)
    struct.pack_into("<4sHHII", b, 0, b"SARC", 20, 0xFEFF, 0, 256)
    struct.pack_into("<4sHHI", b, 20, b"SFAT", 12, 2, 101)
    struct.pack_into("<4sHH", b, 64, b"SFNT", 8, 0)
    b[72:88] = b"abc.bntx\0\0\0\0key\0"
    b.extend(payload)
    b.extend(bytes(-len(b) % 64))
    second = len(b) - 256
    b.extend(b"unchanged")
    struct.pack_into("<4I", b, 32, 1, 0x1000000, 0, len(payload))
    struct.pack_into("<4I", b, 48, 2, 0x1000003, second, second + 9)
    struct.pack_into("<I", b, 8, len(b))
    return bytes(b)


def resources(path, raw):
    crc = zlib.crc32(path[:-3])
    return struct.pack(
        "<6s6I", b"RESTBL", 1, 32, 1, 0, crc, opt.resource_bytes(len(raw))
    )


class Compact(unittest.TestCase):
    def test_mip_tail_and_relocations(self):
        source = make_texture()
        result = textures.bntx(source, 128)
        block, rlt, section, items = textures.parse(result)
        self.assertEqual(
            (items[0]["w"], items[0]["h"], items[0]["mo"]), (128, 128, (512,))
        )
        self.assertEqual(result[512:rlt], source[512 + 8192 : -40])
        self.assertEqual(
            struct.unpack_from("<I", result, rlt + section + 12)[0], rlt - block
        )
        self.assertIsNone(textures.bntx(source, 256))
        self.assertIsNone(textures.bntx(make_texture(arr=2), 128))
        self.assertIsNone(textures.bntx(make_texture((8192,)), 64))

    def test_reject_bad_pointers_and_malformed_sizes(self):
        for off, value in [(256, 0), (264, 510), (264, 100000), (80 + 0x70, 80)]:
            b = bytearray(make_texture())
            struct.pack_into("<Q", b, off, value)
            with self.assertRaises(ValueError):
                textures.bntx(b, 128)
        with self.assertRaises(ValueError):
            textures.bntx(make_texture()[:-4], 128)
        with self.assertRaises(ValueError):
            textures.layout(archive(b"abc")[:-1])

    def test_menu_archive_and_channels(self):
        for fmt, bpb in ((0x1D01, 8), (0x1E01, 16), (0x2D06, 16)):
            src = bytearray(make_texture((64 * 64 * bpb,), fmt))
            if fmt == 0x2D06:
                # ASTC void extent with opaque white RGBA.
                raw = bytes.fromhex("fcfdffffffffffffffffffffffffffff")
            else:
                raw = bytes([100, 100]) + bytes(6)
                if bpb == 16:
                    raw += bytes([73, 73]) + bytes(6)
            src[512:-40] = codec.swz(raw * (64 * 64), 256, 256, 4, 4, bpb, 0)
            result = textures.layout(archive(bytes(src)))
            members = list(textures.sarc_members(result))
            self.assertEqual(members[1], ("key", b"unchanged"))
            img = members[0][1]
            t = textures.parse(img)[3][0]
            self.assertEqual(t["w"], 128)
            self.assertEqual(t["fmt"], 0x1C06 if fmt == 0x2D06 else fmt)
            color = codec.decode(t, img[512:-40]).getpixel((0, 0))
            self.assertEqual(color[0], 255 if fmt == 0x2D06 else 100)
            if fmt == 0x1E01:
                self.assertEqual(color[1], 73)
            self.assertEqual(struct.unpack_from("<I", result, 56)[0] % 64, 0)

    def test_swizzle_round_trip(self):
        for w, h in [(257, 17), (63, 95), (32, 128)]:
            for bpb in [8, 16]:
                data = random.Random(3).randbytes(((w + 3) // 4) * ((h + 3) // 4) * bpb)
                for exp in (0, 2, 4):
                    packed = codec.swz(data, w, h, 4, 4, bpb, exp)
                    self.assertEqual(codec.deswz(packed, w, h, 4, 4, bpb, exp), data)
        with self.assertRaises(ValueError):
            codec.deswz(bytes(8), 64, 64, 4, 4, 8, 0)

    def test_distance_is_opt_in(self):
        names = b"LoadDist\0Ratio\0"
        raw = struct.pack("<2sH3I", b"YB", 7, 16, 0, 48)
        raw += struct.pack("<4I", 0x2C2, 16, 25, 31) + names + b"\0"
        raw += struct.pack("<IIfIf", 0x2C1, 0xD2000000, 3000.0, 0xD2000001, 20.0)
        self.assertIsNone(distance.scale(raw, 1))
        self.assertIsNone(
            opt.select(
                b"System/GymlArchive/general_format.Product_100.sarc.zs",
                SimpleNamespace(distance=0.5, menus=False),
            )
        )
        output = distance.archive(archive(raw), 0.5)
        after = next(iter(textures.sarc_members(output)))[1]
        self.assertEqual(after, raw[:56] + struct.pack("<f", 1500.0) + raw[60:])

    def test_resource_slot_must_match_original(self):
        key = b"Tex/x.bntx.zs"
        data = resources(key, b"hi")
        t = opt.Resources(data)
        self.assertFalse(t.lower(t.offset(key), 8000, 2))
        self.assertEqual(t.data, data)
        named = struct.pack(
            "<6s4I16sI", b"RESTBL", 1, 16, 0, 1, key[:-3], opt.resource_bytes(8000)
        )
        t = opt.Resources(named)
        self.assertTrue(t.lower(t.offset(key), 8000, 2))
        self.assertEqual(t.data[-4:], struct.pack("<I", opt.resource_bytes(2)))
        with self.assertRaises(ValueError):
            opt.Resources(named[:-1])

    def test_packed_image_contains_matching_table_and_shorter_extent(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "romfs"
            stage = base / "stage"
            stage.mkdir()
            key = b"Tex/Piece_example.bntx.zs"
            raw = make_texture()
            inputs = {
                key: opt.compress(raw),
                opt.TABLE: opt.compress(resources(key, raw)),
                b"other": b"preserve",
            }
            for name, payload in inputs.items():
                src = root / name.decode()
                src.parent.mkdir(parents=True, exist_ok=True)
                src.write_bytes(payload)
            opts = SimpleNamespace(textures=256, menus=False, world=64, distance=1)
            repl, counts = opt.prepare(root, stage, opts)
            self.assertEqual(counts["world_changed"], 1)
            self.assertEqual(counts["decoded_bytes_saved"], 8192)
            out = base / "image"
            opt.image.build(root, out, 917504, replacements=repl)
            opt.image.verify(out)
            packed = (out / "0").read_bytes()
            hdr = struct.unpack_from("<10Q", packed)
            pos = hdr[7]
            actual = {}
            while pos < hdr[7] + hdr[8]:
                _, _, off, size, _, n = struct.unpack_from("<IIQQII", packed, pos)
                actual[packed[pos + 32 : pos + 32 + n]] = packed[
                    hdr[9] + off : hdr[9] + off + size
                ]
                pos += 32 + ((n + 3) & ~3)
            self.assertEqual(actual[b"other"], b"preserve")
            self.assertEqual(
                opt.decompress(actual[key.split(b"/")[-1]]), textures.bntx(raw, 64)
            )
            table = opt.decompress(actual[opt.TABLE.split(b"/")[-1]])
            self.assertEqual(
                struct.unpack_from("<I", table, 26)[0],
                opt.resource_bytes(len(raw) - 8192),
            )
            for path, original in inputs.items():
                self.assertEqual((root / path.decode()).read_bytes(), original)
            (root / opt.TABLE.decode()).rename(
                root / opt.TABLE.decode().replace("180", "100")
            )
            with self.assertRaises(ValueError):
                opt.prepare(root, stage, opts)


class ImageSwap(unittest.TestCase):
    def test_checked_activation_rollback_and_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            update = base / "sd" / install.UPDATE
            active = update / "romfs/.o2n-packed"
            backup = update / "romfs-original"
            source = base / "src"
            source.mkdir()
            other = base / "smaller"
            for dst, payload in [(active, b"before"), (other, b"new")]:
                (source / "data").write_bytes(payload)
                opt.image.build(source, dst, 917504)
            old, new = [(p / "0").read_bytes() for p in (active, other)]
            (other / "0").write_bytes(new[:-1])
            with self.assertRaises(ValueError):
                install.switch(base / "sd", other)
            self.assertEqual((active / "0").read_bytes(), old)
            (other / "0").write_bytes(new)
            original = install.move

            def fail_second_rename(src, dst):
                if src.name == "image":
                    raise OSError("simulated rename error")
                original(src, dst)

            with (
                mock.patch.object(install, "move", fail_second_rename),
                self.assertRaises(OSError),
            ):
                install.switch(base / "sd", other)
            self.assertEqual((active / "0").read_bytes(), old)
            self.assertFalse(backup.exists())
            install.switch(base / "sd", other)
            self.assertEqual((active / "0").read_bytes(), new)
            self.assertEqual((backup / "0").read_bytes(), old)
            with self.assertRaises(ValueError):
                install.switch(base / "sd", other)
            install.switch(base / "sd")
            self.assertEqual((active / "0").read_bytes(), old)
            self.assertEqual((update / "romfs-compact/0").read_bytes(), new)
            active.rename(backup)
            install.switch(base / "sd")
            self.assertEqual((active / "0").read_bytes(), old)


if __name__ == "__main__":
    unittest.main()
