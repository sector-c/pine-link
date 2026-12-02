#!/usr/bin/env python3
"""Read-only Cobra 0x7C font-use audit of a completed print-job snapshot.

Usage: python tools/analyze_sanwa_print_job.py card.1.print.json
No print text or player identifiers are logged by default. Reports candidate
resident bank by code class, not an experimentally proven printer selection.
"""
# SPDX-License-Identifier: GPL-3.0-only
import argparse
from collections import Counter
import json
from pathlib import Path


def audit_pass(entry):
    if not isinstance(entry,dict):
        raise ValueError('invalid pass')
    data=entry.get('data')
    if not isinstance(data,list) or len(data)>4096 or any(type(v)!=int or not 0<=v<=255 for v in data):
        raise ValueError('invalid data')
    data=bytes(data)
    stats=Counter()
    height=1
    width=1
    i=0
    text=[]
    while i<len(data):
        code=data[i];i+=1
        if code==0x0d:
            stats['carriage_return']+=1
            text.append('\n')
        elif code==0x11:
            height=2
            stats['height_double_mode']+=1
        elif code==0x14:
            height=width=1
            stats['normal_mode']+=1
        elif code==0x1b:
            if i>=len(data):raise ValueError('truncated ESC')
            sub=data[i];i+=1
            if sub==0x67:
                if i>=len(data):raise ValueError('truncated ESC g')
                stats['custom_uploaded_slot_refs']+=1
                i+=1
                text.append('[custom]')
            elif sub==0x73:
                if i+2>len(data):raise ValueError('truncated ESC s')
                y,x=data[i:i+2];i+=2
                stats['scale_commands']+=1
                if not 0x31<=x<=0x34 or not 0x31<=y<=0x34:
                    raise ValueError('invalid ESC s scale')
                height=y-0x30;width=x-0x30
            else:raise ValueError('unknown ESC')
        elif code==0 and i==len(data):
            pass
        elif code <0x20:
            raise ValueError('unrecognized control')
        else:
            if 0x20<=code<=0x7e or 0xa1<=code<=0xdf:
                raw=bytes((code,))
            elif 0x81<=code<=0x9f or 0xe0<=code<=0xfc:
                if i>=len(data):raise ValueError('truncated Shift-JIS')
                raw=bytes((code,data[i]));i+=1
            else:raise ValueError('unknown lead byte')
            char=raw.decode('shift_jis')
            text.append(char)
            if char==' ':
                stats['spaces']+=1
            elif char.isascii() and char.isalnum():
                stats['narrow_latin_bank_candidates']+=1
                if height>1:stats['height_scaled_ascii']+=1
            elif len(raw)==2 and char.isascii():
                stats['wide_latin_candidates']+=1
            elif 0xff10<=ord(char)<=0xff5a:
                stats['wide_latin_bank_candidates']+=1
            elif 0xff61<=ord(char)<=0xff9f:
                stats['halfwidth_katakana']+=1
            elif len(raw)==2:
                stats['japanese_or_other_fullwidth']+=1
            else:
                stats['other_ascii_or_symbols']+=1
    raw=entry.get('printConditionsRaw')
    if raw is not None and (not isinstance(raw,list) or len(raw)>64 or any(type(v)!=int or not 0<=v<=255 for v in raw)):
        raise ValueError('invalid print conditions')
    return {'mode':entry.get('mode'), 'bufferControl':entry.get('bufferControl'),
            'offset':entry.get('offset'),
            'printConditionsRaw': bytes(raw).hex(' ') if raw is not None else None,
            'counts':dict(sorted(stats.items())), 'text':''.join(text)}


def audit(record,*,show_text=False):
    if not isinstance(record,dict) or record.get('schema')!='cta-print-job-v2':
        raise ValueError('unsupported print job')
    passes=record.get('passes')
    if not isinstance(passes,list) or len(passes)>64:
        raise ValueError('invalid passes')
    result={'schema':'sanwa-print-font-audit-v1', 'pass_count':len(passes), 'passes':[]}
    for entry in passes:
        item=audit_pass(entry)
        if not show_text:item.pop('text')
        result['passes'].append(item)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('job',type=Path,help='Captured card.*.print.json')
    parser.add_argument('--show-text',action='store_true',help='Reveal potentially private printed card text')
    args=parser.parse_args()
    if args.job.stat().st_size>1048576:raise ValueError('print job too large')
    result=audit(json.loads(args.job.read_text()),show_text=args.show_text)
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
