/* Non-blocking i.LINK socket shim for games built on Sony's EE i.LINK socket
 * library (libilsock + IOP iLINK_Server). First user: Ridge Racer V Arcade
 * Battle (NM00001).
 *
 * The library makes one sceSifCallRpc per socket call, each to its own RPC
 * server ID. The host stages a copy of the game ELF in which every one of those
 * call sites jumps here instead (same arguments: a0 client, a1 RPC ID, a2 mode,
 * a3 send buffer, t0 send size, t1 receive buffer, t2 receive size). Every call
 * is answered inside the guest; nothing waits for the host:
 *
 *   socket/bind/connect/close/init  local socket table
 *   send/sendto                     copy into the send ring, reply at once
 *   recv/recvfrom                   take the oldest datagram from the receive
 *                                   ring; if it is empty, sleep on a semaphore
 *                                   that a BIOS alarm (every 8 hblanks) signals
 *                                   once the host has put one there
 *   local address / node info       words the host may set in the region
 *   batched send (op 11, TC3)       count datagrams of one length from one
 *                                   buffer into the send ring, reply at once
 *
 * The only waiting thread is the game's own receive thread, which already
 * waits on recv. The host never has to answer a call, so no game thread
 * waits for PINE (the cause of the 30 FPS cap in the blocking Cobra builds).
 *
 * Region (0x000C0000, kernel/ELF gap, built by rrv_native.region_image):
 *  +0x00 magic 'RRVI'   +0x04 version
 *  +0x08 send head (guest)     +0x0C send tail (host)
 *  +0x10 receive head (host)   +0x14 receive tail (guest)
 *  +0x18 semaphore id (-1 until created)   +0x1C fault (first error code)
 *  +0x20 node word (host)      +0x24/+0x28 local address words (host)
 *  +0x30 sends  +0x34 send drops  +0x38 receives  +0x3C waits  +0x40 calls
 *  +0x44 alarm handler address (staged)
 *  +0x48 wake mode: 0 = a BIOS alarm every 8 hblanks wakes a waiting receiver
 *        (RRV); 1 = no alarms, any other socket call (TC3 makes two from its
 *        main thread every frame) signals the receiver once a datagram is
 *        there. TC3 patches the kernel's alarm code at boot and stalls when
 *        the shim arms BIOS alarms.
 *  +0x60 socket table, 8 x 0x20: used, bound port, connected sockaddr (16)
 *  +0x160 RPC table, 16 x 8: RPC ID, operation (0 ends the table)
 *  +0x1E0 ee_sema_t {0, 1, 0, 0, 0, 0}
 *  +0x200 this code
 *  +0x1000 16 send slots of 0x220: length, socket, sockaddr (16), data at +0x20
 *  +0x3400 16 receive slots of 0x220: length, 0, source sockaddr (16), data at +0x20
 * Counters are free-running 32-bit; slot = counter & 15.
 *
 * Op 11 lives after the alarm handler. Wake-mode dispatch shifts the
 * handler offset; region_image stages the matching handler address.
 */
.set noreorder
.set noat
.set mips3
.text
.globl ilsock_shim
#define SLOTS_MASK 15
#define SLOT 0x220
#define MAXDATA 0x1EC
#define ALARM_HBLANKS 8

ilsock_shim:
    addiu $sp,$sp,-0x60
    sd    $31,0x40($sp)
    sd    $16,0x00($sp)
    sd    $17,0x10($sp)
    sd    $18,0x20($sp)
    sd    $19,0x30($sp)
    sw    $10,0x48($sp)          /* receive size */
    lui   $16,0x000c             /* s0 region */
    move  $17,$7                 /* s1 send buffer */
    move  $18,$9                 /* s2 receive buffer */
    lw    $8,0x40($16)
    addiu $8,$8,1
    sw    $8,0x40($16)
    addiu $8,$16,0x160
    addiu $10,$16,0x1e0
lookup:
    lw    $11,0($8)
    beq   $11,$5,found
    nop
    beq   $11,$0,unknown
    nop
    addiu $8,$8,8
    bne   $8,$10,lookup
    nop
unknown:
    b     fault
    addiu $2,$0,1
found:
    lw    $19,4($8)              /* s3 operation */
    lw    $8,0x48($16)           /* wake mode 1: any call but a receive */
    beq   $8,$0,dispatch         /* wakes a receiver once a datagram is */
    addiu $8,$19,-7              /* there (TC3: no BIOS alarms) */
    sltiu $8,$8,2
    bne   $8,$0,dispatch
    lw    $9,0x10($16)
    lw    $10,0x14($16)
    beq   $9,$10,dispatch
    lw    $4,0x18($16)
    bltz  $4,dispatch
    nop
    addiu $3,$0,0x42             /* SignalSema (a full semaphore just fails) */
    syscall
dispatch:
    addiu $8,$0,1
    beq   $19,$8,op_socket
    addiu $8,$0,2
    beq   $19,$8,op_close
    addiu $8,$0,3
    beq   $19,$8,op_bind
    addiu $8,$0,4
    beq   $19,$8,op_connect
    addiu $8,$0,5
    beq   $19,$8,op_send
    addiu $8,$0,6
    beq   $19,$8,op_sendto
    addiu $8,$0,7
    beq   $19,$8,op_recv
    addiu $8,$0,8
    beq   $19,$8,op_recv
    addiu $8,$0,9
    beq   $19,$8,op_addr
    addiu $8,$0,10
    beq   $19,$8,op_node
    nop
    bne   $19,$0,ext             /* op 11 (TC3 batched send) or unknown */
    addiu $2,$0,2
/* op 0: init, terminate, options: result 0 */
    lw    $8,0x48($sp)
    beq   $8,$0,done
    nop
    b     done
    sw    $0,0($18)

/* entry of socket s (a0) -> t0, or fault */
#define ENTRY(reg)              \
    sltiu $8,reg,8;             \
    beq   $8,$0,bad_socket;     \
    sll   $8,reg,5;             \
    addu  $8,$8,$16;            \
    addiu $8,$8,0x60

op_socket:
    addiu $8,$16,0x60
    move  $9,$0
1:  lw    $10,0($8)
    beq   $10,$0,2f
    nop
    addiu $9,$9,1
    sltiu $10,$9,8
    bne   $10,$0,1b
    addiu $8,$8,0x20
    addiu $9,$0,-1               /* table full */
    b     done
    sw    $9,0($18)
2:  addiu $10,$0,1
    sw    $10,0($8)
    sw    $0,4($8)
    sw    $0,8($8)
    sw    $0,12($8)
    sw    $0,16($8)
    sw    $0,20($8)
    b     done
    sw    $9,0($18)

op_close:
    lw    $4,0($17)
    ENTRY($4)
    sw    $0,0($8)
    b     done
    sw    $0,0($18)

op_bind:                         /* +0 socket, +4 address length, +8 sockaddr */
    lw    $4,0($17)
    ENTRY($4)
    lhu   $9,0xa($17)
    sw    $9,4($8)
    b     done
    sw    $0,0($18)

op_connect:
    lw    $4,0($17)
    ENTRY($4)
    addiu $4,$8,8
    addiu $5,$17,8
    bal   copy
    addiu $6,$0,16
    b     done
    sw    $0,0($18)

op_send:                         /* +0 socket, +8 length, +0xC data */
    lw    $4,0($17)
    ENTRY($4)
    addiu $5,$8,8                /* destination: connected sockaddr */
    lw    $6,8($17)
    b     enqueue
    addiu $7,$17,0xc

op_sendto:                       /* +0 socket, +4 sockaddr (12), +0x10 length, +0x14 data */
    lw    $4,0($17)
    ENTRY($4)
    addiu $5,$17,4
    lw    $6,0x10($17)
    addiu $7,$17,0x14
enqueue:                         /* a0 socket, a1 sockaddr, a2 length, a3 data */
    sltiu $8,$6,MAXDATA+1
    beq   $8,$0,fault
    addiu $2,$0,4
    move  $19,$6                 /* s3 length, the reply */
    lw    $8,0x08($16)
    lw    $9,0x0c($16)
    subu  $9,$8,$9
    sltiu $9,$9,SLOTS_MASK+1
    bne   $9,$0,1f
    nop
    lw    $9,0x34($16)           /* ring full: drop, as a datagram would be */
    addiu $9,$9,1
    sw    $9,0x34($16)
    b     done
    sw    $19,0($18)
1:  andi  $9,$8,SLOTS_MASK
    addiu $10,$0,SLOT
    mult  $9,$10
    mflo  $9
    addu  $9,$9,$16
    addiu $9,$9,0x1000           /* t1 slot */
    sw    $19,0($9)
    sw    $4,4($9)
    sw    $9,0x58($sp)
    sw    $7,0x5c($sp)
    addiu $4,$9,8
    bal   copy                   /* 12 address bytes; the last word is cleared */
    addiu $6,$0,12
    lw    $9,0x58($sp)
    sw    $0,0x14($9)
    addiu $4,$9,0x20
    lw    $5,0x5c($sp)
    bal   copy
    move  $6,$19
    sync
    lw    $8,0x08($16)
    addiu $8,$8,1
    sw    $8,0x08($16)
    lw    $8,0x30($16)
    addiu $8,$8,1
    sw    $8,0x30($16)
    b     done
    sw    $19,0($18)

op_recv:                         /* +0 socket, +4 length */
    lw    $8,4($17)
    sw    $8,0x50($sp)           /* requested length */
recv_check:
    lw    $8,0x10($16)
    lw    $9,0x14($16)
    beq   $8,$9,recv_wait
    andi  $9,$9,SLOTS_MASK
    addiu $10,$0,SLOT
    mult  $9,$10
    mflo  $9
    addu  $9,$9,$16
    addiu $9,$9,0x3400
    sw    $9,0x58($sp)
    lw    $10,0($9)
    lw    $11,0x50($sp)
    slt   $12,$11,$10
    beq   $12,$0,5f
    nop
    move  $10,$11                /* truncate to the requested length */
5:  sw    $10,0x54($sp)
    addiu $8,$0,8
    beq   $19,$8,1f
    nop
    addiu $4,$18,4               /* recv: +0 length, +4 data */
    addiu $5,$9,0x20
    bal   copy
    move  $6,$10
    lw    $10,0x54($sp)
    b     2f
    sw    $10,0($18)
1:  addiu $8,$0,16               /* recvfrom: +0 16, +4 address (12), +0x10 length, +0x14 data */
    sw    $8,0($18)
    addiu $4,$18,4
    addiu $5,$9,8
    bal   copy
    addiu $6,$0,12
    lw    $9,0x58($sp)
    lw    $6,0x54($sp)
    addiu $4,$18,0x14
    bal   copy
    addiu $5,$9,0x20
    lw    $10,0x54($sp)
    sw    $10,0x10($18)
2:  sync
    lw    $8,0x14($16)
    addiu $8,$8,1
    sw    $8,0x14($16)
    lw    $8,0x38($16)
    addiu $8,$8,1
    b     done
    sw    $8,0x38($16)
recv_wait:
    lw    $4,0x18($16)
    bgez  $4,arm
    nop
    addiu $4,$16,0x1e0
    addiu $3,$0,0x40             /* CreateSema */
    syscall
    bltz  $2,sema_fault
    nop
    sw    $2,0x18($16)
arm:
    lw    $8,0x48($16)
    bne   $8,$0,wait             /* wake mode 1: no alarm */
    nop
    addiu $4,$0,ALARM_HBLANKS
    lw    $5,0x44($16)           /* handler address (staged) */
    move  $6,$0
    addiu $3,$0,0x18             /* SetAlarm */
    syscall
    bltz  $2,alarm_fault
    nop
wait:
    lw    $8,0x3c($16)
    addiu $8,$8,1
    sw    $8,0x3c($16)
    lw    $4,0x18($16)
    addiu $3,$0,0x44             /* WaitSema */
    syscall
    b     recv_check
    nop
sema_fault:
    b     fault
    addiu $2,$0,5
alarm_fault:
    b     fault
    addiu $2,$0,6

op_addr:                         /* +0 0, +4/+8 local address */
    lw    $8,0x24($16)
    lw    $9,0x28($16)
    sw    $0,0($18)
    sw    $8,4($18)
    b     done
    sw    $9,8($18)

op_node:                         /* no-wait: node word into the receive buffer */
    lw    $8,0x20($16)
    b     done
    sw    $8,0($18)

bad_socket:
    addiu $2,$0,3
fault:                           /* keep the first fault code, return -1 */
    lw    $8,0x1c($16)
    bne   $8,$0,1f
    nop
    sw    $2,0x1c($16)
1:  b     out
    addiu $2,$0,-1
done:
    move  $2,$0
out:
    ld    $31,0x40($sp)
    ld    $16,0x00($sp)
    ld    $17,0x10($sp)
    ld    $18,0x20($sp)
    ld    $19,0x30($sp)
    jr    $31
    addiu $sp,$sp,0x60

/* copy a2 bytes from a1 to a0 (leaf: t5, t6) */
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

/* BIOS alarm handler (interrupt context): wake the receiver once a datagram
 * is there, otherwise re-arm. */
.globl handler
handler:
    addiu $sp,$sp,-0x10
    sd    $31,0($sp)
    lui   $8,0x000c
    lw    $9,0x10($8)
    lw    $10,0x14($8)
    bne   $9,$10,1f
    nop
    addiu $4,$0,ALARM_HBLANKS
    lw    $5,0x44($8)
    move  $6,$0
    addiu $3,$0,-0x1e            /* iSetAlarm */
    syscall
    bgez  $2,3f
    nop
1:  lui   $8,0x000c
    lw    $4,0x18($8)
    addiu $3,$0,-0x43            /* iSignalSema */
    syscall
3:  ld    $31,0($sp)
    jr    $31
    addiu $sp,$sp,0x10

/* op 11, batched send on a connected socket (Time Crisis 3's 0x76550730):
 * +0 socket, +4 result (cleared by the game), +8 length, +0xC count,
 * +0x10 count datagrams of that length back to back. Each becomes one send
 * ring slot addressed to the socket's connected sockaddr. A full ring drops
 * the rest, as an unplugged cable would. Reply +4 = length (the game's wrapper
 * reads the result there and expects the length). Entered with v0 = 2. */
ext:
    addiu $8,$0,11
    bne   $19,$8,fault
    nop
    lw    $4,0($17)
    ENTRY($4)
    sw    $4,0x4c($sp)           /* socket */
    lw    $6,8($17)
    sltiu $9,$6,MAXDATA+1
    beq   $9,$0,fault
    addiu $2,$0,4
    sw    $6,0x54($sp)           /* length */
    lw    $9,0xc($17)
    sltiu $10,$9,SLOTS_MASK+2
    beq   $10,$0,fault
    addiu $2,$0,7
    sw    $9,0x50($sp)           /* datagrams left */
    addiu $7,$17,0x10
    sw    $7,0x5c($sp)           /* next datagram */
sendn_next:
    lw    $9,0x50($sp)
    beq   $9,$0,sendn_done
    nop
    lw    $8,0x08($16)
    lw    $9,0x0c($16)
    subu  $9,$8,$9
    sltiu $9,$9,SLOTS_MASK+1
    bne   $9,$0,1f
    nop
    lw    $9,0x34($16)           /* ring full: drop the rest */
    lw    $10,0x50($sp)
    addu  $9,$9,$10
    b     sendn_done
    sw    $9,0x34($16)
1:  andi  $9,$8,SLOTS_MASK
    addiu $10,$0,SLOT
    mult  $9,$10
    mflo  $9
    addu  $9,$9,$16
    addiu $9,$9,0x1000           /* t1 slot */
    sw    $9,0x58($sp)
    lw    $10,0x54($sp)
    sw    $10,0($9)
    lw    $4,0x4c($sp)
    sw    $4,4($9)
    sll   $5,$4,5
    addu  $5,$5,$16
    addiu $5,$5,0x68             /* connected sockaddr: socket entry + 8 */
    addiu $4,$9,8
    bal   copy                   /* 12 address bytes; the last word is cleared */
    addiu $6,$0,12
    lw    $9,0x58($sp)
    sw    $0,0x14($9)
    addiu $4,$9,0x20
    lw    $5,0x5c($sp)
    bal   copy
    lw    $6,0x54($sp)
    sync
    lw    $8,0x08($16)
    addiu $8,$8,1
    sw    $8,0x08($16)
    lw    $8,0x30($16)
    addiu $8,$8,1
    sw    $8,0x30($16)
    lw    $8,0x5c($sp)
    lw    $9,0x54($sp)
    addu  $8,$8,$9
    sw    $8,0x5c($sp)
    lw    $8,0x50($sp)
    addiu $8,$8,-1
    b     sendn_next
    sw    $8,0x50($sp)
sendn_done:
    lw    $8,0x48($sp)           /* reply +4 = length, if the reply has room */
    sltiu $8,$8,8
    bne   $8,$0,done
    lw    $9,0x54($sp)
    b     done
    sw    $9,4($18)
