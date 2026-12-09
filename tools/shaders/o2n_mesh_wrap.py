"""Diagnostic NVN2 task/mesh GLSL wrappers, not installable shader packs.

Adapted in concept from nxnative dmsh_meshstage.py and mkw-recomp
sm86/translate/glsl/head.py (MIT). Uses bounded SSBOs, not device addresses.
Run: python3 -I tools/shaders/o2n_mesh_wrap.py BODY_DIR GLSL_DIR NEW_WRAP_DIR
"""
import hashlib
import json
import pathlib
import re
import sys

MAX_SHARED = 49152
MAX_TASKS = 256
MAX_CHILDREN = 32


def bindings(source, reflection, names):
    """Choose free bindings in the UAM compute ranges. Fail closed on ambiguity."""
    if any(x not in reflection for x in ('cbufs', 'sbufs')):
        raise ValueError('missing buffer reflection')
    used = {k: set() for k in ('uniform', 'buffer')}
    for name, kind in [('cbufs', 'uniform'), ('sbufs', 'buffer')]:
        for b in reflection[name]:
            v = b['binding']
            if type(v) is not int or not 0 <= v < 16:
                raise ValueError('binding outside supported buffer range')
            used[kind].add(v)
    # Check declarations too: internal support buffers need not be reflected.
    for m in re.finditer(r'layout\s*\(([^)]*)\)\s*(?:(?:readonly|writeonly|coherent|restrict|volatile)\s+)*(uniform|buffer)\s+\w+\s*\{', source):
        b = re.search(r'\bbinding\s*=\s*(\d+)\b', m[1])
        if not b:
            raise ValueError('buffer declaration without explicit binding')
        v = int(b[1])
        if not 0 <= v < 16:
            raise ValueError('declared buffer outside supported range')
        used[m[2]].add(v)
    free_u = [x for x in range(6) if x not in used['uniform']]
    free_s = [x for x in range(16) if x not in used['buffer']]
    if not free_u or len(free_s) < len(names):
        raise ValueError('insufficient free wrapper buffer bindings')
    return dict(params=free_u[0], **dict(zip(names, free_s)))


def strip_unused_c0(source, reflection):
    """Drop only the translator's exact orphan C0 declaration, never a read.

    Global-to-SSBO lowering can remove the last C0 load after GLSL binding
    allocation. The declaration remains although reflection no longer lists
    bank zero. Removing it before wrapper allocation recovers a QMD slot.
    """
    if any(c.get('slot') == 0 for c in reflection['cbufs']):
        return source
    clean = re.sub(r'/\*.*?\*/|//[^\n]*', '', source, flags=re.S)
    directive = re.compile(r'[ \t]*#[ \t]*(?:version[ \t]+[0-9]+(?:[ \t]+core)?|extension[ \t]+[A-Za-z0-9_]+[ \t]*:[ \t]*(?:enable|require|warn|disable)|pragma[ \t]+optionNV\(fastmath off\))[ \t]*')
    if '\\' in clean or any(line.lstrip().startswith('#') and not directive.fullmatch(line) for line in clean.splitlines()):
        return source
    pattern = re.compile(r'layout\s*\(\s*binding\s*=\s*1\s*,\s*std140\s*\)\s*uniform\s+_cp_c0\s*\{\s*precise\s+vec4\s+data\[4096\]\s*;\s*\}\s*cp_c0\s*;')
    matches = list(pattern.finditer(source))
    if (len(matches) == 1 and len(list(pattern.finditer(clean))) == 1 and
            len(re.findall(r'\bcp_c0\b', clean)) == 1 and len(re.findall(r'\b_cp_c0\b', clean)) == 1 and
            not any(c.get('binding') == 1 for c in reflection['cbufs'])):
        m = matches[0]
        return source[:m.start()] + source[m.end():]
    return source


def body_source(source, info):
    # Only the known Ryujinx GLSL compute source shape is accepted.
    clean = re.sub(r'/\*.*?\*/|//[^\n]*', '', source, flags=re.S)
    if re.search(r'\bo2n_mw_\w*', clean):
        raise ValueError('wrapper identifier collision')
    if re.search(r'\bgl_(?:WorkGroupID|GlobalInvocationID|NumWorkGroups)\b', clean):
        raise ValueError('physical grid builtins require logical-ID lowering')
    local = re.findall(r'layout\s*\(\s*local_size_x\s*=\s*(\d+)\s*,\s*local_size_y\s*=\s*(\d+)\s*,\s*local_size_z\s*=\s*(\d+)\s*\)\s*in\s*;', clean)
    if len(local) != 1 or list(map(int, local[0])) != info['local']:
        raise ValueError('unexpected compute local size')
    arrays = re.findall(r'\bshared\s+uint\s+(\w+)\s*\[\s*(\d+)\s*\]\s*;', clean)
    # No unaccounted arrays, scalars or unknown shared declarations.
    if len(re.findall(r'\bshared\b', clean)) != len(arrays):
        raise ValueError('unaccounted shared-memory declaration')
    sizes = dict((n,int(s)) for n,s in arrays)
    if len(sizes) != len(arrays) or sizes.get('shared_memory') != (info['shared']+15)//16*4:
        raise ValueError('unexpected ISBE shared-memory declaration')
    if sum(sizes.values())*4 > MAX_SHARED:
        raise ValueError('combined shared-memory budget exceeded')
    if len(re.findall(r'\bvoid\s+main\s*\(\s*\)\s*\{', clean)) != 1:
        raise ValueError('unexpected compute entry point')
    # Avoid renaming a commented-out function or a helper accidentally.
    matches = list(re.finditer(r'\bvoid\s+main\s*\(\s*\)\s*\{', source))
    if len(matches) != 1:
        raise ValueError('ambiguous source entry point')
    source = source[:matches[0].start()] + 'void o2n_mw_body() {' + source[matches[0].end():]
    return source, sizes['shared_memory'], sum(sizes.values())*4


def wrap(source, info, reflection):
    """Produce GLSL and a private binding/layout contract. No runtime activation."""
    if info.get('blockers') or info['stage'] not in ('ts','ms'):
        raise ValueError('blocked or invalid stage layout')
    if not reflection.get('body_only') or reflection.get('logical_stage') != info['stage'] or reflection.get('stage') != 'cs':
        raise ValueError('not an isolated translated mesh body')
    if reflection.get('notes'):
        raise ValueError('translator notes require review before wrapping')
    if info['local'][0] > 32 or info['local'][1:] != [1,1]:
        raise ValueError('only single-warp 1D mesh bodies supported for now')
    stage = info['stage']; pay = info['payload_bytes']
    if pay % 4 or (stage == 'ts' and pay < 8) or (stage == 'ms' and info['has_task'] and pay < 8):
        raise ValueError('unsupported payload word layout')
    source = strip_unused_c0(source, reflection)
    source, words, total_shared = body_source(source, info)
    if stage == 'ts':
        names = ['payload','counts']
    else:
        names = (['payload','map','args'] if info['has_task'] else []) + ['vertices'] + (['primitives'] if info['primitive_fields'] else []) + ['indices','mesh_counts']
    b = bindings(source, reflection, names)
    head = [f'layout(std140, binding = {b["params"]}) uniform O2nMeshParams {{ uint tasks, first_task, child_limit, capacity; }} o2n_mw_p;']
    for n in names:
        access = 'readonly' if stage == 'ms' and n in ('payload','map','args') else 'writeonly'
        ty = 'uvec2' if n == 'map' else 'uint'
        head.append(f'layout(std430, binding = {b[n]}) {access} buffer O2nMesh_{n} {{ {ty} d[]; }} o2n_mw_{n};')
    start = [
        'void main() {',
        '    uint g = gl_WorkGroupID.x, lane = gl_LocalInvocationIndex;',
        '    if (gl_WorkGroupID.y != 0u || gl_WorkGroupID.z != 0u) return;',
        '    if (o2n_mw_p.tasks > 256u || o2n_mw_p.child_limit == 0u || o2n_mw_p.child_limit > 32u ||',
        '        o2n_mw_p.capacity > 8192u || (o2n_mw_p.tasks != 0u && o2n_mw_p.first_task > 0xffffffffu - (o2n_mw_p.tasks - 1u))) return;',
    ]
    zero = [f'    for (uint i = lane; i < {words}u; i += gl_WorkGroupSize.x) shared_memory[i] = 0u;', '    barrier();']
    wg, inp, out, prim = [v//4 for v in info['stage_memory']]
    if stage == 'ts':
        start += ['    if (g >= o2n_mw_p.tasks) return;'] + zero + [
            f'    if (lane == 0u) shared_memory[{wg}u] = o2n_mw_p.first_task + g;',
            '    barrier();', '    o2n_mw_body();', '    barrier();',
            f'    for (uint i = lane; i < {pay//4}u; i += gl_WorkGroupSize.x) o2n_mw_payload.d[g * {pay//4}u + i] = shared_memory[{out}u + i];',
            f'    if (lane == 0u) o2n_mw_counts.d[g] = shared_memory[{out+1}u];', '}'
        ]
        contract = dict(payload_stride=pay)
    else:
        nv,np,top = [info[k] for k in ('max_vertices','max_primitives','topology')]
        vf,pf = info['vertex_fields'],info['primitive_fields']
        vs,ps = len(vf),len(pf)
        if not (1 <= nv <= 256 and 1 <= np <= 255 and top in (1,2,3) and vs >= 4):
            raise ValueError('unsupported mesh output shape')
        start += ['    if (g >= o2n_mw_p.capacity) return;']
        if info['has_task']:
            start += ['    if (o2n_mw_args.d[4] != 0u || g >= o2n_mw_args.d[3]) return;',
                      '    uvec2 id = o2n_mw_map.d[g];',
                      '    if (id.x < o2n_mw_p.first_task || id.x - o2n_mw_p.first_task >= o2n_mw_p.tasks || id.y >= o2n_mw_p.child_limit) {',
                      '        if (lane == 0u) o2n_mw_mesh_counts.d[g] = 0xffffffffu; return;', '    }',
                      '    uint task = id.x - o2n_mw_p.first_task, child = id.y;'] + zero + [
                      f'    for (uint i = lane; i < {pay//4}u; i += gl_WorkGroupSize.x) shared_memory[{inp}u + i] = o2n_mw_payload.d[task * {pay//4}u + i];',
                      '    barrier();', f'    if (lane == 0u) {{ shared_memory[{wg}u] = child; shared_memory[{inp}u] = child; }}']
        else:
            start += ['    if (g >= o2n_mw_p.tasks) return;'] + zero + [f'    if (lane == 0u) shared_memory[{wg}u] = o2n_mw_p.first_task + g;']
        start += ['    barrier();', '    o2n_mw_body();', '    barrier();',
                  f'    uint n = shared_memory[{prim}u] >> 24u;',
                  f'    bool valid = n <= {np}u;',
                  f'    for (uint i = 0u; valid && i < n * {top}u; ++i) {{',
                  f'        uint at = {prim*4+4}u + i;',
                  f'        valid = ((shared_memory[at >> 2u] >> ((at & 3u) * 8u)) & 255u) < {nv}u;', '    }',
                  '    if (lane == 0u) o2n_mw_mesh_counts.d[g] = valid ? n : 0xffffffffu;',
                  '    if (!valid || n == 0u) return;',
                  f'    for (uint v = lane; v < {nv}u; v += gl_WorkGroupSize.x) {{',
                  f'        for (uint c = 0u; c < {vs}u; ++c) o2n_mw_vertices.d[(g * {nv}u + v) * {vs}u + c] = shared_memory[{out}u + (v / 32u) * {vs*32}u + c * 32u + v % 32u];', '    }']
        if ps:
            start += [f'    for (uint p = lane; p < n; p += gl_WorkGroupSize.x) {{',
                      f'        for (uint c = 0u; c < {ps}u; ++c) o2n_mw_primitives.d[(g * {np}u + p) * {ps}u + c] = shared_memory[{info["primitive_base"]//4}u + (p / 32u) * {ps*32}u + c * 32u + p % 32u];', '    }']
        start += [f'    for (uint i = lane; i < n * {top}u; i += gl_WorkGroupSize.x) {{',
                  f'        uint at = {prim*4+4}u + i;',
                  f'        o2n_mw_indices.d[g * {np*top}u + i] = g * {nv}u + ((shared_memory[at >> 2u] >> ((at & 3u) * 8u)) & 255u);', '    }', '}']
        contract = dict(payload_stride=pay, has_task=info['has_task'], vertices=nv, primitives=np, topology=top,
                        vertex_stride=vs*4, primitive_stride=ps*4, vertex_fields=vf, primitive_fields=pf)
    contract.update(schema=1, stage=stage, bindings=b, shared_bytes=total_shared, local=info['local'],
                    body_only=False, experimental=True, runtime_ready=False)
    return source+'\n'+'\n'.join(head+start)+'\n',contract



def pair_limits(task, mesh, child_limit):
    """Produce the fields for O2nMeshLimits; explicit pairing, never inferred.

    The task and mesh must use an identical payload record stride. A direct
    mesh consumes one output slot per group. The caller must still choose
    the actual task/mesh pair from the original program bindings.
    """
    if mesh['stage'] != 'ms' or mesh['schema'] != 1:
        raise ValueError('invalid mesh contract')
    if type(child_limit) is not int or not 1 <= child_limit <= MAX_CHILDREN:
        raise ValueError('invalid child limit')
    if mesh['has_task']:
        if (not task or task['stage'] != 'ts' or task['schema'] != 1 or
                task['payload_stride'] != mesh['payload_stride']):
            raise ValueError('incompatible task/mesh payload contract')
    elif task is not None or child_limit != 1:
        raise ValueError('direct mesh requires one slot and no task')
    return dict(children=child_limit, payload_bytes=mesh['payload_stride'] if task else 0,
                vertices=mesh['vertices'], primitives=mesh['primitives'], topology=mesh['topology'],
                vertex_stride=mesh['vertex_stride'], primitive_stride=mesh['primitive_stride'])


def prepare(body_dir, glsl_dir, dst):
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    import o2n_mesh_binding as resource_binding
    body_dir, glsl_dir, dst = map(pathlib.Path,(body_dir,glsl_dir,dst))
    jobs = json.loads((body_dir/'jobs.json').read_text(encoding='utf-8'))
    layouts = {(x['stage'],x['key'],x['raw_sha256']):x['layout'] for x in json.loads((body_dir/'body_report.json').read_text(encoding='utf-8')) if 'layout' in x}
    dst.mkdir(parents=True,exist_ok=False)
    report=[]
    for job in jobs:
        stem = job['key']
        if not re.fullmatch(r'(?:ts|ms)-[0-9a-f]{16}-[0-9a-f]{64}',stem):
            raise ValueError('invalid body identifier')
        st,key,raw = stem.split('-')
        entry=dict(key=stem); report.append(entry)
        try:
            info=layouts[st,key,raw]
            refl=json.loads((glsl_dir/(stem+'.json')).read_text(encoding='utf-8'))
            if refl.get('key') != stem or refl.get('original_key') != key:
                raise ValueError('reflection identity mismatch')
            src=(glsl_dir/(stem+'.glsl')).read_text(encoding='utf-8')
            text,contract=wrap(src,info,refl)
            contract.update(key=stem,original_key=key,source_sha256=hashlib.sha256(src.encode()).hexdigest())
            contract['wrapper_sha256']=hashlib.sha256(text.encode()).hexdigest()
            # LF always: the wrapper's bytes are hashed and re-checked later,
            # and Windows text mode would otherwise store CRLF artifacts.
            (dst/(stem+'.comp')).write_text(text,encoding='utf-8',newline='\n')
            try:
                plan=resource_binding.compile_bindings(refl,contract,text)
                (dst/(stem+'.bind')).write_bytes(plan)
                contract['resource_binding_sha256']=hashlib.sha256(plan).hexdigest()
                entry['resource_binding']='planned'
            except (ValueError,KeyError,TypeError) as e:
                entry.update(resource_binding='blocked',binding_reason=str(e))
            (dst/(stem+'.json')).write_text(json.dumps(contract,indent=2)+'\n',encoding='utf-8')
            entry['status']='wrapped'
        except (ValueError,KeyError,OSError) as e:
            entry.update(status='blocked',reason=str(e))
    (dst/'wrapper_report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    return report


if __name__ == '__main__':
    if len(sys.argv)!=4: sys.exit(__doc__)
    result=prepare(*sys.argv[1:])
    print('wrapped %d/%d diagnostic bodies; NOT runtime-ready'% (sum(x['status']=='wrapped' for x in result),len(result)))
    sys.exit(0 if all(x['status']=='wrapped' for x in result) else 1)
