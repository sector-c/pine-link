/* One-shot receive-thread restart for a late hook of retail PS2 Time Crisis II
 * and Time Crisis 3 (research/tchome/tchome_native.py, install_late).
 *
 * When PiNE.LINK hooks a game that has already run its link setup (it is at
 * the title or main menu), its sockets were created on the IOP and its receive
 * thread is asleep inside the IOP recvfrom, which never completes on stock
 * PCSX2. The host points the nine library calls at the shim, except the
 * per-frame node call on the main thread, which it points here. The next time
 * the main loop asks for the node this code, once:
 *
 *   TerminateThread + DeleteThread  the sleeping receive thread
 *   the game's own socket setup     three sockets, bind, broadcast connect,
 *                                   now answered by the shim
 *   the game's own thread start     a new receive thread, which waits on the
 *                                   shim's receive ring
 *
 * then marks itself done and continues into the shim as the node call. The
 * host then points the node call at the shim too. Every later call just goes
 * on to the shim.
 *
 * Data, after the shim's receive ring (region 0x000C0000):
 *  +0x5700 state: 1 requested, 3 running, 2 done (host waits for 2)
 *  +0x5704 address of the game's receive thread id word
 *  +0x5708 the game's socket setup   +0x570C the game's receive thread start
 *  +0x5710 TerminateThread result    +0x5714 DeleteThread result
 * Lives at +0x5600; all addresses are absolute (kseg0-free, as the game's).
 */
.set noreorder
.set noat
.set mips3
.text
.globl late_restart
#define SHIM 0x000c0200

late_restart:
    lui   $2,0x000c
    lw    $3,0x5700($2)
    addiu $3,$3,-1
    bne   $3,$0,go               /* not requested (or done): just the shim */
    nop
    addiu $sp,$sp,-0x60
    sd    $31,0x40($sp)
    sd    $4,0x00($sp)
    sd    $5,0x08($sp)
    sd    $6,0x10($sp)
    sd    $7,0x18($sp)
    sd    $8,0x20($sp)
    sd    $9,0x28($sp)
    sd    $10,0x30($sp)
    sd    $11,0x38($sp)
    addiu $3,$0,3
    sw    $3,0x5700($2)          /* running: never twice */
    lw    $4,0x5704($2)
    lw    $4,0($4)               /* receive thread id */
    addiu $3,$0,0x25             /* TerminateThread */
    syscall
    lui   $8,0x000c
    sw    $2,0x5710($8)
    lw    $4,0x5704($8)
    lw    $4,0($4)
    addiu $3,$0,0x21             /* DeleteThread */
    syscall
    lui   $8,0x000c
    sw    $2,0x5714($8)
    lw    $25,0x5708($8)
    jalr  $25                    /* game: sockets, bind, connect (to the shim) */
    nop
    lui   $8,0x000c
    lw    $25,0x570c($8)
    jalr  $25                    /* game: create and start the receive thread */
    nop
    lui   $8,0x000c
    addiu $3,$0,2
    sw    $3,0x5700($8)          /* done */
    ld    $4,0x00($sp)
    ld    $5,0x08($sp)
    ld    $6,0x10($sp)
    ld    $7,0x18($sp)
    ld    $8,0x20($sp)
    ld    $9,0x28($sp)
    ld    $10,0x30($sp)
    ld    $11,0x38($sp)
    ld    $31,0x40($sp)
    addiu $sp,$sp,0x60
go:
    j     SHIM
    nop
