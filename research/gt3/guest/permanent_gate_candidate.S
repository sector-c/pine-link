/* Offline candidate only, not the lost historical CORE gate.
 * Entered only via the original Arcade i.LINK JAL (RA = 0x001152d4).
 * Compare the exact proposed readiness pointer, never jump through its value.
 * Caller-saved t0/t1/t2 only; preserve all argument registers, SP and RA.
 * The host must prove a fresh zero readiness word before any activation.
 */
.set noreorder
.set noat
.text
.globl candidate_gate
candidate_gate:
    lui $8,0x004b
    lw $9,0x3c38($8)
    ori $8,$8,0x3340
    xor $9,$9,$8
    addiu $10,$31,-0x314
    movn $8,$10,$9
    jr $8
    nop
