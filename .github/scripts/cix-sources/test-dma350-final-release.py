#!/usr/bin/env python3
"""Check the callback-drain and resource-ownership ordering at final release."""
import subprocess
import sys
import tempfile
from pathlib import Path

source = Path(sys.argv[1]).read_text()
start = source.index("static void d350_free_chan_resources(")
release = source[start:source.index("\n}", start) + 2]
model = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stddef.h>
struct d350 {
    int remote_ctrl, teardown;
    struct { bool managed_stop_required; } dma;
    bool final_fault, detached;
    unsigned long requests;
};
static int pins;
#define guard(type) (void)
#define __module_get(module) pins++
#define clear_bit_unlock(n, addr) ((addr) &= ~(1ul << (n)))
struct dma_chan { struct d350 *device; };
struct d350_chan {
    int irq, id, vc, *base;
    unsigned req_line, mem_size;
    bool irq_routed, resources_allocated;
};
#define U32_MAX (~0U)
static struct d350_chan dch_model;
static bool terminal, stop_returned, callback_pending, drained;
static int irq_releases, route_writes, mask_writes, resource_releases;
#define to_d350_chan(chan) (&dch_model)
#define to_d350(dev) (dev)
#define dev_crit(...) ((void)0)
#define dev_warn(...) ((void)0)
#define BIT(i) (1U << (i))
#define CH_INTREN 0
#define AUDSS_CRU_AP_IRQ 0
static int d350_terminate_all(struct dma_chan *chan)
{
    /* The active callback was copied before the final stop took vc.lock. */
    stop_returned = true;
    return terminal ? 0 : -ETIMEDOUT;
}
static void d350_synchronize(struct dma_chan *chan)
{
    assert(stop_returned && !drained);
    callback_pending = false;
    drained = true;
}
static int regmap_update_bits(int map, int off, unsigned int mask, int val)
{
    assert(drained && terminal);
    route_writes++;
    return 0;
}
static void writel_relaxed(int val, int *reg)
{
    assert(drained && terminal);
    mask_writes++;
}
static void free_irq(int irq, struct d350_chan *ch)
{
    assert(drained && terminal);
    irq_releases++;
}
static unsigned payload_frees;
static void d350_free_mem(struct d350_chan *c)
{
    assert(drained && terminal && !callback_pending && c->mem_size);
    c->mem_size = 0;
    payload_frees++;
}
static void vchan_free_chan_resources(int *vc)
{
    assert(drained && terminal);
    resource_releases++;
}
"""
cases = r"""
int main(void)
{
    struct d350 ctrl = {.dma.managed_stop_required=true};
    struct dma_chan chan = {.device = &ctrl};
    int reg = 0;
    for (int success = 0; success < 2; success++) {
        ctrl.requests = 1;
        terminal = success;
        callback_pending = true;
        drained = stop_returned = false;
        dch_model = (struct d350_chan){.resources_allocated = true,
                                       .irq_routed = true, .base = &reg};
        d350_free_chan_resources(&chan);
        assert(drained && !callback_pending);
        assert(ctrl.requests == !success && pins == 1);
        if (!success) {
            callback_pending = true;
            drained = stop_returned = false;
            d350_free_chan_resources(&chan);
            assert(drained && !callback_pending && ctrl.requests && pins == 1);
        }
        assert(dch_model.resources_allocated == !success);
        assert(dch_model.irq_routed == !success);
        assert(mask_writes == success && route_writes == success);
        assert(irq_releases == success && resource_releases == success);
        ctrl.detached = true;
        stop_returned = false;
        d350_free_chan_resources(&chan);
        assert(!stop_returned);
        ctrl.detached = false;
    }
#ifdef MANAGED_FINITE
    /* A free memory channel does not own a peripheral request (including 0). */
    dch_model = (struct d350_chan){.resources_allocated = true,
        .req_line = U32_MAX, .mem_size = 4096, .base = &reg};
    ctrl.requests = 1;
    for (unsigned i = 0; i < 3; ++i) {
        terminal = i == 2;
        callback_pending = true;
        drained = stop_returned = false;
        d350_free_chan_resources(&chan);
        assert(drained && !callback_pending && ctrl.requests == 1);
        assert(payload_frees == terminal && pins == 1);
        assert(dch_model.mem_size == (terminal ? 0 : 4096));
    }
#endif
}
"""
if "d350_free_mem(dch)" in release:
    model += "#define MANAGED_FINITE 1\n"
with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp, "release.c")
    exe = Path(tmp, "release")
    src.write_text("\n".join([model, release, cases]))
    subprocess.run(["cc", "-std=gnu11", "-Werror", "-O1", "-fsanitize=address,undefined",
                    str(src), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)

# Exercise the provider-independent guard. The freezer can forget a wakeup
# signal before device prepare, and .remove can race a later device walk.
if "d350_detach(" in source:
    def function(name):
        first = source.index("static int " + name + "(")
        return source[first:source.index("\n}", first) + 2]

    assert source.index("ret = d350_register_guard();") < source.index("ret = dma_async_device_register(")
    assert ".prepare = d350_check_quarantine," in source
    assert "LATE_SYSTEM_SLEEP_PM_OPS(d350_check_quarantine," in source
    assert source.index("list_add(&dmac->quarantine,") < source.index("pm_system_wakeup();")
    assert "dev_pm_domain_detach(&pdev->dev, false);" in source
    pm = r"""
#include <errno.h>
#include <stdbool.h>
#include <assert.h>
#include <stddef.h>
struct device { int val; };
struct notifier_block;
static bool lost;
#define guard(type) (void)
static int d350_quarantine_lock;
#define list_empty(list) (!lost)
#define notifier_from_errno(e) (e)
enum {PM_SUSPEND_PREPARE, PM_RESTORE_PREPARE, PM_HIBERNATION_PREPARE, NOTIFY_DONE=0};
"""
    test = r"""
int main(void)
{
    for (int action = 0; action < 3; action++) {
        /* Publish a failed detach at each boundary, or never (4). */
        for (int at = 0; at <= 4; at++) {
            bool abort = false;
            lost = false;
            for (int phase = 0; phase < 4; phase++) {
                if (phase == at)
                    lost = abort = true;
                if (!phase && d350_pm_notify(NULL, action, NULL))
                    break;
                if (phase == 1)
                    abort = false; /* pm_wakeup_clear(0) */
                if ((phase == 1 || phase == 2) && d350_check_quarantine(NULL)) {
                    abort = true;
                    break;
                }
            }
            assert(abort == (at != 4));
            assert(d350_pm_notify(NULL, action, NULL) == (lost ? -EBUSY : 0));
        }
    }
}
"""
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp, "sleep.c")
        exe = Path(tmp, "sleep")
        src.write_text("\n".join([pm, function("d350_check_quarantine"),
                                  function("d350_pm_notify"), test]))
        subprocess.run(["cc", "-std=gnu11", "-Werror", "-O1", "-fsanitize=address,undefined",
                        str(src), "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True)
    print("PASS persisted detach veto across notifier, freezer, device prepare and late sleep")

# Hold a real read/write lock from buffer acquisition through verification.
# The simulated hardware can release one channel and leave its peer poisoned.
if "d350_mem_begin(" in source:
    def body(name):
        start = source.index(name + "(")
        return source[source.rindex("\nstatic ", 0, start)+1:source.index("\n}", start)+2]

    mock = r"""
#include <assert.h>
#include <errno.h>
#include <pthread.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdlib.h>
#define __maybe_unused
#define U32_MAX UINT32_MAX
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define guard(type) test_##type
#define test_mutex (void)
#define test_spinlock_irqsave (void)
#define test_rwsem_write pthread_rwlock_t *held __attribute__((cleanup(unlock))) = lock
#define __cond_acquires_shared(ret, sem)
#define __releases_shared(sem)
#define down_read(p) assert(!pthread_rwlock_rdlock(p))
#define up_read(p) assert(!pthread_rwlock_unlock(p))
#define down_write_trylock(p) (!pthread_rwlock_trywrlock(p))
#define up_write(p) up_read(p)
static pthread_barrier_t entered;
static pthread_rwlock_t *lock(pthread_rwlock_t *p) {
    pthread_barrier_wait(&entered);
    assert(!pthread_rwlock_wrlock(p));
    return p;
}
static void unlock(pthread_rwlock_t **p) { up_write(*p); }
#define cmpxchg(p,old,val) __sync_val_compare_and_swap(p,old,val)
#define smp_store_release(p,val) __atomic_store_n(p,val,__ATOMIC_RELEASE)
#define dma_max_mapping_size(d) (1U<<20)
#define dev_get_drvdata(d) ((d)->ctrl)
#define to_d350(d) ((struct d350 *)(d))
#define to_d350_chan(c) ((struct d350_chan *)(c))
#define regmap_update_bits(...) 0
#define dev_warn(...) abort()
#define writel(...) ((void)0)
#define free_irq(...) ((void)0)
#define __module_get(...) ((void)0)
#define module_put(...) ((void)0)
#define list_add(...) ((void)0)
#define kref_get(...) ((void)0)
#define dev_crit(...) ((void)0)
#define pm_system_wakeup() ((void)0)
#define GFP_KERNEL 0
struct device { struct d350 *ctrl; };
struct dma_device { struct device *dev; bool managed_stop_required; };
struct dma_chan { struct dma_device *device; };
struct dmaengine_mem_buf { void *cpu; uint64_t addr; };
struct d350_chan {
    struct {struct dma_chan chan; int lock;} vc;
    bool initialized, resources_allocated, quiesce_failed, mem_active, irq_routed, desc;
    unsigned req_line;
    size_t mem_size;
    struct dmaengine_mem_buf mem[2];
};
struct d350 {
    struct dma_device dma;
    pthread_rwlock_t mem_access;
    bool detached, sleeping, failed_detach, final_fault;
    int teardown, nchan;
    struct d350_chan channels[2];
};
static int attempts, fail_at, invalid_at, frees, drained, d350_quarantine_lock;
static void *dma_alloc_coherent(struct device *dev, size_t n, uint64_t *addr, int flags)
{
    *addr = 0x30000000ULL + 4096 * ++attempts;
    return attempts == fail_at ? NULL : calloc(1,n);
}
static int d350_validate_dma_range(struct d350 *d, uint64_t addr, size_t n)
{ return attempts == invalid_at ? -ERANGE : 0; }
static void dma_free_coherent(struct device *dev, size_t n, void *ptr, uint64_t addr)
{
    assert(!dev->ctrl->detached || drained);
    assert(ptr && n == 4096 && addr >= 0x30000000);
    frees++;
    free(ptr);
}
static int d350_terminate_all(struct dma_chan *c)
{ drained = 0; return to_d350_chan(c)->quiesce_failed ? -ETIMEDOUT : 0; }
static void d350_synchronize(struct dma_chan *c) { drained++; }
static int d350_system_resume(struct device *);
"""
    checks = r"""
static void *detach(void *d) { d350_detach(d); return NULL; }
static void *resume(void *dev) { assert(!d350_system_resume(dev)); return NULL; }
int main(void)
{
    struct d350 d = {.mem_access = PTHREAD_RWLOCK_INITIALIZER, .nchan = 2};
    struct device dev = {&d};
    struct dmaengine_mem_buf *buf, *peer;
    struct dma_chan *a = &d.channels[0].vc.chan, *b = &d.channels[1].vc.chan;
    pthread_t thread;
    d.dma = (struct dma_device){&dev, true};
    for (int i=0; i<2; i++)
        d.channels[i] = (struct d350_chan){.initialized=true, .resources_allocated=true,
                         .req_line=U32_MAX, .vc.chan.device=&d.dma};
    assert(!pthread_barrier_init(&entered,NULL,2));
    fail_at=2;
    assert(d350_mem_begin(a,4096,&buf)==-ENOMEM && frees==1);
    invalid_at=4;
    assert(d350_mem_begin(a,4096,&buf)==-ERANGE && frees==3);
    assert(!d350_suspend(&dev));
    assert(d350_mem_begin(a,4096,&buf)==-EBUSY);
    assert(!pthread_create(&thread,NULL,resume,&dev));
    pthread_barrier_wait(&entered);
    assert(!pthread_join(thread,NULL));
    assert(!d350_mem_begin(a,4096,&buf));
    assert(d350_mem_begin(a,4096,&peer)==-EBUSY);
    assert(d350_suspend(&dev)==-EBUSY);
    assert(!d350_mem_begin(b,4096,&peer) && peer!=buf);
    d.channels[0].quiesce_failed=true;
    d350_mem_end(a);
    assert(d350_mem_begin(a,4096,&buf)==-EIO);
    d350_mem_end(b);
    assert(d350_suspend(&dev)==-EBUSY);
    assert(!d350_mem_begin(b,4096,&peer) && attempts==8);
    assert(!pthread_create(&thread,NULL,detach,&d));
    pthread_barrier_wait(&entered);
    assert(!d.detached && frees==3);
    *(volatile char *)peer[1].cpu=1;
    d350_mem_end(b);
    assert(!pthread_join(thread,NULL));
    assert(d.detached && d.failed_detach && frees==5 && d.channels[0].mem_size==4096);
    assert(!d.channels[1].mem_size && d350_mem_begin(b,4096,&peer)==-EBUSY);
    /* Only the simulation can now relinquish its quarantined storage. */
    free(buf[0].cpu);
    free(buf[1].cpu);
    pthread_barrier_destroy(&entered);
}
"""
    actual = [body("d350_" + name) for name in
              ("can_prepare", "free_mem", "mem_begin", "mem_end", "detach",
               "suspend", "system_resume")]
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp, "provider")
        subprocess.run(["cc", "-std=gnu11", "-Werror", "-O1", "-fsanitize=address,undefined",
                        "-pthread", "-x", "c", "-", "-o", exe],
                       input="\n".join([mock, *actual, checks]), text=True, check=True)
        subprocess.run([str(exe)], check=True)
    print("PASS allocation unwind, peer progress, suspend, failed stop and concurrent removal")
