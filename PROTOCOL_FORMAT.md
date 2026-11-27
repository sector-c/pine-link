# PiNE.LINK protocol file format — schema 1

Use `.protocol` as the file extension and UTF-8 JSON as the encoding. Files are declarative, not Python modules. The runtime registry is populated from their contents and uses the exact tuple `(serial, crc, version)` (case-insensitive) as a lookup key. The filename is for maintainers only.

## Top-level fields

| Field | Purpose |
|---|---|
| `schema_version` | Format revision; currently `1`. |
| `id` | Unique stable lowercase protocol identifier. |
| `title` | Human-readable game and region. |
| `revision` | Exact PINE serial, eight-digit hexadecimal CRC, executable version. |
| `engine` | Registered implementation; currently `ee-ring-relay-v1`. |
| `nodes` | Required number of consoles; currently exactly 2. |
| `signatures` | Original 32-bit instruction addresses and words used to verify the executable. |
| `memory` | Physical EE RAM addresses required by the engine. |
| `packet` | Record size, group size, ring capacity, sequence field and checksum. |
| `node_assignment` | Primary and secondary node values; original and replacement secondary instruction. |
| `timing` | Sampling, node publication timeout, idle polling, relay delay and signature check intervals, in seconds. |
| `notes` | Source, scope, commands (human-readable procedure), evidence and limitations. |

All addresses and instruction words are hexadecimal strings with `0x` prefix. Memory ranges must be aligned and contained in the 32 MiB physical EE RAM range; signature, patch, buffer and scalar ranges cannot overlap. Packet lengths must be word-aligned and fit safe IPC batch bounds. All numeric timings must be finite and positive. Invalid JSON, unknown fields and duplicate keys are rejected.

## Engine contract: `ee-ring-relay-v1`

Memory keys: `transmit_buffer`, `receive_ring`, `producer_index`, `consumer_index`, `queued_count`, `readiness_state`, `published_node`. Scalar fields are unsigned 32-bit words. The transmit buffer holds a contiguous group of `records_per_group` records of `record_bytes` each. The receive ring holds `ring_entries` records. A destination with a nonzero queued count is not written. The consumer index is the initial publication position; record addresses wrap by ring capacity. The producer index and queued count follow the payload writes in one PINE batch.

`packet.sequence_offset` selects a byte in each record, and `sequence_values` enumerates the required byte in group order. `packet.checksum` supports `sum8`: `(seed + sum(record[start:end_exclusive])) % 256`, compared with the byte at `offset`. The checksum location must not lie in the summed range or coincide with the sequence byte.

`node_assignment.primary_id` must be the value already published by the primary VM. The secondary patch specifies its address, original word and replacement word. The engine checks both original words, applies the replacement only on the secondary, and waits for the configured secondary identity to be published. Restoration compares the current instruction against the expected original/replacement and verifies the readback. These operations are not atomic.

`notes.commands` documents the procedure but is not interpreted as a command language. The engine owns execution ordering and safety guards. Arbitrary scripts, shell commands, offsets from the guest, and dynamic module imports are not supported.

## Adding a title or regional revision

1. Reverse-engineer its original communication functions and confirm the producer, consumer, node semantics and packet layout. Record evidence in the profile and accompanying research notes.
2. Determine whether it genuinely implements the existing engine contract. If not, implement and review a new named engine and extend validation. Do not force a different protocol into the TC3 layout.
3. Copy the included profile as a reference and replace **every** revision-specific value with recovered evidence. Never reuse TC3 addresses for another executable unless verified independently. Assign a unique `id` and accurate identity tuple.
4. Place the new `.protocol` in the configured directory, and run `python pine_link.py --list-protocols`. The registry will also pick it up automatically the next time it scans while idle.
5. Test invalid and mismatched revisions, packet validation, ring wrapping, restoration, actual peer discovery and sustained gameplay including transitions. Keep the evidence and known limitations current.

See the bundled `tc3.u.protocol` for the complete example. It is the only real-game profile provided. Generic discovery is not the same as generic game support.
