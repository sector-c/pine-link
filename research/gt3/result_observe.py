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
ACTIVE_RESULT_OFFSET = 0xC884
ROLE_FLAG = 0x3579F0 - 0x4D40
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
    0x00115D10: 0xAF82B2C0,  # native local role flag
    0x00184F74: 0x8F84B2B8,  # load separate view selector
    0x00184F88: 0xAE044FB4,  # copy view selector to race
    0x001853E0: 0x8F97B2C0,  # consult local role flag
    0x001853EC: 0x8C834FB4,  # consult race view selector
    0x001853F4: 0x16C00009,  # nonzero view bypasses spectator-only path
    0x001853FC: 0x12E00007,  # role zero bypasses spectator-only path
    0x0018540C: 0x24100001,  # role one and view zero select null result
    0x0018542C: 0x1202000D,  # dispatch to null registration path
    0x00181554: 0x10E00008,  # null result skips initialization
    0x00185454: 0x0C06054E,  # register embedded result
    0x00185458: 0x02252821,  # race + result offset argument
    0x00185488: 0x0C06054E,  # alternate call
    0x0018548C: 0x0000282D,  # null result argument
    0x00181558: 0xACC74884,  # active result pointer registration
    0x00181570: 0x0060F809,  # call result start
    0x0017648C: 0x3C0141A0,  # initialize both countdowns to 20.0
    0x0017649C: 0xE6000944,  # initialize end timer
    0x001764E4: 0x46010001,  # decrement wait timer
    0x001764F4: 0xE600094C,  # store even when below zero
    0x0017654C: 0x2604000C,  # embedded board at result + 0xc
    0x001B1FA4: 0x46010000,  # increment board clock
    0x001B1FB0: 0xE6000904,  # store board clock without clamp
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


def _timer(name, value, *, minimum=None, maximum=None):
    x, = struct.unpack('<f', struct.pack('<I', value))
    if (not math.isfinite(x) or (minimum is not None and x < minimum)
            or (maximum is not None and x > maximum)):
        raise ValueError(f'invalid result timer {name}: raw=0x{value:08x}, value={x!r}')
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
    native_view: int = 0
    native_role_flag: int = 0


@dataclass(frozen=True)
class SpectatorObservation:
    """Native broadcast-only path without registered result timers.

    This is a current race observation, not a finished driver or END event.
    """
    organization: int
    race: int
    native_view: int
    native_role_flag: int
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
    rv, back, view, active_result, role = peer.words((
        race, race+4, race+0x34FB4, race+ACTIVE_RESULT_OFFSET, ROLE_FLAG))
    if rv != RACE_VTABLE or back != org:
        raise ValueError('linked race identity mismatch')
    if type(view) is not int or view not in range(10) or type(role) is not int or role not in (0, 1):
        raise ValueError(f'unqualified view/role flags: view={view}, role_flag={role}')
    # The original branch selects null registration iff view==0 and role==1.
    # Do not read the embedded, uninitialized result object on that path.
    if role == 1 and view == 0:
        if active_result != 0:
            raise ValueError('unexpected registered result on broadcast-only path')
        return SpectatorObservation(org, race, view, role)
    if active_result != result:
        raise ValueError(f'embedded result not registered: pointer=0x{active_result:08x}, '
                         f'view={view}, role_flag={role}')
    result_vt, done, started, finished, running, wait, timer, bt, end = peer.words((
        result+8, result, result+0x950, result+0x940, result+0x918,
        result+0x94C, result+0x944, result+0x910, result+0x91C))
    if (result_vt != RESULT_VTABLE or
            any(type(x) is not int or x not in (0,1) for x in (done,started,finished,running))):
        raise ValueError('linked result identity or flag mismatch')
    # Native linked countdowns initialize to 20 and decrement without a
    # lower clamp. The running board clock increases without an upper clamp.
    # These ranges are diagnostic only, never evidence of completion.
    wait = _timer('wait_timer', wait, maximum=20.)
    timer = _timer('end_timer', timer, maximum=20.)
    bt = _timer('board_time', bt, minimum=0.)
    end = _timer('board_end_time', end, minimum=0.)
    return ResultCandidate(org,race,bool(started),bool(done),bool(finished),bool(running),
                           bool(running and bt > end),wait,timer,bt,end,
                           native_view=view, native_role_flag=role)


def sample_result_candidate(peer):
    """Explicitly invoked on a pinned owned console during fresh frame exchange.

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
    keys = ('organization','race','native_view','native_role_flag')
    if isinstance(a, ResultCandidate) and isinstance(b, ResultCandidate):
        keys += ('first_goal','result_started','all_finished','board_running')
    if (not eligible(after) or before['info'] != after['info'] or
            peer.connection_snapshot() != connection or not peer.connection_is_pinned(connection[0]) or
            type(a) is not type(b) or any(getattr(a,k) != getattr(b,k) for k in keys) or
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
