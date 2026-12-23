/* fake-asound.c -- the emulator's libasound.so.2: the unit's sound devices for an app, without io-audio (EMULATOR ONLY).
 *
 * As on the car a device alone is silent; the sound comes with a connection of the audio ConnectionMaster (fake-mtp's model writes the held
 * ones to /dev/shmem/emu-conn, one hex number per line):
 *   capture  (FACBMIC, 4 voices): voice 2 is /etc/emu-mic.raw (16 kHz mono S16 LE), from its start each time 0x2E is granted, then
 *            silence; zeros without 0x2E; the other voices carry 1-LSB noise
 *   playback (FABNavi, mono): written to /dev/shmem/emu-navi.raw while 0x58 is held (at most 4 MB); taken and lost without it
 * Reads and writes block for as long as the sound lasts.  Only what the apps use (libcicaa aa_mic.h). */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <time.h>
#include <sys/asoundlib.h>

struct snd_pcm { int mode, fd, voices, rate, frag; unsigned long long t0, done; int was; FILE *mic, *out; long outn; };

static unsigned long long us(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000000ull + t.tv_nsec / 1000; }
static int held(unsigned id)
{
    FILE *f = fopen("/dev/shmem/emu-conn", "r"); unsigned v; int r = 0;
    if (!f) return 0;
    while (fscanf(f, "%x", &v) == 1) if (v == id) r = 1;
    fclose(f);
    return r;
}
static void pace(struct snd_pcm *p, unsigned frames)            /* until these frames have passed at the device's rate */
{
    unsigned long long now = us(), due;
    if (!p->t0 || now > p->t0 + p->done * 1000000ull / p->rate + 500000u) { p->t0 = now; p->done = 0; }
    p->done += frames; due = p->t0 + p->done * 1000000ull / p->rate;
    if (due > now) usleep((unsigned)(due - now));
}
int snd_pcm_open(snd_pcm_t **h, int card, int device, int mode)
{
    struct snd_pcm *p;
    if (card || device || !(p = calloc(1, sizeof *p))) return -ENODEV;
    p->mode = mode; p->fd = open("/dev/null", O_RDWR); p->voices = mode == SND_PCM_OPEN_CAPTURE ? 4 : 1; p->rate = 16000; p->frag = 2048;
    if (mode == SND_PCM_OPEN_CAPTURE) p->mic = fopen("/etc/emu-mic.raw", "rb");
    *h = p; return 0;
}
int snd_pcm_close(snd_pcm_t *p) { if (p->mic) fclose(p->mic); if (p->out) fclose(p->out); close(p->fd); free(p); return 0; }
int snd_pcm_file_descriptor(snd_pcm_t *p, int ch) { (void)ch; return p->fd; }
int snd_pcm_nonblock_mode(snd_pcm_t *p, int on) { (void)p; (void)on; return 0; }
unsigned int snd_pcm_plugin_set_disable(snd_pcm_t *p, unsigned int m) { (void)p; return m; }
int snd_pcm_plugin_params(snd_pcm_t *p, snd_pcm_channel_params_t *a)
{
    if (a->format.format != SND_PCM_SFMT_S16_LE || a->format.rate <= 0 || a->format.voices <= 0) return -EINVAL;
    p->rate = a->format.rate; p->voices = a->format.voices; if (a->buf.block.frag_size > 0) p->frag = a->buf.block.frag_size;
    return 0;
}
int snd_pcm_plugin_setup(snd_pcm_t *p, snd_pcm_channel_setup_t *s)
{
    s->mode = SND_PCM_MODE_BLOCK; s->format.interleave = 1; s->format.format = SND_PCM_SFMT_S16_LE; s->format.rate = p->rate; s->format.voices = p->voices;
    s->buf.block.frag_size = p->frag; s->buf.block.frags = 12; s->buf.block.frags_min = 1; s->buf.block.frags_max = 12;
    return 0;
}
int snd_pcm_plugin_prepare(snd_pcm_t *p, int ch) { (void)ch; p->t0 = 0; return 0; }
int snd_pcm_plugin_flush(snd_pcm_t *p, int ch) { (void)p; (void)ch; return 0; }
int snd_pcm_plugin_playback_drain(snd_pcm_t *p) { (void)p; return 0; }
int snd_pcm_plugin_status(snd_pcm_t *p, snd_pcm_channel_status_t *s) { s->mode = SND_PCM_MODE_BLOCK; s->status = SND_PCM_STATUS_RUNNING; s->free = p->frag; return 0; }
ssize_t snd_pcm_plugin_read(snd_pcm_t *p, void *buf, size_t n)
{
    short *o = buf; unsigned f = n / (2 * p->voices), i; int on, v; static unsigned rnd = 1;
    if (p->mode != SND_PCM_OPEN_CAPTURE) return -EINVAL;
    pace(p, f); on = held(0x2E);
    if (on && !p->was && p->mic) rewind(p->mic);
    p->was = on;
    for (i = 0; i < f; i++) {
        short s = 0;
        if (on && p->mic && fread(&s, 2, 1, p->mic) != 1) s = 0;
        for (v = 0; v < p->voices; v++) { rnd = rnd * 1103515245u + 12345u; *o++ = v == 2 || p->voices < 3 ? s : (short)((rnd >> 16) % 3) - 1; }
    }
    return f * 2 * p->voices;
}
ssize_t snd_pcm_plugin_write(snd_pcm_t *p, const void *buf, size_t n)
{
    if (p->mode == SND_PCM_OPEN_CAPTURE) return -EINVAL;
    if (held(0x58) && p->outn < 4 << 20) {
        if (!p->out) p->out = fopen("/dev/shmem/emu-navi.raw", "ab");
        if (p->out) { fwrite(buf, 1, n, p->out); fflush(p->out); p->outn += n; }
    }
    pace(p, n / (2 * p->voices));
    return n;
}
