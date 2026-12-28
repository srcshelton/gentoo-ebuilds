#!/usr/bin/env python3
"""Run the replayed EFI parser and ACPI archive selector with host fixtures."""

import hashlib
import os
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path


def function(source, name):
    match = re.search(rf"^[^\n]*\b{name}\([^;{{]*\)\s*\{{.*?^\}}", source, re.M | re.S)
    if match is None:
        raise ValueError(f"missing definition of {name}")
    return match[0]


FIXTURE = r"""
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define __init
#define __initdata
#define IS_ENABLED(option) (option)
#define ARRAY_SIZE(array) (sizeof(array) / sizeof((array)[0]))
#define EFI_GUID(a, b, c, ...) ((efi_guid_t){{ (a) & 255, ((a) >> 8) & 255, \
    ((a) >> 16) & 255, ((a) >> 24) & 255, (b) & 255, ((b) >> 8) & 255, \
    (c) & 255, ((c) >> 8) & 255, __VA_ARGS__ }})
#define CONFIG_X86 0
#define CONFIG_X86_32 0
#define CONFIG_BLK_DEV_INITRD 1
#define CONFIG_UNACCEPTED_MEMORY 0
#define CONFIG_EFI 1
#define U32_MAX UINT32_MAX
#define EFI_INVALID_TABLE_ADDR ULONG_MAX
#define EFI_64BIT 0
#define EFI_MEMMAP 1
#define EFI_CONFIG_TABLES 2
#define SZ_1K 1024U
#define PAGE_SIZE 4096UL
#define PAGE_MASK (~(PAGE_SIZE - 1))
#define ALIGN_DOWN(address, size) ((address) & ~((size) - 1))
#define min_t(type, a, b) ((type)(a) < (type)(b) ? (type)(a) : (type)(b))
#define struct_size(ptr, member, count) (sizeof(*(ptr)) + sizeof((ptr)->member[0]) * (count))
#define ACPI_TABLE_UPGRADE_PATH "kernel/firmware/acpi/"
#define NR_ACPI_INITRD_TABLES 64
#define ACPI_TABLE_UPGRADE_MAX_PHYS ULONG_MAX
#define MAP_CHUNK_SIZE PAGE_SIZE
#define LOCKDOWN_ACPI_TABLES 1
#define WARN_ON(condition) assert(!(condition))

typedef uint8_t u8;
typedef uint32_t u32;
typedef unsigned long phys_addr_t;
typedef struct { u8 bytes[16]; } efi_guid_t;
typedef struct { efi_guid_t guid; void *table; } efi_config_table_t;
typedef struct { efi_guid_t guid; uint64_t table; } efi_config_table_64_t;
typedef struct { efi_guid_t guid; u32 table; } efi_config_table_32_t;
typedef struct { int unused; } efi_config_table_type_t;
typedef struct { unsigned int runtime_services_supported; } efi_rt_properties_table_t;
struct linux_efi_random_seed { u32 size; u8 bits[]; };
struct linux_efi_memreserve {
    int size, count;
    unsigned long next;
    struct { unsigned long base, size; } entry[];
};
struct linux_efi_initrd { unsigned long base, size; };
struct efi_unaccepted_memory { int version; };
static struct {
    unsigned long flags, unaccepted, mem_reserve;
    unsigned int runtime_supported_mask;
} efi = { .unaccepted = EFI_INVALID_TABLE_ADDR, .mem_reserve = EFI_INVALID_TABLE_ADDR };
static unsigned long efi_rng_seed = EFI_INVALID_TABLE_ADDR;
static unsigned long mem_reserve = EFI_INVALID_TABLE_ADDR;
static unsigned long rt_prop = EFI_INVALID_TABLE_ADDR;
static unsigned long initrd = EFI_INVALID_TABLE_ADDR;
static unsigned long phys_initrd_start, phys_initrd_size;
static const efi_config_table_type_t common_tables[1];
#define efi_enabled(bit) ((efi.flags >> (bit)) & 1)
#define set_bit(bit, value) (*(value) |= 1UL << (bit))
static unsigned int ordinary_efi_entries;
#define match_config_table(guid, table, types) \
    ((void)(guid), (void)(table), (void)(types), ordinary_efi_entries++, false)
#define add_bootloader_randomness(...) ((void)0)
#define memzero_explicit(...) ((void)0)
#define efi_memattr_init() ((void)0)
#define efi_tpm_eventlog_init() ((void)0)
#define memblock_reserve(...) ((void)0)
#define atomic_read(value) (*(value))
#define reserve_unaccepted(...) ((void)0)
#define efi_guidcmp(a, b) memcmp(&(a), &(b), sizeof(efi_guid_t))
#define pr_cont(...) ((void)0)
#define pr_err(...) ((void)0)
#define pr_notice(...) ((void)0)

struct acpi_table_header { char signature[4], oem_id[6], oem_table_id[8]; u32 length; };
struct cpio_data { void *data; size_t size; const char *name; };
static const char table_sigs[][4] = { "SSDT" };
static struct cpio_data acpi_initrd_files[NR_ACPI_INITRD_TABLES];
static struct acpi_table_header archive_tables[] = {
    { .signature = "SSDT", .oem_table_id = "FIRST", .length = sizeof(struct acpi_table_header) },
    { .signature = "SSDT", .oem_table_id = "SECOND", .length = sizeof(struct acpi_table_header) },
};
static char __initramfs_start[2], external_initrd[2];
static unsigned long __initramfs_size = sizeof(__initramfs_start);
static unsigned long initrd_start, initrd_end;
static unsigned char installed_table[sizeof(archive_tables)];
static unsigned long acpi_tables_addr, all_tables_size;
static bool acpi_table_upgrade_disabled, reject_native, saw_manual_off;
static unsigned int full_calls, supplemental_calls, archive_reads, table_allocations;
static unsigned int payload_hashes, payload_checks;
static const char *acpi_table_upgrade_exclude;
static unsigned long orion_replacement_dsdt;

#define ACPI_SIG_DSDT "DSDT"
#define ACPI_SIG_PPTT "PPTT"
#define ACPI_SIG_MADT "APIC"
#define ACPI_NAMESEG_SIZE 4
static unsigned long orion_replacement_pptt;
#define orion_packaged() (CONFIG_ACPI_TABLE_OVERRIDE_VIA_BUILTIN_INITRD && CONFIG_ACPI_CIX_ORION_PACKAGED_UPGRADE)
#define orion_filter_topology(count, ...) (count)
#define ACPI_COMPARE_NAMESEG(a, b) (memcmp(a, b, 4) == 0)
#define orion_rtc_payload_ok(t, s, seen) ((void)(seen), true)
#define orion_hash_payload(...) (payload_hashes++)
#define orion_verify_payload() (payload_checks++, true)
static void *first_archive;

#define pr_info(format, ...) (saw_manual_off |= strstr(format, "disabled by acpi_table_upgrade=off") != NULL)
#define pr_warn(...) ((void)0)
#define security_locked_down(...) false
#define acpi_table_checksum(...) 0
#define arch_reserve_mem_area(...) ((void)0)
#define kmemleak_ignore_phys(...) ((void)0)
#define early_memunmap(...) ((void)0)

static void *early_memremap(phys_addr_t address, unsigned long size)
{
    assert(address == PAGE_SIZE);
    assert(size <= sizeof(installed_table));
    return installed_table;
}

static unsigned long memblock_phys_alloc_range(unsigned long size, unsigned long align,
                                               unsigned long start, unsigned long end)
{
    assert(size == sizeof(archive_tables[0]) || size == sizeof(archive_tables));
    table_allocations++;
    return PAGE_SIZE;
}

static const char *acpi_cix_orion_full_upgrade_reject(const char **profile)
{
    full_calls++;
    *profile = "test profile";
    return reject_native ? "fixture rejected" : NULL;
}

static const char *acpi_cix_orion_supplemental_upgrade_reject(const char **profile)
{
    supplemental_calls++;
    *profile = "test supplemental";
    return reject_native ? "unsupported native tuple" : NULL;
}

static struct cpio_data find_cpio_data(const char *path, void *data, size_t size, long *offset)
{
    assert(strcmp(path, ACPI_TABLE_UPGRADE_PATH) == 0);
    static const char *const names[] = { "first.aml", "second.aml" };
    unsigned int index = archive_reads++;
    if (index == 0)
        first_archive = data;
    if (index < ARRAY_SIZE(archive_tables)) {
        assert(size > 0 && data == (char *)first_archive + index);
        *offset = 1;
        return (struct cpio_data){ &archive_tables[index], sizeof(archive_tables[index]), names[index] };
    }
    return (struct cpio_data){ 0 };
}
"""

CASES = r"""
/* UEFI wire bytes from the firmware contract, independent of EFI_GUID(). */
static const efi_guid_t marker_guid = {{
    0x04, 0xf1, 0xd4, 0xaf, 0x1c, 0xb3, 0x04, 0x42,
    0x9a, 0xb2, 0x64, 0xd0, 0x99, 0xec, 0x79, 0x28
}};
static unsigned char known_record[16] = { 1, 0, 0, 0, 16, 0, 0, 0, 1 };
static unsigned char unknown_record[16] = { 2, 0, 0, 0, 16, 0, 0, 0, 128 };
static unsigned char malformed_record[1];

static void check(bool matching_guid, void *record, bool off, bool reject, bool exclude_first)
{
    efi_config_table_t entries[] = {
        { .guid = marker_guid, .table = record },
        { .guid = marker_guid, .table = (void *)1 },
    };
    /* A one-byte mismatch follows the possible marker to check latch persistence. */
    entries[1].guid.bytes[15] ^= 1;
    if (!matching_guid)
        entries[0].guid.bytes[0] ^= 1;

    initrd_start = (uintptr_t)external_initrd;
    initrd_end = initrd_start + sizeof(external_initrd);
    first_archive = NULL;
    all_tables_size = acpi_tables_addr = 0;
    full_calls = supplemental_calls = archive_reads = table_allocations = 0;
    payload_hashes = payload_checks = 0;
    reject_native = reject;
    acpi_table_upgrade_exclude = exclude_first ? "/kernel/firmware/acpi/first.aml" : "";
    saw_manual_off = false;
    efi_orion_builtin_acpi_veto = false;
    ordinary_efi_entries = 0;
    memset(installed_table, 0, sizeof(installed_table));

    bool recognized = matching_guid && CONFIG_ACPI_CIX_ORION_PACKAGED_UPGRADE;
    assert(efi_config_parse_tables(entries, ARRAY_SIZE(entries), NULL) == 0);
    assert(efi_enabled(EFI_CONFIG_TABLES));
    assert(ordinary_efi_entries == (recognized ? 1u : 2u));
    assert(acpi_table_upgrade_setup(off ? "off" : "on") == 0);
    acpi_table_upgrade();

    bool allowed = !off && !recognized;
    bool full = allowed && CONFIG_ACPI_TABLE_OVERRIDE_VIA_BUILTIN_INITRD &&
                CONFIG_ACPI_CIX_ORION_FULL_UPGRADE_GUARD;
    bool supplemental = allowed && CONFIG_ACPI_TABLE_OVERRIDE_VIA_BUILTIN_INITRD &&
                        CONFIG_ACPI_CIX_ORION_PACKAGED_UPGRADE && !full;
    bool admit = allowed && !((full || supplemental) && reject);
    assert(saw_manual_off == off);
    assert(full_calls == (unsigned int)full && supplemental_calls == (unsigned int)supplemental);
    assert(table_allocations == (unsigned int)admit);
    assert(payload_hashes == (admit && full ? ARRAY_SIZE(archive_tables) : 0));
    assert(payload_checks == (unsigned int)(admit && full));
    assert(archive_reads == (admit ? ARRAY_SIZE(archive_tables) + 1 : 0));
    if (admit) {
        size_t first = exclude_first ? 1 : 0;
        size_t expected = (ARRAY_SIZE(archive_tables) - first) * sizeof(archive_tables[0]);
        assert(first_archive == (CONFIG_ACPI_TABLE_OVERRIDE_VIA_BUILTIN_INITRD
                                ? __initramfs_start : external_initrd));
        assert(all_tables_size == expected);
        assert(memcmp(installed_table, &archive_tables[first], expected) == 0);
    } else {
        assert(first_archive == NULL && all_tables_size == 0 && acpi_tables_addr == 0);
    }
    assert(initrd_start == (uintptr_t)external_initrd);
    assert(initrd_end == initrd_start + sizeof(external_initrd));
}

int main(void)
{
    check(false, NULL, false, false, false);
    check(false, NULL, false, false, true);
    check(false, known_record, false, true, false);
    check(false, known_record, false, true, true);
    check(true, known_record, false, false, false);
    check(true, NULL, false, false, false);
    check(true, (void *)1, false, true, true);
    check(true, unknown_record, false, false, false);
    check(true, malformed_record, false, false, false);
    check(true, known_record, true, true, true);
    check(false, NULL, true, true, false);
    return 0;
}
"""


def definitions(source, name):
    macro = re.search(rf"^#define {name}\b(?:[^\n\\]|\\\n)*", source, re.M)
    if macro is None:
        raise ValueError(f"missing definition of {name}")
    return macro[0]


def main(tree):
    acpi = (tree / "drivers/acpi/tables.c").read_text()
    efi = (tree / "drivers/firmware/efi/efi.c").read_text()
    header = (tree / "include/linux/efi.h").read_text()
    latch = re.search(r"^bool\s+__initdata\s+efi_orion_builtin_acpi_veto;", efi, re.M)
    if latch is None:
        raise ValueError("missing EFI veto latch")
    marker_def = definitions(efi + "\n" + header, "EFI_ORION_BUILTIN_ACPI_VETO_GUID")
    test = "\n".join((FIXTURE, marker_def, latch[0], function(efi, "efi_config_parse_tables"),
                      function(acpi, "acpi_table_upgrade_setup"),
                      function(acpi, "acpi_table_upgrade_token_eq"),
                      function(acpi, "acpi_table_upgrade_token_matches"),
                      function(acpi, "acpi_table_upgrade_is_excluded"),
                      function(acpi, "acpi_table_upgrade"), CASES))

    profiles = {
        "Orion full": (1, 1, 1),
        "Orion supplemental": (1, 1, 0),
        "custom or mixed built-in": (1, 0, 0),
        "custom full built-in retaining full guard": (1, 0, 1),
        "external": (0, 0, 0),
    }
    options = (
        "CONFIG_ACPI_TABLE_OVERRIDE_VIA_BUILTIN_INITRD",
        "CONFIG_ACPI_CIX_ORION_PACKAGED_UPGRADE",
        "CONFIG_ACPI_CIX_ORION_FULL_UPGRADE_GUARD",
    )
    cc = shlex.split(os.environ.get("CC", "cc"))
    with tempfile.TemporaryDirectory(prefix="orion-acpi-veto-") as scratch:
        source = Path(scratch) / "test.c"
        binary = Path(scratch) / "test"
        source.write_text(test)
        for profile, values in profiles.items():
            flags = [f"-D{name}={value}" for name, value in zip(options, values)]
            subprocess.run([*cc, "-std=gnu11", "-Werror", "-Wno-trigraphs", *flags, source, "-o", binary], check=True)
            subprocess.run([binary], check=True, cwd=scratch)
            print(f"{tree.name}: {profile} passed", flush=True)


def check_loader(tree):
    """Exercise both override and append against the actual generated archives."""
    acpi = (tree / "drivers/acpi/tables.c").read_text()
    start = acpi.index("static u64 acpi_tables_addr;")
    end = acpi.index("\n#else", acpi.index("static void __init acpi_table_initrd_scan(void)", start))
    signatures = [line for path in sorted((tree / "include/acpi").glob("actbl*.h"))
                  for line in path.read_text().splitlines() if line.startswith("#define ACPI_SIG_")]
    with tempfile.TemporaryDirectory(prefix="orion-acpi-loader-") as scratch:
        tmp = Path(scratch)
        native = (tree / "drivers/acpi/cix-orion-acpi-guard.c").read_text()
        (tmp / "loader.h").write_text("\n".join([*signatures, acpi[start:end],
                                                  function(native, "orion_madt_matches"), ""]))
        binary = tmp / "loader"
        subprocess.run([*shlex.split(os.environ.get("CC", "cc")), "-std=gnu11", "-Werror",
                        "-Wno-trigraphs", "-Wno-deprecated-declarations", "-I", tmp, "-I", tree / "drivers/acpi",
                        Path(__file__).with_name("test-orion-acpi-loader.c"), "-lcrypto", "-o", binary],
                       check=True)
        count = 0
        for profile, (board, family) in enumerate((("o6", "1.2"), ("o6", "1.3"),
                                                   ("o6n", "1.2"), ("o6n", "1.3")), 1):
            root = tree / "cix-acpi-table-upgrade" / board / family
            for full in (False, True):
                base = root / ("initramfs-dsdt" if full else "initramfs") / "kernel/firmware/acpi"
                files = sorted(base.glob("*.aml"))
                paired = "ACPI_SIG_MPAM" in acpi[start:acpi.index("#define ACPI_HEADER_SIZE", start)]
                if not (base / "PPTT.aml").is_file() or (base / "MPAM.aml").is_file() != paired:
                    raise ValueError(f"missing or incompatible CPU tables under {base}")

                def run(*flags, tables=files, builtin=True, equal=False, accept=True, reject=False,
                        xhci=full, therm=board == "o6", exclude="-", offer=True, mpam=paired):
                    nonlocal count
                    env = {k: v for k, v in os.environ.items() if not k.startswith("TEST_")}
                    for enabled, name in ((offer, "OFFER"), (mpam, "MPAM")):
                        if enabled:
                            env["TEST_" + name] = "1"
                    env.update({"TEST_" + k: "1" for k in flags})
                    options = (profile if full and builtin else 0, builtin, equal, accept, reject, xhci, therm)
                    subprocess.run([binary, *map(str, map(int, options)), exclude, *tables],
                                   env=env, check=True)
                    count += 1

                run()
                run(tables=files[::-1])
                for flag in ("DECLINE", "CONFLICT"):
                    run(flag, mpam=False)
                for flag in ("BAD_NATIVE", "EQUAL", "NO_OVERRIDE"):
                    run(flag, offer=False, mpam=False)
                run(exclude="PPTT.aml", offer=False, mpam=False)
                run(exclude="MPAM.aml", mpam=False)
                blocked = dict(offer=False, mpam=False, xhci=False, therm=False)
                run(exclude="off", **blocked)
                run(reject=True, **blocked)
                run("LOCKDOWN", **blocked)
                run("VETO", **blocked)
                run("VETO", "NO_OVERRIDE", "APPEND", builtin=False, xhci=False, offer=False)
                for name in (["PPTT.aml", "MPAM.aml"] if paired else ["PPTT.aml"]):
                    original = base / name
                    altered = bytearray(original.read_bytes())
                    altered[-1] ^= 1
                    altered[9] = (altered[9] - sum(altered)) % 256
                    (tmp / name).write_bytes(altered)
                    run(tables=[*files, original], offer=name != "PPTT.aml", mpam=False)
                    run(tables=[tmp / name if p == original else p for p in files],
                        offer=name != "PPTT.aml", mpam=False)
                if "orion_rtc_payload_ok" in acpi:
                    # Pin the complete ERTC AML from the reviewed 57a1efaa9b83
                    # firmware, including both critical sections, across profiles.
                    board_ssdt = base / f"ORION{board.upper()}.aml"
                    if not full:
                        assert not any(b"RVER" in p.read_bytes() for p in files)
                    else:
                        data = board_ssdt.read_bytes()
                        start = data.index(b"ERTC\x08_HID")
                        assert data[start-4:start] == b"\x5b\x82\x4a\x4f"
                        digest = hashlib.sha256(data[start:start + 1272]).hexdigest()
                        assert digest == "4795f89591db51584100df6438f29252fc25cc0215e9855f91d338b0aaa0f63f"
                        altered = bytearray(data)
                        altered[altered.index(b"RVER")] = ord("X")
                        altered[9] = (altered[9] - sum(altered)) % 256
                        wrong = tmp / board_ssdt.name
                        wrong.write_bytes(altered)
                        run(tables=[wrong if p == board_ssdt else p for p in files], **blocked)
                        run(tables=[*files, board_ssdt], **blocked)
                        run(exclude=board_ssdt.name)
                if full:
                    # Only changes to the DSDT or overlay body should disable xHCI.
                    for name in ("DSDT.aml", "S1XHCSCT.aml", "S1TZSNS.aml"):
                        original = base / name
                        altered = bytearray(original.read_bytes())
                        for position in (32, -1):
                            altered[position] ^= 1
                            altered[9] = (altered[9] - sum(altered)) % 256
                            (tmp / name).write_bytes(altered)
                            run(tables=[tmp / name if p == original else p for p in files],
                                xhci=position == 32 or name == "S1TZSNS.aml")
                    for name in ("DSDT.aml", "/kernel/firmware/acpi/DSDT.aml", "S1XHCSCT.aml"):
                        run(exclude=name, xhci=False)
                    run(equal=True, xhci=False)
                    run(accept=False, xhci=False)
                    run(tables=[p for p in files if p.name != "DSDT.aml"], xhci=False)
                    run(tables=files + [base / "S1XHCSCT.aml"], xhci=False)
                    run(tables=files + [base / "DSDT.aml"], xhci=False)
        print(f"{tree.name}: {count} packaged ACPI selection and recovery cases passed")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--archives":
        check_loader(Path(sys.argv[2]))
    elif len(sys.argv) == 2:
        main(Path(sys.argv[1]))
    else:
        raise SystemExit(f"Usage: {sys.argv[0]} [--archives] PREPARED_KERNEL_TREE")
