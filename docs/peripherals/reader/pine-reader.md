# PiNE.READER: experimental virtual Sanwa reader controller

`pine_reader.py` is the public launcher and supervisor for **PiNE.READER**. The
`loco/` package remains a private implementation detail of the ongoing
card-reader work. **PiNE.SOL** (`pine_sol.py`) handles emulator PINE IPC;
**YACardEmu** remains a separately licensed external reader implementation.

This is an **opt-in Linux research interface**. It does not make a stock
PCSX2x6 executable speak to a reader, nor does launching a reader prove that
Cobra's native serial handshake succeeds. The modified, experimental ACUART
adapter must exist in the **emulator build before boot**; its URI comes from
`PINE_LOCO_COBRA_ENDPOINT` in that emulator process's environment. A PINE
connection alone cannot install the ACUART device into a running emulator.

## Configuration example

Install a Linux YACardEmu executable separately. The startup manager does not
build, download or silently redistribute its dependencies. Check your own
rights and version compatibility if packaging it for other users.

From PiNE.LINK's repository root:

```sh
python pine_reader.py \
  --cabinet 1=/run/user/1000/pcsx2-ex.sock \
  --cabinet 2=/run/user/1000/pcsx2-jp.sock \
  --yacardemu /absolute/path/to/YACardEmu \
  --state-dir /tmp/pine-reader-lab \
  --print-endpoints
```

The preview prints one deterministic socket path per cabinet, for example:

```text
PINE_LOCO_COBRA_ENDPOINT=/tmp/pine-reader-lab/run/slot-01.sock
PINE_LOCO_COBRA_ENDPOINT=/tmp/pine-reader-lab/run/slot-02.sock
```

Configure each **modified** PCSX2x6 process with its own matching environment
variable *before launching the game*. A local-only socket will appear at that
location when the manager recognizes its supported Cobra game and launches
that reader. The path must fit into the native Unix-domain socket path limit.

To start the actual reader manager, remove `--print-endpoints` and add
`--experimental`. The manager reconnects to each configured PINE endpoint,
uses the exact EX/JP Cobra executable fingerprints from `arcade_profiles.py`,
starts a dedicated Linux socket↔PTY bridge and launches a YACardEmu process
for each qualified cabinet. It creates private `config.ini` working directories
and separate persistent `cards/slot-XX` directories. The local YACardEmu
status API binds only to `127.0.0.1` on `19120 + SLOT` by default; a conflicting
port or reader process failure is a fault, not silently treated as READY.

### Reader model and game compatibility

`C1231LR`, `9600` baud, and `even` parity are **experimental defaults** for Cobra.
A real stock EX service test now accepts the LR link, whereas BR stalled during
initialization. JP and full card save/read are not qualified. See
[stock EX live link test](pine-reader-stock-live-rx-link.md). Flags `--model`, `--baud`, and `--parity`
are provided for controlled comparison. No automatic creation of meaningful
Psychogun Card contents is included in this milestone. The game and reader
must perform their own genuine exchange. The prior external UART shim and
this reader supervisor still require a complete compatible PCSX2x6 build.

### Lifecycle and safety

- Unsupported games, unknown Cobra revisions and lost PINE identity remain
  in standby and do not launch a reader.
- A recognized Cobra EX/JP profile starts one local YACardEmu backend per
  cabinet. The status is `backend-started`, **not** a claim of working card I/O.
- If the game disappears, changes revision or shutdown is requested,
  the **default controller now blocks automatic unload**: the supplied
  original YACardEmu BR/LR C++ sources do not maintain the API's `hasCard`
  field as a trustworthy measure of card occupancy. A response of `false`
  therefore **does not prove that the device is empty or idle**.
  Only an explicitly injected, independently validated status provider
  (currently used by tests) can authorize a timed card-free release.
  A future backend should report both reader occupancy and pending writes.
- The first Ctrl+C requests graceful drain and keeps polling while card state
  is uncertain. SIGTERM also requests a graceful drain. A **second Ctrl+C explicitly forces termination** and may risk
  in-flight card data. Use only as an operator recovery action.
- Card files are not deleted on backend shutdown. Runtime configuration/logs
  are retained for diagnosis. The upstream YACardEmu implementation controls
  when a card image is actually written and whether it has backups.
- Upstream `GET /api/v1/hasCard` remains diagnostic only and is **not**
  used by the default shutdown path. Tests explicitly guard against a
  stale false value triggering unload. Do not claim safe ejection,
  power-loss safety, reader READY, or persistent game progress until confirmed
  using a real updated emulator and YACardEmu backend.

Linux tests: `python -m unittest discover -s tests -p 'test_*reader*.py' -v`.
The more general LoCo regression suite is `python -m unittest discover -s tests -p 'test_loco*.py' -v`.

### Confirmed Cobra service-menu test bench

The supplied stock PCSX2x6 v0.2.22 EX executable has an original
CARD READER-WRITER TEST menu with a dedicated READ/WRITE TEST, CHECK CARD DATA,
DISPENSER, PRINT, TRANSFER and RESTORE functions. A real run on a disposable
EX profile entered READ/WRITE TEST and displayed CARD R/W LINK ERROR,
as expected when the stock emulator provides **no NM00021 reader RX**.
The stock UART log contains 5 valid initialize packets, 6 eject packets
and 0 RX bytes. This is a reproducible negative control, not a card PASS.

See [Cobra service-reader qualification](../../games/cobra/cobra-service-reader-qualification.md)
and the read-only `python -m tools.cobra_service_trace` checker for the
precise procedure and next acceptance criteria. Five focused parser tests pass.

### Native model and persistence verification

The source-only native qualification exercised actual PCSX2x6 UART C++
translation units, the PiNE bridge and original YACardEmu BR/LR models.
With correct post-init insertion sequencing, each model successfully read
a synthetic 207-byte three-track card, including across reader restart.
Five two-cabinet parallel rounds produced 10/10 correct card save/reload
cycles with different card data per cabinet. These fixtures do not run
a complete patched PCSX2x6 executable or prove a passing in-game menu.

See [native model qualification](pine-reader-native-model-roundtrip.md)
for commands, evidence, limitations and the newly identified unsafe
legacy `hasCard` status signal.

### Remaining integration

The current script is a **standalone experimental controller**. The final
product will have PiNE.LINK's common supervisor start and stop PiNE.READER
without another manual command. That requires common session generation,
visible hardware state, per-game metadata, qualified reader I/O, and a safe
backend replacement contract. No automatic hook into `pine_link.py` is enabled
by this stage; the existing LINK relay and PiNE.SOL transport remain unchanged.

Related: [PR39](https://github.com/sector-c/pine-link/pull/39),
[upstream YACardEmu](https://github.com/GXTX/YACardEmu),
[PiNE.LoCo transport audit](../loco/loco-transport-audit.md).
