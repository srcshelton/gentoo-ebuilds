#!/usr/bin/env python3
"""Exercise the replayed Linlon ACPI admission and slave-probe code on a host.

ACPI namespace, component core, and MMIO operations are supplied by fixtures.
Run against a tree prepared by create-patched-kernel.sh.
"""

from pathlib import Path
import os
import re
import shlex
import subprocess
import sys
import tempfile


def function(source: str, name: str) -> str:
    match = re.search(rf"^(?:static )?(?:int|void)\s+{name}\(.*?^\}}", source, re.M | re.S)
    if not match:
        raise ValueError(f"missing function {name}")
    return match[0]


FIXTURE = r"""
#include <assert.h>
#include <ctype.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define EPROBE_DEFER 517
#define IS_ENABLED(x) 1
#define KERNEL_VERSION(a, b, c) (((a) << 16) | ((b) << 8) | (c))
#define LINUX_VERSION_CODE KERNEL_VERSION(6, 18, 0)
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((int)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define ACPI_FAILURE(status) ((status) != 0)
#define ACPI_STA_DEVICE_PRESENT 1
#define ACPI_STA_DEVICE_ENABLED 2
#define ACPI_ROOT_OBJECT NULL
#define GFP_KERNEL 0
#define DPM_FLAG_NO_DIRECT_COMPLETE 0
#define ACPI_COMPANION(dev) ((dev)->acpi)
#define dev_err_probe(dev, err, ...) (err)
#define dev_info(...) ((void)0)
#define DRM_DEV_ERROR(...) ((void)0)
#define kfree free

struct acpi_device;
struct device {
	struct acpi_device *acpi;
	void *drvdata;
	unsigned int refs;
	int create_error;
	bool exists, platform, ready, pm;
};
struct platform_device { struct device dev; };
struct acpi_device {
	struct device dev;
	struct acpi_device *parent, *handle;
	const char *name;
	unsigned int refs;
	unsigned long long sta;
	bool dpu, slave, enumerated, bad_sta;
	struct platform_device pdev;
};
typedef struct acpi_device *acpi_handle;
struct linlondp_dev { struct device *dev; bool enabled_by_gop; };
struct linlondp_kms_dev { int base; };
struct linlondp_cluster {
	struct linlondp_kms_dev *kms;
	struct linlondp_dev *mdevs[5];
	struct acpi_device *acpi_dpus[5];
	unsigned int n_mdevs;
};
struct component_ops {
	int (*bind)(struct device *, struct device *, void *);
	void (*unbind)(struct device *, struct device *, void *);
};
struct match_entry {
	void (*release)(struct device *, void *);
	int (*compare)(struct device *, void *);
	void *data;
};
struct component_match { unsigned int count; struct match_entry slots[8]; };

static struct acpi_device nodes[6], lncl;
static struct platform_device master;
static struct component_match match_store, *master_match;
static void *cluster_allocation;
static const char *paths;
static unsigned int binds, unbinds;
static int match_error, graph_error, attach_error;
static bool graph_ready, bound;
static const int linlondp_cluster_master_ops, platform_bus_type;

static void *devm_kzalloc(struct device *dev, size_t size, int flags)
{
	assert(!cluster_allocation);
	cluster_allocation = calloc(1, size);
	return cluster_allocation;
}

static int linlondp_cluster_bind(struct device *);
static void linlondp_cluster_unbind(struct device *);

static int acpi_bus_get_status_handle(acpi_handle h, unsigned long long *sta)
{
	*sta = h->sta;
	return h->bad_sta;
}
static struct acpi_device *acpi_get_acpi_dev(acpi_handle h)
{
	if (!h->enumerated)
		return NULL;
	h->refs++;
	return h;
}
static void acpi_put_acpi_dev(struct acpi_device *adev)
{
	assert(adev->refs);
	adev->refs--;
}
static bool acpi_dev_hid_uid_match(struct acpi_device *adev, const char *hid, void *uid)
{
	return adev->dpu;
}
static struct acpi_device *acpi_dev_parent(struct acpi_device *adev) { return adev->parent; }
static struct acpi_device *acpi_fwnode_handle(struct acpi_device *adev) { return adev; }
static bool fwnode_property_present(struct acpi_device *adev, const char *key) { return adev->slave; }
static bool dev_is_platform(struct device *dev) { return dev->platform; }
static const char *dev_name(struct device *dev) { return dev->acpi->name; }
static int driver_deferred_probe_check_state(struct device *dev) { return dev->create_error; }

static char *kstrdup(const char *original, int flags) { return strdup(original); }
static char *strim(char *s)
{
	while (isspace((unsigned char)*s))
		s++;
	char *end = s + strlen(s);
	while (end > s && isspace((unsigned char)end[-1]))
		*--end = '\0';
	return s;
}
static int acpi_get_handle(acpi_handle root, const char *path, acpi_handle *handle)
{
	for (unsigned int i = 0; i < ARRAY_SIZE(nodes); i++)
		if (!strcmp(nodes[i].name, path)) {
			*handle = &nodes[i];
			return 0;
		}
	return 1;
}
static int acpi_dev_for_each_child(struct acpi_device *adev,
				   int (*visit)(struct acpi_device *, void *), void *ctx)
{
	for (unsigned int i = 0; i < ARRAY_SIZE(nodes); i++)
		if (nodes[i].parent == adev) {
			int err = visit(&nodes[i], ctx);
			if (err)
				return err;
		}
	return 0;
}
static bool device_property_present(struct device *dev, const char *key) { return paths != NULL; }
static int device_property_read_string(struct device *dev, const char *key, const char **value)
{
	*value = paths;
	return paths ? 0 : -EINVAL;
}
static void component_match_add_release(struct device *dev, struct component_match **match,
					void (*release)(struct device *, void *),
					int (*compare)(struct device *, void *), void *data)
{
	if (match_error) {
		*match = ERR_PTR(match_error);
		return;
	}
	assert(match_store.count < ARRAY_SIZE(match_store.slots));
	match_store.slots[match_store.count++] = (struct match_entry){release, compare, data};
	*match = &match_store;
}
static int linlondp_dpu_add_graph_slaves(struct device *dev, struct component_match **match,
					struct acpi_device *adev)
{
	return graph_error;
}
static struct device *bus_find_device_by_acpi_dev(const int *bus, struct acpi_device *adev)
{
	struct device *dev = &adev->pdev.dev;
	if (!dev->exists)
		return NULL;
	dev->refs++;
	return dev;
}
static void put_device(struct device *dev)
{
	assert(dev->refs);
	dev->refs--;
}
static void *dev_get_drvdata(struct device *dev) { return dev->drvdata; }
static void dev_set_drvdata(struct device *dev, void *data)
{
	dev->drvdata = data;
}
static void dev_pm_set_driver_flags(struct device *dev, int flags) { }
static int try_bind(void)
{
	if (!master_match || bound || !graph_ready)
		return 0;
	for (unsigned int i = 0; i < master_match->count; i++) {
		struct match_entry *entry = &master_match->slots[i];
		bool ready = false;

		for (unsigned int j = 0; j < ARRAY_SIZE(nodes); j++) {
			struct device *dpu = &nodes[j].pdev.dev;
			if (dpu->ready && entry->compare(dpu, entry->data))
				ready = true;
		}
		if (!ready)
			return 0;
	}
	int ret = linlondp_cluster_bind(&master.dev);
	bound = !ret;
	return ret;
}
static int component_master_add_with_match(struct device *dev, const int *ops,
					   struct component_match *match)
{
	master_match = match;
	int ret = try_bind();
	if (ret)
		master_match = NULL;
	return ret;
}
static int component_add(struct device *dev, const struct component_ops *ops)
{
	assert(dev->pm && dev->drvdata);
	dev->ready = true;
	int ret = try_bind();
	if (ret)
		dev->ready = false;
	return ret;
}
static void component_del(struct device *dev, const struct component_ops *ops)
{
	assert(dev->pm && dev->drvdata && dev->ready);
	if (bound) {
		linlondp_cluster_unbind(&master.dev);
		bound = false;
	}
	dev->ready = false;
}
static struct linlondp_dev *linlondp_dev_create(struct device *dev)
{
	if (dev->create_error)
		return ERR_PTR(dev->create_error);
	struct linlondp_dev *mdev = malloc(sizeof(*mdev));
	assert(mdev);
	*mdev = (struct linlondp_dev){ .dev = dev };
	return mdev;
}
static void linlondp_dev_destroy(struct linlondp_dev *mdev)
{
	assert(!mdev->dev->ready && !mdev->dev->pm);
	free(mdev);
}
static void platform_set_drvdata(struct platform_device *pdev, void *data) { pdev->dev.drvdata = data; }
static void *platform_get_drvdata(struct platform_device *pdev) { return pdev->dev.drvdata; }
static bool has_acpi_companion(struct device *dev) { return dev->acpi != NULL; }
static bool pm_runtime_enabled(struct device *dev) { return dev->pm; }
static void pm_runtime_enable(struct device *dev) { assert(!dev->pm); dev->pm = true; }
static void pm_runtime_disable(struct device *dev) { assert(dev->pm); dev->pm = false; }
static void pm_runtime_idle(struct device *dev) { assert(dev->pm && dev->drvdata); }
static void pm_runtime_set_active(struct device *dev) { assert(dev->pm); }
static const bool enable_fb;
static void drm_client_setup(int *base, const void *options) { assert(false); }
static int aperture_remove_all_conflicting_devices(const char *driver) { return 0; }
static int linlondp_cluster_dpu_links_add(struct device *dev, struct linlondp_cluster *cl) { return 0; }
static void linlondp_cluster_dpu_links_del(struct linlondp_cluster *cl) { }
static struct linlondp_kms_dev *
linlondp_kms_attach_cluster(struct device *dev, struct linlondp_dev **mdevs, unsigned int count)
{
	static struct linlondp_kms_dev kms;
	const struct linlondp_cluster *cl = dev->drvdata;

	assert(count == master_match->count);
	for (unsigned int i = 0; i < count; i++) {
		assert(mdevs[i]->dev == &cl->acpi_dpus[i]->pdev.dev);
		assert(mdevs[i]->dev->pm && mdevs[i]->dev->ready);
	}
	if (attach_error)
		return ERR_PTR(attach_error);
	binds++;
	return &kms;
}
static void linlondp_kms_detach(struct linlondp_kms_dev *kms) { unbinds++; }
"""

CASES = r"""
static void setup(unsigned int enabled)
{
	static const char *const names[] = {"DPU0", "DPU1", "DPU2", "DPU3", "DPU4", "DPU5"};
	memset(nodes, 0, sizeof(nodes));
	for (unsigned int i = 0; i < ARRAY_SIZE(nodes); i++) {
		struct acpi_device *dpu = &nodes[i];
		dpu->sta = (enabled & (1U << i)) ? 15 : 0;
		dpu->dpu = dpu->slave = dpu->enumerated = true;
		dpu->dev.acpi = dpu->handle = dpu;
		dpu->name = names[i];
		dpu->pdev.dev.acpi = dpu;
		dpu->pdev.dev.platform = dpu->pdev.dev.exists = true;
	}
	master.dev.acpi = &lncl;
	master.dev.create_error = -EPROBE_DEFER;
	paths = "DPU0, DPU1 ,DPU2,DPU3,DPU4";
	match_error = graph_error = attach_error = 0;
	graph_ready = true;
	binds = unbinds = 0;
}
static void destroy(void)
{
	for (unsigned int i = 0; i < ARRAY_SIZE(nodes); i++)
		if (nodes[i].pdev.dev.ready)
			linlondp_dpu_slave_remove(&nodes[i].pdev);
	for (unsigned int i = 0; i < match_store.count; i++) {
		struct match_entry *entry = &match_store.slots[i];
		entry->release(&master.dev, entry->data);
	}
	for (unsigned int i = 0; i < ARRAY_SIZE(nodes); i++)
		assert(!nodes[i].refs && !nodes[i].pdev.dev.refs);
	free(cluster_allocation);
	cluster_allocation = NULL;
	master.dev.drvdata = NULL;
	master_match = NULL;
	match_store.count = 0;
	assert(!bound);
}
static void ready(unsigned int i)
{
	nodes[i].pdev.dev.exists = true;
	assert(!linlondp_dpu_slave_probe(&nodes[i].pdev));
}
int main(void)
{
	/* All availability masks, both DPU orders, and cluster-first/last. */
	for (unsigned int mask = 1; mask < 32; mask++)
		for (unsigned int order = 0; order < 4; order++) {
			setup(mask);
			if (order < 2)
				assert(!linlondp_cluster_probe_acpi(&master));
			unsigned int probed = 0;
			for (unsigned int step = 0; step < 5; step++) {
				unsigned int i = (order & 1) ? 4 - step : step;
				if (mask & (1U << i)) {
					ready(i);
					probed |= 1U << i;
				}
				assert(bound == (order < 2 && probed == mask));
			}
			if (order >= 2) {
				assert(!binds);
				assert(!linlondp_cluster_probe_acpi(&master));
			}
			assert(binds == 1 && bound);
			struct linlondp_cluster *cl = master.dev.drvdata;
			unsigned int member = 0;
			for (unsigned int i = 0; i < 5; i++)
				if (mask & (1U << i))
					assert(cl->acpi_dpus[member++] == &nodes[i]);
			assert(cl->n_mdevs == member);
			destroy();
		}

	/* No physical device at master probe, late display graph, rebind. */
	setup(5);
	nodes[1].enumerated = false;
	nodes[2].pdev.dev.exists = false;
	graph_ready = false;
	assert(!linlondp_cluster_probe_acpi(&master));
	ready(0);
	nodes[2].pdev.dev.create_error = -EPROBE_DEFER;
	assert(linlondp_dpu_slave_probe(&nodes[2].pdev) == -EPROBE_DEFER && !binds);
	nodes[2].pdev.dev.create_error = -EIO;
	assert(linlondp_dpu_slave_probe(&nodes[2].pdev) == -EIO && !binds);
	nodes[2].pdev.dev.create_error = 0;
	ready(2);
	assert(!binds);
	graph_ready = true;
	assert(!try_bind() && binds == 1);
	linlondp_dpu_slave_remove(&nodes[2].pdev);
	assert(!bound && unbinds == 1 && nodes[0].pdev.dev.pm);
	ready(2);
	assert(bound && binds == 2);
	destroy();

	setup(1);
	assert(!linlondp_cluster_probe_acpi(&master));
	attach_error = -EIO;
	assert(linlondp_dpu_slave_probe(&nodes[0].pdev) == -EIO);
	assert(!binds && !nodes[0].pdev.dev.pm && !nodes[0].pdev.dev.drvdata);
	destroy();

	setup(5);
	paths = NULL;
	nodes[0].parent = nodes[2].parent = &lncl;
	nodes[2].slave = false;
	nodes[1].parent = &lncl;
	nodes[1].dpu = false;
	assert(!linlondp_cluster_probe_acpi(&master));
	ready(2);
	assert(!binds);
	ready(0);
	assert(binds == 1);
	destroy();

	/* Fail before registration, including after partially building the list. */
	setup(1);
	nodes[0].sta = 1;
	assert(linlondp_cluster_probe_acpi(&master) == -ENODEV);
	destroy();
	setup(5);
	paths = "DPU0,MISSING,DPU2";
	assert(linlondp_cluster_probe_acpi(&master) == -EINVAL);
	destroy();
	setup(1);
	paths = "DPU0,DPU0";
	assert(linlondp_cluster_probe_acpi(&master) == -EINVAL);
	destroy();
	setup(63);
	paths = "DPU0,DPU1,DPU2,DPU3,DPU4,DPU5";
	assert(linlondp_cluster_probe_acpi(&master) == -EINVAL);
	destroy();
	setup(1);
	nodes[0].slave = false;
	assert(linlondp_cluster_probe_acpi(&master) == -EINVAL);
	destroy();
	setup(1);
	nodes[0].bad_sta = true;
	assert(linlondp_cluster_probe_acpi(&master) == -EIO);
	destroy();
	setup(1);
	nodes[0].enumerated = false;
	assert(linlondp_cluster_probe_acpi(&master) == -EPROBE_DEFER);
	destroy();
	setup(1);
	nodes[0].enumerated = false;
	master.dev.create_error = -ETIMEDOUT;
	assert(linlondp_cluster_probe_acpi(&master) == -ETIMEDOUT);
	destroy();
	setup(1);
	match_error = -ENOMEM;
	assert(linlondp_cluster_probe_acpi(&master) == -ENOMEM);
	destroy();
	setup(1);
	graph_error = -ENOMEM;
	assert(linlondp_cluster_probe_acpi(&master) == -ENOMEM);
	destroy();
	return 0;
}
"""


def main(tree: Path) -> None:
    display = tree / "drivers/gpu/drm/cix/linlon-dp"
    cluster = (display / "linlondp_cluster.c").read_text()
    driver = (display / "linlondp_drv.c").read_text()
    start = cluster.index("struct linlondp_cluster_acpi_ctx {")
    end = cluster.index("#endif /* CONFIG_ACPI */", start)
    ops_start = driver.index("static int linlondp_dpu_component_bind")
    slave_end = driver.index("static int linlondp_platform_probe", ops_start)
    driver_test = driver[ops_start:slave_end]
    fixture = (
        FIXTURE
        + "\n".join(
            function(cluster, name)
            for name in ("linlondp_cluster_get_acpi_mdevs",
                         "linlondp_cluster_bind", "linlondp_cluster_unbind")
        )
        + "\n"
        + cluster[start:end]
        + driver_test
        + CASES
    )
    with tempfile.TemporaryDirectory() as temporary:
        source = Path(temporary) / "test-linlondp.c"
        binary = source.with_suffix("")
        source.write_text(fixture)
        compiler = shlex.split(os.environ.get("CC", "cc"))
        subprocess.run(
            [*compiler, "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter",
             "-Wno-unused-function", "-fsanitize=address,undefined", str(source),
             "-o", str(binary)], check=True
        )
        subprocess.run([binary], check=True)
    print(f"Linlon ACPI component tests passed for {tree}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(f"Usage: {sys.argv[0]} PREPARED_KERNEL_TREE")
    main(Path(sys.argv[1]))
