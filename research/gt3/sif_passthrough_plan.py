"""Strict bridge from MACHINE-VERIFIED SIF pass-through ELF to paused hook transaction.

This report is OFFLINE ONLY. It never writes a guest, creates an allocation,
validates JIT coherence, or authorizes production installation. It preserves
the distinction between 11 instrumented sites and the sites actually reached.
"""
import argparse
import json
from pathlib import Path
from research.gt3.hook_transaction import checked_sites
from research.gt3.sif_passthrough import manifest as audited_manifest


def manifest(raw, plan):
    verified = audited_manifest(raw, plan)  # checks exact actual MIPS words
    rows = []
    for row in verified['hooks']:
        rows.append({
            'address': row['address'],
            'original': row['original'],
            'proposed': row['proposed'],
            'symbol': row['reason'],
            'landing': row['landing'],
            'counter': row['counter'],
        })
    checked_sites(rows)
    return {
        'scope': 'MIPS-verified 11-site pass-through; never a production installer',
        'base': verified['native_arena_base'],
        'site_count': len(rows),
        'sites': rows,
        'safe_to_install': False,
        'observed_live_site_count': 0,
        'jit_coherency_proven': False,
        'ownership_proven_by_elf': False,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('elf', type=Path)
    p.add_argument('--plan', type=Path,
                   default=Path(__file__).with_name('native-patch-plan.json'))
    a = p.parse_args()
    print(json.dumps(manifest(a.elf.read_bytes(),
                              json.loads(a.plan.read_text())), indent=2))


if __name__ == '__main__':
    main()
