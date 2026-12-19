"""Run the translator's raw memory helpers on software OpenGL.

Only synthetic Ampere LDG/STG and our test entry points run. Optionally compare
the emitted helper bodies to a build and use the C runtime's fixture table.
"""
import argparse
import gzip
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_mesh_wrap_gl import GL, ROOT

MASK = 0xffffffff
WINDOW = 1 << 32
A, B = 0x12fffff000, 0x1ffffff000
FIXTURE = [(A, 0x2000, 0), (B, 0x1000, WINDOW)]


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def translate(xlate, work):
    # MOV R2, 8; MOV R3, 1; LDG R0, [R2.64]; STG [R2.64+4], R0; EXIT.
    nb = 7 << 46
    code = [(0x802 | 2 << 16 | 8 << 32, nb | 15 << 8),
            (0x802 | 3 << 16 | 1 << 32, nb | 15 << 8),
            (0x381 | 2 << 24, 4 << 9 | 1 << 8),
            (0x386 | 2 << 24 | 4 << 40, nb | 4 << 9 | 1 << 8 | 1 << 52),
            (0x94d, nb | 7 << 23)]
    blob = work / 'synth.code'
    blob.write_bytes(b''.join(struct.pack('<QQ', lo | 7 << 12, hi) for lo, hi in code))
    jobs, host = work / 'jobs.json', work / 'host.json'
    jobs.write_text(json.dumps([dict(key='synth', stage='cs', code=str(blob), local=[1, 1, 1])]))
    host.write_text('{"QueryHostRawWindow":true}')
    subprocess.run(['dotnet', xlate, 'glsl', jobs, work, host], check=True)
    return helpers(work / 'synth.json')


def helpers(meta):
    info = json.loads(meta.read_text())
    if info.get('raw_window_abi') != 1:
        return {}
    raw = {sb['binding']: sb['cb_offset'] for sb in info['sbufs'] if sb['cb_slot'] == 255}
    require(sorted(raw.values()) == [0, 1, 2, 3], 'bad sentinel bindings')
    path = meta.with_suffix('.glsl')
    text = path.read_text() if path.is_file() else gzip.decompress(meta.with_suffix('.glsl.gz').read_bytes()).decode()
    # Use the actual binding declarations, not assumptions about the number of
    # ordinary SSBOs. Normalize only generated names for cross-stage comparison.
    names = {}
    for binding, name in re.findall(r'layout \(binding = (\d+), std430\) buffer \w+\s*'
                                    r'\{\s*uint data\[\];\s*\} (\w+);', text):
        if int(binding) in raw:
            names[name] = 's' + str(raw[int(binding)])
    require(len(names) == 4, 'bad buffer declarations')
    result = {}
    for match in re.finditer(r'^(?:int|void) (Load|Store)MultiRawWindow\([^\n]+\)\n\{.*?^\}', text, re.M | re.S):
        temps = {}
        body = re.sub(r'\btemp_\d+\b', lambda m: 't' + str(temps.setdefault(m[0], len(temps))), match[0])
        result[match[1]] = re.sub(r'\b\w+(?=\.data\[)', lambda m: names[m[0]], body)
    require(result, 'raw marker without helper')
    return result


def table(rows):
    data = [0] * 8
    for guest, size, host in rows:
        for field in (guest, guest + size, host - guest, 0):
            data.extend([field & MASK, field >> 32 & MASK])
    return data + [MASK, MASK, 0, 0, 0, 0, 0, 0] * (8191 - len(rows))


def fixture(runtime):
    base = table(FIXTURE)
    if runtime is not None:
        actual = list(struct.unpack('<65536I', runtime.read_bytes()))
        require(actual[:24] == base[:24] and all(x == MASK for x in actual[24::8] + actual[25::8]),
                'external table disagrees with 2-pool fixture')
        base = actual
    return base


def probe(gl, bodies, runtime):
    header = '#version 430\nlayout(local_size_x=1) in;\n' + ''.join(
        f'layout(binding={i}, std430) buffer B{i} {{ uint data[]; }} s{i};\n' for i in range(5))
    programs = {}
    for kind, call in [('Load', 's4.data[i+2]=uint(LoadMultiRawWindow(lo,hi));'),
                       ('Store', 'StoreMultiRawWindow(lo,hi,int(s4.data[i+2]));')]:
        programs[kind] = gl.compile(header + bodies[kind] + '''
void main() {
    uint i=3u*gl_GlobalInvocationID.x;
    int lo=int(s4.data[i]), hi=int(s4.data[i+1]);
    ''' + call + '\n}\n')

    def check(mapping, addresses, targets):
        # All misses are checked individually so an unreported miss cannot hide
        # behind another lane setting the same bit. All stores have distinct destinations.
        hit = targets is not None
        for kind, program in programs.items():
            windows = [[(w + 1) << 28 | i for i in range(8192)] for w in range(2)]
            buffers = [mapping, gl.buf([0xa0]), gl.buf(windows[0]), gl.buf(windows[1])]
            inputs = []
            for i, addr in enumerate(addresses):
                inputs.extend((addr & MASK, addr >> 32, 0xdead0000 + i))
            buffers.append(gl.buf(inputs))
            if hit:
                for i, addr in enumerate(targets):
                    w, word = addr >> 32, (addr & MASK) >> 2
                    if kind == 'Load':
                        inputs[3*i+2] = windows[w][word]
                    else:
                        windows[w][word] = inputs[3*i+2]
            elif kind == 'Load':
                inputs[2] = 0
            gl.run(program, {i: i for i in range(5)}, buffers, len(addresses))
            require(gl.read(buffers[1], 1) == [0xa0 if hit else 0xa1], f'{kind} fault bit at {addresses[0]:x}')
            require(gl.read(buffers[4], len(inputs)) == inputs, f'{kind} result at {addresses[0]:x}')
            for i, expected in enumerate(windows):
                require(gl.read(buffers[i+2], len(expected)) == expected, f'{kind} changed window {i}')

    mapping = gl.buf(fixture(runtime))
    offsets = [(A, 0), (A+4092, 4092), (A+4096, 4096), (A+8188, 8188),
               (B, WINDOW), (B+4092, WINDOW+4092)]
    check(mapping, *zip(*offsets))
    for address in [0, A-4, A+2, A+8192, B-4, B+4096, (1 << 64)-4]:
        check(mapping, [address], None)

    # Short guest range, misaligned output, last word outside the SSBO,
    # translated high bits beyond the second window, negative host offset.
    bad = [(A + i*16, size, host) for i, (size, host) in enumerate(
        [(3, 0), (4, 2), (4, MASK-3), (4, 2*WINDOW), (4, -4)])]
    mapping = gl.buf(table(bad))
    for guest, _, _ in bad:
        check(mapping, [guest], None)

    # Force every binary-search result, including entry 8191. Mix both windows.
    full = [(i*WINDOW + 0x80000000, 4, (i & 1)*WINDOW + i*4) for i in range(1, 8192)]
    check(gl.buf(table(full)), [g for g, _, _ in full], [h for _, _, h in full])
    print('Raw-window GL passed for both load and store, 8197 hits and 12 individual misses each.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--xlate', type=Path, default=ROOT / 'external/xlate/o2n_xlate.dll')
    parser.add_argument('--glsl', type=Path, help='Optional shbuild glsl/ directory with both helpers')
    parser.add_argument('--table', type=Path, help='Optional 262144-byte table for the two FIXTURE ranges')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        bodies = translate(args.xlate, Path(work))
    require(set(bodies) == {'Load', 'Store'}, 'synthetic translation did not emit both helpers')
    if args.glsl:
        seen = set()
        for meta in args.glsl.glob('*.json'):
            for kind, helper in helpers(meta).items():
                require(bodies[kind] == helper, f'helper mismatch in {meta.name}')
                seen.add(kind)
        require(seen == set(bodies), 'missing raw load or store in the supplied build')
        print('Both normalized GLSL helpers matched the supplied build.')
    gl = GL()
    try:
        probe(gl, bodies, args.table)
    finally:
        gl.close()


if __name__ == '__main__':
    main()
