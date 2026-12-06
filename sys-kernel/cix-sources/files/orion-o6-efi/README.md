# Orion HiFi5 boot memory

On stock Radxa Orion O6 BIOS 1.2.4 the observed EFI map exposes the DSP aperture at `0xcde00000–0xcfffffff` as conventional RAM. The reviewed firmware sources extend this legacy policy to O6 BIOS 1.2.1–1.2.3 and O6N BIOS 1.2.4. Keep these 34 MiB out of all boot payload allocations, including kernel Image, compressed Image, external initrd, and any recovery image. This requirement applies with both DSP consumers disabled and with native ACPI, full table upgrades, SSDT-only upgrades or DT.

The protected kernel checks the EFI map at entry, again at ExitBootServices, and against Linux memory before paging. On matching legacy firmware it requires a prior exact loader claim (EFI type `0x80004358`) or a native firmware exclusion. A conventional or conflicting map stops boot. The EFI stub has already been loaded by the time it can perform this check. Loading a kernel or initrd using an ordinary GRUB menu, an EFI shell or a direct firmware entry on stock firmware can therefore damage the aperture before any error is visible. A late Linux no-map operation or a restricted `mem=` range cannot establish pre-boot ownership.

Corrected 1.2 firmware with `PcdCustomFirmwareFixesEnable` builds an `EfiReservedMemoryType` allocation HOB for the 34 MiB range before DXE allocates pages. The 1.3 source reserves 50 MiB from `0xcde00000` through `0xd0ffffff`. For Radxa O6 and O6N BIOS 1.3.0 through 1.3.3, the stub and arm64 require EFI Reserved descriptors covering that complete 50 MiB range and refuse a hole, a 34 MiB claim, conflicting owners or an exposed tail. The known build suffixes `+fixes`, `+experimental` and `+maskXXXXXXXX` identify derived releases. These require native EFI Reserved coverage for the entire size of their base release. An unsupported version or vendor on an identified Orion stops boot. A positive Orion DT identification without an EFI memory map also stops before general memory setup, including a kernel built without EFI.

Use ordinary EFI boot with firmware whose complete native handoff has been verified for the exact board and configuration. Keep the firmware reservation intact. An ACPI table upgrade cannot change the EFI allocator.

## Stock O6 1.2.4 launcher

This kit builds a standalone AArch64 GRUB EFI executable for one stock O6 1.2.4 payload. It accepts the 6.18.67 and 7.3.8 O6 firmware-1.2 4 KiB and 64 KiB package release names, including the 64 KiB SSDT-only variant and their `-dma350-restricted` candidate names. It verifies the stock board name, BIOS vendor and exact version, requires an unoccupied write-back conventional range, and claims all 8,704 EFI pages before opening the kernel or initrd. It verifies both SHA-256 digests before staging, rechecks the claim before handoff, and retains the allocation on failure. A failed attempt stops for operator recovery. Power or reset control and installation of EFI boot entries are outside the kit.

The scope begins at the launcher's claim. Firmware, a preceding boot manager, and the loader of the launcher itself may already have allocated and freed memory. GRUB 2.12 also initialises its EFI heap in `grub_efi_mm_init()` before invoking the command. Stock 1.2.4 has no documented DSP hold or allocation exclusion covering this period. Keep stock production deployment on hold. The launcher is available for controlled qualification. The previous attended O6 1.2.4 boots qualify the private launcher with their exact payloads. This distributable launcher takes an explicit site command line and boots its sealed payload on entry. Stock O6 1.2.1–1.2.3, O6N 1.2.4 and alternate loaders still need their own early allocation and handoff qualification. Kexec, crash kernels and non-EFI recovery require independent ownership evidence.

On native AArch64 Linux build the private GRUB tools using the GNU GRUB 2.12 source archive, checked against its pinned SHA-256 by the builder. The build requires the normal GNU C toolchain, Python 3, Bison, Flex, GNU awk, Autoconf, Automake, AutoGen, gettext/autopoint and pkg-config. Both build and packaging run without root privileges.

```sh
sh build-grub.sh grub-2.12.tar.xz ./o6-grub
python3 prepare.py --grub-prefix ./o6-grub --release "$KERNEL_RELEASE" \
    --esp-uuid "$ESP_UUID" --root-partuuid "$ROOT_PARTUUID" \
    --image-sha256 "$IMAGE_SHA256" --initrd-sha256 "$INITRD_SHA256" \
    --kernel-arg=ro --kernel-arg=rootwait --kernel-arg=efi=debug \
    --kernel-arg=console=ttyAMA0,115200 ./o6-protected.efi
```

Supply the verified final uncompressed Image and external initrd digests, the actual ESP filesystem UUID, the root GPT PARTUUID and the site's normal boot arguments. Stage the two files under `/<release>/Image` and `/<release>/initrd.gz` on that ESP. Regenerate the launcher whenever their contents or the boot arguments change. Keep every prior known-good entry, Image and module tree separately. Secure Boot deployment requires a separately qualified signing and verification chain.

On stock firmware, stage the package contents privately for qualification. Standard Debian kernel installation hooks or a site kernel installer may register an ordinary, unsafe entry. Keep such entries out of automatic selection. Accepted evidence includes the exact launcher and payload identities, the pre-load claim on independent serial, confirmation immediately before EFI handoff, the corresponding EFI descriptor and the absence of overlapping Linux System RAM. Keep the existing recovery entry available after a stopped attempt.
