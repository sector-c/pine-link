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
from research.gt3.iop_live_probe.da09_debug_snapshot import read_snapshot
from engines.ee_rpc_relay import PFIM, PFIS


def run(media, guids, *, seconds=180.0, interval=0.001,
        report_interval=5.0, transport_timeout=20.0,
        coalesce_observed_key=False, key_refresh_seconds=None,
        include_debug_spools=False,
        clock=time.monotonic, sleep=time.sleep, report=print):
    if (not 0 < seconds <= 3600 or not 0 < interval <= .05
            or not 0 < report_interval <= 60
            or type(include_debug_spools) is not bool):
        raise ValueError('bounded relay duration, poll intervals and debug opt-in required')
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
                fault = {'type':'fault', 'fault':with_session.fault,
                         'connected':[b.state for b in with_session.bridges],
                         'requests':[dict(c) for c in counts],
                         'host_ack_age_ms':[round((clock()-w[3])*1000,1)
                                            if w else None for w in with_session.wait_ack],
                         'urgent_replies':[len(q) for q in with_session.urgent]}
                if include_debug_spools:
                    fault['iop_debug'] = [read_snapshot(p) for p in media]
                report(json.dumps(fault,sort_keys=True))
                return 2
            now=clock()
            if now>=next_report:
                report(json.dumps({'type':'status','elapsed_s':round(now-started,2),
                    'connected':[b.state for b in with_session.bridges],
                    'requests':[{'pfim':c['pfim'],'pfis':c['pfis']} for c in counts],
                    'queued_callbacks':[len(q) for q in with_session.outbox],
                    'awaiting_transport_ack':[x is not None for x in with_session.wait_ack],
                    'host_ack_age_ms':[round((now-w[3])*1000,1) if w else None
                                       for w in with_session.wait_ack],
                    'urgent_replies':[len(q) for q in with_session.urgent],
                    'bus_pending_pfis':[p.pending is not None
                                        for p in with_session.bus.peers],
                    'bus_generation':with_session.bus.generation,
                    'stale_callbacks_discarded':with_session.stale_callbacks_discarded,
                    'key_forwarded':with_session.key_policy.forwarded
                                     if with_session.key_policy else None,
                    'key_coalesced':with_session.key_policy.coalesced
                                     if with_session.key_policy else None,
                    **({'iop_debug':[read_snapshot(p) for p in media]}
                       if include_debug_spools else {})},sort_keys=True))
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
    p.add_argument('--report-ms',type=float,default=500,
                   help='status sampling interval (default 500ms for the WaitOther barrier)')
    p.add_argument('--include-debug-spools',action='store_true',
                   help='read optional precreated PINEGT3.DBG files; never changes the guest')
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
                   key_refresh_seconds=args.key_refresh_seconds,
                   report_interval=args.report_ms/1000,
                   include_debug_spools=args.include_debug_spools)
    except (ValueError,OSError) as exc:
        p.error(str(exc))


if __name__=='__main__':
    raise SystemExit(main())
