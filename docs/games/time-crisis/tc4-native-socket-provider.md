# TC4 native socket provider: offline integration checkpoint

Base repository: `00f286bf5b8d93c8c786c4f53abb4c62080c31f0`.
This is a research candidate, not an enabled relay, guest installer, or emulator modification.
The prior native-boundary instruction replay is a prerequisite. The cumulative patch includes it.
The original game executable is required for native replay and is not distributed in the patch.
The executable SHA-256 is pinned to `eae3aed7d74462857b7fe0338beed93979a47aa6d5f4dafa4f9c4ef4096d415c`.

## New findings

* Native socket creation at `0x364e70` requires flags `0x18`: interface ready (`0x08`) and open requested (`0x10`). Cold observed flags are `0x410`.
* The interface worker calls LIBNET event operation `0x23` through `0x2d9d50` at `0x3631fc`. Event 1 enters `0x363278` and sets the started bit; event 3 enters `0x363338`, invokes the interface-info query at `0x2d9368` (operation 9, selector 9, 16-byte output), then the name/address wrapper at `0x2d8c20`. The native ready-bit write is at `0x363434/43c`. The full result ABI and real event timing still require validation.
* Native socket path calls resolve (`0x2d8b60`), create (`0x2d8d80`) and open (`0x2d8df0`) at `0x364fa0`, `0x364fc4` and `0x364fec` respectively. The game publishes its socket and flags at `0x36504c/50`, then generates HELLO through `0x361cf0`.
* `RecvFrom` returning `-500` enters a native error path (`0x362450`), not a benign empty-queue path. The numeric timeout argument is 500; its units and actual IOP timeout semantics are not qualified. A pending receive in the model must remain suspended until a completion exists.

## Provider and native replay

`socket_provider.py` is an in-process, isolated two-cabinet datagram provider. It models interface notification, resolution, socket creation/open, opaque datagrams, independent pending receives, close, generation and handle lifetime. It never modifies native pool lists, produces HELLO/ACK packets, or accepts arbitrary guest addresses. It is not an OS socket implementation or a wire-compatible guest adapter. Queue capacity and receive budget are research limits; host expiry faults the model pair instead of guessing a native return code. Sending to a not-yet-open peer is counted as an unreceived datagram.

`socket_caller_replay.py` executes selected original MIPS caller instructions against synthetic memory, with external LIBNET calls, interface events, timer, semaphore and thread scheduling modeled. It executes original control-packet generation, socket publication, TX retirement, RX publication, control dispatch and watchdog paths. Separate modeled native stacks allow the receive caller to suspend at RecvFrom while the sender proceeds. It leaves a detached RX_BUSY block until completion. The original game instructions, not the provider, change native queue ownership. Data producer and gameplay stream dispatch are synthetic; MD5/frame assembly uses the existing offline decoder, not a live native gameplay parser. Address resolution in the provider is abstract; the actual native 16-byte address result is not qualified. This does not prove that a real adapter can be installed or called safely in a running guest.

The 1,000-cycle replay delivered 2,000 synthetic data datagrams plus nine native control datagrams, reached native link state 3 on both models, and ended with 60 free TX blocks, 59 free RX blocks and one pending RX_BUSY block per cabinet. No native errors or provider fault occurred. Native ping response reset the watchdog; separate tests cover watchdog-driven HELLO retry, initially absent peer, failed socket initialization, two-block byte preservation and suspended receive. The 21 new tests and 15 predecessor tests passed with the pinned executable.

## Live observation

Two newly launched stock PCSX2x6 v0.2.22 guests used the original TC4LOAD and existing independent Super256 profiles with complementary cabinet roles. Twelve read-only samples per cabinet found the main bind-complete flag set, nonzero TX/RX/interface RPC server-context words, interface info word zero, flags `0x410`, socket `-1`, and zero native send/receive calls. Each cabinet advanced 133 game frames during sampling. Populated server fields are not proof of a functioning network RPC service. Neither guest was modified, paused or connected to this provider. The processes were terminated after sampling.

Evidence: `reports/evidence/tc4-socket-provider/live-init.json` and `offline-native-socket-replay.json` in the same directory.

## Reproduce

From the repository root after applying the patch:

```sh
TC4LOAD_ELF=/path/to/TC4LOAD python -m unittest research.tc4.test_socket_provider research.tc4.test_native_boundary -v
python -m research.tc4.socket_caller_replay /path/to/TC4LOAD --cycles 1000
```

The existing decoder and PINE client were checked against the GitHub base blob hashes. No existing runtime engine or launcher has changed. This is a focused test set, not a full current-main regression run.

## Next live qualification

The remaining work is a real LIBNET/IOP socket provider interface, not more host-owned list edits. Verify actual event and interface-info result layouts, address structure, create/open and receive timeout semantics on the target platform. Compare a faithful emulator-side network service implementation against a minimal PINE-only guest handoff; the latter requires a separately qualified guest execution and scheduling mechanism, since stock PINE only provides memory operations. Preserve independent native callers, actual semaphore ownership, and avoid guessed ready flags or fake successful receive completions. First qualify socket initialization and native HELLO/ACK on disposable cabinets, then sustained continuous native datagram traffic, keepalive, multi-block gameplay, disconnect/reconnect and clean shutdown. Do not enable normal automatic admission before this evidence exists.
