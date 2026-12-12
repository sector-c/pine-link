/* Tekken 5 Dark Resurrection (NM00026), TED1 build. Table for research/libnet.
 * Addresses read from the saved TED1 EE RAM dump (t5dr-link/multicab) and
 * checked against the code there; not yet run live. */
#define LN_GAME "t5dr-ted1"
#define LN_CONTRACT_MAILBOX_TABLE
#define LN_ROUTINE 0x32ac10       /* libnet sceSifMCallRpc (624 bytes) */
#define LN_MAX_ENVELOPE 0x840     /* sceSifMBind buffer size of every context */
#define LN_TABLE 0x0c0000         /* mailbox table: kernel/ELF gap, host-zeroed */
#define LN_TABLE_SLOTS 16        /* calls in flight; libnet runs on 10 threads */
#define LN_WAIT_SEMA 0x34c320     /* the game's WaitSema */
#define LN_SIGNAL_SEMA 0x34c300   /* SignalSema */
#define LN_SLEEP 0x34d358         /* timed sleep (microseconds) */
#define LN_SET_ALARM 0x357578     /* timer library SetTimerAlarm */
