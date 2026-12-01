"""Synthetic tests: no PCSX2 or guest memory writes."""
import unittest
from research.gt3.direct_attachment import check_endpoints, DirectRejected
from research.gt3.observe_stock import EXPECTED_IDENTITY, SIGNATURES, WATCHES


class Backend:
    def __init__(self):
        self.keys = {'/a': (1, 1), '/b': (1, 2)}
        self.generations = {10: (10, 1), 11: (11, 1)}

    def socket_key(self, endpoint):
        return self.keys[endpoint]

    def process_identity(self, pid):
        return self.generations.get(pid)


class Client:
    def __init__(self, endpoint, *, backend):
        self.endpoint = endpoint
        self.backend = backend
        self.pid = 10 if endpoint == '/a' else 11
        self.epoch = 1
        self.pinned = False
        self.closed = False
        self.status = 0
        self.identity = EXPECTED_IDENTITY
        self.memory = dict(SIGNATURES)
        self.memory.update(zip((a for _, a in WATCHES), (0, 1, 0, 0, 0)))
        self.word_calls = 0
        self.on_words = lambda c: None

    def info(self):
        return self.identity, self.status

    def connection_snapshot(self):
        return None if self.closed else (self.epoch, self.pid)

    def pin_connection(self, epoch):
        self.pinned = epoch == self.epoch

    def connection_is_pinned(self, epoch):
        return self.pinned and epoch == self.epoch and not self.closed

    def words(self, addresses):
        self.word_calls += 1
        self.on_words(self)
        return tuple(self.memory[a] for a in addresses)

    def close(self):
        self.closed = True


class DirectTests(unittest.TestCase):
    def setUp(self):
        self.backend = Backend()
        self.clients = []
        self.configure = lambda c: None
        self.addCleanup(self.assert_closed)

    def assert_closed(self):
        self.assertTrue(all(c.closed for c in self.clients))

    def factory(self, endpoint, *, backend):
        c = Client(endpoint, backend=backend)
        self.clients.append(c)
        self.configure(c)
        return c

    def check(self, *endpoints):
        return check_endpoints(endpoints, backend=self.backend, factory=self.factory)

    def test_independent_pair(self):
        rows = self.check('/a', '/b')
        self.assertEqual([r.pid for r in rows], [10, 11])
        self.assertTrue(all(r.state == 'prelink-candidate' for r in rows))
        self.assertTrue(all(not r.installation_allowed for r in rows))
        self.assert_closed()

    def test_paused_is_not_authorization(self):
        self.configure = lambda c: setattr(c, 'status', 1)
        row, = self.check('/a')
        self.assertEqual(row.vm_status, 1)
        self.assertFalse(row.installation_allowed)

    def test_unsupported_revision(self):
        self.configure = lambda c: setattr(c, 'identity', ('other', '', ''))
        with self.assertRaises(DirectRejected):
            self.check('/a')

    def test_bad_signature(self):
        self.configure = lambda c: c.memory.update({SIGNATURES[0][0]: 0})
        with self.assertRaises(DirectRejected):
            self.check('/a')

    def test_changing_native_state(self):
        def change(c):
            if c.word_calls == 3:
                c.memory[WATCHES[2][1]] = 2
        self.configure = lambda c: setattr(c, 'on_words', change)
        row, = self.check('/a')
        self.assertEqual(row.state, 'changing')
        self.assertFalse(row.installation_allowed)

    def test_other_native_state(self):
        self.configure = lambda c: c.memory.update({WATCHES[2][1]: 1})
        row, = self.check('/a')
        self.assertEqual(row.state, 'other-native-state')

    def test_duplicate_path_rejected_before_connect(self):
        with self.assertRaises(DirectRejected):
            self.check('/a', '/a')
        self.assertEqual(self.clients, [])

    def test_duplicate_process(self):
        self.configure = lambda c: setattr(c, 'pid', 10)
        with self.assertRaises(DirectRejected):
            self.check('/a', '/b')

    def test_duplicate_socket(self):
        self.backend.keys['/b'] = self.backend.keys['/a']
        with self.assertRaises(DirectRejected):
            self.check('/a', '/b')

    def test_generation_change(self):
        def change(c):
            self.backend.generations[c.pid] = (c.pid, 2)
        self.configure = lambda c: setattr(c, 'on_words', change)
        with self.assertRaises(DirectRejected):
            self.check('/a')

    def test_socket_replacement(self):
        def change(c):
            self.backend.keys[c.endpoint] = (2, 3)
        self.configure = lambda c: setattr(c, 'on_words', change)
        with self.assertRaises(DirectRejected):
            self.check('/a')

    def test_connection_epoch_change(self):
        self.configure = lambda c: setattr(c, 'on_words', lambda p: setattr(p, 'epoch', 2))
        with self.assertRaises(DirectRejected):
            self.check('/a')

    def test_status_change(self):
        self.configure = lambda c: setattr(c, 'on_words', lambda p: setattr(p, 'status', 1))
        with self.assertRaises(DirectRejected):
            self.check('/a')

    def test_invalid_endpoint_count_or_relative(self):
        for endpoints in ((), ('a',), tuple('/p%d' % i for i in range(9))):
            with self.subTest(endpoints=endpoints), self.assertRaises(DirectRejected):
                self.check(*endpoints)
        self.assertEqual(self.clients, [])


if __name__ == '__main__':
    unittest.main()
