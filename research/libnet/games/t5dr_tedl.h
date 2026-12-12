/* Tekken 5 Dark Resurrection (NM00026), TEDL build. Table for research/libnet.
 * Addresses read from the saved TEDL EE RAM dump (t5dr-link/multicab) and
 * checked against the code there; not yet run live. */
#define LN_GAME "t5dr-tedl"
#define LN_CONTRACT_MAILBOX_TABLE
#define LN_ROUTINE 0x3311b0       /* libnet sceSifMCallRpc (624 bytes) */
#define LN_MAX_ENVELOPE 0x840     /* sceSifMBind buffer size of every context */
#define LN_TABLE 0x0c0000         /* mailbox table: kernel/ELF gap, host-zeroed */
#define LN_TABLE_SLOTS 16        /* calls in flight; libnet runs on 10 threads */
#define LN_WAIT_SEMA 0x3528a0     /* the game's WaitSema */
#define LN_SIGNAL_SEMA 0x352880   /* SignalSema */
#define LN_SLEEP 0x3538d8         /* timed sleep (microseconds) */
#define LN_SET_ALARM 0x35daf8     /* timer library SetTimerAlarm */
