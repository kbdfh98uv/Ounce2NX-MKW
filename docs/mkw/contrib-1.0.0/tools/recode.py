"""recode.py: decode, halve and re-encode single-level BC4/BC5/ASTC4x4 textures of Switch 2 BNTX."""
import struct,numpy as np,texture2ddecoder as t2d
from PIL import Image
import s2bntx
def s2swap(b):
    a=np.frombuffer(b,np.uint8).copy(); n=len(a)//128*128
    v=a[:n].reshape(-1,4,32); v[:,[1,2]]=v[:,[2,1]]; return a.tobytes()
def bl_index(wbytes,rows,bhlog,bpb):
    bh=1<<bhlog; wg=(wbytes+63)//64
    xs=np.arange(0,wbytes,bpb); ys=np.arange(rows)
    X,Y=np.meshgrid(xs,ys)
    gob=(Y//(8*bh))*wg*bh*512+(X//64)*bh*512+((Y%(8*bh))//8)*512
    x=X%64; y=Y%8
    return gob+(x//32)*256+(y//2)*64+((x%32)//16)*32+(y%2)*16+(x%16)
def bl_size(wbytes,rows,bhlog):
    bh=1<<bhlog; wg=(wbytes+63)//64; return wg*512*bh*((rows+8*bh-1)//(8*bh))
def deswz(data,w,h,bw,bh_,bpb,bhlog):
    bx=(w+bw-1)//bw; by=(h+bh_-1)//bh_
    idx=bl_index(bx*bpb,by,bhlog,bpb)
    a=np.frombuffer(s2swap(data),np.uint8)
    need=idx.max()+bpb
    if need>len(a): a=np.concatenate([a,np.zeros(need-len(a),np.uint8)])
    out=a[(idx[...,None]+np.arange(bpb)).reshape(-1)]
    return out.tobytes()
def swz(lin,w,h,bw,bh_,bpb,bhlog):
    bx=(w+bw-1)//bw; by=(h+bh_-1)//bh_
    idx=bl_index(bx*bpb,by,bhlog,bpb)
    out=np.zeros(bl_size(bx*bpb,by,bhlog),np.uint8)
    out[(idx[...,None]+np.arange(bpb)).reshape(-1)]=np.frombuffer(lin,np.uint8)
    return s2swap(out.tobytes())
FMT={0x1d:('bc4',4,4,8),0x1e:('bc5',4,4,16),0x2d:('astc',4,4,16),0x1c:('bc3',4,4,16),0x1a:('bc1',4,4,8)}
def decode(t,data):
    kind,bw,bh_,bpb=FMT[t['fmt']>>8]
    lin=deswz(data,t['w'],t['h'],bw,bh_,bpb,t['layout']&0xf)
    w4=(t['w']+3)//4*4; h4=(t['h']+3)//4*4
    if kind=='bc4': px=t2d.decode_bc4(lin,w4,h4)
    elif kind=='bc5': px=t2d.decode_bc5(lin,w4,h4)
    elif kind=='bc3': px=t2d.decode_bc3(lin,w4,h4)
    elif kind=='bc1': px=t2d.decode_bc1(lin,w4,h4)
    else: px=t2d.decode_astc(lin,w4,h4,4,4)
    im=Image.frombytes('RGBA',(w4,h4),px,'raw','BGRA')
    return im.crop((0,0,t['w'],t['h']))
# --- encoders (simple bounding-box endpoints) ---
def blocks(a,w,h):
    H=(h+3)//4*4; W=(w+3)//4*4
    p=np.zeros((H,W)+a.shape[2:],a.dtype); p[:h,:w]=a; p[h:,:w]=a[h-1:h]; p[:,w:]=p[:,w-1:w]
    return p.reshape(H//4,4,W//4,4,*a.shape[2:]).swapaxes(1,2).reshape(H//4,W//4,16,*a.shape[2:])
def enc_bc4(ch):  # ch: (by,bx,16) uint8
    c=ch.astype(np.int32); lo=c.min(-1); hi=c.max(-1)
    r0=hi; r1=lo; same=r0==r1
    pal=np.stack([r0,r1]+[((7-i)*r0+i*r1)//7 for i in range(1,7)],-1)  # r0>r1 mode
    d=np.abs(c[...,None]-pal[...,None,:]); ix=d.argmin(-1).astype(np.uint64); ix[same]=0
    bits=(ix<<(3*np.arange(16,dtype=np.uint64))).sum(-1)
    out=np.zeros(c.shape[:2]+(8,),np.uint8); out[...,0]=r0; out[...,1]=r1
    for k in range(6): out[...,2+k]=((bits>>np.uint64(8*k))&np.uint64(255)).astype(np.uint8)
    return out
def to565(c):
    return ((c[...,0].astype(np.int32)>>3)<<11)|((c[...,1].astype(np.int32)>>2)<<5)|(c[...,2].astype(np.int32)>>3)
def from565(v):
    r=(v>>11)&31; g=(v>>5)&63; b=v&31
    return np.stack([(r<<3)|(r>>2),(g<<2)|(g>>4),(b<<3)|(b>>2)],-1)
def enc_bc1(rgb):  # (by,bx,16,3)
    c=rgb.astype(np.int32); mean=c.mean(2,keepdims=True)
    cov=np.einsum('...ki,...kj->...ij',c-mean,c-mean)
    v=np.ones(c.shape[:2]+(3,))
    for _ in range(4): v=np.einsum('...ij,...j->...i',cov,v); v/=np.maximum(np.linalg.norm(v,axis=-1,keepdims=True),1e-6)
    proj=np.einsum('...ki,...i->...k',c-mean,v)
    e0=np.clip(mean[...,0,:]+v*proj.max(-1)[...,None],0,255); e1=np.clip(mean[...,0,:]+v*proj.min(-1)[...,None],0,255)
    a=to565(e0); b=to565(e1)
    sw=a<b; a2=np.where(sw,b,a); b2=np.where(sw,a,b); a,b=a2,b2
    eq=a==b; a=np.where(eq&(a<0xffff),a+0,a)
    p0=from565(a); p1=from565(b)
    pal=np.stack([p0,p1,(2*p0+p1)//3,(p0+2*p1)//3],-2)
    d=((c[...,:,None,:]-pal[...,None,:,:])**2).sum(-1); ix=d.argmin(-1).astype(np.uint32)
    ix[eq]=0
    bits=(ix<<(2*np.arange(16,dtype=np.uint32))).sum(-1).astype(np.uint32)
    out=np.zeros(c.shape[:2]+(8,),np.uint8)
    out[...,0]=a&255; out[...,1]=a>>8; out[...,2]=b&255; out[...,3]=b>>8
    for k in range(4): out[...,4+k]=(bits>>(8*k))&255
    return out
def encode(im,kind):
    a=np.asarray(im.convert('RGBA')); h,w=a.shape[:2]
    B=blocks(a,w,h)
    if kind=='bc4': e=enc_bc4(B[...,0])
    elif kind=='bc5': e=np.concatenate([enc_bc4(B[...,0]),enc_bc4(B[...,1])],-1)
    else: e=np.concatenate([enc_bc4(B[...,3]),enc_bc1(B[...,:3])],-1)
    return e.tobytes()
def pick_bh(rows):
    bh=16
    while bh>1 and (rows+7)//8<=bh//2: bh//=2
    return bh.bit_length()-1
def recode_tex(t,data,MINSIDE=256):
    """New (fmt,w,h,layout,bytes) or None."""
    f=t['fmt']>>8
    if t['mips']!=1 or t['arr']!=1 or t['depth']!=1 or t['dim']!=2 or t['samples']!=1: return None
    if f not in (0x1d,0x1e,0x2d) or max(t['w'],t['h'])<MINSIDE: return None
    im=decode(t,data)
    w,h=max(1,(t['w']+1)//2),max(1,(t['h']+1)//2)
    im=im.resize((w,h),Image.BOX)
    kind={0x1d:'bc4',0x1e:'bc5',0x2d:'bc3'}[f]
    nf=(0x1c<<8)|(t['fmt']&0xff) if f==0x2d else t['fmt']
    bpb=8 if kind=='bc4' else 16
    lin=encode(im,kind); bhl=pick_bh((h+3)//4)
    return nf,w,h,(t['layout']&~0xf)|bhl,swz(lin,w,h,4,4,bpb,bhl)
def recode_bntx(d,MINSIDE=256):
    b=s2bntx.parse(d); T=b['tex']; brtd=b['brtd']
    dsz,=struct.unpack_from('<Q',d,brtd+8); dstart=brtd+0x10
    order=sorted(range(len(T)),key=lambda i:T[i]['mo'][0])
    if T[order[0]]['mo'][0]!=dstart: return None
    hdr=bytearray(d[:dstart]); out=bytearray(); n=0
    for i in order:
        t=T[i]; data=d[t['mo'][0]:t['mo'][0]+t['imgsize']]
        r=recode_tex(t,data,MINSIDE)
        al=max(t['align'],1)
        while (dstart+len(out))%al: out.append(0)
        ns=dstart+len(out); bo=t['off']
        if r:
            nf,w,h,lay,nd=r; n+=1
            struct.pack_into('<I',hdr,bo+0x1c,nf); struct.pack_into('<II',hdr,bo+0x24,w,h)
            struct.pack_into('<I',hdr,bo+0x34,lay); struct.pack_into('<I',hdr,bo+0x50,len(nd)); data=nd
        else:
            data=d[t['mo'][0]:t['mo'][0]+t['imgsize']]
        mo=t['mo']
        for j in range(t['mips']): struct.pack_into('<Q',hdr,t['mipptr']+8*j,ns+(mo[j]-mo[0]) if not r else ns)
        out+=data
    if not n: return None
    last=T[order[-1]]; tail=d[last['mo'][0]+last['imgsize']:brtd+dsz]
    body=bytes(hdr)+bytes(out)+tail; ndsz=len(body)-brtd
    rlt,=struct.unpack_from('<I',d,0x18)
    if rlt!=brtd+dsz: return None
    rr=bytearray(d[rlt:]); struct.pack_into('<I',rr,4,len(body))
    nsec,=struct.unpack_from('<I',rr,8); ok=False
    for i in range(nsec):
        so=0x10+0x18*i; ptr,pos,size,idx,cnt=struct.unpack_from('<QIIII',rr,so)
        if pos==brtd: struct.pack_into('<I',rr,so+0xc,size-(dsz-ndsz)); ok=True
    if not ok: return None
    o=bytearray(body+bytes(rr)); struct.pack_into('<Q',o,brtd+8,ndsz)
    struct.pack_into('<I',o,0x18,len(body)); struct.pack_into('<I',o,0x1c,len(o))
    s2bntx.parse(bytes(o)); return bytes(o)
