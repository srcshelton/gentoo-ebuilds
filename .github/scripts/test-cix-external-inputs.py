#!/usr/bin/env python3
"""Check compact metadata, retained-input refresh and version-check consumers."""

import argparse
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from cix_external_inputs import (
    RELEVANT_GENTOO_LINES,
    acpica_source,
    compact_acpica_metadata,
    compact_gentoo_metadata,
    load_json,
    validate_directory,
    write_checksums,
)


SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parents[1]
FALLBACK = ROOT / ".github/fallbacks/cix-external-inputs"


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


REFRESH = load_script("refresh-cix-external-inputs")
VERSIONS = load_script("check-cix-source-versions")
MATRIX = load_script("discover-cix-matrix")


def acpica_release(version):
    return {
        "tag_name": version,
        "assets": [{
            "name": f"acpica-unix-{version}.tar.gz",
            "browser_download_url": (
                f"https://github.com/acpica/acpica/releases/download/"
                f"{version}/acpica-unix-{version}.tar.gz"
            ),
        }],
    }


class MetadataTests(unittest.TestCase):
    def test_available_release_bases(self):
        entries = [
            {"name": f"gentoo-sources-{version}.ebuild", "unused": "discard"}
            for version in (
                "6.18.9-r9", "6.18.10", "6.18.10-r2", "6.18.10-r10", "7.1.13-r2", "7.1.13-r10",
                "7.2.6", "7.2.5-r99", "6.1.200", "7.4.1",
            )
        ] + [{"name": "Manifest"}, {"name": "metadata.xml"}]
        compact = compact_gentoo_metadata(entries)
        self.assertEqual(compact, [
            {"name": "gentoo-sources-6.18.9-r9.ebuild"},
            {"name": "gentoo-sources-6.18.10-r10.ebuild"},
            {"name": "gentoo-sources-7.4.1.ebuild"},
        ])
        self.assertEqual(compact_gentoo_metadata(list(reversed(entries))), compact)
        self.assertEqual(compact_gentoo_metadata(compact), compact)
        self.assertEqual(
            VERSIONS.gentoo_versions(entries),
            {
                "6.18": {"6.18.9": "6.18.9-r9", "6.18.10": "6.18.10-r10"},
                "7.4": {"7.4.1": "7.4.1"},
            },
        )

    def test_no_local_revision_on_aligned_ebuilds(self):
        # gentoo/gentoo f8d8ed86cbe1, also checked live by the scheduled comparison.
        # Limit this offline regression to the affected PVs so uplifts remain independent.
        package = ROOT / "sys-kernel/cix-sources"
        for pv in ("6.18.71", "7.4.0"):
            for path in package.glob(f"cix-sources-{pv}-r*.ebuild"):
                self.fail(f"{path.name}: Gentoo supplies {pv} without a revision")

    def test_retained_matrix_matches_metadata(self):
        package = ROOT / "sys-kernel/cix-sources"
        selected = MATRIX.select_ebuilds(package)
        versions = VERSIONS.local_versions(package)
        self.assertEqual(
            {entry["line"]: entry["version"] for entry in selected},
            {line: versions[line] for line in ("6.18", "7.4")},
        )
        self.assertNotIn("7.2", versions)
        build = MATRIX.expand_build_matrix(selected)["include"]
        self.assertEqual(len(build), 16)
        self.assertEqual(len({
            (entry["line"], entry["board_profile"], entry["firmware"],
             entry["config_flavour"]) for entry in build
        }), 16)
        self.assertEqual(MATRIX.expand_ubuntu_config_matrix(selected)["include"], [
            {"seed": "6.17", "artifact": "cix-ubuntu-config-6.17", "consumers": "6.18"},
            {"seed": "7.0", "artifact": "cix-ubuntu-config-7.0", "consumers": "7.4"},
        ])
        config_by_line = {entry["line"]: entry for entry in selected}
        for entry in build:
            expected = config_by_line[entry["line"]]
            self.assertEqual(entry["ubuntu_config_seed"], expected["ubuntu_config_seed"])
            self.assertEqual(entry["ubuntu_config_artifact"], expected["ubuntu_config_artifact"])
        for entry in selected:
            metadata = load_json(FALLBACK / "ubuntu-configs" /
                                 entry["ubuntu_config_seed"] / "metadata.json")
            self.assertIn(entry["line"], metadata["consumer_lines"])

    def test_7_4_inherits_seed_and_excludes_standby(self):
        with tempfile.TemporaryDirectory(prefix="cix-matrix-test-") as directory:
            package = Path(directory)
            for version in ("6.18.62", "7.3.11", "7.4.7", "7.4.6-r10"):
                (package / f"cix-sources-{version}.ebuild").touch()
            selected = MATRIX.select_ebuilds(package)
            entry = selected[-1]
            self.assertEqual(entry["version"], "7.4.7")
            self.assertEqual(entry["npu_abi"], "separate")
            self.assertEqual(
                entry["uapi_preimage_boundary"],
                "vendor-0001-mailbox-cix-add-audited-acpi-support.patch",
            )
            self.assertEqual(entry["ubuntu_config_seed"], "7.0")
            self.assertEqual(entry["ubuntu_config_artifact"], "cix-ubuntu-config-7.0")
            self.assertEqual(MATRIX.expand_ubuntu_config_matrix(selected)["include"][-1], {
                "seed": "7.0",
                "artifact": "cix-ubuntu-config-7.0",
                "consumers": "7.4",
            })
            with self.assertRaisesRegex(SystemExit, "missing Orion ACPI profile"):
                MATRIX.expand_build_matrix(selected)
            for board in ("o6", "o6n"):
                for firmware in ("1.2", "1.3"):
                    (package / "files/acpi-table-upgrade" / board / firmware / "ssdt").mkdir(parents=True)
            rows = MATRIX.expand_build_matrix(selected)["include"]
            self.assertEqual(len(rows), 16)
            self.assertEqual({r["acpi_table_upgrade"] for r in rows}, {"ssdt"})
            (package / "files/acpi-table-upgrade/o6/1.3/dsdt").mkdir()
            full = [r for r in MATRIX.expand_build_matrix(selected)["include"]
                    if r["acpi_table_upgrade"] == "dsdt"]
            self.assertEqual(len(full), 4)
            self.assertTrue(all(r["board_profile"] == "o6-acpi" and r["firmware"] == "1.3"
                                for r in full))

    def test_unclassified_line_cannot_enter_matrix(self):
        with tempfile.TemporaryDirectory(prefix="cix-matrix-test-") as directory:
            package = Path(directory)
            for version in ("6.18.53", "7.1.13", "7.2.7", "7.4.7"):
                (package / f"cix-sources-{version}.ebuild").touch()
            with self.assertRaisesRegex(SystemExit, "Linux 7.1 has no declared"):
                MATRIX.select_ebuilds(package)

    def test_incomplete_gentoo_metadata_rejected(self):
        for entries in ({}, [None], [], [{}], [{"name": 42}], [{"name": "Manifest"}],
                        [{"name": "gentoo-sources-broken.ebuild"}],
                        [{"name": "gentoo-sources-7.4.1.ebuild", "type": "dir"}]):
            with self.subTest(entries=entries), self.assertRaises(ValueError):
                compact_gentoo_metadata(entries)

    def test_acpica_keeps_only_used_asset_fields(self):
        source = {
            "name": "acpica-unix-20260408.tar.gz",
            "browser_download_url": (
                "https://github.com/open-acpica/acpica/releases/download/"
                "20260408/acpica-unix-20260408.tar.gz"
            ),
        }
        release = {
            "body": "unused release notes",
            "author": {"login": "unused"},
            "assets": [
                {"name": "iasl.exe"},
                dict(source, uploader={"login": "unused"}, download_count=100),
            ],
        }
        self.assertEqual(compact_acpica_metadata(release), {"assets": [source]})
        self.assertEqual(compact_acpica_metadata({"assets": [source]}), {"assets": [source]})

    def test_invalid_acpica_metadata_rejected(self):
        for release in ([], {}, {"assets": {}}, {"assets": [{
            "name": "acpica-unix-20260408.tar.gz",
            "browser_download_url": "https://example.invalid/archive.tar.gz",
        }]}):
            with self.subTest(release=release), self.assertRaises(ValueError):
                compact_acpica_metadata(release)

    def test_inconsistent_acpica_versions_rejected(self):
        for release in (
            acpica_release("20260230"),
            dict(acpica_release("20260930"), tag_name="20260408"),
            dict(acpica_release("20260930"), assets=[
                dict(acpica_release("20260930")["assets"][0],
                     browser_download_url=acpica_release("20260408")["assets"][0]["browser_download_url"]),
            ]),
            {"assets": acpica_release("20260930")["assets"] + acpica_release("20260408")["assets"]},
        ):
            with self.subTest(release=release), self.assertRaises(ValueError):
                compact_acpica_metadata(release)

    def test_repository_fallback_is_compact_and_valid(self):
        validate_directory(FALLBACK)
        gentoo = load_json(FALLBACK / "gentoo-sources/contents.json")
        acpica = load_json(FALLBACK / "acpica/latest-release.json")
        self.assertEqual(gentoo, compact_gentoo_metadata(gentoo))
        self.assertEqual(acpica, compact_acpica_metadata(acpica))


class RefreshTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="cix-metadata-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.fallback = self.root / "fallback"
        shutil.copytree(FALLBACK, self.fallback)
        # Simulate an artifact produced by the old, unfiltered refresh code.
        gentoo_path = self.fallback / "gentoo-sources/contents.json"
        self.gentoo = load_json(gentoo_path)
        self.gentoo[0]["unused"] = "old artifact metadata"
        self.gentoo.append({"name": "gentoo-sources-6.1.200.ebuild"})
        gentoo_path.write_text(json.dumps(self.gentoo), encoding="utf-8")
        acpica_path = self.fallback / "acpica/latest-release.json"
        self.acpica = load_json(acpica_path)
        self.acpica["body"] = "old release notes"
        acpica_path.write_text(json.dumps(self.acpica), encoding="utf-8")
        write_checksums(self.fallback)
        self.output = self.root / "output"

    def refresh(self, offline=False):
        args = argparse.Namespace(
            fallback_dir=self.fallback, output_dir=self.output,
            work_dir=self.root / "work", offline=offline,
        )
        with (
            patch.object(REFRESH, "parse_args", return_value=args),
            patch.dict(os.environ, GITHUB_STEP_SUMMARY=""),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            REFRESH.main()
        validate_directory(self.output)
        self.assertEqual(
            load_json(self.output / "gentoo-sources/contents.json"),
            compact_gentoo_metadata(self.gentoo),
        )
        self.assertEqual(
            load_json(self.output / "acpica/latest-release.json"),
            compact_acpica_metadata(self.acpica),
        )
        for path in (self.fallback / "ubuntu-configs").rglob("*"):
            if path.is_file():
                self.assertEqual(path.read_bytes(),
                                 (self.output / path.relative_to(self.fallback)).read_bytes())

    def assert_retained_timestamps(self):
        before = load_json(self.fallback / "retention.json")["components"]
        after = load_json(self.output / "retention.json")["components"]
        for name in before:
            self.assertEqual(after[name]["state"], "retained")
            self.assertEqual(after[name]["last_refreshed_at"],
                             before[name]["last_refreshed_at"])
            self.assertEqual(after[name]["source"], before[name]["source"])
            self.assertEqual(after[name].get("compaction_scope"), before[name].get("compaction_scope"))

    def test_offline_refresh_compacts_older_artifact_without_network(self):
        retention_path = self.fallback / "retention.json"
        retention = load_json(retention_path)
        retention["components"]["gentoo-sources"].pop("compaction_scope", None)
        retention_path.write_text(json.dumps(retention), encoding="utf-8")
        write_checksums(self.fallback)
        with patch.object(REFRESH.urllib.request, "urlopen") as fetch:
            self.refresh(offline=True)
        fetch.assert_not_called()
        self.assert_retained_timestamps()

    def test_successful_fetch_is_compacted(self):
        self.gentoo[0]["name"] = "gentoo-sources-6.18.999.ebuild"
        self.acpica = acpica_release("20261001")
        self.acpica["assets"][0]["download_count"] = 1

        def response(request, **kwargs):
            payload = self.gentoo if request.full_url == REFRESH.GENTOO_URL else self.acpica
            return io.BytesIO(json.dumps(payload).encode())

        with patch.object(REFRESH.urllib.request, "urlopen", side_effect=response):
            with patch.object(REFRESH.subprocess, "run", return_value=subprocess.CompletedProcess([], 1)):
                self.refresh()
        records = load_json(self.output / "retention.json")["components"]
        self.assertEqual(records["gentoo-sources"]["state"], "refreshed")
        self.assertEqual(records["gentoo-sources"]["source"], REFRESH.GENTOO_URL)
        self.assertEqual(records["gentoo-sources"]["compaction_scope"], sorted(RELEVANT_GENTOO_LINES))
        self.assertEqual(records["acpica"]["state"], "refreshed")

    def test_retirement_refresh_does_not_retain_obsolete_versions(self):
        for versions in (("6.18.999",), ("7.4.1",)):
            with self.subTest(versions=versions):
                if self.output.exists():
                    shutil.rmtree(self.output)
                self.gentoo = [{"name": f"gentoo-sources-{v}.ebuild"} for v in versions]
                def response(request, **kwargs):
                    payload = self.gentoo if request.full_url == REFRESH.GENTOO_URL else self.acpica
                    return io.BytesIO(json.dumps(payload).encode())
                with patch.object(REFRESH.urllib.request, "urlopen", side_effect=response):
                    with patch.object(REFRESH.subprocess, "run", return_value=subprocess.CompletedProcess([], 1)):
                        self.refresh()
                record = load_json(self.output / "retention.json")["components"]["gentoo-sources"]
                self.assertEqual(record["state"], "refreshed")
                self.assertEqual(record["compaction_scope"], sorted(RELEVANT_GENTOO_LINES))
                self.assertNotEqual(record["last_refreshed_at"],
                                    load_json(self.fallback / "retention.json")["components"]["gentoo-sources"]["last_refreshed_at"])

    def test_failed_fetch_retains_and_compacts_old_metadata(self):
        for payload in (None, b"not JSON", b"{}", b"[]", b'[{}]'):
            with self.subTest(payload=payload):
                if self.output.exists():
                    shutil.rmtree(self.output)
                fetch = {"side_effect": OSError("offline")} if payload is None else {
                    "side_effect": lambda *args, **kwargs: io.BytesIO(payload)
                }
                with patch.object(REFRESH.urllib.request, "urlopen", **fetch):
                    with patch.object(REFRESH.subprocess, "run", return_value=subprocess.CompletedProcess([], 1)):
                        self.refresh()
                self.assert_retained_timestamps()

    def test_acpica_freshness_and_selection(self):
        selected = acpica_source(self.fallback)[0]
        for version, state, refreshed in (
            (selected, "up to date", True),
            ("20991231", "outdated", True),
            ("20260408", "upstream older than selected", False),
            ("invalid", "invalid metadata", False),
            (None, "unavailable upstream", False),
        ):
            with self.subTest(upstream=version):
                if self.output.exists():
                    shutil.rmtree(self.output)
                summary = self.root / "summary"
                summary.unlink(missing_ok=True)
                before = load_json(self.fallback / "retention.json")["components"]["acpica"]
                args = argparse.Namespace(
                    fallback_dir=self.fallback, output_dir=self.output,
                    work_dir=self.root / "work", offline=False,
                )

                def fetch(request, **kwargs):
                    if request.full_url == REFRESH.GENTOO_URL or version is None:
                        raise TimeoutError("temporary failure")
                    return io.BytesIO(json.dumps(acpica_release(version)).encode())

                stdout = io.StringIO()
                with (
                    patch.object(REFRESH, "parse_args", return_value=args),
                    patch.object(REFRESH.urllib.request, "urlopen", side_effect=fetch),
                    patch.object(REFRESH.subprocess, "run", return_value=subprocess.CompletedProcess([], 1)),
                    patch.dict(os.environ, GITHUB_STEP_SUMMARY=str(summary)),
                    contextlib.redirect_stdout(stdout),
                ):
                    REFRESH.main()
                validate_directory(self.output)
                record = load_json(self.output / "retention.json")["components"]["acpica"]
                self.assertEqual(acpica_source(self.output)[0], version if refreshed else selected)
                self.assertEqual(record["state"], "refreshed" if refreshed else "retained")
                report = summary.read_text()
                self.assertIn(f"ACPICA: {state}.", report)
                self.assertIn(f"Selected before refresh: {selected}.", report)
                self.assertIn(
                    f"Latest upstream: {version if version and version != 'invalid' else 'unknown'}.",
                    report,
                )
                if not refreshed:
                    self.assertEqual(record["last_refreshed_at"], before["last_refreshed_at"])
                    self.assertIn(record["last_refreshed_at"], report)
                level = "notice" if state == "up to date" else "warning"
                self.assertIn(f"::{level}::ACPICA: {state}.", stdout.getvalue())

    def restore_from_artifact(self, fallback, artifact, restored):
        gh = self.root / "gh"
        gh.write_text(
            '#!/bin/bash\n'
            'if [[ $2 == list ]]; then echo "$@" > "$TEST_QUERY"; echo 123; exit; fi\n'
            'while [[ $1 != --dir ]]; do shift; done\n'
            'cp -R "$TEST_ARTIFACT" "$2"\n',
        )
        gh.chmod(0o755)
        result = subprocess.run(
            [SCRIPTS / "restore-cix-external-inputs.sh", fallback, restored],
            env={
                **os.environ, "CIX_EXTERNAL_INPUTS_OFFLINE": "0",
                "GITHUB_REPOSITORY": "example/overlay",
                "PATH": f"{self.root}:{os.environ['PATH']}", "TEST_ARTIFACT": str(artifact),
                "TEST_QUERY": str(restored.with_suffix(".query")),
            },
            check=True, capture_output=True, text=True,
        )
        query = restored.with_suffix(".query").read_text().split()
        for option, value in (("--workflow", "cix-external-inputs.yml"),
                              ("--branch", "cix-sources-dev"),
                              ("--event", "workflow_dispatch"), ("--status", "success")):
            self.assertEqual(query.count(option), 1)
            self.assertEqual(query[query.index(option) + 1], value)
        validate_directory(restored)
        return result.stdout

    def test_restore_prefers_newest_valid_acpica_without_replacing_other_inputs(self):
        invalid = self.root / "invalid-fallback"
        shutil.copytree(FALLBACK, invalid)
        with (invalid / "retention.json").open("a", encoding="utf-8") as output:
            output.write("\n")  # Break only the checksum.
        for index, (version, fallback, selected) in enumerate((
            ("20260408", FALLBACK, acpica_source(FALLBACK)[0]),
            ("20991231", FALLBACK, "20991231"),
            ("20260408", invalid, "20260408"),
        )):
            with self.subTest(artifact=version, fallback=fallback):
                artifact = self.root / f"artifact-{index}"
                shutil.copytree(self.fallback, artifact)
                (artifact / "acpica/latest-release.json").write_text(
                    json.dumps(acpica_release(version)),
                )
                write_checksums(artifact)
                restored = self.root / f"restored-{index}"
                self.restore_from_artifact(fallback, artifact, restored)
                self.assertEqual(acpica_source(restored)[0], selected)
                self.assertEqual(load_json(restored / "gentoo-sources/contents.json"), self.gentoo)

    def test_restore_uses_gentoo_coverage_without_replacing_other_inputs(self):
        invalid = self.root / "gentoo-invalid-fallback"
        shutil.copytree(FALLBACK, invalid)
        with (invalid / "gentoo-sources/contents.json").open("a", encoding="utf-8") as output:
            output.write("\n")  # Break only the checksum.
        scope = sorted(RELEVANT_GENTOO_LINES)
        legacy = ("6.18.67",)
        both = ("6.18.68", "7.4.9")
        relative = Path("gentoo-sources/contents.json")
        cases = (
            ("legacy-missing-7.4", legacy, None, FALLBACK, True),
            ("legacy-both", both, None, FALLBACK, False),
            ("fresh-both", both, scope, FALLBACK, False),
            ("fresh-7.4-absent", ("6.18.68",), scope, FALLBACK, False),
            ("invalid-coverage-fallback", legacy, None, invalid, False),
        )
        for name, versions, declared_scope, fallback, use_fallback in cases:
            with self.subTest(name=name):
                artifact = self.root / f"{name}-artifact"
                restored = self.root / f"{name}-restored"
                shutil.copytree(FALLBACK, artifact)
                entries = [{"name": f"gentoo-sources-{version}.ebuild"} for version in versions]
                (artifact / relative).write_text(json.dumps(entries), encoding="utf-8")
                retention_path = artifact / "retention.json"
                retention = load_json(retention_path)
                record = retention["components"]["gentoo-sources"]
                record["source"] = REFRESH.GENTOO_URL
                if declared_scope is None:
                    del record["compaction_scope"]
                else:
                    record["compaction_scope"] = declared_scope
                retention_path.write_text(json.dumps(retention), encoding="utf-8")
                acpica = Path("acpica/latest-release.json")
                (artifact / acpica).write_text(json.dumps(acpica_release("20991231")),
                                                encoding="utf-8")
                ubuntu = Path("ubuntu-configs/7.0/metadata.json")
                seed = load_json(artifact / ubuntu)
                seed["fixture_provenance"] = "online"
                (artifact / ubuntu).write_text(json.dumps(seed), encoding="utf-8")
                write_checksums(artifact)

                report = self.restore_from_artifact(fallback, artifact, restored)
                expected = fallback if use_fallback else artifact
                self.assertEqual((restored / relative).read_bytes(), (expected / relative).read_bytes())
                for component in (acpica, ubuntu):
                    self.assertEqual((restored / component).read_bytes(), (artifact / component).read_bytes())
                output_record = load_json(restored / "retention.json")["components"]["gentoo-sources"]
                self.assertEqual(output_record,
                                 load_json(expected / "retention.json")["components"]["gentoo-sources"])
                if name == "invalid-coverage-fallback":
                    self.assertIn("Gentoo coverage is unverified", report)
                if name == "fresh-7.4-absent":
                    result = subprocess.run([
                        sys.executable, SCRIPTS / "check-cix-source-versions.py", "--package-dir",
                        ROOT / "sys-kernel/cix-sources", "--upstream-json", restored / relative,
                    ], text=True, capture_output=True)
                    self.assertEqual(result.returncode, 1)
                    self.assertIn("missing Gentoo series: Linux 7.4:", result.stdout)

    def test_restored_bundle_and_version_checker_cli(self):
        restored = self.root / "restored"
        subprocess.run(
            [SCRIPTS / "restore-cix-external-inputs.sh", self.fallback, restored],
            env={**os.environ, "CIX_EXTERNAL_INPUTS_OFFLINE": "1"},
            check=True, capture_output=True,
        )
        self.assertEqual(load_json(restored / "gentoo-sources/contents.json"), self.gentoo)
        subprocess.run([
            sys.executable, SCRIPTS / "refresh-cix-external-inputs.py", "--offline",
            "--fallback-dir", restored, "--output-dir", self.output,
            "--work-dir", self.root / "work",
        ], check=True, capture_output=True)
        # The checker must still detect a newer upstream version, not copy local versions.
        package = self.root / "package"
        package.mkdir()
        entries = load_json(self.output / "gentoo-sources/contents.json")
        for entry in entries:
            (package / entry["name"].replace("gentoo-", "cix-", 1)).touch()
        command = [
            sys.executable, SCRIPTS / "check-cix-source-versions.py",
            "--package-dir", package, "--upstream-json",
            self.output / "gentoo-sources/contents.json",
        ]
        result = subprocess.run(command, check=True, capture_output=True, text=True)
        self.assertNotIn("Linux 7.2:", result.stdout)
        # A newly released series may have only .0 in the retained input.
        # Exercise the stale-version diagnostic against a known newer point.
        newer = self.root / "newer.json"
        newer.write_text(json.dumps([{"name": f"gentoo-sources-{line}.1.ebuild"}
                                     for line in ("6.18", "7.4")]))
        command[-1] = newer
        for line in ("6.18", "7.4"):
            for old in package.glob(f"cix-sources-{line}.*.ebuild"):
                old.unlink()
            (package / f"cix-sources-{line}.0.ebuild").touch()
        result = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("out of date: Linux 6.18:", result.stdout)
        self.assertIn("out of date: Linux 7.4:", result.stdout)
        self.assertNotIn("out of date: Linux 7.2:", result.stdout)


class VersionCheckTests(unittest.TestCase):
    def test_armbian_patch_trees(self):
        old = {"cix-6.18": "a" * 40, "cix-7.3": "b" * 40}
        new = {"cix-7.4": "c" * 40, "cix-7.3": "b" * 40}

        def tree(sha, files):
            return {"sha": sha, "truncated": False, "tree": [
                {"type": "blob", "path": k, "sha": v} for k, v in files.items()]}

        trees = [tree(old["cix-6.18"], {"one.patch": "x", "two.patch": "y"}),
                 tree(new["cix-7.4"], {"three.patch": "x", "four.patch": "z"})]
        with patch.object(VERSIONS, "fetch_upstream", side_effect=trees) as fetch:
            self.assertEqual(VERSIONS.armbian_changes(old, old), [])
            self.assertEqual(VERSIONS.armbian_changes(old, new), [
                "new series cix-7.4", "removed series cix-6.18",
                "renamed cix-6.18/one.patch -> cix-7.4/three.patch",
                "removed cix-6.18/two.patch", "added cix-7.4/four.patch"])
            self.assertEqual(fetch.call_count, 2)
        trees[1]["tree"][0]["path"] = "two.patch"
        with patch.object(VERSIONS, "fetch_upstream", side_effect=trees):
            self.assertIn("modified cix-6.18/two.patch", VERSIONS.armbian_changes(
                old, {**old, "cix-6.18": new["cix-7.4"]}))

    def test_armbian_advisory(self):
        head = {"sha": "c" * 40}
        entry = {"name": "cix-6.18", "type": "dir", "sha": "a" * 40}
        for replies, expected in [
            ([head, [entry], [entry, dict(entry, name="other")]], "unchanged"),
            ([head, [entry], [{"name": "other"}], {"truncated": True}], "unavailable"),
            ([TimeoutError()], "unavailable"),
            ([head, [entry], [{"name": "other"}],
              {"truncated": False, "tree": [], "sha": entry["sha"]}], "removed series"),
        ]:
            with tempfile.TemporaryDirectory() as tmp, patch.object(
                VERSIONS, "fetch_upstream", side_effect=replies
            ), patch.dict(os.environ, GITHUB_STEP_SUMMARY=str(Path(tmp) / "summary")), \
                 contextlib.redirect_stdout(io.StringIO()) as output:
                VERSIONS.check_armbian()
                self.assertIn(expected, output.getvalue())
                self.assertEqual("::warning" in output.getvalue(), expected != "unchanged")

    def test_o6n_advisory(self):
        base = {"sha": VERSIONS.O6N_REVIEW}
        head = {"sha": "a" * 40}
        other = {"filename": "app-benchmarks/glmark2/Manifest", "status": "added"}
        renamed = dict(other, status="renamed", previous_filename="kernel/patches/old.patch")
        change = {"merge_base_commit": base, "files": [other]}
        relevant = [dict(other, filename=path) for path in (
            "media-video/cix-vpu-driver/files/x\n::error::injection", "tests/usb-c/report",
            "sci-ml/cix-npu-driver/Manifest")]
        ref = base["sha"] + "..." + head["sha"]
        for replies, expected in [
            ([base], ""),
            ([head, change], ""),
            ([head, dict(change, files=[renamed])], "affecting kernel."),
            ([head, dict(change, files=relevant)], "kernel, multimedia, NPU, firmware diagnostics"),
            ([head, dict(change, files=[other] * 300)], "unavailable"),
            ([head, dict(change, merge_base_commit=head)], "unavailable"),
            ([head, {}], "unavailable"),
            ([{"sha": "main\n::error::"}], "unavailable"),
            ([TimeoutError()], "unavailable"),
        ]:
            with self.subTest(expected=expected), tempfile.TemporaryDirectory() as tmp, patch.object(
                VERSIONS, "fetch_upstream", side_effect=replies
            ) as fetch, patch.dict(os.environ, GITHUB_STEP_SUMMARY=str(Path(tmp) / "summary")), \
                 contextlib.redirect_stdout(io.StringIO()) as output:
                VERSIONS.check_o6n()
                self.assertEqual(fetch.call_count, len(replies))
                summary = Path(tmp) / "summary"
                if not expected:
                    self.assertFalse(summary.exists())
                    self.assertFalse(output.getvalue())
                    continue
                for report in (output.getvalue(), summary.read_text()):
                    self.assertIn(expected, report)
                    self.assertNotIn("::error::", report)
                    if expected != "unavailable":
                        self.assertIn("/compare/" + ref, report)

    def test_act_release_advisory(self):
        stable = {"tag_name": "v0.2.100", "draft": False, "prerelease": False}
        for release, newer in (
            (stable, True),
            ({**stable, "tag_name": "v0.3.0"}, True),
            ({**stable, "tag_name": "v0.2.99"}, False),
            ({**stable, "tag_name": "v0.2.9"}, False),
            ({**stable, "tag_name": "v0.3.0-rc.1"}, False),
            ({**stable, "draft": True}, False),
            ({**stable, "prerelease": True}, False),
            ({"tag_name": "v0.3.0"}, False),
            (None, False),
            (TimeoutError(), False),
        ):
            with self.subTest(release=release), tempfile.TemporaryDirectory() as directory:
                summary = Path(directory) / "summary"
                output = io.StringIO()
                with (
                    patch.object(VERSIONS, "LAST_ASSESSED_ACT", "v0.2.99"),
                    patch.object(VERSIONS, "fetch_upstream", side_effect=[release]) as fetch,
                    patch.dict(os.environ, GITHUB_STEP_SUMMARY=str(summary)),
                    patch.object(sys, "argv", ["check-cix-source-versions.py", "--act-only"]),
                    contextlib.redirect_stdout(output),
                ):
                    VERSIONS.main()
                fetch.assert_called_once_with("https://api.github.com/repos/nektos/act/releases/latest")
                self.assertEqual("::warning" in output.getvalue(), newer)
                self.assertEqual(summary.exists(), newer)
                if newer:
                    text = summary.read_text()
                    for expected in (release["tag_name"], "v0.2.99", "ACT_CURRENT_ARTIFACTS=1", "SHA-256"):
                        self.assertIn(expected, text)

    def test_comparisons_and_retirement(self):
        base = ("6.18.60", "7.4.7")
        maintained = ("6.18.60", "7.4.7")
        cases = (
            ((*base, "7.3.11"), (*maintained, "7.3.11"), 0, "Linux 7.3 (retained): cix-sources 7.3.11, Gentoo 7.3.11"),
            ((*base, "7.3.10"), (*maintained, "7.3.10", "7.3.11"), 0, "is out of date. Gentoo 7.3.11 is available"),
            ((*base, "7.3.10"), (*maintained, "7.3.11"), 0, "Linux 7.3 (retained):",
             "cix-sources 7.3.10 is out of date. Gentoo 7.3.11 is available."),
            ((*base, "7.3.10"), (*maintained, "7.3.9"), 0, "Linux 7.3 (retained):", "is ahead of Gentoo 7.3.9"),
            ((*base, "7.3.9-r3"), (*maintained, "7.3.10-r1"), 0, "Linux 7.3 (retained):", "Gentoo 7.3.10-r1 is available"),
            ((*base, "7.3.11-r1"), (*maintained, "7.3.11-r2"), 1, "cix-sources 7.3.11-r1, Gentoo 7.3.11-r2"),
            ((*base, "7.3.10"), maintained, 0, "Linux 7.4:", "no Linux 7.3 series listed"),
            ((*base, "7.3.10"), ("6.18.61", "7.4.7", "7.3.11"), 1, "out of date: Linux 6.18", "Gentoo 7.3.11"),
            (base, ("6.18.61", "7.4.7"), 1, "out of date: Linux 6.18"),
            (base, ("7.2.15",), 1, "missing Gentoo series: Linux 7.4: cix-sources 7.4.7, upstream absent"),
            (base[:1], maintained, 1, "Missing required maintained cix-sources line(s): 7.4"),
            (base[1:], maintained, 1, "Missing required maintained cix-sources line(s): 6.18"),
            (base, ("6.18.60", "7.4.8"), 1, "out of date: Linux 7.4"),
            (base, ("6.18.60", "7.4.1"), 1, "ahead of Gentoo metadata: Linux 7.4"),
            (base, ("6.18.60",), 1, "missing Gentoo series: Linux 7.4"),
            (("6.18.71-r1", "7.4.0-r1"), ("6.18.71", "7.4.0"), 1, "Gentoo revision mismatch: Linux 6.18"),
            (("6.18.60-r0", "7.4.7"), maintained, 1, "Gentoo revision mismatch: Linux 6.18"),
            (base, ("6.18.60", "7.4.7-r1"), 1, "Gentoo revision mismatch: Linux 7.4"),
            (("6.18.60-r9", "7.4.7"), ("6.18.60-r10", "7.4.7"), 1, "Gentoo revision mismatch"),
            (("6.18.60-r10", "7.4.7"), ("6.18.60-r9", "7.4.7"), 1, "Gentoo revision mismatch"),
            (("6.18.60-r10", "7.4.7"), ("6.18.60-r9", "6.18.60-r10", "7.4.7"), 0,
             "cix-sources 6.18.60-r10, Gentoo 6.18.60-r10"),
            ((*base, "6.18.59-r2"), maintained, 0, "Linux 6.18:", "cix-sources 6.18.59-r2 is out of date"),
            ((*base, "6.18.59-r2"), (*maintained, "6.18.59-r1"), 1, "Gentoo revision mismatch"),
        )
        for local, upstream, code, diagnostic, *warnings in cases:
            with self.subTest(local=local, upstream=upstream), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                for v in local:
                    (root / f"cix-sources-{v}.ebuild").touch()
                metadata = root / "upstream.json"
                metadata.write_text(json.dumps([{"name": f"gentoo-sources-{v}.ebuild"} for v in upstream]))
                summary = root / "summary"
                result = subprocess.run([sys.executable, SCRIPTS / "check-cix-source-versions.py",
                                         "--package-dir", root, "--upstream-json", metadata],
                                        env={**os.environ, "GITHUB_STEP_SUMMARY": str(summary)},
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertIn(diagnostic, result.stdout + result.stderr)
                self.assertEqual(result.stdout.count("::warning title=Retained CIX kernel::"), len(warnings))
                self.assertEqual(summary.exists(), bool(warnings))
                for warning in warnings:
                    self.assertIn(warning, result.stdout)
                    self.assertIn(warning, summary.read_text())
                if code == 0:
                    self.assertNotIn("out of date: Linux", result.stdout)

    def test_broken_upstream_is_not_retirement(self):
        for payload in ("[]", "{}", "[null]", "not JSON"):
            with self.subTest(payload=payload), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                for v in ("6.18.60", "7.4.7"):
                    (root / f"cix-sources-{v}.ebuild").touch()
                metadata = root / "upstream.json"
                metadata.write_text(payload)
                result = subprocess.run([sys.executable, SCRIPTS / "check-cix-source-versions.py",
                                         "--package-dir", root, "--upstream-json", metadata],
                                        capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("upstream absent", result.stdout)


if __name__ == "__main__":
    unittest.main()
