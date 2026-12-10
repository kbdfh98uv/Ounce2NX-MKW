"""NVN2 agl BAHS reader and bounded SARC traversal.

BAHS record selection and variation pairing adapted from nxnative,
Copyright (c) 2026 seedds, MIT (LICENSE-nxnative.txt),
dm/gfx/tools/shader_split.py: bahs_shaders, bahs_binary_records, bahs_variations.
Only NVN2 is supported; preserve the caller's shader key and stage ABI.
"""
import bisect
import struct


def binary_records(d, region, offsets):
    if not offsets:
        return None
    arr = min(offsets) - 0x18
    if arr < 0x20:
        return None
    size, count = struct.unpack_from('<II', d, arr)
    end = arr + size
    strays = max(1, len(offsets) // 100)
    if end > region or size < 8 or not count or count > (size - 8) // 32 or count < len(offsets) - strays:
        return None
    at, records = arr + 8, []
    for _ in range(count):
        if at + 32 > end:
            return None
        n, kind = struct.unpack_from('<II', d, at)
        if not 32 <= n <= end - at:
            return None
        records.append((at + 16, kind))
        at += n
    if at != end or len(offsets - {a for a, _ in records}) > strays:
        return None
    return records, end


def variation_groups(d, region, records, at, *, include_masks=False):
    """Original record ranges; no stage pairing inferred from array order."""
    if at + 8 > region:
        return []
    size, count = struct.unpack_from('<II', d, at)
    end = at + size
    if end > region or size < 8 or not count or count > (size - 8) // 16:
        return []
    pos, bases, masks = at + 8, [], []
    for _ in range(count):
        if pos + 16 > end:
            return []
        n, _, mask, base = struct.unpack_from('<4I', d, pos)
        if not 16 <= n <= end - pos or base > len(records) or (bases and base < bases[-1]):
            return []
        bases.append(base)
        masks.append(mask)
        pos += n
    if pos != end:
        return []
    bases.append(len(records))
    result = [(i, lo, hi, records[lo:hi]) for i, (lo, hi) in enumerate(zip(bases, bases[1:]))]
    return [(*r, masks[r[0]]) for r in result] if include_masks else result


def variations(d, region, records, at):
    pairs = []
    for _, _, _, group in variation_groups(d, region, records, at):
        vs = [a for a, k in group if k == 0]
        ps = [a for a, k in group if k == 1]
        pairs.extend(zip(vs, ps))
    return pairs


def bahs(d, label, is_ctl, stage, *, groups=None):
    """Return descriptors, conventional pairs and diagnostic; optionally retain raw variation groups.

    Each group includes every original record (offset, raw kind), including
    records with no validated descriptor. Consumers must not silently pair
    around missing/unknown stages. The conventional return ABI is unchanged.
    """
    if len(d) < 12 or d[:4] != b'BAHS':
        raise ValueError('truncated BAHS header')
    if label.lower().split('#')[-1].endswith('.sharcfb') and struct.unpack_from('<I', d, 8)[0] == len(d) and b'\x34\x12\x76\x98' not in d:
        return [], [], 'BAHS reflection only'
    if len(d) < 0x20:
        raise ValueError('truncated BAHS header')
    size, region = struct.unpack_from('<II', d, 0x18)
    if region < 0x20 or region > len(d) or size > len(d) - region:
        raise ValueError('BAHS code region out of bounds')
    candidates = []
    for a in range(0x20, region - 15, 4):
        off, zero, nctl, rel = struct.unpack_from('<IIIi', d, a)
        c = a + rel
        if zero or off & 0xff or not 0x48 <= nctl < 0x10000 or c < 0 or c + nctl > region:
            continue
        if not is_ctl(d[c:c + 0x48]):
            continue
        n = struct.unpack_from('<I', d, c + 0x44)[0]
        if not n or off + n > size:
            continue
        ctl, code = d[c:c+nctl], d[region+off:region+off+n]
        if stage(ctl, code):
            candidates.append((a, c, ctl, code))
    # The upstream uses the 0x48-byte NVN2 key header, not a candidate's
    # potentially bogus descriptor length. In particular +0x38 may look
    # like another entry pointing at an unrelated program.
    starts = sorted({c for _, c, _, _ in candidates})
    def outside(a):
        i = bisect.bisect_right(starts, a) - 1
        return i < 0 or a >= starts[i] + 0x48
    candidates = [(a, ctl, code) for a, _, ctl, code in candidates if outside(a)]
    offsets = {a for a, _, _ in candidates}
    array = binary_records(d, region, offsets)
    if array is None:
        return candidates, [], 'BAHS unverified binary array' if candidates else 'BAHS no NVN2 descriptors'
    records, end = array
    if groups is not None:
        groups.extend(variation_groups(d, region, records, end, include_masks=True))
    offsets.intersection_update(a for a, _ in records)
    return [(a, ctl, code) for a, ctl, code in candidates if a in offsets], variations(d, region, records, end), None


def sarc_members(d):
    """Validate archive bounds before yielding (name, bytes)."""
    if len(d) < 0x14 or d[:4] != b'SARC':
        raise ValueError('truncated SARC header')
    order = {b'\xff\xfe': '<', b'\xfe\xff': '>'}.get(bytes(d[6:8]))
    if order is None:
        raise ValueError('invalid SARC BOM')
    header, _, size, data = struct.unpack_from(order + 'HHII', d, 4)
    if not 0x14 <= header <= size - 12 or size > len(d) or d[header:header+4] != b'SFAT':
        raise ValueError('invalid SARC header or SFAT')
    sfat, count = struct.unpack_from(order + 'HH', d, header + 4)
    table = header + sfat
    sfnt = table + 16 * count
    if sfat < 12 or sfnt + 8 > data or data > size or d[sfnt:sfnt+4] != b'SFNT':
        raise ValueError('invalid SARC tables')
    names = sfnt + struct.unpack_from(order + 'H', d, sfnt + 4)[0]
    if not sfnt + 8 <= names <= data:
        raise ValueError('invalid SARC names')
    members = []
    for i in range(count):
        _, attr, lo, hi = struct.unpack_from(order + 'IIII', d, table + 16*i)
        if not lo <= hi <= size - data:
            raise ValueError('SARC member outside data')
        name = str(i)
        if attr >> 24:
            start = names + (attr & 0xffffff)*4
            end = d.find(b'\0', start, data) if start < data else -1
            if end < 0:
                raise ValueError('invalid SARC member name')
            name = d[start:end].decode('utf-8', 'replace')
        members.append((name, data+lo, data+hi))
    for name, lo, hi in members:
        yield name, d[lo:hi]


def ndsr(d, is_ctl, stage):
    """Read a bounded NDSR descriptor table; return entries and adjacent VS/PS pairs.

    Adapted from nxnative dm/gfx/tools/shader_split.py: ndsr_shaders
    (Copyright (c) 2026 seedds, MIT, LICENSE-nxnative.txt). Try both known
    header layouts, walking 8-byte data slots and 16-byte shader records.
    Offsets are relative to the pack. Code size comes from the NVN2 control,
    not the tagged code descriptor. Never scan payloads as descriptors.
    """
    if len(d) < 0x10 or d[:4] != b'NDSR':
        raise ValueError('invalid NDSR header')

    def parse(start):
        at, limit = start, len(d)
        entries, pairs, pending = [], [], None
        while at < limit:
            if limit - at < 8:
                if any(d[at:limit]):
                    raise ValueError('truncated NDSR table')
                break
            c, cl = struct.unpack_from('<II', d, at)
            if not (c or cl):
                # A zero record terminates the table; tolerate a short zero
                # pad before the first payload, not a nonzero half record.
                if not any(d[at:min(at + 16, limit)]):
                    break
                raise ValueError('invalid NDSR zero record')
            if c < at + 8 or c > len(d):
                raise ValueError('NDSR payload offset outside pack')
            if c + 0x48 <= len(d) and is_ctl(d[c:c+0x48]):
                if at + 16 > min(limit, c):
                    raise ValueError('truncated NDSR shader record')
                k, _tag = struct.unpack_from('<II', d, at+8)
                nc = max(cl >> 4, 0x48)
                nk = struct.unpack_from('<I', d, c+0x44)[0]
                if (nc > len(d)-c or not nk or k < at+16 or k > len(d)
                        or nk > len(d)-k or not (c+nc <= k or k+nk <= c)):
                    raise ValueError('NDSR shader span outside pack or overlapping')
                limit = min(limit, c, k)
                ctl, code = d[c:c+nc], d[k:k+nk]
                st = stage(ctl, code)
                if not st:
                    raise ValueError('unknown NDSR shader stage')
                entries.append((at, ctl, code))
                if st == 'ps' and pending is not None:
                    pairs.append((pending, at))
                pending = at if st == 'vs' else None
                at += 16
            else:
                # MKW 1.8.0 agl_ndsr.pck has a pair of adjacent raw-data
                # descriptors (tags 9/a), preceding the compute records.
                # Treat them as opaque spans, not shaders. Require the pair,
                # contiguous payloads, and bounds; do not infer their meaning.
                if cl & 0xf == 9:
                    if at+16 > min(limit,c):
                        raise ValueError('truncated NDSR 9/a data pair')
                    c2, cl2 = struct.unpack_from('<II', d, at+8)
                    n1, n2 = cl >> 4, cl2 >> 4
                    if (cl2 & 0xf != 0xa or not n1 or not n2 or c < at+16
                            or n1 > len(d)-c or c2 != c+n1
                            or c2 > len(d) or n2 > len(d)-c2
                            or (c2+0x48 <= len(d) and is_ctl(d[c2:c2+0x48]))):
                        raise ValueError('invalid NDSR 9/a data pair')
                    limit = min(limit,c)
                    pending = None
                    at += 16
                    continue
                # Known constant-data tags 0xb and 0xc (e.g. 0x50c).
                # A broken shader pointer must not silently become a data slot.
                if cl & 0xf not in (0xb, 0xc) or not cl >> 4 or (cl >> 4) > len(d)-c:
                    raise ValueError('invalid NDSR data record or control pointer')
                limit = min(limit, c)
                at += 8
        return entries, pairs

    valid = []
    for start in (0x10, 0x14):
        if start > len(d):
            continue
        try:
            valid.append(parse(start))
        except ValueError:
            pass
    nonempty = [r for r in valid if r[0]]
    if len(nonempty) == 1:
        return nonempty[0]
    if len(nonempty) > 1:
        raise ValueError('ambiguous NDSR header layout')
    if valid:
        return [], []
    raise ValueError('no valid NDSR descriptor table')
