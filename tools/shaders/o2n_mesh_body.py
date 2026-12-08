"""Prepare private, experimental Ryujinx mesh-body jobs, NOT shader packs.

Usage: python3 -I tools/shaders/o2n_mesh_body.py CAPTURE_DIR NEW_BODY_DIR
Then run o2n_xlate.dll mesh-body BODY_DIR/jobs.json BODY_DIR/glsl.
The result still needs initialization, payload/output wrappers and bindings.
"""
import hashlib
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import o2n_mesh_isbe as isbe


def prepare(src, dst):
    src, dst = pathlib.Path(src), pathlib.Path(dst)
    rows = json.loads((src/'mesh_inventory.json').read_text(encoding='utf-8'))
    if rows.get('schema') != 1:
        raise ValueError('unsupported capture schema')
    dst.mkdir(parents=True, exist_ok=False)
    jobs, report = [], []
    seen = set()
    for row in rows['shaders']:
        stage, key, raw = row['stage'], row['key'], row['raw_sha256']
        if stage not in ('ms','ts') or not re.fullmatch('[0-9a-f]{16}',key) or not re.fullmatch('[0-9a-f]{64}',raw):
            raise ValueError('invalid capture identity')
        stem = stage+'-'+key+'-'+raw
        if stem in seen or row['control'] != stem+'.ctl' or row['code'] != stem+'.code':
            raise ValueError('duplicate or inconsistent capture name')
        seen.add(stem)
        ctl, code = (src/row['control']).read_bytes(), (src/row['code']).read_bytes()
        if hashlib.sha256(ctl+code).hexdigest() != raw or hashlib.sha256(ctl[:0x30]+bytes(4)+ctl[0x34:0x48]+code).hexdigest()[:16] != key:
            raise ValueError('capture hash mismatch')
        entry = dict(stage=stage, key=key, raw_sha256=raw)
        report.append(entry)
        try:
            info = isbe.layout(ctl, code)
            if info['stage'] != stage:
                raise ValueError('capture stage mismatch')
        except ValueError as e:
            entry['blockers'] = [str(e)]
            continue
        entry['layout'] = info
        entry['blockers'] = info['blockers']
        if info['blockers']:
            continue
        # The shader key here is an isolated diagnostic file identifier, NOT a
        # runtime key. Do not feed this output to o2n_shbuild or the packer.
        job = dict(key=stem, original_key=key, stage='cs', mesh_stage=stage,
                   code=str((dst/(stem+'.body')).resolve()), local=info['local'],
                   shared=isbe.align(info['shared'],16), stage_memory=info['stage_memory'])
        if stage == 'ms':
            job['stage_bank'] = 26  # existing emitter documents mesh/hull bank
        (dst/(stem+'.body')).write_bytes(code[info['instruction_start']:info['instruction_end']])
        if info['c1_start'] < info['c1_end']:
            job['c1'] = str((dst/(stem+'.c1')).resolve())
            (dst/(stem+'.c1')).write_bytes(code[info['c1_start']:info['c1_end']])
        jobs.append(job)
    (dst/'jobs.json').write_text(json.dumps(jobs,indent=2)+'\n',encoding='utf-8')
    (dst/'body_report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    return jobs, report


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    jobs, report = prepare(*sys.argv[1:])
    print('diagnostic mesh-body jobs: %d prepared, %d blocked; NOT shader packs' % (len(jobs),len(report)-len(jobs)))
