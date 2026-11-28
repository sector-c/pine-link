import unittest
from arcade_profiles import EX, JP, ee_address
from engines.cobra_native_diagnostics import NativeInitSample, ANCHORS, OFFSETS, sample_native_init


class NativeInitTests(unittest.TestCase):
    def test_worker_and_binding(self):
        self.assertEqual(NativeInitSample(0, 0, 0, 0, 0).state,
                         'receiver-worker-not-observed')
        self.assertEqual(NativeInitSample(11, 0, 0, 0xffffffff, 0).state,
                         'netcnfif-binding-not-observed')
        self.assertEqual(NativeInitSample(11, 1, 0xc0060, 0xffffffff, 0).state,
                         'netcnfif-bound-no-active-rpc-observed')
        self.assertEqual(NativeInitSample(11, 1, 0xc0060, 13, 1).state,
                         'netcnfif-rpc-active-observed')

    def test_inconsistent_binding_is_not_readiness(self):
        for bound, server in ((0, 1), (1, 0), (2, 1)):
            self.assertEqual(NativeInitSample(11, bound, server, 13, 1).state,
                             'rpc-binding-transition-or-inconsistent')

    def test_two_revision_anchors(self):
        self.assertEqual(set(ANCHORS), {'cobra.ex', 'cobra.jp'})
        self.assertTrue(all(len(v) == 4 for v in ANCHORS.values()))

    def test_guarded_sample_both_revisions(self):
        for profile in (EX, JP):
            class Client:
                def info(self): return ('nm00021', '00000000', ''), 0
                def read(self, addr): return memory.get(addr, 0)
            memory = {ee_address(a): w for a,w in profile.signatures + ANCHORS[profile.id]}
            memory.update({ee_address(o + profile.data_delta): v for o,v in
                           zip(OFFSETS, (11, 1, 0xc0060, 0xffffffff, 0))})
            c = Client()
            self.assertEqual(sample_native_init(c, profile).state,
                             'netcnfif-bound-no-active-rpc-observed')
            memory[ee_address(ANCHORS[profile.id][0][0])] = 0
            with self.assertRaisesRegex(RuntimeError, 'diagnostic signature'):
                sample_native_init(c, profile)
