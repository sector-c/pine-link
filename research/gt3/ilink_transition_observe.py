"""Read-only original GT3 i.LINK page-transition observation through PINE.

This tool cannot claim a CPU instruction was executed: PINE has no EE PC
trace/breakpoints. It conservatively correlates *candidate page names*,
original game session watches and original code anchors. The page record may
be stale after its controller is destroyed. No guest writes/VM control.
"""
import argparse
import json
from pathlib import Path
import time

from pine_sol import Pine
from research.gt3.ilink_entry_audit import ANCHORS
from research.gt3.menu_observe import sample_menu
from research.gt3.observe_stock import EXPECTED_IDENTITY, WATCHES

ENTRY_WORDS = (0x001152CC, 0x001152D0, 0x00115090, 0x00114AFC)
KNOWN_PAGES = ('ar/top', 'ar/connect', 'ar/wait_other')


class ObservationRejected(ValueError):
    pass


def read_transition_sample(peer):
    before = peer.connection_snapshot()
    if before is None or not before[1] or not peer.connection_is_pinned(before[0]):
        raise ObservationRejected('pinned local GT3 process required')
    first = peer.info()
    if first != (EXPECTED_IDENTITY, 0):
        raise ObservationRejected('original USA v1.10 running VM required')
    words_before = peer.words(ENTRY_WORDS)
    if words_before != tuple(ANCHORS[a] for a in ENTRY_WORDS):
        raise ObservationRejected('original entrypoint code changed or unknown revision')
    menu = sample_menu(peer)
    words_after = peer.words(ENTRY_WORDS)
    if (words_after != words_before or peer.info() != first
            or peer.connection_snapshot() != before
            or not peer.connection_is_pinned(before[0])):
        raise ObservationRejected('torn or changed GT3 transition observation')
    if not menu['consistent']:
        raise ObservationRejected('changing candidate page record')
    fields = dict(zip((name for name, _ in WATCHES), menu['watches']))
    return {
        'candidate_page_name': menu['name'],
        'page_exited': menu['exited'],
        'page_decided': menu['decided'],
        'page_layout': menu['layout'],
        'page_owner': menu['owner'],
        'native_watches': fields,
        'pinned_epoch': before[0],
        'pid': before[1],
        'page_active_proven': False,
        'entrypoint_executed_proven': False,
        'safe_live_patch_proven': False,
    }


class TransitionTimeline:
    """Classify stable candidate page observations, never infer CPU PC."""
    def __init__(self):
        self.last = None
        self.streak = 0
        self.reported_page = None
        self.last_driver = None

    def update(self, sample):
        if (type(sample) is not dict or type(sample.get('candidate_page_name')) is not str
                or 'native_watches' not in sample):
            raise ObservationRejected('malformed original transition sample')
        page = sample['candidate_page_name']
        events = []
        if page == self.last:
            self.streak += 1
        else:
            self.last, self.streak = page, 1
        if self.streak >= 2 and self.reported_page != page:
            self.reported_page = page
            events.append({
                'kind': 'stable_candidate_page',
                'name': page,
                'recognized_page': page in KNOWN_PAGES,
                'interpretation': 'read-only candidate, not proof of active page or CPU execution',
            })
        driver = sample['native_watches'].get('driver_pointer')
        if self.last_driver is None:
            self.last_driver = driver
        elif driver != self.last_driver:
            events.append({'kind': 'driver_pointer_changed',
                           'previous': self.last_driver, 'current': driver})
            self.last_driver = driver
        return events


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sockets', nargs='+', type=Path,
                        help='1..8 owned and separate Linux PINE Unix sockets')
    parser.add_argument('--seconds', type=float, default=90)
    parser.add_argument('--interval', type=float, default=0.15)
    args = parser.parse_args(argv)
    if (not 1 <= len(args.sockets) <= 8
            or len(set(args.sockets)) != len(args.sockets)
            or not 0 < args.seconds <= 300 or not 0.05 <= args.interval <= 2
            or any(not p.is_socket() for p in args.sockets)):
        parser.error('1..8 distinct live local PINE sockets, 0<seconds<=300, 0.05<=interval<=2 required')
    peers = [Pine(str(path.resolve())) for path in args.sockets]
    try:
        timelines = [TransitionTimeline() for _ in peers]
        for peer in peers:
            peer.info()  # explicitly open before pinning the generation
            identity = peer.connection_snapshot()
            if identity is None or not identity[1]:
                raise ObservationRejected('local peer process identity not available')
            peer.pin_connection(identity[0])
        start = time.monotonic()
        while time.monotonic() - start < args.seconds:
            for i, peer in enumerate(peers):
                sample = read_transition_sample(peer)
                for event in timelines[i].update(sample):
                    print(json.dumps({'t': round(time.monotonic()-start,3),
                                      'peer': i, 'event': event,
                                      'native_watches': sample['native_watches'],
                                      'page_exited': sample['page_exited'],
                                      'page_layout': sample['page_layout']}), flush=True)
            time.sleep(args.interval)
    except (OSError, EOFError, RuntimeError, ValueError) as exc:
        print(json.dumps({'rejected':str(exc),'guest_memory_writes':0}), flush=True)
        return 2
    finally:
        for peer in peers:
            peer.close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
