"""Bind virtual node assignments to an explicitly validated EE instruction patch."""
import time
from pine_sol import W
from virtual_nodes import VirtualBus


class NodeSession:
    def __init__(self, protocol, clients, check):
        self.protocol = protocol
        self.clients = tuple(clients)
        self.check = check
        self.config = protocol.node
        self.published = protocol.memory['published_node']
        if len(self.clients) != protocol.nodes:
            raise ValueError('Incorrect number of endpoints for protocol')
        self.bus = VirtualBus.allocate((p.endpoint for p in self.clients), ids=self.config['ids'])
        self.attempted = []
        self.adopted = []
        self.vanished = []

    def expected_word(self, node):
        c = self.config
        return c['original'] if node.physical_id == c['native_id'] else c['replacements'][node.physical_id]

    def activate(self, shutdown, deadline):
        c = self.config
        # Preflight all peers before modifying any of them.
        adopt = set()
        for client, node in zip(self.clients, self.bus.nodes):
            self.check(client)  # identity, running status and instruction signatures
            getter = client.read(c['address'])
            published = client.read(self.published)
            expected = self.expected_word(node)
            if getter != c['original']:
                # A crashed PiNE.LINK leaves its own patch on. Adopt it only if
                # it is exactly this profile's replacement word for the node ID
                # this endpoint is allocated now, in a verified same-title guest.
                # Anything else (another tool, another ID or title) still
                # requires a VM restart.
                if (expected == c['original'] or getter != expected or
                        published not in (c['native_id'], node.physical_id)):
                    raise RuntimeError('Nonoriginal node getter; restart VM before attaching')
                adopt.add(id(client))
                continue
            if published != c['native_id']:
                raise RuntimeError('Unexpected native node ID; restart VM before attaching')
        for client, node in zip(self.clients, self.bus.nodes):
            if shutdown.is_set() or time.monotonic() >= deadline:
                return False
            expected = self.expected_word(node)
            if expected == c['original']:
                continue
            if id(client) in adopt:
                self.check(client)
                if client.read(c['address']) != expected:
                    raise RuntimeError('Node getter changed during attachment')
                # Ours to restore on close, exactly like a patch written now.
                self.attempted.append((client, expected))
                self.adopted.append(client.endpoint)
                print('Adopted existing node patch', client.endpoint, flush=True)
                continue
            self.check(client)
            if client.read(c['address']) != c['original']:
                raise RuntimeError('Node getter changed during attachment')
            # A failed IPC may still have executed its write; track before sending.
            self.attempted.append((client, expected))
            client.call(W(c['address'], expected))
            if client.read(c['address']) != expected:
                raise RuntimeError('Node patch readback failed')
        until = min(deadline, time.monotonic() + self.protocol.timing['node_publish_timeout_seconds'])
        while not shutdown.is_set() and time.monotonic() < until:
            for client in self.clients:
                self.check(client, signatures=False)
            if all(client.read(self.published) == node.physical_id for client, node in zip(self.clients, self.bus.nodes)):
                self.verify()
                return True
            shutdown.wait(.02)
        if shutdown.is_set() or time.monotonic() >= deadline:
            return False
        raise RuntimeError('Virtual node publication timed out')

    def verify(self):
        for client, node in zip(self.clients, self.bus.nodes):
            self.check(client)
            if client.read(self.config['address']) != self.expected_word(node) or client.read(self.published) != node.physical_id:
                raise RuntimeError(f'Virtual node {node.physical_id} changed; stopping session')

    def restore_one(self, client, expected):
        self.check(client, running=False)
        c = self.config
        value = client.read(c['address'])
        if value == c['original']:
            return
        if value != expected:
            raise RuntimeError('Unexpected node getter; will not overwrite')
        self.check(client, running=False, signatures=False)
        client.call(W(c['address'], c['original']))
        if client.read(c['address']) != c['original']:
            raise RuntimeError('Restore readback failed')
        print('Restored node getter', client.endpoint, flush=True)

    def close(self):
        errors = []
        # Try every attempted patch even if another restore fails.
        for client, expected in reversed(self.attempted):
            try:
                self.restore_one(client, expected)
            except (ConnectionError, EOFError, FileNotFoundError):
                # A disconnected socket by itself does NOT prove the emulator
                # has exited: a live VM can remain patched after PINE is disabled.
                # Keep restoration unconfirmed until process death is established.
                errors.append(f'{client.endpoint}: transport vanished; process death unverified')
            except Exception as exc:
                errors.append(f'{client.endpoint}: {exc}')
        self.attempted.clear()
        if errors:
            raise RuntimeError('; '.join(errors))
