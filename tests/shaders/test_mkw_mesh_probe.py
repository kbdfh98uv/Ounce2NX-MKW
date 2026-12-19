"""Synthetic cases only. The real MKW archive is not required for CI."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'games/mario-kart-world/tools'))
import mkw_mesh_probe as probe


class MeshProbe(unittest.TestCase):
    def test_inventory_rejects_missing_duplicate_and_changed_control(self):
        rows = [dict(stage='ms' if i < 19 else 'ts', key=i, control_sha256=str(i),
                     occurrences=[0] * (4 if i == 0 else 2)) for i in range(26)]
        census = [dict(r, records=len(r['occurrences'])) for r in rows]
        probe.check_census(rows, census)
        for changed in (census[:-1], census + [census[-1]],
                        census[:-1] + [dict(census[-1], control_sha256='changed')],
                        census[:-1] + [dict(census[-1], records=1)]):
            with self.assertRaises(ValueError):
                probe.check_census(rows, changed)
        with self.assertRaises(ValueError):
            probe.checked_tuples([dict(task=None, mesh='m', pixel='p', status='candidate')] * 30)
        with self.assertRaises(ValueError):
            probe.host_votes(b'unknown shader')

    def test_direct_shared_reservation_is_not_external_payload(self):
        info = dict(has_task=False, payload_bytes=128)
        contract = dict(has_task=False, payload_stride=128, bindings={'params': 0},
                        vertices=128, primitives=64, topology=3)
        self.assertTrue(probe.direct.direct_contract(info, contract))
        for wrong in (dict(has_task=True), dict(payload_stride=0), dict(bindings={'payload': 0})):
            self.assertFalse(probe.direct.direct_contract(info, dict(contract, **wrong)))

    def test_narrow_subgroup_is_a_blocker_even_with_matching_exports(self):
        shader = 'void main() {\n    o2n_mw_body();\n    barrier();\n}'
        entry = dict(kind='rectangle', wrapper=shader, bindings=[], layout={'shared': 4})
        with patch.object(probe.direct, 'run_case', return_value={'count': 16}):
            rows = probe.direct.probe(type('GL', (), {'compile': staticmethod(str)})(), entry, b'')
        self.assertIn('expected 64 triangles', rows[-1]['blocker'])

    def test_sparse_payload_keeps_lane_order_and_storage_history(self):
        for family in ('threshold', 'planes'):
            _, old, new, payload = probe.fixture(family, 0x80000009, 32)
            self.assertEqual(payload[:8], [0, 3, 0, 0, 0, 3, 31, 0])
            if family == 'planes':
                self.assertEqual(old[1][58:60], [probe.float_word(4), probe.GUARD])
                self.assertEqual(new[1][58:60], [0, probe.float_word(4)])
                self.assertEqual(new[1][26:28], old[1][26:28])
        with self.assertRaises(ValueError):
            probe.check_words('guard', [0, 0], [0, probe.GUARD])

    def test_expired_segments_do_not_write_the_terminal_or_inactive_lanes(self):
        _, _, history, payload = probe.fixture('planes', 0x80000009, 32)
        lanes = payload[4:4 + payload[1]]
        before, after = probe.expired_segments(history[1], lanes)
        changed = [i for i, (a, b) in enumerate(zip(before, after)) if a != b]
        self.assertEqual(changed, [12*i + 11 for i in (0, 96, 97, 98, 99, 992)])
        with self.assertRaisesRegex(ValueError, 'history'):
            probe.expired_segments(history[1], [2])

    def test_bounds_and_line_oracle(self):
        for i in range(5):
            uniforms, _, _, payload = probe.fixture(f'boxes{i}', 0x80000003, 31)
            self.assertEqual(uniforms[1], [1, 1, 32, 32])
            self.assertEqual(uniforms[2][4*(3+i)], 0x3e800000)
            self.assertEqual(len(payload), 352)
            self.assertEqual(payload[1], 2)
            self.assertEqual(payload[13:24:10], [0x3f800000, 0x40000000])
        vertices, primitives, indices = probe.geometry_expected(0x80000003, 31)
        self.assertEqual((len(vertices), len(primitives), len(indices)), (384, 32, 96))
        self.assertEqual(vertices[:6], [-.75, .25, 0, 1, 0, 0])
        self.assertEqual(vertices[-6:], [.75, -.5078125, 0, 1, 1, 1])
        self.assertEqual(indices[-6:], [60, 61, 62, 61, 63, 62])
        self.assertEqual(probe.geometry_expected(0, 32), ([], [], []))

    def test_synthetic_vote_across_subgroups(self):
        from test_mesh_wrap_gl import GL
        try:
            gl = GL()
        except (OSError, RuntimeError) as exc:
            self.skipTest(str(exc))
        src = b"""#version 450 core
layout(local_size_x=32) in;
layout(std430,binding=0) buffer Output {uint outMask[];};
void o2n_mw_body() {
    uint id=gl_SubGroupInvocationARB;
    if (id < 2u) return;
    uint m=unpackUint2x32(ballotARB(id == 31u || id == 1u || id == 9u)).x;
    outMask[id]=m & unpackUint2x32(gl_SubGroupLtMaskARB).x;
}
void main() { o2n_mw_body(); }
"""
        try:
            with patch.dict(probe.TASKS, {probe.mp.sha(src).hex(): 'probe'}):
                _, host = probe.host_votes(src)
            output = gl.buf([probe.GUARD] * 32)
            gl.run(gl.compile(host), dict(output=0), dict(output=output), 1)
            self.assertEqual(gl.read(output, 32), [probe.GUARD]*2 + [0]*8 + [512]*22)
        finally:
            gl.close()


if __name__ == '__main__':
    unittest.main()
