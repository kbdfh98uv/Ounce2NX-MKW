"""Synthetic original BAHS groups, exact captures and fail-closed candidates."""
import json
import pathlib
import struct
import tempfile
import unittest
from test_agl import control, sarc
import o2n_mesh_real as real

def fixture(groups, missing=None, task_flag=True):
    stages=[st for group in groups for st in group]
    n=len(stages);arr=0x40;end=arr+8+n*0x200
    region=(end+8+len(groups)*16+255)&~255
    d=bytearray(region+n*0x100);d[:4]=b"BAHS"
    struct.pack_into("<II",d,0x18,n*0x100,region)
    struct.pack_into("<II",d,arr,8+n*0x200,n)
    for i,st in enumerate(stages):
        r=arr+8+i*0x200;c=control({"ts":6,"ms":7}.get(st,0))
        struct.pack_into("<2H",c,0x58,32,128)
        if st=="ms":
            c[0x5e]=task_flag;c[0x5f]=3;struct.pack_into("<2H",c,0x60,4,2)
        struct.pack_into("<II",d,r,0x200,{"vs":0,"ps":1,"ts":4,"ms":5}[st])
        if i==missing:continue
        struct.pack_into("<IIIi",d,r+16,i*0x100,0,len(c),0x68)
        d[r+0x78:r+0x78+len(c)]=c
        struct.pack_into("<I",d,region+i*0x100,{"ps":0x1482,"vs":0x0481}.get(st,0))
        d[region+(i+1)*0x100-1]=i
    struct.pack_into("<II",d,end,8+len(groups)*16,len(groups))
    base=0
    for i,group in enumerate(groups):
        mask=sum(1<<k for k in {{"vs":0,"ps":1,"ts":4,"ms":5}[st] for st in group})
        struct.pack_into("<4I",d,end+8+i*16,16,0,mask,base);base+=len(group)
    return bytes(d)

class MeshReal(unittest.TestCase):
    def run_capture(self,raw,archive=False):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        p=pathlib.Path(tmp.name);f=p/"target.sharcb"
        if archive:
            # Existing fixture has member name 'a'; select explicitly.
            raw=sarc(raw)
        f.write_bytes(raw);r=real.prepare(f,p/"capture",member="a" if archive else real.MEMBER)
        return p,r
    def test_variations_and_exact_pixels(self):
        p,r=self.run_capture(fixture([["ps","ts","ms"],["ps","ts","ms"],["vs","ps"]]),True)
        self.assertEqual((r["mesh_records"],r["unique_stage_keys"],r["candidates"]),(4,4,2))
        self.assertEqual([x["variation"] for x in r["groups"]],[0,1])
        self.assertFalse(r["runtime_ready"])
        for row in r["groups"]:
            self.assertTrue(row["review_required"])
            for key in ("task","mesh","pixel"):
                self.assertIsNotNone(row[key])
        jobs=real.pixel_jobs(p/"capture",p/"jobs")
        self.assertEqual(len(jobs),2);self.assertEqual({j["stage_bank"] for j in jobs},{29})
        for j in jobs:self.assertEqual(pathlib.Path(j["code"]).stat().st_size,256)
        f=next((p/"capture"/"pixels").glob("*.code"));f.write_bytes(b"tampered")
        with self.assertRaises(ValueError):real.pixel_jobs(p/"capture",p/"badjobs")
    def test_missing_ambiguous_and_cross_group(self):
        cases=[(fixture([["ps","ts","ms","ps"]]),"ambiguous"),
               (fixture([["ts","ms"],["ps"]]),"ambiguous"),
               (fixture([["ps","ts","ms"]],missing=2),"unresolved"),
               (fixture([["ps","ms"]]),"task flag"),
               (fixture([["ps","ts","ms","vs"]]),"ambiguous"),
               (fixture([["ts","ps","ms"]]),"order/stage"),
               (fixture([["ps","ts","ms","ps","ms","ts"]]),"order/stage")]
        for raw,reason in cases:
            with self.subTest(reason=reason):
                _,r=self.run_capture(raw)
                self.assertEqual(r["candidates"],0)
                self.assertIn(reason,r["groups"][0]["reason"])
    def test_repeated_program_variations(self):
        _,r=self.run_capture(fixture([["ps","ts","ms"]*5]))
        self.assertEqual(r["candidates"],5)
        self.assertEqual(r["unique_candidates"],5)
        self.assertEqual([x["subvariation"] for x in r["groups"]],list(range(5)))
        self.assertEqual([x["record_range"] for x in r["groups"]],[[i*3,i*3+3] for i in range(5)])
        _,r=self.run_capture(fixture([["ps","ms"]*4],task_flag=False))
        self.assertEqual(r["candidates"],4)
        self.assertTrue(all(x["stage_mask"]==0x22 for x in r["groups"]))
    def test_direct_and_invalid_variation(self):
        raw=fixture([["ps","ms"]],task_flag=False)
        _,r=self.run_capture(raw)
        self.assertEqual(r["candidates"],1);self.assertIsNone(r["groups"][0]["task"])
        bad=bytearray(raw);struct.pack_into("<I",bad,0x40+8+2*0x200,0xffffffff)
        _,r=self.run_capture(bad)
        self.assertEqual(r["mesh_records"],1);self.assertEqual(r["candidates"],0)
        self.assertIn("no validated variation",r["groups"][0]["reason"])
    def test_no_target_leaves_no_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp);f=p/"wrong.sarc";f.write_bytes(sarc(fixture([["ps","ms"]],task_flag=False)))
            with self.assertRaises(ValueError):real.prepare(f,p/"capture")
            self.assertFalse((p/"capture").exists())

if __name__=="__main__":
    unittest.main()
