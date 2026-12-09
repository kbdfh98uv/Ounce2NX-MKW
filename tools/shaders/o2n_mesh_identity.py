"""Verify original NSO identity without materializing a full memory image."""
import hashlib
import pathlib
import struct
from o2n_shextract import lz4_block

def verify_main(path, build_id):
    """Require all three embedded segment hashes and bounded, exact spans."""
    path=pathlib.Path(path)
    if not isinstance(build_id,bytes) or len(build_id)!=32 or not any(build_id):
        raise ValueError("invalid expected build ID")
    with path.open("rb") as f:
        f.seek(0,2);file_size=f.tell();f.seek(0)
        h=f.read(0x100)
        if len(h)!=0x100 or h[:4]!=b"NSO0" or h[0x40:0x60]!=build_id:
            raise ValueError("independent main build ID mismatch")
        flags=struct.unpack_from("<I",h,0xc)[0]
        if flags&0x38!=0x38:
            raise ValueError("main NSO does not carry all three segment hashes")
        records=[];previous_file=0x100;previous_memory=0
        for i,name in enumerate(("text","rodata","data")):
            off,mem,size=struct.unpack_from("<III",h,0x10+i*0x10)
            stored=struct.unpack_from("<I",h,0x60+i*4)[0]
            if (not 0<size<=256<<20 or not 0<stored<=256<<20 or off<previous_file or
                mem<previous_memory or off+stored>file_size or mem+size>0x100000000):
                raise ValueError("invalid main NSO "+name+" span")
            if not flags&(1<<i) and stored!=size:
                raise ValueError("invalid uncompressed segment size")
            f.seek(off);raw=f.read(stored)
            try:seg=lz4_block(raw,size) if flags&(1<<i) else raw
            except Exception as e:raise ValueError("main NSO "+name+" decompression failed") from e
            digest=hashlib.sha256(seg).digest()
            if len(raw)!=stored or len(seg)!=size or digest!=h[0xa0+32*i:0xc0+32*i]:
                raise ValueError("main NSO "+name+" segment hash mismatch")
            records.append(dict(segment=name,bytes=size,sha256=digest.hex()))
            previous_file=off+stored;previous_memory=mem+size
            del raw,seg
        f.seek(0);sha=hashlib.sha256()
        for chunk in iter(lambda:f.read(1<<20),b""):sha.update(chunk)
    return dict(build_id=build_id.hex(),file_bytes=file_size,sha256=sha.hexdigest(),segments=records)
