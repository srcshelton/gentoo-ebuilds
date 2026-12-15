#!/usr/bin/env python3
"""Exercise the prepared dmatest managed-memory path with a fault-injectable DMA provider."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile


PRE = r"""
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>

typedef uint8_t u8;
typedef unsigned long dma_addr_t;
typedef int dma_cookie_t;
typedef unsigned int dma_cap_mask_t;
enum dma_transaction_type { DMA_MEMCPY, DMA_MEMSET, DMA_XOR };
enum { DMA_IN_PROGRESS, DMA_COMPLETE };
enum { DMA_CTRL_ACK = 1, DMA_PREP_INTERRUPT = 2 };
enum fault {
    OK, BEGIN_FAIL, PREP_FAIL, SUBMIT_FAIL, TIMEOUT, CANCEL, STATUS_FAIL,
    STOP_FAIL, DATA_FAIL, FREEZE,
};
enum { BUF_SIZE = 32, LEN = 8, SRC_OFF = 4, DST_OFF = 9,
       SRC_ADDR = 0x100, DST_ADDR = 0x200 };

struct dma_device { const char *dev; bool managed_stop_required; };
struct dma_chan { const char *name; struct dma_device *device; };
struct dmaengine_mem_buf { u8 *cpu; dma_addr_t addr; };
struct dma_async_tx_descriptor { void (*callback)(void *); void *callback_param; };
struct dmatest_params {
    char channel[32], device[32];
    unsigned int threads_per_chan, transfer_size, buf_size, max_channels, iterations;
    int timeout, alignment;
    bool polled, noverify, norandom;
};
struct dmatest_info { struct dmatest_params params; unsigned int nr_channels;
    struct dmatest_chan *channels;
    bool did_init;
};
struct dmatest_done { bool done; int *wait; };
struct dmatest_data { u8 **aligned; unsigned int off; };
struct dmatest_thread {
    struct dma_chan *chan;
    struct dmatest_params managed_params;
    struct dmatest_done test_done;
    struct dmatest_data src, dst;
    enum dma_transaction_type type;
    bool done;
    int done_wait;
};
struct dmatest_chan { struct dma_chan *chan; struct dmatest_thread *threads; };
#define list_for_each_entry(item, head, field) for (item = *(head); item; item = NULL)
static struct dmatest_info test_info;
static int locked;
#define mutex_lock(m) assert(!locked++)
#define mutex_unlock(m) assert(!--locked)
static void stop_threaded_test(struct dmatest_info *info)
{
    assert(locked);
    info->nr_channels = 0;
}

static struct dma_device provider = { .dev = "dma350" };
static struct dma_chan channel = { "dma0chan1", &provider };
static struct dma_chan peer = { "dma0chan10", &provider };
static u8 src_buf[BUF_SIZE], dst_buf[BUF_SIZE];
static struct dmaengine_mem_buf buffers[] = { { src_buf, SRC_ADDR }, { dst_buf, DST_ADDR } };
static struct dma_async_tx_descriptor desc;
static struct { const char *comm; } task = { "managed dmatest" }, *current = &task;
static unsigned int dmatest;

static struct {
    enum fault fault;
    bool held, active, callback_inflight, issued, write_barrier, read_barrier;
    unsigned int begins, ends, initializes, stops, drains, verifies, wakes, random_calls;
    int error;
} state;

static void check_owner(struct dma_chan *chan)
{
    assert(chan == &channel && state.held);
}

static int dmaengine_mem_begin(struct dma_chan *chan, unsigned int size,
                               struct dmaengine_mem_buf **pair)
{
    assert(chan == &channel && size == BUF_SIZE && !state.held && !state.active);
    if (state.fault == BEGIN_FAIL)
        return -EBUSY;
    state.held = true;
    state.begins++;
    *pair = buffers;
    return 0;
}

static void dmaengine_mem_end(struct dma_chan *chan)
{
    check_owner(chan);
    assert(!state.callback_inflight);
    assert(!state.active || state.fault == STOP_FAIL);
    state.held = false;
    state.ends++;
}

static struct dma_async_tx_descriptor *prepare(struct dma_chan *chan, dma_addr_t dst,
                                               unsigned int len, unsigned long flags)
{
    check_owner(chan);
    assert(dst == DST_ADDR + DST_OFF && len == LEN);
    assert(flags == (DMA_CTRL_ACK | DMA_PREP_INTERRUPT));
    return state.fault == PREP_FAIL ? NULL : &desc;
}

static struct dma_async_tx_descriptor *dmaengine_prep_dma_memcpy(
    struct dma_chan *chan, dma_addr_t dst, dma_addr_t src, unsigned int len, unsigned long flags)
{
    assert(dmatest == 0 && src == SRC_ADDR + SRC_OFF);
    struct dma_async_tx_descriptor *tx = prepare(chan, dst, len, flags);

    if (tx)
        memcpy(dst_buf + DST_OFF, src_buf + SRC_OFF, len);
    return tx;
}

static struct dma_async_tx_descriptor *dmaengine_prep_dma_memset(
    struct dma_chan *chan, dma_addr_t dst, int value, unsigned int len, unsigned long flags)
{
    assert(dmatest == 1 && value == src_buf[SRC_OFF]);
    struct dma_async_tx_descriptor *tx = prepare(chan, dst, len, flags);

    if (tx)
        memset(dst_buf + DST_OFF, value, len);
    return tx;
}

static dma_cookie_t dmaengine_submit(struct dma_async_tx_descriptor *tx)
{
    assert(state.held && tx == &desc && tx->callback && tx->callback_param);
    state.callback_inflight = true;
    return state.fault == SUBMIT_FAIL ? -EINVAL : 42;
}

static int dma_submit_error(dma_cookie_t cookie) { return cookie < 0 ? cookie : 0; }
static bool kthread_should_stop(void) { return state.issued && state.fault == CANCEL; }
static bool kthread_freezable_should_stop(void *unused) { return state.fault == FREEZE; }
static unsigned long dmatest_random(void)
{
    return state.random_calls++ % 2 == 0 ? SRC_OFF : DST_OFF;
}

static void dma_async_issue_pending(struct dma_chan *chan)
{
    check_owner(chan);
    assert(state.initializes == 2 && state.write_barrier);
    state.issued = state.active = true;
    if (state.fault == TIMEOUT || state.fault == STOP_FAIL || state.fault == CANCEL)
        return;
    state.active = false;
    if (state.fault == DATA_FAIL)
        dst_buf[DST_OFF] ^= 1;
    desc.callback(desc.callback_param);
    /* The callback has signalled completion but may still be returning. */
}

static int dma_async_is_tx_complete(struct dma_chan *chan, dma_cookie_t cookie,
                                    void *last, void *used)
{
    check_owner(chan);
    assert(cookie == 42 && state.callback_inflight && state.wakes);
    return state.fault == STATUS_FAIL ? DMA_IN_PROGRESS : DMA_COMPLETE;
}

static void dmaengine_synchronize(struct dma_chan *chan)
{
    check_owner(chan);
    assert(state.callback_inflight);
    if (state.fault == STOP_FAIL)
        desc.callback(desc.callback_param);
    state.callback_inflight = false;
    state.drains++;
}

static int dmaengine_terminate_sync(struct dma_chan *chan)
{
    check_owner(chan);
    state.stops++;
    if (state.fault == STOP_FAIL)
        return -EIO;
    state.active = false;
    dmaengine_synchronize(chan);
    return 0;
}

#define container_of(p, type, member) ((type *)((char *)(p) - offsetof(type, member)))
#define WRITE_ONCE(x, value) ((x) = (value))
#define READ_ONCE(x) (x)
#define wake_up_all(wait) (assert(state.held && (wait)), state.wakes++)
#define WARN(condition, ...) assert(!(condition))
#define msecs_to_jiffies(ms) (ms)
#define wait_event_timeout(wait, condition, timeout) \
    (assert(state.held && (timeout) == 17), (condition) ? 1 : 0)
#define dma_wmb() (assert(state.held && !state.issued), state.write_barrier = true)
#define dma_rmb() (assert(state.held && !state.callback_inflight), state.read_barrier = true)
#define pr_err(...) ((void)current)
#define pr_warn(...) do { if (0) printf(__VA_ARGS__); } while (0)
#define pr_debug(...) ((void)current)
#define ktime_get() 0
#define ktime_add(a, b) ((a) + (b))
#define ktime_sub(a, b) ((a) - (b))
#define result(message, n, src, dst, len, code) (state.error = (code))
#define verbose_result(...) ((void)0)

#define dma_chan_name(chan) ((chan)->name)
#define dev_name(dev) (dev)
#define dma_cap_zero(mask) ((mask) = 0)
#define dma_cap_set(type, mask) ((mask) |= (1U << (type)))

static bool public_available, reject_add;
static unsigned int managed_requests, releases;
typedef bool (*channel_filter)(struct dma_chan *, void *);

static struct dma_chan *dma_request_channel(dma_cap_mask_t mask, channel_filter filter,
                                            void *params)
{
    assert(mask);
    return public_available && filter(&channel, params) ? &channel : NULL;
}

static struct dma_chan *dma_request_managed_mem_channel(enum dma_transaction_type type,
                                                         channel_filter filter, void *params)
{
    assert(type == DMA_MEMCPY || type == DMA_MEMSET);
    managed_requests++;
    if (filter(&peer, params))
        return &peer;
    return filter(&channel, params) ? &channel : NULL;
}

static int dmatest_add_channel(struct dmatest_info *info, struct dma_chan *chan,
                               enum dma_transaction_type type)
{
    assert(chan == &channel && type == (dmatest ? DMA_MEMSET : DMA_MEMCPY));
    if (reject_add)
        return -ENOMEM;
    info->nr_channels++;
    return 0;
}

static void dma_release_channel(struct dma_chan *chan)
{
    assert(chan == &channel);
    releases++;
}
"""

LOOP_PRE = r"""
/* Observe CPU buffer use around the actual initialization and verification code. */
#define dmatest_init_srcs(...) (assert(state.held), state.initializes++, dmatest_init_srcs(__VA_ARGS__))
#define dmatest_init_dsts(...) (assert(state.held), state.initializes++, dmatest_init_dsts(__VA_ARGS__))
#define dmatest_verify(...) \
    (assert(state.held && !state.active && !state.callback_inflight && state.drains), \
     assert(state.read_barrier), state.verifies++, dmatest_verify(__VA_ARGS__))

static unsigned int run_managed(struct dmatest_thread *thread)
{
    const bool managed = true;
    bool is_memset = thread->type == DMA_MEMSET;
    struct dmatest_params *params = &thread->managed_params;
    struct dma_chan *chan = thread->chan;
    struct dmatest_data *src = &thread->src, *dst = &thread->dst;
    u8 *managed_src[2] = {0}, *managed_dst[2] = {0};
    unsigned int buf_size = params->buf_size, align = 0, total_tests = 0;
    unsigned int failed_tests = 0, error_count, total_len = 0;
    unsigned int start, diff, filltime = 0, comparetime = 0;
    int ret;

    src->aligned = managed_src;
    dst->aligned = managed_dst;
"""
LOOP_POST = r"""
    assert(!state.held && state.begins == state.ends);
    if (total_tests && state.fault != BEGIN_FAIL)
        assert(total_len == LEN);
    return failed_tests;
}
"""

TEST = r"""
static void run_case(enum fault fault, bool noverify, unsigned int failures, int error,
                     unsigned int stops, unsigned int drains, unsigned int verifies)
{
    struct dmatest_thread thread = {
        .chan = &channel, .type = dmatest ? DMA_MEMSET : DMA_MEMCPY,
        .managed_params = {
            .buf_size = BUF_SIZE, .transfer_size = LEN, .iterations = 2,
            .timeout = 17, .noverify = noverify,
        },
    };

    thread.test_done.wait = &thread.done_wait;
    /* Successful and data-mismatch cases each finish their sole iteration. */
    if (fault == OK || fault == DATA_FAIL)
        thread.managed_params.iterations = 1;
    memset(&state, 0, sizeof(state));
    state.fault = fault;
    assert(run_managed(&thread) == failures);
    assert(state.error == error);
    assert(state.begins == (fault != FREEZE && fault != BEGIN_FAIL));
    assert(state.stops == stops && state.drains == drains && state.verifies == verifies);
    assert(state.active == (fault == STOP_FAIL));
    assert(state.initializes == state.begins * 2);
    assert(state.read_barrier == (fault == OK || fault == DATA_FAIL));
    assert(state.wakes == (fault == OK || fault == STATUS_FAIL || fault == STOP_FAIL ||
                           fault == DATA_FAIL));
}

static void test_requests(void)
{
    struct dmatest_info info = { .params = {
        .buf_size = BUF_SIZE, .transfer_size = LEN, .max_channels = 1,
        .threads_per_chan = 1, .timeout = 17,
    } };
    struct dmatest_params *params = &info.params;
    enum dma_transaction_type type = dmatest ? DMA_MEMSET : DMA_MEMCPY;

    request_channels(&info, type);
    assert(!managed_requests && !info.nr_channels); /* No wildcard private request. */
    strcpy(params->channel, "dma0chan");
    request_channels(&info, type);
    assert(managed_requests == 1 && !info.nr_channels); /* Exact name required. */
    strcpy(params->channel, channel.name);
    strcpy(params->device, "other");
    request_channels(&info, type);
    assert(managed_requests == 2 && !info.nr_channels);
    strcpy(params->device, provider.dev);
    params->polled = true;
    request_channels(&info, type);
    params->polled = false;
    params->threads_per_chan = 2;
    request_channels(&info, type);
    params->threads_per_chan = 1;
    params->timeout = 0;
    request_channels(&info, type);
    params->timeout = 10001;
    request_channels(&info, type);
    params->timeout = 17;
    request_channels(&info, DMA_XOR);
    request_channels(&info, dmatest ? DMA_MEMCPY : DMA_MEMSET);
    assert(managed_requests == 2 && !info.nr_channels);
    public_available = true;
    request_channels(&info, type);
    assert(managed_requests == 2 && info.nr_channels == 1);
    public_available = false;
    info.nr_channels = 0;
    reject_add = true;
    request_channels(&info, type);
    assert(managed_requests == 3 && releases == 1 && !info.nr_channels);
    reject_add = false;
    request_channels(&info, type);
    assert(managed_requests == 4 && info.nr_channels == 1);
    managed_requests = releases = 0;
}

int main(void)
{
    struct dmatest_thread worker = {};
    struct dmatest_chan dtc = { &channel, &worker };
    test_info.channels = &dtc;
    provider.managed_stop_required = true;
    test_info.params.iterations = 5;
    assert(!dmatest_can_wait(&test_info)); /* prior continuous test */
    worker.managed_params.iterations = 1;
    assert(dmatest_can_wait(&test_info));
    test_info.nr_channels = 1;
    dmatest_chan_free(NULL); /* module parameters failed after channel= */
    assert(!test_info.nr_channels && !locked);
    for (dmatest = 0; dmatest < 2; dmatest++) {
        test_requests();
        run_case(OK, false, 0, 0, 0, 1, 6);
        run_case(OK, true, 0, 0, 0, 1, 0);
        run_case(DATA_FAIL, false, 1, 1, 0, 1, 6);
        run_case(FREEZE, false, 0, 0, 0, 0, 0);
        run_case(BEGIN_FAIL, false, 1, -EBUSY, 0, 0, 0);
        run_case(PREP_FAIL, false, 1, -EIO, 0, 0, 0);
        run_case(SUBMIT_FAIL, false, 1, -EINVAL, 1, 1, 0);
        run_case(TIMEOUT, false, 1, -ETIMEDOUT, 1, 1, 0);
        run_case(CANCEL, false, 1, -ECANCELED, 1, 1, 0);
        run_case(STATUS_FAIL, false, 1, -EIO, 1, 1, 0);
        run_case(STOP_FAIL, false, 1, -EIO, 1, 1, 0);
    }
    puts("PASS managed dmatest copy/fill, targeted request, buffer ownership and fault drainage");
}
"""


def between(src, start, end):
    begin = src.index(start)
    return src[begin:src.index(end, begin)]


def check(path):
    src = (path / "drivers/dma/dmatest.c").read_text()
    loop = between(src, "\twhile (!(kthread_should_stop()", "\n\tktime = ktime_sub(")
    for declaration in (
        "\t\tstruct dma_async_tx_descriptor *tx = NULL;\n",
        "\t\tstruct dmaengine_unmap_data *um;\n",
        "\t\tdma_addr_t *dsts;\n",
    ):
        assert declaration in loop
        loop = loop.replace(declaration, "", 1)
    # The ordinary mapped DMA path has separate ownership rules and is outside this test.
    loop = loop.replace(between(loop, "\t\tum = dmaengine_get_unmap_data(", "verify:\n"),
                        "\t\tassert(!managed);\n")
    loop = loop.replace(between(loop, "error_unmap_continue:\n", "\n\t}"), "")
    assert ".free = dmatest_chan_free," in src
    fragment = (
        between(src, "static bool dmatest_can_wait(", "static int dmatest_wait_get(")
        + between(src, "static void dmatest_chan_free(void *arg)\n{", "static void start_threaded_tests(")
        + between(src, "#define MAX_ERROR_COUNT", "\nstruct dmatest_done")
        + between(src, "static bool dmatest_match_channel(", "static unsigned long dmatest_random(")
        + between(src, "static inline u8 gen_inv_idx(", "static unsigned int min_odd(")
        + between(src, "static bool filter(", "static void add_threaded_test(")
        + LOOP_PRE + loop + LOOP_POST
    )
    with tempfile.TemporaryDirectory() as tmp:
        binary = Path(tmp) / "dmatest-managed"
        subprocess.run(
            [os.environ.get("HOSTCC", "gcc"), "-std=gnu11", "-O2", "-Wall", "-Werror",
             "-fsanitize=undefined", "-fno-sanitize-recover=all", "-x", "c", "-o", binary, "-"],
            input=PRE + fragment + TEST, text=True, check=True,
        )
        subprocess.run([binary], check=True)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("expected prepared kernel source path")
    check(Path(sys.argv[1]))
