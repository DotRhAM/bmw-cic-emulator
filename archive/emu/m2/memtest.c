/* memtest: allocate N MiB in 1 MiB chunks, write an address-derived pattern to
 * every word, read it all back, and report where the physical pages landed.
 * Proves RAM beyond the first 128 MiB bank is usable (emu/patches/0018). */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <sys/mman.h>

#define CHUNK (1024 * 1024)

int main(int argc, char **argv)
{
    int n = argc > 1 ? atoi(argv[1]) : 200, i, got = 0, bad = 0, hi = 0;
    uint32_t **c = calloc(n, sizeof *c);
    for (i = 0; i < n; i++) {
        uint32_t *p = mmap(0, CHUNK, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, NOFD, 0);
        size_t w;
        off_t paddr = 0;
        if (p == MAP_FAILED) break;
        for (w = 0; w < CHUNK / 4; w++) p[w] = (uint32_t)(i * 0x9E3779B1u) ^ (uint32_t)w;
        if (mem_offset(p, NOFD, 1, &paddr, 0) == 0 && (uint32_t)paddr >= 0x14000000u) hi++;
        c[i] = p; got++;
    }
    for (i = 0; i < got; i++) {
        size_t w;
        for (w = 0; w < CHUNK / 4; w++)
            if (c[i][w] != ((uint32_t)(i * 0x9E3779B1u) ^ (uint32_t)w)) { bad++; break; }
    }
    printf("MEMTEST asked=%dMiB got=%dMiB bad_chunks=%d chunks_in_bank2=%d result=%s\n",
           n, got, bad, hi, (got == n && bad == 0 && hi > 0) ? "PASS" : "FAIL");
    return !(got == n && bad == 0 && hi > 0);
}
