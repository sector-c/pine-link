/* Original GT3 IOP SIF RPC transaction bridge, pre-IRX component.
 *
 * One outstanding PFIM/PFIS request per guest, generation scoped by the
 * independently established HostFS transport. This does not register SIF
 * servers or run on PCSX2 until wrapped in a real PS2 IOP IRX.
 *
 * All operations are called from one IOP worker context EXCEPT enqueue()
 * may be called from the SIF worker holding a separate kernel semaphore.
 * The enclosing IRX must serialize access and signal its waiting SIF worker.
 */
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

extern int gt3_rpc_encode(const gt3_rpc_message*, uint8_t*, unsigned);
extern int gt3_rpc_decode(const uint8_t*, unsigned, gt3_rpc_message*);

typedef struct {
    int (*connected)(void*);
    int (*send)(void*, const uint8_t*, unsigned);
    int (*poll)(void*);
    int (*receive)(void*, uint8_t*, unsigned);
    int (*event)(void*, uint32_t, const uint8_t*, unsigned);
    void *bridge;
    void *event_ctx;
} gt3_proxy_io;

typedef struct {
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

static void g3_copy(uint8_t* dst, const uint8_t* src, unsigned n) {
    unsigned i; for (i=0; i<n; i++) dst[i]=src[i];
}
static void g3_clear(uint8_t* dst, unsigned n) {
    unsigned i; for (i=0; i<n; i++) dst[i]=0;
}

int gt3_proxy_init(gt3_sif_proxy *p, const gt3_proxy_io *io) {
    if(!p || !io || !io->connected || !io->send || !io->poll ||
       !io->receive || !io->event || !io->bridge) return -1;
    g3_clear((uint8_t*)p, sizeof(*p));
    p->io=*io;
    p->next_id=1;
    p->max_pending_polls=6000; /* IOP worker should poll approximately every 1ms. */
    return 0;
}

int gt3_proxy_enqueue(gt3_sif_proxy *p, uint32_t service,
                      uint32_t selector, const uint8_t* payload,
                      unsigned count) {
    gt3_rpc_message *m;
    unsigned limit;
    if(!p || p->fault || p->state || !p->io.connected(p->io.bridge)) return -1;
    limit=(service==G3_PFIM ? (selector>>30 ? 0u : 8u) :
           service==G3_PFIS ? G3_PFIS_BYTES : 0xffffffffu);
    if(count!=limit || (count && !payload) || !p->next_id) return -1;
    m=&p->outbound;
    m->kind=G3_CALL; m->service=service; m->selector=selector;
    m->request_id=p->next_id; m->size=count;
    if(count)g3_copy(m->payload,payload,count);
    p->state=G3_REQ_QUEUED;
    p->pending_polls=0;
    return (int)p->next_id++;
}

/* Pump only from the owned IOP worker, not inside the EE SIF RPC function. */
int gt3_proxy_step(gt3_sif_proxy *p) {
    uint8_t wire[1024];
    gt3_rpc_message m;
    int n;
    if(!p || p->fault) return -1;
    if(p->state==G3_REQ_QUEUED || p->state==G3_REQ_SENT) {
        if(++p->pending_polls > p->max_pending_polls) {
            p->state=G3_REQ_FAILED;
            p->fault=9;
            return -1;
        }
    }
    /* Poll HELLO even while disconnected: this is the late-host path. */
    if(p->io.poll(p->io.bridge)<0) {
        if(p->state==G3_REQ_SENT)p->state=G3_REQ_FAILED;
        p->fault=3;
        return -1;
    }
    if(!p->io.connected(p->io.bridge)) {
        if(p->state==G3_REQ_SENT || p->state==G3_REQ_QUEUED) {
            p->state=G3_REQ_FAILED; p->fault=1;
            return -1;
        }
        return 0;
    }
    if(p->state==G3_REQ_QUEUED) {
        n=gt3_rpc_encode(&p->outbound,wire,sizeof(wire));
        if(n<=0 || p->io.send(p->io.bridge,wire,(unsigned)n)!=0) {
            p->state=G3_REQ_FAILED; p->fault=2;
            return -1;
        }
        p->state=G3_REQ_SENT;
    }
    n=p->io.receive(p->io.bridge,wire,sizeof(wire));
    if(n<0) {p->fault=4; if(p->state==G3_REQ_SENT)p->state=G3_REQ_FAILED;return -1;}
    if(!n)return 0;
    if(gt3_rpc_decode(wire,(unsigned)n,&m)!=0) {
        p->fault=5; if(p->state==G3_REQ_SENT)p->state=G3_REQ_FAILED;
        return -1;
    }
    if(m.kind==G3_EVENT && m.service==G3_PFWE) {
        if(p->io.event(p->io.event_ctx,m.selector,m.payload,m.size)!=0) {
            p->fault=6; if(p->state==G3_REQ_SENT)p->state=G3_REQ_FAILED;
            return -1;
        }
        return 1;
    }
    if(m.kind!=G3_REPLY || p->state!=G3_REQ_SENT ||
       m.request_id!=p->outbound.request_id ||
       m.service!=p->outbound.service ||
       m.size!=(m.service==G3_PFIS ? G3_REPLY_BYTES : 0u)) {
        p->fault=7; if(p->state==G3_REQ_SENT)p->state=G3_REQ_FAILED;
        return -1;
    }
    if(m.size)g3_copy(p->response,m.payload,m.size);
    p->reply_size=m.size;
    p->state=G3_REQ_DONE;
    return 2;
}

int gt3_proxy_complete(gt3_sif_proxy *p, uint32_t request_id,
                       uint8_t *reply, unsigned capacity) {
    int n;
    if(!p || !request_id || p->outbound.request_id!=request_id) return -1;
    if(p->state==G3_REQ_FAILED) {
        /* The surrounding IRX must return an explicit original-game failure. */
        p->state=0;
        p->outbound.request_id=0;
        return -1;
    }
    if(p->state!=G3_REQ_DONE) return 0;
    if(p->reply_size>capacity || (p->reply_size && !reply)) return -1;
    n=(int)p->reply_size;
    if(n)g3_copy(reply,p->response,(unsigned)n);
    p->state=0;
    p->outbound.request_id=0;
    p->reply_size=0;
    return n+1; /* Distinguish empty PFIM success (1) from not ready (0). */
}

int gt3_proxy_fail(gt3_sif_proxy *p) {
    if(!p)return -1;
    p->fault=8;
    if(p->state==G3_REQ_SENT || p->state==G3_REQ_QUEUED)
        p->state=G3_REQ_FAILED;
    return -1;
}
unsigned gt3_proxy_sizeof(void) { return sizeof(gt3_sif_proxy); }
unsigned gt3_proxy_state(const gt3_sif_proxy *p) { return p?p->state:0; }
unsigned gt3_proxy_fault(const gt3_sif_proxy *p) { return p?p->fault:0; }

int gt3_proxy_set_poll_limit(gt3_sif_proxy *p, unsigned limit) {
    if(!p || p->state || p->fault || limit<2 || limit>6000) return -1;
    p->max_pending_polls=limit;
    return 0;
}