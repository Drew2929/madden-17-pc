/* ---- Madden NFL 17: full-stack attribute get/set and per-thread scheduling parameters ---- */
static ABI int32_t attr_get_stack_full(ThreadAttr **slot,void **addr,uint64_t *size) {
    ThreadAttr *a=find_attr(slot);
    if (!a || !addr || !size) return ERR(22);
    *addr=NULL; *size=a->stack; return 0;
}
static ABI int32_t attr_set_stack_full(ThreadAttr **slot,void *addr,uint64_t size) {
    ThreadAttr *a=find_attr(slot);
    if (!a || size<16384) return ERR(22);
    (void)addr; /* a guest-provided stack is not used: guest threads run on host stacks */
    a->stack=size; return 0;
}
static ABI int32_t thread_get_schedparam(void *thread,int *policy,int *param) {
    GuestThread *t=find_thread(thread);
    if (!t) return ERR(3);
    if (policy) *policy=t->attr.policy;
    if (param) *param=t->attr.prio;
    return 0;
}
static ABI int32_t thread_set_schedparam(void *thread,int policy,const int *param) {
    GuestThread *t=find_thread(thread);
    if (!t) return ERR(3);
    t->attr.policy=policy;
    if (param) t->attr.prio=*param;
    return 0;
}
