"""Research-only GT3 USA 1.10 in-race original AI control-source switch.

Use GT3's own built-in AI rather than injecting a new driving controller.
Only the local player car's DynCarState.driver byte (+0x3E9) is writable.

The live active conductor is located through GT3's render-thread active
GameObject, which RacePS2Base::run explicitly publishes as itself.
Bidirectional race/organization/conductor references verify its identity.
A successful byte change does NOT prove the game will complete a lap; live
movement and results require separate observation. This operation is only
permitted for intentionally disposable, owned emulator processes, with a
verified on-track race scene for each guest, and the fileless native
adapter already installed.
There is no hot-uninstall: on failure terminate the exact owned processes.
"""
from dataclasses import dataclass
import socket
import struct
import time

from research.gt3.fileless_dynamic_cohort import owner_check

CAR_BOX_GLOBAL = 0x00352178
COURSE_GLOBAL = 0x0035217C
BOXES_OFFSET = 0xBBB4
ACTIVE_GAME_OBJECT = 0x00350B10
REQUESTED_GAME_OBJECT = 0x00350B14
COURSE_OFFSET = 0xB7A8
CAR_ZERO_OFFSET = 0xC8
CAR_STRIDE = 0x16DC
DYNAMIC_STATE_OFFSET = 0xF84
DRIVER_OFFSET = 0x3E9
CTRL_MODE_OFFSET = 0x534
PLAYER_CONTROL = 0
AI_WITH_PAD_CONTROL = 1
GLOBAL_HEAP_START = 0x004B2C10
GLOBAL_HEAP_LIMIT = 0x01F00000
EE_MAIN_RAM_LIMIT = 0x02000000
MAX_RELOCATED_COHORT_SIZE = 8


class AITakeoverRejected(RuntimeError):
    pass


@dataclass(frozen=True)
class PlayerRaceRecord:
    rendered_race: int
    conductor: int
    organization: int
    race: int
    course: int
    car: int
    control_word_address: int
    control_address: int
    control_word: int
    control_source: int
    no_controller: int
    ctrl_mode: int


def _read32(peer, addresses):
    values = tuple(peer.words(tuple(addresses)))
    if len(values) != len(tuple(addresses)):
        raise AITakeoverRejected('short PINE read32')
    return values


def _arena_ptr(ptr):
    return type(ptr) is int and GLOBAL_HEAP_START <= ptr < EE_MAIN_RAM_LIMIT and ptr % 4 == 0


def inspect_local_player(peer):
    """Read-only reversible pointer proof; fail closed on stale race objects.

    All offsets come from original GT3 decomp structs T167, T288, T302,
    T305, T125, T129. All assertions are from actual guest observations.
    """
    race, requested = _read32(peer, (ACTIVE_GAME_OBJECT, REQUESTED_GAME_OBJECT))
    if not _arena_ptr(race) or race != requested:
        raise AITakeoverRejected('no stable active RaceBase render object')
    vptr, org, dc = _read32(peer, (race, race+4, race+8))
    if not (0x00280000 <= vptr < 0x004B2C0C and
            _arena_ptr(org) and _arena_ptr(dc)):
        raise AITakeoverRejected('render object is not an original live race')
    org_race, course = _read32(peer, (org+0x3C, dc+COURSE_OFFSET))
    if org_race != race or not _arena_ptr(course):
        raise AITakeoverRejected('race/organization/course back-pointers disagree')
    boxes, static_course = _read32(peer, (CAR_BOX_GLOBAL, COURSE_GLOBAL))
    if boxes != dc + BOXES_OFFSET or static_course != course:
        raise AITakeoverRejected('static race physics pointers do not match active conductor')
    car = dc + CAR_ZERO_OFFSET
    if car + CAR_STRIDE > EE_MAIN_RAM_LIMIT:
        raise AITakeoverRejected('player record outside native guest arena')
    car_org, car_dc = _read32(peer, (car,car+4))
    if car_org != org or car_dc != dc:
        raise AITakeoverRejected('car/race conductor back-pointers disagree')

    dynamic = car + DYNAMIC_STATE_OFFSET
    control_address = dynamic + DRIVER_OFFSET
    control_word_address = control_address & ~3
    word, ctrlword = _read32(peer, (control_word_address, dynamic+CTRL_MODE_OFFSET))
    index = word & 0xff
    source = (word >> 8) & 0xff
    no_controller = (word >> 16) & 0xff
    ctrl_mode = ctrlword & 0xff
    if index != 0 or source not in (PLAYER_CONTROL, AI_WITH_PAD_CONTROL):
        raise AITakeoverRejected('unexpected player index or non-player control source')
    if no_controller != 0 or ctrl_mode != 0:
        raise AITakeoverRejected('player not in normal active racing control mode')
    return PlayerRaceRecord(race,dc,org,race,course,car,
                            control_word_address,control_address,word,source,
                            no_controller,ctrl_mode)


def _write_ai_byte(peer, record):
    """Emit ONE PINE Write8 opcode=4, never a 32-bit race state write."""
    if record.control_source == AI_WITH_PAD_CONTROL:
        return False
    if record.control_source != PLAYER_CONTROL:
        raise AITakeoverRejected('refuse unexpected control source')
    if _read32(peer,(record.control_word_address,))[0] != record.control_word:
        raise AITakeoverRejected('control byte changed just before guest write')
    result = peer.call(struct.pack('<BIB',4,record.control_address,AI_WITH_PAD_CONTROL))
    if result:
        raise AITakeoverRejected('unexpected PINE Write8 reply')
    actual = _read32(peer,(record.control_word_address,))[0]
    expected = (record.control_word & ~0xFF00) | (AI_WITH_PAD_CONTROL << 8)
    if actual != expected:
        raise AITakeoverRejected('AI byte write not verified or adjacent fields changed')
    return True


def enable_owned_cohort_ai(peers,processes,*,explicitly_disposable=False,
                           both_race_scenes_verified=False,installed_statuses=None,
                           workers_ready=None,owner=owner_check,
                           sleep=time.sleep):
    """Read-only two-phase audit then one byte per player (no rollback writes).

    IMPORTANT: reuse each peer's owned PINE connection under an external
    lock shared with the relay polling thread; never interleave PINE calls.
    Require caller-owned process handles and verified real race, not menus.
    On any error including an ambiguous write result, caller MUST terminate
    all owned VMs and never retry or try to revert a possibly live race state.
    """
    peers = tuple(peers)
    processes = tuple(processes)
    n=len(peers)
    if (explicitly_disposable is not True or both_race_scenes_verified is not True or
            not 2<=n<=MAX_RELOCATED_COHORT_SIZE or len(processes)!=n or
            len({id(p) for p in peers})!=n or
            len({id(p) for p in processes})!=n or
            len({p.pid for p in processes})!=n):
        raise AITakeoverRejected('owned disposable on-track race cohort required')
    if (tuple(installed_statuses or ()) != (2,)*n or
            tuple(workers_ready or ()) != (True,)*n):
        raise AITakeoverRejected('native fileless guest installers/workers not ready')
    for p,process in zip(peers,processes):
        owner(p,process)
    initial=tuple(inspect_local_player(p) for p in peers)
    sleep(.15)
    for p,process in zip(peers,processes):
        owner(p,process)
    second=tuple(inspect_local_player(p) for p in peers)
    if initial != second:
        raise AITakeoverRejected('live car pointer, control or race epoch changed')
    for p,process,record in zip(peers,processes,second):
        owner(p,process)
        # Recheck the entire pointer chain before EACH change.
        if inspect_local_player(p)!=record:
            raise AITakeoverRejected('race pointer changed at commit boundary')
        _write_ai_byte(p,record)
    return {'peers':n,'car_addresses':tuple(hex(x.car) for x in second),
            'control_addresses':tuple(hex(x.control_address) for x in second),
            'control_source':AI_WITH_PAD_CONTROL,
            'production_ready':False, 'results_verified':False}
