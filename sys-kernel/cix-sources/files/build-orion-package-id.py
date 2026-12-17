#!/usr/bin/env python3
"""Bind the Orion loader to the ACPI tables built with this kernel source package."""

import argparse
import hashlib
import struct
from pathlib import Path


def digest(table):
    # Match orion_table_digest(). The checksum covers the compiler ID and revision.
    return hashlib.sha256(table[:9] + table[10:28] + table[36:]).digest()


def check_topology(pptt, mpam):
    # Check the shared DSU contract here. The pinned firmware comparator checks
    # the complete per-CPU topology and the native producer independently.
    offset = 36
    caches = []
    while offset < len(pptt):
        kind, length = struct.unpack_from("BB", pptt, offset)
        if length < 4 or offset + length > len(pptt):
            raise ValueError("invalid PPTT node length")
        if kind == 1:
            if length != 28:
                raise ValueError("expected revision 3 cache nodes")
            flags, next_level, size, cache_id = struct.unpack_from("<III8xI", pptt, offset + 4)
            if flags & 0x80:
                caches.append((cache_id, next_level, size if flags & 1 else None))
        offset += length
    if pptt[8] != 3 or caches != [(1, 0, 12 * 1024 * 1024)]:
        raise ValueError("expected one 12 MiB shared cache with ID 1")
    if mpam is not None:
        # One memory-mapped controller, no IRQs, one cache resource linked to DSU.
        controller = struct.pack("<HBBIQI", 96, 0, 0, 1, 0x0f010000, 0x10000)
        resource = struct.pack("<IIIQII", 1, 1, 0, 1, 0, 0)
        if mpam[8] != 2 or mpam[36:] != controller + bytes(48) + resource:
            raise ValueError("expected DSU-only MPAM at 0x0f010000 linked to cache 1")


def package_ids(root, full, mpam):
    topology = {b"PPTT", b"MPAM"} if mpam else {b"PPTT"}
    sources = Path(__file__).with_name("acpi-table-upgrade")
    ids = {}
    for board in ("o6", "o6n"):
        for family in ("1.2", "1.3"):
            # Each selected supplemental source must produce one distinct SSDT.
            count = sum(1 for model in ("shared", board) for fw in ("shared", family)
                        for _ in (sources / model / fw / "ssdt").glob("*.asl"))
            for mode in (["initramfs", "initramfs-dsdt"] if full else ["initramfs"]):
                base = root / board / family / mode / "kernel/firmware/acpi"
                tables = {p.stem: p.read_bytes() for p in base.glob("*.aml")}
                for name, data in tables.items():
                    if len(data) < 36 or len(data) != int.from_bytes(data[4:8], "little") or sum(data) % 256:
                        raise ValueError(f"{base / name}: invalid ACPI table length or checksum")
                cpu = [t[:4] for t in tables.values() if t[:4] in (b"PPTT", b"MPAM")]
                if sorted(cpu) != sorted(topology):
                    raise ValueError(f"{base}: wrong or duplicate CPU tables")
                for sig in sorted(cpu):
                    name = sig.decode()
                    if tables.get(name, b"")[:4] != sig:
                        raise ValueError(f"{base}: missing {name}.aml")
                    identity = digest(tables[name])
                    if ids.setdefault(name.lower(), identity) != identity:
                        raise ValueError(f"{base}: inconsistent {name}")
                check_topology(tables["PPTT"], tables.get("MPAM"))
                if mode == "initramfs":
                    supplemental = tables
                    oem_ids = {t[10:24] for t in tables.values() if t[:4] == b"SSDT"}
                    if not count or len(oem_ids) != count or len(tables) != count + len(cpu):
                        raise ValueError(f"{base}: missing or duplicate supplemental tables")
                    continue
                required = {"DSDT": (b"DSDT", b"SKY1EDK2"), "S1XHCSCT": (b"SSDT", b"S1XHCSCT")}
                oem = "ORION" + board.upper()
                required[oem] = (b"SSDT", oem.encode())
                if family == "1.2" and "IORT" in tables:
                    required["IORT"] = (b"IORT", b"SKY1EDK2")
                for name, expected in required.items():
                    data = tables.get(name, b"")
                    if (data[:4], data[16:24].rstrip(b" \0")) != expected:
                        raise ValueError(f"{base}: invalid or missing {name}.aml")
                if {k: v for k, v in tables.items() if k not in required} != supplemental:
                    raise ValueError(f"{base}: supplemental tables differ from full profile")
                # Profile order and optional IORT and CPU choices do not affect xHCI.
                aml = sorted(digest(t) for t in tables.values() if t[:4] in (b"DSDT", b"SSDT"))
                ids[board + "_fw" + family.replace(".", "")] = hashlib.sha256(b"".join(aml)).digest()
    return ids


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--mpam", action="store_true")
    parser.add_argument("profiles", type=Path)
    parser.add_argument("header", type=Path)
    args = parser.parse_args()
    try:
        identities = package_ids(args.profiles, args.full, args.mpam)
    except (ValueError, struct.error) as exc:
        parser.error(str(exc))
    lines = ["/* Generated from the packaged Orion ACPI tables. */"]
    for name, value in identities.items():
        lines.append(f"\t.{name} = {{")
        for start in range(0, len(value), 8):
            lines.append("\t\t" + ", ".join(f"0x{x:02x}" for x in value[start:start + 8]) + ",")
        lines.append("\t},")
    args.header.write_text("\n".join(lines) + "\n", encoding="ascii")


if __name__ == "__main__":
    main()
