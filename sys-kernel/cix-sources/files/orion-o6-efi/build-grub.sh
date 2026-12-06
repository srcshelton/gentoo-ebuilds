#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Build the native AArch64 packer and matching module set together.
set -eu
if [ "$#" -ne 2 ] || [ "$(uname -sm)" != 'Linux aarch64' ]; then
    echo 'usage (native AArch64 Linux): sh build-grub.sh grub-2.12.tar.xz NEW_DIRECTORY' >&2
    exit 2
fi
src=$(realpath "$1")
kit=$(dirname "$(realpath "$0")")
expected=f3c97391f7c4eaa677a78e090c7e97e6dc47b16f655f04683ebd37bef7fe0faa
[ "$(sha256sum < "$src" | cut -d' ' -f1)" = "$expected" ] || {
    echo 'GRUB 2.12 source digest mismatch' >&2
    exit 1
}
mkdir -m 0700 -- "$2"
prefix=$(realpath "$2")
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
tar -xJf "$src" -C "$work"
cd "$work/grub-2.12"
cp "$kit/o6launch.c" grub-core/commands/efi/
cat >> grub-core/Makefile.core.def <<'END'

module = {
  name = o6launch;
  arm64_efi = commands/efi/o6launch.c;
  enable = arm64_efi;
};
END
PYTHON=python3 ./autogen.sh
touch grub-core/extra_deps.lst
./configure --prefix="$prefix" --target=aarch64 --with-platform=efi --disable-werror \
    --disable-nls --disable-grub-mkfont --disable-grub-mount --disable-grub-themes --disable-efiemu
make -j"${JOBS:-2}" AWK=gawk
make install AWK=gawk
