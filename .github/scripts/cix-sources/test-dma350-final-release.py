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
    int irq, id, vc, *base, req_line;
    bool irq_routed, resources_allocated;
};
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
}
"""
with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp, "release.c")
    exe = Path(tmp, "release")
    src.write_text("\n".join([model, release, cases]))
    subprocess.run(["cc", "-std=gnu11", "-Werror", "-O1", "-fsanitize=address,undefined",
                    str(src), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
