#!/usr/bin/env python3
"""Compile and exercise the actual ARM-CB sensor power handler from a prepared tree."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

SOURCE = Path("drivers/media/platform/cix/armcb-isp/sensor/armcb_sensor.c")

SUPPORT = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define TRUE true
#define FALSE false
#define IS_ERR(ptr) ((uintptr_t)(ptr) >= (uintptr_t)-4095)
#define dev_err(dev, ...) ((void)(dev))
#define dev_warn(dev, ...) ((void)(dev))

enum { IMGS_POWER_ENABLE, IMGS_POWER_REST, IMGS_POWER_MCLK, IMGS_POWER_PWDN,
       IMGS_POWER_AVDD, IMGS_POWER_DVDD, IMGS_POWER_VIO };
enum property { ABSENT, REFERENCE, MALFORMED, MULTIPLE };
#define ACPI_TYPE_ANY 0
#define ACPI_TYPE_PACKAGE 1
union acpi_object { int type; struct { int type; int count; } package; };
struct acpi_device { struct fwnode_handle *node; };
struct fwnode_handle { enum property props[2]; bool is_of; };
struct device { struct fwnode_handle fwnode; };

static int dev_err_probe(const struct device *dev, int err, const char *fmt, ...)
{
    (void)dev;
    (void)fmt;
    return err;
}

struct regulator { int votes, enables, disables, error; };
struct armcb_camera_inst { int *rst_gpio, *pwn_gpio, *mclk; };
struct armcb_imgsens_subdev {
    struct device *pdev;
    struct regulator *vsupply_0, *vsupply_1;
    struct armcb_camera_inst imgs_inst;
    bool power_on, mclk_on, acpi_supply_unavailable;
};
struct cmd_ahb_power_setting { int reg_addr, bit_mask, delay_us; };
struct cmd_buf {
    unsigned int cmd_cnt;
    struct { struct cmd_ahb_power_setting *ahb_power; } settings;
};

static unsigned int reads, ref_puts, gpio_updates, sleeps;
static int prop_index(const char *name)
{
    if (strcmp(name, "power0-supply") == 0)
        return 0;
    assert(strcmp(name, "power1-supply") == 0);
    return 1;
}
static struct acpi_device *to_acpi_device_node(struct fwnode_handle *node)
{
    static struct acpi_device adev;
    adev.node = node;
    return node->is_of ? NULL : &adev;
}
static int acpi_dev_get_property(struct acpi_device *adev, const char *name,
                                 int type, const union acpi_object **prop)
{
    static union acpi_object obj;
    enum property val = adev->node->props[prop_index(name)];
    assert(type == ACPI_TYPE_ANY);
    if (val == ABSENT)
        return -EINVAL;
    obj.package.type = val == MALFORMED ? 2 : ACPI_TYPE_PACKAGE;
    obj.package.count = val == MULTIPLE ? 2 : 1;
    *prop = &obj;
    return 0;
}
static struct fwnode_handle *dev_fwnode(struct device *dev) { return &dev->fwnode; }
static struct fwnode_handle *fwnode_find_reference(struct fwnode_handle *node,
                                                   const char *name, unsigned int i)
{
    assert(i == 0);
    if (node->props[prop_index(name)] != REFERENCE)
        return (void *)(intptr_t)-EINVAL;
    reads++;
    return node;
}
static void fwnode_handle_put(struct fwnode_handle *node) { assert(node); ref_puts++; }
static int regulator_enable(struct regulator *s)
{
    s->enables++;
    if (!s->error)
        s->votes++;
    return s->error;
}
static int regulator_disable(struct regulator *s)
{
    s->disables++;
    assert(s->votes > 0);
    s->votes--;
    return 0;
}
static void gpiod_set_value_cansleep(int *gpio, int val) { *gpio = val; gpio_updates++; }
static int clk_prepare_enable(int *clk) { ++*clk; return 0; }
static void clk_disable_unprepare(int *clk) { --*clk; }
static void fsleep(unsigned int usec) { assert(usec); sleeps++; }
"""

CHECKS = r"""
static void cache_supplies(struct armcb_imgsens_subdev *s)
{
    s->acpi_supply_unavailable =
        armcb_acpi_supply_unavailable(s->pdev, "power0-supply", s->vsupply_0) ||
        armcb_acpi_supply_unavailable(s->pdev, "power1-supply", s->vsupply_1);
}
static int power(struct armcb_imgsens_subdev *s, int on)
{
    struct cmd_ahb_power_setting p = { IMGS_POWER_ENABLE, on, 0 };
    struct cmd_buf cmd = { 1, { &p } };
    return armcb_imgsens_hw_apply(&cmd, s);
}
int main(void)
{
    unsigned int cases = 0;
    /* Both O6N partial resolutions, O6, malformed references and absent rails.
       Exercise both command directions from both initial vote states. */
    for (int is_of = 0; is_of <= 1; is_of++)
    for (int p0 = ABSENT; p0 <= MULTIPLE; p0++)
        for (int p1 = ABSENT; p1 <= MULTIPLE; p1++)
            for (int handles = 0; handles < 4; handles++)
                for (int initial = 0; initial <= 1; initial++)
                    for (int on = 0; on <= 1; on++) {
                        struct device d = { .fwnode = { .props = {p0, p1}, .is_of = is_of } };
                        struct regulator rails[2] = {};
                        struct armcb_imgsens_subdev s = {
                            .pdev = &d, .power_on = initial,
                            .vsupply_0 = handles & 1 ? &rails[0] : NULL,
                            .vsupply_1 = handles & 2 ? &rails[1] : NULL,
                        };
                        bool blocked = !is_of && (p0 >= MALFORMED || p1 >= MALFORMED ||
                            (p0 == REFERENCE && !(handles & 1)) ||
                            (p1 == REFERENCE && !(handles & 2)));
                        cache_supplies(&s);
                        for (int i = 0; i < 2; i++)
                            rails[i].votes = (handles & (1 << i)) && initial;
                        assert(power(&s, on) == (blocked ? -ENODEV : 0));
                        assert(s.power_on == (blocked ? initial : on));
                        for (int i = 0; i < 2; i++) {
                            bool handled = handles & (1 << i);
                            assert(rails[i].votes == (handled && s.power_on));
                            assert(rails[i].enables == (!blocked && handled && !initial && on));
                            assert(rails[i].disables == (!blocked && handled && initial && !on));
                        }
                        assert(reads == ref_puts);
                        cases++;
                    }

    struct device d = { .fwnode.props = {REFERENCE, REFERENCE} };
    struct regulator r0 = {}, r1 = { .error = -EIO };
    int rst = 0;
    struct armcb_imgsens_subdev s = {
        .pdev = &d, .vsupply_0 = &r0, .imgs_inst.rst_gpio = &rst,
    };
    struct cmd_ahb_power_setting seq[] = {
        { IMGS_POWER_REST, 1, 10 }, { IMGS_POWER_ENABLE, 1, 0 }
    };
    struct cmd_buf batch = { 2, { seq } };
    cache_supplies(&s);
    assert(armcb_imgsens_hw_apply(&batch, &s) == -ENODEV);
    assert(!rst && !gpio_updates && !sleeps && !r0.enables);
    batch.cmd_cnt = 1;
    assert(armcb_imgsens_hw_apply(&batch, &s) == 0);
    assert(rst && gpio_updates == 1 && sleeps == 1);
    for (int op = IMGS_POWER_AVDD; op <= IMGS_POWER_VIO; op++) {
        seq[0].reg_addr = op;
        assert(armcb_imgsens_hw_apply(&batch, &s) == -EOPNOTSUPP);
    }
    /* Existing enable-failure rollback and remove-time release remain available. */
    s.vsupply_1 = &r1;
    cache_supplies(&s);
    assert(power(&s, 1) == -EIO && !s.power_on && !r0.votes && !r1.votes);
    s.vsupply_1 = NULL;
    s.power_on = true;
    r0.votes = 1;
    assert(camera_common_powdn(&s) == 0 && !s.power_on && !r0.votes);
    assert(reads == ref_puts);
    printf("%u power transactions plus batch, rollback and cleanup passed\n", cases);
    return 0;
}
"""

def source_function(src, name):
    start = src.index(name)
    start = src.rfind("\n", 0, start) + 1
    end = src.index("\n}", start) + 2
    return src[start:end] + "\n"

def main(tree):
    src = (tree / SOURCE).read_text()
    names = ["camera_common_powen(", "camera_common_powdn(",
             "armcb_acpi_supply_unavailable(", "armcb_imgsens_hw_apply("]
    functions = "\n".join(source_function(src, name) for name in names if name in src)
    with tempfile.TemporaryDirectory() as tmp:
        input_path = Path(tmp) / "test.c"
        output_path = Path(tmp) / "test"
        input_path.write_text(SUPPORT + functions + CHECKS)
        subprocess.run([os.environ.get("CC", "cc"), "-std=gnu11", "-Wall", "-Wextra",
                        "-Werror", "-Wno-unused-function", str(input_path), "-o",
                        str(output_path)], check=True)
        subprocess.run([str(output_path)], check=True)

if __name__ == "__main__":
    main(Path(sys.argv[1]))
