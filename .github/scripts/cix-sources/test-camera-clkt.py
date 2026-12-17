#!/usr/bin/env python3
"""Exercise the actual ACPI camera-link and clock ownership functions."""
import os
import pathlib
import re
import subprocess
import sys
import tempfile


if len(sys.argv) < 2:
    sys.exit(f'usage: {sys.argv[0]} PREPARED_KERNEL_TREE ...')

ROOTS = [pathlib.Path(arg) for arg in sys.argv[1:]]
BRIDGE = 'drivers/soc/cix/cix-acpi-resource-lookup.c'
SENSOR = 'drivers/media/platform/cix/armcb-isp/sensor/armcb_sensor.c'
I2C = 'drivers/i2c/i2c-core-acpi.c'
CORE = 'drivers/base/core.c'
SCAN = 'drivers/acpi/scan.c'


def function(source, name):
    start = re.search(rf'^.*\b{name}\([^;]*?\n\{{', source, re.M).start()
    end = source.index('\n}', start) + 2
    return source[start:end]


PROLOGUE = r'''
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define EPROBE_DEFER 517
#define ACPI_TYPE_INTEGER 1
#define ACPI_TYPE_STRING 2
#define ACPI_TYPE_PACKAGE 3
#define ACPI_TYPE_LOCAL_REFERENCE 4
#define CIX_CLKDEV_CON_ID_LEN 32
#define ACPI_ALLOCATE_BUFFER 0
#define AE_NOT_FOUND 1
#define AE_NO_MEMORY 2
#define AE_ERROR 3
#define ACPI_FAILURE(x) (x)
#define ACPI_FREE(x) assert(x == &object)
#define to_acpi_device(dev) ((struct acpi_device *)((char *)(dev) - offsetof(struct acpi_device, dev)))
#define IS_ERR_VALUE(x) ((uintptr_t)(x) >= (uintptr_t)-4095)
#define ACPI_COMPANION(dev) ((dev)->acpi)
#define __init
#define DL_FLAG_INFERRED 1U
#define DL_FLAG_SYNC_STATE_ONLY 2U
#define DL_FLAG_AUTOPROBE_CONSUMER 4U
#define DL_FLAG_PM_RUNTIME 8U
#define DL_FLAG_CYCLE 16U
#define FWLINK_FLAG_CYCLE 1U
#define guard(kind) mock_guard
#define IS_ERR(x) ((uintptr_t)(x) >= (uintptr_t)-4095)
#define PTR_ERR(x) ((int)(intptr_t)(x))
#define PTR_ERR_OR_ZERO(x) (IS_ERR(x) ? PTR_ERR(x) : 0)

typedef void *acpi_handle;
typedef int acpi_status;
struct acpi_buffer { int length; void *pointer; };
typedef uint8_t u8;
typedef uint32_t u32;
union acpi_object {
    int type;
    struct { int type; u32 count; union acpi_object *elements; } package;
    struct { int type; uint64_t value; } integer;
    struct { int type; char *pointer; u32 length; } string;
    struct { int type; acpi_handle handle; } reference;
};
struct fwnode_handle { struct acpi_device *owner; };
struct device { struct acpi_device *acpi; struct fwnode_handle *fwnode; } client;
struct acpi_device {
    struct { bool present; } status;
    const char *hid, *uid;
    acpi_handle handle;
    struct device dev;
    struct fwnode_handle fwnode;
    struct pnp_id_list { int dummy; } pnp;
    struct { struct { bool ignore_parent; } flags; } power;
    bool enumerated;
} first, second, supplier;
struct i2c_adapter { int dummy; } adapter;
struct i2c_board_info { int dummy; } info;
struct clk { int dummy; } valid_clock;
struct armcb_imgsens_subdev {
    struct device *pdev;
    struct { struct clk *mclk; } imgs_inst;
};

static union acpi_object fields[3], entry, object;
static bool has_package, missing_supplier;
static int refs, additions, clock_gets, clock_puts, devm_gets, action_error;
static int lookup_error, aml_error, link_error, log_errors;
static int fwnode_link_lock, consumer_visits, supplier_visits, callback_calls, registrations;
static bool supplier_physical, skip_client;
static u32 managed_flags;
static void fw_devlink_link_device(struct device *dev);
static inline u32 fw_devlink_get_flags(u8 flags);
bool fw_devlink_is_enabled(void);
static int release_count;
static bool pending_edge, releasing_supplier;
static struct clk *clock_result;
static void (*release_action)(void *);
static void *release_data;

static bool acpi_dev_hid_uid_match(struct acpi_device *adev, const char *hid,
                                  const char *uid)
{
    assert(uid);
    return !strcmp(adev->hid, hid) && !strcmp(adev->uid, uid);
}

static acpi_status acpi_get_handle(acpi_handle parent, const char *name,
                                   acpi_handle *handle)
{
    assert(parent == client.acpi->handle && !strcmp(name, "CLKT"));
    *handle = &object;
    return lookup_error ? lookup_error : (has_package ? 0 : AE_NOT_FOUND);
}

static acpi_status acpi_evaluate_object_typed(acpi_handle handle, const char *p,
                                              void *args, struct acpi_buffer *out,
                                              int type)
{
    assert(handle == &object && !p && !args && type == ACPI_TYPE_PACKAGE);
    out->pointer = &object;
    return aml_error;
}

static struct acpi_device *acpi_dev_get_first_match_dev(const char *hid,
                                                        const char *uid, int hr)
{
    assert(!strcmp(hid, "CIXHA010") && !uid && hr == -1);
    if (missing_supplier)
        return NULL;
    ++refs;
    return &supplier;
}

static void acpi_dev_put(struct acpi_device *adev)
{
    assert(adev == &supplier && refs == 1);
    --refs;
}

static void *acpi_fwnode_handle(struct acpi_device *adev)
{
    return &adev->fwnode;
}

static int fwnode_link_add(struct fwnode_handle *consumer, struct fwnode_handle *provide, int flags)
{
    assert(consumer == &client.acpi->fwnode && provide == &supplier.fwnode && refs == 1 && !flags);
    ++additions;
    if (!link_error)
        pending_edge = true;
    return link_error;
}

static void mock_guard(int *lock)
{
    assert(lock == &fwnode_link_lock);
}

static void fw_devlink_parse_fwtree(struct fwnode_handle *fwnode)
{
    assert(fwnode == client.fwnode || fwnode == &supplier.fwnode);
    ++callback_calls;
}

static void mock_convert_edge(void)
{
    if (pending_edge && supplier_physical) {
        pending_edge = false;
        managed_flags = fw_devlink_get_flags(0);
    }
}

static void __fw_devlink_link_to_consumers(struct device *dev)
{
    assert(dev == &client || dev == &supplier.dev);
    ++consumer_visits;
    if (dev == &supplier.dev)
        mock_convert_edge();
}

static void __fw_devlink_link_to_suppliers(struct device *dev, struct fwnode_handle *node)
{
    assert(node == dev->fwnode);
    ++supplier_visits;
    if (dev == &client)
        mock_convert_edge();
}

static bool acpi_quirk_skip_i2c_client_enumeration(struct acpi_device *adev)
{
    assert(adev == client.acpi);
    return skip_client;
}

static void acpi_device_set_enumerated(struct acpi_device *adev)
{
    assert(adev == client.acpi && adev->power.flags.ignore_parent);
    adev->enumerated = true;
}

static void *i2c_new_client_device(struct i2c_adapter *adap, struct i2c_board_info *arg)
{
    assert(adap == &adapter && arg == &info && client.acpi->enumerated);
    ++registrations;
    fw_devlink_link_device(&client);
    return &client;
}

static void mock_remove_client(void)
{
    managed_flags = 0;
    client.acpi->enumerated = false;
}

static void dev_warn(struct device *dev, const char *fmt, int ret)
{
    assert(dev == &client.acpi->dev && fmt && ret < 0);
    ++log_errors;
}

static struct clk *devm_clk_get_optional(struct device *dev, const char *name)
{
    assert(dev == &client && !strcmp(name, "mclk"));
    ++devm_gets;
    return clock_result;
}

static struct clk *clk_get_optional(struct device *dev, const char *name)
{
    assert(dev == &client.acpi->dev && !strcmp(name, "mclk"));
    ++clock_gets;
    return clock_result;
}

static void clk_put(struct clk *clk)
{
    assert(clk == &valid_clock);
    ++clock_puts;
}

static int devm_add_action_or_reset(struct device *dev, void (*action)(void *),
                                    void *data)
{
    assert(dev == &client && data == &valid_clock && !release_action);
    if (action_error)
        action(data);
    else {
        release_action = action;
        release_data = data;
    }
    return action_error;
}

static struct acpi_device *releasing_device(void)
{
    return releasing_supplier ? &supplier : client.acpi;
}

static void fwnode_links_purge(struct fwnode_handle *fwnode)
{
    assert(fwnode == &releasing_device()->fwnode);
    pending_edge = false;
}

static void acpi_free_properties(struct acpi_device *adev)
{
    assert(adev == releasing_device() && !pending_edge);
}

static void acpi_free_pnp_ids(struct pnp_id_list *pnp)
{
    assert(pnp == &releasing_device()->pnp && !pending_edge);
}

static void acpi_free_power_resources_lists(struct acpi_device *adev)
{
    assert(adev == releasing_device() && !pending_edge);
}

static void kfree(struct acpi_device *adev)
{
    assert(adev == releasing_device() && !pending_edge);
    ++release_count;
}

static void mock_unbind(void)
{
    assert(release_action);
    release_action(release_data);
    release_action = NULL;
    release_data = NULL;
}
'''

TEST = r'''
int main(void)
{
    struct armcb_imgsens_subdev sensor = { .pdev = &client };
    first.status.present = second.status.present = true;
    first.handle = &first;
    second.handle = &second;
    first.hid = second.hid = "CIXH3024";
    first.uid = "0";
    second.uid = "1";
    first.fwnode.owner = &first;
    second.fwnode.owner = &second;
    supplier.fwnode.owner = &supplier;
    supplier.dev.fwnode = &supplier.fwnode;
    fields[0].integer.type = ACPI_TYPE_INTEGER;
    fields[0].integer.value = 0x48;
    fields[1].string.type = ACPI_TYPE_STRING;
    fields[1].string.pointer = "mclk";
    fields[1].string.length = 4;
    fields[2].reference.type = ACPI_TYPE_LOCAL_REFERENCE;
    fields[2].reference.handle = first.handle;
    entry.package.type = ACPI_TYPE_PACKAGE;
    entry.package.count = 3;
    entry.package.elements = fields;
    object.package.type = ACPI_TYPE_PACKAGE;
    object.package.count = 1;
    object.package.elements = &entry;
    has_package = true;
    clock_result = &valid_clock;

    assert(armcb_imgsens_get_mclk(&sensor) == 0);
    assert(devm_gets == 1 && additions == 0 && clock_gets == 0);
    client.acpi = &first;
    client.fwnode = &first.fwnode;
    assert(cix_acpi_register_camera_clock(NULL) == 0);
    supplier.status.present = true;
    first.status.present = false;
    assert(cix_acpi_camera_mclk_present(&first) == 0);
    first.status.present = true;
    first.hid = "OTHER";
    assert(cix_acpi_camera_mclk_present(&first) == 0);
    first.hid = "CIXH3024";
    first.uid = "2";
    assert(cix_acpi_camera_mclk_present(&first) == 0);
    first.uid = "0";
    has_package = false;
    assert(cix_acpi_camera_mclk_present(&first) == 0);
    has_package = true;
    lookup_error = AE_ERROR;
    assert(cix_acpi_camera_mclk_present(&first) == -EINVAL);
    lookup_error = AE_NO_MEMORY;
    assert(cix_acpi_camera_mclk_present(&first) == -ENOMEM);
    lookup_error = 0;
    aml_error = AE_NO_MEMORY;
    assert(cix_acpi_camera_mclk_present(&first) == -ENOMEM);
    aml_error = AE_ERROR;
    assert(cix_acpi_camera_mclk_present(&first) == -EINVAL);
    aml_error = 0;
    fields[2].reference.handle = second.handle;
    assert(cix_acpi_camera_mclk_present(&first) == -EINVAL);
    fields[2].reference.handle = first.handle;
    fields[1].string.pointer = "hclk";
    assert(cix_acpi_camera_mclk_present(&first) == -EINVAL);
    fields[1].string.pointer = "mclk";
    fields[1].string.length = 3;
    assert(cix_acpi_camera_mclk_present(&first) == -EINVAL);
    fields[1].string.length = 4;
    fields[0].integer.value = (uint64_t)UINT_MAX + 1;
    assert(cix_acpi_camera_mclk_present(&first) == -EINVAL);
    fields[0].integer.value = 0x48;
    assert(additions == 0 && refs == 0);

    skip_client = true;
    i2c_acpi_register_device(&adapter, &first, &info);
    assert(!additions && !registrations && !first.enumerated);
    skip_client = false;
    missing_supplier = true;
    i2c_acpi_register_device(&adapter, &first, &info);
    assert(!additions && !registrations && !first.enumerated && log_errors == 1);
    missing_supplier = false;
    link_error = -ENOMEM;
    i2c_acpi_register_device(&adapter, &first, &info);
    assert(additions == 1 && !registrations && !first.enumerated && log_errors == 2);
    link_error = 0;

    assert(fw_devlink_get_flags(0) == FW_DEVLINK_FLAGS_RPM);
    i2c_acpi_register_device(&adapter, &first, &info);
    assert(additions == 2 && registrations == 1 && callback_calls == 1);
    assert(pending_edge && !managed_flags && !refs);
    supplier_physical = true;
    fw_devlink_link_device(&supplier.dev);
    assert(!pending_edge && managed_flags == FW_DEVLINK_FLAGS_RPM);

    mock_remove_client();
    i2c_acpi_register_device(&adapter, &first, &info);
    assert(additions == 3 && registrations == 2 && callback_calls == 3);
    assert(!pending_edge && managed_flags == FW_DEVLINK_FLAGS_RPM);

    mock_remove_client();
    assert(fw_devlink_setup("off") == 0);
    i2c_acpi_register_device(&adapter, &first, &info);
    assert(additions == 3 && registrations == 3 && callback_calls == 3);
    assert(!pending_edge && !managed_flags);

    mock_remove_client();
    assert(fw_devlink_setup("permissive") == 0);
    assert(fw_devlink_is_permissive());
    i2c_acpi_register_device(&adapter, &first, &info);
    assert(additions == 4 && registrations == 4 && callback_calls == 4);
    assert(!pending_edge && managed_flags == FW_DEVLINK_FLAGS_PERMISSIVE);
    assert(fw_devlink_setup("on") == 0);
    assert(fw_devlink_get_flags(0) == FW_DEVLINK_FLAGS_ON);
    assert(fw_devlink_setup("rpm") == 0);

    clock_result = NULL;
    assert(armcb_imgsens_get_mclk(&sensor) == -EPROBE_DEFER);
    clock_result = (struct clk *)(intptr_t)-EIO;
    assert(armcb_imgsens_get_mclk(&sensor) == -EIO);
    clock_result = &valid_clock;
    action_error = -ENOMEM;
    assert(armcb_imgsens_get_mclk(&sensor) == -ENOMEM && clock_puts == 1);
    action_error = 0;
    assert(armcb_imgsens_get_mclk(&sensor) == 0 && release_action && refs == 0);
    mock_unbind();
    assert(clock_puts == 2);
    assert(armcb_imgsens_get_mclk(&sensor) == 0 && release_action && refs == 0);
    mock_unbind();
    assert(clock_puts == 3);

    client.acpi = &second;
    client.fwnode = &second.fwnode;
    fields[0].integer.value = 0x4a;
    fields[2].reference.handle = second.handle;
    supplier_physical = false;
    i2c_acpi_register_device(&adapter, &second, &info);
    assert(additions == 5 && registrations == 5 && refs == 0);
    assert(armcb_imgsens_get_mclk(&sensor) == 0 && release_action && refs == 0);
    mock_unbind();
    assert(clock_puts == 4);
    has_package = false;
    clock_result = NULL;
    assert(armcb_imgsens_get_mclk(&sensor) == 0 && !release_action && refs == 0);
    assert(pending_edge);
    acpi_device_release(&second.dev);
    assert(!pending_edge && release_count == 1);
    has_package = true;
    assert(cix_acpi_register_camera_clock(&second) == 0 && pending_edge);
    releasing_supplier = true;
    acpi_device_release(&supplier.dev);
    assert(!pending_edge && release_count == 2);
    puts("camera CLKT validation, native fw_devlink modes, pending edge removal and clk ownership passed");
}
'''

for root in ROOTS:
    bridge = (root / BRIDGE).read_text()
    sensor = (root / SENSOR).read_text()
    i2c = (root / I2C).read_text()
    core = (root / CORE).read_text()
    scan = (root / SCAN).read_text()
    start = core.index('#define FW_DEVLINK_FLAGS_PERMISSIVE')
    end = core.index('static int __init fw_devlink_setup', start)
    flag_definitions = core[start:end]
    driver_core = [function(core, name) for name in (
        'fw_devlink_setup', 'fw_devlink_get_flags', 'fw_devlink_is_permissive', 'fw_devlink_is_enabled',
        'fw_devlink_link_device',
    )]
    functions = [function(bridge, name) for name in (
        'cix_clock_entry_valid', 'cix_acpi_camera_clk_entries',
        'cix_acpi_camera_mclk_present', 'cix_acpi_register_camera_clock',
    )] + [function(sensor, name) for name in (
        'armcb_imgsens_put_mclk', 'armcb_imgsens_get_acpi_mclk', 'armcb_imgsens_get_mclk',
    )] + [flag_definitions, *driver_core, function(i2c, 'i2c_acpi_register_device'),
          function(scan, 'acpi_device_release')]
    with tempfile.TemporaryDirectory() as tmp:
        work = pathlib.Path(tmp)
        source = work / 'test.c'
        binary = work / 'test'
        source.write_text('\n'.join([PROLOGUE, *functions, TEST]))
        subprocess.run([os.environ.get('CC', 'cc'), '-DCONFIG_ACPI', '-std=gnu11', '-Wall', '-Werror',
                        '-fsanitize=address,undefined', str(source), '-o', str(binary)], check=True)
        subprocess.run([str(binary)], check=True)
        active = '\tfwnode_links_purge(&acpi_dev->fwnode);'
        assert functions[-1].count(active) == 1
        functions[-1] = functions[-1].replace(active, '')
        source.write_text('\n'.join([PROLOGUE, *functions, TEST]))
        subprocess.run([os.environ.get('CC', 'cc'), '-DCONFIG_ACPI', '-std=gnu11', '-Wall', '-Werror',
                        '-Wno-unused-function', '-fsanitize=address,undefined',
                        str(source), '-o', str(binary)], check=True)
        failure = subprocess.run([str(binary)], capture_output=True)
        assert failure.returncode != 0 and b'!pending_edge' in failure.stderr
        print('negative control reproduced pending edge at ACPI device free', flush=True)
