/* PiNE.LINK GT3 IOP-side HostFS wire peer, independently compiled C code.
 *
 * Standalone transport core: NOT a PDI1394.IRX and NOT wired to GT3 SIF.
 * A future audited IRX supplies ioman file descriptors and a fresh boot nonce
 * and calls tick() outside latency-sensitive PFIM/PFIS RPC callbacks.
 *
 * No malloc, guest executable writes, DMA or EE hooks. This code does not
 * authenticate hostile processes. It verifies accidental corruption and
 * binds each host restart to a new 128-bit challenge.
 */
#include <stdint.h>
#include <stddef.h>

#define GT3_SLOT 1104u
#define GT3_PAYLOAD 1024u
#define GT3_VERSION 1u
#define GT3_TX 0u
#define GT3_RX 1u
#define GT3_READY 1u
#define GT3_HELLO 2u
#define GT3_HELLO_ACK 3u
#define GT3_PING 4u
#define GT3_PONG 5u
#define GT3_DATA 6u
#define GT3_CLOSE 7u

/* read/write callbacks return exactly bytes transferred, -1 on failure.
 * A platform adapter implements them using IOP ioman lseek/read/write.
 * There is exactly one reader and one writer per mailbox file. */
typedef int (*gt3_file_read)(void *ctx, unsigned file, uint32_t offset,
                             uint8_t *dest, unsigned length);
typedef int (*gt3_file_write)(void *ctx, unsigned file, uint32_t offset,
                              const uint8_t *source, unsigned length);

typedef struct {
    uint64_t tx_seq;
    uint64_t last_rx_seq;
    uint64_t pending_tx_data; /* Preserve DATA until host ACKs its TX seq. */
    uint32_t pending_tx_pong; /* At most one PONG follows unacknowledged DATA. */
    uint8_t guest_id[16];
    uint8_t host_id[16];
    uint32_t connected;
    gt3_file_read reader;
    gt3_file_write writer;
    void *context;
    uint8_t inbound[1024];
    uint32_t inbound_length;
    uint32_t inbound_ready;
} gt3_peer;

/* Only the 64-byte header + actual payload + 16-byte tail is meaningful;
 * unused payload capacity is zero padded. Little-endian on both IOP and host. */
static const uint8_t header_magic[8] = {'P','I','N','E','G','T','3',1};
static const uint8_t tail_magic[4] = {'G','T','3','!'};

static int bytes_equal(const uint8_t *a, const uint8_t *b, unsigned n) {
    unsigned i;
    uint8_t diff = 0;
    for (i=0;i<n;i++) diff |= a[i] ^ b[i];
    return diff == 0;
}
static void bytes_copy(uint8_t *a, const uint8_t *b, unsigned n) {
    unsigned i;
    for (i=0;i<n;i++) a[i] = b[i];
}
static void bytes_zero(uint8_t *a, unsigned n) {
    unsigned i;
    for (i=0;i<n;i++) a[i] = 0;
}
static uint16_t get16(const uint8_t *b) {
    return (uint16_t)(b[0] | ((uint16_t)b[1] << 8));
}
static void put16(uint8_t *b, uint16_t v) {
    b[0] = (uint8_t)v; b[1] = (uint8_t)(v>>8);
}
static uint32_t get32(const uint8_t *b) {
    return (uint32_t)b[0] | ((uint32_t)b[1]<<8) |
           ((uint32_t)b[2]<<16) | ((uint32_t)b[3]<<24);
}
static void put32(uint8_t *b, uint32_t v) {
    unsigned i; for(i=0;i<4;i++) b[i] = (uint8_t)(v>>(i*8));
}
static uint64_t get64(const uint8_t *b) {
    return (uint64_t)get32(b) | ((uint64_t)get32(b+4)<<32);
}
static void put64(uint8_t *b, uint64_t v) {
    put32(b,(uint32_t)v); put32(b+4,(uint32_t)(v>>32));
}
static uint32_t crc_progress(uint32_t crc, const uint8_t *b, unsigned n) {
    unsigned i,j;
    for (i=0;i<n;i++) {
        crc ^= b[i];
        for (j=0;j<8;j++) crc = (crc>>1) ^ ((crc&1u) ? 0xedb88320u : 0u);
    }
    return crc;
}
static uint32_t crc_packet(const uint8_t *b, unsigned length) {
    uint32_t c=crc_progress(0xffffffffu,b,60);
    c=crc_progress(c,b+64,length);
    return c^0xffffffffu;
}
/* Return 1 for valid, no unsafe indexing on untrusted length. */
static int decode(const uint8_t *b) {
    unsigned n;
    uint32_t crc;
    if (!bytes_equal(b,header_magic,8) || b[8]!=GT3_VERSION ||
        b[9]<GT3_READY || b[9]>GT3_CLOSE ||
        (n=get16(b+10))>GT3_PAYLOAD || get64(b+12)==0 ||
        !bytes_equal(b+1100,tail_magic,4)) return 0;
    crc=get32(b+60);
    return get64(b+1088)==get64(b+12) && get32(b+1096)==crc &&
           crc_packet(b,n)==crc;
}
/* Latest fully validated double-slot record, ignore incomplete newer slot. */
static int newest(gt3_peer *p, unsigned file, uint8_t *out) {
    uint8_t candidate[GT3_SLOT];
    unsigned slot;
    uint64_t best=0;
    int found=0, dirty=0;
    for (slot=0;slot<2;slot++) {
        unsigned i;
        if (p->reader(p->context,file,slot*GT3_SLOT,candidate,GT3_SLOT)!=GT3_SLOT)
            return -1; /* Never restart a generation with unreadable history. */
        for (i=0;i<GT3_SLOT;i++)dirty |= candidate[i];
        if (decode(candidate) && get64(candidate+12)>best) {
            best=get64(candidate+12);
            bytes_copy(out,candidate,GT3_SLOT);
            found=1;
        }
    }
    return found ? 1 : dirty ? -1 : 0;
}
static int send_record(gt3_peer *p, unsigned kind,
                       const uint8_t *payload, unsigned length,
                       uint64_t acknowledgement) {
    uint8_t buffer[GT3_SLOT];
    uint32_t crc;
    unsigned wrote=0;
    uint32_t offset;
    if (length>GT3_PAYLOAD || (length && !payload) ||
        p->tx_seq==UINT64_MAX) return -1;
    p->tx_seq++;
    bytes_zero(buffer,GT3_SLOT);
    bytes_copy(buffer,header_magic,8);
    buffer[8]=GT3_VERSION;buffer[9]=(uint8_t)kind;
    put16(buffer+10,(uint16_t)length);
    put64(buffer+12,p->tx_seq);
    put64(buffer+20,acknowledgement);
    bytes_copy(buffer+28,p->guest_id,16);
    bytes_copy(buffer+44,p->host_id,16);
    if(length)bytes_copy(buffer+64,payload,length);
    crc=crc_packet(buffer,length);
    put32(buffer+60,crc);
    put64(buffer+1088,p->tx_seq);
    put32(buffer+1096,crc);
    bytes_copy(buffer+1100,tail_magic,4);
    offset=(unsigned)(p->tx_seq & 1u)*GT3_SLOT;
    while(wrote<GT3_SLOT) {
        int n=p->writer(p->context,GT3_TX,offset+wrote,
                        buffer+wrote,GT3_SLOT-wrote);
        if(n<=0 || (unsigned)n>GT3_SLOT-wrote) return -1;
        wrote+=(unsigned)n;
    }
    return 0;
}

/* Caller must supply a fresh, nonzero per-boot nonce. Reusing a nonce after
 * savestate/reset is unsupported: no authenticated VM epoch on stock PCSX2. */
int gt3_peer_boot(gt3_peer *p, gt3_file_read reader,
                  gt3_file_write writer, void *context,
                  const uint8_t *guest_nonce) {
    uint8_t buffer[GT3_SLOT];
    unsigned i;
    uint8_t nonzero=0;
    if(!p || !reader || !writer || !guest_nonce) return -1;
    for(i=0;i<16;i++)nonzero |= guest_nonce[i];
    if(!nonzero) return -1;
    bytes_zero((uint8_t*)p,(unsigned)sizeof(*p));
    p->reader=reader;p->writer=writer;p->context=context;
    bytes_copy(p->guest_id,guest_nonce,16);
    {
        int existing=newest(p,GT3_TX,buffer);
        if(existing<0) return -1;
        if(existing>0)p->tx_seq=get64(buffer+12);
    }
    return send_record(p,GT3_READY,0,0,0);
}

/* Poll only from an IOP worker context, not during native SIF RPC callbacks.
 * A host restart sends a NEW HELLO and this peer responds without rebooting.
 * This does not yet deliver PFIS/PFIM data to GT3's original driver. */
int gt3_peer_tick(gt3_peer *p) {
    uint8_t b[GT3_SLOT];
    unsigned kind,length;
    uint64_t seq;
    if(!p || !p->reader || !p->writer) return -1;
    {
        int existing=newest(p,GT3_RX,b);
        if(existing<=0) return existing; /* -1 is lost/corrupt host mailbox. */
    }
    seq=get64(b+12);
    if(seq<=p->last_rx_seq) return 0;
    p->last_rx_seq=seq;
    kind=b[9];length=get16(b+10);
    if(kind==GT3_HELLO && length==16 &&
       bytes_equal(b+28,p->guest_id,16)) {
        bytes_copy(p->host_id,b+44,16);
        p->connected=1;
        p->pending_tx_data=0; /* Fresh host epoch, no previous DATA receipt. */
        p->pending_tx_pong=0;
        p->inbound_length=0;
        p->inbound_ready=0;
        return send_record(p,GT3_HELLO_ACK,b+64,16,seq);
    }
    if(!p->connected || !bytes_equal(b+44,p->host_id,16) ||
       !bytes_equal(b+28,p->guest_id,16)) return 0;
    /* Host RX ACK is the guest TX sequence actually observed by the host.
     * A guest DATA followed by incidental PONG must remain in both mailbox
     * slots for the host's ordered scan, rather than erasing the request. */
    if(p->pending_tx_data && get64(b+20)>=p->pending_tx_data) {
        p->pending_tx_data=0;
        p->pending_tx_pong=0;
    }
    if(kind==GT3_PING) {
        /* Host scans both slots in order. Allow one PONG after the DATA,
         * but do not generate a third record before host ACK arrives. */
        if(p->pending_tx_data && p->pending_tx_pong) return 0;
        if(send_record(p,GT3_PONG,0,0,seq)!=0) return -1;
        if(p->pending_tx_data) p->pending_tx_pong=1;
        return 0;
    }
    if(kind==GT3_DATA) {
        /* Never silently replace a host frame the RPC worker has not read. */
        if(p->inbound_ready) return -1;
        bytes_copy(p->inbound,b+64,length);
        p->inbound_length=length;
        p->inbound_ready=1;
        /* Retain the host packet for the RPC worker. DATA and the first
         * PONG remain in distinct TX slots for the host's ordered scan. */
        if(p->pending_tx_data && p->pending_tx_pong) return -1;
        if(send_record(p,GT3_PONG,0,0,seq)!=0) return -1;
        if(p->pending_tx_data) p->pending_tx_pong=1;
        return 0;
    }
    if(kind==GT3_CLOSE) {
        p->connected=0;
        p->pending_tx_data=0;
        p->pending_tx_pong=0;
        p->inbound_ready=0;
        p->inbound_length=0;
        bytes_zero(p->host_id,16);
        return send_record(p,GT3_READY,0,0,seq);
    }
    return 0;
}

int gt3_peer_data(gt3_peer *p, const uint8_t *payload, unsigned length) {
    if(!p || !p->connected || !payload || length>GT3_PAYLOAD ||
       p->pending_tx_data) return -1;
    if(send_record(p,GT3_DATA,payload,length,p->last_rx_seq)!=0) return -1;
    p->pending_tx_data=p->tx_seq;
    p->pending_tx_pong=0;
    return 0;
}
unsigned gt3_peer_sizeof(void) {return (unsigned)sizeof(gt3_peer);}
unsigned gt3_wire_slot_bytes(void) {return GT3_SLOT;}

/* Retrieve exactly one host-to-guest DATA record after tick. On overflow,
 * tick rejects the new record; it must never silently drop a SIF response. */
int gt3_peer_take(gt3_peer *p, uint8_t *out, unsigned capacity) {
    unsigned n;
    if(!p || !p->inbound_ready) return 0;
    n=p->inbound_length;
    if(!out || capacity<n) return -1;
    bytes_copy(out,p->inbound,n);
    p->inbound_length=0;
    p->inbound_ready=0;
    return (int)n;
}
