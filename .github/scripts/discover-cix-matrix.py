#!/usr/bin/env python3
"""Select the maintained CIX kernel ebuilds and expand CI matrices."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


from cix_repo import (DMA350_RESTRICTED_DEB_SUFFIX, DMA350_RESTRICTED_SUFFIX,
                      DMA350_RESTRICTED_VERSIONS, MAINTAINED_LINES,
                      UBUNTU_CONFIG_SEED_BY_LINE, release_ebuilds)


NPU_ABI_BY_LINE = {
    "6.18": "separate",
    "7.3": "separate",
}
UAPI_PREIMAGE_BOUNDARY_BY_LINE = {
    "6.18": "0001-mailbox-cix-add-audited-acpi-support.patch",
    "7.3": "0001-mailbox-cix-add-audited-acpi-support.patch",
}
UBUNTU_CONFIG_ARTIFACT_BY_SEED = {
    "6.17": "cix-ubuntu-config-6.17",
    "7.0": "cix-ubuntu-config-7.0",
}

BOARD_PROFILES = (
    {
        "board_profile": "o6-acpi",
        "board_package_base": "o6-acpi",
    },
    {
        "board_profile": "o6n-acpi",
        "board_package_base": "o6n-acpi",
    },
)
FIRMWARE_PROFILES = (
    {
        "firmware": "1.2",
        "firmware_package": "fw1.2",
        "acpi_table_upgrade": "dsdt",
        "acpi_initramfs_profile": "initramfs-dsdt",
    },
    {
        "firmware": "1.3",
        "firmware_package": "fw1.3",
        "acpi_table_upgrade": "ssdt",
        "acpi_initramfs_profile": "initramfs",
    },
)
CONFIG_FLAVOURS = (
    {
        "config_flavour": "generic",
        "config_package": "arm64",
    },
    {
        "config_flavour": "generic-64k",
        "config_package": "arm64-64k",
    },
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--package-dir",
        type=Path,
        default=Path("sys-kernel/cix-sources"),
        help="directory containing cix-sources ebuilds",
    )
    parser.add_argument(
        "--github-output",
        type=Path,
        help="also append compact matrix values to this GitHub output file",
    )
    parser.add_argument("--o6-ssdt-qualification", action="store_true",
                        help="also build the firmware 1.2 O6 64 KiB SSDT-only qualification images")
    parser.add_argument("--dma350-restricted", action="store_true",
                        help="build only the separately named restricted DMA350 candidates")
    return parser.parse_args()


def select_ebuilds(package_dir: Path, *, dma350_restricted: bool = False) -> list[dict[str, object]]:
    ebuilds = release_ebuilds(package_dir)
    selected = []
    for line in MAINTAINED_LINES:
        if line not in NPU_ABI_BY_LINE:
            raise SystemExit(f"Linux {line} has no declared NPU ABI")
        if line not in UAPI_PREIMAGE_BOUNDARY_BY_LINE:
            raise SystemExit(f"Linux {line} has no declared UAPI preimage boundary")
        if line not in UBUNTU_CONFIG_SEED_BY_LINE:
            raise SystemExit(f"Linux {line} has no declared Ubuntu configuration seed")

        seed = UBUNTU_CONFIG_SEED_BY_LINE[line]
        if seed not in UBUNTU_CONFIG_ARTIFACT_BY_SEED:
            raise SystemExit(f"Ubuntu configuration seed {seed} for Linux {line} has no artifact mapping")

        (major, minor, patch, revision), ebuild = ebuilds[line]
        pv = f"{major}.{minor}.{patch}"
        selected.append({
            "line": line,
            "pv": pv,
            "version": pv if revision == 0 else f"{pv}-r{revision}",
            "pr": f"r{revision}",
            "deb_revision": revision + 1,
            "deb_version": f"{pv}-{revision + 1}",
            "ebuild": ebuild.as_posix(),
            "npu_abi": NPU_ABI_BY_LINE[line],
            "uapi_preimage_boundary": UAPI_PREIMAGE_BOUNDARY_BY_LINE[line],
            "ubuntu_config_seed": seed,
            "ubuntu_config_artifact": UBUNTU_CONFIG_ARTIFACT_BY_SEED[seed],
        })
    if dma350_restricted:
        if {row["pv"] for row in selected} != DMA350_RESTRICTED_VERSIONS:
            raise SystemExit("Restricted DMA350 CI requires the Linux 6.18.67 and 7.3.8 candidates")
        for row in selected:
            row["dma350_restricted"] = True
            row["deb_version"] = f"{row['deb_version']}{DMA350_RESTRICTED_DEB_SUFFIX}"
    return selected


def expand_build_matrix(
    selected: list[dict[str, object]], *, o6_ssdt_qualification: bool = False
) -> dict[str, object]:
    include = []
    for kernel in selected:
        for board in BOARD_PROFILES:
            for firmware in FIRMWARE_PROFILES:
                for flavour in CONFIG_FLAVOURS:
                    entry = dict(kernel)
                    entry.update(
                        {
                            "board_profile": board["board_profile"],
                            "board_package": (
                                f"{board['board_package_base']}-"
                                f"{firmware['firmware_package']}-"
                                f"{flavour['config_package']}"
                            ),
                        }
                    )
                    entry.update(firmware)
                    if (
                        board["board_profile"] == "o6-acpi"
                        and firmware["firmware"] == "1.3"
                    ):
                        entry.update(
                            {
                                "acpi_table_upgrade": "dsdt",
                                "acpi_initramfs_profile": "initramfs-dsdt",
                            }
                        )
                    entry.update(flavour)
                    include.append(entry)
    if o6_ssdt_qualification:
        candidates = [row for row in include if row["board_package"] == "o6-acpi-fw1.2-arm64-64k"]
        if {row["line"] for row in candidates} != set(MAINTAINED_LINES):
            raise SystemExit("O6 SSDT-only qualification requires one variant per maintained line")
        for row in candidates:
            include.append(dict(row, board_package=row["board_package"] + "-ssdt",
                                acpi_table_upgrade="ssdt", acpi_initramfs_profile="initramfs"))
    for row in include:
        if row.get("dma350_restricted"):
            row["board_package"] = f"{row['board_package']}{DMA350_RESTRICTED_SUFFIX}"
    return {"include": include}


def expand_ubuntu_config_matrix(
    selected: list[dict[str, object]],
) -> dict[str, object]:
    artifacts: dict[str, str] = {}
    consumers: dict[str, list[str]] = {}
    for kernel in selected:
        seed = str(kernel["ubuntu_config_seed"])
        artifact = str(kernel["ubuntu_config_artifact"])
        existing = artifacts.setdefault(seed, artifact)
        consumers.setdefault(seed, []).append(str(kernel["line"]))
        if existing != artifact:
            raise SystemExit(
                f"Ubuntu configuration seed {seed} maps to conflicting "
                f"artifacts: {existing}, {artifact}"
            )

    include = [
        {
            "seed": seed,
            "artifact": artifacts[seed],
            "consumers": ",".join(consumers[seed]),
        }
        for seed in sorted(
            artifacts,
            key=lambda value: tuple(map(int, value.split("."))),
        )
    ]
    return {"include": include}


def main() -> None:
    args = parse_args()
    selected = select_ebuilds(args.package_dir, dma350_restricted=args.dma350_restricted)
    matrices = {
        "build": expand_build_matrix(selected, o6_ssdt_qualification=args.o6_ssdt_qualification),
        "validation": {"include": selected},
        "ubuntu_config": expand_ubuntu_config_matrix(selected),
    }
    print(json.dumps(matrices, indent=2))

    if args.github_output:
        with args.github_output.open("a", encoding="utf-8") as output:
            for name, matrix in matrices.items():
                value = json.dumps(matrix, separators=(",", ":"))
                output.write(f"{name}_matrix={value}\n")


if __name__ == "__main__":
    main()
