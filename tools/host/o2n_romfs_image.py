#!/usr/bin/env python3
"""Build standard raw RomFS in FAT32-safe parts; never include game data in git."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import struct
import tempfile

PART = 0xFFFF0000
NONE = 0xFFFFFFFF
MARKER = '.o2n-packed'


def align(n, a):
    return (n + a - 1) & -a


def buckets(n):
    if n < 3:
        return 3
    if n < 19:
        return n | 1
    while any(n % p == 0 for p in (2, 3, 5, 7, 11, 13, 17)):
        n += 1
    return n


def namehash(parent, name):
    h = parent ^ 123456789
    for b in name:
        h = (((h >> 5) | (h << 27)) & NONE) ^ b
    return h


def layout(dirs, files):
    """dirs: relative UTF-8 byte paths including b''; files: path -> size."""
    dirs, names = sorted(dirs), sorted(files)
    if not dirs or dirs[0] != b'' or len(set(dirs)) != len(dirs):
        raise ValueError('invalid directory inventory')
    if set(dirs).intersection(files):
        raise ValueError('file/directory collision')
    def offsets(paths, fixed):
        out, size = {}, 0
        for p in paths:
            if p and (len(p) > 767 or any(x in (b'', b'.', b'..') for x in p.split(b'/'))):
                raise ValueError('invalid RomFS path: %r' % p)
            p.decode('utf-8')
            out[p] = size
            size += fixed + align(len(p.rsplit(b'/', 1)[-1]), 4)
            if size >= NONE:
                raise ValueError('metadata offset overflow')
        return out, bytearray(size)
    do, dt = offsets(dirs, 24)
    fo, ft = offsets(names, 32)
    dh, fh = [NONE] * buckets(len(dirs)), [NONE] * buckets(len(names))
    children, firstfile, sibling = {}, {}, {}
    for p in reversed(dirs[1:]):
        par = p.rpartition(b'/')[0]
        sibling[p] = children.get(par, NONE)
        children[par] = do[p]
    for p in reversed(names):
        par = p.rpartition(b'/')[0]
        sibling[p] = firstfile.get(par, NONE)
        firstfile[par] = fo[p]
    for p in dirs:
        par, _, leaf = p.rpartition(b'/')
        parent = do[par]
        b = namehash(parent, leaf) % len(dh)
        struct.pack_into('<6I', dt, do[p], parent, sibling.get(p, NONE),
                         children.get(p, NONE), firstfile.get(p, NONE), dh[b], len(leaf))
        dt[do[p]+24:do[p]+24+len(leaf)] = leaf
        dh[b] = do[p]
    extents, pos = [], 0
    for p in names:
        par, _, leaf = p.rpartition(b'/')
        parent, size = do[par], files[p]
        pos = align(pos, 16)
        if not 0 <= size <= PART * 64 or pos + size > PART * 64:
            raise ValueError('image size overflow')
        b = namehash(parent, leaf) % len(fh)
        struct.pack_into('<IIQQII', ft, fo[p], parent, sibling[p], pos, size, fh[b], len(leaf))
        ft[fo[p]+32:fo[p]+32+len(leaf)] = leaf
        fh[b] = fo[p]
        extents.append((p, pos + 0x200, size))
        pos += size
    meta = (struct.pack('<%dI' % len(dh), *dh), dt,
            struct.pack('<%dI' % len(fh), *fh), ft)
    at = align(0x200 + pos, 4)
    header = [0x50]
    for table in meta:
        header += [at, len(table)]
        at += len(table)
    if at > PART * 64:
        raise ValueError('too many image parts')
    return struct.pack('<10Q', *header, 0x200), meta, extents, at


def inventory(root):
    dirs, files = [b''], {}
    def fail(error):
        raise error
    for base, ds, fs in os.walk(root, onerror=fail, followlinks=False):
        for n in ds + fs:
            p = Path(base) / n
            mode = p.lstat().st_mode
            rel = p.relative_to(root).as_posix().encode('utf-8')
            if n == MARKER or n.endswith('.o2n-parts') or stat.S_ISLNK(mode):
                raise ValueError('reserved or symbolic path: %s' % p)
            if stat.S_ISDIR(mode):
                dirs.append(rel)
            elif stat.S_ISREG(mode):
                files[rel] = p.stat().st_size
            else:
                raise ValueError('not a regular file: %s' % p)
    return dirs, files


class Writer:
    """A None destination hashes the canonical byte stream without storing another copy."""
    def __init__(self, directory, on_part=None):
        self.on_part = on_part
        self.directory, self.pos, self.parts = directory, 0, []
        self.file = None

    def write(self, data):
        view = memoryview(data)
        while view:
            if self.pos % PART == 0:
                self.finish_part()
                if self.directory is not None:
                    self.file = (self.directory / str(len(self.parts))).open('xb')
                self.parts.append({'size': 0, 'sha256': hashlib.sha256()})
            n = min(len(view), PART - self.pos % PART)
            if self.file is not None:
                self.file.write(view[:n])
            self.parts[-1]['sha256'].update(view[:n])
            self.parts[-1]['size'] += n
            self.pos += n
            view = view[n:]

    def pad(self, offset):
        if offset < self.pos or offset - self.pos > 0x200:
            raise ValueError('bad image padding')
        self.write(bytes(offset - self.pos))

    def finish_part(self):
        if self.file is not None:
            self.close()
            if self.on_part:
                self.on_part(len(self.parts) - 1, self.parts[-1]['sha256'].hexdigest())

    def close(self):
        if self.file is not None:
            self.file.close()
            self.file = None


def emit(root, directory, version, replacements, *, on_layout=None, on_part=None, progress=None):
    """Use the same layout, padding, payload order and part boundaries for build and audit."""
    dirs, files = inventory(root)
    replacements = replacements or {}
    for key, replacement in replacements.items():
        if key not in files or not stat.S_ISREG(replacement.lstat().st_mode):
            raise ValueError('invalid RomFS replacement')
        files[key] = replacement.stat().st_size
    header, meta, extents, total = layout(dirs, files)
    if on_layout:
        on_layout(total)
    w = Writer(directory, on_part)
    report_at = 0
    try:
        w.write(header)
        w.pad(0x200)
        for path, off, size in extents:
            w.pad(off)
            source = replacements.get(path, root / path.decode('utf-8'))
            with source.open('rb') as f:
                left = size
                while left:
                    data = f.read(min(left, 1 << 20))
                    if not data:
                        raise ValueError('source truncated: %r' % path)
                    w.write(data)
                    if progress and w.pos >= report_at:
                        progress(w.pos, total)
                        report_at = w.pos + (16 << 20)
                    left -= len(data)
                if f.read(1):
                    raise ValueError('source grew: %r' % path)
        w.pad(align(w.pos, 4))
        for table in meta:
            w.write(table)
        if w.pos != total:
            raise ValueError('image size mismatch')
        w.finish_part()
        if progress:
            progress(total, total)
        parts = [{'size': p['size'], 'sha256': p['sha256'].hexdigest()} for p in w.parts]
        return {'version': version, 'size': total, 'files': len(files),
                'directories': len(dirs), 'parts': parts}
    finally:
        w.close()


def ready_marker(manifest):
    return struct.pack('<8sIIQ', b'O2NRFS01', manifest['version'],
                       len(manifest['parts']), manifest['size'])


def build(root, output, version, *, replacements=None):
    """Build from original files plus optional, existing-path-only overrides."""
    root, output = root.resolve(), output.resolve()
    if not root.is_dir() or output.exists() or root in output.parents or output == root:
        raise ValueError('source must exist and output must be new, outside source')
    if not 0 <= version <= NONE:
        raise ValueError('invalid numeric version')
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix='.romfs-build-', dir=output.parent))
    try:
        manifest = emit(root, tmp, version, replacements)
        (tmp / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
        (tmp / 'ready').write_bytes(ready_marker(manifest))
        tmp.rename(output)
    finally:
        if tmp.exists():
            shutil.rmtree(tmp)
    print('%d files, %d directories, %d bytes, %d parts' %
          (manifest['files'], manifest['directories'], manifest['size'], len(manifest['parts'])))


def verify(directory, *, source=None):
    m = json.loads((directory / 'manifest.json').read_text())
    parts = m['parts']
    if not 1 <= len(parts) <= 64 or sum(p['size'] for p in parts) != m['size']:
        raise ValueError('bad manifest')
    if (directory / 'ready').read_bytes() != ready_marker(m):
        raise ValueError('ready marker mismatch')
    for i, p in enumerate(parts):
        if not 0 < p['size'] <= PART or (i < len(parts)-1 and p['size'] != PART):
            raise ValueError('invalid part size')
        h = hashlib.sha256()
        with (directory / str(i)).open('rb') as f:
            while data := f.read(1 << 20):
                h.update(data)
        if (directory / str(i)).stat().st_size != p['size'] or h.hexdigest() != p['sha256']:
            raise ValueError('part %d failed verification' % i)
    if source is not None:
        if not source.is_dir():
            raise ValueError('missing original RomFS source')
        expected = emit(source, None, m['version'], None)
        if any(m.get(key) != value for key, value in expected.items()):
            raise ValueError('packed RomFS differs from the selected source tree')
    print('Verified %d parts (%d bytes)' % (len(parts), m['size']))
    return m


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='command', required=True)
    b = sub.add_parser('build')
    b.add_argument('source', type=Path)
    b.add_argument('output', type=Path)
    b.add_argument('--version', type=int, required=True)
    v = sub.add_parser('verify')
    v.add_argument('directory', type=Path)
    v.add_argument('--source', type=Path, help='also compare with the original loose RomFS')
    a = ap.parse_args()
    if a.command == 'build':
        build(a.source, a.output, a.version)
    else:
        verify(a.directory, source=a.source)
