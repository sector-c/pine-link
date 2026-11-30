"""Synthetic offline regression for read-only Cobra IOP RPC module discovery."""
import struct
import unittest
from tools.cobra_iop_rpc_probe import IOP_SIZE, _REQUIRED, locate_rw


class LocatorTests(unittest.TestCase):
    def setUp(self):
        self.ram = bytearray(IOP_SIZE)
        self.elf = 0x2000
        self.text = 0x100
        self.loaded = 0x15000
        self.offsets = {name: 0x30 + i * 0x50 for i, name in enumerate(_REQUIRED)}
        # Minimal synthetic MIPS R3000 ELF32 IRX with .text, symtab, strtab.
        self.ram[self.elf:self.elf + 6] = b'\x7fELF\x01\x01'
        struct.pack_into('<HH',self.ram,self.elf+16,0xFF80,8)
        struct.pack_into('<I',self.ram,self.elf+32,0x900)
        struct.pack_into('<HH',self.ram,self.elf+46,40,4)
        text_offset=0x100
        for idx, off,typ,flags,size,link,entsize in (
            (1,text_offset,1,0x4,0x700,0,0),
            (2,0x800,2,0,16*len(_REQUIRED),3,16),
            (3,0x700,3,0,0x100,0,0)):
            struct.pack_into('<IIIIIIIIII',self.ram,self.elf+0x900+40*idx,
                             0,typ,flags,0,off,size,link,0,4,entsize)
        strings=b'rw.c\x00'
        for i,name in enumerate(_REQUIRED):
            at=self.offsets[name]
            prologue=bytes((0x35+i,0,0,0))*6
            self.ram[self.elf+text_offset+at:self.elf+text_offset+at+24]=prologue
            self.ram[self.loaded+at:self.loaded+at+24]=prologue
            name_offset=len(strings);strings+=name.encode()+b'\0'
            struct.pack_into('<IIIBBH',self.ram,self.elf+0x800+i*16,name_offset,at,24,0x12,0,1)
        self.ram[self.elf+0x700:self.elf+0x700+len(strings)]=strings

    def test_match_unique_loaded_module(self):
        out=locate_rw(bytes(self.ram))
        self.assertEqual(out['result'],'read-only-resident-rw-module-located')
        self.assertEqual(out['loaded_text_iop_offset'],'0x015000')
        self.assertEqual(out['pine_functions']['rx_rw'],hex(0xbc000000+self.loaded+self.offsets['rx_rw']))
        self.assertFalse(out['installation_allowed'])

    def test_reject_unloaded(self):
        self.ram[self.loaded:self.loaded+0x700]=b'\0'*0x700
        with self.assertRaisesRegex(RuntimeError,'exactly one'):
            locate_rw(bytes(self.ram))

    def test_reject_corrupt_runtime_prologue(self):
        self.ram[self.loaded+self.offsets['rx_rw']]^=1
        with self.assertRaisesRegex(RuntimeError,'exactly one'):
            locate_rw(bytes(self.ram))

    def test_reject_incomplete_snapshot(self):
        with self.assertRaises(ValueError):locate_rw(bytes(self.ram[:100]))


if __name__=='__main__':unittest.main()
