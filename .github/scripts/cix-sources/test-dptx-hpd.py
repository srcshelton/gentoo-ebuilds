#!/usr/bin/env python3
"""Exercise HPD idle and DRM client discard paths from prepared sources."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import sys


def extract(text, signature):
    start = text.index(signature)
    return text[start:text.index("\n}", start) + 2]


MOCKS = r"""
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

struct mutex { bool locked; };
struct work_struct { char unused; };
struct delayed_work { struct work_struct work; };
struct drm_connector_state { void *crtc; unsigned int link_status; };
struct drm_connector { struct drm_connector_state *state; };
struct trilin_dpsub { struct drm_device *drm; };
struct trilin_dp {
    struct trilin_dpsub *dpsub;
    int irq;
    struct { struct drm_connector base; } connector;
    struct { bool mst_active; } mst;
    struct drm_device *drm;
    unsigned int sst_retries, status;
    struct delayed_work hpd_event_work;
    bool hpd_paused;
    struct delayed_work hpd_irq_work;
    struct mutex session_lock;
    unsigned int state, active_stream_cnt, link_request;
};
struct drm_atomic_commit { char unused; };
struct drm_device {
    struct {
        struct mutex mutex, connection_mutex;
        struct drm_atomic_commit *suspend_state;
        bool poll_enabled;
    } mode_config;
};
struct device { char unused; };

#define DPTX_STATE_INITIALIZED 1U
#define DPTX_STATE_ENABLED 2U
#define DP_LINK_STATUS_UPDATED 4U
#define container_of(pointer, type, member) ((type *)((char *)(pointer) - offsetof(type, member)))
#define DP_DEBUG(...) do {} while (0)
#define dev_info(dev, ...) do { (void)(dev); } while (0)
#define IS_ERR(p) ((uintptr_t)(p) == UINTPTR_MAX)

static bool hpd, loss, teardown;
static unsigned int requests, retrains, attentions;
static char events[16];
static unsigned int event_count;

static void mutex_lock(struct mutex *lock)
{
    assert(!lock->locked);
    lock->locked = true;
}

static void mutex_unlock(struct mutex *lock)
{
    assert(lock->locked);
    lock->locked = false;
}

static bool trilin_dp_get_hpd_state(struct trilin_dp *dp)
{
    (void)dp;
    return hpd;
}

static int trilin_dp_link_process_request(struct trilin_dp *dp)
{
    assert(!dp->session_lock.locked);
    ++requests;
    if (teardown) {
        mutex_lock(&dp->session_lock);
        dp->active_stream_cnt = 0;
        mutex_unlock(&dp->session_lock);
    }
    dp->link_request = loss ? DP_LINK_STATUS_UPDATED : 0;
    return 0;
}

static int trilin_dp_train_loop(struct trilin_dp *dp)
{
    assert(dp->session_lock.locked && dp->active_stream_cnt != 0);
    ++retrains;
    return 0;
}

static void trilin_dp_mst_display_hpd_irq(struct trilin_dp *dp)
{
    assert(!dp->session_lock.locked);
    ++attentions;
}

static void drm_atomic_commit_put(struct drm_atomic_commit *state)
{
    assert(state && !IS_ERR(state));
    events[event_count++] = 'D';
}

static void drm_mode_config_reset(struct drm_device *drm)
{
    assert(drm->mode_config.mutex.locked && !drm->mode_config.suspend_state);
    events[event_count++] = 'R';
}

static void drm_client_dev_resume(struct drm_device *drm)
{
    assert(!drm->mode_config.mutex.locked);
    events[event_count++] = 'C';
}

static void drm_kms_helper_poll_enable(struct drm_device *drm)
{
    assert(!drm->mode_config.mutex.locked);
    events[event_count++] = 'P';
}

static void drm_kms_helper_hotplug_event(struct drm_device *drm)
{
    assert(!drm->mode_config.mutex.locked);
    events[event_count++] = 'H';
}
"""

RECOVERY = r"""
#define DPTX_STATE_CONNECTED 4U
#define DRM_MODE_LINK_STATUS_BAD 1U
#define connector_status_connected 1U
#define drm_modeset_lock(lock, ctx) mutex_lock(lock)
#define drm_modeset_unlock(lock) mutex_unlock(lock)
#define msecs_to_jiffies(ms) (ms)
#define DPTX_STATE_SUSPENDED 8U
#define HAVE_SST_RECOVERY
static unsigned int queued, refreshes, irqs, mst;
static int host_error;

#define queue_delayed_work(wq, work, delay) record_queue(dp, work, delay)
static void record_queue(struct trilin_dp *dp, struct delayed_work *work, int delay)
{
    assert(dp->session_lock.locked && !dp->hpd_paused && work == &dp->hpd_event_work);
    if (delay == 500) {
        assert(dp->drm->mode_config.connection_mutex.locked);
        ++queued;
    } else {
        assert(delay == 1000 && irqs && mst && !(dp->state & DPTX_STATE_SUSPENDED));
        ++refreshes;
    }
}

static int trilin_dp_host_init(struct trilin_dp *dp)
{
    assert(dp->session_lock.locked && dp->hpd_paused);
    return host_error;
}
static void enable_irq(int irq) { assert(irq == 42); ++irqs; }
static void trilin_dp_mst_resume(struct trilin_dp *dp) { assert(irqs && dp->hpd_paused); ++mst; }
"""

RETRY_CASES = r"""
static void test_recovery(void)
{
    struct drm_device drm = { 0 };
    struct drm_connector_state conn = { .crtc = &drm };
    struct trilin_dp dp = { .drm = &drm, .connector.base.state = &conn, .sst_retries = 4 };

    dp.irq = 42;
    dp.hpd_paused = true;
    dp.state = DPTX_STATE_SUSPENDED;
    host_error = -5;
    assert(trilin_dp_pm_complete(&dp) == host_error);
    assert(dp.hpd_paused && dp.state == DPTX_STATE_SUSPENDED && !irqs && !mst && !refreshes);
    host_error = 0;
    assert(!trilin_dp_pm_complete(&dp) && !dp.hpd_paused);
    assert(!trilin_dp_pm_complete(&dp));
    assert(irqs == 1 && mst == 1 && refreshes == 1);

    for (int left = 3; left >= 0; --left) {
        assert(!trilin_dp_retry_sst(&dp));
        assert(dp.sst_retries == (unsigned int)left);
    }
    assert(queued == 3);
    dp.status = connector_status_connected;
    dp.state = DPTX_STATE_CONNECTED;
    assert(!trilin_dp_retry_sst(&dp));
    dp.sst_retries = 2;
    assert(trilin_dp_retry_sst(&dp));
    assert(conn.link_status == DRM_MODE_LINK_STATUS_BAD && !dp.sst_retries);
    dp.sst_retries = 1;
    assert(!trilin_dp_retry_sst(&dp));
    conn.link_status = 0;
    for (int i = 0; i < 5; i++) {
        dp.sst_retries = 4;
        dp.active_stream_cnt = i == 0;
        dp.mst.mst_active = i == 1;
        dp.hpd_paused = i == 2;
        conn.crtc = i == 3 ? NULL : &drm;
        dp.connector.base.state = i == 4 ? NULL : &conn;
        assert(!trilin_dp_retry_sst(&dp));
        assert(!dp.sst_retries && !conn.link_status && queued == 3);
        assert(!dp.session_lock.locked && !drm.mode_config.connection_mutex.locked);
    }
}
"""

TEST = r"""
int main(void)
{
    struct trilin_dp dp = { .state = DPTX_STATE_INITIALIZED | DPTX_STATE_ENABLED };
    struct drm_atomic_commit state = { 0 };
    struct drm_device drm = { 0 };
    struct device dev = { 0 };

#ifdef HAVE_SST_RECOVERY
    test_recovery();
#endif
    hpd = false;
    trilin_dp_hpd_irq_work_func(&dp.hpd_irq_work.work);
    assert(!requests && !retrains && !attentions);

    hpd = true;
    dp.link_request = DP_LINK_STATUS_UPDATED;
    trilin_dp_hpd_irq_work_func(&dp.hpd_irq_work.work);
    assert(!requests && !retrains && attentions == 1);

    dp.active_stream_cnt = 1;
    dp.state = DPTX_STATE_INITIALIZED;
    trilin_dp_hpd_irq_work_func(&dp.hpd_irq_work.work);
    dp.state = DPTX_STATE_ENABLED;
    trilin_dp_hpd_irq_work_func(&dp.hpd_irq_work.work);
    assert(!requests && !retrains && attentions == 3);

    dp.state |= DPTX_STATE_INITIALIZED;
    trilin_dp_hpd_irq_work_func(&dp.hpd_irq_work.work);
    assert(requests == 1 && !retrains && attentions == 4);

    loss = true;
    trilin_dp_hpd_irq_work_func(&dp.hpd_irq_work.work);
    assert(requests == 2 && retrains == 1 && attentions == 5);

    teardown = true;
    trilin_dp_hpd_irq_work_func(&dp.hpd_irq_work.work);
    assert(requests == 3 && retrains == 1 && attentions == 6);
    assert(dp.active_stream_cnt == 0 && !dp.session_lock.locked);

    drm.mode_config.suspend_state = &state;
    drm.mode_config.poll_enabled = true;
    linlondp_pm_discard_and_hotplug(&dev, &drm);
    assert(!strcmp(events, "DRCPH"));

    memset(events, 0, sizeof(events));
    event_count = 0;
    drm.mode_config.poll_enabled = false;
    linlondp_pm_discard_and_hotplug(&dev, &drm);
    assert(!strcmp(events, "RCH"));

    memset(events, 0, sizeof(events));
    event_count = 0;
    drm.mode_config.suspend_state = (void *)UINTPTR_MAX;
    linlondp_pm_discard_and_hotplug(&dev, &drm);
    assert(!strcmp(events, "RCH"));
}
"""


def run(tree, scratch):
    cix = tree / "drivers/gpu/drm/cix"
    functions = (
        extract((cix / "dptx/trilin_dptx.c").read_text(), "static void trilin_dp_hpd_irq_work_func("),
        extract((cix / "linlon-dp/linlondp_pm.c").read_text(), "void linlondp_pm_discard_and_hotplug("),
    )
    path = scratch / "test.c"
    aliases = ""
    if "struct drm_atomic_state *state;" in functions[1]:
        aliases = "#define drm_atomic_state drm_atomic_commit\n#define drm_atomic_state_put drm_atomic_commit_put"
    dp = (cix / "dptx/trilin_dptx.c").read_text()
    recovery = ()
    if "static bool trilin_dp_retry_sst(" in dp:
        retry = extract(dp, "static bool trilin_dp_retry_sst(")
        removal = extract(dp, "void trilin_dp_remove(")
        for work in ("hpd_event_work", "hpd_irq_work"):
            assert (removal.index("devm_free_irq(") <
                    removal.index(f"cancel_delayed_work_sync(&dp->{work})") <
                    removal.index("dptx_unregister_audio_device(") <
                    removal.index("trilin_dp_deinit_config("))
        resume = extract(dp, "int trilin_dp_pm_complete(")
        recovery = (RECOVERY, retry, resume, RETRY_CASES)
    path.write_text("\n".join((MOCKS, aliases, *functions, *recovery, TEST)))
    binary = scratch / "test"
    subprocess.run(
        [os.environ.get("CC", "cc"), "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined", path, "-o", binary],
        check=True,
    )
    subprocess.run([binary], check=True)
    print(f"{tree}: actual HPD/DRM client source checks passed")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(f"usage: {sys.argv[0]} PREPARED_KERNEL_TREE [...]")
    with TemporaryDirectory(prefix="orion-hpd-test-") as tmp:
        for filename in sys.argv[1:]:
            run(Path(filename), Path(tmp))
