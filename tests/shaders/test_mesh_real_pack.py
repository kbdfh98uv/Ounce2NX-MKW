"""Check explicit review and exact pixel recompilation using existing fixtures."""
import pathlib
import tempfile
import unittest
import json
import hashlib
import struct
from test_mesh_pack import Fixture, ROOT, BUILD
from test_mesh_vertex import link
from test_agl import control
import o2n_mesh_real_pack as realpack
import o2n_mesh_real as real
from test_mesh_sph import nso_bytes

class RealPack(unittest.TestCase):
    def fixture(self,p):
        f=Fixture(p)
        (p/'main').write_bytes(nso_bytes(BUILD))
        cap=p/"real";cap.mkdir();f.capture.rename(cap/"mesh")
        pixels=cap/"pixels";pixels.mkdir()
        ctl=control();code=bytearray(256);struct.pack_into("<I",code,0,0x1482)
        code[0x18]=0x0a;code[0x19]=1
        ident=real.stem_for("ps",ctl,code);(pixels/(ident+".ctl")).write_bytes(ctl);(pixels/(ident+".code")).write_bytes(code)
        pixel=ident.split("-")[1]
        pairs=dict(schema=1,groups=[dict(id=0,status="candidate",variation=0,task=None,mesh=f.stems["direct"],pixel=ident),
                                      dict(id=1,status="blocked")])
        real.dump(cap/"pairing.json",pairs)
        tr=p/"translation";tr.mkdir();f.glsl.rename(tr/"mesh-glsl");f.wrapped.rename(tr/"wrapped")
        (tr/"pixel-glsl").mkdir();g=tr/"pixel-glsl"/(ident+".glsl");g.write_text((p/"pixel.glsl").read_text())
        m=g.with_suffix(".json");real.dump(m,dict(key=ident,stage="ps",program_stage="Fragment",cbufs=[],sbufs=[],textures=[],images=[]))
        def artifact(folder,key):
            return dict(glsl=real.digest((tr/folder/(key+".glsl")).read_bytes()),reflection=real.digest((tr/folder/(key+".json")).read_bytes()))
        ms=f.stems["direct"]
        real.dump(tr/"translation.json",dict(schema=1,capture_sha256=real.digest((cap/"pairing.json").read_bytes()),translations=[
            dict(mode="mesh-body",passed=[ms],artifacts={ms:artifact("mesh-glsl",ms)}),
            dict(mode="glsl",passed=[ident],artifacts={ident:artifact("pixel-glsl",ident)})]))
        review=p/"review.json";r=realpack.template(cap,tr,review)
        self.assertEqual(len(r["programs"]),1);self.assertFalse(r["programs"][0]["reviewed"])
        with self.assertRaisesRegex(ValueError,"no explicitly"):realpack.selected(cap,tr,r)
        _,lk=link(True);r["programs"][0].update(reviewed=True,link=lk,evidence="synthetic only")
        real.dump(review,r)
        # Existing mock UAM creates structural DKSH, extend it for frag.
        f.uam.write_text(f.uam.read_text().replace("0 if stage=='vert' else 5","0 if stage=='vert' else 1 if stage=='frag' else 5"))
        return f,cap,tr,review,ident,pixel

    def test_build_subset_and_existing_pixel_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp);f,cap,tr,review,ident,pixel=self.fixture(p)
            def build(out,pack=None):return realpack.build(cap,tr,review,p/"main",BUILD.hex(),f.uam,p/out,pack)
            a=build("subset")
            self.assertEqual(a["program_count"],1);self.assertFalse(a["runtime_ready"])
            self.assertEqual(a["pixel_pack"],"isolated subset only")
            self.assertTrue((p/"subset/shaders.mesh.pack").is_file())
            conv=p/"subset/shaders.pack";a=build("exact",conv)
            self.assertEqual(a["pixel_pack"],"existing exact match")
            self.assertFalse((p/"exact/shaders.pack").exists())
            data=bytearray(conv.read_bytes());data[-1]^=1;conv.write_bytes(data)
            with self.assertRaisesRegex(ValueError,"differs"):build("bad",conv)
            self.assertFalse((p/"bad").exists())
    def test_refuse_unreviewed_or_changed_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp);f,cap,tr,review,ident,pixel=self.fixture(p);r=real.load(review)
            r["programs"][0]["id"]=1
            with self.assertRaisesRegex(ValueError,"blocked"):realpack.selected(cap,tr,r)
            r=real.load(review);g=tr/"pixel-glsl"/(ident+".glsl");g.write_text(g.read_text()+"\n")
            with self.assertRaisesRegex(ValueError,"changed"):realpack.selected(cap,tr,r)

if __name__=="__main__":unittest.main()
