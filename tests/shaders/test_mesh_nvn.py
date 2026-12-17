"""NVN2 typed record and private pack discovery, host-only. Real recorder, mock replay environment."""
import pathlib
import subprocess
import tempfile
import unittest
from test_mesh_pack import Fixture, ROOT


def function(source, name):
    start=source.index('static void '+name+'(')
    end=source.index('\n}',start)+2
    return source[start:end]


class NvnIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();p=pathlib.Path(cls.tmp.name)
        f=Fixture(p);f.build();cls.fx=f
        src=(ROOT/'src/runtime/nvn.c').read_text()
        rec='\n'.join(function(src,n) for n in ('nvnCommandBufferDrawMeshTasks','nvnCommandBufferDrawMeshTasksIndirect'))
        # Compile actual API recorders and the original call/copy walker.
        (p/'rec.h').write_text(rec)
        dk=(ROOT/'src/runtime/nvn_dk.c').read_text()
        (p/'bind.h').write_text(function(dk, 'shader_visibility')+'\n'+
            dk[dk.index('static uint32_t nvn_stage_mask_to_dk('):dk.index('/* Lazy discovery and replay preflight.')])
        cls.exe=p/'mesh-nvn'
        subprocess.run(['cc','-std=c99','-Wall','-Wextra','-Werror','-O2','-Iinclude','-I'+str(p),
                        'tests/shaders/mesh_nvn_mock.c','src/common/mesh_nvn.c','src/common/mesh_pack.c',
                        'src/common/mesh_plan.c','src/common/mesh_binding.c','src/common/codec.c','src/common/util.c','src/common/nvn_cmd.c','-o',str(cls.exe)],cwd=ROOT,check=True)
        cls.args=[str(cls.exe),str(p/'out/shaders.mesh.pack'),str(p/'shaders.fix.pack')]+[f.stems[k].split('-')[1] for k in ('ts','ms','direct')]
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def test_file_discovery_and_exact_tuple(self):subprocess.run(self.args+['0'],check=True)
    def test_original_command_recording_and_replay(self):subprocess.run(self.args+['1'],check=True)
    def test_program_binding_isolation(self):subprocess.run(self.args+['2'],check=True)
    def test_mixed_program_masks(self):subprocess.run(self.args+['4'],check=True)
    def test_activation_ranges_fail_closed(self):subprocess.run(self.args+['3'],check=True)

if __name__=='__main__':unittest.main(verbosity=2)
