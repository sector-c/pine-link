# SPDX-License-Identifier: GPL-3.0-only
"""Read-only PCSX2x6 ACUART TX/RX analyzer for Cobra card reader service tests.

This is a diagnostic. Only real game-side RX proves that the emulator
consumed a reader response; it does not prove card persistence or a UI pass.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

from loco.sanwa import SanwaStream

_BYTES = re.compile(r'ACUART:(TX|RX):([0-9A-Fa-f]{2})(?![0-9A-Fa-f])')


def analyze(lines):
    streams = {'TX': SanwaStream(), 'RX': SanwaStream()}
    by_command = {'TX': Counter(), 'RX': Counter()}
    control = {'TX': Counter(), 'RX': Counter()}
    byte_counts = {'TX': 0, 'RX': 0}
    for line in lines:
        match = _BYTES.search(line)
        if not match:
            continue
        direction, raw = match.groups()
        byte_counts[direction] += 1
        for event in streams[direction].feed(bytes((int(raw, 16),))):
            if event.kind == 'PACKET' and event.packet is not None:
                by_command[direction][f'0x{event.packet.command:02X}'] += 1
            else:
                control[direction][event.kind] += 1
    tx_init = by_command['TX']['0x10']
    rx_init = by_command['RX']['0x10']
    ack = control['RX']['ACK']
    valid_init_exchange = bool(tx_init and rx_init and ack)
    return {
        'tx_bytes': byte_counts['TX'],
        'rx_bytes': byte_counts['RX'],
        'tx_packets_by_command': dict(sorted(by_command['TX'].items())),
        'rx_packets_by_command': dict(sorted(by_command['RX'].items())),
        'tx_controls': dict(sorted(control['TX'].items())),
        'rx_controls': dict(sorted(control['RX'].items())),
        'tx_invalid_frames': streams['TX'].rejected,
        'rx_invalid_frames': streams['RX'].rejected,
        'tx_pending_bytes': streams['TX'].pending,
        'rx_pending_bytes': streams['RX'].pending,
        'initialization_reply_observed': valid_init_exchange,
        'interpretation': ('initialization ACK and matching framed response observed; '
                           'not proof of card read/write success'
                           if valid_init_exchange else
                           'initialization reply not observed; reader link is unqualified'),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('logfile', type=Path, help='original PCSX2x6 emulator log with UARTVerbose=true')
    parser.add_argument('--require-initialization-reply', action='store_true',
                        help='fail unless RX includes both ACK and valid 0x10 response')
    args = parser.parse_args(argv)
    try:
        report = analyze(args.logfile.read_text(encoding='utf-8', errors='replace').splitlines())
    except OSError as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if not args.require_initialization_reply or report['initialization_reply_observed'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
