"""Synthetic NVN2 inputs exercised through the mapped and split archive readers."""

import struct
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest import mock

from test_agl import control, fixture, o, sarc


def pair(stage):
    code = struct.pack("<I", (1 if stage == "vs" else 5) << 10) + bytes(252)
    ctl = control()
    struct.pack_into("<I", ctl, 0x30, len(ctl))
    return bytes(ctl), code


def primitive():
    vc, vs = pair("vs")
    pc, ps = pair("ps")
    a = 16 + len(vc)
    b = a + len(pc)
    return struct.pack("<4I", 16, a, b, b + len(vs)) + vc + pc + vs + ps


def glslc():
    ctl, code = pair("vs")
    header = bytearray(0x140)
    header[:4] = o.GLSLC_MAGIC
    struct.pack_into("<I", header, 0x30, o.NVN2_VERSION)
    struct.pack_into("<III", header, 0x5C, len(header + ctl + code), 0, 1)
    struct.pack_into("<III", header, 0xA8, len(ctl + code), len(header), 0)
    struct.pack_into("<4I", header, 0xD8, 0, len(ctl), len(code), len(ctl))
    return header + ctl + code


def kpka():
    payload = bytearray()
    entries = bytearray()
    for i, stage in enumerate(("vs", "ps")):
        raw = o.SDF_MAGIC + b"".join(pair(stage))
        stored = zlib.compress(raw)[2:-4] if i else raw
        entries += struct.pack(
            "<IIQQQQQ", 0, 0, 112 + len(payload), len(stored), len(raw), i, 0
        )
        payload += stored
    return (
        bytearray(struct.pack("<4sBBHII", b"KPKA", 4, 0, 0, 2, 0)) + entries + payload
    )


def unreal(version):
    def string(data):
        return struct.pack("<i", len(data) + 1) + data + b"\0"

    entries = bytearray()
    payload = bytearray()
    for i, stage in enumerate(("vs", "ps")):
        ctl, code = pair(stage)
        raw = (
            b"LSLGS"
            + struct.pack("<I", len(code))
            + code
            + struct.pack("<I", len(ctl))
            + ctl
        )
        # One uncompressed and one LZ4 literals-only block.
        extra = len(raw) - 15
        stored = (
            b"\xf0" + b"\xff" * (extra // 255) + bytes([extra % 255]) + raw
            if i
            else raw
        )
        entries += o.UE_SHADER_ENTRY.pack(len(payload), len(stored), len(raw), 0)
        payload += stored
    archive = struct.pack("<5I", 2, 0, 0, 0, 2) + entries + bytes(8) + payload
    data = bytes(0x35) + archive
    directory = (
        struct.pack("<I", 1)
        + string(b"/")
        + struct.pack("<I", 1)
        + string(b"test.ushaderbytecode")
        + bytes(4)
    )
    # Bits 31 and 30 set, 29 clear. Include the optional block size field.
    encoded = struct.pack("<IIII", 0xC000003F, 0, 0, len(archive))
    index = string(b"/") + struct.pack("<IQII", 1, 0, 0, 1)
    index += (
        struct.pack("<QQ20sI", len(data), len(directory), b"", len(encoded)) + encoded
    )
    footer = (
        b"\0"
        + o.UE_PAK_MAGIC
        + struct.pack("<IQQ20s", version, len(data + directory), len(index), b"")
    )
    return data + directory + index + footer


class Containers(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "parts").mkdir()
        self.path = self.root / "test.bin"

    def scan(self, data):
        self.path.write_bytes(data)
        return o.scan_file((0, str(self.path), "test", None, str(self.root)))[2:]

    def test_glslc_mmap_and_false_footer(self):
        for suffix in (b"", o.UE_PAK_MAGIC + bytes(48)):
            index, skipped, _, _ = self.scan(glslc() + suffix)
            self.assertEqual(set(index), {o.shader_key(*pair("vs"))})
            self.assertEqual(bool(skipped), bool(suffix))

    def test_sead_loose_and_nested(self):
        vs, ps = [o.shader_key(*pair(st)) for st in ("vs", "ps")]
        for d in (primitive(), sarc(sarc(primitive()))):
            index, skipped, programs, census = self.scan(d)
            self.assertEqual(set(index), {vs, ps})
            self.assertFalse(skipped)
            self.assertEqual(programs, {(vs, "-", "-", "-", ps)})
            self.assertEqual(len(census), 2)

    def test_no_partial_or_overlapping_sead_programs(self):
        for off, value in (
            (0, 0),
            (4, 16),
            (8, 0),
            (12, 0xFFFFFFFF),
            (16 + 0x30, 0xFFFFFFFF),
            (16 + 0x44, 0x110),
        ):
            d = bytearray(primitive())
            struct.pack_into("<I", d, off, value)
            self.assertFalse(self.scan(d)[0])
        self.assertFalse(self.scan(primitive()[:-1])[0])

    def test_archive_workers_preserve_census_and_stage(self):
        for d, split, limit in (
            (kpka(), o.kpka_jobs, "KPKA_SPLIT_MIN_BYTES"),
            (unreal(10), o.ue_pak_jobs, "UE_PAK_SPLIT_MIN_BYTES"),
            (unreal(11), o.ue_pak_jobs, "UE_PAK_SPLIT_MIN_BYTES"),
        ):
            index, skipped, _, census = self.scan(d)
            self.assertEqual(
                set(index), {o.shader_key(*pair(st)) for st in ("vs", "ps")}
            )
            self.assertFalse(skipped)
            with mock.patch.object(o, limit, 1):
                jobs = split(str(self.path), "test", parts=8)
            self.assertEqual(len(jobs), 2)
            merged = {}
            for i, (path, label, extra, _) in enumerate(jobs, 1):
                _, _, keys, skips, _, rows = o.scan_file(
                    (i, path, label, extra, str(self.root))
                )
                self.assertFalse(skips)
                self.assertEqual(len(keys), 1)
                merged.update(rows)
            self.assertEqual(census, merged)

    def test_unreadable_tables_and_bad_entries(self):
        for d in (b"KPKA", unreal(9), kpka()[:64]):
            index, skipped, _, _ = self.scan(d)
            self.assertFalse(index)
            self.assertTrue(any("read as plain data" in s for s in skipped))
        bad = kpka()
        struct.pack_into("<Q", bad, 24, len(bad) + 1)
        index, skipped, _, _ = self.scan(bad)
        self.assertEqual(len(index), 1)
        self.assertEqual(skipped["KPKA entry outside the data area"], 1)

    def test_ue_magic_near_end_of_bahs(self):
        data = fixture()
        data[-32:-28] = o.UE_PAK_MAGIC
        self.assertEqual(len(self.scan(data)[0]), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
