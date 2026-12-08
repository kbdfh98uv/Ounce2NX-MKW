"""Offline logical task/mesh resource contract. Not a DKSH pack.
Usage: python3 -I tools/shaders/o2n_mesh_binding.py REFLECT.json WRAP.json WRAP.comp NEW.bind
"""
import hashlib
import pathlib
import json
import re
import struct
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]/'host'))
import o2n_shpack as pack

# Shared with include/o2n/mesh_binding.h; record: kind, binding, source, 0, a, b.
BASE = {'ts': (6,0x670,16), 'ms': (7,0x770,8)}
AUX = ['params','payload','counts','map','args','vertices','primitives','indices','mesh_counts']
SUPPORT,C0,C1,C2,PUSH,UBO,SSBO,SCRATCH,TEX,IMG,C2WORD,C2PAIR,C2ID,C2IMM = range(14)
LIMITS = (6,16,32,8)  # Maxwell QMD has six user constant-buffer slots


def row_word(off):
    return off % 8 == 0 and (0x20 <= off < 0x120 or 0x120 <= off < 0x160 or 0x168 <= off < 0x968)


def compile_bindings(ref, wrap, source):
    st = ref.get('logical_stage')
    if st not in BASE or ref.get('stage') != 'cs' or not ref.get('body_only') or ref.get('notes') or wrap.get('schema') != 1 or wrap.get('stage') != st:
        raise ValueError('incompatible or blocked mesh reflection')
    if wrap.get('wrapper_sha256') and hashlib.sha256(source.encode()).hexdigest() != wrap['wrapper_sha256']:
        raise ValueError('wrapper source hash mismatch')
    stage, base, slots = BASE[st]
    if not ref.get('key') or not ref.get('original_key') or ref.get('key') != wrap.get('key') or ref.get('original_key') != wrap.get('original_key'):
        raise ValueError('shader identity mismatch')
    records = {}
    def add(kind, binding, src, a=0, b=0):
        if type(binding) is not int or not 0 <= binding < LIMITS[kind] or (kind,binding) in records:
            raise ValueError('binding collision or limit')
        if not all(type(x) is int and 0 <= x <= 65535 for x in (a,b)):
            raise ValueError('invalid resource operand')
        records[kind,binding] = (kind,binding,src,0,a,b)
    for c in ref['cbufs']:
        bank = c['slot']
        if bank in (0,1,2,24): add(0,c['binding'],{0:C0,1:C1,2:C2,24:PUSH}[bank])
        elif 3 <= bank < 19: add(0,c['binding'],UBO,bank-3)
        else: raise ValueError('unsupported constant bank')
    for b in ref['sbufs']:
        off = b['cb_offset']*4-base
        if b['cb_slot'] != 0 or off < 0 or off % 16 or off//16 >= slots:
            raise ValueError('unsupported logical-stage storage pointer')
        add(1,b['binding'],SSBO,off//16)
    for t in ref['textures']:
        n = max(1,t.get('array',1)); binding=t['binding']; h=t['handle']
        if n > 32 or binding < 0 or binding+n>32:
            raise ValueError('texture pool/array requires separate certification')
        slot=pack.slot_of(h,0x20,32) if t['cbuf_slot']<0 else None
        img=pack.slot_of(h,0x120,8) if t['cbuf_slot']<0 else None
        if slot is not None and slot+n<=32:
            for i in range(n): add(2,binding+i,TEX,slot+i)
        elif img is not None and n==1: add(2,binding,IMG,img)
        else:
            c=pack.c2_texture(t)
            if c is None or (n!=1 and c[0]!=0): raise ValueError('unsupported texture handle source')
            kind,to,so=c
            if not row_word(to) or (kind in (1,2) and not row_word(so)) or (kind==3 and so>=4096):
                raise ValueError('invalid bank 2 handle')
            for i in range(n):
                if not row_word(to+8*i): raise ValueError('invalid texture array span')
                add(2,binding+i,C2WORD+kind,to+8*i,so)
    for t in ref['images']:
        slot=pack.slot_of(t['handle'],0x120,8) if t['cbuf_slot']<0 else None
        if slot is None: raise ValueError('unsupported image handle source')
        add(3,t['binding'],IMG,slot)
    # Check the exact wrapped source: support is internal and may not appear in reflection.
    clean=re.sub(r'/\*.*?\*/|//[^\n]*','',source,flags=re.S)
    declared=set()
    for m in re.finditer(r'layout\s*\(([^)]*)\)\s*(?:(?:readonly|writeonly|coherent|restrict|volatile)\s+)*(uniform|buffer)\s+(\w+)\s*\{',clean):
        b=re.search(r'\bbinding\s*=\s*(\d+)\b',m[1]); kind=int(m[2]=='buffer')
        if not b: raise ValueError('missing explicit buffer binding')
        k=(kind,int(b[1]))
        if k in declared: raise ValueError('duplicate GLSL buffer binding')
        declared.add(k)
        if m[3] in ('_support_buffer','support_buffer','SupportBuffer'):
            if k!=(0,0): raise ValueError('unexpected support binding')
            add(0,0,SUPPORT)
    for name,b in wrap['bindings'].items():
        if name not in AUX: raise ValueError('unknown wrapper buffer')
        add(int(name!='params'),b,SCRATCH,AUX.index(name))
    if declared != {k for k in records if k[0]<2}:
        raise ValueError('unaccounted GLSL buffer declaration or reflection')
    handles=set()
    for m in re.finditer(r'layout\s*\(([^)]*)\)\s*(?:(?:readonly|writeonly|coherent|restrict|volatile)\s+)*uniform\s+([iu]?(?:sampler|image)\w*)\s+\w+\s*(?:\[\s*(\d+)\s*\])?\s*;',clean):
        b=re.search(r'\bbinding\s*=\s*(\d+)\b',m[1]); kind=3 if 'image' in m[2] else 2
        if not b: raise ValueError('missing explicit handle binding')
        n=int(m[3] or 1); start=int(b[1])
        if n<1 or start+n>LIMITS[kind]: raise ValueError('GLSL handle range exceeds limit')
        for i in range(n):
            k=(kind,start+i)
            if k in handles: raise ValueError('duplicate GLSL handle binding')
            handles.add(k)
    if handles != {k for k in records if k[0]>=2}:
        raise ValueError('unaccounted GLSL handle declaration or reflection')
    rows=[records[k] for k in sorted(records)]
    return b'O2NMRB01'+bytes((stage,len(rows),0,0))+b''.join(struct.pack('<4B2H',*r) for r in rows)


if __name__=='__main__':
    if len(sys.argv)!=5: sys.exit(__doc__)
    r,w,s,out=map(pathlib.Path,sys.argv[1:])
    data=compile_bindings(json.loads(r.read_text()),json.loads(w.read_text()),s.read_text())
    with out.open('xb') as f: f.write(data)
