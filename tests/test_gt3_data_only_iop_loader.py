"""GT3 original loader pointer route: offline tests, no guest writes."""
import hashlib
import os
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from research.gt3.data_only_iop_loader import (
    BASE, DATA_EDITS, LITERALS, PNACH, MODULES,
    DataRouteRejected, IsoEntry, iso_root_members, read_member,
    verify_script, verify_original_pdi1394, stage_original_modules,
)


def fake_image():
    image=bytearray(2437603)
    for address,original,new in DATA_EDITS:
        struct.pack_into('<I',image,address-BASE,original)
    for address,body in LITERALS:
        image[address-BASE:address-BASE+len(body)]=body
    return bytes(image)


def iso_record(name,sector,length):
    raw=(name+';1').encode('ascii')
    width=33+len(raw)
    if width%2: width+=1
    result=bytearray(width)
    result[0]=width
    struct.pack_into('<I',result,2,sector)
    struct.pack_into('>I',result,6,sector)
    struct.pack_into('<I',result,10,length)
    struct.pack_into('>I',result,14,length)
    result[32]=len(raw)
    result[33:33+len(raw)]=raw
    return result


def fake_iso(path,missing=None,duplicate=None):
    names=(*MODULES,'CORE.GT3','PBPX_955.03')
    raw=bytearray(100*2048)
    raw[16*2048:16*2048+7]=b'\x01CD001\x01'
    root=bytearray(34)
    root[0]=34
    struct.pack_into('<I',root,2,30)
    struct.pack_into('<I',root,10,2048)
    root[25]=2
    raw[16*2048+156:16*2048+190]=root
    offset=30*2048
    at=0
    found={}
    for i,name in enumerate(names):
        if name==missing: continue
        row=iso_record(name,40+i,64)
        raw[offset+at:offset+at+len(row)]=row
        at+=len(row)
        found[name]=IsoEntry(name,(40+i)*2048,64)
        raw[(40+i)*2048:(40+i)*2048+64]=bytes([i+1])*64
        if name==duplicate:
            raw[offset+at:offset+at+len(row)]=row
            at+=len(row)
    path.write_bytes(raw)
    return found


class OriginalIopDataRouteTests(unittest.TestCase):
    def test_exact_three_data_pointers_not_code_hooks(self):
        self.assertEqual(DATA_EDITS,(
            (0x00308b2c,0x00308e08,0x00308dc8),
            (0x00308e10,0x00308db8,0x00352f80),
            (0x00308e28,0x00350b40,0x00308dc0)))
        self.assertEqual(len([line for line in PNACH.splitlines()
                              if line.startswith('patch=')]),3)
        self.assertEqual(verify_script(fake_image()),DATA_EDITS)
        self.assertNotIn('0026EA00',PNACH)

    def test_rejects_modified_script_word(self):
        before=fake_image()
        for address,retail,replacement in DATA_EDITS:
            broken=bytearray(before)
            struct.pack_into('<I',broken,address-BASE,replacement)
            with self.subTest(address=hex(address)),self.assertRaises(DataRouteRejected):
                verify_script(bytes(broken))

    def test_rejects_invalid_host_string_or_empty_suffix(self):
        before=fake_image()
        for address,value in LITERALS:
            broken=bytearray(before)
            broken[address-BASE]^=1
            with self.subTest(address=hex(address)),self.assertRaises(DataRouteRejected):
                verify_script(bytes(broken))
        with self.assertRaises(DataRouteRejected):
            verify_script(before[:-1])

    def test_isofile_root_lists_exact_members(self):
        with tempfile.TemporaryDirectory() as td:
            iso=Path(td)/'game.iso'
            found=fake_iso(iso)
            self.assertEqual(iso_root_members(iso),found)
            for name in MODULES:
                self.assertEqual(len(read_member(iso,found[name])),64)

    def test_missing_or_duplicate_members_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            iso=Path(td)/'game.iso'
            fake_iso(iso,missing='PDI1394.IRX')
            with self.assertRaises(DataRouteRejected): iso_root_members(iso)
            fake_iso(iso,duplicate='LIBPDI.IRX')
            with self.assertRaises(DataRouteRejected): iso_root_members(iso)
            fake_iso(iso)
            raw=bytearray(iso.read_bytes())
            raw[16*2048]=0
            iso.write_bytes(raw)
            with self.assertRaises(DataRouteRejected): iso_root_members(iso)

    def test_original_irx_rejects_unreviewed_bytes(self):
        with self.assertRaises(DataRouteRejected):
            verify_original_pdi1394(b'\x7fELF'+bytes(13941))

    def test_staging_needs_literal_disposable_consent(self):
        with tempfile.TemporaryDirectory() as td:
            iso=Path(td)/'game.iso'
            fake_iso(iso)
            out=Path(td)/'staged'
            for consent in (None,False,1,'yes'):
                with self.subTest(consent=consent),self.assertRaises(DataRouteRejected):
                    stage_original_modules(iso,out,confirm_disposable=consent)
            self.assertFalse(out.exists())

    def test_stage_original_modules_without_touching_iso_or_profile(self):
        with tempfile.TemporaryDirectory() as td:
            iso=Path(td)/'game.iso'
            mapping=fake_iso(iso)
            initial=hashlib.sha256(iso.read_bytes()).hexdigest()
            dest=Path(td)/'stage'
            with patch('research.gt3.data_only_iop_loader.verify_iso',return_value=mapping):
                result=stage_original_modules(iso,dest,confirm_disposable=True)
            self.assertEqual(result['code_hook_changes'],0)
            self.assertNotEqual(os.stat(iso).st_ino,os.stat(dest/'media/GT3.iso').st_ino)
            self.assertIn(result['iso_copy_mode'],('copy','reflink'))
            self.assertEqual(hashlib.sha256(iso.read_bytes()).hexdigest(),initial)
            clone=dest/'media/GT3.iso'
            clone.chmod(0o600)
            with clone.open('r+b') as stream:
                stream.seek(1024)
                stream.write(b'private')
            self.assertEqual(hashlib.sha256(iso.read_bytes()).hexdigest(),initial)
            self.assertEqual((dest/'patches/PBPX-95503_8AA991B0.pnach').read_text(),PNACH)
            for name in MODULES:
                self.assertEqual((dest/'media'/name).read_bytes(),read_member(iso,mapping[name]))
            with self.assertRaises(DataRouteRejected):
                stage_original_modules(iso,dest,confirm_disposable=True)

    def test_failed_private_copy_cleans_up_without_game_modification(self):
        with tempfile.TemporaryDirectory() as td:
            iso=Path(td)/'game.iso'
            mapping=fake_iso(iso)
            dest=Path(td)/'stage'
            with (patch('research.gt3.data_only_iop_loader.verify_iso',return_value=mapping),
                  patch('research.gt3.data_only_iop_loader.private_iso_copy',side_effect=OSError('no space')),
                  self.assertRaises(OSError)):
                stage_original_modules(iso,dest,confirm_disposable=True)
            self.assertFalse(dest.exists())
            self.assertTrue(iso.is_file())


if __name__=='__main__':
    unittest.main()
