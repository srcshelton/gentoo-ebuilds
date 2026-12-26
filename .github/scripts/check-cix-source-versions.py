#!/usr/bin/env python3
"""Compare CIX and Gentoo Linux base versions, retaining package revisions."""

from __future__ import annotations

import argparse
import json
import os
import re
import urllib.request
from http.client import HTTPException
from pathlib import Path

from cix_external_inputs import GENTOO_EBUILD, compact_gentoo_metadata
from cix_repo import MAINTAINED_LINES, SOURCE_EBUILD, release_ebuilds


UPSTREAM_API = (
    "https://api.github.com/repos/gentoo/gentoo/contents/"
    "sys-kernel/gentoo-sources?ref=master"
)
ACT_LATEST = "https://api.github.com/repos/nektos/act/releases/latest"
LAST_ASSESSED_ACT = "v0.2.99"  # Advance only after testing an official release.
ARMBIAN = "https://api.github.com/repos/armbian/build"
ARCHIVE = "patch/kernel/archive"
# Advance only after reviewing the CIX patch changes on both lines.
ARMBIAN_REVIEW = "6234e78761798bea81bd8613ecba9b2decd522d3"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    advisory = parser.add_mutually_exclusive_group()
    advisory.add_argument(
        "--armbian-only", action="store_true",
        help="advise on changes to the Armbian CIX patch trees",
    )
    advisory.add_argument(
        "--act-only", action="store_true",
        help="advise when an official act release needs artifact compatibility testing",
    )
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


def gentoo_versions(entries: object, *, lines=MAINTAINED_LINES) -> dict[str, dict[str, str]]:
    selected = {}
    for entry in compact_gentoo_metadata(entries, lines=lines):
        name = entry["name"]
        major, minor, _, _ = GENTOO_EBUILD.fullmatch(name).groups()
        version = name.removeprefix("gentoo-sources-").removesuffix(".ebuild")
        selected.setdefault(f"{major}.{minor}", {})[version.partition("-r")[0]] = version
    return selected


def fetch_upstream(url: str = UPSTREAM_API) -> object:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "cix-sources-version-check",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token := os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def armbian_series(ref):
    entries = fetch_upstream(f"{ARMBIAN}/contents/{ARCHIVE}?ref={ref}")
    if not isinstance(entries, list) or not entries or len(entries) >= 1000:
        raise ValueError("missing or potentially truncated archive listing")
    series = {}
    for entry in entries:
        name = entry["name"]
        if name.startswith("cix-") and entry["type"] == "dir":
            if not re.fullmatch(r"[a-zA-Z0-9_.-]+", name) or not re.fullmatch(r"[a-f0-9]{40}", entry["sha"]):
                raise ValueError("invalid CIX directory entry")
            series[name] = entry["sha"]
    return series


def armbian_changes(old, new):
    # Only expand changed Git trees. Match moves by identical blob, including
    # between kernel series. A rewrite plus rename appears as removal/addition.
    def paths(before, after):
        result = {}
        for name, sha in sorted(before.items()):
            if after.get(name) == sha:
                continue
            data = fetch_upstream(f"{ARMBIAN}/git/trees/{sha}?recursive=1")
            if data["truncated"] is not False or data["sha"] != sha:
                raise ValueError("incomplete CIX tree")
            for entry in data["tree"]:
                if entry["type"] == "blob":
                    result[f"{name}/{entry['path']}"] = entry["sha"]
        return result

    before, after = paths(old, new), paths(new, old)
    changes = [f"new series {name}" for name in sorted(new.keys() - old.keys())]
    changes.extend(f"removed series {name}" for name in sorted(old.keys() - new.keys()))
    added = sorted(after.keys() - before.keys())
    for path, blob in sorted(before.items()):
        if path in after:
            if blob != after[path]:
                changes.append(f"modified {path}")
        else:
            moved = next((p for p in added if after[p] == blob), None)
            if moved:
                changes.append(f"renamed {path} -> {moved}")
                added.remove(moved)
            else:
                changes.append(f"removed {path}")
    return changes + [f"added {path}" for path in added]


def check_armbian():
    try:
        head = fetch_upstream(f"{ARMBIAN}/commits/main")["sha"]
        if not re.fullmatch(r"[a-f0-9]{40}", head):
            raise ValueError("invalid Armbian revision")
        reviewed = armbian_series(ARMBIAN_REVIEW)
        if not reviewed:
            raise ValueError("missing reviewed CIX series")
        changes = armbian_changes(reviewed, armbian_series(head)) if head != ARMBIAN_REVIEW else []
    except (OSError, HTTPException, KeyError, ValueError, TypeError, AttributeError) as exc:
        message = f"Armbian CIX comparison unavailable ({type(exc).__name__}). Retry the maintenance check."
        details = ""
    else:
        if not changes:
            print(f"Armbian CIX trees unchanged since {ARMBIAN_REVIEW} at {head}.")
            return
        message = f"Review Armbian CIX changes since {ARMBIAN_REVIEW} at {head}."
        # Quote upstream filenames in both logs and the Markdown summary.
        details = f"\nhttps://github.com/armbian/build/tree/{head}/{ARCHIVE}\n\n"
        details += "\n".join("    " + ascii(change) for change in changes)
    print(f"::warning title=Armbian CIX maintenance::{message}")
    print(details)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as output:
            print(f"### Armbian CIX\n\n{message}\n{details}", file=output)


def check_act() -> None:
    try:
        release = fetch_upstream(ACT_LATEST)
    except (OSError, HTTPException, ValueError):
        print("::notice::Could not fetch the latest nektos/act release. Skipping the advisory.")
        return

    if not isinstance(release, dict) or any(release.get(key) is not False for key in ("draft", "prerelease")):
        print("::notice::No confirmed stable nektos/act release in the response.")
        return
    tag = release.get("tag_name")
    if not isinstance(tag, str) or not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
        print("::notice::Unrecognised nektos/act release tag. Skipping the advisory.")
        return

    def version(value: str) -> tuple[int, ...]:
        return tuple(map(int, value[1:].split(".")))

    if version(tag) <= version(LAST_ASSESSED_ACT):
        print(f"nektos/act {tag} is no newer than the last assessed release {LAST_ASSESSED_ACT}.")
        return

    message = (
        f"nektos/act {tag} is newer than the last assessed release {LAST_ASSESSED_ACT}. "
        "Requalify inter-job artifact uploads and downloads with ACT_CURRENT_ARTIFACTS=1 "
        "on native macOS and Docker. Verify the transferred files and SHA-256 checksums."
    )
    print(f"::warning title=act artifact compatibility::{message}")
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as output:
            print(f"### [act {tag}](https://github.com/nektos/act/releases/tag/{tag})\n\n{message}", file=output)


def main() -> None:
    args = parse_args()
    if args.armbian_only:
        check_armbian()
        return
    if args.act_only:
        check_act()
        return
    local = local_versions(args.package_dir)
    if args.upstream_json:
        upstream_data = json.loads(args.upstream_json.read_text(encoding="utf-8"))
    else:
        upstream_data = fetch_upstream()
    # Compare retained packages for presence as well, without making them
    # active build lines or requiring their series to track its newest release.
    packages = sorted(args.package_dir.glob("cix-sources-*.ebuild"))
    lines = {f"{m[1]}.{m[2]}" for p in packages if (m := SOURCE_EBUILD.fullmatch(p.name))}
    upstream = gentoo_versions(upstream_data, lines=lines)

    mismatches = []
    for line in MAINTAINED_LINES:
        if line not in local:
            continue
        local_version = local[line]
        local_base = local_version.partition("-r")[0]
        available = upstream.get(line, {})
        upstream_version = next(reversed(available.values()), None)
        counterpart = f"Gentoo {upstream_version}" if upstream_version else "upstream absent"
        status = f"Linux {line}: cix-sources {local_version}, {counterpart}"
        if not upstream_version:
            mismatches.append(f"missing Gentoo series: {status}")
        else:
            print(status)
            upstream_base = upstream_version.partition("-r")[0]
            if local_base != upstream_base:
                local_key = tuple(map(int, local_base.split(".")))
                upstream_key = tuple(map(int, upstream_base.split(".")))
                summary = "out of date" if local_key < upstream_key else "ahead of Gentoo metadata"
                mismatches.append(f"{summary}: {status}")
    for path in packages:
        match = SOURCE_EBUILD.fullmatch(path.name)
        if not match:
            continue
        version = path.stem.removeprefix("cix-sources-")
        base = version.partition("-r")[0]
        line = f"{match[1]}.{match[2]}"
        # The selected ebuild already received a version or missing-line diagnostic.
        if base == local.get(line, "").partition("-r")[0]:
            continue
        if base not in upstream.get(line, {}):
            mismatches.append(f"absent from Gentoo metadata: {path.name}")

    if mismatches:
        print("\n".join(mismatches))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
