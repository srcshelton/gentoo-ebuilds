#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check Sky1 sensor identification and the prepared ACPI-to-thermal read path."""

import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile


def function(source, signature):
    start = source.index(signature)
    return source[start:source.index("\n}", start) + 2]


MOCKS = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define U64_MAX UINT64_MAX
#define U32_MAX UINT32_MAX
#define ARRAY_SIZE(a) (sizeof(a) / sizeof(a[0]))
#define ACPI_FULL_PATHNAME 0
#define ACPI_THERMAL_MAX_ACTIVE 10
#define AE_NOT_FOUND 1
#define ACPI_FAILURE(err) ((err) != 0)
#define HZ 1000
#define jiffies_to_msecs(ms) (ms)
#define time_before_eq(a, b) ((a) <= (b))
#define msleep(ms) (jiffies += (ms))
#define acpi_handle_warn(...) ((void)0)
#define acpi_handle_info(...) ((void)0)
#define acpi_handle_debug(...) ((void)0)
#define acpi_handle_err(...) ((void)0)
#define str_has_prefix(s, p) (!strncmp(s, p, strlen(p)))
#define thermal_zone_device_priv(tz) ((tz)->priv)
#define IS_ERR_OR_NULL(tz) (!(tz))
#define guard(type) (void)
#define __thermal_zone_get_temp(tz, temp) (tz)->ops.get_temp((tz), (temp))
typedef const char *acpi_handle;
typedef int acpi_status;
struct acpi_buffer { size_t length; char *pointer; };
struct acpi_device { acpi_handle handle; };
struct thermal_zone_device {
    struct acpi_thermal *priv;
    struct { int (*get_temp)(struct thermal_zone_device *, int *); } ops;
};
struct acpi_thermal {
    struct acpi_device *device;
    struct thermal_zone_device *thermal_zone;
    unsigned long temp_dk, last_temp_dk, last_good_temp_dk, last_good_temp_jiffies;
    bool sky1_sensor, has_last_good_temp, invalid_temp_reported, orion_o6_ectz;
    int orion_o6_tmp_type, kelvin_offset;
};
static unsigned long jiffies;
static int requests, conversions, status;
static bool have_seng = true, have_rtmp;
static unsigned long long sample;

static int acpi_get_name(acpi_handle h, int type, struct acpi_buffer *buf)
{
    assert(type == ACPI_FULL_PATHNAME);
    if (strlen(h) >= buf->length)
        return -1;
    strcpy(buf->pointer, h);
    return 0;
}

static bool acpi_has_method(acpi_handle h, const char *name)
{
    if (!h)
        return !strcmp(name, "\\_SB.C2DK") || (have_seng && !strcmp(name, "\\_SB.PMMX.SENG"));
    return !strcmp(name, "_TMP") || (have_rtmp && !strcmp(name, "RTMP"));
}

static int match_string(const char * const *a, size_t count, const char *name)
{
    for (size_t i = 0; i < count; ++i)
        if (!strcmp(a[i], name))
            return i;
    return -EINVAL;
}

static acpi_status acpi_evaluate_integer(acpi_handle h, const char *method,
                                          void *args, unsigned long long *out)
{
    (void)h;
    (void)args;
    if (strcmp(method, "_TMP"))
        return AE_NOT_FOUND;
    ++requests;
    if (!status)
        *out = sample;
    return status;
}

static long deci_kelvin_to_millicelsius_with_offset(long dk, long offset)
{
    ++conversions;
    return dk * 100 - offset;
}
"""

CASES = r"""
int main(void)
{
    const char *names[] = { "TZVP", "TZGB", "TZGP", "TZBR", "TZD0", "TZD1", "TZCI",
                            "TZNP", "TZTR", "TZB0", "TZB1", "TZM0", "TZM1", "TZGT" };
    char path[32];
    struct acpi_device dev = { .handle = path };
    struct acpi_thermal tz = { .device = &dev, .kelvin_offset = 273200 };
    struct thermal_zone_device zone = { .priv = &tz, .ops.get_temp = thermal_get_temp };
    int temp;
    for (size_t i = 0; i < ARRAY_SIZE(names); ++i) {
        snprintf(path, sizeof(path), "\\_SB_.%s", names[i]);
        assert(acpi_thermal_is_sky1_sensor(&dev));
        have_seng = false;
        assert(!acpi_thermal_is_sky1_sensor(&dev));
        have_seng = true;
        tz.sky1_sensor = true;
        tz.thermal_zone = NULL;
        tz.temp_dk = tz.last_temp_dk = 0;
        requests = conversions = status = 0;
        sample = U64_MAX;
        acpi_thermal_aml_dependency_fix(&tz);
        assert(!requests);
        tz.thermal_zone = &zone;
        assert(!thermal_get_temp(&zone, &temp) && temp == THERMAL_TEMP_INVALID);
        assert(thermal_zone_get_temp(&zone, &temp) == -ENODATA);
        assert(requests == 2 && !conversions && !tz.temp_dk && !tz.has_last_good_temp);
        sample = 3112;
        assert(!thermal_zone_get_temp(&zone, &temp) && temp == 38000);
        assert(tz.temp_dk == 3112 && tz.last_temp_dk == 3112);
        sample = U64_MAX;
        assert(thermal_zone_get_temp(&zone, &temp) == -ENODATA);
        sample = U32_MAX;
        assert(thermal_zone_get_temp(&zone, &temp) == -ENODATA);
        status = AE_NOT_FOUND;
        assert(thermal_zone_get_temp(&zone, &temp) == -ENODATA);
        assert(tz.temp_dk == 3112 && requests == 6 && conversions == 1 && !jiffies);
        status = 0;
        sample = 3102;
        assert(!thermal_zone_get_temp(&zone, &temp) && temp == 37000);
        assert(tz.temp_dk == 3102 && tz.last_temp_dk == 3112);
    }
    dev.handle = "\\_SB_.SIBL.TZVP";
    assert(!acpi_thermal_is_sky1_sensor(&dev));
    dev.handle = "\\_SB_.ECTZ";
    assert(!acpi_thermal_is_sky1_sensor(&dev));
    dev.handle = "\\_SB_.TZN0";
    assert(!acpi_thermal_is_sky1_sensor(&dev));
    have_rtmp = true;
    assert(acpi_thermal_is_sky1_sensor(&dev));
    dev.handle = "\\_SB_.TZN1";
    assert(acpi_thermal_is_sky1_sensor(&dev));
    /* Registration publishes the zone before assigning tz.thermal_zone.
     * Even an early hwmon read must not see the probe bootstrap value. */
    tz.thermal_zone = NULL;
    tz.sky1_sensor = true;
    sample = U64_MAX;
#ifdef HAVE_NTC_RETRY
    tz.orion_o6_tmp_type = ACPI_THERMAL_ORION_O6_TMP_ONES;
#endif
    assert(thermal_zone_get_temp(&zone, &temp) == -ENODATA);
    tz.thermal_zone = &zone;
    sample = 3102;
    assert(!thermal_zone_get_temp(&zone, &temp) && temp == 37000);
    sample = U64_MAX;
#ifdef HAVE_NTC_RETRY
    unsigned long saved = tz.last_good_temp_jiffies;
    assert(!thermal_zone_get_temp(&zone, &temp) && temp == 37000);
    assert(tz.last_good_temp_jiffies == saved);
    jiffies += ACPI_THERMAL_ORION_O6_LKG_TIMEOUT;
#endif
    assert(thermal_zone_get_temp(&zone, &temp) == -ENODATA);
    tz.orion_o6_tmp_type = 0;
    dev.handle = "\\_SB_.TZ99";
    tz.sky1_sensor = acpi_thermal_is_sky1_sensor(&dev);
    assert(!tz.sky1_sensor);
    sample = 2732;
    assert(!thermal_zone_get_temp(&zone, &temp) && temp == 0);
    status = AE_NOT_FOUND;
    assert(thermal_zone_get_temp(&zone, &temp) == -ENODEV);
}
"""


def run(tree):
    acpi = (tree / "drivers/acpi/thermal.c").read_text()
    core = (tree / "drivers/thermal/thermal_core.c").read_text()
    helpers = (tree / "drivers/thermal/thermal_helpers.c").read_text()
    update = function(core, "void __thermal_zone_device_update(")
    assert update.index("temp <= THERMAL_TEMP_INVALID") < update.index("goto monitor;") < update.index("thermal_zone_handle_trips(")
    assert "if (!tz->sky1_sensor) {\n\t\tresult = acpi_thermal_get_temperature(tz);" in acpi
    code = [MOCKS, next(line for line in (tree / "include/linux/thermal.h").read_text().splitlines()
                        if line.startswith("#define THERMAL_TEMP_INVALID"))]
    code.extend(re.findall(r"^#define ACPI_THERMAL_ORION_O6_.*", acpi, re.M))
    if "enum acpi_thermal_orion_o6_tmp_type {" in acpi:
        code.append("#define HAVE_NTC_RETRY 1")
        code.append(function(acpi, "enum acpi_thermal_orion_o6_tmp_type {") + ";")
        paths = ("static bool acpi_thermal_orion_o6_tmp_invalid(", "static int acpi_thermal_retry_orion_o6_tmp(")
    else:
        paths = ("static void acpi_thermal_save_last_good_tmp(", "static bool acpi_thermal_last_good_tmp_fresh(",
                 "static int acpi_thermal_handle_orion_o6_ectz_zero(")
    code.extend(function(acpi, name) for name in (
        "static bool acpi_thermal_is_sky1_sensor(", "static int acpi_thermal_read_tmp(", *paths,
        "static int acpi_thermal_get_temperature(", "static int thermal_get_temp(",
        "static void acpi_thermal_aml_dependency_fix("))
    code.extend([function(helpers, "int thermal_zone_get_temp("), CASES])
    with tempfile.TemporaryDirectory() as temp:
        binary = Path(temp) / "reader"
        subprocess.run([*shlex.split(os.environ.get("CC", "cc")), "-Wall", "-Wextra", "-Werror",
                        "-Wno-unused-but-set-variable", "-fsanitize=address,undefined",
                        "-fno-sanitize-recover=all", "-x", "c", "-", "-o", binary],
                       input="\n".join(code), text=True, check=True)
        subprocess.run([binary], check=True)
    print(f"{tree}: Sky1 SCMI sensor samples, outage, recovery and scope passed")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("provide at least one prepared kernel tree")
    for filename in sys.argv[1:]:
        run(Path(filename))
