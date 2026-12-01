"""Decode the opt-in 128-byte native DA09 SIF queue diagnostic spool.

This diagnoses the exact boundary between an EE SIF packet being sent and
the original IOP PFIM callback entering its handler. It does not send,
patch, or inject any game data. Only parse PINEGT3.DBG from an isolated
research profile, never user data or an original game image.
"""
import argparse
import json
from pathlib import Path
import struct

_SIGNATURE=(0x47443347,0x31474244)
_TRAILER=0x21474451
_WORDS=32


def decode(data):
    if len(data)<_WORDS*4:
        raise ValueError('requires 128-byte DA09 SIF queue diagnostic')
    b=struct.unpack_from('<32I',data)
    if b[:2]!=_SIGNATURE or b[15]!=0x12345678 or b[31]!=_TRAILER:
        raise ValueError('invalid DA09 queue diagnostic signature or version')
    count=b[2]
    registered=b[24]==0x4D494650 and b[25]!=0 and b[26]!=0
    queued=b[19]!=0
    dispatched=b[27]!=0 or count>0
    return {
        'pfim_callbacks':count,'pfis_callbacks':b[3],
        'pfim_failures':b[4],'pfis_failures':b[5],
        'original_status_delivered':bool(b[11]),
        'hostfs_connected':bool(b[14]),
        'host_worker_alive':bool(b[13]),
        'native_pfim_service_registered':registered,
        'native_pfim_thread_id':b[16],
        'native_pfim_queue_active':bool(b[17]),
        'native_pfim_queue_has_pending_request':queued,
        'native_pfim_queue_start':hex(b[19]),
        'native_pfim_server_client':hex(b[27]),
        'native_pfim_server_packet':hex(b[28]),
        'native_pfim_server_selector':hex(b[29]),
        'native_pfim_called':dispatched,
        'phase':(
            'missing-native-pfim-service' if not registered else
            'pfim-handler-entered' if count else
            'sif-request-queued-not-entered' if queued else
            'sif-dispatched-handler-not-entered' if b[27] else
            'awaiting-first-ee-pfim-request'
        ),
    }


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('diagnostics',nargs='+',type=Path)
    args=parser.parse_args(argv)
    for p in args.diagnostics:
        try:
            print(json.dumps({'file':str(p),**decode(p.read_bytes())},sort_keys=True))
        except (OSError, ValueError) as exc:
            parser.error('%s: %s' % (p,exc))


if __name__=='__main__':
    main()
