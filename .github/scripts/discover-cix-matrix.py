#!/usr/bin/env python3
"""Select the maintained CIX kernel ebuilds and expand CI matrices."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


from cix_repo import MAINTAINED_LINES, PUBLISHED_DEB_REVISIONS, UBUNTU_CONFIG_SEED_BY_LINE, release_ebuilds


# Both maintained stacks expose the separate NPU backends. The source
# validator verifies the ABI and stops UAPI replay at this exact patch.
UAPI_PREIMAGE_BOUNDARY = "vendor-0001-mailbox-cix-add-audited-acpi-support.patch"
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
                        help="also build the firmware 1.2 O6 64 KiB supplemental qualification images")
    parser.add_argument("--o6n-full-qualification", action="store_true",
                        help="also validate firmware 1.3 O6N 64 KiB full-profile images")
    parser.add_argument("--only-line", choices=MAINTAINED_LINES,
                        help="limit incremental work to a proven line-specific change")
    parser.add_argument("--shard-validation", action="store_true",
                        help="split independent compiler checks onto separate runners")
    return parser.parse_args()


def select_ebuilds(package_dir: Path) -> list[dict[str, object]]:
    ebuilds = release_ebuilds(package_dir)
    selected = []
    for line in MAINTAINED_LINES:
        if line not in UBUNTU_CONFIG_SEED_BY_LINE:
            raise SystemExit(f"Linux {line} has no declared Ubuntu configuration seed")

        seed = UBUNTU_CONFIG_SEED_BY_LINE[line]
        (major, minor, patch, revision), ebuild = ebuilds[line]
        pv = f"{major}.{minor}.{patch}"
        deb_revision = PUBLISHED_DEB_REVISIONS.get(pv, 0) + 1
        selected.append({
            "line": line,
            "pv": pv,
            "version": ebuild.stem.removeprefix("cix-sources-"),
            "pr": f"r{revision}",
            "deb_revision": deb_revision,
            "deb_version": f"{pv}-{deb_revision}",
            "ebuild": ebuild.as_posix(),
            "npu_abi": "separate",
            "uapi_preimage_boundary": UAPI_PREIMAGE_BOUNDARY,
            "ubuntu_config_seed": seed,
            "ubuntu_config_artifact": f"cix-ubuntu-config-{seed}",
        })
    return selected


def expand_build_matrix(
    selected: list[dict[str, object]], *, o6_ssdt_qualification: bool = False,
    o6n_full_qualification: bool = False,
) -> dict[str, object]:
    include = []
    for kernel in selected:
        tables = Path(kernel["ebuild"]).parent / "files/acpi-table-upgrade"
        for board in ("o6", "o6n"):
            for firmware in ("1.2", "1.3"):
                profile = tables / board / firmware
                if not (profile / "ssdt").is_dir():
                    raise SystemExit(f"missing Orion ACPI profile: {profile}")
                # Keep the prebuilt O6N 1.3 default supplemental during review.
                full = (board, firmware) != ("o6n", "1.3") and (profile / "dsdt").is_dir()
                for flavour in CONFIG_FLAVOURS:
                    entry = dict(kernel)
                    entry.update(
                        board_profile=f"{board}-acpi",
                        board_package=f"{board}-acpi-fw{firmware}-{flavour['config_package']}",
                        firmware=firmware,
                        firmware_package=f"fw{firmware}",
                        acpi_table_upgrade="dsdt" if full else "ssdt",
                        acpi_initramfs_profile="initramfs-dsdt" if full else "initramfs",
                    )
                    entry.update(flavour)
                    include.append(entry)
    for enabled, base, suffix, mode in (
        (o6_ssdt_qualification, "o6-acpi-fw1.2-arm64-64k", "ssdt", "ssdt"),
        (o6n_full_qualification, "o6n-acpi-fw1.3-arm64-64k", "full", "dsdt"),
    ):
        if not enabled:
            continue
        candidates = [row for row in include if row["board_package"] == base]
        if {row["line"] for row in candidates} != set(MAINTAINED_LINES):
            raise SystemExit(f"{base} qualification requires one variant per maintained line")
        for row in candidates:
            if mode == "dsdt":
                tables = Path(row["ebuild"]).parent / "files/acpi-table-upgrade"
                if not (tables / "o6n/1.3/dsdt/DSDT.asl").is_file():
                    raise SystemExit("O6N 1.3 full qualification requires its replacement DSDT")
            include.append(dict(row, board_package=f"{base}-{suffix}", acpi_table_upgrade=mode,
                                acpi_initramfs_profile="initramfs-dsdt" if mode == "dsdt" else "initramfs"))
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


def build_matrices(args):
    selected = select_ebuilds(args.package_dir)
    # Check the complete policy before narrowing any incremental matrix.
    builds = expand_build_matrix(
        selected, o6_ssdt_qualification=args.o6_ssdt_qualification,
        o6n_full_qualification=args.o6n_full_qualification,
    )
    if args.only_line:
        selected = [row for row in selected if row["line"] == args.only_line]
        builds["include"] = [row for row in builds["include"] if row["line"] == args.only_line]
    validations = selected
    if args.shard_validation:
        validations = [dict(row, shard=group) for row in selected for group in ("board", "strict")]
    return {
        "build": builds,
        "validation": {"include": validations},
        "ubuntu_config": expand_ubuntu_config_matrix(selected),
    }


def main() -> None:
    args = parse_args()
    matrices = build_matrices(args)
    print(json.dumps(matrices, indent=2))

    if args.github_output:
        with args.github_output.open("a", encoding="utf-8") as output:
            for name, matrix in matrices.items():
                value = json.dumps(matrix, separators=(",", ":"))
                output.write(f"{name}_matrix={value}\n")


if __name__ == "__main__":
    main()
