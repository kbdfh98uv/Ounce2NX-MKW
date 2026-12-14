#!/usr/bin/env python3
"""Activate or restore a private 917504 image on a mounted SD with the title closed."""

import argparse
import shutil
import struct
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
from sdftp import o2n_card, verify_romfs_image
from verify_mkw_identity import VERSION

GAME = Path("switch/ounce2nx/games/mario-kart-world")
UPDATE = GAME / "updates" / str(VERSION)


def checked(directory):
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError(f"expected an image directory at {directory}")
    files = list(directory.iterdir())
    if any(p.is_symlink() or not p.is_file() for p in files):
        raise ValueError("unexpected image contents")
    names = verify_romfs_image(directory, VERSION)
    if sorted(names) != sorted(p.name for p in files):
        raise ValueError("unexpected files in image")
    return names


def move(source, destination):
    if destination.exists() or destination.is_symlink():
        raise ValueError(f"destination already exists at {destination}")
    source.rename(destination)


def exchange(active, new, keep):
    move(active, keep)
    try:
        move(new, active)
    except BaseException:
        move(keep, active)
        raise


def switch(sd, image=None):
    sd = sd.resolve()
    update = sd / UPDATE
    active = update / "romfs/.o2n-packed"
    backup = update / "romfs-original"
    saved = update / "romfs-compact"
    if active.resolve() != active or not active.parent.is_dir():
        raise ValueError("missing or redirected MKW 917504 RomFS directory")
    if image is None:
        checked(backup)
        if active.exists():
            checked(active)
            exchange(active, backup, saved)
        else:
            # Power was lost between renames. The original is still complete.
            move(backup, active)
        print("Original MKW image restored")
        return
    if any((sd / GAME / name).exists() for name in ("movies.pack", "textures.pack")):
        raise ValueError("incompatible external movie or texture pack")
    if any(p.exists() or p.is_symlink() for p in (backup, saved)):
        raise ValueError("an earlier image is parked on this SD")
    if image.resolve() in (active, backup, saved):
        raise ValueError("choose a separate image")
    names = checked(image)
    checked(active)
    with tempfile.TemporaryDirectory(dir=update, prefix=".mkw-copy-") as tmp:
        stage = Path(tmp) / "image"
        stage.mkdir()
        for name in names:
            shutil.copyfile(image / name, stage / name)
        checked(stage)
        if (image / "manifest.json").read_bytes() != (
            stage / "manifest.json"
        ).read_bytes():
            raise ValueError("image manifest changed during copy")
        exchange(active, stage, backup)
    print(f"Compact image active. Original parked at {backup}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("sd", type=Path)
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument("--activate", type=Path, metavar="IMAGE")
    action.add_argument("--restore", action="store_true")
    args = cli.parse_args()
    try:
        switch(args.sd, args.activate)
    except (
        ValueError,
        OSError,
        struct.error,
        KeyError,
        TypeError,
        o2n_card.CardError,
    ) as exc:
        cli.error(str(exc))
