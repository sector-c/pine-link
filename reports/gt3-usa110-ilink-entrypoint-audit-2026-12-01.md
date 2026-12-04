# GT3 USA v1.10: original i.LINK transition and bootstrap-entry audit

**Status:** exact original executable static call graph verified. Read-only
PINE transition-timeline probe added. **No live bootstrap hook, safe unpaused
guest writes, emulator pause removal or automatic installer is claimed.**

## Provenance

Decoded **unmodified GT3 USA v1.10 CORE.GT3** from the user-supplied
original ISO, using the project's existing
`research.gt3.hook_audit.load_original_core()`:
- Original signed CORE SHA-256:
  `fdcea2aa43231873592adee0fb96499f2e40979e0269191af1eafcf95da12b0b`
- Authenticated decoded EE image (base `0x00100000`, size `0x2531e3`)
  SHA-256:
  `e7a00af1e924711e2441c9c0c00ad3a1f4b3f8b251cafac644a94d059abf3645`
- Existing 17-location original driver hook audit passed; seven thread syscall
  and original RPC target anchors matched. No copyrighted executable,
  ISO, BIOS or custom IRX is added to the repository.

The publicly available
[GT3 decomp T010 ArcadeControl](https://github.com/Silentwarior112/gt3-decomp/blob/main/core/src/game/menu/arcade/T010_arcade_control.cpp),
[T013 i.LINK pages](https://github.com/Silentwarior112/gt3-decomp/blob/main/core/src/game/menu/arcade/T013_arcade_ilink.cpp),
and [T028 button hooks](https://github.com/Silentwarior112/gt3-decomp/blob/main/core/src/game/menu/arcade/T028_arcade_menu_hooks.cpp)
were used for human-readable naming and control-flow hypotheses, **not**
as proof of addresses on the target revision. Each address below was
independently checked against the decoded actual USA 1.10 MIPS instructions.

## Verified first-entry control flow

| Actual US 1.10 instruction | Role | Validation |
| --- | --- | --- |
| `0x0010FB40` | `select_game_hook` button callback | original function prologue, pointer `0x0029283c` |
| `0x0010FB48` | `select_game_hook -> setModeByName` | JAL `0x0010fb60` |
| `0x0010FD18` | Arcade button callback record initializer | builds table at `0x002927b8` |
| `0x0010FDA4`..`0x0010FDB8` | Original `i_link_battle` callback registration | name at `0x0030bd98`, table record `0x002927e0` and callback slot **`0x002927e4`** with value **`0x0010fb40`** |
| `0x00114178`..`0x00114188` | Arcade object receives callback-table pointer | game loads base `0x002927b8` and stores it at `0x0b18` of a menu-owned object |
| `0x001151C0` | `ArcadeControl::mainLoop` | original function prologue |
| **`0x001152CC`** | **mainLoop -> runILink** | original JAL `0x0c0453f0`, destination `0x00114fc0`; exactly one direct caller of runILink |
| `0x001152D0` | original JAL delay slot | `0x0200202d`, original `move $a0,$s0` (controller object); must be preserved |
| `0x001152D4` | game continuation after runILink | `move $s1,$v0`; original result semantics must be preserved |
| `0x00115090` | runILink -> runConnectPage | JAL `0x001157d0` |
| `0x001150A4` | runILink -> runWaitOtherPage | JAL `0x00115a60`, only after success |
| **`0x00114AFC`** | **alternate runILinkOnly -> runConnectPage** | second direct caller of `0x001157d0`, bypasses `0x001152cc` |
| **`0x001157D0`** | **common runConnectPage entry** | original prologue `0x27bdfdb0`, exactly two direct JAL callers |
| `0x00115880` | access original pdi1394 session | JAL `0x0022d3b8` |
| `0x00115888` | begin original link-session setup | JAL `0x0022d360` |

The *normal* path is: menu selection callback `setModeByName("i_link_battle")`
-> mainLoop switch on I_LINK -> call `runILink(again)` ->
`runConnectPage` -> page preparation -> original pdi1394 object and
native session initialization -> actual PFIM/PFWE exchange ->
`runWaitOtherPage` -> course/class/car selection -> PFIS racing.

`runILink` takes `$a0` (controller) in the original JAL delay slot and
`$a1` (prior i.LINK race reentry flag) loaded at `0x001152c8`.
At `0x001152d4` the game expects the returned int in `$v0`.
A bootstrap trampoline replacing this call must faithfully preserve
these registers, stack, return-address and delay-slot semantics.
Changing the function entry or bypassing the original call would be
incorrect.

The initial i.LINK selector may also reach `runILinkOnly` and the
alternate `runConnectPage` call at `0x00114afc`; this bypasses the
normal `0x001152cc` dispatch. It must be instrumented separately or
the bootstrap must use the **common** connect entry.

## Candidate priorities

**Candidate A, normal first-entry dispatch: `0x001152cc`.**
Best initial *read-only* target: the mode decision has been made, and
the original pdi1394 session has not yet been initialized *by this
call chain*. The dispatch's original JAL, delay slot, reentry flag,
and result continuation are known. A direct hook here covers the
normal menu path only.

**Candidate B, common connection-function entry: `0x001157d0`.**
Covers the two verified original connect callers. It is later and
has a more demanding function-prologue/argument-preservation
requirement; it still precedes the original link object/session
setup calls. It is not yet proof of *all* possible indirect runtime
entrypoints or thread states.

**Candidate C, actual i.LINK menu callback registration:**
`0x002927e4`. After inspecting the original **instructions**, rather
than simply scanning for pointer-shaped data, we verified the actual
registration sequence:

- `0x0010fd18` establishes the callback table base `0x002927b8`.
- `0x0010fd40` computes callback target `0x0010fb40`.
- `0x0010fda4` computes the original
  `i_link_battle` name address `0x0030bd98`.
- `0x0010fda8` advances the table to the `i_link_battle` record.
- `0x0010fdb0` stores that name in `0x002927e0`.
- `0x0010fdb8` stores the callback function pointer
  `0x0010fb40` in **`0x002927e4`**.

The original *on-disk* image has zero at `0x002927e4`. The game
initializes it at runtime. A second original instruction sequence
at `0x00114178`–`0x00114188` also stores the table base
`0x002927b8` into a menu-owned object's `+0x0b18` field. This is
stronger evidence that the menu framework holds a reference to the
callback table, but it still does not establish whether the individual
callback pointer is copied into button objects before a later click. This is a real callback-registration slot,
but the PageManager could copy it when the Arcade menu is built, so
mutating the original slot later may have no effect. Moreover, live
data-slot mutation would still need a safely reserved guest bootstrap
function and must be scoped to the i.LINK button, not all modes.

**Correction of an earlier hypothesis:** The original code image also
contains `0x0010fb40` at `0x0029283c`, but that is a separate
function-address/metadata-like record. It was **not** proven to be
a menu callback. The actual callback registration is the set of
original `sw` instructions above, targeting `0x002927e4`.

**Research preference:** First investigate whether PageManager
reads/copies `0x002927e4` only during menu creation, before considering
any live hook. A data-only trigger may remove one JIT-coherence hazard,
but does not itself solve native guest memory reservation or safe
execution while other threads are running.


## Observability limitations and next tests

PINE can sample original EE memory, game metadata and VM status; it
does not report the EE instruction pointer, implement breakpoints or
serialize original EE threads during sampled reads. Therefore even an
observed `ar/top -> ar/connect` page-name change cannot by itself
prove execution of a particular JAL; the candidate page record can
outlive its active PageManager.

The new source-only `research.gt3.ilink_entry_audit` verifies exact
instructions, original JAL targets and two caller counts. It rejects
unknown image hashes or instruction changes and cannot install hooks.
Run locally with a **private** extracted original `CORE.GT3`:

```sh
python -m research.gt3.ilink_entry_audit /private/CORE.GT3
```

The read-only `research.gt3.ilink_transition_observe` can sample one or
two independently owned, pinned local stock PCSX2 Unix PINE sockets
across Arcade -> i.LINK selection. It verifies original code words
before/after each candidate-page observation, reports page-name and
native driver-pointer changes only after repeated coherent samples,
and explicitly reports `entrypoint_executed_proven=false`:

```sh
python -m research.gt3.ilink_transition_observe /private/pcsx2A.sock \
  /private/pcsx2B.sock --seconds 90 --interval 0.15
```

**Immediate remaining engineering gates:**
1. Observe the `ar/top -> ar/connect` change and original driver-pointer/
   session-state onset using unchanged game code (read-only trace).
2. Determine which path (`0x1152cc` versus alternate `0x114afc`)
   is used in first-entry versus in-game i.LINK reentry, using a real
   EE execution trace or debugger, not a page-name inference alone.
3. Audit the actual `i_link_battle` callback at `0x002927e4`:
   when PageManager reads/copies it, whether the source record persists
   across menu reentry, and whether a guest-owned *data-only* trigger is
   viable without disrupting other Arcade selections.
4. Prototype a tiny native bootstrap in an **owned, disposable,
   paused** guest, with a one-shot installing/ready/failed handshake and
   preserved original continuation. First-stage hook publication and EE
   recompiler coherence must be proven before attempting unpaused
   activation.
5. Only then replace manual pause with a supported game-controlled
   installation boundary; the already proven PFIM/PFIS/PFWE adapter,
   original-core scope, and fail-closed process ownership remain intact.

**No runtime memory write or hook publication is authorized by the
static evidence alone.**
