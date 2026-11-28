"""Offline tests: no PCSX2 writes."""
import unittest
from research.gt3.hook_transaction import HookTransaction, Phase, checked_sites
from research.gt3.hook_audit import _jal, RPC_TARGETS, AuditRejected


def rows(base=0x0092b540):
    call=(0x26e8f0,0x26ea00,0x26ea68,0x26eac4,0x26eb04,0x26ebf0,0x26ec90)
    check=(0x26e8ac,0x26e97c,0x26ebb4,0x26ec60)
    return [{'address':f'{a:#010x}',
             'original':f'{_jal(RPC_TARGETS[k],a):#010x}',
             'proposed':f'{_jal(base+(0 if k=="rpc_call" else 0x1a0),a):#010x}',
             'symbol':k}
            for k,seq in (('rpc_call',call),('rpc_check',check)) for a in seq]


class Pine:
    def __init__(self,sites):
        self.memory={s.address:s.original for s in sites}
        self.status=1
        self.writes=[]
        self.fail_at=None
    def info(self):return (('pbpx-95503','8aa991b0','1.10'),self.status)
    def words(self,addresses):return tuple(self.memory[a] for a in addresses)
    def write_words(self,entries):
        for a,v in entries:
            if a==self.fail_at:raise OSError('unconfirmed PINE write')
            self.writes.append((a,v));self.memory[a]=v


class HookTransactionTests(unittest.TestCase):
    def setUp(self):
        self.sites=checked_sites(rows())
        self.p=Pine(self.sites)
        self.x=HookTransaction(self.p,rows())

    def test_complete_paused_roundtrip(self):
        self.x.preflight()
        self.x.install(disposable_research_confirmed=True)
        self.assertEqual(self.x.phase,Phase.PATCHED)
        self.x.restore()
        self.assertEqual(self.x.phase,Phase.RESTORED)
        self.assertEqual(tuple(self.p.memory[s.address] for s in self.sites),
                         tuple(s.original for s in self.sites))
        self.assertEqual(len(self.p.writes),22)

    def test_no_implicit_authorization(self):
        self.x.preflight()
        with self.assertRaises(RuntimeError):self.x.install()
        self.assertFalse(self.p.writes)

    def test_running_vm_never_written(self):
        self.p.status=0
        with self.assertRaises(RuntimeError):self.x.preflight()
        self.assertEqual(self.x.phase,Phase.FAULTED)
        self.assertFalse(self.p.writes)

    def test_wrong_original_refused_before_write(self):
        self.p.memory[self.sites[-1].address]=0
        with self.assertRaises(RuntimeError):self.x.preflight()
        self.assertFalse(self.p.writes)

    def test_partial_write_faults_and_can_restore_only_when_paused(self):
        self.x.preflight()
        self.p.fail_at=self.sites[4].address
        with self.assertRaises(OSError):self.x.install(disposable_research_confirmed=True)
        self.assertEqual(self.x.phase,Phase.FAULTED)
        self.assertEqual(len(self.p.writes),4)
        self.p.fail_at=None
        self.x.restore()
        self.assertEqual(len(self.p.writes),8)
        self.assertEqual(self.x.phase,Phase.RESTORED)

    def test_unknown_third_party_word_blocks_rollback(self):
        self.x.preflight();self.x.install(disposable_research_confirmed=True)
        self.p.memory[self.sites[2].address]=0
        with self.assertRaisesRegex(RuntimeError,'unknown live'):self.x.restore()
        self.assertEqual(self.x.phase,Phase.FAULTED)

    def test_no_rollback_when_running(self):
        self.x.preflight();self.x.install(disposable_research_confirmed=True)
        self.p.status=0
        with self.assertRaises(RuntimeError):self.x.restore()
        self.assertEqual(len(self.p.writes),11)
        self.assertEqual(self.x.phase,Phase.FAULTED)

    def test_rejects_invalid_site_scope(self):
        tests=(rows()[:10],rows()+rows()[:1],
               rows()[:-1]+[dict(rows()[-1],address='0x0026e900',
                                   original=f'{_jal(RPC_TARGETS["rpc_check"],0x0026e900):#010x}')],
               rows()[:-1]+[dict(rows()[-1],address='0x00270000')],
               rows()[:-1]+[dict(rows()[-1],original='0x12345678')])
        for bad in tests:
            with self.subTest(bad=bad[-1]),self.assertRaises(AuditRejected):
                checked_sites(bad)


if __name__=='__main__':
    unittest.main()
