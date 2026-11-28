"""Read-only menu diagnostics for the previously qualified original GT3 revision.

Use only on an already owned, pinned local emulator connection. The candidate
page record is not a proven live object lifetime or a topology admission gate.
"""
from research.gt3.observe_stock import EXPECTED_IDENTITY, WATCHES

# The candidate used in the recorded PH-06 linked-menu observations.
_PAGE = 0x1fc6b84 - 0xa20


def sample_menu(peer):
    connection = peer.connection_snapshot()
    if (connection is None or not connection[1]
            or not peer.connection_is_pinned(connection[0])):
        raise ValueError('owned pinned local connection required')
    before = peer.info()
    if before[0] != EXPECTED_IDENTITY or before[1] not in (0, 1):
        raise ValueError('unsupported original GT3 revision or VM status')

    def read_page():
        raw = peer.block(_PAGE + 0xa20, 64)
        if len(raw) != 64 or b'\0' not in raw:
            raise ValueError('invalid page record')
        name = raw.split(b'\0', 1)[0].decode('ascii')
        flags = peer.words((_PAGE, _PAGE+4, _PAGE+0x1dc, _PAGE+0xa14))
        return name, flags

    first = read_page()
    watches = peer.words(a for _, a in WATCHES)
    last = read_page()
    after = peer.info()
    if (peer.connection_snapshot() != connection
            or not peer.connection_is_pinned(connection[0])):
        raise ValueError('connection changed during observation')
    name, (exited, decided, layout, owner) = first
    return dict(info=before, consistent=first == last and before == after,
                name=name, exited=exited, decided=decided, layout=layout,
                owner=owner, watches=watches)
