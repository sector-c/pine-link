"""Research-only helpers for stock Cobra continuous relay experiments.

The caller owns all live VM identity, buffer and timing validation. PINE batches
are not atomic; these helpers cannot establish exclusive RX buffer ownership.
No IPC calls, automatic protocol registration or emulator dependencies.
"""
from arcade_profiles import EX, JP
from engines.cobra_packet import encode, decode, check_receipt, require
from engines.system2x6_frame_relay import RX, commands

# From original ELF startup GP and the native sender/receiver GP-relative word.
CLOCK_ROLE_MIRROR = {EX.id: 0x59adcc, JP.id: 0x59afcc}


def publication(profile, source, old_tail):
    """Build an aligned RX body followed by the first header word.

    Caller must prove no previous dispatch is active; this is NOT a lock.
    old_tail must be the original final aligned word, read before publication.
    """
    require(profile is EX or profile is JP, 'built-in profile required')
    require(len(source) >= 10 and source[-3:] == b'\0'*3, 'native terminator padding required')
    require(isinstance(old_tail, bytes) and len(old_tail) == 4, 'aligned original tail required')
    data = decode(encode(source, profile.packet_header), profile.packet_header)
    n = (len(data) + 3) & ~3
    data += old_tail[len(data)-(n-4):]
    rx = RX + profile.data_delta
    return commands(rx+4, data[4:]) + commands(rx, data[:4])


def verify_dispatch(profile, before, after, source, *, follower=False, allow_clock_rebase=False):
    """Verify an observed completed native dispatch, not exact VM lockstep.

    Only use on repeated, validated snapshots for a single in-flight packet.
    A missed observation is not a verified receipt; never replay on failure.
    """
    require(profile is EX or profile is JP, 'built-in profile required')
    require(len(source) >= 10 and source[-3:] == b'\0'*3, 'native terminator padding required')
    require(after['mode'] == 3 and after['state'] == (0x700 if follower else 0x600), 'combat dispatch state not verified')
    require(after['rx_header'] & 0xffff == 0 and after['command'] == 0, 'dispatch not finished')
    require(after['rx_cursor'] == RX + profile.data_delta + len(source)-2, 'dispatch cursor mismatch')
    require(source[6] in (before['expected'], (before['expected']-1)&255), 'unexpected peer sequence')
    check_receipt(before, after, source, profile.packet_header)
    delta = (after['counter']-before['counter'])&65535
    wire = int.from_bytes(source[2:4], 'big')
    rebase = delta != 1
    require(not rebase or (follower and allow_clock_rebase and after['counter'] == (wire+1)&65535), 'uncertain packet counter advancement')
    return {'advance': delta, 'native_rebase': rebase, 'wire_counter': wire}
