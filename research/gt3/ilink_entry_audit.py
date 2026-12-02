"""Read-only GT3 USA v1.10 i.LINK menu-transition and bootstrap-site audit.

Operates on the original user's locally supplied CORE.GT3 using the project's
existing signed-container verification. Does NOT install hooks, write guest
memory, start emulators or assert that a live EE patch is JIT-safe.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from research.gt3.hook_audit import (
    ORIGINAL_IMAGE_BASE, ORIGINAL_IMAGE_BYTES, load_original_core,
)
from research.gt3.hook_transaction import IDENTITY

# Decoded original CORE.GT3, independently extracted from original USA 1.10 ISO.
ORIGINAL_CORE_SHA256 = 'fdcea2aa43231873592adee0fb96499f2e40979e0269191af1eafcf95da12b0b'
ORIGINAL_IMAGE_SHA256 = 'e7a00af1e924711e2441c9c0c00ad3a1f4b3f8b251cafac644a94d059abf3645'
# Exact USA v1.10 machine words, not inferred from another revision.
ANCHORS = {
    0x0010FB40: 0x27BDFFF0,  # select_game_hook: selected button callback
    0x0010FB48: 0x0C043ED8,  # calls setModeByName at 0x10FB60
    0x0010FD18: 0x3C050029,  # menu button registration table high address
    0x0010FD20: 0x24A227B8,  # table base 0x002927B8
    0x0010FD38: 0x3C080011,  # select_game_hook address high half
    0x0010FD40: 0x2508FB40,  # callback target is 0x0010FB40
    0x0010FDA4: 0x2463BD98,  # name pointer "i_link_battle" at 0x0030BD98
    0x0010FDA8: 0x24420008,  # increment record pointer to 0x002927E0
    0x0010FDB0: 0xAC430000,  # store i_link_battle string ptr at [0x002927E0]
    0x0010FDB8: 0xAC480004,  # store callback at [0x002927E4]
    0x00114FC0: 0x27BDFF90,  # runILink entry, called from mainLoop
    0x00114178: 0x3C020029,  # Arcade menu object loads button table high
    0x00114180: 0x244227B8,  # table base 0x002927B8
    0x00114188: 0xAE220B18,  # store table pointer in menu-owned object member
    0x001151C0: 0x27BDFFC0,  # ArcadeControl::mainLoop
    0x001152C8: 0x8F8595D4,  # load prior-race reentry flag as arg 1
    0x001152CC: 0x0C0453F0,  # JAL runILink, earliest normal dispatch site
    0x001152D0: 0x0200202D,  # delay slot: a0 <- s0 (ArcadeControl)
    0x001152D4: 0x0040882D,  # result stored in s1
    0x00115090: 0x0C0455F4,  # JAL runConnectPage (normal flow)
    0x001150A4: 0x0C045698,  # JAL runWaitOtherPage, only after connection
    0x00114AFC: 0x0C0455F4,  # alternate runILinkOnly entry into connect
    0x00114AFC: 0x0C0455F4,  # alternate runILinkOnly path bypassing dispatch
    0x001157D0: 0x27BDFDB0,  # runConnectPage entry
    0x00115880: 0x0C08B4EE,  # original pdi1394 object access
    0x00115888: 0x0C08B4D8,  # original link session setup
    # Do NOT mistake 0x0029283C for the live callback record: it is a
    # function-address word in a separate metadata-like region.
}

# Exact direct-call graph edges in the decoded original code.
EDGES = (
    (0x0010FB48, 0x0010FB60),  # select_game_hook -> setModeByName
    (0x001152CC, 0x00114FC0),  # mainLoop -> runILink
    (0x00115090, 0x001157D0),  # runILink -> runConnectPage
    (0x001150A4, 0x00115A60),  # runILink -> runWaitOtherPage
    (0x00114AFC, 0x001157D0),  # alternate runILinkOnly -> connect
    (0x00115880, 0x0022D3B8),  # connect -> original pdi1394 object
    (0x00115888, 0x0022D360),  # connect -> link session setup
)

class EntryAuditRejected(ValueError):
    pass


def word(image, address):
    offset = address - ORIGINAL_IMAGE_BASE
    if type(address) is not int or offset < 0 or offset % 4 or offset + 4 > len(image):
        raise EntryAuditRejected('invalid original image address')
    return struct.unpack_from('<I', image, offset)[0]


def jal_destination(pc, instruction):
    if (instruction >> 26) != 3:
        raise EntryAuditRejected('not an original MIPS JAL')
    return ((pc + 4) & 0xF0000000) | ((instruction & 0x03FFFFFF) << 2)


def direct_jal_callers(image, target):
    return tuple(
        ORIGINAL_IMAGE_BASE + offset
        for offset in range(0, len(image) - 3, 4)
        if ((instruction := struct.unpack_from('<I', image, offset)[0]) >> 26) == 3
        and jal_destination(ORIGINAL_IMAGE_BASE + offset, instruction) == target
    )


def audit_decoded_image(image, *, verify_digest=True):
    if len(image) != ORIGINAL_IMAGE_BYTES:
        raise EntryAuditRejected('incorrect GT3 USA v1.10 original image size')
    if verify_digest and hashlib.sha256(image).hexdigest() != ORIGINAL_IMAGE_SHA256:
        raise EntryAuditRejected('decoded original USA 1.10 image SHA-256 mismatch')
    for address, expected in ANCHORS.items():
        if word(image, address) != expected:
            raise EntryAuditRejected(f'USA 1.10 transition instruction mismatch at 0x{address:08x}')
    if image.find(b'i_link_battle\x00') != 0x0030BD98 - ORIGINAL_IMAGE_BASE:
        raise EntryAuditRejected('original i_link_battle callback name not at verified address')
    if word(image, 0x002927E4) != 0:
        raise EntryAuditRejected('unexpected static callback slot; runtime ownership unknown')
    for site, target in EDGES:
        if jal_destination(site, word(image, site)) != target:
            raise EntryAuditRejected(f'original transition call mismatch at 0x{site:08x}')
    # Exact edge counts matter: a single dispatch hook misses runILinkOnly.
    expected_callers = {
        0x00114FC0: (0x001152CC,),
        0x001157D0: (0x00114AFC, 0x00115090),
        0x00115A60: (0x001150A4,),
    }
    for target, callers in expected_callers.items():
        if direct_jal_callers(image, target) != callers:
            raise EntryAuditRejected(f'ambiguous original entry call graph at 0x{target:08x}')
    return {
        'original_identity': list(IDENTITY),
        'original_image_sha256': hashlib.sha256(image).hexdigest(),
        'normal_select_callback': '0x0010FB40',
        'button_table_initializer': '0x0010FD18',
        'menu_object_table_pointer_store': '0x00114188',
        'menu_object_table_base': '0x002927B8',
        'ilink_button_name_record': '0x002927E0',
        'ilink_button_callback_slot': '0x002927E4',
        'ilink_button_callback_value_when_registered': '0x0010FB40',
        'callback_runtime_copy_or_reload_verified': False,
        'normal_ilink_dispatch': '0x001152CC',
        'normal_dispatch_target': '0x00114FC0',
        'alternate_connect_call': '0x00114AFC',
        'common_connect_entry': '0x001157D0',
        'connect_first_driver_object_access': '0x00115880',
        'connect_session_setup_call': '0x00115888',
        'verified_direct_callers': {
            f'0x{target:08X}': [f'0x{site:08X}' for site in callers]
            for target, callers in expected_callers.items()
        },
        'no_live_bootstrap_installation_authorized': True,
        'unresolved': [
            'safe first-stage hook publication while stock PCSX2 EE is running',
            'EE JIT instruction coherence for newly written branch instructions',
            'guest-native allocator and worker quiescence before all 14 hooks',
            'entrypoint execution ordering measured in an actual live game',
            'whether PageManager copies menu callbacks before or after a data-slot change',
        ],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('core', type=Path,
                        help='original private CORE.GT3 extracted from USA 1.10 ISO')
    args = parser.parse_args(argv)
    try:
        original = load_original_core(args.core, ORIGINAL_CORE_SHA256)
        result = audit_decoded_image(original)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
