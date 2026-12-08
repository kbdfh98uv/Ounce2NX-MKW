"""Build a synthetic, non-game mesh-cert pack with actual Maxwell UAM."""
import pathlib
import struct
import subprocess
import sys
import tempfile

ROOT=pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'tools/host'))
import o2n_mesh_pack as mp

BUILD=b'MC1'+bytes(29)
PARAM='layout(std140,binding=0) uniform Params { uint tasks,first,children,capacity; } p;\n'
TASK='''#version 430
layout(local_size_x = 1) in;
'''+PARAM+'''layout(std430,binding=0) writeonly buffer Payload { uint payload[]; };
layout(std430,binding=1) writeonly buffer Counts { uint counts[]; };
void main(){uint g=gl_WorkGroupID.x;if(g>=p.tasks)return;payload[2u*g]=p.first+g;payload[2u*g+1u]=0u;counts[g]=1u;}
'''
MESH='''#version 430
layout(local_size_x = 1) in;
'''+PARAM+'''layout(std430,binding=3) writeonly buffer Vertices { uint vertices[]; };
layout(std430,binding=4) writeonly buffer Indices { uint indices[]; };
layout(std430,binding=5) writeonly buffer Counts { uint counts[]; };
'''
TASK_INPUT='''layout(std430,binding=0) readonly buffer Payload { uint payload[]; };
layout(std430,binding=1) readonly buffer Map { uvec2 map_data[]; };
layout(std430,binding=2) readonly buffer Args { uint args[]; };
'''
OUTPUT='''
for(uint v=0u;v<3u;v++){
    vec2 pos=v==0u?vec2(-0.75,-0.75):v==1u?vec2(0.75,-0.75):vec2(0.0,0.75);
    uint at=(g*3u+v)*5u;
    vertices[at]=floatBitsToUint(pos.x);vertices[at+1u]=floatBitsToUint(pos.y);
    vertices[at+2u]=0u;vertices[at+3u]=0x3f800000u;vertices[at+4u]=marker;
    indices[g*3u+v]=g*3u+v;
}
counts[g]=1u;}
'''
VERT='''#version 430
layout(std430,binding=0) readonly buffer Vertices { uint vertices[]; };
void main(){uint i=uint(gl_VertexID)*5u;gl_Position=vec4(uintBitsToFloat(vertices[i]),uintBitsToFloat(vertices[i+1u]),uintBitsToFloat(vertices[i+2u]),uintBitsToFloat(vertices[i+3u]));}
'''
FRAG='''#version 430
layout(location=0) out vec4 color;
void main(){color=vec4(0.0,1.0,0.0,1.0);}
'''

def plan(stage,bindings):
    return b'O2NMRB01'+bytes((stage,len(bindings),0,0))+b''.join(struct.pack('<4B2H',int(aux!=0),slot,7,0,aux,0) for aux,slot in bindings)

def build(uam,out):
    out=pathlib.Path(out);out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp=pathlib.Path(tmp);b=mp.Builder(uam,tmp)
        helpers=tuple(b.add(role,(ROOT/'src/runtime/shaders'/name).read_bytes(),local=threads) for role,name,threads in ((mp.COMPACT,'mesh_compact.comp',1),(mp.PREFIX,'mesh_finalize_prefix.comp',32),(mp.SCATTER,'mesh_finalize_scatter.comp',32)))
        indirect=b.add(mp.INDIRECT,(ROOT/'src/runtime/shaders/mesh_indirect.comp').read_bytes(),local=1)
        task=b.add(mp.TASK,TASK.encode(),plan(6,[(0,0),(1,0),(2,1)]),local=1)
        base=[(0,0),(5,3),(7,4),(8,5)]
        direct=b.add(mp.MESH,(MESH+'void main(){uint g=gl_WorkGroupID.x;if(g>=p.tasks)return;uint marker=p.first+g;'+OUTPUT).encode(),plan(7,base),local=1)
        paired=b.add(mp.MESH,(MESH+TASK_INPUT+'void main(){uint g=gl_WorkGroupID.x;if(args[4]!=0u||g>=args[3]||g>=p.capacity)return;uvec2 id=map_data[g];uint marker=payload[(id.x-p.first)*2u];'+OUTPUT).encode(),plan(7,base+[(1,0),(3,1),(4,2)]),local=1)
        vertex=b.add(mp.VERTEX,VERT.encode())
        src=tmp/'pixel.frag';dk=tmp/'pixel.dksh';src.write_text(FRAG)
        subprocess.run([str(b.uam),'-s','frag','-o',str(dk),str(src)],check=True,timeout=300)
        raw=dk.read_bytes();scratch,_,_=mp.dksh_info(raw,mp.PIXEL)
        if scratch>8192 or any(m['scratch']>8192 for m in b.modules):raise ValueError('certification scratch budget exceeded')
        pixel=bytes((4,0,0,0,0,0,0,0))+raw
        programs=[]
        for tk,ti,mi,payload in ((0,mp.NONE,direct,0),(1,task,paired,8)):
            programs.append(struct.pack('<3Q12I32s32s',tk,2,3,ti,mi,vertex,1,payload,3,1,3,20,0,0,0,mp.sha(FRAG.encode()),mp.sha(pixel)))
        mp.write_pack(out/'shaders.mesh.pack',BUILD,b.modules,programs,helpers,indirect)
        (out/'pixel.bin').write_bytes(pixel)

if __name__=='__main__':
    if len(sys.argv)!=3:sys.exit('usage: build_pack.py UAM OUTPUT_DIR')
    build(*sys.argv[1:])
