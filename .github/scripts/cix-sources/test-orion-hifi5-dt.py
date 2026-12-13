#!/usr/bin/env python3
"""Check the prepared HiFi5 reserved-memory scanner against the kernel's libfdt."""
import subprocess
import sys
import tempfile
from pathlib import Path

tree = Path(sys.argv[1]).resolve()
source = (tree / "arch/arm64/mm/cix-hifi5.c").read_text()
scanner = source[source.index("struct orion_hifi5_dt_region {"):
                 source.index("static bool __init orion_hifi5_mapped")]
header = (tree / "include/linux/soc/cix/cix_hifi5_efi.h").read_text()
start = header.index("static inline bool cix_hifi5_overlaps(")
overlaps = header[start:header.index("\n}", start) + 2]

model = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <libfdt.h>
#define __init
#define __initconst
#define BIT(n) (1U << (n))
#define GENMASK(h,l) ((2U << (h)) - (1U << (l)))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof(*(a)))
#define IS_ENABLED(x) (x)
#define CONFIG_CRASH_DUMP 0
#define CONFIG_DMA_CMA 1
#define SZ_16K 0x4000
#define SZ_1M 0x100000
#define SZ_16M 0x1000000
#define CIX_HIFI5_AUDIO_BASE 0xcde00000ULL
#define CIX_HIFI5_AUDIO_SIZE 0x02200000ULL
#define CIX_HIFI5_DMA_BASE 0xcf000000ULL
#define CIX_HIFI5_DMA_SIZE SZ_16M
typedef uint64_t u64;
typedef fdt32_t __be32;
static u64 elfcorehdr_addr, elfcorehdr_size;
static u64 dt_mem_next_cell(int n, const __be32 **cells)
{
    u64 result = 0;
    while (n--)
        result = result << 32 | fdt32_to_cpu(*(*cells)++);
    return result;
}
"""

cases = r"""
int main(void)
{
    char fdt[4096] __attribute__((aligned(8)));
    assert(!fdt_create_empty_tree(fdt, sizeof(fdt)));
    assert(!fdt_setprop_u32(fdt, 0, "#address-cells", 2));
    assert(!fdt_setprop_u32(fdt, 0, "#size-cells", 2));
    int parent = fdt_add_subnode(fdt, 0, "reserved-memory");
    assert(parent >= 0 && !fdt_setprop(fdt, parent, "ranges", NULL, 0));
    assert(!fdt_setprop_u32(fdt, parent, "#address-cells", 2));
    assert(!fdt_setprop_u32(fdt, parent, "#size-cells", 2));
    for (unsigned int i = 0; i < ARRAY_SIZE(orion_hifi5_dt_regions); i++) {
        const struct orion_hifi5_dt_region *role = orion_hifi5_dt_regions + i;
        int node = fdt_add_subnode(fdt, parent, role->name);
        assert(node >= 0 && !fdt_setprop(fdt, node, "no-map", NULL, 0));
        assert(!fdt_appendprop_u64(fdt, node, "reg", role->base));
        assert(!fdt_appendprop_u64(fdt, node, "reg", role->size));
        if (role->base == 0xcde08000)
            assert(!fdt_setprop_string(fdt, node, "compatible", "shared-dma-pool"));
    }
    if (EXPECT_POOL_REFUSAL) {
        assert(orion_hifi5_dt_roles(fdt) < 0);
        return 0;
    }
    assert(orion_hifi5_dt_roles(fdt) == ORION_HIFI5_DT_COMPLETE);
    int foreign = fdt_add_subnode(fdt, parent, "other@cde08000");
    assert(foreign >= 0 && !fdt_setprop(fdt, foreign, "no-map", NULL, 0));
    assert(!fdt_appendprop_u64(fdt, foreign, "reg", 0xcde08000));
    assert(!fdt_appendprop_u64(fdt, foreign, "reg", 4096));
    assert(!fdt_setprop_string(fdt, foreign, "status", "disabled"));
    assert(orion_hifi5_dt_roles(fdt) == ORION_HIFI5_DT_COMPLETE);
    assert(!fdt_setprop(fdt, foreign, "status", "okay\0extra", 11));
    assert(orion_hifi5_dt_roles(fdt) < 0);
    assert(!fdt_setprop(fdt, foreign, "status", "okay", 4));
    assert(orion_hifi5_dt_roles(fdt) < 0);
    assert(!fdt_setprop(fdt, foreign, "status", NULL, 0));
    assert(orion_hifi5_dt_roles(fdt) < 0);
    assert(!fdt_del_node(fdt, foreign));
    assert(!fdt_setprop_u32(fdt, parent, "#size-cells", 1));
    assert(orion_hifi5_dt_roles(fdt) < 0);
    assert(!fdt_setprop_u32(fdt, parent, "#size-cells", 2));
    assert(!fdt_delprop(fdt, parent, "#address-cells"));
    assert(orion_hifi5_dt_roles(fdt) < 0);
    assert(!fdt_setprop_u32(fdt, parent, "#address-cells", 2));
    assert(!fdt_delprop(fdt, 0, "#size-cells"));
    assert(orion_hifi5_dt_roles(fdt) < 0);
    return 0;
}
"""
libfdt = tree / "scripts/dtc/libfdt"
with tempfile.TemporaryDirectory() as temporary:
    test = Path(temporary, "dt.c")
    binary = Path(temporary, "dt")
    test.write_text("\n".join([model, overlaps, scanner, cases]))
    linux_618 = "PATCHLEVEL = 18\n" in (tree / "Makefile").read_text()
    for coherent in (1, 0):
        subprocess.run(["cc", "-std=gnu11", "-Werror", f"-I{libfdt}",
                        f"-DCONFIG_DMA_DECLARE_COHERENT={coherent}",
                        f"-DEXPECT_POOL_REFUSAL={int(linux_618 and not coherent)}",
                        str(test), *sorted(libfdt.glob("*.c")), "-o", str(binary)], check=True)
        subprocess.run([str(binary)], check=True)
