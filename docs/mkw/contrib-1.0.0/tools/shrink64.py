"""shrink.py MAX [N]: cut Switch 2 BNTX textures to at most MAX px, write changed .zs files to OUT."""
import os as _os
ROMFS=_os.environ.get('MKW_ROMFS','romfs').rstrip('/')+'/'  # the dump's romfs folder
OUTD=_os.environ.get('MKW_OUT','out').rstrip('/')+'/'      # where cut files and the pack go
import zstandard,os,sys,struct,pickle
from multiprocessing import Pool
import s2bntx
R=ROMFS
OUT=OUTD+'files64/'
MAX=int(sys.argv[1]) if len(sys.argv)>1 else 512
def cut(d):
    b=s2bntx.parse(d)
    if b['cnt']!=1: return None,'multi'
    t=b['tex'][0]
    if t['dim']!=2 or t['depth']!=1 or t['arr']!=1 or t['samples']!=1: return None,'kind'
    w,h,m=t['w'],t['h'],t['mips']
    k=0
    while max(w>>k,h>>k)>MAX and k<m-1: k+=1
    if k==0: return None,'small'
    bo=t['off']; mo=t['mo']; brtd=b['brtd']
    assert d[brtd:brtd+4]==b'BRTD'
    dsz,=struct.unpack_from('<Q',d,brtd+8); dstart=brtd+0x10
    assert mo[0]==dstart and t['imgsize']<=dsz-0x10, (hex(mo[0]),hex(dstart))
    delta=mo[k]-mo[0]
    nimg=t['imgsize']-delta
    hdr=bytearray(d[:dstart])
    struct.pack_into('<H',hdr,bo+0x16,m-k)
    struct.pack_into('<II',hdr,bo+0x24,max(1,w>>k),max(1,h>>k))
    struct.pack_into('<I',hdr,bo+0x50,nimg)
    mp=t['mipptr']
    for i in range(m):
        struct.pack_into('<Q',hdr,mp+8*i, mo[i+k]-delta if i<m-k else 0)
    ndsz=dsz-delta
    struct.pack_into('<Q',hdr,brtd+8,ndsz)
    data=d[mo[k]:mo[0]+t['imgsize']]
    tail=d[dstart+t['imgsize']:brtd+dsz]  # padding between image end and block end
    body=bytes(hdr)+data+tail
    rlt,=struct.unpack_from('<I',d,0x18)
    assert rlt==brtd+dsz, (hex(rlt),hex(brtd+dsz))
    r=bytearray(d[rlt:])
    assert r[:4]==b'_RLT'
    nrlt=len(body)
    struct.pack_into('<I',r,4,nrlt)
    ns,=struct.unpack_from('<I',r,8)
    fixed=0
    for i in range(ns):
        so=0x10+0x18*i
        ptr,pos,size,idx,cnt=struct.unpack_from('<QIIII',r,so)
        if pos==brtd: struct.pack_into('<I',r,so+0xc,size-delta); fixed|=1
    e=0x10+0x18*ns
    while e+8<=len(r):
        off,sc,oc,pc=struct.unpack_from('<IHBB',r,e)
        if off==mp: struct.pack_into('<B',r,e+6,m-k); fixed|=2
        e+=8
    if fixed!=3: return None,'rlt'
    out=body+bytes(r)
    struct.pack_into('<I',bytearray(out),0x18,nrlt)
    out=bytearray(out); struct.pack_into('<I',out,0x18,nrlt); struct.pack_into('<I',out,0x1c,len(out))
    s2bntx.parse(bytes(out))
    return bytes(out),'cut%d'%k
def one(rel):
    try:
        z=open(R+rel,'rb').read()
        d=zstandard.ZstdDecompressor().decompress(z,max_output_size=1<<31)
        nd,why=cut(d)
        if nd is None: return rel,why,0,0
        nz=zstandard.ZstdCompressor(level=9,write_content_size=True).compress(nd)
        if len(nz)+8>len(z): return rel,'notsmaller',0,0
        p=OUT+rel; os.makedirs(os.path.dirname(p),exist_ok=True); open(p,'wb').write(nz)
        return rel,why,len(z),len(nz)
    except Exception as e: return rel,'err '+repr(e)[:120],0,0
if __name__=='__main__':
    files=pickle.load(open('files.pkl','rb'))
    import re; W=re.compile(r'^Tex/(Piece_Gridify_|Shadow_Game|RBake_Scene_World|Piece_)'); rels=sorted(k for k in files if W.match(k) and k.endswith('.bntx.zs'))
    if len(sys.argv)>2: rels=rels[:int(sys.argv[2])]
    with Pool(14) as p: res=p.map(one,rels,chunksize=8)
    pickle.dump(res,open('shrink64.pkl','wb'))
    import collections
    print(collections.Counter(r[1] if not r[1].startswith('err') else 'err' for r in res))
    print('orig MiB',sum(r[2] for r in res)>>20,'new MiB',sum(r[3] for r in res)>>20)
    for r in [r for r in res if r[1].startswith('err')][:5]: print(r)
