"""Read-only fingerprint for Time Crisis 4 arcade (NM00032, System Super 256).

PINE reports ('nm00032', '00000000', '') for every TC4 boot, so the loaded
TC4LOAD (sha256 eae3aed7...415c, identical on the NM00032 and NM00032U
dongles) is recognised by instruction and build-string words. No link relay
exists yet: TC4 links over UDP through an AN986 USB-Ethernet adapter that
PCSX2x6 does not emulate (see docs/tc3-tc4-arcade-link.md).
"""
ELF_SHA256 = 'eae3aed7d74462857b7fe0338beed93979a47aa6d5f4dafa4f9c4ef4096d415c'
SIGNATURES = (
    (0x00365C94, 0x0C0D90B0),  # role select: jal (own IP / mask setup)
    (0x00365CA4, 0x0C0D9088),  # role select: jal (peer address setup)
    (0x00364370, 0x27BDEC40),  # per-frame transport service prologue
    (0x005AAC00, 0x2079614D),  # build string "May 11 200620:50:03"
    (0x005AAC04, 0x32203131),
    (0x005AAC08, 0x32363030),
    (0x005AAC0C, 0x30353A30),
)


def fingerprint(p):
    """Return 'NM00032' when TC4LOAD is loaded and running, else None."""
    got = p.words(tuple(a for a, _ in SIGNATURES))
    return 'NM00032' if tuple(got) == tuple(w for _, w in SIGNATURES) else None
