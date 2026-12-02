# Cobra EX/JP JVS Start static audit (2026-12-01)

> **Superseded implementation:** JVS Start-triggered insertion was removed after a failed live user test. This report is retained as historical input-mapping research, not current usage instructions. Native on-screen insertion remains under investigation.

**Status: narrowed, not proved unused.** No PINE input hook or executable patch is authorized by this report. This investigation used only the user-supplied `CTA.7z.001`–`.005` Cobra card/CHD assets and `PS2-RevEng.7z.001`–`.002` tools, plus PCSX2x6's public JVS source. Original game binary bytes are **not** committed.

## Original executables inspected

Extracted `CBRLOAD` directly from the CBR2 EX and CBR1 JP Sony PS2 memory-card images with the existing `cta-research/tools/executable-recovery/extract_cbrload.py` tool. Both are MIPS R5900 ELF binaries, approximately 4.8 MB.

- CBR2 EX SHA-256: `61876aaebfd02ad8793ac9b887ee01432d91e8f47c896d5e50e8678fa8f34e89`
- CBR1 JP SHA-256: `1ff83980f604e51e3ededc036f7006bc17c60a3a6c2da18b5cc438e75af04e39`

Examined MIPS disassembly with LLVM and performed a partially timed Ghidra 12.1.4 analysis (analysis reached the 25-second budget before full completion). These addresses are **EX EE virtual addresses**, not file offsets, emulator addresses or guaranteed JP equivalents.

## What the game does

- EX `0x002F9D30`: obtains a 16-bit switch-state word at offset `0x12` in the game's input structure, compares the new and previous words, and stores pressed/released edge masks.
- EX `0x002F9F70` reads the current state; `0x002F9FA0` returns freshly pressed edges; `0x002F9FB0` returns released edges; `0x002F9FC0` returns the repeated-event mask.
- EX `0x002F92F0` calls the pressed-edge accessor, tests `0x0800` and `0x0080`, and increments a game counter at `0x00CF4C90` on the `0x0080` case. Similar accessors at `0x002F9370` onward inspect the same masks in current/repeat/release states.
- JVS input parsing at EX `0x002AAA48` and conversion at `0x002AAF58` show explicit packing and transformation of switch bytes. In particular, EX `0x002AAF78` clears two low-order bits and `0x002AAF84` stores a transformed halfword at input-state offset `0x12`. Therefore the game's `0x0080` **must not be assumed to equal raw JVS Start**. The byte-order transformation must be verified for the exact player switch word; the JVS pedal could occupy a different internal bit position from its PCSX2 mask.
- Both ELFs contain explicit `0x0080` checks (189 `andi`/`ori`/`xori` immediates in each full LLVM disassembly), but many checks are unrelated to cabinet input. Counts alone establish no semantics.
- Targeted examination of direct callers to the game input accessor did **not identify an immediate `andi 0x8000`** right after the helper call in EX. This is limited negative evidence, not an exhaustive proof that Start is ignored.
- Game strings include `SWITCH TEST`, `SERVICE`, `GUN TRIGGER`, `FOOT PEDAL`, `ENTER SW:EXIT`, and `SELECT SW:CHOOSE ENTER SW:ENTER`; no demonstrated Start-specific service action was identified from these labels.

## Emulator mapping vs. original game

PCSX2x6 `ACJV.h` defines **raw JVS P1 Start = `0x0080`**, P1 Button 3 (Cobra pedal) = `0x8000`, P1 Left (Cobra trigger) = `0x0008`, P1 Right (gun sensor) = `0x0004`. Its `ACJV.cpp` Cobra `NM00021` lightgun mapping does **not** assign JVS Start to the pedal, trigger or sensor. This describes the emulator's hardware mapping, not whether Cobra's main executable independently consumes Start.

An earlier original EX session explicitly configured `P1_Start = Keyboard/Return`; pressing Return did not begin the title game whereas pedal input did (CTA research `PHASE02.md`). That proves only the tested screen, not the unused status of Start in all states, debug modes or overlays.

## Remaining qualification before using JVS Start for physical card insertion

1. Observe the original JVS P1 switch response and its guest-side transformed halfword **in the same authenticated running session**. Toggle JVS Start while holding trigger/pedal unchanged to establish exactly which **guest-state bit** moves and whether it reaches the pressed-edge accessor. Read-only, bounded PINE observations; no guest code writes.
2. Cross-reference consumption of the resolved guest bit in attract, YES/card waiting, active gameplay, service menus, and the hidden pause/debug behavior. Check both EX and JP; do not universally translate addresses.
3. Only when no conflicting action is demonstrated, implement a fresh-press gate scoped to original `0x33` WAITING and its confirmed game generation. Preserve per-card lock, explicit operator insertion, and fail-closed unknown input state. Keep automatic insertion as the fallback until proven.

**Conclusion:** The original ELF analysis meaningfully narrows the candidate, but claiming JVS Start is universally unused would currently overstate the evidence. No PiNE.LINK behavior was changed by this research.

## Follow-up: resolved raw JVS Start mapping and gated implementation

A closer original EX/JP disassembly pass resolves the numeric-bit ambiguity
above. These are read-only EE locations in the original per-revision executable,
NOT emulator memory hooks or hardcoded unverified device IDs:

| Original executable | Converter entry | Source P1 switch halfword | Converted P1 halfword |
| --- | --- | --- | --- |
| Cobra EX CBR2 | `0x002AAF58` | `0x00CF8532` | `0x00CF8B12` |
| Cobra JP CBR1 | `0x002AB0D8` | `0x00CF8732` | `0x00CF8D12` |

Both converters load the source halfword, mask it with `0xFFFC`, and
store it in the game input structure. The original JVS handler packs each
two-byte button state with **first byte shifted left by 8**; PCSX2x6
sends raw JVS P1 low byte first. Therefore **JVS P1 Start `0x0080`
appears in Cobra's internal halfword as `0x8000`**, and the game's
internal `0x0080` is consistent with raw JVS pedal `0x8000`.
Confusing those would make the pedal insert cards.

The built-in reader now defaults to **JVS P1 Start gated insertion**,
observing those EX/JP source and converted words through the existing pinned
PINE client. It requires identical source/converted values after masking and
a fresh released-to-pressed edge **after original `0x33` WAITING status was
actually delivered**. The card action is a separate atomic one-shot marker,
discarded on any subsequent original reader command. Original `0x80`
eject/removal is unchanged. `--reader-insert-mode automatic` remains an
explicit fallback.

**Important qualification:** The conversion addresses and masks are
supported by recovered original ELF disassembly. The resulting Start-trigger
path passed focused synthetic tests, but no completed live Windows
JVS-Start-to-card-load test has been observed for this new code. Actual
button behavior through stock PCSX2x6 and PINE still requires user/live
verification. This follow-up supersedes the earlier unresolved **bitmapping**
question, not the wider proof-of-unused-Start question.
