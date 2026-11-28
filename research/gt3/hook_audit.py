"""Read-only GT3 US 1.10 original-core and experimental RPC hook audit.

This utility NEVER connects to an emulator or writes game memory. It checks a
locally provided original CORE.GT3 against the existing research manifest,
including non-GT3 native SIF users which the experimental design must NOT
intercept. It is a preflight gate, not installation authorization.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import zlib

ORIGINAL_IMAGE_BASE = 0x00100000
ORIGINAL_IMAGE_BYTES = 0x2531E3
ORIGINAL_ENTRY = 0x00100008
MAX_INFLATED_CORE = 5 * 1024 * 1024
RPC_TARGETS = {
    'rpc_call': 0x00288B68,
    'rpc_check': 0x00288D58,
    'native_bind': 0x0026E530,
}
REASON_TARGET = {
    'rpc_call': 'rpc_call',
    'rpc_check': 'rpc_check',
    'start native callback worker after binding': 'native_bind',
}
# Distinct services outside the GT3 i.LINK driver also use the SIF RPC API.
# A global replacement is forbidden; every target must retain its scoped JAL.
EXPECTED_SCOPED = {'rpc_call': 7, 'rpc_check': 4}
# Confirm the original EE kernel syscall veneers by machine code, not guesses.
THREAD_SYSCALL_ANCHORS = {
    0x00285A60: 0x24030020,  # CreateThread
    0x00285A70: 0x24030021,  # DeleteThread
    0x00285A80: 0x24030022,  # StartThread
    0x00285A90: 0x24030023,  # ExitThread
    0x00285AA0: 0x24030024,  # ExitDeleteThread
    0x00269C4C: 0x0C09B8C4,  # GT3 helper calls 0x0026E310
    0x00269C6C: 0x0C0A16A0,  # GT3 helper calls StartThread
}


class AuditRejected(ValueError):
    """The original image or patch manifest does not match the researched revision."""


def _require(ok, message):
    if not ok:
        raise AuditRejected(message)


def _word(image, address):
    start = address - ORIGINAL_IMAGE_BASE
    _require(start % 4 == 0 and 0 <= start <= len(image) - 4,
             f'word 0x{address:08x} outside verified EE image')
    return struct.unpack_from('<I', image, start)[0]


def _original_word(entry, key):
    value = entry.get(key)
    _require(isinstance(value, str) and value.startswith('0x')
             and len(value) <= 10 and len(value) > 2, f'invalid {key}')
    try:
        result = int(value, 16)
    except ValueError as exc:
        raise AuditRejected(f'invalid {key}') from exc
    _require(0 <= result <= 0xFFFFFFFF, f'invalid {key}')
    return result


def _jal(destination, instruction_address):
    _require(type(destination) is int and type(instruction_address) is int
             and destination % 4 == 0 and instruction_address % 4 == 0,
             'unaligned MIPS JAL')
    _require((destination & 0xF0000000) == ((instruction_address + 4) & 0xF0000000),
             'MIPS JAL target outside 256 MiB region')
    return 0x0C000000 | ((destination >> 2) & 0x03FFFFFF)


def load_original_core(path, expected_sha256):
    """Decode a private signed GT3 container; returns its original EE image."""
    raw = Path(path).read_bytes()
    _require(hashlib.sha256(raw).hexdigest() == expected_sha256,
             'CORE.GT3 SHA-256 mismatch; do not use a modified or foreign core')
    _require(len(raw) >= 7, 'truncated CORE.GT3')
    flags, inflated_size = struct.unpack_from('<HI', raw)
    _require(flags == 0x0101 and 0 < inflated_size <= MAX_INFLATED_CORE,
             'unexpected CORE.GT3 header or inflated size')
    inflater = zlib.decompressobj(-15)
    body = inflater.decompress(raw[6:], MAX_INFLATED_CORE + 1)
    _require(len(body) == inflated_size and inflater.eof and not inflater.unconsumed_tail,
             'incomplete or oversized GT3 compressed content')
    pos = 0
    key = []
    for _ in range(2):
        _require(pos + 2 <= len(body), 'truncated GT3 signature')
        key_length = struct.unpack_from('<H', body, pos)[0]
        pos += 2
        _require(key_length > 0 and pos + key_length <= len(body), 'invalid GT3 signature key')
        key.append(int.from_bytes(body[pos:pos + key_length], 'big'))
        pos += key_length
    payload = body[pos:]
    _require(pow(key[1], 66001, key[0]) == int.from_bytes(hashlib.sha512(payload).digest(), 'big'),
             'GT3 embedded signature mismatch')
    _require(len(payload) >= 16, 'truncated EE header')
    count, entry, base, size = struct.unpack_from('<4I', payload)
    _require((count, entry, base, size) == (1, ORIGINAL_ENTRY, ORIGINAL_IMAGE_BASE, ORIGINAL_IMAGE_BYTES)
             and len(payload) == size + 16, 'unexpected GT3 executable segment')
    return payload[16:]


def audit(image, plan):
    _require(type(plan) is dict and type(plan.get('changes')) is list,
             'invalid patch plan')
    _require(len(image) == ORIGINAL_IMAGE_BYTES, 'not the original decoded GT3 image')
    for address, expected in THREAD_SYSCALL_ANCHORS.items():
        _require(_word(image, address) == expected,
                 f'original GT3 thread wrapper mismatch at 0x{address:08x}')
    checks = set()
    scoped = {'rpc_call': [], 'rpc_check': []}
    for entry in plan['changes']:
        _require(type(entry) is dict, 'invalid patch entry')
        address = _original_word(entry, 'address')
        original = _original_word(entry, 'original')
        replacement = _original_word(entry, 'replacement')
        reason = entry.get('reason')
        _require(address not in checks, f'duplicate patch address 0x{address:08x}')
        checks.add(address)
        _require(_word(image, address) == original,
                 f'original instruction mismatch at 0x{address:08x}')
        if reason in REASON_TARGET:
            target = REASON_TARGET[reason]
            _require(original == _jal(RPC_TARGETS[target], address),
                     f'nonmatching native call at 0x{address:08x}')
            if reason in scoped:
                _require(0x0026E800 <= address < 0x0026ED00,
                         f'out-of-driver SIF hook at 0x{address:08x}')
                scoped[reason].append(address)
        else:
            _require(reason in {
                'kernel heap start hi', 'kernel heap start lo', 'pdistd heap start',
                'native callback ignore hi', 'native callback ignore lo'
            }, f'unsupported patch reason: {reason!r}')
        _require(original != replacement, f'no-op replacement at 0x{address:08x}')
    _require(len(checks) == 17, 'expected 17 original-code experiment changes')
    for reason, count in EXPECTED_SCOPED.items():
        _require(len(scoped[reason]) == count, f'incomplete {reason} call-site set')
    totals = {}
    for reason in EXPECTED_SCOPED:
        word = _jal(RPC_TARGETS[reason], 0x0026E8F0)
        totals[reason] = sum(_word(image, ORIGINAL_IMAGE_BASE + i) == word
                             for i in range(0, len(image) - 3, 4))
        _require(totals[reason] > len(scoped[reason]),
                 f'missing non-driver SIF call sites for {reason}')
    return {
        'scope': 'original US 1.10 static audit ONLY; no guest writes or installer',
        'original_changes_verified': len(checks),
        'driver_scoped_calls': {k: len(v) for k, v in scoped.items()},
        'whole_core_sif_calls': totals,
        'other_sif_calls_must_remain_original': {
            k: totals[k] - len(scoped[k]) for k in scoped},
        'thread_syscall_anchors_verified': len(THREAD_SYSCALL_ANCHORS),
        'safe_to_install': False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('core', type=Path, help='private original CORE.GT3, never committed')
    parser.add_argument('--plan', type=Path, default=Path(__file__).with_name('native-patch-plan.json'))
    args = parser.parse_args(argv)
    try:
        plan = json.loads(args.plan.read_text())
        image = load_original_core(args.core, plan['original_sha256'])
        report = audit(image, plan)
    except (OSError, KeyError, ValueError, zlib.error) as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
