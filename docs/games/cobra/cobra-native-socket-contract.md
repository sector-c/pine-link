# Cobra native socket research: configuration boundary and offline transport

Follow-up to cobra-native-socket-research.md. Scope: original hash-verified
EX and JP CBRLOAD static analysis and bounded instruction replay. No live
VM, memory writes, socket connection or installation.

## Configuration service is separate

Both original revisions bind to service 0x80001101 for network configuration
and 0x80001201 for LIBNET. The separate configuration path supplies 4096-byte
send and receive sizes. EX configuration client context c50fc0, request
buffer c51000; JP c511c0/c51200. Native callers make configuration operations
0x65, 0x64 and 0x67 with asynchronous completion. This is a distinct service
from the synchronous LIBNET socket envelope and not covered merely by
substituting the TC4 multi-RPC boundary. Native success semantics, configuration
event contents, and SIF DMA lifetime remain unresolved.

The EX configuration routine at 0x25df60 calls the configuration path before
LIBNET interface selection and address lookup. The corresponding JP routine
is 0x25e0e0. In EX the RX worker invokes this configuration and then socket
creation; TX initializes separately. Additional LIBNET operations include
0x1e (TX startup), 0x20, 0x08 (interface enumeration), 0x09 (interface info),
0x32, and a conditional 0x21/0x22 path. These are static call paths, not a
captured live RPC sequence. We must not assume that every conditional
operation executes on successful startup.

## Native timeout branch

A fixed-window, hash-pinned interpreter executes 16 original instructions
per revision on a single synthetic counter. All eleven initial counter
values 0..10 and six result values (-500, -501, -1, 0, 1, 2047) are checked.
Only -500 increments and saturates at ten. The separate positive-receive
path contains an explicit reset store, verified as an instruction anchor.
The synthetic nonnegative inputs to the timeout window are negative
controls, not claims that a positive result reaches that branch natively.

132 original-instruction cases passed. The timeout time unit and actual
elapsed timeout behavior are still unqualified. The model below deliberately
does not return a native -500 merely because an input queue is empty.

## Offline variable-length pair

The new copy-only model keeps control metadata separate from byte payloads,
in Python objects. It models an already-open pair, not socket creation or
configuration. No actual guest metadata allocation has been established.

- 4,094 synthetic deliveries: every 1..2047 byte send length in each direction.
- 2,048 receive-capacity checks against native 2112-byte envelope bounds.
- Byte-exact opaque forwarding, independent pending receives, FIFO order.
- Stale/foreign ticket and overlapping receive rejection.
- Overflow and unqualified truncation close both model endpoints.
- Close retires all pending tickets and buffered packets.
- Queue depth 60 is a chosen research bound, not native Cobra capacity.
- No packet header, checksum, sequence or phase-89 synthesis.

Ten focused unittest methods passed with both exact original ELF files;
zero skips and failures. Full repository regressions were not run.

Run from the repository root with local original assets:

    COBRA_EX_ELF=/private/ex/CBRLOAD COBRA_JP_ELF=/private/jp/CBRLOAD python -m unittest research.test_cobra_native_socket_contract -v

Without the two environment variables, the two original-ELF tests skip.
No copyrighted game asset is included.

## Next steps

Read-only stock boot observation of both service contexts, determine whether
the real configuration service completes normally without the hardware
adapter, then choose the smallest additional service boundary if it does not.
Qualify a lifetime-owned metadata allocation separate from native RPC data,
and replay the startup sequence with original wrapper instructions before any
live provider experiment. Do not change production Cobra, TC4, or reader code.
