#!/usr/bin/env python3
"""Fault-test RTS5453 and Cadence role and resume functions from a prepared CIX kernel tree.

The role state machine, role transitions, suspend marker reader and resume paths
are extracted from the selected stable stack. MMIO, PHY and PM calls are fixtures.
"""

import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile


def function(path: Path, name: str) -> str:
    source = path.read_text()
    match = re.search(rf"^(?:static )?(?:inline )?(?:int|bool|void|enum usb_role) "
                      rf"(?:__maybe_unused )?{name}\([^;]+?\)\n\{{.*?^\}}",
                      source, re.M | re.S)
    if not match:
        raise ValueError(f"{path}: missing function {name}")
    return match[0] + "\n"


FIXTURE = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <errno.h>

#define __maybe_unused
#define WARN_ON(x) (x)
#define BIT(x) (1u << (x))
#define READ_ONCE(x) (x)
#define mutex_lock(x) ((void)(x))
#define mutex_unlock(x) ((void)(x))
#define spin_lock_irqsave(lock, flags) ((void)(lock), (flags) = 0)
#define spin_unlock_irqrestore(lock, flags) ((void)(lock), (void)(flags))
#define RPM_TRANSPARENT 0x10
#define PMSG_AUTO_RESUME 1
#define PMSG_AUTO_SUSPEND 1
#define PMSG_IS_AUTO(msg) (msg)
#define dev_dbg(d, ...) ((void)(d))
#define dev_err(d, ...) ((void)(d), errors++)
#define CDNS_ROLE_STATE_INACTIVE 0
#define CDNS_ROLE_STATE_ACTIVE 1
#define CDNS3_CONTROLLER_V0 0
#define CDNS3_CONTROLLER_V1 1
#define CDNSP_CONTROLLER_V2 2
#define USB_DR_MODE_OTG 0
#define USB_DR_MODE_HOST 1
#define USB_DR_MODE_PERIPHERAL 2

enum usb_role { USB_ROLE_NONE, USB_ROLE_HOST, USB_ROLE_DEVICE };
typedef int pm_message_t;
struct cdns;
struct device { struct cdns *data; };
struct marker { uint32_t simulate; };
struct role_driver {
    int state;
    int (*start)(struct cdns *);
    void (*stop)(struct cdns *);
    int (*resume)(struct cdns *, bool);
};
struct cdns {
    struct device *dev;
    enum usb_role role;
    struct role_driver *roles[3];
    struct marker *otg_v0_regs, *otg_v1_regs, *otg_cdnsp_regs;
    bool no_drd, use_role_switch, phys_reinit_pending, in_lpm, wakeup_pending;
    int mutex, lock, version, dr_mode, wakeup_irq;
    void *usb2_phy, *usb3_phy;
};
static int target_error, fallback_error, mode_error, resume_error;
static int errors, marker_reads, marker_writes, role_starts, stops, resumes, active;
static int pm_refs, reinit, restores, phy_on, phy_off, leaves, rollbacks;
static bool role_saw_loss, change_marker_on_power_on;
static bool id_high, vbus_present, drop_signal, runtime_callback;
static int id_reads, vbus_reads, pm_gets, pm_error;
static bool system_pm_suspended;
static bool pm_runtime_active(struct device *dev) { return !runtime_callback && !system_pm_suspended; }
static bool device_may_wakeup(struct device *dev) { return false; }
static struct marker marker;

static uint32_t readl(uint32_t *value)
{
    marker_reads++;
    return *value;
}
static void writel(uint32_t value, uint32_t *address)
{
    marker_writes++;
    *address = value;
}
static struct cdns *dev_get_drvdata(struct device *dev) { return dev->data; }
static bool cdns_is_host(struct cdns *c) { return c->dr_mode == USB_DR_MODE_HOST; }
static bool cdns_is_device(struct cdns *c) { return c->dr_mode == USB_DR_MODE_PERIPHERAL; }
static int cdns_get_id(struct cdns *c) { id_reads++; return id_high; }
static int cdns_get_vbus(struct cdns *c)
{
    bool value = vbus_present;
    vbus_reads++;
    if (drop_signal) {
        id_high = true;
        vbus_present = false;
    }
    return value;
}
static int pm_runtime_get_active(struct device *dev, int flags)
{
    assert(!runtime_callback);
    assert(flags == RPM_TRANSPARENT);
    pm_gets++;
    if (pm_error)
        return pm_error;
    pm_refs++;
    return 0;
}
static void pm_runtime_put_sync(struct device *dev) { pm_refs--; }
static int cdns_drd_host_on(struct cdns *c) { return mode_error; }
static int cdns_drd_gadget_on(struct cdns *c) { return mode_error; }
static void cdns_set_active(struct cdns *c, int yes) { active++; }
static void enable_irq(int irq) {}
static int phy_exit(void *phy) { return 0; }
static int phy_init(void *phy) { reinit++; return 0; }
static int phy_power_on(struct cdns *c)
{
    phy_on++;
    if (change_marker_on_power_on)
        marker.simulate ^= 1;
    return 0;
}
static int phy_power_off(struct cdns *c) { phy_off++; return 0; }
static int phy_reinit(struct cdns *c) { reinit++; return 0; }
static int restore_platform(struct cdns *c) { restores++; return 0; }
static int set_platform_suspend(void *ptr, bool suspend, bool wake)
{
    if (suspend)
        rollbacks++;
    else
        leaves++;
    return 0;
}
#define cdns3_set_platform_suspend set_platform_suspend
#define cdnsp_set_platform_suspend set_platform_suspend
#define cdns3_restore_platform restore_platform
#define cdnsp_restore_platform restore_platform
#define cdns3_phys_reinit phy_reinit
#define cdnsp_phys_reinit phy_reinit
#define cdns3_phys_power_on phy_power_on
#define cdnsp_phys_power_on phy_power_on
#define set_phy_power_on phy_power_on
#define cdns3_phys_power_off phy_power_off
#define cdnsp_phys_power_off phy_power_off
#define set_phy_power_off phy_power_off
'''

CASES = r'''
static int role_start(struct cdns *c)
{
    /* Host child registration and gadget start can synchronously resume the parent. */
    assert(!runtime_callback);
    role_starts++;
    return c->role == USB_ROLE_NONE ? fallback_error : target_error;
}
static void role_stop(struct cdns *c) { stops++; }
static int role_resume(struct cdns *c, bool power_lost)
{
    resumes++;
    role_saw_loss = power_lost;
    return resume_error;
}
static struct device dev;
static struct cdns ctrl;
static struct role_driver roles[3];

static void setup(void)
{
    marker.simulate = 0;
    target_error = fallback_error = mode_error = resume_error = 0;
    marker_reads = marker_writes = role_starts = stops = resumes = active = errors = 0;
    pm_refs = reinit = restores = phy_on = phy_off = leaves = rollbacks = 0;
    role_saw_loss = change_marker_on_power_on = id_high = false;
    vbus_present = true;
    drop_signal = runtime_callback = system_pm_suspended = false;
    id_reads = vbus_reads = pm_gets = pm_error = 0;
    dev.data = &ctrl;
    ctrl = (struct cdns) {
        .dev = &dev, .version = CDNSP_CONTROLLER_V2, .in_lpm = true,
        .otg_v0_regs = &marker, .otg_v1_regs = &marker, .otg_cdnsp_regs = &marker
    };
    for (int i = 0; i < 3; i++) {
        roles[i] = (struct role_driver) {
            .start = role_start, .stop = role_stop, .resume = role_resume
        };
        ctrl.roles[i] = &roles[i];
    }
    roles[USB_ROLE_NONE].state = CDNS_ROLE_STATE_ACTIVE;
}

static void test_hw_role_switch(void)
{
    setup();
    ctrl.in_lpm = false;
    pm_error = -EIO;
    assert(cdns_hw_role_switch(&ctrl) == -EIO);
    assert(pm_gets == 1 && !pm_refs && !id_reads && !vbus_reads && !role_starts);

    pm_error = 0;
    assert(!cdns_hw_role_switch(&ctrl));
    assert(pm_gets == 2 && !pm_refs && ctrl.role == USB_ROLE_HOST && role_starts == 1);

    setup();
    assert(cdns_hw_role_switch(&ctrl) == -EHOSTDOWN);
    assert(pm_gets == 1 && !pm_refs && !id_reads && !vbus_reads);

    setup();
    ctrl.use_role_switch = true;
    assert(!cdns_hw_role_switch(&ctrl));
    assert(!pm_gets && !id_reads && !vbus_reads);
}

static void test_runtime(int (*suspend)(struct device *), int (*resume)(struct device *))
{
    setup();
    ctrl.in_lpm = false;
    runtime_callback = true;
    assert(suspend(&dev) == -EBUSY);
    assert(!ctrl.in_lpm && !rollbacks && !phy_off);
    assert(!resume(&dev));
    ctrl.in_lpm = true;
    assert(resume(&dev) == -EBUSY);
    assert(ctrl.in_lpm && !marker_reads && !marker_writes && !leaves && !pm_gets);

    for (int i = 0; i < 3; i++) {
        setup();
        ctrl.in_lpm = false;
        runtime_callback = true;
        ctrl.use_role_switch = i == 0;
        ctrl.dr_mode = i == 0 ? USB_DR_MODE_OTG :
                       (i == 1 ? USB_DR_MODE_HOST : USB_DR_MODE_PERIPHERAL);
        ctrl.role = i == 0 ? USB_ROLE_NONE :
                    (i == 1 ? USB_ROLE_HOST : USB_ROLE_DEVICE);
        roles[USB_ROLE_NONE].state = CDNS_ROLE_STATE_INACTIVE;
        roles[ctrl.role].state = CDNS_ROLE_STATE_ACTIVE;
        assert(!suspend(&dev) && ctrl.in_lpm);
        assert(!resume(&dev) && !ctrl.in_lpm);
        assert(!pm_gets && !role_starts && !id_reads && !vbus_reads);
        assert(resumes == 1 && role_saw_loss && marker_writes == 1);
    }
}

static void test_platform(int (*platform_resume)(struct device *, pm_message_t))
{
    setup();
    system_pm_suspended = true;
    assert(platform_resume(&dev, 0) == -EBUSY);
    assert(ctrl.in_lpm && !role_starts && !marker_writes);
    setup();
    drop_signal = true;
    assert(!platform_resume(&dev, 0));
    assert(id_reads == 1 && vbus_reads == 1 && !pm_gets);
    assert(ctrl.role == USB_ROLE_HOST && role_starts == 1 && marker_writes == 1);
    setup();
    roles[USB_ROLE_NONE].state = CDNS_ROLE_STATE_INACTIVE;
    id_high = true;
    vbus_present = false;
    assert(!platform_resume(&dev, 0));
    assert(roles[USB_ROLE_NONE].state == CDNS_ROLE_STATE_ACTIVE && role_starts == 1);
    assert(!resumes && marker_writes == 1);
    setup();
    target_error = -EIO;
    assert(platform_resume(&dev, 0) == -EIO);
    assert(ctrl.in_lpm && ctrl.role == USB_ROLE_NONE);
    assert(roles[USB_ROLE_NONE].state == CDNS_ROLE_STATE_ACTIVE);
    assert(roles[USB_ROLE_HOST].state == CDNS_ROLE_STATE_INACTIVE);
    assert(role_starts == 2 && stops == 1 && errors == 1 && !pm_refs);
    assert(!resumes && !active && rollbacks == 1 && phy_off == 1);
    assert(marker_reads == 1 && !marker_writes && !marker.simulate);
    target_error = 0;
    assert(!platform_resume(&dev, 0));
    assert(!ctrl.in_lpm && ctrl.role == USB_ROLE_HOST);
    assert(roles[USB_ROLE_HOST].state == CDNS_ROLE_STATE_ACTIVE);
    assert(marker_reads == 3 && marker_writes == 1 && marker.simulate == 1);

    setup();
    target_error = -EIO;
    fallback_error = -EBUSY;
    assert(platform_resume(&dev, 0) == -EIO);
    assert(ctrl.in_lpm && !pm_refs && errors == 2 && role_starts == 2);
    assert(roles[USB_ROLE_NONE].state == CDNS_ROLE_STATE_INACTIVE);
    assert(roles[USB_ROLE_HOST].state == CDNS_ROLE_STATE_INACTIVE);
    assert(marker_reads == 1 && !marker_writes && !marker.simulate);

    setup();
    ctrl.use_role_switch = true;
    change_marker_on_power_on = true;
    assert(!platform_resume(&dev, 0));
    assert(role_saw_loss && reinit > 0 && resumes == 1);
    assert(marker_reads == 2 && marker_writes == 1 && marker.simulate == 1);

    setup();
    ctrl.use_role_switch = true;
    marker.simulate = 1;
    change_marker_on_power_on = true;
    assert(!platform_resume(&dev, 0));
    assert(!role_saw_loss && !reinit && resumes == 1);
    assert(marker_reads == 1 && !marker_writes && !marker.simulate);

    setup();
    ctrl.use_role_switch = true;
    resume_error = -ENOSPC;
    assert(platform_resume(&dev, 0) == -ENOSPC);
    assert(ctrl.in_lpm && resumes == 1 && role_saw_loss && !active);
    assert(marker_reads == 1 && !marker_writes && !marker.simulate);

    setup();
    ctrl.use_role_switch = true;
    ctrl.role = USB_ROLE_DEVICE;
    mode_error = -ETIMEDOUT;
    assert(platform_resume(&dev, 0) == -ETIMEDOUT);
    assert(ctrl.in_lpm && !resumes && !active);
    assert(marker_reads == 1 && !marker_writes && !marker.simulate);

    setup();
    ctrl.in_lpm = false;
    assert(!platform_resume(&dev, 0));
    assert(!marker_reads && !phy_on && !leaves);
}
'''

PCI_CASES = r'''
    test_runtime(cdnsp_plat_runtime_suspend, cdnsp_plat_runtime_resume);
    test_platform(cdnsp_controller_resume);
    setup();
    ctrl.use_role_switch = true;
    ctrl.dev = NULL;
    assert(!cdnsp_pci_resume(&dev) && !marker_reads);
    ctrl.dev = &dev;
    assert(!cdnsp_pci_resume(&dev) && marker_reads == 2 && marker_writes == 1 && active == 1);
'''

NO_DRD_CASES = r'''
    setup();
    ctrl.no_drd = true;
    ctrl.dr_mode = USB_DR_MODE_PERIPHERAL;
    ctrl.role = USB_ROLE_DEVICE;
    ctrl.otg_v0_regs = NULL;
    ctrl.otg_v1_regs = NULL;
    ctrl.otg_cdnsp_regs = NULL;
    assert(!cdns3_controller_resume(&dev, 0));
    assert(!marker_reads && !marker_writes && !role_saw_loss);
'''

def compile_and_run(fixture: Path) -> None:
    compiler = shlex.split(os.environ.get("CC", "cc"))
    binary = fixture.with_suffix("")
    subprocess.run(
        [*compiler, "-std=gnu11", "-Wall", "-Wextra", "-Werror",
         "-Wno-unused-parameter", "-Wno-unused-function",
         "-fsanitize=address,undefined", str(fixture), "-o", str(binary)],
        check=True,
    )
    subprocess.run([binary], check=True)


def check_connectors() -> None:
    """Tie the two fixtures to the O6 supplemental and O6N full ACPI profiles."""
    tables = Path(__file__).resolve().parents[3] / "sys-kernel/cix-sources/files/acpi-table-upgrade"

    def alert_pin(block: str, sharing: str) -> None:
        block = re.sub(r"//[^\n]*", "", block)
        pattern = rf'GpioInt \(Level, ActiveLow, {sharing}, [^)]*GPI4"[^)]*\)\s*\{{\s*0x0008\s*\}}'
        assert re.search(pattern, block), f"expected {sharing} GPI4.8"

    shared = (tables / "o6/shared/ssdt/orion-o6-rts5453-shared-irq.asl").read_text()
    ports = shared.split(r"Scope (\_SB.I2C1.PD1")
    assert len(ports) == 3
    for index, port in enumerate(ports[1:]):
        assert port.startswith(f"{index})")
        assert f"I2cSerialBusV2 (0x003{index}," in port
        alert_pin(port, "Shared")

    for family in ("1.2", "1.3"):
        profile = tables / "o6" / family
        dsdt = (profile / "dsdt/DSDT.asl").read_text()
        ssdt = (profile / "ssdt-replacement/ORIONO6.asl").read_text()
        for port, pd_id in ((0, 0), (2, 1)):
            sub = dsdt.split(f"Device (SUB{port})", 1)[1]
            core = sub.split(f"Device (CUB{port})", 1)[1].split("Device (", 1)[0]
            pd = ssdt.split(f"Device (PD1{pd_id})", 1)[1].split("Device (", 1)[0]
            assert rf"\\_SB.SUB{port}.CUB{port}.EP00" in pd
            assert rf"\\_SB.I2C1.PD1{pd_id}.EP00" in core
            for ep in (0, 1):
                assert rf"\\_SB.UCP{port}.EP0{ep}" in pd
            for key, value in (("data-role", "host"), ("power-role", "source"),
                               ("try-power-role", "source")):
                assert re.search(rf'"{key}",\s*"{value}"', pd)
            if port == 2:
                assert '0x090F0000' in core and 'Name (_UID, 0x02)' in core
                assert re.search(r'"dr_mode",\s*"host"', core)
                assert '"usb-role-switch"' not in core
            else:
                assert re.search(r'"dr_mode",\s*"otg"', core)
                assert '"usb-role-switch"' in core

        profile = tables / "o6n" / family
        ssdt = (profile / "ssdt-replacement/ORIONO6N.asl").read_text()
        assert ssdt.count('Name (_HID, "CIXH200D")') == 1
        pd = ssdt.split("Device (PD10)", 1)[1].split("Device (", 1)[0]
        assert 'I2cSerialBusV2 (0x0051,' in pd and r'"\\_SB.I2C5"' in pd
        alert_pin(pd, "Exclusive")
        assert re.search(r'"data-role",\s*"host"', pd) and re.search(r'"power-role",\s*"source"', pd)
        assert r'"\\_SB.SUB0.CUB0.EP00"' in pd
        dsdt = (profile / "dsdt/DSDT.asl").read_text()
        cdns = dsdt.split("Device (CUB0)", 1)[1].split("Device (", 1)[0]
        assert r'"\\_SB.I2C5.PD10.EP00"' in cdns and '"usb-role-switch"' in cdns
        assert re.search(r'"dr_mode",\s*"otg"', cdns)


def test_pd(tree: Path, directory: Path) -> None:
    check_connectors()
    # Keep the driver's actual probe, IRQ, role, routing and teardown paths.
    for filename, driver, begin, end in (
        ("scan.inc", "soc/cix/cix-acpi-usb-scan.c", "static acpi_status sky1_usb_match_handle",
         "static const struct acpi_device_id sky1_usb_scan_ids"),
        ("rts.inc", "usb/typec/rts5453.c", "#define RTS5453_REG_CONTROL",
         "static const struct of_device_id rts5453_of_match"),
    ):
        source = (tree / "drivers" / driver).read_text()
        (directory / filename).write_text(source[source.index(begin):source.index(end)])
    fixture = directory / "test-rts5453.c"
    fixture.write_text(Path(__file__).with_name(fixture.name).read_text())
    compile_and_run(fixture)


def main(tree: Path, line: str) -> None:
    driver = tree / "drivers/usb/cdns3"

    source = FIXTURE + function(driver / "core.h", "cdns_hw_otg")
    source += "".join(
        function(driver / "core.c", name)
        for name in ("cdns_role_start", "cdns_role_stop",
                     "cdns_hw_role_state_machine", "cdns_switch_role", "cdns_hw_role_switch")
    )
    source += function(driver / "drd.c", "cdns_power_is_lost")
    source += function(driver / "core.c", "cdns_resume")
    platforms = ("cdns3", "cdnsp") if line == "6.18" else ("cdns3",)
    for platform in platforms:
        for suffix in ("controller_suspend", "controller_resume",
                       "plat_runtime_suspend", "plat_runtime_resume"):
            source += function(driver / f"{platform}-plat.c", f"{platform}_{suffix}")
    if line == "6.18":
        source += function(driver / "cdnsp-pci.c", "cdnsp_pci_resume")
    source += CASES
    source += "\nint main(void)\n{\n    test_hw_role_switch();\n"
    source += "    test_runtime(cdns3_plat_runtime_suspend, cdns3_plat_runtime_resume);\n"
    source += "    test_platform(cdns3_controller_resume);\n"
    source += PCI_CASES if line == "6.18" else NO_DRD_CASES
    source += "}\n"

    with tempfile.TemporaryDirectory() as temporary:
        fixture = Path(temporary) / "test-usb-resume.c"
        fixture.write_text(source)
        compile_and_run(fixture)
        test_pd(tree, Path(temporary))
    print(f"RTS5453 and Cadence role and resume tests passed for Linux {line}")


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[2] not in {"6.18", "7.4"}:
        raise SystemExit(f"Usage: {sys.argv[0]} PREPARED_KERNEL_TREE <6.18|7.4>")
    main(Path(sys.argv[1]), sys.argv[2])
