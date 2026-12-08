"""Private NVN2 mesh/task stage layout and output oracle (not a GPU backend).

Layout based on nxnative dm/gfx/tools/dmsh_meshstage.py (MIT, Copyright
2026 seedds, see LICENSE-nxnative.txt). No Metal spill policy is imported.
"""
import struct

MAX_SHARED = 48 * 1024  # provisional Maxwell workgroup limit, not a DKSH test
SHARED_OPS = {0x984, 0x388, 0x988, 0x38c, 0x98c, 0xf8c}


def align(n, a):
    return (n + a - 1) // a * a


def outputs(sph, primitive=False):
    if len(sph) < 0x80:
        raise ValueError('truncated SPH')
    fields = []
    if primitive:
        mask = sph[0x34] | ((sph[0x35] & 15) << 8)
        fields.extend(('system', b) for b in range(12) if mask & (1 << b))
        if sph[0x35] & 0xf0:
            raise ValueError('unexpected per-primitive position')
    else:
        if sph[0x35] & 8:
            fields.append(('point_size', 0))
        fields.extend(('position', b) for b in range(4) if sph[0x35] & (16 << b))
    for i in range(32):
        mask = (sph[0x36 + i//2] >> (4*(i%2))) & 15
        fields.extend(('generic', i, b) for b in range(4) if mask & (1 << b))
    return fields


def layout(ctl, code):
    """Byte offsets for existing Ryujinx QueryAmpereStageMemory contract.

    Report unsupported features explicitly; do not truncate or clamp. The
    shared allocation includes stage memory only; separate guest LDS/STS or
    translator-added scratch must be resolved before compilation/dispatch.
    """
    if len(ctl) < 0x5c or ctl[:8] != bytes.fromhex('34127698c9000000'):
        raise ValueError('invalid NVN2 stage control')
    kind = {6:'ts', 7:'ms'}.get(ctl[0x56])
    if kind is None:
        raise ValueError('not a mesh/task shader')
    ilen = struct.unpack_from('<I', ctl, 0x38)[0]
    c1, total = struct.unpack_from('<II', ctl, 0x40)
    if total != len(code) or not 0x80 <= ilen <= c1 <= total or ilen % 16:
        raise ValueError('invalid instruction/constant bounds')
    threads, payload = struct.unpack_from('<2H', ctl, 0x58)
    if not 1 <= threads <= 1024:
        raise ValueError('invalid workgroup size')
    problems = []
    if any(struct.unpack_from('<H', code, p)[0] & 0xfff in SHARED_OPS for p in range(0x80, ilen, 16)):
        problems.append('guest shared-memory instructions need separate storage')
    result = dict(stage=kind, local=[threads,1,1], payload_bytes=payload,
                  instruction_start=0x80, instruction_end=ilen, c1_start=c1, c1_end=total)
    if kind == 'ts':
        if payload < 8:
            problems.append('task payload lacks count word')
        result.update(stage_memory=[0,16,16,16+payload], shared=16+align(payload,4))
    else:
        if len(ctl) < 0x69:
            raise ValueError('truncated mesh control')
        extra = struct.unpack_from('<H',ctl,0x5c)[0]
        has_task, topology = bool(ctl[0x5e]), ctl[0x5f] or 3
        nv,np = struct.unpack_from('<2H',ctl,0x60)
        if topology not in (1,2,3) or not 1 <= nv <= 256 or not 1 <= np <= 256:
            raise ValueError('unsupported byte-index/count mesh shape')
        at = struct.unpack_from('<I',ctl,0x64)[0] if ctl[0x68] & 0x80 else 0
        if ctl[0x68] & 0x80 and (not at or at+0x80 > len(code)):
            raise ValueError('invalid per-primitive SPH span')
        vf = outputs(code[:0x80]); pf = outputs(code[at:at+0x80],True) if at else []
        if not all(('position', b) in vf for b in range(4)):
            problems.append('incomplete position output')
        if has_task and payload < 4:
            problems.append('mesh payload lacks child ID word')
        vb,pb = align(nv,32),align(np,32)
        out = 16+align(payload,16)
        primitive_base = out+vb*len(vf)*4
        soa = max(vb*len(vf)+pb*len(pf),32)*4
        prim = out+soa+align(extra,4)
        result.update(stage_memory=[0,16,out,prim], shared=prim+align(4+topology*pb,4),
                      vertex_fields=vf, primitive_fields=pf, primitive_base=primitive_base,
                      soa_bytes=soa, isbe_scratch_bytes=extra, topology=topology,
                      max_vertices=nv,max_primitives=np, has_task=has_task)
    if align(result['shared'],16) > MAX_SHARED:
        problems.append('stage memory exceeds provisional 48 KiB limit')
    result['blockers'] = problems
    return result


def decode_mesh(memory, info):
    """Decode completed stage memory into raw uint32 attributes and indices.

    Count is byte +3, then byte indices from +4. Do not clamp bad counts or
    indices. Primitive fields remain separate (future vertex expansion must
    preserve flat values, primitive ID, layer etc.).
    """
    if info['stage'] != 'ms' or len(memory) < info['shared']:
        raise ValueError('missing mesh stage memory')
    out, prim = info['stage_memory'][2:4]
    count = memory[prim+3]
    if count > info['max_primitives']:
        raise ValueError('primitive count exceeds shader limit')
    def read(base, fields, n):
        return tuple(struct.unpack_from('<I',memory,base+4*((n//32)*32*len(fields)+32*k+n%32))[0]
                     for k in range(len(fields)))
    vertices = [read(out, info['vertex_fields'],v) for v in range(info['max_vertices'])]
    primitives = [read(info['primitive_base'],info['primitive_fields'],p) for p in range(count)]
    indices = list(memory[prim+4:prim+4+count*info['topology']])
    if any(i >= info['max_vertices'] for i in indices):
        raise ValueError('mesh index outside vertex range')
    return vertices, primitives, indices


def expand_corners(vertices, primitives, indices, topology):
    """Reference corner expansion, preserving per-primitive attributes."""
    if topology not in (1,2,3) or len(indices) != len(primitives)*topology:
        raise ValueError('invalid corner count')
    if any(not 0 <= i < len(vertices) for i in indices):
        raise ValueError('invalid vertex index')
    return [(vertices[i], primitives[k//topology]) for k,i in enumerate(indices)]
