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
typedef uint32_t u32;
typedef uint64_t u64;
#define PCI_COMMAND_MASTER 4
#define PCI_MSI_FLAGS 2
#define PCI_MSI_FLAGS_ENABLE 1
#define PCI_BASE_ADDRESS_2 0x18
#define PCI_BASE_ADDRESS_3 0x1c
#define PCI_BASE_ADDRESS_SPACE_IO 1
#define PCI_BASE_ADDRESS_MEM_TYPE_MASK 6
#define PCI_BASE_ADDRESS_MEM_TYPE_64 4
#define PCI_BASE_ADDRESS_MEM_MASK (~15U)
#define IORESOURCE_DISABLED 0x10000000
#define IORESOURCE_MEM_64 0x100000
#define pci_resource_n(p,i) (&(p)->bar[i])
#define pci_resource_len(p,i) 4096
#define resource_type(r) ((r)->flags & 0x300)
#define pci_bus_address(p,i) ((p)->cpu - 0x10000000ULL)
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
    union { struct resource bar[6], resource[6]; };
    bool msi_enabled, is_busmaster;
    int msi_cap, save_error, bar_error;
    u16 msi;
    u32 low, high;
    u64 cpu;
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
static int pci_read_config_dword(struct pci_dev *p, int reg, u32 *v)
{
    assert(reg == PCI_BASE_ADDRESS_2 || reg == PCI_BASE_ADDRESS_3);
    *v = reg == PCI_BASE_ADDRESS_2 ? p->low : p->high;
    return p->bar_error == reg;
}
static int pci_save_state(struct pci_dev *p) { return p->save_error; }
struct rtl8126_private { struct pci_dev *pci_dev; int resets; };
#define pci_channel_offline(p) false
#define pci_is_enabled(p) true
#define rtl8126_schedule_reset_work(tp) ((tp)->resets++)
#define dev_warn_ratelimited(...) ((void)0)
#define MODULENAME "r8126"
#define KBUILD_MODNAME "rtw89"
static int pci_read_config_word(struct pci_dev *p, int reg, u16 *value)
{
    if (p->msi_enabled && reg == p->msi_cap + PCI_MSI_FLAGS)
        *value = p->msi;
    else {
        assert(reg == PCI_COMMAND);
        *value = p->command;
    }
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
            struct pci_dev dev = { .command = 0x414 | io, .cpu = 0x40000000, .low = 0x30000000 };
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
    struct pci_dev p = { .command = 6, .cpu = 0x40000000, .low = 0x30000000,
                         .is_busmaster = true };
    struct rtl8126_private tp = { .pci_dev = &p };
    p.bar[2] = (struct resource){ IORESOURCE_MEM, true, false };
    assert(!rtw89_pci_check_bar(&p) && rtl8126_mmio_bar_valid(&p));
    p.bar[2].flags |= IORESOURCE_MEM_64;
    p.cpu += 1ULL << 32;
    p.low |= PCI_BASE_ADDRESS_MEM_TYPE_64;
    assert(rtw89_pci_check_bar(&p) && !rtl8126_mmio_bar_valid(&p));
    p.high = 1;
    assert(!rtw89_pci_check_bar(&p) && rtl8126_mmio_bar_valid(&p));
    p.command = 1;
    p.bar_error = PCI_BASE_ADDRESS_3;
    rtl8126_esd_checker(&tp);
    assert(!p.writes && rtw89_pci_check_bar(&p));
    p.bar_error = 0;
    p.sticky = true;
    rtl8126_esd_checker(&tp);
    assert(!tp.resets && p.command == 1);
    p.sticky = false;
    rtl8126_esd_checker(&tp);
    assert(tp.resets == 1 && p.command == 6);
    p.command |= PCI_COMMAND_IO;
    rtl8126_esd_checker(&tp);
    assert(tp.resets == 1 && p.command == 6);
    assert(!rtw89_pci_save_state(&p));
    p.msi_enabled = true;
    p.msi_cap = 0x80;
    assert(rtw89_pci_save_state(&p));
    p.msi = UINT16_MAX;
    assert(rtw89_pci_save_state(&p));
    p.msi = 1;
    assert(!rtw89_pci_save_state(&p));
    p.save_error = -ENOMEM;
    assert(rtw89_pci_save_state(&p) == -ENOMEM);
    p.command = 2;
    assert(rtw89_pci_save_state(&p) == -EIO);
    probe(rtl8169_check_mmio, 2, eth_claim, eth_release);
    probe(rtw89_pci_check_mmio, RTW89_PCI_BAR, wifi_claim, wifi_release);
    probe(rtl8126_check_mmio, R8126_MMIO_BAR, eth_claim, eth_release);
}
"""


def region_calls(source, name):
    request = re.search(r"pci_request_region\(pdev, [^;]+\);", source)[0]
    release = re.search(r"pci_release_region\(pdev, [^;]+\);", source)[0]
    return (f"static int {name}_claim(struct pci_dev *pdev) {{ return {request} }}\n"
            f"static void {name}_release(struct pci_dev *pdev) {{ {release} }}")


def rx_reset_test(header, source):
    """Run the reset worker's actual ring walk with unconsumed RSS completions."""
    reset = function(source, "static void rtl8126_reset_task(struct work_struct *work)\n{")
    start = reset.index("for (i = 0;", reset.index("rtl8126_tx_desc_init(tp);"))
    end = reset.index("#ifdef ENABLE_PTP_SUPPORT", start)
    return "\n".join([
        r"""
#include <assert.h>
#include <stdint.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64, dma_addr_t;
#define cpu_to_le32(x) (x)
#define cpu_to_le64(x) (x)
#define le32_to_cpu(x) (x)
#define DescOwn (1u << 31)
#define RingEnd (1u << 30)
#define RTL8126_MAGIC_NUMBER 0x0badbadbadbadbadULL
static int barriers, handoffs, unordered;
#define wmb() (++barriers)
#define WRITE_ONCE(x, v) do { unordered |= barriers != ++handoffs; (x) = (v); } while (0)
struct rtl8126_rx_ring {
    u32 num_rx_desc;
    struct RxDesc *RxDescArray;
    u64 RxDescPhyAddr[3];
    void *Rx_skbuff[3];
};
struct rtl8126_private {
    int InitRxDescType, RxDescLength, num_rx_rings, rx_buf_sz;
    struct rtl8126_rx_ring rx_ring[1];
};
""",
        *re.findall(r"^#define RsvdMask\w* .*", header, re.M),
        header[header.index("struct RxDesc {"):header.index("struct ring_info {")],
        function(header, "static inline void\nrtl8126_make_unusable_by_asic("),
        function(header, "static inline struct RxDesc*\nrtl8126_get_rxdesc("),
        source[source.index("static inline void\nrtl8126_set_desc_dma_addr("):
               source.index("#ifdef ENABLE_PAGE_REUSE", source.index("rtl8126_map_to_asic("))],
        "static void reset(struct rtl8126_private *tp) { int i;",
        reset[start:end],
        r"""
}
int main(void)
{
    struct RxDescV4 desc[3] = {0};
    struct rtl8126_private tp = {
        .InitRxDescType = RX_DESC_RING_TYPE_4, .RxDescLength = sizeof(*desc),
        .num_rx_rings = 1, .rx_buf_sz = 2048,
    };
    struct rtl8126_rx_ring *ring = &tp.rx_ring[0];
    ring->num_rx_desc = 3;
    ring->RxDescArray = (struct RxDesc *)desc;
    for (int i = 0; i < 3; i++)
        rtl8126_map_to_asic(&tp, ring, (struct RxDesc *)&desc[i],
                            0x123450000ULL + i * 4096, tp.rx_buf_sz, i);
    rtl8126_make_unusable_by_asic(&tp, (struct RxDesc *)&desc[1]);
    barriers = handoffs = 0;
    ring->Rx_skbuff[0] = ring->Rx_skbuff[2] = &tp;
    /* Zero RSS, an unmapped slot with a stale saved address, and nonzero RSS. */
    desc[0].addr = 0;
    desc[0].RxDescNormalDDWord2.opts1 = 64;
    desc[2].RxDescNormalDDWord1.RSSInfo = 1;
    desc[2].RxDescNormalDDWord1.RSSResult = 0xcafe;
    desc[2].RxDescNormalDDWord2.opts1 = RingEnd | 512;
    reset(&tp);
    assert(desc[0].addr == 0x123450000ULL);
    assert(desc[0].RxDescNormalDDWord2.opts1 == (DescOwn | 2048));
    assert(!(desc[1].RxDescNormalDDWord2.opts1 & DescOwn));
    assert(desc[2].addr == 0x123452000ULL);
    assert(desc[2].RxDescNormalDDWord2.opts1 == (DescOwn | RingEnd | 2048));
    assert(!unordered && handoffs == 2);
}
"""])


def tally_test(header, source):
    """Exercise real stats calls between open, link start and direct NIC reset."""
    return "\n".join([r"""
#include <assert.h>
#include <stdint.h>
typedef uint32_t u32;
typedef uint64_t u64, dma_addr_t;
#define DMA_BIT_MASK(n) ((1ULL << (n)) - 1)
enum { CounterAddrHigh, CounterAddrLow, CounterDump = 8, CmdReset = 16,
       CmdRxEnb = 8, CmdTxEnb = 4, ChipCmd = 32, RxConfig, RX_DMA_BURST_512 = 1,
       RxCfgDMAShift = 0 };
""", function(header, "enum r8126_flag {") + ";", r"""
struct rtl8126_private { unsigned long task_flags[1]; int tally_lock; };
struct net_device { struct rtl8126_private tp; };
#define netdev_priv(dev) (&(dev)->tp)
#define spin_lock_irqsave(l,f) do { assert(!*(l)); *(l) = 1; (f) = 0; } while (0)
#define spin_unlock_irqrestore(l,f) do { assert(*(l) && !(f)); *(l) = 0; } while (0)
#define set_bit(i,b) do { assert(tp->tally_lock); *(b) |= 1UL << (i); } while (0)
#define clear_bit(i,b) do { assert(tp->tally_lock); *(b) &= ~(1UL << (i)); } while (0)
#define test_bit(i,b) (*(b) & (1UL << (i)))
#define udelay(us) ((void)0)
static u32 writes[3], count, polls, busy;
static void write32(struct rtl8126_private *tp, int reg, u32 value)
{
    if (reg == RxConfig) { assert(!tp->tally_lock); return; }
    assert(tp->tally_lock && count < 3);
    assert(reg == (count ? CounterAddrLow : CounterAddrHigh));
    writes[count++] = value;
}
#define RTL_W32 write32
#define RTL_R32(tp,reg) (polls++, busy)
""", function(source, "static void rtl8126_mark_down("),
        function(source, "int rtl8126_dump_tally_counter("), r"""
static void check(struct rtl8126_private *tp, int allowed)
{
    count = polls = 0;
    assert(!tp->tally_lock);
    int ret = rtl8126_dump_tally_counter(tp, 0x123456000ULL);
    assert(!tp->tally_lock);
    assert(count == (allowed ? 3 : 0));
    assert(polls == (allowed ? (busy ? 21 : 1) : 0));
    assert((ret == 0) == (allowed && !busy));
    if (allowed)
        assert(writes[0] == 1 && writes[1] == 0x23456000 && writes[2] == 0x23456008);
}
#define rtl8126_disable_rx_packet_filter(tp) check(tp, 0)
#define rtl8126_enable_rxdvgate(dev) check(netdev_priv(dev), 0)
#define rtl8126_stop_all_request(dev) check(netdev_priv(dev), 0)
#define rtl8126_wait_txrx_fifo_empty(dev) check(netdev_priv(dev), 0)
#define rtl8126_clear_stop_all_request(dev) check(netdev_priv(dev), 0)
#define RTL_W8(tp,reg,cmd) check(tp, 0)
#define RTL_R8(tp,reg) (check(tp, 0), 0)
#define rtl8126_enable_hw_interrupt(tp) check(tp, 1)
#define rtl8126_lib_reset_complete(tp) check(tp, 1)
""", function(source, "static void\nrtl8126_nic_reset("),
        function(source, "void\nrtl8126_hw_start("), r"""
int main(void)
{
    struct net_device dev = {0};
    struct rtl8126_private *tp = netdev_priv(&dev);
    for (int i = 0; i < 2; i++) {
        /* DOWN clears in open before link work starts RX. */
        tp->task_flags[0] &= ~(1UL << R8126_FLAG_DOWN);
        check(tp, 0);
        rtl8126_hw_start(&dev);
        busy = CounterDump;
        check(tp, 1);
        busy = 0;
        rtl8126_nic_reset(&dev);
        check(tp, 0);
        rtl8126_hw_start(&dev);
        check(tp, 1);
        rtl8126_mark_down(tp);
        check(tp, 0);
    }
}
"""])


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
    ordered(w, "rtw89_pci_io_slot_reset(", "pci_restore_state(", "rtw89_pci_check_mmio(",
            "PCI_ERS_RESULT_DISCONNECT", "rtw89_pci_save_state(", "rtw89_ser_notify(")
    ordered(w, "int rtw89_pci_probe(", "rtw89_pci_request_irq(", "rtw89_pci_save_state(",
            "goto err_free_irq", "rtw89_core_register(")
    alternative = (eth.parent / "r8169_main.c").read_text()
    ordered(alternative, "rc = pci_enable_device_mem(", "rtl_pci_disable, pdev",
            "rtl8169_check_mmio(pdev)", "pci_select_bars(pdev, IORESOURCE_MEM)",
            "pcim_iomap_region(pdev, region", "rtl_alloc_irq(tp)", "rtl_free_irq_vectors, pdev")
    ordered(alternative, "pci_reset_bus(", "rtl8169_check_mmio(", "netif_device_detach(")
    ordered(alternative, "rtl8169_resume_common(", "rtl8169_check_mmio(", "rtl_rar_set(")
    ordered(e, "rtl8126_release_board(", "iounmap(", "pci_release_region(", "rtl8126_init_board(",
            "pci_enable_device_mem(", "rtl8126_check_mmio(", "pci_request_region(",
            "ioremap(pci_resource_start(pdev, R8126_MMIO_BAR)", "goto err_out_free_res",
            "err_out_free_res:", "pci_release_region(", "pci_disable_device(")
    ordered(e, "rtl8126_resume(struct device", "pci_enable_device_mem(", "pci_restore_state(pdev);",
            "rtl8126_check_mmio(", "pci_disable_device(", "goto out_failed", "clear_bit(R8126_FLAG_SUSPEND",
            "netif_device_attach(", "out_failed:")
    assert "PCI_BASE_ADDRESS_0" not in e
    ordered(e, "rtl8126_esd_checker(", "rtl8126_mmio_bar_valid(pdev)",
            "pci_write_config_word(pdev, PCI_COMMAND", "readback != expected",
            "rtl8126_schedule_reset_work(tp)")
    ordered(e, "rtl8126_suspend(struct device", "netif_device_detach(", "rtl8126_mark_down(",
            "_rtl8126_wait_for_quiescence(", "pci_clear_master(", "pci_disable_device(")

    core = (root / "drivers/pci/setup-res.c").read_text()
    code = "\n".join([MOCKS, function(core, "int pci_enable_resources("),
                      re.search(r"#define RTW89_PCI_BAR .*", w)[0],
                      re.search(r"#define R8126_MMIO_BAR .*", (eth / "r8126.h").read_text())[0],
                      function(w, "static int rtw89_pci_check_bar("),
                      function(w, "static int rtw89_pci_save_state("),
                      function(w, "int rtw89_pci_check_mmio("),
                      function(alternative, "static int rtl8169_check_mmio("),
                      function(e, "static bool rtl8126_mmio_bar_valid("),
                      function(e, "static void\nrtl8126_esd_checker("),
                      function(e, "static int rtl8126_check_mmio("),
                      region_calls(w, "wifi"), region_calls(e, "eth"), TESTS])
    compile_and_run(code)
    compile_and_run(rx_reset_test((eth / "r8126.h").read_text(), e))
    compile_and_run(tally_test((eth / "r8126.h").read_text(), e))
    print("Realtek PCI memory-only resource, lifecycle, RX reset and tally checks passed")


def compile_and_run(code):
    with tempfile.TemporaryDirectory() as tmp:
        exe = str(Path(tmp) / "test")
        subprocess.run([*shlex.split(os.environ.get("HOSTCC", "cc")), "-std=gnu11",
                        "-Wall", "-Wextra", "-Werror", "-x", "c", "-", "-o", exe],
                       input=code, text=True, check=True)
        subprocess.run([exe], check=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
