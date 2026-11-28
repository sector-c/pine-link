# Network multiplayer roadmap

Status: deferred network transport; INI configuration and PiNE.LAN interface foundation implemented. Local v0.3.2 relay remains the baseline. Prioritize reliable same-machine multiplayer and broader game compatibility before resuming network development. LAN is the intended supported network mode after qualification; direct internet use is experimental and optional, not a release gate. No commitment to a network release number or schedule.

## Architecture

One PiNE.LINK process and one local PCSX2 per player. Host is virtual node 0, joiner node 1 for the existing two-node profiles. Each peer loads its own trusted protocol, verifies its own game identity, signatures and node getter, samples native TX groups and publishes validated remote groups to its own RX ring. Never expose PINE ports or implement remote arbitrary memory access. Only exchange bounded game payloads and session control messages. Existing local two-console CLI remains supported. Separate network transport from game-layer relay and local node binding, using shared queue/checksum/patch safeguards rather than duplicating game-specific logic.

## N1 — LAN functional foundation (deferred)

- [ ] Extract local endpoint operations for preflight, native activity sampling, node activation/verification/restoration and ring publication; preserve existing local tests and behavior.
- [ ] Define versioned, length-bounded network framing, exact executable identity and compatible profile semantic fingerprint, role negotiation, session ID, ready/activate barrier, monotonic group sequence, heartbeat and orderly stop. No remote addresses, opcodes, patch values or profile downloads.
- [ ] Implement direct host/join TCP sessions with separate continuous send/receive workers; one persistent socket, TCP_NODELAY, bounded queues and timeouts. Start with ordered reliable delivery; do not assume retransmission/backpressure is harmless. On excessive backlog or transport failure stop session rather than silently replay old data or discard game events.
- [ ] Authenticate peers and encrypt transport with standard TLS and independently verified peer identity (e.g. certificate pinning exchanged out of band); use supported Python versions, no custom cryptography. Bind only explicitly selected interfaces, default loopback. No unauthenticated exposed listener.
- [ ] Validate packet length, checksum, sequence, session/role, local VM identity and signatures before publishing to locally configured addresses. No remote PINE proxy.
- [ ] Require both native-ready preflights before node assignment. On disconnect, invalid data, identity change, shutdown or timeout stop writes, join workers, locally restore attempted node patch even if peer is unreachable; fail closed if restoration unconfirmed. No automatic mid-session reconnect.
- [x] Add editable pine_link.ini, strict configuration loader, and reserved PiNE.LAN host/join CLI; configuration inspection works without connections. LAN launch intentionally refuses until a secure transport exists.
- [ ] Implement host/join runtime, pairing and firewall guidance. CLI: python pine_link.py --lan --host --bind LAN_IP --port 7777 --pine 28011 ; python pine_link.py --lan --join HOST_IP --port 7777 --pine 28011. Authentication options TBD.
- [ ] Run existing tests plus synthetic two-peer tests (fragmented frames, malformed/oversized messages, wrong protocol/profile, wrong identity, failed authentication, replay/ordering, stalled peer, queue limits, timeout, write failure and local rollback). Test both endpoints on loopback, then two physical LAN computers using stock PCSX2 and TCII USA, TC3 USA and TC3 Japan. Record readiness, linked combat, continues, transitions and cleanup. No release claim before actual results.

## N2 — Optional internet experiments (deferred, not a release requirement)

- [ ] Measure latency, jitter, throughput and queue age with bounded impairment tests (e.g. RTT 0/20/50/100/150 ms, jitter 0/5/20 ms, loss 0/0.1/1%; record asymmetry and actual observed timing). Determine title-specific limits by gameplay, not assumed bandwidth.
- [ ] Evaluate TCP head-of-line blocking, pacing and buffering; compare datagram transport only if measurements justify it. The 1476-byte TCII/TC3 group already exceeds common safe UDP payload sizes after headers; define fragmentation/reassembly or smaller validated records and delivery rules before considering UDP. Never assume sampled state packets are interchangeable with reliable events.
- [ ] Qualify direct IPv4 port forwarding and IPv6 connectivity with authenticated/encrypted PiNE.LINK port only; never forward PINE. Document CGNAT and firewall limitations. Optional virtual LAN overlay can be used where direct routing fails.
- [ ] Test actual WAN sessions at multiple distances on Windows and Linux; verify disconnect handling, extended combat, transitions and synchronization. Report observed limits separately per profile.

## N3 — Optional connectivity improvements (no commitment)

- [ ] Evaluate NAT traversal, rendezvous and optional relay fallback using established protocols/libraries; do not promise universal P2P connectivity.
- [ ] Consider lightweight GUI/lobby, invitation flow and hosted relay only if users need them.
- [ ] Generalize node count only after a multi-console game protocol is verified.

## Acceptance

Local mode remains the priority and must remain functional. LAN support requires successful real two-machine gameplay and safe cleanup, not simply a TCP handshake or readiness 3. Internet play, if exposed, remains experimental; do not promise WAN synchronization, NAT traversal or universal connectivity. WAN-specific tests and features are not release requirements for local or LAN support. Authentication, encryption and local-only PINE remain mandatory for any exposed network mode. No hardware-accuracy or arbitrary-game compatibility claim. Existing source snapshots are not network-enabled.

## Reason for deferral

Prior TC3 delay experiments reported that readiness could remain established despite substantial packet age, while Story Mode stalled even in a zero-added-delay control using the experimental asynchronous delivery harness. These observations do not establish a playable latency threshold. Retain the research as a design consideration rather than treating WAN synchronization as a prerequisite for restoring original local multiplayer. LAN can still encounter timing drift, queue backlog and loss; validate those behaviors before claiming support.
