#!/usr/bin/env python3
"""Exercise vendor freshness against small, complete Git histories."""

import io
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

freshness = import_module("check-cix-vendor-freshness")
VENDOR = freshness.CIX_VENDOR
ACTIVE = "patches-6.18"
RETIRED = "patches-7.1"


class FreshnessTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.vendor = self.root / "vendor"
        self.vendor.mkdir()
        self.package = self.root / "ebuilds"
        self.package.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Freshness fixture")
        self.git("config", "user.email", "freshness@example.invalid")
        self.git("config", "commit.gpgsign", "false")
        self.write(f"{ACTIVE}/a.patch", "initial")
        self.write(f"{RETIRED}/a.patch", "old")
        self.initial = self.commit()
        self.write(f"{ACTIVE}/a.patch", "updated")
        self.active = self.commit()
        self.write(f"{RETIRED}/a.patch", "final")
        self.final = self.commit()
        self.git("mv", RETIRED, "patches-7.3")
        self.retirement = self.commit()
        self.write("README.md", "documentation")
        self.write(".github/workflows/test.yml", "workflow")
        self.head = self.commit()

        policy = patch.dict(freshness.RETIREMENTS, {(VENDOR, RETIRED): (self.final, self.retirement)})
        policy.start()
        self.addCleanup(policy.stop)

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.vendor), *args], text=True).strip()

    def write(self, name, content):
        path = self.vendor / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content + "\n", encoding="utf-8")

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "Update fixture")
        return self.git("rev-parse", "HEAD")

    def kernel(self, directory, pin):
        return freshness.Kernel("7.2", "7.2.15", Path("unused"), VENDOR, "main", directory, pin,
                                retired=directory == RETIRED)

    def snapshot(self):
        return freshness.Snapshot(self.vendor, "main")

    def verify(self, directory, pin, expected="CURRENT", target=None):
        kernel = self.kernel(directory, pin)
        if expected == "CURRENT":
            self.snapshot().check(kernel)
        else:
            with self.assertRaises(freshness.Finding) as caught:
                self.snapshot().check(kernel)
            self.assertEqual(caught.exception.status, expected)
        if target:
            self.assertEqual(kernel.target, target)

    def ebuild(self, version, directory, pin):
        path = self.package / f"cix-sources-{version}.ebuild"
        path.write_text(
            f'EGIT_CIX_COMMIT="{pin}"\n'
            'SRC_URI="https://github.com/cixtech/cix-linux-main/archive/${EGIT_CIX_COMMIT}.tar.gz'
            ' -> ${PN}-cix-${EGIT_CIX_COMMIT:0:7}.tar.gz\n'
            '\t${KERNEL_URI} ${GENPATCHES_URI} ${ARCH_URI}"\n'
            'src_prepare() {\n'
            '\tlocal cix_patch_dir="${WORKDIR}/cix-linux-main-${EGIT_CIX_COMMIT}/'
            f'{directory}"\n'
            '}\n',
            encoding="utf-8",
        )
        return path

    def run_check(self):
        output = io.StringIO()
        with redirect_stdout(output):
            status = freshness.check(self.package)
        return status, output.getvalue()

    def test_active_target_and_descendants(self):
        self.verify(ACTIVE, self.active, target=self.active)
        self.verify(ACTIVE, self.head, target=self.active)
        self.verify(ACTIVE, self.initial, "OUTDATED", self.active)

    def test_bad_pins_and_ancestry_error(self):
        self.verify(ACTIVE, "a" * 40, "INVALID PIN", self.active)
        blob = self.git("rev-parse", f"HEAD:{ACTIVE}/a.patch")
        self.verify(ACTIVE, blob, "INVALID PIN")
        self.git("switch", "-qc", "divergent", self.active)
        self.write("side", "divergent")
        side = self.commit()
        self.verify(ACTIVE, side, "INCOMPATIBLE HISTORY", self.active)
        with self.assertRaises(freshness.GitError):
            self.snapshot().ancestor("unresolvable", self.head)

    def test_merge_introduces_the_relevant_change(self):
        self.git("switch", "-qc", "topic")
        self.write(f"{ACTIVE}/topic.patch", "topic")
        topic = self.commit()
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--no-ff", "-m", "Incorporate topic", "topic")
        merge = self.git("rev-parse", "HEAD")
        self.verify(ACTIVE, topic, "OUTDATED", merge)
        self.verify(ACTIVE, merge, target=merge)

    def test_merged_side_pins_must_match_required_patch_trees(self):
        self.git("switch", "-qc", "side", self.final)
        self.write("side.md", "unrelated change")
        same_trees = self.commit()
        self.write(f"{ACTIVE}/a.patch", "discarded active change")
        self.write(f"{RETIRED}/a.patch", "discarded retired change")
        different_trees = self.commit()
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "-s", "ours", "-m", "Keep upstream trees", "side")

        for directory, target in [(ACTIVE, self.active), (RETIRED, self.final)]:
            with self.subTest(directory=directory):
                self.verify(directory, same_trees, target=target)
                kernel = self.kernel(directory, different_trees)
                with self.assertRaisesRegex(freshness.Finding, "patch tree differs") as caught:
                    self.snapshot().check(kernel)
                self.assertEqual(caught.exception.status, "OUTDATED")
                self.assertEqual(kernel.target, target)

    def test_retired_directory(self):
        self.verify(RETIRED, self.final, target=self.final)
        self.verify(RETIRED, self.active, "OUTDATED")
        self.verify(RETIRED, self.retirement, "INCOMPATIBLE HISTORY")
        self.verify(RETIRED, self.head, "INCOMPATIBLE HISTORY")

    def test_reappearance_and_second_removal(self):
        self.write(f"{RETIRED}/a.patch", "reappearance")
        self.commit()
        self.verify(RETIRED, self.final, "UNEXPECTED DIRECTORY CHANGE")
        self.git("rm", "-qr", RETIRED)
        self.commit()
        self.verify(RETIRED, self.final, "UNEXPECTED DIRECTORY CHANGE")

    def test_invalid_retirement_policy(self):
        for final, removal in [(self.active, self.retirement), (self.final, self.head),
                               (self.final, "a" * 40), (self.initial, self.active),
                               (self.final, "main~1")]:
            with self.subTest(final=final, removal=removal), patch.dict(
                freshness.RETIREMENTS, {(VENDOR, RETIRED): (final, removal)}
            ):
                self.verify(RETIRED, self.final, "INVALID RETIREMENT")

    def test_missing_and_invalid_directories(self):
        self.git("rm", "-qr", ACTIVE)
        absent = self.commit()
        self.verify(ACTIVE, self.active, "MISSING OR INVALID DIRECTORY")
        self.write(ACTIVE, "file, not directory")
        self.commit()
        self.verify(ACTIVE, self.active, "MISSING OR INVALID DIRECTORY")
        (self.vendor / ACTIVE).unlink()
        self.write(f"{ACTIVE}/README", "no patches")
        empty = self.commit()
        self.verify(ACTIVE, self.active, "MISSING OR INVALID DIRECTORY")
        (self.vendor / ACTIVE / "link.patch").symlink_to("README")
        self.commit()
        self.verify(ACTIVE, self.active, "MISSING OR INVALID DIRECTORY")
        self.write(f"{ACTIVE}/a.patch", "restored")
        self.commit()
        self.verify(ACTIVE, absent, "MISSING OR INVALID DIRECTORY")
        self.verify(ACTIVE, empty, "MISSING OR INVALID DIRECTORY")

    def test_literal_metadata_validation(self):
        path = self.ebuild("7.2.15", RETIRED, self.final)
        original = path.read_text()
        alternatives = (
            (original.split("\n", 1)[1], "INVALID PIN"),
            (original.replace(self.final, "${SOME_REF}"), "INVALID PIN"),
            (original + 'EGIT_CIX_COMMIT+="suffix"\n', "INVALID PIN"),
            (original + 'if true; then EGIT_CIX_COMMIT="other"; fi\n', "INVALID PIN"),
            (original.replace(self.final + '"', self.final + '"#suffix'), "INVALID PIN"),
            (original.replace("SRC_URI=", "OTHER_URI="), "UNVERIFIABLE"),
            (original.replace("github.com/cixtech", "github.com/unknown"), "UNVERIFIABLE"),
            (original.replace(" -> ", " https://other.example/${EGIT_CIX_COMMIT}.tar.gz -> "), "UNVERIFIABLE"),
            (original.replace("${ARCH_URI}", "${ARCH_URI} ${OTHER_SOURCE}"), "UNVERIFIABLE"),
            (original.replace("local cix_patch_dir=", "local other_dir="), "INVALID DIRECTORY"),
            (original.replace(f"/{RETIRED}", f"/../{RETIRED}"), "INVALID DIRECTORY"),
            (original.replace("/cix-linux-main-", "/different-repo-"), "INVALID DIRECTORY"),
            (original.replace("}\n", f'\tlocal cix_patch_dir="/{RETIRED}"\n}}\n'), "INVALID DIRECTORY"),
        )
        for content, status in alternatives:
            with self.subTest(content=content):
                path.write_text(content)
                kernel = freshness.Kernel("7.2", "7.2.15", path)
                with self.assertRaises(freshness.Finding) as caught:
                    kernel.read_metadata()
                self.assertEqual(caught.exception.status, status)

    def test_discovery_and_aggregate_exit_status(self):
        self.ebuild("6.17.99", "patches-6.17", "ignored")
        self.ebuild("6.18.9-r99", ACTIVE, "ignored")
        self.ebuild("6.18.10-r2", ACTIVE, "ignored")
        self.ebuild("6.18.10-r10", ACTIVE, self.head)
        self.ebuild("7.2.15", RETIRED, self.initial)
        with self.assertRaisesRegex(SystemExit, "Missing required .*7.3"):
            self.run_check()

        self.ebuild("7.3.7", "patches-7.3", self.head)
        real_clone = freshness.clone
        with patch.object(freshness, "clone", side_effect=lambda _, scratch: real_clone(str(self.vendor), scratch)) as clone:
            result, output = self.run_check()
            self.assertEqual(result, 0)
            self.assertEqual(clone.call_count, 1)
            self.assertEqual(len(output.splitlines()), 3)
            self.assertIn(f"Linux 6.18 (6.18.10-r10) {VENDOR} branch=main directory={ACTIVE} "
                          f"pin={self.head} target={self.active}: CURRENT", output)
            self.assertIn("Linux 7.3 (7.3.7)", output)
            self.assertIn(f"directory={RETIRED} pin={self.initial} target={self.final}: "
                          "FROZEN, BEHIND RETIRED TARGET", output)

            self.ebuild("6.18.10-r10", ACTIVE, self.initial)
            result, output = self.run_check()
            self.assertEqual(result, 1)
            self.assertIn("OUTDATED", output)
            self.assertIn("FROZEN, BEHIND RETIRED TARGET", output)
            self.ebuild("6.18.10-r10", ACTIVE, self.head)

            self.ebuild("7.2.15", RETIRED, self.final)
            result, output = self.run_check()
            self.assertEqual(result, 0)
            self.assertIn(f"directory={RETIRED} pin={self.final} target={self.final}: FROZEN", output)
            recovery = next(line for line in output.splitlines() if "Linux 7.2" in line)
            self.assertNotIn("CURRENT", recovery)

            self.ebuild("7.2.15", RETIRED, "a" * 40)
            result, output = self.run_check()
            self.assertEqual(result, 1)
            self.assertIn("INVALID PIN", output)
            self.ebuild("7.2.15", ACTIVE, self.head)
            result, output = self.run_check()
            self.assertEqual(result, 1)
            self.assertIn("INVALID RECOVERY POLICY", output)

            self.ebuild("7.4.1", "patches-7.4", self.head)
            with self.assertRaisesRegex(SystemExit, "Linux 7.4.*onboarding"):
                self.run_check()

    def test_live_retry_and_exhaustion(self):
        self.ebuild("6.18.62", ACTIVE, self.head)
        self.ebuild("7.3.7", "patches-7.3", self.head)
        self.ebuild("7.2.15", RETIRED, self.final)
        real_git = freshness.git
        attempts = []

        def first_attempt_times_out(directory, *args, **kwargs):
            if args[0] == "clone":
                attempts.append(kwargs["timeout"])
                if len(attempts) == 1:
                    raise freshness.GitError("fixture timeout")
                args = (*args[:-2], str(self.vendor), args[-1])
            return real_git(directory, *args, **kwargs)

        with patch.object(freshness, "sleep") as sleep:
            with patch.object(freshness, "git", side_effect=first_attempt_times_out):
                result, output = self.run_check()
            self.assertEqual(result, 0)
            self.assertEqual(attempts, [90, 90])
            self.assertIn("fixture timeout", output)
            self.assertEqual(sleep.call_count, 1)

            sleep.reset_mock()
            with patch.object(freshness, "git", side_effect=freshness.GitError("offline")) as remote:
                result, output = self.run_check()
            self.assertEqual(result, 1)
            self.assertEqual(remote.call_count, 3)
            self.assertEqual(sleep.call_count, 2)
            self.assertEqual(output.count("UNVERIFIABLE"), 3)
            self.assertIn("live clone failed after 3 attempts", output)
            self.assertNotIn("CURRENT", output)

    def test_missing_branch_and_shallow_history(self):
        with self.assertRaises(freshness.GitError):
            freshness.Snapshot(self.vendor, "unavailable")
        shallow = self.root / "shallow"
        self.git("clone", "-q", "--bare", "--depth=1", self.vendor.as_uri(), str(shallow))
        with self.assertRaisesRegex(freshness.GitError, "shallow"):
            freshness.Snapshot(shallow, "main")

    def test_git_timeout_is_unverifiable(self):
        timeout = subprocess.TimeoutExpired(["git"], 20)
        with patch.object(freshness.subprocess, "run", side_effect=timeout):
            with self.assertRaisesRegex(freshness.GitError, "timed out after 20s"):
                self.snapshot()


if __name__ == "__main__":
    unittest.main()
