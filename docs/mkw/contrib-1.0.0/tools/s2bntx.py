"""Switch 2 ('Ounc') BNTX: parse and cut top mip levels. Game data stays local."""
import struct
def parse(d):
    assert d[:4]==b'BNTX' and d[0x20:0x24]==b'Ounc', d[0x20:0x24]
    cnt,=struct.unpack_from('<I',d,0x24); arr,brtd=struct.unpack_from('<QQ',d,0x28)
    tex=[]
    for i in range(cnt):
        bo,=struct.unpack_from('<Q',d,arr+8*i)
        assert d[bo:bo+4]==b'BRTI'
        t=dict(off=bo)
        (t['flags'],t['dim'],t['tile'],t['swz'],t['mips'],t['samples'],t['fmt'],t['access'],t['w'],t['h'],
         t['depth'],t['arr'],t['layout'],t['x100c9'])=struct.unpack_from('<BBHHHIIIIIIIII',d,bo+0x10)
        t['imgsize'],t['align']=struct.unpack_from('<II',d,bo+0x50)
        t['mipptr'],=struct.unpack_from('<Q',d,bo+0x70)
        t['mo']=[struct.unpack_from('<Q',d,t['mipptr']+8*m)[0] for m in range(t['mips'])]
        tex.append(t)
    return dict(cnt=cnt,brtd=brtd,tex=tex)
