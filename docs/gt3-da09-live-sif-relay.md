# GT3 DA09: original SIF relay candidate and two-console qualification

**Research-only. No automatic installation. Not a completed linked GT3 race.**

## What changed

The DA07 replacement \`PDI1394.IRX\` has real PFIM/PFIS services but used
placeholder return buffers. DA09 routes both original EE requests through one
SIF queue into a single-flight, worker-owned \`gt3_sif_proxy\` and the existing
HostFS peer. The IOP HostFS worker is the sole owner of the transport, and
the original SIF thread waits for a reply without touching mailbox files.

A successful PFIM returns an empty SIF reply only after a matching host RPC
completion. PFIS transmits the original 124 bytes and returns exactly 992
host-supplied bytes. Host-origin PFWE STATUS (76 bytes), MESSAGE (12 bytes)
and RESET (0 bytes) call GT3's original EE SIF callback using explicitly
initialized, aligned stack-owned memory. Unlike DA07, DA09 does not publish a
locally invented single-node STATUS: the host's \`RpcBus\` must know both real
endpoints before sending a two-node topology.

One original SIF queue for both services avoids simultaneous access to the
single request slot. The guest waits are bounded; wrong IDs, damaged packets
or transport faults are not converted into fake game frames. Host restart and
SIF NULL failure semantics still require *live* qualification, as do guest
reset, save states and cache/IRX hot retirement.

## Building the experimental IRX

From repo root on Linux with LLVM clang/lld for MIPS:

    sh research/gt3/iop_live_probe/build_probe.sh /tmp/gt3-da09-new

The output must be a non-existing, disposable directory. This only builds a
research IRX. **Do not overwrite the original GT3 ISO or activate it in normal
PiNE.LINK user profiles.** Independently pre-stage two private USA v1.10
profiles using the experimental data-only IOP loader and verify the resulting
module identity before any installation. The source in this PR is not a
general production IRX binary package.

## Paired host process, existing in-repo components

Each emulator needs its own private HostFS media root containing the two
precreated fixed-length mailbox files; the host must not share one root.

    python -m research.gt3.iop_live_probe.hostfs_pair \
      --media /private/A1/media /private/A2/media \
      --guids PINE0001 PINE0002 --seconds 180 --poll-ms 1

This is a **research driver**, not a new required end-user dependency or
an approved production GT3 launcher. Both independently running stock PCSX2
guests should remain on the *same* original i.LINK setup screens until status
and PFIM exchange succeed. The runner logs each peer's transport state,
completed submission counts per service and bounded session faults.

A genuine two-player acceptance run must record all of:

1. Two distinct stock PCSX2 process IDs and separate original GT3 v1.10 media
   roots, game CRC 8AA991B0 and replacement IRX registration in each guest.
2. Two HostFS HELLO/ACK generations, host-origin STATUS accepted by each
   original EE driver, nodeCount=2 and nodeMask=3 from read-only PINE.
3. Both players get past the authentic connect/wait-other barrier with
   original PFIM calls and original PFWE MESSAGE callbacks.
4. Nonzero actual PFIS traffic on **both** consoles with the verified
   124-byte requests and 992-byte completions, then an original in-game
   countdown and synchronized remote opponent positions.
5. Both cars complete a short, simple track (try Super Speedway with the
   shortest allowed lap setting); verify actual race-results state from both
   original games. Merely seeing an i.LINK Settings screen is not this proof.
6. Hard reset/disconnect/late-join and fail-closed reattachment tests before
   considering production auto-setup.

## Evidence as of 2026-12-01

- Extracted the supplied USA 1.10 ISO and the supplied Linux stock PCSX2
  2.9.129 in an isolated Linux environment.
- Two independent stock PCSX2 processes simultaneously reached original GT3
  ELF execution, each reporting PBPX_955.03 and CRC 8AA991B0. This was
  **unmodified original-game boot**, not DA09 IRX or linked gameplay.
- Locally reconstructed, equivalent original wire/SIF-proxy/live-relay C
  components passed host Clang and MIPS-I Clang compilation.
- Five host-native bounded relay checks passed: original PFIM 8-byte reply,
  PFIS 124/992 bytes, exact PFWE STATUS, wrong-ID fail closed, distinct
  sequential request IDs. They are not native IOP SIF/PCSX2 live proof.
- This branch's GitHub Actions runs were not observed during that check.
  The committed build and unittest scripts need CI or a local full checkout.
- **No DA09 IRX was installed or played on two live guests during this
  change.** The previous DA07 one-node live STATUS proof stands separately.

No proprietary GT3 ISO, BIOS, emulator executable or prepared modified
module is included in the repository.
