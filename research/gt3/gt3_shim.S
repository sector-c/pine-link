/* Native i.LINK shim for Gran Turismo 3 A-spec (USA 1.10, PBPX-95503).
 *
 * GT3 does not use Sony's socket stack. Its EE driver (pdi1394_rpc.c in the
 * public decompilation) talks to PDI1394.IRX through two RPC clients:
 * 'PFIM' (8-byte lobby messages) and 'PFIS' (the per-frame race exchange),
 * and the IOP calls back into an EE server 'PFWE' to deliver the peer's
 * messages and the bus status. On stock PCSX2 the IOP never sees a peer.
 *
 * PiNE.LINK points three calls at this code while the game boots:
 *
 *   gt3_exchange   the three calls to pdi1394_exchange in link_thread_step
 *                  (a0 send frame, a1 receive buffer 0x3E0, a2 0x7C, a3 mode,
 *                  t0 sequence). The frame goes into a send ring keyed by its
 *                  sequence; the call returns once the peer's frame with the
 *                  same sequence is in the receive ring: own frame in slot 0
 *                  (node 0), the peer's in slot 1 (node 1), as the real IOP
 *                  completes an exchange only when every node's frame is in.
 *                  Only the game's own link thread ever waits here; the race
 *                  loop polls that thread's semaphore and never blocks, so the
 *                  frame rate does not depend on PiNE.LINK.
 *   gt3_message    the sceSifCallRpc('PFIM', fno 0) in pdi1394_send_msg:
 *                  the 8-byte message goes into a message send ring.
 *   (deliver)      a thread of this shim, started on the first call, hands
 *                  each message the host put in the message receive ring to
 *                  the game's own PFWE server function with fno -4 (channel
 *                  1 = node 1), exactly as the IOP would.
 *
 * An alarm every 8 hblanks wakes the waiting link thread or the deliver
 * thread once the host has written something for them. If the host sets
 * +0x38 (the other console is gone), every exchange returns at once with the
 * END command (0x80) in the peer's frame, so the race ends the way a cable
 * pull does on real hardware.
 *
 * Region (0x000C0000, unused by GT3; built by gt3_native.region_image):
 *  +0x00 magic 'GT3N'  +0x04 version
 *  +0x08 frame send head (guest)    +0x0C frame send tail (host)
 *  +0x10 frame recv head (host)     +0x14 frame recv tail (guest)
 *  +0x18 msg send head (guest)      +0x1C msg send tail (host)
 *  +0x20 msg recv head (host)       +0x24 msg recv tail (guest)
 *  +0x28 frame semaphore  +0x2C message semaphore (-1 until created)
 *  +0x30 fault (first error)  +0x34 node word (host)  +0x38 peer gone (host)
 *  +0x3C started: 0 no, 1 starting, 2 running
 *  +0x40 exchanges  +0x44 waits  +0x48 messages sent  +0x4C messages delivered
 *  +0x50 frame send drops  +0x54 message send drops  +0x58 exchanges given up
 *  +0x5C alarms
 *  +0x60 frame waiter flag  +0x64 message post flag  +0x68 deliver thread id
 *  +0x6C last sequence completed
 *  configuration (immutable, staged by the host):
 *  +0x70 alarm handler  +0x74 deliver entry  +0x78 &g_linkThreadQuit
 *  +0x7C &g_linkGoSema  +0x80 pdi1394_rpc_server  +0x84 game _gp
 *  +0x90 ee_sema_t {0, 1, 0, 0, 0, 0}
 *  +0xA8 ThreadParam {0, deliver, stack, 0x800, _gp, 1, 0, 0, 0}
 *  +0xD0 PFWE message packet: channel (1), 8 message bytes
 *  +0x100 this code
 *  +0x800 8 frame send slots of 0x80: sequence, 0x7C frame bytes
 *  +0xC00 8 frame receive slots of 0x80
 *  +0x1000 16 message send slots of 8   +0x1080 16 message receive slots of 8
 *  +0x1100..+0x1900 deliver thread stack
 * Counters are free-running 32-bit.
 */
.set noreorder
.set noat
.set mips3
.text

#define ALARM_HBLANKS 8
#define FRAME 0x7C

.globl gt3_exchange
gt3_exchange:                    /* +0x000 */
    b     exchange
    nop
.globl gt3_message
gt3_message:                     /* +0x008 */
    b     message
    nop

/* ------------------------------------------------------------ exchange */
exchange:
    addiu $sp,$sp,-0x60
    sd    $31,0x50($sp)
    sd    $16,0x00($sp)
    sd    $17,0x10($sp)
    sd    $18,0x20($sp)
    sd    $19,0x30($sp)
    sd    $20,0x40($sp)
    lui   $16,0x000c             /* s0 region */
    move  $17,$4                 /* s1 own frame */
    move  $18,$5                 /* s2 receive buffer */
    move  $19,$7                 /* s3 mode */
    move  $20,$8                 /* s4 sequence */
    lw    $8,0x40($16)
    addiu $8,$8,1
    sw    $8,0x40($16)
    bal   start_once
    nop
    bltz  $2,give_up
    nop
/* Drop what cannot be this exchange's: frames of an older sequence, and on
 * a session's first exchange (mode 0, sequence 1) anything left from the
 * previous session. The peer cannot be more than one exchange ahead. */
purge:
    lw    $8,0x10($16)
    lw    $9,0x14($16)
    beq   $8,$9,push
    andi  $10,$9,7
    sll   $10,$10,7
    addu  $10,$10,$16
    lw    $11,0xc00($10)         /* slot sequence */
    bne   $19,$0,1f
    subu  $12,$11,$20
    beq   $12,$0,push
    nop
    b     2f
    nop
1:  bgez  $12,push
    nop
2:  addiu $9,$9,1
    b     purge
    sw    $9,0x14($16)
push:
    lw    $8,0x08($16)
    lw    $9,0x0c($16)
    subu  $9,$8,$9
    sltiu $9,$9,8
    bne   $9,$0,1f
    nop
    lw    $9,0x50($16)           /* ring full (host gone): the peer never sees it */
    addiu $9,$9,1
    b     wait
    sw    $9,0x50($16)
1:  andi  $10,$8,7
    sll   $10,$10,7
    addu  $10,$10,$16
    addiu $10,$10,0x800
    sw    $20,0($10)
    addiu $4,$10,4
    move  $5,$17
    bal   copy
    addiu $6,$0,FRAME
    sync
    lw    $8,0x08($16)
    addiu $8,$8,1
    sw    $8,0x08($16)
wait:
    lw    $8,0x38($16)
    bne   $8,$0,gone
    nop
    lw    $8,0x10($16)
    lw    $9,0x14($16)
    beq   $8,$9,sleep
    andi  $10,$9,7
    sll   $10,$10,7
    addu  $10,$10,$16
    addiu $10,$10,0xc00          /* t2 head slot */
    lw    $11,0($10)
    subu  $12,$11,$20
    beq   $12,$0,take
    nop
    bgez  $12,sleep              /* the peer is ahead: wait for ours to match */
    nop
    addiu $9,$9,1                /* older: drop */
    b     wait
    sw    $9,0x14($16)
sleep:
    lw    $8,0x78($16)           /* the session is over: give up */
    lw    $8,0($8)
    bne   $8,$0,give_up
    lw    $8,0x7c($16)
    lw    $8,0($8)
    addiu $9,$0,-1
    beq   $8,$9,give_up
    nop
    lw    $8,0x44($16)
    addiu $8,$8,1
    sw    $8,0x44($16)
    addiu $8,$0,1
    sw    $8,0x60($16)
    lw    $4,0x28($16)
    addiu $3,$0,0x44             /* WaitSema */
    syscall
    b     wait
    nop
take:
    addiu $4,$18,FRAME           /* node 1: the peer's frame */
    addiu $5,$10,4
    bal   copy
    addiu $6,$0,FRAME
    lw    $9,0x14($16)
    addiu $9,$9,1
    sync
    sw    $9,0x14($16)
answer:
    move  $4,$18                 /* node 0: this console's own frame */
    move  $5,$17
    bal   copy
    addiu $6,$0,FRAME
    addiu $8,$18,2*FRAME         /* nodes 2..7: nobody */
    addiu $9,$18,8*FRAME
1:  sb    $0,0($8)
    addiu $8,$8,1
    bne   $8,$9,1b
    nop
    sw    $20,0x6c($16)
    b     out
    move  $2,$0
gone:                            /* the peer left: its frame says END */
    addiu $8,$0,0x80
    b     answer
    sb    $8,FRAME+0x7b($18)
give_up:
    lw    $8,0x58($16)
    addiu $8,$8,1
    sw    $8,0x58($16)
    addiu $2,$0,1                /* as a call still in flight */
out:
    ld    $31,0x50($sp)
    ld    $16,0x00($sp)
    ld    $17,0x10($sp)
    ld    $18,0x20($sp)
    ld    $19,0x30($sp)
    ld    $20,0x40($sp)
    jr    $31
    addiu $sp,$sp,0x60

/* ------------------------------------------------------------- message */
message:                         /* a3: the 8-byte message (rpcSendBuf) */
    addiu $sp,$sp,-0x20
    sd    $31,0x10($sp)
    sd    $16,0x00($sp)
    lui   $16,0x000c
    bal   start_once
    sw    $7,0x18($sp)
    lw    $7,0x18($sp)
    lw    $8,0x18($16)
    lw    $9,0x1c($16)
    subu  $9,$8,$9
    sltiu $9,$9,16
    bne   $9,$0,1f
    nop
    lw    $9,0x54($16)           /* ring full: dropped, as on an unplugged cable */
    addiu $9,$9,1
    b     2f
    sw    $9,0x54($16)
1:  andi  $10,$8,15
    sll   $10,$10,3
    addu  $10,$10,$16
    lwl   $11,3($7)
    lwr   $11,0($7)
    lwl   $12,7($7)
    lwr   $12,4($7)
    sw    $11,0x1000($10)
    sw    $12,0x1004($10)
    sync
    addiu $8,$8,1
    sw    $8,0x18($16)
    lw    $9,0x48($16)
    addiu $9,$9,1
    sw    $9,0x48($16)
2:  move  $2,$0
    ld    $31,0x10($sp)
    ld    $16,0x00($sp)
    jr    $31
    addiu $sp,$sp,0x20

/* --------------------------------------------- semaphores, thread, alarm */
/* s0 = region. Returns v0 >= 0 once running, < 0 after a fault. */
start_once:
    lw    $8,0x3c($16)
    addiu $9,$0,2
    beq   $8,$9,9f
    move  $2,$0
    bne   $8,$0,9f               /* another thread is starting it */
    addiu $2,$0,-1
    addiu $8,$0,1
    sw    $8,0x3c($16)
    addiu $sp,$sp,-0x10
    sd    $31,0($sp)
    addiu $4,$16,0x90
    addiu $3,$0,0x40             /* CreateSema: frames */
    syscall
    bltz  $2,f_sema
    nop
    sw    $2,0x28($16)
    addiu $4,$16,0x90
    addiu $3,$0,0x40             /* CreateSema: messages */
    syscall
    bltz  $2,f_sema
    nop
    sw    $2,0x2c($16)
    addiu $4,$16,0xa8
    addiu $3,$0,0x20             /* CreateThread: deliver */
    syscall
    bltz  $2,f_thread
    nop
    sw    $2,0x68($16)
    move  $4,$2
    move  $5,$0
    addiu $3,$0,0x22             /* StartThread */
    syscall
    bltz  $2,f_thread
    nop
    addiu $4,$0,ALARM_HBLANKS
    lw    $5,0x70($16)
    move  $6,$0
    addiu $3,$0,0xfc             /* SetAlarm (GT3's libkernel alarm patch) */
    syscall
    bltz  $2,f_alarm
    nop
    addiu $8,$0,2
    sw    $8,0x3c($16)
    b     8f
    move  $2,$0
f_sema:
    b     7f
    addiu $9,$0,1
f_thread:
    b     7f
    addiu $9,$0,2
f_alarm:
    addiu $9,$0,3
7:  lw    $8,0x30($16)           /* keep the first fault; stay at 1 (never retried) */
    bne   $8,$0,1f
    nop
    sw    $9,0x30($16)
1:  addiu $2,$0,-1
8:  ld    $31,0($sp)
    addiu $sp,$sp,0x10
9:  jr    $31
    nop

/* --------------------------------------------------------- deliver thread */
.globl deliver
deliver:
    lui   $16,0x000c
1:  lw    $4,0x2c($16)
    addiu $3,$0,0x44             /* WaitSema */
    syscall
    sw    $0,0x64($16)
2:  lw    $8,0x20($16)
    lw    $9,0x24($16)
    beq   $8,$9,1b
    andi  $10,$9,15
    sll   $10,$10,3
    addu  $10,$10,$16
    lw    $11,0x1080($10)
    lw    $12,0x1084($10)
    addiu $8,$0,1
    sw    $8,0xd0($16)           /* channel 1: node 1 */
    sw    $11,0xd4($16)
    sw    $12,0xd8($16)
    addiu $9,$9,1
    sync
    sw    $9,0x24($16)
    addiu $4,$0,-4               /* PFWE fno -4: a message */
    addiu $5,$16,0xd0
    addiu $6,$0,12
    lw    $8,0x80($16)
    jalr  $8
    nop
    lw    $8,0x4c($16)
    addiu $8,$8,1
    b     2b
    sw    $8,0x4c($16)

/* copy a2 bytes from a1 to a0 (leaf: t5) */
copy:
    beq   $6,$0,2f
    nop
1:  lbu   $13,0($5)
    addiu $5,$5,1
    sb    $13,0($4)
    addiu $6,$6,-1
    bne   $6,$0,1b
    addiu $4,$4,1
2:  jr    $31
    nop

/* ------------------------------------------------ alarm (interrupt context) */
.globl handler
handler:
    addiu $sp,$sp,-0x10
    sd    $31,0($sp)
    lui   $8,0x000c
    lw    $9,0x5c($8)
    addiu $9,$9,1
    sw    $9,0x5c($8)
    lw    $9,0x20($8)            /* messages for the deliver thread */
    lw    $10,0x24($8)
    beq   $9,$10,1f
    lw    $9,0x64($8)
    bne   $9,$0,1f
    addiu $9,$0,1
    sw    $9,0x64($8)
    lw    $4,0x2c($8)
    addiu $3,$0,-0x43            /* iSignalSema */
    syscall
    lui   $8,0x000c
1:  lw    $9,0x60($8)            /* a waiting link thread: a frame, the peer */
    beq   $9,$0,3f               /* gone, or the session over */
    lw    $9,0x10($8)
    lw    $10,0x14($8)
    bne   $9,$10,2f
    lw    $9,0x38($8)
    bne   $9,$0,2f
    lw    $9,0x78($8)
    lw    $9,0($9)
    bne   $9,$0,2f
    lw    $9,0x7c($8)
    lw    $9,0($9)
    addiu $10,$0,-1
    bne   $9,$10,3f
    nop
2:  sw    $0,0x60($8)
    lw    $4,0x28($8)
    addiu $3,$0,-0x43            /* iSignalSema */
    syscall
3:  addiu $4,$0,ALARM_HBLANKS
    lui   $8,0x000c
    lw    $5,0x70($8)
    move  $6,$0
    addiu $3,$0,-0xfe            /* iSetAlarm (the patch's 0xFE) */
    syscall
    bgez  $2,4f
    lui   $8,0x000c
    lw    $9,0x30($8)
    bne   $9,$0,4f
    addiu $9,$0,4
    sw    $9,0x30($8)
4:  sync                         /* ExitHandler, as the game's own alarm handlers */
    .word 0x42000038             /* ei */
    ld    $31,0($sp)
    jr    $31
    addiu $sp,$sp,0x10
