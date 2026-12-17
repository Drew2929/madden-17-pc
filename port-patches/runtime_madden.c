/* Madden NFL 17 (CUSA02095, base 1.00): the PS4 imports this game needs beyond the shared core.
 *
 * Found with `run.py --check-imports` (90 missing on first boot, 2026-11-07). Grouped:
 *   - Online/social dialogs and services the port has no network for (friend list, Facebook,
 *     invitations, PS Store, Np web API, Share Play, live streaming, video recording, screenshots,
 *     voice chat, companion app): every call succeeds or reports "nothing happened", dialogs
 *     finish immediately as "user canceled", so the game's own offline paths run.
 *   - libkernel/posix odds and ends: module list/info (eboot only), fcntl, mutexattr pshared,
 *     posix getschedparam.
 *   - AppContent: no add-ons mounted, plenty of temporary/download space.
 *   - The one EAWebKit import comes from the game's own EAWebKit.prx, linked via TLG_MODULES.
 * Threads (scePthreadAttr{Get,Set}stack, scePthread{Get,Set}schedparam) live in runtime_thread.c
 * and sce::Json's parser/getters in runtime_gr2_json.c, next to the code they extend.
 * Imports are matched by scoped NID (NID#library, libScePosix already folded into libkernel by
 * runtime.c), so this file works even before import_names.inc knows a name.
 */
#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "runtime.h"

#define ONCE(what) do { static int seen_; \
    if (!__atomic_exchange_n(&seen_,1,__ATOMIC_RELAXED)) printf("Runtime: %s (Madden)\n",what); } while (0)

/* ---- generic answers ---- */
static ABI int32_t ok(void) { return 0; }
static ABI int32_t ok_once_companion(void) { ONCE("companion app: not available"); return 0; }
static ABI int32_t ok_once_streaming(void) { ONCE("live streaming: not available"); return 0; }
static ABI int32_t ok_once_recording(void) { ONCE("video recording: not available"); return 0; }
static ABI int32_t ok_once_shareplay(void) { ONCE("Share Play: not available"); return 0; }
static ABI int32_t ok_once_voice(void) { ONCE("voice chat: not available"); return 0; }
static ABI int32_t ok_once_commerce(void) { ONCE("PS Store: not available"); return 0; }

/* ---- common dialogs (friend list, Facebook, invitations, commerce) ----
 * sce common dialog status: 0 none, 1 initialized, 2 running, 3 finished.
 * Result structs start with int32 result: 0 ok, 1 user canceled. Open succeeds and the dialog is
 * immediately "finished, canceled", so update/get-result loops end on their first pass. */
enum { DIALOG_NONE=0, DIALOG_INITIALIZED=1, DIALOG_RUNNING=2, DIALOG_FINISHED=3, RESULT_CANCELED=1 };
#define DIALOG(prefix, label) \
    static int32_t prefix##_status = DIALOG_NONE; \
    static ABI int32_t prefix##_initialize(void) { ONCE(label ": dialog initialized (canceled on open)"); prefix##_status=DIALOG_INITIALIZED; return 0; } \
    static ABI int32_t prefix##_terminate(void) { prefix##_status=DIALOG_NONE; return 0; } \
    static ABI int32_t prefix##_open(const void *param) { (void)param; prefix##_status=DIALOG_FINISHED; return 0; } \
    static ABI __attribute__((unused)) int32_t prefix##_close(void) { prefix##_status=DIALOG_INITIALIZED; return 0; } \
    static ABI int32_t prefix##_update_status(void) { return prefix##_status; } \
    static ABI int32_t prefix##_get_result(int32_t *result) { if (result) *result=RESULT_CANCELED; return 0; }
DIALOG(friendlist, "friend list")
DIALOG(facebook, "Facebook")
DIALOG(invitation, "invitation")
static ABI int32_t commerce_dialog_get_result(int32_t *result) { if (result) *result=RESULT_CANCELED; return 0; }
static ABI int32_t common_dialog_is_used(void) { return 0; } /* false: no system dialog on screen */

/* ---- companion app (second-screen HTTP server) ---- */
#define COMPANION_HTTPD_NO_EVENT ((int32_t)0x80E40008)
#define COMPANION_UTIL_NO_EVENT ((int32_t)0x80AD0008)
static ABI int32_t companion_httpd_get_event(void *event) { (void)event; return COMPANION_HTTPD_NO_EVENT; }
static ABI int32_t companion_util_get_event(void *event) { (void)event; return COMPANION_UTIL_NO_EVENT; }

/* ---- Np web API (PSN REST): no network, no signed-in user ---- */
#define NP_WEBAPI_SIGNED_IN_USER_NOT_FOUND ((int32_t)0x80552910)
static ABI int32_t webapi_unavailable(void) { ONCE("Np web API: no signed-in user"); return NP_WEBAPI_SIGNED_IN_USER_NOT_FOUND; }

/* ---- misc services ---- */
static ABI int32_t netctl_get_result(int32_t event_type, int32_t *error_code) { (void)event_type; if (error_code) *error_code=0; return 0; }
static ABI int32_t np_auth_abort(int32_t request) { (void)request; return 0; }
static ABI int32_t np_party_check_callback(void) { return 0; }
static ABI int32_t playgo_prefetch(int32_t handle, const void *chunks, uint32_t count, int32_t locus) {
    (void)handle; (void)chunks; (void)count; (void)locus; return 0; /* everything is already on disk */
}
#define SAVE_DATA_NOT_FOUND ((int32_t)0x809F0008)
/* sceSaveDataLoadIcon: Madden writes the icon (SaveIcon) and reads it back right away; a
 * "not found" here made it discard every save. The mount point -> directory map comes from the
 * Mount wrapper below; the icon is the icon0.png runtime_savedata.c wrote. */
typedef struct { void *buffer; uint64_t buffer_size, data_size; uint8_t reserved[32]; } LoadIconArg;
static struct { char point[16]; char dir[32]; int32_t user; } mounted_dirs[16];
static void remember_mount(const char *point, const char *dir, int32_t user) {
    for (unsigned i=0;i<16;++i) if (!mounted_dirs[i].point[0] || !strcmp(mounted_dirs[i].point,point)) {
        snprintf(mounted_dirs[i].point,16,"%s",point); snprintf(mounted_dirs[i].dir,32,"%s",dir); mounted_dirs[i].user=user; return;
    }
}
static ABI int32_t savedata_load_icon(const char *mount, LoadIconArg *icon) {
    if (!mount || !icon || !icon->buffer) return (int32_t)0x809F0000;
    for (unsigned i=0;i<16;++i) {
        if (!mounted_dirs[i].point[0] || strcmp(mounted_dirs[i].point,mount)) continue;
        char path[720];
        if (runtime_savedata_icon(mounted_dirs[i].user,mounted_dirs[i].dir,path,sizeof(path))) break;
        FILE *f=fopen(path,"rb");
        if (!f) break;
        size_t n=fread(icon->buffer,1,icon->buffer_size,f);
        int more=fgetc(f)!=EOF; fclose(f);
        if (more) { printf("Runtime: SaveData icon of %s is larger than the game's buffer (%llu)\n",mounted_dirs[i].dir,(unsigned long long)icon->buffer_size); return (int32_t)0x809F0000; }
        icon->data_size=n;
        return 0;
    }
    ONCE("SaveData: icon not found");
    return SAVE_DATA_NOT_FOUND;
}
static ABI int32_t screenshot_toggle(void) { return 0; }

/* ---- AppContent: no add-ons, generous space ---- */
#define APP_CONTENT_NOT_FOUND ((int32_t)0x80D90005)
static ABI int32_t addcont_mount(uint32_t service, const char *label, void *mount) {
    (void)service; (void)mount; ONCE("AppContent: no add-on content");
    if (label) printf("Runtime: sceAppContentAddcontMount(%s): not found (Madden)\n",label);
    return APP_CONTENT_NOT_FOUND;
}
static ABI int32_t addcont_unmount(const void *mount) { (void)mount; return 0; }
static ABI int32_t space_kb(const void *mount, uint64_t *kb) { (void)mount; if (kb) *kb=UINT64_C(4)*1024*1024; return 0; } /* 4 GiB */
static ABI int32_t temporary_format(const void *mount) { (void)mount; return 0; }

/* ---- libkernel / posix ---- */
#define KERNEL_EFAULT ((int32_t)0x8002000e)
#define KERNEL_EINVAL ((int32_t)0x80020016)
#define KERNEL_ESRCH ((int32_t)0x80020003)
/* SceKernelModuleInfo: u64 size; char name[256]; {u64 address; u32 size; s32 prot}[4]; u32 count; u8 fingerprint[20]. */
typedef struct { uint64_t address; uint32_t size; int32_t prot; } ModuleSegment;
typedef struct { uint64_t st_size; char name[256]; ModuleSegment segments[4]; uint32_t num_segments; uint8_t fingerprint[20]; } ModuleInfo;
_Static_assert(sizeof(ModuleInfo)==0x160,"SceKernelModuleInfo is 0x160 bytes");
static ABI int32_t module_list(int32_t *handles, uint64_t capacity, uint64_t *count) {
    if (!handles || !count) return KERNEL_EFAULT;
    ONCE("sceKernelGetModuleList: eboot only");
    if (capacity>=1) handles[0]=0;
    *count=capacity>=1 ? 1 : 0;
    return 0;
}
static ABI int32_t module_info(int32_t handle, ModuleInfo *info) {
    if (!info) return KERNEL_EFAULT;
    if (info->st_size!=sizeof *info) return KERNEL_EINVAL;
    if (handle!=0) return KERNEL_ESRCH;
    memset(info->name,0,sizeof info->name); strcpy(info->name,"eboot.bin");
    memset(info->segments,0,sizeof info->segments); info->num_segments=0;
    memset(info->fingerprint,0,sizeof info->fingerprint);
    return 0;
}
static ABI int32_t kernel_fcntl(int32_t fd, int32_t cmd, uint64_t arg) { (void)fd; (void)cmd; (void)arg; return 0; }
static ABI int32_t posix_mutexattr_setpshared(void *attr, int32_t pshared) { (void)attr; (void)pshared; return 0; }
static ABI int32_t posix_getschedparam(void *thread, int32_t *policy, int32_t *param) {
    (void)thread; if (policy) *policy=1; if (param) *param=0; return 0; /* SCHED_FIFO, priority 0 */
}


/* ---- SaveData tracing (TLG_SAVE_TRACE=0 turns it off): every save call and its result, so a
 * failed save shows which step the game gave up on. The real work stays in runtime_savedata.c /
 * runtime_services.c; these wrappers resolve the original once and pass through. */
#include <stdlib.h>
static int save_trace(void) {
    static int on=-1;
    if (on<0) { const char *v=getenv("TLG_SAVE_TRACE"); on=!(v && !strcmp(v,"0")); }
    return on;
}
typedef struct { int32_t user, pad; const char *title; const char *dir; const void *fp; uint64_t blocks; uint32_t mode; } TraceMount1;
typedef struct { char point[16]; uint64_t required; uint32_t unused, status; } TraceMountResult;
typedef struct { int32_t user, pad; const char *title; const char *dir; } TraceDelete;
#define ORIG(name,nid) static void *orig_##name; \
    static void *get_##name(void) { if (!orig_##name) orig_##name=(void *)runtime_savedata_resolve(nid); return orig_##name; }
#define ORIGS(name,nid) static void *orig_##name; \
    static void *get_##name(void) { if (!orig_##name) orig_##name=(void *)runtime_services_resolve(nid); return orig_##name; }
ORIG(mount,"32HQAQdwM2o#libSceSaveData") ORIG(umount,"BMR4F-Uek3E#libSceSaveData")
ORIG(setparam,"85zul--eGXs#libSceSaveData") ORIG(saveicon,"c88Yy54Mx0w#libSceSaveData")
ORIG(delete,"S1GkePI17zQ#libSceSaveData") ORIG(search,"dyIhnXq-0SM#libSceSaveData")
ORIGS(dlgopen,"4tPhsP6FpDI#libSceSaveDataDialog") ORIGS(dlgupdate,"KK3Bdg1RWK0#libSceSaveDataDialog")
ORIGS(dlgstatus,"ERKzksauAJA#libSceSaveDataDialog")
static ABI int32_t tr_mount(const TraceMount1 *m, TraceMountResult *r) {
    int32_t (ABI *f)(const void *,void *)=get_mount();
    int32_t rc=f ? f(m,r) : (int32_t)0x809F0001;
    if (!rc && m && m->dir) remember_mount(r->point,m->dir,m->user);
    if (save_trace()) printf("SaveTrace: Mount(dir=%s, mode=0x%x, blocks=%llu) -> 0x%x%s%s status=%u\n",
        m && m->dir ? m->dir : "?", m ? m->mode : 0, m ? (unsigned long long)m->blocks : 0ULL, (unsigned)rc,
        rc ? "" : " at ", rc ? "" : r->point, rc ? 0 : r->status);
    return rc;
}
static ABI int32_t tr_umount(const char *point) {
    int32_t (ABI *f)(const char *)=get_umount(); int32_t rc=f ? f(point) : (int32_t)0x809F0001;
    if (save_trace()) printf("SaveTrace: Umount(%s) -> 0x%x\n",point ? point : "?",(unsigned)rc); return rc;
}
static ABI int32_t tr_setparam(const char *point, uint32_t type, const void *buf, uint64_t size) {
    int32_t (ABI *f)(const char *,uint32_t,const void *,uint64_t)=get_setparam(); int32_t rc=f ? f(point,type,buf,size) : (int32_t)0x809F0001;
    if (save_trace()) printf("SaveTrace: SetParam(%s, type=%u, size=%llu) -> 0x%x\n",point ? point : "?",type,(unsigned long long)size,(unsigned)rc); return rc;
}
static ABI int32_t tr_saveicon(const char *point, const void *icon) {
    int32_t (ABI *f)(const char *,const void *)=get_saveicon(); int32_t rc=f ? f(point,icon) : (int32_t)0x809F0001;
    if (save_trace()) printf("SaveTrace: SaveIcon(%s) -> 0x%x\n",point ? point : "?",(unsigned)rc); return rc;
}
static ABI int32_t tr_delete(const TraceDelete *d) {
    int32_t (ABI *f)(const void *)=get_delete(); int32_t rc=f ? f(d) : (int32_t)0x809F0001;
    if (save_trace()) printf("SaveTrace: Delete(dir=%s) -> 0x%x\n",d && d->dir ? d->dir : "?",(unsigned)rc); return rc;
}
static ABI int32_t tr_search(const void *cond, void *result) {
    int32_t (ABI *f)(const void *,void *)=get_search(); int32_t rc=f ? f(cond,result) : (int32_t)0x809F0001;
    if (save_trace()) printf("SaveTrace: DirNameSearch -> 0x%x, hits=%u\n",(unsigned)rc,result ? *(const uint32_t *)result : 0); return rc;
}
static ABI int32_t tr_dlgopen(const unsigned char *param) {
    int32_t (ABI *f)(const void *)=get_dlgopen(); int32_t rc=f ? f(param) : (int32_t)0x80B20001;
    if (save_trace()) printf("SaveTrace: DialogOpen(mode=%u) -> 0x%x\n",param ? *(const uint32_t *)(param+52) : 0,(unsigned)rc); return rc;
}
static ABI int32_t tr_dlgupdate(void) {
    int32_t (ABI *f)(void)=get_dlgupdate(); int32_t rc=f ? f() : 0;
    static int last=-1; if (save_trace() && rc!=last) { printf("SaveTrace: DialogUpdateStatus -> %d\n",rc); last=rc; } return rc;
}
static ABI int32_t tr_dlgstatus(void) {
    int32_t (ABI *f)(void)=get_dlgstatus(); int32_t rc=f ? f() : 0;
    static int last=-1; if (save_trace() && rc!=last) { printf("SaveTrace: DialogGetStatus -> %d\n",rc); last=rc; } return rc;
}

static const struct { const char *nid; void *fn; } table[]={
    /* SaveData tracing wrappers (resolved before runtime_savedata.c) */
    {"32HQAQdwM2o#libSceSaveData",tr_mount}, {"BMR4F-Uek3E#libSceSaveData",tr_umount},
    {"85zul--eGXs#libSceSaveData",tr_setparam}, {"c88Yy54Mx0w#libSceSaveData",tr_saveicon},
    {"S1GkePI17zQ#libSceSaveData",tr_delete}, {"dyIhnXq-0SM#libSceSaveData",tr_search},
    {"4tPhsP6FpDI#libSceSaveDataDialog",tr_dlgopen}, {"KK3Bdg1RWK0#libSceSaveDataDialog",tr_dlgupdate},
    {"ERKzksauAJA#libSceSaveDataDialog",tr_dlgstatus},
    /* EAWebKit: not stubbed; the game's own EAWebKit.prx is linked (TLG_MODULES) and exports it. */
    /* libSceAppContent */
    {"VANhIWcqYak#libSceAppContent",addcont_mount}, {"3rHWaV-1KC4#libSceAppContent",addcont_unmount},
    {"Gl6w5i0JokY#libSceAppContent",space_kb}, {"SaKib2Ug0yI#libSceAppContent",space_kb},
    {"a5N7lAG0y2Q#libSceAppContent",temporary_format},
    /* libSceCommonDialog */
    {"BQ3tey0JmQM#libSceCommonDialog",common_dialog_is_used},
    /* libSceCompanionHttpd / Util */
    {"OA6FbORefbo#libSceCompanionHttpd",ok_once_companion}, {"+-du9tWgE9s#libSceCompanionHttpd",ok},
    {"k7F0FcDM-Xc#libSceCompanionHttpd",ok}, {"0SCgzfVQHpo#libSceCompanionHttpd",ok},
    {"-0c9TCTwnGs#libSceCompanionHttpd",ok}, {"xweOi2QT-BE#libSceCompanionHttpd",ok},
    {"8pWltDG7h6A#libSceCompanionHttpd",ok}, {"h3OvVxzX4qM#libSceCompanionHttpd",ok},
    {"Vku4big+IYM#libSceCompanionHttpd",companion_httpd_get_event},
    {"cE5Msy11WhU#libSceCompanionUtil",companion_util_get_event},
    /* libSceGameLiveStreaming */
    {"kvYEw2lBndk#libSceGameLiveStreaming",ok_once_streaming}, {"9yK6Fk8mKOQ#libSceGameLiveStreaming",ok},
    {"K0QxEbD7q+c#libSceGameLiveStreaming",ok}, {"dWM80AX39o4#libSceGameLiveStreaming",ok},
    /* libSceInvitationDialog */
    {"XvA5KS56wcs#libSceInvitationDialog",invitation_initialize}, {"B6HVJtDYxEE#libSceInvitationDialog",invitation_terminate},
    {"0zU0G+wiVLA#libSceInvitationDialog",invitation_open}, {"WWtCL5lzi7Y#libSceInvitationDialog",invitation_close},
    {"9+g9iOq+7kg#libSceInvitationDialog",invitation_update_status}, {"8XKR6wa64iQ#libSceInvitationDialog",invitation_get_result},
    /* libSceNpFriendListDialog */
    {"2L-W-ZYn2Qo#libSceNpFriendListDialog",friendlist_initialize}, {"ECEzk+K9L2k#libSceNpFriendListDialog",friendlist_terminate},
    {"zUM-RG5Hmyc#libSceNpFriendListDialog",friendlist_open}, {"frwz3eyuA6w#libSceNpFriendListDialog",friendlist_update_status},
    {"Z4JJhXCnIvY#libSceNpFriendListDialog",friendlist_get_result},
    /* libSceNpSnsFacebookDialog */
    {"tdQArULbNQk#libSceNpSnsFacebookDialog",facebook_initialize}, {"cdqOFyupRS4#libSceNpSnsFacebookDialog",facebook_terminate},
    {"Hi3onqHSN6M#libSceNpSnsFacebookDialog",facebook_open}, {"YSUOhyK9Jd4#libSceNpSnsFacebookDialog",facebook_close},
    {"fjV7C8H0Y8k#libSceNpSnsFacebookDialog",facebook_update_status}, {"AifdcI1aKas#libSceNpSnsFacebookDialog",facebook_get_result},
    /* libSceNpCommerce */
    {"DHmwsa6S8Tc#libSceNpCommerce",ok_once_commerce}, {"dsqCVsNM0Zg#libSceNpCommerce",ok},
    {"NU3ckGHMFXo#libSceNpCommerce",ok}, {"r42bWcQbtZY#libSceNpCommerce",commerce_dialog_get_result},
    /* libSceNpWebApi */
    {"79M-JqvvGo0#libSceNpWebApi",webapi_unavailable}, {"5Mn7TYwpl30#libSceNpWebApi",ok},
    {"KjNeZ-29ysQ#libSceNpWebApi",webapi_unavailable}, {"sIFx734+xys#libSceNpWebApi",webapi_unavailable},
    {"PfQ+f6ws764#libSceNpWebApi",ok}, {"kJQJE0uKm5w#libSceNpWebApi",webapi_unavailable},
    {"2edrkr0c-wg#libSceNpWebApi",ok},
    /* libSceNetCtl, NpAuth, NpParty, PlayGo, SaveData, ScreenShot */
    {"0cBgduPRR+M#libSceNetCtl",netctl_get_result},
    {"cE7wIsqXdZ8#libSceNpAuth",np_auth_abort},
    {"3e4k2mzLkmc#libSceNpParty",np_party_check_callback},
    {"-Q1-u1a7p0g#libScePlayGo",playgo_prefetch},
    {"cGjO3wM3V28#libSceSaveData",savedata_load_icon},
    {"2xxUtuC-RzE#libSceScreenShot",screenshot_toggle}, {"tIYf0W5VTi8#libSceScreenShot",screenshot_toggle},
    /* libSceSharePlay, VideoRecording, Voice */
    {"isruqthpYcw#libSceSharePlay",ok_once_shareplay}, {"UaLjloJinow#libSceSharePlay",ok}, {"co2NCj--pnc#libSceSharePlay",ok},
    {"7QoTYzVuzto#libSceVideoRecording",ok_once_recording}, {"Fc8qxlKINYQ#libSceVideoRecording",ok}, {"KHvkPQJDMLk#libSceVideoRecording",ok},
    {"TexwmOHQsDg#libSceVoice",ok_once_voice}, {"Z6QV6j7igvE#libSceVoice",ok}, {"elcxZTEfHZM#libSceVoice",ok}, {"udAxvCePkUs#libSceVoice",ok},
    /* libkernel / libScePosix (folded into #libkernel by canonical_name) */
    {"IuxnUuXk6Bg#libkernel",module_list}, {"kUpgrXIrz7Q#libkernel",module_info},
    {"SoZkxZkCHaw#libkernel",kernel_fcntl},
    {"EXv3ztGqtDM#libkernel",posix_mutexattr_setpshared}, {"FIs3-UQT9sg#libkernel",posix_getschedparam},
};
uintptr_t runtime_madden_resolve(const char *name) {
    for (size_t i=0;i<sizeof(table)/sizeof(*table);++i)
        if (!strcmp(name,table[i].nid)) return (uintptr_t)table[i].fn;
    return 0;
}
