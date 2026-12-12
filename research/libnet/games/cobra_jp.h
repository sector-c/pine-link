/* Cobra The Arcade, JP revision (CBRLOAD). Table for research/libnet. */
#define LN_GAME "cobra-jp"
#define LN_CONTRACT_IMAGE_RECORDS
#define LN_ROUTINE 0x259c18       /* libnet multi-RPC routine (624 bytes) */
#define LN_CTX_TX 0xc73280        /* RPC contexts: send lane */
#define LN_CTX_RX 0xc73b00        /*               receive lane */
#define LN_MAX_ENVELOPE 0x840     /* largest send/reply, the context buffer */
#define LN_WAIT_SEMA 0x1771e0     /* the game's WaitSema */
#define LN_SIGNAL_SEMA 0x1771c0   /* SignalSema */
#define LN_SLEEP 0x178218         /* timed sleep (microseconds) */
#define LN_SET_ALARM 0x182ef0     /* timer library SetTimerAlarm */
#define LN_OP_SEND 14             /* fast path: sendto */
#define LN_OP_RECV 13             /*            recvfrom */
