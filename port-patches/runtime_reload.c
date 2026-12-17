/* Reloadable linked modules (Madden NFL 17).
 *
 * Madden loads EAWebKit.prx with sceKernelLoadStartModule, uses it, unloads it with
 * sceKernelStopUnloadModule, and loads it again later (every web view). On the PS4 every load is
 * a fresh copy of the module: zeroed .bss, initial .data, module_start run again. The port links
 * the module once, so a second load found the first load's state (static guards set, singleton
 * pointers freed) and the second Destroy wrote through a dangling pointer.
 *
 * Here every linked module's writable segments are snapshotted after relocation and before its
 * initializer runs. A load after an unload restores the snapshot and runs module_start again, so
 * the module starts fresh like on the console. Memory the module allocated before is leaked,
 * exactly as a real unload without module_stop would leak it. */
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "runtime.h"

typedef struct { uint64_t offset, size; } Range;
typedef struct {
    char name[64];
    unsigned char *image;
    uint64_t base, size;
    uint64_t init;
    unsigned char *snapshot;      /* copy of the writable ranges, laid out at (offset - base) */
    Range writable[16];
    unsigned count;
    int loaded;                   /* 1 after boot (started by probe.c), 0 after an unload */
    int32_t handle;
} ReloadModule;

static ReloadModule reload_modules[16];
static unsigned reload_count;

/* TLG_MODULES names the linked modules in link order (run.py), default libc.prx libSceFios2.prx */
static void module_name(unsigned index, char *out, size_t cap) {
    const char *env = getenv("TLG_MODULES");
    const char *list = env && *env ? env : "libc.prx libSceFios2.prx";
    unsigned i = 0;
    const char *p = list;
    while (*p) {
        while (*p == ' ') ++p;
        const char *start = p;
        while (*p && *p != ' ') ++p;
        if (i == index) {
            size_t n = (size_t)(p - start);
            if (n >= cap) n = cap - 1;
            memcpy(out, start, n); out[n] = 0;
            return;
        }
        ++i;
    }
    snprintf(out, cap, "module%u.prx", index);
}

void runtime_reload_register(unsigned index, unsigned char *image, uint64_t base, uint64_t size, uint64_t init,
                             const uint64_t *seg_address, const uint64_t *seg_size, const uint64_t *seg_flags,
                             uint64_t segments) {
    if (reload_count >= sizeof(reload_modules) / sizeof(*reload_modules)) return;
    ReloadModule *m = &reload_modules[reload_count];
    module_name(index, m->name, sizeof(m->name));
    m->image = image; m->base = base; m->size = size; m->init = init;
    m->loaded = 1; m->handle = (int32_t)(0x200 + index);
    m->count = 0;
    for (uint64_t i = 0; i < segments && m->count < 16; ++i) {
        if (!(seg_flags[i] & 2)) continue;                         /* writable segments only */
        uint64_t lo = seg_address[i] > base ? seg_address[i] : base;
        uint64_t hi_seg = seg_address[i] + seg_size[i], hi_mod = base + size;
        uint64_t hi = hi_seg < hi_mod ? hi_seg : hi_mod;
        if (hi <= lo) continue;
        m->writable[m->count].offset = lo; m->writable[m->count].size = hi - lo; ++m->count;
    }
    m->snapshot = malloc(size ? size : 1);
    if (!m->snapshot) { fputs("Reload: snapshot allocation failed\n", stderr); return; }
    for (unsigned i = 0; i < m->count; ++i)
        memcpy(m->snapshot + (m->writable[i].offset - base), image + m->writable[i].offset, m->writable[i].size);
    printf("Reload: module %u (%s) at 0x%" PRIx64 " registered; %u writable range(s) snapshotted\n",
           index, m->name, base, m->count);
    ++reload_count;
}

static ReloadModule *find_by_path(const char *path) {
    if (!path) return NULL;
    const char *file = strrchr(path, '/');
    file = file ? file + 1 : path;
    for (unsigned i = 0; i < reload_count; ++i)
        if (!strcmp(reload_modules[i].name, file)) return &reload_modules[i];
    return NULL;
}

/* sceKernelLoadStartModule for a linked module: its handle, 0 when the path is not one. */
int32_t runtime_reload_load(const char *path) {
    ReloadModule *m = find_by_path(path);
    if (!m) return 0;
    if (m->loaded) {
        printf("Reload: %s loaded (already started at boot)\n", m->name);
        return m->handle;
    }
    for (unsigned i = 0; i < m->count; ++i)
        memcpy(m->image + m->writable[i].offset, m->snapshot + (m->writable[i].offset - m->base), m->writable[i].size);
    typedef int (ABI *ModuleInit)(uint64_t, void *, void *);
    int result = ((ModuleInit)(m->image + m->init))(0, NULL, NULL);
    printf("Reload: %s reloaded: data restored, module_start returned %d\n", m->name, result);
    fflush(stdout);
    m->loaded = 1;
    return m->handle;
}

/* sceKernelStopUnloadModule for a linked module: 1 when handled (the game's unload succeeds). */
int runtime_reload_unload(int32_t handle) {
    for (unsigned i = 0; i < reload_count; ++i) {
        ReloadModule *m = &reload_modules[i];
        if (m->handle != handle) continue;
        if (!m->loaded) return 0;
        m->loaded = 0;
        printf("Reload: %s unloaded; the next load starts it fresh\n", m->name);
        fflush(stdout);
        return 1;
    }
    return 0;
}
