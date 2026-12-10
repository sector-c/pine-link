"""Experimental two-cabinet run of the native RRV link (Linux test bed).

usage: python -m research.rrv.live_pair ENDPOINT_A ENDPOINT_B [SECONDS]

Both emulators must run a START staged by rrv_native.stage(). Start order
does not matter: the games boot and run single until this attaches, and
this waits for both staged regions. Ctrl+C stops; the games drop back to
single play on their own (RRV's 300-update loss timeout).
"""
import json
import sys
import time

from pine_sol import Pine
from research.rrv.rrv_native import A, Cabinet, Router, H_SENDS, H_RECVS, H_WAITS, H_DROPS, H_CALLS

TRANSPORT = 0x01F2FF60  # RRV3 Ver. A transport block (state at +0x10), for samples only


def wait_region(p, deadline):
    while time.monotonic() < deadline:
        try:
            if p.words((A + 0xC0000,))[0] == 0x49565252:
                return
        except Exception:
            pass
        time.sleep(.1)
    raise RuntimeError('staged region not seen')


def main(argv):
    a, b = argv[0], argv[1]
    seconds = float(argv[2]) if len(argv) > 2 else None
    pines = [Pine(a), Pine(b)]
    deadline = time.monotonic() + 120
    for p in pines:
        wait_region(p, deadline)
    router = Router(Cabinet(p, i) for i, p in enumerate(pines))
    router.attach()
    print(json.dumps(dict(event='attached')), flush=True)
    start = last = time.monotonic()
    try:
        while seconds is None or time.monotonic() - start < seconds:
            router.tick()
            now = time.monotonic()
            if now - last >= 1:
                last = now
                for c in router.cabs:
                    c.check_code()
                guest = []
                for c, p in zip(router.cabs, pines):
                    h = c.header()
                    state, rxc = p.words((A + TRANSPORT + 0x10, A + TRANSPORT + 0x14))
                    guest.append(dict(calls=h[H_CALLS], sends=h[H_SENDS], drops=h[H_DROPS], recvs=h[H_RECVS],
                                      waits=h[H_WAITS], link_state=state, rx_count=rxc))
                print(json.dumps(dict(event='sample', t=round(now - start, 1), host=router.stats(), guest=guest)), flush=True)
            time.sleep(.001)
    except KeyboardInterrupt:
        pass
    print(json.dumps(dict(event='stop', host=router.stats())), flush=True)


if __name__ == '__main__':
    main(sys.argv[1:])
