#!/usr/bin/env python3
"""Exercise package identities, payload sharing and failure gates with real .debs."""

import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import textwrap
from types import SimpleNamespace
import unittest
import uuid


SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


MATRIX = load("discover-cix-matrix")
ASSEMBLE = load("assemble-cix-debs")


class PackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        parent = ROOT / ".worktrees"
        parent.mkdir(exist_ok=True)
        session = os.environ.get("CODEX_THREAD_ID") or os.environ.get("GITHUB_RUN_ID") or str(uuid.uuid4())
        cls.workspace = tempfile.TemporaryDirectory(prefix=f"codex-agent-{session}-deb-tests-", dir=parent)
        cls.addClassCleanup(cls.workspace.cleanup)

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(dir=self.workspace.name)
        self.addCleanup(self.directory.cleanup)
        self.work = Path(self.directory.name)

    def test_gentoo_source_install_keeps_ordinary_payload(self):
        package = ROOT / "sys-kernel/cix-sources"
        for ebuild in sorted(package.glob("cix-sources-*.ebuild")):
            version = ebuild.stem.removeprefix("cix-sources-")
            kernel, _, revision = version.partition("-r")
            source = ebuild.read_text()
            phases = []
            for name in ("_cix_acpi_has_dsdt_profile", "src_install", "pkg_postinst"):
                start = source.index(f"\n{name}() {{")
                end = source.index("\n}\n", start) + 2
                phases.append(source[start:end])
            for acpi in ("no", "supplemental", "full"):
                with self.subTest(version=version, acpi=acpi):
                    fixture = self.work / f"{version}-{acpi}"
                    image = fixture / "image"
                    build = fixture / "build"
                    profiles = build / "cix-acpi-table-upgrade"
                    for base in (profiles, *(profiles / board / suffix
                                             for board in ("o6", "o6n")
                                             for suffix in ("", "1.2", "1.3"))):
                        variants = ["initramfs"]
                        if acpi == "full":
                            variants.append("initramfs-dsdt")
                        for variant in variants:
                            aml = base / variant / "kernel/firmware/acpi"
                            aml.mkdir(parents=True)
                            (aml / "fixture.aml").touch()
                            (base / f"{variant}.list").write_text("fixture\n")
                    script = r"""
                        die() { exit 1; }
                        use() {
                            [[ $1 == acpi-table-upgrade && $acpi != no ||
                               $1 == acpi-table-upgrade-dsdt && $acpi == full ]]
                        }
                        elog() { printf '%s\n' "${1-}"; }
                        dodoc() { mkdir -p "$ED/docs"; cp "$@" "$ED/docs/"; }
                        insinto() { destination=$ED$1; }
                        doins() { mkdir -p "$destination"; cp "$@" "$destination/"; }
                        kernel-2_src_install() {
                            mkdir -p "$ED/usr/src/linux-$CKV"
                            touch "$ED/usr/src/linux-$CKV/Makefile"
                        }
                        kernel-2_pkg_postinst() { :; }
                    """ + "\n".join(phases) + "\nsrc_install\npkg_postinst\n"
                    env = dict(os.environ, ED=str(image), T=str(build), CKV=kernel,
                               PV=kernel, PR=f"r{revision or '0'}", acpi=acpi,
                               FILESDIR=str(package / "files"))
                    result = subprocess.run(["bash", "-ec", script], env=env,
                                            check=True, capture_output=True, text=True)
                    prefix = image / f"usr/src/linux-{kernel}-cix{f'-r{revision}' if revision else ''}"
                    self.assertTrue((prefix / "Makefile").exists())
                    self.assertEqual({p.name for p in (image / "docs").iterdir()},
                                     {"README.md", "PATCHES.md", "ACPI_TABLE_UPGRADE.md"})
                    self.assertFalse((prefix / "orion-o6-efi").exists())
                    installed = prefix / "cix-acpi-table-upgrade"
                    self.assertEqual(installed.exists(), acpi != "no")
                    if acpi != "no":
                        self.assertIn("Optional ACPI corrections", result.stdout)
                        for pattern in ("fixture.aml", "initramfs*.list"):
                            self.assertEqual(
                                {p.relative_to(installed) for p in installed.rglob(pattern)},
                                {p.relative_to(profiles) for p in profiles.rglob(pattern)},
                            )
                    else:
                        self.assertNotIn("Optional ACPI corrections", result.stdout)
                    self.assertIn("kconfig_update.py --help", result.stdout)
                    self.assertEqual((prefix / "kconfig_update.py").read_bytes(),
                                     (package / "files/kconfig_update.py").read_bytes())

    def test_debian_workflow_repackages_image_without_qualification_payload(self):
        workflow = (ROOT / ".github/workflows/cix-kernel-debs.yml").read_text()
        start = workflow.index('          for image_deb in "${image_debs[@]}"; do')
        end = workflow.index('\n          done\n', start) + len('\n          done\n')
        repackage = textwrap.dedent(workflow[start:end])
        package_name = "linux-image-6.18.67-cix-o6-acpi-fw1.2-arm64"
        package = self.work / "initial"
        package.mkdir()
        ASSEMBLE.write_control(package, {"Package": package_name, "Version": "6.18.67-1",
                                        "Architecture": "arm64", "Maintainer": "CIX Test <test@example.invalid>",
                                        "Description": "Test package"})
        release = package_name.removeprefix("linux-image-")
        hooks = {}
        for hook in ("preinst", "postinst", "prerm", "postrm"):
            hooks[hook] = (f'#!/bin/sh\nexport INITRD=Yes\nrun-parts --arg="{release}" '
                           f'--arg="/boot/vmlinuz-{release}" /etc/kernel/{hook}.d\n')
            script = package / "DEBIAN" / hook
            script.write_text(hooks[hook])
            script.chmod(0o755)
        (package / "boot").mkdir()
        image = f"boot/vmlinuz-{release}"
        config = f"boot/config-{release}"
        (package / config).write_text("CONFIG_BLK_DEV_INITRD=y\n")
        boot_image = package / image
        boot_image.write_bytes(b"kernel image")
        modules = f"usr/lib/modules/{release}"
        module = f"{modules}/kernel/drivers/remoteproc/cix_dsp_rproc.ko"
        (package / module).parent.mkdir(parents=True)
        (package / module).write_bytes(b"module fixture")
        indexes = [f"{modules}/modules.dep{suffix}" for suffix in ("", ".bin")]
        for index in indexes:
            (package / index).write_bytes(b"index")
        deb = ASSEMBLE.build_package(package, self.work)
        ebuild = self.work / "package.ebuild"
        ebuild.write_text('${FILESDIR}/90221-arm64-preserve-orion-hifi5-aperture-compatibly.patch\n')
        env = dict(os.environ, RUNNER_TEMP=str(self.work), GITHUB_WORKSPACE=str(ROOT),
                   BOARD_PROFILE="o6-acpi", KERNEL_EBUILD=str(ebuild))
        repack_command = ["bash", "-euc", 'image_debs=("$1")\n' + repackage, "bash", deb]
        subprocess.run(repack_command, env=env, check=True, capture_output=True)
        ASSEMBLE.check_archive(deb)
        installed = self.work / "repacked"
        subprocess.run(["dpkg-deb", "-R", deb, installed], check=True, capture_output=True)
        for hook, content in hooks.items():
            script = installed / "DEBIAN" / hook
            self.assertEqual(script.read_text(), content)
            self.assertEqual(script.stat().st_mode & 0o777, 0o755)
        self.assertEqual(ASSEMBLE.run("dpkg-deb", "-f", deb, "Depends").strip(),
                         "kmod, linux-base, initramfs-tools | linux-initramfs-tool")
        self.assertEqual((installed / image).read_bytes(), boot_image.read_bytes())
        subprocess.run(["md5sum", "--quiet", "-c", "DEBIAN/md5sums"], cwd=installed, check=True)
        self.assertEqual({name for name, entry in ASSEMBLE.inventory(installed).items() if entry[0] == "file"},
                         {image, config, *indexes, f"usr/share/{package_name}/kconfig_update.py", module,
                          *(f"usr/share/doc/{package_name}/{doc}.md" for doc in
                            ("README", "PATCHES", "ACPI_TABLE_UPGRADE"))})

        for damaged in (config, indexes[1], "DEBIAN/postrm"):
            target = package / damaged
            saved = target.read_bytes()
            target.write_bytes(saved.replace(b"Yes", b"No") if damaged.startswith("DEBIAN") else b"")
            deb.unlink()
            ASSEMBLE.build_package(package, self.work)
            result = subprocess.run(repack_command, env=env, capture_output=True)
            self.assertNotEqual(result.returncode, 0, damaged)
            target.write_bytes(saved)
        deb.unlink()
        (package / module).unlink()
        ASSEMBLE.build_package(package, self.work)
        failed = subprocess.run(repack_command, env=env, capture_output=True, text=True)
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("Missing XAF remoteproc module", failed.stderr)

    def matrix(self, *, o6_ssdt_qualification=False, o6n_full_qualification=False):
        package = self.work / "ebuilds"
        package.mkdir()
        (package / "files").symlink_to(ROOT / "sys-kernel/cix-sources/files", target_is_directory=True)
        for version in ("6.18.54", "7.4.7-r1"):
            (package / f"cix-sources-{version}.ebuild").touch()
        return MATRIX.expand_build_matrix(
            MATRIX.select_ebuilds(package), o6_ssdt_qualification=o6_ssdt_qualification,
            o6n_full_qualification=o6n_full_qualification,
        )

    def test_incremental_and_sharded_matrices(self):
        args = SimpleNamespace(package_dir=ROOT / "sys-kernel/cix-sources",
                               o6_ssdt_qualification=False, o6n_full_qualification=False,
                               only_line=None, shard_validation=False)
        local = MATRIX.build_matrices(args)
        self.assertEqual(len(local["build"]["include"]), 16)
        self.assertEqual(local["validation"]["include"], MATRIX.select_ebuilds(args.package_dir))
        args.shard_validation = True
        hosted = MATRIX.build_matrices(args)
        self.assertEqual(hosted["build"], local["build"])
        self.assertEqual(hosted["ubuntu_config"], local["ubuntu_config"])
        self.assertEqual(hosted["validation"]["include"], [
            dict(row, shard=shard) for row in local["validation"]["include"]
            for shard in ("board", "strict")
        ])
        args.o6_ssdt_qualification = args.o6n_full_qualification = True
        full = MATRIX.build_matrices(args)
        for line in MATRIX.MAINTAINED_LINES:
            args.only_line = line
            partial = MATRIX.build_matrices(args)
            for key in ("build", "validation"):
                self.assertEqual(partial[key]["include"],
                                 [r for r in full[key]["include"] if r["line"] == line])
            self.assertEqual(len(partial["build"]["include"]), 10)
            self.assertEqual([r["consumers"] for r in partial["ubuntu_config"]["include"]], [line])

    def test_debian_revision_is_independent_of_gentoo(self):
        package = self.work / "ebuilds"
        package.mkdir()
        for suffix in ("", "-r0", "-r1", "-r9"):
            for pv in ("6.18.54", "7.4.7"):
                (package / f"cix-sources-{pv}{suffix}.ebuild").touch()
            for row in MATRIX.select_ebuilds(package):
                self.assertEqual(row["version"], row["pv"] + suffix)
                self.assertEqual(row["pr"], suffix.lstrip("-") or "r0")
                self.assertEqual(row["deb_revision"], 1)
                self.assertEqual(row["deb_version"], row["pv"] + "-1")
            for ebuild in package.iterdir():
                ebuild.unlink()

    def test_next_build_sorts_after_deb_20261228_2(self):
        package = self.work / "ebuilds"
        package.mkdir()
        for pv in ("6.18.71", "7.4.0"):
            (package / f"cix-sources-{pv}.ebuild").touch()
        for row in MATRIX.select_ebuilds(package):
            self.assertGreater(row["deb_revision"], 2)
            subprocess.run(["dpkg", "--compare-versions", row["deb_version"],
                            "gt", row["pv"] + "-2"], check=True)

    def test_o6_ssdt_qualification(self):
        package = self.work / "ebuilds"
        package.mkdir()
        (package / "files").symlink_to(ROOT / "sys-kernel/cix-sources/files", target_is_directory=True)
        for version in ("6.18.66-r1", "6.18.67", "7.4.7-r1", "7.4.8"):
            (package / f"cix-sources-{version}.ebuild").touch()
        selected = MATRIX.select_ebuilds(package)
        self.assertEqual({row["deb_version"] for row in selected}, {"6.18.67-1", "7.4.8-1"})
        defaults = MATRIX.expand_build_matrix(selected)["include"]
        rows = MATRIX.expand_build_matrix(selected, o6_ssdt_qualification=True)["include"]
        self.assertEqual(len(defaults), 16)
        self.assertEqual(rows[:16], defaults)
        self.assertEqual(len({(row["pv"], row["board_package"]) for row in rows}), 18)
        expected = [
            dict(row, board_package="o6-acpi-fw1.2-arm64-64k-ssdt",
                 acpi_table_upgrade="ssdt", acpi_initramfs_profile="initramfs")
            for row in defaults if row["board_package"] == "o6-acpi-fw1.2-arm64-64k"
        ]
        self.assertEqual(rows[16:], expected)

    def test_flavours_and_firmware_names(self):
        rows = self.matrix()["include"]
        self.assertEqual(len(rows), 16)
        self.assertEqual({row["board_package"] for row in rows}, {
            f"{board}-acpi-fw{firmware}-{flavour}"
            for board in ("o6", "o6n") for firmware in ("1.2", "1.3")
            for flavour in ("arm64", "arm64-64k")
        })
        for row in rows:
            expected = "arm64-64k" if row["config_flavour"] == "generic-64k" else "arm64"
            self.assertEqual(row["config_package"], expected)

    def test_package_flavour_matches_frozen_page_size(self):
        for seed in set(MATRIX.UBUNTU_CONFIG_SEED_BY_LINE.values()):
            directory = ROOT / ".github/fallbacks/cix-external-inputs/ubuntu-configs" / seed
            for flavour, symbol in (("generic", "CONFIG_ARM64_4K_PAGES=y"),
                                    ("generic-64k", "CONFIG_ARM64_64K_PAGES=y")):
                config = (directory / f"arm64-{flavour}.config").read_text().splitlines()
                self.assertIn(symbol, config)
                self.assertNotIn("CONFIG_ARM64_16K_PAGES=y", config)

    def make_inputs(self, matrix):
        inputs = self.work / "inputs"
        inputs.mkdir()
        for index, row in enumerate(matrix["include"]):
            destination = inputs / f"variant-{index}"
            destination.mkdir()
            release = f"{row['pv']}-cix-{row['board_package']}"
            for kind in ("image", "headers", "libc-dev"):
                name = "linux-libc-dev" if kind == "libc-dev" else f"linux-{kind}-{release}"
                root = self.work / f"root-{index}-{kind}"
                root.mkdir()
                fields = {"Package": name, "Version": row["deb_version"],
                          "Architecture": "arm64", "Section": "kernel",
                          "Maintainer": "CIX Test <test@example.invalid>",
                          "Description": "Test package"}
                ASSEMBLE.write_control(root, fields)
                doc = root / "usr/share/doc" / name
                doc.mkdir(parents=True)
                (doc / "changelog.Debian.gz").write_bytes(f"metadata-{index}".encode())
                (doc / "copyright").write_text("GPL-2.0\n")
                if kind == "headers":
                    tree = root / "usr/src" / name
                    for path, content in {
                        "Makefile": "all:\n\t@cat include/test.h\n",
                        "include/test.h": f"/* common {row['pv']} */\n",
                        "scripts/tool": "#!/bin/sh\necho common\n",
                        "include/same.h": "same bytes but different permissions\n",
                        "include/config/auto.conf": f"CONFIG_FLAVOUR={index}\n",
                        "include/config/kernel.release": release + "\n",
                        "include/generated/autoconf.h": f"#define VARIANT {index}\n",
                        "arch/arm64/include/generated/same.h": "generated, keep private\n",
                        "Module.symvers": f"symbol-{index}\n",
                    }.items():
                        file = tree / path
                        file.parent.mkdir(parents=True, exist_ok=True)
                        file.write_text(content)
                    (tree / "scripts/tool").chmod(0o755)
                    (tree / "include/same.h").chmod(0o600 if index % 2 else 0o644)
                    (tree / "include/alias.h").symlink_to("test.h")
                    link = root / "lib/modules" / release / "build"
                    link.parent.mkdir(parents=True)
                    link.symlink_to(f"/usr/src/{name}")
                    # Force different archive timestamps without changing data.
                    os.utime(tree / "include/test.h", (1700000000 + index, 1700000000 + index))
                elif kind == "image":
                    boot = root / "boot"
                    boot.mkdir()
                    (boot / f"vmlinuz-{release}").write_bytes(f"image-{index}".encode())
                else:
                    include = root / "usr/include/linux"
                    include.mkdir(parents=True)
                    (include / "version.h").write_text(f"/* userspace {row['pv']} */\n")
                ASSEMBLE.build_package(root, destination)
        return inputs

    def assemble(self, inputs, matrix):
        return ASSEMBLE.assemble(inputs, self.work / "output", self.work / "assembly", matrix)

    def test_headers_omit_only_the_orphan_kernel_doc_link(self):
        row = self.matrix()["include"][0]
        variants = ("orphan", "linked", "regular")
        self.make_inputs({"include": [dict(row, board_package=v) for v in variants]})
        roots = [self.work / f"root-{i}-headers" for i in range(len(variants))]

        def doc(root, variant):
            return root / "usr/src" / f"linux-headers-{row['pv']}-cix-{variant}" / "scripts/kernel-doc"

        for i, name in enumerate(("orphan", "linked")):
            doc(roots[i], name).symlink_to("../tools/docs/kernel-doc")
        doc(roots[1], "linked").resolve().parent.mkdir(parents=True)
        doc(roots[1], "linked").write_text("# linked\n")
        doc(roots[2], "regular").write_text("# script\n")
        output = self.work / "out"
        output.mkdir()
        ASSEMBLE.split_headers(roots, row["pv"], row["deb_version"], output)
        installed = self.work / "installed"
        for deb in output.glob("*.deb"):
            ASSEMBLE.run("dpkg-deb", "-x", deb, installed)
        self.assertFalse(os.path.lexists(doc(installed, "orphan")))
        self.assertTrue(doc(installed, "linked").is_symlink())
        self.assertEqual(doc(installed, "linked").read_text(), "# linked\n")
        self.assertEqual(doc(installed, "regular").read_text(), "# script\n")

    def test_real_packages_reconstruct_every_original_headers_tree(self):
        matrix = self.matrix()
        inputs = self.make_inputs(matrix)
        originals = {}
        for deb in inputs.rglob("linux-headers-*.deb"):
            root = self.work / (deb.parent.name + "-original")
            ASSEMBLE.run("dpkg-deb", "-R", deb, root)
            originals[deb.name] = ASSEMBLE.inventory(root)
        report = self.assemble(inputs, matrix)
        output = self.work / "output"
        self.assertEqual(len(list(output.glob("*.deb"))), 36)
        self.assertEqual(len(list(output.glob("linux-libc-dev_*.deb"))), 2)
        self.assertEqual(len(list(output.glob("*-cix-common_*.deb"))), 2)
        for version, result in report.items():
            self.assertEqual(result["libc_variants_verified"], 8)
            self.assertEqual(result["shared_files"], 3)
        # Install the common and flavour payloads into one filesystem namespace.
        installed = self.work / "installed"
        installed.mkdir()
        for deb in output.glob("*-cix-common_*.deb"):
            ASSEMBLE.run("dpkg-deb", "-x", deb, installed)
        for deb in output.glob("linux-headers-*.deb"):
            if "-cix-common_" in deb.name:
                continue
            root = self.work / (deb.stem + "-check")
            ASSEMBLE.run("dpkg-deb", "-R", deb, root)
            fields = ASSEMBLE.read_control((root / "DEBIAN/control").read_text())
            pv = fields["Package"].split("-cix-", 1)[0].removeprefix("linux-headers-")
            self.assertEqual(fields["Depends"], f"linux-headers-{pv}-cix-common (= {fields['Version']})")
            ASSEMBLE.run("dpkg-deb", "-x", deb, installed)
            original = originals[deb.name]
            rebuilt = ASSEMBLE.inventory(root)
            for name, entry in rebuilt.items():
                if entry[0] == "link" and original[name][0] == "file":
                    rebuilt[name] = ASSEMBLE.signature((installed / name).resolve())
            self.assertEqual(rebuilt, original)
            tree = installed / "usr/src" / fields["Package"]
            self.assertEqual(ASSEMBLE.run("make", "-s", "-C", tree).strip(), f"/* common {pv} */")

    def test_qualification_artifacts_are_distinct(self):
        matrix = self.matrix(o6_ssdt_qualification=True, o6n_full_qualification=True)
        variants = [r for r in matrix["include"] if r["board_profile"] == "o6n-acpi" and r["firmware"] == "1.3"]
        self.assertEqual(len(variants), 6)
        for row in variants:
            full = row["board_package"].endswith("-full")
            if full:
                self.assertEqual(row["config_flavour"], "generic-64k")
            self.assertEqual(row["acpi_table_upgrade"], "dsdt" if full else "ssdt")
            self.assertEqual(row["acpi_initramfs_profile"], "initramfs-dsdt" if full else "initramfs")
        self.assemble(self.make_inputs(matrix), matrix)
        output = self.work / "output"
        self.assertEqual(len(list(output.glob("*.deb"))), 44)
        self.assertEqual(len(list(output.glob("linux-image-*.deb"))), 20)
        self.assertEqual(len(list(output.glob("linux-headers-*-full_*.deb"))), 2)
        self.assertEqual(len(list(output.glob("linux-image-*-full_*.deb"))), 2)
        self.assertEqual(len(list(output.glob("linux-headers-*-ssdt_*.deb"))), 2)
        self.assertEqual(len(list(output.glob("linux-image-*-ssdt_*.deb"))), 2)
        self.assertFalse(any("7.2.15" in deb.name for deb in output.glob("*.deb")))

    def test_reject_runner_ownership_even_when_testing_as_root(self):
        # Extraction as an unprivileged user loses the archive's numeric IDs.
        (self.work / "debian-binary").write_text("2.0\n")
        (self.work / "control").write_text("Package: linux-image-test\n")
        (self.work / "boot").mkdir()
        for uid, gid, mode in ((1001, 0, "755"), (0, 1001, "755"), (0, 0, "777")):
            with self.subTest(uid=uid, gid=gid, mode=mode):
                (self.work / "boot").chmod(int(mode, 8))
                for name, entry, owner, group in (("control.tar", "control", uid, 0),
                                                  ("data.tar", "boot", 0, gid)):
                    subprocess.run(["tar", "--numeric-owner", f"--owner={owner}", f"--group={group}",
                                    "-cf", name, entry], cwd=self.work, check=True)
                subprocess.run(["ar", "rc", "bad.deb", "debian-binary", "control.tar", "data.tar"],
                               cwd=self.work, check=True)
                error = f"owned by {uid}:{gid}" if uid or gid else "unsafe mode 777"
                with self.assertRaisesRegex(ValueError, error):
                    ASSEMBLE.check_archive(self.work / "bad.deb")

    def test_reject_different_userspace_payload(self):
        matrix = self.matrix()
        inputs = self.make_inputs(matrix)
        deb = next((inputs / "variant-1").glob("linux-libc-dev_*.deb"))
        root = self.work / "changed-libc"
        ASSEMBLE.run("dpkg-deb", "-R", deb, root)
        (root / "usr/include/linux/version.h").write_text("unexpected ABI difference\n")
        deb.unlink()
        ASSEMBLE.build_package(root, deb.parent)
        with self.assertRaisesRegex(ValueError, "userspace headers differ"):
            self.assemble(inputs, matrix)

    def test_reject_missing_or_duplicate_variant(self):
        matrix = self.matrix()
        inputs = self.make_inputs(matrix)
        deb = next((inputs / "variant-0").glob("linux-headers-*.deb"))
        shutil.copy2(deb, deb.with_name("duplicate.deb"))
        with self.assertRaisesRegex(ValueError, "unexpected or duplicate package"):
            self.assemble(inputs, matrix)
        deb.with_name("duplicate.deb").unlink()
        next((inputs / "variant-0").glob("linux-libc-dev_*.deb")).unlink()
        with self.assertRaisesRegex(ValueError, "incomplete userspace-header variants"):
            self.assemble(inputs, matrix)


if __name__ == "__main__":
    if shutil.which("dpkg-deb") is None:
        raise SystemExit("dpkg-deb is required: run these checks in Debian/Ubuntu")
    unittest.main()
