import os as _os
ROMFS=_os.environ.get('MKW_ROMFS','romfs').rstrip('/')+'/'  # the dump's romfs folder
OUTD=_os.environ.get('MKW_OUT','out').rstrip('/')+'/'      # where cut files and the pack go
import struct,pickle,zlib,zstandard,os
O=OUTD
R=ROMFS
files=pickle.load(open('files.pkl','rb')); byoff={v[0]:k for k,v in files.items()}
# Optional: entries of an earlier O2NRPAT pack to keep (e.g. Ounce2NX's own
# texture_size pack); files this script also writes take the new version.
old=open('old_textures.pack','rb').read() if os.path.exists('old_textures.pack') else b'O2NRPAT2'+bytes(8)
n=struct.unpack_from('<I',old,8)[0]
oents=[struct.unpack_from('<QIIQ',old,16+24*i) for i in range(n)]
RK='System/Resource/ResourceSizeTable.Product.100.Nin_Ounce_NVN2.rsizetable.zs'
blobs={}  # rel -> blob
oldrst=None
for off,ln,_,dat in oents:
    k=byoff[off]
    if k!=RK: blobs[k]=old[dat:dat+ln]
    else: oldrst=old[dat:dat+ln]
nold=len(blobs)
# The size table to start from: the old pack's (its cuts already counted), else the dump's own.
rst=bytearray(zstandard.ZstdDecompressor().decompress(oldrst if oldrst else open(R+RK,'rb').read(),max_output_size=1<<30))
ss,nc,nn=struct.unpack_from('<III',rst,10)
crcidx={struct.unpack_from('<I',rst,0x16+8*i)[0]:i for i in range(nc)}
nameoff=0x16+8*nc; names={rst[nameoff+i*(ss+4):nameoff+i*(ss+4)+ss].split(b'\0')[0].decode():i for i in range(nn)}
L64=pickle.load(open('shrink64.pkl','rb')) if os.path.exists('shrink64.pkl') else []
W64={r for r,w,x,y in L64 if w.startswith('cut')}; W122={r for r,w,x,y in (pickle.load(open('ldpatch.pkl','rb')) if os.path.exists('ldpatch.pkl') else [])}
D=zstandard.ZstdDecompressor(); upd=miss=0
for rel,why,a,b in [(r,w,x,y) for r,w,x,y in L64 if w.startswith('cut')]+pickle.load(open('shrink256.pkl','rb'))+(pickle.load(open('shrinklay.pkl','rb')) if os.path.exists('shrinklay.pkl') else [])+(pickle.load(open('ldpatch.pkl','rb')) if os.path.exists('ldpatch.pkl') else []):
    if not why.startswith('cut') or rel in blobs: continue
    z=open(O+('files64/' if rel in W64 else 'filesld/' if rel in W122 else 'files256/')+rel,'rb').read()
    size=files[rel][1]
    blobs[rel]=z+struct.pack('<II',0x184D2A50,size-len(z)-8)
    dsz=len(D.decompress(z,max_output_size=1<<31))
    key=rel[:-3]; c=zlib.crc32(key.encode())
    if key in names: struct.pack_into('<I',rst,nameoff+names[key]*(ss+4)+ss,(dsz+127)//128*128+8192); upd+=1
    elif c in crcidx: struct.pack_into('<I',rst,0x16+8*crcidx[c]+4,(dsz+127)//128*128+8192); upd+=1
    else: miss+=1
rz=zstandard.ZstdCompressor(compression_params=zstandard.ZstdCompressionParameters(window_log=21,chain_log=22,hash_log=22,search_log=8,min_match=5,target_length=999,strategy=zstandard.STRATEGY_BTULTRA2,write_content_size=True)).compress(bytes(rst)); assert zstandard.ZstdDecompressor().decompress(rz)==bytes(rst)
rsize=files[RK][1]; print("rstb z",len(rz),rsize); assert len(rz)+8<=rsize
blobs[RK]=rz+struct.pack('<II',0x184D2A50,rsize-len(rz)-8)
# The file table: each shrunk file's size cut to its zstd frame, so the game
# reads (and buffers) only that much.
rt=pickle.load(open('romtab.pkl','rb')); hv=rt['hdr']; fm=bytearray(rt['fm'])
newsz={}
for k,bl in blobs.items():
    m,sk=struct.unpack_from('<II',bl,len(bl)-8)
    if m==0x184D2A50 and len(bl)+sk==files[k][1]: newsz[files[k][0]]=len(bl)-8
p=0; nft=0
while p+0x20<=len(fm):
    do,sz=struct.unpack_from('<QQ',fm,p+8); nl=struct.unpack_from('<I',fm,p+0x1c)[0]
    a=hv[9]+do
    if a in newsz and sz>newsz[a]: struct.pack_into('<Q',fm,p+16,newsz[a]); nft+=1
    p+=0x20+((nl+3)&~3)
print('file table sizes cut',nft,'of',len(newsz),'parsed to',p,len(fm))
FT='\0filetable'; blobs[FT]=bytes(fm); files[FT]=(hv[7],len(fm))
ents=sorted((files[k][0],k) for k in blobs)
nskip=0; nE=len(ents); pos=16+24*nE; table=bytearray()
with open(O+'textures.pack.tmp','wb') as f:
    f.write(b'\0'*pos)
    for off,k in ents:
        bl=blobs[k]; assert len(bl)<=files[k][1]
        m,sk=struct.unpack_from('<II',bl,len(bl)-8)
        skip=sk if m==0x184D2A50 and len(bl)+sk==files[k][1] else 0
        nskip+=skip>0; table+=struct.pack('<QIIQ',off,len(bl),skip,pos); f.write(bl); pos+=len(bl)
    f.seek(0); f.write(b'O2NRPAT2'+struct.pack('<II',nE,0)); f.write(table)
os.replace(O+'textures.pack.tmp',O+'textures.pack')
print('with skip',nskip); print('entries',nE,'old kept',nold,'new',nE-2-nold,'rstb updated',upd,'missing',miss,'pack MiB',pos>>20)
