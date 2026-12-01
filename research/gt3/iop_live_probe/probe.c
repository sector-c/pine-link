/* DA07 research-only GT3 PDI1394 IOP probe, MIPS-I, stock PCSX2.
 * Proved live original-game PFIM/PFIS binding, HostFS late handshake,
 * original PFWE STATUS with one ACTUAL local node and i.LINK menu entry.
 * PFIM/PFIS callbacks are NOT a multiplayer relay. Do not auto-install.
 * Requires the project's independently compiled iop_hostfs_ioman.c/peer.c.
 */
#include <stdint.h>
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
extern int gt3_ioman_close(void*);
extern unsigned gt3_ioman_bridge_sizeof(void);
extern unsigned gt3_ioman_connected(const void*);

static RpcQueue q0,q1;
static RpcServer s0,s1;
static unsigned char pfim_buf[64] __attribute__((aligned(16)));
static unsigned char pfis_buf[1024] __attribute__((aligned(16)));
static uint32_t host_bridge_buffer[1024] __attribute__((aligned(16)));
static uint8_t nonce[16];
static SifRpcClient ee_pfwe __attribute__((aligned(64)));
static uint8_t status_before[76] __attribute__((aligned(64)));
static volatile int status_accepted,status_attempted;
static const G3IomanOps host_io={open,close,read,write,lseek};
static volatile int host_ready;
static volatile uint32_t pfim_count,pfis_count,last_pfim_selector,last_pfis_selector;

int g3_dummy(void){return 0;}
static void *pfim(int fno,void *ptr,int size){
    (void)ptr;(void)size;
    pfim_count++;last_pfim_selector=(uint32_t)fno;
    return pfim_buf;
}
static void *pfis(int fno,void *ptr,int size){
    (void)ptr;(void)size;
    pfis_count++;last_pfis_selector=(uint32_t)fno;
    return pfis_buf;
}
static void thread_pfim(void* unused){
    (void)unused;sceSifSetRpcQueue(&q0,GetThreadId());
    sceSifRegisterRpc(&s0,0x4D494650,pfim,pfim_buf,0,0,&q0);
    sceSifRpcLoop(&q0);
}
static void thread_pfis(void* unused){
    (void)unused;sceSifSetRpcQueue(&q1,GetThreadId());
    sceSifRegisterRpc(&s1,0x53494650,pfis,pfis_buf,0,0,&q1);
    sceSifRpcLoop(&q1);
}
static void thread_host(void* unused){
    IopTime clk={0,0};uint32_t i,counter=0;
    (void)unused;
    if(gt3_ioman_bridge_sizeof()>sizeof(host_bridge_buffer))return;
    if(GetSystemTime(&clk)<0)return;
    /* Research nonce only. An authenticated reset/savestate epoch is not proved. */
    for(i=0;i<16;i++)nonce[i]=(uint8_t)(
       (clk.lo>>(8*(i&3)))^(clk.hi>>(8*(i&3)))^(0x19+i*17)^(uintptr_t)&host_bridge_buffer);
    nonce[0]^=0x50;nonce[1]^=0x49;nonce[2]^=0x4e;nonce[3]^=0x45;
    if(gt3_ioman_boot(host_bridge_buffer,&host_io,nonce)!=0)return;
    host_ready=1;
    for(;;){
        if(gt3_ioman_poll(host_bridge_buffer)<0)break;
        if(gt3_ioman_connected(host_bridge_buffer) && !status_accepted){
            /* IMPORTANT: stack ownership fixed the malformed global source.
             * Report only the single locally connected node verified here. */
            G3Status stack_status __attribute__((aligned(16)));
            volatile uint8_t *bs=(volatile uint8_t*)&stack_status;
            unsigned u;int result;
            for(u=0;u<76;u++)bs[u]=0;
            bs[0]='P';bs[1]='I';bs[2]='N';bs[3]='E';
            bs[4]='0';bs[5]='0';bs[6]='0';bs[7]='1';
            stack_status.node_count=1;stack_status.node_mask=1;
            if(ee_pfwe.server==0){
                sceSifBindRpc(&ee_pfwe,0x45574650,0);
            }else{
                status_attempted++;
                for(u=0;u<76;u++)status_before[u]=bs[u];
                result=sceSifCallRpc(&ee_pfwe,-1,0,&stack_status,76,0,0,0,0);
                if(result==0)status_accepted=1;
            }
        }
        if(gt3_ioman_connected(host_bridge_buffer))counter++;
        /* Diagnostic messages are paced to avoid overwriting HELLO_ACK
         * inside the two-record HostFS ring before the host has received it. */
        if(gt3_ioman_connected(host_bridge_buffer) && counter==1200 && status_accepted){
            uint8_t report[84];unsigned j;
            report[0]='R';report[1]='A';report[2]='W';report[3]='B';
            for(j=0;j<76;j++)report[4+j]=status_before[j];
            for(j=0;j<4;j++)report[80+j]=(uint8_t)(status_attempted>>(8*j));
            gt3_ioman_send(host_bridge_buffer,report,84);
        }
        if(gt3_ioman_connected(host_bridge_buffer) && counter==1400 && status_accepted){
            uint8_t report[84];unsigned j;
            report[0]='R';report[1]='A';report[2]='W';report[3]='I';
            for(j=0;j<76;j++)report[4+j]=status_before[j];
            for(j=0;j<4;j++)report[80+j]=(uint8_t)(status_attempted>>(8*j));
            gt3_ioman_send(host_bridge_buffer,report,84);
        }
        if(gt3_ioman_connected(host_bridge_buffer) && (counter%250)==0){
            uint8_t report[28];uint32_t values[6];unsigned j;
            values[0]=pfim_count;values[1]=pfis_count;
            values[2]=last_pfim_selector;values[3]=last_pfis_selector;
            values[4]=status_accepted;values[5]=status_attempted;
            report[0]='S';report[1]='I';report[2]='F';report[3]='S';
            for(j=0;j<24;j++)report[4+j]=(uint8_t)(values[j/4]>>(8*(j&3)));
            gt3_ioman_send(host_bridge_buffer,report,28);
        }
        DelayThread(8000);
    }
    gt3_ioman_close(host_bridge_buffer);host_ready=0;
}
int _start(int argc,void* argv){
    IopThread a={0x02000000,0,thread_pfim,0x1800,29};
    IopThread b={0x02000000,0,thread_pfis,0x1800,29};
    IopThread c={0x02000000,0,thread_host,0x2000,32};
    int ta,tb,tc;
    (void)argc;(void)argv;
    if(RegisterLibraryEntries(_exp_pdi1394)!=0)return 1;
    ta=CreateThread(&a);tb=CreateThread(&b);tc=CreateThread(&c);
    if(ta<0||tb<0||tc<0)return 1;
    if(StartThread(ta,0)<0||StartThread(tb,0)<0||StartThread(tc,0)<0)return 1;
    return 0;
}