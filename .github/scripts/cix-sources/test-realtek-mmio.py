#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the prepared PCI resource check and Realtek command handling."""

from pathlib import Path
import os
import re
import shlex
import subprocess
import sys
import tempfile


def function(source, signature):
    start = source.index(signature)
    return source[start:source.index("\n}", start) + 2]


def ordered(text, *steps):
    pos = 0
    for step in steps:
        pos = text.index(step, pos) + len(step)


MOCKS = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
typedef uint16_t u16;
#define PCI_COMMAND 4
#define PCI_COMMAND_IO 1
#define PCI_COMMAND_MEMORY 2
#define PCI_POSSIBLE_ERROR(value) ((value) == UINT16_MAX)
#define IORESOURCE_IO 0x100
#define IORESOURCE_MEM 0x200
#define IORESOURCE_UNSET 0x20000000
#define PCI_BRIDGE_RESOURCES 7
#define pci_err(dev, fmt, name, res) ((void)(name))
#define pci_info(...) ((void)0)
#define pci_resource_name(dev, i) "BAR"
#define pci_resource_is_optional(dev, i) false
#define pci_dev_for_each_resource(dev, r, i) \
    for (i = 0; i < 6 && (r = &(dev)->bar[i]); i++)
struct resource { unsigned flags; bool parent, busy; };
struct pci_dev {
    struct resource bar[6];
    u16 command;
    int reads, fail_read, writes;
    bool fail_write, sticky;
};
static int pci_request_region(struct pci_dev *p, int bar, const char *name)
{
    assert(name && bar == 2);
    if (p->bar[bar].busy)
        return -EBUSY;
    p->bar[bar].busy = true;
    return 0;
}
static void pci_release_region(struct pci_dev *p, int bar)
{
    assert(bar == 2 && p->bar[bar].busy);
    p->bar[bar].busy = false;
}
#define MODULENAME "r8126"
#define KBUILD_MODNAME "rtw89"
static int pci_read_config_word(struct pci_dev *p, int reg, u16 *value)
{
    assert(reg == PCI_COMMAND);
    *value = p->command;
    return ++p->reads == p->fail_read;
}
static int pci_write_config_word(struct pci_dev *p, int reg, u16 value)
{
    assert(reg == PCI_COMMAND);
    p->writes++;
    if (p->fail_write)
        return -EIO;
    if (!p->sticky)
        p->command = value;
    return 0;
}
"""

TESTS = r"""
static void probe(int (*check)(struct pci_dev *), int bar,
                  int (*claim)(struct pci_dev *), void (*release)(struct pci_dev *))
{
    const struct resource ports[] = {
        {0}, {IORESOURCE_IO | IORESOURCE_UNSET, false, false},
        {IORESOURCE_IO, false, false}, {IORESOURCE_IO, true, true},
        {IORESOURCE_IO, true, false},
    };
    assert(bar == 2);
    for (unsigned i = 0; i < sizeof(ports) / sizeof(*ports); i++) {
        for (int io = 0; io <= 1; io++) {
            struct pci_dev dev = { .command = 0x414 | io };
            dev.bar[0] = ports[i];
            dev.bar[bar] = (struct resource){ IORESOURCE_MEM, true, false };
            struct pci_dev old = dev;
            int all = pci_enable_resources(&old, 0x3f);
            if (i == 1 || i == 2)
                assert(all == -EINVAL);
            if (i == 3)
                assert(!all && old.bar[0].busy); /* all-region claim would fail */

            /* pci_enable_device_mem selects the memory resources only. */
            assert(!pci_enable_resources(&dev, 1 << bar));
            assert(dev.command == (0x416 | io));
            assert(!check(&dev) && dev.command == 0x416);
            assert(dev.writes == 1 + io);
            assert(!claim(&dev));
            assert(claim(&dev) == -EBUSY);
            release(&dev);
            assert(!dev.bar[bar].busy && dev.bar[0].busy == ports[i].busy);
            dev.command |= PCI_COMMAND_IO; /* simulated state restoration */
            assert(!check(&dev) && dev.command == 0x416);
            dev.bar[bar].parent = false;
            assert(pci_enable_resources(&dev, 1 << bar) == -EINVAL);
        }
    }
    struct pci_dev d = { .command = 3, .fail_read = 1 };
    assert(check(&d) && !d.writes);
    d = (struct pci_dev){ .command = 3, .fail_read = 2 };
    assert(check(&d) && d.writes == 1);
    d = (struct pci_dev){ .command = 3, .fail_write = true };
    assert(check(&d));
    d = (struct pci_dev){ .command = 3, .sticky = true };
    assert(check(&d));
    d = (struct pci_dev){ .command = UINT16_MAX };
    assert(check(&d) && !d.writes);
    d = (struct pci_dev){ .command = 0 };
    assert(check(&d) && !d.writes);
}
int main(void)
{
    probe(rtw89_pci_check_mmio, RTW89_PCI_BAR, wifi_claim, wifi_release);
    probe(rtl8126_check_mmio, R8126_MMIO_BAR, eth_claim, eth_release);
}
"""


def region_calls(source, name):
    request = re.search(r"pci_request_region\(pdev, [^;]+\);", source)[0]
    release = re.search(r"pci_release_region\(pdev, [^;]+\);", source)[0]
    return (f"static int {name}_claim(struct pci_dev *pdev) {{ return {request} }}\n"
            f"static void {name}_release(struct pci_dev *pdev) {{ {release} }}")


def main(root):
    wifi = root / "drivers/net/wireless/realtek/rtw89"
    eth = root / "drivers/net/ethernet/realtek/r8126"
    w = (wifi / "pci.c").read_text()
    e = (eth / "r8126_n.c").read_text()
    for source, bar in [(w, "RTW89_PCI_BAR"), (e, "R8126_MMIO_BAR")]:
        assert not re.search(r"\bpci_(enable_device|request_regions|release_regions)\(", source)
        assert source.count(f"pci_request_region(pdev, {bar},") == 1
        assert source.count(f"pci_release_region(pdev, {bar})") == 2
    ordered(w, "pci_enable_device_mem(", "rtw89_pci_check_mmio(pdev)",
            "pci_disable_device(", "pci_set_master(")
    ordered(w, "rtw89_pci_setup_mapping(", "pci_request_region(", "pci_iomap(pdev, RTW89_PCI_BAR",
            "pci_release_region(", "rtw89_pci_clear_mapping(", "pci_iounmap(", "pci_release_region(")
    for src, suffix in [(w, ""), ((wifi / "pci_be.c").read_text(), "_be")]:
        ordered(src, f"rtw89_pci_resume{suffix}(struct device", "rtw89_pci_check_mmio(", "rtw89_write32")
    ordered(w, "rtw89_pci_io_slot_reset(", "rtw89_pci_check_mmio(", "PCI_ERS_RESULT_DISCONNECT",
            "rtw89_ser_notify(")
    ordered(e, "rtl8126_release_board(", "iounmap(", "pci_release_region(", "rtl8126_init_board(",
            "pci_enable_device_mem(", "rtl8126_check_mmio(", "pci_request_region(",
            "ioremap(pci_resource_start(pdev, R8126_MMIO_BAR)", "goto err_out_free_res",
            "err_out_free_res:", "pci_release_region(", "pci_disable_device(")
    ordered(e, "rtl8126_resume(struct device", "pci_enable_device_mem(", "pci_restore_state(pdev);",
            "rtl8126_check_mmio(", "pci_disable_device(", "goto out_failed", "clear_bit(R8126_FLAG_SUSPEND",
            "netif_device_attach(", "out_failed:")
    assert "PCI_BASE_ADDRESS_0" not in e
    ordered(e, "rtl8126_esd_checker(", "!tp->pci_cfg_is_read", "pci_write_config_byte(pdev, PCI_COMMAND",
            "tp->pci_cfg_space.cmd &= ~PCI_COMMAND_IO", "tp->pci_cfg_is_read = 1")

    core = (root / "drivers/pci/setup-res.c").read_text()
    code = "\n".join([MOCKS, function(core, "int pci_enable_resources("),
                      re.search(r"#define RTW89_PCI_BAR .*", w)[0],
                      re.search(r"#define R8126_MMIO_BAR .*", (eth / "r8126.h").read_text())[0],
                      function(w, "int rtw89_pci_check_mmio("),
                      function(e, "static int rtl8126_check_mmio("),
                      region_calls(w, "wifi"), region_calls(e, "eth"), TESTS])
    with tempfile.TemporaryDirectory() as tmp:
        exe = str(Path(tmp) / "test")
        subprocess.run([*shlex.split(os.environ.get("HOSTCC", "cc")), "-std=gnu11",
                        "-Wall", "-Wextra", "-Werror", "-x", "c", "-", "-o", exe],
                       input=code, text=True, check=True)
        subprocess.run([exe], check=True)
    print("Realtek PCI memory-only resource, command and lifecycle checks passed")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
