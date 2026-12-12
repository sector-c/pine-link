/* Cobra The Arcade, EX revision (CBRLOAD). Table for research/libnet. */
#define LN_GAME "cobra-ex"
#define LN_CONTRACT_IMAGE_RECORDS
#define LN_ROUTINE 0x259a98       /* libnet multi-RPC routine (624 bytes) */
#define LN_CTX_TX 0xc73080        /* RPC contexts: send lane */
#define LN_CTX_RX 0xc73900        /*               receive lane */
#define LN_MAX_ENVELOPE 0x840     /* largest send/reply, the context buffer */
#define LN_WAIT_SEMA 0x1770a0     /* the game's WaitSema */
#define LN_SIGNAL_SEMA 0x177080   /* SignalSema */
#define LN_SLEEP 0x1780d8         /* timed sleep (microseconds) */
#define LN_SET_ALARM 0x182db0     /* timer library SetTimerAlarm */
#define LN_OP_SEND 14             /* fast path: sendto */
#define LN_OP_RECV 13             /*            recvfrom */
