# SPDX-License-Identifier: GPL-3.0-only
"""Redacted offline analysis of PCSX2x6 ACUART verbose logs.

Never logs font bitmap bytes, player text, magnetic contents or wire packets.
No guest or emulator attachment, memory access or modification.
"""
import argparse
import collections
import functools
import json
import re
from pathlib import Path

EVENT = re.compile(r'\[\s*([0-9]+(?:\.[0-9]+)?)\]\s+ACUART:(TX:([0-9a-fA-F]{2})|Read16\s+([0-9a-fA-F]{3}))')


def analyze(lines):
    reads=collections.Counter()
    tx=bytearray()
    bursts=[]
    first_tx=last_tx=None
    for line in lines:
        match=EVENT.search(line)
        if match is None:
            continue
        t, _, byte_hex, reg_hex=match.groups()
        if reg_hex is not None:
            reg=int(reg_hex,16)
            reads[f'0x{reg:03x}']+=1
            if reg == 0x00a:
                bursts.append(0)
        else:
            if first_tx is None:
                first_tx=float(t)
            last_tx=float(t)
            tx.append(int(byte_hex,16))
            if bursts:
                bursts[-1]+=1

    counts=collections.Counter()
    cursor=0
    framing_error=False
    bad_crc=0
    while cursor<len(tx):
        if tx[cursor] == 0x05:
            counts['ENQ']+=1
            cursor+=1
            continue
        if tx[cursor] != 0x02:
            framing_error=True
            break
        if cursor+1>=len(tx):
            break
        size=tx[cursor+1]+2
        if not 8<=size<=256:
            framing_error=True
            break
        if cursor+size>len(tx):
            break
        packet=tx[cursor:cursor+size]
        if packet[-2]!=3 or functools.reduce(lambda a,b:a^b,packet[1:],0):
            bad_crc+=1
            framing_error=True
            break
        counts[f'0x{packet[2]:02x}']+=1
        cursor+=size
    tail=tx[cursor:]
    incomplete=None
    if tail:
        expected=tail[1]+2 if len(tail)>1 and tail[0]==2 else None
        incomplete={
            'bytes_emitted':len(tail),
            'expected_bytes':expected,
            'command':f'0x{tail[2]:02x}' if len(tail)>2 and tail[0]==2 else None,
            'font_slot':tail[6] if len(tail)>6 and tail[0]==2 and tail[2]==0x7a else None,
            'incomplete':expected is not None and len(tail)<expected,
        }
    return {
        'hardware_uart_tx_bytes':len(tx),
        'hardware_uart_first_tx_sec':first_tx,
        'hardware_uart_last_tx_sec':last_tx,
        'uart_register_reads':dict(sorted(reads.items())),
        'iir_reads_0x004':reads['0x004'],
        'lsr_reads_0x00a':reads['0x00a'],
        'ier_reads_0x002':reads['0x002'],
        'transmit_bursts':len(bursts),
        'burst_length_histogram':dict(sorted(collections.Counter(bursts).items())),
        'completed_outbound':dict(sorted(counts.items())),
        'trailing_partial_frame':incomplete,
        'framing_error':framing_error,
        'checksum_errors':bad_crc,
        'missing_uart_isr_signature':bool(tx and not reads['0x004']),
    }


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('emulog',type=Path)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args(argv)
    with args.emulog.open(encoding='utf-8',errors='replace') as stream:
        result=analyze(stream)
    summary=json.dumps(result,indent=2,sort_keys=True)+'\n'
    if args.output:
        args.output.write_text(summary,encoding='utf-8')
    print(summary,end='')
    return 0


if __name__=='__main__':
    raise SystemExit(main())
