"""Read-only cold-window observation for original Cobra CBRLOAD.

This proves observations only, never permission to replace executable code.
The PINE paused status is not proof of an instruction pointer or thread epoch.
"""
from dataclasses import dataclass
import hashlib
import struct

from arcade_profiles import EX, JP
from tools.audit_cobra_native_socket import OriginalElf, require


@dataclass(frozen=True)
class Window:
    profile: object
    start: int
    end: int
    original: bytes

    @classmethod
    def from_elf(cls, path, profile):
        require(profile is EX or profile is JP, 'exact Cobra profile required')
        elf = OriginalElf(path, profile.elf_sha256)
        start = 0x259a98 if profile is EX else 0x259c18
        end = start + 624
        original = struct.pack('<156I', *elf.words(start, 156))
        return cls(profile, start, end, original)

    @property
    def cold_addresses(self):
        d = self.profile.data_delta
        # Observe the complete context headers and native bind flag, not payloads.
        return tuple(a+d for b in (0xc50fc0, 0xc73080, 0xc73900)
                     for a in range(b, b+64, 4)) + (0x4873fc+d,)

    def observe(self, peer, *, allow_running=False):
        peer.check()
        identity, status = peer.client.info()
        require(identity[0].lower() == self.profile.serial and (status == 1 or (allow_running and status == 0)),
                'original paused Cobra required unless read-only running observation explicitly enabled')
        anchors = peer.client.words(tuple(0x80000000+a for a,_ in self.profile.signatures))
        code = peer.client.block(0x80000000+self.start, len(self.original))
        context = peer.client.words(tuple(0x80000000+a for a in self.cold_addresses))
        # Repeat the same fields to catch an unstable sample, not an atomic barrier.
        require(peer.client.info() == (identity,status) and
                peer.client.words(tuple(0x80000000+a for a,_ in self.profile.signatures)) == anchors and
                peer.client.block(0x80000000+self.start,len(self.original)) == code and
                peer.client.words(tuple(0x80000000+a for a in self.cold_addresses)) == context,
                'cold observation changed')
        peer.check()
        matched = tuple(anchors) == tuple(w for _,w in self.profile.signatures)
        exact = code == self.original
        return dict(status=status, loaded=matched and exact, partial=matched != exact,
                    all_context_headers_zero=not any(context),
                    context_nonzero_indices=[i for i,v in enumerate(context) if v],
                    code_sha256=hashlib.sha256(code).hexdigest(),
                    installation_allowed=False)

    def layout(self):
        # Candidate geometry only: align each of two separate control regions
        # to 64 bytes. The entire original native allocation remains untouched.
        first = (self.end - 128) & ~63
        require(self.start < first and first+128 <= self.end, 'candidate layout bounds')
        return dict(revision=self.profile.id, footprint_bytes=self.end-self.start,
                    code_budget=first-self.start, metadata_bytes=128,
                    metadata_alignment=64, trailing_bytes=self.end-first-128,
                    original_sha256=hashlib.sha256(self.original).hexdigest(),
                    installation_allowed=False)
