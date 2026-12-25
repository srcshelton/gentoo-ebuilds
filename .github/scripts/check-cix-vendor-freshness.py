#!/usr/bin/env python3
"""Check the vendor patch directories consumed by maintained CIX kernels."""

import argparse
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from time import sleep

from cix_repo import MAINTAINED_LINES, PACKAGE, release_ebuilds

CIX_VENDOR = "https://github.com/cixtech/cix-linux-main"
UPSTREAM_BRANCHES = {CIX_VENDOR: "main"}
RETIREMENTS = {
    (CIX_VENDOR, "patches-7.1"): (
        "c50170aae637b6eddb6213487d4f615a3f1d5f04",
        "520a35aaafd8e31d45fee212728dbfd9fe9056c4",
    ),
}
ARCHIVE = re.compile(
    r"(https://github\.com/[\w.-]+/([\w.-]+))/archive/\$\{EGIT_CIX_COMMIT\}\.tar\.gz"
)
ARCHIVE_NAME = "${PN}-cix-${EGIT_CIX_COMMIT:0:7}.tar.gz"
KERNEL_URIS = {"${KERNEL_URI}", "${GENPATCHES_URI}", "${ARCH_URI}"}
COMMIT_SHA = re.compile(r"[0-9a-f]{40}")


class Finding(Exception):
    def __init__(self, status, detail):
        super().__init__(detail)
        self.status = status


class GitError(Exception):
    pass


def literal(source, key, status, *, multiline=False, local=False):
    # Reject additional assignment forms, including writes after shell separators.
    statements = re.sub(r"(?m)^[ \t]*#.*$", "", source)
    candidates = re.findall(
        rf"(?<![\w/.-]){key}(?:\[[^\n]*?\])?[ \t]*\+?=",
        statements,
    )
    prefix = r"[ \t]*local[ \t]+" if local else ""
    contents = r'[^"]*' if multiline else r'[^"\n]*'
    matches = re.findall(
        rf'^{prefix}{key}="({contents})"(?:[ \t]+#[^\n]*)?[ \t]*$',
        source,
        re.MULTILINE,
    )
    if len(candidates) != 1 or len(matches) != 1:
        raise Finding(status, f"expected one literal {key} assignment")
    return matches[0]


@dataclass
class Kernel:
    line: str
    version: str
    ebuild: Path
    repository: str = "-"
    branch: str = "-"
    directory: str = "-"
    pin: str = "-"
    target: str = "-"
    retired: bool = False

    def read_metadata(self):
        source = self.ebuild.read_text(encoding="utf-8")
        errors = []
        try:
            tokens = literal(source, "SRC_URI", "UNVERIFIABLE", multiline=True).split()
            archive = ARCHIVE.fullmatch(tokens[0]) if tokens else None
            if (
                not archive
                or tokens[1:3] != ["->", ARCHIVE_NAME]
                or not KERNEL_URIS.issuperset(tokens[3:])
            ):
                raise Finding("UNVERIFIABLE", "expected one literal pinned GitHub archive and only known kernel-2 inputs in SRC_URI")
            self.repository = archive[1]
            self.branch = UPSTREAM_BRANCHES.get(self.repository, "-")
            if self.branch == "-":
                raise Finding("UNVERIFIABLE", "declare the upstream branch for this vendor repository")
        except Finding as error:
            errors.append(error)

        try:
            path = literal(source, "cix_patch_dir", "INVALID DIRECTORY", local=True)
            directory = re.fullmatch(
                r"\$\{WORKDIR\}/([\w.-]+)-\$\{EGIT_CIX_COMMIT\}/(patches-[0-9]+\.[0-9]+)", path,
            )
            if not directory:
                raise Finding("INVALID DIRECTORY", "expected a patch directory under the pinned archive")
            self.directory = directory[2]
            if self.repository != "-" and directory[1] != self.repository.rsplit("/", 1)[-1]:
                raise Finding("INVALID DIRECTORY", "cix_patch_dir does not match the SRC_URI archive")
        except Finding as error:
            errors.append(error)

        self.retired = (self.repository, self.directory) in RETIREMENTS

        try:
            pin = literal(source, "EGIT_CIX_COMMIT", "INVALID PIN")
            if not COMMIT_SHA.fullmatch(pin):
                raise Finding("INVALID PIN", "EGIT_CIX_COMMIT must be a full lowercase Git SHA")
            self.pin = pin
        except Finding as error:
            errors.append(error)
        if errors:
            raise Finding(errors[0].status, ". ".join(map(str, errors)))


def git(directory, *args, timeout=20, allowed=(0,), input_text=None):
    try:
        result = subprocess.run(
            ["git", "--no-replace-objects", "-C", str(directory), *args],
            input=input_text,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        )
    except subprocess.TimeoutExpired as error:
        raise GitError(f"git {args[0]} timed out after {timeout}s") from error
    except OSError as error:
        raise GitError(str(error)) from error
    if result.returncode not in allowed:
        detail = " ".join(result.stderr.split())
        raise GitError(f"git {args[0]} exited {result.returncode}: {detail}")
    return result


def clone(repository, scratch):
    destination = Path(tempfile.mkdtemp(dir=scratch)) / "vendor.git"
    for attempt in range(1, 4):
        try:
            git(scratch, "clone", "--bare", "--", repository, str(destination), timeout=90)
            return destination
        except GitError as error:
            if destination.exists():
                shutil.rmtree(destination)
            if attempt == 3:
                raise GitError(f"live clone failed after {attempt} attempts: {error}") from error
            print(f"{repository}: live clone attempt {attempt} failed ({error}); retrying", flush=True)
            sleep(attempt)


class Snapshot:
    def __init__(self, directory, branch):
        self.directory = directory
        self.head = self.git("rev-parse", "--verify", f"refs/heads/{branch}^{{commit}}").strip()
        if self.git("rev-parse", "--is-shallow-repository").strip() != "false":
            raise GitError("vendor clone is shallow")

    def git(self, *args, **kwargs):
        return git(self.directory, *args, **kwargs).stdout

    def ancestor(self, older, newer):
        return git(self.directory, "merge-base", "--is-ancestor", older, newer, allowed=(0, 1)).returncode == 0

    def object_type(self, sha):
        return self.git("cat-file", "--batch-check=%(objecttype)", input_text=sha + "\n").strip()

    def patch_tree(self, commit, directory):
        entry = self.git("ls-tree", "-z", commit, "--", directory)
        if not entry:
            return None, "absent"
        if not entry.startswith("040000 tree "):
            return None, "not a tree"

        children = self.git("ls-tree", "-z", f"{commit}:{directory}")
        if any(
            child.startswith(("100644 blob ", "100755 blob ")) and child.endswith(".patch")
            for child in children.split("\0")
        ):
            return entry.split(maxsplit=3)[2], "present"
        return None, "contains no regular .patch files"

    def series(self, revision):
        names = self.git("ls-tree", "-d", "--name-only", revision).splitlines()
        return {name for name in names if re.fullmatch(r"patches-[0-9]+[.][0-9]+", name)}

    def latest_change(self, directory):
        # Compare branch trees along the first-parent chain. A merge can
        # introduce a change even when its tree matches the topic parent.
        return self.git("log", "--first-parent", "-1", "--format=%H", self.head, "--", directory).strip()

    def check(self, kernel):
        directory = kernel.directory
        required_tree, head_state = self.patch_tree(self.head, directory)
        if kernel.retired:
            final, retirement = RETIREMENTS[kernel.repository, directory]
            kernel.target = final
            if (
                not COMMIT_SHA.fullmatch(final)
                or not COMMIT_SHA.fullmatch(retirement)
                or self.object_type(final) != "commit"
                or self.object_type(retirement) != "commit"
                or not self.ancestor(retirement, self.head)
                or self.git("show", "-s", "--format=%P", retirement).strip() != final
            ):
                raise Finding("INVALID RETIREMENT", "verify the final snapshot and retirement against upstream history")
            required_tree, final_state = self.patch_tree(final, directory)
            _, retirement_state = self.patch_tree(retirement, directory)
            if required_tree is None or retirement_state != "absent":
                raise Finding(
                    "INVALID RETIREMENT",
                    f"directory is {final_state} at the final snapshot and {retirement_state} at retirement",
                )
            if head_state != "absent" or self.latest_change(directory) != retirement:
                raise Finding("UNEXPECTED DIRECTORY CHANGE", "review upstream changes at or after the declared retirement")
        elif required_tree is not None:
            kernel.target = self.latest_change(directory)
            if not kernel.target:
                raise GitError(f"no change to {directory} found on the upstream branch")
        else:
            raise Finding("MISSING OR INVALID DIRECTORY", f"directory at upstream HEAD is {head_state}; review vendor history")

        if self.object_type(kernel.pin) != "commit":
            raise Finding("INVALID PIN", "pin is missing from fetched history or is not a commit")
        if not self.ancestor(kernel.pin, self.head):
            raise Finding("INCOMPATIBLE HISTORY", "pin is not an ancestor of the upstream branch")
        if kernel.retired and self.ancestor(retirement, kernel.pin):
            raise Finding("INCOMPATIBLE HISTORY", "pin includes the removal of the retired directory")
        pin_tree, pin_state = self.patch_tree(kernel.pin, directory)
        if pin_tree is None:
            raise Finding("MISSING OR INVALID DIRECTORY", f"directory at the pin is {pin_state}; choose a snapshot containing the patches")
        if not self.ancestor(kernel.target, kernel.pin):
            raise Finding("OUTDATED", "reconcile the kernel with the freshness target before updating the vendor pin")
        # A merged side branch can descend from the target while carrying a
        # different tree that the merge resolution discarded.
        if pin_tree != required_tree:
            raise Finding("OUTDATED", "pin's patch tree differs from the required snapshot; reconcile before updating the pin")


def check(package_dir):
    entries = release_ebuilds(package_dir)
    failed = False
    with tempfile.TemporaryDirectory(prefix="cix-vendor-freshness-") as scratch:
        snapshots = {}
        checked = {}
        for line in MAINTAINED_LINES:
            if line not in entries:
                continue
            (_, _, patch, revision), ebuild = entries[line]
            version = f"{line}.{patch}" + (f"-r{revision}" if revision else "")
            kernel = Kernel(line, version, ebuild)
            try:
                kernel.read_metadata()
                if kernel.repository not in snapshots:
                    try:
                        directory = clone(kernel.repository, scratch)
                        snapshots[kernel.repository] = Snapshot(directory, kernel.branch)
                    except (GitError, OSError) as error:
                        snapshots[kernel.repository] = error
                snapshot = snapshots[kernel.repository]
                if isinstance(snapshot, (GitError, OSError)):
                    raise snapshot

                snapshot.check(kernel)
                checked.setdefault(snapshot, set()).add(kernel.pin)
                status, detail = "CURRENT", "pin incorporates the required vendor changes"
            except Finding as error:
                failed = True
                status, detail = error.status, str(error)
            except (GitError, OSError, UnicodeError) as error:
                failed = True
                status, detail = "UNVERIFIABLE", str(error)

            if kernel.retired:
                status += ", RETIRED"
                detail += " (retired upstream and maintained downstream)"
            print(
                f"Linux {kernel.line} ({kernel.version}) {kernel.repository} branch={kernel.branch} "
                f"directory={kernel.directory} pin={kernel.pin} target={kernel.target}: {status} — {detail}",
                flush=True,
            )

        # A new series can appear without touching any consumed directory.
        # Reuse the full history above and keep discovery advisory.
        for snapshot, pins in checked.items():
            try:
                new = snapshot.series(snapshot.head)
                for pin in pins:
                    new -= snapshot.series(pin)
                for name in sorted(new):
                    print(f"::warning::Review new CIX series {name} at {snapshot.head}")
            except GitError:
                print("::warning::Could not compare CIX series directories")
    return int(failed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package-dir", type=Path, default=PACKAGE)
    args = parser.parse_args()
    raise SystemExit(check(args.package_dir))


if __name__ == "__main__":
    main()
