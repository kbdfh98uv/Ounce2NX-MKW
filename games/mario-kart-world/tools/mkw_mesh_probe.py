"""MKW 1.8.0 private, offline task/mesh probe. Never writes or approves a pack."""
import argparse
from collections import Counter
import csv
import ctypes
import json
import math
import struct
from pathlib import Path
import re
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / directory) for directory in ('tools/host', 'tools/shaders', 'tests/shaders')]
import o2n_mesh_real_pack as rp
import o2n_mesh_pack as mp
import o2n_mesh_real as real
import o2n_mesh_direct_probe as direct

# Pin exact generated wrappers before inserting host-only barriers. The five
# boxes variants index different camera records. No input shader is published.
TASKS = {
    '92f066cd9e078f30fedeb75f91d7639f7530f41ade1351b7bf574351d24e26c0': 'boxes0',
    'c6efff372c69b4c48ccb8431c39055fa324915b58bc10d759edb3286c2e4b0bd': 'boxes1',
    '522e53913dca8e0bf45ddc78b250aa30ce5cb09ef16f2bdf422ffb317d31e0c6': 'boxes2',
    '0cd77dbf1f28613f53670f6651d93f44139c0d7ebc1c4e606657b5da5c9048f7': 'boxes3',
    'b4bc9bfef9e0009b1fd1cae74e0c33a6071ee8fc27af1852dba215ce7c9f1262': 'boxes4',
    '6728c1cb044655dce6da2ada7611e216dafe6ba2128ab1ce5e9960fb71190835': 'threshold',
    'f9f0544dfe73d119271ee7537e5765d0968240541b3b81a0a905e3889a157dbe': 'planes',
}
DIRECT = {
    '5c861d82e091bdc7133ff16e5b2ac4cfa487e4a200342f6c2ffc423af0d95275': 'disk',
    '2607ccb86bab4ac5f14e2ead5b85b9fda5d97a28373170175bbc236552ac25be': 'textured',
    'f1b27a77e26e3ac91cd38eaa30b431dc745d4b46658ddd19ec863f552a77c3ef': 'mirror',
    '3f1bf5c176b84716baf6128a15f4838222fb884e206c26acbb78e50eb34f9bf1': 'spiral',
    'fb9184c7c73ec61041755825fe12425fc47173c297fe19272ebbc5c2fe7954fc': 'rectangle',
    '0e0d92cc58180f0dbf7bc5c6f00fcc8b17e5e7180de031946a6a62108f2428cf': 'wire',
}
PLANES = {
    'ab568caf62401c0f1fe8491ba6caf45a38bea9f0c751c19d0e0ec9b5643c7a70',
    '2a8fcddbdde0aa939ec695a2339db38411927592fdbf246604bfb371c7bf46fb',
}
GRID = {
    '6e2fc1e4cc70113ed24b481240b4a4650482e0dbe19b063e2c6f96067ce7c484',
    '0bbb741360c0afd56a5409ac9e3dcc543b8dd0c4b2d6ee8478fe0aac55803afc',
    'af204cfbf5da628c8e6467fae4fe731ce1a88ea889185fa1213f601b73be2770',
    '6f2bd113e1a3c201451c573dbba976cfc57be084ef02db6c96aaaca6ad6c95b0',
    'f3c570f7a2f8ec2400416a34e88f3a1f7c579774647025602b942e0b5e2c2353',
}
GUARD = 0xdeadbeef
CASES = [(0, 32), (1, 1), (0x80000000, 32), (0x81a5a581, 23),
         (0xaaaaaaaa, 32), (0xffffffff, 32)]


def host_votes(source):
    """Model a single 32-lane ballot even on narrow software GL subgroups.

    For the pinned bodies alone, discards before the final votes have no
    intervening stores. Mark discarded lanes inactive, give them valid padded
    inputs and defer their returns until all lanes have completed the votes.
    """
    digest = mp.sha(source).hex()
    family = TASKS.get(digest) or DIRECT.get(digest)
    if digest in GRID:
        # Only used with the uniform, all-valid heightfield. Its first
        # ballot elects every lane, so there are no discarded lanes.
        family = 'grid'
    if family is None:
        raise ValueError('unreviewed host wrapper')
    src = source.decode()
    pre, body = src.split('void o2n_mw_body() {')
    before, after = body.rsplit('ballotARB(', 1)
    vote, after = after.split(').x;', 1)
    before += 'ballotARB(' + vote + ').x;'
    if family != 'grid':
        before = before.replace('return;', 'probe_live = false;')
    body = before + '\n    if (!probe_live) return;' + after
    body = body.replace('gl_SubGroupInvocationARB', 'gl_LocalInvocationIndex')
    body = body.replace('unpackUint2x32(gl_SubGroupLtMaskARB).x', '((1u << gl_LocalInvocationIndex) - 1u)')
    body = re.sub(r'unpackUint2x32\(ballotARB\((.*?)\)\)\.x', r'probe_vote(probe_live && (\1))', body)
    if 'ballotARB' in body or 'gl_SubGroup' in body:
        raise ValueError('unhandled subgroup operation')
    return family, pre + """
shared uint probe_mask;
uint probe_vote(bool selected) {
    if (gl_LocalInvocationIndex == 0u) probe_mask = 0u;
    barrier();
    if (selected) atomicOr(probe_mask, 1u << gl_LocalInvocationIndex);
    barrier();
    uint snapshot = probe_mask;
    barrier();
    return snapshot;
}
void o2n_mw_body() {
    bool probe_live = true;
""" + body


def fixture(family, mask, limit):
    """Return host buffer images and independent expected storage after task."""
    if family not in TASKS.values() or not (0 <= mask < 1 << 32 and 0 <= limit <= 32):
        raise ValueError('invalid fixture')
    boxes = family.startswith('boxes')
    first = 1 if boxes else 0
    lanes = [lane for lane in range(limit) if mask & (1 << lane)]
    payload = [0] * (352 if boxes else 64)
    payload[1] = len(lanes)
    bind = {0: [0] * 1024, 1: [1, first, 32, 32]}
    c3, c4 = [0] * 16384, [0] * 16384
    if boxes:
        # A centered projection of half-width 1 in just the selected record.
        # Bounds touching +1 survive, +2 does not. Prefix records are poison.
        c3[66] = 3
        base = 4 * (3 + int(family[-1]))
        c3[base:base+4] = list(map(float_word, (.25, 2, 0, 1)))
        c4[0] = first * 32 + limit
        bind.update({2: c3, 3: c4})
        a, b = [GUARD] * (64 * 12), [GUARD] * (64 * 2)
        for lane in range(32):
            i = lane + first * 32
            a[12*i:12*i+8] = [float_word(x) for cx in (-1.5, 1.5, -.5, .5) for x in (cx, lane/64)]
            low = 0x3f800000 if mask & (1 << lane) else 0x40000000
            a[12*i+8:12*i+12] = [low, 0, 0x40000000, 0]
            b[2*i:2*i+2] = [float_word(.5), float_word(lane+1)]
        for rank, lane in enumerate(lanes):
            i = lane + first * 32
            payload[4+10*rank:14+10*rank] = a[12*i:12*i+8] + b[2*i:2*i+2]
        storage = {0: a, 1: b}
    elif family == 'threshold':
        storage = {0: [5 if i in lanes else (4 if i % 2 else 0xffffffff) for i in range(32)]}
    else:
        # Disabled simulation branch, six zero clipping planes. Every live
        # record transfers its history and clears the previous value.
        c4[2] = limit * 32
        bind.update({2: c4, 3: c3})
        b = [0] * (32 * 16)
        for i in range(32):
            b[16*i+7] = 2 + i % 31 if mask & (1 << i) else 0
            b[16*i+10:16*i+12] = [float_word(1 + i), GUARD]
        storage = {0: [GUARD] * (1024 * 12), 1: b}
    expected = {slot: data.copy() for slot, data in storage.items()}
    if family == 'planes':
        for i in lanes:
            expected[1][16*i+10:16*i+12] = [0, float_word(1 + i)]
    if not boxes:
        payload[4:4+len(lanes)] = lanes
    return bind, storage, expected, payload


def check_words(label, actual, expected):
    if actual != expected:
        i = next((i for i, (a, b) in enumerate(zip(actual, expected)) if a != b),
                 min(len(actual), len(expected)))
        raise ValueError(f'{label} mismatch at word {i}: {actual[i:i+1]} != {expected[i:i+1]}')


def float_word(x):
    return struct.unpack('<I', struct.pack('<f', x))[0]


def geometry_expected(mask, limit):
    # Horizontal cubic Bezier with equally spaced controls is a line.
    # Each surviving task record becomes eight quads. Parameterization
    # and vertex order follow the reviewed output records.
    vertices, primitives, indices = [], [], []
    for lane in range(limit):
        if not mask & (1 << lane):
            continue
        for segment in range(8):
            v = len(vertices) // 6
            indices.extend(v + j for j in (0, 1, 2, 1, 3, 2))
            primitives.extend([float_word(lane + 1)] * 2)
            for corner in range(4):
                t = (segment + corner // 2) / 8
                side = corner % 2
                y = ((.5 if not side else -1) - lane/64) * .5
                vertices.extend([(-1.5 + 3*t) * .5, y, 0, 1, t, side])
    return vertices, primitives, indices


def grid_expected(mask, limit, width):
    """A 32x32 uniform heightfield, 32 tiles of 4x8 cells in row-major order."""
    vertices, indices = [], []
    for tile in range(limit):
        if not mask & (1 << tile):
            continue
        for lane in range(32):
            x = 4 * (tile // 4) + lane // 8
            y = 8 * (tile % 4) + lane % 8
            base = len(vertices) // width
            indices.extend(base + i for i in (0, 1, 2, 1, 3, 2))
            for corner in range(4):
                u, v = (x + corner // 2) / 32, (y + corner % 2) / 32
                vertices.extend([u, v, 0, 1, u, v])
                if width == 8:
                    vertices.append(0)
                if width > 6:
                    vertices.append(1)
    return vertices, [], indices


def run_geometry(gl, programs, buffers, camera, mask, limit):
    task_mesh, contract, prefix, scatter = programs
    nv, np = contract['vertices'], contract['primitives']
    width = contract['vertex_stride'] // 4
    primitive_mode = int(bool(contract['primitive_stride']))
    if primitive_mode:
        vertices, primitives, indices = geometry_expected(mask, limit)
    else:
        # Every tile is valid. The synthetic projection scales x,z by 1/64.
        # The texture window has zero extent, so no sample is expected.
        grid = [5, 0] * (33*33)
        gl.glBindBufferBase(0x90d2, 0, gl.buf(grid))
        camera = [0] * 16384
        camera[20] = camera[26] = float_word(1/64)
        camera[35] = float_word(1)
        vertices, primitives, indices = grid_expected(mask, limit, width)
    n = len(indices) // (np * 3)
    sizes = dict(vertices=32*nv*width, indices=32*np*3, mesh_counts=32,
                 prefix=32, output=32*np*3)
    if primitive_mode:
        sizes['primitives'] = 32*np
    for key, size in sizes.items():
        buffers[key] = gl.buf([GUARD] * (size+8))
    gl.glBindBufferBase(0x8a11, 1, gl.buf(camera))
    gl.run(task_mesh, contract['bindings'], buffers, indirect=buffers['args'])
    final = dict(params=gl.buf([32, 0, nv, np, 3, 1, primitive_mode, 0]), counts=buffers['mesh_counts'],
                 prefix=buffers['prefix'], args=buffers['args'], source=buffers['indices'],
                 output=buffers['output'])
    gl.run(prefix, dict(params=0, counts=0, prefix=1, args=4), final, 1)
    gl.run(scatter, dict(params=0, counts=0, prefix=1, source=2, output=3, args=4),
           final, indirect=buffers['args'])
    gl.glFinish()
    check_words('draw args', gl.read(buffers['args'], 24)[8:],
                [len(indices), 1, 0, 0, 0, 0, n, 0] + [GUARD]*8)
    results = dict(mesh_counts=[np]*n, indices=indices, prefix=list(range(0, len(indices), np*3)),
                   output=list(range(len(indices))) if primitive_mode else indices)
    if primitive_mode:
        results['primitives'] = primitives
    for key, expected in results.items():
        size = sizes[key] + 8
        check_words(key, gl.read(buffers[key], size), expected + [GUARD] * (size-len(expected)))
    actual = gl.read(buffers['vertices'], sizes['vertices']+8)
    check_words('vertex padding', actual[len(vertices):], [GUARD] * (len(actual)-len(vertices)))
    for i, expected in enumerate(vertices):
        value = struct.unpack('<f', struct.pack('<I', actual[i]))[0]
        tolerance = 2e-6 if primitive_mode and i % width < 2 else 0
        if not math.isclose(value, expected, rel_tol=0, abs_tol=tolerance):
            raise ValueError(f'vertex word {i}: {value} != {expected}')


def expired_segments(records, lanes):
    # The task saved the history of each active record. Make its segments
    # expire before the first subgroup vote, exercising the actual store
    # and the terminal segment bound without inventing geometry.
    before = [GUARD] * (32 * 32 * 12 + 8)
    for i in range(32 * 32):
        before[12*i+11] = float_word(.5)
    after = before.copy()
    for i in lanes:
        count = records[16*i+7]
        if not 2 <= count <= 32 or records[16*i+11] != float_word(1+i):
            raise ValueError("invalid history for expiry test")
        for j in range(count-1):
            after[12*(32*i+j)+11] = 0
    return before, after


def run_expiry(gl, program, buffers, history, records, payload):
    shader, contract, prefix, scatter = program
    n = payload[1]
    before, after = expired_segments(records, payload[4:4+n])
    segments = gl.buf(before)
    gl.glBindBufferBase(0x90d2, 0, history)
    gl.glBindBufferBase(0x90d2, 1, segments)
    sentinels = [GUARD] * 40
    # Allow even a faulty nonempty result to fit. Check every word.
    sizes = dict(vertices=32*256*contract['vertex_stride']//4,
                 primitives=32*192*contract['primitive_stride']//4,
                 indices=32*192*3, output=32*192*3)
    for k, size in sizes.items():
        buffers[k] = gl.buf([GUARD] * (size + 8))
    for k in ('mesh_counts', 'prefix'):
        buffers[k] = gl.buf(sentinels)
    gl.run(shader, contract['bindings'], buffers, indirect=buffers['args'])
    final = dict(params=gl.buf([32, 0, 256, 192, 3, 1, 1, 0]), counts=buffers['mesh_counts'],
                 prefix=buffers['prefix'], args=buffers['args'], source=buffers['indices'],
                 output=buffers['output'])
    gl.run(prefix, dict(params=0, counts=0, prefix=1, args=4), final, 1)
    gl.run(scatter, dict(params=0, counts=0, prefix=1, source=2, output=3, args=4),
           final, indirect=buffers['args'])
    gl.glFinish()
    check_words('expired segments', gl.read(segments, len(after)), after)
    check_words('unchanged history', gl.read(history, len(records)+8), records + [GUARD]*8)
    for k, size in sizes.items():
        check_words(k, gl.read(buffers[k], size + 8), [GUARD] * (size + 8))
    for k in ('mesh_counts', 'prefix'):
        check_words(k, gl.read(buffers[k], 40), [0]*n + sentinels[n:])
    check_words('empty draw', gl.read(buffers['args'], 24)[8:],
                [0, 1, 0, 0, 0, 0, n, 0] + [GUARD]*8)


def dispatch(gl, task, compact, family, contract, mask, limit, geometry=None):
    uniforms, storage, expected, payload = fixture(family, mask, limit)
    first = uniforms[1][1]
    n = payload[1]
    tail = [GUARD] * 8
    try:
        inputs = {slot: gl.buf(words + tail) for slot, words in storage.items()}
        for slot, buf in inputs.items():
            gl.glBindBufferBase(0x90d2, slot, buf)
        for slot, words in uniforms.items():
            gl.glBindBufferBase(0x8a11, slot, gl.buf(words))
        buffers = dict(params=gl.buf(uniforms[1]), counts=gl.buf([GUARD] + tail),
                       payload=gl.buf([GUARD] * len(payload) + tail),
                       map=gl.buf([GUARD] * 64 + tail), args=gl.buf([GUARD] * 16 + tail))
        gl.run(task, contract['bindings'], buffers, 1)
        gl.run(compact, dict(params=0, counts=0, map=1, args=2), buffers, 1)
        gl.glFinish()
        for slot, words in expected.items():
            check_words('storage', gl.read(inputs[slot], len(words)+8), words + tail)
        pairs = [word for rank in range(n) for word in (first, rank)]
        for key, data in [('counts', [n]), ('payload', payload), ('args', [max(1, n), 1, 1, n, 0]),
                          ('map', pairs + [GUARD] * (64 - len(pairs)))]:
            check_words(key, gl.read(buffers[key], len(data)+8), data + tail)
        for program in geometry or ():
            if family == 'planes':
                run_expiry(gl, program, buffers, inputs[1], expected[1], payload)
            else:
                run_geometry(gl, program, buffers, uniforms.get(2), mask, limit)
        if gl.glGetError():
            raise ValueError('OpenGL readback failed')
    finally:
        for b in gl.buffers:
            gl.glDeleteBuffers(1, ctypes.byref(b))
        gl.buffers.clear()


def check_census(rows, census):
    stages = {'ts', 'ms'}
    expected = Counter((r['stage'], r['key'], r['control_sha256'], len(r['occurrences'])) for r in rows)
    observed = Counter((r['stage'], r['key'], r['control_sha256'], int(r['records']))
                       for r in census if r['stage'] in stages)
    if (Counter(r['stage'] for r in rows) != {'ms': 19, 'ts': 7} or
            len({(r['stage'], r['key']) for r in rows}) != 26 or
            sum(len(r['occurrences']) for r in rows) != 54 or observed != expected):
        raise ValueError('unexpected task/mesh census or capture')


def checked_tuples(groups):
    # One digest of the ordered private inventory, including repeated BAHS
    # occurrences. A new game version needs an explicit review.
    tuples = [(r['task'], r['mesh'], r['pixel']) for r in groups if r['status'] == 'candidate']
    digest = mp.sha(json.dumps(tuples, separators=(',', ':')).encode()).hex()
    if len(groups) != 30 or digest != '4a54da37c93f5836e3f4a674f548e74fe7b3e88e5251187e915e9be2a847d3b4':
        raise ValueError('unexpected MKW 1.8.0 candidate inventory')
    return list(dict.fromkeys(tuples))


def audit(args, work):
    capture, translation = args.capture, args.translation
    mesh, pixels = capture / 'mesh', capture / 'pixels'
    tr = real.load(translation / 'translation.json')
    pairing = capture / 'pairing.json'
    if tr['capture_sha256'] != real.digest(pairing.read_bytes()):
        raise ValueError('capture/translation mismatch')
    tuples = checked_tuples(real.load(pairing)['groups'])
    inventory = real.load(mesh / 'mesh_inventory.json')['shaders']
    with args.census.open(encoding='utf-8') as file:
        check_census(inventory, csv.DictReader(file, delimiter='\t'))
    rows = {'-'.join((r['stage'], r['key'], r['raw_sha256'])): r for r in inventory}
    if {i for task, ms, _ in tuples for i in (task, ms) if i} != set(rows):
        raise ValueError('task or mesh missing from candidate inventory')

    # Compile the unmodified sources. Keep only the in-memory module metadata,
    # never call the pack writer or turn proposals into authorizations.
    builder = mp.Builder(args.uam, work)
    shaders = ROOT / 'src/runtime/shaders'
    for role, name, threads in ((mp.COMPACT, 'compact', 1), (mp.PREFIX, 'finalize_prefix', 32),
                                (mp.SCATTER, 'finalize_scatter', 32)):
        builder.add(role, (shaders / f'mesh_{name}.comp').read_bytes(), local=threads)
    tasks, contracts, fragments, meshes = {}, {}, {}, {}
    for ident, row in rows.items():
        rp.checked_translation(translation, tr, ident, 'mesh-body', 'mesh-glsl')
        src, contract, plan, c1 = mp.checked_wrapper(ident, mesh, translation / 'mesh-glsl',
                                                     translation / 'wrapped', rows)
        if mp.sha((mesh / row['control']).read_bytes()).hex() != row['control_sha256']:
            raise ValueError('capture control digest differs from census')
        role = mp.TASK if row['stage'] == 'ts' else mp.MESH
        builder.add(role, src, plan, c1, contract['local'][0], contract['shared_bytes'])
        contracts[ident] = contract
        if role == mp.TASK:
            family, host = host_votes(src)
            tasks[family] = (host, contract)
        elif contract['has_task'] and contract['payload_stride'] == 1408:
            meshes[ident] = src.decode()
        elif contract['has_task'] and mp.sha(src).hex() in PLANES:
            if (contract['vertices'], contract['primitives']) != (256, 192):
                raise ValueError('unsupported planes layout')
            meshes[ident] = src.decode().replace('gl_SubGroupInvocationARB', 'gl_LocalInvocationIndex')
        elif contract['has_task'] and contract['vertices'] == 128:
            family, meshes[ident] = host_votes(src)
            if family != 'grid':
                raise ValueError('unexpected grid shader')
    if set(tasks) != set(TASKS.values()):
        raise ValueError('missing or duplicate task family')

    paired = {}
    for task, ms, ps in tuples:
        if ms in meshes:
            family = TASKS[contracts[task]['wrapper_sha256']]
            paired.setdefault(family, {})[ms] = meshes[ms], contracts[ms]
        rp.wrap.pair_limits(contracts.get(task), contracts[ms], 32 if task else 1)
        if ps not in fragments:
            ctl = (pixels / (ps + '.ctl')).read_bytes()
            code = (pixels / (ps + '.code')).read_bytes()
            if real.stem_for('ps', ctl, code) != ps:
                raise ValueError('pixel capture mismatch')
            glsl, refl = rp.checked_translation(translation, tr, ps, 'glsl', 'pixel-glsl')
            if refl['key'] != ps or refl['stage'] != 'ps' or refl['program_stage'] != 'Fragment':
                raise ValueError('unexpected pixel reflection')
            key = ps.split('-')[1]
            entry = rp.compile_pixel(args.uam, work, key, glsl, refl)
            if args.conventional_pack and mp.pixel_entry(args.conventional_pack, int(key, 16)) != mp.sha(entry):
                raise ValueError('conventional fragment entry differs from fresh UAM output')
            fragments[ps] = (code, glsl.read_text(encoding='utf-8'))
        code, pixel = fragments[ps]
        sph = rp.sph.audit((mesh / (ms+'.ctl')).read_bytes(), (mesh / (ms+'.code')).read_bytes(), code)
        link = rp.sph.propose_link(sph, pixel)
        rp.sph.check_link(sph, link, pixel)
        vs, _ = rp.vertex.generate(contracts[ms], pixel, link)
        builder.add(mp.VERTEX, vs.encode())
    print(f'UAM modules={len(builder.modules)} max_shared={max(m["shared"] for m in builder.modules)} '
          f'tuples={len(tuples)} fragments={len(fragments)} '
          f'conventional={"matched" if args.conventional_pack else "unchecked"}')
    if {k: len(v) for k, v in paired.items()} != {**{f'boxes{i}': 1 for i in range(5)}, 'threshold': 6, 'planes': 2}:
        raise ValueError('missing paired geometry')
    return tasks, paired


def run_direct(gl, capture, translation):
    checks = 0
    for kind, entry, c1 in direct.select(capture, translation):
        family, source = host_votes(entry['wrapper'].encode())
        if family != kind:
            raise ValueError('wrong direct fixture')
        entry['kind'] = kind
        program = gl.compile(source)
        for quads in (1, 2, 32):
            result = direct.run_case(gl, program, entry, c1, quads)
            if result['count'] != 2*quads or any(i >= 4*quads for i in result['indices']):
                raise ValueError(f'{kind}: invalid direct geometry for {quads} quads')
            checks += 1
    print(f'Host direct mesh counts and index bounds, modeled ballots: {checks} cases passed')


def run_gl(tasks, paired, capture, translation):
    from test_mesh_wrap_gl import GL
    gl = GL()
    try:
        compact = gl.compile((ROOT / 'src/runtime/shaders/mesh_compact.comp').read_text())
        prefix = gl.compile((ROOT / 'src/runtime/shaders/mesh_finalize_prefix.comp').read_text())
        scatter = gl.compile((ROOT / 'src/runtime/shaders/mesh_finalize_scatter.comp').read_text())
        for family, (source, contract) in tasks.items():
            geometry = [(gl.compile(mesh), info, prefix, scatter)
                        for mesh, info in paired.get(family, {}).values()]
            task = gl.compile(source)
            for mask, limit in CASES:
                dispatch(gl, task, compact, family, contract, mask, limit, geometry)
        print(f'Host task + compact, modeled 32-lane ballots: {len(tasks)*len(CASES)} cases passed')
        print(f'Host task through mesh + indirect draw arguments: {sum(map(len, paired.values()))*len(CASES)} cases passed')
        run_direct(gl, capture, translation)
    finally:
        gl.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('capture', 'translation', 'census'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--uam', required=True, type=Path)
    parser.add_argument('--conventional-pack', type=Path)
    parser.add_argument('--gl', action='store_true', help='also check synthetic task inputs on software GL')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='mkw-mesh-') as tmp:
        tasks, paired = audit(args, Path(tmp))
    if args.gl:
        run_gl(tasks, paired, args.capture, args.translation)
    print('Offline probe only. No authorization, runtime activation or GPU certification.')


if __name__ == '__main__':
    main()
