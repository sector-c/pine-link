"""Read-only stock GT3 US 1.10 original-code preflight over local PINE.

A valid game ID may be published *before* the GT3 EE image is initialized.
This command waits for exact original instructions and never writes memory.
It does not authorize hooks, allocation, installation or memory release.
"""
import argparse
import json
from pathlib import Path
import time

from research.gt3.hook_audit import AuditRejected, THREAD_SYSCALL_ANCHORS, _original_word

IDENTITY = ('pbpx-95503', '8aa991b0', '1.10')


def targets(plan):
    changes = plan.get('changes', ())
    if type(changes) is not list or len(changes) != 17:
        raise AuditRejected('expected 17 native patch plan entries')
    result = {}
    for item in changes:
        address = _original_word(item, 'address')
        if address in result:
            raise AuditRejected('duplicate original-code address')
        result[address] = _original_word(item, 'original')
    for address, word in THREAD_SYSCALL_ANCHORS.items():
        if address in result:
            raise AuditRejected('overlapping syscall anchor')
        result[address] = word
    return result


def once(pine, expected):
    identity, vm_state = pine.info()
    if tuple(identity) != IDENTITY:
        raise AuditRejected('unsupported game identity or revision')
    if vm_state != 0:
        return False
    addresses = tuple(expected)
    first = tuple(pine.read(address) for address in addresses)
    second = tuple(pine.read(address) for address in addresses)
    return all(a == b == expected[addr]
               for addr, a, b in zip(addresses, first, second))


def wait_for_original_code(pine, expected, deadline, sleep=time.sleep, clock=time.monotonic):
    # No writes, even when a valid identity appears before the EE code loads.
    while clock() < deadline:
        try:
            if once(pine, expected):
                return True
        except (OSError, EOFError, RuntimeError, ValueError) as exc:
            if isinstance(exc, AuditRejected):
                raise
        sleep(0.25)
    return False


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sockets', nargs='+', help='1..8 distinct local Unix PINE sockets')
    parser.add_argument('--seconds', type=float, default=60.0)
    args = parser.parse_args(argv)
    if len(args.sockets) > 8 or len(set(args.sockets)) != len(args.sockets) or not 0 < args.seconds <= 180:
        parser.error('1..8 distinct endpoints and timeout 0..180 seconds required')
    paths = [Path(x).resolve() for x in args.sockets]
    if any(not path.is_socket() for path in paths):
        parser.error('each endpoint must be an existing local Unix socket')
    from pine_sol import Pine
    plan = json.loads(Path(__file__).with_name('native-patch-plan.json').read_text())
    expected = targets(plan)
    try:
        for path in paths:
            pine = Pine(path)
            try:
                ready = wait_for_original_code(pine, expected, time.monotonic() + args.seconds)
            finally:
                pine.close()
            print(json.dumps({'socket': str(path), 'original_instruction_anchors': len(expected),
                              'original_code_verified': ready, 'wrote_memory': False,
                              'installation_allowed': False}), flush=True)
            if not ready:
                return 2
    except (OSError, EOFError, ValueError, RuntimeError) as exc:
        print(json.dumps({'rejected': str(exc), 'wrote_memory': False,
                          'installation_allowed': False}), flush=True)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
