    .set noreorder
    .section .text,"ax",@progbits
    .balign 4
    .globl _exp_pdi1394
_exp_pdi1394:
    .word 0x41c00000
    .word 0
    .2byte 0x0101
    .2byte 0
    .ascii "pdi1394\0"
    .word _start
    .word g3_dummy
    .word g3_dummy
    .word g3_dummy
    .word 0

    .macro IMPORT name version
    .balign 4
    .word 0x41e00000
    .word 0
    .2byte \version
    .2byte 0
    .ascii "\name"
    .fill 8-(.-(.-8)),1,0
    .endm

    .balign 4
_imp_loadcore:
    .word 0x41e00000
    .word 0
    .2byte 0x0101
    .2byte 0
    .ascii "loadcore"
    .globl RegisterLibraryEntries
RegisterLibraryEntries:
    .word 0x03e00008
    .word 0x24000006
    .word 0
    .word 0

    .balign 4
_imp_sifcmd:
    .word 0x41e00000
    .word 0
    .2byte 0x0101
    .2byte 0
    .ascii "sifcmd\0\0"
    .globl sceSifBindRpc
sceSifBindRpc:
    .word 0x03e00008
    .word 0x2400000f
    .globl sceSifCallRpc
sceSifCallRpc:
    .word 0x03e00008
    .word 0x24000010
    .globl sceSifSetRpcQueue
sceSifSetRpcQueue:
    .word 0x03e00008
    .word 0x24000013
    .globl sceSifRegisterRpc
sceSifRegisterRpc:
    .word 0x03e00008
    .word 0x24000011
    .globl sceSifGetNextRequest
sceSifGetNextRequest:
    .word 0x03e00008
    .word 0x24000014
    .globl sceSifExecRequest
sceSifExecRequest:
    .word 0x03e00008
    .word 0x24000015
    .globl sceSifRpcLoop
sceSifRpcLoop:
    .word 0x03e00008
    .word 0x24000016
    .word 0
    .word 0

    .balign 4
_imp_thbase:
    .word 0x41e00000
    .word 0
    .2byte 0x0101
    .2byte 0
    .ascii "thbase\0\0"
    .globl CreateThread
CreateThread:
    .word 0x03e00008
    .word 0x24000004
    .globl StartThread
StartThread:
    .word 0x03e00008
    .word 0x24000006
    .globl GetThreadId
GetThreadId:
    .word 0x03e00008
    .word 0x24000014
    .globl DelayThread
DelayThread:
    .word 0x03e00008
    .word 0x24000021
    .globl GetSystemTime
GetSystemTime:
    .word 0x03e00008
    .word 0x24000022
    .word 0
    .word 0

    .balign 4
_imp_stdio:
    .word 0x41e00000
    .word 0
    .2byte 0x0102
    .2byte 0
    .ascii "stdio\0\0\0"
    .globl printf
printf:
    .word 0x03e00008
    .word 0x24000004
    .word 0
    .word 0

    .balign 4
_imp_ioman:
    .word 0x41e00000
    .word 0
    .2byte 0x0101
    .2byte 0
    .ascii "ioman\0\0\0"
    .globl open
open:
    .word 0x03e00008
    .word 0x24000004
    .globl close
close:
    .word 0x03e00008
    .word 0x24000005
    .globl read
read:
    .word 0x03e00008
    .word 0x24000006
    .globl write
write:
    .word 0x03e00008
    .word 0x24000007
    .globl lseek
lseek:
    .word 0x03e00008
    .word 0x24000008
    .word 0
    .word 0
