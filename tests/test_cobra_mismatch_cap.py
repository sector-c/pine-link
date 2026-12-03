"""Native bit 0x8 (eight sequence mismatches) is not terminal for the relay.

Native EX/JP RX validators recompute the low state bits on every packet, so the
next exact-sequence packet clears 0x8. The relay keeps the session, refuses
non-exact packets while capped and publishes the exact one.
"""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from arcade_profiles import EX
from research.cobra_continuous_ex_jp_candidate import run
from tests.test_cobra_cold_sequence_guard import FakePeer


class MismatchCapTests(unittest.TestCase):
    def run_relay(self, native, sequences, seconds=0.16, ticks=5000):
        peers = [FakePeer('28011'), FakePeer('28012')]
        scans = [0]

        def inspect(peer, pcb, *, initial=None):
            if pcb == 1:
                return None
            scans[0] += 1
            seq = sequences[min(scans[0], len(sequences)) - 1]
            return initial, b'\x00' * 6 + bytes([seq]) + b'\x00' * 5

        runner = SimpleNamespace(
            mirror=0x1000, rx=0x2000,
            guard=lambda peer, pcb: ('same-revision',),
            stable=lambda state, pcb: True,
            state=lambda peer: native[peers.index(peer)].copy(),
            inspect=inspect,
        )
        clock = iter(i / 1000 for i in range(ticks))
        with tempfile.TemporaryDirectory() as work, \
             patch('research.cobra_continuous_ex_jp_candidate.make_runner', return_value=runner), \
             patch('research.cobra_continuous_ex_jp_candidate.encode', side_effect=lambda src, hdr: src), \
             patch('research.cobra_continuous_ex_jp_candidate.decode', side_effect=lambda src, hdr: src), \
             patch('research.cobra_continuous_ex_jp_candidate.time.monotonic', side_effect=lambda: next(clock)), \
             patch('research.cobra_continuous_ex_jp_candidate.time.sleep'):
            run(peers, Path(work), seconds, profile=EX, cold=True, bounded_trace=True)
            events = [json.loads(r) for r in (Path(work) / 'relay.jsonl').read_text().splitlines()]
        return peers, events

    def state(self, **kw):
        row = dict(counter=500, mode=2, state=0x202, seqword=0, expected=29, rx_header=0, good=0,
                   command=0, rx_cursor=0x2000, length=12, tx_header=0x1234, tx_cursor=0x3400)
        row.update(kw)
        return row

    def test_capped_follower_keeps_session_and_takes_only_exact(self):
        native = [self.state(), self.state(state=0x308, seqword=8 | (30 << 8), expected=30)]
        peers, events = self.run_relay(native, [29, 29, 30])
        published = [(e['pcb'], e['seq']) for e in events if e['event'] == 'publish']
        self.assertEqual(published, [(2, 30)])
        self.assertTrue(any(e['event'] == 'mismatch_cap' and e['pcb'] == 2 for e in events))
        self.assertFalse(any(e['event'] == 'stop' for e in events))
        summary = [e for e in events if e['event'] == 'summary'][0]
        self.assertEqual(summary['mismatch_caps'], [0, 1])
        self.assertEqual(len(peers[1].writes), 1)

    def test_capped_with_stale_header_still_takes_exact(self):
        # At the cap the game resets the RX cursor but leaves the header
        # uncleared (live EX run). The buffer is free for the exact packet.
        native = [self.state(), self.state(state=0x308, seqword=8 | (30 << 8), expected=30,
                                           rx_header=0x4e3d3155)]
        peers, events = self.run_relay(native, [29, 30])
        published = [(e['pcb'], e['seq']) for e in events if e['event'] == 'publish']
        self.assertEqual(published, [(2, 30)])
        self.assertFalse(any(e['event'] == 'stop' for e in events))

    def test_stale_header_without_cap_still_blocks(self):
        native = [self.state(), self.state(state=0x300, expected=30, rx_header=0x4e3d3155)]
        peers, events = self.run_relay(native, [30])
        self.assertFalse(any(e['event'] == 'publish' and e['pcb'] == 2 for e in events))

    def test_asymmetric_cold_link_pauses_mode3_side(self):
        # PCB1 finished the handshake, PCB2 keeps restarting it in mode 2.
        native = [self.state(mode=3, state=0x200, good=32), self.state(state=0x300, good=3, expected=30)]
        peers, events = self.run_relay(native, [29, 30], seconds=4.0, ticks=200000)
        holds = [e for e in events if e['event'] == 'asymmetric_withhold']
        self.assertEqual([e['pcb'] for e in holds][:1], [1])
        start = holds[0]['t']
        released = [e['t'] for e in events if e['event'] == 'asymmetric_released']
        end = released[0] if released else float('inf')
        self.assertFalse(any(e['event'] == 'publish' and e['pcb'] == 1 and start < e['t'] < end for e in events))
        self.assertFalse(any(e['event'] == 'stop' for e in events))

    def test_capped_mode3_state_is_valid(self):
        native = [self.state(mode=3, state=0x208), self.state(mode=3, state=0x300, expected=30)]
        _, events = self.run_relay(native, [30])
        self.assertFalse(any(e['event'] == 'stop' for e in events))

    def test_unrelated_state_bits_still_end_session(self):
        native = [self.state(state=0x210), self.state(state=0x300)]
        with self.assertRaisesRegex(RuntimeError, 'lost combat readiness'):
            self.run_relay(native, [29])


if __name__ == '__main__':
    unittest.main()
