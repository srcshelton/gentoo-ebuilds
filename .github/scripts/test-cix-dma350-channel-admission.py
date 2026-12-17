"""Compile provider controls and each prepare path up to its first allocation."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

source = Path(sys.argv[1]).read_text()

def function(name):
    start = source.index(name + '(')
    return source[source.rindex('\nstatic ', 0, start) + 1 : source.index('\n}', start) + 2]

# At the first allocation, return a sentinel. Everything before that point,
# including range and slave-configuration checks, is actual provider code.
functions = [function(name) for name in (
    'd350_can_prepare', 'd350_pause', 'd350_resume', 'd350_slave_params',
    'd350_device_config',
)]
finite = 'static bool d350_mem_range(' in source
if finite:
    functions.append(function('d350_mem_range'))
for name in ('d350_prep_memcpy', 'd350_prep_memset', 'd350_prep_slave_sg', 'd350_prep_dma_cyclic'):
    before, allocation, _ = function(name).partition('\tdesc = kzalloc')
    assert allocation, name
    functions.append(before + '\tallocations++;\n\treturn &sentinel;\n}')

preamble = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef uint32_t u32;
typedef uint8_t u8;
typedef uint64_t phys_addr_t, dma_addr_t;
enum dma_transfer_direction { DMA_MEM_TO_DEV, DMA_DEV_TO_MEM };
enum dma_slave_buswidth { WIDTH = 4 };
enum { DMA_IN_PROGRESS, DMA_PAUSED, DMA_ERROR };
#define BIT(x) (1u << (x))
#define CH_CMD 0
#define CH_CMD_PAUSE BIT(4)
#define CH_CMD_RESUME BIT(5)
#define CH_TRIGINCFG_SEL 255u
#define __ffs(v) __builtin_ctz(v)
#define FIELD_FIT(mask,val) (((val) & ~(mask)) == 0)
#define IS_ALIGNED(v,a) (((v) & ((a)-1)) == 0)
#define is_power_of_2(v) ((v) && !((v) & ((v)-1)))
#define U32_MAX UINT32_MAX
struct dma_slave_config { phys_addr_t src_addr, dst_addr; enum dma_slave_buswidth src_addr_width, dst_addr_width; bool client_managed_stop; };
struct d350 { unsigned nreq; struct {unsigned src_addr_widths, dst_addr_widths; bool managed_stop_required;} dma; bool managed_stop_required, reserved_mem; };
struct dma_chan { struct d350 *device; };
struct d350_chan { struct {struct dma_chan chan; int lock;} vc; bool quiesce_failed, initialized, has_trig, has_wrap, mem_active;
    struct { dma_addr_t addr; } mem[2]; size_t mem_size; unsigned req_line, tsz; int status; unsigned *base; struct dma_slave_config slave_cfg; };
#define to_d350_chan(chan) ((struct d350_chan *)(chan))
#define device_iommu_mapped(dev) ((dev) != NULL)
#define get_dma_ops(dev) 0
#define to_d350(dev) (dev)
static int *lock(int *value) { assert(!*value); *value = 1; return value; }
static void unlock(int **value) { assert(**value); **value = 0; }
#define guard(type) int *held __attribute__((cleanup(unlock))) = lock
static unsigned writes, allocations;
static void writel_relaxed(unsigned cmd, unsigned *reg) { writes++; *reg=cmd; }
static int d350_translate_reg_range(struct d350 *d, phys_addr_t addr, size_t bytes, dma_addr_t *result) { *result = addr; return 0; }
static int d350_validate_dma_range(struct d350 *d, dma_addr_t addr, size_t bytes) { return addr+bytes < addr; }
struct dma_async_tx_descriptor { int unused; }; static struct dma_async_tx_descriptor sentinel;
struct device; struct d350_desc; struct scatterlist { int unused; };
'''.replace('struct d350 { unsigned nreq;', 'struct d350 { struct device *dev; unsigned nreq;')

if finite:
    preamble += '#define MANAGED_FINITE 1\n'

main = r'''
static void attempts(struct dma_chan *chan, bool admitted)
{
    struct scatterlist sg = {};
    struct dma_async_tx_descriptor *result = admitted ? &sentinel : NULL;
    unsigned before = allocations;
    assert(d350_prep_memcpy(chan,0x4000,0x8000,256,0) == result);
    assert(d350_prep_memset(chan,0x4000,0x55,256,0) == result);
    for (int dir=DMA_MEM_TO_DEV; dir<=DMA_DEV_TO_MEM; dir++) {
        assert(d350_prep_slave_sg(chan,&sg,1,dir,0,NULL) == result);
        assert(d350_prep_dma_cyclic(chan,0x4000,1024,256,dir,0) == result);
    }
    assert(allocations == before + (admitted ? 6 : 0));
}
int main(void)
{
    struct d350 controller = {.nreq=2, .dma={BIT(WIDTH),BIT(WIDTH)}};
    unsigned reg = 0;
    struct dma_slave_config config = {0x100,0x200,WIDTH,WIDTH};
    struct d350_chan active = {.vc.chan.device=&controller,.initialized=true,.has_trig=true,.tsz=2,.base=&reg};
    struct d350_chan peer = active;
    assert(!d350_device_config(&active.vc.chan,&config));
    assert(!d350_device_config(&peer.vc.chan,&config));
    attempts(&active.vc.chan,true);
    assert(!d350_pause(&active.vc.chan) && active.status==DMA_PAUSED && reg==CH_CMD_PAUSE);
    assert(!d350_resume(&active.vc.chan) && active.status==DMA_IN_PROGRESS && reg==CH_CMD_RESUME);
    active.quiesce_failed=true; active.status=DMA_ERROR;
    for (unsigned i=0;i<32;i++) attempts(&active.vc.chan,false);
    config.dst_addr=0x300;
    assert(d350_device_config(&active.vc.chan,&config)==-EIO && active.slave_cfg.dst_addr==0x200);
    assert(d350_pause(&active.vc.chan)==-EIO && d350_resume(&active.vc.chan)==-EIO && writes==2);
    attempts(&peer.vc.chan,true);
    assert(!active.vc.lock && !peer.vc.lock);
    active.quiesce_failed=false;
    assert(!d350_device_config(&active.vc.chan,&config) && active.slave_cfg.dst_addr==0x300);
    attempts(&active.vc.chan,true);
    controller.managed_stop_required = controller.dma.managed_stop_required = true;
    assert(d350_device_config(&active.vc.chan,&config)==-EOPNOTSUPP);
    assert(!d350_prep_dma_cyclic(&active.vc.chan,0x4000,1024,256,DMA_MEM_TO_DEV,0));
    config.client_managed_stop = true;
    controller.reserved_mem = true;
    assert(d350_device_config(&active.vc.chan,&config)==-EOPNOTSUPP);
    controller.reserved_mem = false;
    assert(!d350_device_config(&active.vc.chan,&config));
    assert(d350_prep_dma_cyclic(&active.vc.chan,0x4000,1024,256,DMA_MEM_TO_DEV,0));
#ifdef MANAGED_FINITE
    struct dma_chan *c = &peer.vc.chan;
    peer.req_line = U32_MAX;
    peer.mem[0].addr = 0x30000000;
    peer.mem[1].addr = 0x30008000;
    peer.mem_size = 4096;
    assert(d350_device_config(c, &config) == -EOPNOTSUPP);
    assert(!d350_prep_memcpy(c,0x30008000,0x30000000,4096,0));
    peer.mem_active = true;
    assert(d350_prep_memcpy(c,0x30008010,0x30000010,4080,0));
    assert(!d350_prep_memcpy(c,0x30008010,0x30000010,4081,0));
    assert(!d350_prep_memcpy(c,0x30008000,0x30008000,1,0));
    assert(!d350_prep_memcpy(c,0x30000000,0x30008000,1,0));
    assert(!d350_prep_memset(c,0x30008000,0xa5,4096,0));
    peer.has_wrap = true;
    assert(d350_prep_memset(c,0x30008000,0xa5,4096,0));
    assert(!d350_prep_memset(c,0x30008000,0xa5,4097,0));
    assert(!d350_prep_memset(c,0x30007fff,0xa5,1,0));
    peer.quiesce_failed = true;
    assert(!d350_prep_memcpy(c,0x30008000,0x30000000,1,0));
    assert(!d350_prep_memset(c,0x30008000,0xa5,1,0));
#endif
    active.has_trig=false;
    assert(!d350_prep_dma_cyclic(&active.vc.chan,0x4000,1024,256,DMA_MEM_TO_DEV,0));
    assert(!active.vc.lock);
    puts("DMA350 channel admission passed");
}
'''
with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp, 'test.c')
    exe = Path(tmp, 'test')
    src.write_text('\n'.join([preamble, *functions, main]))
    subprocess.run(['cc', '-std=gnu11', '-Werror=implicit-function-declaration', '-O1',
                    '-fsanitize=address,undefined', str(src), '-o', str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
