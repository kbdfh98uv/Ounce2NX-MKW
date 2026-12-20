#!/usr/bin/env python3
"""Read-only MKW 1.8.0 first-boot preflight. No installation or activation.

A loader-only probe may intentionally omit a conventional shader pack.
A graphics probe requires an extraction inventory and a matching pack.
All paths, original data and local settings stay private.
"""
import argparse
import collections
import contextlib
import csv
import hashlib
import io
import json
import pathlib
import re
import struct
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tools" / "host")]
import o2n_profile
import verify_mkw_identity as identity
import o2n_shpack as shpack

PROFILE = ROOT / "games" / "mario-kart-world"
STAGES = {v: k for k, v in shpack.DK_STAGE.items()}
DEFAULT_SCRATCH = 0x1a000  # src/runtime/nvn_dk.c QUEUE_SCRATCH_DEFAULT


def reference_ini(profile):
    """Render the exact SD format with only the private clock choice reset."""
    import sdftp
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            _, data = sdftp.ini_text(str(profile), handheld_clocks=o2n_profile.CLOCKS[0])
    except SystemExit as exc:
        raise ValueError("cannot generate the MKW game.ini") from exc
    return data


def check_recipe(profile):
    # Checking only the old instructions accepts a missing patch file or
    # changed replacement code. Pin the independently reviewed CI output.
    digest = hashlib.sha256(reference_ini(profile)).hexdigest()
    if digest != identity.REVIEWED["game_ini_sha256"]:
        raise ValueError("game.ini differs from the reviewed MKW profile "
                         "(title ID, memory, GPU settings, patches or cave code)")
    return digest


def file_digest(path):
    digest = hashlib.sha256()
    with pathlib.Path(path).open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def check_bundle(directory, installer=None):
    """Cross-check the extracted Actions archive and optional local NSP receipt.

    This checks consistency with a trusted download. It cannot authenticate a
    replacement archive or inspect the title installed on a console.
    """
    directory = pathlib.Path(directory)
    remaining = {"o2n-game.nso", "o2n-game.npdm", "game.ini", "COMMIT", "TOOLCHAIN", "UAM_ID"}
    hashes = {}
    for line in (directory / "SHA256SUMS").read_text(encoding="ascii").splitlines():
        digest, _, name = line.partition("  ")
        if name not in remaining or file_digest(directory / name) != digest:
            raise ValueError("invalid runtime bundle manifest or checksum")
        hashes[name] = digest
        remaining.remove(name)
    if remaining or hashes["game.ini"] != identity.REVIEWED["game_ini_sha256"]:
        raise ValueError("incomplete bundle or wrong reference game.ini")
    # A portable source archive has no .git and does not require Git on Windows.
    # The build writes its source commit after verifying the same-commit runtime.
    # This is a consistency check, not authentication of an untrusted archive.
    if (ROOT / ".git").exists():
        revision = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"],
                                  capture_output=True, text=True)
        checkout_commit = revision.stdout.strip() if revision.returncode == 0 else ""
    else:
        checkout_commit = (ROOT / ".o2n-portable-commit").read_text(encoding="ascii").strip()
    commit = (directory / "COMMIT").read_text(encoding="ascii").strip()
    if not re.fullmatch(r"[0-9a-f]{40}", commit) or commit != checkout_commit:
        raise ValueError("runtime bundle COMMIT differs from the checkout")
    compiler = (directory / "UAM_ID").read_text(encoding="ascii").strip()
    if compiler != compiler_report(None, 0)["latest_uam_id"]:
        raise ValueError("runtime bundle UAM_ID differs from the checkout")
    from mkw_exefs_audit import inspect_nso
    runtime = directory / "o2n-game.nso"
    with runtime.open("rb") as f:
        f.seek(0x40)
        build_id = f.read(32)
    inspect_nso(runtime, build_id.hex())
    if installer is not None:
        ini = (directory / "game.ini").read_text(encoding="utf-8")
        title_id = next(line.split(" = ", 1)[1] for line in ini.splitlines()
                        if line.startswith("title_id = "))
        receipt = json.loads(pathlib.Path(str(installer) + ".json").read_text(encoding="utf-8"))
        if (not isinstance(receipt, dict) or receipt.get("runtime") != hashes["o2n-game.nso"]
                or receipt.get("title_id") != title_id
                or receipt.get("nsp_sha256") != file_digest(installer)):
            raise ValueError("installer receipt differs from the title, runtime or NSP. Rebuild the title")
    return dict(commit=commit, runtime_id=build_id[:8].hex(), uam_id=compiler,
                installer_receipt_checked=installer is not None)


def pack_inventory(path):
    """Read bounded headers/index/entry metadata; never load a full pack."""
    path = pathlib.Path(path)
    if not path.is_file():
        raise ValueError("conventional pack is missing")
    parts = [pathlib.Path(shpack.part_name(str(path), i))
             for i in range(shpack.MAX_PARTS)]
    present = [i for i, p in enumerate(parts) if p.is_file()]
    if present != list(range(len(present))):
        raise ValueError("noncontiguous conventional pack parts")
    if pathlib.Path(shpack.part_name(str(path), shpack.MAX_PARTS)).exists():
        raise ValueError("too many conventional pack parts")
    # Fix entries have priority, then base parts in ascending order.
    fix = path.parent / "shaders.fix.pack"
    paths = ([fix] if fix.is_file() else []) + [parts[i] for i in present]
    entries = {}
    raw_keys = set()
    declared = needed = 0
    for p in paths:
        size = p.stat().st_size
        with p.open("rb") as f:
            header = f.read(16)
            if len(header) != 16 or header[:8] not in shpack.PACK_MAGICS:
                raise ValueError("invalid conventional pack header")
            raw_part = False
            count, gfx = struct.unpack_from("<II", header, 8)
            declared = max(declared, gfx & ~shpack.PACK_SCRATCH_SET
                           if gfx & shpack.PACK_SCRATCH_SET else DEFAULT_SCRATCH)
            end = 16 + 16 * count
            if not count or count > 1 << 20 or end > size:
                raise ValueError("invalid conventional pack index")
            index = list(struct.iter_unpack("<QII", f.read(16 * count)))
            last_key = -1
            spans = []
            for key, off, n in index:
                if key <= last_key or off < end or n < 32 or off + n > size:
                    raise ValueError("invalid conventional pack entry span/order")
                last_key = key
                spans.append((off, off+n))
                f.seek(off)
                meta = f.read(8)
                stage, cb, tx, im, sb, flags, c2, pad = meta
                skip = (8 + 2*(cb+tx+im+sb) + 6*c2 + 7) & ~7
                if (stage not in STAGES or skip + 24 > n or cb > shpack.MAX_BUF
                        or sb > shpack.MAX_BUF or im > shpack.MAX_IMG
                        or max(tx, c2) > shpack.MAX_TEX):
                    raise ValueError("invalid conventional pack entry metadata")
                f.seek(off + 8 + 2*(cb+tx+im))
                storage = list(struct.iter_unpack("<BB", f.read(2*sb)))
                f.seek(off + skip)
                at = shpack.dksh_program_offset(f.read(24), n - skip)
                if at is None:
                    raise ValueError("invalid conventional DKSH entry")
                f.seek(off + skip + at)
                kind, scratch = struct.unpack("<I16xI", f.read(24))
                if kind != shpack.DKSH_TYPE[STAGES[stage]]:
                    raise ValueError("DKSH stage differs from pack entry")
                shpack.check_storage(STAGES[stage], storage, flags, scratch, header[:8])
                raw_part |= bool(flags & shpack.PACK_RAW_WINDOW)
                # Runtime searches the fix first and sizes the graphics
                # queue using the maximum across *all* part headers.
                name = f"{key:016x}"
                if name not in entries:
                    entries[name] = STAGES[stage]
                    if flags & shpack.PACK_RAW_WINDOW:
                        raw_keys.add(key)
                    if STAGES[stage] != "cs":
                        needed = max(needed, scratch)
                    elif scratch > shpack.BIG_SCRATCH_MAX:
                        raise ValueError("compute scratch exceeds runtime capacity")
            if (header[:8] == shpack.RAW_MAGIC) != raw_part:
                raise ValueError("invalid raw window pack header")
            spans.sort()
            if any(a[1] > b[0] for a, b in zip(spans, spans[1:])):
                raise ValueError("overlapping conventional pack entries")
    if needed > shpack.queue_scratch(declared or DEFAULT_SCRATCH):
        raise ValueError("graphics scratch exceeds runtime queue capacity")
    table = path.parent / "shaders.sbuf"
    if table.is_file():
        # nvn_dk.c uses a binary search. The storage table is global to
        # the folder and can override bindings even for fix entries.
        with table.open("rb") as f:
            header = f.read(16)
            if len(header) != 16 or header[:8] != b"O2NSBUF1":
                raise ValueError("invalid shaders.sbuf header")
            count = struct.unpack_from("<I", header, 8)[0]
            if count > 16384 or table.stat().st_size != 16 + 48 * count:
                raise ValueError("invalid shaders.sbuf length")
            last_key = -1
            for key, n, pairs in struct.iter_unpack("<QB7x32s", f.read(count * 48)):
                if key <= last_key or n > 16 or f"{key:016x}" not in entries:
                    raise ValueError("invalid or unrelated shaders.sbuf entry")
                if key in raw_keys or any(slot in shpack.SBUF_RAW for slot in pairs[1:2*n:2]):
                    raise ValueError("shaders.sbuf cannot override raw window bindings")
                last_key = key
    return entries


# MKW 917504, 11,581 conventional (key, stage) pairs from the reviewed
# extraction. A relocated NDSR pack can be checked without the old work tree.
REVIEWED_INVENTORY_SHA256 = "f68de49d31e40bd645565911cb691562cd9c51acec5ede7f79d54613479bb26e"


def inventory_digest(entries):
    canonical = "".join(f"{key}\t{entries[key]}\n" for key in sorted(entries))
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def expected_inventory(path):
    with pathlib.Path(path).open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        if not {"key", "stage"} <= set(reader.fieldnames or ()):
            raise ValueError("invalid extraction inventory header")
        entries = {}
        for row in reader:
            key, stage = (row["key"] or "").lower(), row["stage"]
            if len(key) != 16 or any(c not in "0123456789abcdef" for c in key):
                raise ValueError("invalid extraction key")
            if stage not in shpack.DK_STAGE:
                raise ValueError("unsupported stage in conventional inventory")
            if key in entries and entries[key] != stage:
                raise ValueError("ambiguous extraction key/stage")
            entries[key] = stage
    if not entries:
        raise ValueError("empty extraction inventory")
    return entries


def compiler_report(pack, entries):
    """A compiler receipt is a hint. Only the supplied inventory gates coverage."""
    history = ROOT / "tools/shaders/uam/changes.json"
    current = (json.loads(history.read_text(encoding="utf-8"))["changes"][-1]["id"]
               if history.is_file() else None)
    used, warnings = None, []
    if pack:
        try:
            record = json.loads((pack.parent / shpack.RECORD_NAME).read_text(encoding="utf-8"))
            if isinstance(record, dict) and isinstance(record.get("uam_id"), str):
                used = record["uam_id"] or None
        except (OSError, ValueError):
            pass
        if not used:
            warnings.append("Missing or unreadable shader compiler receipt")
        elif current and used != current:
            warnings.append("Pack compiler differs from this checkout. Rebuild the private DKSH")
        if (pack.parent / "shaders.fix.pack").exists():
            warnings.append("An override pack takes precedence. Check its compiler separately")
        # Historical measurement in docs/mkw/research/local-inventory-180.md.
        if entries < 11539:
            warnings.append("Fewer than 11539 keys observed in the earlier 1.8.0 extraction. Check summary.txt")
    return dict(pack_uam_id=used, latest_uam_id=current,
                pack_uam_current=(used == current) if used and current else None,
                warnings=warnings)


def preflight(profile, exefs=None, inventory=None, graphics=False, deep=False):
    profile = pathlib.Path(profile).resolve()
    values = identity._profile_values(profile)
    configured = values.get("exefs", [])
    if len(configured) != 1 or not configured[0]:
        raise ValueError("set exefs in the MKW profile's private local.ini")
    selected = pathlib.Path(configured[0]).expanduser().resolve()
    exefs = pathlib.Path(exefs).expanduser().resolve() if exefs is not None else selected
    if selected != exefs:
        raise ValueError("local.ini must select the verified ExeFS before packaging")
    if o2n_profile.chosen_version(str(profile)) != identity.VERSION:
        raise ValueError("selected profile version is not 917504")
    if values.get("memory") != ["lazy_required"]:
        raise ValueError("first boot requires the guarded lazy heap profile")
    if values.get("movie_pack"):
        raise ValueError("first boot packed RomFS mode cannot use movie_pack")
    report = identity.verify_profile_identity(profile, exefs)
    deep_report = None
    if deep:
        from mkw_exefs_audit import audit
        recipe = check_recipe(profile)
        deep_report = audit(exefs, values.get("patch", []))
    packs = values.get("shader_pack", [])
    if len(packs) > 1:
        raise ValueError("ambiguous local shader_pack")
    pack = pathlib.Path(packs[0]).expanduser() if packs else None
    actual = pack_inventory(pack) if pack else {}
    expected = expected_inventory(inventory) if inventory else {}
    missing = sorted(k for k, stage in expected.items() if actual.get(k) != stage)
    counts = dict(collections.Counter(actual.values()))
    by_stage = dict(collections.Counter(expected[k] for k in missing))
    # This is a coverage check for the supplied inventory, not proof that
    # the inventory is complete, nor that shader semantics are correct.
    has_graphics = all(counts.get(s, 0) for s in ("vs", "ps", "cs"))
    if graphics and (not expected or missing or not has_graphics):
        raise ValueError(f"graphics probe needs VS/PS/CS and complete supplied inventory coverage "
                         f"(present {counts}, missing {by_stage})")
    return dict(mode="graphics" if graphics else "loader-only",
                identity="PASS", version=report["version"],
                reference_ini_sha256=recipe if deep else None,
                matching_modules=len(report["modules"]),
                verified_segments=deep_report["verified_segments"] if deep_report else 0,
                verified_patch_words=deep_report["verified_patch_words"] if deep_report else 0,
                mapped_module_bytes=deep_report["mapped_module_bytes"] if deep_report else None,
                pack_stages=counts, pack_entries=len(actual),
                missing_by_stage=by_stage, **compiler_report(pack, len(actual)),
                inventory_keys=len(expected), inventory_missing=len(missing),
                matches_reviewed_inventory=inventory_digest(actual) == REVIEWED_INVENTORY_SHA256,
                graphics_inventory_covered=bool(expected and not missing and has_graphics),
                packed_romfs_verified=False, title_built=False,
                hardware_boot_verified=False, runtime_mesh_activation=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", type=pathlib.Path, default=PROFILE)
    parser.add_argument("--exefs", type=pathlib.Path)
    parser.add_argument("--inventory", type=pathlib.Path,
                        help="private extraction shaders.tsv")
    parser.add_argument("--graphics", action="store_true")
    parser.add_argument("--deep", action="store_true", help="verify every NSO segment hash, original patch word and full NPDM")
    parser.add_argument("--bundle", type=pathlib.Path, help="extracted MKW Actions runtime directory")
    parser.add_argument("--installer", action="store_true", help="also match the built NSP to --bundle")
    args = parser.parse_args()
    if args.installer and not args.bundle:
        parser.error("--installer requires --bundle")
    try:
        report = preflight(args.profile, args.exefs, args.inventory, args.graphics,
                           args.deep or args.bundle is not None)
        if args.bundle:
            installer = (o2n_profile.nsp_path(str(ROOT), "Mario Kart World", "mario-kart-world")
                         if args.installer else None)
            report["bundle"] = check_bundle(args.bundle, installer)
    except (ValueError, OSError, struct.error, o2n_profile.ProfileError) as exc:
        print("MKW first boot preflight: FAIL:", exc, file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2))
    print("PASS host preflight only; no build/install/boot claim.")
    if report["matches_reviewed_inventory"] and not report["inventory_keys"]:
        print("Pack matches the reviewed conventional inventory. Hardware rendering remains unverified.")
    elif not report["graphics_inventory_covered"]:
        print("Conventional shader coverage unverified. Check the selected pack and extraction inventory.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
