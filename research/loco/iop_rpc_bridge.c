/* SPDX-License-Identifier: GPL-3.0-only
 * PiNE.READER OFFLINE MIPS-I/R3000 candidate. Not installed into PCSX2x6.
 * Original rw.c service callbacks receive (function_no, buffer, request_len)
 * and return buffer pointer. This code intentionally has no OS imports.
 *
 * A future trusted guest allocator and quiescent loader must patch the three
 * globals to a validated resident mailbox/generation/token. They default to
 * NULL/0 so accidental execution is fail-closed.
 */
#include <stdint.h>

#define PIRD_MAGIC 0x44524950u /* ASCII 'PIRD' in little-endian */
#define PIRD_CAPACITY 256u
#define PIRD_VERSION 1u
#define PIRD_TX_FULL 1u
#define PIRD_RX_CORRUPT 2u

struct pine_iop_mailbox {
    uint32_t magic;
    uint32_t version;
    uint32_t generation;
    uint32_t token;
    uint32_t tx_head;   /* one producer: IOP */
    uint32_t tx_tail;   /* one producer: host */
    uint32_t rx_head;   /* one producer: host */
    uint32_t rx_tail;   /* one producer: IOP */
    uint32_t faults;    /* IOP only */
    uint32_t reserved[7];
    uint8_t tx_data[256];
    uint8_t rx_data[256];
};

typedef char assert_mailbox_size[(sizeof(struct pine_iop_mailbox) == 576) ? 1 : -1];

/* Loader-owned symbols are deliberately left unconfigured in the object. */
volatile struct pine_iop_mailbox * volatile pine_mailbox_ptr = (void *)0;
volatile uint32_t pine_expected_generation = 0;
volatile uint32_t pine_expected_token = 0;

static volatile struct pine_iop_mailbox *checked_mailbox(void)
{
    volatile struct pine_iop_mailbox *m = pine_mailbox_ptr;
    uint32_t gen = pine_expected_generation;
    uint32_t token = pine_expected_token;
    if (!m || !gen || !token)
        return (void *)0;
    if (m->magic != PIRD_MAGIC || m->version != PIRD_VERSION ||
        m->generation != gen || m->token != token)
        return (void *)0;
    return m;
}

/* The original Cobra 0x12 init_rw callback bypasses tx_rw completely:
 * it computes the BCC of init_data then transmits nine init bytes and the
 * one-byte enq_data (0x05) via UartWriteSeq. Intercepting only 0x13 misses
 * this mandatory initialization. The original init_rw callback returns 0.
 */
void *pine_init_rw_rpc(int fno, void *rpc_buffer, unsigned int request_length)
{
    (void)fno;
    (void)rpc_buffer;
    (void)request_length;
    static const uint8_t initial_commands[10] = {
        0x02, 0x07, 0x10, 0x00, 0x00, 0x00, 0x31, 0x03, 0x25, 0x05
    };
    volatile struct pine_iop_mailbox *m = checked_mailbox();
    if (m) {
        uint32_t head = m->tx_head;
        uint32_t tail = m->tx_tail;
        uint32_t queued = head - tail;
        if (queued > PIRD_CAPACITY || sizeof(initial_commands) > PIRD_CAPACITY - queued) {
            m->faults |= PIRD_TX_FULL;
        } else {
            for (unsigned int i = 0; i < sizeof(initial_commands); ++i)
                m->tx_data[(head + i) & (PIRD_CAPACITY - 1)] = initial_commands[i];
            __asm__ volatile ("" ::: "memory");
            m->tx_head = head + sizeof(initial_commands);
        }
    }
    return (void *)0; /* original 0x12 callback return contract */
}

void *pine_tx_rpc(int fno, void *rpc_buffer, unsigned int request_length)
{
    (void)fno;
    volatile struct pine_iop_mailbox *m = checked_mailbox();
    if (!m)
        return rpc_buffer;
    const uint8_t *buf = (const uint8_t *)rpc_buffer;
    uint32_t head = m->tx_head;
    uint32_t tail = m->tx_tail;
    uint32_t queued = head - tail;
    if (!buf || queued > PIRD_CAPACITY || request_length > PIRD_CAPACITY - queued) {
        m->faults |= PIRD_TX_FULL;
        return rpc_buffer;  /* no partial publish or silent truncation */
    }
    for (unsigned int i = 0; i < request_length; ++i)
        m->tx_data[(head + i) & (PIRD_CAPACITY - 1)] = buf[i];
    __asm__ volatile ("" ::: "memory");
    m->tx_head = head + request_length; /* publish only after payload */
    return rpc_buffer;
}

void *pine_rx_rpc(int fno, void *rpc_buffer, unsigned int request_length)
{
    (void)fno;
    (void)request_length;  /* original rw.c uses fixed 256-byte UART read */
    uint8_t *out = (uint8_t *)rpc_buffer;
    if (!out)
        return rpc_buffer;
    out[0] = 0; /* default empty response when not configured or on fault */
    volatile struct pine_iop_mailbox *m = checked_mailbox();
    if (!m)
        return rpc_buffer;
    uint32_t head = m->rx_head;
    uint32_t tail = m->rx_tail;
    uint32_t available = head - tail;
    if (available > PIRD_CAPACITY) {
        m->faults |= PIRD_RX_CORRUPT;
        return rpc_buffer;
    }
    if (available > 255)
        available = 255; /* original reply has ONE count byte; 256 wraps */
    for (uint32_t i = 0; i < available; ++i)
        out[i + 1] = m->rx_data[(tail + i) & (PIRD_CAPACITY - 1)];
    __asm__ volatile ("" ::: "memory");
    m->rx_tail = tail + available;
    out[0] = (uint8_t)available;
    return rpc_buffer;
}
