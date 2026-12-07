#!/usr/bin/env python3
"""Validate a retained CIX external-input bundle."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from cix_external_inputs import (
    acpica_source,
    compact_gentoo_metadata,
    load_json,
    validate_directory,
    write_checksums,
)
from cix_repo import MAINTAINED_LINES


GENTOO_METADATA = Path("gentoo-sources/contents.json")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--max-age-days", type=int)
    parser.add_argument(
        "--acpica-floor", type=Path,
        help="prefer ACPICA metadata from this fallback bundle if it is newer",
    )
    parser.add_argument(
        "--gentoo-fallback", type=Path,
        help="use repository Gentoo metadata if the retained producer did not cover maintained lines",
    )
    return parser.parse_args()


def apply_acpica_floor(root: Path, fallback: Path) -> None:
    retained_version, _, _ = acpica_source(root)
    try:
        fallback_version, _, _ = acpica_source(fallback)
        if fallback_version <= retained_version:
            return
        validate_directory(fallback)
    except (OSError, ValueError) as error:
        print(f"::warning::Invalid repository fallback; retaining ACPICA {retained_version}: {error}")
        return
    replace_component(root, fallback, "acpica", Path("acpica/latest-release.json"))
    print(f"Selected repository ACPICA {fallback_version} over retained {retained_version}")


def gentoo_covers_maintained_lines(root: Path) -> bool:
    retention = load_json(root / "retention.json")
    record = retention["components"]["gentoo-sources"]
    if "compaction_scope" in record:
        scope = record["compaction_scope"]
        return (isinstance(scope, list) and all(isinstance(line, str) for line in scope)
                and all(line in scope for line in MAINTAINED_LINES))

    # Legacy producers only establish coverage for lines actually retained.
    entries = compact_gentoo_metadata(load_json(root / GENTOO_METADATA))
    return all(any(entry["name"].startswith(f"gentoo-sources-{line}.") for entry in entries)
               for line in MAINTAINED_LINES)


def apply_gentoo_fallback(root: Path, fallback: Path) -> None:
    if gentoo_covers_maintained_lines(root):
        return
    try:
        validate_directory(fallback)
        if not gentoo_covers_maintained_lines(fallback):
            raise ValueError("repository Gentoo metadata lacks maintained-line coverage")
    except (OSError, ValueError) as error:
        print(f"::warning::Gentoo coverage is unverified; retaining artifact metadata: {error}")
        return
    replace_component(root, fallback, "gentoo-sources", GENTOO_METADATA)
    print("Selected repository Gentoo metadata because artifact coverage is unverified")


def replace_component(root: Path, fallback: Path, component: str, relative: Path) -> None:
    shutil.copyfile(fallback / relative, root / relative)
    retention_path = root / "retention.json"
    retention = load_json(retention_path)
    fallback_retention = load_json(fallback / "retention.json")
    retention["components"][component] = fallback_retention["components"][component]
    retention_path.write_text(
        json.dumps(retention, indent=2, sort_keys=True) + "\n", encoding="utf-8",
    )
    write_checksums(root)
    validate_directory(root)


def main() -> None:
    args = parse_args()
    try:
        validate_directory(args.directory, args.max_age_days)
        if args.acpica_floor:
            apply_acpica_floor(args.directory, args.acpica_floor)
        if args.gentoo_fallback:
            apply_gentoo_fallback(args.directory, args.gentoo_fallback)
    except (OSError, ValueError) as error:
        raise SystemExit(error) from error
    print(f"Validated retained external inputs in {args.directory}")


if __name__ == "__main__":
    main()
