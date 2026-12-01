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

static RpcQueue rpc_queue;
static RpcServer s0,s1;
static uint8_t pfim_buf[64] __attribute__((aligned(16)));
static uint8_t pfis_buf[1024] __attribute__((aligned(16)));
static uint32_t host_bridge_buffer[1024] __attribute__((aligned(16)));
static uint8_t nonce[16];
static SifRpcClient ee_pfwe __attribute__((aligned(64)));
static volatile int status_accepted,host_ready;
static volatile uint32_t pfim_count,pfis_count;
static const G3IomanOps host_io={open,close,read,write,lseek};

int g3_dummy(void){return 0;}
/* NULL on relay failure: never return a fabricated PFIS frame. The original
 * SIF dispatcher and EE client error path still need real-game validation. */
static void *pfim(int fno,void *ptr,int size){
    int n;
    pfim_count++;
    if(size<0)return 0;
    n=gt3_live_call(G3_PFIM,(uint32_t)fno,(const uint8_t*)ptr,
                    (unsigned)size,pfim_buf,sizeof(pfim_buf),DelayThread);
    return n==0 ? pfim_buf : 0;
}
static void *pfis(int fno,void *ptr,int size){
    int n;
    pfis_count++;
    if(size<0)return 0;
    n=gt3_live_call(G3_PFIS,(uint32_t)fno,(const uint8_t*)ptr,
                    (unsigned)size,pfis_buf,sizeof(pfis_buf),DelayThread);
    return n==(int)G3_REPLY_BYTES ? pfis_buf : 0;
}
/* One queue/thread serializes both original EE services, even when one call
 * waits on a paired console's PFIS frame. Two independent queues would race
 * to publish into the single guest request slot. */
static void thread_sif(void* unused){
    (void)unused;
    sceSifSetRpcQueue(&rpc_queue,GetThreadId());
    sceSifRegisterRpc(&s0,0x4D494650,pfim,pfim_buf,0,0,&rpc_queue);
    sceSifRegisterRpc(&s1,0x53494650,pfis,pfis_buf,0,0,&rpc_queue);
    sceSifRpcLoop(&rpc_queue);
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
/* The DA07 experiment proved explicitly initialized STACK ownership is
 * required for the original IOP->EE SIF copy. Apply that to every callback.
 * The 76-byte status is exactly the paired host's original-game topology. */
static int live_pfwe(void *unused,uint32_t selector,
                     const uint8_t *payload,unsigned count) {
    G3Status stack_status __attribute__((aligned(16)));
    volatile uint8_t *bytes=(volatile uint8_t*)&stack_status;
    unsigned i,needed;
    int result;
    (void)unused;
    if(selector==0xffffffffu)needed=76u;
    else if(selector==0xfffffffcu)needed=12u;
    else if(selector==0xfffffffeu)needed=0u;
    else return -1;
    if(count!=needed || (count && !payload) || !ee_pfwe.server)return -1;
    for(i=0;i<76u;i++)bytes[i]=i<count?payload[i]:0;
    result=sceSifCallRpc(&ee_pfwe,(int)selector,0,
                         &stack_status,(int)count,0,0,0,0);
    if(result==0 && selector==0xffffffffu)status_accepted=1;
    return result;
}
static void thread_host(void* unused){
    IopTime clk={0,0};
    gt3_proxy_io io;
    uint32_t i;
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
    for(;;){
        if(gt3_live_tick()<0)break;
        DelayThread(1000);
    }
    /* A poisoned/disconnected generation is never silently reused. */
    gt3_ioman_close(host_bridge_buffer);
    host_ready=0;
}
int _start(int argc,void* argv){
    IopThread a={0x02000000,0,thread_sif,0x2800,29};
    IopThread b={0x02000000,0,thread_host,0x3000,32};
    int ta,tb;
    (void)argc;(void)argv;
    if(RegisterLibraryEntries(_exp_pdi1394)!=0)return 1;
    ta=CreateThread(&a);tb=CreateThread(&b);
    if(ta<0||tb<0)return 1;
    if(StartThread(ta,0)<0||StartThread(tb,0)<0)return 1;
    return 0;
}
