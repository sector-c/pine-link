# Cobra native socket: live configuration-service observation

Status: read-only qualification, 2026-12-06. No native socket provider
installed, no guest memory writes, no gameplay link qualification. Existing
Cobra and TC4 engines are unchanged.

## Environment and provenance

Stock PCSX2x6 0.2.22 Linux AppImage from supplied PS2-RevEng archive,
original JP and EX dongles and original Cobra HDD/boot assets from CTA.
Original platform=256. One freshly prepared disposable cabinet at a time
to avoid memory pressure. Native selector 0 in all four measured boots;
PCB2 still needs qualification. No save states, pause intervention or
competing PINE relay. Original dongles, BIOS and SRAM were copied into
private profiles; the HDD CHD was referenced in place (emulator reported
skipping CHD writes). No before/after full-media hash comparison performed.
Local extracted CBRLOADs were previously exact SHA-256 matches.
All sampled live executable windows matched the eight built-in revision
anchors. PINE client blob 3ee65121a4a1784173961dbba0bf06fb012823a2
matches main; supporting modules from supplied main archive.

Two initial EX attempts failed before loading the original game because
the BIOS selection was configured in the wrong INI section; the successful
profiles supplied the BIOS filename via Filenames/System256 (and other
filename settings). A further short EX probe ended before native network
initialization. These are not counted as qualified networking observations.

## Results

Four separate cold boots provided 374 fingerprint-verified read-only samples,
85 after both native socket contexts exposed the LIBNET service ID.
See reports/evidence/cobra-native-configuration-20261206/summary.json.
The first longer EX observation was interrupted by the tool runtime limit
after its final sample at 33.162s. Other three runs ended normally.
No emulator or display processes from the observations remained active.

| Run | Samples | Both socket contexts bound | Last sample (s) |
|---|---:|---:|---:|
| EX initial | 110 | 38 | 33.162 |
| JP initial | 92 | 20 | 28.851 |
| EX flag repeat | 88 | 16 | 27.850 |
| JP flag repeat | 84 | 11 | 26.850 |

Both revisions exposed service 0x80001201 and 0x840-byte buffer capacity
in each native TX/RX context. In every bound sample the three native socket
handles remained -1, both ports zero, flags 1, game-layer mode 2 and state
0x201. No native send or receive datagram was demonstrated.

## Configuration bind is already working

The configuration context is a different native layout from the multithreaded
LIBNET context. Do not apply the LIBNET context +0x10 service-ID check to
configuration. The original configuration bind routine uses the context
server pointer at +0x24:

| Field or code | EX | JP |
|---|---:|---:|
| Configuration client context | c50fc0 | c511c0 |
| Configuration bind routine | 25b240 | 25b3c0 |
| Native server pointer check | 25b2c0 | 25b440 |
| Successful bind flag publication | 25b2d0 | 25b450 |
| Bind-success word | 4873fc | 4875fc |
| Temporary configuration semaphore handle | 487400 | 487600 |

Original instructions submit service 0x80001101, wait for the bind operation,
check the nonzero server pointer, then publish the native bind-success word.
Both live revisions independently exposed server pointer 0x000c0060
and their own success word 1, in all 16 EX and 11 JP bound samples of the
flag repeats. This directly establishes successful native configuration
service binding under stock PCSX2x6. The configuration RPC buffer's first
word was zero in all 85 bound samples, and the context's observed request
ID changed repeatedly. The temporary semaphore handle was -1 at all bound
flag-repeat samples. Original creation/deletion code establishes that this
is a temporary handle, not a configuration error flag.

The zero sampled result and changing request IDs are consistent with a
responsive configuration service. They do not identify the completed
operations or prove that the whole configuration procedure succeeds.
The sampled buffer may be cleared between requests. No direct native
return-value capture or complete RPC trace exists yet.

## Leading suspect: the subsequent interface path

The original EX RX thread calls configuration routine 0x25df60 at
0x25db5c, and retries it when it returns zero (0x25db64), with a native
delay before retry. Only after success does it invoke socket creation
at 0x25db74. JP has the corresponding independently identified
configuration routine 0x25e0e0. Native configuration consists of the
earlier separate service operations and later LIBNET calls. EX explicitly
checks negative configuration result words, then later LIBNET returns
at 0x25e1d8, 0x25e1f8, 0x25e214 and 0x25e23c before setting native
ports to 8020. The first of these later calls invokes LIBNET operation
0x20; subsequent calls traverse native interface enumeration, configuration
and selection wrappers. The RX RPC buffer first word was observed as
either zero or 0xfffffde0 (signed -544) in all 85 bound samples.
The negative word recurred in both EX and JP (31 samples total).
This is evidence of a repeated negative value in the RX context, not
a proven native wrapper return or attribution to a specific operation.

The best next experiment is a narrow read-only observation of actual
configuration/operation completion and its caller before native socket
creation, to determine which interface operation first fails. Do not
substitute the configuration service unnecessarily. If the existing
configuration calls complete normally, retain native configuration and
only model the missing interface/socket services. Do not infer a working
Ethernet device, force flags, fabricate ready addresses, or install a
guest handoff from these observations.

Independent metadata ownership remains unresolved. Full-capacity Cobra
payloads must not overlap metadata. No new regression suite or live
multiplayer test was performed this round.
