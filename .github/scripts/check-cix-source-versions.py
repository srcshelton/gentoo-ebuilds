#!/usr/bin/env python3
"""Compare CIX and Gentoo Linux base versions, retaining package revisions."""

from __future__ import annotations

import argparse
import json
import os
import urllib.request
from pathlib import Path

from cix_external_inputs import GENTOO_EBUILD, compact_gentoo_metadata
from cix_repo import MAINTAINED_LINES, RECOVERY_LINES, SOURCE_EBUILD, release_ebuilds


FROZEN_RECOVERY_BASE = "7.2.15"
UPSTREAM_API = (
    "https://api.github.com/repos/gentoo/gentoo/contents/"
    "sys-kernel/gentoo-sources?ref=master"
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
        "--upstream-json",
        type=Path,
        help="read a GitHub Contents API response from this file",
    )
    return parser.parse_args()


def local_versions(package_dir: Path) -> dict[str, str]:
    return {
        line: path.stem.removeprefix("cix-sources-")
        for line, (_, path) in release_ebuilds(package_dir).items()
    }


def gentoo_versions(entries: object) -> dict[str, dict[str, str]]:
    selected = {}
    for entry in compact_gentoo_metadata(entries):
        name = entry["name"]
        major, minor, _, _ = GENTOO_EBUILD.fullmatch(name).groups()
        version = name.removeprefix("gentoo-sources-").removesuffix(".ebuild")
        selected.setdefault(f"{major}.{minor}", {})[version.partition("-r")[0]] = version
    return selected


def fetch_upstream() -> list[dict[str, object]]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "cix-sources-version-check",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token := os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(UPSTREAM_API, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def main() -> None:
    args = parse_args()
    local = local_versions(args.package_dir)
    if args.upstream_json:
        upstream_data = json.loads(args.upstream_json.read_text(encoding="utf-8"))
    else:
        upstream_data = fetch_upstream()
    upstream = gentoo_versions(upstream_data)

    mismatches = []
    for line in (*MAINTAINED_LINES, *RECOVERY_LINES):
        if line not in local:
            continue
        local_version = local[line]
        local_base = local_version.partition("-r")[0]
        available = upstream.get(line, {})
        upstream_version = next(reversed(available.values()), None)
        counterpart = f"Gentoo {upstream_version}" if upstream_version else "upstream absent"
        status = f"Linux {line}: cix-sources {local_version}, {counterpart}"
        if local_base == FROZEN_RECOVERY_BASE:
            print(f"{status}; frozen recovery reference")
        elif not upstream_version:
            mismatches.append(f"missing Gentoo series: {status}")
        else:
            print(status)
            upstream_base = upstream_version.partition("-r")[0]
            if local_base != upstream_base:
                local_key = tuple(map(int, local_base.split(".")))
                upstream_key = tuple(map(int, upstream_base.split(".")))
                summary = "out of date" if local_key < upstream_key else "ahead of Gentoo metadata"
                mismatches.append(f"{summary}: {status}")
    for path in sorted(args.package_dir.glob("cix-sources-*.ebuild")):
        match = SOURCE_EBUILD.fullmatch(path.name)
        if not match:
            continue
        version = path.stem.removeprefix("cix-sources-")
        base = version.partition("-r")[0]
        line = f"{match[1]}.{match[2]}"
        # The selected ebuild already received a version or missing-line diagnostic.
        if base in (FROZEN_RECOVERY_BASE, local.get(line, "").partition("-r")[0]):
            continue
        if base not in upstream.get(line, {}):
            mismatches.append(f"absent from Gentoo metadata: {path.name}")

    if mismatches:
        print("\n".join(mismatches))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
