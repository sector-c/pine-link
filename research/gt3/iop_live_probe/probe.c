/* DA09 research-only PDI1394.IRX, stock PCSX2 / GT3 USA v1.10.
 * Original PFIM/PFIS SIF callbacks now proxy through one HostFS IOP worker.
 * PFWE STATUS/MESSAGE/RESET bytes are supplied by the real paired host,
 * never synthesized by the IRX. No production auto-install or hot unload.
 */
#include <stdint.h>
#include "../iop_gt3_sif_proxy.h"

typedef struct {uint32_t attr,option;void (*thread)(void*);uint32_t stacksize,priority;} IopThread;
typedef struct {uint32_t thread_id,active;void *link,*start,*end,*next;} RpcQueue;
typedef struct {
    uint32_t sid;void *func,*buf;int size;void *cfunc,*cbuf;int size2;
    void *client,*pkt_addr;int rpc_number;void *recvbuf;int rsize,rmode,rid;
    void *link,*next,*base;
} RpcServer;
typedef struct {uint32_t lo,hi;} IopTime;
typedef struct {void *packet;uint32_t rpc_id;int sema_id;uint32_t mode;
    uint32_t command;void *buffer,*cbuf,*endfn,*endparam,*server;} SifRpcClient;
typedef struct {uint8_t guid[8][8];int node_count,node_mask,unk48;} G3Status;
_Static_assert(sizeof(G3Status)==76,"original EE Pdi1394Status is 76 bytes");
typedef struct {int (*open)(const char*,int),(*close)(int);
    int (*read)(int,void*,unsigned),(*write)(int,const void*,unsigned),
        (*seek)(int,int,int);} G3IomanOps;

extern int RegisterLibraryEntries(void*);
extern int CreateThread(IopThread*),StartThread(int,void*),GetThreadId(void),DelayThread(int);
extern int GetSystemTime(IopTime*);
extern void sceSifSetRpcQueue(RpcQueue*,int);
extern void sceSifRegisterRpc(RpcServer*,int,void *(*)(int,void*,int),void*,void*,void*,RpcQueue*);
extern void sceSifRpcLoop(RpcQueue*);
extern RpcServer *sceSifGetNextRequest(RpcQueue*);
extern void sceSifExecRequest(RpcServer*);
extern int sceSifBindRpc(SifRpcClient*,int,int);
extern int sceSifCallRpc(SifRpcClient*,int,int,void*,int,void*,int,void*,void*);
extern int open(const char*,int),close(int),read(int,void*,unsigned),write(int,const void*,unsigned),lseek(int,int,int);
extern unsigned char _exp_pdi1394[];
extern int gt3_ioman_boot(void*,const G3IomanOps*,const unsigned char*);
extern int gt3_ioman_poll(void*);
extern int gt3_ioman_send(void*,const uint8_t*,unsigned);
extern int gt3_ioman_receive(void*,uint8_t*,unsigned);
extern int gt3_ioman_close(void*);
extern unsigned gt3_ioman_bridge_sizeof(void);
extern unsigned gt3_ioman_connected(const void*);
extern int gt3_live_open(const gt3_proxy_io*);
extern int gt3_live_tick(void);
extern int gt3_live_call(uint32_t,uint32_t,const uint8_t*,unsigned,
                         uint8_t*,unsigned,int (*)(int));
extern unsigned gt3_live_fault(void);
extern unsigned gt3_live_phase(void);

/* Research: genuine two-guest STATUS traffic corrupted the first native
 * SIF queue in .bss (thread_id became ASCII "0001"/"0002" exactly).
 * Place the persistent original PFIM/PFIS registration descriptors in
 * initialized .data while investigating that earlier unrelated overwrite.
 * No game/EE memory is patched; service registrations remain original. */
/* A native SIF queue must never alias its first server object. The
 * previously adjacent 0x18-byte queue and 0x44-byte PFIM server let even
 * a single out-of-layout store clobber the PFIM SID without a canary.
 * This is an experiment, not an assertion that the BIOS writes beyond
 * the documented six-word queue structure. */
typedef struct {
    RpcQueue value;
    volatile uint32_t fence[16];
} GuardedRpcQueue;
static GuardedRpcQueue q1_region={
    .value={.thread_id=0xffffffffu},
    .fence={0x51503130u,0x51503131u,0x51503132u,0x51503133u}
};
#define q1 (q1_region.value)
static RpcQueue q0;
static RpcServer s0={.sid=0x4D494650u},s1={.sid=0x53494650u};
/* DMA target needs runtime alignment, irrespective of IRX load base. */
static uint8_t pfim_storage[64+63] __attribute__((aligned(16)));
static uint8_t pfis_storage[1024+63] __attribute__((aligned(16)));
static uint8_t *pfim_buf,*pfis_buf;
static void init_dma_buffers(void) {
    pfim_buf=(uint8_t*)(((uintptr_t)pfim_storage+63u)&~(uintptr_t)63u);
    pfis_buf=(uint8_t*)(((uintptr_t)pfis_storage+63u)&~(uintptr_t)63u);
}
static uint32_t host_bridge_buffer[1024] __attribute__((aligned(16)));
static uint8_t nonce[16];
static SifRpcClient ee_pfwe __attribute__((aligned(64)));
static volatile int status_accepted,host_ready,callback_failure;
/* HostFS receipts acknowledge mailbox delivery, not completion of the EE
 * PFWE callback. Key/control traffic can therefore arrive faster than a
 * synchronous EE CallRpc. Preserve all original events in a bounded FIFO;
 * the old single-event slot poisoned an otherwise valid PFIM connection. */
#define PFWE_DEPTH 64u
typedef struct {uint32_t selector,count;uint8_t payload[76];} PfweRecord;
static PfweRecord pfwe_records[PFWE_DEPTH] __attribute__((aligned(16)));
static volatile uint32_t pfwe_head,pfwe_tail,pfwe_enqueued,pfwe_completed;
static volatile uint32_t pfwe_overflow,pfwe_phase;
static volatile uint32_t pfwe_count;
static volatile uint32_t pfim_count,pfis_count,pfim_fail,pfis_fail,last_pfim_selector,last_pfis_selector;
static volatile uint32_t pfim_tid_seen,pfis_tid_seen,created_pfim_tid,
                         created_pfis_tid,queue_polls[2],queue_exec[2];
static volatile uint32_t qtid_at_setup,qtid_after_registration,
                         qtid_after_assignment,qtid_before_first_poll,
                         qtid_after_first_poll,qtid_first_bad_poll;
/* BSS-only counters were themselves overwritten by incoming PINE headers.
 * Chronological SIF queue evidence must live in initialized .data. */
static struct {
    uint32_t begin;
    volatile uint32_t values[8];
    uint32_t end;
} qtid_witness={
    0x57495431u,
    {0xdead0001u,0xdead0002u,0xdead0003u,0xdead0004u,
     0xdead0005u,0xdead0006u,0xdead0007u,0xdead0008u},
    0x57495432u
};
static const G3IomanOps host_io={open,close,read,write,lseek};

int g3_dummy(void){return 0;}
/* NULL on relay failure: never return a fabricated PFIS frame. The original
 * SIF dispatcher and EE client error path still need real-game validation. */
static void *pfim(int fno,void *ptr,int size){
    int n;
    pfim_count++;last_pfim_selector=(uint32_t)fno;
    if(size<0)return 0;
    n=gt3_live_call(G3_PFIM,(uint32_t)fno,(const uint8_t*)ptr,
                    (unsigned)size,pfim_buf,64u,DelayThread);
    if(n!=0)pfim_fail++;
    return n==0 ? pfim_buf : 0;
}
static void *pfis(int fno,void *ptr,int size){
    int n;
    pfis_count++;last_pfis_selector=(uint32_t)fno;
    if(size<0)return 0;
    n=gt3_live_call(G3_PFIS,(uint32_t)fno,(const uint8_t*)ptr,
                    (unsigned)size,pfis_buf,1024u,DelayThread);
    if(n!=(int)G3_REPLY_BYTES)pfis_fail++;
    return n==(int)G3_REPLY_BYTES ? pfis_buf : 0;
}
/* Restore separate native PFIM/PFIS queues as in the DA07 live-loaded
 * module. Host worker remains sole transport owner; the relay refuses
 * concurrent requests and does not manufacture a completion. */
/* Research experiment: original dedicated PFIM SIF worker went inert.
 * A combined native queue with explicit polling isolates IOP SIF transport
 * from application relay. No original EE completion is manufactured. */
static void thread_pfis(void *unused){
    int tid=GetThreadId();
    (void)unused;
    pfis_tid_seen=(uint32_t)tid;
    qtid_witness.values[0]=(uint32_t)tid;
    if(tid<=0)return;
    sceSifSetRpcQueue(&q1,tid);
    qtid_at_setup=q1.thread_id;
    qtid_witness.values[1]=q1.thread_id;
    sceSifRegisterRpc(&s0,0x4D494650,pfim,pfim_buf,0,0,&q1);
    sceSifRegisterRpc(&s1,0x53494650,pfis,pfis_buf,0,0,&q1);
    qtid_after_registration=q1.thread_id;
    qtid_witness.values[2]=q1.thread_id;
    q1.thread_id=(uint32_t)tid;
    qtid_after_assignment=q1.thread_id;
    qtid_witness.values[3]=q1.thread_id;
    for(;;){
        RpcServer *req;
        if(queue_polls[1]==0){
            qtid_before_first_poll=q1.thread_id;
            qtid_witness.values[4]=q1.thread_id;
        }
        req=sceSifGetNextRequest(&q1);
        queue_polls[1]++;
        if(queue_polls[1]==1){
            qtid_after_first_poll=q1.thread_id;
            qtid_witness.values[5]=q1.thread_id;
        }
        if(queue_polls[1]==100){
            qtid_witness.values[6]=(uint32_t)GetThreadId();
            qtid_witness.values[7]=q1.thread_id;
        }
        if(q1.thread_id!=(uint32_t)tid && !qtid_first_bad_poll)
            qtid_first_bad_poll=queue_polls[1];
        if(req){
            if(req==&s0)queue_exec[0]++;
            else if(req==&s1)queue_exec[1]++;
            sceSifExecRequest(req);
        } else DelayThread(1000);
    }
}
static int live_connected(void *ctx) {
    return (int)gt3_ioman_connected(ctx);
}
static int live_send(void *ctx,const uint8_t *data,unsigned n) {
    return gt3_ioman_send(ctx,data,n);
}
static int live_poll(void *ctx) {
    return gt3_ioman_poll(ctx);
}
static int live_receive(void *ctx,uint8_t *data,unsigned n) {
    return gt3_ioman_receive(ctx,data,n);
}
/* PFWE callbacks must NOT block the sole HostFS polling worker.
 * The original EE callback can synchronously request a PFIM reply, so
 * complete the original SIF callback on a separate IOP worker.
 * A full event queue is rejected rather than silently dropping STATUS. */
static int live_pfwe(void *unused,uint32_t selector,
                     const uint8_t *payload,unsigned count) {
    unsigned i,needed,tail;
    PfweRecord *slot;
    (void)unused;
    if(selector==0xffffffffu)needed=76u;
    else if(selector==0xfffffffcu)needed=12u;
    else if(selector==0xfffffffeu)needed=0u;
    else return -1;
    if(count!=needed || (count && !payload) || !ee_pfwe.server ||
       callback_failure)return -1;
    tail=pfwe_tail;
    if(tail-pfwe_head>=PFWE_DEPTH) {
        pfwe_overflow++;
        return -1; /* Explicit fail closed; never silently drop MSG/STATUS. */
    }
    slot=&pfwe_records[tail%PFWE_DEPTH];
    slot->selector=selector;
    slot->count=count;
    for(i=0;i<count;i++)slot->payload[i]=payload[i];
    __asm__ __volatile__("" ::: "memory");
    pfwe_tail=tail+1;
    pfwe_enqueued++;
    return 0;
}
static void thread_pfwe(void* unused) {
    (void)unused;
    for(;;) {
        unsigned head=pfwe_head;
        if(head!=pfwe_tail) {
            G3Status stack_status __attribute__((aligned(16)));
            volatile uint8_t *bytes=(volatile uint8_t*)&stack_status;
            PfweRecord *slot=&pfwe_records[head%PFWE_DEPTH];
            unsigned i,count=slot->count;
            uint32_t selector=slot->selector;
            int result;
            pfwe_phase=2;
            for(i=0;i<76u;i++)bytes[i]=i<count?slot->payload[i]:0;
            result=sceSifCallRpc(&ee_pfwe,(int)selector,0,
                                 &stack_status,(int)count,0,0,0,0);
            if(result!=0)callback_failure=1;
            else if(selector==0xffffffffu)status_accepted=1;
            __asm__ __volatile__("" ::: "memory");
            pfwe_head=head+1;
            pfwe_completed++;
            pfwe_phase=0;
        }
        DelayThread(1000);
    }
}
/* Optional research-only HostFS telemetry. No diagnostic data touches
 * the original G3RP frames. Precreate host:PINEGT3.DBG in isolated media;
 * production profiles do not carry the diagnostic file. */
static int dbg_fd=-1;
static void debug_snapshot(void) {
    uint32_t b[78];
    if(dbg_fd<0)return;
    b[0]=0x47443347;b[1]=0x31474244;
    b[2]=pfim_count;b[3]=pfis_count;
    b[4]=pfim_fail;b[5]=pfis_fail;
    b[6]=last_pfim_selector;b[7]=last_pfis_selector;
    b[8]=gt3_live_fault();b[9]=gt3_live_phase();
    b[10]=pfwe_phase;b[11]=status_accepted;
    b[12]=callback_failure;b[13]=host_ready;
    b[14]=gt3_ioman_connected(host_bridge_buffer);
    b[15]=0x12345678;
    /* Original IOP RPC scheduler telemetry: a stalled first PFIM call
     * cannot be distinguished from an EE-side non-send by callback count.
     * SIF queues hold the pending request even before pfim() is entered.
     * Pointer fields are diagnostic only; never dereference host-supplied
     * pointers, and never modify the game's EE packet structures. */
    b[16]=q0.thread_id;b[17]=q0.active;
    b[18]=(uint32_t)(uintptr_t)q0.link;
    b[19]=(uint32_t)(uintptr_t)q0.start;
    b[20]=(uint32_t)(uintptr_t)q0.end;
    b[21]=(uint32_t)(uintptr_t)q1.start;
    b[22]=q1.thread_id;b[23]=q1.active;
    b[24]=s0.sid;b[25]=(uint32_t)(uintptr_t)s0.base;
    b[26]=(uint32_t)(uintptr_t)s0.buf;
    b[27]=(uint32_t)(uintptr_t)s0.client;
    b[28]=(uint32_t)(uintptr_t)s0.pkt_addr;
    b[29]=(uint32_t)s0.rpc_number;
    b[30]=pfwe_tail-pfwe_head;b[31]=0x21474451u;
    b[32]=pfim_tid_seen;b[33]=pfis_tid_seen;
    b[34]=s1.sid;b[35]=q1.thread_id;
    b[36]=created_pfim_tid;b[37]=created_pfis_tid;
    b[38]=queue_polls[0];b[39]=queue_exec[0];
    b[40]=queue_polls[1];b[41]=queue_exec[1];
    /* Verify actual runtime object adjacency, queue ownership and whether
     * the next words after the documented 0x18-byte ABI were touched. */
    b[42]=(uint32_t)(uintptr_t)&q1;
    b[43]=(uint32_t)(uintptr_t)&s0;
    b[44]=(uint32_t)(uintptr_t)&s1;
    b[45]=q1_region.fence[0];b[46]=q1_region.fence[1];
    b[47]=q1_region.fence[2];b[48]=q1_region.fence[3];
    b[49]=q1.link ? (uint32_t)(uintptr_t)q1.link : 0u;
    b[50]=0x31504751u;
    b[51]=qtid_at_setup;b[52]=qtid_after_registration;
    b[53]=qtid_after_assignment;b[54]=qtid_before_first_poll;
    b[55]=qtid_after_first_poll;b[56]=qtid_first_bad_poll;
    b[57]=0x31544944u;
    b[58]=qtid_witness.begin;
    b[59]=qtid_witness.values[0];b[60]=qtid_witness.values[1];
    b[61]=qtid_witness.values[2];b[62]=qtid_witness.values[3];
    b[63]=qtid_witness.values[4];b[64]=qtid_witness.values[5];
    b[65]=qtid_witness.values[6];b[66]=qtid_witness.values[7];
    b[67]=qtid_witness.end;
    b[68]=(uint32_t)(uintptr_t)&qtid_witness;
    b[69]=0x32544944u;
    b[70]=pfwe_head;b[71]=pfwe_tail;
    b[72]=pfwe_enqueued;b[73]=pfwe_completed;
    b[74]=pfwe_overflow;b[75]=PFWE_DEPTH;
    b[76]=0x45575646u;b[77]=0x00010001u;
    if(lseek(dbg_fd,0,0)!=0)return;
    (void)write(dbg_fd,b,sizeof(b));
}
static void thread_host(void* unused){
    IopTime clk={0,0};
    gt3_proxy_io io;
    uint32_t i;
    unsigned long cycles=0;
    (void)unused;
    if(gt3_ioman_bridge_sizeof()>sizeof(host_bridge_buffer))return;
    if(GetSystemTime(&clk)<0)return;
    for(i=0;i<16;i++)nonce[i]=(uint8_t)(
       (clk.lo>>(8*(i&3)))^(clk.hi>>(8*(i&3)))^(0x19+i*17)^(uintptr_t)&host_bridge_buffer);
    nonce[0]^=0x50;nonce[1]^=0x49;nonce[2]^=0x4e;nonce[3]^=0x45;

    /* Do NOT accept host DATA until GT3 has registered its native PFWE EE
     * service. Otherwise the host's first STATUS could be acknowledged and
     * lost before i.LINK actually exists, or poison the live proxy. */
    while(!ee_pfwe.server){
        sceSifBindRpc(&ee_pfwe,0x45574650,0);
        DelayThread(4000);
    }
    if(gt3_ioman_boot(host_bridge_buffer,&host_io,nonce)!=0)return;
    io.connected=live_connected;io.send=live_send;io.poll=live_poll;
    io.receive=live_receive;io.event=live_pfwe;
    io.bridge=host_bridge_buffer;io.event_ctx=0;
    if(gt3_live_open(&io)!=0){
        gt3_ioman_close(host_bridge_buffer);
        return;
    }
    host_ready=1;
    dbg_fd=open("host:PINEGT3.DBG",3);
    for(;;){
        if((++cycles%250)==0)debug_snapshot();
        if(callback_failure || gt3_live_tick()<0)break;
        DelayThread(1000);
    }
    /* A poisoned/disconnected generation is never silently reused. */
    debug_snapshot();
    if(dbg_fd>=0)close(dbg_fd);
    gt3_ioman_close(host_bridge_buffer);
    host_ready=0;
}
int _start(int argc,void* argv){
    IopThread d={0x02000000,0,thread_pfis,0x2800,29};
    IopThread b={0x02000000,0,thread_host,0x3000,32};
    IopThread c={0x02000000,0,thread_pfwe,0x2000,30};
    int tb,tc,td;
    (void)argc;(void)argv;
    init_dma_buffers();
    if(RegisterLibraryEntries(_exp_pdi1394)!=0)return 1;
    tb=CreateThread(&b);tc=CreateThread(&c);td=CreateThread(&d);
    if(tb<=0||tc<=0||td<=0)return 1;
    created_pfim_tid=(uint32_t)td;created_pfis_tid=(uint32_t)td;
    if(StartThread(td,0)<0||StartThread(tc,0)<0||StartThread(tb,0)<0)return 1;
    return 0;
}
