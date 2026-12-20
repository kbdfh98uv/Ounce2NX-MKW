#!/usr/bin/env python3
"""Verify a local Mario Kart World 1.8.0 ExeFS/RomFS against the staged profile.

This checks identity only. It does not validate executable semantics, shader
compatibility, runtime support, or whether the game boots on Switch 1.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import struct
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import o2n_profile  # noqa: E402

VERSION = 917504
REVIEWED = json.loads((ROOT / "games/mario-kart-world/versions" / str(VERSION)
                       / "first-boot.json").read_text(encoding="utf-8"))
PROGRAM_ID = int(REVIEWED["program_id"], 16)
APP_MIN = 0x0100000000010000
APP_MAX = 0x01FFFFFFFFFFFFFF
EXPECTED_MODULE_IDS = {
    "main": "d00e4f399e411d0613aa8d26b1c02fef00000000000000000000000000000000",
    "rtld": "8f204349ed459e84bf56bbc32bd4c9c30b431aaa000000000000000000000000",
    "sdk": "7a68b13d88183767fb9c7babffe89f3d368752e2000000000000000000000000",
    "subsdk0": "746302f49f095cfca3d2188423c2bd77f9c7bd71000000000000000000000000",
    "subsdk1": "8dec9c0b1bed821364e77b10a07b9a287e3dab0a000000000000000000000000",
}
RESOURCE_MARKER_PREFIX = "ResourceSizeTable.Product.180."


class IdentityError(ValueError):
    """The profile or local dump does not match the expected game identity."""


def _profile_values(profile_dir: pathlib.Path) -> dict[str, list[str]]:
    if VERSION not in o2n_profile.versions(str(profile_dir)):
        raise IdentityError(
            f"profile has no versions/{VERSION}/ entry for Mario Kart World 1.8.0"
        )
    try:
        lines = o2n_profile.lines(str(profile_dir), VERSION)
    except o2n_profile.ProfileError as exc:
        raise IdentityError(str(exc)) from exc

    values: dict[str, list[str]] = {}
    for _at, line in lines:
        key, value = line.split("=", 1)
        values.setdefault(key.strip(), []).append(value.split(" #", 1)[0].strip())
    return values


def _npdm_program_id(path: pathlib.Path) -> int:
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise IdentityError(f"cannot read {path}: {exc}") from exc
    if len(data) < 0x80 or data[:4] != b"META":
        raise IdentityError(f"{path} is not a valid META NPDM header")
    aci_offset = struct.unpack_from("<I", data, 0x70)[0]
    if aci_offset + 0x18 > len(data) or data[aci_offset:aci_offset + 4] != b"ACI0":
        raise IdentityError(f"{path} has no valid ACI0 section")
    return struct.unpack_from("<Q", data, aci_offset + 0x10)[0]


def verify_profile_identity(profile_dir: pathlib.Path, exefs: pathlib.Path) -> dict:
    """Check profile metadata, all five NSO headers, NPDM ID and RomFS marker."""
    profile_dir = profile_dir.expanduser().resolve()
    exefs = exefs.expanduser().resolve()

    values = _profile_values(profile_dir)
    for key, expected in (("name", "Mario Kart World"),
                          ("folder", "mario-kart-world")):
        if values.get(key) != [expected]:
            raise IdentityError(f"profile must contain exactly {key} = {expected}")

    title_ids = values.get("title_id", [])
    if len(title_ids) != 1:
        raise IdentityError("profile must contain exactly one title_id")
    try:
        title_id = int(title_ids[0], 0)
    except ValueError as exc:
        raise IdentityError(f"invalid profile title_id: {title_ids[0]!r}") from exc
    if not APP_MIN <= title_id <= APP_MAX or title_id & 0x1FFF:
        raise IdentityError(f"title_id 0x{title_id:016x} is outside Ounce2NX's application ID range")

    try:
        declared = dict(o2n_profile.module_ids(str(profile_dir), VERSION))
    except o2n_profile.ProfileError as exc:
        raise IdentityError(str(exc)) from exc
    if declared != EXPECTED_MODULE_IDS:
        missing = sorted(set(EXPECTED_MODULE_IDS) - set(declared))
        extra = sorted(set(declared) - set(EXPECTED_MODULE_IDS))
        wrong = sorted(k for k in set(declared) & set(EXPECTED_MODULE_IDS)
                       if declared[k] != EXPECTED_MODULE_IDS[k])
        raise IdentityError(
            "profile module_id table differs from the reviewed 1.8.0 inventory "
            f"(missing={missing}, extra={extra}, wrong={wrong})"
        )

    if not exefs.is_dir():
        raise IdentityError(f"ExeFS directory does not exist: {exefs}")
    npdm_id = _npdm_program_id(exefs / "main.npdm")
    if title_id == npdm_id:
        raise IdentityError(
            "profile title_id is the game's own program ID; use a separate Ounce2NX title ID"
        )
    if npdm_id != PROGRAM_ID:
        raise IdentityError("main.npdm: unexpected MKW 1.8.0 program ID")

    for module, expected_id in EXPECTED_MODULE_IDS.items():
        path = exefs / module
        actual = o2n_profile.nso_module_id(str(path))
        if actual is None:
            raise IdentityError(f"{module}: missing file or invalid NSO0 header at {path}")
        if actual.hex() != expected_id:
            raise IdentityError(
                f"{module}: NSO build ID mismatch; expected {expected_id}, got {actual.hex()}"
            )

    romfs = exefs.parent / "romfs"
    if not romfs.is_dir():
        raise IdentityError(f"matching RomFS directory is missing beside ExeFS: {romfs}")
    resource_dir = romfs / "System" / "Resource"
    try:
        names = [p.name for p in resource_dir.iterdir() if p.is_file()]
        markers = sorted(n for n in names if n.casefold().startswith(RESOURCE_MARKER_PREFIX.casefold()))
    except OSError as exc:
        raise IdentityError(f"cannot inspect {resource_dir}: {exc}") from exc
    # Some merged exports omit the size table. Require the real executable
    # identity above and a populated resource directory. Never ignore an
    # explicit table for a different update.
    if not markers and (not names or any(n.casefold().startswith("resourcesizetable.product.")
                                         for n in names)):
        raise IdentityError(
            f"RomFS has no {RESOURCE_MARKER_PREFIX}* marker under System/Resource"
        )

    if not markers:
        print("Warning: missing RomFS size table. MKW 1.8.0 identified from ExeFS only.",
              file=sys.stderr)
    staff_roll = romfs / "Movie" / "StaffRoll_00.webm"
    return {
        "version": VERSION,
        "title_id": title_id,
        "program_id": npdm_id,
        "modules": tuple(EXPECTED_MODULE_IDS),
        "resource_markers": tuple(markers),
        "staff_roll_present": staff_roll.is_file(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify Mario Kart World 1.8.0 profile identity against a local dump."
    )
    parser.add_argument(
        "exefs", type=pathlib.Path,
        help="matching ExeFS directory (the sibling romfs/ is checked too)",
    )
    parser.add_argument(
        "--profile", type=pathlib.Path,
        default=ROOT / "games" / "mario-kart-world",
        help="profile directory (default: games/mario-kart-world)",
    )
    args = parser.parse_args()

    try:
        report = verify_profile_identity(args.profile, args.exefs)
    except IdentityError as exc:
        print(f"MKW identity: FAIL: {exc}", file=sys.stderr)
        return 1

    print("MKW identity: PASS")
    print(f"  update version: {report['version']} (1.8.0)")
    print(f"  Ounce2NX title ID: 0x{report['title_id']:016x}")
    print(f"  game program ID: 0x{report['program_id']:016x} (distinct)")
    print(f"  matching NSO headers: {', '.join(report['modules'])}")
    print(f"  RomFS marker: {', '.join(report['resource_markers'])}")
    if report["staff_roll_present"]:
        print("  secondary RomFS marker: Movie/StaffRoll_00.webm present")
    else:
        print("  note: Movie/StaffRoll_00.webm was not found (secondary check only)")
    print("  note: path names such as 'base' do not override the verified numeric update ID")
    print("  scope: identity only; no boot, shader, GPU, memory or gameplay claim")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
