"""Private direct-mesh differential probe. No production changes or certification.
Run from the repository root:
 python tools/host/o2n_mesh_direct_probe.py private/mkw-mesh-capture private/mkw-mesh-translation --out private/direct-probe.json
Add --gl on Linux with EGL/OpenGL 4.3 (existing host test backend).
The report contains original-derived shader text and must stay private.
"""
import argparse
import hashlib
import json
import pathlib
import struct
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'tools/host'), str(ROOT/'tools/shaders'), str(ROOT/'tests/shaders')]
import o2n_mesh_pack as mp
import o2n_mesh_real as real
import o2n_mesh_real_pack as rp
import o2n_mesh_isbe as isbe

KEYS = {
    'disk': ('0f972afb8a9dbd9a', '0d3f740b523e35b0'),
    'textured': ('11ed01f0618a65a3', '3cafb02cdf0d87fb'),
    'mirror': ('57af4ebe249f4430', 'dcb0504c844f1ecc'),
    'spiral': ('996c06d62b780087', '1f9ce64197c4f9d8'),
    'rectangle': ('b6d76b6fc9dc926f', 'dcb0504c844f1ecc'),
    'wire': ('fdcf5eb87d73759f', 'd08d7ebf0fd29511'),
}
SENTINEL = 0xdeadbeef
def bits(x):
    return struct.unpack('<I', struct.pack('<f', x))[0]

def rect(n, i, square):
    if n == 1:
        return 16,16,48,48
    if n == 2:
        return 8+32*i,24,24+32*i,40
    if n == 32:
        y = 6+16*(i//8) if square else 2+16*(i//8)
        return 2+8*(i%8),y,6+8*(i%8),y+(4 if square else 12)
    raise ValueError('invalid fixture count')

def inputs(kind, n, perturb=None):
    # Same synthetic words and sizes as mesh_real_geometry/squares.h and
    # fill_static(). Never substitute these for actual NVN resources.
    c = [[0]*16384 for _ in range(3)]
    support = [0]*1024
    for i in range(73):
        support[48+4*i] = bits(1)
    support[36:44] = list(map(bits,(2/64,2/64,1,0,64,64,1,0)))
    ss = [0]*(1<<20)
    square = kind not in ('rectangle','mirror')
    if square:
        c[0][:4] = [bits(.5),bits(1),0,bits(2)]
        c[2][{'disk':0,'textured':1,'spiral':2,'wire':4}[kind]] = n
    else:
        c[0][0] = n
    for i in range(n):
        x0,y0,x1,y1 = rect(n,i,square)
        x0,x1 = x0/32-1,x1/32-1
        y0,y1 = (1-y1/32,1-y0/32) if square else (y0/32-1,y1/32-1)
        if not square:
            if kind=='mirror':
                x0,x1=-x0,-x1
            rec=[x0,y0,x1,y1, .5 if i%2 else 1,0]
        elif kind in ('disk','spiral'):
            rec=[(x0+x1)/2,(y0+y1)/2,(x1-x0)/2,0]
        else:
            rec=[x0,y0,x1,y1,x0,y0,x0,y1,x1,y0,x1,y1]
        ss[i*len(rec):(i+1)*len(rec)] = list(map(bits,rec))
    if perturb:
        bank,index,value=perturb
        if bank=='ssbo':
            ss[index]=bits(value)
        else:
            c[int(bank)][index]=bits(value)
    return c,support,ss

def records(plan):
    if len(plan)<12 or plan[:8]!=b'O2NMRB01' or plan[8]!=7 or len(plan)!=12+plan[9]*8:
        raise ValueError('invalid mesh binding plan')
    return [struct.unpack_from('<4B2H',plan,i) for i in range(12,len(plan),8)]

def direct_contract(info, contract):
    # The shared input area may be reserved even for a direct stage.
    return (not info['has_task'] and not contract['has_task'] and
            contract['payload_stride'] == info['payload_bytes'] and
            not {'payload', 'map', 'args'}.intersection(contract['bindings']) and
            contract['vertices'] == 128 and contract['primitives'] == 64 and contract['topology'] == 3)


def select(capture, translation):
    tr=real.load(translation/'translation.json')
    pairing=capture/'pairing.json'
    if tr['capture_sha256']!=real.digest(pairing.read_bytes()):
        raise ValueError('capture/translation identity mismatch')
    inv=real.load(capture/'mesh'/'mesh_inventory.json')
    rows={'-'.join((r['stage'],r['key'],r['raw_sha256'])):r for r in inv['shaders']}
    if len(rows)!=len(inv['shaders']):
        raise ValueError('duplicate mesh inventory identities')
    groups=real.load(pairing)['groups']
    for name,(mk,pk) in KEYS.items():
        variants={(r['mesh'],r['pixel']) for r in groups if r['status']=='candidate' and r['task'] is None and r['mesh'].split('-')[1]==mk and r['pixel'].split('-')[1]==pk}
        if len(variants)!=1:
            raise ValueError(name+': missing or ambiguous original tuple')
        mesh,pixel=variants.pop()
        glsl,ref=rp.checked_translation(translation,tr,mesh,'mesh-body','mesh-glsl')
        ps,pref=rp.checked_translation(translation,tr,pixel,'glsl','pixel-glsl')
        ctl=(capture/'mesh'/(mesh+'.ctl')).read_bytes()
        code=(capture/'mesh'/(mesh+'.code')).read_bytes()
        pctl=(capture/'pixels'/(pixel+'.ctl')).read_bytes()
        pcode=(capture/'pixels'/(pixel+'.code')).read_bytes()
        if real.stem_for('ps',pctl,pcode)!=pixel:
            raise ValueError('pixel capture identity mismatch')
        src,contract,plan,c1=mp.checked_wrapper(mesh,capture/'mesh',translation/'mesh-glsl',translation/'wrapped',rows)
        info=isbe.layout(ctl,code)
        if not direct_contract(info, contract):
            raise ValueError(name+': unexpected direct contract')
        yield name,dict(mesh=mesh,pixel=pixel,layout=info,contract=contract,bindings=records(plan),
                        reflection=ref,pixel_reflection=pref,mesh_body=glsl.read_text(),
                        wrapper=src.decode(),pixel_body=ps.read_text(),
                        original_instruction_words=[code[i:i+16].hex() for i in range(0x80,info['instruction_end'],16)],
                        original_sha256=hashlib.sha256(ctl+code).hexdigest(),
                        pixel_instruction_words=[pcode[i:i+16].hex() for i in range(0x80,struct.unpack_from('<I',pctl,0x38)[0],16)]),c1

def instrument(source, bindings, words, limit=16):
    used={r[1] for r in bindings if r[0]==1}
    slot=next((i for i in range(limit) if i not in used),None)
    mark='    o2n_mw_body();\n    barrier();'
    if slot is None or source.count(mark)!=1 or not 0<words<=12288:
        raise ValueError('cannot instrument shared output safely')
    # Declaration before wrapper main (after guest body); only a diagnostic
    # shader, no original instruction or production pack is changed.
    main='void main() {'
    if source.count(main)!=1:
        raise ValueError('ambiguous wrapper entry')
    source=source.replace(main,'layout(std430, binding = %d) writeonly buffer O2nProbe { uint d[]; } o2n_probe;\n'%slot+main)
    source=source.replace(mark,mark+'\n    for (uint j=lane;j<%du;j+=gl_WorkGroupSize.x) o2n_probe.d[j]=shared_memory[j];'%words)
    return source,slot

def run_case(gl, program, entry, c1, n, perturb=None, dump_slot=None):
    kind=entry['kind']; co=entry['contract']; rows=entry['bindings']
    c,support,ss=inputs(kind,n,perturb)
    aux={0:[1,0,1,1],5:[SENTINEL]*(128*co['vertex_stride']//4),
         7:[SENTINEL]*192,8:[SENTINEL]}
    if co['primitive_stride']:
        aux[6]=[SENTINEL]*(64*co['primitive_stride']//4)
    buffers={}
    def buf(key,data):
        if key not in buffers:
            buffers[key]=gl.buf(data)
        return buffers[key]
    try:
        gl.glUseProgram(program)
        for ty,slot,src,res,a,b in rows:
            if res or b or ty not in (0,1):
                raise ValueError('unsupported private resource for compute-only probe')
            if src==0 and ty==0:
                value=buf(('support',),support)
            elif src==2 and ty==0 and c1:
                data=c1+b'\0'*((-len(c1))%4)
                value=buf(('c1',),list(struct.unpack('<%dI'%(len(data)//4),data)))
            elif src==5 and ty==0 and a<16:
                k=a if a<3 else 0
                value=buf(('ubo',k),c[k])
            elif src==6 and ty==1:
                value=buf(('ssbo',),ss)
            elif src==7 and a in aux:
                value=buf(('aux',a),aux[a])
            else:
                raise ValueError('unsupported source %d, kind %d, operand %d'%(src,ty,a))
            gl.glBindBufferBase(0x8a11 if ty==0 else 0x90d2,slot,value)
        words=(entry['layout']['shared']+15)//16*4
        if dump_slot is not None:
            gl.glBindBufferBase(0x90d2,dump_slot,buf(('dump',),[SENTINEL]*words))
        gl.glDispatchCompute(1,1,1)
        gl.glMemoryBarrier(0xffffffff)
        gl.glFinish()
        if gl.glGetError():
            raise RuntimeError('OpenGL dispatch failed')
        out={str(a):gl.read(buffers[('aux',a)],len(data)) for a,data in aux.items() if a!=0}
        count=out['8'][0]
        if count>64:
            raise ValueError('invalid mesh count %08x'%count)
        out['5']=out['5'][:4*n*co['vertex_stride']//4]
        out['7']=out['7'][:count*3]
        if '6' in out:
            out['6']=out['6'][:count*co['primitive_stride']//4]
        result=dict(count=count,vertices=out['5'],indices=out['7'],primitives=out.get('6',[]))
        if dump_slot is not None:
            raw=gl.read(buffers[('dump',)],words)
            result['shared_words']=raw
            raw=struct.pack('<%dI'%words,*raw)
            vv,pp,ii=isbe.decode_mesh(raw,entry['layout'])
            result['shared_primitives']=[v for p in pp for v in p]
            result['shared_matches_export']=((not count or result['vertices']==[v for p in vv[:4*n] for v in p]) and result['primitives']==result['shared_primitives'] and result['indices']==ii)
        return result
    finally:
        # Host-only: release each case before allocating the next.
        import ctypes
        for b in gl.buffers:
            gl.glDeleteBuffers(1,ctypes.byref(b))
        gl.buffers.clear()

def probe(gl,entry,c1):
    raw=entry['wrapper']; rows=entry['bindings']
    words=(entry['layout']['shared']+15)//16*4
    instr,slot=instrument(raw,rows,words)
    normal=gl.compile(raw)
    tapped=gl.compile(instr)
    result=[]
    for n in (1,2,32):
        cases=[None]
        if n==1 and entry['kind'] in ('disk','spiral'):
            cases += [('ssbo',3,x) for x in (.5,1,2)]
            cases += [('0',i,1) for i in (2,64,65,66)]
            cases += [('0',3,1),('1',0,1)]
        for change in cases:
            row=dict(quads=n,perturb=change)
            result.append(row)
            try:
                a=run_case(gl,normal,entry,c1,n,change)
                row['normal']=a
                # A narrow host subgroup can give identical instrumented and
                # normal results while processing only a fraction of the lanes.
                if change is None and a['count'] != 2*n:
                    raise ValueError(f"expected {2*n} triangles, got {a['count']}; check host subgroup width")
                b=run_case(gl,tapped,entry,c1,n,change,slot)
                row['instrumented']=b
                row['instrumentation_preserves_output']=all(a[k]==b[k] for k in a)
            except (AssertionError,ValueError,RuntimeError,OSError) as exc:
                row['blocker']=str(exc)
    return result

def wire_candidate(d,x,y):
    # Explicit hypothesis only: max of two interior-distance ramps. Not
    # the independent shader oracle; does not alter certification.
    def ramp(t):
        return min(255,(2550*(d-abs(2*t+1-d))+d//2)//d)
    return max(ramp(x),ramp(y)),ramp(y)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('capture',type=pathlib.Path)
    ap.add_argument('translation',type=pathlib.Path)
    ap.add_argument('--out',type=pathlib.Path,required=True)
    ap.add_argument('--gl',action='store_true')
    a=ap.parse_args()
    if a.out.exists():
        raise FileExistsError(a.out)
    report=dict(schema=1,certified=False,programs={})
    failed=False
    gl=None
    try:
        if a.gl:
            from test_mesh_wrap_gl import GL
            gl=GL()
        for kind,e,c1 in select(a.capture,a.translation):
            e['kind']=kind
            report['programs'][kind]=e
            if gl:
                try:
                    e['compute_probe']=probe(gl,e,c1)
                    if any('blocker' in r or not r.get('instrumentation_preserves_output') or not r.get('instrumented',{}).get('shared_matches_export') for r in e['compute_probe']):
                        failed=True
                except (AssertionError,ValueError,RuntimeError,OSError) as exc:
                    e['compute_blocker']=str(exc)
                    failed=True
    finally:
        if gl:
            gl.close()
    with a.out.open('x',encoding='utf-8') as f:
        json.dump(report,f,indent=2)
        f.write('\n')
    print('Private report: %d tuples; no hardware certification'%len(report['programs']))
    return int(failed)

if __name__=='__main__':
    sys.exit(main())
