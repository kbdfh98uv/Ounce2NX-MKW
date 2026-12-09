"""Experimental vertex-pulling adapter. Explicit mesh/pixel linkage, no runtime activation.

Run: python3 -I tools/shaders/o2n_mesh_vertex.py MESH.json PIXEL.glsl LINK.json NEW_DIR
LINK schema 1: inputs [{location, generic, type, interpolation, components?}]. The original
program pairing and generic mapping must be supplied from verified evidence.
"""
import hashlib
import json
import pathlib
import re
import sys

INPUT = re.compile(r'^\s*layout\s*\(\s*location\s*=\s*(\d+)\s*\)\s*(?:(flat|smooth|noperspective)\s+)?in\s+(float|vec[234]|int|ivec[234]|uint|uvec[234])\s+(\w+)\s*;', re.M)


def pixel_inputs(source):
    clean = re.sub(r'/\*.*?\*/|//[^\n]*', '', source, flags=re.S)
    if re.search(r'\bgl_(?:PrimitiveID|Layer|ViewportIndex|ClipDistance|CullDistance|PointCoord|DrawID|ViewID\w*)\b', clean):
        raise ValueError('unsupported fragment system input')
    matches = list(INPUT.finditer(clean))
    rest = INPUT.sub('', clean)
    # Reject other interface declarations (arrays, component qualifiers,
    # interface blocks, implicit locations, centroid/sample). Function
    # parameter qualifiers are outside this restricted declaration grammar.
    if re.search(r'(?:^|[;{}\n])\s*(?:layout\s*\([^)]*\)\s*)?(?:(?:flat|smooth|noperspective|centroid|sample|patch|invariant|highp|mediump|lowp)\s+)*in\b', rest):
        raise ValueError('unsupported fragment input declaration')
    result = {int(m[1]): (m[3], m[2] or 'smooth', m[2] or '') for m in matches}
    if len(result) != len(matches):
        raise ValueError('duplicate fragment input location')
    return result


def pixel_read_components(source, location):
    """Conservative proof for a padded vector: every use is a literal swizzle.

    Reject whole-vector expressions, dynamic indexing, macros, and unfamiliar
    declaration/use syntax. Never infer that an unobserved source component
    can be zeroed unless the original IMAP also marks it inactive.
    """
    pixel_inputs(source)
    clean = re.sub(r'/\*.*?\*/|//[^\n]*', '', source, flags=re.S)
    directive = re.compile(r'[ \t]*#[ \t]*(?:version[ \t]+[0-9]+(?:[ \t]+core)?|extension[ \t]+[A-Za-z0-9_]+[ \t]*:[ \t]*(?:enable|require|warn|disable)|pragma[ \t]+optionNV\(fastmath off\))[ \t]*')
    if '\\' in clean or any(line.lstrip().startswith('#') and not directive.fullmatch(line) for line in clean.splitlines()):
        raise ValueError('preprocessor prevents sparse input proof')
    matches = [m for m in INPUT.finditer(clean) if int(m[1]) == location]
    if len(matches) != 1:
        raise ValueError('missing fragment input for sparse proof')
    m = matches[0]; name = m[4]; ty = m[3]
    width = int(ty[-1]) if ty[-1].isdigit() else 1
    rest = INPUT.sub('', clean)
    lanes = set()
    for use in re.finditer(r'\b'+re.escape(name)+r'\b', rest):
        if width == 1:
            lanes.add(0)
            continue
        sw = re.match(r'\s*\.\s*([xyzwrgbastpq]+)\b', rest[use.end():])
        if not sw or not 1 <= len(sw[1]) <= 4:
            raise ValueError('unproven sparse fragment input use')
        group = next((g for g in ('xyzw','rgba','stpq') if all(c in g for c in sw[1])), None)
        if group is None or any(group.index(c) >= width for c in sw[1]):
            raise ValueError('invalid fragment input swizzle')
        lanes.update(group.index(c) for c in sw[1])
    return lanes


def generate(mesh, pixel, link):
    if mesh.get('schema') != 1 or mesh.get('stage') != 'ms' or link.get('schema') != 1:
        raise ValueError('invalid mesh/link schema')
    nv, np, top = (mesh[k] for k in ('vertices', 'primitives', 'topology'))
    vf, pf = (list(map(tuple, mesh[k])) for k in ('vertex_fields', 'primitive_fields'))
    if not (1 <= nv <= 256 and 1 <= np <= 255 and top in (1,2,3)):
        raise ValueError('unsupported mesh bounds')
    if mesh['vertex_stride'] != len(vf)*4 or mesh['primitive_stride'] != len(pf)*4:
        raise ValueError('invalid attribute stride')
    if len(set(vf)) != len(vf) or len(set(pf)) != len(pf):
        raise ValueError('duplicate mesh field')
    if any(f[0] != 'generic' for f in pf) or any(f[0] not in ('position','generic') for f in vf):
        raise ValueError('unsupported mesh system output')
    if top == 1:
        raise ValueError('point-size semantics not certified')
    if not all(('position', i) in vf for i in range(4)):
        raise ValueError('missing position component')
    expected = pixel_inputs(pixel)
    rows = link['inputs']; locations = [r['location'] for r in rows]
    if len(set(locations)) != len(rows) or set(locations) != set(expected):
        raise ValueError('link must cover every fragment input exactly once')
    declarations, assignments = [], []
    used_primitive = False
    for r in sorted(rows, key=lambda r:r['location']):
        loc, generic, ty, interp = (r[k] for k in ('location','generic','type','interpolation'))
        if type(loc) is not int or type(generic) is not int or not 0 <= loc < 32 or not 0 <= generic < 32 or expected[loc][:2] != (ty,interp):
            raise ValueError('fragment input type/location/interpolation mismatch')
        width = int(ty[-1]) if ty[-1].isdigit() else 1
        integer = ty in ('int','uint') or ty.startswith(('ivec','uvec'))
        if integer and interp != 'flat':
            raise ValueError('integer varying must be flat')
        active = r.get('components', list(range(width)))
        if not isinstance(active,list) or not active or any(type(c) is not int or not 0 <= c < width for c in active) or active != sorted(set(active)):
            raise ValueError('invalid sparse component mask')
        if active != list(range(width)) and not pixel_read_components(pixel,loc) <= set(active):
            raise ValueError('fragment reads inactive component')
        values = []; sources = set()
        for c in range(width):
            if c not in active:
                values.append(('0' if ty=='int' or ty.startswith('ivec') else '0u') if integer else '0.0')
                continue
            f = ('generic',generic,c)
            if (f in vf) == (f in pf):
                raise ValueError('missing or ambiguous mesh varying component')
            primitive = f in pf; sources.add(primitive)
            if primitive and interp != 'flat':
                raise ValueError('primitive varying must be flat')
            at = (pf if primitive else vf).index(f)
            val = f'o2n_p.d[pi * {len(pf)}u + {at}u]' if primitive else f'o2n_v.d[vi * {len(vf)}u + {at}u]'
            if not integer: val = f'uintBitsToFloat({val})'
            elif ty == 'int' or ty.startswith('ivec'): val = f'int({val})'
            values.append(val)
        if len(sources) != 1:
            raise ValueError('mixed vertex/primitive varying unsupported')
        used_primitive |= True in sources
        qualifier = expected[loc][2]
        prefix = qualifier + ' ' if qualifier else ''
        declarations.append(f'layout(location = {loc}) {prefix}out {ty} o2n_out{loc};')
        assignments.append(f'    o2n_out{loc} = {ty}({", ".join(values)});')
    # If no fragment input consumes primitive data, direct vertex indices
    # remain valid; no corner indirection or primitive reads are necessary.
    b = {'vertices':0}
    if used_primitive: b.update(source_indices=1, primitives=2)
    head = ['#version 430', 'layout(std430, binding = 0) readonly buffer Vertices { uint d[]; } o2n_v;']
    if used_primitive:
        head += ['layout(std430, binding = 1) readonly buffer SourceIndices { uint d[]; } o2n_i;',
                 'layout(std430, binding = 2) readonly buffer Primitives { uint d[]; } o2n_p;']
    main = ['void main() {', '    uint vi = uint(gl_VertexID);']
    if used_primitive:
        main += [f'    uint pi = vi / {top}u;', '    vi = o2n_i.d[vi];']
    pos = ', '.join(f'uintBitsToFloat(o2n_v.d[vi * {len(vf)}u + {vf.index(("position",c))}u])' for c in range(4))
    main += [f'    gl_Position = vec4({pos});'] + assignments + ['}']
    contract = dict(schema=1, stage='vs', primitive_mode=int(used_primitive), bindings=b,
                    topology=top, vertices=nv, primitives=np, vertex_stride=mesh['vertex_stride'],
                    primitive_stride=mesh['primitive_stride'], inputs=rows, runtime_ready=False,
                    pixel_sha256=hashlib.sha256(pixel.encode()).hexdigest())
    return '\n'.join(head+declarations+main)+'\n', contract


def main():
    if len(sys.argv)!=5: sys.exit(__doc__)
    mesh,pixel,link,dst=map(pathlib.Path,sys.argv[1:])
    text,contract=generate(json.loads(mesh.read_text()),pixel.read_text(),json.loads(link.read_text()))
    contract['mesh_contract_sha256']=hashlib.sha256(mesh.read_bytes()).hexdigest()
    dst.mkdir(parents=True,exist_ok=False)
    (dst/'adapter.vert').write_text(text)
    (dst/'adapter.json').write_text(json.dumps(contract,indent=2)+'\n')

if __name__=='__main__': main()
