"""Exercise the runtime NSO reader with small generated modules."""
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
SEGMENTS = (b"code", b"read-only data", b"writable data")
FILE_OFFSETS = (0x180, 0x140, 0x100)
IMAGE_OFFSETS = (0, 0x1000, 0x2000)

DRIVER = r"""
#include "o2n/nso.h"
#include <stdlib.h>

int main(int argc, char **argv)
{
    if (argc != 3) return 2;
    FILE *file = fopen(argv[1], "rb");
    if (!file) return 2;
    uint64_t size = strtoull(argv[2], NULL, 10);
    O2nNsoHeader header;
    char err[128];
    uint8_t image[0x4000] = {0};
    int rc = o2n_nso_read_header(file, size, &header, err, sizeof(err));
    if (!rc) rc = o2n_nso_load(&header, file, size, image, sizeof(image), err, sizeof(err));
    fclose(file);
    if (rc) {
        fprintf(stderr, "%s\n", err);
        return 1;
    }
    return fwrite(image, 1, sizeof(image), stdout) != sizeof(image);
}
"""


def module(compressed_mask):
    header = bytearray(0x100)
    header[:4] = b"NSO0"
    struct.pack_into("<I", header, 0x0C, 0x38 | compressed_mask)
    struct.pack_into("<I", header, 0x3C, 0x1000)
    data = bytearray(0x100)
    for i, (payload, file_offset, image_offset) in enumerate(
        zip(SEGMENTS, FILE_OFFSETS, IMAGE_OFFSETS)
    ):
        stored = bytes([len(payload) << 4]) + payload if compressed_mask & (1 << i) else payload
        end = file_offset + len(stored) - len(data)
        if end > 0:
            data.extend(bytes(end))
        data[file_offset:file_offset + len(stored)] = stored
        struct.pack_into("<III", header, 0x10 + 0x10 * i, file_offset, image_offset, len(payload))
        struct.pack_into("<I", header, 0x60 + 4 * i, len(stored))
        digest_offset = 0xA0 + 32 * i
        header[digest_offset:digest_offset + 32] = hashlib.sha256(payload).digest()
    data[:len(header)] = header
    return data


class NsoStreaming(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.work = Path(tmp.name)
        source = cls.work / "reader.c"
        source.write_text(DRIVER)
        cls.reader = cls.work / "reader"
        subprocess.run([
            os.environ.get("CC", "cc"), "-std=c11", "-Wall", "-Wextra", "-Werror", "-Iinclude",
            str(source), "src/common/nso.c", "src/common/codec.c", "src/common/util.c",
            "-o", str(cls.reader),
        ], cwd=ROOT, check=True)

    def load(self, module_bytes, reported_size=None):
        path = self.work / "module"
        path.write_bytes(module_bytes)
        size = len(module_bytes) if reported_size is None else reported_size
        return subprocess.run([str(self.reader), str(path), str(size)], capture_output=True)

    def test_uncompressed_and_mixed_loads(self):
        expected = bytearray(0x4000)
        for offset, payload in zip(IMAGE_OFFSETS, SEGMENTS):
            expected[offset:offset + len(payload)] = payload
        for mask in (0, 0b101, 0b111):
            with self.subTest(mask=mask):
                result = self.load(module(mask))
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, expected)

    def test_short_header(self):
        for size in (0, 4, 255):
            with self.subTest(size=size):
                result = self.load(module(0)[:size])
                self.assertEqual(result.returncode, 1)
                self.assertIn(f"NSO header truncated ({size} bytes)".encode(), result.stderr)

    def test_short_segment(self):
        data = module(0b101)
        result = self.load(data[:-1])
        self.assertEqual(result.returncode, 1)
        self.assertIn(b"extends past the end", result.stderr)
        result = self.load(data[:-1], reported_size=len(data))
        self.assertEqual(result.returncode, 1)
        self.assertIn(b"cannot read segment 0", result.stderr)

    def test_corrupt_stored_and_compressed_data(self):
        data = module(0b101)
        data[FILE_OFFSETS[1]] ^= 1
        result = self.load(data)
        self.assertEqual(result.returncode, 1)
        self.assertIn(b"ro: SHA-256 mismatch", result.stderr)
        data = module(0b101)
        data[FILE_OFFSETS[0]] = 0xF0
        result = self.load(data)
        self.assertEqual(result.returncode, 1)
        self.assertIn(b"text: LZ4 decoded -1", result.stderr)


if __name__ == "__main__":
    unittest.main()
