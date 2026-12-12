"""cutmulti.py: cut every 2D (and 2D array) texture of a Switch 2 BNTX, any count, to at most MAX px.
Each texture's mip pointer table keeps its length (the relocation table is left alone): pointers past
the kept levels repeat the last kept one."""
import struct,s2bntx
def cut(d,MAX):
    b=s2bntx.parse(d); T=b['tex']; brtd=b['brtd']
    assert d[brtd:brtd+4]==b'BRTD'
    dsz,=struct.unpack_from('<Q',d,brtd+8); dstart=brtd+0x10
    order=sorted(range(len(T)),key=lambda i:T[i]['mo'][0])
    if T[order[0]]['mo'][0]!=dstart: return None,'layout'
    for a,c in zip(order,order[1:]):
        if T[a]['mo'][0]+T[a]['imgsize']>T[c]['mo'][0]: return None,'overlap'
    hdr=bytearray(d[:dstart]); out=bytearray(); ncut=0
    last=T[order[-1]]
    for i in order:
        t=T[i]; m=t['mips']; mo=t['mo']; w,h=t['w'],t['h']
        k=0
        if t['dim']==2 and t['depth']==1 and t['samples']==1 and t['arr']==1:
            while max(w>>k,h>>k)>MAX and k<m-1: k+=1
        al=max(t['align'],1)
        while (dstart+len(out))%al: out.append(0)
        ns=dstart+len(out); delta=mo[k]
        part=d[mo[k]:mo[0]+t['imgsize']]
        out+=part
        bo=t['off']; mp=t['mipptr']
        if k:
            ncut+=1
            struct.pack_into('<H',hdr,bo+0x16,m-k)
            struct.pack_into('<II',hdr,bo+0x24,max(1,w>>k),max(1,h>>k))
            struct.pack_into('<I',hdr,bo+0x50,len(part))
        for j in range(m):
            src=mo[min(j+k,m-1)]
            struct.pack_into('<Q',hdr,mp+8*j,ns+(src-delta))
    if not ncut: return None,'small'
    # what followed the last image inside the block (padding), kept in length modulo alignment
    tail=d[last['mo'][0]+last['imgsize']:brtd+dsz]
    body=bytes(hdr)+bytes(out)+tail
    ndsz=len(body)-brtd
    rlt,=struct.unpack_from('<I',d,0x18)
    if rlt!=brtd+dsz: return None,'rlt pos'
    r=bytearray(d[rlt:]); assert r[:4]==b'_RLT'
    struct.pack_into('<I',r,4,len(body))
    nsec,=struct.unpack_from('<I',r,8); fixed=False
    for i in range(nsec):
        so=0x10+0x18*i; ptr,pos,size,idx,cnt=struct.unpack_from('<QIIII',r,so)
        if pos==brtd: struct.pack_into('<I',r,so+0xc,size-(dsz-ndsz)); fixed=True
    if not fixed: return None,'rlt sec'
    o=bytearray(body+bytes(r)); struct.pack_into('<Q',o,brtd+8,ndsz)
    struct.pack_into('<I',o,0x18,len(body)); struct.pack_into('<I',o,0x1c,len(o))
    s2bntx.parse(bytes(o))
    return bytes(o),'mcut%d'%ncut
