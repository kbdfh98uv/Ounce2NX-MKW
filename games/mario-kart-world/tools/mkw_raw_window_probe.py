"""Offline MKW 1.8.0 raw-window probe. Runs two pinned GLSL entry points
from a private build with synthetic buffers and a texture on software EGL.
Requires moderngl and OpenGL 4.5. No pack is created or modified.
"""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'tests/shaders'))
from verify_raw_window_gl import A, B, MASK, fixture, require

# Hash the full, uncompressed GLSL before execution. No guest code is embedded.
EXPECTED = {
    'vs': 'eb0a9e362aead51eae7f4d51bed5e22a3e5040fc4436278ee1ca0b4ce036a32f',
    'cs': '1d7e08ff09c870c10674f799f10bf7e76a658aac36b26f7ae66576b799e55018',
}


def sources(directory):
    result = {}
    for meta in directory.glob('*.json'):
        info = json.loads(meta.read_text())
        if info.get('raw_window_abi') != 1:
            continue
        stage = info['stage']
        require(stage in EXPECTED and stage not in result, 'unexpected raw shader')
        bindings = sorted((b['binding'], b['cb_slot'], b['cb_offset']) for b in info['sbufs'])
        ordinary = (0, 0, 68 if stage == 'vs' else 196)
        require(bindings == [ordinary] + [(1+i, 255, i) for i in range(4)], 'unexpected reflection')
        path = meta.with_suffix('.glsl')
        code = path.read_bytes() if path.is_file() else gzip.decompress(meta.with_suffix('.glsl.gz').read_bytes())
        code = code.replace(b'\r\n', b'\n')
        require(hashlib.sha256(code).hexdigest() == EXPECTED[stage], f'unrecognized {stage} translation')
        result[stage] = code.decode('utf-8')
    require(set(result) == set(EXPECTED), 'both raw GLSL jobs are required')
    return result


def pack(words):
    return struct.pack(f'<{len(words)}I', *words)


def run(ctx, mgl, glsl, mapping):
    print('OpenGL renderer', ctx.info['GL_RENDERER'])
    vs = ctx.program(vertex_shader=glsl['vs'])
    cs = ctx.compute_shader(glsl['cs'])
    vao = ctx.vertex_array(vs, [])
    ctx.simple_framebuffer((16, 16)).use()
    ctx.enable(mgl.RASTERIZER_DISCARD)
    ctx.buffer(bytes(32768)).bind_to_uniform_block(0)
    ctx.buffer(bytes(65536)).bind_to_uniform_block(1)
    tex = ctx.texture((16, 16), 4, dtype='f4')
    tex.use(0)
    initial = [[], mapping, [0xa0], list(range(0xabc00000, 0xabc00800)), list(range(0xabc01000, 0xabc01400))]
    buffers = [ctx.buffer(reserve=256)] + [ctx.buffer(pack(x)) for x in initial[1:]]
    for i, buf in enumerate(buffers):
        buf.bind_to_storage_buffer(i)

    def reset(params, miss):
        initial[0] = params + [0xfeedface] * (64 - len(params))
        for buf, values in zip(buffers, initial):
            buf.write(pack(values))
        expected = [x.copy() for x in initial]
        if miss:
            expected[2][0] |= 1
        return expected

    def check(stage, expected):
        ctx.memory_barrier()
        for i, (buf, values) in enumerate(zip(buffers, expected)):
            require(buf.read() == pack(values), f'{stage} unexpected data at binding {i}')
        require(ctx.error == 'GL_NO_ERROR', f'{stage} OpenGL error')

    # One record crosses a guest 4 GiB boundary. The final record ends exactly
    # at a pool boundary. On misses neither window may be modified.
    for pointers, miss in [([A, B, A+4088, B+4096-20], False), ([A+8192], True), ([B+2], True)]:
        expected = reset([x for p in pointers for x in (p & MASK, p >> 32)], miss)
        if not miss:
            for p in pointers:
                window, offset = (4, p-B) if p >= B else (3, p-A)
                expected[window][offset//4:offset//4+5] = [0, 1, 0, 0, 0]
        vao.render(mode=mgl.POINTS, vertices=len(pointers))
        check('vs', expected)

    # Exactly one lane reports an infinity, a NaN, or a finite value above
    # threshold. Start the output counter at one so record 1 does not overlap
    # the accumulator in the first word of record 0. Also test a full list.
    dispatches = 0
    for kind, sample in enumerate((0x7f800000, 0xffc00000, 0x3f800000)):
        pixels = [0] * (16 * 16 * 4)
        pixels[(7*16+5)*4] = sample
        tex.write(pack(pixels))
        for capacity in (1, 2):
            for address, value in [(A+4096, initial[3][1024]), (B, initial[4][0]), (B+4096, None), (A+2, None)]:
                base = address - (0xf000a000 + 4096 * kind)
                params = [0] * 28
                params[0] = params[kind+1] = 1
                params[4] = 0x3f000000  # threshold 0.5
                params[8:12] = [1]*4
                params[12] = capacity
                params[14:16] = [base & MASK, base >> 32]
                params[19:21] = [1, 7]
                expected = reset(params, value is None)
                expected[0][16+kind] = 1
                expected[0][19:21] = [2, 7 + (value or 0)]
                if capacity > 1:
                    expected[0][24:28] = [5, 7, kind, sample]
                cs.run(1, 1, 1)
                check('cs', expected)
                dispatches += 1
    print(f'Passed 3 vertex draws and {dispatches} compute dispatches. GLSL only.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('glsl', type=Path, help='private shbuild glsl/ directory')
    parser.add_argument('--table', type=Path, help='optional C mapper fixture from verify_raw_window_gl.py')
    args = parser.parse_args()
    glsl = sources(args.glsl)
    mapping = fixture(args.table)
    os.environ['LIBGL_ALWAYS_SOFTWARE'] = '1'
    import moderngl
    ctx = moderngl.create_standalone_context(require=450, backend='egl')
    try:
        run(ctx, moderngl, glsl, mapping)
    finally:
        ctx.release()


if __name__ == '__main__':
    main()
