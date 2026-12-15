# ACPI table upgrades for Radxa Orion O6 and O6N

ACPI table upgrades help Linux discover and use devices on the Radxa Orion O6
and O6N. Supplemental profiles supply missing board resources, thermal
management and power descriptions. Full profiles also correct PCIe, USB and
selected display and audio descriptions. Linux loads the tables at boot
using its initramfs. Your regular bootloader and installed firmware are all
that is required. [Linux ACPI table override documentation](https://docs.kernel.org/admin-guide/acpi/initrd_table_override.html).

1. Identify the board and installed firmware. Match `o6` or `o6n` and
   `1.2` or `1.3`. O6N firmware 1.3 defaults to supplemental.
2. On [Debian or Ubuntu](#using-pre-built-debian-or-ubuntu-packages), install
   the corresponding image with the profile already embedded. On
   [Gentoo](#using-the-gentoo-package), use the configuration helper to select
   an installed profile before building your kernel. The USE flags make the
   profiles available. They do not enable them in an existing configuration.
3. Keep a working kernel in the boot menu. You can start the new kernel with
   native ACPI for one boot using [`acpi_table_upgrade=off`](#boot-time-controls).
   Check the boot log to see which tables Linux accepted.

Use the stock 1.2.4 or matching 1.3 profiles for full replacement. The O6N
1.3 full profile uses projected stock 1.3.3 tables, also matching 1.3.1 and
1.3.2 after the checked runtime fixups. It is available for explicit local
selection and remains untested on O6N hardware. O6 uses its own DSDT and
the board SSDT with shared RTS5453 interrupts. Stock 1.3.0 has different
tables. The supplemental profile recognises more stock revisions.

If custom firmware already provides board fixes or changes CPU numbering,
start with native ACPI. The automatic checks below explain when a packaged
profile can coexist with the active firmware. Stock-order CPU/PPTT and SCMI
replacement tables require stock CPU numbering.

## Available profiles

On Linux 6.18.68 and 7.3.9, supplemental (`ssdt`) keeps the original DSDT
and board SSDT. Full (`dsdt`) replaces both, corrects USB and display
connections, and adds the xHCI stream-context correction. Neither changes
the installed firmware. Both offer the same independently checked CPU cache
topology. The retained 6.18.67, 7.2.15 and 7.3.8 packages keep their earlier
tables, with PPTT only for full 1.2 and supplemental only on O6N 1.3.

Linux 7.3.9 also includes one
`MPAM.aml` table describing the DSU-120 cache-allocation controller. Linux's
[arm64 MPAM documentation](https://docs.kernel.org/arch/arm64/mpam.html)
describes the architecture support and its use of the
[resctrl interface](https://docs.kernel.org/filesystems/resctrl.html).
The table is inert without the MPAM driver. Use `--mpam on` to request
the driver and filesystem, then follow the [MPAM
checks](#using-mpam).

### Exact profile contents

Every current profile offers `S1DMACLK.aml`, `S1AUD.aml`, `S1DMAR.aml`,
`S1TZSNS.aml` and `PPTT.aml`. Linux 7.3.9 adds `MPAM.aml`. Both page
sizes use the same tables. The following board-specific files are included
in both modes.

| Board | Additional supplemental files | Prebuilt default |
| --- | --- | --- |
| O6 | `O6BPERF.aml`, `O6DSUP.aml`, `O6ECTZ.aml`, `O6RTS.aml`, `O6RBRR.aml`, `O6SCMI.aml`, `O6TZSNS.aml`, plus `O6GCRT.aml` on 1.2 | Full |
| O6N | `O6NBPERF.aml`, `O6NDSUP.aml`, `O6NRBRR.aml`, `O6NSCMI.aml` | Full on 1.2, supplemental on 1.3 |

Full adds `DSDT.aml`, `S1XHCSCT.aml` and the matching `ORIONO6.aml` or
`ORIONO6N.aml`. Only full 1.2 offers optional `IORT.aml`. Both native 1.3
IORT selections remain unchanged.

## Changes supplied by the tables

Repository source paths below are relative to
`sys-kernel/cix-sources/files/acpi-table-upgrade/`. Installed source copies are
beneath `cix-acpi-table-upgrade/source/`. The table accounts for every retained
ASL source, both binary IORT inputs, and both IORT generator copies. The Python
generators are build tools and are not embedded in the kernel image.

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
| `O6RTS.aml` | `o6/shared/ssdt/orion-o6-rts5453-shared-irq.asl` | Every O6 profile | Corrects the two O6 Type-C port functions of one RTS5453H from `Exclusive` to `Shared`: both use the same level-low GPI4 pin 8 interrupt. Their I2C addresses and exclusive I2C-bus resources are unchanged. Linux on the maintained lines already requests two shared handlers independently, so this repairs the firmware contract rather than changing that Linux admission path. O6N exposes only one port function on this pin and does not use the table. |
| `O6SCMI.aml` | `o6/shared/ssdt/orion-o6-scmi-mailbox-window.asl` | Every O6 profile | Removes mailbox/shared-memory resource overlap and supplies the validated CPU-to-SCMI-domain and power-unit contract used by safe thermal power allocation. The heterogeneous CPU layout maps UIDs 0-1 to SCMI performance domain 4, 2-5 to domain 2, 6-7 to domain 5, 8-9 to domain 6, and 10-11 to domain 3. Invalid metadata causes a safe fallback. |
| `O6NSCMI.aml` | `o6n/shared/ssdt/orion-o6n-scmi-mailbox-window.asl` | Every O6N profile | Applies the same CPU-to-SCMI-domain and thermal contract to O6N, using the identical SoC CPU layout and safe invalid-metadata fallback. |
| `O6RBRR.aml` | `o6/1.2/ssdt/orion-o6-reboot-reason.asl` or `o6/1.3/ssdt/orion-o6-reboot-reason.asl` | Every O6 profile | Exposes the software reboot reason and hardware reset source through the CIX reboot-reason driver. Each firmware profile identifies its value layout, including the firmware-1.3 fastboot reason and shifted exception/watchdog values. |
| `O6NRBRR.aml` | `o6n/1.2/ssdt/orion-o6n-reboot-reason.asl` or `o6n/1.3/ssdt/orion-o6n-reboot-reason.asl` | Every O6N profile | Exposes the equivalent firmware-family-specific reboot-reason device on O6N. |
| `O6ECTZ.aml` | `o6/shared/ssdt/orion-o6-ectz-critical-trip.asl` | Every O6 profile | Adds an approximately 98 °C critical trip to the stock EC thermal zone. It is separate so it can be excluded independently. |
| `O6GCRT.aml` | `o6/1.2/ssdt/orion-o6-gpu-average-critical-trip.asl` | O6 1.2 | Adds the approximately 98 °C critical trip which firmware 1.3 supplies natively to the existing GPU-average thermal zone. |
| `S1TZSNS.aml` | `shared/shared/ssdt/sky1-thermal-sensors.asl` | Both boards, both firmware families | Adds nine SoC temperature zones with critical trips. A failed sensor read skips trip evaluation until a fresh sample arrives. O6N coverage is best-effort. |
| `O6TZSNS.aml` | `o6/shared/ssdt/orion-o6-thermal-sensors.asl` | O6 only | Adds board channels TZN0 and TZN1. On an O6 running BIOS 1.2.4 these reported 38 °C and 37 °C. Their physical locations and correspondence to EC thermistors remain unverified. |
| `DSDT.aml` | `o6/1.2/dsdt/DSDT.asl` | O6 1.2 full | Provides the generic Linux PCIe/USB device model, corrected resources and bus range, ramoops, GPU supply metadata, and audio, pinctrl, display, and backlight fixes. It retains the five exact PNP0C02 PCI ECAM reservations so the windows remain represented in the ACPI namespace; kernel patch `40046` recognises only the corresponding already-owned duplicate. Active display and Type-C graph links use standard endpoint path strings; graph properties are removed from disabled virtual-display nodes. DMA dimensions remain discoverable from build registers, the unused clock-policy hint and fixed DMA1/HDA pool tuples are omitted, and DMA1 uses `S1DMAR.aml`. The HiFi5 node publishes XAF FIFO mailbox channel 9 and SOF doorbell channel 8 as separate resources, allowing either compile-time owner without sharing a live DSP. |
| `DSDT.aml` | `o6n/1.2/dsdt/DSDT.asl` | O6N 1.2 full | Provides the O6N-specific generic PCIe and USB device model, corrected PRC1 bus range, ramoops, GPU supply metadata, and audio, pinctrl, display, and backlight corrections without importing O6-only board overlays. It retains the combined PNP0C02 PCI ECAM reservation so the window remains represented in the ACPI namespace; kernel patch `40046` recognises only the corresponding already-owned duplicate. Active graph links use standard endpoint path strings and disabled virtual-display links are omitted. DMA dimensions remain discoverable from build registers, the unused clock-policy hint and fixed DMA1/HDA pool tuples are omitted, and DMA1 uses `S1DMAR.aml`. The HiFi5 node publishes XAF FIFO mailbox channel 9 and SOF doorbell channel 8 as separate resources, allowing either compile-time owner without sharing a live DSP. |
| `DSDT.aml` | `o6/1.3/dsdt/DSDT.asl` | O6 1.3 full | Derived from the stock 1.3.1 DSDT, which is byte-identical in 1.3.2. It retains the I2S2 pin-group resource. Suppresses duplicate vendor PCIe devices, describes the five PCI ECAM windows without reserving their intervening holes, and adds the pinctrl, ramoops, eDP-backlight, and canonical active graph corrections. Kernel patch `40046` recognises only the corresponding already-owned duplicate. It removes disabled virtual-display links and omits optional external-pad routes from the internal DisplayPort I2S5--I2S9 codecs. Its GPU coherency declaration is retained in AML. The kernel applies the CIXH5000 DMA correction described below. Unused DMA dimensions, the clock-policy hint, and fixed DMA1/HDA pool tuples are removed; DMA1 uses `S1DMAR.aml`, while the firmware-owned 50 MiB audio HOB is unaffected. The HiFi5 node publishes XAF FIFO mailbox channel 9 and SOF doorbell channel 8 as separate resources. |
| `ORIONO6.aml` | `o6/1.2/ssdt-replacement/ORIONO6.asl` | O6 1.2 full | Splits each USB over-current input from its VBUS-drive GPIO, publishes the dedicated `usb_drive_vbus0`, `usb_drive_vbus4`, and `usb_drive_vbus5` pin groups, with the regulators owning the output lines through their GPIO resources, and expresses the reciprocal Type-C graph links as standard endpoint paths. Camera reset, power-down, and eDP-enable lines remain GPIO-owned instead of also being claimed by overlapping pin groups; the required camera MCLK and eDP mux pads remain represented. Redundant pin-group consumers are removed from GPIO-only board controls. The firmware-exposed EC PWM fan-control interface is retained. |
| `ORIONO6.aml` | `o6/1.3/ssdt-replacement/ORIONO6.asl` | O6 1.3 full | Applies the same USB over-current/VBUS-drive group split, camera/eDP GPIO ownership corrections, GPIO-only board-control cleanup and canonical Type-C graph links as the 1.2 profile. Both RTS5453 interrupt resources are shared in the replacement itself. It retains the firmware-1.3-specific board description and EC PWM fan interface with the fan-mode limitation below. |
| `DSDT.aml` | `o6n/1.3/dsdt/DSDT.asl` | O6N 1.3 full | Keeps DP02, the dedicated DP PHY and DPU2 route without the absent internal panel and backlight. |
| `ORIONO6N.aml` | `o6n/1.2/ssdt-replacement/ORIONO6N.asl` and `o6n/1.3/ssdt-replacement/ORIONO6N.asl` | O6N full | Removes duplicate pin claims on GPIO outputs including VBUS, keeps overcurrent detection and corrects Type-C graph references. |
| `PPTT.aml` | `shared/shared/pptt/PPTT.asl` | Every profile | Describes the private CPU caches and shared 12 MiB system cache, including an ID that lets Linux report cache sharing consistently. It does not invent an additional 2 MiB A520 L2. |
| `MPAM.aml` | `shared/shared/mpam/MPAM.asl` | Every Linux 7.3.9 profile | Describes the DSU-120 MPAM controller at `0x0f010000` and links it to PPTT Cache ID 1. The Linux 7.2 resctrl checks cover six two-way cache-allocation portions of the shared 12 MiB cache and an optional six-bit proportional-bandwidth stride via `mbw_prop`. The table omits the optional error interrupt and describes only the DSU-local controller. |
| `IORT.aml` | `o6/1.2/iort/IORT.dat` and `o6/1.2/iort/build_iort_upgrade.py` | O6 1.2 full, optional | Generates an upgraded 1.2 IORT. HTTU mode marks SMMUv3 coherent access and advertises hardware access/dirty-table updates; MSI mode supplies valid ITS mappings for the Sky1 PCIe and platform SMMUs. |
| `IORT.aml` | `o6n/1.2/iort/IORT.dat` and `o6n/1.2/iort/build_iort_upgrade.py` | O6N 1.2 full, optional | Generates the equivalent O6N IORT upgrade. The retained O6 and O6N inputs currently produce the same transformations. |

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

## Firmware settings and full replacements

Radxa changes AML during ReadyToBoot. The SSDT-only profiles leave these
firmware-selected values in place. The full profiles contain fixed snapshots:

| Object | Firmware meaning | Full-profile value |
| --- | --- | --- |
| `\_SB.SCMS` | Enable ACPI SCMI controls the DVFS and clock child devices. The transport has its own status. | 1 in each replacement DSDT |
| `\_SB.ECFM` | O6 EC fan mode used by the ACPI fan power-on method. | 0 (automatic) in each replacement O6 board SSDT |
| `\_SB.GNVA`, `\_SB.GNVL` | Firmware-allocated ACPI NVS address and length. AML reads this block for device availability, USB roles, PCIe and CPU idle settings. | Address `0xfffe0000`, length `0x4d` in each replacement DSDT |

Firmware allocates the NVS block below 4 GiB with `AllocateMaxAddress`, so
its address depends on the memory map of each boot. The maintained full packages use a per-profile guard to check the boot-native ACPI tables and an EFI ACPI NVS descriptor
covering all 77 bytes. On a mismatch the kernel logs
`Table Upgrade: <profile> full skipped` and keeps native ACPI. Use the known-good kernel or the matching stock/native
configuration if the full profile is skipped. The boot log reports why.

On a native DSDT, the kernel respects the DVFS and clock child statuses
when `SCMS` is present. Enable **ACPI SCMI** in UEFI if those protocols are
required when using the SSDT-only profile. The legacy kernel quirk still
handles zero-status children on firmware without that policy object.

## Using pre-built Debian or Ubuntu packages

Install the single image for your physical board and firmware family. The
built-in profiles use full for O6 firmware 1.2 and 1.3 and O6N firmware 1.2,
and SSDT-only for O6N firmware 1.3. Both page sizes use the same tables. Linux
boots with the selected profile automatically if the firmware passes the
boot-time checks. The `fw1.2` full packages include both IORT transformations.
Linux 7.3.9 supplies MPAM in both modes.

For example, for O6 firmware 1.3 with the standard 4 KiB page size:

```sh
sudo apt install ./linux-image-6.18.68-cix-o6-acpi-fw1.3-arm64_6.18.68-1_arm64.deb
```

Keep the distribution kernel available. For filenames, downloads and
external module headers, see [installing on Debian or Ubuntu](README.md#installing-on-debian-or-ubuntu).
The image also supplies `/usr/share/<linux-image-package>/kconfig_update.py` if you later build
from source. Booting the image needs only the usual package and boot steps.

### Orion HiFi5 memory ownership

Linux continues to boot if firmware does not hand over a usable HiFi5 memory
region. In that case the kernel leaves the affected remoteproc, SOF and DSP DMA
heap disabled. This applies independently of the selected ACPI profile and
leaves ordinary HDA and display audio on their own driver paths.

On Linux 6.18.68 and 7.3.9, the kernel EFI stub checks the firmware memory map
and preserves a recognised reservation. For an eligible Orion legacy boot
it can claim the 34 MiB aperture at `0xcde00000–0xcfffffff` before kernel
relocation. The firmware 1.3 layout has a 50 MiB aperture at
`0xcde00000–0xd0ffffff`. On identified firmware 1.3, an all-conventional map
leaves HiFi5 disabled even with the stock DT reservations. Linux also checks
existing kernel, initrd and foreign allocations. The legacy claim establishes
ownership from the successful claim onward. Stock O6 1.2.4 early firmware
releases the HiFi5 interconnect reset; the kernel check cannot establish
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

## Using the Gentoo package

The default USE flags supply these corrections for your build. Activate them
by configuring one ACPI profile and building the kernel.

| USE flag | Effect |
| --- | --- |
| `acpi-table-upgrade` | Compiles and installs SSDT-only profiles for board resources, thermal and power management. |
| `acpi-table-upgrade-dsdt` | Also supplies full profiles for supported boards and firmware, with corrected PCIe, USB, display and audio descriptions. Requires `acpi-table-upgrade`. |
| `acpi-table-upgrade-iort-httu` | Adds HTTU attributes to the optional PCIe SMMU IORT in firmware-1.2 full profiles. |
| `acpi-table-upgrade-iort-msi` | Adds or validates ITS mappings in the optional IORT in firmware-1.2 full profiles. |
| `radxa-menu` | Adds the Orion board and device selection menus. |

For SSDT-only packages, leave `acpi-table-upgrade` enabled and disable
`acpi-table-upgrade-dsdt`. The IORT flags affect only firmware-1.2 full
profiles. With `acpi-table-upgrade` enabled, the source taxonomy and built
lists live under the selected source tree's `cix-acpi-table-upgrade/`.

The helper selects a list from the matching kernel source tree. For manual
configuration, choose one path relative to `/usr/src/linux/cix-acpi-table-upgrade/`:

| Board/firmware | SSDT-only list | Full-profile list |
| --- | --- | --- |
| O6 1.2 | `o6/1.2/initramfs.list` | `o6/1.2/initramfs-dsdt.list` |
| O6 1.3 | `o6/1.3/initramfs.list` | `o6/1.3/initramfs-dsdt.list` |
| O6N 1.2 | `o6n/1.2/initramfs.list` | `o6n/1.2/initramfs-dsdt.list` |
| O6N 1.3 | `o6n/1.3/initramfs.list` | `o6n/1.3/initramfs-dsdt.list` |

Unversioned board paths remain aliases for firmware 1.2. Top-level lists select
O6 firmware 1.2. Use an explicit board/firmware path in new configurations and
keep `/usr/src/linux` pointing to the chosen source tree. With an out-of-tree
build, the list stays in the source tree and `.config` stays in the build tree.

## Kernel configuration

Start with a working configuration and use the installed helper. For example,
preview the O6N SSDT-only profile on firmware 1.3:

```sh
python3 /usr/src/linux/kconfig_update.py \
  --mode update --kernel-tree /usr/src/linux \
  --board-profile o6n-acpi --firmware 1.3 --cix-patches yes \
  --acpi-table-upgrade ssdt /usr/src/linux/.config
```

Add `--apply` to write the change, then run `olddefconfig` for your build
before compiling. Use `dsdt` for an available full profile or `off` to
configure a native-table boot. If you select `--firmware auto`, run the
helper on the target board so it can identify the board and firmware from
local DMI. Use an explicit family for other machines. The standalone
`create-patched-kernel.sh` defaults to `dsdt` and takes
`--acpi-table-profile ssdt` when you want SSDT-only output.

The helper can also generate a fragment. For manual built-in configuration,
set the following options and select the source list from the matching tree:

```text
CONFIG_BLK_DEV_INITRD=y
CONFIG_ACPI_TABLE_UPGRADE=y
CONFIG_ACPI_TABLE_OVERRIDE_VIA_BUILTIN_INITRD=y
CONFIG_INITRAMFS_COMPRESSION_NONE=y
CONFIG_INITRAMFS_SOURCE="/usr/src/linux/cix-acpi-table-upgrade/<board>/<firmware>/<profile>.list"
```

For maintained kernels, apply the matching packaged profile's admission
settings when selecting a distributed list. Use the helper to select the
compatible guard and related options. For custom AML, use a separate
[external archive](#boot-time-controls) or a deliberately configured
custom built-in archive on a kernel with the packaged-profile guards disabled.

Choose graphics, audio, NPU and other drivers independently of the
ACPI profile. See [choosing the hardware you use](README.md#choose-the-hardware-you-use).
The O6 touchscreen connector shares I2C2 data and clock with header
pins 27/28. Leave these pins with I2C2 whenever it is active. Likewise,
use only documented, unclaimed header pins in the GPIO Aggregator.
The ACPI tables provide only pin groups with an established electrical and
consumer description.

## Boot-time controls

On Linux 6.18.68 and 7.3.9 with the Orion EFI veto support, firmware can
ask Linux to keep the native ACPI tables by suppressing the whole packaged
built-in profile. This applies to both full and SSDT-only profiles, including
O6N firmware 1.3. The built-in loader returns before scanning the archive.
An external initrd remains available for normal boot. Loading external ACPI
tables requires the kernel configuration that selects the external archive.
When firmware omits the GUID, Linux checks the boot-native tables before
reading the packaged archive. For a supplemental profile it follows the EFI
root and FADT, verifies the DSDT and board SSDT against an approved pair for
the selected board and family, and verifies the complete CPU SSDT. An extra
executable table, a duplicate, an unknown combination, or an alternate
DSDT or root causes Linux to skip the whole packaged profile. A filename
exclusion takes effect only after admission. The boot log gives the reason
when a profile is skipped.

The supplemental checks recognise stock DSDT and board-SSDT pairs from
O6 and O6N firmware 1.2.1–1.2.4 and 1.3.0–1.3.3. Actual tables must
match at boot, including the CPU SSDT produced by firmware. A compatible
fixes-disabled build takes the same path as stock.

In the reviewed O6 1.3.3 fixes-disabled build, the native DSDT defines
`\_SB.DSUP` even though the device is disabled. The fixes-enabled DSDT also
defines `\_SB.CI70` and `\_SB.MMHB`. These definitions overlap O6DSUP and
O6BPERF. The supplemental check skips both compositions when the GUID is
absent, including an older fixes-enabled build that predates the GUID.

Full profiles require the approved native PPTT and IORT, matching enabled
MADT processor UIDs and affinities, no native MPAM and verified EFI NVS.
On a supplemental profile, a cache-table or MADT mismatch or existing MPAM
leaves otherwise compatible supplemental AML available. The CPU SSDT must
still match because it belongs to the executable namespace. Only O6 1.2.4
has a complete live reference. Other systems are checked at boot against
the same all-core ordering, without rewriting processor IDs or CPPC.

The loader never appends a second PPTT. It adds MPAM only after ACPICA
has installed the verified replacement PPTT at its actual physical address.
Excluding `PPTT.aml` also skips MPAM. Excluding `MPAM.aml` leaves PPTT
available. Duplicate or altered payloads cannot satisfy the dependency.

S1XHCSCT remains exclusive to a verified full composition for which ACPICA
selected the matching replacement DSDT. The independent external-archive
route and the manual one-boot controls below remain available.

The configuration helper enables `CONFIG_ACPI_CIX_ORION_PACKAGED_UPGRADE`
for the matching list in the kernel source tree. For an independent external
ACPI archive, build with built-in table overrides disabled and use the ordinary
early ACPI initrd archive. The EFI veto applies to the automatic Orion built-in
profile. With built-in overrides enabled the external initrd can still provide
ordinary boot files.

Firmware publishes the veto as UEFI configuration table GUID
`afd4f104-b31c-4204-9ab2-64d099ec7928`. The version 1 record is 16 bytes in
little-endian order and contains a 32-bit version of 1, a 32-bit size of 16 and
64-bit flags equal to 1. The GUID permanently means that Linux must suppress
the packaged profile. The kernel checks for its presence without dereferencing
the payload, including when the payload is unreadable or its version is unknown.
Future semantics that could permit the packaged profile require a different GUID.

To disable all initramfs ACPI table upgrades for one boot, add:

```text
acpi_table_upgrade=off
```

This leaves the AML embedded in the image but prevents Linux from loading it.
The kernel logs that table-upgrade processing was disabled.

With [GNU GRUB](https://www.gnu.org/software/grub/manual/grub/html_node/Menu-entry-editor.html),
highlight the CIX entry, press `e`, append the parameter to the line beginning
with `linux`, and press `Ctrl-x` or `F10`. This changes only that boot. Use the
equivalent temporary command-line edit in another bootloader, or select the
previously working kernel if recovery is required.

To leave the profile enabled while excluding one or more payloads, add a
comma-separated list:

```text
acpi_table_upgrade.exclude=O6TZSNS.aml
acpi_table_upgrade.exclude=O6ECTZ.aml,O6TZSNS.aml
```

An entry may be an AML basename or its initramfs path, with or without a
leading slash. Linux logs every excluded file. Exclude `S1TZSNS.aml` for
the additional SoC sensors, `O6TZSNS.aml` for the O6 board sensors or
`O6ECTZ.aml` for the O6 EC critical trip. Earlier O6 profiles combined the
SoC and board sensors in `O6TZSNS.aml`.

On Linux 6.18.68 and 7.3.9, `S1XHCSCT.aml` requires the matching Orion
built-in full-profile guard, the verified executable AML in that archive,
and the replacement DSDT selected by ACPICA. Excluding `DSDT.aml` or
building with a different executable table set skips the xHCI overlay.
The remaining requested table upgrades follow their existing admission
rules. `acpi_table_upgrade.exclude=S1XHCSCT.aml` still removes only the
xHCI overlay. The guard covers the packaged overlay and its boot-time
composition. Independently authored or dynamically loaded AML can supply
its own properties.

On maintained Linux 6.18 and 7.3, leave PCIe translation and ATS at kernel
defaults. Omit the retired `arm-smmu-v3.cix_sky1_pcie_quirks` and
`arm-smmu-v3.cix_sky1_pcie_ats_override` options from new boot entries.
Keep qualified fallback entries intact.
PCIe DMA isolation depends on the active IORT mappings. Firmware 1.3
continues to lack the firmware-1.2 PCIe SMMU description.

## Validation after boot

Check that Linux discovered and installed the intended payloads:

```sh
sudo dmesg | grep -Ei \
  'Table Upgrade|ACPI:.*(upgrade|override)|O6(BPERF|DSUP|ECTZ|GCRT|RTS|RBRR|SCMI|TZSNS)|O6N(BPERF|DSUP|RBRR|SCMI)'
```

For a full profile, also look for whole-table replacements:

```sh
sudo dmesg | grep -Ei \
  'Table Upgrade: override.*(DSDT|IORT|PPTT|ORIONO6)|ACPI:.*(DSDT|IORT|PPTT)'
```

If `dmesg` access is restricted, use `sudo journalctl -k -b`. The complete
boot log can show an earlier AML load or dependency failure that explains a
later missing device.

### Using MPAM

For the Orion DSU cache controls, use either profile on 7.3.9 or full
firmware 1.2 on retained 7.x versions. Select `--mpam on` when configuring the kernel. For manual
setup, enable `CONFIG_ARM64_MPAM` and `CONFIG_RESCTRL_FS`. On both retained 7.x
kernels, Kconfig selects the MPAM driver and its ACPI support. Check the
configuration of a pre-built kernel and the running interface before adopting
a policy. A supplied MPAM table describes hardware and needs the matching
driver and filesystem configuration to expose controls.

First confirm that the table,
controller and resctrl interface agree before creating any resource group.
Use an ordinary mount for cache allocation alone, or add `-o mbw_prop` before
creating groups when proportional bandwidth is also required:

```sh
sudo dmesg | grep -Ei 'ACPI:.*MPAM|mpam|resctrl'
mountpoint -q /sys/fs/resctrl ||
  sudo mount -t resctrl resctrl /sys/fs/resctrl
cat /sys/fs/resctrl/info/L3/cbm_mask
```

To opt in to proportional bandwidth on an otherwise unmounted filesystem:

```sh
sudo mount -t resctrl -o mbw_prop resctrl /sys/fs/resctrl
cat /sys/fs/resctrl/info/MB_PROP/{min_bandwidth,max_bandwidth,bandwidth_gran}
```

The Linux 7.2 reference values for `MB_PROP` are `0`, `63`, and `1`.
Confirm the values on the running kernel before using the interface. The
schema uses the hardware stride-minus-one field. Zero selects stride one.
Higher values give the group a lower relative share while bandwidth is
contended.
The setting expresses a relative share. Measure the target workload before
retaining a non-zero policy. The kernel warns on the first non-zero setting.

The Linux 7.2 reference cache mask is `3f`, representing six available
portions. Check the mask, cache level, CPU affinity and controller count
before partitioning. To undo an experiment, return its tasks to the root
group, remove its temporary groups and confirm the root mask. The DSU profile
provides cache allocation and optional proportional bandwidth. It has no
occupancy or bandwidth counters and leaves CI-700 and device DMA unmanaged.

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
- Native and full replacement tables report the PCI ECAM windows through
  PNP0C02 so they remain represented in the ACPI namespace. Kernel patch
  `40046` only demotes the corresponding duplicate-ownership message when the
  CIX table identity, PNP0C02 UID, complete five-window or exact
  combined-window resource form, and conflicting `PCI ECAM` owner all match;
  every other reservation failure remains visible. It does not inspect a
  firmware version. Stock 1.3.2 uses the combined-window form; both full O6
  profiles use the five exact windows.
- Most Orion network and storage devices use memory-mapped registers.
  The O6 1.2 full profile also advertises PCI port I/O on the generic roots.
  Linux can assign I/O BARs there, but firmware forwarding of port accesses
  remains unverified. Do not rely on port-only devices on this basis.
- On O6 the supplied EC thermal zone includes a valid critical trip.
- The replacement PPTT models the A520 private L1 caches, A720 private L1/L2
  caches, and a single shared 12 MiB cache with ID 1. Instruction-cache
  entries leave write-policy validity clear. The CPU identifiers stay fixed.
- The MPAM table describes only the DSU-local shared cache. It is inert
  unless arm64 MPAM is enabled. CI-700 and device-DMA/fabric partitioning,
  cache-occupancy monitoring and bandwidth monitoring are outside this
  profile. The Linux 7.2 proportional-bandwidth interface required an
  explicit `mbw_prop` resctrl mount.
- All four replacements set GPU `_CCA` to zero. Patch `90210` treats the ACPI
  `CIXH5000` GPU as DMA non-coherent before platform-device creation when
  MCFG identifies `CIXTEK` / `SKY1EDK2`. This applies with native and
  replacement ACPI tables. Panthor retains ACE-Lite bus signalling where
  supported independently of the DMA coherency setting.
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
- I2S5--I2S9 are the internal DisplayPort codec interfaces. Their `_dbg`
  pin groups are optional external routes, not prerequisites for normal
  DisplayPort audio. The O6 firmware-1.3 full profile therefore omits the
  external I2S5--I2S8 consumer resources; I2S9 already had none. Native stock
  firmware may still log missing `_dbg` groups. Source analysis and Radxa's
  firmware description identify these as external routes rather than
  prerequisites for the internal codec path.
- Standard ACPI `_PSV` trips remain visible to Linux. The private firmware
  `SWIT` values are not exposed as a second passive trip: doing so caused severe
  premature throttling with the normal `step_wise` governor.
- Firmware which exposes only the vendor-specific `CIXH2020` PCIe device model
  remains a compatibility gap. The maintained path expects the generic
  `PNP0A08` model used by the supported Radxa profiles.
- A full `DSDT.aml` replacement does not replace APIC or renumber CPUs. PPTT
  and IORT are separate payloads and are included only where the profile table
  above says so.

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
firmware-owned check separately from the kernel's executable AML hashes.
Review any differences before updating the offline comparison.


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

The later Radxa corrections and maintainer explanations used to re-evaluate
these profiles are:

- [issue 27](https://github.com/radxa/edk2-platforms/issues/27) and
  [commit `cdf9d2a5`](https://github.com/radxa/edk2-platforms/commit/cdf9d2a5fa88788c50f2e0997a177895418a4e0c),
  which split the USB over-current and VBUS-drive pin groups;
- [issue 28 and its maintainer response](https://github.com/radxa/edk2-platforms/issues/28#issuecomment-4998385505),
  which identify I2S5--I2S9 as internal DisplayPort codecs and the `_dbg`
  groups as optional external routes; and
- [issue 29](https://github.com/radxa/edk2-platforms/issues/29) and
  [commit `267cde60`](https://github.com/radxa/edk2-platforms/commit/267cde60bbaf94840f709b63e7f118aa7bb40dfb),
  which confirm the shared RTS5453H interrupt model.
