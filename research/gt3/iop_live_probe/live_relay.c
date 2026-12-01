/* DA09: Original EE SIF callback to HostFS RPC handoff.
 *
 * The SIF RPC server has exactly ONE queue/thread for both PFIM and PFIS.
 * That thread publishes one request here and waits; it never performs file I/O.
 * Only the independent IOP host worker accesses gt3_sif_proxy or HostFS.
 *
 * This is a single-IOP-core, single-producer/single-consumer protocol. The
 * volatile phase is published LAST after a compiler barrier. No emulator
 * patching, synthetic peer data or replacement responses.
 */
#include "iop_gt3_sif_proxy.h"
#include <stdint.h>

#define LIVE_IDLE 0u
#define LIVE_POSTED 1u
#define LIVE_WORKING 2u
#define LIVE_DONE 3u
#define LIVE_FAILED 4u
#define LIVE_ABORTED 5u
#define LIVE_WAIT_STEPS 7000u
#define LIVE_WAIT_MICROS 1000u

typedef struct {
    gt3_sif_proxy proxy;
    uint8_t request[G3_PFIS_BYTES];
    uint8_t reply[G3_REPLY_BYTES];
    uint32_t service, selector, request_size, request_id, reply_size;
    volatile uint32_t phase;
    volatile uint32_t initialized;
    volatile uint32_t poisoned;
    volatile uint32_t failures;
    uint32_t accepted;
    uint32_t replied;
} gt3_live_state;

static gt3_live_state live __attribute__((aligned(16)));

static void compiler_fence(void) {
    __asm__ __volatile__("" ::: "memory");
}
static void copy_bytes(uint8_t *dst,const uint8_t *src,unsigned n) {
    unsigned i;for(i=0;i<n;i++)dst[i]=src[i];
}
static void zero_bytes(uint8_t *dst,unsigned n) {
    unsigned i;for(i=0;i<n;i++)dst[i]=0;
}
static void poison(void) {
    live.poisoned=1;
    live.failures++;
    compiler_fence();
    live.phase=LIVE_FAILED;
}

/* Call once from the HostFS worker after the guest transport is booted.
 * Reinitialization in the same IRX lifetime is forbidden. */
int gt3_live_open(const gt3_proxy_io *io) {
    if(live.initialized || !io || gt3_proxy_init(&live.proxy,io)!=0)
        return -1;
    live.phase=LIVE_IDLE;
    compiler_fence();
    live.initialized=1;
    return 0;
}
int gt3_live_connected(void) {
    return live.initialized && !live.poisoned &&
        live.proxy.io.connected(live.proxy.io.bridge);
}
/* The independent HostFS worker alone invokes this, including during a SIF
 * callback wait. When the EE PFWE server is not yet bound, the caller MUST
 * delay processing inbound events; no callback may be falsely acknowledged. */
int gt3_live_tick(void) {
    int n;
    uint32_t phase;
    if(!live.initialized || live.poisoned)return -1;
    phase=live.phase;
    if(phase==LIVE_POSTED) {
        if(!live.proxy.io.connected(live.proxy.io.bridge)) {
            live.phase=LIVE_FAILED;
            return 0;
        }
        n=gt3_proxy_enqueue(&live.proxy,live.service,live.selector,
                            live.request,live.request_size);
        if(n<=0){poison();return -1;}
        live.request_id=(uint32_t)n;
        compiler_fence();
        live.phase=LIVE_WORKING;
    }
    n=gt3_proxy_step(&live.proxy);
    if(n<0){poison();return -1;}
    if(live.phase==LIVE_WORKING) {
        n=gt3_proxy_complete(&live.proxy,live.request_id,
                             live.reply,sizeof(live.reply));
        if(n<0){poison();return -1;}
        if(n>0) {
            live.reply_size=(uint32_t)(n-1);
            live.replied++;
            compiler_fence();
            live.phase=LIVE_DONE;
        }
    }
    return n;
}
/* Only the single original SIF queue thread calls this method. Delay MUST
 * yield to the HostFS worker, not pump HostFS from the SIF callback. The
 * callback's memory remains owned by the SIF thread until completion.
 *
 * Returns original-service reply byte count (0 PFIM, 992 PFIS), or -1.
 * A failed RPC must NOT return a valid-looking buffer to the SIF dispatcher.
 * Exact EE error semantics of NULL server returns still require live tracing.
 */
int gt3_live_call(uint32_t service,uint32_t selector,
                  const uint8_t *request,unsigned count,
                  uint8_t *response,unsigned capacity,
                  int (*delay)(int)) {
    unsigned n,limit,iterations;
    if(!live.initialized || live.poisoned || !delay ||
       live.phase!=LIVE_IDLE || !gt3_live_connected())return -1;
    limit=service==G3_PFIM ? ((selector>>30)==0 ? 8u : 0u)
         :service==G3_PFIS ? G3_PFIS_BYTES : 0xffffffffu;
    if(count!=limit || (count&&!request) ||
       (service==G3_PFIS && (!response || capacity<G3_REPLY_BYTES)))
        return -1;
    live.service=service;live.selector=selector;live.request_size=count;
    if(count)copy_bytes(live.request,request,count);
    compiler_fence();
    live.phase=LIVE_POSTED;
    live.accepted++;
    for(iterations=0;iterations<LIVE_WAIT_STEPS;iterations++){
        uint32_t phase=live.phase;
        if(phase==LIVE_DONE){
            compiler_fence();
            n=live.reply_size;
            if(n!=(service==G3_PFIM?0u:G3_REPLY_BYTES)){
                poison();return -1;
            }
            if(n)copy_bytes(response,live.reply,n);
            live.phase=LIVE_IDLE;
            return (int)n;
        }
        if(phase==LIVE_FAILED || phase==LIVE_ABORTED){
            /* A genuine pre-handshake call can fail without poisoning the
             * later host connection. Once sent, failure is terminal. */
            if(!live.poisoned)live.phase=LIVE_IDLE;
            return -1;
        }
        if(delay((int)LIVE_WAIT_MICROS)<0)break;
    }
    /* Never reuse an in-flight slot after a SIF wait deadline. */
    live.poisoned=1;
    live.failures++;
    compiler_fence();
    live.phase=LIVE_ABORTED;
    return -1;
}
unsigned gt3_live_phase(void) {return live.phase;}
unsigned gt3_live_fault(void) {return live.poisoned ? live.proxy.fault+1u : 0u;}
unsigned gt3_live_requests(void) {return live.accepted;}
unsigned gt3_live_replies(void) {return live.replied;}
