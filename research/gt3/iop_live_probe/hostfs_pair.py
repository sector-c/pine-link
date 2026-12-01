"""Research-only two-real-IOP HostFS GT3 relay runner.

Use only after staging two independent original GT3 v1.10 private PCSX2
profiles with a DA09 experimental PDI1394.IRX. This never boots PCSX2,
patches EE memory, modifies the ISO, or claims racing from a handshake.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import time

from adapters.gt3.hostfs_rpc import HostFsRpcSession
from engines.ee_rpc_relay import PFIM, PFIS


def run(media, guids, *, seconds=180.0, interval=0.001,
        report_interval=5.0, transport_timeout=20.0,
        coalesce_observed_key=False, key_refresh_seconds=None,
        clock=time.monotonic, sleep=time.sleep, report=print):
    if not 0 < seconds <= 3600 or not 0 < interval <= .05 or not 0 < report_interval <= 60:
        raise ValueError('bounded relay duration and poll intervals required')
    names={PFIM: 'pfim', PFIS: 'pfis'}
    counts=[Counter() for _ in media]
    with_session=HostFsRpcSession(
        media, guids, timeout=transport_timeout,
        coalesce_observed_key=coalesce_observed_key,
        key_refresh_seconds=key_refresh_seconds)
    # Strictly passive tracing: delegate each original submission unchanged.
    original=with_session.bus.submit

    def observe(i, request_id, service, selector, payload=b''):
        result=original(i, request_id, service, selector, payload)
        counts[i][names.get(service,'other')]+=1
        return result

    with_session.bus.submit=observe
    started=clock()
    next_report=started
    try:
        while clock()-started < seconds:
            if not with_session.tick():
                report(json.dumps({'type':'fault','fault':with_session.fault,
                    'connected':[b.state for b in with_session.bridges],
                    'requests':[dict(c) for c in counts]},sort_keys=True))
                return 2
            now=clock()
            if now>=next_report:
                report(json.dumps({'type':'status','elapsed_s':round(now-started,2),
                    'connected':[b.state for b in with_session.bridges],
                    'requests':[{'pfim':c['pfim'],'pfis':c['pfis']} for c in counts],
                    'queued_callbacks':[len(q) for q in with_session.outbox],
                    'awaiting_transport_ack':[x is not None for x in with_session.wait_ack]},
                    sort_keys=True))
                next_report=now+report_interval
            sleep(interval)
        return 0
    finally:
        with_session.close()


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--media',nargs=2,type=Path,required=True,
                   metavar=('CONSOLE_A_MEDIA','CONSOLE_B_MEDIA'))
    p.add_argument('--guids',nargs=2,default=('PINE0001','PINE0002'),
                   metavar=('A_GUID','B_GUID'))
    p.add_argument('--seconds',type=float,default=180)
    p.add_argument('--poll-ms',type=float,default=1)
    p.add_argument('--transport-timeout',type=float,default=20)
    p.add_argument('--coalesce-observed-key',action='store_true',
                   help='research only: coalesce exact original GT3 key 4002000000000000; all SIF replies still sent')
    p.add_argument('--key-refresh-seconds',type=float,default=None,
                   help='optional key retransmission from a genuine fresh PFIM request')
    args=p.parse_args(argv)
    try:
        guids=tuple(g.encode('ascii') for g in args.guids)
        if len(set(guids))!=2 or any(len(x)!=8 for x in guids):
            p.error('each unique GUID must be exactly eight ASCII bytes')
        return run(args.media,guids,seconds=args.seconds,interval=args.poll_ms/1000,transport_timeout=args.transport_timeout,
                   coalesce_observed_key=args.coalesce_observed_key,
                   key_refresh_seconds=args.key_refresh_seconds)
    except (ValueError,OSError) as exc:
        p.error(str(exc))


if __name__=='__main__':
    raise SystemExit(main())
