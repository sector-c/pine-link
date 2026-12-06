# TC4 automatic debugger-free startup timing and relay handoff

## Scope

One supervised, caller-owned disposable Linux pair, PCSX2x6 v0.2.22. Builds on the debugger-free StartPaused/frame-advance research. Original TC4LOAD is unchanged, the existing 360-byte EE-side LIBNET shim is installed in RAM only, and the original native queue manager remains responsible for transport buffers. No production hub changes, debugger, modified game file or hot attach. The ordinary pause controls still supply the execution boundary; stock PINE alone cannot certify EE PC, thread state or a reset epoch.

`automatic_boot.run_pair` owns the bounded transition from two unloaded paused VMs to two live peers. It searches the two boot windows concurrently, checks both before any write, verifies the installed code before issuing either resume, issues the ordinary resume controls concurrently, waits for both VMs to run, checks fresh mailbox generations and hands the same pinned connections directly to the existing relay. Both disposable children are disposed on every handled exit; uncertain operations are never replayed. All callback operations must be bounded and exclusively controlled by the launcher. If the host is forcibly terminated, cleanup cannot be guaranteed by Python `finally`; the caller must verify the children are gone and discard the profiles before retrying.

`automatic_linux` is a reproducible opt-in owner/launcher: two fresh private profiles, separate authenticated Xvfb displays, original media, independent dongle and BIOS copies, separate Unix sockets, no external input. It does not attach to existing user-owned VMs. It uses prepared INI templates containing correct System 256 BIOS selection and complementary JVS roles; it validates startup, PINE slots, save-on-shutdown and hotkey settings. Use only trusted templates configured for this disposable experiment. The source HDD is referenced, not modified by the launcher; the original executable hash is checked on normal exit. Requires Linux, Python Xlib, Xvfb, xauth, clang with MIPS support, and the extracted PCSX2x6 `usr` tree.

Example from the repository root, with user-supplied paths and free distinct displays and slots:

```sh
python -m research.tc4.automatic_linux \
  --usr /path/to/extracted/usr --bios /path/to/bios \
  --original /path/to/TC4LOAD --hdd /path/to/NM00032.chd \
  --dongle /path/to/NM00032.ps2 \
  --inis /path/to/master.ini /path/to/slave.ini \
  --slots 28161 28162 --displays 185 186 \
  --output /path/to/new-private-run-dir --seconds 65 \
  --linked-samples 1 --confirm-disposable
```

Use `--linked-samples N` to end the bounded test after N consecutive one-second samples with both correct roles, link state 3, no sampled transport error, and positive sends/receives on both sides. Failure to reach the target by the duration cap is an error. Omit it to run the full duration. This is a startup qualification criterion, not proof of gameplay or an assertion that traffic advances during every sample. Logs are appended as the run proceeds; final summary is written only after successful relay return. Preserve the evidence directory on interruption; never adopt its old guest sessions.

## Live evidence (2026-12-05)

Two independently launched pairs, same original TC4LOAD SHA-256 `eae3aed7d74462857b7fe0338beed93979a47aa6d5f4dafa4f9c4ef4096d415c`. Both reached the matching cold window on request 10 per cabinet. Trial 1 (before early qualification target was added) was interrupted by the execution environment after the first linked sample at relay t=20.049 s: sends [10,11], receive completions [10,10], both link state 3 and error 0. No orderly completion claimed. Process inspection after interruption found no remaining emulator/display processes.

Trial 2 used the final qualification mode with one healthy sample target. Cold pair verified at coordinator t=2.395248 s, RAM installs verified at 2.399925 s. Resume callback returns logged at 2.438615 and 2.439394 s (0.779 ms apart; these are host callback timestamps, not simultaneous EE execution). Relay handoff at 2.446437 s (7.043 ms after the later callback). Native link reached both cabinets at relay t=22.128 s, sends [11,9], receive completions [9,10], role 0/1 and error 0/0. One master datagram was dropped before the slave socket opened, as allowed by the existing UDP model. The final state remained 3/3. The relay completed, disposal reported no errors, and original executable verification passed. No live emulator/display processes remained. These are short startup trials only, not endurance, combat, or recovery qualification. The native receive timeout ABI is still modeled; Windows and ordinary user-owned Start.cmd admission remain unqualified.

## Tests

88 focused research tests passed (seven new coordinator and qualification tests). Python compilation passed. Tests used the exact current-main PINE client and TC4 decoder with earlier reconstructed platform dependencies. Full current-main regression suite was not run. Evidence under `reports/evidence/tc4-automatic-boot-20261205/`.
