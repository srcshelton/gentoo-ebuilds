#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run the selected wrapper callbacks and driver-core ordering with bounded mocks."""
import argparse
import os
import re
import shlex
import subprocess
import tempfile
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("kernel_tree", type=Path)
args = parser.parse_args()
directory = args.kernel_tree / "drivers/usb/cdns3"
wrapper_path, = [path for path in (directory / "cdns3-sky1.c", directory / "cdnsp-sky1.c")
                 if path.is_file()]
wrapper = wrapper_path.read_text()
core = (args.kernel_tree / "drivers/base/core.c").read_text()

def function(source, signature):
    start = source.index(signature)
    return source[start: source.index("\n}", start) + 2]

assert "device_reorder_to_tail(consumer, NULL);" in core
shutdown = function(core, "void device_shutdown(void)")
assert shutdown.index("device_block_probing();") < shutdown.index("devices_kset->list.prev")
assert shutdown.index("list_del_init(&dev->kobj.entry);") < shutdown.index("dev->bus->shutdown(dev);")
assert shutdown.index("pm_runtime_get_noresume(dev);") < shutdown.index("dev->bus->shutdown(dev);")
text = r"""
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>

struct device;
struct device_link { struct device *consumer; int flags; };
struct list { struct device_link *item[2]; };
struct device {
	const void *driver;
	bool locked;
	struct device *child;
	struct { struct list consumers; } links;
};
struct cdnsp_sky1 {
	struct device *dev, *acpi_child;
	int *clks;
	bool clocks_enabled, sleep_clocks_disabled;
};
struct platform_device { struct device dev; struct cdnsp_sky1 *data; };

#define CIX_USB_CLK_NUM 4
#define list_for_each_entry(link, list, field) \
	for (int i = 0; i < 2 && ((link) = (list)->item[i]); i++)

static int observations, resets, gates, mutex_depth;
static bool reset_fails;
static struct device *order[3];
static int order_len, cdnsp_sky1_init_lock;

static bool device_trylock(struct device *dev)
{
	observations++;
	if (dev->locked)
		return false;
	dev->locked = true;
	return true;
}

static void device_unlock(struct device *dev)
{
	assert(dev->locked);
	dev->locked = false;
}

static int device_for_each_child(struct device *dev, void *data,
				 int (*fn)(struct device *, void *))
{
	return dev->child ? fn(dev->child, data) : 0;
}

static bool device_is_registered(struct device *dev) { return true; }
static bool device_pm_initialized(struct device *dev) { return false; }
static bool device_link_flag_is_sync_state_only(int flags) { return false; }
static void device_pm_move_last(struct device *dev) {}

static void devices_kset_move_last(struct device *dev)
{
	int index = 0;

	while (index < order_len && order[index] != dev)
		index++;
	assert(index < order_len);
	for (int i = index; i + 1 < order_len; i++)
		order[i] = order[i + 1];
	order[order_len - 1] = dev;
}

static struct cdnsp_sky1 *platform_get_drvdata(struct platform_device *dev) { return dev->data; }
static void mutex_lock(int *lock) { assert(!mutex_depth++); }
static void mutex_unlock(int *lock) { assert(mutex_depth-- == 1); }
static int cdnsp_sky1_assert_resets(struct cdnsp_sky1 *data)
{
	assert(mutex_depth == 1);
	resets++;
	return reset_fails ? -1 : 0;
}
static void clk_bulk_disable_unprepare(int count, int *clks)
{
	assert(mutex_depth == 1);
	assert(count == CIX_USB_CLK_NUM);
	gates++;
}
#define dev_err(...) ((void)0)

@SOURCE@

int main(void)
{
	struct platform_device wrapper = {0};
	struct device host = {.driver = "xhci"}, child = {.driver = "cdns"};
	struct cdnsp_sky1 data = { .dev = &wrapper.dev, .clocks_enabled = true };

	wrapper.data = &data;
	child.child = &host;
	order_len = 3;
#ifdef CONFIG_ACPI
	struct device_link link = {.consumer = &child};

	/* Controller and host may have registered before this supplier linked. */
	wrapper.dev.links.consumers.item[0] = &link;
	data.acpi_child = &child;
	order[0] = &child;
	order[1] = &host;
	order[2] = &wrapper.dev;
	device_reorder_to_tail(link.consumer, NULL);
#else
	/* DT population registers the controller after the wrapper. */
	wrapper.dev.child = &child;
	order[0] = &wrapper.dev;
	order[1] = &child;
	order[2] = &host;
	device_reorder_to_tail(&child, NULL);
#endif
	assert(order[2] == &host && order[1] == &child && order[0] == &wrapper.dev);

	/* Earlier callbacks can have halted the host while leaving it bound. */
	cdnsp_sky1_shutdown(&wrapper);
	assert(observations == 1 && resets == 0 && gates == 0 && data.clocks_enabled);
	assert(host.driver && child.driver && !mutex_depth);

	/* Do not gate if concurrent removal holds the child lock. */
	child.locked = true;
	cdnsp_sky1_shutdown(&wrapper);
	assert(observations == 2 && resets == 0 && gates == 0 && data.clocks_enabled);

	/* A completed unbind permits the existing supplier shutdown. */
	child.locked = false;
	child.driver = NULL;
	host.driver = NULL;
	reset_fails = true;
	cdnsp_sky1_shutdown(&wrapper);
	assert(observations == 3 && resets == 1 && gates == 0 && data.clocks_enabled);
	reset_fails = false;
	cdnsp_sky1_shutdown(&wrapper);
	assert(observations == 4 && resets == 2 && gates == 1 && !data.clocks_enabled);
	assert(!child.locked && !mutex_depth);

	/* Repeat after the clock stop. Existing wrapper state prevents a double gate. */
	cdnsp_sky1_shutdown(&wrapper);
	assert(resets == 3 && gates == 1);
}
"""
# Model only the list and PM plumbing. Use the actual device-core reordering
# function, wrapper stop, and wrapper eligibility/shutdown callbacks.
functions = [
    function(core, "static int device_reorder_to_tail("),
    function(wrapper, "static void cdnsp_sky1_hw_stop("),
    function(wrapper, "static int cdnsp_sky1_child_in_use("),
    function(wrapper, "static void cdnsp_sky1_shutdown("),
]
with tempfile.TemporaryDirectory() as directory:
    temp = Path(directory)
    source = temp / "case.c"
    source.write_text(text.replace("@SOURCE@", "\n\n".join(functions)))
    for profile, flags in (("DT", []), ("ACPI device link", ["-DCONFIG_ACPI"])):
        cc = shlex.split(os.environ.get("CC", "cc"))
        subprocess.run([*cc, "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter",
                        "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                        *flags, source, "-o", temp / "case"], check=True)
        subprocess.run([temp / "case"], check=True)
        print(f"{profile}: ordering, bound/contended child, recovered unbind and reset failure passed")


def test_child_data(tree):
    root = Path(tree) / "drivers/usb/cdns3"
    name = "cdnsp" if (root / "cdnsp-sky1.c").exists() else "cdns3"
    wrapper = (root / f"{name}-sky1.c").read_text()
    header = (root / f"{name}-sky1.h").read_text()
    core = (root / f"{name}-plat.c").read_text()
    assert ".name = CDNSP_SKY1_DRIVER_NAME," in wrapper
    assert "of_dev_auxdata" not in wrapper
    assert wrapper.index("platform_set_drvdata(pdev, data);") < wrapper.index(
        "of_platform_populate(dev->of_node, NULL, NULL, dev)")
    assert wrapper.count("of_platform_depopulate(dev);") == 2
    driver = re.search(r"^#define CDNSP_SKY1_DRIVER_NAME.*$", header, re.M)[0]
    helper = re.search(r"static int cdnsp_sky1_get_of_pdata\(.*?\n\}", core, re.S)[0]
    selection = re.search(r"cdns->pdata = dev_get_platdata\(dev\);.*?"
                          r"ret = cdnsp_sky1_get_of_pdata\(cdns\);.*?\n\t\}", core, re.S)[0]
    model = r"""
#include <assert.h>
#include <string.h>
#define IS_ENABLED(sym) enabled
#define OF_POPULATED 1
#define EPROBE_DEFER 517
#define dev_driver_string(d) ((d)->driver)
#define dev_get_platdata(d) ((d)->platform_data)
#define has_acpi_companion(d) ((d)->acpi)
#define dev_err_probe(d, e, s) (e)
#define of_device_is_compatible(n, id) (strcmp(n, id) == 0)
#define of_node_check_flag(n, f) populated
static int populated = 1, enabled = 1, reads, platform_bus_type;
struct cdns3_platform_data { int active; };
struct device {
    struct device *parent;
    const char *driver, *of_node;
    int *bus, acpi;
    void *platform_data, *driver_data;
};
struct cdnsp_sky1 { struct device *dev; struct cdns3_platform_data pdata; };
struct cdns { struct device *dev; struct cdns3_platform_data *pdata; };
static void *dev_get_drvdata(struct device *dev) { reads++; return dev->driver_data; }
""" + driver + "\n" + helper + r"""
static int probe(struct cdns *cdns)
{
    struct device *dev = cdns->dev;
    int ret;
""" + selection + r"""
    return 0;
}
int main(void)
{
    struct device parent = { .driver = CDNSP_SKY1_DRIVER_NAME, .bus = &platform_bus_type,
                             .of_node = "cix,sky1-usbssp" };
    struct cdnsp_sky1 wrapper = { .dev = &parent };
    struct device child = { .parent = &parent, .of_node = "cdns,usbssp" };
    struct cdns core = { .dev = &child };
    struct cdns3_platform_data separate;
    parent.driver_data = &wrapper;
    assert(probe(&core) == 0 && core.pdata == &wrapper.pdata);
    assert(!child.platform_data && reads == 1);
    parent.driver_data = NULL;
    assert(probe(&core) == -EPROBE_DEFER && !core.pdata);
    parent.driver_data = &wrapper;
    wrapper.dev = &child;
    assert(probe(&core) == -EPROBE_DEFER && !core.pdata);
    wrapper.dev = &parent;
    reads = 0;
    child.acpi = 1;
    assert(probe(&core) == -EPROBE_DEFER);
    child.platform_data = &separate;
    assert(probe(&core) == 0 && core.pdata == &separate);
    child.acpi = 0;
    assert(probe(&core) == 0 && core.pdata == &separate);
    child.platform_data = NULL;
    enabled = 0;
    assert(probe(&core) == 0 && !core.pdata);
    enabled = 1;
    populated = 0;
    assert(probe(&core) == 0 && !core.pdata);
    populated = 1;
    child.of_node = "cdns,usb3";
    assert(probe(&core) == 0 && !core.pdata);
    child.of_node = "cdns,usbssp";
    parent.of_node = "other";
    assert(probe(&core) == 0 && !core.pdata);
    parent.of_node = "cix,sky1-usbssp";
    parent.driver = "other";
    assert(probe(&core) == 0 && !core.pdata);
    parent.driver = CDNSP_SKY1_DRIVER_NAME;
    parent.bus = NULL;
    assert(probe(&core) == 0 && !core.pdata);
    child.parent = NULL;
    assert(probe(&core) == 0 && !core.pdata);
    assert(!reads && !child.platform_data);
}
"""
    with tempfile.TemporaryDirectory() as temp:
        exe = Path(temp) / "check"
        subprocess.run([*shlex.split(os.environ.get("CC", "cc")), "-std=c11", "-Wall", "-Wextra", "-Werror", "-x", "c",
                        "-", "-o", exe], text=True, input=model, check=True)
        subprocess.run([exe], check=True)
    print(tree, "Sky1 child data selection passed")


if "CDNSP_SKY1_DRIVER_NAME" in wrapper:
    test_child_data(args.kernel_tree)
