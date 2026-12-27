#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the prepared Sky1 cache policy with a recording register bank."""
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile


def function(source, signature):
    offset = source.index(signature)
    return source[offset:source.index("\n}", offset) + 2]


MOCK = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
typedef uint32_t u32;
#define GENMASK(h, l) ((~0U >> (31 - (h))) & (~0U << (l)))
#define FIELD_PREP(mask, x) (((x) << __builtin_ctz(mask)) & (mask))
#define REPEAT_BYTE_U32(x) ((x) * 0x01010101U)
#define BIT(n) (1U << (n))
#define CONFIG_ACPI 1
#define ACPI_OEM_ID_SIZE 6
#define ACPI_OEM_TABLE_ID_SIZE 8
#define ACPI_SUCCESS(rc) (!(rc))
struct acpi_table_header { char oem_id[7], oem_table_id[9]; };
static struct acpi_table_header table = {"CIXTEK", "SKY1EDK2"};
static unsigned refs, writes, protocol, features;
static bool sky1, acpi;
#define acpi_get_table(sig, n, p) (*(p) = &table, refs++, 0)
#define acpi_put_table(p) (refs--)
#define has_acpi_companion(d) acpi
#define panthor_is_cix_sky1(d) sky1
struct panthor_device {
    struct { u32 gpu_id, selected_coherency; } gpu_info;
    bool coherent;
};
#define gpu_read(dev, reg) (assert((reg) == 0x300), features)
#define gpu_write(dev, reg, val) record(reg, val)
static void record(u32 reg, u32 val)
{
    if (reg == 0x304) {
        assert(!writes);
        protocol = val;
    } else {
        assert(reg == 0x340 + 4 * writes && writes < 8);
        assert(val == 0x22222222);
        writes++;
    }
}
"""

TEST = r"""
int main(void)
{
    struct panthor_device dev = {.gpu_info.selected_coherency = 31};
    for (unsigned flags = 0; flags < 16; flags++) {
        sky1 = flags & 1;
        acpi = flags & 2;
        features = !!(flags & 4);
        table.oem_table_id[0] = flags & 8 ? 'X' : 'S';
        for (unsigned arch = 0xa00; arch <= 0xf00; arch++) {
            dev.gpu_info.gpu_id = (arch << 20) | 0x70000;
            writes = 0;
            protocol = ~0U;
            panthor_gpu_coherency_set(&dev);
            panthor_gpu_sysc_alloc_set(&dev);
            assert(writes == (sky1 && arch >= 0xb03 && arch < 0xe00 ? 8 : 0));
            assert(!refs && protocol == (flags == 7 ? 0U : 31U));
            assert(!dev.coherent && dev.gpu_info.selected_coherency == 31);
        }
    }
}
"""


def main(tree):
    gpu = tree / "drivers/gpu/drm/panthor"
    source = (gpu / "panthor_gpu.c").read_text()
    regs = gpu / "panthor_gpu_regs.h"
    if not regs.exists():
        regs = gpu / "panthor_regs.h"
    defines = "\n".join(line for line in regs.read_text().replace("\\\n", "").splitlines()
                        if re.match(r"^#define\s+GPU_(ARCH_|SYSC_|COHERENCY_)", line))
    power = function(source, "int panthor_gpu_l2_power_on(")
    if not (power.index("panthor_gpu_coherency_set(") <
            power.index("panthor_gpu_sysc_alloc_set(") <
            power.index("panthor_gpu_power_on(")) or "GPU_SYSC_" in power:
        raise SystemExit("Unexpected Sky1 system cache programming sequence")
    program = "\n".join([MOCK, defines,
                         function(source, "static void panthor_gpu_coherency_set("),
                         function(source, "static void panthor_gpu_sysc_alloc_set("), TEST])
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / "cache"
        subprocess.run([*shlex.split(os.getenv("HOSTCC", "cc")), "-std=c11", "-Wall",
                        "-Wextra", "-Werror", "-UNDEBUG", "-x", "c", "-", "-o", exe],
                       input=program, text=True, check=True)
        subprocess.run([exe], check=True)
    print("Panthor Sky1 allocation, L2 ordering and ACE-Lite selection passed")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
