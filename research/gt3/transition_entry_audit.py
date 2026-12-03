"""Read-only GT3 USA v1.10 Arcade i.LINK entry vs race-session flow audit.

Accepts a privately extracted original CORE.GT3 or its decompressed EE image.
No PCSX2 connection, guest writes, or installer safety authorization.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import zlib

CORE_SHA256 = 'fdcea2aa43231873592adee0fb96499f2e40979e0269191af1eafcf95da12b0b'
IMAGE_SHA256 = 'e7a00af1e924711e2441c9c0c00ad3a1f4b3f8b251cafac644a94d059abf3645'
BASE = 0x00100000
IMAGE_SIZE = 0x2531e3
GP = 0x003579f0
LINK_ENABLED = 0x00352cd8

# Original instruction anchors, including the call order and link switch.
# Values are verified for the original USA v1.10 image ONLY.
ANCHORS = {
    0x00100034: 0x3c040035,   # lui a0, 0x35
    0x00100048: 0x248479f0,   # addiu a0, a0, 0x79f0 (initial EE gp)
    0x00102aa0: 0x0c09b8f8,   # jal original EE link RPC init 0x26e3e0
    0x00102ac8: 0x0c09b94c,   # jal original EE SIF bind 0x26e530
    0x00102d2c: 0x0c08b4c8,   # startup constructs original native i.LINK driver
    0x00114afc: 0x0c0455f4,   # secondary debug/attract i.LINK -> connect page
    0x00114fc0: 0x27bdff90,   # ArcadeControl::runILink entry
    0x00115090: 0x0c0455f4,   # runILink -> runConnectPage
    0x001150a4: 0x0c045698,   # runILink -> runWaitOtherPage
    0x001151c0: 0x27bdffc0,   # ArcadeControl::mainLoop
    0x001152c8: 0x8f8595d4,   # lw a1, -0x6a2c(gp) -> again
    0x001152cc: 0x0c0453f0,   # JAL ArcadeControl::runILink
    0x001152d0: 0x0200202d,   # JAL delay slot: move a0, s0
    0x001157d0: 0x27bdfdb0,   # ArcadeControl::runConnectPage
    0x00115880: 0x0c08b4ee,   # connect page accesses native pdi1394 pointer
    0x00115888: 0x0c08b4d8,   # connect page resets selected link state
    0x001158fc: 0x0c09bb8e,   # connect page polls native link status
    0x00115a60: 0x27bdff80,   # ArcadeControl::runWaitOtherPage
    0x00115e10: 0x27bdff80,   # ArcadeControl::runWaitSyncPage
    0x001853a0: 0x27bdff70,   # RaceLinkBattle::virtual_8 RACE START, too late!
    0x001856b8: 0x0c08b61c,   # jal native session initialize 0x22d870
    0x00185798: 0x0c08b66a,   # jal native session shutdown 0x22d9a8
    0x0022cc38: 0x24020001,   # addiu v0, zero, 1
    0x0022cc40: 0xaf82b2e8,   # sw v0, -0x4d18(gp) = enable
    0x0022cc4c: 0xaf80b2e8,   # sw zero, -0x4d18(gp) = disable
    0x0022cc54: 0x8f82b2e8,   # lw v0, -0x4d18(gp) = query
    0x0022d870: 0x27bdffe0,   # native session init entry
    0x0022d904: 0x0c08b30e,   # jal enable 0x22cc38
    0x0022d914: 0x0c09b10a,   # jal original memalign 0x26c428
    0x0022d9a8: 0x27bdffe0,   # native session teardown entry
    0x0022d9c0: 0x0c08b312,   # jal disable 0x22cc48
    0x002b7cac: 0x001853a0,   # function-table pointer to game-side init
    0x0032a464: 0x001853a0,   # separate function-table pointer
}


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def decode(source):
    raw = Path(source).read_bytes()
    checksum = _sha(raw)
    if checksum == IMAGE_SHA256 and len(raw) == IMAGE_SIZE:
        return raw
    if checksum != CORE_SHA256:
        raise ValueError('unsupported CORE.GT3/EE image SHA-256; refusing cross-revision inference')
    flags, expanded_size = struct.unpack_from('<HI', raw)
    if flags != 0x0101:
        raise ValueError('invalid container flags')
    body = zlib.decompress(raw[6:], -15)
    if len(body) != expanded_size:
        raise ValueError('invalid decompressed body length')
    cursor = 0
    for _ in range(2):
        count, = struct.unpack_from('<H', body, cursor)
        cursor += 2 + count
    payload = body[cursor:]
    count, entry, base, size = struct.unpack_from('<IIII', payload)
    if (count, entry, base, size) != (1, 0x00100008, BASE, IMAGE_SIZE):
        raise ValueError('unexpected EE load contract')
    image = payload[16:]
    if len(image) != IMAGE_SIZE or _sha(image) != IMAGE_SHA256:
        raise ValueError('unexpected original EE image')
    return image


def word(image, addr):
    if addr % 4 or not BASE <= addr <= BASE + len(image) - 4:
        raise ValueError('unaligned or out-of-image EE address')
    return struct.unpack_from('<I', image, addr - BASE)[0]


def encode_jal(target):
    if target % 4 or not 0 <= target < 0x10000000:
        raise ValueError('unencodable direct call')
    return 0x0c000000 | (target >> 2)


def find_jal(image, target):
    needle = encode_jal(target)
    return [BASE + i for i in range(0, len(image) - 3, 4)
            if struct.unpack_from('<I', image, i)[0] == needle]


def gp_refs(image, address):
    offset = (address - GP) & 0xffff
    matches = []
    for i in range(0, len(image) - 3, 4):
        insn, = struct.unpack_from('<I', image, i)
        op, base_reg = insn >> 26, (insn >> 21) & 31
        if base_reg == 28 and (insn & 0xffff) == offset and op in (0x23, 0x2b):
            matches.append({'address':f'0x{BASE+i:08x}',
                            'operation':'lw' if op == 0x23 else 'sw',
                            'instruction':f'0x{insn:08x}'})
    return matches


def audit(image):
    if len(image) != IMAGE_SIZE or _sha(image) != IMAGE_SHA256:
        raise ValueError('unsupported EE image: only original USA v1.10')
    for addr, expected in ANCHORS.items():
        if word(image, addr) != expected:
            raise ValueError(f'original instruction mismatch at 0x{addr:08x}')
    pairs = {
        'original_sif_initialize':(0x0026e3e0, [0x00102aa0]),
        'original_sif_bind':(0x0026e530, [0x00102ac8]),
        'startup_native_link_create':(0x0022d320, [0x00102d2c]),
        'arcade_ilink_dispatch':(0x00114fc0, [0x001152cc]),
        'arcade_connect_page':(0x001157d0, [0x00114afc, 0x00115090]),
        'arcade_wait_other_page':(0x00115a60, [0x001150a4]),
        'arcade_wait_sync_page':(0x00115e10, [0x00114bb4, 0x0011512c]),
        'native_session_initialize':(0x0022d870, [0x001856b8]),
        'native_session_shutdown':(0x0022d9a8, [0x00185798]),
        'link_enabled_setter':(0x0022cc38, [0x0022d904]),
        'link_enabled_clearer':(0x0022cc48, [0x0022d9c0]),
    }
    for name, (target, expected) in pairs.items():
        actual = find_jal(image, target)
        if actual != expected:
            raise ValueError(f'call graph changed for {name}: {actual}')
    references = gp_refs(image, LINK_ENABLED)
    if [(int(r['address'],16),r['operation']) for r in references] != [
        (0x0022cc40, 'sw'), (0x0022cc4c, 'sw'), (0x0022cc54, 'lw')
    ]:
        raise ValueError('link_enabled data reference topology changed')
    return {
        'revision':'GT3 USA v1.10, PBPX-95503',
        'image_sha256':IMAGE_SHA256,
        'startup_gp':f'0x{GP:08x}',
        'original_driver_init_call': '0x00102aa0',
        'original_driver_bind_call': '0x00102ac8',
        'candidate_arcade_dispatch_jal':'0x001152cc',
        'candidate_arcade_dispatch_original_word':'0x0c0453f0',
        'candidate_arcade_dispatch_delay_slot':'0x0200202d',
        'arcade_ilink_flow_entry':'0x00114fc0',
        'arcade_connect_page_entry':'0x001157d0',
        'arcade_connect_page_call_from_ilink':'0x00115090',
        'arcade_wait_other_page_entry':'0x00115a60',
        'arcade_wait_sync_page_entry':'0x00115e10',
        'earlier_driver_create_call':'0x00102d2c',
        'late_race_start_function':'0x001853a0',
        'late_race_start_session_jal':'0x001856b8',
        'late_race_start_not_bootstrap_candidate':True,
        'native_session_init': '0x0022d870',
        'native_session_enable_call': '0x0022d904',
        'native_session_alloc_call': '0x0022d914',
        'native_session_shutdown_call': '0x00185798',
        'link_enabled_address':f'0x{LINK_ENABLED:08x}',
        'link_enabled_gp_references':references,
        'game_init_function_table_references':['0x002b7cac','0x0032a464'],
        'read_only':True,
        'menu_transition_verified_live':False,
        'pre_first_pfim_proven_live':False,
        'safe_to_patch_running_ee':False,
        'safe_to_install_adapter':False,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('source', type=Path, help='private original CORE.GT3 or decompressed EE image')
    args = ap.parse_args(argv)
    try:
        print(json.dumps(audit(decode(args.source)), indent=2))
    except (OSError, ValueError, struct.error, zlib.error) as exc:
        print(json.dumps({'rejected':str(exc), 'safe_to_install_adapter':False}))
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
