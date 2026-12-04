#!/usr/bin/env python3
"""Validate Sky1 DMA mappings and attribute faults in an explicit SMMU namespace.

Only reads supplied ACPI/FDT data; never probes MMIO or changes firmware.
SID, SSID/PASID and device-local ASID are separate identifiers.
"""

import argparse
import json
import re
import struct
from pathlib import Path

PCIE_BASE = 0x0B010000
MMHUB_BASE = 0x0B1B0000
PCIE_RANGES = ((0x0000, 0x2FFF, "x1_0"), (0x3000, 0x5FFF, "x1_1"),
               (0x6000, 0x8FFF, "x2"), (0x9000, 0xBFFF, "x4"),
               (0xC000, 0xFFFF, "x8"))
EXPECTED = {"NPU0": {0x1E}, "ISPM": {0x1F}, "CBD0": {0x21}, "CBD2": {0x22}}
for _index in range(5):
    EXPECTED[f"DPU{_index}"] = {_index * 6 + offset for offset in (0, 1, 3, 4, 5)}
    EXPECTED[f"AEU{_index}"] = {_index * 6 + 2}


def iort_mappings(data):
    """Return device mappings, keeping SMMU references separate from ITS IDs."""
    if len(data) < 48 or data[:4] != b"IORT":
        raise ValueError("not a complete IORT table")
    if struct.unpack_from("<I", data, 4)[0] != len(data) or sum(data) & 255:
        raise ValueError("invalid IORT length or checksum")
    count, start = struct.unpack_from("<II", data, 36)
    if start < 48 or start >= len(data):
        raise ValueError("invalid IORT node offset")
    nodes = {}
    offset = start
    for _ in range(count):
        if offset + 16 > len(data):
            raise ValueError("truncated IORT node header")
        kind, length = struct.unpack_from("<BH", data, offset)
        nmap, mapoff = struct.unpack_from("<II", data, offset + 8)
        if length < 16 or offset + length > len(data):
            raise ValueError("invalid IORT node length")
        minimum = {1: 30, 2: 36, 4: 68}.get(kind, 16)
        if length < minimum or (nmap and (mapoff < minimum or mapoff + nmap * 20 > length)):
            raise ValueError("IORT mappings overlap a node body or exceed its bounds")
        name = None
        if kind == 1:
            end = offset + (mapoff if nmap else length)
            raw = data[offset + 29:end]
            if b"\0" not in raw:
                raise ValueError("unterminated IORT component name")
            name = raw.split(b"\0")[0].decode("ascii")
        elif kind == 2:
            name = f"PCI segment {struct.unpack_from('<I', data, offset + 28)[0]}"
        base = struct.unpack_from("<Q", data, offset + 16)[0] if kind == 4 else None
        maps = [struct.unpack_from("<IIIII", data, offset + mapoff + i * 20)
                for i in range(nmap)]
        nodes[offset] = (kind, name, base, maps)
        offset += length
    if offset != len(data):
        raise ValueError("IORT node count does not cover the table")
    result = []
    for kind, name, _base, maps in nodes.values():
        for first, extra, output, ref, flags in maps:
            if ref not in nodes or flags & ~1:
                raise ValueError("invalid IORT mapping reference or flags")
            if first + extra > 0xFFFFFFFF or output + (0 if flags & 1 else extra) > 0xFFFFFFFF:
                raise ValueError("IORT mapping range overflows")
            target = nodes[ref]
            if kind not in (1, 2) or target[0] != 4:
                continue
            result.append({"name": name, "smmu_base": target[2], "input": first,
                           "count": extra + 1, "sid": output, "single": bool(flags & 1)})
    return result


def validate_iort(data, firmware):
    mappings = iort_mappings(data)
    if firmware == "1.2":
        pci = [item for item in mappings if item["name"].startswith("PCI segment")]
        expected_pci = {"name": "PCI segment 0", "smmu_base": PCIE_BASE,
                        "input": 0, "count": 0x10000, "sid": 0, "single": False}
        if pci != [expected_pci]:
            raise ValueError("firmware 1.2 PCI RID/SID identity mapping changed")

        actual = {}
        for item in mappings:
            name = item["name"].split(".")[-1]
            if name not in EXPECTED:
                continue
            if item["smmu_base"] != MMHUB_BASE or not item["single"] or item["count"] != 1:
                raise ValueError(f"{name}: wrong SMMU namespace or mapping form")
            entries = actual.setdefault(name, [])
            entries.append(item["sid"])
        if not any(m["name"] == "PCI segment 0" for m in mappings):
            raise ValueError("missing firmware 1.2 PCI SMMU mapping")
        for name, expected in EXPECTED.items():
            entries = actual.get(name, [])
            if set(entries) != expected or len(entries) != len(expected):
                raise ValueError(f"{name}: expected SIDs {sorted(expected)}, got {entries}")
    # Firmware 1.3 does not supply an overlay IORT. A supplied live table is
    # structurally validated, but never forced into the firmware 1.2 topology.
    return mappings


def fdt_nodes(data):
    """Read DTB properties without depending on host dtc or Python packages."""
    if len(data) < 40:
        raise ValueError("truncated DTB header")
    magic, total, off_struct, off_strings, _, version, _, _, strings_size, struct_size = struct.unpack_from(
        ">10I", data)
    if magic != 0xD00DFEED or total != len(data) or version < 17:
        raise ValueError("unsupported or invalid DTB header")
    if off_struct < 40 or off_strings < 40 or off_struct + struct_size > total or off_strings + strings_size > total:
        raise ValueError("DTB block outside table")
    strings = data[off_strings:off_strings + strings_size]
    end = off_struct + struct_size
    pos, stack, nodes = off_struct, [], {}
    while pos + 4 <= end:
        token = struct.unpack_from(">I", data, pos)[0]
        pos += 4
        if token == 1:
            nul = data.find(b"\0", pos, end)
            if nul < 0:
                raise ValueError("unterminated DT node name")
            stack.append(data[pos:nul].decode("ascii"))
            path = "/" + "/".join(stack[1:])
            if path in nodes:
                raise ValueError("duplicate DT node")
            nodes[path] = {}
            pos = (nul + 4) & ~3
        elif token == 2:
            if not stack:
                raise ValueError("unbalanced DT nodes")
            stack.pop()
        elif token == 3:
            if not stack or pos + 8 > end:
                raise ValueError("invalid DT property header")
            length, nameoff = struct.unpack_from(">II", data, pos)
            pos += 8
            nul = strings.find(b"\0", nameoff)
            if nameoff >= len(strings) or nul < 0 or pos + length > end:
                raise ValueError("invalid DT property bounds")
            name = strings[nameoff:nul].decode("ascii")
            props = nodes["/" + "/".join(stack[1:])]
            if name in props:
                raise ValueError("duplicate DT property")
            props[name] = data[pos:pos + length]
            pos = (pos + length + 3) & ~3
        elif token == 4:
            continue
        elif token == 9:
            if stack:
                raise ValueError("unbalanced DT nodes at end")
            return nodes
        else:
            raise ValueError("invalid DT structure token")
    raise ValueError("missing DT end token")


def cells(raw):
    if len(raw) % 4:
        raise ValueError("unaligned DT cells")
    return list(struct.unpack(f">{len(raw) // 4}I", raw))


def dt_mappings(data):
    nodes = fdt_nodes(data)
    handles = {}
    for path, props in nodes.items():
        if "phandle" in props:
            values = cells(props["phandle"])
            if len(values) != 1 or values[0] in handles or not values[0]:
                raise ValueError("invalid or duplicate DT phandle")
            handles[values[0]] = path
    def enabled(path):
        while True:
            if nodes[path].get("status", b"okay\0") not in (b"okay\0", b"ok\0"):
                return False
            if path == "/":
                return True
            path = path.rsplit("/", 1)[0] or "/"

    def provider(handle, path):
        if handle not in handles or not enabled(handles[handle]):
            raise ValueError(f"{path}: missing or disabled IOMMU provider")
        target = nodes[handles[handle]]
        if cells(target.get("#iommu-cells", b"")) != [1]:
            raise ValueError(f"{path}: expected one SID cell for Sky1 SMMU")
        if b"arm,smmu-v3\0" not in target.get("compatible", b""):
            raise ValueError(f"{path}: provider is not SMMUv3")
        reg = cells(target.get("reg", b""))
        parent = handles[handle].rsplit("/", 1)[0] or "/"
        ac = cells(nodes[parent].get("#address-cells", b"\0\0\0\2"))
        if len(ac) != 1 or ac[0] not in (1, 2) or len(reg) < ac[0]:
            raise ValueError("invalid SMMU reg address")
        base = reg[0] if ac[0] == 1 else (reg[0] << 32) | reg[1]
        while parent != "/":
            if "ranges" not in nodes[parent] or nodes[parent]["ranges"]:
                raise ValueError("DT bus requires explicit identity ranges")
            parent = parent.rsplit("/", 1)[0] or "/"
        return base

    result = []
    for path, props in nodes.items():
        if not enabled(path):
            continue
        specifiers = cells(props.get("iommus", b""))
        while specifiers:
            handle = specifiers.pop(0)
            base = provider(handle, path)
            if not specifiers:
                raise ValueError("truncated DT IOMMU specifier")
            result.append({"name": path, "smmu_base": base, "input": 0, "count": 1,
                           "sid": specifiers.pop(0), "single": True})
        imap = cells(props.get("iommu-map", b""))
        if len(imap) % 4:
            raise ValueError("truncated DT iommu-map")
        if imap and cells(props.get("iommu-map-mask", b"\0\0\xff\xff")) != [0xFFFF]:
            raise ValueError("Sky1 PCI RID mask must preserve all 16 bits")
        for pos in range(0, len(imap), 4):
            first, handle, sid, count = imap[pos:pos + 4]
            base = provider(handle, path)
            if not count or first + count > 0x10000 or sid + count > 0x10000:
                raise ValueError("DT PCI mapping range outside 16-bit RID/SID space")
            if base == PCIE_BASE and (first != sid or not any(
                    lo <= first <= first + count - 1 <= hi for lo, hi, _ in PCIE_RANGES)):
                raise ValueError("DT PCI mapping changes Sky1 RID identity or crosses a controller partition")
            result.append({"name": path, "smmu_base": base, "input": first,
                           "count": count, "sid": sid, "single": False})
    return result


def validate_pcie_bus_ranges(text):
    """Check both firmware host models against Table 7-1 RID partitions."""
    text = re.sub(r"/\*.*?\*/|//[^\n]*", "", text, flags=re.S)
    result = []
    def integer(value):
        value = value.strip()
        if value in ("Zero", "One"):
            return {"Zero": 0, "One": 1}[value]
        return int(value, 0)

    for match in re.finditer(r"Device\s*\(\s*(\w+)\s*\)\s*\{", text):
        pos, depth = match.end(), 1
        while depth and pos < len(text):
            depth += (text[pos] == "{") - (text[pos] == "}")
            pos += 1
        body = text[match.end():pos - 1]
        if not re.search(r'Name\s*\(_HID,\s*"PNP0A08"', body):
            continue
        for resource in re.finditer(r"WordBusNumber\s*\(([^)]*)\)", body):
            fields = resource.group(1).split(",")
            if len(fields) < 9:
                raise ValueError("truncated ACPI PCI bus resource")
            lo, hi, translation, length = map(integer, fields[5:9])
            if not 0 <= lo <= hi <= 255 or length != hi - lo + 1 or translation:
                raise ValueError("invalid ACPI PCI bus resource")
            partition = next((name for first, last, name in PCIE_RANGES
                              if first <= lo << 8 and ((hi << 8) | 255) <= last), None)
            if not partition:
                raise ValueError("ACPI PCI bus range crosses a Sky1 controller SID partition")
            result.append({"device": match.group(1), "first_bus": lo, "last_bus": hi,
                           "controller": partition})
    if {item["controller"] for item in result} != {item[2] for item in PCIE_RANGES}:
        raise ValueError("ACPI profile does not describe all five Sky1 PCI bus partitions")
    return result


def attribute(mappings, base, sid):
    if not 0 <= sid <= 0xFFFFFFFF:
        raise ValueError("SID outside 32-bit range")
    if not 0 <= base <= 0xFFFFFFFFFFFFFFFF:
        raise ValueError("SMMU address outside 64-bit range")
    names = []
    for item in mappings:
        length = 1 if item["single"] else item["count"]
        if item["smmu_base"] == base and item["sid"] <= sid < item["sid"] + length:
            label = item["name"]
            if base == MMHUB_BASE:
                # Table 7-1 identifies the DPU; section 6.2.5 identifies
                # its individual normal/protected processing-unit streams.
                master = re.fullmatch(r"(DPU|AEU)([0-4])", label.split(".")[-1])
                if master:
                    offset = sid - int(master.group(2)) * 6
                    roles = {0: "LPU0 non-protected", 1: "LPU1 non-protected",
                             2: "ADU non-protected", 3: "LPU0 protected",
                             4: "LPU1 protected", 5: "ADU protected"}
                    allowed = (0, 1, 3, 4, 5) if master.group(1) == "DPU" else (2,)
                    if offset in allowed:
                        label += " " + roles[offset]
            if not item["single"]:
                rid = item["input"] + sid - item["sid"]
                label += f" RID {rid >> 8:02x}:{(rid >> 3) & 31:02x}.{rid & 7}"
                if base == PCIE_BASE:
                    label += " " + next((name for lo, hi, name in PCIE_RANGES if lo <= sid <= hi), "unknown partition")
            names.append(label)
    return sorted(set(names))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--firmware", choices=("1.2", "1.3"), required=True)
    parser.add_argument("--iort", type=Path)
    parser.add_argument("--dtb", type=Path)
    parser.add_argument("--dsdt", type=Path, help="also validate selected board/profile PCI bus ranges")
    parser.add_argument("--smmu-base", type=lambda v: int(v, 0))
    parser.add_argument("--sid", type=lambda v: int(v, 0))
    parser.add_argument("--ssid", type=lambda v: int(v, 0))
    args = parser.parse_args()
    if bool(args.iort) == bool(args.dtb):
        parser.error("supply exactly one --iort or --dtb from the selected firmware")
    if (args.smmu_base is None) != (args.sid is None):
        parser.error("fault attribution needs both --smmu-base and --sid")
    if args.ssid is not None and (args.sid is None or not 0 <= args.ssid <= 0xFFFFF):
        parser.error("SSID/PASID needs a SID and must fit 20 bits")
    try:
        mappings = (validate_iort(args.iort.read_bytes(), args.firmware) if args.iort
                    else dt_mappings(args.dtb.read_bytes()))
        result = {"firmware": args.firmware, "mappings": mappings,
                  "coverage": "device mappings present" if mappings else "no enabled DMA mappings in supplied data"}
        if args.dsdt:
            result["pcie_bus_ranges"] = validate_pcie_bus_ranges(args.dsdt.read_text())
        if args.sid is not None:
            result["fault"] = {"smmu_base": args.smmu_base, "sid": args.sid,
                               "ssid": args.ssid, "sources": attribute(mappings, args.smmu_base, args.sid)}
        print(json.dumps(result, indent=2))
    except (ValueError, OSError, UnicodeError, struct.error) as error:
        parser.exit(1, f"error: {error}\n")


if __name__ == "__main__":
    main()
