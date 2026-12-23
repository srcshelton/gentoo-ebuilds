# Orion kernel development

This branch builds the CIX kernel and userspace headers for the Radxa Orion O6 and O6N. The [kernel guide](sys-kernel/cix-sources/files/README.md) covers configuration and installation. The [overlay on master](https://github.com/srcshelton/gentoo-ebuilds/tree/master) carries production packages.

Gentoo supplies the parent repository. The overlay provides the kernel eclass and its local toolchain helper. For local CI, run `make -f .github/Makefile help` from this checkout.

Run `make -C .github act` with standard act. It uses upload-artifact v5 and download-artifact v7 for compatibility. To run the same artifact steps as GitHub with a [compatible executable](https://github.com/srcshelton/act/commit/918bb976304f87b5543a5edd97a5beba2da7b7fc), use `make -C .github ACT_BIN=/path/to/act ACT_CURRENT_ARTIFACTS=1`. The executable runs on the host. Use `ACT_RUNTIME` instead to run act inside Apple container, Podman or Docker.

The scheduled version check flags newer stable releases of [nektos/act](https://github.com/nektos/act/releases). Repeat the inter-job artifact transfer checks on native macOS and Docker with the official executable and `ACT_CURRENT_ARTIFACTS=1`. Compare the files and SHA-256 checksums. If the fallbacks are still needed, update `LAST_ASSESSED_ACT` in [the version check](.github/scripts/check-cix-source-versions.py) after testing. Once both pass, remove the advisory, selector, legacy artifact actions and their Dependabot exclusions together.

Pushes to both branches run the repository and source checks. Pull requests that change build inputs and manual runs also build the image matrix. A manual run with `packages` enabled assembles the sixteen standard variants and their checksums for review. It cannot publish a release. Scheduled checks on master dispatch to this branch.

For a release, check out the current master commit in a separate, detached worktree. Run this branch's `local/bin/promote-cix-release.py` there with the full development and master commit IDs. Review the proposed file changes, then repeat with `--commit "subject"`. Test that exact commit before a fast-forward push. The tool refuses independent changes to the shared package or workflow paths. Keep the previous development commit reachable for the next comparison.

The [O6 boot checks](local/bin/O6_BOOT_CHECKS.md) cover attended hardware testing. The firmware comparison in `.github/scripts/cix-sources/check-orion-xhci-archive.py` takes a prepared kernel's `drivers/acpi/tables.c` and `cix-acpi-table-upgrade` directory. Add `--mpam` on 7.3 and use `--firmware-repo PATH --compare-revision 48cc5a3151efdd3d9439ef0a92d2b2380e071c8d` for the four-profile comparison, with the firmware source references available locally.
