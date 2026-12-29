// SPDX-License-Identifier: GPL-2.0-only
/* Host-only DDR, FIFO and coherent allocation fixtures. No hardware access. */
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

typedef uint64_t u64, dma_addr_t, phys_addr_t;
typedef uint32_t u32, __le32;
typedef uint8_t u8;
#define U64_MAX UINT64_MAX
#define U32_MAX UINT32_MAX
#define DMA_MAPPING_ERROR U64_MAX
#define SZ_1M (1ULL << 20)
#define SZ_1G (1ULL << 30)
#define SZ_4K 4096
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define check_add_overflow __builtin_add_overflow
#define BIT(n) (1U << (n))
#define IS_ALIGNED(v, n) (!((v) % (n)))
#define ALIGN(v, n) (((v) + (n) - 1) / (n) * (n))
#define min(a, b) ((a) < (b) ? (a) : (b))
#define min_t(t, a, b) min(a, b)
#define max_t(t, a, b) ((a) > (b) ? (a) : (b))

struct bus_dma_region { u64 cpu_start, dma_start, size; };
struct reserved_mem { u64 base, size; };
struct device_node { struct reserved_mem pool; };
struct device {
	const struct bus_dma_region *dma_range_map;
	u64 bus_dma_limit;
	bool iommu, dma_mem;
	struct device_node *of_node;
	u32 pair[2];
	void *data;
	void (*release)(void *);
};
struct d350_dma_range { struct device *dev; struct bus_dma_region regions[2]; };
static int fail;
#define CONFIG_DMA_DECLARE_COHERENT 1
#define device_iommu_mapped(d) ((d)->iommu)
#define of_property_present(n, s) true
#define of_parse_phandle(n, s, i) (n)
#define of_reserved_mem_lookup(n) (&(n)->pool)
#define of_node_put(n) ((void)(n))
#define device_property_present(d, k) ((d)->pair[0] != 0)
#define device_property_count_u32(d, k) 2
#define device_property_read_u32_array(d, k, a, n) (memcpy(a, (d)->pair, sizeof(a)), 0)
#define dev_err_probe(d, r, ...) (r)
#define dev_dbg(...) ((void)0)
#define devm_kzalloc(d, n, f) (fail == 1 ? NULL : calloc(1, n))
static int devm_add_action_or_reset(struct device *d, void (*release)(void *), void *data)
{
	if (fail == 2) {
		release(data);
		free(data);
		return -ENOMEM;
	}
	d->data = data;
	d->release = release;
	return 0;
}

#define CMDLINK_WORDS_PER_ENTRY 16
#define CMDLINK_ENTRY_SIZE 64
struct d350 {
	u64 addr_mask;
	struct { u64 reg_cpu, reg_dma; } addr_xlat;
	struct device *dev;
	struct bus_dma_region audss_ram;
};
struct dma_chan { struct d350 *device; };
struct d350_chan { int vc; };
struct dma_async_tx_descriptor { int cookie; };
enum dma_transfer_direction { DMA_MEM_TO_DEV, DMA_DEV_TO_MEM };
struct d350_desc {
	struct dma_async_tx_descriptor vd;
	size_t cyclic, num_periods, period_len, dir, tsz, total_len, cmdlink_size;
	dma_addr_t cmdlink_dma;
	u32 *cmdlink_virt;
};
static int built;
static u64 handle;
static struct d350_chan ch;
#define to_d350_chan(c) (&ch)
#define to_d350(d) (d)
#define d350_slave_params(ch, dir, a, t) (*(a) = 0x20010000, *(t) = 2, 0)
#define size_mul(a, b) ((a) > SIZE_MAX / (b) ? SIZE_MAX : (a) * (b))
#define kzalloc(n, f) (fail == 1 ? NULL : calloc(1, n))
#define kzalloc_obj(o, f) kzalloc(sizeof(o), f)
#define kfree free
#define dma_alloc_coherent(d, n, a, f) ((void)(d), fail == 2 ? NULL : (*(a) = handle, malloc(n)))
#define dma_free_coherent(d, n, p, a) free(p)
#define d350_build_slave_command(d, c, cmd, src, dst, n, t, dir, first, cy, next) \
	((void)(cmd), (void)(src), (void)(dst), (void)(next), ++built == 3 && fail == 3 ? -EINVAL : 0)
#define vchan_tx_prep(c, v, f) ((void)(c), (v))

#define SNDRV_DMA_TYPE_DEV 1
#define BDL_SIZE 4096
#define CIX_HDA_STREAM_DMA_MIN_ALLOC 131072
#define WARN_ON(x) (x)
struct mem { u8 *area; u64 addr; size_t bytes; };
struct hdac_stream { struct mem bdl; __le32 *posbuf; int index; struct hdac_stream *next; };
struct hdac_bus { struct hdac_stream *stream_list; int dma_type; struct mem posbuf, rb; };
struct azx { struct hdac_bus bus; };
struct cix_ipbloq_hda { struct azx chip; struct mem stream_dma; struct bus_dma_region ram; };
#define list_for_each_entry(p, h, k) for (p = *(h); p; p = p->next)
#define azx_bus(x) (&(x)->bus)
#define snd_dma_alloc_pages(t, d, n, b) ((void)(t), fail ? -ENOMEM : \
	(*(b) = (struct mem){calloc(1, ALIGN(n, PAGE_SIZE)), handle, ALIGN(n, PAGE_SIZE)}, 0))
#define snd_dma_free_pages(b) free((b)->area)
#include "functions.h"

static void windows(void)
{
	struct bus_dma_region map[3] = {{0xc0000000, 0x30000000, 0xd0000000}};
	struct device d = { .dma_range_map = map, .bus_dma_limit = UINT32_MAX };
	struct bus_dma_region ram;
	struct device_node node = { .pool = {0xd0000000, 0x700000} };

	for (int dma1 = 1; dma1 >= 0; dma1--) {
		if (!dma1)
			map[0] = (struct bus_dma_region){0x90000000, 0, 0x80000000};
		for (fail = 2; fail >= 0; fail--) {
			assert(sky1_audss_setup(&d, dma1, &ram) == (fail ? -ENOMEM : 0));
			if (!fail) {
				assert(d.bus_dma_limit == 0x6fffffff && ram.size == SZ_1G);
				assert(translate_phys_to_dma(&d, 0xbfffffff) == DMA_MAPPING_ERROR);
				assert(translate_phys_to_dma(&d, 0xc0000000) == 0x30000000);
				assert(translate_phys_to_dma(&d, 0xf6000000) == 0x66000000);
				assert(translate_phys_to_dma(&d, UINT32_MAX) == 0x6fffffff);
				assert(translate_phys_to_dma(&d, 1ULL << 32) == DMA_MAPPING_ERROR);
				assert(translate_dma_to_phys(&d, 0x66000000) == 0xf6000000);
				d.release(d.data);
				free(d.data);
			}
			assert(d.dma_range_map == map && d.bus_dma_limit == UINT32_MAX);
		}
	}
	fail = 0;
	map[0] = (struct bus_dma_region){0x07010000, 0x20000000, SZ_1M};
	map[1] = (struct bus_dma_region){0xc0000000, 0x30000000, SZ_1G / 2};
	assert(sky1_audss_window(map, 0, false, &ram) == -EINVAL);
	assert(!sky1_audss_window(map, 0, true, &ram) && ram.size == SZ_1G / 2);
	assert(!sky1_audss_contains(&ram, 0x50000000, 1));
	assert(sky1_audss_contains(&ram, 0x4ffff000, 4096));
	assert(!sky1_audss_contains(&ram, 0x4ffff000, 4097));
	assert(!sky1_audss_window(map, 0x3fffffff, true, &ram) && ram.size == SZ_1G / 4);
	d.of_node = &node;
	assert(!sky1_audss_setup(&d, true, &ram));
	d.release(d.data);
	free(d.data);
	/* Legacy DT shares the full 14 MiB audio pool. */
	node.pool.size = 0xe00000;
	for (int dma1 = 0; dma1 <= 1; dma1++) {
		struct device legacy = { .of_node = &node };

		assert(!sky1_audss_setup(&legacy, dma1, &ram));
		assert(translate_phys_to_dma(&legacy, node.pool.base) == 0x40000000);
		assert(translate_phys_to_dma(&legacy, node.pool.base + node.pool.size - 1)
		       == 0x40dfffff);
		legacy.release(legacy.data);
		free(legacy.data);
	}
	node.pool.base = 0xdfff0000;
	assert(sky1_audss_setup(&d, true, &ram) == -ERANGE);
	map[1].size = U64_MAX;
	assert(sky1_audss_window(map, 0, true, &ram) == -EINVAL);
	map[1].size = 1;
	assert(sky1_audss_window(map, 0, true, &ram) == -ERANGE);
	map[1].size = 0;
	assert(sky1_audss_window(map, 0, true, &ram) == -ERANGE);
	d = (struct device){};
	assert(d350_configure_dma_range(&d, U32_MAX, &ram) == -EINVAL);
	d.pair[0] = 0xc0000000;
	d.pair[1] = 0x30000000;
	assert(!d350_configure_dma_range(&d, U32_MAX, &ram));
	assert(ram.size == SZ_1G && d.bus_dma_limit == 0x6fffffff);
	d.release(d.data);
	free(d.data);
	d.pair[0]++;
	assert(d350_configure_dma_range(&d, U32_MAX, &ram) == -EINVAL);
	d.iommu = true;
	assert(sky1_audss_setup(&d, false, &ram) == -EOPNOTSUPP);
	d.iommu = false;
	d.dma_mem = true;
	assert(sky1_audss_setup(&d, false, &ram) == -EOPNOTSUPP);
}

static void channels(void)
{
	struct d350 dm = {
		.addr_mask = UINT32_MAX, .addr_xlat = {0x07010000, 0x20000000},
		.audss_ram = {0xc0000000, 0x30000000, SZ_1G},
	};
	struct dma_chan chan = {&dm};
	struct dma_async_tx_descriptor *tx;
	u64 reg;

	assert(!d350_translate_reg_range(&dm, 0x07020000, 4, &reg) && reg == 0x20010000);
	assert(d350_translate_reg_range(&dm, 0x0700ffff, 1, &reg) == -ERANGE);
	assert(!d350_translate_reg_range(&dm, 0x0710fffc, 4, &reg) && reg == 0x200ffffc);
	assert(d350_translate_reg_range(&dm, 0x0710fffc, 5, &reg) == -ERANGE);
	assert(d350_translate_reg_range(&dm, 0x07110000, 4, &reg) == -ERANGE);
	assert(d350_validate_dma_range(&dm, 0x20010000, 4) == -ERANGE);
	assert(d350_validate_dma_range(&dm, 0x30000000, 0) == -EINVAL);
	assert(d350_validate_dma_range(&dm, U64_MAX, 2) == -ERANGE);
	assert(!d350_validate_dma_range(&dm, 0x6ffff000, 4096));
	assert(d350_validate_dma_range(&dm, 0x6ffff000, 4097) == -ERANGE);
	assert(d350_validate_dma_range(&dm, 0x2fffffff, 1) == -ERANGE);
	for (int dir = 0; dir < 2; dir++) {
		const u64 links[] = {0x66000000, 0x6fffff00, 0x6fffff40, 0x20000000,
				     0x30000001, DMA_MAPPING_ERROR};

		for (unsigned int i = 0; i < ARRAY_SIZE(links); i++) {
			handle = links[i];
			built = 0;
			tx = d350_prep_dma_cyclic(&chan, 0x32000000, 16384, 4096, dir, 0);
			assert(!!tx == (i < 2));
			if (tx) {
				struct d350_desc *desc = (void *)tx;

				assert(built == 4 && desc->cmdlink_size == 256);
				free(desc->cmdlink_virt);
				free(desc);
			} else {
				assert(!built);
			}
		}
		handle = 0x66000000;
		assert(!d350_prep_dma_cyclic(&chan, 0x6ffff000, 16384, 4096, dir, 0));
		for (fail = 1; fail <= 3; fail++) {
			built = 0;
			assert(!d350_prep_dma_cyclic(&chan, 0x32000000, 16384, 4096, dir, 0));
		}
		fail = 0;
	}
	dm.audss_ram.size = 0; /* FCH remains independent. */
	assert(!d350_validate_dma_range(&dm, 0x80000000, 4096));
	assert(d350_validate_dma_range(&dm, UINT32_MAX, 2) == -ERANGE);
}

static void streams(void)
{
	struct cix_ipbloq_hda h = { .ram = {0xc0000000, 0x30000000, SZ_1G} };
	struct hdac_bus *bus = &h.chip.bus;
	struct hdac_stream streams[30] = {};
	size_t size = ALIGN(31 * SZ_4K + PAGE_SIZE, PAGE_SIZE);

	for (int i = 0; i < 30; i++) {
		streams[i].index = i;
		streams[i].next = bus->stream_list;
		bus->stream_list = &streams[i];
	}

	fail = 1;
	assert(cix_ipbloq_hda_alloc_stream_pages(&h) == -ENOMEM);
	fail = 0;
	handle = 0x70000000 - size;
	assert(!cix_ipbloq_hda_alloc_stream_pages(&h));
	assert(h.stream_dma.bytes == size && bus->rb.addr == handle + 31 * SZ_4K);
	assert(bus->posbuf.addr == handle + 30 * SZ_4K && streams[0].bdl.addr == handle + 29 * SZ_4K);
	cix_ipbloq_hda_free_stream_pages(&h);
	handle += PAGE_SIZE;
	assert(cix_ipbloq_hda_alloc_stream_pages(&h) == -ERANGE);
	handle = DMA_MAPPING_ERROR;
	assert(cix_ipbloq_hda_alloc_stream_pages(&h) == -ERANGE);
	cix_ipbloq_hda_free_stream_pages(&h);
	assert(!h.stream_dma.area && !bus->rb.area && !bus->posbuf.area && !streams[0].bdl.area);
}

int main(void)
{
	windows();
	channels();
	streams();
	return 0;
}
