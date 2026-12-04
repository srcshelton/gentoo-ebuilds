#!/usr/bin/env python3
"""Capture an O6 / stock 1.2.4 normal boot. Emit JSON to stdout on success or failure."""

import argparse
import base64
import gzip
import hashlib
import json
import mmap
import os
from pathlib import Path
import re
import stat
import subprocess
import sys


BOOT_ID = Path("/proc/sys/kernel/random/boot_id")
SSDT_ONLY = {name + ".aml" for name in """S1DMACLK S1AUD S1DMAR O6BPERF O6DSUP O6ECTZ
                                         O6GCRT O6RTS O6RBRR O6SCMI O6TZSNS""".split()}
REVIEW = re.compile(
    r"SError|kernel panic|Oops:|BUG:|WARNING:|Call trace:|ACPI (?:BIOS )?(?:Error|Warning)"
    r"|F_TRANSL|EVTQ|IOMMU.*fault|SMMU.*fault|uncorrected|AER:|timeout|timed out"
    r"|failed|failure|deferred probe|firmware.*(?:missing|error)|hung task", re.I
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def embedded_aml(image):
    # Kernel gen_init_cpio produces newc, with each record aligned relative to its archive.
    header = re.compile(rb"070701[0-9A-Fa-f]{104}")
    position = 0
    payload = {}
    while match := header.search(image, position):
        start = offset = match.start()
        members = {}
        while header.match(image, offset):
            size = int(image[offset + 54:offset + 62], 16)
            name_size = int(image[offset + 94:offset + 102], 16)
            name_start = offset + 110
            if not 1 <= name_size <= 4096:
                break
            name = image[name_start:name_start + name_size]
            data_start = start + ((name_start + name_size - start + 3) & ~3)
            if not name.endswith(b"\0") or data_start + size > len(image):
                break
            mode = int(image[offset + 14:offset + 22], 16)
            offset = start + ((data_start + size - start + 3) & ~3)
            if name == b"TRAILER!!!\0":
                if members:
                    if payload:
                        raise ValueError("multiple built-in ACPI archives")
                    payload = members
                break
            prefix = b"kernel/firmware/acpi/"
            path = name[:-1].removeprefix(b"./").removeprefix(b"/")
            if path.startswith(prefix) and stat.S_ISREG(mode):
                member = path[len(prefix):].decode("ascii")
                data = image[data_start:data_start + size]
                if ("/" in member or not member.endswith(".aml") or member in members
                        or len(data) < 36 or int.from_bytes(data[4:8], "little") != len(data)
                        or sum(data) & 255):
                    raise ValueError(f"invalid ACPI member {member!r}")
                members[member] = digest(data)
        position = max(offset, start + 1)
    if not payload:
        raise ValueError("could not recover an intact uncompressed built-in ACPI archive")
    return payload


def current_tables():
    directory = Path("/sys/firmware/acpi/tables")
    tables = {}
    for path in sorted([*directory.iterdir(), *(directory / "dynamic").glob("*")]):
        if path.is_file() and path.name != "FACS":
            data = path.read_bytes()
            if len(data) < 36 or int.from_bytes(data[4:8], "little") != len(data):
                raise ValueError(f"invalid ACPI header length at {path}")
            tables[str(path.relative_to(directory))] = {
                "signature": data[:4].decode("ascii"), "oem": data[10:16].decode("ascii").strip(" \0"),
                "table_id": data[16:24].decode("ascii").strip(" \0"),
                "revision": int.from_bytes(data[24:28], "little"), "sha256": digest(data),
            }
    return tables


def capture(args, report, checks):
    report["boot_id"] = BOOT_ID.read_text().strip()
    release = os.uname().release
    report["release"] = release
    report["pagesize"] = os.sysconf("SC_PAGE_SIZE")
    report["dmi"] = {key: (Path("/sys/class/dmi/id") / key).read_text().strip()
                     for key in ("board_name", "bios_version", "bios_vendor")}
    checks["o6_dmi_identity"] = (report["dmi"]["board_name"] == "Radxa Orion O6"
                                  and report["dmi"]["bios_version"] == "1.2.4")
    report["cmdline"] = Path("/proc/cmdline").read_text().strip()
    report["mounts"] = Path("/proc/self/mountinfo").read_text().splitlines()
    if not args.native:
        report["expected_root_partuuid"] = args.root_partuuid
        root_dev = os.stat("/").st_dev
        root_part = Path("/dev/disk/by-partuuid") / args.root_partuuid
        checks["known_root_partition"] = (
            root_part.exists() and root_dev == root_part.stat().st_rdev
            and any(row.split()[4] == "/" and " - ext4 " in row for row in report["mounts"])
        )
        device = (Path("/sys/dev/block") / f"{os.major(root_dev)}:{os.minor(root_dev)}").resolve()
        for ancestor in device.parents:
            driver = ancestor / "driver"
            if driver.is_symlink() and driver.resolve().name == "nvme":
                group = ancestor / "iommu_group"
                mode = group / "type"
                report["root_nvme"] = {
                    "pci": ancestor.name, "iommu_group": os.readlink(group) if group.is_symlink() else None,
                    "translation": mode.read_text().strip() if mode.exists() else None,
                    "msi_vectors": sorted(x.name for x in (ancestor / "msi_irqs").glob("*")),
                }
                break
        nvme = report.get("root_nvme", {})
        checks["strict_nvme_dma_with_msi"] = nvme.get("translation") == "DMA" and bool(nvme.get("msi_vectors"))
    log = subprocess.run(["dmesg", "--color=never"], capture_output=True, text=True,
                         errors="replace", timeout=15, check=False)
    report["dmesg"] = log.stdout.splitlines()
    report["dmesg_error"] = log.stderr
    checks["boot_log_available"] = log.returncode == 0 and any(
        "Linux version " + release + " " in line for line in report["dmesg"]
    )
    report["review_lines"] = [line for line in report["dmesg"] if REVIEW.search(line)]
    report["tables"] = current_tables()
    report["bound_drivers"] = {}
    for bus in ("pci", "platform", "scmi_protocol", "i2c", "usb"):
        directory = Path("/sys/bus") / bus / "devices"
        report["bound_drivers"][bus] = {
            path.name: os.path.basename(os.readlink(path / "driver"))
            for path in sorted(directory.glob("*")) if (path / "driver").is_symlink()
        }
    report["pci_identity"] = {}
    for name in report["bound_drivers"]["pci"]:
        path = Path("/sys/bus/pci/devices") / name
        report["pci_identity"][name] = [(path / key).read_text().strip() for key in ("vendor", "device")]
    report["device_classes"] = {
        name: sorted(p.name for p in (Path("/sys/class") / name).glob("*"))
        for name in ("net", "nvme", "sound", "drm", "video4linux", "thermal")
    }
    report["interrupts"] = Path("/proc/interrupts").read_text().splitlines()
    config_path = Path("/proc/config.gz")
    config = gzip.decompress(config_path.read_bytes()) if config_path.exists() else b""
    report["running_config_sha256"] = digest(config) if config else None
    packaged = Path("/boot") / ("config-" + release)
    report["installed_config_sha256"] = digest(packaged.read_bytes()) if packaged.is_file() else None
    if config and report["installed_config_sha256"]:
        checks["running_config_matches_installed"] = report["running_config_sha256"] == report["installed_config_sha256"]
    report["memory_total"] = next(line for line in Path("/proc/meminfo").read_text().splitlines()
                                  if line.startswith("MemTotal:"))
    report["consoles"] = Path("/proc/consoles").read_text().splitlines()
    if args.native:
        # Native provenance requires an explicit kernel witness. A lack of override messages alone is ambiguous.
        checks["native_witness"] = (
            ("acpi_table_upgrade=off" in report["cmdline"].split()
             and "Table Upgrade: disabled by acpi_table_upgrade=off" in log.stdout)
            or b"# CONFIG_ACPI_TABLE_UPGRADE is not set" in config.splitlines()
        ) and not re.search(r"Table Upgrade: (?:override|install)", log.stdout, re.I)
        for key in ("DSDT", "ORIONO6"):
            entries = [(name, table) for name, table in report["tables"].items()
                       if (table["signature"] == "DSDT" if key == "DSDT" else
                           table["signature"] == "SSDT" and table["table_id"] == "ORIONO6")]
            checks[key + "_native_table"] = len(entries) == 1
            if args.reference_aml:
                sha = digest((args.reference_aml / (key + ".aml")).read_bytes())
                checks[key + "_native_reference"] = len(entries) == 1 and entries[0][1]["sha256"] == sha
            for name, table in entries:
                data = (Path("/sys/firmware/acpi/tables") / name).read_bytes()
                table["aml_base64"] = base64.b64encode(data).decode("ascii")
        if args.previous_boot_id:
            checks["different_native_boot"] = report["boot_id"] != args.previous_boot_id.lower()
        report["iomem"] = Path("/proc/iomem").read_text().splitlines()
        ranges = re.findall(r"^\s*([0-9a-f]+)-([0-9a-f]+) : (.+)$",
                            "\n".join(report["iomem"]), re.M | re.I)
        report["native_nvs_reservations"] = [
            [low, high, label] for low, high, label in ranges
            if int(low, 16) <= 0xfffe0000 and int(high, 16) >= 0xfffe004c
            and re.search(r"reserved|ACPI.*(?:NVS|non-volatile)", label, re.I)
        ]
        checks["native_nvs_interval_reserved"] = bool(report["native_nvs_reservations"])
        report["firmware_memmap"] = {}
        for entry in sorted(Path("/sys/firmware/memmap").glob("*")):
            report["firmware_memmap"][entry.name] = {
                key: (entry / key).read_text().strip() for key in ("start", "end", "type")
                if (entry / key).is_file()
            }
        report["efi_memmap"] = {}
        for entry in sorted(Path("/sys/firmware/efi/memmap").glob("*")):
            report["efi_memmap"][entry.name] = {
                key: (entry / key).read_text().strip()
                for key in ("type", "phys_addr", "num_pages") if (entry / key).is_file()
            }
    else:
        checks["release"] = release == args.release
        checks["64k_pages"] = report["pagesize"] == 65536
        notes = Path("/sys/kernel/notes").read_bytes()
        with args.image.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as image:
            report["image"] = str(args.image)
            report["image_sha256"] = digest(image)
            checks["expected_image"] = report["image_sha256"] == args.sha256.lower()
            start = image.find(notes)
            checks["live_kernel_notes_in_image"] = bool(notes) and start >= 0 and image.find(notes, start + 1) < 0
            report["kernel_notes_sha256"] = digest(notes)
            report["embedded_aml"] = embedded_aml(image)
            profile = re.fullmatch(r"(6\.18|7\.3)\.\d+-cix-o6-acpi-fw1\.2-arm64-64k(-ssdt)?", release)
            if profile:
                expected = SSDT_ONLY.copy()
                if not profile[2]:
                    expected.update({"DSDT.aml", "ORIONO6.aml", "PPTT.aml", "IORT.aml", "S1XHCSCT.aml"})
                    if profile[1] == "7.3":
                        expected.add("MPAM.aml")
                checks["embedded_o6_profile"] = set(report["embedded_aml"]) == expected
                if profile[2]:
                    identities = [(table["signature"], table["oem"], table["table_id"], table["revision"])
                                  for table in report["tables"].values()]
                    checks["firmware_dsdt"] = identities.count(("DSDT", "CIXTEK", "SKY1EDK2", 1)) == 1
                    checks["firmware_board_ssdt"] = identities.count(("SSDT", "RADXA", "ORIONO6", 1)) == 1
            loaded = [table["sha256"] for table in report["tables"].values()]
            for name, sha in report["embedded_aml"].items():
                checks["loaded_" + name] = loaded.count(sha) == 1
            expected_events = sorted("-".join(table[key] for key in ("signature", "oem", "table_id"))
                                     for table in report["tables"].values()
                                     if table["sha256"] in report["embedded_aml"].values())
            events = re.findall(r"Table Upgrade: (?:override|install) \[([^\]]+)\]", log.stdout)
            checks["logged_aml_selection"] = sorted(events) == expected_events
    checks["same_boot"] = BOOT_ID.read_text().strip() == report["boot_id"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--native", action="store_true", help="collect native AML and memory map for comparison")
    mode.add_argument("--release", help="expected candidate kernel release")
    parser.add_argument("--image", type=Path, help="staged uncompressed arm64 Image")
    parser.add_argument("--sha256", help="independently recorded SHA-256 of that uncompressed Image")
    parser.add_argument("--root-partuuid", help="GPT partition UUID verified on the known-good root disk")
    parser.add_argument("--previous-boot-id", help="native comparison boot UUID")
    parser.add_argument("--reference-aml", type=Path, help="native DSDT.aml and ORIONO6.aml from the reference boot")
    args = parser.parse_args()
    uuid_pattern = r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}"
    if args.release and not re.fullmatch(uuid_pattern, args.root_partuuid or ""):
        parser.error("candidate requires a valid --root-partuuid")
    if args.root_partuuid:
        args.root_partuuid = args.root_partuuid.lower()
    if args.previous_boot_id and not re.fullmatch(uuid_pattern, args.previous_boot_id):
        parser.error("invalid --previous-boot-id")
    if args.release and (args.previous_boot_id or args.reference_aml):
        parser.error("reference boot arguments require --native")
    if args.release and not (args.image and re.fullmatch(r"[0-9a-fA-F]{64}", args.sha256 or "")):
        parser.error("candidate requires --image and --sha256")
    if args.native and any((args.image, args.sha256, args.root_partuuid)):
        parser.error("candidate arguments cannot be used with --native")
    checks = {}
    report = {"checks": checks}
    try:
        capture(args, report, checks)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        report["capture_error"] = str(exc)
    print(json.dumps(report, indent=2))
    return int("capture_error" in report or not checks or not all(checks.values()))


if __name__ == "__main__":
    sys.exit(main())
