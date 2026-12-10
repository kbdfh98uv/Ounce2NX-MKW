#!/usr/bin/env python3
"""Private pre-boot audit of the exact MKW 1.8.0 ExeFS, without RomFS.

Reads existing modules only. Uses the extractor's LZ4 decoder (native
module if installed, otherwise its portable fallback). Hashes one segment
at a time; never emits game code. No hardware/CPU execution claim.
"""
import argparse
import hashlib
import json
import pathlib
import struct
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tools" / "shaders")]
import verify_mkw_identity as identity
from o2n_shextract import lz4_block

PAGE = 4096
ORDER = ("rtld", "main", "subsdk0", "subsdk1", "sdk")


def align(n):
    return (n + PAGE - 1) & ~(PAGE - 1)


def u32(data, off):
    return struct.unpack_from("<I", data, off)[0]


def inspect_nso(path, expected_id):
    """Mirror runtime header constraints and require all three segment hashes."""
    with path.open("rb") as f:
        header = f.read(0x100)
        length = f.seek(0, 2)
        if len(header) != 0x100 or header[:4] != b"NSO0":
            raise ValueError(path.name + ": invalid NSO header")
        if header[0x40:0x60].hex() != expected_id:
            raise ValueError(path.name + ": wrong build ID")
        flags = u32(header, 12)
        if flags & ~0x3f or flags & 0x38 != 0x38:
            raise ValueError(path.name + ": unknown flags or missing segment hashes")
        previous_end = 0
        spans, segment_sizes = [], []
        for i in range(3):
            file_off, mem_off, size = struct.unpack_from("<III", header, 0x10+16*i)
            stored = u32(header, 0x60+4*i)
            if (file_off < 0x100 or file_off+stored > length
                    or mem_off % PAGE or mem_off < previous_end
                    or (i == 0 and mem_off != 0)
                    or mem_off+size > 0x80000000
                    or not flags & (1 << i) and stored != size):
                raise ValueError(path.name + ": invalid segment span")
            previous_end = mem_off+size
            spans.append((file_off, file_off+stored))
            segment_sizes.append(size)
        spans.sort()
        if any(a[1] > b[0] for a, b in zip(spans, spans[1:])):
            raise ValueError(path.name + ": overlapping file segments")
        bss = u32(header, 0x3c)
        mapped = align(previous_end+bss)
        if mapped > 0x80000000:
            raise ValueError(path.name + ": module image exceeds runtime cap")
        for off in (0x90, 0x98):
            if u32(header, off)+u32(header, off+4) > segment_sizes[1]:
                raise ValueError(path.name + ": dynamic table exceeds rodata")
        for i in range(3):
            file_off, _, size = struct.unpack_from("<III", header, 0x10+16*i)
            stored = u32(header, 0x60+4*i)
            f.seek(file_off)
            raw = f.read(stored)
            if len(raw) != stored:
                raise ValueError(path.name + ": truncated segment")
            try:
                data = lz4_block(raw, size) if flags & (1 << i) else raw
            except Exception as exc:
                raise ValueError(path.name + ": segment decompression failed") from exc
            if len(data) != size or hashlib.sha256(data).digest() != header[0xa0+32*i:0xc0+32*i]:
                raise ValueError(path.name + ": segment hash/length mismatch")
        return dict(mapped_bytes=mapped, bss_bytes=bss,
                    text_bytes=segment_sizes[0], checked_segments=3)


def inspect_npdm(path):
    d = path.read_bytes()
    if len(d) < 0x80 or d[:4] != b"META" or not d[12] & 1:
        raise ValueError("main.npdm: invalid 64-bit META")
    aci, acis, acid, acids = struct.unpack_from("<4I", d, 0x70)
    if (acis < 0x40 or aci+acis > len(d) or d[aci:aci+4] != b"ACI0"
            or acid+acids > len(d) or acids < 0x304
            or d[acid+0x300:acid+0x304] != b"ACID"
            or d[acid+0x200:acid+0x204] == b"ACID"):
        raise ValueError("main.npdm: invalid Switch 2 ACI0/ACID")
    program_id = struct.unpack_from("<Q", d, aci+0x10)[0]
    return dict(program_id=f"{program_id:016x}", switch2=True,
                main_stack_bytes=align(u32(d, 0x1c) or 0x100000),
                system_resource_bytes=u32(d, 0x14),
                main_priority=d[14], main_core=d[15])


def audit(exefs):
    root = pathlib.Path(exefs)
    modules = {m: inspect_nso(root/m, identity.EXPECTED_MODULE_IDS[m]) for m in ORDER}
    npdm = inspect_npdm(root/"main.npdm")
    return dict(exefs_version=identity.VERSION, modules=modules,
                verified_segments=sum(x["checked_segments"] for x in modules.values()),
                mapped_module_bytes=sum(x["mapped_bytes"] for x in modules.values()),
                npdm=npdm, hardware_verified=False, romfs_verified=False)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("exefs", type=pathlib.Path)
    a = p.parse_args()
    try:
        report = audit(a.exefs)
    except (OSError, ValueError, struct.error) as exc:
        print("MKW ExeFS audit: FAIL:", exc, file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2))
    print("PASS private ExeFS host audit only")
    return 0


if __name__ == "__main__":
    sys.exit(main())
