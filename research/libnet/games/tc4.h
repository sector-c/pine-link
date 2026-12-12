/* Time Crisis 4 (NM00032, TC4LOAD). Table for research/libnet. */
#define LN_GAME "tc4"
#define LN_CONTRACT_CONTEXT_MAILBOX
#define LN_ROUTINE 0x2d8620       /* libnet multi-RPC routine (624 bytes) */
#define LN_CTX_0 0xc21080         /* accepted contexts (same upper half): tx */
#define LN_CTX_1 0xc218c0         /*   interface */
#define LN_CTX_2 0xc22100         /*   rx */
#define LN_CTX_TX LN_CTX_0        /* fast path lanes */
#define LN_CTX_RX LN_CTX_2
#define LN_MB_OFFSET 0x7c0        /* mailbox = context + this (buffer+0x780) */
#define LN_MAX_ENVELOPE 0x740     /* largest qualified send/reply */
#define LN_WAIT_SEMA 0x10d5a0     /* the game's WaitSema */
#define LN_SIGNAL_SEMA 0x10d580   /* SignalSema */
#define LN_SLEEP 0x10e5d8         /* timed sleep (microseconds) */
#define LN_SET_ALARM 0x1192b0     /* timer library SetTimerAlarm */
#define LN_OP_SEND 14             /* fast path: sendto, 1152-byte request */
#define LN_OP_RECV 13             /*            recvfrom, 1152-byte reply */
#define LN_FAST_SEND_BYTES 1152
#define LN_FAST_REPLY_BYTES 1152
