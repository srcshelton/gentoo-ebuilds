#!/usr/bin/env python3
"""Verify Orion executable AML and the independent cache and MPAM table identities."""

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
    ("o6n", "1.3"): "o6n_fw13",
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
        rf"\.{name} = \{{\s*((?:0x[0-9a-fA-F]{{2}},\s*){{32}})\}},",
        source,
    )
    if declaration is None:
        raise ValueError(f"missing generated Orion table digest {name}")
    return bytes(int(byte, 16) for byte in re.findall(r"0x([0-9a-fA-F]{2})", declaration[1])).hex()


# The firmware harness validates per-CPU paths, cache attributes and MPAM locators.
# Only compare bytes that are independent of the iasl compiler ID and revision.
FIRMWARE_BUILD = "9fec6e1ca97430979c80dddf8f04ceb457bf29b2"


def compare_firmware(repo, pptt, mpam, *, profiles=None, revision=FIRMWARE_BUILD):
    # Materialise the harness and its own source pins. Never import the checkout
    # or resolve source/unofficial/1.3/current from a moving local branch.
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        archive = subprocess.check_output(
            ["git", "-C", repo, "archive", revision, "scripts", "config"])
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
        if profiles:
            subprocess.run([sys.executable, "scripts/ci/compare_orion_acpi.py",
                            "--profiles", profiles.resolve(strict=True),
                            *(["--mpam"] if mpam else [])], cwd=root, env=env, check=True)
            print(f"Packaged profiles passed firmware comparison at {revision}.")
            return
        result = subprocess.run([sys.executable, "-m", "unittest", "-v",
                                 "tests.test_orion_pptt.OrionPpttTests.test_native_cpu_tables"],
                                cwd=root, env=env, text=True, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT)
        if result.returncode or not result.stdout.rstrip().endswith("\nOK"):
            raise ValueError(result.stdout)
        print(f"Packaged CPU tables passed firmware comparison at {FIRMWARE_BUILD}.")


def check_profiles(source, args):
    reference = {}
    expected = {b"PPTT": kernel_digest(source, "pptt")}
    if args.mpam:
        expected[b"MPAM"] = kernel_digest(source, "mpam")
    names = {s.decode().lower() for s in expected}
    if not args.supplemental_only:
        names.update(PROFILES.values())
    if sorted(names) != sorted(re.findall(r"\.(\w+) = \{", source)):
        raise ValueError("generated header disagrees with the selected profiles and CPU tables")
    modes = ["initramfs"] if args.supplemental_only else ["initramfs", "initramfs-dsdt"]
    for (board, family), name in PROFILES.items():
        for mode in modes:
            base = args.profile_root / board / family / mode / "kernel/firmware/acpi"
            full = mode == "initramfs-dsdt"
            digest = archive_digest(base)
            if full and digest != kernel_digest(source, name):
                raise ValueError(f"{base}: executable AML changed ({digest})")
            tables = {p.name: p.read_bytes() for p in base.glob("*.aml")}
            topology = {p: b for p, b in tables.items() if b[:4] in (b"PPTT", b"MPAM", b"IORT")}
            names = {sig.decode() + ".aml" for sig in expected}
            if full and family == "1.2" and "IORT.aml" in topology:
                names.add("IORT.aml")
            if set(topology) != names or any(b[:4] != p[:4].encode() for p, b in topology.items()):
                raise ValueError(f"{base}: unexpected topology inventory {sorted(topology)}")
            for sig, sha in expected.items():
                filename = sig.decode() + ".aml"
                table = tables[filename]
                if (hashlib.sha256(table[:9] + table[10:28] + table[36:]).hexdigest() != sha or
                        table != reference.setdefault(sig, base / filename).read_bytes()):
                    raise ValueError(f"{base / filename}: inconsistent topology payload")
            if not full:
                supplemental = tables
                if ("S1TZSNS.aml" not in tables or ("O6TZSNS.aml" in tables) != (board == "o6")
                        or any(b[:4] != b"SSDT" and b[:4] not in expected for b in tables.values())
                        or any(b[16:24].rstrip(b" \0") in (b"S1XHCSCT", b"ORIONO6", b"ORIONO6N")
                               for b in tables.values())):
                    raise ValueError(f"{base}: invalid supplemental scope")
            else:
                for replacement in ("DSDT", "ORION" + board.upper(), "S1XHCSCT", "IORT"):
                    tables.pop(replacement + ".aml", None)
                if tables != supplemental:
                    raise ValueError(f"{base}: full and supplemental payloads disagree")
    if args.firmware_repo:
        compare_firmware(args.firmware_repo, reference[b"PPTT"], reference.get(b"MPAM"))
        if args.compare_revision:
            compare_firmware(args.firmware_repo, reference[b"PPTT"], reference.get(b"MPAM"),
                             profiles=args.profile_root, revision=args.compare_revision)
    print("Orion packaged AML and CPU tables verified for both boards and firmware families.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tables_source", type=Path, help="patched drivers/acpi/tables.c")
    parser.add_argument("profile_root", type=Path, help="generated cix-acpi-table-upgrade directory")
    parser.add_argument("--mpam", action="store_true", help="require paired MPAM")
    parser.add_argument("--firmware-repo", type=Path, help="run the pinned firmware comparison from local Git objects")
    parser.add_argument("--all-profiles", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--supplemental-only", action="store_true", help="full replacements were not built")
    parser.add_argument("--compare-revision", help="also run the four-profile firmware comparator at an exact Git commit")
    args = parser.parse_args()
    if args.compare_revision is not None and (
            args.supplemental_only or not args.firmware_repo
            or not re.fullmatch(r"[0-9a-f]{40}", args.compare_revision)):
        parser.error("comparison requires full archives, --firmware-repo and a full commit ID")
    try:
        if '#include "cix-orion-package.h"' not in args.tables_source.read_text(encoding="utf-8"):
            raise ValueError("the loader does not include the compiled table identities")
        header = args.tables_source.with_name("cix-orion-package.h")
        check_profiles(header.read_text(encoding="ascii"), args)
    except (OSError, ValueError) as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
