"""Protocol-driven Cobra reader auto-activation and fail-closed lifecycle."""
from dataclasses import replace
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest

from arcade_profiles import EX, JP
from hub.arbitration import ArbitrationState, ProtocolChoice
from protocol_registry import load
from hub.manager import EndpointState
from hub.node import ProcessIdentity
from hub.reader_auto import ReaderAuto


class FakeChild:
    def __init__(self, argv, kwargs):
        self.argv = argv
        self.code = None
        self.alive = True
        self.refuse_detach = False
        self.sock = None
        if '--profile-id' in argv:
            kwargs['stdout'].write('OWNER_MODE_ATTACH {"pid":321}\n')
            revision=argv[argv.index('--profile-id')+1]
            kwargs['stdout'].write(f'OWNER_READER_HANDSHAKE verified {revision}\n')
            kwargs['stdout'].flush()
        else:
            self.sock = socket.socket(socket.AF_UNIX)
            path = argv[3] if 'adapters.reader.c1231lr' in argv else argv[1]
            self.sock.bind(path); self.sock.listen(1)

    def poll(self):
        return self.code

    def terminate(self):
        if not self.refuse_detach:
            self.code = -15
            if self.sock is not None:
                self.sock.close()

    def wait(self, timeout):
        if self.refuse_detach:
            raise subprocess.TimeoutExpired(self.argv, timeout)
        return self.code


class ReaderAutoTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.clock = [100]
        self.spawned = []
        self.messages = []
        self.process = ProcessIdentity(321, 9, 'boot')
        self.choice = ProtocolChoice.from_arcade(EX, reader=load(Path(__file__).resolve().parents[1] / 'protocols/cobra.ex.reader.protocol').reader)
        self.selection = ArbitrationState(self.choice, 1, None, None, False)
        self.node = EndpointState(
            endpoint='/tmp/pcsx2-test-1.sock', address='/tmp/pcsx2-test-1.sock',
            info=(('nm00021', 'test', 'v'), 0), slot=1, generation=3,
            process=self.process, connection_epoch=2, match='observation-only',
            protocol_id='cobra.ex', engine='system2x6-observe-v1', observed_identity=self.choice.identity,
            protocol_relation='selected')
        def spawn(argv, **kwargs):
            child = FakeChild(argv, kwargs)
            self.spawned.append(child)
            return child
        self.manager = ReaderAuto('/bin/true', Path(self.tmp.name) / 'cards',
                                  clock=lambda: self.clock[0], popen=spawn,
                                  process_identity=lambda pid:self.process,
                                  notice=self.messages.append)
        self.addCleanup(self.manager.close)

    def advance(self, node=None, selection=None):
        if node is None:node = self.node
        self.manager.advance([node], self.selection if selection is None else selection)

    def test_builtin_model_runs_as_standard_library_python_module(self):
        self.manager.close()
        self.manager = ReaderAuto(None, Path(self.tmp.name) / 'cards',
                                  clock=lambda: self.clock[0],
                                  popen=lambda argv, **kwargs: self._builtin_spawn(argv, kwargs),
                                  process_identity=lambda pid: self.process,
                                  notice=self.messages.append)
        self.addCleanup(self.manager.close)
        self.advance()
        self.assertEqual(self.spawned[0].argv[:3],
                         [sys.executable, '-m', 'adapters.reader.c1231lr'])
        self.assertEqual(self.spawned[0].argv[4],
                         str(Path(self.tmp.name) / 'cards/games/cobra.ex/cards'))
        self.advance(); self.advance()
        self.assertTrue(self.manager.active[self.node.endpoint].authenticated)

    def test_manual_mode_has_no_jvs_bridge_or_insertion_hook(self):
        self.manager.close()
        self.manager = ReaderAuto(None, Path(self.tmp.name) / 'manual',
                                  insert_mode='manual', clock=lambda: self.clock[0],
                                  popen=lambda argv, **kwargs: self._builtin_spawn(argv, kwargs),
                                  process_identity=lambda pid: self.process,
                                  notice=self.messages.append)
        self.addCleanup(self.manager.close)
        self.advance(); self.advance(); self.advance()
        self.assertIn('--manual-insert', self.spawned[0].argv)
        self.assertFalse(any('jvs-start' in arg for child in self.spawned for arg in child.argv))
        self.assertTrue(self.manager.active[self.node.endpoint].authenticated)
        with self.assertRaises(ValueError):
            ReaderAuto(None, Path(self.tmp.name) / 'obsolete', insert_mode='start')

    def test_ui_mode_binds_model_and_bridge_to_one_private_session_mailbox(self):
        self.manager.close()
        self.manager = ReaderAuto(None, Path(self.tmp.name) / 'ui',
                                  insert_mode='ui', clock=lambda: self.clock[0],
                                  popen=lambda argv, **kwargs: self._builtin_spawn(argv, kwargs),
                                  process_identity=lambda pid: self.process,
                                  notice=self.messages.append)
        self.addCleanup(self.manager.close)
        self.advance(); self.advance(); self.advance()
        model, bridge = (child.argv for child in self.spawned)
        self.assertIn('--manual-insert', model)
        self.assertEqual(model[model.index('--ui-insert-dir')+1],
                         bridge[bridge.index('--ui-insert-dir')+1])
        self.assertTrue(self.manager.active[self.node.endpoint].authenticated)

    def _builtin_spawn(self, argv, kwargs):
        child = FakeChild(argv, kwargs)
        self.spawned.append(child)
        return child

    def test_fingerprint_selects_and_starts_once_and_verifies_real_handshake_marker(self):
        self.advance()
        self.assertEqual(len(self.spawned), 1)
        self.advance()
        self.assertEqual(len(self.spawned), 2)
        self.assertIn('--supervised', self.spawned[-1].argv)
        self.assertEqual(self.spawned[-1].argv[self.spawned[-1].argv.index('--profile-id')+1], 'cobra.ex')
        self.assertIn('--coalesce-identical-status', self.spawned[-1].argv)
        self.advance()
        self.assertTrue(self.manager.active[self.node.endpoint].authenticated)
        self.assertEqual(sum('CONNECTED' in m for m in self.messages), 1)
        self.advance(); self.assertEqual(len(self.spawned), 2)

    def test_no_opt_in_is_cli_only_and_no_jp_unknown_retained_sram(self):
        wrong = replace(self.node, protocol_id='cobra.jp',
                        observed_identity=ProtocolChoice.from_arcade(JP).identity)
        self.advance(wrong)
        self.assertEqual(self.spawned, [])
        self.advance(replace(self.node, match='fingerprint-pending'))
        self.assertEqual(self.spawned, [])
        self.advance(replace(self.node, info=(('nm00021','test','v'),2)))
        self.assertEqual(self.spawned, [])
        self.advance(replace(self.node, session=10))
        self.assertEqual(self.spawned, [])
        self.advance(replace(self.node, address='28011'))
        self.assertEqual(self.spawned, [])
        self.advance(self.node, ArbitrationState(None,2,None,None,False))
        self.assertEqual(self.spawned, [])

    def test_jp_protocol_activates_own_revision_and_isolates_cards(self):
        jp_proto=load(Path(__file__).resolve().parents[1] / 'protocols/cobra.jp.reader.protocol')
        jp_choice=ProtocolChoice.from_arcade(JP,reader=jp_proto.reader)
        self.advance()
        old=self.manager.active[self.node.endpoint]
        self.assertEqual(old.cards, Path(self.tmp.name) / 'cards/games/cobra.ex/slot-1/cards')
        self.advance(replace(self.node, info=(self.node.info[0],2)))
        self.clock[0]+=3.1
        jp_node=replace(self.node, generation=9,protocol_id='cobra.jp',
                        observed_identity=jp_choice.identity)
        jp_selection=ArbitrationState(jp_choice,2,None,None,False)
        self.advance(jp_node,jp_selection)
        current=self.manager.active[self.node.endpoint]
        self.assertNotEqual(current.cards,old.cards)
        self.assertEqual(current.cards, Path(self.tmp.name) / 'cards/games/cobra.jp/slot-1/cards')
        self.assertTrue(old.cards.is_dir())
        self.advance(jp_node,jp_selection)
        self.assertEqual(self.spawned[-1].argv[self.spawned[-1].argv.index('--profile-id')+1], 'cobra.jp')
        self.advance(jp_node,jp_selection)
        self.assertTrue(current.authenticated)

    def test_old_revision_handshake_never_authenticates_new_jp_session(self):
        jp_proto=load(Path(__file__).resolve().parents[1] / 'protocols/cobra.jp.reader.protocol')
        jp_choice=ProtocolChoice.from_arcade(JP,reader=jp_proto.reader)
        jp_node=replace(self.node,protocol_id='cobra.jp',observed_identity=jp_choice.identity)
        sel=ArbitrationState(jp_choice,2,None,None,False)
        self.advance(jp_node,sel);self.advance(jp_node,sel)
        active=self.manager.active[self.node.endpoint]
        # The same marker for EX is not proof that JP initialized.
        with active.log_path.open('w') as log:
            log.write('OWNER_READER_HANDSHAKE verified cobra.ex\n')
        active.log_offset=0
        self.advance(jp_node,sel)
        self.assertFalse(active.authenticated)

    def test_shutdown_detaches_and_new_generation_after_cooldown(self):
        self.advance();self.advance();self.advance()
        old = self.manager.active[self.node.endpoint]
        off = replace(self.node, info=(self.node.info[0], 2), generation=4)
        self.advance(off)
        self.assertFalse(self.manager.active)
        self.assertNotIn(self.node.endpoint,self.manager.quarantined)
        self.assertTrue(all(p.poll() is not None for p in self.spawned))
        self.assertTrue(old.cards.exists())  # persistent storage survives
        self.advance(replace(self.node, generation=5));self.assertEqual(len(self.spawned),2)
        self.clock[0] += 3.01
        self.advance(replace(self.node, generation=5));self.assertEqual(len(self.spawned),3)
        self.assertEqual(self.manager.active[self.node.endpoint].cards,old.cards)

    def test_process_and_transport_generation_changes_stop_old_session(self):
        self.advance();self.advance()
        self.advance(replace(self.node, connection_epoch=10, generation=4))
        self.assertFalse(self.manager.active)
        self.assertEqual(len(self.spawned),2)
        self.clock[0]+=4
        self.advance(replace(self.node, process=ProcessIdentity(321,44,'boot'),generation=5))
        self.assertEqual(len(self.spawned),2)  # process starttime changed without verification

    def test_child_exit_requires_fresh_generation_not_perpetual_respawn(self):
        self.advance();self.advance()
        self.spawned[-1].code=2
        self.advance();self.clock[0]+=100
        self.advance()
        self.assertFalse(self.manager.active)
        self.assertEqual(len(self.spawned),2)

    def test_noncooperative_bridge_quarantines_writer(self):
        self.advance();self.advance()
        bridge=self.spawned[-1]
        bridge.refuse_detach=True
        self.advance(replace(self.node, info=(self.node.info[0],2)))
        self.assertIn(self.node.endpoint,self.manager.quarantined)
        self.assertEqual(self.spawned[0].poll(),None)  # model kept while writer alive
        bridge.refuse_detach=False
        self.advance(replace(self.node, info=(self.node.info[0],2)))
        self.assertFalse(self.manager.active)
        self.assertFalse(self.manager.quarantined)

    def test_reader_permission_revocation_detaches_without_restart(self):
        self.advance();self.advance();self.advance()
        self.assertEqual(len(self.manager.active),1)
        revoked=ArbitrationState(ProtocolChoice.from_arcade(EX), 2, None,None,False)
        self.advance(selection=revoked)
        self.assertFalse(self.manager.active)
        self.assertTrue(all(child.poll() is not None for child in self.spawned))
        self.clock[0]+=10
        self.advance(selection=revoked)
        self.assertEqual(len(self.spawned),2)

    def test_pause_does_not_detach_running_bridge(self):
        self.advance();self.advance()
        self.advance(replace(self.node, info=(self.node.info[0],1)))
        self.assertEqual(len(self.manager.active),1)
        self.assertEqual(len(self.spawned),2)

    def test_two_slots_are_isolated(self):
        other = replace(self.node, endpoint='/tmp/pcsx2-test-2.sock',
                        address='/tmp/pcsx2-test-2.sock',slot=2,
                        process=ProcessIdentity(322,9,'boot'))
        def verify(pid):
            return self.process if pid==321 else other.process
        self.manager.process_identity=verify
        self.manager.advance([self.node,other],self.selection)
        self.assertEqual(len(self.manager.active),2)
        one,two=self.manager.active.values()
        self.assertNotEqual(one.socket,two.socket)
        self.assertNotEqual(one.cards,two.cards)



    def test_two_cabinet_preselected_players_have_distinct_model_arguments(self):
        self.manager.close()
        base = Path(self.tmp.name) / 'selected'
        for slot, name in ((1,'card.bin.3'), (2,'card.bin.8')):
            folder=base / 'games/cobra.ex/cards'
            folder.mkdir(parents=True,exist_ok=True)
            (folder/name).write_bytes(bytes((slot,))*69)
        self.manager=ReaderAuto(None,base, selected_cards={
            1:'card.bin.3',2:'card.bin.8'},
            clock=lambda:self.clock[0],popen=lambda argv,**kw:self._builtin_spawn(argv,kw),
            process_identity=lambda pid:ProcessIdentity(pid,9,'boot'),
            notice=self.messages.append)
        self.addCleanup(self.manager.close)
        other=replace(self.node,endpoint='/tmp/pcsx2-test-2.sock',
                      address='/tmp/pcsx2-test-2.sock',slot=2,
                      process=ProcessIdentity(322,9,'boot'))
        self.manager.advance([self.node,other],self.selection)
        self.assertEqual(len(self.spawned),2)
        choices=[]
        for child in self.spawned:
            args=child.argv
            choices.append(args[args.index('--selected-card')+1])
        self.assertEqual(choices,['card.bin.3','card.bin.8'])
        self.assertEqual(*[session.cards for session in self.manager.active.values()])
        self.assertEqual([child.argv[child.argv.index('--slot-state-dir')+1]
                          for child in self.spawned],
                         [str(base/'games/cobra.ex/slots/slot-1'),
                          str(base/'games/cobra.ex/slots/slot-2')])

    def test_builtin_slots_share_one_card_library_but_not_selection_markers(self):
        self.manager.close()
        base=Path(self.tmp.name)/'shared'
        self.manager=ReaderAuto(None,base,
                                clock=lambda:self.clock[0],
                                popen=lambda argv,**kw:self._builtin_spawn(argv,kw),
                                process_identity=lambda pid:ProcessIdentity(pid,9,'boot'),
                                notice=self.messages.append)
        self.addCleanup(self.manager.close)
        other=replace(self.node,endpoint='/tmp/pcsx2-test-2.sock',
                      address='/tmp/pcsx2-test-2.sock',slot=2,
                      process=ProcessIdentity(322,9,'boot'))
        self.manager.advance([self.node,other],self.selection)
        self.assertEqual(len(self.spawned),2)
        one,two=self.manager.active.values()
        self.assertEqual(one.cards,two.cards)
        self.assertEqual(one.cards,base/'games/cobra.ex/cards')
        self.assertEqual([p.argv[p.argv.index('--slot-state-dir')+1]
                          for p in self.spawned],
                         [str(base/'games/cobra.ex/slots/slot-1'),
                          str(base/'games/cobra.ex/slots/slot-2')])

    def test_missing_preselected_card_fails_closed_before_child(self):
        self.manager.close()
        self.manager=ReaderAuto(None,Path(self.tmp.name)/'bad-choice',
                                selected_cards={1:'card.bin.7'},
                                clock=lambda:self.clock[0],
                                popen=lambda argv,**kw:self._builtin_spawn(argv,kw),
                                process_identity=lambda pid:self.process,
                                notice=self.messages.append)
        self.addCleanup(self.manager.close)
        self.advance()
        self.assertEqual(self.spawned,[])
        self.assertFalse(self.manager.active)
        self.assertTrue(any('selected card unavailable' in m for m in self.messages))

if __name__ == '__main__':
    unittest.main()
