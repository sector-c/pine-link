"""Offline synthetic framing and fail-closed admission for two GT3 guests."""
import socket
import struct
import unittest

from research.gt3.readonly_dual_boot_preflight import (
    IDENTITY, SENTINELS, DRIVER_PTR, PreflightRejected, check_cohort, inspect_guest,
)


class FakePine:
    family = socket.AF_UNIX

    def __init__(self, pid, *, identity=IDENTITY, vm_state=0, changed=None, bad_reply=None):
        self.pid = pid
        self.identity = identity
        self.vm_state = vm_state
        self.data = dict(SENTINELS, **{})
        self.data[DRIVER_PTR] = 0x0094D530
        if changed:
            self.data.update(changed)
        self.bad_reply = bad_reply
        self.pending = b''
        self.commands = []
        self.closed = False

    def settimeout(self, seconds):
        self.timeout = seconds

    def getsockopt(self, level, option, size):
        self.assert_owner_called = True
        return struct.pack('3i', self.pid, 0, 0)

    def sendall(self, packet):
        declared, = struct.unpack_from('<I', packet)
        assert declared == len(packet)
        command = packet[4:]
        self.commands.append(command)
        if command == b'\x0c\x0d\x0e\x0f':
            answer = b''.join(struct.pack('<I', len(s) + 1) + s.encode('ascii') + b'\0'
                              for s in self.identity) + struct.pack('<I', self.vm_state)
        else:
            addresses = []
            for opcode, address in struct.iter_unpack('<BI', command):
                if opcode != 2:
                    raise AssertionError('preflight attempted a write')
                addresses.append(address)
            answer = b''.join(struct.pack('<I', self.data.get(a, 0)) for a in addresses)
        response = b'\0' + answer
        length = len(response) + 4
        if self.bad_reply == 'too_short':
            length = 4
        elif self.bad_reply == 'error':
            response = b'\x01' + answer
        self.pending = struct.pack('<I', length) + response

    def recv(self, n):
        result, self.pending = self.pending[:min(2, n)], self.pending[min(2, n):]
        return result

    def close(self):
        self.closed = True


class ColdBootAdmissionTests(unittest.TestCase):
    def setUp(self):
        self.sockets = {'/tmp/a': FakePine(101), '/tmp/b': FakePine(202)}
        self.peers = [('/tmp/a', 101), ('/tmp/b', 202)]
        self.connector = self.sockets.__getitem__

    def test_two_original_guests_pass_without_writes(self):
        result = check_cohort(self.peers, connector=self.connector)
        self.assertTrue(result['original_dual_boot_verified'])
        self.assertFalse(result['linked_race_verified'])
        self.assertFalse(result['production_qualified'])
        for sock in self.sockets.values():
            self.assertTrue(sock.closed)
            self.assertEqual(len(sock.commands), 2)
            self.assertEqual(sock.commands[0], b'\x0c\x0d\x0e\x0f')

    def test_pid_mismatch_rejected_before_guest_read(self):
        with self.assertRaisesRegex(PreflightRejected, 'owner PID'):
            inspect_guest('/tmp/a', 999, connector=self.connector)
        self.assertEqual(self.sockets['/tmp/a'].commands, [])
        self.assertTrue(self.sockets['/tmp/a'].closed)

    def test_changed_dispatch_rejected(self):
        self.sockets['/tmp/b'].data[0x001152CC] = 0xDEADBEEF
        with self.assertRaisesRegex(PreflightRejected, '0x001152cc'):
            check_cohort(self.peers, connector=self.connector)

    def test_unexpected_identity_rejected(self):
        self.sockets['/tmp/a'].identity = ('pbpx-95503', '8aa991b0', '1.00')
        with self.assertRaisesRegex(PreflightRejected, 'original running GT3'):
            check_cohort(self.peers, connector=self.connector)

    def test_paused_state_rejected(self):
        self.sockets['/tmp/a'].vm_state = 1
        with self.assertRaises(PreflightRejected):
            check_cohort(self.peers, connector=self.connector)

    def test_missing_original_driver_rejected(self):
        self.sockets['/tmp/b'].data[DRIVER_PTR] = 0
        with self.assertRaisesRegex(PreflightRejected, 'driver pointer'):
            check_cohort(self.peers, connector=self.connector)

    def test_bad_reply_length_rejected(self):
        self.sockets['/tmp/a'].bad_reply = 'too_short'
        with self.assertRaisesRegex(PreflightRejected, 'packet length'):
            check_cohort(self.peers, connector=self.connector)

    def test_repeated_socket_and_pid_rejected(self):
        for peers in ([('/tmp/a', 101), ('/tmp/a', 202)],
                      [('/tmp/a', 101), ('/tmp/b', 101)]):
            with self.assertRaisesRegex(PreflightRejected, 'duplicate'):
                check_cohort(peers, connector=self.connector)

    def test_only_2_to_8_peers(self):
        with self.assertRaisesRegex(PreflightRejected, '2..8'):
            check_cohort([('/tmp/a', 101)], connector=self.connector)


if __name__ == '__main__':
    unittest.main()
