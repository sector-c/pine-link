"""Disposable GT3 USA 1.10 native allocation / code execution / free proof.

DANGEROUS: temporarily modifies one live guest instruction and an unowned
inactive i.LINK frame buffer. NOT a production installer. Run only on a
disposable, isolated stock PCSX2 VM and original ISO with private BIOS.
On fault, terminate that VM; PINE cannot guarantee atomic guest restoration.

Build guest/native_alloc_probe.S with guest/native_alloc_probe.ld first.
Attach during the original game's early boot/initialization while native malloc
is still called. Research profile must not be running a saved game.
"""
import argparse
import hashlib
import json
from pathlib import Path
import socket
import struct
import time
import threading

CAVE = 0x0049ED40
CAVE_LENGTH = 0x400
EXPECTED_STAGE_SHA256 = 'c2bff35bcc406b6a8f8c9a18c2cbad13416896f740ae7c9d9826a220c520ba5e'
HOOK = 0x0026C3AC
ORIGINAL_HOOK = 0xFFB00000
JUMP = 0x08000000 | ((CAVE >> 2) & 0x03FFFFFF)
PHASE = CAVE + 0x2C0
GAME = ('pbpx-95503', '8aa991b0', '1.10')
ISO_SHA256 = '0946bb943a766d0afe057fbff5aa96132b16a797f3e3edc985a3b6d2f3afee0e'
SIGNATURES = {0x0026C3A8: 0x27BDFFE0, HOOK: ORIGINAL_HOOK,
              0x0026C3B0: 0xFFBF0010, 0x0026C428: 0x27BDFFD0,
              0x0026C380: 0x27BDFFF0}
MARKER_WORDS = (0x3C080049, 0x3508F000, 0x3C09504C, 0x35294132,
                0xAD090008, 0x03E00008, 0)


class ProbeFailure(RuntimeError):
    pass


def verify_iso(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as f:
        while chunk := f.read(8 * 1024 * 1024):
            digest.update(chunk)
    if digest.hexdigest() != ISO_SHA256:
        raise ProbeFailure('original GT3 ISO SHA256 mismatch')
    return digest.hexdigest()


def load_elf(path):
    raw = Path(path).read_bytes()
    if len(raw) < 84 or raw[:6] != b'\x7fELF\x01\x01':
        raise ProbeFailure('invalid little-endian ELF32 probe')
    if struct.unpack_from('<HH', raw, 16) != (2, 8):
        raise ProbeFailure('probe is not executable MIPS')
    entry, offset = struct.unpack_from('<II', raw, 24)
    phsize, phnum = struct.unpack_from('<HH', raw, 42)
    if offset < 52 or phsize != 32 or phnum != 1 or offset + 32 > len(raw):
        raise ProbeFailure('unexpected probe headers')
    kind, fo, va, pa, length, mem, flags, _ = struct.unpack_from('<8I', raw, offset)
    if (kind != 1 or entry != CAVE or va != CAVE or pa != CAVE or
            length != CAVE_LENGTH or mem != length or flags != 5 or
            fo < offset + phsize or fo + length > len(raw)):
        raise ProbeFailure('unexpected probe segment and address')
    segment = raw[fo:fo + length]
    if hashlib.sha256(segment).hexdigest() != EXPECTED_STAGE_SHA256:
        raise ProbeFailure('unrecognized GT3 bootstrap bytes; refusing guest execution')
    if struct.unpack_from('<I', segment, 0)[0] != ORIGINAL_HOOK:
        raise ProbeFailure('probe does not replay the displaced original instruction')
    if struct.unpack_from('<I', segment, 0x2D0)[0] != 0x47543341:
        raise ProbeFailure('probe marker missing')
    return segment


class Pine:
    """One-shot Unix PINE connection: no reconnect/retry after a failure."""
    def __init__(self, path):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(3)
        try:
            self.sock.connect(str(path))
        except BaseException:
            self.sock.close()
            raise
        self.closed = False
        # PINE is a single request/reply stream. Never interleave callers.
        self._io_lock = threading.RLock()

    def call(self, cmd):
        with self._io_lock:
            return self._call_locked(cmd)

    def _call_locked(self, cmd):
        if self.closed:
            raise ProbeFailure('PINE session already closed')
        def recv(n):
            raw = bytearray()
            while len(raw) < n:
                part = self.sock.recv(n - len(raw))
                if not part:
                    raise EOFError('PINE disconnected')
                raw += part
            return bytes(raw)
        try:
            self.sock.sendall(struct.pack('<I', len(cmd) + 4) + cmd)
            n, = struct.unpack('<I', recv(4))
            if not 5 <= n <= 65536:
                raise ProbeFailure('malformed PINE response length')
            result = recv(n - 4)
            if result[0] != 0:
                raise ProbeFailure('PINE command rejected')
            return result[1:]
        except BaseException:
            self.close()
            raise

    def info(self):
        raw = self.call(b'\x0c\x0d\x0e\x0f')
        pos = 0
        fields = []
        for _ in range(3):
            if pos + 4 > len(raw):
                raise ProbeFailure('truncated PINE identity')
            n, = struct.unpack_from('<I', raw, pos)
            pos += 4
            if not 1 <= n <= 1024 or pos + n > len(raw) or raw[pos + n - 1]:
                raise ProbeFailure('malformed PINE identity')
            fields.append(raw[pos:pos + n - 1].decode('ascii').lower())
            pos += n
        if pos + 4 != len(raw):
            raise ProbeFailure('malformed PINE VM state')
        return tuple(fields), struct.unpack_from('<I', raw, pos)[0]

    def words(self, addresses):
        raw = self.call(b''.join(struct.pack('<BI', 2, a) for a in addresses))
        if len(raw) != 4 * len(addresses):
            raise ProbeFailure('short PINE memory sample')
        return struct.unpack('<' + 'I' * len(addresses), raw)

    def block(self, addr, n):
        if addr % 4 or n % 4 or n > 4096:
            raise ProbeFailure('unaligned or excessive read')
        out = bytearray()
        for off in range(0, n, 512):
            addresses = range(addr + off, addr + min(off + 512, n), 4)
            out.extend(self.call(b''.join(struct.pack('<BI', 2, a) for a in addresses)))
        return bytes(out)

    def write_words(self, values):
        # A failed write may already have reached the guest; NEVER replay.
        for off in range(0, len(values), 100):
            cmd = b''.join(struct.pack('<BII', 6, a, v) for a, v in values[off:off + 100])
            if self.call(cmd):
                raise ProbeFailure('unexpected PINE write result')

    def close(self):
        with self._io_lock:
            if not self.closed:
                self.closed = True
                self.sock.close()


class WriteGate:
    """Only original hook, staging buffer, or first 64 owned bytes."""
    def __init__(self, p):
        self.p = p
        self.owned = None
        self.writes = 0

    def words(self, entries):
        entries = list(entries)
        for addr, val in entries:
            if (type(addr) is not int or addr % 4 or type(val) is not int or
                    not 0 <= val <= 0xFFFFFFFF or not (
                        CAVE <= addr < CAVE + CAVE_LENGTH or addr == HOOK or
                        (self.owned is not None and self.owned <= addr < self.owned + 64))):
                raise ProbeFailure('prohibited guest write outside research bootstrap')
        self.p.write_words(entries)
        self.writes += len(entries)

    def block(self, address, data):
        if len(data) % 4:
            raise ProbeFailure('unaligned guest write')
        self.words((address + i, word[0]) for i, word in
                   zip(range(0, len(data), 4), struct.iter_unpack('<I', data)))


def run(p, stage, timeout=30, settle_seconds=0.25, sleep=time.sleep,
        clock=time.monotonic):
    events = []
    def report(name, **fields):
        event = {'step': name, **fields}
        events.append(event)
        print(json.dumps(event), flush=True)

    gate = WriteGate(p)
    saved = None
    modified = False
    installed = False
    try:
        if p.info() != (GAME, 0):
            raise ProbeFailure('wrong GT3 revision or VM status')
        addresses = (*SIGNATURES, 0x003531C8, 0x004A9EC0)
        sample = p.words(addresses)
        expected = (*SIGNATURES.values(), 0x004B2C10, 0x004B2C10)
        if sample != expected or p.words(addresses) != sample:
            raise ProbeFailure('original code or native heap not initialized')
        saved = p.block(CAVE, CAVE_LENGTH)
        sleep(settle_seconds)
        if saved != b'\0' * CAVE_LENGTH or p.block(CAVE, CAVE_LENGTH) != saved:
            raise ProbeFailure('temporary bootstrap region is not stable/empty')
        report('preflight', native_heap=hex(sample[-1]), staging_bytes=CAVE_LENGTH)
        modified = True
        gate.block(CAVE, stage)
        if p.block(CAVE, CAVE_LENGTH) != stage:
            raise ProbeFailure('stage0 bytes did not read back')
        if p.words((HOOK,))[0] != ORIGINAL_HOOK:
            raise ProbeFailure('hook changed before install')
        installed = True
        gate.words([(HOOK, JUMP)])
        if p.words((HOOK,))[0] != JUMP:
            raise ProbeFailure('installed hook did not read back')
        report('hooked', jump=hex(JUMP))
        deadline = clock() + timeout
        while clock() < deadline:
            state, ptr, _, calls, magic = p.words((PHASE, PHASE + 4, PHASE + 8,
                                                  PHASE + 12, PHASE + 16))
            if magic != 0x47543341:
                raise ProbeFailure('staging marker corrupted')
            if state in (2, 5):
                break
            sleep(0.2)
        else:
            raise ProbeFailure('original malloc hook never entered')
        if state != 2 or ptr % 64 or not 0x004B2C40 <= ptr <= 0x01F00000 - 0x8000:
            raise ProbeFailure('native memalign failed or returned invalid pointer')
        rep = p.words((ptr - 16, ptr - 12, ptr - 8, ptr - 4))
        if rep[2:] != (0xFFFFFFFF, 0xFFFFFFFF) or not ptr + 0x8000 <= rep[1] <= 0x01F00000:
            raise ProbeFailure('allocated native Rep ownership not verified')
        report('allocated', address=hex(ptr), bytes=32768, alignment=64,
               native_rep=tuple(hex(w) for w in rep))
        gate.owned = ptr
        gate.words((ptr + i * 4, word) for i, word in enumerate(MARKER_WORDS))
        if p.words(tuple(ptr + 4 * i for i in range(len(MARKER_WORDS)))) != MARKER_WORDS:
            raise ProbeFailure('native-owned guest marker did not read back')
        gate.words([(PHASE, 7)])
        deadline = clock() + timeout
        while clock() < deadline:
            state, ptr2, marker = p.words((PHASE, PHASE + 4, PHASE + 8))
            if state in (4, 5):
                break
            sleep(0.2)
        else:
            raise ProbeFailure('native execution / free failed to complete')
        if state != 4 or ptr2 != ptr or marker != 0x504C4132:
            raise ProbeFailure('guest code marker or free result mismatch')
        post = p.words((ptr - 16, ptr - 12, ptr - 8, ptr - 4))
        if post[2:] == (0xFFFFFFFF, 0xFFFFFFFF):
            raise ProbeFailure('block still marked allocated after guest free')
        report('executed_and_freed', marker=hex(marker),
               native_rep_after=tuple(hex(w) for w in post))
    finally:
        # If PINE fails, caller MUST terminate the disposable emulator.
        if modified:
            if installed:
                gate.words([(HOOK, ORIGINAL_HOOK)])
                if p.words((HOOK,))[0] != ORIGINAL_HOOK:
                    raise ProbeFailure('critical: original hook restoration unverified')
                report('hook_restored', verified=True)
                sleep(0.7)
            if saved is not None:
                # Never erase a running bootstrap. No atomic PC access in PINE.
                phase_value = p.words((PHASE,))[0]
                if (installed and phase_value != 4) or phase_value in (1, 6, 9):
                    # After any uncertain live hook, the guest may still
                    # execute inside stage0. Keep its code intact and require
                    # disposable VM termination instead of erasing it.
                    raise ProbeFailure('unsafe in-flight or incomplete bootstrap; terminate disposable VM')
                gate.block(CAVE, saved)
                if p.block(CAVE, CAVE_LENGTH) != saved:
                    raise ProbeFailure('critical: staging memory restoration unverified')
                report('stage_restored', verified=True)
    return {'events': events, 'total_guest_words_written': gate.writes,
            'limitations': 'One-shot disposable VM only; not a native dynamic adapter installer'}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--socket', required=True, type=Path)
    ap.add_argument('--elf', required=True, type=Path)
    ap.add_argument('--iso', required=True, type=Path)
    ap.add_argument('--allow-disposable-writes', action='store_true')
    ap.add_argument('--timeout', type=float, default=30)
    args = ap.parse_args(argv)
    from platforms import get_backend
    if not get_backend().capabilities.unix_discovery:
        ap.error('native research requires the Linux Unix-socket backend')
    if not args.allow_disposable_writes:
        ap.error('explicit --allow-disposable-writes required; this changes live guest code')
    if not 1 <= args.timeout <= 60 or not args.socket.is_socket():
        ap.error('socket must be an existing local Unix PINE socket; timeout 1..60 seconds')
    verify_iso(args.iso)
    stage = load_elf(args.elf)
    p = Pine(args.socket)
    try:
        result = run(p, stage, timeout=args.timeout)
        print(json.dumps(result, indent=2))
    finally:
        p.close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
