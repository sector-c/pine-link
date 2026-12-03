/* Research-only direct late i.LINK guest-side memalign request.
 * NO pnaches, no boot patch. Host must validate PINE guest/disposable
 * ownership + exact original JAL and stage's scratch buffer is blank.
 * Stage buffer is NOT GT3-owned. Not for production deployment.
 */
.set noreorder
.set noat
.text
.globl stage0
stage0:
    addiu $29,$29,-0x180
    sd $1,32($29)
    sd $2,40($29)
    sd $3,48($29)
    sd $4,56($29)
    sd $5,64($29)
    sd $6,72($29)
    sd $7,80($29)
    sd $8,88($29)
    sd $9,96($29)
    sd $10,104($29)
    sd $11,112($29)
    sd $12,120($29)
    sd $13,128($29)
    sd $14,136($29)
    sd $15,144($29)
    sd $16,152($29)
    sd $17,160($29)
    sd $18,168($29)
    sd $19,176($29)
    sd $20,184($29)
    sd $21,192($29)
    sd $22,200($29)
    sd $23,208($29)
    sd $24,216($29)
    sd $25,224($29)
    sd $28,248($29)
    sd $30,264($29)
    sd $31,272($29)
    mfhi $8
    mflo $9
    sd $8,0x140($29)
    sd $9,0x148($29)
    lui $12,0x0049
    ori $12,$12,0xf000
    lw $13,0($12)
    bne $13,$0,done
    nop
    addiu $13,$0,1
    sw $13,0($12)
    addiu $4,$0,64
    lui $5,0x0000
    ori $5,$5,0x8000
    jal 0x0026c428
    nop
    lui $12,0x0049
    ori $12,$12,0xf000
    sw $2,4($12)
    beq $2,$0,failed
    nop
    andi $13,$2,63
    bne $13,$0,failed
    nop
    addiu $13,$0,2
    sw $13,0($12)
    sync
    b done
    nop
failed:
    addiu $13,$0,5
    sw $13,0($12)
    sync
done:
    ld $8,0x140($29)
    ld $9,0x148($29)
    mthi $8
    mtlo $9
    ld $1,32($29)
    ld $2,40($29)
    ld $3,48($29)
    ld $4,56($29)
    ld $5,64($29)
    ld $6,72($29)
    ld $7,80($29)
    ld $8,88($29)
    ld $9,96($29)
    ld $10,104($29)
    ld $11,112($29)
    ld $12,120($29)
    ld $13,128($29)
    ld $14,136($29)
    ld $15,144($29)
    ld $16,152($29)
    ld $17,160($29)
    ld $18,168($29)
    ld $19,176($29)
    ld $20,184($29)
    ld $21,192($29)
    ld $22,200($29)
    ld $23,208($29)
    ld $24,216($29)
    ld $25,224($29)
    ld $28,248($29)
    ld $30,264($29)
    ld $31,272($29)
    /* preserve original a0 and return address for original runILink */
    j 0x00114fc0
    addiu $29,$29,0x180
    .org 0x2c0
.globl stage0_state
stage0_state:
    .word 0 /* state */
    .word 0 /* native pointer */
    .word 0 /* marker readback */
    .word 0
    .word 0x47543341 /* GT3A attestation */
    .org 0x400
