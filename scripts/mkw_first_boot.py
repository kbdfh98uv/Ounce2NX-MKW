#!/usr/bin/env python3
"""Read-only MKW 1.8.0 first-boot preflight. No installation or activation.

A loader-only probe may intentionally omit a conventional shader pack.
A graphics probe requires an extraction inventory and a matching pack.
All paths, original data and local settings stay private.
"""
import argparse
import collections
import csv
import json
import pathlib
import struct
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tools" / "host")]
import o2n_profile
import verify_mkw_identity as identity
import o2n_shpack as shpack

PROFILE = ROOT / "games" / "mario-kart-world"
STAGES = {v: k for k, v in shpack.DK_STAGE.items()}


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
    for p in paths:
        size = p.stat().st_size
        with p.open("rb") as f:
            header = f.read(16)
            if len(header) != 16 or header[:8] != shpack.MAGIC:
                raise ValueError("invalid conventional pack header")
            count, _ = struct.unpack_from("<II", header, 8)
            end = 16 + 16 * count
            if count > 1 << 20 or end > size:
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
                if stage not in STAGES or skip + 24 > n:
                    raise ValueError("invalid conventional pack entry metadata")
                f.seek(off + skip)
                at = shpack.dksh_program_offset(f.read(24), n - skip)
                if at is None:
                    raise ValueError("invalid conventional DKSH entry")
                f.seek(off + skip + at)
                if struct.unpack("<I", f.read(4))[0] != shpack.DKSH_TYPE[STAGES[stage]]:
                    raise ValueError("DKSH stage differs from pack entry")
                entries.setdefault(f"{key:016x}", STAGES[stage])
            spans.sort()
            if any(a[1] > b[0] for a, b in zip(spans, spans[1:])):
                raise ValueError("overlapping conventional pack entries")
    return entries


def expected_inventory(path):
    with pathlib.Path(path).open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        if not {"key", "stage"} <= set(reader.fieldnames or ()):
            raise ValueError("invalid extraction inventory header")
        entries = {}
        for row in reader:
            key, stage = row["key"].lower(), row["stage"]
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
                matching_modules=len(report["modules"]),
                verified_segments=deep_report["verified_segments"] if deep_report else 0,
                verified_patch_words=deep_report["verified_patch_words"] if deep_report else 0,
                mapped_module_bytes=deep_report["mapped_module_bytes"] if deep_report else None,
                pack_stages=counts, pack_entries=len(actual),
                missing_by_stage=by_stage, **compiler_report(pack, len(actual)),
                inventory_keys=len(expected), inventory_missing=len(missing),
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
    args = parser.parse_args()
    try:
        report = preflight(args.profile, args.exefs, args.inventory, args.graphics, args.deep)
    except (ValueError, OSError, struct.error, o2n_profile.ProfileError) as exc:
        print("MKW first boot preflight: FAIL:", exc, file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2))
    print("PASS host preflight only; no build/install/boot claim.")
    if not report["graphics_inventory_covered"]:
        print("Loader-only probe: missing/incomplete conventional shaders; no usable image expected.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
