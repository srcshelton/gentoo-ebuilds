#!/usr/bin/env python3
"""Exercise actual prepared DPU functions with fake MMIO/clocks and faults.

This is a sequencing check, not a substitute for board testing. Generated C
and executables go in the caller's explicitly selected, durable work directory.
"""

import argparse
import re
import subprocess
from pathlib import Path


def function(source, name):
    match = re.search(r"^(?:static )?(?:int|void|bool|u32|unsigned long) " + name + r"\(", source, re.M)
    if not match:
        raise ValueError(f"Function not found: {name}")
    start = source.index("{", match.start())
    depth = 1
    end = start + 1
    while depth:
        depth += (source[end] == "{") - (source[end] == "}")
        end += 1
    return source[match.start():end] + "\n"


STUBS = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <errno.h>
#include <string.h>
typedef uint32_t u32;
typedef uint64_t u64;
#define __iomem
#define BIT(x) (1U << (x))
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x, v) ((x) = (v))
#define WARN_ON(x) (x)
#define WARN_ON_ONCE(x) (x)
#define WARN(...) ((void)0)
#define IS_ENABLED(x) (x)
#define max(a, b) ((a) > (b) ? (a) : (b))
#define BLK_CONTROL 0xd0
#define BLK_STATUS 0xb0
#define GCU_STATUS_MODE(x) ((x) & 7)
#define GCU_STATUS_ACTIVE BIT(31)
#define GCU_CONTROL_SRST BIT(16)
#define INACTIVE_MODE 0
#define DO0_ACTIVE_MODE 3
#define DO1_ACTIVE_MODE 4
#define DO01_ACTIVE_MODE 5
#define LINLONDP_MODE_INACTIVE 0
#define LINLONDP_MODE_DISP0 1
#define LINLONDP_MODE_DISP1 2
#define LINLONDP_MODE_DUAL_DISP 3
#define dev_err(...) ((void)0)
#define mutex_lock(...) ((void)0)
#define mutex_unlock(...) ((void)0)
#define dp_wait_cond(cond, a, b, c) ({ int result = -ETIMEDOUT; \
    for (int count = 0; count < 10; count++) if (cond) { result = 0; break; } \
    result; })
struct clk { unsigned long rate; int refs, id; };
struct linlondp_dev;
struct linlondp_pipeline { struct linlondp_dev *mdev; struct clk *pxlclk; int id; bool dual_link; };
struct mode { unsigned long crtc_clock; };
struct linlondp_crtc_state { struct { struct mode adjusted_mode; } base; unsigned long aclk_rate; };
struct linlondp_crtc { struct { struct linlondp_crtc_state *state; } base;
    struct linlondp_pipeline *master; bool prepared, side_by_side; };
#define to_kcrtc_st(x) (x)
struct funcs { int (*change_opmode)(struct linlondp_dev *, int);
    int (*wait_for_idle)(struct linlondp_dev *);
    int (*disable_irq)(struct linlondp_dev *);
    int (*dpu_reset)(struct linlondp_dev *);
    int (*init_hw)(struct linlondp_dev *);
    int (*connect_iommu)(struct linlondp_dev *); };
struct linlondp_dev { void *chip_data, *dev, *iommu; int lock, irq, n_pipelines;
    u32 dpmode, reset_clocks; bool reset_pending;
    struct clk *aclk; unsigned long aclk_freq, aclk_freq_fixed;
    bool smart_aclk_freq; struct funcs *funcs;
    struct linlondp_pipeline *pipelines[2]; };
static void linlondp_pipeline_prepare_luts(struct linlondp_pipeline *pipe)
{
    assert(pipe->mdev->dpmode == LINLONDP_MODE_INACTIVE);
}
struct drm_display_mode { int hdisplay, htotal, crtc_clock; };
struct linlondp_data_flow_cfg { u32 in_w, in_h, out_h; };
struct dp_dev { u32 *gcu_addr, *adu_addr; };
static u32 gcu[256], adu[256];
static int pending, reads, ack_after, rate_fail, enable_fail, irq_depth, rate_calls;
static bool stuck_mode, stuck_reset;
static struct clk clocks[3];
static unsigned long linlondp_crtc_get_aclk(struct linlondp_crtc_state *st)
{ return st->aclk_rate; }
static u32 linlondp_read32(u32 *base, unsigned int offset)
{
    if (base == gcu && offset == BLK_STATUS) {
        if (pending >= 0 && !stuck_mode && ++reads >= ack_after) {
            gcu[BLK_STATUS / 4] = pending;
            pending = -1;
        }
    }
    if (base == gcu && offset == BLK_CONTROL &&
        (gcu[BLK_CONTROL / 4] & GCU_CONTROL_SRST)) {
#if !CONFIG_DRM_LINLONDP_CLOCK_FIXED
        assert(clocks[0].refs && clocks[1].refs && clocks[2].refs);
#endif
        if (!stuck_reset && ++reads >= ack_after) {
            gcu[BLK_CONTROL / 4] = 0;
            gcu[BLK_STATUS / 4] = 0;
            pending = -1;
        }
    }
    return base[offset / 4];
}
static void linlondp_write32(u32 *base, unsigned int offset, u32 value)
{ assert(base == gcu); base[offset / 4] = value; reads = 0; }
static void linlondp_write32_mask(u32 *base, unsigned int offset, u32 mask, u32 value)
{ base[offset / 4] = (base[offset / 4] & ~mask) | value; pending = value; reads = 0; }
static unsigned long clk_get_rate(struct clk *clk) { return clk->rate; }
static int clk_set_rate(struct clk *clk, unsigned long rate)
{
    int mode = gcu[BLK_STATUS / 4] & 7;
    assert(irq_depth == 1);
    if (clk->id == 0) assert(mode == 0 && !(adu[BLK_STATUS / 4] & BIT(31)));
    if (clk->id == 1) assert(mode != 3 && mode != 5);
    if (clk->id == 2) assert(mode != 4 && mode != 5);
    rate_calls++;
    if (rate_fail == clk->id) return -EIO;
    clk->rate = rate; return 0;
}
static int clk_prepare_enable(struct clk *clk)
{ if (enable_fail == clk->id) return -EIO; clk->refs++; return 0; }
static void clk_disable_unprepare(struct clk *clk) { assert(clk->refs > 0); clk->refs--; }
static void disable_irq(int irq) { (void)irq; assert(irq_depth++ == 0); }
static void enable_irq(int irq) { (void)irq; assert(--irq_depth == 0); }
static int hw_ok(struct linlondp_dev *dev) { (void)dev; return 0; }
#define DPTX_STATE_ENABLED BIT(0)
#define DPTX_STATE_INITIALIZED BIT(1)
struct trilin_dp { int session_lock, active_stream_cnt; u32 state;
    bool enabled_by_gop, hpd_paused; u64 dpu_reset_seq; };
static int tx_resets, tx_fail;
static int reset_dp_and_reinit(struct trilin_dp *dp)
{ (void)dp; tx_resets++; return tx_fail; }
static int trilin_dp_host_init(struct trilin_dp *dp)
{ dp->state |= DPTX_STATE_INITIALIZED; return reset_dp_and_reinit(dp); }
static int trilin_dp_prepare(struct trilin_dp *dp) { (void)dp; return 0; }
"""

TESTS = r"""
int main(void)
{
    struct dp_dev hw = { gcu, adu };
    struct funcs funcs = { dp_change_opmode, dp_wait_for_idle, hw_ok,
        dpu_sw_reset, hw_ok, hw_ok };
    struct linlondp_dev dev = { .chip_data = &hw, .dev = &hw, .funcs = &funcs,
        .aclk = &clocks[0], .n_pipelines = 2 };
    struct linlondp_pipeline pipe[2] = {
        { &dev, &clocks[1], 0, false }, { &dev, &clocks[2], 1, false } };
    struct linlondp_crtc_state state = { .base.adjusted_mode.crtc_clock = 100000,
        .aclk_rate = 200000000 };
    struct linlondp_crtc crtc = { .base.state = &state, .master = &pipe[0] };
    dev.pipelines[0] = &pipe[0]; dev.pipelines[1] = &pipe[1];
    dev.smart_aclk_freq = true; pipe[0].dual_link = true;
    assert(linlondp_calc_min_aclk_rate(&crtc, 445500000) == 891000000);
    dev.aclk_freq_fixed = 200000000;
    assert(linlondp_calc_min_aclk_rate(&crtc, 445500000) == 891000000);
    dev.aclk_freq_fixed = 1000000000;
    assert(linlondp_calc_min_aclk_rate(&crtc, 445500000) == 1000000000);
    dev.smart_aclk_freq = false; dev.aclk_freq_fixed = 0; pipe[0].dual_link = false;
    clocks[0] = (struct clk){ 200000000, 1, 0 };
    clocks[1].id = 1; clocks[2].id = 2;
    pending = -1; ack_after = 3; rate_fail = enable_fail = -1;
    assert(dp_change_opmode(&dev, 1) == 0);
    assert(reads == 3 && gcu[BLK_STATUS / 4] == 3);
    stuck_mode = true;
    assert(dp_change_opmode(&dev, 2) == -ETIMEDOUT);
    assert(gcu[BLK_STATUS / 4] == 3);
    stuck_mode = false;
    assert(dp_change_opmode(&dev, 0) == 0);
    adu[BLK_STATUS / 4] = BIT(31);
    assert(dp_wait_for_idle(&dev) == -ETIMEDOUT);
    adu[BLK_STATUS / 4] = 0;
    gcu[BLK_STATUS / 4] = BIT(31);
    assert(dp_wait_for_idle(&dev) == -ETIMEDOUT);
    gcu[BLK_STATUS / 4] = 0;
#if !CONFIG_DRM_LINLONDP_CLOCK_FIXED
    rate_fail = 0;
    assert(linlondp_crtc_prepare(&crtc) == -EIO);
    assert(!crtc.prepared && !dev.dpmode && !clocks[1].refs && !irq_depth);
    rate_fail = 1;
    assert(linlondp_crtc_prepare(&crtc) == -EIO);
    assert(!crtc.prepared && !dev.dpmode && !clocks[1].refs && !irq_depth);
    rate_fail = -1; enable_fail = 1;
    assert(linlondp_crtc_prepare(&crtc) == -EIO);
    assert(!crtc.prepared && !dev.dpmode && !clocks[1].refs && !irq_depth);
    enable_fail = -1;
#endif
    assert(linlondp_crtc_prepare(&crtc) == 0);
    assert(crtc.prepared && dev.dpmode == 1 && gcu[BLK_STATUS / 4] == 3);
    crtc.master = &pipe[1]; crtc.prepared = false;
#if !CONFIG_DRM_LINLONDP_CLOCK_FIXED
    state.aclk_rate = 400000000;
    int calls = rate_calls;
    assert(linlondp_crtc_prepare(&crtc) == -ERANGE);
    assert(rate_calls == calls && !clocks[2].refs && dev.dpmode == 1);
    state.aclk_rate = 200000000;
#endif
    assert(linlondp_crtc_prepare(&crtc) == 0);
    assert(dev.dpmode == 3 && gcu[BLK_STATUS / 4] == 5);
    stuck_mode = true;
    assert(linlondp_crtc_unprepare(&crtc) == -ETIMEDOUT);
    assert(crtc.prepared && dev.dpmode == 3 && dev.reset_pending);
    /* A retained pixel clock cannot authorize a restart after failed disable. */
    int previous_rate_calls = rate_calls;
    assert(linlondp_crtc_prepare(&crtc) == -EIO);
    assert(rate_calls == previous_rate_calls && dev.dpmode == 3);
#if !CONFIG_DRM_LINLONDP_CLOCK_FIXED
    assert(clocks[2].refs == 1);
#endif
    stuck_mode = false; dev.reset_pending = false;
    assert(linlondp_crtc_unprepare(&crtc) == 0);
    assert(dev.dpmode == 1 && gcu[BLK_STATUS / 4] == 3);
    crtc.master = &pipe[0]; crtc.prepared = true;
    adu[BLK_STATUS / 4] = BIT(31);
    assert(linlondp_crtc_unprepare(&crtc) == -ETIMEDOUT);
    assert(crtc.prepared && dev.reset_pending);
    adu[BLK_STATUS / 4] = 0; dev.reset_pending = false;
    assert(linlondp_crtc_unprepare(&crtc) == 0);
    assert(!crtc.prepared && !dev.dpmode);
    stuck_reset = true;
    assert(linlondp_dev_reset(&dev) == -ETIMEDOUT);
    assert(dev.reset_pending);
#if !CONFIG_DRM_LINLONDP_CLOCK_FIXED
    assert(clocks[1].refs == 1 && clocks[2].refs == 1 && dev.reset_clocks == 3);
#endif
    stuck_reset = false;
    adu[BLK_STATUS / 4] = BIT(31);
    assert(linlondp_dev_reset(&dev) == -ETIMEDOUT);
    assert(dev.reset_pending);
    adu[BLK_STATUS / 4] = 0;
    assert(linlondp_dev_reset(&dev) == 0);
    assert(!dev.reset_pending && !dev.reset_clocks && !dev.dpmode);
#if !CONFIG_DRM_LINLONDP_CLOCK_FIXED
    assert(clocks[0].refs == 1 && !clocks[1].refs && !clocks[2].refs);
#endif
    struct trilin_dp tx = { .state = DPTX_STATE_INITIALIZED };
#ifdef CHECK_HPD_PAUSE
    tx.hpd_paused = true;
    assert(trilin_dp_prepare_recovery(&tx, 1) == -EHOSTDOWN);
    assert(!tx_resets && !tx.dpu_reset_seq);
    tx.hpd_paused = false;
#endif
    assert(trilin_dp_prepare_recovery(&tx, 1) == 0);
    assert(tx_resets == 1 && tx.dpu_reset_seq == 1);
    tx.active_stream_cnt = 1;
    assert(trilin_dp_prepare_recovery(&tx, 1) == 0);
    assert(tx_resets == 1);
    assert(trilin_dp_prepare_recovery(&tx, 2) == -EBUSY);
    assert(tx_resets == 1 && tx.dpu_reset_seq == 1);
    tx.active_stream_cnt = 0; tx_fail = -EIO;
    assert(trilin_dp_prepare_recovery(&tx, 2) == -EIO);
    assert(tx.dpu_reset_seq == 1);
    tx_fail = 0;
    assert(trilin_dp_prepare_recovery(&tx, 2) == 0);
    assert(tx.dpu_reset_seq == 2 && tx_resets == 3);
    struct drm_display_mode mode = { .hdisplay = 1920, .htotal = 2200, .crtc_clock = 148500 };
    struct linlondp_data_flow_cfg flow = { .in_w = 3840, .in_h = 2160, .out_h = 1080 };
    assert(dp_downscaling_clk_check(&pipe[0], &mode, 800000000, &flow) == 0);
    assert(dp_downscaling_clk_check(&pipe[0], &mode, 100000000, &flow) == -EINVAL);
    mode.htotal = 1;
    assert(dp_downscaling_clk_check(&pipe[0], &mode, 800000000, &flow) == -EINVAL);
    mode.htotal = 2;
    assert(dp_downscaling_clk_check(&pipe[0], &mode, 800000000, &flow) == -EINVAL);
    mode.hdisplay = 3; flow.out_h = flow.in_h;
    assert(dp_downscaling_clk_check(&pipe[0], &mode, 800000000, &flow) == -EINVAL);
    flow.out_h = 0;
    assert(dp_downscaling_clk_check(&pipe[0], &mode, 800000000, &flow) == -EINVAL);
    puts("PASS: mode acknowledgement, quiescent clocks, fault retention, ADU and SST/MST recovery");
    return 0;
}
"""

ATOMIC_STUBS = r"""
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#define drm_atomic_state drm_atomic_commit
#define BIT(i) (1UL << (i))
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x, v) ((x) = (v))
#define IS_ENABLED(x) (x)
#define dev_err_ratelimited(...) ((void)0)
struct completion { bool done; };
struct drm_crtc_commit { struct completion flip_done; };
struct drm_crtc_state { bool active, self_refresh_active, modeset; };
/* No live state or event in these stubs: only the transaction owns snapshots. */
struct drm_crtc { int index; };
struct linlondp_dev;
struct funcs { int (*close_gop)(struct linlondp_dev *); };
typedef uint32_t u32;
#define __iomem
struct dp_dev { u32 *gcu_addr; };
struct linlondp_dev { struct dp_dev *chip_data; u32 *reg_base; int irq, *dev; bool reset_pending, enabled_by_gop; struct funcs *funcs; };
struct pipe { struct linlondp_dev *mdev; int *pxlclk; };
struct linlondp_crtc { struct drm_crtc base; struct pipe *master; bool prepared, pm_ref; };
struct linlondp_kms_dev {
    struct linlondp_crtc crtcs[2]; struct linlondp_dev *hw_mdevs[2];
    int n_crtcs, n_hw_mdevs, reset_seq; bool recovery_failed;
};
struct drm_atomic_commit {
    struct linlondp_kms_dev *dev;
    struct entry {
        struct drm_crtc *crtc; struct drm_crtc_state *old, *new;
        struct drm_crtc_commit *commit;
    } crtcs[2];
};
#define to_kdev(dev) (dev)
#define to_kcrtc(crtc) ((struct linlondp_crtc *)(crtc))
#define drm_atomic_get_old_crtc_state(s,c) ((s)->crtcs[(c)->index].old)
#define drm_atomic_get_new_crtc_state(s,c) ((s)->crtcs[(c)->index].new)
#define drm_atomic_crtc_needs_modeset(s) ((s)->modeset)
#define for_each_new_crtc_in_state(s,c,n,i) \
    for ((i) = 0; (i) < 2; (i)++) \
        if (((c) = (s)->crtcs[i].crtc) && ((n) = (s)->crtcs[i].new))

/* Distinct mock offsets expose writes made after an unacknowledged update. */
enum { GCU_CONFIG_VALID0 = 1, LPU0_LAYER0 = 4, LPU0_LAYER2 = 8, CU0 = 12,
       CU0_SCALER0 = 16, CU0_SCALER1 = 20, CU0_MERGER = 24, DOU0_IPS = 28,
       DOU0_BS = 32, BLK_CONTROL = 1, CU_INPUT_ID0 = 2, CU_INPUT_ID1 = 3, IPS_INPUT_ID0 = 2 };
static int valid_writes, stuck_phase, writes, irq_depth;
#define dp_wait_cond(cond, a, b, c) ((cond) ? 0 : -ETIMEDOUT)
static u32 linlondp_read32(const u32 *base, unsigned int reg)
{
    assert(reg == GCU_CONFIG_VALID0);
    return valid_writes == stuck_phase;
}
static void linlondp_write32(u32 *base, unsigned int reg, u32 value)
{
    if (reg == GCU_CONFIG_VALID0) {
        assert(value == 1);
        valid_writes++;
    }
    writes++;
}
static int wait_mask, reset_count, hw_done;
static struct drm_crtc_commit commits[2];
static void linlondp_crtc_flush_and_wait_for_flip_done(struct linlondp_crtc *crtc,
                                                       struct completion *flip, bool disable)
{
    int i = crtc->base.index;
    assert(!disable && !hw_done && flip == &commits[i].flip_done);
    wait_mask |= BIT(i);
}
static void drm_atomic_helper_commit_hw_done(struct drm_atomic_commit *s) { hw_done++; }
static int pm_runtime_resume_and_get(int *refs) { ++*refs; return 0; }
static void pm_runtime_put(int *refs) { assert(*refs > 0); --*refs; }
static void disable_irq(int irq) { assert(irq_depth++ == 0); }
static void enable_irq(int irq) { assert(--irq_depth == 0); }
static void clk_disable_unprepare(int *refs) { assert(*refs > 0); --*refs; }
static int linlondp_dev_reset(struct linlondp_dev *m) { reset_count++; m->reset_pending = false; return 0; }
"""

ATOMIC_TESTS = r"""
int main(void)
{
    int pm_refs = 1, clock_refs = 1;
    struct linlondp_dev devices[2] = { { .dev = &pm_refs }, { 0 } };
    struct pipe pipes[2] = { { &devices[0], &clock_refs }, { &devices[1], NULL } };
    struct linlondp_kms_dev kms = {
        .n_crtcs = 2, .n_hw_mdevs = 2, .hw_mdevs = { &devices[0], &devices[1] },
        .crtcs = { { {0}, &pipes[0], true, true }, { {1}, &pipes[1], false, false } }
    };
    struct drm_crtc_state old[2] = { { .active = true }, { .active = true } };
    struct drm_crtc_state new[2] = { { .active = true, .modeset = true },
                                     { .active = true, .modeset = true } };
    struct entry entries[2] = { { &kms.crtcs[0].base, &old[0], &new[0], &commits[0] },
                                { &kms.crtcs[1].base, &old[1], &new[1], &commits[1] } };
    struct drm_atomic_commit state = { .dev = &kms };

    /* Two disjoint tails. A fault after check in either must survive both. */
    devices[0].reset_pending = true;
    for (int i = 0; i < 2; i++) {
        state.crtcs[i] = entries[i];
        assert(!linlondp_kms_recover(&state));
        assert(!reset_count && devices[0].reset_pending && pm_refs == 1);
        hw_done = wait_mask = 0;
        linlondp_kms_atomic_commit_hw_done(&state);
        assert(hw_done == 1 && wait_mask == BIT(i));
        state.crtcs[i] = (struct entry){0};
    }
    state.crtcs[0] = entries[0];
    state.crtcs[1] = entries[1];
    /* A helper commit can be absent (e.g. an unsynchronised cursor update). */
    state.crtcs[0].commit = NULL;
    new[1].active = false;
    wait_mask = hw_done = 0;
    linlondp_kms_atomic_commit_hw_done(&state);
    assert(hw_done == 1 && !wait_mask);
    new[1].active = true;

    new[1].modeset = false;
    assert(!linlondp_kms_recover(&state) && !reset_count);
    new[1].modeset = true;
    new[1].self_refresh_active = true;
    assert(!linlondp_kms_recover(&state) && !reset_count);
    old[1].active = false;
    old[1].self_refresh_active = true;
    new[1].self_refresh_active = false;
    assert(!linlondp_kms_recover(&state) && !reset_count);
    /* Only a full disable exits self refresh with the transmitter quiesced. */
    new[1].active = false;
    assert(linlondp_kms_recover(&state) == BIT(0));
    assert(reset_count == 1 && kms.reset_seq == 1 && !devices[0].reset_pending);
    assert(!kms.crtcs[0].prepared && !kms.crtcs[0].pm_ref && pm_refs == 1);
    assert(!linlondp_kms_recover(&state) && reset_count == 1);
    pm_runtime_put(&pm_refs);
    assert(pm_refs == 0);
    /* Refuse a busy firmware transaction and either unacknowledged disable phase. */
    struct funcs ops = { .close_gop = dp_close_gop };
    struct dp_dev dp = { 0 };
    devices[0].funcs = &ops;
    devices[0].chip_data = &dp;
    devices[0].enabled_by_gop = true;
    for (stuck_phase = 0; stuck_phase <= 2; stuck_phase++) {
        valid_writes = writes = 0;
        assert(linlondp_kms_recover(&state) == BIT(0));
        assert(valid_writes == stuck_phase && writes == ((int[]){0, 8, 12})[stuck_phase]);
        assert(devices[0].enabled_by_gop && devices[0].reset_pending && kms.recovery_failed);
        assert(reset_count == 1 && kms.reset_seq == 1 && irq_depth == 0 && pm_refs == 1);
        pm_runtime_put(&pm_refs);
    }
    valid_writes = writes = 0;
    assert(linlondp_kms_recover(&state) == BIT(0));
    assert(valid_writes == 2 && !devices[0].enabled_by_gop && !kms.recovery_failed);
    assert(reset_count == 2 && kms.reset_seq == 2 && irq_depth == 0);
    pm_runtime_put(&pm_refs);
    assert(!pm_refs);
    puts("PASS: disjoint flip waits, late faults, self-refresh and cluster reset ownership");
}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kernel-tree", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--cc", default="cc")
    args = parser.parse_args()
    root = args.kernel_tree / "drivers/gpu/drm/cix"
    selected = (
        ("linlon-dp/hw/dp_dev.c", ("to_dp_opmode", "dp_change_opmode", "dp_wait_for_idle", "dpu_sw_reset")),
        ("linlon-dp/linlondp_crtc.c", ("linlondp_smart_aclk_freq", "linlondp_calc_min_aclk_rate", "linlondp_crtc_prepare", "linlondp_crtc_unprepare")),
        ("linlon-dp/hw/dp_component.c", ("dp_downscaling_clk_check",)),
        ("linlon-dp/linlondp_dev.c", ("linlondp_dev_reset",)),
        ("dptx/trilin_dptx.c", ("trilin_dp_prepare_recovery",)),
    )
    functions = ""
    for filename, names in selected:
        source = (root / filename).read_text()
        functions += "\n".join(function(source, name) for name in names)
    if "dp->hpd_paused" in functions:
        functions = "#define CHECK_HPD_PAUSE\n" + functions
    args.work_dir.mkdir(parents=True, exist_ok=True)
    kms = (root / "linlon-dp/linlondp_kms.c").read_text()
    component = (root / "linlon-dp/hw/dp_component.c").read_text()
    gop = function(component, "dp_wait_flip_done") + function(component, "dp_close_gop")
    atomic = gop + function(kms, "linlondp_kms_atomic_commit_hw_done") + function(kms, "linlondp_kms_recover")
    for fixed in (0, 1):
        for name, code in (("sequencing", STUBS + functions + TESTS),
                           ("commit", ATOMIC_STUBS + atomic + ATOMIC_TESTS)):
            source = args.work_dir / f"{name}-fixed-{fixed}.c"
            binary = source.with_suffix("")
            source.write_text(f"#define CONFIG_DRM_LINLONDP_CLOCK_FIXED {fixed}\n" + code)
            subprocess.run([args.cc, "-std=gnu11", "-Wall", "-Werror", "-Wno-unused-function",
                            str(source), "-o", str(binary)], check=True)
            subprocess.run([str(binary.resolve())], check=True)



if __name__ == "__main__":
    main()
