/* GT3 stock-PCXS2 HostFS IOP ioman adapter for the compiled handshake.
 *
 * This IOP-side file bridge is NOT a replacement PDI1394.IRX. A future IRX
 * wrapper must supply the original PFIM/PFIS/PFWE SIF RPC services.
 * On a PS2 worker bind operations to ioman open/close/read/write/lseek imports
 * (PS2SDK ordinals 4/5/6/7/8). No guest executable patches or PINE writes.
 */
#include <stdint.h>
#include <stddef.h>

#define GT3_IO_FILE_BYTES 2208u
#define GT3_IO_SLOT_BYTES 1104u
#define GT3_IO_RDONLY 1
#define GT3_IO_RDWR 3
#define GT3_IO_TX "host:PINEGT3.TX"
#define GT3_IO_RX "host:PINEGT3.RX"

typedef int (*gt3_file_read)(void *, unsigned, uint32_t, uint8_t *, unsigned);
typedef int (*gt3_file_write)(void *, unsigned, uint32_t, const uint8_t *, unsigned);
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

extern int gt3_peer_boot(gt3_peer *, gt3_file_read, gt3_file_write, void *, const uint8_t *);
extern int gt3_peer_tick(gt3_peer *);
extern int gt3_peer_data(gt3_peer *, const uint8_t *, unsigned);
extern unsigned gt3_peer_sizeof(void);
extern int gt3_peer_take(gt3_peer *, uint8_t *, unsigned);

typedef struct {
    int (*open)(const char *, int);
    int (*close)(int);
    int (*read)(int, void *, unsigned);
    int (*write)(int, const void *, unsigned);
    int (*seek)(int, int, int);
} gt3_ioman_ops;

typedef struct {
    gt3_peer peer;
    gt3_ioman_ops ops;
    int tx_fd, rx_fd;
    uint32_t started;
} gt3_ioman_bridge;

static void zero_bytes(void *data, unsigned n) {
    unsigned i;
    uint8_t *p=(uint8_t *)data;
    for(i=0;i<n;i++) p[i]=0;
}

/* A single guest worker owns these handles. No writes to the host RX file.
 * The host CRC/generation protocol checks torn records, not hostile writes. */
static int transfer(gt3_ioman_bridge *b, unsigned file, uint32_t offset,
                    uint8_t *data, unsigned length, int writing) {
    unsigned done=0;
    int fd, got;
    if(!b || !b->started || file > 1 ||
       offset > GT3_IO_FILE_BYTES || length > GT3_IO_FILE_BYTES - offset ||
       (length && !data)) return -1;
    fd = (file == 0 ? b->tx_fd : b->rx_fd);
    if(writing && file != 0) return -1;
    if(b->ops.seek(fd,(int)offset,0)!=(int)offset) return -1;
    while(done < length) {
        unsigned left=length-done;
        got=writing ? b->ops.write(fd,data+done,left)
                    : b->ops.read(fd,data+done,left);
        if(got<=0 || (unsigned)got>left) return -1;
        done+=(unsigned)got;
    }
    return (int)done;
}
static int io_read(void *context, unsigned file, uint32_t offset,
                   uint8_t *dest, unsigned n) {
    return transfer((gt3_ioman_bridge *)context,file,offset,dest,n,0);
}
static int io_write(void *context, unsigned file, uint32_t offset,
                    const uint8_t *src, unsigned n) {
    return transfer((gt3_ioman_bridge *)context,file,offset,(uint8_t *)src,n,1);
}

int gt3_ioman_boot(gt3_ioman_bridge *b, const gt3_ioman_ops *io,
                   const uint8_t *unique_boot_nonce) {
    int fd;
    if(!b || !io || !io->open || !io->close || !io->read || !io->write ||
       !io->seek || !unique_boot_nonce || b->started) return -1;
    b->ops = *io;
    b->tx_fd = -1;
    b->rx_fd = -1;
    fd=io->open(GT3_IO_TX,GT3_IO_RDWR);
    if(fd<0) goto fail;
    b->tx_fd=fd;
    fd=io->open(GT3_IO_RX,GT3_IO_RDONLY);
    if(fd<0) goto fail;
    b->rx_fd=fd;
    b->started=1;
    if(gt3_peer_sizeof()!=sizeof(gt3_peer) ||
       gt3_peer_boot(&b->peer,io_read,io_write,b,unique_boot_nonce)!=0) goto fail;
    return 0;
fail:
    if(b->rx_fd>=0) io->close(b->rx_fd);
    if(b->tx_fd>=0) io->close(b->tx_fd);
    b->tx_fd=b->rx_fd=-1;
    b->started=0;
    zero_bytes(&b->peer,sizeof(b->peer));
    return -1;
}

int gt3_ioman_poll(gt3_ioman_bridge *b) {
    if(!b || !b->started) return -1;
    return gt3_peer_tick(&b->peer);
}
int gt3_ioman_send(gt3_ioman_bridge *b, const uint8_t *data, unsigned n) {
    if(!b || !b->started) return -1;
    return gt3_peer_data(&b->peer,data,n);
}
int gt3_ioman_receive(gt3_ioman_bridge *b, uint8_t *out, unsigned capacity) {
    if(!b || !b->started || !out) return -1;
    return gt3_peer_take(&b->peer,out,capacity);
}
unsigned gt3_ioman_connected(const gt3_ioman_bridge *b) {
    return (b && b->started && b->peer.connected) ? 1u : 0u;
}
int gt3_ioman_close(gt3_ioman_bridge *b) {
    int ret=0;
    if(!b || !b->started) return -1;
    if(b->ops.close(b->rx_fd)<0) ret=-1;
    if(b->ops.close(b->tx_fd)<0) ret=-1;
    b->tx_fd=b->rx_fd=-1;
    b->started=0;
    zero_bytes(&b->peer,sizeof(b->peer));
    return ret;
}
unsigned gt3_ioman_bridge_sizeof(void) { return (unsigned)sizeof(gt3_ioman_bridge); }
