"""Reference-model tests: synthetic interleavings, no emulator writes."""
import unittest

from research.gt3.pfwe_handoff_model import Handoff, Phase, Rejected


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.native = Handoff(1)

    def ready(self):
        return self.native.guest_transfer().worker_started(1)

    def test_pending_native_work_defers_transfer(self):
        state = self.native.native_arrival(1)
        with self.assertRaisesRegex(Rejected, 'not drained'):
            state.guest_transfer()
        self.assertEqual(state.pending, (1,))

    def test_active_native_handler_defers_transfer(self):
        state = self.native.native_arrival(1).native_poll()
        with self.assertRaises(Rejected):
            state.guest_transfer()
        self.assertEqual(state.current, (1, 'original'))

    def test_callback_return_does_not_clear_queue_active(self):
        state = self.native.native_arrival(1).native_poll().native_finish()
        self.assertEqual(state.original_deliveries, (1,))
        self.assertTrue(state.queue_active)
        with self.assertRaises(Rejected):
            state.guest_transfer()
        state = state.native_poll().guest_transfer()
        self.assertTrue(state.suppressed)
        self.assertEqual(state.original_deliveries, (1,))

    def test_ingress_after_transfer_uses_suppression(self):
        state = self.ready().native_arrival(1).native_poll()
        state = state.publish(1, 1).worker_consume(1).native_finish()
        self.assertEqual(state.original_deliveries, ())
        self.assertEqual(state.suppressed_deliveries, (1,))
        self.assertEqual(state.resident_deliveries, (1,))
        state.invariants()

    def test_no_publish_before_transfer_and_worker_ack(self):
        for state in (self.native, self.native.guest_transfer()):
            with self.assertRaises(Rejected):
                state.publish(1, 1)
        with self.assertRaises(Rejected):
            self.native.worker_started(1)

    def test_stale_generation_rejected(self):
        state = self.ready()
        for method, args in ((state.publish, (2, 1)), (state.stop, (2,)),
                             (state.worker_consume, (2,))):
            with self.assertRaisesRegex(Rejected, 'stale'):
                method(*args)

    def test_publication_single_slot_no_replay(self):
        state = self.ready().publish(1, 1)
        with self.assertRaises(Rejected):
            state.publish(1, 2)
        state = state.worker_consume(1)
        with self.assertRaises(Rejected):
            state.publish(1, 1)
        with self.assertRaises(Rejected):
            state.worker_consume(1)
        self.assertEqual(state.resident_deliveries, (1,))

    def test_stop_closes_admission_before_drain(self):
        state = self.ready().publish(1, 1).stop(1)
        with self.assertRaises(Rejected):
            state.publish(1, 2)
        with self.assertRaises(Rejected):
            state.worker_exited(1)
        state = state.worker_consume(1).worker_exited(1)
        self.assertEqual(state.phase, Phase.DORMANT)
        self.assertTrue(state.suppressed)
        self.assertFalse(state.worker_ready)
        self.assertEqual(state.resident_deliveries, (1,))
        with self.assertRaises(Rejected):
            state.guest_transfer()

    def test_fault_preserves_unconsumed_event(self):
        state = self.ready().publish(1, 1).fault()
        self.assertEqual(state.published, 1)
        with self.assertRaises(Rejected):
            state.publish(1, 2)
        with self.assertRaises(Rejected):
            state.worker_consume(1)
        self.assertTrue(state.suppressed)

    def test_transfer_single_use(self):
        with self.assertRaises(Rejected):
            self.ready().guest_transfer()
        with self.assertRaises(Rejected):
            self.ready().worker_started(1)

    def test_bounded_scheduler_interleavings(self):
        # Exhaustively explore all distinct model states reached by up to
        # 11 transitions; bound event counts to keep enumeration finite.
        frontier = {self.native}
        visited = set(frontier)
        transitions = 0
        for _ in range(11):
            next_states = set()
            for state in frontier:
                native_count = (len(state.pending) + (state.current is not None)
                                + len(state.original_deliveries) + len(state.suppressed_deliveries))
                operations = [state.native_poll, state.native_finish, state.guest_transfer,
                              lambda: state.worker_started(1), lambda: state.worker_consume(1),
                              lambda: state.stop(1), lambda: state.worker_exited(1), state.fault]
                if native_count < 2:
                    operations.append(lambda: state.native_arrival(native_count + 1))
                if state.last_publication < 2:
                    operations.append(lambda: state.publish(1, state.last_publication + 1))
                for operation in operations:
                    try:
                        result = operation()
                    except Rejected:
                        continue
                    transitions += 1
                    result.invariants()
                    self.assertFalse(state.suppressed and not result.suppressed)
                    if state.suppressed:
                        self.assertEqual(state.original_deliveries, result.original_deliveries)
                    if result not in visited:
                        next_states.add(result)
            visited.update(next_states)
            frontier = next_states
        self.assertGreater(len(visited), 100)
        self.assertGreater(transitions, 500)
        self.assertTrue(any(s.phase is Phase.DORMANT and s.resident_deliveries for s in visited))
        print(f'PFWE offline exploration: {len(visited)} states, {transitions} accepted transitions')


if __name__ == '__main__':
    unittest.main()
