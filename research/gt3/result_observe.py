"""Read-only US 1.10 linked-results candidate, not a completion or resize gate.

Reference T116/T117/T138/T150/T191/T200 offsets corroborated in the supplied
original CORE.GT3. The serializer's organization pointer may outlive a race.
Only a current owner-thread frame-exchange caller should use this probe.
"""
import argparse
from dataclasses import asdict, dataclass
import hashlib
import json
import math
from pathlib import Path
import struct
import zlib

from research.gt3.menu_observe import sample_menu
from research.gt3.observe_stock import EXPECTED_IDENTITY

CORE_SHA256 = 'fdcea2aa43231873592adee0fb96499f2e40979e0269191af1eafcf95da12b0b'
ORGANIZATION = 0x00351F50
ORG_VTABLE = 0x00327658
RACE_VTABLE = 0x0032A418
RESULT_VTABLE = 0x00326F48
RESULT_OFFSET = 0x299F8
# Selected instructions corroborate the pointer setter, constructors, first
# goal, board animation/running and timed END post; no executable bytes used
# for writing or as proof of live object lifetime.
ANCHORS = {
    0x00100034: 0x3C040035,  # initial gp argument high half
    0x00100048: 0x248479F0,  # initial gp argument low half
    0x0010005C: 0x0080E02D,  # move gp from that argument
    0x0018DAEC: 0xAF84A560,  # organization pointer store via gp
    0x0017A0A8: 0xAE0208C0,  # organization vptr
    0x0017B23C: 0x8C82003C,  # organization->race
    0x00184E34: 0xAE630000,  # RaceLinkBattle vptr
    0x00184EC4: 0x344299F8,  # embedded result offset
    0x00184F08: 0xAE020008,  # result vptr
    0x00176494: 0xAE000950,  # start clears first-goal flag
    0x00176498: 0xE600094C,  # wait timer initialization
    0x001765D8: 0xAC820950,  # goal sets first-goal flag
    0x00174C48: 0xAC820000,  # base finish sets done
    0x001B1F64: 0xAC800904,  # board starts at time zero
    0x001B1F6C: 0xAC82090C,  # board running
    0x001B23C0: 0xC4810910,  # end time
    0x001B23C4: 0xC4800904,  # board time
    0x00176548: 0x0C06C8F0,  # call board.isDone
    0x00176558: 0x8E020940,  # allFinished
    0x00176588: 0xE6000944,  # end timer decrement
    0x001765A4: 0x24050001,  # RACE_EVENT_END argument
    0x001765AC: 0x0C05E5B0,  # event post call
    0x00326F5C: 0x00176478,  # result vtable start
    0x00326F6C: 0x001764B0,  # update
    0x00326F7C: 0x001765C8,  # goal
    0x00326F94: 0x00176530,  # waitEnd
}


def verify_core(raw):
    if hashlib.sha256(raw).hexdigest() != CORE_SHA256:
        raise ValueError('unqualified CORE.GT3 digest')
    _, n = struct.unpack_from('<HI', raw)
    body = zlib.decompress(raw[6:], -15)
    if len(body) != n:
        raise ValueError('unexpected CORE body length')
    pos = 0
    for _ in range(2):
        size, = struct.unpack_from('<H', body, pos)
        pos += size + 2
    count, entry, base, size = struct.unpack_from('<IIII', body, pos)
    image = body[pos+16:]
    if (count, entry, base, size) != (1, 0x100008, 0x100000, len(image)):
        raise ValueError('unexpected CORE load section')
    if any(struct.unpack_from('<I', image, a-base)[0] != w for a,w in ANCHORS.items()):
        raise ValueError('result-state anchor mismatch')
    return {'core_sha256': CORE_SHA256, 'anchors_matched': len(ANCHORS),
            'scope': 'static candidate only; live object and normal finish unqualified'}


def _pointer(value, size):
    # EE main RAM only. Reject static code/data, null, unaligned and overflow.
    return type(value) is int and value % 4 == 0 and 0x00500000 <= value <= 0x02000000-size


def _float(value):
    x, = struct.unpack('<f', struct.pack('<I', value))
    if not math.isfinite(x) or not -120.0 <= x <= 120.0:
        raise ValueError('invalid result timer')
    return x


@dataclass(frozen=True)
class ResultCandidate:
    organization: int
    race: int
    first_goal: bool
    result_started: bool
    all_finished: bool
    board_running: bool
    board_animation_done: bool
    wait_timer: float
    end_timer: float
    board_time: float
    board_end_time: float
    completed: bool = False
    membership_locked: bool = True


def _read(peer):
    org, = peer.words((ORGANIZATION,))
    if not _pointer(org, 0x8C8):
        raise ValueError('no credible race organization pointer')
    race, vt = peer.words((org+0x3C, org+0x8C0))
    if vt != ORG_VTABLE or not _pointer(race, 0x35000):
        raise ValueError('no credible linked-race pointer')
    result = race+RESULT_OFFSET
    rv, back, view, result_vt, done, started, finished, running, wait, timer, bt, end = peer.words((
        race, race+4, race+0x34FB4, result+8, result, result+0x950,
        result+0x940, result+0x918, result+0x94C, result+0x944,
        result+0x910, result+0x91C))
    if (rv != RACE_VTABLE or back != org or view != 0 or result_vt != RESULT_VTABLE or
            any(type(x) is not int or x not in (0,1) for x in (done,started,finished,running))):
        raise ValueError('linked driver/result identity or flag mismatch')
    wait, timer, bt, end = map(_float, (wait,timer,bt,end))
    return ResultCandidate(org,race,bool(started),bool(done),bool(finished),bool(running),
                           bool(running and bt > end),wait,timer,bt,end)


def sample_result_candidate(peer):
    """Explicitly invoked on a pinned owned driver during fresh frame exchange.

    Require two observations with stable object identity and flags. Timers may
    legitimately change between reads. Never infer completion from this probe.
    """
    connection = peer.connection_snapshot()
    if connection is None or not connection[1] or not peer.connection_is_pinned(connection[0]):
        raise ValueError('pinned owned local connection required')
    before = sample_menu(peer)
    def eligible(row):
        return (row['info'][0] == EXPECTED_IDENTITY and row['consistent'] is True
                and not row['name'] and not row['layout'] and row['watches'][2] > 0)
    if not eligible(before):
        raise ValueError('no current race-screen candidate')
    if peer.words(ANCHORS) != tuple(ANCHORS.values()):
        raise ValueError('result-state code anchors changed')
    a,b = _read(peer),_read(peer)
    after = sample_menu(peer)
    keys = ('organization','race','first_goal','result_started','all_finished','board_running')
    if (not eligible(after) or before['info'] != after['info'] or
            peer.connection_snapshot() != connection or not peer.connection_is_pinned(connection[0]) or
            any(getattr(a,k) != getattr(b,k) for k in keys) or
            after['watches'][2] < before['watches'][2] or
            before['watches'][:2] != after['watches'][:2] or
            before['watches'][3:] != after['watches'][3:]):
        raise ValueError('result observation changed during sampling')
    return b


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('core', type=Path)
    args = parser.parse_args(argv)
    print(json.dumps(verify_core(args.core.read_bytes()), indent=2))


if __name__ == '__main__':
    main()
