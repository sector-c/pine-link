# SPDX-License-Identifier: GPL-3.0-only
"""Optional genuine YACardEmu C1231BR model over socket/PTY and candidate ring.

Requires an *external* binary built from YACardEmu's original C++ BR reader
model with unrelated hosting functions stubbed. This is NOT a whole-emulator
or in-game test. No private executable, card image, or game media is included.
"""
import os
import select
import socket
import subprocess
import sys
import time
from pathlib import Path
import unittest

from loco.iop_ring import IopRing

READER = os.environ.get('PINE_READER_YACARDEMU_MODEL_BIN', '')
SUPPORTED = (sys.platform == 'linux' and READER and Path(READER).is_file()
             and os.access(READER, os.X_OK))


@unittest.skipUnless(SUPPORTED, 'external original YACardEmu C1231BR harness unavailable')
class OriginalReaderOverRingTests(unittest.TestCase):
    def test_init_enq_and_real_status_reply(self):
        from loco.pty_bridge import LoCoPTYBridge
        from loco.sanwa import decode_packet
        expected = bytes.fromhex('06 02 06 10 A1 30 33 03 B7')
        with LoCoPTYBridge() as bridge:
            reader = subprocess.Popen([READER, bridge.slave_path],
                                      stdin=subprocess.DEVNULL,
                                      stdout=subprocess.DEVNULL,
                                      stderr=subprocess.PIPE)
            try:
                # Allow original model to open its PTY before the sender connects.
                for _ in range(40):
                    if reader.poll() is not None:
                        self.fail('original model exited before initialization')
                    time.sleep(.01)
                    # Both endpoints ready after a brief serial startup interval.
                    if _ >= 9:
                        break
                ring = IopRing(generation=0x1241, token=0xCAFE)
                ring.simulated_guest_write_tx(bytes.fromhex('02071000000031032505'))
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as host:
                    host.settimeout(2)
                    host.connect(str(bridge.socket_path))
                    host.sendall(ring.simulated_host_take_tx())
                    reply = bytearray()
                    deadline = time.monotonic() + 4
                    while len(reply) < len(expected) and time.monotonic() < deadline:
                        readable, _, _ = select.select([host], [], [], 0.4)
                        if readable:
                            block = host.recv(256)
                            if not block:
                                break
                            reply.extend(block)
                    self.assertEqual(bytes(reply), expected)
                    packet = decode_packet(bytes(reply[1:]))
                    self.assertEqual(packet.command, 0x10)
                    ring.simulated_host_write_rx(bytes(reply))
                    self.assertEqual(ring.simulated_guest_read_rx(),
                                     bytes((len(expected),)) + expected)
                    self.assertEqual(ring.simulated_guest_read_rx(), b'\0')
            finally:
                if reader.poll() is None:
                    reader.terminate()
                reader.communicate(timeout=3)


if __name__ == '__main__':
    unittest.main()
