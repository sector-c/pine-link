"""Offline reconstruction of GT3 USA v1.10's automatic installer contract.

The preserved 14-site adapter can be rebuilt. The historical no-pause
installer omitted the already-executed early binding site. This module
recovers that inventory only: no guest installer, patch generation, live
PINE access, cache maintenance, or authorization to execute it.
"""
import argparse
import hashlib
import json
from pathlib import Path

from research.gt3.build_guest import Arena, load_segment
from research.gt3.full_driver_plan import integration_plan
from research.gt3.managed_install import build_late_guest

ADAPTER_BASE = 0x004B2C40
HEAP_BASE = 0x004BAC40
EARLY_BIND = 0x00102AC8
EARLY_BIND_ORIGINAL = 0x0C09B94C
STATUS_ADDR = 0x004B3C3C
HISTORICAL_INSTALLER = 0x004B333C
ADAPTER_DIGEST = 'fbec4403b9ca36e65d0d30b61a916134e5b03624da8dff0ba2d34caaa4b0373a'
HISTORICAL_FULL_DIGEST = '91ad28606d75a623a0a3769404a480e6ef0abf494334d4ce34499e8d47e7d90a'


def derive_inventory(*, builder=build_late_guest):
    """Rebuild the adapter and derive a proposed 13-site *offline* manifest."""
    arena = Arena(ADAPTER_BASE, 0x8000)
    if arena.base + arena.size != HEAP_BASE or STATUS_ADDR != arena.mailbox - 4:
        raise ValueError('incompatible arena layout')
    elf = builder(arena)
    _, code = load_segment(elf, arena)
    digest = hashlib.sha256(code).hexdigest()
    if len(code) != 1792 or digest != ADAPTER_DIGEST:
        raise ValueError('base adapter differs from the preserved aligned build')
    stock = json.loads(Path(__file__).with_name('native-patch-plan.json').read_text())
    plan = integration_plan(elf, stock, worker_entry='late-pfim')
    hooks = plan['hooks']
    early = [h for h in hooks if int(h['address'], 16) == EARLY_BIND]
    if len(early) != 1 or int(early[0]['original'], 16) != EARLY_BIND_ORIGINAL:
        raise ValueError('early binding site does not match original')
    reduced = [h for h in hooks if int(h['address'], 16) != EARLY_BIND]
    if len(reduced) != 13 or len({h['address'] for h in reduced}) != 13:
        raise ValueError('expected exactly thirteen distinct proposed sites')
    return {'scope': 'offline-derived adapter inventory; not recovered installer',
            'adapter_bytes': len(code), 'adapter_sha256': digest,
            'historical_installer_pointer': hex(HISTORICAL_INSTALLER),
            'historical_full_payload_sha256': HISTORICAL_FULL_DIGEST,
            'heap_base': hex(HEAP_BASE), 'status_address': hex(STATUS_ADDR),
            'preserved_early_binding': early[0], 'hooks': reduced,
            'guest_transaction_reconstructed': False,
            'permanent_gate_reconstructed': False, 'safe_to_install': False}


def summarize_stage_evidence(events):
    """Validate archived staging and host admission only, never race finish."""
    staged = [e for e in events if e.get('event') == 'staged']
    attached = [e for e in events if e.get('event') == 'host_attached']
    errors = []
    if len(staged) != 2 or {e.get('index') for e in staged} != {0, 1}:
        errors.append('missing two distinct staging records')
    for e in staged:
        r = e.get('result') or {}
        if (any(r.get(k) is not True for k in ('staged', 'armed', 'core_gate_verified', 'guest_writes_not_yet_executed'))
                or type(r.get('guest_status')) is not int or r['guest_status'] != 0
                or r.get('guest_pointer') != '0x004B333C'
                or r.get('code_sha256') != HISTORICAL_FULL_DIGEST
                or r.get('guest_hook_count') != 13
                or r.get('safe_for_production') is not False):
            errors.append('unexpected historical staging evidence')
    if len(attached) != 1 or attached[0].get('result') != {
            'state': 'active', 'preinstalled_peers': 0, 'cohort_size': 2}:
        errors.append('missing pre-install host attachment evidence')
    if len(staged) == 2 and len(attached) == 1 and any(events.index(e) >= events.index(attached[0]) for e in staged):
        errors.append('host attached before both staging records')
    return {'historical_staging_matches': not errors, 'errors': errors,
            'installer_source_recovered': False, 'safe_to_install': False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--historical-trace', type=Path)
    a = p.parse_args()
    result = derive_inventory()
    if a.historical_trace:
        result['archived_stage_evidence'] = summarize_stage_evidence([
            json.loads(line) for line in a.historical_trace.read_text().splitlines() if line.strip()])
    print(json.dumps(result, indent=2))
    if a.historical_trace and not result['archived_stage_evidence']['historical_staging_matches']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
