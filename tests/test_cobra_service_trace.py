# SPDX-License-Identifier: GPL-3.0-only
"""Tests exercise real-shaped PCSX2x6 UART logs, no game assets needed."""
import unittest

from tools.cobra_service_trace import analyze


def lines(direction, raw):
    return [f'[   33.1234] ACUART:{direction}:{b:02X}' for b in raw]


INIT = bytes.fromhex('02 07 10 00 00 00 31 03 25')
EJECT = bytes.fromhex('02 06 80 00 00 00 03 85')
INIT_STATUS = bytes.fromhex('02 06 10 A1 30 33 03 B7')


class ServiceTraceTests(unittest.TestCase):
    def test_stock_uart_transmits_but_cannot_acknowledge(self):
        report = analyze(lines('TX', INIT * 5 + EJECT * 6))
        self.assertEqual(report['tx_packets_by_command'], {'0x10': 5, '0x80': 6})
        self.assertEqual(report['rx_bytes'], 0)
        self.assertFalse(report['initialization_reply_observed'])
        self.assertEqual(report['tx_invalid_frames'], 0)

    def test_ack_alone_cannot_claim_reader_initialized(self):
        report = analyze(lines('TX', INIT) + lines('RX', b'\x06'))
        self.assertEqual(report['rx_controls'], {'ACK': 1})
        self.assertFalse(report['initialization_reply_observed'])

    def test_real_yacardemu_style_init_sequence(self):
        report = analyze(lines('TX', INIT) + lines('RX', b'\x06') +
                         lines('TX', b'\x05') + lines('RX', INIT_STATUS))
        self.assertEqual(report['rx_packets_by_command'], {'0x10': 1})
        self.assertEqual(report['tx_controls'], {'ENQ': 1})
        self.assertTrue(report['initialization_reply_observed'])

    def test_reject_bad_checksum_and_truncated_response(self):
        bad = INIT_STATUS[:-1] + b'\x00'
        report = analyze(lines('TX', INIT) + lines('RX', b'\x06' + bad))
        self.assertFalse(report['initialization_reply_observed'])
        self.assertEqual(report['rx_invalid_frames'], 1)
        report = analyze(lines('TX', INIT) + lines('RX', INIT_STATUS[:4]))
        self.assertEqual(report['rx_pending_bytes'], 4)
        self.assertFalse(report['initialization_reply_observed'])

    def test_noise_and_multiple_log_entries(self):
        report = analyze(['[  4.3] ACUART:Read16  00A',
                          '[  4.4] test in error',
                          'ACUART:TX:ZZ',
                          'ACUART:RX:06extra'])
        self.assertEqual(report['tx_bytes'], 0)
        self.assertEqual(report['rx_bytes'], 0)
        self.assertEqual(report['rx_controls'], {})


if __name__ == '__main__':
    unittest.main()
