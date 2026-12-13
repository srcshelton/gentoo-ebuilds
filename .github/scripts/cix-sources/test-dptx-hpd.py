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
struct trilin_dp {
    struct delayed_work hpd_irq_work;
    struct mutex session_lock;
    unsigned int state, active_stream_cnt, link_request;
};
struct drm_atomic_commit { char unused; };
struct drm_device {
    struct {
        struct mutex mutex;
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

TEST = r"""
int main(void)
{
    struct trilin_dp dp = { .state = DPTX_STATE_INITIALIZED | DPTX_STATE_ENABLED };
    struct drm_atomic_commit state = { 0 };
    struct drm_device drm = { 0 };
    struct device dev = { 0 };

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
    path.write_text("\n".join((MOCKS, aliases, *functions, TEST)))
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
