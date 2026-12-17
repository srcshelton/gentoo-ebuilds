// SPDX-License-Identifier: GPL-2.0-only
/* Host fixture for the prepared in-kernel archive loader and append pass. */
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <openssl/sha.h>

typedef uint8_t u8;
typedef uint32_t u32;
typedef uint64_t u64;
typedef uint64_t acpi_physical_address;
typedef uint64_t phys_addr_t;
typedef int acpi_status;
struct sha256_ctx { SHA256_CTX native; };
static void sha256_init(struct sha256_ctx *c) { SHA256_Init(&c->native); }
static void sha256_update(struct sha256_ctx *c, const u8 *p, size_t n)
{ SHA256_Update(&c->native, p, n); }
static void sha256_final(struct sha256_ctx *c, u8 *out)
{ SHA256_Final(out, &c->native); }
static void sha256(const u8 *p, size_t n, u8 *out) { SHA256(p, n, out); }

#define __init
#define __nonstring_array
#define SHA256_DIGEST_SIZE 32
#define ACPI_NAMESEG_SIZE 4
#define __initconst
#define __initdata
#define IS_ENABLED(option) (option)
static int builtin_enabled, guard_profile;
#define CONFIG_ACPI_CIX_ORION_FULL_UPGRADE_GUARD (guard_profile != 0)
#define CONFIG_ACPI_TABLE_OVERRIDE_VIA_BUILTIN_INITRD builtin_enabled
#define CONFIG_ACPI_CIX_O6_FW12_UPGRADE_GUARD (guard_profile == 1)
#define CONFIG_ACPI_CIX_O6_FW13_UPGRADE_GUARD (guard_profile == 2)
#define CONFIG_ACPI_CIX_O6N_FW12_UPGRADE_GUARD (guard_profile == 3)
#define ACPI_OEM_ID_SIZE 6
#define ACPI_OEM_TABLE_ID_SIZE 8
#define ACPI_COMPARE_NAMESEG(a, b) (memcmp(a, b, 4) == 0)
#define ARRAY_SIZE(a) (sizeof(a)/sizeof(*(a)))
#define NR_FIX_BTMAPS 64
#define PAGE_SHIFT 12
#define PAGE_SIZE (1U << PAGE_SHIFT)
#define PAGE_MASK (~(phys_addr_t)(PAGE_SIZE - 1))
#define ACPI_TABLE_UPGRADE_MAX_PHYS UINT64_MAX
#define ACPI_TABLE_ORIGIN_MASK 3
#define ACPI_TABLE_ORIGIN_INTERNAL_PHYSICAL 1
#define LOCKDOWN_ACPI_TABLES 0
#define AE_OK 0
#define AE_NO_MEMORY 1
#define pr_info(...) ((void)0)
#define pr_warn(...) ((void)0)
#define pr_err(...) ((void)0)
#define pr_notice(...) ((void)0)
#define WARN_ON(v) assert(!(v))
#define early_param(key, func)
#define DECLARE_BITMAP(name, n) u32 name[(n + 31)/32]
#define arch_reserve_mem_area(addr, size) ((void)0)
#define kmemleak_ignore_phys(addr) ((void)0)

struct __attribute__((packed)) acpi_table_header {
    char signature[4];
    u32 length;
    u8 revision;
    u8 checksum;
    char oem_id[6];
    char oem_table_id[8];
    u32 oem_revision;
    char asl_compiler_id[4];
    u32 asl_compiler_revision;
};
struct acpi_table_desc {
    acpi_physical_address address;
    union { char ascii[4]; } signature;
    u8 flags;
};
static struct acpi_table_desc initial_tables[8];
struct cpio_data { void *data; size_t size; char name[256]; };
static struct cpio_data __initramfs_start[64];
static unsigned long __initramfs_size, initrd_start, initrd_end;
static bool reject_native;
static size_t installed_count, installed_xhci, installed_therm, installed_mpam, installed_pptt;
static void *allocated;
static struct cpio_data find_cpio_data(const char *prefix, void *data, size_t size, long *offset)
{
    assert(!strcmp(prefix, "kernel/firmware/acpi/"));
    if (size < sizeof(struct cpio_data))
        return (struct cpio_data){0};
    *offset = sizeof(struct cpio_data);
    return *(struct cpio_data *)data;
}
static int security_locked_down(int kind) { (void)kind; return !!getenv("TEST_LOCKDOWN"); }
static void sort(void *array, size_t n, size_t size, int (*compare)(const void *, const void *),
                 void *swap) { assert(!swap); qsort(array, n, size, compare); }
static phys_addr_t memblock_phys_alloc_range(size_t size, size_t align, phys_addr_t low, phys_addr_t high)
{
    assert(!low && high == UINT64_MAX && !allocated);
    assert(!posix_memalign(&allocated, align, size));
    return (phys_addr_t)allocated;
}
static void *early_memremap(phys_addr_t addr, size_t size) { (void)size; return (void *)addr; }
static void early_memunmap(void *p, size_t size) { (void)p; (void)size; }
static void *acpi_os_map_memory(phys_addr_t addr, size_t size) { return early_memremap(addr, size); }
static void acpi_os_unmap_memory(void *p, size_t size) { early_memunmap(p, size); }
static bool test_and_set_bit(unsigned n, u32 *bitmap)
{
    u32 bit = UINT32_C(1) << (n % 32);
    bool old = bitmap[n / 32] & bit;
    bitmap[n / 32] |= bit;
    return old;
}
static long strscpy(char *dst, const char *src, size_t n)
{ size_t len = snprintf(dst, n, "%s", src); return len >= n ? -E2BIG : (long)len; }
static const char *acpi_cix_orion_full_upgrade_reject(const char **profile)
{ *profile = "profile"; return reject_native ? "unexpected native AML" : NULL; }
static void acpi_install_physical_table(acpi_physical_address address)
{
    struct acpi_table_header *table = (struct acpi_table_header *)address;
    if (!memcmp(table->oem_table_id, "S1XHCSCT", 8))
        installed_xhci++;
    if (!memcmp(table->oem_table_id, "O6ECTZ", 6))
        installed_therm++;
    if (ACPI_COMPARE_NAMESEG(table->signature, "MPAM"))
        installed_mpam++;
    if (ACPI_COMPARE_NAMESEG(table->signature, "PPTT"))
        installed_pptt++;
    installed_count++;
}

#define CONFIG_ACPI_CIX_O6N_FW13_UPGRADE_GUARD (guard_profile == 4)
#define CONFIG_ACPI_CIX_ORION_PACKAGED_UPGRADE builtin_enabled
#define acpi_cix_orion_supplemental_upgrade_reject acpi_cix_orion_full_upgrade_reject
static bool efi_orion_builtin_acpi_veto;
static bool acpi_cix_orion_topology_ok(void) { return !getenv("TEST_BAD_NATIVE"); }
/* A GICC fixture with the UID and physical affinity fields at their ACPI offsets. */
typedef uint16_t u16;
#define SZ_32K 32768
#define ACPI_MADT_TYPE_GENERIC_INTERRUPT 11
#define ACPI_MADT_ENABLED 1
#define offsetofend(t, m) (offsetof(t, m) + sizeof(((t *)0)->m))
#define orion_map_native early_memremap
#define orion_checksum_ok(data, n) (!acpi_table_checksum((u8 *)(data), n))
struct acpi_table_madt { u8 header[44]; };
struct acpi_subtable_header { u8 type, length; };
struct __attribute__((packed)) acpi_madt_generic_interrupt {
    u8 type, length, reserved[6];
    u32 uid, flags;
    u8 other[52];
    u64 arm_mpidr;
    u8 tail[4];
};
static u32 get_unaligned_le32(const void *p) { u32 v; memcpy(&v, p, sizeof(v)); return v; }
static u64 get_unaligned_le64(const void *p) { u64 v; memcpy(&v, p, sizeof(v)); return v; }
#include "loader.h"

static void check_madt(void)
{
    struct {
        struct acpi_table_madt madt;
        struct acpi_madt_generic_interrupt cpu[12];
    } input = {0};
    for (unsigned i = 0; i < ARRAY_SIZE(input.cpu); i++) {
        input.cpu[i].type = ACPI_MADT_TYPE_GENERIC_INTERRUPT;
        input.cpu[i].length = sizeof(input.cpu[i]);
        input.cpu[i].uid = i;
        input.cpu[i].flags = ACPI_MADT_ENABLED;
        input.cpu[i].arm_mpidr = ((i + 10) % 12) << 8;
    }
    /* Recompute checksum on each mutation to test the inventory itself. */
    u8 *bytes = (u8 *)&input;
    size_t fields[] = {1, 8, 12, 69};
    for (unsigned i = 0; i < ARRAY_SIZE(fields); i++) {
        u8 *field = (u8 *)&input.cpu[1] + fields[i];
        bytes[9] -= acpi_table_checksum(bytes, sizeof(input));
        assert(orion_madt_matches((uintptr_t)bytes, sizeof(input)));
        *field ^= 1;
        bytes[9] -= acpi_table_checksum(bytes, sizeof(input));
        assert(!orion_madt_matches((uintptr_t)bytes, sizeof(input)));
        *field ^= 1;
    }
}

int main(int argc, char *argv[])
{
    assert(argc >= 9 && argc <= (int)ARRAY_SIZE(__initramfs_start) + 8);
    check_madt();
    guard_profile = atoi(argv[1]);
    builtin_enabled = atoi(argv[2]);
    int rev_mode = atoi(argv[3]);
    int accept_dsdt = atoi(argv[4]);
    reject_native = atoi(argv[5]);
    int expect_xhci = atoi(argv[6]);
    int expect_therm = atoi(argv[7]);
    if (!strcmp(argv[8], "off")) {
        assert(!acpi_table_upgrade_setup("off"));
    } else if (strcmp(argv[8], "-")) {
        assert(!acpi_table_upgrade_exclude_setup(argv[8]));
    }

    struct acpi_table_header existing_dsdt = {0};
    struct acpi_table_header stock = { .signature = "PPTT", .oem_id = "CIXTEK",
        .oem_table_id = "SKY1EDK2", .oem_revision = 0x01000101 };
    efi_orion_builtin_acpi_veto = !!getenv("TEST_VETO");
    for (int i = 9; i < argc; ++i) {
        char *arg = argv[i], *file_name = strrchr(arg, '/');
        file_name = file_name ? file_name + 1 : arg;
        struct cpio_data *entry = &__initramfs_start[i - 9];
        assert(strlen(file_name) < sizeof(entry->name));
        strcpy(entry->name, file_name);
        FILE *file = fopen(arg, "rb");
        assert(file);
        assert(!fseek(file, 0, SEEK_END));
        long file_size = ftell(file);
        assert(file_size > 0 && !fseek(file, 0, SEEK_SET));
        entry->size = (size_t)file_size;
        entry->data = malloc(entry->size);
        assert(entry->data && fread(entry->data, 1, entry->size, file) == entry->size);
        assert(!fclose(file));
        struct acpi_table_header *header = (struct acpi_table_header *)entry->data;
        if (entry->size >= sizeof(*header) && ACPI_COMPARE_NAMESEG(header->signature, "DSDT")) {
            existing_dsdt = *header;
            existing_dsdt.oem_revision = rev_mode ? header->oem_revision : 1;
        }
    }
    __initramfs_size = (argc - 9) * sizeof(struct cpio_data);
    initrd_start = (uintptr_t)__initramfs_start;
    initrd_end = initrd_start + __initramfs_size;
    acpi_table_upgrade();
    acpi_physical_address address = 0;
    u32 length = 0;
    if (ACPI_COMPARE_NAMESEG(existing_dsdt.signature, "DSDT")) {
        assert(acpi_table_initrd_override(&existing_dsdt, &address, &length) == AE_OK);
        if (address && accept_dsdt) {
            memcpy(initial_tables[0].signature.ascii, "DSDT", 4);
            initial_tables[0].flags = ACPI_TABLE_ORIGIN_INTERNAL_PHYSICAL;
            initial_tables[0].address = address;
        }
    }
    /* An offered override does not guarantee ACPICA installed it. */
    address = 0;
    if (getenv("TEST_EQUAL"))
        stock.oem_revision = 0x01000103;
    if (!getenv("TEST_NO_OVERRIDE"))
        assert(acpi_table_initrd_override(&stock, &address, &length) == AE_OK);
    assert(!!address == !!getenv("TEST_OFFER"));
    memcpy(initial_tables[1].signature.ascii, "PPTT", 4);
    initial_tables[1].flags = ACPI_TABLE_ORIGIN_INTERNAL_PHYSICAL;
    if (address && !getenv("TEST_DECLINE"))
        initial_tables[1].address = address;
    if (getenv("TEST_CONFLICT"))
        memcpy(initial_tables[2].signature.ascii, "MPAM", 4);
    acpi_table_initrd_scan();
    assert(installed_mpam == (size_t)!!getenv("TEST_MPAM"));
    assert(installed_pptt == (size_t)!!getenv("TEST_APPEND"));
    if (installed_xhci != (size_t)expect_xhci || installed_therm != (size_t)expect_therm) {
        fprintf(stderr, "entries: %d, verified: %d, pending address: %p, DSDT installed: %d, xhci: %zu, therm: %zu, installed: %zu\n",
                argc - 9, !!orion_replacement_dsdt, (void *)address, accept_dsdt,
                installed_xhci, installed_therm, installed_count);
        exit(1);
    }
    for (int i = 9; i < argc; ++i)
        free(__initramfs_start[i - 9].data);
    free(allocated);
    return 0;
}
