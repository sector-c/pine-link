# TC3 Japanese standalone retail comparison — 2026-11-27

## Evidence and scope

Both original split 7z disc archives were extracted to local scratch storage with libarchive; both reached archive EOF without errors. Original US disc was nested inside the supplied TC3-Decomp archive. Files were enumerated via ISO9660 directory records, and ELF words read using the first PT_LOAD mapping (VA 0x00100000, file offset 0x100). No proprietary game files or packet dumps are committed.

| Identity | USA | Japan |
|---|---|---|
| Serial | SLUS-20645 | SLPS-25290 |
| SYSTEM.CNF version | 1.00 | 1.00 |
| ISO bytes | 1694580736 | 1618935808 |
| ISO SHA-256 | c88562e9c3ad243333fe4a33e360bc29185aad11333939c84f4bfe2740f6779e | 5a504cb0f85e91612bc813b8bc208912909e9a97e060232e94ff7b693ff42323 |
| ELF bytes | 3386624 | 3386240 |
| ELF SHA-256 | 0ca01ce87668c84acbc012262435e6f7a4d722418d690647dc834409916beb83 | b4737442991e082e656c5d277693d0d5ab27ba6ecc5c664013aae7e0b6a27e68 |
| PCSX2 ELF CRC (XOR of little-endian u32 file words, per ElfObject::GetCRC in supplied 2.9.129 source) | 7290669C | 7281FD94 |

All fourteen IRX files and IOPRP234.IMG compared byte-for-byte identical: ILDRV, ILINK, ILSOCK, IOCDVD, LIBSD, MCMAN, MCSERV, MEM2MB, MTAPMAN, PADMAN, SDRDRV, SIO2MAN, USBD, USBGUN. Communication module hashes (both regions):

- ILDRV.IRX (18139 bytes): 60328d93faa063dfadcc30fed3c4b252e1e3551201685fb55148bb6327498e2e
- ILINK.IRX (141493 bytes): 0fd2206c38d34aee266adae63127d2d69bfc321b16f413c2fc29397a585e134e
- ILSOCK.IRX (14953 bytes): cc7eb9251ef59ca96d2b73dc21a1339a6bc17418ccf366b00eeb7aca13395d35
- IOPRP234.IMG: 8fc286a2f18af07184c104511e481a56b7ca4efd937f924f0fe314c46f5155b9

## EE mapping

| Field | US | JP | Delta |
|---|---|---|---|
| transmit_buffer | 0x01F05700 | 0x01F05600 | -0x100 |
| receive_ring | 0x01EFCE80 | 0x01EFCD80 | -0x100 |
| producer_index | 0x0043B3BC | 0x0043B23C | -0x180 |
| consumer_index | 0x0043B3C0 | 0x0043B240 | -0x180 |
| queued_count | 0x0043B3C4 | 0x0043B244 | -0x180 |
| readiness_state | 0x0043B3B4 | 0x0043B234 | -0x180 |
| published_node | 0x0043B41C | 0x0043B29C | -0x180 |
| signature 1 | 0x002385E8 | 0x002387A8 | +0x1C0 |
| signature 2 | 0x00238C7C | 0x00238E3C | +0x1C0 |
| signature 3 | 0x002349E4 | 0x00234BA4 | +0x1C0 |
| node getter patch | 0x001D1148 | 0x001D12F8 | +0x1B0 |

The startup InitMainThread GP argument is 0x004420F0 (US) versus 0x00441F70 (JP). The scalar GP-relative offsets are unchanged: -0x6D34, -0x6D30, -0x6D2C, -0x6D3C, -0x6CD4 respectively in producer, consumer, count, readiness, node order. All 34 scalar references examined retain the same instruction words at +0x1C0 (7 producer, 7 consumer, 13 count, 4 readiness and 3 node references).

The receive base is materialized by LUI/addiu at JP 0x00238518/0x0023851C, 0x002385EC/0x002385F0 and 0x00238688/0x0023868C. The transmit base is materialized at JP 0x00238CE0/0x00238CE4, 0x00238E78/0x00238E7C and 0x00238E9C/0x00238EA0. Do not apply one blanket offset to all values.

Matched consumer code uses 0x1EC-byte strides and mask 0x3F (64 entries). Matched sender code at US 0x00238AF0..0x00238BD8 / JP +0x1C0 iterates three records, writes sequence at byte 1, starts the sum at one, initializes byte 2 to zero, sums populated bytes 3 through 490 (zero-filled padding), writes low eight bits at byte 491. Receiver validation at US 0x00238A10..0x00238AC8 / JP +0x1C0 sums bytes 2..490 with seed one. Hence the existing sum8 configuration is retained. The node getter still loads the underlying node word (US 0x01EAC5C0, JP 0x01EAC4C0, via sign-extended immediate), masks with 0x3F and returns. The same replacement instruction gives ID 1; live behavior is confirmed below.

All three original profile signature words match at their relocated sites. In sampled EE regions US 0x234900..0x235800 (end exclusive) and 0x238200..0x238D80, changed words are address operands or call targets (107/960 and 82/736 changed respectively). This is not a claim that the entire regional executable or every called function is identical.

## Read-only live check

Booted the Japanese ISO using supplied stock PCSX2 v2.9.129, Linux Xvfb, software OpenGL (llvmpipe), and supplied BIOS. PINE UNIX socket returned SLPS-25290 / 7281fd94 / 1.00 / running (status 0). Emulator log independently reported CRC 7281FD94. PINE reads: signatures AF829300, AF8392E0, AF8392C4; original getter 3042003F; readiness=1, producer=0, consumer=0, count=0, published node=0; first words of both packet buffers=0. Initial read-only boot check. Audio initialization fell back to null output. Further checks below used the Arcade menu.

## Integration decisions

US profile remains untouched. Add tc3.j.protocol with exact identity tuple and relocated addresses; inherit US packet contract and timing as an experimental starting point. Existing schema and engine are sufficient for the observed contract. Exact-match supervisor intentionally rejects mixed revisions and unverified SLPS-25289 even though retail editions are provisionally expected to behave equivalently. Do not add its identity until executable CRC and signatures are checked. Profile regression tests passed; linked combat remains a separate qualification gate.

## Follow-up live validation

- Native JP Arcade packet production: three successive samples of the 1476-byte group returned sequence bytes [0,1,2], all nine record checksums valid; all three group digests differed. No packet contents retained.
- Single-VM reversible getter test: checked identity/signatures/native node, temporarily wrote 0x24020001 at 0x001D12F8, observed native published node 1, restored 0x3042003F and observed native node 0.
- Two independent stock PCSX2 v2.9.129 processes with distinct data directories, Xvfb displays and PINE UNIX sockets, same JP ISO. Ran the actual repository RingRelay and NodeSession with registry-loaded tc3.j.protocol for 35 seconds. Local copies of pine_client.py, virtual_nodes.py, engines/ee_ring_relay.py, engines/node_binding.py, protocol_registry.py and the original JP profile were checked against their Git blob hashes at commit a8386e82900f5d24794d4b16bda9fb6d728326f9. Both ready checks passed before attachment; both native IDs were 0. Allocated nodes 0 and 1, reached readiness 3 in both directions, observed LINK become selectable on both Japanese Arcade menus and entered LINK. No assistance writes outside the existing relay and getter binding. Session summaries:

| Direction | Published groups | Sampled distinct groups | Destination readiness states |
|---|---:|---:|---|
| A to B | 1759 | 1553 | 1, 3 |
| B to A | 1728 | 1482 | 1, 3 |

Total 3487 groups (10461 records, including duplicates). Publication counts do not prove every record was processed. Both original getter instructions were verified after stopping workers. Immediately after restore, the secondary native published value was still 1; later PINE checks confirmed both published 0 and readiness 1. No sustained combat or transition qualification was performed. Do not infer cross-region support or timing parity from this test.

## Regression

Ran the actual registry and CLI list command with US and JP profiles; both loaded, zero issues. Three tests in tests/test_japanese_profile.py passed: exact identity/rejection (including mixed region and unverified bundle), static mapping, shared packet format. The locally transcribed unchanged runtime sources and profiles/test were verified against Git blob hashes (except where separately noted). Direct git clone was blocked by container DNS; source files were retrieved using the GitHub connector and transcribed into a local scratch test tree. Existing 41-test suite was not rerun in this session. No CI was introduced.
