"""Compare the two HMMA helpers and check private NDSR candidates.

No guest GLSL or DKSH is run. Only the fingerprinted, public translator
helper and our rewrite are inserted into a standalone compute harness.
"""
import argparse
import csv
import hashlib
import json
import math
import pathlib
import random
import re
import struct
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / 'tools/shaders')]
import o2n_hmma_compact as compact
import o2n_shbuild as build
from test_mesh_wrap_gl import GL


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def half(x):
    try:
        return struct.pack('<e', x)
    except OverflowError:
        return struct.pack('<e', math.copysign(math.inf, x))


def pair(x, y):
    return int.from_bytes(half(x) + half(y), 'little')


def matrices():
    # All K x K products, including off-diagonal pairs that must be zero.
    for i in range(16):
        for j in range(16):
            a = [(r+1) if k == i else 0 for r in range(16) for k in range(16)]
            b = [-(c+1) if k == j else 0 for c in range(8) for k in range(16)]
            yield a, b, [0]*128
    rng = random.Random(16816)
    for i in range(64):
        if i < 32:
            # Non-integral, modest products to observe rounding in long sums.
            x = [rng.randrange(-2048, 2048)/1024 for _ in range(512)]
        else:
            # Random finite binary16, including subnormals and half overflow
            # on the final pack. Exclude NaNs with unspecified payloads.
            x = [struct.unpack('<e', struct.pack('<H', rng.randrange(0x7c00)
                                                 | (rng.getrandbits(1) << 15)))[0]
                 for _ in range(512)]
        yield x[:256], x[256:384], x[384:]
    # Cancellation, ties to even, signed zero and subnormal boundary.
    for row, col, c in [([65504, 1, -65504], [65504, 1, 65504], 0),
                        ([2**-11], [1], 1), ([-0.0]*16, [1]*16, -0.0),
                        ([2**-24], [0.5], 2**-24)]:
        yield (row+[0]*(16-len(row)))*16, (col+[0]*(16-len(col)))*8, [c]*128


def provenance_tiles():
    # 4 * 512 consecutive integers are exactly representable in binary16.
    for w in range(4):
        tags = list(range(512*w, 512*(w+1)))
        yield tags[:256], tags[256:384], tags[384:]


def oracle(tiles, tags=False):
    """Plain row/column CPU reference, then lane packing by fragment."""
    inputs, expected = [], []
    for a, b, c in tiles:
        d = []
        for r in range(16):
            for col in range(8):
                acc = c[8*r+col]
                if tags:
                    d.append(-acc)  # terminal tag of this C element
                    continue
                for k in range(16):
                    # Finite half products fit exactly in binary32.
                    v = acc + a[16*r+k]*b[16*col+k]
                    acc = struct.unpack('<f', struct.pack('<f', v))[0]
                d.append(acc)
        abc = a+b+c
        tile = [pair(x,y) for x,y in zip(abc[::2], abc[1::2])]
        for lane in range(32):
            g, t = divmod(lane, 4)
            p = 8*g+t
            inputs.extend(tile[idx] for idx in (p, p+64, p+4, p+68, p+128, p+132,
                                                lane+192, lane+224))
            expected.extend(pair(d[p], d[p+1]) for p in (8*g+2*t, 8*g+2*t+64))
            expected.extend(tile[8*lane:8*lane+8])
    return inputs, expected


def tag_terms(gl, helper):
    """Trace all 16 ordered (A,B) operands of every FP32 accumulation."""
    # Each tile starts as [A:0..255, B:256..383, C:384..511] + 512*warp.
    # A token identifies its original C and the number of terms consumed.
    # A different warp, row, column, order or K pair poisons the chain.
    # The unique negative terminal tag allows no further terms.
    trace = """
float traceTerm(float a, float b, float acc) {
    int x=int(a), y=int(b), w=x>>9;
    int r=(x>>4)&15, col=(y>>4)&7, k=x&15;
    int start=w*512+384+r*8+col;
    if (a!=float(w*512+r*16+k) || b!=float(w*512+256+col*16+k)
            || acc!=float(start+2048*k)) return 0.0;
    return k==15 ? -float(start) : float(start+2048*(k+1));
}
vec4 traceTerm(vec4 a, vec4 b, vec4 acc) {
    return vec4(traceTerm(a.x,b.x,acc.x), traceTerm(a.y,b.y,acc.y),
                traceTerm(a.z,b.z,acc.z), traceTerm(a.w,b.w,acc.w));
}
"""
    traced = trace + helper.replace('fma(', 'traceTerm(')
    execute(gl, traced, *oracle(provenance_tiles(), tags=True))


def execute(gl, helper, inputs, expected):
    require(helper.count('memoryBarrierShared();') == 2, 'unexpected fences')
    # Software GL need not execute 32 adjacent invocations in lockstep.
    # All 128 threads enter the harness unconditionally. Never insert these
    # workgroup barriers into guest shaders with warp-conditional calls.
    helper = helper.replace('memoryBarrierShared();', 'memoryBarrierShared(); barrier();')
    shader = """#version 430 core
layout(local_size_x=128) in;
layout(std430,binding=0) readonly buffer Input { uint data[]; };
layout(std430,binding=1) writeonly buffer Output { uint result[]; };
shared uint hmma_scratch[1024];
""" + helper + """
void main() {
    int i=int(gl_LocalInvocationIndex), lane=i&31, base=(i>>5)*256;
    int id=int(gl_WorkGroupID.x)*128+i, off=id*8;
    int hi;
    int lo=dmsh_hmma16816_f16(lane,base,
        int(data[off]),int(data[off+1]),int(data[off+2]),int(data[off+3]),
        int(data[off+4]),int(data[off+5]),int(data[off+6]),int(data[off+7]),
        0,0,0,0,0,0,0,hi);
    result[id*10]=uint(lo);
    result[id*10+1]=uint(hi);
    barrier();
    for (int j=0;j<8;j++) result[id*10+2+j]=hmma_scratch[i*8+j];
}
"""
    require(len(inputs) % 1024 == 0 and len(expected)*8 == len(inputs)*10, 'incomplete tile')
    buffers = dict(src=gl.buf(inputs), dst=gl.buf([0xdeadbeef]*len(expected)))
    gl.run(gl.compile(shader), dict(src=0, dst=1), buffers, len(inputs)//1024)
    got = gl.read(buffers['dst'], len(expected))
    for pos, (x, y) in enumerate(zip(got, expected)):
        if x != y:
            raise AssertionError(f'tile {pos//320}, lane {pos//10%32}, slot {pos%10}: '
                                 f'got {x:08x}, expected {y:08x}')


CALL = ('dmsh_hmma16816_f16(int(gl_SubGroupInvocationARB), '
        'int(uint(int(gl_LocalInvocationID.x) + int(gl_LocalInvocationID.y) * 128 '
        '+ int(gl_LocalInvocationID.z) * 128) >> 5) << 8, ')


def checked_calls(source):
    """Recognize the reviewed straight-line, warp-uniform call shape only."""
    body = source[source.rindex('void main()'):]
    name = 'dmsh_hmma16816_f16('
    require(name in body and 'return;' not in body[:body.rindex(name)],
            'missing HMMA calls or early return')
    votes, stack = set(), []
    count = 0
    prev = ''
    for line in body.splitlines():
        line = line.strip()
        if line == '{':
            stack.append(prev)
        elif line == '}':
            stack.pop()
        elif name in line:
            guard = re.fullmatch(r'if \(!(temp_\d+)\)', stack[-1]) if len(stack) == 2 else None
            require(guard and guard[1] in votes, 'unreviewed warp guard')
            require(' = ' + CALL in line, 'unreviewed lane or warp offset')
            count += 1
        if ' = ' in line:
            dest, value = line.split(' = ', 1)
            votes.discard(dest)
            if len(stack) == 1 and value.startswith('allInvocationsARB('):
                votes.add(dest)
        prev = line
    require(not stack and count == body.count(name), 'unrecognized call layout')
    return count


def check_source(source, job):
    source = source.replace('\r\n', '\n')
    require(job['stage'] == 'cs' and job['local'] == [128,1,1] and
            'layout (local_size_x = 128, local_size_y = 1, local_size_z = 1) in;' in source,
            'unexpected local size')
    require('shared uint hmma_scratch[1024];' in source and job['shared'] % 4 == 0 and
            f"shared uint shared_memory[{job['shared']//4}];" in source, 'shared layout mismatch')
    out = compact.rewrite(source)
    before, after = compact.HELPER.search(source), compact.HELPER.search(out)
    require(source[:before.start()] == out[:after.start()] and
            source[before.end():] == out[after.end():] and
            before[0].splitlines()[0] == after[0].splitlines()[0], 'rewrite escaped helper')
    count = checked_calls(source)
    # Prototype, definition and every call in main.
    require(count+2 == source.count('dmsh_hmma16816_f16('), 'call outside main')
    return out, (before[0], after[0]), count


def check_module(root, key, rec, job, out, meta, uam):
    identity = dict(source_sha256=hashlib.sha256(out.encode()).hexdigest(),
                    uam=uam, maxreg=0)
    variant = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    name = f'{key}-{variant[:16]}.dksh'
    require(rec['status'] == 'candidate' and rec['file'] == name and
            all(rec[k] == v for k,v in identity.items()), 'candidate source or compiler mismatch')
    path = root / name
    dksh = path.read_bytes()
    info = compact.dksh_info(path, job['local'], job['shared'])
    require(info['scratch_per_warp'] <= build.shpack.SMALL_SCRATCH,
            'unexpected additional queue requirement')
    require(rec['module_sha256'] == hashlib.sha256(dksh).hexdigest() and
            all(rec[k] == v for k,v in info.items()), 'candidate bytes or resource metadata mismatch')
    require(meta['key'] == key and meta['stage'] == 'cs' and not meta.get('notes'),
            'unexpected translation metadata')
    blob, skip, drop = build.shpack.entry(meta, dksh)
    require(not skip and not drop and build.shpack.entry_dksh(blob) == dksh,
            'pack entry loses bindings or DKSH')
    return info


def audit(inventory, work, archive=None):
    with (inventory/'shaders.tsv').open(encoding='utf-8', newline='') as f:
        keys = [r['key'] for r in csv.DictReader(f, delimiter='\t')
                if r['stage'] == 'cs' and '#agl_ndsr.pck#NDSR@' in r['source']]
    require(len(keys) == len(set(keys)) == 30 and
            all(re.fullmatch('[a-f0-9]{16}', k) for k in keys), 'expected exactly 30 NDSR CS')
    root = (archive or work) / 'hmma-candidates'
    report = json.loads((root/'candidates.json').read_text())
    require(report['status'] == 'experimental_candidate_only' and
            set(report['shaders']) == set(keys), 'mismatched experimental candidate set')
    jobs = build.load_jobs(str(work))
    uam = json.loads((work/'tools.json').read_text())['uam']
    failures = {}
    with (root.parent/'failed.txt').open(encoding='utf-8', newline='') as f:
        for k, stage, status, detail in csv.reader(f, delimiter='\t'):
            limit = build.TGSI_LIMIT.search(detail)
            if stage == 'cs' and status == 'uam_failed' and limit:
                failures[k] = int(limit[1])
    pairs, modules = set(), []
    count = 0
    for key in keys:
        require(failures.get(key, 0) > 65472, 'missing original TGSI overflow')
        job = jobs[key]
        src = build.read_glsl(argparse.Namespace(work=str(work)), key)
        require(src, 'missing GLSL')
        if archive is None:
            memo = json.loads((work/'comp'/f'{key}.json').read_text())
            require(memo['glsl'] == hashlib.sha1(src).hexdigest() and memo['uam'] == uam and
                    memo['rc'] > 0 and memo['stage'] == 'cs' and
                    build.TGSI_LIMIT.search(memo['err']) and
                    int(build.TGSI_LIMIT.search(memo['err'])[1]) == failures[key],
                    'stale TGSI overflow memo')
        out, pair, calls = check_source(src.decode(), job)
        pairs.add(pair)
        count += calls
        meta = json.loads((work/'glsl'/f'{key}.json').read_text())
        modules.append(check_module(root, key, report['shaders'][key], job, out, meta, uam))
    require(len(pairs) == 1 and count == 6336, 'unexpected helpers or number of calls')
    print(f'{len(modules)} candidates, {count} warp-guarded calls, zero skipped/dropped bindings')
    for field in ('shared_bytes', 'registers', 'scratch_per_warp'):
        values = [m[field] for m in modules]
        print(field, min(values), max(values))
    return pairs.pop()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('inventory', type=pathlib.Path, help='private extract directory')
    p.add_argument('work', type=pathlib.Path, help='private o2n_shbuild work directory')
    p.add_argument('--archive', type=pathlib.Path,
                   help='compare against archived failed.txt and hmma-candidates/ instead of fresh memos')
    args = p.parse_args()
    helpers = audit(args.inventory, args.work, args.archive)
    inputs, expected = oracle(matrices())
    gl = GL()
    try:
        for name, helper in zip(('original', 'compact'), helpers):
            tag_terms(gl, helper)
            print(f'{name} verified 512 accumulator chains, 8192 ordered products')
            execute(gl, helper, inputs, expected)
            print(f'{name} matched CPU: {len(inputs)//256} tiles, '
                  f'{len(inputs)//2} FP16 results, {len(inputs)} shared words')
    finally:
        gl.close()


if __name__ == '__main__':
    main()
