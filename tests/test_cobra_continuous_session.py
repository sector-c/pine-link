import unittest
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch
from types import SimpleNamespace
from arcade_profiles import EX, JP, ee_address
from research.cobra_continuous_session import Startup, RevisionMismatch, CabinetOrderChanged, main


class Clock:
    def __init__(self): self.now = 0
    def __call__(self): return self.now
    def sleep(self, n): self.now += n


class Client:
    def __init__(self, endpoint, role, profile=JP):
        self.endpoint, self.role = endpoint, role
        self.profile = profile
        self.writes = []
        self.reply = b''
        self.flags = 1
        self.mirror = 0
        self.fail = False
    def call(self, plan):
        self.writes.append(plan)
        if self.fail: raise EOFError('lost reply')
        self.flags, self.mirror = 0x61 + 8*self.role, self.role
        return self.reply
    def read(self, address):
        if self.profile is not None:
            if address == ee_address(self.profile.selector): return self.role
            anchors = {ee_address(a): w for a, w in self.profile.signatures}
            if address in anchors: return anchors[address]
        return self.flags if address == 0x80001000 else self.mirror
    def info(self):
        return ('nm00021', 'test', '1'), 0


class StartupTests(unittest.TestCase):
    def session(self, profile=JP, require55=False):
        clients = [Client('28011', 0, profile), Client('28012', 1, profile)]
        with patch.dict('os.environ', {'PINE_COBRA_REQUIRE_55': '1' if require55 else '0'}):
            s = Startup(clients, profile)
        m = Mock(flags=0x1000, mirror=0x2000, profile=profile)
        m.guard.side_effect = lambda p, i: ('nm00021', 'test', '1') if p.role == i else (_ for _ in ()).throw(RuntimeError('wrong role'))
        m.state.side_effect = lambda p: dict(counter=300+p.role, length=55, flags=p.flags)
        m.cold_plan.side_effect = lambda r, i, mirror: bytes([i])
        s.map = m
        s.detected_profile = profile
        return s, clients
    def test_initializes_both_revisions_once(self):
        for profile in (EX, JP):
            s, c = self.session(profile)
            r = s.initialize()
            self.assertEqual([x['flags'] for x in r['after']], [0x61, 0x69])
            self.assertEqual([x.writes for x in c], [[b'\0'], [b'\1']])
            with self.assertRaisesRegex(RuntimeError, 'already attempted'): s.initialize()
    def test_read_only(self):
        s, c = self.session(); r = s.initialize(check_only=True)
        self.assertTrue(r['check_only']); self.assertNotIn('after', r)
        self.assertFalse(s.attempted); self.assertFalse(any(x.writes for x in c))
    def test_reject_duplicate_endpoint_alias(self):
        with self.assertRaises(ValueError): Startup([Client('028011',0),Client('28011',1)],JP)
    def test_skew_and_unready_timeout_without_write(self):
        for row in (dict(counter=100,length=55),dict(counter=600,length=55)):
            s,c=self.session();t=Clock()
            s.map.state.side_effect=lambda p: row if p.role==1 else dict(counter=300,length=55)
            with self.assertRaisesRegex(RuntimeError,'no initialization attempted'):s.initialize(1,clock=t,sleep=t.sleep)
            self.assertFalse(any(x.writes for x in c))
    def test_short_frames_admitted_on_native_link_state(self):
        # 2 IN 1 boot checks and reader-on boots both send 13-byte frames.
        for profile in (EX, JP):
            s, c = self.session(profile); t = Clock()
            s.map.state.side_effect = lambda p: dict(counter=300 + p.role, length=13, flags=p.flags)
            result = s.initialize(1, clock=t, sleep=t.sleep)
            self.assertTrue(s.attempted)
            self.assertEqual([r['length'] for r in result['before']], [13, 13])
            self.assertIsNone(s.readiness_evidence()['required_length'])

    def test_short_frames_still_need_pristine_link_state(self):
        s, c = self.session(EX); t = Clock()
        s.map.state.side_effect = lambda p: dict(counter=300, length=13)
        s.map.cold_plan.side_effect = RuntimeError('not pristine inactive cold startup')
        with self.assertRaisesRegex(RuntimeError, 'no initialization attempted'):
            s.initialize(1, clock=t, sleep=t.sleep)
        self.assertFalse(any(p.writes for p in c))

    def test_short_ex_packet_timeout_has_explicit_readiness_evidence(self):
        s, c = self.session(EX, require55=True); t = Clock()
        s.map.state.side_effect = lambda p: dict(counter=300, length=13 if p.role == 1 else 55)
        with self.assertRaisesRegex(RuntimeError, 'length_not_55'):
            s.initialize(1, clock=t, sleep=t.sleep)
        report = s.readiness_evidence()
        self.assertGreater(report['lengths_by_pcb'][1]['13'], 0)
        self.assertEqual(report['last_reason'], 'length_not_55')
        self.assertFalse(report['attempted'])
        self.assertFalse(any(p.writes for p in c))

    def test_persistent_short_idle_advisory_is_not_admission(self):
        s, c = self.session(EX, require55=True); t = Clock()
        s.map.state.side_effect = lambda p: dict(counter=300, length=13 if p.role == 1 else 55,
                                                mode=2, state=0x201, flags=1)
        with patch('builtins.print') as log:
            with self.assertRaisesRegex(RuntimeError, 'length_not_55'):
                s.initialize(3, clock=t, sleep=t.sleep)
        report = s.readiness_evidence()
        self.assertEqual(len(report['startup_advisories']), 1)
        self.assertEqual(report['startup_advisories'][0]['pcb'], 2)
        self.assertEqual(report['startup_advisories'][0]['classification'], 'possible_reader_startup_block')
        self.assertIn('CARD R/W LINK ERROR', report['startup_advisories'][0]['message'])
        log.assert_called_once()
        self.assertFalse(report['attempted'])
        self.assertFalse(any(p.writes for p in c))

    def test_short_idle_then_native_readiness_can_initialize(self):
        s, c = self.session(EX, require55=True); t = Clock()
        s.map.state.side_effect = lambda p: dict(counter=300,
            length=13 if p.role == 1 and t.now < 2.5 else 55,
            mode=2, state=0x201, flags=p.flags)
        with patch('builtins.print') as log:
            result = s.initialize(5, clock=t, sleep=t.sleep)
        self.assertTrue(s.attempted)
        self.assertEqual([p.writes for p in c], [[b'\0'], [b'\1']])
        self.assertEqual([r['length'] for r in result['before']], [55, 55])
        self.assertEqual(len(s.readiness_evidence()['startup_advisories']), 1)
        log.assert_called_once()

    def test_short_idle_advisory_does_not_assert_reader_fault_for_other_states(self):
        for profile, state in ((JP, 0x201), (EX, 0x200)):
            s, c = self.session(profile, require55=True); t = Clock()
            s.map.state.side_effect = lambda p: dict(counter=300, length=13,
                                                    mode=2, state=state, flags=1)
            with patch('builtins.print') as log:
                with self.assertRaisesRegex(RuntimeError, 'length_not_55'):
                    s.initialize(3, clock=t, sleep=t.sleep)
            self.assertEqual(s.readiness_evidence()['startup_advisories'], [])
            log.assert_not_called()
            self.assertFalse(any(p.writes for p in c))

    def test_wrong_identity_and_role(self):
        for wrong in ('identity','role'):
            s,c=self.session();t=Clock()
            if wrong=='identity':s.map.guard.side_effect=lambda p,i: (str(i),)
            else:c[1].role=0
            with self.assertRaises(RuntimeError):s.initialize(1,clock=t,sleep=t.sleep)
            self.assertFalse(any(x.writes for x in c))
    def test_changed_observation_no_write(self):
        s,c=self.session();t=Clock();n=[0]
        def state(p):
            n[0]+=1
            return dict(counter=300+n[0],length=55)
        s.map.state.side_effect=state
        with self.assertRaises(RuntimeError):s.initialize(1,clock=t,sleep=t.sleep)
        self.assertFalse(any(x.writes for x in c))
    def test_partial_write_is_latched(self):
        s,c=self.session();c[1].fail=True
        with self.assertRaises(EOFError):s.initialize()
        with self.assertRaisesRegex(RuntimeError,'already attempted'):s.initialize()
        self.assertEqual([x.writes for x in c],[[b'\0'],[b'\1']])
    def test_unexpected_write_reply_stops_before_peer(self):
        s,c=self.session();c[0].reply=b'bad'
        with self.assertRaisesRegex(RuntimeError,'write reply'):s.initialize()
        self.assertEqual(c[1].writes,[]);self.assertTrue(s.attempted)

    def test_auto_detects_both_original_fingerprints(self):
        for profile in (EX, JP):
            fixture, c = self.session(profile)
            s = Startup(c)
            with patch('research.cobra_continuous_session.LiveMap', return_value=fixture.map) as factory:
                r = s.initialize()
            factory.assert_called_once_with(profile)
            self.assertIs(s.detected_profile, profile)
            self.assertEqual(r['revision'], profile.id)
            self.assertEqual([x.writes for x in c], [[b'\0'], [b'\1']])

    def test_mixed_or_explicit_mismatch_never_writes(self):
        for profiles, expected in (((EX, JP), None), ((JP, EX), None), ((JP, JP), EX)):
            c = [Client(str(28011+i), i, p) for i, p in enumerate(profiles)]
            s = Startup(c, expected)
            with self.assertRaises(RevisionMismatch): s.initialize()
            self.assertIsNone(s.map)
            self.assertFalse(s.attempted)
            self.assertFalse(any(x.writes for x in c))

    def test_waits_for_loaded_code_without_writes(self):
        fixture, c = self.session(EX)
        c[1].profile = None
        s = Startup(c); t = Clock()
        def sleep(n):
            self.assertFalse(any(x.writes for x in c))
            c[1].profile = EX
            t.sleep(n)
        with patch('research.cobra_continuous_session.LiveMap', return_value=fixture.map):
            r = s.initialize(1, check_only=True, clock=t, sleep=sleep)
        self.assertEqual(r['revision'], EX.id)
        self.assertGreater(t.now, 0)
        self.assertFalse(any(x.writes for x in c))

    def test_unknown_timeout_and_revision_change(self):
        c = [Client('28011', 0, None), Client('28012', 1, None)]
        s = Startup(c); t = Clock()
        with self.assertRaisesRegex(RuntimeError, 'no initialization attempted'):
            s.initialize(1, clock=t, sleep=t.sleep)
        self.assertFalse(any(x.writes for x in c))
        for p in c: p.profile = EX
        self.assertIs(s.detect(), EX)
        for p in c: p.profile = JP
        with self.assertRaisesRegex(RevisionMismatch, 'revision changed'): s.detect()
        self.assertFalse(any(x.writes for x in c))

    def test_native_role_order_ignores_argument_order(self):
        for profile in (EX, JP):
            fixture, c = self.session(profile)
            s = Startup(c[::-1])
            with patch('research.cobra_continuous_session.LiveMap', return_value=fixture.map):
                r = s.initialize()
            self.assertEqual(s.order, (1, 0))
            self.assertEqual(r['cabinet_endpoints'], ['28011', '28012'])
            self.assertEqual([p.writes for p in c], [[b'\0'], [b'\1']])

    def test_changed_roles_after_binding_never_write(self):
        for roles in ((1, 0), (0, 0), (0, 2)):
            s, c = self.session(); s.order_clients()
            c[0].role, c[1].role = roles
            with self.assertRaises(CabinetOrderChanged): s.initialize()
            self.assertFalse(any(p.writes for p in c))

    def test_cli_uses_native_order_for_relay(self):
        fixture, c = self.session(EX)
        with tempfile.TemporaryDirectory() as root, \
             patch('platforms.get_backend', return_value=Mock()), \
             patch('research.cobra_continuous_session.Pine', side_effect=c[::-1]), \
             patch('research.cobra_continuous_session.LiveMap', return_value=fixture.map), \
             patch('research.cobra_continuous_session.run') as relay:
            for p in c: p.close = Mock()
            target = Path(root) / 'trace'
            code = main(['28012', '28011', '--seconds', '1', '--evidence', str(target), '--confirm-disposable'])
            self.assertEqual(code, 0)
            self.assertEqual(relay.call_args.args[0], tuple(c))
            self.assertIs(relay.call_args.kwargs['profile'], EX)
            for p in c: p.close.assert_called_once()
