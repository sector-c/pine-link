"""Cobra EX/JP reader authorization and revision-specific fail-closed checks."""

import json
from pathlib import Path
import tempfile
import unittest

from arcade_profiles import EX, JP
from hub.arbitration import ProtocolChoice
from protocol_registry import load, scan
from reader_permissions import authorized_reader
from research.loco.stock_uart_bridge_owner import EE_QUEUE_LAYOUTS, OwnerBridge
from research.loco.stock_uart_write_source import (REVISION_LAYOUT, WRITE_HEADER,
    WRITE_BODY_SIZE, make_frame_from_guest, recover_frame)

ROOT=Path(__file__).resolve().parents[1]


class SpyGuest:
    def __init__(self, profile, body):
        self.profile=profile
        code,source=REVISION_LAYOUT[profile]
        self.words_at=dict(code)
        self.source=source
        self.body=body
        self.addresses=[]
    def words(self,addrs):
        self.addresses.extend(addrs)
        return [self.words_at.get(a, 0) for a in addrs]
    def block(self,address,n):
        if address!=self.source or n!=72:
            raise AssertionError('unexpected guest memory read')
        return self.body+b'\0'*(n-len(self.body))


class ReaderJPQualificationTests(unittest.TestCase):
    def test_both_protocols_have_exact_explicit_writer_permission(self):
        registry=scan(ROOT/'protocols')
        self.assertFalse(registry.issues, registry.issues)
        for profile in (EX,JP):
            key=('arcade',profile.serial,profile.id,profile.elf_sha256)
            proto=registry.entries[key]
            self.assertEqual(proto.id,profile.id)
            choice=ProtocolChoice.from_arcade(profile,reader=proto.reader)
            spec=authorized_reader(choice)
            self.assertIsNotNone(spec)
            self.assertIn(key,spec.identities)
        self.assertEqual(set(EE_QUEUE_LAYOUTS),{'cobra.ex','cobra.jp'})
        self.assertEqual(EE_QUEUE_LAYOUTS['cobra.jp'][0],(0x59B49C,0x59B4A0,0x59B4A4))
        self.assertEqual(EE_QUEUE_LAYOUTS['cobra.jp'][1],0x00CEDC80)

    def test_forged_revision_cannot_register_reader(self):
        jp=json.loads((ROOT/'protocols/cobra.jp.reader.protocol').read_text())
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)/'forged.protocol'
            jp['revision']['elf_sha256']=EX.elf_sha256
            target.write_text(json.dumps(jp))
            with self.assertRaisesRegex(ValueError,'trusted executable fingerprint'):
                load(target)

    def test_copying_reader_flag_to_unrelated_game_does_not_authorize(self):
        registry=scan(ROOT/'protocols')
        reader=registry.entries[('arcade',JP.serial,JP.id,JP.elf_sha256)].reader
        forged=ProtocolChoice(('arcade','nm00021','cobra.unverified',JP.elf_sha256),
                               'cobra.unverified','system2x6-observe-v1',2,
                               'unverified',reader)
        self.assertIsNone(authorized_reader(forged))

    def test_jp_frame_recovery_is_not_ex_alias(self):
        body=bytearray((i*17)&255 for i in range(WRITE_BODY_SIZE))
        # The observed 0x53 envelope has trailing checksum 0x85. Choose the
        # first payload byte to produce that checksum, without inventing data.
        provisional=make_frame_from_guest(WRITE_HEADER,body)
        body[0]^=provisional[-1]^0x85
        good=make_frame_from_guest(WRITE_HEADER,body)
        self.assertEqual(good[-2:],b'\x03\x85')
        torn=bytearray(good)
        torn[16]^=0x44
        peer=SpyGuest('cobra.jp',bytes(body))
        frame,offsets=recover_frame(peer,bytes(torn),profile_id='cobra.jp')
        self.assertEqual(frame,good)
        self.assertEqual(offsets,[16])
        self.assertIsNone(recover_frame(peer,bytes(torn),profile_id='cobra.ex'))
        self.assertIsNone(recover_frame(peer,bytes(torn),profile_id='unknown'))
        peer.words_at[next(iter(REVISION_LAYOUT['cobra.jp'][0]))]^=1
        self.assertIsNone(recover_frame(peer,bytes(torn),profile_id='cobra.jp'))

    def test_bridge_revision_never_guesses_unknown_ee_layout(self):
        with self.assertRaisesRegex(RuntimeError,'unsupported reader writer revision'):
            OwnerBridge(None,None,0,profile_id='arbitrary')


if __name__=='__main__':
    unittest.main()
