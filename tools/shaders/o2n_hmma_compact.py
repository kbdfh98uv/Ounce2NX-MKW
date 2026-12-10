"""Opt-in experimental Maxwell HMMA helper compaction.

The generated helper comes from the public GenerateHmma16816F16 emitter.
Only the exact reviewed helper shape is accepted; no game shader code is
embedded here. Keep input/output shader files private. This is a compiler
experiment, not permission to activate the resulting modules in gameplay.
"""
import argparse
import gzip
import hashlib
import pathlib
import re
import struct
import subprocess
import sys

HELPER = re.compile(r'int dmsh_hmma16816_f16\([^\n]+\)\n\{.*?\n\}', re.S)
# Fingerprint of the public helper emitted by the reviewed portable translator.
# No game-specific instructions, input bindings or shader keys are included.
REFERENCE = '40c28dd3f7cfa42845dfb5bb2302e8f6633a9b451b4b1f8d98c2b7d6245b19fe'

BODY = '''{
    int g=int(uint(a0)>>2), t=a0&3;
    int ra=a1+g*8, rb=ra+64;
    int ca=a1+128+t*16, cb=ca+8;
    hmma_scratch[ra+t]=uint(a2);
    hmma_scratch[rb+t]=uint(a3);
    hmma_scratch[ra+t+4]=uint(a4);
    hmma_scratch[rb+t+4]=uint(a5);
    hmma_scratch[a1+128+g*8+t]=uint(a6);
    hmma_scratch[a1+128+g*8+t+4]=uint(a7);
    hmma_scratch[a1+192+g*4+t]=uint(a8);
    hmma_scratch[a1+192+(g+8)*4+t]=uint(a9);
    memoryBarrierShared();
    precise vec4 acc=vec4(unpackHalf2x16(uint(a8)),unpackHalf2x16(uint(a9)));
    // Every lane executes exactly 8 steps. The lane-relative induction
    // variable prevents Mesa's constant-loop expansion without a guest
    // resource, a new branch on guest data, or a changed accumulation order.
    for(int i=t;i<t+8;i++) {
        int k=i-t;
        precise vec2 al=unpackHalf2x16(hmma_scratch[ra+k]);
        precise vec2 ah=unpackHalf2x16(hmma_scratch[rb+k]);
        precise vec2 bl=unpackHalf2x16(hmma_scratch[ca+k]);
        precise vec2 bh=unpackHalf2x16(hmma_scratch[cb+k]);
        acc=fma(vec4(al.x,al.x,ah.x,ah.x),vec4(bl.x,bh.x,bl.x,bh.x),acc);
        acc=fma(vec4(al.y,al.y,ah.y,ah.y),vec4(bl.y,bh.y,bl.y,bh.y),acc);
    }
    memoryBarrierShared();
    a17=int(packHalf2x16(acc.zw));
    return int(packHalf2x16(acc.xy));
}'''


def rewrite(source):
    """Replace the one reviewed helper, fail closed on any other shape."""
    source = source.replace('\r\n', '\n')
    matches = list(HELPER.finditer(source))
    if len(matches) != 1:
        raise ValueError('expected exactly one HMMA helper definition')
    m = matches[0]
    if hashlib.sha256(m.group().encode()).hexdigest() != REFERENCE:
        raise ValueError('unreviewed HMMA helper body')
    outside = source[:m.start()] + source[m.end():]
    # Scratch must be dedicated to this helper. Keep the original size,
    # stores and fences; do not alias or repurpose it.
    decl = re.findall(r'\bshared\s+uint\s+hmma_scratch\s*\[\s*(\d+)\s*\]\s*;', outside)
    if (len(decl) != 1 or int(decl[0]) < 256
            or len(re.findall(r'\bhmma_scratch\b', outside)) != 1):
        raise ValueError('unreviewed HMMA scratch usage')
    if not re.search(r'\blayout\s*\([^)]*\blocal_size_x\b', outside):
        raise ValueError('expected compute shader')
    signature = m.group().split('\n{', 1)[0]
    return source[:m.start()] + signature + '\n' + BODY + source[m.end():]


def read(path):
    data = pathlib.Path(path).read_bytes()
    return (gzip.decompress(data) if data[:2] == b'\x1f\x8b' else data).decode('utf-8')


def dksh_info(path):
    d = pathlib.Path(path).read_bytes()
    if len(d) < 256:
        raise ValueError('short DKSH')
    magic, h, ctrl, code, at, count = struct.unpack_from('<6I', d)
    if (magic != 0x48534b44 or h != 24 or count != 1 or ctrl < 256
            or ctrl+code != len(d) or at < 24 or at+40 > ctrl):
        raise ValueError('invalid DKSH header')
    stage, entry, regs, _, _, scratch, x, y, z, shared = struct.unpack_from('<10I', d, at)
    if stage != 5 or entry >= code or not x or not y or not z:
        raise ValueError('invalid compute DKSH')
    return dict(bytes=len(d), registers=regs, scratch_per_warp=scratch,
                shared_bytes=shared, local_size=[x,y,z])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('input', type=pathlib.Path)
    p.add_argument('output', type=pathlib.Path, help='new private GLSL file')
    p.add_argument('--uam', type=pathlib.Path, help='optionally compile candidate DKSH')
    p.add_argument('--timeout', type=int, default=120)
    a = p.parse_args()
    dksh = a.output.with_suffix('.dksh')
    if a.output.exists() or a.uam and dksh.exists():
        print('HMMA candidate: refusing to overwrite a candidate', file=sys.stderr)
        return 1
    started_compile = False
    try:
        candidate = rewrite(read(a.input))
        with a.output.open('x', encoding='utf-8', newline='\n') as f:
            f.write(candidate)
        if a.uam:
            started_compile = True
            subprocess.run([str(a.uam.resolve()), '-s', 'comp', '-o', str(dksh),
                            str(a.output)], check=True, timeout=a.timeout)
            print(dksh_info(dksh))
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        if started_compile and dksh.exists():
            # Never leave a failed or malformed DKSH under its final name.
            dksh.unlink()
        print('HMMA candidate: FAIL:', exc, file=sys.stderr)
        return 1
    print('HMMA candidate only; no hardware or gameplay certification.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
