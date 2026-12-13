/* SPDX-License-Identifier: GPL-2.0-only */
/* Host ABI fixture for the pure EFI and SMBIOS policy in the prepared kernel. */
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>

#define _LINUX_EFI_H
#define __LINUX_UNALIGNED_H
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
typedef struct { u32 type, pad; u64 phys_addr, virt_addr, num_pages, attribute; } efi_memory_desc_t;
#define U64_MAX UINT64_MAX
#define IS_ALIGNED(n, a) (((n) & ((a) - 1)) == 0)
#define min(x, y) ((x) < (y) ? (x) : (y))
#define max(x, y) ((x) > (y) ? (x) : (y))
#define EFI_PAGE_SHIFT 12
#define EFI_PAGE_SIZE 4096
#define EFI_MEMORY_DESCRIPTOR_VERSION 1
#define EFI_MEMORY_WB 8
#define EFI_MEMORY_RP (1U << 13)
#define EFI_MEMORY_RO (1U << 17)
#define EFI_MEMORY_SP (1U << 18)
#define EFI_MEMORY_RUNTIME (1ULL << 63)
#define EFI_RESERVED_TYPE 0
#define EFI_LOADER_DATA 2
#define EFI_BOOT_SERVICES_DATA 4
#define EFI_RUNTIME_SERVICES_DATA 6
#define EFI_CONVENTIONAL_MEMORY 7
#define EFI_UNUSABLE_MEMORY 8
#define EFI_ACPI_RECLAIM_MEMORY 9
#define EFI_ACPI_MEMORY_NVS 10
static u16 get_unaligned_le16(const u8 *p) { return p[0] | (u16)p[1] << 8; }
static u32 get_unaligned_le32(const u8 *p) { return get_unaligned_le16(p) | (u32)get_unaligned_le16(p + 2) << 16; }
static u64 get_unaligned_le64(const u8 *p) { return get_unaligned_le32(p) | (u64)get_unaligned_le32(p + 4) << 32; }

#include <linux/soc/cix/cix_hifi5_smbios.h>

static int identity_with_records(const char *board, const char *version, unsigned int boards,
				 bool terminated, enum cix_hifi5_profile *profile)
{
	u8 dmi[160] = { 0, 6, 0, 0, 1, 2 };
	const u8 board_header[] = { 2, 6, 0, 0, 0, 1 };
	const u8 terminator[] = { 127, 4, 0, 0, 0, 0 };
	u8 *p = dmi + 6;
	size_t n = sizeof(CIX_BIOS_VENDOR);

	memcpy(p, CIX_BIOS_VENDOR, n);
	p += n;
	n = strlen(version) + 1;
	memcpy(p, version, n);
	p += n + 1;
	while (boards--) {
		memcpy(p, board_header, sizeof(board_header));
		p += sizeof(board_header);
		n = strlen(board) + 1;
		memcpy(p, board, n);
		p += n + 1;
	}
	if (terminated) {
		memcpy(p, terminator, sizeof(terminator));
		p += sizeof(terminator);
	}
	return cix_hifi5_smbios_match(dmi, p - dmi, profile);
}

static int identity(const char *board, const char *version, enum cix_hifi5_profile *profile)
{
	return identity_with_records(board, version, 1, true, profile);
}

static enum cix_hifi5_map classify(efi_memory_desc_t *map, unsigned int count,
				  enum cix_hifi5_profile profile)
{
	return cix_hifi5_classify_map(map, count * sizeof(*map), sizeof(*map),
				      EFI_MEMORY_DESCRIPTOR_VERSION, profile);
}

int main(void)
{
	const char *boards[] = { CIX_O6_BOARD, CIX_O6N_BOARD };
	const char *releases[] = { "1.3.0", "1.3.1", "1.3.2", "1.3.3", "1.3.3+fixes+experimental+mask80000040" };
	efi_memory_desc_t map[2] = { { .phys_addr = CIX_HIFI5_AUDIO_BASE, .attribute = EFI_MEMORY_WB } };
	enum cix_hifi5_profile profile;
	unsigned int b, v;

	for (b = 0; b < 2; b++) {
		for (v = 0; v < sizeof(releases) / sizeof(*releases); v++) {
			assert(identity(boards[b], releases[v], &profile) == (int)b + 1);
			assert(profile == CIX_HIFI5_NATIVE_13);
			map[0].type = EFI_RESERVED_TYPE;
			map[0].num_pages = 0x3200;
			assert(classify(map, 1, profile) == CIX_HIFI5_FIRMWARE);
			map[0].num_pages--;
			assert(classify(map, 1, profile) == CIX_HIFI5_CONFLICT);
			map[0].num_pages = 0x2200;
			map[1] = (efi_memory_desc_t){ .type = EFI_RESERVED_TYPE, .phys_addr = 0xd0000000, .num_pages = 0x1000 };
			assert(classify(map, 2, profile) == CIX_HIFI5_FIRMWARE);
			map[1].type = EFI_CONVENTIONAL_MEMORY;
			assert(classify(map, 2, profile) == CIX_HIFI5_CONFLICT);
			map[0].type = CIX_HIFI5_EFI_TYPE;
			assert(classify(map, 1, profile) == CIX_HIFI5_CONFLICT);
		}
		assert(identity(boards[b], "1.2.4", &profile) == (int)b + 1);
		assert(classify(map, 1, profile) == CIX_HIFI5_CLAIMED);
		assert(identity(boards[b], "1.2.4+fixes", &profile) == (int)b + 1);
		assert(classify(map, 1, profile) == CIX_HIFI5_CLAIMED);
		assert(identity(boards[b], "1.3.4", &profile) == -EOPNOTSUPP);
		assert(identity(boards[b], "1.3.3+unexpected", &profile) == -EOPNOTSUPP);
	}
	assert(identity("Other ARM64 board", "1.3.3", &profile) == 0);
	assert(identity(CIX_O6N_BOARD, "1.2.3", &profile) == -EOPNOTSUPP);
	assert(identity_with_records(CIX_O6_BOARD, "1.2.4", 2, true, &profile) == -ENODATA);
	assert(identity_with_records(CIX_O6_BOARD, "1.2.4", 1, false, &profile) == -ENODATA);

	/* Adjacent map entries cannot turn an untyped hole into a DSP owner. */
	assert(identity(CIX_O6_BOARD, "1.2.4", &profile) == 1);
	map[0] = (efi_memory_desc_t){ .type = EFI_CONVENTIONAL_MEMORY,
				     .phys_addr = CIX_HIFI5_AUDIO_BASE - EFI_PAGE_SIZE,
				     .num_pages = 1, .attribute = EFI_MEMORY_WB };
	map[1] = map[0];
	map[1].phys_addr = CIX_HIFI5_AUDIO_BASE + CIX_HIFI5_AUDIO_SIZE;
	assert(classify(map, 2, profile) == CIX_HIFI5_CONFLICT);

	map[0].num_pages = (CIX_HIFI5_AUDIO_SIZE >> EFI_PAGE_SHIFT) + 1;
	assert(classify(map, 2, profile) == CIX_HIFI5_CONVENTIONAL);
	map[0].type = EFI_LOADER_DATA;
	assert(classify(map, 2, profile) == CIX_HIFI5_CONFLICT);

	map[0].phys_addr = CIX_HIFI5_AUDIO_BASE;
	map[0].num_pages--;
	map[0].type = EFI_RESERVED_TYPE;
	assert(classify(map, 2, profile) == CIX_HIFI5_FIRMWARE);
	map[1] = map[0];
	assert(classify(map, 2, profile) == CIX_HIFI5_CONFLICT);
	map[0].attribute |= EFI_MEMORY_RO;
	assert(classify(map, 1, profile) == CIX_HIFI5_CONFLICT);

	assert(cix_hifi5_overlaps(CIX_HIFI5_AUDIO_BASE - 1, 2, CIX_HIFI5_AUDIO_SIZE));
	assert(!cix_hifi5_overlaps(CIX_HIFI5_AUDIO_BASE - 1, 1, CIX_HIFI5_AUDIO_SIZE));
	assert(!cix_hifi5_overlaps(CIX_HIFI5_AUDIO_BASE, 0, CIX_HIFI5_AUDIO_SIZE));
	assert(!cix_hifi5_overlaps(CIX_HIFI5_AUDIO_BASE + CIX_HIFI5_AUDIO_SIZE,
				  EFI_PAGE_SIZE, CIX_HIFI5_AUDIO_SIZE));
	return 0;
}
