"""ldpatch.py: scale load distances (LoadDist, FarModelLoadDist floats >= MIN) in the Gyml archives by RATE."""
import os as _os
ROMFS=_os.environ.get('MKW_ROMFS','romfs').rstrip('/')+'/'  # the dump's romfs folder
OUTD=_os.environ.get('MKW_OUT','out').rstrip('/')+'/'      # where cut files and the pack go
import zstandard,struct,byml,collections,sys,os
R=ROMFS
OUT=OUTD+'filesld/'
RATE=float(sys.argv[1]) if len(sys.argv)>1 else 0.5; MIN=1000.0
KEYS={'LoadDist','FarModelLoadDist'}
def walk(b,o,key,hits):
    d=b.d; t=d[o]; n=struct.unpack_from('<I',d,o)[0]>>8
    if t==0xC1:
        for i in range(n):
            e=o+4+8*i; k=b.keys[struct.unpack_from('<I',d,e)[0]&0xffffff]; tt=d[e+3]; v=struct.unpack_from('<I',d,e+4)[0]
            visit(b,tt,v,e+4,k,hits)
    elif t==0xC0:
        ts=d[o+4:o+4+n]; base=o+4+((n+3)&~3)
        for i in range(n): visit(b,ts[i],struct.unpack_from('<I',d,base+4*i)[0],base+4*i,key,hits)
def visit(b,tt,v,at,key,hits):
    if tt in (0xC0,0xC1): walk(b,v,key,hits)
    elif tt==0xD2 and key in KEYS:
        f=struct.unpack('<f',struct.pack('<I',v))[0]
        if f>=MIN: hits.append((at,f))
LOD_FILES=('Gyml/LodInfo2GParam/Gridify','Gyml/LodInfo2GParam/Stage_Middle','Gyml/LodInfo2GParam/Stage_Far_Manual')
LOD_RATIO=float(sys.argv[2]) if len(sys.argv)>2 else 3.0
def ratios(b,o,key,hits):
    d=b.d; t=d[o]; n=struct.unpack_from('<I',d,o)[0]>>8
    if t==0xC1:
        for i in range(n):
            e=o+4+8*i; k=b.keys[struct.unpack_from('<I',d,e)[0]&0xffffff]; tt=d[e+3]; v=struct.unpack_from('<I',d,e+4)[0]
            if tt in (0xC0,0xC1): ratios(b,v,k,hits)
            elif tt==0xD2 and k=='Ratio': hits.append(e+4)
    elif t==0xC0:
        ts=d[o+4:o+4+n]; base=o+4+((n+3)&~3)
        for i in range(n):
            if ts[i] in (0xC0,0xC1): ratios(b,struct.unpack_from('<I',d,base+4*i)[0],key,hits)
def patch(rel):
    z=open(R+rel,'rb').read(); d=bytearray(zstandard.ZstdDecompressor().decompress(z,max_output_size=1<<31))
    hl,bom,size,doff=struct.unpack_from('<HHII',d,4); n=struct.unpack_from('<H',d,hl+6)[0]
    stat=collections.Counter(); files=0
    for k in range(n):
        h,a,s,e=struct.unpack_from('<IIII',d,hl+12+16*k)
        if d[doff+s:doff+s+2]!=b'YB': continue
        b=byml.B(bytes(d[doff+s:doff+e])); hits=[]
        if b.ro: walk(b,b.ro,None,hits)
        for at,f in hits: struct.pack_into('<f',d,doff+s+at,f*RATE); stat[f]+=1
        files+=bool(hits)
        nm=bytes(d[hl+12+16*n+8:doff]); a=struct.unpack_from('<II',d,hl+12+16*k)[1]
        name=nm[(a&0xffffff)*4:].split(b'\0')[0].decode() if a>>24 else ''
        if name.startswith(LOD_FILES):
            rh=[]; ratios(b,b.ro,None,rh)
            for at in rh: struct.pack_into('<f',d,doff+s+at,LOD_RATIO)
            stat['ratio '+name.split('/')[-1].split('.')[0]]+=len(rh)
    nz=zstandard.ZstdCompressor(level=19,write_content_size=True).compress(bytes(d))
    print(rel,'files changed',files,'values',sum(stat.values()),'compressed',len(nz),'slot',len(z),'fits' if len(nz)+8<=len(z) else 'TOO BIG')
    print('  most common values',[x for x in stat.most_common() if not isinstance(x[0],str)][:8]); print('  ratios set',[x for x in stat.items() if isinstance(x[0],str)])
    if len(nz)+8<=len(z):
        p=OUT+rel; os.makedirs(os.path.dirname(p),exist_ok=True); open(p,'wb').write(nz); return (rel,'cutD',len(d),len(d))
import pickle
res=[r for r in (patch(rel) for rel in ['System/GymlArchive/general_format.Product_100.sarc.zs','System/GymlArchive/actorinfo_general_format.Product_100.sarc.zs']) if r]
pickle.dump(res,open('ldpatch.pkl','wb'))
