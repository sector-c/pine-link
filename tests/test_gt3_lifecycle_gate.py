import unittest
from research.gt3.build_guest import Arena
from research.gt3.lifecycle_gate import Lease, LeaseBook, Phase


class LeaseTests(unittest.TestCase):
    def setUp(self):
        self.lease = Lease('vm-a', 1, Arena(0x01801000, 0x8000))

    def test_complete_certified_transition_model(self):
        l = self.lease
        l.running(13)
        l.stop_requested()
        l.worker_exit_requested(phase=3, requests_idle=True, callback_idle=True)
        self.assertEqual(l.phase, Phase.EXIT_REPORTED)
        l.worker_deleted(reaper_thread_id=13, dormant_observed=True, delete_result=0, post_delete_status=0)
        l.original_hooks_restored(original_words_verified=True, guest_cache_synced=True)
        l.native_release_confirmed(native_free_result=True, same_allocation_generation=True)
        self.assertEqual(l.phase, Phase.FREED)

    def test_live_gt3_bios_delete_thread_id_and_missing_post_status(self):
        l=self.lease
        l.running(13);l.stop_requested()
        l.worker_exit_requested(phase=3,requests_idle=True,callback_idle=True)
        l.worker_deleted(reaper_thread_id=13,dormant_observed=True,
                         delete_result=13,post_delete_status=0)
        self.assertEqual(l.phase,Phase.REAPED)

    def test_no_post_deletion_query_is_never_accepted(self):
        l=self.lease
        l.running(13);l.stop_requested()
        l.worker_exit_requested(phase=3, requests_idle=True, callback_idle=True)
        with self.assertRaises(TypeError):
            l.worker_deleted(reaper_thread_id=13, dormant_observed=True,
                             delete_result=13)
        with self.assertRaises(RuntimeError):
            l.worker_deleted(reaper_thread_id=13, dormant_observed=True,
                             delete_result=13, post_delete_status=None)
        self.assertEqual(l.phase, Phase.EXIT_REPORTED)

    def test_delete_thread_id_without_confirmed_absence_rejected(self):
        l=self.lease
        l.running(13);l.stop_requested()
        l.worker_exit_requested(phase=3,requests_idle=True,callback_idle=True)
        for status in (2,16,-1):
            with self.subTest(status=status),self.assertRaises(RuntimeError):
                l.worker_deleted(reaper_thread_id=13,dormant_observed=True,
                                 delete_result=13,post_delete_status=status)
        self.assertEqual(l.phase,Phase.EXIT_REPORTED)

    def test_cannot_free_from_exit_marker(self):
        l=self.lease; l.running(13); l.stop_requested()
        l.worker_exit_requested(phase=3, requests_idle=True, callback_idle=True)
        with self.assertRaises(RuntimeError):
            l.native_release_confirmed(native_free_result=True, same_allocation_generation=True)

    def test_busy_request_or_callback_prevents_exit(self):
        for req,cb in ((False,True), (True,False), (False,False)):
            l=Lease('vm-a',1,Arena(0x01801000,0x8000));l.running(13);l.stop_requested()
            with self.subTest(request=req,callback=cb), self.assertRaises(RuntimeError):
                l.worker_exit_requested(phase=3,requests_idle=req,callback_idle=cb)
            self.assertEqual(l.phase,Phase.DRAINING)

    def test_exit_is_not_thread_deletion(self):
        l=self.lease; l.running(13); l.stop_requested();l.worker_exit_requested(phase=3, requests_idle=True, callback_idle=True)
        for id_,dormant,res in ((12,True,0),(13,False,0),(13,True,-1)):
            with self.subTest(case=(id_,dormant,res)), self.assertRaises(RuntimeError):
                l.worker_deleted(reaper_thread_id=id_,dormant_observed=dormant,delete_result=res,post_delete_status=0)
        self.assertEqual(l.phase,Phase.EXIT_REPORTED)

    def test_original_hooks_and_guest_cache_required(self):
        l=self.lease; l.running(13);l.stop_requested();l.worker_exit_requested(phase=3,requests_idle=True,callback_idle=True)
        l.worker_deleted(reaper_thread_id=13,dormant_observed=True,delete_result=0, post_delete_status=0)
        for original,cache in ((False,True),(True,False)):
            with self.assertRaises(RuntimeError):
                l.original_hooks_restored(original_words_verified=original,guest_cache_synced=cache)
        self.assertEqual(l.phase,Phase.REAPED)

    def test_bad_worker_thread_id(self):
        for id_ in (-1,0,256,True):
            with self.subTest(id=id_),self.assertRaises(ValueError):
                Lease('vm-a',1,Arena(0x01801000,0x8000)).running(id_)

    def test_disconnection_latches_unreleasable_state(self):
        book=LeaseBook();l=book.add(self.lease);l.running(13)
        book.disconnect('vm-a')
        self.assertEqual(l.phase,Phase.FAULTED)
        with self.assertRaises(RuntimeError):l.stop_requested()
        with self.assertRaises(RuntimeError):l.native_release_confirmed(native_free_result=True,same_allocation_generation=True)

    def test_independent_vm_same_address(self):
        book=LeaseBook();book.add(self.lease)
        book.add(Lease('vm-b',1,Arena(0x01801000,0x8000)))
        with self.assertRaisesRegex(RuntimeError,'overlapping'):
            book.add(Lease('vm-a',2,Arena(0x01801000,0x8000)))
        with self.assertRaisesRegex(RuntimeError,'duplicate'):
            book.add(Lease('vm-b',1,Arena(0x01811000,0x8000)))

    def test_only_reuse_after_freed(self):
        book=LeaseBook();l=book.add(self.lease)
        l.running(13);l.stop_requested();l.worker_exit_requested(phase=3, requests_idle=True, callback_idle=True)
        l.worker_deleted(reaper_thread_id=13,dormant_observed=True,delete_result=0, post_delete_status=0)
        l.original_hooks_restored(original_words_verified=True,guest_cache_synced=True)
        l.native_release_confirmed(native_free_result=True,same_allocation_generation=True)
        book.add(Lease('vm-a',2,Arena(0x01801000,0x8000)))


if __name__ == '__main__':
    unittest.main()
