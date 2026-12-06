# TC4 LIBNET RPC wrapper boundary (offline candidate)

Base: `00f286bf5b8d93c8c786c4f53abb4c62080c31f0`. Requires the earlier
native socket provider research. This adds no live writer, guest adapter,
production engine, network listener or automatic admission. Original TC4LOAD
is supplied locally, SHA-256 checked by the existing research helpers, and
not distributed here.

## New evidence

The prior replay intercepted high-level EE LIBNET wrapper calls. This candidate
executes the original wrappers themselves, their marshalling helper routines,
64-byte alignment and bounds checks, and interface-event poll and dispatch.
The simulated service boundary moves down to `0x2d8620`, the original multi-RPC
routine. The routine itself, actual SIF DMA, completion interrupt/callback and
semaphore lifecycle below it are **not executed or modeled here**. Standard
memcpy/strcpy/strlen helper semantics and external IOP replies are modeled.
The interpreter is bounded to selected native code windows and synthetic memory.
It is not a general MIPS emulator or proof of live guest-thread scheduling.

The original event poll (`0x3631e8`) invokes operation `0x23`. Its wrapper
returns word 0 as the result, word 1 as the interface identifier and word 2
as event type. Native dispatch uses the table at `0x5abbd0`; event 1 selects
`0x363278`, event 3 selects `0x363338`. Event 3 calls operation 9, selector 9,
with a 16-byte data buffer, then operation 7 with the address. The native
handler copies the 16-byte value and name and sets its own ready flag. A failed
initial info query does not set ready; a negative RPC-level event result enters
the native recovery branch. This candidate stops at that recovery branch, not
attempting to emulate the recovery function. Only events 0/1/3 and out-of-range
ignored events are qualified in this interpreter.

| Operation | Native wrapper | Logical request/reply bytes | Rounded request/reply bytes |
|---|---|---:|---:|
| 0x23 event poll | 0x2d9d50 | 0 / 12 | 0 / 64 |
| 9 interface info | 0x2d9368 | 28 / 28 | 64 / 64 |
| 7 address to name | 0x2d8c20 | 20 / 84 | 64 / 128 |
| 6 name to address | 0x2d8b60 | 20 + NUL-terminated name / 20 | 64 / 64 for the two game IPs |
| 1 create | 0x2d8d80 | 68 / 4 | 128 / 64 |
| 2 open | 0x2d8df0 | 8 / 4 | 64 / 64 |
| 3 close | 0x2d8e38 | 8 / 4 | 64 / 64 |
| 14 SendTo | 0x2d9108 | 1124 / 8 | 1152 / 64 |
| 13 RecvFrom | 0x2d8f48 | 16 / 1116 | 64 / 1152 |

The send envelope contains socket, flags, length, timeout, port, opaque
16-byte peer address and 1088 datagram bytes. The receive result consists of
result, flags, opaque 16-byte sender address, sender port and datagram bytes.
The wrapper copies only the reported positive byte count. The original wrapper
has distinct branches for RPC transport error and a negative native result;
a pending receive must not be substituted with a failed completion. A failed
socket open causes the original caller to invoke the close wrapper. These
are observations from original EE instructions, not a confirmation of actual
IOP address format, event IDs, or timeout semantics.

## Live context check

Two disposable stock PCSX2x6 v0.2.22 guests booted original TC4LOAD using the
existing independent Super256 profiles and complementary roles. Eight samples
per guest over PINE confirmed the following contexts. Context offset `+0x30`
reported 2048 bytes; `+0x10` reported service ID `0x80001201`; `+0x24`
contained a nonzero server pointer; the context words at `+0x28` were distinct.
All samples showed flags `0x410` and socket ID `-1`. No guest writes, pause,
artificial flags, or network provider were used. Both emulator processes
were terminated after sampling. The supplied raw media is not included.

| Lane | Context | Request/reply buffer | Capacity |
|---|---|---|---:|
| TX | 0xc21080 | 0xc210c0 | 0x800 |
| Interface | 0xc218c0 | 0xc21900 | 0x800 |
| RX | 0xc22100 | 0xc22140 | 0x800 |

The offsets and capacities are observed live; assigning names TX/interface/RX
is grounded in the original wrapper caller arguments. Context binding is not
proof of a functional interface. The modeled 16-byte address tokens and
interface identifier remain synthetic opaque fixtures; do not write them into
live game memory. The buffers are reused per lane; separate pending receive
state must not overwrite TX or interface responses.

## Verification

1,000 synthetic gameplay data datagrams each way plus nine native-generated
control datagrams passed through original caller and marshaling routines.
Both native models ended in state 3; no native transport errors or provider
fault. TX free count 60 each, RX free 59 each, RX busy 1 each. The original
keepalive reply reset the watchdog. Separate tests cover a pending receive
while the same cabinet sends, original event dispatch, failed info/resolve/
create/open, failed-open close, oversized RPC buffer, negative receive result,
and multi-block byte preservation. The data producer and application-level
frame dispatch are synthetic. No gameplay qualification is claimed.

```sh
TC4LOAD_ELF=/path/to/TC4LOAD python -m unittest research.tc4.test_rpc_wrapper_replay research.tc4.test_socket_provider research.tc4.test_native_boundary -v
python -m research.tc4.rpc_wrapper_replay /path/to/TC4LOAD --cycles 1000
```

Evidence in `reports/evidence/tc4-rpc-wrapper/`. Focused tests only; no full
current-main regression run. New files only, no existing engine changes.

## Next engineering boundary

The service behind `0x2d8620` is bound on the live guests, but actual interface
readiness is absent. The original routine constructs a SIF command with ID
`0x8000001a` and, in its synchronous path, creates a completion semaphore,
submits the command, waits and deletes the semaphore. This is a different
boundary from the original pool semaphore. A live adapter must reproduce the
real event and interface/address ABI and completion behavior (including
failure and cancellation), not merely return a success flag or copy bytes
into a live RPC buffer. Inspect the original IOP LIBNET/MSIFRPC/INETCTL
implementations and choose a qualified adapter boundary before enabling a
live provider. Preserve stock PINE connection ownership and native pool
management. A PINE-only provider is not yet proven feasible; stock PINE has
no native call-execution or RPC-completion primitive. An emulator-side service
may be the cleaner alternative if no safe guest handoff exists.
