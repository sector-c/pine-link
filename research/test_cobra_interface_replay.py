"""Original-ELF checks are opt-in; no emulator or network involved."""
import os
from pathlib import Path
import unittest
from research.cobra_interface_replay import InterfaceFixture, experiment, pack


class FixtureTests(unittest.TestCase):
    def test_enumeration_full_capacity(self):
        f=InterfaceFixture(0,(2,)*256)
        self.assertEqual(f.reply(8,pack(256),64,1088),pack(256,*range(1,257)).ljust(1088,b'\0'))

    def test_reject_invalid_envelope_and_unknown_operation(self):
        f=InterfaceFixture(0)
        for args in ((8,pack(257),64,1088),(8,pack(256),64,1024),(9,pack(2,8,4),64,64),(9,pack(1,7,4),64,64),(0x7f,b'',0,64)):
            with self.assertRaises(ValueError):f.reply(*args)

    def test_fallback_remains_negative(self):
        f=InterfaceFixture(0)
        self.assertEqual(f.reply(0x21,b'',0,64)[:4],pack(-544))


class OriginalTests(unittest.TestCase):
    def paths(self):
        for rev in ('EX','JP'):
            yield rev,Path(os.environ['COBRA_'+rev+'_ELF'])

    @unittest.skipUnless(all(os.getenv('COBRA_'+r+'_ELF') for r in ('EX','JP')),'both original ELFs required')
    def test_success_both_roles_and_revisions(self):
        for rev,path in self.paths():
            for role in (0,1):
                for flags in ((2,), (0,2), (0,)*255+(2,)):
                    with self.subTest(rev=rev,role=role,n=len(flags)):
                        row=experiment(path,rev,role,flags)
                        self.assertEqual(row['result'],1)
                        self.assertEqual(row['ports'],[8020,8020])
                        self.assertEqual(row['flags'],1|8*role)
                        self.assertEqual(bytes.fromhex(row['local'])[4],20+10*role)
                        self.assertEqual(bytes.fromhex(row['peer'])[4],30-10*role)
                        self.assertEqual(row['ops'],[0x20,8]+[9]*len(flags)+[0x32,8]+[9]*(len(flags)+1))
                        self.assertFalse(row['installation_allowed'])

    @unittest.skipUnless(all(os.getenv('COBRA_'+r+'_ELF') for r in ('EX','JP')),'both original ELFs required')
    def test_no_eligible_interface(self):
        for rev,path in self.paths():
            for role in (0,1):
                for flags in ((),(0,),(0,)*256):
                    row=experiment(path,rev,role,flags)
                    self.assertEqual(row['result'],0)
                    self.assertEqual(row['ports'],[0,0])
                    self.assertEqual(row['ops'][-1],0x21)
                    self.assertEqual(row['local'],'00'*16)
                    self.assertEqual(row['peer'],'00'*16)

    @unittest.skipUnless(all(os.getenv('COBRA_'+r+'_ELF') for r in ('EX','JP')),'both original ELFs required')
    def test_each_success_path_rpc_can_fail(self):
        for rev,path in self.paths():
            for role in (0,1):
                for fail in range(1,8):
                    row=experiment(path,rev,role,fail=fail)
                    self.assertEqual(row['result'],0)
                    self.assertEqual(row['ports'],[0,0])
                    self.assertEqual(row['flags'],1)
                    self.assertEqual(row['local'],'00'*16)
                    self.assertEqual(row['peer'],'00'*16)
