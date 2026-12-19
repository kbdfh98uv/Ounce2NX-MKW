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
    sizes = re.findall(r'\blayout\s*\(\s*local_size_x\s*=\s*(\d+)'
                       r'(?:\s*,\s*local_size_y\s*=\s*(\d+))?'
                       r'(?:\s*,\s*local_size_z\s*=\s*(\d+))?\s*\)\s*in\s*;', outside)
    if len(sizes) != 1:
        raise ValueError('expected literal compute workgroup')
    x, y, z = (int(n or '1') for n in sizes[0])
    threads = x * y * z
    if not 0 < threads <= 1024 or z > 64 or threads % 32 or int(decl[0]) < threads * 8:
        raise ValueError('invalid workgroup or insufficient HMMA scratch')
    signature = m.group().split('\n{', 1)[0]
    return source[:m.start()] + signature + '\n' + BODY + source[m.end():]


def read(path):
    data = pathlib.Path(path).read_bytes()
    return (gzip.decompress(data) if data[:2] == b'\x1f\x8b' else data).decode('utf-8')


def dksh_info(path, local=None, guest_shared=0):
    """Check the binary, including storage for one 256-word tile per warp."""
    d = pathlib.Path(path).read_bytes()
    if len(d) < 256:
        raise ValueError('short DKSH')
    magic, h, ctrl, code, at, count = struct.unpack_from('<6I', d)
    if (magic != 0x48534b44 or h != 24 or count != 1 or ctrl < 256
            or ctrl % 256 or code % 256 or ctrl+code != len(d)
            or at < 24 or at % 4 or at+64 > ctrl):
        raise ValueError('invalid DKSH header')
    # UAM's DkshProgramHeader and DekoCompiler::GenerateHeaders.
    (stage, entry, regs, cb, cb_size, scratch, x, y, z, shared,
     pos, neg, stack, barriers) = struct.unpack_from('<14I', d, at)
    threads = x * y * z
    if (stage != 5 or not code or entry != 0 or not 4 <= regs <= 255
            or cb % 256 or cb + cb_size > code or (cb_size and not cb)
            or not 0 < threads <= 1024 or z > 64 or barriers > 16):
        raise ValueError('invalid compute DKSH')
    if (pos % 16 or neg or stack != 0x800 or scratch != pos * 32 + stack
            or scratch > 0x100000):  # BIG_SCRATCH_MAX in src/runtime/nvn_dk.c
        raise ValueError('invalid DKSH scratch per warp')
    if local is not None and [x, y, z] != list(local):
        raise ValueError('DKSH workgroup differs from compute control')
    # Conservative occupancy check for a Maxwell SM. A warp allocates
    # registers in groups of 256 and the helper needs 1 KiB of shared tiles.
    warps = (threads + 31) // 32
    # The four schedulers each have 16,384 registers. Use the same warp
    # granularity as o2n_shbuild.warps rather than pooling all registers.
    if threads % 32 or ((warps + 3) // 4) * ((regs + 7) // 8) * 256 > 16384:
        raise ValueError('invalid warp count or register budget for HMMA')
    if shared % 256 or guest_shared < 0 or not guest_shared + 1024 * warps <= shared <= 48 * 1024:
        raise ValueError('DKSH shared memory cannot hold guest data and HMMA tiles')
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
