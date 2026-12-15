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
import zlib


BOOT_ID = Path("/proc/sys/kernel/random/boot_id")
ACPI_TABLES = Path("/sys/firmware/acpi/tables")
UUID = r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}"
SHA256 = r"[0-9a-fA-F]{64}"
PROFILE = re.compile(r"(6\.18|7\.3)\.\d+-cix-o6-acpi-fw1\.2-arm64-64k(-ssdt)?")
SSDT_ONLY = {name + ".aml" for name in """S1DMACLK S1AUD S1DMAR O6BPERF O6DSUP O6ECTZ
                                         O6GCRT O6RTS O6RBRR O6SCMI O6TZSNS""".split()}
REVIEW = re.compile(
    r"SError|kernel panic|Oops:|BUG:|WARNING:|Call trace:|ACPI (?:BIOS )?(?:Error|Warning)"
    r"|F_TRANSL|EVTQ|IOMMU.*fault|SMMU.*fault|uncorrected|AER:|timeout|timed out"
    r"|failed|failure|deferred probe|firmware.*(?:missing|error)|hung task", re.I
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_run(argv):
    return subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=15,
                          check=False, env={**os.environ, "LC_ALL": "C"})


def unique_properties(text):
    properties = {}
    for line in text.splitlines():
        if not line:
            continue
        key, sep, value = line.partition("=")
        if not sep or not key or key in properties:
            raise ValueError(f"malformed or duplicate device property {key!r}")
        properties[key] = value
    return properties


def verify_block_node(path, dev):
    node = path.stat()
    if not stat.S_ISBLK(node.st_mode) or node.st_rdev != dev:
        raise ValueError(f"{path} does not identify the mounted root block device")


def mounted_root(mounts, cmdline, expected, evidence):
    root_dev = os.stat("/").st_dev
    major, minor = os.major(root_dev), os.minor(root_dev)
    dev_id = f"{major}:{minor}"
    evidence["stat_device"] = dev_id
    rows = [row for row in mounts if len(row.split()) > 4 and row.split()[4] == "/"]
    evidence["root_mounts"] = rows
    if len(rows) != 1:
        raise ValueError(f"expected one root mount, found {len(rows)}")
    before, separator, after = rows[0].partition(" - ")
    fs = after.split()
    if not separator or before.split()[2:4] != [dev_id, "/"] or len(fs) != 3 or fs[0] != "ext4":
        raise ValueError("root mount must be ext4 at its filesystem root and match stat('/')")
    boot_roots = [arg for arg in cmdline.split() if arg.startswith("root=")]
    evidence["boot_roots"] = boot_roots
    if len(boot_roots) != 1 or not boot_roots[0].startswith("root=PARTUUID=") or (
            boot_roots[0].removeprefix("root=PARTUUID=").lower() != expected):
        raise ValueError(f"kernel command line must select root=PARTUUID={expected} exactly once; observed {boot_roots!r}")

    device_link = Path("/sys/dev/block") / dev_id
    if not device_link.is_symlink():
        raise ValueError(f"kernel block device link missing: {device_link}")
    device = device_link.resolve(strict=True)
    evidence["sysfs"] = str(device)
    partition = (device / "partition").read_text().strip()
    if (device / "dev").read_text().strip() != dev_id or not re.fullmatch(r"[1-9][0-9]*", partition):
        raise ValueError("sysfs root device must be the corresponding disk partition")
    disk_id = (device.parent / "dev").read_text().strip()
    if not re.fullmatch(r"[0-9]+:[0-9]+", disk_id) or disk_id == dev_id:
        raise ValueError("sysfs root partition has no distinct parent block device")
    uevent = unique_properties((device / "uevent").read_text())
    name = uevent.get("DEVNAME", "")
    if (uevent.get("DEVTYPE") != "partition" or uevent.get("MAJOR") != str(major)
            or uevent.get("MINOR") != str(minor) or not re.fullmatch(r"[a-zA-Z0-9_.-]+", name)
            or name in {".", ".."}):
        raise ValueError("sysfs uevent does not identify the mounted partition")
    node = Path("/dev") / name
    evidence["node"] = str(node)
    verify_block_node(node, root_dev)

    if not fs[1].startswith("/dev/"):
        raise ValueError("root mount has no block-device source path")
    aliases = (Path("/dev/disk/by-partuuid") / expected, Path("/dev/block") / dev_id, Path(fs[1]))
    evidence["aliases"] = {}
    for alias in dict.fromkeys(aliases):
        try:
            alias.lstat()
        except FileNotFoundError:
            evidence["aliases"][str(alias)] = "absent"
            continue
        verify_block_node(alias, root_dev)
        evidence["aliases"][str(alias)] = "matches"

    # Low-level probing reads the device directly and reports ambiguous signatures.
    probe = read_run(["blkid", "-p", "-o", "export", "--", str(node)])
    evidence["blkid_exit_status"] = probe.returncode
    if probe.stderr:
        evidence["blkid_stderr"] = probe.stderr.strip()
    if probe.returncode:
        reason = "ambiguous signatures" if probe.returncode == 8 else "probe failed"
        raise ValueError(f"direct blkid {reason} (exit {probe.returncode})")
    tags = unique_properties(probe.stdout)
    evidence["blkid"] = tags
    expected_tags = {"DEVNAME": str(node), "TYPE": "ext4", "USAGE": "filesystem",
                     "PART_ENTRY_SCHEME": "gpt", "PART_ENTRY_UUID": expected,
                     "PART_ENTRY_NUMBER": partition, "PART_ENTRY_DISK": disk_id}
    for key, value in expected_tags.items():
        observed = tags.get(key)
        actual = observed.lower() if key == "PART_ENTRY_UUID" and observed else observed
        if actual != value:
            raise ValueError(f"ext4 GPT partition probe of {node}: expected {key}={value!r}, observed {observed!r}")
    verify_block_node(node, root_dev)
    if os.stat("/").st_dev != root_dev or device_link.resolve(strict=True) != device:
        raise ValueError("mounted root device changed during the probe")
    return device


def embedded_aml(image, revisions):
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
                revisions[member] = int.from_bytes(data[24:28], "little")
        position = max(offset, start + 1)
    if not payload:
        raise ValueError("could not recover an intact uncompressed built-in ACPI archive")
    return payload


def current_tables(directory):
    tables, errors = {}, {}
    for path in sorted([*directory.iterdir(), *(directory / "dynamic").glob("*")]):
        if not path.is_file() or path.name == "FACS":
            continue
        name = str(path.relative_to(directory))
        try:
            data = path.read_bytes()
            if len(data) < 36 or int.from_bytes(data[4:8], "little") != len(data):
                raise ValueError(f"invalid ACPI header length at {path}")
            tables[name] = {
                "signature": data[:4].decode("ascii"), "oem": data[10:16].decode("ascii").strip(" \0"),
                "table_id": data[16:24].decode("ascii").strip(" \0"),
                "revision": int.from_bytes(data[24:28], "little"), "sha256": digest(data),
                "aml_base64": base64.b64encode(data).decode("ascii"), "provenance": "observed, unverified",
            }
        except (OSError, ValueError) as exc:
            errors[name] = str(exc)
    return tables, errors


def optional_text(path):
    try:
        return path.read_text().strip()
    except OSError:
        return None


def link_target(path):
    return str(path.resolve()) if path.is_symlink() else None


def cpu_list(value):
    if value is None:
        return None
    numbers = set()
    for part in value.split(",") if value else ():
        first, _, last = part.partition("-")
        numbers.update(range(int(first), int(last or first) + 1))
    return numbers


def cpu_topology(directory, acpi_devices):
    present = cpu_list(optional_text(directory / "present"))
    online = cpu_list(optional_text(directory / "online"))
    if present is None:
        present = {int(p.name[3:]) for p in directory.glob("cpu[0-9]*") if p.name[3:].isdecimal()}
    companions = {}
    for link in acpi_devices.glob("ACPI0007:*/physical_node*"):
        if link.is_symlink():
            companions[link.resolve()] = link.parent
    cpus = {}
    for number in sorted(present):
        cpu = directory / f"cpu{number}"
        node = cpu / "firmware_node"
        if not node.is_symlink() and cpu.resolve() in companions:
            node = companions[cpu.resolve()]
        cpus[number] = {
            "online": number in online if online is not None else optional_text(cpu / "online"),
            "midr_el1": optional_text(cpu / "regs/identification/midr_el1"),
            "firmware_node": str(node.resolve()) if node.exists() else None, "acpi_uid": optional_text(node / "uid"),
            "acpi_path": optional_text(node / "path"),
            "topology": {key: optional_text(cpu / "topology" / key) for key in
                         ("physical_package_id", "cluster_id", "core_id", "thread_siblings_list", "cluster_cpus_list")},
        }
    policies = {p.name: {key: optional_text(p / key) for key in ("related_cpus", "affected_cpus", "scaling_driver")}
                for p in sorted((directory / "cpufreq").glob("policy[0-9]*"))}
    return {"cpus": cpus, "cpufreq_policies": policies}


def gicc_mapping(path):
    # ACPI MADT GICC entries contain a firmware processor UID and MPIDR.
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if len(data) < 44 or data[:4] != b"APIC" or int.from_bytes(data[4:8], "little") != len(data):
        return None
    offset = 44
    mappings = []
    while offset < len(data):
        if len(data) - offset < 2:
            return None
        kind, size = data[offset:offset+2]
        if size < 2 or offset + size > len(data):
            return None
        row = data[offset:offset+size]
        if kind == 11 and size >= 76:
            mappings.append({"uid": int.from_bytes(row[8:12], "little"), "mpidr": hex(int.from_bytes(row[68:76], "little"))})
        offset += size
    return mappings


def firmware_evidence(args, report, provenance):
    checks = {}
    evidence = {"source": provenance, "boot_id": report["boot_id"], "comparisons": checks}
    report["firmware_table_evidence"] = evidence
    evidence["tables"] = [name for name, table in report["tables"].items()
                          if table["provenance"] == "firmware"]
    tables = [report["tables"][name] for name in evidence["tables"]]
    for key in ("DSDT", "ORIONO6"):
        entries = [table for table in tables if (table["signature"] == "DSDT" if key == "DSDT" else
                                                table["signature"] == "SSDT" and table["table_id"] == "ORIONO6")]
        checks[key + "_native_table"] = len(entries) == 1
        if args.reference_aml:
            try:
                sha = digest((args.reference_aml / (key + ".aml")).read_bytes())
                checks[key + "_native_reference"] = len(entries) == 1 and entries[0]["sha256"] == sha
            except OSError as exc:
                checks[key + "_native_reference"] = False
                evidence[key + "_reference_error"] = str(exc)
    if args.previous_boot_id:
        checks["different_native_boot"] = report["boot_id"] != args.previous_boot_id.lower()
    evidence["iomem"] = (optional_text(Path("/proc/iomem")) or "").splitlines()
    ranges = re.findall(r"^\s*([0-9a-f]+)-([0-9a-f]+) : (.+)$",
                        "\n".join(evidence["iomem"]), re.M | re.I)
    evidence["native_nvs_reservations"] = [
        [low, high, label] for low, high, label in ranges
        if int(low, 16) <= 0xfffe0000 and int(high, 16) >= 0xfffe004c
        and re.search(r"reserved|ACPI.*(?:NVS|non-volatile)", label, re.I)
    ]
    checks["native_nvs_interval_reserved"] = bool(evidence["native_nvs_reservations"])
    evidence["firmware_memmap"] = {}
    for entry in sorted(Path("/sys/firmware/memmap").glob("*")):
        evidence["firmware_memmap"][entry.name] = {
            key: optional_text(entry / key) for key in ("start", "end", "type")
            if (entry / key).is_file()
        }
    evidence["efi_memmap"] = {}
    for entry in sorted(Path("/sys/firmware/efi/memmap").glob("*")):
        evidence["efi_memmap"][entry.name] = {
            key: optional_text(entry / key)
            for key in ("type", "phys_addr", "num_pages") if (entry / key).is_file()
        }
    evidence["nvs_covering_descriptors"] = []
    for source in ("firmware_memmap", "efi_memmap"):
        for name, item in evidence[source].items():
            try:
                if source == "efi_memmap":
                    start = int(item["phys_addr"], 0)
                    end = start + int(item["num_pages"], 0) * 4096 - 1  # EFI pages are always 4 KiB.
                else:
                    start, end = (int(item[k], 0) for k in ("start", "end"))
            except (KeyError, TypeError, ValueError):
                continue
            if start <= 0xfffe0000 and end >= 0xfffe004c:
                evidence["nvs_covering_descriptors"].append({
                    "source": source, "entry": name, "start": hex(start), "end": hex(end), "type": item.get("type")
                })
    return evidence


def read_config(path, evidence, compressed=False):
    try:
        data = path.read_bytes()
        if compressed:
            data = gzip.decompress(data)
        if not data:
            raise ValueError("empty configuration")
        evidence.update(status="available", sha256=digest(data))
        return data
    except FileNotFoundError:
        evidence["status"] = "absent"
    except (OSError, ValueError, EOFError, zlib.error) as exc:
        evidence.update(status="unreadable", error=str(exc))
    return b""


def collect_config(report, checks, running, installed, args):
    evidence = {"running": {}, "installed": {}}
    report["config_evidence"] = evidence
    config = read_config(running, evidence["running"], compressed=True)
    read_config(installed, evidence["installed"])
    running_sha = report["running_config_sha256"] = evidence["running"].get("sha256")
    installed_sha = report["installed_config_sha256"] = evidence["installed"].get("sha256")
    if running_sha and installed_sha:
        checks["running_config_matches_installed"] = running_sha == installed_sha
    if args.artifact_receipt:
        evidence["ci_package"] = artifact = {}
        checks["config_matches_ci_package"] = False
        try:
            raw = args.artifact_receipt.read_bytes()
            receipt_sha = digest(raw)
            artifact["receipt_sha256"] = receipt_sha
            if receipt_sha != args.artifact_receipt_sha256.lower():
                raise ValueError("CI package receipt hash differs from the pinned hash")
            receipt = json.loads(raw)
            config_file = receipt["boot_files"]["config"]
            package = receipt["package"]
            run = receipt["declared_run"]
            release = args.release
            expected_profile = "ssdt" if release.endswith("-ssdt") else "full"
            version = package["control"]["Version"]
            filename = f"linux-image-{release}_{version}_arm64.deb"
            if not (receipt["kernel_release"] == release and receipt["acpi_profile"] == expected_profile
                    and receipt["image"]["sha256"] == args.sha256.lower()
                    and package["control"]["Package"] == f"linux-image-{release}"
                    and package["control"]["Architecture"] == "arm64" and package["filename"] == filename
                    and re.fullmatch(SHA256, package["sha256"])
                    and config_file["path"] == f"boot/config-{release}"):
                raise ValueError("CI package receipt identifies a different release, profile, Image, or config path")
            if (run.get("verified_deb_sha256") != package["sha256"]
                    and not re.fullmatch(SHA256, run.get("verified_artifact_zip_sha256") or "")):
                raise ValueError("CI receipt does not bind the package to a verified Debian file or artifact archive")
            config_bytes = read_config(args.config, artifact)
            if not (config_bytes and len(config_bytes) == config_file["bytes"]
                    and artifact["sha256"] == config_file["sha256"]):
                raise ValueError("retained config differs from the CI package receipt")
            if not all(checks.get(key) for key in ("release", "expected_image", "live_kernel_notes_in_image")):
                raise ValueError("running Image identity is incomplete")
            artifact.update(status="verified against CI package receipt and live Image identity",
                            kernel_release=release, acpi_profile=expected_profile,
                            image_sha256=receipt["image"]["sha256"], package_filename=filename,
                            package_sha256=package["sha256"], embedded_config_verified=receipt["embedded_config_verified"],
                            declared_run=run)
            checks["config_matches_ci_package"] = True
            if running_sha:
                checks["running_config_matches_ci_package"] = running_sha == artifact["sha256"]
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            artifact.update(status="unverified", error=str(exc))
    else:
        evidence["ci_package"] = {"status": "receipt and retained config not supplied"}
    return config


def expected_o6_aml(profile, revisions):
    # Frozen and new images may use the same release. The board sensor
    # table changed OEM revision when the SoC sensors were split out.
    current = revisions.get("O6TZSNS.aml") == 3
    expected = SSDT_ONLY.copy()
    if current:
        expected.add("S1TZSNS.aml")
    if not profile[2]:
        expected.update({"DSDT.aml", "ORIONO6.aml", "IORT.aml", "S1XHCSCT.aml"})
    if current or not profile[2]:
        expected.add("PPTT.aml")
        if profile[1] == "7.3":
            expected.add("MPAM.aml")
    return expected


def candidate_profile(args, report, checks, dmesg):
    checks["release"] = report["release"] == args.release
    checks["64k_pages"] = report["pagesize"] == 65536
    profile = PROFILE.fullmatch(report["release"])
    checks["embedded_o6_profile"] = False
    report["image"] = str(args.image)
    try:
        with args.image.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as image:
            report["image_sha256"] = digest(image)
            checks["expected_image"] = report["image_sha256"] == args.sha256.lower()
            revisions = {}
            report["embedded_aml"] = embedded_aml(image, revisions)
            notes = Path("/sys/kernel/notes").read_bytes()
            start = image.find(notes)
            checks["live_kernel_notes_in_image"] = bool(notes) and start >= 0 and image.find(notes, start + 1) < 0
            report["kernel_notes_sha256"] = digest(notes)
    except (OSError, ValueError) as exc:
        report["image_evidence_error"] = str(exc)
        return
    overlay = report["embedded_aml"]
    if profile:
        expected = expected_o6_aml(profile, revisions)
        checks["embedded_o6_profile"] = set(overlay) == expected
        if profile[2]:
            identities = [(table["signature"], table["oem"], table["table_id"], table["revision"])
                          for table in report["tables"].values()]
            checks["firmware_dsdt"] = identities.count(("DSDT", "CIXTEK", "SKY1EDK2", 1)) == 1
            checks["firmware_board_ssdt"] = identities.count(("SSDT", "RADXA", "ORIONO6", 1)) == 1
    loaded = [table["sha256"] for table in report["tables"].values()]
    loaded_checks = []
    for name, sha in overlay.items():
        key = "loaded_" + name
        checks[key] = loaded.count(sha) == 1
        loaded_checks.append(key)
    expected_events = sorted("-".join(table[key] for key in ("signature", "oem", "table_id"))
                             for table in report["tables"].values() if table["sha256"] in overlay.values())
    events = re.findall(r"Table Upgrade: (?:override|install) \[([^\]]+)\]", dmesg)
    checks["logged_aml_selection"] = sorted(events) == expected_events
    provenance_checks = ["o6_dmi_identity", "boot_log_available", "release", "64k_pages", "expected_image",
                         "live_kernel_notes_in_image", "embedded_o6_profile", "logged_aml_selection", "acpi_tables_available"]
    if profile and profile[2]:
        provenance_checks.extend(("firmware_dsdt", "firmware_board_ssdt"))
    if profile and all(checks.get(key) for key in provenance_checks + loaded_checks):
        for name, table in report["tables"].items():
            if table["sha256"] in overlay.values():
                table["provenance"] = "built-in ACPI overlay"
            elif not name.startswith("dynamic/"):
                table["provenance"] = "firmware"
        if profile[2]:
            firmware_evidence(args, report, "surviving firmware tables on verified SSDT-only boot")


def hifi5_efi_claim(dmesg, base, end):
    expected_type = f"[type={0x80004358}"
    owner_tag = re.compile(re.escape(expected_type) + r"(?![0-9])")
    candidate = re.compile(r"(?:\[\s*[0-9.]+\]\s*)?efi:\s+(0x.*)", re.I)
    interval = re.compile(r"0x([0-9a-f]{1,16})-0x([0-9a-f]{1,16})(?:[ \t]+(.*))?", re.I)
    rows = []
    malformed_range = False
    for line in dmesg.splitlines():
        match = candidate.fullmatch(line)
        if not match:
            continue
        bounds = interval.fullmatch(match[1])
        if not bounds:
            malformed_range = True
            continue
        first, last = int(bounds[1], 16), int(bounds[2], 16)
        text = bounds[3] or ""
        if first > last:
            malformed_range = True
        if (first <= end and last >= base) or owner_tag.match(text):
            rows.append((first, last, text))

    # reserve_regions() uses char buf[64] on both maintained kernels. The
    # decimal OS-loader type and all 15 fixed-width slots occupy 63 bytes,
    # so snprintf may omit only the closing bracket. Keep the slot padding.
    flags = ("RUN", "HP", "MR", "CC", "SP", "NV", "XP", "RP", "WP", "RO", "UCE", "WB", "WT", "WC", "UC")
    descriptors = [(first, last, [part.strip() for part in text.removeprefix("[").removesuffix("]").split("|")
                                  if part.strip()]) for first, last, text in rows]
    valid = not malformed_range and len(rows) == 1 and rows[0][:2] == (base, end)
    if valid:
        type_field, *slots = rows[0][2].removesuffix("]").split("|")
        valid = (type_field == expected_type and len(slots) == len(flags)
                 and all(value in (flag, " " * len(flag)) for value, flag in zip(slots, flags))
                 and "WB" in slots and not {"RUN", "SP"}.intersection(slots))
    return descriptors, valid


def hifi5_ownership(dmesg, iomem):
    """Check the stock O6 aperture independently of the configured DSP driver."""
    base, end = 0xcde00000, 0xcfffffff
    marker = re.compile(
        r"(?:\[\s*[0-9.]+\]\s*)?CIX HiFi5: Orion O6 audio aperture "
        r"0xcde00000-0xcfffffff excluded from Linux RAM \((early no-map|firmware|EFI claim)\)"
    )
    witnesses = [m.group(1) for line in dmesg.splitlines() if (m := marker.fullmatch(line))]
    system_ram = []
    for low, high in re.findall(r"^\s*([0-9a-f]+)-([0-9a-f]+) : System RAM\s*$",
                                iomem or "", re.I | re.M):
        system_ram.append((int(low, 16), int(high, 16)))
    overlaps = [(hex(low), hex(high)) for low, high in system_ram if low <= end and high >= base]
    # Both sides of this low-memory range exist on the stock O6. Missing or
    # privilege-masked addresses cannot establish exclusion.
    visible = any(0 < low <= high < base for low, high in system_ram) and any(
        end < low <= high for low, high in system_ram)
    descriptors = []
    if witnesses == ["EFI claim"]:
        descriptors, valid_claim = hifi5_efi_claim(dmesg, base, end)
    else:
        valid_claim = True
    return {"early_witness": witnesses, "system_ram_visible": visible, "efi_claim_descriptors": descriptors,
            "system_ram_overlaps": overlaps,
            "admitted": witnesses in (["firmware"], ["EFI claim"]) and valid_claim and visible and not overlaps}


def capture(args, report, checks):
    report["boot_id"] = BOOT_ID.read_text().strip()
    release = os.uname().release
    report["release"] = release
    report["pagesize"] = os.sysconf("SC_PAGE_SIZE")
    report["dmi"] = {key: optional_text(Path("/sys/class/dmi/id") / key)
                     for key in ("board_name", "bios_version", "bios_vendor")}
    checks["o6_dmi_identity"] = (report["dmi"]["board_name"] == "Radxa Orion O6"
                                  and report["dmi"]["bios_version"] == "1.2.4")
    report["cmdline"] = optional_text(Path("/proc/cmdline")) or ""
    report["mounts"] = (optional_text(Path("/proc/self/mountinfo")) or "").splitlines()
    dmesg = ""
    try:
        log = read_run(["dmesg", "--color=never"])
        dmesg = log.stdout
        report["dmesg_error"] = log.stderr
        report["dmesg_exit_status"] = log.returncode
    except (OSError, subprocess.SubprocessError) as exc:
        report["dmesg_error"] = str(exc)
    report["dmesg"] = dmesg.splitlines()
    checks["boot_log_available"] = report.get("dmesg_exit_status") == 0 and any(
        "Linux version " + release + " " in line for line in report["dmesg"]
    )
    report["review_lines"] = [line for line in report["dmesg"] if REVIEW.search(line)]
    try:
        report["tables"], report["table_errors"] = current_tables(ACPI_TABLES)
    except OSError as exc:
        report["tables"], report["table_errors"] = {}, {"directory": str(exc)}
    checks["acpi_tables_available"] = bool(report["tables"]) and not report["table_errors"]
    if not args.native:
        report["hifi5_ownership"] = hifi5_ownership(dmesg, optional_text(Path("/proc/iomem")))
        candidate_profile(args, report, checks, dmesg)
        report["expected_root_partuuid"] = args.root_partuuid
        report["root_evidence"] = root = {}
        checks["known_root_partition"] = False
        try:
            device = mounted_root(report["mounts"], report["cmdline"], args.root_partuuid, root)
            checks["known_root_partition"] = True
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
            root["error"] = str(exc)
            device = Path(root["sysfs"]) if "sysfs" in root else None
        for ancestor in device.parents if device else ():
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
    config = collect_config(report, checks, Path("/proc/config.gz"), Path("/boot") / ("config-" + release), args)
    if args.native:
        # Native provenance requires an explicit kernel witness.
        checks["native_witness"] = (
            ("acpi_table_upgrade=off" in report["cmdline"].split()
             and "Table Upgrade: disabled by acpi_table_upgrade=off" in dmesg)
            or b"# CONFIG_ACPI_TABLE_UPGRADE is not set" in config.splitlines()
        ) and not re.search(r"Table Upgrade: (?:override|install)", dmesg, re.I)
        if checks["native_witness"]:
            for name, table in report["tables"].items():
                if not name.startswith("dynamic/"):
                    table["provenance"] = "firmware"
            evidence = firmware_evidence(args, report, "native ACPI boot")
            checks.update(evidence["comparisons"])
    report["bound_drivers"] = {}
    for bus in ("pci", "platform", "scmi_protocol", "i2c", "usb"):
        directory = Path("/sys/bus") / bus / "devices"
        report["bound_drivers"][bus] = {
            path.name: os.path.basename(os.readlink(path / "driver"))
            for path in sorted(directory.glob("*")) if (path / "driver").is_symlink()
        }
    report["pci_identity"] = {}
    report["rtl8126"] = {}
    for path in sorted(Path("/sys/bus/pci/devices").glob("*")):
        ids = [optional_text(path / key) for key in ("vendor", "device")]
        report["pci_identity"][path.name] = ids
        if ids == ["0x10ec", "0x8126"]:
            report["rtl8126"][path.name] = {
                "driver": link_target(path / "driver"),
                "interfaces": {net.name: {key: optional_text(net / key) for key in
                                          ("operstate", "carrier_up_count", "carrier_down_count")}
                               for net in sorted((path / "net").glob("*"))},
            }
    report["cpu_topology"] = cpu_topology(Path("/sys/devices/system/cpu"), Path("/sys/bus/acpi/devices"))
    report["madt_gicc"] = gicc_mapping(Path("/sys/firmware/acpi/tables/APIC"))
    for cpu in report["cpu_topology"]["cpus"].values():
        try:
            uid = int(cpu["acpi_uid"], 0)
        except (TypeError, ValueError):
            uid = None
        matches = [row["mpidr"] for row in report["madt_gicc"] or () if row["uid"] == uid]
        cpu["madt_mpidr"] = matches[0] if len(matches) == 1 else None
    report["scmi_protocols"] = {
        device.name: {"name": optional_text(device / "name"), "protocol_id": optional_text(device / "protocol_id"),
                      "driver": link_target(device / "driver"), "firmware_node": link_target(device / "firmware_node")}
        for device in sorted(Path("/sys/bus/scmi_protocol/devices").glob("*"))
    }
    # clk.c exposes these two counters as read-only u32 fields of clk_core.
    # Reading rates, register dumps or provider callbacks has different semantics.
    report["scmi_critical_clock_counts"] = {
        name: {key: optional_text(Path("/sys/kernel/debug/clk") / name / key)
               for key in ("clk_prepare_count", "clk_enable_count")}
        for name in ("core10_clk", "pcie_ni700_clk")
    }
    report["scmi_clock_evidence"] = "kernel CCF software counts, protocol bindings and boot messages"
    report["scmi_clock_boot_messages"] = [
        line for line in report["dmesg"] if re.search(r"core10_clk|pcie_ni700_clk|\bclock (?:7|170)\b", line, re.I)
    ]
    report["device_classes"] = {
        name: sorted(p.name for p in (Path("/sys/class") / name).glob("*"))
        for name in ("net", "nvme", "sound", "drm", "video4linux", "thermal")
    }
    report["interrupts"] = Path("/proc/interrupts").read_text().splitlines()
    report["memory_total"] = next((line for line in Path("/proc/meminfo").read_text().splitlines()
                                   if line.startswith("MemTotal:")), None)
    report["consoles"] = Path("/proc/consoles").read_text().splitlines()
    report["efi_serial_handoff"] = {
        "efi_sysfs": Path("/sys/firmware/efi").is_dir(), "active_ttys": optional_text(Path("/sys/class/tty/console/active")),
        "boot_messages": [line for line in report["dmesg"] if re.search(r"\bEFI(?: stub)?:|\bSPCR:|earlycon:|console \[|tty(?:AMA|CIX|S)\d+ at", line, re.I)],
    }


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
    parser.add_argument("--artifact-receipt", type=Path, help="independently verified CI package receipt")
    parser.add_argument("--artifact-receipt-sha256", help="independently recorded SHA-256 of that receipt")
    parser.add_argument("--config", type=Path, help="retained config extracted from the exact CI package")
    args = parser.parse_args()
    if args.release and not re.fullmatch(UUID, args.root_partuuid or ""):
        parser.error("candidate requires a valid --root-partuuid")
    if args.root_partuuid:
        args.root_partuuid = args.root_partuuid.lower()
    if args.previous_boot_id and not re.fullmatch(UUID, args.previous_boot_id):
        parser.error("invalid --previous-boot-id")
    if args.release and not args.release.endswith("-ssdt") and (args.previous_boot_id or args.reference_aml):
        parser.error("firmware reference inputs require native or SSDT-only mode")
    if args.release and not (args.image and re.fullmatch(SHA256, args.sha256 or "")):
        parser.error("candidate requires --image and --sha256")
    if any((args.artifact_receipt, args.artifact_receipt_sha256, args.config)) and not (
            args.artifact_receipt and args.config and re.fullmatch(SHA256, args.artifact_receipt_sha256 or "")):
        parser.error("CI config provenance requires --artifact-receipt, --artifact-receipt-sha256 and --config")
    if args.native and any((args.image, args.sha256, args.root_partuuid, args.artifact_receipt)):
        parser.error("candidate arguments cannot be used with --native")
    checks = {}
    report = {"checks": checks}
    try:
        capture(args, report, checks)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        report["capture_error"] = str(exc)
    checks["same_boot"] = bool(report.get("boot_id")) and optional_text(BOOT_ID) == report.get("boot_id")
    if not checks["same_boot"]:
        report.pop("firmware_table_evidence", None)
        for table in report.get("tables", {}).values():
            table["provenance"] = "observed, unverified"
    print(json.dumps(report, indent=2))
    return int("capture_error" in report or not checks or not all(checks.values()))


if __name__ == "__main__":
    sys.exit(main())
