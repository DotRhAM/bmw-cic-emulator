/* pcprof -- TCG plugin: per-translation-block execution counts keyed by GUEST PHYSICAL address (RAM bank 1) so that code of
 * different QNX processes mapped at the same virtual address (every executable starts at 0x08048000) stays apart.
 * phys = host address of the first instruction - host base of RAM bank 1; the base is calibrated from the first kernel TB
 * (P1 vaddr 0x8xxxxxxx = phys | 0x80000000).  Code outside bank 1 is keyed by vaddr with bit 63 set.
 * Snapshots: when the file <out>.trig appears (its first word = label), the cumulative table is written to <out>.<label>.txt
 * ("key vaddr insns execs codebytes" per line; codebytes only for keys outside bank 1) and the trigger is removed.  The runner diffs two snapshots to get a time window.
 * Args: out=/path/prefix.  Build: emu/tools/pcprof/build.sh */
#include <glib.h>
#include <inttypes.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <qemu-plugin.h>
QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;
typedef struct { uint64_t key, vaddr; unsigned insns, nb; unsigned char code[32]; struct qemu_plugin_scoreboard *sb; } Ent;
static GMutex lock; static GHashTable *tab; static char outp[512] = "/tmp/pcprof"; static intptr_t base; static int have_base;
static guint h(gconstpointer v) { const Ent *e = v; return (guint)(e->key ^ (e->key >> 32) ^ e->insns); }
static gboolean eq(gconstpointer a, gconstpointer b) { const Ent *x = a, *y = b; return x->key == y->key && x->insns == y->insns; }
static void dump(const char *label)
{
    char p[600]; FILE *f; GHashTableIter it; gpointer k, v;
    snprintf(p, sizeof p, "%s.%s.txt", outp, label);
    f = fopen(p, "w"); if (!f) return;
    g_mutex_lock(&lock);
    g_hash_table_iter_init(&it, tab);
    while (g_hash_table_iter_next(&it, &k, &v)) {
        Ent *e = v; uint64_t n = qemu_plugin_u64_sum(qemu_plugin_scoreboard_u64(e->sb));
        if (n) { unsigned j; fprintf(f, "%" PRIx64 " %" PRIx64 " %u %" PRIu64 " ", e->key, e->vaddr, e->insns, n);
                 for (j = 0; j < e->nb; j++) fprintf(f, "%02x", e->code[j]);
                 fprintf(f, "%s\n", e->nb ? "" : "-"); }
    }
    g_mutex_unlock(&lock);
    fclose(f);
}
static gpointer watcher(gpointer u)
{
    char t[600]; snprintf(t, sizeof t, "%s.trig", outp);
    for (;;) {
        FILE *f = fopen(t, "r");
        if (f) { char l[64] = "snap"; if (fscanf(f, "%63s", l) != 1) strcpy(l, "snap"); fclose(f); unlink(t); dump(l); }
        g_usleep(50000);
    }
    return NULL;
}
static void trans(struct qemu_plugin_tb *tb, void *ud)
{
    uint64_t va = qemu_plugin_tb_vaddr(tb); size_t n = qemu_plugin_tb_n_insns(tb);
    struct qemu_plugin_insn *i0 = qemu_plugin_tb_get_insn(tb, 0);
    intptr_t ha = (intptr_t)qemu_plugin_insn_haddr(i0); Ent k, *e; uint64_t key;
    g_mutex_lock(&lock);
    if (!have_base && ha && (va >> 28) == 8 && (va & 0x1fffffff) >= 0x08000000) { base = ha - (intptr_t)(va & 0x1fffffff); have_base = 1; }
    key = va | (1ull << 63);
    if (have_base && ha) { intptr_t ph = ha - base; if (ph >= 0x08000000 && ph < 0x10000000) key = (uint64_t)ph; }
    k.key = key; k.insns = (unsigned)n;
    e = g_hash_table_lookup(tab, &k);
    if (!e) {
        e = g_new0(Ent, 1); e->key = key; e->vaddr = va; e->insns = (unsigned)n; e->sb = qemu_plugin_scoreboard_new(sizeof(uint64_t));
        if ((key >> 63) && ha) {     /* code outside bank 1: keep its first bytes so the analysis can find the module by content */
            size_t j, nb = 0;
            for (j = 0; j < n && nb + 2 <= sizeof e->code; j++) {
                struct qemu_plugin_insn *in = qemu_plugin_tb_get_insn(tb, j);
                if (qemu_plugin_insn_size(in) != 2 || qemu_plugin_insn_data(in, e->code + nb, 2) != 2) break;
                nb += 2;
            }
            e->nb = (unsigned)nb;
        }
        g_hash_table_insert(tab, e, e);
    }
    g_mutex_unlock(&lock);
    qemu_plugin_register_vcpu_tb_exec_inline_per_vcpu(tb, QEMU_PLUGIN_INLINE_ADD_U64, qemu_plugin_scoreboard_u64(e->sb), 1);
}
static void fin(void *p) { dump("exit"); }
QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id, const qemu_info_t *info, int argc, char **argv)
{
    int i;
    for (i = 0; i < argc; i++) if (!strncmp(argv[i], "out=", 4)) g_strlcpy(outp, argv[i] + 4, sizeof outp);
    tab = g_hash_table_new(h, eq);
    qemu_plugin_register_vcpu_tb_trans_cb(id, trans, NULL);
    qemu_plugin_register_atexit_cb(id, fin, NULL);
    g_thread_new("pcprof", watcher, NULL);
    return 0;
}
