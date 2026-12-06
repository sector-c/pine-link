# TC4 native cooperative startup qualification (research)

2026-12-05 (project-local date). Two isolated Linux PCSX2x6 v0.2.22 cabinets, original System 256 BIOS, NM00032 media, separate copied dongles/SRAM and profiles, `platform=super256`. The same cold-staged 360-byte EE RPC handoff from the previous qualification is used. The original media and executable are untouched; the staged copies are disposable. No list/transport flag/gameplay writes were added. One private PINE connection per guest.

## Startup fix

Launching the provider as soon as TC4LOAD appears can precede construction of the native link object. A real cold boot failed at the first one-second sample (`link object unavailable`). This was a read-only observation fault, not a packet failure. The provider now accepts only a zero object pointer before the first valid object, with a bounded 15-second boot allowance, and defers role-dependent RPCs until that object exists. A nonzero malformed pointer, later disappearance or replacement remains fatal. No role-dependent request is acknowledged before its role check. This does not authenticate a VM reset epoch. The CLI research duration cap is raised from 120 to 300 seconds for the slower software-rendered gameplay trials.

## Live outcomes

The first corrected 180-second run accepted normal JVS credits on both cabinets and reached their native mirrored single/cooperative selection menus. Master selected cooperative; the slave's selection timed out and it entered the solo tutorial. Master reported no cooperative partner. This was not a successful cooperative session. The link stayed at state 3, 14,307 sends and 14,304 receives, 159 linked one-second observations, both sampled native error fields zero. One datagram was dropped before peer open; remaining difference is at the final sampling boundary, not proof of lossless delivery.

On a second cold boot, simultaneous two-credit pulses on the two X11 displays, then mirrored gun aim (master right, slave left) and trigger pulses selected cooperative on both. Slave displayed the native confirmation `協力プレイを行ないます` (cooperative play will begin); both transitioned into matching weapon-selection tutorials with nearly matching timers, then `PROLOGUE` and the same airport cutscene. The provider never used direct game-state or input memory writes. Inputs were ordinary emulator keyboard/pointer events on dedicated displays, not scripted game-state changes. This verifies cooperative negotiation and startup, not completion of a combat stage or full playthrough.

The second 210-second run completed with 17,056 native sends and 17,055 receive completions, 189 consecutive linked one-second samples, final link state 3 on both and zero sampled native transport errors. One pre-open drop was reported. Both original game frame counters advanced. Counters and sampled transport states are recorded in the evidence directory. No proprietary game assets, screenshot images, original ELF bytes or raw packet contents are included. Screens were observed live; the counter evidence alone is not proof of application-level synchronization. The run does not establish reconnect, full-rate real-time performance, Windows operation, a fileless installer, or normal Start.cmd integration.

## Reproduce

Apply after the cumulative live RPC handoff research patch, or use the cumulative cooperative-start patch on main. Follow the cold-staging instructions in `tc4-live-rpc-handoff.md`. The provider can now be started promptly after the staged executable appears. Allow up to 300 seconds in slow software-rendered environments. Bind JVS `Coin1` to keyboard 5 and `Coin2` to 6; configure GunCon2 pointer/trigger and native cabinet roles normally. Use independent windows/displays, no second PINE connection. Wait for both games to accept credits before pressing two synchronized coin pulses, then select cooperative on both screens (master right, slave left) before either timer expires. In this test the USB1 guncon2 keyboard Z trigger and mouse click/pointer were used together, with X mapped to the pedal-related input; the individual binding responsible was not isolated. Preserve both VMs until the provider ends, then fully terminate them. No resets or savestates.

## Tests

Four new tests cover the boot sample, malformed pointer rejection, object replacement rejection, and deferral of role-dependent RPC until the native object exists. Existing 59 tests plus four = 63 passing with supplied local TC4LOAD and hash-matched main PINE client/codec. No full current-main regression run. No production routing changes.

## Remaining gates

Actual cooperative combat and game exit/re-entry, packet/frame validation in gameplay, disconnection/recovery, and safe pre-first-call fileless installation. The boot-staged shim is still a research substitute for EE LIBNET RPC, not genuine physical Ethernet/IOP service emulation. Do not ship normal startup activation until the remaining gates are qualified.
