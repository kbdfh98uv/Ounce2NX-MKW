"""Actual command encoder + synthetic pack, real Deko3D header/mock driver."""
import os
import pathlib
import subprocess
import tempfile
import unittest
from test_mesh_pack import Fixture, ROOT
from test_mesh_vertex import link

@unittest.skipUnless(os.environ.get('O2N_DEKO_INCLUDE'), 'Deko3D header path not supplied')
class Execution(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();p=pathlib.Path(cls.tmp.name)
        f=Fixture(p)
        source,linkage=link(False);(p/'pixel-vertex-only.glsl').write_text(source)
        f.spec['programs'][1].update(pixel_glsl='pixel-vertex-only.glsl',link=linkage);f.save();f.build()
        (p/'pixel-task').write_bytes((p/'shaders.fix.pack').read_bytes()[32:])
        (p/'pixel-direct').write_bytes((p/'shaders.1.pack').read_bytes()[32:])
        (p/'pixel-vertex-only').write_bytes((p/'shaders.pack').read_bytes()[48:48+520])
        cls.exe=p/'mesh-exec'
        subprocess.run(['cc','-std=c99','-Wall','-Wextra','-Werror','-O2','-Iinclude','-isystem',os.environ['O2N_DEKO_INCLUDE'],
                        'tests/shaders/mesh_exec_mock.c','src/runtime/nvn_mesh_exec.c','src/runtime/nvn_mesh_bind.c','src/runtime/nvn_mesh_arena.c','src/runtime/nvn_mesh_session.c','src/common/mesh_nvn.c',
                        'src/common/mesh_binding.c','src/common/mesh_pack.c','src/common/mesh_plan.c','src/common/codec.c','src/common/util.c',
                        '-o',str(cls.exe)],cwd=ROOT,check=True)
        f.spec['indirect_abi']='count-first-u32-reference';f.save();f.build('indirect')
        cls.indirect_pack=str(p/'indirect/shaders.mesh.pack')
        cls.args=[str(cls.exe),str(p/'out/shaders.mesh.pack'),str(p/'pixel-task'),str(p/'pixel-direct'),str(p/'pixel-vertex-only')]+[f.stems[k].split('-')[1] for k in ('ts','ms','direct')]
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def test_task_direct_and_warm_residency(self):subprocess.run(self.args+['0'],check=True)
    def test_preflight_no_gpu_commands(self):subprocess.run(self.args+['1'],check=True)
    def test_vertex_only_adapter(self):subprocess.run(self.args+['3'],check=True)
    def test_arena_real_encoder_and_retirement(self):subprocess.run(self.args+['4'],check=True)
    def test_arena_budget_exhaustion_and_fault(self):subprocess.run(self.args+['5'],check=True)
    def test_service_session_file_to_fence(self):subprocess.run(self.args+['6'],check=True)
    def test_uncertain_submit_quarantine(self):subprocess.run(self.args+['7'],check=True)
    def test_qualified_sync_and_retirement(self):subprocess.run(self.args+['8'],check=True)
    def test_indirect_v1_rejected_and_v2_recorded(self):
        subprocess.run(self.args+['9'],check=True)
        args=self.args.copy();args[1]=self.indirect_pack;subprocess.run(args+['9'],check=True)
    def test_corruption_driver_and_upload_failure(self):subprocess.run(self.args+['2'],check=True)

if __name__=='__main__':unittest.main(verbosity=2)
