# Cobra EX / System 2x6 observation foundation
Base ee6d510b7eb5acad5188a69eaa9f51cc8084fdf9; static analysis against EX CBRLOAD SHA256 61876aaebfd02ad8793ac9b887ee01432d91e8f47c896d5e50e8678fa8f34e89 recovered from owner-preserved checkpoint dongle (original hash matched). No runtime write, emulator launch or linked gameplay. Source-only implementation; new engine is read-only, explicitly invoked and not accepted in writable .protocol registry. Direct git clone unavailable (DNS); focused new module/tests ran locally, not full existing test suite or CLI integration. Exact tested engine/test blobs checked separately. All eight instruction anchors match the original EX ELF; live PINE metadata/signature qualification pending. No raw game bytes or third-party code copied. Existing PolyForm license unchanged.

## Original networking evidence
Dongle contains AN986 (17985 bytes), INET (143661), NETCNF (65909), NETCNFIF (15333), INETCTL (24861), MSIFRPC (8105), LIBNET (6693), USBD (34985), USBGUN (12515). AN986 table contains 07a6:8513 and 0b9a:0500 (file offsets 0x3268/0x3270 and 0x327c/0x3284); System246 UE PCB and AN986 1.80.0 strings. EX CBRLOAD module descriptor table 0x524200..0x524248 lists NETCNF, NETCNFIF, INET, INETCTL, AN986, MSIFRPC, LIBNET. Native configuration routine 0x25df60 references .20/.30 at 0x5821a0/0x5821b0, netmask 0x5821c0, name 0x582210; 0xcf4e1c selects .20 if zero else .30, and peer address final byte reverses choice. Two port fields initialized 8020 at 0x25e2e0..0x25e2f4. Exact service setting association unverified. TC4 comparative port matches, not its packet format.

| EX physical EE | Static role |
|---|---|
| 0xc74180 / 0xc74194 | 16-byte address structures, local/peer candidates |
| 0xc74190 / 0xc741a4 | u16 port fields |
| 0xc741a8..0xc741b8 | worker/session handles |
| 0xc741bc | flags |
| 0xc741c0 | 0x800-byte TX staging |
| 0xc749c0 | 0x800-byte RX staging |
| 0xc751c0 / 0xc751c4 | source/destination pointers |
| 0xc751c8 / 0xc751cc | length fields |
| 0xc75200 | alternate 0x800-byte RX staging |
| 0xc75a00 | alternate RX length |
| 0x75a970 / 0x75b170 | game-layer buffer candidates |
| 0x75b970 | game-layer context candidate |

EX 0x25d310 initializes transport; 0x25d870 scheduler called at 0x100588. 0x25d490 builds TX byte0=0, copies source bytes to indices 1..L-1, checksum=(1+sum(packet[1:L]))&255 at index L, sends L+1 through 0x25a580 at 0x25d5d4. 0x25d990 clamps L to 0x7fe. Receiver thread 0x25daf0 calls 0x25a3c0 at 0x25dc0c with cap 0x800, accepts positive <=0x800, copies into staging and alternate staging; 0x25d718..0x25d768 verifies additive checksum, 0x25d79c..0x25d7c4 copies indices 1..n-1 to destination. Flags 0x10 (RX staging), 0x200 (alternate), 0x20/0x40 (send/receive success), 0x25d9f0 checks both. No claim that zero length and every call path obey a legal packet framing or safe injection timing. Higher layer 0x1d1ad0 initializes context, 0x1d1dd0 validates header and sequence candidates, 0x1d1ff0 dispatches command byte <0xa8 via 0x551290, 0x1d20a0 builds variable-length submission. Not TC3 ring or TC4 fixed MD5 contract.

## Run after independent local emulator setup
```sh
python pine_link.py --arcade-probe /private/EX-A/run/pcsx2.sock /private/EX-B/run/pcsx2.sock --seconds 5
python -m unittest discover -s tests -p test_system2x6_observe.py -v
```
10 focused synthetic tests pass, including KSEG0 bounds, wrong game, signature mismatch, status change, distinct endpoints, short reads and cleanup. Reads are non-atomic, digest changes not delivery evidence. No live code identity or PCB ID confirmation. One or two endpoint arguments, exact endpoint-string duplicates rejected; this is not proof different aliases cannot name same VM. Timings bounded per sampling loop, IPC may overrun deadline. No automatic network access. Do not expose PINE. Next: native LINK settings, fresh pair and read-only trace, validate producer/consumer ownership and sequence; only then design a real writable arcade engine. See upstream UE-PCB PR #105 and TC4 Native dual-screen docs as independent comparisons, not copied implementations.
