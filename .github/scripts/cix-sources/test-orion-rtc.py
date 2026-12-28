#!/usr/bin/env python3
"""Run the Orion worker, alarm and suspend paths from a replayed kernel."""

from pathlib import Path
import os
import re
import shlex
import subprocess
import sys
import tempfile


def function(source, name):
    match = re.search(rf"^[^\n]*\b{name}\([^;{{]*\)\s*\{{.*?^\}}", source, re.M | re.S)
    if not match:
        raise ValueError(f"missing definition of {name}")
    return match[0]


def main(tree):
    worker = (tree / "drivers/firmware/efi/runtime-wrappers.c").read_text()
    guard = (tree / "drivers/acpi/cix-orion-rtc.c").read_text()
    rtc = (tree / "drivers/rtc/rtc-efi.c").read_text()
    core = (tree / "drivers/rtc/interface.c").read_text()
    entry = function(worker, "efi_call_rts")
    ids = re.findall(r"case (EFI_\w+):", entry)
    timeout = "efi_rts_abandoned" in entry
    header = (tree / "include/linux/rtc.h").read_text()
    flags = re.findall(r"^#define RTC_(?:DEV_BUSY|NO_CDEV|CHECK_ALARM_DISABLE)\s+\d+", header, re.M)
    assert len(flags) == 3
    blocks = [
        *flags,
        f"#define HAS_TIMEOUT {int(timeout)}",
        "enum efi_rts_ids { " + ", ".join(ids) + " };",
        worker[worker.index("union efi_rts_args {"):worker.index("struct efi_runtime_work efi_rts_work;")],
        function(guard, "orion_rtc_lock"), function(guard, "orion_rtc_unlock"),
        function(guard, "orion_rtc_paired"), function(guard, "orion_rtc_event"),
        function(worker, "orion_rtc_call"), entry,
        function(rtc, "efi_rtc_suspend_late"), function(core, "rtc_remove_aie"),
    ]
    if timeout:
        start = worker.index("static struct {", worker.index("static void __nocfi efi_call_rts"))
        blocks.append(worker[start:worker.index("static efi_status_t __efi_queue_work", start)])
    bus = (tree / "drivers/acpi/bus.c").read_text()
    assert bus.index("result = acpi_bus_init();") < bus.index("orion_rtc_init();") < bus.index("acpi_scan_init();")
    gpio = function((tree / "drivers/gpio/gpiolib-acpi-core.c").read_text(), "acpi_gpio_irq_handler")
    assert gpio.index("orion_rtc_event(") < gpio.index("acpi_evaluate_object(")
    unload = function((tree / "drivers/acpi/acpica/tbdata.c").read_text(), "acpi_tb_unload_table")
    assert unload.index("orion_rtc_table") < unload.index("acpi_tb_delete_namespace_by_owner(")
    for name in ("get_time", "set_time", "get_wakeup_time", "set_wakeup_time"):
        call = function(worker, "virt_efi_" + name)
        assert call.index("irqs_disabled()") < call.index("down_interruptible") < call.index("efi_queue_work")
    with tempfile.TemporaryDirectory(prefix="orion-rtc-") as tmp:
        tmp = Path(tmp)
        (tmp / "paths.h").write_text("\n\n".join(blocks) + "\n")
        binary = tmp / "test"
        subprocess.run([*shlex.split(os.environ.get("CC", "cc")), "-std=gnu11",
                        "-Wall", "-Werror", "-Wno-unused-variable", "-I", tmp,
                        Path(__file__).with_suffix(".c"), "-o", binary], check=True)
        subprocess.run([binary], check=True, timeout=10)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
