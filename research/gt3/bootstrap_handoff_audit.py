"""Read-only, digest-locked audit of GT3 USA v1.10's PBPX_955.03 boot handoff.

This validates the original bootloader's image-loader-to-ExecPS2 call path;
there is no code injection, ownership proof, or live emulator interaction.
"""
import hashlib
import json
from pathlib import Path
import struct
import argparse

SHA256 = '00a9bec4b54ff2557c3f362de935d4416456f6a979bcd15db94ca500720c7d3b'
BASE = 0x01000000
LOAD_OFFSET = 0x1000
LOAD_SIZE = 0x41e6b
HANDOFF_CALL = 0x01000650
HANDOFF_ORIGINAL_WORD = 0x0c405bdc
ANCHORS = {
    0x010005a4: 0x0c401272, # ImageLoader::load 0x010049C8
    0x010005a8: 0x27a40080, # delay slot: this = sp+0x80
    0x01000608: 0x16200008, # bnez s1, success: 0x0100062c
    0x0100062c: 0x3c030104, # branch destination after nonzero entry
    0x01000640: 0x0c402fe6, # wait_vsync before exec
    0x01000648: 0x0220202d, # move a0,s1, verified loaded entry pointer
    0x0100064c: 0x0200302d, # move a2,s0, argv
    0x01000650: 0x0c405bdc, # JAL original exec_ps2_with_sbus_cleanup
    0x01000654: 0x24050002, # a1 = 2, original delay slot
    0x010049c8: 0x27bdffa0, # original ImageLoader::load
    0x01016f70: 0x27bdffb0, # original ExecPS2 wrapper
}


def image_bytes(path):
    raw=Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SHA256:
        raise ValueError('unsupported original PBPX_955.03 digest')
    if len(raw)<LOAD_OFFSET+LOAD_SIZE or raw[:4]!=b'\x7fELF':
        raise ValueError('not expected boot ELF')
    (etype,machine,version,entry,phoff,shoff,flags,ehsize,phsize,phnum)=struct.unpack_from('<HHIIIIIHHH',raw,16)
    if (etype,machine,entry,phoff,phsize,phnum)!=(2,8,0x01000008,52,32,1):
        raise ValueError('unexpected boot ELF header')
    ptype,offset,vaddr,paddr,filesz,memsz,flags,align=struct.unpack_from('<IIIIIIII',raw,phoff)
    if (ptype,offset,vaddr,paddr,filesz,memsz)!=(1,LOAD_OFFSET,BASE,BASE,LOAD_SIZE,0x4de94):
        raise ValueError('unexpected bootstrap segment contract')
    return raw[LOAD_OFFSET:LOAD_OFFSET+LOAD_SIZE]


def word(img, addr):
    if addr%4 or not BASE<=addr<=BASE+len(img)-4:
        raise ValueError('invalid boot address')
    return struct.unpack_from('<I',img,addr-BASE)[0]


def find_jal(img,target):
    needle=0x0c000000|(target>>2)
    return [BASE+i for i in range(0,len(img)-3,4) if struct.unpack_from('<I',img,i)[0]==needle]


def audit(img):
    if len(img)!=LOAD_SIZE:
        raise ValueError('invalid boot payload length')
    for addr, expected in ANCHORS.items():
        if word(img,addr)!=expected:
            raise ValueError(f'unexpected bootstrap instruction at 0x{addr:08x}')
    for target,expected in ((0x010049c8,[0x010005a4]),(0x01016f70,[0x01000650])):
        if find_jal(img,target)!=expected:
            raise ValueError(f'unexpected boot call topology for 0x{target:08x}')
    return {
        'revision':'PBPX_955.03, GT3 USA v1.10',
        'boot_elf_sha256':SHA256,
        'original_core_loader_call':'0x010005a4',
        'original_core_loader_entry':'0x010049c8',
        'success_branch':'0x01000608',
        'original_execps2_handoff_call':'0x01000650',
        'original_execps2_handoff_word':'0x0c405bdc',
        'original_execps2_delay_slot':'0x24050002',
        'original_execps2_wrapper':'0x01016f70',
        'core_loads_before_handoff':'verified via original main code and reference decomp',
        'guest_bootstrap_ownership_proven':False,
        'safe_to_patch_live':False,
        'safe_to_install_adapter':False,
    }


def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('original_boot',type=Path)
    args=ap.parse_args(argv)
    try:
        print(json.dumps(audit(image_bytes(args.original_boot)),indent=2))
    except (OSError,ValueError,struct.error) as exc:
        print(json.dumps({'rejected':str(exc),'safe_to_install_adapter':False}))
        return 2
    return 0


if __name__=='__main__':
    raise SystemExit(main())
