# PiNE.LINK protocol file format — schemas 1–4

Use `.protocol` as the file extension and UTF-8 JSON as the encoding. Files are declarative, not Python modules. The runtime registry is populated from their contents and uses the exact tuple `(serial, crc, version)` (case-insensitive) as a lookup key. The filename is for maintainers only.

## Top-level fields

| Field | Purpose |
|---|---|
| `schema_version` | Engine-specific format revision: schemas 1–2 for the legacy ring relay, 3 for SS2, 4 for managed GT3. |
| `id` | Unique stable lowercase protocol identifier. |
| `title` | Human-readable game and region. |
| `revision` | Exact PINE serial, eight-digit hexadecimal CRC, executable version. |
| `engine` | Trusted registered implementation; schema-specific validation applies. |
| `nodes` | Maximum active session capacity for the selected profile (exactly 2 for fixed pairs; 2–8 for managed GT3). Not the hub discovery-slot count. |
| `signatures` | Original 32-bit instruction addresses and words used to verify the executable. |
| `memory` | Physical EE RAM addresses required by the engine. |
| `packet` | Record size, group size, ring capacity, sequence field and checksum. |
| `node_assignment` | Allocation strategy and verified identity binding (see below). |
| `timing` | Sampling, node publication timeout, idle polling, relay delay and signature check intervals, in seconds. |
| `notes` | Source, scope, commands (human-readable procedure), evidence and limitations. |

All addresses and instruction words are hexadecimal strings with `0x` prefix. Memory ranges must be aligned and contained in the 32 MiB physical EE RAM range; signature, patch, buffer and scalar ranges cannot overlap. Packet lengths must be word-aligned and fit safe IPC batch bounds. All numeric timings must be finite and positive. Invalid JSON, unknown fields and duplicate keys are rejected.

## Persistent hub capability declarations

PH-08 introduces an optional `capabilities` object across schemas 1–4. If supplied, it must match the trusted engine capability catalogue and profile-specific maximum exactly, including types and fields: `min_nodes`, `max_nodes`, `attachment`, `lifecycle`, `membership`, `independent_staging`. The registry derives the same capabilities when omitted. It does not allow profiles to grant arbitrary writes, bypass admission, widen engine capacity, or enable unqualified membership transitions. Existing profiles remain valid.

The persistent hub can discover up to eight shared configured logical endpoints regardless of `nodes`. Fixed-pair profiles use exactly two eligible endpoints from those slots; GT3 has a variable active size within the configured limit. The current selected-protocol aggregate lease budget includes temporary staging. See [adaptive hub architecture](docs/adaptive-hub-architecture.md). The retail ring-relay fields and binding description below apply to schemas 1–2; schemas 3 and 4 have their own contracts described later.

## Engine contract: `ee-ring-relay-v1`

Memory keys: `transmit_buffer`, `receive_ring`, `producer_index`, `consumer_index`, `queued_count`, `readiness_state`, `published_node`. Scalar fields are unsigned 32-bit words. The transmit buffer holds a contiguous group of `records_per_group` records of `record_bytes` each. The receive ring holds `ring_entries` records. A destination with a nonzero queued count is not written. The consumer index is the initial publication position; record addresses wrap by ring capacity. The producer index and queued count follow the payload writes in one PINE batch.

`packet.sequence_offset` selects a byte in each record, and `sequence_values` enumerates the required byte in group order. `packet.checksum` supports `sum8`: `(seed + sum(record[start:end_exclusive])) % 256`, compared with the byte at `offset`. The checksum location must not lie in the summed range or coincide with the sequence byte.

## Virtual node assignment (schema 2)

```json
"node_assignment": {
  "strategy": "sequential",
  "first_node": 0,
  "binding": {
    "type": "ee-instruction-patch-v1",
    "unpatched_id": 0,
    "address": "0x001D1148",
    "original": "0x3042003F",
    "replacements": {"1": "0x24020001"}
  }
}
```

This example is specific to the TC3 executable. Endpoint order determines allocation, from `first_node` through `first_node + nodes - 1`. Valid physical IDs are 0 through 62; 63 is reserved for broadcast. `unpatched_id` must be among the allocated IDs. `replacements` must contain exactly the other IDs as decimal string keys and distinct nonoriginal instruction words. The binding verifies all VMs are running the recognized executable and publish the native ID before modifying any of them. It waits for every game to publish its assigned ID at `memory.published_node`, periodically checks for drift, and restores every attempted patch on termination. Restoration checks identity and signatures, compares the current instruction and verifies readback. These operations are not atomic.

Schema 1 (`primary_id`, `secondary_id`, `secondary_patch`) remains supported and normalizes to the same internal node plan. The virtual bus allocator supports up to 63 IDs, but the current engine, registry and supervisor still restrict sessions to two peers. The address `0xFFC0 | physical_id` is a virtual local-bus label; no EUI-64 emulation, topology negotiation, or broadcast delivery is implemented.

`notes.commands` documents the procedure but is not interpreted as a command language. The engine owns execution ordering and safety guards. Arbitrary scripts, shell commands, offsets from the guest, and dynamic module imports are not supported.

## Adding a title or regional revision

1. Reverse-engineer its original communication functions and confirm the producer, consumer, node semantics and packet layout. Record evidence in the profile and accompanying research notes.
2. Determine whether it genuinely implements the existing engine contract. If not, implement and review a new named engine and extend validation. Do not force a different protocol into the TC3 layout.
3. Copy the included profile as a reference and replace **every** revision-specific value with recovered evidence. Never reuse TC3 addresses for another executable unless verified independently. Assign a unique `id` and accurate identity tuple.
4. Place the new `.protocol` in the configured directory, and run `python pine_link.py --list-protocols`. The registry will also pick it up automatically the next time it scans while idle.
5. Test invalid and mismatched revisions, packet validation, ring wrapping, restoration, actual peer discovery and sustained gameplay including transitions. Keep the evidence and known limitations current.

See the bundled `tc3.u.protocol` for the complete example. The experimental tc3.j.protocol is a second regional profile for TC3. The experimental tc2.u.protocol supports a distinct game, Time Crisis II, using the same engine with independently recovered memory mappings. Neither introduces a second engine. Generic discovery is not the same as generic game support.

## Separate System 2x6 observation engine

The registered `system2x6-observe-v1` entry is **not** a valid writable `.protocol` engine. The main supervisor reserves Namco NMxxxxx serials before the retail registry lookup. Built-in immutable records in `arcade_profiles.py` resolve Cobra EX/JP by serial and exactly one complete eight-word fingerprint match, using 128 MiB checked physical EE offsets and KSEG0 conversion. The independently traced JP networking data map is +0x200; code anchors are independently listed, not shifted uniformly. `--list-protocols` lists arcade profiles separately; `--arcade-probe` selects the matching observer with one or two local endpoints. Pair discovery checks complementary native roles and same revision; unknown or mixed arcade cases never fall through to the retail registry. `open_experimental_relay(a,b)` explicitly opts into the preflighted EX-only frame relay factory, with caller-owned paused stepping; not automatic writable selection. Schema 1/2, existing profiles and 32 MiB validator remain unchanged. Future writable arcade profiles require an independently qualified transport contract and safe user-facing stepping/ownership; never widen a retail ring profile.

## Experimental schema 3: SS2 USA

Schema 3 is independently validated by `engines/ee_ss2_ring_relay.py` and restricted to the pinned SS2 identity, memory map and ten original instruction signatures. It describes `ee-ss2-ring-relay-v1`, not a generic socket emulator. The packet contains two 492-byte records carrying 120 and 66 meaningful little-endian u32 words, respectively; each has a three-word header (counter, fragment index, wrapping sum32). The first payload starts with a 16-bit size marker 0x2CC. The native RX ring has 16 entries, next-write index and count; the consumer scans backward from the index. Node assignment is `{"type":"native-link-id"}`, configured manually in the game. The native transport connection flag must remain zero. After validation and stable double-sampling the bridge publishes into an empty ring, updates index, then count last. A failed attempted publication latches supervisor shutdown. Other schemas retain their original validation. This is an experimental local-only engine; PINE races and native socket behavior are not eliminated.

## Experimental schema 4: GT3 USA 1.10

Schema 4 is a strictly pinned, metadata-only managed profile. It accepts only `polyphony.gt3.usa.1.10`, revision PBPX-95503 / 8AA991B0 / 1.10, `gt3-managed-v1`, `nodes` as a maximum configured capacity between 2 and 8 and `activation: explicit-managed-only` (the bundled profile permits eight; the launcher requires at least two). It contains no caller-supplied write locations or executable commands. It appears in `--list-protocols` and normal discovery reports the explicit managed launch requirement without writing. The managed CLI checks the bundled registry entry and invokes the existing independently guarded managed installer; it never attaches to an arbitrary pre-existing process. See [tester guide](docs/gt3-experimental-testing.md). Schemas 1–3 retain their existing behavior.
