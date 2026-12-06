# TC4 native socket ownership boundary (research checkpoint)

Base: `00f286bf5b8d93c8c786c4f53abb4c62080c31f0`. This additive patch can be reviewed independently of the paused-pair candidate. It adds no production entry point, guest writer, or executable game data. Existing TC4 decoder dependency blob: `5325c80c43133529eed8947bfa3392d9274c5898`.

## Finding

The earlier paused-pair trial reproduced the game's list ownership in the host. That is useful evidence, but a running game can acquire its transport semaphore between any two PINE operations. Neither double-read validation nor an empty RX_READY head makes a host write atomic with the game. Do not convert the paused-pair trial to an unpaused writer by removing guards.

The original TC4LOAD (SHA-256 `eae3aed7d74462857b7fe0338beed93979a47aa6d5f4dafa4f9c4ef4096d415c`) already separates datagram I/O from list ownership. The socket API is a better seam than any list head. `0xC1FB44` holds the pool semaphore ID, not an ownership flag. EE stubs at `0x10D580` and `0x10D5A0` issue SignalSema and WaitSema respectively.

### Transmit (static disassembly, exact ELF)

1. Per-frame service `0x364370` checks socket-open bit `0x20` at `0x3649D0`. Without it, the normal send path is skipped.
2. It acquires the pool semaphore at `0x3649E0`. At `0x364BA4`–`0x364BC4`, it detaches the first TX_QUEUED block into TX_IN_FLIGHT, advancing the queue and clearing the next head's backlink. Native code inserts readiness/ping flags and sequence number before I/O.
3. At `0x364D1C`, it releases the pool semaphore. At `0x364D60`, it calls `sceInetSendTo` wrapper `0x2D9108`. The packet argument points to the detached native block; requested length is `0x440`. The caller expects result `0x440`, and examines the output flags/error word.
4. At `0x364D70` it reacquires the semaphore; the send result and flags are processed. At `0x364E18`–`0x364E54` the native code returns the in-flight block to TX_FREE and clears TX_IN_FLIGHT. The unlock is at `0x364E5C`.

### Receive (static disassembly, exact ELF)

1. Receiver thread `0x362130` checks socket-open bit at `0x362300`. At `0x362310` it takes the same pool semaphore. At `0x362354`–`0x362378`, native code detaches a block from RX_FREE into RX_IN_PROGRESS.
2. At `0x362384` the pool lock is released. The receiver also takes a separate I/O semaphore from `0xC1FB5C` at `0x362390`. At `0x3623CC` it calls `sceInetRecvFrom` wrapper `0x2D8F48` with the detached destination buffer, requested size `0x440`, flags output pointer, and timeout argument `0x1F4` (500). The separate I/O semaphore is not the pool lock.
3. At `0x36242C` the pool semaphore is reacquired. The native caller checks the result and flags, handles ping and peer readiness, and dispatches the transport control type. At `0x362624` it resets the ping watchdog on a native ping reply. When connected, the data branch `0x3626A8`–`0x362720` appends the detached block to RX_READY and clears RX_IN_PROGRESS. When not connected, it takes a different control path.
4. The game consumes the data through its existing stream/MD5/command path. Function `0x363860` acquires the pool semaphore and returns the RX_READY head to RX_FREE; unlock is at `0x3638D8`.

The host should not move a native list pointer at all. A socket adapter can own only the datagram copy while the caller owns the native in-flight/in-progress block. The original game's send, receive, hello/ack, ping, list and stream machinery then remains responsible for its own state. This is a candidate design, not an existing PINE API. Stock PINE cannot call these functions or acquire the guest semaphore on behalf of the host.

## Proof performed this turn

`native_boundary.py` verifies the complete locally supplied ELF SHA-256 and 39 instruction anchors. Its bounded MIPS subset replay executes five fixed native list-operation snippets on synthetic word memory, including branch delay slots. The synthetic producer enqueues a TX node; the socket call is modeled as successful and no actual guest scheduler, socket API, or full game code runs. Replaying 240 TX retirements and 480 RX publications/retirements (including occupied RX_READY lists) left both 60-node pools intact. The tests also cover disconnected receive, empty free lists and nonempty TX queues. It is not a MIPS emulator or a proof of live synchronization.

In a separate read-only experiment, cold booted two stock PCSX2x6 v0.2.22 cabinets with original System 256 BIOS, direct original TC4LOAD, JP dongles, complementary normal JVS roles, separate profiles and Unix PINE connections. Both reported `0x410`, socket `-1`, mode source `0x5DD`, native mode valid, pool capacities 60/60, semaphore ID 15, zero native TX/RX calls and zero integrity/transport errors in all 10 samples. Both advanced 136 frames; all 39 native instruction anchors matched live on each. No guest writes, synthetic flags, pause or link attempt in this read-only run. The first launch had a PINE bind error because its inherited runtime directory was absent; after selecting independent existing XDG_RUNTIME_DIR directories, the read-only sampling succeeded. Both research emulator processes terminated after sampling. Current-main pine_sol.py exact blob `3ee65121a4a1784173961dbba0bf06fb012823a2` was used with transport support modules from the available older checkout. This is not a new complete current-main build qualification.

Counter-only evidence is in `reports/evidence/tc4-native-boundary-20261205/`.

## Host contract prototype

`native_socket_model.py` is a bounded in-process datagram-copy model, with an independent FIFO per destination and explicit pair lifetime. It forwards byte-exact data and recognized control packets, including native hello and ping flags, without changing a packet or interpreting gameplay records. Success means the host owns a copied datagram, not that the peer has consumed it. Overflow or invalid input closes the pair and discards pending datagrams; no hidden retry. Endpoint objects are session-local. No actual socket or guest adapter is implemented. A None receive is a model-only empty result, not a claim about the native RecvFrom return contract. Control-header validation follows the static control generator at `0x361CF0` and needs a real native capture before use as a production constraint. This is deliberately separate from the existing paused relay.

Run locally (no game binary distributed):

```
python -m research.tc4.native_boundary /path/to/TC4LOAD --cycles 240
TC4LOAD_ELF=/path/to/TC4LOAD python -m unittest research.tc4.test_native_boundary -v
```

## Next experiment (not implemented)

Implement and qualify a native socket provider, starting with how LIBNET binding and interface configuration lead to `sceInetCreate`, `sceInetOpen`, and native publication of a valid socket ID at `0x36504C`/open flags at `0x365050`. Main and receiver LIBNET binding sites are `0x364398` and `0x362150`; peer-address resolution at `0x364FA0`; create/open calls at `0x364FC4`/`0x364FEC`. Do not just force the socket-open bit or return a dummy successful send: that would route the game into an unimplemented RPC path and could discard actual packets. A stock-PCSX2x6/PINE-only solution needs an independently audited guest-resident I/O handoff, or an existing supported guest ABI; no safe memory reservation or install boundary is established by this patch. An emulator-level Ethernet implementation is the alternative if the native AN986/INET stack can be supported, but changes the stock-emulator portability tradeoff.

First live gate for the next candidate: genuine native HELLO/ACK and both readiness bits, native TX/RX call counters and sequence counters increasing, keepalive surviving >120 frames without host watchdog writes, conservation of both pools without host list writes, byte-exact multi-block transport, clean peer loss/re-entry. Only then test mode selection, stage play and repeated linked games. Do not integrate into Start.cmd yet.
