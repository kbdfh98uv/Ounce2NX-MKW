"""Private, targeted mesh/task capture from a BAHS or (compressed) SARC.

Run: python3 -I tools/shaders/o2n_mesh_extract.py INPUT NEW_OUTPUT_DIR
Uses the normal extractor's BAHS reader, stage detection and runtime key.
Outputs original game data: keep outside Git. No executable shader pack.
"""
import hashlib
import json
import pathlib
import struct
import sys


def facts(st, ctl, code):
    """Raw fields from nxnative dmsh_meshstage.info, not a decoded shader ABI."""
    if len(ctl) < 0x5c or ctl[0x56] != {'ts': 6, 'ms': 7}[st]:
        raise ValueError('short or inconsistent mesh/task control')
    threads, payload = struct.unpack_from('<2H', ctl, 0x58)
    result = dict(threads=threads, payload_bytes=payload)
    if st == 'ms':
        if len(ctl) < 0x69:
            raise ValueError('short mesh control')
        shared = struct.unpack_from('<H', ctl, 0x5c)[0]
        max_v, max_p = struct.unpack_from('<2H', ctl, 0x60)
        at = struct.unpack_from('<I', ctl, 0x64)[0] if ctl[0x68] & 0x80 else 0
        result.update(isbe_shared_bytes=shared, has_task=bool(ctl[0x5e]), topology_raw=ctl[0x5f],
                      max_vertices=max_v, max_primitives=max_p, primitive_sph_offset=at,
                      primitive_sph_in_bounds=not at or at+0x80 <= len(code))
    return result


def capture(data, label, parser, emit, depth=0):
    """Walk known archive wrappers; emit validated BAHS records through a callback."""
    if depth > 8:
        raise ValueError('nested archive depth limit')
    magic = data[:4]
    if magic == b'BAHS':
        entries, _, note = parser.o2n_agl.bahs(data, label, parser.nvn2_ctl, parser.nvn2_stage)
        for a, ctl, code in entries:
            st = parser.nvn2_stage(ctl, code)
            if st in ('ts', 'ms'):
                emit(st, parser.shader_key(ctl, code), bytes(ctl), bytes(code),
                     '%s#BAHS@%#x' % (label, a), note)
    elif magic == b'SARC':
        for name, member in parser.o2n_agl.sarc_members(data):
            capture(member, label+'#'+name, parser, emit, depth+1)
    elif magic == parser.ZSTD_MAGIC:
        decoded = parser.zstd_decompress(data)
        if decoded is None:
            raise ValueError('Zstandard module unavailable')
        capture(decoded, label, parser, emit, depth+1)
    elif depth == 0:
        raise ValueError('expected BAHS, SARC or Zstandard wrapper')


class Inventory:
    def __init__(self, out):
        self.out = pathlib.Path(out)
        self.out.mkdir(parents=True, exist_ok=False)
        self.rows = {}

    def add(self, st, key, ctl, code, source, note):
        variant = hashlib.sha256(ctl[:0x30]+bytes(4)+ctl[0x34:]).hexdigest()
        digest = hashlib.sha256(ctl+code).hexdigest()
        ident = (st, key, variant, digest)
        if ident not in self.rows:
            stem = st+'-'+key+'-'+digest
            row = dict(stage=st, key=key, control_sha256=variant, raw_sha256=digest,
                       control=stem+'.ctl', code=stem+'.code', control_bytes=len(ctl), code_bytes=len(code),
                       occurrences=[])
            try:
                row['facts'] = facts(st, ctl, code)
            except ValueError as e:
                row['metadata_error'] = str(e)
            (self.out/row['control']).write_bytes(ctl)
            (self.out/row['code']).write_bytes(code)
            self.rows[ident] = row
        self.rows[ident]['occurrences'].append(dict(source=source, parser_note=note))

    def finish(self):
        rows = [self.rows[k] for k in sorted(self.rows)]
        report = dict(schema=1, records=sum(len(r['occurrences']) for r in rows),
                      unique_stage_keys=len({(r['stage'],r['key']) for r in rows}),
                      raw_variants=len(rows), shaders=rows)
        (self.out/'mesh_inventory.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
        return report


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    import o2n_shextract as parser
    src, out = map(pathlib.Path, sys.argv[1:])
    inventory = Inventory(out)
    capture(src.read_bytes(), src.name, parser, inventory.add)
    report = inventory.finish()
    print('mesh/task: %d records, %d stage/keys, %d raw variants' %
          (report['records'], report['unique_stage_keys'], report['raw_variants']))


if __name__ == '__main__':
    main()
