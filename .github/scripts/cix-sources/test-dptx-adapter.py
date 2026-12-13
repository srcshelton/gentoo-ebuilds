#!/usr/bin/env python3
"""Exercise adapter bounds and packing from one or more patched kernel trees."""

import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory


def function(text, signature):
    start = text.index(signature)
    return text[start:text.index("\n}", start) + 2]


HEAD = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
typedef unsigned int u32;
enum trilin_dpsub_format { TRILIN_DPSUB_FORMAT_RGB, TRILIN_DPSUB_FORMAT_YCBCR422, TRILIN_DPSUB_FORMAT_YCBCR420 };
struct trilin_dp {
    unsigned char *rcsu_iomem;
    size_t rcsu_size;
    u32 cfg_adapter_port, pixel_per_cycle, force_pixel_per_cycle;
    struct { bool mst_active; } mst;
};
struct device { bool acpi, present; u32 value; };
struct resource { unsigned long start; };
struct state { int crtc; };
struct mode { int clock; };
#define has_acpi_companion(d) ((d)->acpi)
#define IS_ERR_OR_NULL(p) (!(p) || (p) == (void *)-1)
#define DP_DEBUG(...) do {} while (0)
#define dev_warn_once(...) do {} while (0)
#define BIT(i) (1UL << (i))
#define TRILIN_MAX_FREQ 100

static void device_property_read_u32(struct device *dev, const char *name, u32 *dst)
{
    (void)name;
    if (dev->present)
        *dst = dev->value;
}

static int trilin_dp_pipe_id(int crtc)
{
    return crtc;
}

static unsigned char aperture[0x400];
static int reads, writes;
static size_t map_size, last_offset;
static u32 written;

static u32 readl(unsigned char *p)
{
    last_offset = (size_t)(p - aperture);
    assert(last_offset + sizeof(u32) <= map_size);
    ++reads;
    return 0;
}

static void writel(u32 value, unsigned char *p)
{
    assert((size_t)(p - aperture) == last_offset);
    written = value;
    ++writes;
}
"""

TEST = r"""
int main(void)
{
    struct trilin_dp dp = { .rcsu_iomem = aperture, .pixel_per_cycle = 1 };
    struct device dev = { .acpi = true };
    struct resource res = { .start = 0x14130000 };
    struct mode mode = { .clock = 80 };
    struct state state = { .crtc = 0 };

    set_port(&dp, &dev, &res);
    assert(dp.cfg_adapter_port == 2);
    dp.rcsu_size = map_size = 0x320;
    assert(check(&dp, &state, &mode, TRILIN_DPSUB_FORMAT_RGB) == 0);
    assert(check(&dp, &state, &mode, TRILIN_DPSUB_FORMAT_YCBCR420) == -ERANGE);
    mode.clock = 150;
    assert(check(&dp, &state, &mode, TRILIN_DPSUB_FORMAT_RGB) == -ERANGE);
    trilin_dp_rcsu_cfg_adapter(&dp, 0, TRILIN_DPSUB_FORMAT_RGB);
    trilin_dp_rcsu_cfg_adapter(&dp, 1, TRILIN_DPSUB_FORMAT_YCBCR422);
    assert(reads == 0 && writes == 0);

    dp.rcsu_size = map_size = 0x324;
    trilin_dp_rcsu_cfg_adapter(&dp, 1, TRILIN_DPSUB_FORMAT_YCBCR422);
    assert(reads == 1 && writes == 1 && last_offset == 0x320 && written == (2UL << 20));

    dev.present = true;
    dev.value = 4;
    set_port(&dp, &dev, &res);
    assert(dp.cfg_adapter_port == 4);
    dp.rcsu_size = map_size = 0x304;
    trilin_dp_rcsu_cfg_adapter(&dp, 0, TRILIN_DPSUB_FORMAT_RGB);
    trilin_dp_rcsu_cfg_adapter(&dp, 1, TRILIN_DPSUB_FORMAT_RGB);
    assert(reads == 2 && writes == 2 && last_offset == 0x300);

    dp.rcsu_size = map_size = 0x400;
    state.crtc = 1;
    assert(check(&dp, &state, &mode, TRILIN_DPSUB_FORMAT_YCBCR422) == 0);
    trilin_dp_rcsu_cfg_adapter(&dp, 1, TRILIN_DPSUB_FORMAT_YCBCR422);
    assert(reads == 3 && writes == 3 && last_offset == 0x304 && written == (2UL << 30));

    dp.rcsu_iomem = NULL;
    dp.rcsu_size = 0;
    trilin_dp_rcsu_cfg_adapter(&dp, 1, TRILIN_DPSUB_FORMAT_YCBCR420);
    assert(check(&dp, &state, &mode, TRILIN_DPSUB_FORMAT_YCBCR420) == 0);
    dp.rcsu_iomem = (void *)-1;
    trilin_dp_rcsu_cfg_adapter(&dp, 1, TRILIN_DPSUB_FORMAT_YCBCR420);
    assert(reads == 3 && writes == 3);
}
"""


def run(tree, scratch):
    driver = tree / "drivers/gpu/drm/cix/dptx"
    drm = (driver / "trilin_drm.c").read_text()
    probe = (driver / "trilin_dptx.c").read_text()
    guard = re.search(r"if \(dp->rcsu_size &&.*?\n\t}", drm, re.S)[0]
    fallback = re.search(
        r"if \(has_acpi_companion\(dev\) && res_rcsu && res_rcsu->start == 0x14130000\)"
        r".*?device_property_read_u32\(dev, \"cfg_adapter_port\", &dp->cfg_adapter_port\);",
        probe, re.S,
    )[0]
    helpers = "\n".join(function(drm, name) for name in (
        "static u32 trilin_dp_adapter_offset(",
        "static unsigned int trilin_dp_mode_ppc(",
        "static void trilin_dp_rcsu_cfg_adapter(",
    ))
    harness = scratch / "driver-test.c"
    harness.write_text(HEAD + helpers + "\n"
        + "static int check(struct trilin_dp *dp, struct state *crtc_state, "
        "struct mode *adjusted_mode, enum trilin_dpsub_format format) {\n"
        + guard + "\nreturn 0;\n}\n"
        + "static void set_port(struct trilin_dp *dp, struct device *dev, struct resource *res_rcsu) {\n"
        + fallback + "\n}\n" + TEST)
    binary = scratch / "driver-test"
    subprocess.run([os.environ.get("CC", "cc"), "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined",
                    str(harness), "-o", str(binary)], check=True)
    subprocess.run([binary], check=True)
    print(tree, "actual driver slices passed")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(f"usage: {sys.argv[0]} PATCHED_KERNEL_TREE [...]")
    with TemporaryDirectory(prefix="orion-dptx-review-") as scratch:
        for path in sys.argv[1:]:
            run(Path(path), Path(scratch))
