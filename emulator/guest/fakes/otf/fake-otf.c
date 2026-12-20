/* fake-otf.c -- stand-in for /dev/BMWOTFagent (the OTF trace agent) for the CIC emulator.
 * libBMWOTFapi.so.2 (loaded by HmiMain) does open(path,O_RDWR) + devctl(fd,0x80040300,procname) and then
 * write()s trace events and read()s commands.  This fake accepts open and any devctl, logs every write
 * (hex + printable text) to the log file, and never answers reads (the agent thread just blocks).
 * usage: fake-otf [-l logfile] [-p /dev/BMWOTFagent]
 * Writes only the log file.  EPHEMERAL (RAM).  Spec/evidence: docs/research/emulator/m4-notes/hmimain-boot.md. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <errno.h>
#include <ctype.h>
#include <time.h>
#include <sys/iofunc.h>
#include <sys/dispatch.h>

static FILE *g_log;
static unsigned long g_wr, g_bytes;

static int io_write_(resmgr_context_t *ctp, io_write_t *msg, RESMGR_OCB_T *ocb)
{
    int n = msg->i.nbytes;
    int st = iofunc_write_verify(ctp, msg, ocb, NULL);
    if (st != EOK) return st;
    if ((msg->i.xtype & _IO_XTYPE_MASK) != _IO_XTYPE_NONE) return ENOSYS;
    if (n > 0) {
        unsigned char *b = malloc(n);
        if (b && resmgr_msgread(ctp, b, n, sizeof(msg->i)) == n) {
            int i; char txt[600]; int t = 0, run = 0;
            g_wr++; g_bytes += n;
            fprintf(g_log, "OTF w%lu len=%d hex=", g_wr, n);
            for (i = 0; i < n && i < 64; i++) fprintf(g_log, "%02x", b[i]);
            fprintf(g_log, "%s txt=", n > 64 ? ".." : "");
            for (i = 0; i < n && t < 590; i++) {
                if (b[i] >= 0x20 && b[i] < 0x7f) { txt[t++] = b[i]; run++; }
                else { if (run) { txt[t++] = '|'; } run = 0; }
            }
            txt[t] = 0; fprintf(g_log, "%s\n", txt); fflush(g_log);
        }
        free(b);
    }
    _IO_SET_WRITE_NBYTES(ctp, n);
    return _RESMGR_NPARTS(0);
}

static int io_read_(resmgr_context_t *ctp, io_read_t *msg, RESMGR_OCB_T *ocb)
{
    int st = iofunc_read_verify(ctp, msg, ocb, NULL);
    if (st != EOK) return st;
    return _RESMGR_NOREPLY;                      /* block the reader forever (no commands from a tool) */
}

/* A client thread unblocking out of the held read (signal, timeout, process death) gets EINTR, as a normal resource manager answers
 * the unblock pulse.  Without this a terminated HmiMain could never finish dying (its OTF reader thread stayed REPLY-blocked here)
 * and its other connections (the MTP channel) were never closed (docs/research/emulator/m4-notes/watchdog-model.md). */
static int io_unblock_(resmgr_context_t *ctp, io_pulse_t *msg, RESMGR_OCB_T *ocb)
{
    (void)msg; (void)ocb;
    MsgError(ctp->rcvid, EINTR);
    return _RESMGR_NOREPLY;
}

static int io_devctl_(resmgr_context_t *ctp, io_devctl_t *msg, RESMGR_OCB_T *ocb)
{
    int nbytes = msg->i.nbytes; int dcmd = msg->i.dcmd;
    fprintf(g_log, "OTF devctl dcmd=0x%08x nbytes=%d data=", dcmd, nbytes);
    { unsigned char *d = (unsigned char *)(&msg->i + 1); int i; for (i = 0; i < nbytes && i < 48; i++) fputc(isprint(d[i]) ? d[i] : '.', g_log); }
    fputc('\n', g_log); fflush(g_log);
    memset(&msg->o, 0, sizeof msg->o);
    msg->o.ret_val = 0; msg->o.nbytes = 0;
    return _RESMGR_PTR(ctp, &msg->o, sizeof msg->o);
}

int main(int argc, char **argv)
{
    const char *lf = "/dev/shmem/otf.log", *path = "/dev/BMWOTFagent"; int c;
    dispatch_t *dpp; resmgr_attr_t attr; resmgr_connect_funcs_t cf; resmgr_io_funcs_t iof; iofunc_attr_t ioattr; dispatch_context_t *ctp;
    while ((c = getopt(argc, argv, "l:p:")) != -1) { if (c == 'l') lf = optarg; else if (c == 'p') path = optarg; else return 2; }
    g_log = fopen(lf, "w"); if (!g_log) { perror(lf); return 1; }
    dpp = dispatch_create(); if (!dpp) { perror("dispatch_create"); return 1; }
    memset(&attr, 0, sizeof attr); attr.nparts_max = 1; attr.msg_max_size = 65536 + 64;
    iofunc_func_init(_RESMGR_CONNECT_NFUNCS, &cf, _RESMGR_IO_NFUNCS, &iof);
    iof.write = io_write_; iof.read = io_read_; iof.devctl = io_devctl_; iof.unblock = io_unblock_;
    iofunc_attr_init(&ioattr, S_IFNAM | 0666, NULL, NULL);
    if (resmgr_attach(dpp, &attr, path, _FTYPE_ANY, 0, &cf, &iof, &ioattr) == -1) { perror("resmgr_attach"); return 1; }
    fprintf(g_log, "OTF ready %s\n", path); fflush(g_log);
    ctp = dispatch_context_alloc(dpp);
    for (;;) { if (!(ctp = dispatch_block(ctp))) { perror("dispatch_block"); return 1; } dispatch_handler(ctp); }
}
