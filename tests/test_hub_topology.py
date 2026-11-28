import struct
import unittest

from engines.ee_rpc_relay import FRAME, REPLY, PFIM, PFIS, STATUS, selector
from hub.node import NodeToken, ProcessIdentity
from hub.topology import DynamicRpcBus, StaleTopology


def node(slot, generation=1, process=None):
    return NodeToken(slot, generation, generation, process)


def routes(bus):
    return tuple(m.route for m in bus.members)


class TopologyTests(unittest.TestCase):
    def test_zero_to_eight_and_back(self):
        bus = DynamicRpcBus()
        for count in range(1, 9):
            transition = bus.register(node(count))
            self.assertEqual(transition.generation, count)
            self.assertEqual(bus.logical_mask, (1 << count) - 1)
            self.assertEqual(len({m.guid for m in bus.members}), count)
            if count == 1:
                with self.assertRaises(RuntimeError):
                    bus.callbacks(routes(bus)[0])
            else:
                for i, member in enumerate(bus.members):
                    callback, = bus.callbacks(member.route)
                    self.assertEqual(callback.item.selector, STATUS)
                    self.assertEqual(callback.item.payload, bus.topology(member.route))
                    self.assertEqual(struct.unpack_from('<III', callback.item.payload, 64),
                                     (count, (1 << count) - 1, 0))
                    self.assertEqual(callback.item.payload[:8], member.guid)
                    self.assertEqual(callback.item.payload[:8 * count], member.guid + b''.join(
                        m.guid for j, m in enumerate(bus.members) if i != j))
        for count in range(7, -1, -1):
            bus.remove(routes(bus)[-1])
            self.assertEqual(len(bus.members), count)
        self.assertEqual(bus.logical_mask, 0)
        self.assertEqual(bus.generation, 16)

    def test_sparse_mask_survivor_guids_and_replacement(self):
        bus = DynamicRpcBus()
        bus.reconfigure((node(8), node(2), node(5)))
        self.assertEqual(bus.logical_mask, 0x92)
        self.assertEqual([m.route.node.slot for m in bus.members], [2, 5, 8])
        old = bus.members
        transition = bus.reconfigure((node(2), node(8), node(5, 2)))
        self.assertEqual([m.guid for m in bus.members][::2], [old[0].guid, old[2].guid])
        self.assertNotEqual(bus.members[1].guid, old[1].guid)
        self.assertEqual(transition.reset_required, (routes(bus)[0], routes(bus)[2]))
        self.assertFalse(bus.is_current(old[0].route))
        generation = bus.generation
        self.assertEqual(bus.reconfigure((node(8), node(5, 2), node(2))).generation, generation)
        self.assertEqual(bus.members, transition.members)

    def test_invalid_membership_is_atomic(self):
        bus = DynamicRpcBus()
        bus.reconfigure((node(1), node(2)))
        old = bus.members
        p = ProcessIdentity(42, 5, 'boot')
        for invalid in ((node(1), node(1, 2)), (node(9),), (node(1, 0),),
                        (node(1, process=p), node(2, process=p))):
            with self.assertRaises(ValueError):
                bus.reconfigure(invalid)
            self.assertEqual(bus.members, old)
        self.assertEqual(bus.generation, 1)
        self.assertEqual(len(bus.callbacks(old[0].route)), 1)

    def test_stale_observation_rejected_even_after_removal(self):
        bus = DynamicRpcBus()
        bus.reconfigure((node(1, 2), node(2)))
        first = bus.members[0]
        bus.remove(first.route)
        for stale in (node(1), NodeToken(1, 2, 3, None)):
            with self.assertRaisesRegex(StaleTopology, 'stale node observation'):
                bus.register(stale)
        bus.register(node(1, 2))
        self.assertNotEqual(bus.members[0].guid, first.guid)
        self.assertFalse(bus.is_current(first.route))

    def test_pending_and_undrained_work_retired(self):
        bus = DynamicRpcBus(clock=lambda: 0)
        bus.reconfigure((node(1), node(2)))
        a, b = routes(bus)
        saved, = bus.callbacks(a)
        for j in range(2):
            bus.submit(a, j, PFIM, 0xc0000000 | (j << 27))
        bus.completions(a)
        bus.submit(a, 50, PFIS, selector(1, 2), bytes(FRAME))
        bus.submit(b, 50, PFIM, 0xc0000000)
        transition = bus.register(node(3))
        self.assertEqual({(c.route, c.request_id) for c in transition.cancelled}, {(a, 50), (b, 50)})
        self.assertFalse(bus.is_current(saved.route))
        for action in (lambda: bus.submit(a, 51, PFIM, 0xc0000000),
                       lambda: bus.completions(a), lambda: bus.callbacks(a), lambda: bus.remove(a)):
            with self.assertRaises(StaleTopology):
                action()
        fresh = routes(bus)[0]
        self.assertEqual(bus.completions(fresh), ())
        self.assertEqual([c.item.selector for c in bus.callbacks(fresh)], [STATUS])
        bus.submit(fresh, 50, PFIM, 0xc0000000)
        reply, = bus.completions(fresh)
        self.assertEqual((reply.route, reply.item.request_id), (fresh, 50))

    def test_race_lock_abort_and_foreign_scope(self):
        bus, foreign = DynamicRpcBus(), DynamicRpcBus()
        for b in (bus, foreign):
            b.reconfigure((node(1), node(2)))
        a = routes(bus)[0]
        self.assertFalse(bus.is_current(routes(foreign)[0]))
        bus.lock_race()
        for action in (lambda: bus.register(node(3)), lambda: bus.remove(a)):
            with self.assertRaisesRegex(RuntimeError, 'locked'):
                action()
        bus.open_lobby()
        bus.register(node(3)); bus.lock_race()
        transition = bus.abort()
        self.assertFalse(bus.locked)
        self.assertEqual(transition.members, ())
        self.assertFalse(bus.is_current(a))
        bus.reconfigure((node(1, 2), node(2, 2)))
        self.assertEqual(bus.generation, 4)

    def test_frame_exchange_after_every_resize(self):
        bus = DynamicRpcBus()
        for count in (2, 3, 4, 5, 6, 7, 8, 6, 3, 2):
            bus.reconfigure(node(i) for i in range(1, count + 1))
            current = routes(bus)
            for route in current:
                bus.callbacks(route)
                for j in range(count):
                    bus.submit(route, j, PFIM, 0xc0000000 | (j << 27))
                self.assertEqual(len(bus.completions(route)), count)
            for seq in range(1, 101):
                for i, route in enumerate(current):
                    bus.submit(route, 1000 + seq, PFIS, selector(0 if seq == 1 else 1, seq),
                               struct.pack('<II', i, seq).ljust(FRAME, b'\0'))
                bus.tick()
                for i, route in enumerate(current):
                    delivery, = bus.completions(route)
                    self.assertTrue(bus.is_current(delivery.route))
                    self.assertTrue(delivery.item.submitted)
                    self.assertEqual(len(delivery.item.payload), REPLY)
                    if seq > 1:
                        order = (i,) + tuple(j for j in range(count) if j != i)
                        for slot, peer in enumerate(order):
                            self.assertEqual(struct.unpack_from('<II', delivery.item.payload, slot * FRAME),
                                             (peer, seq - 1))
                        self.assertEqual(delivery.item.payload[count * FRAME:], bytes((8-count)*FRAME))
