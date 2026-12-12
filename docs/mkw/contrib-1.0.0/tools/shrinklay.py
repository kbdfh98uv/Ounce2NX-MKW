"""shrinklay.py: cut the BNTX inside Layout .blarc (SARC) archives to UI_MAX px, and Archive.min to MIN_MAX;
writes .zs files to files256/ and shrinklay.pkl (rel, why, old, new)."""
import os as _os
ROMFS=_os.environ.get('MKW_ROMFS','romfs').rstrip('/')+'/'  # the dump's romfs folder
OUTD=_os.environ.get('MKW_OUT','out').rstrip('/')+'/'      # where cut files and the pack go
import zstandard,struct,os,pickle,sys
from multiprocessing import Pool
import cutmulti,recode
R=ROMFS
OUT=OUTD+'files256/'
UI_MAX=512; MIN_MAX=32
def fal(off):
    a=1
    while a<0x2000 and off%(a*2)==0: a*=2
    return a
def sarc(d):
    hl,bom,size,doff=struct.unpack_from('<HHII',d,4)
    n=struct.unpack_from('<H',d,hl+6)[0]
    ents=[list(struct.unpack_from('<IIII',d,hl+12+16*i)) for i in range(n)]
    nt=hl+12+16*n; names=d[nt+8:doff]
    out=bytearray(); ncut=0
    order=sorted(range(n),key=lambda i:ents[i][2])
    for i in order:
        h,a,s,e=ents[i]; data=d[doff+s:doff+e]
        nm=names[(a&0xffffff)*4:].split(b'\0')[0] if a>>24 else b''
        if nm.endswith(b'.bntx') and data[:4]==b'BNTX':
            nd=recode.recode_bntx(data)
            if nd: data=nd; ncut+=1
        al=fal(doff+s)
        while (doff+len(out))%al: out.append(0)
        ents[i][2]=len(out); out+=data; ents[i][3]=len(out)
    if not ncut: return None
    o=bytearray(d[:doff])
    for i in range(n): struct.pack_into('<IIII',o,0x14+12+16*i if False else struct.unpack_from('<H',d,4)[0]+12+16*i,*ents[i])
    o+=out; struct.pack_into('<I',o,8,len(o)); return bytes(o)
def one(rel):
    try:
        z=open(R+rel,'rb').read()
        d=zstandard.ZstdDecompressor().decompress(z,max_output_size=1<<31)
        if rel.endswith('.blarc.zs'):
            if d[:4]!=b'SARC': return rel,'notsarc',0,0
            nd=sarc(d); why='cutL'
        else:
            nd,why=cutmulti.cut(d,MIN_MAX); why='cutM' if nd else why
        if nd is None: return rel,'small',0,0
        nz=zstandard.ZstdCompressor(level=9,write_content_size=True).compress(nd)
        if len(nz)+8>len(z): return rel,'notsmaller',0,0
        p=OUT+rel; os.makedirs(os.path.dirname(p),exist_ok=True); open(p,'wb').write(nz)
        return rel,why,len(d),len(nd)
    except Exception as e: return rel,'err '+repr(e)[:150],0,0
if __name__=='__main__':
    files=pickle.load(open('files.pkl','rb'))
    rels=[k for k in files if k.startswith('Layout/') and k.endswith('.blarc.zs')]+['Tex/Resident/Archive.min.bntx.zs']
    with Pool(14) as p: res=p.map(one,rels,chunksize=2)
    pickle.dump(res,open('shrinklay.pkl','wb'))
    import collections; c=collections.Counter(r[1][:20] for r in res); print(c)
    print('unpacked MiB',sum(r[2] for r in res if r[1].startswith('cut'))>>20,'->',sum(r[3] for r in res if r[1].startswith('cut'))>>20)
    print([r for r in res if r[1].startswith('err')][:3])
