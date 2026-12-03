"""Cold EX relay guard regression from the Windows 28011/28012 handshake trace."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from arcade_profiles import EX
from research.cobra_continuous_ex_jp_candidate import run


class FakePeer:
    def __init__(self, endpoint):
        self.endpoint = endpoint
        self.writes = []

    def read(self, address):
        return 1 if self.endpoint == '28012' else 0

    def block(self, address, count):
        return bytes(count)

    def call(self, batch):
        self.writes.append(batch)
        return b''


class ColdExRelayGuardTests(unittest.TestCase):
    def test_budget_hold_then_exact_sequence_resumes_existing_relay(self):
        self._run_guard(False)

    def test_passive_timing_preserves_guard(self):
        self._run_guard(True)

    def _run_guard(self, enabled):
        peers = [FakePeer('28011'), FakePeer('28012')]
        native = [
            dict(counter=500, mode=2, state=0x202, seqword=0, expected=29,
                 rx_header=0, good=0, command=0, rx_cursor=0x2000, length=12, tx_header=0x1234, tx_cursor=0x3400),
            dict(counter=500, mode=2, state=0x302, seqword=6, expected=30,
                 rx_header=0, good=0, command=0, rx_cursor=0x2000, length=12, tx_header=0x1234, tx_cursor=0x3400),
        ]
        scans = [0]

        def inspect(peer, pcb, *, initial=None):
            if pcb == 1:
                return None
            scans[0] += 1
            # First snapshot is the failing preceding sequence, then the
            # original source makes its exact sequence available.
            sequence = 29 if scans[0] == 1 else 30
            src = b'\x00' * 6 + bytes([sequence]) + b'\x00' * 5
            return initial, src

        runner = SimpleNamespace(
            mirror=0x1000, rx=0x2000,
            guard=lambda peer, pcb: ('same-revision',),
            stable=lambda state, pcb: True,
            state=lambda peer: native[peers.index(peer)].copy(),
            inspect=inspect,
        )
        clock = iter(i / 1000 for i in range(3000))
        with tempfile.TemporaryDirectory() as work, \
             patch('passive_timing.ENABLED', enabled), \
             patch('research.cobra_continuous_ex_jp_candidate.make_runner', return_value=runner), \
             patch('research.cobra_continuous_ex_jp_candidate.encode', side_effect=lambda src, hdr: src), \
             patch('research.cobra_continuous_ex_jp_candidate.decode', side_effect=lambda src, hdr: src), \
             patch('research.cobra_continuous_ex_jp_candidate.time.monotonic', side_effect=lambda: next(clock)), \
             patch('research.cobra_continuous_ex_jp_candidate.time.sleep'):
            run(peers, Path(work), 0.16, profile=EX, cold=True,
                phase89_policy='budgeted', bounded_trace=True)
            if enabled:
                timing = json.loads((Path(work) / 'passive-timing.json').read_text())
                samples = [e for t in timing['threads'] for e in t['events']]
                pubs = [e for e in samples if e['event'] == 'publication']
                self.assertEqual([(e['pcb'],e['sequence'],e['expected']) for e in pubs], [(2,30,30)])
                self.assertTrue(all(e['success'] for e in pubs))
                self.assertTrue(any(e['event']=='sleep' and e['requested_ns']==500000 for e in samples))
                self.assertTrue(any(e['event']=='relay_pass' for e in samples))
            events = [json.loads(row) for row in (Path(work) / 'relay.jsonl').read_text().splitlines()]

        holds = [e for e in events if e['event'] == 'cold_ex_sequence_hold']
        resumes = [e for e in events if e['event'] == 'cold_ex_sequence_resumed']
        published = [e for e in events if e['event'] == 'publish']
        self.assertEqual(len(holds), 1)
        self.assertEqual(len(resumes), 1)
        self.assertEqual(holds[0]['port'], '28012')
        self.assertEqual(holds[0]['native_mismatches'], 6)
        self.assertEqual(resumes[0]['seq'], 30)
        self.assertEqual([(e['pcb'], e['seq']) for e in published], [(2, 30)])
        self.assertEqual(len(peers[0].writes), 0)
        self.assertEqual(len(peers[1].writes), 1)

