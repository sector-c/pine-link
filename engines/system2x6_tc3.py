"""Read-only arcade TC3 admission and candidate ring contract.

This does not register a writable arcade engine or install a node patch.
The existing retail RingRelay is reused only for packet validation here.
"""
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from arcade_profiles import ee_address
from engines.ee_ring_relay import RingRelay
from protocol_registry import Protocol
from virtual_nodes import endpoint_key

SERIAL = 'nm00012'
NATIVE_GETTER = 0x3042003f
NODE_ONE = 0x24020001
MEMORY_KEYS = ('transmit_buffer', 'receive_ring', 'producer_index',
               'consumer_index', 'queued_count', 'readiness_state',
               'published_node')


@dataclass(frozen=True)
class Build:
    region: str
    dongle: str
    crc: str
    elf_sha256: str
    header: bytes
    getter: int
    signatures: tuple
    memory: tuple
    cabinet: int
    link_object: int

    @property
    def id(self):
        return 'namco.tc3.arcade.' + self.dongle.lower()

    def candidate(self, identity):
        """Produce the existing RingRelay's normalized in-memory shape.

        Identity is the observed PINE tuple, not a guessed retail version.
        The mutable node instruction is deliberately NOT an immutable signature.
        It has its own original/replacement check in NodeSession.
        This object is never registered by the normal supervisor.
        """
        if (len(identity) != 3 or identity[0] != SERIAL or
                identity[1] != self.crc):
            raise ValueError('TC3 arcade identity mismatch')
        memory = {}
        for key, addr in zip(MEMORY_KEYS, self.memory):
            size = {'transmit_buffer': 3 * 492,
                    'receive_ring': 64 * 492}.get(key, 4)
            memory[key] = ee_address(addr, size)
        node = dict(ids=(0, 1), native_id=0,
                    address=ee_address(self.getter), original=NATIVE_GETTER,
                    replacements=MappingProxyType({1: NODE_ONE}))
        packet = dict(record_bytes=492, records_per_group=3, ring_entries=64,
                      sequence_offset=1, sequence_values=(0, 1, 2),
                      checksum=MappingProxyType(dict(seed=1, start=2,
                                                    end_exclusive=491, offset=491,
                                                    algorithm='sum8')))
        timing = dict(activity_sample_seconds=.12, node_publish_timeout_seconds=3,
                      idle_poll_seconds=.001, relay_delay_seconds=.004,
                      signature_check_seconds=1)
        return Protocol(Path(__file__), self.id, 'Time Crisis 3 arcade ' + self.region,
                        tuple(identity), 'ee-ring-relay-v1', 2,
                        tuple((ee_address(a), w) for a, w in self.signatures),
                        MappingProxyType(memory), MappingProxyType(packet),
                        MappingProxyType(node), MappingProxyType(timing),
                        MappingProxyType({'scope': 'unqualified arcade candidate'}))


# Independently ported and loopback-tested maps from TC3-LINK-PROTOCOL.md.
BUILDS = (
    Build('JP', 'NM00012', '60751f93',
          '738827047343a17ff63e977310afd832af77b24a7aacd98e9f95c33d44bc6272',
          b'J0', 0x20807c,
          ((0x100300, 0x0c09444c), (0x100308, 0x0c09324c),
           (0x24caa8, 0x90256c38), (0x251178, 0x0c08201c)),
          (0x1df1dc0, 0x1de9540, 0x377f48, 0x377f4c,
           0x377f50, 0x377f40, 0x377fac), 0x1923a36, 0x1de6700),
    Build('EX', 'NM00012E', '43c17d74',
          'b025691a8bd275553a4a834daba5fa2af22dd37fddc64bb684f31f963f2dc7c7',
          b'E0', 0x20833c,
          ((0x100300, 0x0c094de0), (0x100308, 0x0c093be0),
           (0x24f0f8, 0x902596d8), (0x2537c8, 0x0c0820cc)),
          (0x1df48c0, 0x1dec040, 0x37a9cc, 0x37a9d0,
           0x37a9d4, 0x37a9c4, 0x37aa2c), 0x1926536, 0x1de9200),
    Build('US', 'NM00012U', '65d8a7cd',
          '35c08b7a7a18b52963072d8bdbf00d5252ce5d80f817a8ca668872ba7e95986d',
          b'U0', 0x20829c,
          ((0x100300, 0x0c094b54), (0x100308, 0x0c093954),
           (0x24e6c8, 0x90258b38), (0x252d98, 0x0c0820a4)),
          (0x1df3cc0, 0x1deb440, 0x379e4c, 0x379e50,
           0x379e54, 0x379e44, 0x379eac), 0x1925936, 0x1de8600),
)


def inspect(client):
    """Fail closed on unknown metadata, code, native node or cabinet setting."""
    before = client.info()
    identity, status = before
    if len(identity) != 3 or identity[0] != SERIAL or status not in (0, 1):
        raise RuntimeError('not a running or paused TC3 arcade guest')
    matches = [b for b in BUILDS if b.crc == identity[1]]
    if len(matches) != 1:
        raise RuntimeError('unknown TC3 arcade CRC')
    build = matches[0]
    protocol = build.candidate(identity)
    if any(client.read(a) != w for a, w in protocol.signatures):
        raise RuntimeError('TC3 arcade immutable signature mismatch')
    if client.read(protocol.node['address']) != NATIVE_GETTER:
        raise RuntimeError('TC3 arcade node getter not original; restart VM')
    # Cabinet is a u16 at +2 of the aligned word.
    if (client.read(ee_address(build.cabinet & ~3)) >> 16) & 0xffff:
        raise RuntimeError('TC3 arcade CABINET must be LINKED')
    if client.read(protocol.memory['published_node']) != 0:
        raise RuntimeError('TC3 arcade native node is not zero')
    state = client.read(ee_address(build.link_object))
    if state not in (2, 3):
        raise RuntimeError('TC3 arcade link object not initialized')
    data = client.block(protocol.memory['transmit_buffer'], 3 * 492)
    if not RingRelay(protocol).valid(data) or data[3:5] != build.header:
        raise RuntimeError('TC3 arcade TX group or region header invalid')
    if client.info() != before:
        raise RuntimeError('TC3 arcade metadata/status changed during probe')
    return build, protocol, state


def inspect_pair(a, b):
    """Return a same-build candidate, never relay or write into either guest."""
    if endpoint_key(a.endpoint) == endpoint_key(b.endpoint):
        raise RuntimeError('duplicate TC3 arcade endpoints')
    ba, pa, sa = inspect(a)
    bb, pb, sb = inspect(b)
    if ba != bb or pa.identity != pb.identity:
        raise RuntimeError('TC3 arcade peer region/revision mismatch')
    if a.info()[0] != pa.identity or b.info()[0] != pb.identity:
        raise RuntimeError('TC3 arcade metadata changed during pair probe')
    return pa, (sa, sb)


def cli(argv, pine_factory):
    import argparse
    parser = argparse.ArgumentParser(description='Read-only TC3 arcade pair probe')
    parser.add_argument('a', help='local PINE port or Unix socket')
    parser.add_argument('b', help='local PINE port or Unix socket')
    args = parser.parse_args(argv)
    a, b = pine_factory(args.a), pine_factory(args.b)
    try:
        protocol, states = inspect_pair(a, b)
        print('TC3 arcade candidate:', protocol.id, 'link object states:', states)
        print('Read-only admission passed; writable relay not qualified.')
        return 0
    except (OSError, EOFError, RuntimeError, ValueError) as exc:
        print('TC3 arcade probe rejected:', exc)
        return 1
    finally:
        a.close()
        b.close()
