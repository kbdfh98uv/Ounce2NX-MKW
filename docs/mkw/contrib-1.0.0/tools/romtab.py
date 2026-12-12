"""romtab.py IMAGE_OR_PARTS_DIR: read the RomFS file table of the packed RomFS image
(o2n-romfs.img, or its .o2n-parts folder of 0xFFFF0000-byte parts) and write
romtab.pkl (header + raw dir/file tables, used by mkpack to patch file sizes) and
files.pkl ({path: (image offset, size)}, used by every other tool)."""
import os,struct,pickle,sys
PART=0xFFFF0000
src=sys.argv[1] if len(sys.argv)>1 else None
def rd(off,n):
    if os.path.isfile(src):
        with open(src,'rb') as f: f.seek(off); return f.read(n)
    out=b''
    while n>0:
        part=off//PART; po=off%PART; m=min(n,PART-po)
        with open(os.path.join(src,str(part)),'rb') as f: f.seek(po); out+=f.read(m)
        off+=m; n-=m
    return out
def tables(v,dm,fm):
    def name(t,o,at): n=struct.unpack_from('<I',t,o+at)[0]; return t[o+at+4:o+at+4+n].decode()
    files={}
    def walk(d,path):
        par,sib,child,fil,hs=struct.unpack_from('<5I',dm,d)
        f=fil
        while f!=0xFFFFFFFF:
            p,s,off,size,hsib=struct.unpack_from('<IIQQI',fm,f)
            files[path+name(fm,f,0x1c)]=(v[9]+off,size); f=s
        c=child
        while c!=0xFFFFFFFF:
            walk(c,path+name(dm,c,0x14)+'/'); c=struct.unpack_from('<I',dm,c+4)[0]
    walk(0,'')
    return files
if __name__=='__main__':
    v=struct.unpack('<10Q',rd(0,0x50))
    dm=rd(v[3],v[4]); fm=rd(v[7],v[8])
    pickle.dump(dict(hdr=v,dm=dm,fm=fm),open('romtab.pkl','wb'))
    files=tables(v,dm,fm); pickle.dump(files,open('files.pkl','wb'))
    print(len(files),'files')
