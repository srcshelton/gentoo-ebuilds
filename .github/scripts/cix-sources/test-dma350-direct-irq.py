#!/usr/bin/env python3
"""Run the selected DMA350 start paths with a retained or cleared interrupt mask."""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

source = Path(sys.argv[1]).read_text()


def function(name):
    start = source.index(name + "(")
    return source[source.rindex("\nstatic ", 0, start) + 1:source.index("\n}", start) + 2]


starts = "\n".join(function(name) for name in ("d350_start_linked", "d350_start_next"))
headers = [re.search(r"cmd\[0\] = ([^;]+);", function(name)).group(1)
           for name in ("d350_prep_memcpy", "d350_prep_memset")]
constants = set(re.findall(r"\b(?:CH|LINK)_[A-Z_0-9]+", "\n".join([starts, *headers])))
constants.update(("CH_INTREN_DONE", "CH_INTREN_ERR"))
if "invalid_done = !d350_finite_done(" in source:
    constants.update(("CH_STAT_DONE", "CH_STAT_INTR_DONE", "CH_STAT_ERR", "CH_STATUS"))
    starts = function("d350_finite_done") + "\n" + starts
defines = [re.search(r"^#define " + name + r"\s+[^\n]+", source, re.M).group()
           for name in sorted(constants)]

model = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#define BIT(n) (1U << (n))
typedef uint32_t u32;
struct virt_dma_desc { int node; struct {int cookie;} tx; };
struct virt_dma_chan { struct virt_dma_desc *next; };
struct d350_desc {
    struct virt_dma_desc vd;
    bool cyclic, scatter_gather;
    u32 total_len, command[32];
    uint64_t cmdlink_dma;
};
struct d350_chan {
    struct virt_dma_chan vc;
    struct d350_desc *desc;
    bool resources_allocated, quiesce_failed;
    unsigned char *base;
    u32 cookie, period_idx, residue, status;
};
enum { DMA_IN_PROGRESS };
static unsigned char registers[512];
static u32 irq_mask, mask_at_enable, mask_writes, enables, writes;
#define vchan_next_desc(vc) ((vc)->next)
#define list_del(node) ((void)(node))
#define to_d350_desc(vd) ((struct d350_desc *)(vd))
#define d350_desc_bytes(desc) ((desc)->total_len)
#define lower_32_bits(v) ((u32)(v))
#define upper_32_bits(v) ((u32)((v) >> 32))
#define dma_wmb() ((void)0)
"""
mmio = r"""
static void writel(u32 value, unsigned char *reg)
{
    assert(reg >= registers && reg < registers + sizeof(registers));
    writes++;
    if (reg == registers + CH_INTREN) {
        irq_mask = value;
        mask_writes++;
    }
    if (reg == registers + CH_CMD && value == CH_CMD_ENABLE) {
        mask_at_enable = irq_mask;
        enables++;
    }
}
#define writel_relaxed writel
"""

cases = r"""
int main(void)
{
    struct d350_desc desc = {.vd.tx.cookie = 11, .total_len = 128};
    struct d350_chan chan = {.base = registers, .resources_allocated = true,
                             .vc.next = &desc.vd};
    /* Direct copy/fill descriptors have no embedded LINK_INTREN word. */
    const u32 direct = CH_INTREN_DONE | CH_INTREN_ERR;
    const u32 inherited[] = {0, CH_INTREN_ERR, direct};
    const u32 headers[] = { DIRECT_HEADERS };
    for (unsigned cmd = 0; cmd < sizeof(headers) / sizeof(headers[0]); cmd++) {
        desc.command[0] = headers[cmd];
        for (unsigned i = 0; i < sizeof(inherited) / sizeof(inherited[0]); i++) {
            irq_mask = inherited[i];
            mask_writes = enables = 0;
            d350_start_next(&chan);
            assert(mask_writes == 1 && enables == 1 && mask_at_enable == direct);
            assert(chan.cookie == 11 && chan.residue == 128);
        }
    }
    /* The linked bootstrap suppresses DONE until the first command loads. */
    for (int cyclic = 0; cyclic <= 1; cyclic++) {
        desc.cyclic = cyclic;
        desc.scatter_gather = !cyclic;
        irq_mask = direct;
        mask_writes = enables = 0;
        d350_start_next(&chan);
        assert(mask_writes == 1 && enables == 1 && mask_at_enable == CH_INTREN_ERR);
    }
    desc.cyclic = desc.scatter_gather = false;
    /* No register access for an empty queue, poison or absent lease. */
    for (int i = 0; i < 3; i++) {
        chan.resources_allocated = i != 2;
        chan.quiesce_failed = i == 1;
        chan.vc.next = i ? &desc.vd : 0;
        writes = 0;
        d350_start_next(&chan);
        assert(writes == 0);
    }
    return 0;
}
"""
if "invalid_done = !d350_finite_done(" in source:
    mmio += r"""
static u32 idle_cmd, next_link, latched;
static u32 readl(unsigned char *addr)
{
    if (addr == registers + CH_CMD) return idle_cmd;
    if (addr == registers + CH_LINKADDR) return next_link;
    assert(addr == registers + CH_STATUS);
    return latched;
}
"""
    cases = cases.replace("    return 0;", r"""
    chan.desc = &desc;
    u32 event = CH_STAT_DONE | CH_STAT_INTR_DONE;
    latched = event;
    assert(d350_finite_done(&chan, event));
    assert(!d350_finite_done(&chan, CH_STAT_INTR_DONE));
    idle_cmd = CH_CMD_ENABLE;
    assert(!d350_finite_done(&chan, event));
    idle_cmd = 0;
    next_link = 64;
    assert(!d350_finite_done(&chan, event));
    next_link = 0;
    latched |= CH_STAT_ERR;
    assert(!d350_finite_done(&chan, event));
    latched = event;
    desc.cyclic = true;
    assert(!d350_finite_done(&chan, event));
    return 0;""")
with tempfile.TemporaryDirectory() as directory:
    src = Path(directory, "test.c")
    exe = Path(directory, "test")
    src.write_text("\n".join([model, *defines, mmio, starts, cases.replace("DIRECT_HEADERS", ", ".join(headers))]))
    subprocess.run(["cc", "-std=gnu11", "-Werror", "-O1", "-fsanitize=address,undefined",
                    str(src), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
