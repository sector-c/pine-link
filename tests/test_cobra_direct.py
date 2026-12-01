import unittest
from types import SimpleNamespace
from adapters.cobra.direct import ReadOnlyPeer, check_pair


class Backend:
    capabilities = SimpleNamespace(unix_discovery=True, peer_identity=True,
                                  process_identity=True)
    def __init__(self):
        self.keys = {'/a': 1, '/b': 2}
        self.ids = {11: SimpleNamespace(pid=11, generation=1),
                    12: SimpleNamespace(pid=12, generation=1)}
    def socket_key(self, name):
        return self.keys[name]
    def process_identity(self, pid):
        return self.ids.get(pid)


class Client:
    def __init__(self, endpoint, backend):
        self.endpoint = endpoint
        self.pid = {'/a': 11, '/b': 12}[endpoint]
        self.epoch = 1
        self.pinned = False
        self.closed = False
        self.calls = []
    def info(self):
        return ('nm00021', 'test', '1'), 0
    def connection_snapshot(self):
        return self.epoch, self.pid
    def pin_connection(self, epoch):
        self.pinned = True
    def connection_is_pinned(self, epoch):
        return self.pinned and self.epoch == epoch
    def read(self, address):
        return 0
    def block(self, address, size):
        return bytes(size)
    def call(self, command):
        self.calls.append(command)
        return bytes(4)
    def close(self):
        self.closed = True


class Startup:
    attempted = False
    def __init__(self, peers):
        self.peers = peers
    def initialize(self, timeout, *, check_only, health, before_write):
        assert check_only
        health()
        for peer in self.peers:
            peer.info()
            peer.read(0)
            peer.block(0, 4)
            peer.call(bytes([2, 0, 0, 0, 0]))
        return {'check_only': True, 'revision': 'cobra.ex',
                'cabinet_endpoints': [p.endpoint for p in self.peers]}


class DirectCheckTests(unittest.TestCase):
    def setUp(self):
        self.backend = Backend()
        self.clients = []
    def client(self, name, backend):
        c = Client(name, backend)
        self.clients.append(c)
        return c
    def check(self, names=('/a', '/b'), startup=Startup, timeout=1):
        return check_pair(names, timeout, backend=self.backend,
                          client_factory=self.client, startup_factory=startup)
    def test_success_closes_connections(self):
        self.assertEqual(self.check()['revision'], 'cobra.ex')
        self.assertTrue(all(c.closed for c in self.clients))
        self.assertTrue(all(c.pinned for c in self.clients))
        self.assertEqual([len(c.calls) for c in self.clients], [1, 1])
    def test_invalid_endpoints_and_timeout(self):
        for names in (('/a', '/a'), ('28011', '28012'), ('/a', 'relative')):
            with self.assertRaises(ValueError):
                self.check(names)
        with self.assertRaises(ValueError):
            self.check(timeout=0)
        self.assertFalse(self.clients)
    def test_same_process_rejected(self):
        def factory(name, backend):
            c = self.client(name, backend)
            c.pid = 11
            return c
        with self.assertRaisesRegex(ValueError, 'distinct emulator'):
            check_pair(('/a', '/b'), 1, backend=self.backend,
                       client_factory=factory, startup_factory=Startup)
        self.assertTrue(all(c.closed for c in self.clients))
    def test_same_socket_key_rejected(self):
        self.backend.keys['/b'] = 1
        with self.assertRaisesRegex(ValueError, 'distinct emulator'):
            self.check()
        self.assertTrue(all(c.closed for c in self.clients))
    def test_missing_generation_rejected(self):
        del self.backend.ids[12]
        with self.assertRaisesRegex(RuntimeError, 'generation unavailable'):
            self.check()
        self.assertTrue(all(c.closed for c in self.clients))
    def test_raw_nonread_commands_rejected(self):
        peer = ReadOnlyPeer(self.client('/a', self.backend), self.backend)
        for command in (b'', bytes([6]) + bytes(8), bytes([2]) + bytes(4) + bytes([6]) + bytes(4)):
            with self.assertRaisesRegex(RuntimeError, 'only read'):
                peer.call(command)
        self.assertFalse(self.clients[0].calls)
    def test_connection_generation_change(self):
        peer = ReadOnlyPeer(self.client('/a', self.backend), self.backend)
        self.clients[0].epoch += 1
        with self.assertRaisesRegex(RuntimeError, 'changed'):
            peer.info()
    def test_socket_replacement(self):
        peer = ReadOnlyPeer(self.client('/a', self.backend), self.backend)
        self.backend.keys['/a'] = 9
        with self.assertRaisesRegex(RuntimeError, 'changed'):
            peer.info()
    def test_process_generation_change(self):
        peer = ReadOnlyPeer(self.client('/a', self.backend), self.backend)
        self.backend.ids[11] = SimpleNamespace(pid=11, generation=2)
        with self.assertRaisesRegex(RuntimeError, 'changed'):
            peer.info()
    def test_startup_write_callback_rejected(self):
        class Bad(Startup):
            def initialize(self, timeout, *, check_only, health, before_write):
                before_write()
        with self.assertRaisesRegex(RuntimeError, 'cannot initialize'):
            self.check(startup=Bad)
        self.assertTrue(all(c.closed for c in self.clients))
        self.assertFalse(any(c.calls for c in self.clients))
    def test_unsupported_backend(self):
        self.backend.capabilities = SimpleNamespace(unix_discovery=False,
            peer_identity=False, process_identity=False)
        with self.assertRaisesRegex(ValueError, 'peer evidence'):
            self.check()
        self.assertFalse(self.clients)


class Clock:
    def __init__(self): self.now = 0
    def __call__(self): return self.now
    def sleep(self, seconds): self.now += seconds


class AcquisitionTests(unittest.TestCase):
    setUp = DirectCheckTests.setUp
    client = DirectCheckTests.client
    def test_waits_for_missing_socket_and_metadata(self):
        clock = Clock()
        original = self.backend.socket_key
        def key(name):
            if clock.now < .2: raise FileNotFoundError(name)
            return original(name)
        self.backend.socket_key = key
        def factory(name, backend):
            c = self.client(name, backend)
            def info():
                if clock.now < .4: raise RuntimeError('PINE rejected command')
                return ('nm00021', '00000000', ''), 0
            c.info = info
            return c
        result = check_pair(('/a', '/b'), 2, backend=self.backend,
                            client_factory=factory, startup_factory=Startup,
                            clock=clock, sleep=clock.sleep)
        self.assertTrue(result['check_only'])
        self.assertGreaterEqual(clock.now, .4)
        self.assertTrue(all(c.closed for c in self.clients))
        self.assertTrue(all(not c.pinned for c in self.clients[:-2]))

    def test_missing_socket_timeout(self):
        clock = Clock()
        def absent(name): raise FileNotFoundError(name)
        self.backend.socket_key = absent
        with self.assertRaisesRegex(RuntimeError, 'acquisition timeout'):
            check_pair(('/a', '/b'), 1, backend=self.backend,
                       client_factory=self.client, startup_factory=Startup,
                       clock=clock, sleep=clock.sleep)
        self.assertEqual(clock.now, 1)
        self.assertTrue(all(c.closed and not c.pinned for c in self.clients))

    def test_post_pin_loss_is_terminal(self):
        clock = Clock()
        outer = self
        class Broken(Startup):
            def initialize(self, timeout, *, check_only, health, before_write):
                outer.clients[1].epoch += 1
                health()
        with self.assertRaisesRegex(RuntimeError, 'changed'):
            check_pair(('/a', '/b'), 2, backend=self.backend,
                       client_factory=self.client, startup_factory=Broken,
                       clock=clock, sleep=clock.sleep)
        self.assertEqual(len(self.clients), 2)
        self.assertEqual(clock.now, 0)
        self.assertTrue(all(c.closed for c in self.clients))

    def test_acquisition_and_readiness_share_deadline(self):
        clock = Clock()
        class Slow(Startup):
            def initialize(self, timeout, *, check_only, health, before_write):
                clock.sleep(2)
                health()
        with self.assertRaisesRegex(RuntimeError, 'readiness timeout'):
            check_pair(('/a', '/b'), 1, backend=self.backend,
                       client_factory=self.client, startup_factory=Slow,
                       clock=clock, sleep=clock.sleep)
        self.assertTrue(all(c.closed for c in self.clients))


if __name__ == '__main__':
    unittest.main()
