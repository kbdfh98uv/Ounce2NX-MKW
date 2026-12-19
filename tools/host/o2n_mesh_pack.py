"""Private experimental mesh pack builder (O2NMSPK1). Never commit output.

python3 -I tools/host/o2n_mesh_pack.py MANIFEST.json CAPTURE GLSL WRAPPED UAM NEW_DIR
Manifest schema 1: main_build_id (64 hex), main_nso, conventional_pack (relative paths), programs [{task: stem or null,
mesh: stem, pixel_key: 16 hex, pixel_glsl: path relative to manifest,
link: {schema:1,inputs:[...]}, child_limit: int, evidence: nonempty string}].
Pairing and fragment mapping must come from original program evidence, not guessing.
Produces a diagnostic pack and SHA-256 receipt. No runtime activation.
"""
import hashlib
import json
import os
import pathlib
import re
import struct
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'tools/shaders'))
import o2n_mesh_isbe as isbe
import o2n_mesh_wrap as wrap
import o2n_mesh_vertex as vertex
import o2n_mesh_binding as binding

MAGIC=b'O2NMSPK1'
HEADER, MODULE, PROGRAM = 112, 64, 136
MAX_MODULES, MAX_PROGRAMS, MAX_FILE, MAX_DKSH = 256,512,256<<20,8<<20
NONE=0xffffffff
TASK,MESH,VERTEX,COMPACT,PREFIX,SCATTER=range(1,7)
INDIRECT=7
PIXEL=8 # external conventional module only
STEM=re.compile(r'(ts|ms)-([0-9a-f]{16})-([0-9a-f]{64})')

def sha(data): return hashlib.sha256(data).digest()
def align(n): return (n+255)&~255

def hexid(s,n):
    if not isinstance(s,str) or not re.fullmatch('[0-9a-f]{%d}'%n,s) or not int(s,16):
        raise ValueError('invalid original key or build ID')
    return int(s,16)

def dksh_info(data,role):
    if not 512<=len(data)<=MAX_DKSH: raise ValueError('DKSH size')
    magic,h,ctrl,code,at,count=struct.unpack_from('<6I',data)
    if (magic!=0x48534b44 or h!=24 or count!=1 or ctrl<256 or code<256 or
            ctrl%256 or code%256 or ctrl+code!=len(data) or at<24 or at%4 or at+64>ctrl):
        raise ValueError('invalid DKSH header')
    kind,entry,gprs,c1,n,scratch=struct.unpack_from('<6I',data,at)
    if (kind!=({VERTEX:0,PIXEL:1}.get(role,5)) or entry>=code or c1>code or n>code-c1 or
            scratch>(0x20000 if role in (VERTEX,PIXEL) else 0x100000)):
        raise ValueError('invalid DKSH program')
    if role in (VERTEX,PIXEL): return scratch,0,0
    x,y,z,shared=struct.unpack_from('<4I',data,at+24)
    if not (1<=x<=32 and y==z==1 and shared<=49152): raise ValueError('unsupported DKSH compute shape')
    return scratch,shared,x

class Builder:
    def __init__(self,uam,work):
        self.uam=pathlib.Path(uam).resolve(strict=True); self.work=pathlib.Path(work)
        self.compiler_sha=file_sha(self.uam);self.compiled={};self.modules=[];self.intern={};self.total=0;self.compiled_bytes=0
    def add(self,role,source,plan=b'',c1=b'',local=None,shared=None):
        # Same GLSL and physical stage -> compile once, including adapters reused by pairs.
        stage='vert' if role==VERTEX else 'comp';key=(stage,sha(source))
        if key not in self.compiled:
            stem=str(len(self.compiled));src=self.work/(stem+'.'+stage);out=self.work/(stem+'.dksh')
            src.write_bytes(source)
            subprocess.run([str(self.uam),'-s',stage,'-o',str(out),str(src)],check=True,timeout=300,capture_output=True)
            if out.stat().st_size>MAX_DKSH: raise ValueError('DKSH exceeds cap')
            self.compiled_bytes+=out.stat().st_size
            if self.compiled_bytes>MAX_FILE: raise ValueError('compiled module budget')
            dk=out.read_bytes()
            self.compiled[key]=(dk,hashlib.sha256(dk))
        dk,code_hash=self.compiled[key];scratch,sm,threads=dksh_info(dk,role)
        if local is not None and threads!=local: raise ValueError('compiled local size mismatch')
        if shared is not None and sm<shared: raise ValueError('compiled shared memory below wrapper declaration')
        # Fork the common DKSH prefix hash; don't mutate the cached state or
        # change the on-disk digest of code followed by bindings and constants.
        parts=(dk,plan,c1);h=code_hash.copy()
        h.update(plan);h.update(c1)
        digest=h.digest();identity=(role,digest)
        if identity in self.intern:
            i=self.intern[identity]
            if self.modules[i]['parts']!=parts: raise ValueError('digest collision')
            return i
        if len(self.modules)>=MAX_MODULES: raise ValueError('module cap')
        self.total+=align(sum(map(len,parts)))
        if self.total>MAX_FILE:raise ValueError('module budget')
        i=len(self.modules);self.intern[identity]=i
        self.modules.append(dict(role=role,parts=parts,dksh=len(dk),bind=len(plan),c1=len(c1),scratch=scratch,shared=sm,local=threads,digest=digest,source_sha256=key[1].hex()))
        return i

def text_bytes(path):
    """Wrapper source as text with LF endings, whatever the platform stored.

    The wrapper is compared with freshly generated text; a Windows text-mode
    write stores CRLF while the generator produces LF. Line endings are not
    part of the wrapper contract (the recorded wrapper hash is over LF)."""
    return path.read_bytes().replace(b'\r\n',b'\n')

def checked_wrapper(stem,capture,glsl,wrapped,rows):
    m=STEM.fullmatch(stem)
    if not m or stem not in rows: raise ValueError('unknown capture variant')
    st,key,raw=m.groups();row=rows[stem]
    if row['control']!=stem+'.ctl' or row['code']!=stem+'.code': raise ValueError('capture filename mismatch')
    ctl,code=(capture/row['control']).read_bytes(),(capture/row['code']).read_bytes()
    if sha(ctl+code).hex()!=raw or sha(ctl[:0x30]+bytes(4)+ctl[0x34:0x48]+code).hex()[:16]!=key: raise ValueError('capture identity mismatch')
    info=isbe.layout(ctl,code)
    if info['stage']!=st or info['blockers']: raise ValueError('blocked capture layout')
    ref=json.loads((glsl/(stem+'.json')).read_text());src=(glsl/(stem+'.glsl')).read_text()
    if ref.get('key')!=stem or ref.get('original_key')!=key: raise ValueError('reflection identity mismatch')
    generated,contract=wrap.wrap(src,info,ref)
    contract.update(key=stem,original_key=key,source_sha256=sha(src.encode()).hex(),wrapper_sha256=sha(generated.encode()).hex())
    plan=binding.compile_bindings(ref,contract,generated)
    contract['resource_binding_sha256']=sha(plan).hex()
    if (text_bytes(wrapped/(stem+'.comp'))!=generated.encode() or (wrapped/(stem+'.bind')).read_bytes()!=plan or
            json.loads((wrapped/(stem+'.json')).read_text())!=json.loads(json.dumps(contract))):
        raise ValueError('wrapper or binding artifact mismatch')
    # Guest c1 (original NVN2 data), distinct from UAM-generated DKSH constbuf1.
    own=any(plan[i+2]==binding.C1 for i in range(12,len(plan),8))
    c1=code[info['c1_start']:info['c1_end']] if own else b''
    if own and not 0<len(c1)<=65536: raise ValueError('missing or excessive original c1')
    return generated.encode(),contract,plan,c1

def pixel_entry(path,key):
    """Find exact conventional entry using the runtime's fix/part precedence.
    Binary search on disk: never materialize the full conventional pack.
    Conventional packs are generated with sorted unique keys by o2n_shpack.
    """
    from o2n_shpack import PACK_MAGICS, entry_dksh, part_name
    path=pathlib.Path(path)
    if not path.is_file(): raise ValueError('missing conventional pack')
    parts=[path.parent/'shaders.fix.pack']
    for i in range(8):
        p=pathlib.Path(part_name(str(path),i))
        if not p.is_file():break
        parts.append(p)
    for p in parts:
        if not p.is_file():continue
        size=p.stat().st_size
        with p.open('rb') as f:
            h=f.read(16)
            if len(h)!=16 or h[:8] not in PACK_MAGICS:raise ValueError('invalid conventional pack header')
            count=struct.unpack_from('<I',h,8)[0]
            end=16+count*16
            if count>1<<20 or end>size:raise ValueError('invalid conventional index')
            lo,hi=0,count
            while lo<hi:
                mid=(lo+hi)//2;f.seek(16+mid*16);k,off,n=struct.unpack('<QII',f.read(16))
                if k<key:lo=mid+1
                elif k>key:hi=mid
                else:
                    if off<end or n<8 or n>MAX_DKSH+2048 or off+n>size:raise ValueError('invalid conventional entry span')
                    f.seek(off);entry=f.read(n)
                    if len(entry)!=n or entry[0]!=4:raise ValueError('external shader is not fragment stage')
                    dksh_info(entry_dksh(entry),PIXEL)
                    return sha(entry)
    raise ValueError('pixel key absent from conventional pack')

def write_pack(out,build,modules,programs,helpers,indirect=None):
    n=HEADER+MODULE*len(modules)+PROGRAM*len(programs);at=align(n);records=[]
    for i,m in enumerate(modules):
        records.append(struct.pack('<8I32s',m['role'],at,m['dksh'],m['bind'],m['c1'],m['scratch'],m['shared'],m['local'],m['digest']))
        at+=sum(map(len,m['parts']))
        if i+1<len(modules):at=align(at)
    if at>MAX_FILE:raise ValueError('pack exceeds 256 MiB cap')
    cs=max(m['scratch'] for m in modules if m['role']!=VERTEX);vs=max(m['scratch'] for m in modules if m['role']==VERTEX)
    hdr=struct.pack('<8s10I32s',MAGIC if indirect is None else b'O2NMSPK2',len(modules),len(programs),n,at,*helpers,cs,vs,0 if indirect is None else indirect,build)
    pack_hash=hashlib.sha256()
    with out.open('xb') as f:
        def write(data):
            f.write(data)
            pack_hash.update(data)

        index=b''.join(records)+b''.join(programs)
        write(hdr);write(sha(hdr+index));write(index)
        for m in modules:
            padding=-f.tell()%256
            if padding:write(bytes(padding))
            for part in m['parts']:
                if part:write(part)
        assert f.tell()==at
    return n,at,cs,vs,pack_hash.hexdigest()

def file_sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):h.update(b)
    return h.hexdigest()

def build(manifest,capture,glsl,wrapped,uam,dest):
    manifest,capture,glsl,wrapped,dest=map(pathlib.Path,(manifest,capture,glsl,wrapped,dest))
    spec=json.loads(manifest.read_text());inventory=json.loads((capture/'mesh_inventory.json').read_text())
    if spec.get('schema')!=1 or inventory.get('schema')!=1:raise ValueError('schema mismatch')
    buildid=hexid(spec['main_build_id'],64).to_bytes(32,'big')
    # Bind the selected build to the actual original main, not a label in a manifest.
    main=(manifest.parent/spec['main_nso'])
    with main.open('rb') as f:hdr=f.read(0x60)
    if hdr[:4]!=b'NSO0' or hdr[0x40:0x60]!=buildid:raise ValueError('main build ID mismatch')
    if not 1<=len(spec['programs'])<=MAX_PROGRAMS:raise ValueError('program count')
    if dest.exists():raise FileExistsError(dest)
    rows={}
    for r in inventory['shaders']:
        stem='-'.join((r['stage'],r['key'],r['raw_sha256']))
        if stem in rows:raise ValueError('duplicate capture variant')
        rows[stem]=r
    # A runtime key cannot distinguish two raw variants. Do not silently choose.
    # A future format may carry a verified full-control variant discriminator.
    by_key={}
    for stem in rows:
        m=STEM.fullmatch(stem)
        if not m:raise ValueError('invalid capture stem')
        by_key.setdefault(m.groups()[:2],[]).append(stem)
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.mesh-pack-',dir=dest.parent) as tmp:
        tmp=pathlib.Path(tmp);stage=tmp/'result';stage.mkdir();b=Builder(uam,tmp)
        helpers=tuple(b.add(role,(ROOT/'src/runtime/shaders'/name).read_bytes(),local=threads)
                      for role,name,threads in ((COMPACT,'mesh_compact.comp',1),(PREFIX,'mesh_finalize_prefix.comp',32),(SCATTER,'mesh_finalize_scatter.comp',32)))
        # v2 is explicit: reference ABI {count, first}, not certified SDK ABI.
        indirect=None
        if spec.get('indirect_abi') is not None:
            if spec['indirect_abi']!='count-first-u32-reference':raise ValueError('unknown indirect ABI')
            indirect=b.add(INDIRECT,(ROOT/'src/runtime/shaders/mesh_indirect.comp').read_bytes(),local=1)
        cache={};programs={};evidence=[];pixel_entries={}
        def guest(stem,st,role):
            m=STEM.fullmatch(stem)
            if not m or m[1]!=st or len(by_key.get((st,m[2]),[]))!=1:raise ValueError('wrong or ambiguous original stage/key')
            if stem not in cache:
                src,c,plan,c1=checked_wrapper(stem,capture,glsl,wrapped,rows)
                cache[stem]=(b.add(role,src,plan,c1,c['local'][0],c['shared_bytes']),c)
            return hexid(m[2],16),*cache[stem]
        for p in spec['programs']:
            if not isinstance(p.get('evidence'),str) or not p['evidence'].strip():raise ValueError('missing explicit pairing evidence')
            mk,mi,mc=guest(p['mesh'],'ms',MESH)
            tk,ti,tc=guest(p['task'],'ts',TASK) if p['task'] is not None else (0,NONE,None)
            pk=hexid(p['pixel_key'],16);key=(tk,mk,pk)
            if pk not in pixel_entries:pixel_entries[pk]=pixel_entry(manifest.parent/spec['conventional_pack'],pk)
            phash=pixel_entries[pk]
            if key in programs:raise ValueError('duplicate runtime program tuple')
            limits=wrap.pair_limits(tc,mc,p['child_limit'])
            # Same arithmetic as C planner, one worst-case task must fit.
            c=limits['children'];nv=limits['vertices'];np=limits['primitives'];top=limits['topology']
            pos=0
            for size in (limits['payload_bytes'],4,c*8,c*nv*limits['vertex_stride'],c*np*limits['primitive_stride'],c*np*top*4,c*4,c*4,c*np*top*4,64):pos=align(pos)+size
            if align(pos)>32<<20:raise ValueError('single task exceeds arena cap')
            pixel=(manifest.parent/p['pixel_glsl']).read_text();psha=sha(pixel.encode())
            vs,vc=vertex.generate(mc,pixel,p['link']);vi=b.add(VERTEX,vs.encode())
            fields=[limits[k] for k in ('children','payload_bytes','vertices','primitives','topology','vertex_stride','primitive_stride')]
            programs[key]=struct.pack('<3Q12I32s32s',*key,ti,mi,vi,*fields,vc['primitive_mode'],0,psha,phash)
            evidence.append(dict(task=p['task'],mesh=p['mesh'],pixel_key=p['pixel_key'],pixel_sha256=psha.hex(),pixel_entry_sha256=phash.hex(),evidence=p['evidence'],modules=[ti,mi,vi]))
        out=stage/'shaders.mesh.pack';n,size,cs,vs,pack_sha=write_pack(out,buildid,b.modules,[programs[k] for k in sorted(programs)],helpers,indirect)
        receipt=dict(schema=1,indirect_abi=spec.get('indirect_abi'),runtime_ready=False,main_build_id=buildid.hex(),pack_sha256=pack_sha,file_bytes=size,index_bytes=n,
                     compiler_sha256=b.compiler_sha,compiled_sources=len(b.compiled),unique_modules=len(b.modules),program_count=len(programs),cs_scratch=cs,vs_scratch=vs,
                     programs=evidence,modules=[{k:(v.hex() if isinstance(v,bytes) else v) for k,v in m.items() if k!='parts'} for m in b.modules],
                     gates=['actual original program/link evidence must be reviewed','UAM physical bindings and GLSL-to-external-pixel compilation correspondence not verified','runtime loader/arena/queue and hardware certification pending'])
        (stage/'mesh-pack.json').write_text(json.dumps(receipt,indent=2)+'\n');os.rename(stage,dest)
    return receipt

if __name__=='__main__':
    if len(sys.argv)!=7:sys.exit(__doc__)
    try:
        r=build(*sys.argv[1:]);print('mesh pack: %d programs, %d unique modules, %d bytes; NOT runtime-ready'%(r['program_count'],r['unique_modules'],r['file_bytes']))
    except subprocess.CalledProcessError as e:sys.exit('UAM failed: '+e.stderr.decode(errors='replace'))
