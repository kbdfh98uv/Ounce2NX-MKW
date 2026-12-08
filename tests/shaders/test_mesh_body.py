"""Private body prep tests, no C# compiler/GPU claims."""
import hashlib
import json
import pathlib
import sys
import tempfile
import unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[2]/'tools/shaders'))
import o2n_mesh_body as m
from test_mesh_isbe import fixture


def capture(src, ctl, code, stage):
    raw=hashlib.sha256(ctl+code).hexdigest();key=hashlib.sha256(ctl[:0x30]+bytes(4)+ctl[0x34:0x48]+code).hexdigest()[:16]
    stem=stage+'-'+key+'-'+raw
    row=dict(stage=stage,key=key,raw_sha256=raw,control=stem+'.ctl',code=stem+'.code')
    (src/row['control']).write_bytes(ctl);(src/row['code']).write_bytes(code)
    return row


class Body(unittest.TestCase):
    def test_inputs_and_blockers(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp);src=p/'src';src.mkdir();dst=p/'dst'
            ctl,code=fixture();rows=[capture(src,ctl,code,'ms')]
            ctl2,code2=fixture(kind=6);rows.append(capture(src,ctl2,code2,'ts'))
            ctl3,code3=fixture(payload=65535);rows.append(capture(src,ctl3,code3,'ms'))
            (src/'mesh_inventory.json').write_text(json.dumps(dict(schema=1,shaders=rows)))
            jobs,report=m.prepare(src,dst)
            self.assertEqual(len(jobs),2);self.assertEqual(len(report),3);self.assertTrue(report[-1]['blockers'])
            self.assertEqual(pathlib.Path(jobs[0]['code']).read_bytes(),code[0x80:0x100]);self.assertEqual(pathlib.Path(jobs[0]['c1']).read_bytes(),code[0x100:])
            self.assertEqual(jobs[0]['stage_bank'],26);self.assertNotIn('stage_bank',jobs[1]);self.assertEqual(jobs[1]['stage'],'cs')
            self.assertEqual(json.loads((dst/'jobs.json').read_text()),jobs)
            with self.assertRaises(FileExistsError): m.prepare(src,dst)
    def test_modified_capture(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp);src=p/'src';src.mkdir();c,k=fixture();row=capture(src,c,k,'ms')
            (src/'mesh_inventory.json').write_text(json.dumps(dict(schema=1,shaders=[row])))
            (src/row['code']).write_bytes(b'bad')
            with self.assertRaisesRegex(ValueError,'hash mismatch'): m.prepare(src,p/'dst')

if __name__=='__main__': unittest.main(verbosity=2)
