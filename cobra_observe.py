"""Read-only Cobra startup/TX observation on an existing local PINE endpoint."""
import argparse
from dataclasses import asdict
import json
import math
import time

from arcade_profiles import identify
from engines.cobra_native_diagnostics import sample_native_init
from engines.cobra_tx_observe import sample_tx


def observe(client, samples, interval, emit=print, sleep=time.sleep):
    if not isinstance(samples, int) or not 1 <= samples <= 100000:
        raise ValueError('samples must be between 1 and 100000')
    if not math.isfinite(interval) or not 0 <= interval <= 60:
        raise ValueError('interval must be between 0 and 60 seconds')
    profile = identify(client)
    accepted = 0
    for i in range(samples):
        native = sample_native_init(client, profile)
        tx = sample_tx(client, profile)
        accepted += tx is not None
        emit(json.dumps({'sample': i + 1, 'revision': profile.id,
                         'native': asdict(native), 'native_state': native.state,
                         'tx': asdict(tx) if tx is not None else None}))
        if i + 1 < samples:
            sleep(interval)
    emit(json.dumps({'revision': profile.id, 'samples': samples,
                     'tx_consistent': accepted, 'tx_rejected': samples - accepted,
                     'qualification': 'read-only; not delivery or readiness'}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('endpoint', help='localhost TCP port or local Unix socket path')
    parser.add_argument('--samples', type=int, default=100)
    parser.add_argument('--interval', type=float, default=0.05)
    args = parser.parse_args()
    from pine_go import Pine
    client = Pine(args.endpoint)
    try:
        observe(client, args.samples, args.interval)
    finally:
        client.close()


if __name__ == '__main__':
    main()
