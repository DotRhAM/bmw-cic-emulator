/* hdshm.h -- cicaalive_hd -> naad: which picture buffer to show now.  One page of shared memory, written by cicaalive_hd only. */
#ifndef NAA_HDSHM_H
#define NAA_HDSHM_H
#define HD_STATUS "/cicaa_hd"
#define HD_MAILBOX "/cicaa_mbx"      /* the page the DSP writes to: a named object, so it is never given to another program before a restart */
#define HD_MAGIC 0x53524141u
#define HD_BUFS 3
typedef struct { unsigned magic, version, seq, buffer, session, tag, ready_us; } hd_status;    /* the words 0..6 of carmine.inc's status block */
#endif
