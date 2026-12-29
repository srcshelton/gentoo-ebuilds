# ACPI table upgrades for Radxa Orion O6 and O6N

ACPI table upgrades help Linux discover and use devices on the Radxa Orion O6
and O6N. Supplemental profiles supply missing board resources, thermal
management and power descriptions. Full profiles also correct PCIe, USB and
selected display and audio descriptions. Both modes improve the CPU cache
information available to Linux. These corrections
apply at boot and leave the installed firmware untouched. Use your usual
bootloader.

The full profiles keep the SPI1 controller available without assigning the
optional header pins. The stock tables refer to a pin group that the board
does not define. Using SPI1 on the header requires a matching pin configuration.

## Available profiles

| Profile | What changes | When to choose it |
| --- | --- | --- |
| Native | Linux uses the tables supplied by UEFI. | The firmware already includes the corrections, or you are diagnosing a problem. |
| Supplemental (`ssdt`) | Adds device resources, power controls, temperature sensors and cache descriptions. Keeps the firmware's DSDT and board SSDT. | You want to keep the firmware's hardware description or use a wider range of stock versions. |
| Full (`dsdt`) | Includes the supplemental changes and also replaces the DSDT and board SSDT. Corrects PCIe, USB, graphics and audio connections. | You use a matching stock configuration and want the most complete fixes. |

| Board and firmware | Pre-built profile | Full-profile reference |
| --- | --- | --- |
| O6, 1.2 | Full | Stock 1.2.4, checked on O6 hardware |
| O6, 1.3 | Full | Stock 1.3.1–1.3.3 |
| O6N, 1.2 | Full | Stock 1.2.4 |
| O6N, 1.3 | Supplemental | Stock 1.3.1–1.3.3, full available by explicit selection |

The supplemental checks recognise stock 1.2.1–1.2.4 and 1.3.0–1.3.3.
Firmware settings and the tables created during boot must also match.
The 1.3 and O6N references come from offline table comparisons. O6N
support is best-effort. Both page sizes use the same tables.

Both packaged profiles offer corrected CPU cache topology. Linux 7.4
also offers [MPAM cache allocation](#using-mpam). The kernel leaves the
original tables in place if the [compatibility checks](#automatic-compatibility-checks)
reject a profile. It does not silently change a full selection to supplemental.

## Using pre-built Debian or Ubuntu packages

Install the [image matching your board, firmware family and page size](README.md#installing-on-debian-or-ubuntu).
The image already contains its selected profile. The firmware 1.2 full
images include both optional IORT changes listed below. Keep a known-good
kernel available. To try native ACPI once, use
[`acpi_table_upgrade=off`](#boot-time-controls).

## Using the Gentoo package

The default USE flags supply these corrections for your build. Activate them
by configuring one ACPI profile and building the kernel.

| USE flag | Effect |
| --- | --- |
| `acpi-table-upgrade` | Compiles and installs supplemental profiles for board resources, thermal and power management. |
| `acpi-table-upgrade-dsdt` | Also supplies full profiles for supported boards and firmware, with corrected PCIe, USB, display and audio descriptions. Requires `acpi-table-upgrade`. |
| `acpi-table-upgrade-iort-httu` | Adds HTTU attributes to the optional PCIe SMMU IORT in firmware-1.2 full profiles. |
| `acpi-table-upgrade-iort-msi` | Adds or validates ITS mappings in the optional IORT in firmware-1.2 full profiles. |
| `radxa-menu` | Adds the Orion board and device selection menus. |

For supplemental packages, leave `acpi-table-upgrade` enabled and disable
`acpi-table-upgrade-dsdt`. The IORT flags affect only firmware-1.2 full
profiles. With a matching profile installed, use the helper in the selected
kernel tree. This command previews the changes to an existing O6N
firmware 1.3 configuration.

```sh
python3 /usr/src/linux/kconfig_update.py \
  --mode update --kernel-tree /usr/src/linux \
  --board-profile o6n-acpi --firmware 1.3 \
  --acpi-table-upgrade ssdt /usr/src/linux/.config
```

Add `--apply` to write the change, then run `olddefconfig` for your build
before compiling. Use `dsdt` for an available full profile or `off` to
configure a native-table boot. If you select `--firmware auto`, run the
helper on the target board so it can identify the board and firmware from
local DMI. If detection fails or you build for another machine, set
`--firmware 1.2` or `--firmware 1.3` explicitly. For an out-of-tree build,
pass the path to your build directory's `.config`.

Choose graphics, audio, NPU and other drivers independently of the
ACPI profile. See [choosing the hardware you use](README.md#choose-the-hardware-you-use).
The O6 touchscreen connector shares I2C2 data and clock with header
pins 27/28. Leave these pins with I2C2 whenever it is active. Likewise,
use only documented, unclaimed header pins in the GPIO Aggregator.
The ACPI tables provide only pin groups with an established electrical and
consumer description.

## Automatic compatibility checks

The Orion patches add board-specific checks to the [Linux ACPI table
override mechanism](https://docs.kernel.org/admin-guide/acpi/initrd_table_override.html).
An unmodified mainline kernel does not provide these Orion checks. Avoid
combining the packaged tables with another set of fixes by hand.

1. A firmware configuration table with GUID
   `afd4f104-b31c-4204-9ab2-64d099ec7928` always tells the Orion kernel
   to skip the automatic built-in profile. Its presence is sufficient,
   even if its contents are unreadable or unfamiliar. Corrected firmware
   can therefore supply its own descriptions.
2. Without the GUID, Linux checks the native DSDT, board SSDT and CPU
   SSDT for the selected board and firmware family. Duplicate, additional
   or unknown executable tables can define conflicting objects even when
   devices are disabled. Linux skips an incompatible profile. Compatible
   custom firmware with fixes disabled can use the same path as stock.
3. Full profiles also require the expected native IORT and PPTT, the
   enabled CPU identifiers and affinities in MADT, no existing MPAM table
   and the [firmware settings and EFI memory](#firmware-settings-and-full-replacements)
   described below. Both known 1.3 IORT variants are supported.
4. For supplemental profiles a cache or MADT mismatch, or an existing
   MPAM table, prevents the cache replacement while leaving compatible
   device corrections available. The CPU SSDT must still match because
   the supplemental tables reference those CPU objects.

Linux only replaces an existing PPTT. It never appends a second one.
The kernel adds MPAM only after ACPICA has installed that replacement.
The xHCI stream-context change similarly requires the matching replacement
DSDT to be active. Different boards can use the same firmware table names.
The kernel therefore checks the DSDT and xHCI overlay against the pair
compiled for the selected profile. It checks PPTT and MPAM independently
of the device tables. These checks use your compiler's output. They do
not require byte-for-byte agreement with an older compiler.

For example, the O6 1.3.3 custom firmware examined with fixes disabled
already defines `\_SB.DSUP`. The fixes-enabled build also defines
`\_SB.CI70` and `\_SB.MMHB`. The supplemental tables supply those names.
Both combinations therefore skip automatic supplemental changes even if
the firmware did not publish the GUID.

## Firmware settings and full replacements

Radxa changes AML during ReadyToBoot. The supplemental profiles leave these
firmware-selected values in place. The full profiles expect the values below.

| Object | Firmware meaning | Full-profile value |
| --- | --- | --- |
| `\_SB.SCMS` | The **Enable ACPI SCMI** setting controls the DVFS and clock child devices. The transport has its own status. | 1 in each replacement DSDT |
| `\_SB.ECFM` | O6 EC fan mode used by the ACPI fan power-on method. | 0 (automatic) in each replacement O6 board SSDT |
| `\_SB.GNVA`, `\_SB.GNVL` | Firmware-allocated ACPI NVS address and length. AML reads this block for device availability, USB roles, PCIe and CPU idle settings. | Address `0xfffe0000`, length `0x4d` in each replacement DSDT |

Firmware allocates this NVS block below 4 GiB, so the address can vary.
The kernel requires a single EFI ACPI NVS descriptor covering all 77 bytes.
On a mismatch the boot log includes `Table Upgrade: <profile> full skipped`
and the reason. Linux then uses native ACPI.

On a native DSDT, the kernel respects the DVFS and clock child statuses
when `SCMS` is present. Enable **ACPI SCMI** in UEFI if those protocols are
required when using the supplemental profile. The legacy kernel quirk still
handles zero-status children on firmware without that policy object.

## Boot-time controls

For a single boot with the original firmware tables, append the following
kernel parameter. It disables all initramfs ACPI table upgrades.

```text
acpi_table_upgrade=off
```

The kernel logs that table-upgrade processing was disabled.

With [GNU GRUB](https://www.gnu.org/software/grub/manual/grub/html_node/Menu-entry-editor.html),
highlight the CIX entry, press `e`, append the parameter to the line beginning
with `linux`, and press `Ctrl-x` or `F10`. This changes only that boot. Use the
equivalent temporary command-line edit in another bootloader, or select the
previously working kernel.

To skip selected tables, use the filename or its initramfs path, with or
without a leading slash. Separate multiple entries with commas. These
examples omit the extra O6 board sensors and, in the second case, the
O6 EC critical trip as well.

```text
acpi_table_upgrade.exclude=O6TZSNS.aml
acpi_table_upgrade.exclude=O6ECTZ.aml,O6TZSNS.aml
```

The kernel logs exclusions. Skipping `PPTT.aml` also skips `MPAM.aml`.
Skipping `MPAM.aml` still permits the cache correction. Skipping `DSDT.aml`
also skips `S1XHCSCT.aml`. To omit only the xHCI change, exclude
`S1XHCSCT.aml` directly. Exclusions do not bypass the firmware checks.

For an independent external ACPI archive, build with `CONFIG_ACPI_TABLE_UPGRADE=y`
and `CONFIG_ACPI_TABLE_OVERRIDE_VIA_BUILTIN_INITRD=n`. Use the normal
early initrd ACPI archive. The firmware GUID governs the automatic Orion
profile only. Kernel lockdown and ordinary Linux override restrictions
still apply. When using built-in ACPI corrections you can still supply
an external initrd for ordinary boot files.

## Validation after boot

The boot log shows which corrections Linux loaded.

```sh
sudo dmesg | grep -Ei \
  'Table Upgrade|ACPI:.*(upgrade|override)|O6(BPERF|DSUP|ECTZ|GCRT|RTS|RBRR|SCMI|TZSNS)|O6N(BPERF|DSUP|RBRR|SCMI)'
```

A full profile should also show table replacements.

```sh
sudo dmesg | grep -Ei \
  'Table Upgrade: override.*(DSDT|IORT|PPTT|ORIONO6)|ACPI:.*(DSDT|IORT|PPTT)'
```

If `dmesg` access is restricted, use `sudo journalctl -k -b`. The complete
boot log can show an earlier AML load or dependency failure that explains a
later missing device.

### Using MPAM

Linux 7.4 images include [arm64 MPAM](https://docs.kernel.org/arch/arm64/mpam.html)
and the [resctrl filesystem](https://docs.kernel.org/filesystems/resctrl.html).
The administrator decides whether to mount it and how to divide the shared
cache. Both packaged ACPI profiles include the DSU-120 controller description.
Linux 6.18 can use the corrected cache topology without MPAM.

For a custom kernel, use `--mpam on` or enable `CONFIG_ARM64_MPAM` and
`CONFIG_RESCTRL_FS`. Kconfig selects the driver, ACPI support and
`CONFIG_ARM64_MPAM_RESCTRL_FS` automatically.

Check for `resctrl` in `/proc/filesystems`. If it is missing, check the
running configuration and the boot log for the MPAM table and controller.
For cache allocation alone, use a normal mount.

```sh
sudo dmesg | grep -Ei 'ACPI:.*MPAM|mpam|resctrl'
mountpoint -q /sys/fs/resctrl ||
  sudo mount -t resctrl resctrl /sys/fs/resctrl
cat /sys/fs/resctrl/info/L3/cbm_mask
```

For proportional bandwidth control, choose `mbw_prop` when first mounting
the filesystem, before creating any resource groups.

```sh
sudo mount -t resctrl -o mbw_prop resctrl /sys/fs/resctrl
cat /sys/fs/resctrl/info/MB_PROP/{min_bandwidth,max_bandwidth,bandwidth_gran}
```

The DSU uses a six-bit stride field, from 0 to 63 in steps of one. A
value of zero with `mbw_prop` enabled selects stride one. Omitting the
mount option leaves bandwidth control disabled. Higher values request
a lower relative share under contention. Check the effect on your
workload before relying on it. The kernel warns on the first non-zero
setting.

On the reference O6 the cache mask was `3f`, representing six available
portions. Check the mask, cache level, CPU affinity and controller count
before partitioning. To undo an experiment, return its tasks to the root
group, remove its temporary groups and confirm the root mask. The DSU profile
provides cache allocation and optional proportional bandwidth. It has no
occupancy or bandwidth counters and leaves CI-700 and device DMA unmanaged.

## Orion HiFi5 memory ownership

Linux continues to boot if firmware does not hand over a usable HiFi5 memory
region. In that case the kernel leaves the affected remoteproc, SOF and DSP DMA
heap disabled. This applies independently of the selected ACPI profile and
leaves ordinary HDA and display audio on their own driver paths.

The kernel EFI stub checks the firmware memory map
and preserves a recognised reservation. For an eligible Orion legacy boot
it can claim the 34 MiB aperture at `0xcde00000–0xcfffffff` before kernel
relocation. The firmware 1.3 layout has a 50 MiB aperture at
`0xcde00000–0xd0ffffff`. On identified firmware 1.3, an all-conventional map
leaves HiFi5 disabled even with the stock DT reservations. Linux also checks
existing kernel, initrd and foreign allocations. The legacy claim establishes
ownership from the successful claim onward. Stock O6 1.2.4 early firmware
releases the HiFi5 interconnect reset. The kernel check cannot establish
pre-claim transaction history.

The maintained Debian kernels include XAF as a remoteproc module. It
registers a DSP that XAF userspace starts explicitly. To boot without the DSP,
leave `cix_dsp_rproc` unloaded or blacklist it using ordinary module controls.
Stop the DSP and release its consumers before unloading it. Gentoo builders can
choose `--enable-hifi5-dsp off` at configuration time. Selecting XAF or SOF
sets the DSP owner in the kernel configuration. SOF starts firmware on bind
and requires compatible firmware, the codec-free topology on O6, and
`txdb`/`rxdb` resources. The maintained full DSDTs or an equivalent native or
user-supplied table can provide those resources. Ordinary EFI kernel boot
uses the kernel's own checks.

## Compatibility and limitations

- Stock 1.2.4 and 1.3.2 already supply the corrected CPPC reference-performance
  values. The old `O6CPPC.aml` and `O6NCPPC.aml` fixups are no longer installed.
  The firmware-1.2 full DSDTs retain the corrected PRC1 bus range.
- Both O6N full profiles omit the absent eDP panel and backlight. O6 keeps
  eDP and its Type-C partners. Full profiles distinguish USB controller
  children and the debug device by unique IDs. Supplemental profiles keep
  their firmware IDs. The reboot-reason device has its own ID in both modes.
- Stock firmware 1.3.2 does not describe the PCIe SMMU in IORT. The 1.3
  profiles leave IORT unchanged and do not restore PCIe DMA isolation.
- The full 1.2 DSDTs retain the vendor's five 16 GiB PCIe MMIO windows. The
  alternative 32 GiB apertures are not included.
- On O6 with 1.2 firmware, the full profile restores the first 2 MiB of
  each low PCIe memory window on the five generic roots. It advertises
  no port I/O windows there. The alternative PCIe controller descriptions
  and the high memory windows are unchanged. This changes the resources
  Linux can allocate without reprogramming the host address translations.
- On O6 the supplied EC thermal zone includes a valid critical trip.
- The replacement PPTT models the A520 private L1 caches, A720 private L1/L2
  caches, and a single shared 12 MiB cache with ID 1. Instruction-cache
  entries leave write-policy validity clear. The CPU identifiers stay fixed.
- All four replacements set GPU `_CCA` to zero. Patch `90210` treats the ACPI
  `CIXH5000` GPU as DMA non-coherent before platform-device creation when
  MCFG identifies `CIXTEK` / `SKY1EDK2`. This applies with native and
  replacement ACPI tables. Panthor retains ACE-Lite bus signalling where
  supported independently of the DMA coherency setting.
- The full O6 profiles describe SUB2.CUB2 (Type-C Host1, 0x090f0000)
  as a fixed USB host. PD11 still handles attachment and power negotiation.
  Its UCP2 orientation and DisplayPort mux connections remain required.
  C0 retains its dual-role controller. Supplemental tables leave the native
  controller description in place.
- Stock O6 firmware 1.2.4, 1.3.0 and 1.3.1 mark both RTS5453H port
  interrupts `Exclusive`. `O6RTS.aml` makes them `Shared` on GPI4 pin 8.
  Stock 1.3.2 and the corrected O6 1.3 replacement already provide the
  same effective resources. The supplemental table can be excluded with
  `acpi_table_upgrade.exclude=O6RTS.aml` when one of those tables supplies
  both descriptors. Keep it when using the older stock board SSDTs or
  the O6 1.2 full profile. O6N has only one port function on this pin.
- Older O6 board tables combine each USB over-current input and VBUS-drive
  pad in one `pinctrl_usb*` group while the regulator references a missing
  `usb_drive_vbus*` group. The full O6 profiles and stock 1.3.2
  separate those groups. The full profiles use GPIO ownership for the
  regulator outputs and omit their duplicate pin-group consumers.
- I2S5–I2S9 are the internal DisplayPort codec interfaces. Their `_dbg`
  pin groups are optional external routes. Internal DisplayPort audio
  uses the codec interfaces directly. The O6 firmware-1.3 full profile therefore omits the
  external I2S5–I2S8 consumer resources. I2S9 already had none. Native
  stock firmware may still log missing `_dbg` groups.
- Linux uses the standard ACPI `_PSV` trip. Treating the firmware's
  private `SWIT` value as another passive trip caused premature
  throttling with the `step_wise` governor.
- The supported PCIe path expects generic `PNP0A08` roots. Systems
  exposing only `CIXH2020` lack this description. Leave PCIe translation
  and ATS at their kernel defaults. The older
  `arm-smmu-v3.cix_sky1_pcie_quirks` and
  `arm-smmu-v3.cix_sky1_pcie_ats_override` options have no effect.
- No profile changes MADT or firmware-generated CPU `_CPC` objects.

## Exact profile contents

Every current profile offers `S1DMACLK.aml`, `S1AUD.aml`, `S1DMAR.aml`,
`S1TZSNS.aml` and `PPTT.aml`. Linux 7.4 adds `MPAM.aml`. Both page
sizes use the same tables. The following board-specific files are included
in both modes.

| Board | Additional supplemental files | Prebuilt default |
| --- | --- | --- |
| O6 | `O6BPERF.aml`, `O6DSUP.aml`, `O6ECTZ.aml`, `O6RTS.aml`, `O6RBRR.aml`, `O6SCMI.aml`, `O6TZSNS.aml`, plus `O6GCRT.aml` on 1.2 | Full |
| O6N | `O6NBPERF.aml`, `O6NDSUP.aml`, `O6NRBRR.aml`, `O6NSCMI.aml` | Full on 1.2, supplemental on 1.3 |

Full adds `DSDT.aml`, `S1XHCSCT.aml` and the matching `ORIONO6.aml` or
`ORIONO6N.aml`. Only full 1.2 offers optional `IORT.aml`. Both native 1.3
IORT selections remain unchanged.

### Changes supplied by the tables

Repository source paths below are relative to
`sys-kernel/cix-sources/files/acpi-table-upgrade/`. Installed source copies are
beneath `cix-acpi-table-upgrade/source/`. Both boards use the same three
prebuilt IORT variants for firmware 1.2. The two USE flags select one
variant. With both flags off, Linux keeps the firmware IORT.

| Installed AML | Source input | Applies to | Subsystem and practical benefit |
| --- | --- | --- | --- |
| `S1XHCSCT.aml` | `shared/shared/ssdt-full/sky1-xhci-stream-context.asl` | Every full profile | Opts the identified Cadence xHCI controllers into the maintained stream-context handling. |
| `S1DMACLK.aml` | `shared/shared/ssdt/sky1-audio-dma-clock-name.asl` | Every profile | Names the AUDSS-local DMA1 AXI clock `axiclk`, allowing the DMA350 driver to request the clock by the name it expects. |
| `S1AUD.aml` | `shared/shared/ssdt/sky1-audio-dma-api.asl` | Every profile | Gives HDA its standard DMA translation on O6 and O6N and neutralises the native DMA1/HDA fixed-pool tuples, which neither reserve memory nor have a retained ACPI consumer. DMA1 and HDA use normal DMA-API allocation instead. |
| `S1DMAR.aml` | `shared/shared/ssdt/sky1-audss-dma-range.asl` | Every profile | Describes DMA1's standard 32-bit DMA address translation window. The matching kernel refuses to start DMA1 when neither this table nor the native-firmware compatibility property supplies that essential mapping. |
| `O6DSUP.aml` | `o6/shared/ssdt/orion-o6-dsu-pmu.asl` | Every O6 profile | Exposes the DSU PMU for shared-cache and CPU-cluster performance monitoring. |
| `O6NDSUP.aml` | `o6n/shared/ssdt/orion-o6n-dsu-pmu.asl` | Every O6N profile | Exposes the equivalent DSU PMU device on O6N. |
| `O6BPERF.aml` | `o6/shared/ssdt/orion-o6-busperf.asl` | Every O6 profile | Exposes the firmware CI-700 and multimedia-fabric SCMI performance domains to the CIX bus-performance driver. The driver validates every advertised OPP and provides standard devfreq controls while preserving firmware policy until an administrator selects a frequency or fixed governor. |
| `O6NBPERF.aml` | `o6n/shared/ssdt/orion-o6n-busperf.asl` | Every O6N profile | Exposes the same Sky1 interconnect performance domains on O6N with identical validation and devfreq policy controls. |
| `O6RTS.aml` | `o6/shared/ssdt/orion-o6-rts5453-shared-irq.asl` | Every O6 profile | Corrects the two O6 Type-C port functions of one RTS5453H from `Exclusive` to `Shared`. Both use the same level-low GPI4 pin 8 interrupt. Their I2C addresses and exclusive I2C-bus resources are unchanged. The Linux drivers request shared handlers. O6N exposes only one port function on this pin and does not use the table. |
| `O6SCMI.aml` | `o6/shared/ssdt/orion-o6-scmi-mailbox-window.asl` | Every O6 profile | Removes mailbox/shared-memory resource overlap and supplies the validated CPU-to-SCMI-domain and power-unit contract used by safe thermal power allocation. The heterogeneous CPU layout maps UIDs 0-1 to SCMI performance domain 4, 2-5 to domain 2, 6-7 to domain 5, 8-9 to domain 6, and 10-11 to domain 3. Invalid metadata causes a safe fallback. |
| `O6NSCMI.aml` | `o6n/shared/ssdt/orion-o6n-scmi-mailbox-window.asl` | Every O6N profile | Applies the same CPU-to-SCMI-domain and thermal contract to O6N, using the identical SoC CPU layout and safe invalid-metadata fallback. |
| `O6RBRR.aml` | `o6/1.2/ssdt/orion-o6-reboot-reason.asl` or `o6/1.3/ssdt/orion-o6-reboot-reason.asl` | Every O6 profile | Exposes the software reboot reason and hardware reset source through the CIX reboot-reason driver. Each firmware profile identifies its value layout, including the firmware-1.3 fastboot reason and shifted exception/watchdog values. |
| `O6NRBRR.aml` | `o6n/1.2/ssdt/orion-o6n-reboot-reason.asl` or `o6n/1.3/ssdt/orion-o6n-reboot-reason.asl` | Every O6N profile | Exposes the equivalent firmware-family-specific reboot-reason device on O6N. |
| `O6ECTZ.aml` | `o6/shared/ssdt/orion-o6-ectz-critical-trip.asl` | Every O6 profile | Adds an approximately 98 °C critical trip to the stock EC thermal zone. It is separate so it can be excluded independently. |
| `O6GCRT.aml` | `o6/1.2/ssdt/orion-o6-gpu-average-critical-trip.asl` | O6 1.2 | Adds the approximately 98 °C critical trip which firmware 1.3 supplies natively to the existing GPU-average thermal zone. |
| `S1TZSNS.aml` | `shared/shared/ssdt/sky1-thermal-sensors.asl` | Both boards, both firmware families | Adds nine SoC temperature zones with critical trips. A failed sensor read skips trip evaluation until a fresh sample arrives. O6N coverage is best-effort. |
| `O6TZSNS.aml` | `o6/shared/ssdt/orion-o6-thermal-sensors.asl` | O6 only | Adds board channels TZN0 and TZN1. On an O6 running BIOS 1.2.4 these reported 38 °C and 37 °C. Their physical locations and correspondence to EC thermistors remain unverified. |
| `DSDT.aml` | `o6/1.2/dsdt/DSDT.asl` | O6 1.2 full | Corrects PCIe resources and bus ranges, USB, Type-C, pin control, eDP, audio, graphics and ramoops. Preserves the five PCI ECAM reservations. |
| `DSDT.aml` | `o6n/1.2/dsdt/DSDT.asl` | O6N 1.2 full | Corrects the PCIe and USB model, PRC1 bus range, audio, graphics, pin control and ramoops. Keeps DP02 without an internal panel and retains the combined ECAM reservation. |
| `DSDT.aml` | `o6/1.3/dsdt/DSDT.asl` | O6 1.3 full | Supplies separate PCI ECAM windows, removes duplicate PCIe devices and corrects pin control, eDP backlight, ramoops and active graph links. Preserves the I2S2 pin group. |
| `DSDT.aml` | `o6n/1.3/dsdt/DSDT.asl` | O6N 1.3 full | Keeps DP02, the dedicated DP PHY in DP mode and the DPU2 route without an internal panel. Corrects GPU, audio, DMA, pin control and active graph links. |
| `ORIONO6.aml` | `o6/1.2/ssdt-replacement/ORIONO6.asl` and `o6/1.3/ssdt-replacement/ORIONO6.asl` | O6 full | Separates USB overcurrent inputs and VBUS GPIOs, fixes camera and eDP pin ownership and connects Type-C graph endpoints. Preserves EC PWM fan control. |
| `ORIONO6N.aml` | `o6n/1.2/ssdt-replacement/ORIONO6N.asl` and `o6n/1.3/ssdt-replacement/ORIONO6N.asl` | O6N full | Removes duplicate pin claims on GPIO outputs including VBUS, keeps overcurrent detection and corrects Type-C graph references. |
| `PPTT.aml` | `shared/shared/pptt/PPTT.asl` | Every profile | Describes the private CPU caches and shared 12 MiB system cache, including an ID that lets Linux report cache sharing consistently. It does not invent an additional 2 MiB A520 L2. |
| `MPAM.aml` | `shared/shared/mpam/MPAM.asl` | Linux 7.4 | Describes the DSU-120 controller at `0x0f010000` and links it to PPTT Cache ID 1. Omits the optional error interrupt. |
| `IORT.aml` | `shared/1.2/iort/{httu,msi,httu-msi}.aml` | O6 and O6N 1.2 full, optional | HTTU marks coherent SMMUv3 access and enables hardware access and dirty-table updates. MSI supplies ITS mappings for the Sky1 PCIe and platform SMMUs. |

Both O6 full replacements validate EC reply lengths, status, version and
checksum. GPIO reads discard the first valid sample before reading again.
Only an explicit BUSY response triggers a bounded retry. A failed transfer
or bus release cannot supply a valid pin value. The EC thermal zone (ECTZ)
reports malformed or unavailable samples as zero for the kernel filter
(30145). A valid reply may still contain a cached temperature. These host
checks require no EC firmware update. Supplemental profiles and systems
where native firmware vetoes replacement use the installed EC methods.

The full DSDTs assign separate mailbox resources to the HiFi5 XAF FIFO
(channel 9) and SOF doorbell (channel 8). They leave the firmware 1.3
50 MiB reservation intact. DMA0 uses SCMI clock 239 and DMA1 uses local
AUDSS clock 9. DMA1 and HDA allocate buffers through the Linux DMA API.
The P1 TRM Part 2 §14.1.4.1 names both DMAC and HDA as internal
masters. S1DMAR and S1AUD describe only DDR, bus 0x30000000–0x6fffffff
to CPU 0xc0000000–0xffffffff. The offset alone does not establish an
aperture. The driver bounds older producers and legacy base pairs to
that window. A narrower firmware range still limits allocation. The
[November DMA1 DT proposal](https://lore.kernel.org/lkml/20261106013520.1134450-6-Jelly.Jia@cixtech.com/)
describes the first 512 MiB and a separate 1 MiB peripheral window.
O6 playback has used command links at 0x66000000. This supports keeping
the documented upper half available without implying every address
has been exercised. HDA uses DMA API addresses directly, including
for DT pools. Allocation can fail when no reachable pages are available.
The DDR translation does not grant ownership of reserved DSP memory.


The O6 and O6N firmware-1.2 full DSDTs describe one Linlon display cluster
(`LNCL`, ACPI ID `CIXH50C0`). It is present when firmware enables any of
DPU0–DPU4. The cluster owns KMS registration on kernels with the CIX Linlon
cluster driver and 64-plane DRM support. The Panthor GPU can register
independently. The Linlon driver waits for every present, enabled DPU and
the required display-graph components before registering the card. A DPU
that fails initialization prevents KMS registration for the cluster. The
individual DPU probe reports the failure.

The same full DSDTs name the two existing I²S2 DMA descriptors `tx`, then
`rx`, in descriptor order. I²S2 retains its firmware-1.2 disabled status.
The O6N full DSDT also supplies the approximately 98 °C GPU-average
critical trip from native O6N firmware 1.3.2, using the existing
`\_SB.TZGT` sensor. O6 receives the same trip through `O6GCRT.aml`.

## RTC arbitration

EFI owns the HYM8563. On O6 and O6N, Linux 6.18 and 7.4 use the
loaded ACPI namespace to decide whether EFI time calls can share
`ERTC.RTMX` with the GPIO alarm method. The boot message
`sharing ERTC.RTMX with AML (RVER 1)` confirms the pairing. The
worker waits up to 50 ms for the mutex before entering firmware.
This bounds contention only. A timed-out caller cannot release a
worker's lock. An incompatible version or incomplete contract
blocks EFI time services.

The four full profiles compile the complete versioned ERTC device
from Orion Unofficial `57a1efaa9b83`. Keep each board SSDT with its
matching kernel and profile. An altered or duplicate packaged board
SSDT causes Linux to skip the profile. The existing firmware veto,
native table checks and explicit exclusions still apply. Supplemental
profiles leave ERTC to the installed firmware. The retained 7.3
fallback uses the original tables and has no worker guard.

An unversioned namespace retains legacy EFI access. Even if a mutex
named `RTMX` exists, AML can still race alarm changes there.
The new contract covers arbitration only. It cannot add firmware wake
services, repair a legacy EFI implementation or establish wake from
suspend or shutdown. A missed or inconsistent queued wake alarm
blocks suspend on a paired clock. The deadline must be a future
minute in the current month and year. HYM8563 has no month or year
comparator. EFI does not expose the weekday mask, so locking alone
cannot qualify a legacy alarm driver for wake. Check the deadline and explicitly
disarm expired alarms before another attempt.

## Kernel configuration reference

The helper chooses the list for the selected profile and enables
`CONFIG_ACPI_CIX_ORION_PACKAGED_UPGRADE` and the corresponding board,
family and profile checks. Use the helper when changing profiles. A list
path alone does not configure all the compatibility checks.

```text
CONFIG_BLK_DEV_INITRD=y
CONFIG_ACPI_TABLE_UPGRADE=y
CONFIG_ACPI_TABLE_OVERRIDE_VIA_BUILTIN_INITRD=y
CONFIG_INITRAMFS_COMPRESSION_NONE=y
CONFIG_INITRAMFS_SOURCE="/usr/src/linux/cix-acpi-table-upgrade/<board>/<firmware>/<profile>.list"
```

The following paths are relative to `cix-acpi-table-upgrade/` in the
selected source tree.

| Board/firmware | Supplemental list | Full-profile list |
| --- | --- | --- |
| O6 1.2 | `o6/1.2/initramfs.list` | `o6/1.2/initramfs-dsdt.list` |
| O6 1.3 | `o6/1.3/initramfs.list` | `o6/1.3/initramfs-dsdt.list` |
| O6N 1.2 | `o6n/1.2/initramfs.list` | `o6n/1.2/initramfs-dsdt.list` |
| O6N 1.3 | `o6n/1.3/initramfs.list` | `o6n/1.3/initramfs-dsdt.list` |

Unversioned board paths remain aliases for firmware 1.2. Top-level lists select
O6 firmware 1.2. Use an explicit board/firmware path in new configurations and
keep `/usr/src/linux` pointing to the chosen source tree. With an out-of-tree
build, the list stays in the source tree and `.config` stays in the build tree.

## Public references and development information

The archive check compares the compiled O6 and O6N CPU tables in both modes
and verifies the structures previously compared with the firmware. After a
table change, rerun the pinned firmware test from the overlay root. Set
`SOURCE` to the prepared kernel tree and `FIRMWARE` to a local Git repository
containing the firmware build and the source objects it references.

```sh
python3 .github/scripts/cix-sources/check-orion-xhci-archive.py \
  "$SOURCE/drivers/acpi/tables.c" "$SOURCE/cix-acpi-table-upgrade" \
  --all-profiles --firmware-repo "$FIRMWARE" --mpam
```

Omit `--mpam` for 6.18. The test reads immutable objects using the firmware
build pinned in the script. It checks the per-CPU cache paths and shared cache
identity, plus the controller and cache reference when MPAM is supplied.
For the firmware project's full profile comparator, add
`--compare-revision <reviewed-40-character-commit>` with the comparator
and its source objects available in the same repository. This runs the
firmware-owned check separately from the kernel's build-specific table checks.

The profile comparisons include the public Radxa package releases
[`1.2.1` (`dadc5b14`)](https://github.com/radxa-pkg/edk2-cix/commit/dadc5b14b141b9132017cda23abfe6ea82ebaeaa),
[`1.2.2` (`2e70744d`)](https://github.com/radxa-pkg/edk2-cix/commit/2e70744d095f7146602f0a8c112e8758f78fe675),
[`1.2.3` (`3b60488d`)](https://github.com/radxa-pkg/edk2-cix/commit/3b60488dc1bb1b3f83c47ec0462f90d3f0e35ad2),
[`1.2.4` (`e4e8f1cb`)](https://github.com/radxa-pkg/edk2-cix/commit/e4e8f1cbe08f708ba6babed1de02ca553473c981),
[`1.3.0` (`39bc6f94`)](https://github.com/radxa-pkg/edk2-cix/commit/39bc6f94a9f503a0b8a92426a5b0f756fadb9917),
[`1.3.1` (`d70d68cc`)](https://github.com/radxa-pkg/edk2-cix/commit/d70d68cce58b53907ce6d43c1ff3fb77a5986a6c),
and [`1.3.2` (`37113548`)](https://github.com/radxa-pkg/edk2-cix/commit/37113548ff022b1ee4be7fdb054a59caef2fdcf8).
Additional comparison points include the public
[Radxa platform source at `f8409b5e`](https://github.com/radxa/edk2-platforms/commit/f8409b5e6c665f9a8ec1207953f0f511cc8e6732),
[CIX platform source at `1a48c652`](https://github.com/cixtech/edk2-platforms/commit/1a48c6523a3225f3ef01b1c91eb3e3dc0dd1857f), and
[Neol00 alternative firmware at `97b7374f`](https://github.com/Neol00/edk2-cix-unlocked/commit/97b7374f9eb24a80c9dbd41673b0cc9c909c5026).

Additional details are available in these Radxa discussions.

- [issue 27](https://github.com/radxa/edk2-platforms/issues/27) and
  [commit `cdf9d2a5`](https://github.com/radxa/edk2-platforms/commit/cdf9d2a5fa88788c50f2e0997a177895418a4e0c),
  which split the USB over-current and VBUS-drive pin groups.
- [issue 28 and its maintainer response](https://github.com/radxa/edk2-platforms/issues/28#issuecomment-4998385505),
  which identify I2S5--I2S9 as internal DisplayPort codecs and the `_dbg`
  groups as optional external routes.
- [issue 29](https://github.com/radxa/edk2-platforms/issues/29) and
  [commit `267cde60`](https://github.com/radxa/edk2-platforms/commit/267cde60bbaf94840f709b63e7f118aa7bb40dfb),
  which confirm the shared RTS5453H interrupt model.
