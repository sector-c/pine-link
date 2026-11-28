"""Research-only read-only candidate ResultLinkBattle observer, GT3 USA 1.10.

T191 source places ResultLinkBattle inside RaceLinkBattle at +0x299F8.
The *dynamic* RaceLinkBattle object address has NOT been live qualified;
callers must provide an independently identified result-object address.
A matching vtable alone cannot prove live ownership or RACE_EVENT_END.
This deliberately never returns a completed-race event, only first-goal and
board-timer evidence. Not wired into automatic membership/reentry.
"""
import math
import struct

from hub.gt3_race_lifecycle import LinkedResultEvidence
from research.gt3.hook_transaction import IDENTITY

RESULT_OFFSET = 0x299F8
RESULT_VTABLE = 0x00326F48  # T191 reference candidate; live ASLR/layout unqualified
# RaceResultBase.done, vptr, ResultArcade.active, allFinished,
# ResultArcade.board time/endTime/running and ResultLinkBattle.started.
FIELDS = (0x000, 0x008, 0x920, 0x940, 0x910, 0x918, 0x91C, 0x950)


def _float32(word):
    return struct.unpack('<f', struct.pack('<I', word))[0]


def sample_result_candidate(peer, result_object):
    """Never scan or write RAM. Return None for uncertain/replaced objects."""
    if type(result_object) is not int or not 0x100000 <= result_object <= 0x1FFF000 or result_object % 4:
        raise ValueError('aligned independently identified guest result address required')
    before = peer.connection_snapshot()
    if before is None or not before[1] or not peer.connection_is_pinned(before[0]):
        raise ValueError('pinned owned local GT3 client required')
    identity = peer.info()
    if identity[0] != IDENTITY or identity[1] not in (0, 1):
        raise ValueError('exact original GT3 revision required')
    addresses = tuple(result_object+offset for offset in FIELDS)
    first = tuple(peer.words(addresses))
    last = tuple(peer.words(addresses))
    if (peer.connection_snapshot() != before or not peer.connection_is_pinned(before[0])
            or peer.info() != identity or len(first) != len(FIELDS) or len(last) != len(FIELDS)
            or any(type(w) is not int or not 0 <= w <= 0xffffffff for w in first+last)):
        return None
    # The board clock advances during running gameplay; only structural
    # flags/vptr and endTime are required stable across a double observation.
    for index in (0,1,2,3,5,6,7):
        if first[index] != last[index]:
            return None
    done, vtable, active, all_finished, time_word, running, end_word, started = last
    if (vtable != RESULT_VTABLE or done not in (0,1) or active not in (0,1)
            or all_finished not in (0,1) or started not in (0,1) or running not in (0,1)):
        return None
    current, end = _float32(time_word), _float32(end_word)
    if not all(math.isfinite(v) and 0 <= v <= 36000 for v in (current,end)):
        return None
    # A time-expired board is a candidate. We have NOT observed the linked
    # event queue, so end_event remains false, even if done or allFinished.
    return LinkedResultEvidence(identity[0], True, 'ResultLinkBattle',
                                result_object, bool(started),
                                bool(running and current > end), False)
