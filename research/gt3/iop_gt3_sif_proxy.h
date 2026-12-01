#ifndef GT3_IOP_SIF_PROXY_H
#define GT3_IOP_SIF_PROXY_H
/* Internal original-service SIF transaction API shared by the wire codec,
 * worker and live IRX. No PS2SDK or host OS dependency. */
#include <stdint.h>

#define G3_PFIM 0x4d494650u
#define G3_PFIS 0x53494650u
#define G3_PFWE 0x45574650u
#define G3_CALL 1u
#define G3_REPLY 2u
#define G3_EVENT 3u
#define G3_PFIS_BYTES 124u
#define G3_REPLY_BYTES 992u
#define G3_MAX_BODY 1000u
#define G3_REQ_QUEUED 1u
#define G3_REQ_SENT 2u
#define G3_REQ_DONE 3u
#define G3_REQ_FAILED 4u

typedef struct {
    uint32_t kind, service, request_id, selector;
    uint32_t size;
    uint8_t payload[G3_MAX_BODY];
} gt3_rpc_message;

typedef struct {
    int (*connected)(void*);
    int (*send)(void*, const uint8_t*, unsigned);
    int (*poll)(void*);
    int (*receive)(void*, uint8_t*, unsigned);
    int (*event)(void*, uint32_t, const uint8_t*, unsigned);
    void *bridge;
    void *event_ctx;
} gt3_proxy_io;

typedef struct gt3_sif_proxy {
    gt3_proxy_io io;
    gt3_rpc_message outbound;
    uint8_t response[G3_REPLY_BYTES];
    uint32_t state;
    uint32_t next_id;
    uint32_t reply_size;
    uint32_t fault;
    uint32_t pending_polls;
    uint32_t max_pending_polls;
} gt3_sif_proxy;

int gt3_rpc_encode(const gt3_rpc_message *, uint8_t *, unsigned);
int gt3_rpc_decode(const uint8_t *, unsigned, gt3_rpc_message *);
int gt3_proxy_init(gt3_sif_proxy *, const gt3_proxy_io *);
int gt3_proxy_enqueue(gt3_sif_proxy *, uint32_t, uint32_t, const uint8_t *, unsigned);
int gt3_proxy_step(gt3_sif_proxy *);
int gt3_proxy_complete(gt3_sif_proxy *, uint32_t, uint8_t *, unsigned);
int gt3_proxy_fail(gt3_sif_proxy *);
unsigned gt3_proxy_sizeof(void);
unsigned gt3_proxy_state(const gt3_sif_proxy *);
unsigned gt3_proxy_fault(const gt3_sif_proxy *);
int gt3_proxy_set_poll_limit(gt3_sif_proxy *, unsigned);
unsigned gt3_rpc_message_sizeof(void);

#endif
