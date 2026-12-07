# Native Cobra integration review: in-place beta candidate

## Scope and project fit

PiNE.LINK is a PINE-based bridge between independently configured stock
emulators, not an emulator installation manager. The retained native RPC
handoff and host service are promising: the previous Linux EX/JP trials
demonstrated linked mode, with separate reader initialization experiments.
They do not establish Windows startup, complete gameplay or printed-card
qualification. See the native runtime and reader-print trial reports for
the actual evidence.

The former beta launcher copied whole installations and game media and
parsed all of PCSX2.ini using a strict scalar INI parser. PCSX2 supports
repeated list values (game directories and input bindings). This was a
launcher regression, not a failure of native RPC. The new beta path uses
existing executables, manifests and assets with the ordinary portable
launch arguments (plus batch/windowed flags for the existing pause driver).
The normal hub and existing relay are unchanged. The original isolated
qualification path remains available via the explicit --confirm-disposable
CLI (or interactive invocation of research.cobra_native_windows).

## Why startup still differs from the ordinary relay

The retained handoff currently requires an initially paused unloaded VM
and verified original code before native initialization. A fixed host
delay cannot establish that state. Stock PCSX2x6 v0.2.22 QtHost reads
UI/StartPaused from settings; its CLI has no start-paused option.
Portable mode also takes precedence over -datapath. Consequently this
candidate makes four temporary, targeted startup-setting changes:
StartPaused, PauseOnFocusLoss, SaveStateOnShutdown and TogglePause.
It does not round-trip the entire INI or change the configured PINE ports.
The original bytes of both INIs are saved in the run log before either
is changed and restored after confirmed owned process disposal. Repeated
unrelated settings are retained. The user must not change emulator
settings or start other emulator/PINE clients during a session.

This is an explicit in-place experimental mode, NOT a guarantee that
original save files are protected. The original SRAM, cards, BIOS and
media are used in place and emulator writes may persist. Close all
emulators and the normal hub before testing. Both cabinets still need
their usual configured PINE ports (28011/28012) and distinct roles and
writable assets. Ctrl+C ends the session without a default duration
limit. The existing process generation, PINE ownership, cold-window and
RPC publication guards are retained; an uncertain fault still retires
the pair and closes the owned emulators. If the host is killed or
restoration fails, close both emulators and restore the original INI
files from the logged PCB1/PCB2-PCSX2.ini.original backups. Settings
changed during the session are not retained.

## Testing and follow-up

Run:
    python -m unittest -v research.test_cobra_native_in_place research.test_cobra_native_paths research.test_cobra_native_preparation research.test_cobra_native_windows research.test_cobra_native_source

These are synthetic/preparation tests, not live Windows qualification.
The first live test must confirm startup, reader handshakes, native link
and clean INI restoration. Exercise actual co-op gameplay, reader
transactions, printer output and fault cleanup before considering a
production hub integration. The next architectural milestone is a
native driver on the common hub's single-owner PINE/reader lease and
normal lifecycle, not another separate process manager. Do not enable
the native code by default in Start.cmd without live evidence.

## Windows beta follow-up: FMV and shutdown regression

A user-run EX session reached linked mode on both cabinets, completed both
reader handshakes and sustained roughly 30 transmitted datagrams per cabinet
per second. Tutorial/FMVs reportedly hung despite continuing packet exchange.
The VM subsequently stopped reporting running status. This is not evidence
of a proven networking deadlock or proof that playback works. The previous
cleanup also failed after owned jobs reported disposal because the process
listing contained a matching image name.

The beta now checks the executable path rather than treating all identical
EXE names as the selected installation; after confirmed owned disposal it
allows up to eight seconds for the process listing to clear. It never restores
an INI while the selected installation is still active or cannot be verified.
Recovery backups are retained. The primary runtime error is not replaced by
an in-place cleanup error. VM status faults identify the affected PCB and
observed state.

The host polling loop now batches request/context reads, services both sends
before receives, and uses a cheap pinned-generation/owned-process check for
read-only polling. Full code and connection validation still runs at least
once per 100 ms during active polling (subject to host scheduling), on new
requests, and before each write and acknowledgment. There is no change to
RPC payload format, guest code, queue capacity, modeled timeouts or reader
protocol. Per-second diagnostics include tick duration, host-observed time
to acknowledgment (not guest end-to-end latency), reader step duration,
loop work time, queue depths and pending requests. This is a measured
performance candidate, not a confirmed fix for video playback.

To isolate the reader contribution from Command Prompt:

    set PINE_NATIVE_NO_READERS=1
    beta-tests\TEST_COBRA_NATIVE.cmd
    set PINE_NATIVE_NO_READERS=

Use the same FMV and settings in a normal reader-enabled trial and the
regular Cobra CMD for comparison. If native-only playback still hangs,
investigate the original RPC caller and game-thread synchronization before
changing guest code or guessing new timeouts. Do not merge into main until
both revisions meet normal gameplay and reader/print acceptance criteria.

## FMV follow-up on the optimized launcher

A later EX beta report shows both emulators at 100% speed, 60 VPS and 30 FPS
while an attract video background remains unchanged across roughly eleven
seconds and its scrolling overlay advances. The user can skip the stuck
movie with input; other gameplay feels slow. Both native sockets remain
open and counters advance about 30 packets per second per cabinet with zero
sampled queue depths. Host TX acknowledgment averages roughly 4–5 ms; RX
observed-to-ack averages about 24–28 ms, including waiting for the next
datagram, not purely processing overhead. The two pending requests
are consistent with normal blocking receives. These observations do not
prove which original game thread or movie synchronization primitive is stuck.

The regular relay's documented EX phase-89 race is precedent for transport
health and game progression diverging. It is not a diagnosis of the attract
movie. This update extends the existing once-per-second native state sample
with original game link counter, command and sequence mismatch/expected/ack
bytes from the existing LiveMap, and EX local/peer cooperation phase,
selection and status from the earlier relay's native phase diagnostic.
JP cooperation record layout is not asserted. These are non-atomic read-only
observations in the same batch, not frame counts or new guest writes.
Compare the movie-stall interval with normal attract/skip and co-op footage;
the exact movie-specific gate remains unknown. Do not transplant the older
phase-89 barrier or modify arbitrary game timers without evidence.
