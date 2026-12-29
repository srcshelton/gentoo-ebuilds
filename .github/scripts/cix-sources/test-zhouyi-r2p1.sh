#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0
# Use an out-of-tree ARM64 lab build, never a package output directory.
# Prepare sources with create-patched-kernel.sh. Seed the output with an
# ARM64 .config to reuse a guest build, or start from an empty directory.
set -euo pipefail
[[ $# == 3 && ( $3 == 4 || $3 == 64 ) ]] || {
	echo "usage: $0 PREPARED_KERNEL GUEST_BUILD 4|64" >&2
	exit 2
}
src=$(realpath "$1")
suite=$(realpath "$(dirname "$0")/test-zhouyi-r2p1.c")
mkdir -p "$2"
out=$(realpath "$2")
[[ $src != "$out" && -f $src/drivers/misc/armchina-npu/aipu_mm.c ]]
kmake=(make -C "$src" -s ARCH=arm64 O="$out" -j"${JOBS:-2}")
cfg=$out/.config
if [[ ! -f $cfg ]]; then
	"${kmake[@]}" allnoconfig
fi
"$src/scripts/config" --file "$cfg" \
	-e ARCH_CIX -e OF -e TTY -e PRINTK -e KALLSYMS -e SMP \
	-e SERIAL_AMBA_PL011 -e SERIAL_AMBA_PL011_CONSOLE \
	-e PCI -e PCI_MSI -e PCI_HOST_GENERIC -e IOMMU_SUPPORT -e ARM_SMMU_V3 \
	-d IOMMU_DEFAULT_DMA_LAZY -d IOMMU_DEFAULT_PASSTHROUGH -e IOMMU_DEFAULT_DMA_STRICT \
	-e SYNC_FILE -e DMA_SHARED_BUFFER -e MISC_DEVICES -e ARMCHINA_NPU \
	-d ARMCHINA_NPU_R2P0 -d MODULES -d WERROR -e DEBUG_KERNEL -e DMA_API_DEBUG \
	-e KUNIT -d KUNIT_ALL_TESTS -d KUNIT_TEST -d KUNIT_EXAMPLE_TEST \
	-e KUNIT_DEFAULT_ENABLED -e KUNIT_AUTORUN_ENABLED \
	--set-str INITRAMFS_SOURCE "" -d ACPI_CIX_ORION_PACKAGED_UPGRADE \
	-d ACPI_TABLE_UPGRADE -d CIX_RADXA_ORION_ACPI \
	-d ARM64_4K_PAGES -d ARM64_16K_PAGES -d ARM64_64K_PAGES -e "ARM64_${3}K_PAGES" \
	--set-str LOCALVERSION "-zhouyi-${3}k"
"${kmake[@]}" olddefconfig
for option in "ARM64_${3}K_PAGES" KUNIT DMA_API_DEBUG PCI_HOST_GENERIC ARMCHINA_NPU \
	ARM_SMMU_V3 IOMMU_DEFAULT_DMA_STRICT SERIAL_AMBA_PL011_CONSOLE; do
	grep -qx "CONFIG_$option=y" "$cfg" || { echo "missing CONFIG_$option" >&2; exit 1; }
done
# No source edits or Kconfig hooks in the shipped kernel.
cases=26
flags="-include $suite"
if grep -Fq 'bool trial_started;' "$src/drivers/misc/armchina-npu/aipu_job_manager.h"; then
	cases=11
	flags+=" -DZY_ADMISSION_TEST"
fi
"${kmake[@]}" "CFLAGS_aipu_mm.o=$flags" Image
# A restored source archive can predate objects from the other profile.
# Catch a stale V3 backend before launching the guest.
if ! grep -Fq 'bool trial_started;' "$src/drivers/misc/armchina-npu/aipu_job_manager.h" &&
	LC_ALL=C grep -aFq 'X2 pool stop sample=' "$out/arch/arm64/boot/Image"; then
	echo "diagnostic V3 object in ordinary test image, use a fresh guest build directory" >&2
	exit 1
fi
log=$out/zhouyi.log
timeout 90 qemu-system-aarch64 -M virt,iommu=smmuv3,gic-version=3 -cpu max -m 768M \
	-smp 2 -device pci-testdev -nodefaults -nographic -serial stdio -no-reboot \
	-kernel "$out/arch/arm64/boot/Image" \
	-append 'console=ttyAMA0 earlycon=pl011,0x9000000 ignore_loglevel iommu.strict=1 kunit.filter_glob=zhouyi* kunit_shutdown=poweroff panic=-1' \
	>"$log" 2>&1 || { tail -40 "$log"; exit 1; }
sed -n '/# Subtest: zhouyi-r2p1/,$p' "$log"
grep -q "page size $((1024 * $3)), strict DMA domain" "$log"
grep -q 'DMA-API: debugging enabled' "$log"
grep -q "^# zhouyi-r2p1: pass:$cases fail:0 skip:0 total:$cases" "$log"
grep -q '^ok 1 zhouyi-r2p1' "$log"
if grep -E 'not ok|WARNING:|BUG:|Kernel panic|DMA-API: ' "$log" |
	grep -vE '^DMA-API: (preallocated|debugging enabled)'; then
	exit 1
fi
