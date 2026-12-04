# PiNE.READER Cobra EX: managed VM restart (research qualification)

**Scope:** Stock PCSX2x6 v0.2.22, Linux, Cobra EX, disposable game and reader state. **Not production support.**

## Qualification outcome (2026-11-30)

With stock PCSX2x6 running *without* `-batch`, the experimental owner-mode reader bridge and C1231LR-derived mechanism completed two card write/read/eject cycles without EE queue-pointer writes. Separate live experiments verified a **VM Shut Down → Start File** workflow, with PCSX2 retaining the same PID, a fresh reader socket and bridge attaching to the new guest, and a successful 69-byte card write/readback/eject after restart.

The original guest's `0x10` initialization and the reader's genuine `02 06 10 30 30 30 03 25` response were observed in the new session. The saved 69-byte synthetic card SHA-256 was `d992765ad7ad4745855bbb557a22ba149a815cb71c13a00f10571c335be648ab`. The owner bridge's cooperative SIGTERM exit was verified while Cobra was running, and the emulator stayed alive.

**Unannounced PCSX2 GUI Reset while PiNE.READER is attached is NOT SAFE.** In two earlier tests stock PCSX2x6 crashed with `SIGSEGV`. PINE provides no atomic guest pause/pre-reset callback. The owner bridge's guard can detect some changed guest epochs, but it cannot guarantee exclusion of writes during an arbitrary reset. Keep PR #39 draft and restrict deployment to controlled, operator-managed restarts.

## Supported operator handoff

From the repository root, on Linux, with Python's import path including the repository and the separately prepared C1231LR reader binary:

1. Run `prepare` with the correct, verified owner bridge PID and original reader process/socket. It requests cooperative detach, waits for the writer to exit, checks the surviving PINE service, terminates only the verified old reader, and creates a single-use, mode-0600 state file bound to PCSX2 PID plus Linux process start time.
2. In a **non-batch** PCSX2x6 window choose **System → Shut Down**, and confirm. Do *not* select Reset.
3. Run `offline`: three separate VM-shutdown observations are required, each with matching emulator identity. Transport loss, unknown state, or a running VM fails closed.
4. Run `arm` to start a new reader, new UNIX socket, and new bridge **before** starting the guest. The card directory must be empty. The bridge will only attach to the verified original Cobra IOP UART with both original RX cursors at zero.
5. In the same PCSX2 process choose **System → Start File** and the same Cobra `.acgame`. The first `0x10` initialization request must be captured.
6. Run `verify` to require a new `OWNER_MODE_ATTACH` with the expected PID and empty RX producer, followed by the real reader handshake. A state file cannot be verified twice.

Example (replace every path and PID):

```sh
python3 -m research.loco.managed_vm_lifecycle prepare \
  --state /absolute/new/session.json \
  --pine /absolute/pcsx2.sock.PORT \
  --bridge-pid OLD_BRIDGE_PID \
  --old-reader-pid OLD_READER_PID \
  --old-reader-socket /absolute/old-reader.sock

# In PCSX2: System → Shut Down
python3 -m research.loco.managed_vm_lifecycle offline --state /absolute/new/session.json

python3 -m research.loco.managed_vm_lifecycle arm \
  --state /absolute/new/session.json \
  --reader-exe /absolute/reader_socket_cobra_lifecycle \
  --reader-socket /absolute/new-reader.sock \
  --cards-dir /absolute/new-empty-card-directory \
  --code-root /absolute/pine-link \
  --log-dir /absolute/logs

# In PCSX2: System → Start File (the original .acgame)
python3 -m research.loco.managed_vm_lifecycle verify --state /absolute/new/session.json
```

## Source, safety and reproducibility

- `research/loco/stock_uart_bridge_owner.py`: bounded framed requests/replies, generation pinning, original IOP RX ownership, no EE cursor writes, and cooperative step-boundary shutdown.
- `research/loco/stock_uart_bridge_probe.py`: **read-only** original UART layout fingerprint and TX helpers. Deliberately contains no old EE cursor flush path.
- `research/loco/stock_uart_write_source.py`: read-only recovery of an observed torn `0x53` write frame from fingerprinted guest code and original 69-byte staging data; fails closed on ambiguity.
- `research/loco/reader/reader_socket_cobra_lifecycle.cpp`: Cobra-specific accelerated device state transition, using the original YACardEmu C1231LR/CardIo implementation for card data and persistence. It is not an emulation of physical motor timing.
- `research/loco/managed_vm_lifecycle.py`: separate `prepare`, `offline`, `arm`, `verify` gates; never sends PCSX2 Reset or terminates the emulator.
- `research/loco/stop_stock_reader_for_reset.py`: process-specific writer-detach barrier.
- Focused tests: `python3 -m unittest -q research.loco.test_stock_uart_bridge_owner research.loco.test_managed_vm_lifecycle research.loco.test_stop_stock_reader_for_reset`. The native reader test needs the compiled binary, which can be built from *previously prepared and licensed* YACardEmu sources with `sh research/loco/reader/build_with_prepared_yacardemu.sh /absolute/prepared/source`. Then run `python3 -m unittest -q research.loco.reader.test_cobra_lifecycle`.

The original research environment passed **41 focused Python tests** and **one native C1231LR two-cycle persistence test**. Actual live emulator evidence was captured separately. Do not read the local regression count as evidence that arbitrary PCSX2 reset, JP revision, Windows, multiple cabinets, or user card data are safe. Do not commit emulator assets, game media, BIOS, snapshots, or real player cards.
