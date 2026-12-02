#!/usr/bin/env python3
"""Create a non-executable consolidated Sanwa bitmap font pack.

Input original dumps are never changed. This is an atlas of *currently mapped*
bitmap records, not proof that all font locations, fonts or selection rules are
understood. Cobra's dynamic 0x7A glyphs are deliberately NOT baked in.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import struct
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

BR_SHA='ac0d07772ea4e22abda376f5eb8ba80d12ecfbfb29421001866ee4e0aabc0d6d'
FLASH_SHA='98517b360b4dc75e25dcfe755a587ae128c8ac1d50410f22b2718154c2ea33a3'
BR_START, BR_END=0xF2D6, 0x14106
FLASH_CELL=128
FLASH_PAYLOAD=96
BR_CELL=72
BANKS={
    'narrow': ((0x0290, '0123456789'), (0x0301,'ABCDEFGHIJKLMNOPQRSTUVWXYZ'), (0x0381,'abcdefghijklmnopqrstuvwxyz')),
    'wide': ((0x0590, '0123456789'), (0x0981,'ABCDEFGHIJKLMNOPQRSTUVWXYZ'), (0x0D81,'abcdefghijklmnopqrstuvwxyz')),
}

def checksum(data):
    return hashlib.sha256(data).hexdigest()

def jis_slot(ch):
    if len(ch)!=1:return None
    try: raw=ch.encode('euc_jp')
    except UnicodeError:return None
    if len(raw)!=2 or not all(0xA1 <= v <= 0xFE for v in raw):return None
    row,col=(v-0x80 for v in raw)
    if 0x21<=row<=0x28:
        return (row-0x18)*128+((col>>5)-1)*1024+(col&31)
    if 0x30<=row<=0x6F:
        return (row-0x30)*128+col
    if 0x70<=row<=0x74:
        return (row-0x48)*128+((col>>5)-1)*1024+(col&31)
    return None

def run(br_path, flash_path, out):
    br=br_path.read_bytes()
    flash=flash_path.read_bytes()
    if len(br)!=131072 or checksum(br)!=BR_SHA:raise ValueError('BR ROM does not match the researched original')
    if len(flash)!=1048576 or checksum(flash)!=FLASH_SHA:raise ValueError('Supplementary flash does not match the researched original')
    glyphs={}
    mapped={}
    for a in range(0xa1,0xff):
        for b in range(0xa1,0xff):
            try: ch=bytes((a,b)).decode('euc_jp')
            except UnicodeDecodeError:continue
            slot=jis_slot(ch)
            if slot is not None:
                if slot in mapped and mapped[slot]!=ch:
                    raise AssertionError('JIS slot collision')
                mapped[slot]=ch
    glyphs['flash_jis_candidate']={str(ord(ch)):slot for slot,ch in mapped.items()}
    for bank in ('narrow','wide'):
        glyphs[f'flash_{bank}_latin']={str(ord(ch)):base+i for base,letters in BANKS[bank] for i,ch in enumerate(letters)}
    slots=set(mapped)
    for d in ('flash_narrow_latin','flash_wide_latin'):slots.update(glyphs[d].values())
    slots=sorted(slots)
    if any(slot<0 or (slot+1)*FLASH_CELL>len(flash) for slot in slots):raise AssertionError('Bad mapped record range')
    flash_records=b''.join(flash[s*FLASH_CELL:s*FLASH_CELL+FLASH_PAYLOAD] for s in slots)
    flash_slots=b''.join(struct.pack('<H',s) for s in slots)
    raw=br[BR_START:BR_END]
    br_records=bytearray(raw)
    br_records[::2],br_records[1::2]=raw[1::2],raw[::2]
    br_records=bytes(br_records)
    assert len(br_records)==278*BR_CELL
    # Offsets below are offsets in *original* BR firmware, retained as logical glyph selectors.
    glyphs['resident_ascii_standard']={str(cp):0x10E66+(cp-0x20)*72 for cp in range(0x20,0x7f)}
    kana={}
    for byte in range(0xa1,0xe0):
        try: ch=bytes([byte]).decode('shift_jis')
        except UnicodeDecodeError:continue
        kana[ch]=byte
    glyphs['resident_halfwidth_kana_standard']={str(ord(ch)):0xF31E+(byte-0xA1)*72 for ch,byte in kana.items()}
    glyphs['resident_halfwidth_kana_heavy']={str(ord(ch)):0x129AE+(byte-0xA1)*72 for ch,byte in kana.items()}
    glyphs['resident_double_height_digits_candidate']={str(ord(c)):0x13B66+int(c)*144 for c in '0123456789'}
    for layer in ('resident_ascii_standard','resident_halfwidth_kana_standard','resident_halfwidth_kana_heavy','resident_double_height_digits_candidate'):
        for key,off in glyphs[layer].items():
            size=144 if layer=='resident_double_height_digits_candidate' else 72
            if off<BR_START or off+size>BR_END or (off-BR_START)%72:
                raise AssertionError((layer,key,off))
    # Validate packed data and record selectors independently before creating archive.
    for index,slot in enumerate(slots):
        actual=flash_records[index*96:(index+1)*96]
        assert actual==flash[slot*128:slot*128+96]
    rebuilt=bytearray(len(br_records))
    rebuilt[::2],rebuilt[1::2]=br_records[1::2],br_records[::2]
    assert rebuilt==raw
    content={
      'magic':'PiNE.SANWA.FONT.PACK', 'schema_version':1, 'status':'runtime font-only atlas; some mappings and hardware selection remain experimental',
      'purpose':'Only presently mapped supplementary bitmap cells and resident glyph records, without full executable ROMs',
      'sources':[{'source':'supplementary_flash','sha256':FLASH_SHA,'bytes':len(flash)},
                 {'source':'resident_br','sha256':BR_SHA,'bytes':len(br)}],
      'flash':{'records_file':'flash24x32_rows.bin','slots_file':'flash_slot_ids_u16le.bin','record_bytes':96,
               'original_cell_stride':128,'record_rows':24,'bytes_per_row':4,'slots_count':len(slots),
               'format':'Raw 32-bit LSB-first physical rows; reverse row bits to decode. Wide uses first 24 bits; narrow uses 32 bits then crop x=4..15',
               'record_sha256':checksum(flash_records)},
      'resident':{'records_file':'resident24x24_rows.bin','record_bytes':72,'start_original_offset':BR_START,
                  'records_count':278,'format':'BR source bytes word-swapped to logical order, 3 bytes per row, bit 7 is left pixel; region also contains paired records for candidate 24x48 digits',
                  'record_sha256':checksum(br_records)},
      'glyph_mappings':glyphs,
      'known_limitations':[
         'Cobra custom item/progression glyphs arrive dynamically in 0x7A print jobs and are NOT part of these two Sanwa ROMs',
         'JIS character-to-slot mapping is sampled visually, not fully traced on real hardware',
         'Resident heavy font bank selection and 24x48 digit invocation are not fully verified',
         'Unmapped font banks and still-unidentified printer data were intentionally not copied; keep both original dumps archived',
         'Not a replacement for executable firmware or original printer hardware; only the Python PiNE.PRINT bitmap loader supports this format',
         'Source bitmap intellectual-property rights remain separate from extraction/transformation'
      ]
    }
    out.parent.mkdir(parents=True,exist_ok=True)
    if out.exists():raise FileExistsError(out)
    with ZipFile(out,'x',compression=ZIP_DEFLATED,compresslevel=9) as z:
        z.writestr('manifest.json',json.dumps(content,ensure_ascii=False,indent=2,sort_keys=True))
        z.writestr('flash24x32_rows.bin',flash_records)
        z.writestr('flash_slot_ids_u16le.bin',flash_slots)
        z.writestr('resident24x24_rows.bin',br_records)
    # Verify round-trip content and all indexed bytes from the generated archive.
    with ZipFile(out) as z:
        saved=json.loads(z.read('manifest.json'))
        assert saved['magic']=='PiNE.SANWA.FONT.PACK'
        assert z.read('flash24x32_rows.bin')==flash_records
        assert z.read('flash_slot_ids_u16le.bin')==flash_slots
        assert z.read('resident24x24_rows.bin')==br_records
        assert set(z.namelist())=={'manifest.json','flash24x32_rows.bin','flash_slot_ids_u16le.bin','resident24x24_rows.bin'}
    print(json.dumps({'file':str(out),'bytes':out.stat().st_size,'sha256':checksum(out.read_bytes()),
                     'flash_records':len(slots),'candidate_jis':len(mapped),
                     'flash_narrow_latin':len(glyphs['flash_narrow_latin']),
                     'flash_wide_latin':len(glyphs['flash_wide_latin']),
                     'resident_records':278,'resident_ascii':len(glyphs['resident_ascii_standard']),
                     'resident_kana_standard':len(glyphs['resident_halfwidth_kana_standard']),
                     'resident_kana_heavy':len(glyphs['resident_halfwidth_kana_heavy']),
                     'resident_double_digits_candidate':len(glyphs['resident_double_height_digits_candidate'])},indent=2))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('br',type=Path)
    parser.add_argument('flash',type=Path)
    parser.add_argument('--out',type=Path,default=Path('adapters/reader/fonts/crp-1231br-fonts.bin'))
    args=parser.parse_args()
    run(args.br,args.flash,args.out)
