"""Desktop MKW transfer: stream the canonical RomFS, one FAT32 part at a time."""
import json
from pathlib import Path
import shutil
import sys
import tempfile

import o2n_card
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools/host"))
import o2n_romfs_image as image

Error = o2n_card.CardError


def room(path, needed, label):
    free = shutil.disk_usage(path).free
    if free < needed:
        raise Error("%s needs %.2f GiB free for packed RomFS, %.2f GiB available. "
                    "Existing files were preserved." % (label, needed / 2**30, free / 2**30))


def digest(card, path, size):
    if isinstance(card, o2n_card.LocalCard):
        with open(card.at(path), "rb") as f:
            return o2n_card.file_sha256(f, 0, size)
    if isinstance(card, o2n_card.FtpCard):
        return card.sha256(path)
    # USB reads back whole files. Free each temporary copy before the next.
    card.room(size, "checking packed RomFS")
    with tempfile.TemporaryDirectory(dir=card.tmpdir) as tmp:
        local = str(Path(tmp) / "back")
        card.get(path, local)
        with open(local, "rb") as f:
            return o2n_card.file_sha256(f, 0, size)


def check_image(card, final, manifest, progress):
    """Compare with the byte stream from the PC, never trust a card manifest alone."""
    parts = manifest["parts"]
    names = {"manifest.json", "ready"} | {str(i) for i in range(len(parts))}
    meta = final + "/manifest.json"
    if (set(card.list(final)) != names or card.size(final + "/ready") != 24 or
            card.read(final + "/ready") != image.ready_marker(manifest) or
            not 0 < (card.size(meta) or 0) <= 65536 or json.loads(card.read(meta)) != manifest):
        raise Error("Packed RomFS metadata mismatch. Existing image was not replaced.")
    for i, part in enumerate(parts):
        path = final + "/" + str(i)
        progress("Checking SD SHA-256, part %d of %d" % (i + 1, len(parts)), i, len(parts))
        if (card.size(path) != part["size"] or
                digest(card, path, part["size"]) != part["sha256"]):
            raise Error("Packed RomFS size or SHA-256 mismatch at " + path +
                        ". Back up the image before retrying. No automatic replacement.")
    progress("Packed RomFS verified on SD", len(parts), len(parts))


def publish(card, update, source, version, work, progress):
    """Reuse only an exact match. Interrupted writes stay outside the active image."""
    dest = o2n_card.owned(update + "/romfs")
    final = dest + "/" + image.MARKER
    # WPD and gio can rename a directory only within its current parent.
    usb = isinstance(card, (o2n_card.WinMtpCard, o2n_card.GioCard))
    stage = dest + "/.o2n-staging" if usb else update + "/romfs-packed-staging"
    source, work = Path(source).resolve(), Path(work).resolve()
    if work == source or source in work.parents:
        raise Error("Choose a work folder outside the source RomFS.")
    local = isinstance(card, o2n_card.LocalCard)
    if local:
        root = Path(card.root).resolve()
        for name in (stage, final):
            mapped = Path(card.at(name))
            if mapped.resolve() != root.joinpath(*name.strip("/").split("/")):
                raise Error("Packed SD path contains a link or junction: " + name)
            if source == mapped.resolve() or source in mapped.resolve().parents or mapped.resolve() in source.parents:
                raise Error("The source RomFS and destination must be separate.")
    progress("Indexing original RomFS on PC", 0, 0)
    reuse = card.exists(final)
    if reuse:
        # No temporary data and no writes to an active image, including a damaged one.
        manifest = image.emit(source, None, version, None, progress=lambda n, t:
                              progress("Comparing original RomFS against existing image", n, t))
    else:
        work.mkdir(parents=True, exist_ok=True)
        expected = {"manifest.json", "ready"}

        def plan(total):
            sizes = [min(image.PART, total - start) for start in range(0, total, image.PART)]
            expected.update(str(i) for i in range(len(sizes)))
            partial = {card.part_of(stage + "/" + n).rsplit("/", 1)[-1] for n in expected}
            if local:
                staging = Path(card.at(stage))
                # Never open a previous partial file through a symlink, junction
                # or hard link. LocalCard.send truncates it on a mounted SD.
                if staging.exists():
                    for path in staging.iterdir():
                        if (path.is_symlink() or not path.is_file() or
                                path.resolve() != staging.resolve() / path.name or
                                path.stat().st_nlink > 1):
                            raise Error("Unsafe file in packed staging: " + path.name)
            if set(card.list(stage)) - expected - partial:
                raise Error("Unexpected files in packed staging. Preserve the staging folder and check it.")
            room(work, max(sizes), "PC work folder")
            if local:
                # Count parts already in staging toward space, never toward validation.
                needed = sum(size for i, size in enumerate(sizes)
                             if card.size(stage + "/" + str(i)) != size)
                if root.stat().st_dev == work.stat().st_dev:
                    needed += max(sizes)
                room(root, needed + 65536, "SD card")
            print("Packed RomFS: %d bytes, %d numbered parts" % (total, len(sizes)))

        def send(index, sha256):
            name = str(index)
            path = Path(tmp) / name
            size = path.stat().st_size
            with path.open("rb") as f:
                if o2n_card.file_sha256(f, 0, size) != sha256:
                    raise Error("Temporary RomFS part failed SHA-256: " + name)
            progress("Copying or verifying RomFS part " + name, 0, 0)
            card.put(str(path), stage + "/" + name, full=True)
            path.unlink()

        with tempfile.TemporaryDirectory(prefix=".romfs-build-", dir=work) as tmp:
            manifest = image.emit(source, Path(tmp), version, None, on_layout=plan, on_part=send,
                                  progress=lambda n, t: progress("Packing RomFS on PC", n, t))
        # Publishing may take a long time. Re-read the source without allocating
        # another part, including the bytes already sent early in the transfer.
        if image.emit(source, None, version, None, progress=lambda n, t:
                      progress("Rechecking original RomFS on PC", n, t)) != manifest:
            raise Error("Source RomFS changed during transfer. Keep it unchanged and retry.")
        card.put_bytes((json.dumps(manifest, indent=2) + "\n").encode("ascii"), stage + "/manifest.json")
        card.put_bytes(image.ready_marker(manifest), stage + "/ready")
        if set(card.list(stage)) != expected:
            raise Error("Packed staging incomplete or contains unexpected files.")
        card.mkdirs(dest)
        if card.exists(final):
            raise Error("Packed RomFS appeared during the copy. Not replacing it.")
        card.rename(stage, final)
    check_image(card, final, manifest, progress)
    return {"reused": reuse, "parts": len(manifest["parts"]), "bytes": manifest["size"],
            "files": manifest["files"]}
