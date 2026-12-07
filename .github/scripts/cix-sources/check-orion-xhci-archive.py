#!/usr/bin/env python3
"""Compare generated Orion full-profile AML against the kernel's admission hashes."""

import argparse
import hashlib
import re
from pathlib import Path

PROFILES = {
    ("o6", "1.2"): "o6_fw12",
    ("o6", "1.3"): "o6_fw13",
    ("o6n", "1.2"): "o6n_fw12",
}


def archive_digest(aml_dir):
    table_digests = []
    for path in aml_dir.glob("*.aml"):
        table = path.read_bytes()
        length = int.from_bytes(table[4:8], "little")
        if len(table) < 36 or length != len(table) or sum(table) % 256:
            raise ValueError(f"{path}: invalid ACPI table length or checksum")
        if table[:4] in (b"IORT", b"PPTT", b"MPAM"):
            continue
        # Use the same ACPI header fields and order-independent digest as the loader.
        table_digests.append(hashlib.sha256(table[:9] + table[10:28] + table[36:]).digest())
    return hashlib.sha256(b"".join(sorted(table_digests))).hexdigest()


def kernel_digest(source, name):
    declaration = re.search(
        rf"\bstatic const u8 {name}\[\] __initconst = \{{\s*((?:0x[0-9a-fA-F]{{2}},\s*){{32}})\}};",
        source,
    )
    if declaration is None:
        raise ValueError(f"missing 32-byte Orion xHCI admission hash {name}")
    return bytes(int(byte, 16) for byte in re.findall(r"0x([0-9a-fA-F]{2})", declaration[1])).hex()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tables_source", type=Path, help="patched drivers/acpi/tables.c")
    parser.add_argument("profile_root", type=Path, help="generated cix-acpi-table-upgrade directory")
    args = parser.parse_args()
    try:
        source = args.tables_source.read_text(encoding="utf-8")
        mismatched = False
        for (board, firmware), name in PROFILES.items():
            aml_dir = args.profile_root / board / firmware / "initramfs-dsdt/kernel/firmware/acpi"
            expected = kernel_digest(source, name)
            actual = archive_digest(aml_dir)
            if actual != expected:
                print(f"{board}/{firmware}: generated AML SHA-256 {actual}, kernel expects {expected}")
                mismatched = True
    except (OSError, ValueError) as error:
        raise SystemExit(str(error)) from None

    if mismatched:
        raise SystemExit("Review the changed AML and regenerate the Orion xHCI admission hashes.")
    print("Orion xHCI admission hashes match all three full profiles.")


if __name__ == "__main__":
    main()
