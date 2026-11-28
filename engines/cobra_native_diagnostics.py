"""Read-only, non-coherent NETCNFIF progress diagnostics for Cobra EX/JP."""
from dataclasses import dataclass

# Independently checked EX and JP original instructions; data relocation only.
ANCHORS = {
    'cobra.ex': ((0x25b250, 0x8e2273fc), (0x25b2c0, 0x8c430024),
                 (0x25c6fc, 0x8c627400), (0x25e2dc, 0xac2241bc)),
    'cobra.jp': ((0x25b3d0, 0x8e2275fc), (0x25b440, 0x8c430024),
                 (0x25c87c, 0x8c627600), (0x25e45c, 0xac2243bc)),
}
OFFSETS = (0xc741ac, 0x4873fc, 0xc50fe4, 0x487400, 0xc50fc0)


@dataclass(frozen=True)
class NativeInitSample:
    receiver_thread: int
    rpc_bound: int
    rpc_server: int
    rpc_semaphore: int
    rpc_packet: int

    @property
    def state(self):
        if not self.receiver_thread:
            return 'receiver-worker-not-observed'
        if self.rpc_bound not in (0, 1) or self.rpc_bound != bool(self.rpc_server):
            return 'rpc-binding-transition-or-inconsistent'
        if not self.rpc_bound:
            return 'netcnfif-binding-not-observed'
        if self.rpc_semaphore != 0xffffffff and self.rpc_packet:
            return 'netcnfif-rpc-active-observed'
        return 'netcnfif-bound-no-active-rpc-observed'


def sample_native_init(client, profile):
    """One read-only sample, guarded by both base and diagnostic fingerprints.

    No claim that a sample is atomic or that a particular RPC returned an error.
    Never a permission to modify a VM or synthesize native completion.
    """
    from arcade_profiles import PROFILES, ee_address, identify
    if profile not in PROFILES or profile.id not in ANCHORS:
        raise ValueError('unknown Cobra profile')
    before = client.info()
    if identify(client, before) != profile:
        raise RuntimeError('Cobra revision mismatch')
    if before[1] != 0:
        raise RuntimeError('native initialization probe requires running VM')
    for addr, word in ANCHORS[profile.id]:
        if client.read(ee_address(addr)) != word:
            raise RuntimeError('native diagnostic signature mismatch')
    sample = NativeInitSample(*(client.read(ee_address(x + profile.data_delta)) for x in OFFSETS))
    if identify(client, before) != profile:
        raise RuntimeError('VM changed during native initialization probe')
    return sample
