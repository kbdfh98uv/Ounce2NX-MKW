import struct
class B:
    def __init__(s,d):
        s.d=d; assert d[:2]==b'YB'
        s.ver,s.ko,s.so,s.ro=struct.unpack_from('<HIII',d,2)
        s.keys=s.strtab(s.ko) if s.ko else []; s.strs=s.strtab(s.so) if s.so else []
    def strtab(s,o):
        n=struct.unpack_from('<I',s.d,o)[0]>>8
        offs=struct.unpack_from('<%dI'%(n+1),s.d,o+4)
        return [s.d[o+offs[i]:s.d.index(b'\0',o+offs[i])].decode() for i in range(n)]
    def val(s,t,v,at):
        d=s.d
        if t==0xA0: return s.strs[v]
        if t==0xD0: return bool(v)
        if t==0xD1: return struct.unpack('<i',struct.pack('<I',v))[0]
        if t==0xD2: return ('f',struct.unpack('<f',struct.pack('<I',v))[0],at)
        if t==0xD3: return v
        if t in (0xC0,0xC1): return s.node(v)
        if t==0xD4: return struct.unpack_from('<q',d,v)[0]
        if t==0xD5: return struct.unpack_from('<Q',d,v)[0]
        if t==0xD6: return struct.unpack_from('<d',d,v)[0]
        if t==0xFF: return None
        return ('?%x'%t,v)
    def node(s,o):
        d=s.d; t=d[o]; n=struct.unpack_from('<I',d,o)[0]>>8
        if t==0xC1:
            out={}
            for i in range(n):
                e=o+4+8*i; k=struct.unpack_from('<I',d,e)[0]&0xffffff; tt=d[e+3]; v=struct.unpack_from('<I',d,e+4)[0]
                out[s.keys[k]]=s.val(tt,v,e+4)
            return out
        if t==0xC0:
            ts=d[o+4:o+4+n]; base=o+4+((n+3)&~3)
            return [s.val(ts[i],struct.unpack_from('<I',d,base+4*i)[0],base+4*i) for i in range(n)]
        return ('node?%x'%t,)
    def root(s): return s.node(s.ro)
