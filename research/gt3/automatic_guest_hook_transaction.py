"""Reconstructed GT3 guest-owned late-PFIM hook installer package.

Research-only executable candidate, not the lost historical binary. Neither
build() nor importing this module writes guest memory. The staging caller must
own disposable stock PCSX2 processes and perform its own readback checks.
"""
import hashlib

from research.gt3.automatic_install_contract import (
    ADAPTER_BASE, HEAP_BASE, EARLY_BIND, STATUS_ADDR, ADAPTER_DIGEST)
from research.gt3.automatic_transaction_candidate import ENTRY, READY, build_candidate
from research.gt3.build_guest import Arena, load_segment
from research.gt3.managed_install import build_late_guest

READY_ADDR = READY
FULL_CANDIDATE_DIGEST = 'd8b4d43029b11f30d64aa49b0f309344aa0c988ad45fb9ab503aced00e79baee'


def build():
    """Compile the verified 2468-byte candidate, preserving 13 original sites."""
    if READY_ADDR != STATUS_ADDR - 4 or ADAPTER_BASE + 0x8000 != HEAP_BASE:
        raise ValueError('guest arena and status mismatch')
    arena = Arena(ADAPTER_BASE, 0x8000)
    _, original_adapter = load_segment(build_late_guest(arena), arena)
    if (len(original_adapter) != 1792 or
            hashlib.sha256(original_adapter).hexdigest() != ADAPTER_DIGEST or
            ADAPTER_BASE + len(original_adapter) != ENTRY):
        raise ValueError('base adapter differs from archived verified bytes')
    candidate = build_candidate()
    hooks = tuple(candidate['hooks'])
    code = original_adapter + candidate['code']
    if (candidate['entry'] != ENTRY or candidate['ready_address'] != READY_ADDR or
            candidate['status_address'] != STATUS_ADDR or len(hooks) != 13 or
            len(code) != 2468 or ADAPTER_BASE + len(code) >= READY_ADDR):
        raise ValueError('linked guest installer layout changed')
    digest = hashlib.sha256(code).hexdigest()
    if digest != FULL_CANDIDATE_DIGEST:
        raise ValueError('candidate full payload digest changed')
    if len({a for a, _, _ in hooks}) != len(hooks) or EARLY_BIND in {a for a, _, _ in hooks}:
        raise ValueError('duplicate or already-executed guest site')
    return {'code': code, 'hooks': hooks, 'installer': ENTRY,
            'code_sha256': digest, 'safe_for_production': False}
