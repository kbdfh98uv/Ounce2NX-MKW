#!/usr/bin/env python3
"""Create a local, explicit opt-in for exactly one reviewed direct mesh tuple.

Does not certify the ABI or compile any shaders. Never commit the receipt.
"""
import argparse
import hashlib
import pathlib
import struct

NAME = "mesh-runtime.enable"

def make_receipt(pack, build_id, keys):
    """Check pack index identity, exact tuple, and all module content hashes."""
    if len(build_id) != 32 or not any(build_id) or len(keys) != 3 or not keys[1] or not keys[2]:
        raise ValueError("invalid build ID or tuple")
    with pathlib.Path(pack).open("rb") as f:
        h = f.read(112)
        if len(h) != 112 or h[:8] not in (b"O2NMSPK1", b"O2NMSPK2"):
            raise ValueError("invalid mesh pack header")
        modules, programs, index_bytes, file_bytes = struct.unpack_from("<4I", h, 8)
        if not 4 <= modules <= 256 or not 1 <= programs <= 512 or index_bytes != 112 + modules * 64 + programs * 136:
            raise ValueError("invalid mesh pack index dimensions")
        if h[48:80] != build_id:
            raise ValueError("pack does not match independently specified main build ID")
        rows = f.read(index_bytes - 112)
        f.seek(0, 2)
        if f.tell() != file_bytes or file_bytes > 256 * 1024 * 1024 or len(rows) != index_bytes - 112:
            raise ValueError("invalid pack length")
        if hashlib.sha256(h[:80] + rows).digest() != h[80:112]:
            raise ValueError("index digest mismatch")
        key = struct.pack("<3Q", *keys)
        if sum(rows[i:i+24] == key for i in range(modules * 64, len(rows), 136)) != 1:
            raise ValueError("exact tuple absent or duplicated")
        end = (index_bytes + 255) & ~255
        for i in range(modules):
            role, off, dksh, bind, c1 = struct.unpack_from("<5I", rows, i * 64)
            length = dksh + bind + c1
            if off != end or not 512 <= dksh <= 8 * 1024 * 1024 or dksh % 256 or bind > 508 or c1 > 65536 or off + length > file_bytes:
                raise ValueError("invalid module extent")
            f.seek(off)
            digest = hashlib.sha256()
            remaining = length
            while remaining:
                chunk = f.read(min(remaining, 65536))
                if not chunk:
                    raise ValueError("truncated module")
                digest.update(chunk)
                remaining -= len(chunk)
            if digest.digest() != rows[i*64+32:i*64+64]:
                raise ValueError("module digest mismatch")
            end = (off + length + 255) & ~255 if i+1 < modules else off + length
        if end != file_bytes:
            raise ValueError("invalid end of pack")
    return b"O2NMACT1" + build_id + h[80:112] + key

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("pack", type=pathlib.Path)
    p.add_argument("--main-build-id", required=True, help="full 32-byte ID from independently verified main NSO")
    p.add_argument("--task", required=True, type=lambda s:int(s,16), help="hex key, 0 for mesh-only")
    p.add_argument("--mesh", required=True, type=lambda s:int(s,16))
    p.add_argument("--pixel", required=True, type=lambda s:int(s,16))
    p.add_argument("--reviewed-direct-abi", required=True, action="store_true",
                   help="explicitly acknowledge masks, direct arguments, constant banks, linkage and lifetimes reviewed locally")
    args = p.parse_args()
    try:
        receipt = make_receipt(args.pack, bytes.fromhex(args.main_build_id), (args.task,args.mesh,args.pixel))
        out = args.pack.parent / NAME
        with out.open("xb") as f:
            f.write(receipt)
    except (ValueError, OSError, struct.error, OverflowError) as e:
        p.error(str(e))
    print(f"Wrote {NAME}; experimental opt-in only. Delete it to disable on next launch.")

if __name__ == "__main__":
    main()
