#!/usr/bin/env python3
"""Compare generated Orion full-profile AML against the kernel's admission hashes."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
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


# The firmware harness validates per-CPU paths, cache attributes and MPAM locators.
# Only compare bytes that are independent of the iasl compiler ID and revision.
FIRMWARE_BUILD = "9fec6e1ca97430979c80dddf8f04ceb457bf29b2"


def compare_firmware(repo, pptt, mpam):
    # Materialise the harness and its own source pins. Never import the checkout
    # or resolve source/unofficial/1.3/current from a moving local branch.
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        archive = subprocess.check_output(
            ["git", "-C", repo, "archive", FIRMWARE_BUILD, "scripts", "config"])
        subprocess.run(["tar", "-xf", "-"], input=archive, cwd=root, check=True)
        objects = subprocess.check_output(
            ["git", "-C", repo, "rev-parse", "--path-format=absolute", "--git-path", "objects"],
            text=True).strip()
        env = {k: v for k, v in os.environ.items() if not k.startswith(
            ("SOURCE_TEST_", "KERNEL_ACPI_", "GIT_", "PYTHON"))}
        env.update(GIT_ALTERNATE_OBJECT_DIRECTORIES=objects, PYTHONPATH="scripts",
                   KERNEL_ACPI_PPTT=str(pptt.resolve(strict=True)))
        if mpam:
            env["KERNEL_ACPI_MPAM"] = str(mpam.resolve(strict=True))
        subprocess.run(["git", "init", "-q"], cwd=root, env=env, check=True)
        refs = json.loads((root / "config/refs-unofficial.json").read_text())["refs"]
        updates = "".join(f"create refs/heads/{row['ref']} {row['object_id']}\n" for row in refs)
        subprocess.run(["git", "update-ref", "--stdin"], input=updates, cwd=root,
                       text=True, env=env, check=True)
        result = subprocess.run([sys.executable, "-m", "unittest", "-v",
                                 "tests.test_orion_pptt.OrionPpttTests.test_native_cpu_tables"],
                                cwd=root, env=env, text=True, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT)
        if result.returncode or not result.stdout.rstrip().endswith("\nOK"):
            raise ValueError(result.stdout)
        print(f"Packaged CPU tables passed firmware comparison at {FIRMWARE_BUILD}.")


def check_cpu_tables(profiles, has_mpam, firmware_repo=None):
    paths = []
    for board in ("o6", "o6n"):
        base = profiles / board / "1.2" / "initramfs-dsdt/kernel/firmware/acpi"
        pptt, mpam = base / "PPTT.aml", base / "MPAM.aml"
        if mpam.exists() != has_mpam:
            raise ValueError(f"{board}: MPAM presence disagrees with the kernel profile")
        pair = (pptt, mpam) if has_mpam else (pptt,)
        if paths and any(a.read_bytes() != b.read_bytes() for a, b in zip(paths, pair)):
            raise ValueError("O6 and O6N packaged CPU tables disagree")
        paths = pair
    if firmware_repo:
        compare_firmware(firmware_repo, paths[0], paths[1] if has_mpam else None)
    else:
        # Fast, offline CI path for the exact structures checked by the pinned test.
        for path, digest in zip(paths, ("55de458332bd91d84ed4173dc53154d434387cbc07534e80fc5ce9bb92ef8b81",
                                        "aff39ea6de46cd8e31bc7cc854d0b120e228a9c17399d4dd01a68079f84ad459")):
            table = path.read_bytes()
            if (len(table) < 36 or sum(table) % 256 or
                    hashlib.sha256(table[:9] + table[10:28] + table[36:]).hexdigest() != digest):
                raise ValueError(f"{path} changed; rerun with --firmware-repo before updating the check")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tables_source", type=Path, help="patched drivers/acpi/tables.c")
    parser.add_argument("profile_root", type=Path, help="generated cix-acpi-table-upgrade directory")
    parser.add_argument("--mpam", action="store_true", help="require paired MPAM on firmware 1.2")
    parser.add_argument("--firmware-repo", type=Path, help="run the pinned firmware comparison from local Git objects")
    args = parser.parse_args()
    try:
        source = args.tables_source.read_text(encoding="utf-8")
        check_cpu_tables(args.profile_root, args.mpam, args.firmware_repo)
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
