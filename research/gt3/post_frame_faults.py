"""Read-only, deterministic failure classification for GT3 post-frame control trials.

Records carry only numeric RPC selectors, IDs, native lane header words and
counters. They do not read, write, clear, or invent guest frame payloads.
Classification never grants the replacement cohort permission to send PFIS.
"""
from dataclasses import asdict, dataclass
import json
import sys


@dataclass(frozen=True)
class PostFrameFault:
    source: str
    kind: str
    peer: int
    generation: int
    request_id: int | None = None
    selector: int | None = None
    native_state: int | None = None
    native_sequence: int | None = None
    expected_sequence: int | None = None
    lane_header: tuple = ()
    expected_header: tuple = ()
    request_count: int | None = None
    expected_count: int | None = None


def classify_requests(requests, generation, control_generation):
    """Inspect the *entire* accepted guest batch before any RPC is submitted.

    Each tuple is (peer, lane, native_request_id, selector). The first bad
    request must never obscure a second concurrent bad request.
    """
    out = []
    for i, lane, rid, selector in requests:
        kind = ('generation-mismatch' if generation != control_generation else
                'fresh-PFIS-request' if lane == 1 else
                'native-RESET-request' if lane == 0 and selector >> 30 == 1 else None)
        if kind:
            out.append(PostFrameFault('rpc-admission', kind, i, generation,
                                      request_id=rid, selector=selector))
    return tuple(out)


def classify_native_sample(peer, generation, *, state, sequence, expected_sequence,
                           header, expected_header, pfis_requests, expected_requests,
                           control_header=()):
    """Report independent native deviations before the RPC host can poll.

    Native state or sequence changes do not by themselves tell us whether a
    PFIS or PFIM was requested. Never label them as a particular RPC kind.
    """
    out = []
    common = dict(source='native-sample', peer=peer, generation=generation,
                  native_state=state, native_sequence=sequence,
                  expected_sequence=expected_sequence)
    if (len(control_header) == 7 and control_header[0] == 1
            and control_header[1] != control_header[6]
            and control_header[2] >> 30 == 1):
        out.append(PostFrameFault(kind='native-RESET-request-queued',
                                  request_id=control_header[1], selector=control_header[2],
                                  lane_header=tuple(control_header), **common))
    if (len(header) == 7 and header[0] == 1 and header[1] != header[6]):
        out.append(PostFrameFault(kind='native-PFIS-request-queued',
                                  request_id=header[1], selector=header[2],
                                  lane_header=tuple(header), **common))
    if state != 0:
        out.append(PostFrameFault(kind='native-state-active', **common))
    if sequence not in (0, expected_sequence):
        out.append(PostFrameFault(kind='native-sequence-changed', **common))
    if tuple(header) != tuple(expected_header) or header[0] != 0:
        out.append(PostFrameFault(kind='PFIS-header-changed', lane_header=tuple(header),
                                  expected_header=tuple(expected_header), **common))
    if pfis_requests != expected_requests:
        out.append(PostFrameFault(kind='PFIS-request-count-changed',
                                  request_count=pfis_requests, expected_count=expected_requests,
                                  **common))
    return tuple(out)


def report_faults(faults, *, acknowledged, sink=None):
    """Write a single structured line *before* fault/disposal masks the cause."""
    faults = tuple(faults)
    if not faults:
        return None
    report = {'schema': 1, 'acknowledged': bool(acknowledged),
              'faults': [asdict(f) for f in faults]}
    line = 'POST_FRAME_FAULT ' + json.dumps(report, sort_keys=True, separators=(',', ':'))
    print(line, file=sys.stderr if sink is None else sink, flush=True)
    return line
