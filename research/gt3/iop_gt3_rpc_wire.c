/* Original GT3 SIF RPC contracts encoded inside PiNE.LINK HostFS DATA.
 *
 * Freestanding PS2 IOP MIPS-I wire codec, deliberately no SIF registration,
 * original hardware emulation, guest patching, or IOP module loader here.
 * PFIS completion = 992 bytes; total HostFS DATA = 1016 < 1024.
 */
#include <stdint.h>
#include <stddef.h>
#define G3_HEADER 24u
#define G3_MAX_BODY 1000u
#define G3_PFIM 0x4d494650u
#define G3_PFIS 0x53494650u
#define G3_PFWE 0x45574650u
#define G3_CALL 1u
#define G3_REPLY 2u
#define G3_EVENT 3u
#define G3_STATUS 0xffffffffu
#define G3_RESET 0xfffffffeu
#define G3_MESSAGE 0xfffffffcu

typedef struct {
    uint32_t kind, service, request_id, selector;
    uint32_t size;
    uint8_t payload[G3_MAX_BODY];
} gt3_rpc_message;

static uint16_t read16(const uint8_t *p) { return (uint16_t)(p[0] | (uint16_t)p[1]<<8); }
static uint32_t read32(const uint8_t *p) { return (uint32_t)p[0] | ((uint32_t)p[1]<<8) | ((uint32_t)p[2]<<16) | ((uint32_t)p[3]<<24); }
static void put16(uint8_t *p, uint16_t x) { p[0]=(uint8_t)x;p[1]=(uint8_t)(x>>8); }
static void put32(uint8_t *p, uint32_t x) { unsigned i;for(i=0;i<4;i++)p[i]=(uint8_t)(x>>(i*8)); }
static int valid(const gt3_rpc_message *m) {
    if(!m || m->size>G3_MAX_BODY) return 0;
    switch (m->kind) {
    case G3_CALL:
        if(!m->request_id) return 0;
        if(m->service==G3_PFIM)
            return m->size==(((m->selector>>30)==0) ? 8u : 0u);
        if(m->service==G3_PFIS)
            return m->size==124u;
        return 0;
    case G3_REPLY:
        if(!m->request_id) return 0;
        return (m->service==G3_PFIM && m->size==0u) ||
               (m->service==G3_PFIS && m->size==992u);
    case G3_EVENT:
        if(m->service!=G3_PFWE) return 0;
        if(m->selector==G3_STATUS) return m->size==76u;
        if(m->selector==G3_RESET) return m->size==0u;
        if(m->selector==G3_MESSAGE) return m->size==12u;
        return 0;
    default: return 0;
    }
}

int gt3_rpc_decode(const uint8_t *input, unsigned n, gt3_rpc_message *out) {
    unsigned i;
    gt3_rpc_message m;
    if(!input || !out || n<G3_HEADER || n>1024u ||
       input[0]!='G' || input[1]!='3' || input[2]!='R' || input[3]!='P' ||
       input[4]!=1u || input[6]!=0 || input[7]!=0 || input[22]!=0 || input[23]!=0)
        return -1;
    m.kind=input[5];
    m.service=read32(input+8);
    m.request_id=read32(input+12);
    m.selector=read32(input+16);
    m.size=read16(input+20);
    if(m.size!=n-G3_HEADER || !valid(&m)) return -1;
    for(i=0;i<m.size;i++)m.payload[i]=input[G3_HEADER+i];
    out->kind=m.kind;out->service=m.service;
    out->request_id=m.request_id;out->selector=m.selector;
    out->size=m.size;
    for(i=0;i<m.size;i++)out->payload[i]=m.payload[i];
    return 0;
}
int gt3_rpc_encode(const gt3_rpc_message *m, uint8_t *output, unsigned capacity) {
    unsigned i;
    if(!valid(m) || !output || capacity<G3_HEADER+m->size) return -1;
    output[0]='G';output[1]='3';output[2]='R';output[3]='P';
    output[4]=1;output[5]=(uint8_t)m->kind;
    output[6]=output[7]=0;
    put32(output+8,m->service);put32(output+12,m->request_id);
    put32(output+16,m->selector);put16(output+20,(uint16_t)m->size);
    output[22]=output[23]=0;
    for(i=0;i<m->size;i++)output[G3_HEADER+i]=m->payload[i];
    return (int)(G3_HEADER+m->size);
}
unsigned gt3_rpc_message_sizeof(void) { return sizeof(gt3_rpc_message); }
