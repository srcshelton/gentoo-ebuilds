# Orion kernel development

This branch builds the CIX kernel and userspace headers for the Radxa Orion O6 and O6N. The [kernel guide](sys-kernel/cix-sources/files/README.md) covers configuration and installation. The [overlay on master](https://github.com/srcshelton/gentoo-ebuilds/tree/master) carries production packages.

Gentoo supplies the parent repository. The overlay provides the kernel eclass and its local toolchain helper. For local CI, run `make -f .github/Makefile help` from this checkout.
