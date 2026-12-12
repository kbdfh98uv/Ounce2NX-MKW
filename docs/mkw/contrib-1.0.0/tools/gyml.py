import os as _os
ROMFS=_os.environ.get('MKW_ROMFS','romfs').rstrip('/')+'/'  # the dump's romfs folder
OUTD=_os.environ.get('MKW_OUT','out').rstrip('/')+'/'      # where cut files and the pack go
import zstandard,struct,byml
R=ROMFS
G='System/GymlArchive/general_format.Product_100.sarc.zs'
d=zstandard.ZstdDecompressor().decompress(open(R+G,'rb').read(),max_output_size=1<<31)
hl,bom,size,doff=struct.unpack_from('<HHII',d,4); n=struct.unpack_from('<H',d,hl+6)[0]
nt=hl+12+16*n; names=d[nt+8:doff]; ents={}
for k in range(n):
    h,a,s,e=struct.unpack_from('<IIII',d,hl+12+16*k)
    ents[names[(a&0xffffff)*4:].split(b'\0')[0].decode()]=(doff+s,doff+e)
def get(nm): s,e=ents[nm]; return byml.B(d[s:e]).root()
def show(x,ind=0):
    pad='  '*ind
    if isinstance(x,dict):
        for k,v in x.items():
            if isinstance(v,(dict,list)) and v and not (isinstance(v,list) and all(isinstance(i,tuple) for i in v)): print(pad+k+':'); show(v,ind+1)
            else: print(pad+k+': '+fmt(v))
    elif isinstance(x,list):
        for i,v in enumerate(x): print(pad+'- '); show(v,ind+1)
    else: print(pad+fmt(x))
def fmt(v):
    if isinstance(v,tuple) and v and v[0]=='f': return '%g'%v[1]
    if isinstance(v,list): return '['+', '.join(fmt(i) for i in v)+']'
    return repr(v)
