# SPDX-License-Identifier: GPL-3.0-only
"""Read-only ACUART log analysis: only metadata may reach the output."""
import unittest

from . import acuart_irq_log_diagnostic as d


def packet(cmd, payload=b''):
    body=bytes((len(payload)+6,cmd,0x30,0x30,0x30))+payload+b'\x03'
    check=0
    for v in body:
        check^=v
    return b'\x02'+body+bytes((check,))


def lines(data, *, interrupts=False):
    out=[]
    for start in range(0,len(data),16):
        out.append('[  10.000] ACUART:Read16  00A')
        out.extend(f'[  10.001] ACUART:TX:{value:02X}' for value in data[start:start+16])
        if interrupts:
            out.append('[  10.002] ACUART:Read16  004')
        out.append('[  10.003] ACUART:Read16  002')
    return out


class OriginalEmulatorLogTests(unittest.TestCase):
    def test_full_print_stream_reports_only_command_metadata(self):
        data=packet(0x10)+b'\x05'+packet(0xb0)+packet(0x7c,b'010PRIVATE')
        stats=d.analyze(lines(data,interrupts=True))
        self.assertEqual(stats['completed_outbound'],
                         {'0x10':1,'0xb0':1,'0x7c':1,'ENQ':1})
        self.assertFalse(stats['missing_uart_isr_signature'])
        self.assertEqual(stats['checksum_errors'],0)
        self.assertIsNone(stats['trailing_partial_frame'])
        self.assertNotIn('PRIVATE',str(stats))

    def test_incomplete_font_and_absent_isr(self):
        last=packet(0x7a,bytes((32,))+bytes(72))
        self.assertEqual(len(last),81)
        data=packet(0x10)+packet(0x7a,bytes((9,))+bytes(72))+last[:17]
        stats=d.analyze(lines(data))
        self.assertTrue(stats['missing_uart_isr_signature'])
        self.assertEqual(stats['completed_outbound'],{'0x10':1,'0x7a':1})
        self.assertEqual(stats['trailing_partial_frame'],
                         {'bytes_emitted':17,'expected_bytes':81,
                          'command':'0x7a','font_slot':32,'incomplete':True})

    def test_bad_stream_fails_closed(self):
        self.assertTrue(d.analyze(lines(packet(0x10)+b'\xff'))['framing_error'])

    def test_empty_does_not_claim_irq_gap(self):
        self.assertFalse(d.analyze([])['missing_uart_isr_signature'])


if __name__=='__main__':
    unittest.main()
