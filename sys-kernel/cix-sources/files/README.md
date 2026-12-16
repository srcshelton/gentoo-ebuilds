# CIX kernels for Radxa Orion O6 and O6N

These kernels add Radxa Orion O6/O6N board support for PCIe, USB, power and
thermal management, plus drivers for display, analog and display audio, and
the Sky1 GPU, VPU, camera and NPU. Available features depend on the board,
the firmware's ACPI tables and the selected kernel configuration.

- On Debian or Ubuntu, install the [pre-built image matching your board and
  firmware](#choosing-a-pre-built-package). Its kernel configuration and ACPI
  profile are already prepared.
- On Gentoo, install `sys-kernel/cix-sources` and [configure and build the
  kernel](#building-on-gentoo). The USE flags make corrections available to
  your build.
- Use your regular bootloader. Table upgrades take effect in Linux at boot.
  They require neither a firmware flash nor an extra EFI program. Keep a
  working kernel in the boot menu and use `acpi_table_upgrade=off` for a
  one-boot return to native ACPI.

Each kernel combines upstream Linux, pinned
[Gentoo genpatches](https://dev.gentoo.org/~alicef/genpatches/), selected CIX
changes and this overlay's board-support patches. The overlay maintains both
the source packages and its pre-built images.

## Maintained kernels

| Kernel | Gentoo package | Gentoo patch set | CIX source |
| --- | --- | --- | --- |
| [Linux 6.18.68](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tag/?h=v6.18.68) | `cix-sources-6.18.68` | `6.18-77` base and extras | [`cix-linux-main` at `99c1300`](https://github.com/cixtech/cix-linux-main/commit/99c1300ff6f8a1a457d5055782dc21fd5705c780) |
| [Linux 7.3.9](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tag/?h=v7.3.9) | `cix-sources-7.3.9` | `7.3-11` base, extras, and experimental | [`cix-linux-main` at `99c1300`](https://github.com/cixtech/cix-linux-main/commit/99c1300ff6f8a1a457d5055782dc21fd5705c780) |

The `7.2.15` ebuild remains available as a frozen recovery reference. It retains
the original CIX `bc078a3` pin for `patches-7.1`.

Each ebuild defines its exact patch order. The Linux 6.18 PCIe and pinctrl
backports cover support already present on Linux 7.x.

## Choosing a pre-built package

Use the assembled `cix-kernel-debs` bundle from a published release.
Checksum-only development runs do not provide installable images.
The bundle contains a kernel image and matching flavour headers for each
board, firmware family and page size, plus common headers and
`linux-libc-dev` for each kernel. The build workflow, per-run artifacts and
published releases are available from the [Debian package workflow](../../../.github/workflows/cix-kernel-debs.yml) and the repository’s Releases page.

Package filenames follow Debian's `<package>_<version>_<architecture>.deb`
convention, for example:

```text
linux-image-6.18.68-cix-o6-acpi-fw1.2-arm64_6.18.68-1_arm64.deb
linux-headers-6.18.68-cix-o6-acpi-fw1.2-arm64_6.18.68-1_arm64.deb
linux-headers-6.18.68-cix-common_6.18.68-1_arm64.deb
linux-libc-dev_6.18.68-1_arm64.deb
```

Linux 6.18 uses the Ubuntu 6.17 configuration seed. Linux 7.3 uses the
Ubuntu 7.0 seed also retained for Linux 7.2 recovery.

The 64 KiB flavour ends in `arm64-64k`. Gentoo's absent revision or `-r0`
maps to Debian revision `-1`; `-r1` maps to `-2`, and so on. The `acpi`
component identifies an image for an ACPI-configured board. Per-run Actions
artifacts are retained for seven days.

Choose every component deliberately:

| Component | Choices | Meaning |
| --- | --- | --- |
| Board | `o6`, `o6n` | Must match the physical board. |
| Firmware | `fw1.2`, `fw1.3` | `fw1.2` targets stock Radxa 1.2.4. `fw1.3` targets stock Radxa 1.3.2. See the ACPI guide for the firmware settings required by full profiles and custom firmware considerations. |
| Configuration | `arm64`, `arm64-64k` | Ubuntu-derived arm64 configuration with 4 KiB or 64 KiB pages, seeded from `generic` and `generic-64k` respectively. Use `arm64` unless a 64 KiB kernel is specifically required. |
| Kernel | `6.18.68`, `7.3.9` | The maintained Linux version. |

Pre-built images already embed the full ACPI upgrade for O6 and O6N firmware
1.2 and O6 firmware 1.3. O6N firmware 1.3 uses SSDT-only. Local builds can
select SSDT-only for any supported stock board and firmware family. See
[`ACPI_TABLE_UPGRADE.md`](ACPI_TABLE_UPGRADE.md) for the firmware-dependent
values in full replacements and recovery options.

These packages are ACPI-only: the packaging step removes board DTBs. They also
do not contain accelerator userspace, model, tuning, or firmware files. The
workflow does not sign the kernel, so firmware enforcing image signatures may
refuse to boot it.

### Installing on Debian or Ubuntu

Use your distribution's regular package and boot procedure. Keep its kernel
installed and confirm that the boot menu still offers it. The image already
contains the matching ACPI tables and Orion driver configuration. For XAF DSP
availability, see [Orion HiFi5 memory ownership](ACPI_TABLE_UPGRADE.md#orion-hifi5-memory-ownership).

Select one image matching the board, firmware family, page size and kernel
version. This example installs an O6 firmware-1.3 kernel with 4 KiB pages:

```sh
sudo apt install ./linux-image-6.18.68-cix-o6-acpi-fw1.3-arm64_6.18.68-1_arm64.deb
```

For external modules, also install the matching flavour headers and their
common package, whose dependency is pinned to the exact package version:

```sh
sudo apt install ./linux-headers-6.18.68-cix-common_6.18.68-1_arm64.deb \
  ./linux-headers-6.18.68-cix-o6-acpi-fw1.3-arm64_6.18.68-1_arm64.deb
```

Install only the selected board and firmware variant. Its flavour headers
provide the generated configuration and module symbol versions. The common
package supplies shared files and tools. Keep your distribution's
`linux-libc-dev` when just trying the kernel. The bundle's `linux-libc-dev`
changes the system-wide userspace headers.

After booting, confirm the selected image and ACPI payload:

```sh
uname -a
cat /proc/cmdline
sudo dmesg | grep -Ei 'CIX|Orion|Table Upgrade|ACPI:.*(upgrade|override)'
```

## Building on Gentoo

The source package gives you a patched kernel tree, an Orion configuration
helper and, with the default USE flags, compiled ACPI profiles. Build and
install a kernel to use them.

```sh
emerge --ask sys-kernel/cix-sources
eselect kernel list
eselect kernel set <number>
```

Check that `/usr/src/linux` refers to the intended tree. Start with a
configuration that can boot your root filesystem and contains the required
storage, filesystem and initramfs support. For a headless O6 running stock
Radxa 1.2.4, preview these changes in an existing `.config`:

```sh
python3 /usr/src/linux/kconfig_update.py \
  --mode update \
  --kernel-tree /usr/src/linux \
  --board-profile o6-acpi \
  --hardware-profile server \
  --firmware 1.2 \
  --cix-patches yes \
  --acpi-table-upgrade dsdt \
  /usr/src/linux/.config
```

Repeat with `--apply` to back up the configuration and write the changes.
Run `make -C /usr/src/linux ARCH=arm64 olddefconfig`, review the resolved
configuration, then follow the normal
[Gentoo build and installation process](https://wiki.gentoo.org/wiki/Handbook:ARM64/Installation/Kernel).
Use the matching build directory if you build out of tree. Python 3 is
required to run the helper. `--help` lists its options.

Use `o6n-acpi` for O6N and choose the installed firmware family explicitly
when configuring another machine. O6N firmware 1.3 defaults to
`--acpi-table-upgrade ssdt`. On 6.18.68 and 7.3.9, choose `dsdt` explicitly
to try the best-effort full replacement. Use `--acpi-table-upgrade off` to configure a
build for native firmware tables. See the [ACPI guide](ACPI_TABLE_UPGRADE.md)
for profile choices and automatic boot-time compatibility checks.

### Choose the hardware you use

- **Graphics and media.** `server` selects core platform, storage, network,
  USB, power and thermal support. `desktop` adds Linlon display and Panthor
  GPU support. `full` also enables VPU and ISP/camera drivers. Override that
  choice with `--graphics-profile none|display|gpu|desktop|media|all`. Use
  `--with-edp` for a firmware-described eDP panel. On O6 firmware 1.2,
  external DP2 also needs that PWM/backlight probe chain. The pre-built
  kernels include it. `--with-touchscreen` additionally selects the Goodix
  I2C driver. The current ACPI profiles do not enumerate the O6 touchscreen,
  and O6N lacks that panel wiring. VPU and camera use may require the CIX
  Multimedia SDK, matching firmware and board-specific sensor data.
- **Physical audio.** Choose `--audio-profile analog` for O6 HDA,
  `display` for HDMI/DisplayPort audio, `all` for both where exposed, or
  `none` for a headless build. The default `auto` follows display support,
  and an explicit display-audio request enables its display pipeline. O6N
  does not expose the O6 analog codec. Its stock ACPI also lacks the Sky1
  display-audio card description used by the O6 profile.
  On 6.18.68 and 7.3.9, Cadence audio uses a dedicated buffer of up to
  2 MiB per direction. Stop paused streams before suspending. Close audio
  applications and release mappings before disconnecting a driver. If a DMA
  stop times out, close and reopen the stream. Its buffer stays reserved until
  the controller confirms a stop. A persistent failure can prevent reuse,
  driver removal or sleep. Do not force removal. HDA uses a separate path.
- **HiFi5 DSP.** Select `--enable-hifi5-dsp xaf` for the CIX Audio SDK
  offload interface, or `sof` on Linux 7.2/7.3 for Linux SOF/ALSA processing.
  The O6 SOF configuration supports codec-free processing and needs the
  `sof` firmware, compatible memory ownership and ACPI doorbell resources.
  Use `--enable-hifi5-dsp off` to exclude the DSP paths. See
  [HiFi5 memory ownership](ACPI_TABLE_UPGRADE.md#orion-hifi5-memory-ownership)
  for how safe boot and DSP availability interact.
- **NPU.** Use `--with-npu` for the two Sky1 V3 modules and
  `--without-npu` to disable them. Pre-built kernels include both modules.
  Install userspace matching your NPU ABI before submitting jobs. See
  [NPU drivers and userspace](#switching-npu-drivers).
- **Cache partitioning.** Linux 7.3 packages include the resctrl interface.
  For a custom kernel, use `--mpam on`. Check the running controller and
  filesystem before applying a cache or bandwidth policy. See
  [using MPAM](ACPI_TABLE_UPGRADE.md#using-mpam).
- **Thermal management.** All Orion hardware profiles enable the basic thermal
  stack. The active firmware or upgraded ACPI tables determine which zones
  and labels appear. Check with `sensors` from lm-sensors or inspect
  `/sys/class/thermal/thermal_zone*/type`. O6 supplemental tables add board
  and SoC zones and the EC critical trip. A fan speed reading may be
  unavailable even with working PWM control.

Keep the installed Gentoo userspace headers provider when changing kernels.
External modules use the configured build tree. Applications needing the
16 CIX SOF topology token definitions can obtain matching UAPI headers from
the prepared 7.3.9 tree with
`make ARCH=arm64 headers_install INSTALL_HDR_PATH=/path/to/private-headers`.

The ACPI platform profile also makes the upstream GPIO Aggregator available.
It remains inactive until userspace creates an allow-listed virtual gpiochip;
the kernel package does not expose every internal Sky1 GPIO to unprivileged
users. Header pins which overlap enabled I2C, PWM, UART, SPI, audio, camera, or
touchscreen functions must not be included in such an allow-list. The profile
enables the current GPIO character-device ABI used by libgpiod; it does not
enable the deprecated `GPIO_CDEV_V1` compatibility ABI.

The helper leaves `CONFIG_MEDIA_SUPPORT_FILTER` and general distribution
policy, such as `CONFIG_CGROUPS` and `CONFIG_MEMCG`, to the builder.
`MEDIA_SUBDRV_AUTOSELECT` can bring in media ancillary drivers according to
normal Kconfig dependencies.

## Diagnostic builds

Use `--enable-runtime-qualification` for PM, thermal, CPU frequency, IOMMU
debugfs and tracing support during troubleshooting. Its SOF additions enable
suspend-safe debugfs caching and firmware trace. The separate
`--enable-kernel-memory-debug` and `--enable-fault-injection` modes enable
memory checks or allocation-failure controls for development. Fault-injection
support requires a deliberate userspace action before it injects errors.
Use the corresponding `--disable-*` options to remove previously selected
diagnostics. Shared requirements stay enabled while a selected profile
needs them.

## Included changes

The table below names every non-Gentoo patch identity included by the default
maintained configurations. “All” means Linux 6.18.68 and 7.3.9.
Linux 7.2-specific entries describe the frozen recovery stack.
Some CIX queue files are taken directly from the pinned CIX archive and
therefore do not also exist as standalone files in this directory. The
`vendor:` prefix identifies these archive inputs, rather than local files.

The pinned Gentoo inputs add stable point updates and distribution-wide
security, build, and configuration fixes. Every integer in an inclusive point
patch range below is present. These are listed separately because they are not
CIX-specific:

| Line | Stable point-update files | Other Gentoo patch files | Effect |
| --- | --- | --- | --- |
| 6.18.68 | `1000_linux-6.18.1.patch` through `1067_linux-6.18.68.patch` | `1510_fs-enable-link-security-restrictions-by-default.patch`<br>`1700_sparc-address-warray-bound-warnings.patch`<br>`1710_x86-cpu-amd-avoid-printing-reset-reasons-on-Xen-domU.patch`<br>`1730_parisc-Disable-prctl.patch`<br>`2901_permit-menuconfig-sorting.patch`<br>`2920_sign-file-patch-for-libressl.patch`<br>`2990_libbpf-v2-workaround-Wmaybe-uninitialized-false-pos.patch`<br>`2991_libbpf_add_WERROR_option.patch`<br>`3000_Support-printing-firmware-info.patch`<br>`4567_distro-Gentoo-Kconfig.patch` | Updates Linux 6.18.0 to 6.18.68 and applies the pinned Gentoo defaults and compatibility fixes. The updated Gentoo Kconfig patch makes the former local ARM64 dependency workaround unnecessary. |
| 7.2.15 | `1000_linux-7.2.1.patch` through `1006_linux-7.2.15.patch` | `1510_fs-enable-link-security-restrictions-by-default.patch`<br>`1700_sparc-address-warray-bound-warnings.patch`<br>`1710_x86-tools-vdso2c.patch`<br>`1730_parisc-Disable-prctl.patch`<br>`2000_BT-Check-key-sizes-only-if-Secure-Simple-Pairing-enabled.patch`<br>`2400_mt7921_fix-arr-indx-oob-in-mt7921-load-clc.patch`<br>`2901_permit-menuconfig-sorting.patch`<br>`2902_Replace-CONST-CAST-with-const-cast.patch`<br>`2990_libbpf-v2-workaround-Wmaybe-uninitialized-false-pos.patch`<br>`2991_libbpf_add_WERROR_option.patch`<br>`3000_Support-printing-firmware-info.patch`<br>`4567_distro-Gentoo-Kconfig.patch` | Updates Linux 7.2.0 to 7.2.15 and applies the pinned Gentoo security, build, and configuration fixes. |
| 7.3.9 | `1000_linux-7.3.1.patch` through `1008_linux-7.3.9.patch` | `1510_fs-enable-link-security-restrictions-by-default.patch`<br>`1700_sparc-address-warray-bound-warnings.patch`<br>`1710_x86-tools-vdso2c.patch`<br>`1715_x86-cpu-amd-avoid-printing-reset-reasons-on-Xen-domU.patch`<br>`1730_parisc-Disable-prctl.patch`<br>`2400_mt7921_fix-arr-indx-oob-in-mt7921-load-clc.patch`<br>`2901_permit-menuconfig-sorting.patch`<br>`2902_Replace-CONST-CAST-with-const-cast.patch`<br>`2990_libbpf-v2-workaround-Wmaybe-uninitialized-false-pos.patch`<br>`2991_libbpf_add_WERROR_option.patch`<br>`3000_Support-printing-firmware-info.patch`<br>`4567_distro-Gentoo-Kconfig.patch` | Updates Linux 7.3.0 to 7.3.9 and applies the pinned Gentoo defaults and compatibility fixes. |

| Subsystem | Patch files | Lines | What this provides |
| --- | --- | --- | --- |
| ACPI mailbox and SCMI | `0001-mailbox-cix-add-audited-acpi-support.patch`<br>`0002-acpi-cix-resolve-legacy-graph-references.patch`<br>`0003-firmware-arm-scmi-add-audited-acpi-support.patch`<br>`vendor:0058-firmware-arm_scmi-mailbox-set-max_rx_timeout_ms-to-3.patch`<br>`vendor:2003-firmware-arm_scmi-add-backward-complibility-to-old-f.patch`<br>`vendor:2004-acpi-add-backward-complibility-to-old-firmware-with-.patch`<br>`30030-scmi-demote-unsupported-fastchannel-fallback.patch`<br>`30130-acpi-scope-cix-scmi-sta-quirk.patch`<br>`30195-firmware-arm-scmi-use-rational-perf-frequency-conversion.patch` | All | Makes firmware-managed clocks, sensors, performance domains, and media graph links work through ACPI; confines compatibility for released CIX graph tuples to the ACPI graph path; fixes ownership and errors; retains narrow old-firmware compatibility; and preserves accurate performance/frequency conversion. |
| Clocks and resets | `0004-clk-scmi-add-audited-acpi-publication.patch`<br>`0005-clk-cix-add-audited-sky1-support.patch`<br>`0006-reset-cix-add-audited-sky1-support.patch`<br>`0018-clk-clkdev-increase-clkdev-MAX_CON_ID-from-16-to-32.patch`<br>`0018-clk-clkdev-accept-long-identifiers.patch`<br>`linux-clk-composite-export-devm-pdata-helper.patch` | Core files: all. Composite-helper backport: 6.18 and 7.2. The `0018` variants cover 6.18 and 7.x. | Publishes SCMI clocks to ACPI consumers and supplies the Sky1 clock and reset controllers, including longer firmware clock names. The accepted upstream composite-clock export lets the audio clock controller remain modular. Retryable clock-provider deferral is handled without a false invalid-CLKT error, overlapping reset/syscon resources are matched by exact CIX provider identity rather than address alone, and intentionally overlapping child register windows are mapped without claiming exclusive ownership. |
| CIX mailbox startup | `30216-mailbox-cix-skip-shutdown-after-failed-startup.patch` | 6.18.68 | Only a successfully started channel can mask or release its IRQ. |
| Critical Sky1 ACPI clocks | `30131-clk-scmi-protect-sky1-critical-roots.patch` | 6.18.65 onward, 7.2.15 and 7.3 | Takes a provider-owned CCF reference for the matching CPU and PCIe fabric clocks when CCF has no parent to unwind. Firmware ancestry remains unverified. The unused-clock policy covers the full Sky1 ACPI provider and remains the fallback when firmware owns gate control and denies the state query or lacks support for it. |
| ACPI resources and power domains | `0007-soc-cix-harden-acpi-resource-lookup-driver.patch`<br>`0008-pmdomain-add-audited-acpi-scmi-support.patch`<br>`30196-power-opp-accept-acpi-only-configurations.patch`<br>`30200-pmdomain-read-provider-performance-state.patch`<br>`40042-platform-acpi-resolve-named-irq-resources.patch` | All | Lets ACPI devices resolve clock/reset dependencies, named interrupts, and SCMI power/performance domains safely. An attached consumer now holds the modular SCMI performance provider until it detaches, so unloading the provider cannot invalidate live NPU, GPU, VPU, or bus-domain callbacks. ACPI-only OPP consumers no longer report the expected absence of Device Tree interconnect paths as an error; DT-enabled kernels still report real lookup failures. The GPU's current frequency is derived from the performance level actually reported by SCMI firmware and its advertised OPP table, rather than a clock cache which is not updated by performance-domain requests. |
| Bus performance domains | `30200-pmdomain-read-provider-performance-state.patch`<br>`40056-soc-cix-add-safe-bus-performance-domain-driver.patch` | All | Exposes the CI-700 and multimedia-fabric SCMI performance domains supplied by the matching ACPI table-upgrade profile. The driver validates every advertised frequency/SCMI-level pair and provides a standard devfreq interface. Its default userspace governor preserves the firmware-selected state until a frequency is requested; configured performance or powersave governors can select the validated maximum or minimum. The first policy request captures the actual provider state, each asynchronous firmware transition is read back with a bounded wait, and module removal restores the captured state. Automatic load scaling is unavailable because these domains do not expose a utilization counter. |
| ACPI table-upgrade controls | `30125-acpi-table-upgrade-add-disable-and-exclude-options.patch` | All | Adds recovery and diagnostic options to disable all table upgrades or skip individual AML files, and logs ACPI header identities without cosmetic left-padding. |
| Orion full ACPI admission | `30124-acpi-check-orion-native-full-profile-tables.patch` and `30126-acpi-wire-orion-full-upgrade-guard.patch` | 6.18.66 onward and 7.3 | Checks the native table set and EFI ACPI NVS descriptor before the full built-in upgrade on O6 1.2, O6 1.3 and O6N 1.2. A failed check keeps the native ACPI table set. |
| Orion xHCI overlay admission | `30126a-acpi-guard-orion-xhci-overlay.patch` | 6.18.68 and 7.3.9 | Requires the verified built-in full-profile executable AML and its selected replacement DSDT before installing the optional xHCI overlay. |
| Orion firmware ACPI veto | `30126b-acpi-honor-orion-firmware-veto.patch` | 6.18.68 and 7.3.9 | Skips the packaged built-in ACPI tables when firmware publishes the Orion veto GUID. |
| Orion supplemental ACPI admission | `30126c-acpi-check-orion-supplemental-native-namespace.patch` and `30126d-acpi-wire-orion-supplemental-admission.patch` | 6.18.68 and 7.3.9 | Checks the native DSDT, board SSDT and CPU SSDT before automatically loading the packaged supplemental profile. An unrecognized combination keeps native ACPI. |
| Orion cache and full-profile admission | `30126e-acpi-validate-orion-native-cpu-topology.patch` and `30126f-acpi-enforce-orion-topology-selection.patch` | 6.18.68 and 7.3.9 | Adds O6N 1.3 full support. Checks the processor map and cache payload, and requires the installed replacement PPTT before adding MPAM. |
| ACPI-only arm64 boot | `10000-arm64-stub-fdt.patch`<br>`10010-arm64-stub-fdt-enable-kexec-file.patch` | All | Supports ACPI boot with the minimal EFI flattened-tree handoff while retaining file-based kexec. |
| Kexec Handover | `10011-kho-backport-scratch-sizing.patch`<br>`10012-kho-exclusive-lowmem-limit.patch`<br>`10013-memblock-fix-numa-test-expectations.patch` | 6.18.68 and 7.3.9 | Improves scratch sizing and permits allocations ending exactly at the low-memory limit. The NUMA test fix applies only to 6.18.68. On O6 with 64 KiB pages, Linux 7.3 may still lack a suitably aligned free range. If the boot log reports that Kexec Handover was disabled, normal boot continues without state preservation across kexec. |
| Build compatibility | `10020-lld-timer-of-table-end-warning.patch`<br>`10050-bpf-gate-struct-ops-on-kallsyms.patch`<br>`10070-kconfig-separate-expert-and-debug-policy.patch` | All | Removes an ACPI-only linker warning, fixes configuration-dependent BPF build failures, and exposes BPF struct-ops providers only when their BTF and kallsyms requirements are present. `10070` lets expert configuration controls, generic kernel debugging, and SLUB debugging be selected independently. Ordinary BPF and non-struct-ops networking remain available without kallsyms. |
| Bridge-netfilter advisory | `50030-net-bridge-warn-for-missing-netfilter-on-first-device.patch` | All | Defers the modular bridge-netfilter advisory until the first bridge netdevice is registered and emits it once only when `br_netfilter` has not registered its hook. Loading `br_netfilter` no longer produces a warning while its required `bridge` dependency is inserted first. |
| CPU frequency and topology | `20050-topology-has-missing-cpufreq-ref.patch`<br>`20060-acpi-processor-clarify-ignore-ppc-module-parameter.patch`<br>`20065-cacheinfo-share-global-firmware-ids-across-levels.patch` | All | Gives the scheduler a valid ACPI/CPPC frequency reference and clarifies the `_PPC` override control. `20065` lets Linux recognise one physical cache from its globally unique ACPI PPTT Cache ID even when heterogeneous CPUs reach it at different relative levels; on Sky1 this makes the 12 MiB Hayden/DSU cache's system-wide sharing visible instead of splitting the A720 and A520 CPU maps. Linux 7.2 also assign that cache a deterministic highest relative level so the MPAM table can reference it without depending on CPU enumeration order. The sharing correction changes cache reporting rather than cache allocation or scheduling policy; allocation changes only when the end user enables arm64 MPAM. |
| MPAM resource control | `20070-resctrl-mpam-expose-proportional-bandwidth.patch` | 7.2 and 7.3 | Adds an explicit `mbw_prop` mount option to Linux's [arm64 MPAM](https://docs.kernel.org/arch/arm64/mpam.html) [resctrl interface](https://docs.kernel.org/filesystems/resctrl.html) for the DSU-120's work-conserving proportional-bandwidth control. The `MB_PROP` schema exposes the hardware's raw stride-minus-one values from 0 to 63; an ordinary resctrl mount remains unchanged. Non-zero values lower a group's relative bandwidth share under contention and produce a one-time warning because their performance effect is workload-dependent. |
| Thermal and cooling | `vendor:0042-thermal-set-thermal_zone-type-from-firmware-in-acpi_.patch`<br>`0060-acpi-thermal-bind-devfreq-cooling-devices-safely.patch`<br>`30090-scmi-hwmon-do-not-use-of-thermal-zones-on-acpi.patch`<br>`30127-acpi-thermal-filter-orion-o6-ectz-zero-readings.patch`<br>`30128-acpi-thermal-retain-downstream-improvements.patch`<br>`30129-thermal-cix-add-safe-ipa-support.patch`<br>`30129a-acpi-thermal-reject-sky1-unavailable-sensors.patch` | Linux 6.18.68 and 7.3.9 add shared Sky1 sensor filtering | Unavailable SCMI samples skip temperature conversion and trip evaluation until polling obtains a valid reading. The shared SoC zones use one request per poll. Existing O6 EC and board-specific retry policies stay separate. CIX power allocation retains its standard ACPI fallback when power metadata is unavailable. |
| EFI RTC alarm | `linux-rtc-efi-restore-verified-wakeup-alarm.patch` | All | Restores the standard RTC wake-alarm interface only when firmware both advertises and successfully answers its EFI wakeup-time service. O6/O6N alarms are exposed with the HYM8563's minute resolution while the I2C device remains under firmware ownership. This prepares userspace alarm handling; successful system wake still requires working platform suspend/resume firmware. |
| Wake interrupts, DMA, and GPIO | `0012-irqchip-cix-sky1-pdc-add-audited-wake-domain.patch`<br>`0016-dma-arm-dma350-add-audited-cix-support.patch`<br>`0017-gpio-cadence-add-audited-cix-sky1-support.patch`<br>`40055-gpio-pinctrl-enforce-sky1-pad-ownership.patch` | All | Adds the Sky1 wake controller, DMA350 operation, and ACPI-aware Cadence GPIO needed by board peripherals and suspend/resume. The sparse ACPI GPIO-to-pad map makes GPIO requests participate in pinctrl ownership, restores firmware bypass state on release, and prevents a GPIO consumer from silently stealing a pad claimed by a peripheral. DMA1 accepts the native-firmware compatibility map or the standard table-upgrade `_DMA` range and fails safely rather than transferring through an unspecified address window. |
| Pinctrl | `vendor:00481-pinctrl-cix-Add-pin-controller-support-for-sky1.patch`<br>`vendor:00482-pinctrl-cix-sky1-Provide-pin-control-dummy-states.patch`<br>`vendor:00483-pinctrl-cix-Fix-obscure-dependency.patch`<br>`vendor:00484-pinctrl-cix-sky1-Unexport-sky1_pinctrl_pm_ops.patch`<br>`0048-pinctrl-sky1-add-audited-acpi-support.patch`<br>`40052-pinctrl-sky1-validate-o6-camera-mclk-duplication.patch`<br>`40055-gpio-pinctrl-enforce-sky1-pad-ownership.patch` | `00481`-`00484`: 6.18 only; remainder: all | Provides Sky1 pin multiplexing and ACPI integration, including compatibility with the USB VBUS group names in released stock Radxa tables and strict exclusion between peripheral and GPIO ownership. Corrected table-upgrade profiles publish dedicated VBUS GPIO groups instead. A narrow compatibility patch removes pin 65 from the second camera group only when both groups contain the exact known O6/O6N MCLK tuple; unexpected firmware still fails visibly. The four 6.18 files backport prerequisites already present in 7.x. |
| ACPI pin configuration | `40053-pinctrl-acpi-own-deferred-config-pathnames.patch` | 6.18.68 and 7.3.9 | Keeps the controller pathname available while converting deferred PinConfig and PinGroupConfig resources into pinctrl maps. |
| I2C and SPI | `0019-i2c-cadence-add-audited-acpi-support.patch`<br>`50130-spi-cadence-add-audited-cix-acpi-support.patch` | All | Enables the Cadence I2C and classic SPI controllers from ACPI with validated firmware limits and correct clock/reset deferral. Linux 6.18 also exposes its new Sky1 16- and 32-bit classic-SPI transfers to the ACPI-described controller rather than only to the DT compatible. |
| USB and Type-C | `0024-phy-cix-add-audited-usbdp-combo-phy.patch`<br>`0025-usb-cdns3-add-audited-sky1-platform-support.patch`<br>`0026-usb-typec-rts5453-add-audited-driver.patch`<br>`0027-soc-cix-arbitrate-acpi-usb-models.patch`<br>`0029-usb-cdns3-propagate-role-pm-errors.patch`<br>`60010-usb-cdns3-sky1-declare-phy-dependency.patch` | Core files: all; `0029`: 6.18, with its change included in `0025` on 7.2 and 7.3 | Adds the CIXH2033 USB/DisplayPort combo PHY, Sky1 Cadence USB wrapper, and RTS5453 Type-C controller; gives each of the two O6 port functions of one RTS5453H its own handler on their shared interrupt line; selects safely between duplicate firmware models; and reports role/PM failures. The wrapper selects its required USB/DP PHY and asks the module loader to load that provider first. RTS5453 cable orientation is passed through the Type-C switch to the CIXH2033 PHY; the fixed-host exception only avoids requiring an unused OTG role switch. The unrelated vendor PCIe, USB2, and USB3 PHY implementations remain excluded. Reorientation while the PHY is active is rejected; disconnect and reconnect the cable to change orientation. |
| PWM and backlight | `vendor:0028-pwm-add-pwm-support-for-CIX-SoC.patch`<br>`0044-pwm-sky1-harden-lifecycle-and-state-validation.patch`<br>`0067-backlight-pwm-add-safe-firmware-node-support.patch` | All | Supplies the CIX PWM controller and firmware-described display backlight with corrected clock lifetime and state validation. |
| PCIe and IOMMU | `vendor:00301-PCI-cadence-Add-module-support-for-platform-controll.patch`<br>`vendor:00302-PCI-cadence-Split-PCIe-controller-header-file.patch`<br>`vendor:00303-PCI-cadence-Move-PCIe-RP-common-functions-to-a-separ.patch`<br>`vendor:00304-PCI-cadence-Add-support-for-High-Perf-Architecture-H.patch`<br>`vendor:00305-PCI-sky1-Add-PCIe-host-support-for-CIX-Sky1.patch`<br>`00307-pci-sky1-fix-ecam-cleanup-on-probe-failure.patch`<br>`40046-acpi-demote-cix-sky1-ecam-duplicate-reservations.patch`<br>`40070-soc-cix-arbitrate-acpi-pcie-models.patch`<br>`40093-pci-cix-enable-root-port-io-window-assignment.patch`<br>`80070-pci-disable-aspm-for-sky1-smmu-faulting-endpoints.patch` | Listed `00301`-`00305` and `00307`: 6.18 only; remainder: all | Provides the Sky1 PCIe host where it is not yet upstream, avoids duplicate ACPI roots, allows legacy I/O window assignment on Sky1 roots with a parent I/O resource, and applies narrow endpoint ASPM compatibility where required. `40046` demotes only the exact CIX PNP0C02 ranges after verifying that their conflict is the already-owned PCI ECAM resource; native and replacement DSDTs retain those reservations so the windows remain represented in the ACPI namespace. |
| Linlon display and DisplayPort | `vendor:00100-drm-add-cix-linlon-dp-driver.patch`<br>`00101-drm-linlondp-merge-updates-from-26q2.patch`<br>`vendor:00102-drm-widen-plane-mask-to-64-bits.patch`<br>`vendor:0043-DPTSW-19618-linlon-dp-Set-AFBC-32x8-to-the-highest-p.patch`<br>`vendor:1001-linlondp-fix-build-of-debugfs.patch`<br>`vendor:1002-linlondp-add-missing-headers.patch`<br>`vendor:1003-linlondp-add-api-fix-up-to-6.18.patch`<br>`vendor:1004-linlondp-disable-enable_render-by-default.patch`<br>`vendor:1005-linlondp-set-DRM_FBDEV_DMA_DRIVER_OPS-for-linlondp-kms-driver.patch`<br>`vendor:1006-drm-panel-add-fwnode_drm_find_panel.patch`<br>`vendor:1007-fix-26q2-linlondp-for-mainline.patch`<br>`vendor:1008-linlondp-add-api-fix-up-to-v7.1.patch`<br>`1009-drm-cix-fix-build-warnings.patch`<br>`70020-drm-cix-gate-virtual-encoder-build.patch`<br>`70030-drm-cix-dptx-make-extra-stream-clocks-optional.patch`<br>`70080-drm-cix-remove-unused-dptx-cadence-phy-kconfig.patch`<br>`70105-drm-cix-linlon-dp-tighten-private-include-flags.patch`<br>`70120-drm-cix-demote-internal-tbu-noop-logs.patch`<br>`70130-drm-cix-retain-safe-display-improvements.patch`<br>`70135-drm-cix-remove-unsafe-engineering-interfaces.patch`<br>`70140-drm-cix-fix-gcc15-clang21-w1-findings.patch`<br>`70150-drm-support-up-to-64-planes.patch`<br>`70160-drm-cix-dptx-fix-audio-eld-and-shutdown.patch`<br>`70195-drm-cix-dptx-fix-mst-lock-leaks.patch`<br>`70196-drm-cix-wait-for-acpi-dpu-components.patch` | Core files and `70140`: all. `1008`: 7.2 and 7.3. `1009` has a separate 7.3 variant. | Adds the CIX Linlon display and DP stack, AFBC, panel and fbdev support; adapts it to current kernels and firmware; removes unsafe engineering interfaces; and completes the CIX 64-plane mask conversion. DPTX supplies the sink's ELD to ALSA, programs the selected DisplayPort Audio InfoFrame, and restores it after link reconfiguration; shutdown always disables the audio block even after unplug. MST error paths release the topology lock before returning. ACPI Linlon clusters wait for every present, enabled DPU before registering KMS. Nested ACPI port/endpoint references are resolved by shared patch `0002`, and Linlon fails probe safely if firmware describes no pipeline component. When both the Trilin display and PWM backlight are modular, the display module asks the module loader to load `pwm_bl` first; device links and probe deferral remain the correctness mechanism. |
| Mali/Panthor GPU | `0011-drm-panthor-add-sky1-acpi-support.patch`<br>`70200-drm-panthor-declare-scmi-perf-softdep.patch`<br>`90210-drm-panthor-correct-sky1-acpi-dma-coherency.patch` | ACPI power and SCMI support on all lines. DMA correction on 6.18.66 onward and 7.3. | The Mali GPU uses its firmware-described ACPI PowerResource and SCMI performance provider. On matching CIXH5000 systems, the DMA layer performs CPU cache maintenance while Panthor selects ACE-Lite when the GPU supports it. |
| HDA and ASoC audio | `0013-sound-hda-cix-add-audited-sky1-support.patch`<br>`vendor:0022-sound-soc-add-cix-soc-support.patch`<br>`0071-DPTSW-26459-ALSA-hda-realtek-suppress-auto-mic-on-CI.patch`<br>`73050-sound-soc-cix-harden-audio-paths.patch`<br>`73060-sound-cix-declare-runtime-provider-dependencies.patch` | Core files: all; standalone `0071`: 6.18 only, with its change covered by `0013` on 7.2 and 7.3 | Provides the Sky1 HDA controller and CIX ASoC/HDMI-DP paths, applies the board microphone quirk, and hardens DMA, PM, probe, and teardown. Kconfig closes over the required Sky1 clock, reset and DMA providers, while modular consumers request those providers before loading. The generic sound card continues to rely on firmware-described device links for codec and display suppliers so non-display topologies are not forced to load the display stack. |
| HiFi5 XAF transport | `0009-remoteproc-cix-sky1-add-audited-hifi5-support.patch` | All | Adds an ACPI/DT remoteproc driver for `CIXH6000`, the guarded fixed 16 MiB `/dev/dma_heap/dsp` XAF heap, initialized DSP working memory, and mailbox-backed RPMsg notifications. The firmware ebuild installs CIX's [official XAF firmware package](https://archive.cixtech.com/debian/pool/main/c/cix-audio-dsp/cix-audio-dsp_2.0.0_arm64.deb). Loading the driver registers the remote processor but does not start it. The driver requires its complete fixed aperture to be excluded from System RAM. On the maintained lines, early setup checks the firmware reservation or an eligible legacy EFI claim before permitting HiFi5 to bind. On 64 KiB-page builds the general O6/O6N profile retains usable CMA capacity by selecting 128 MiB unless the user already chose a larger value. AP mappings follow CIX's write-combined contract, malformed firmware kicks are deferred safely from interrupt context, and fixed carveouts are recreated for every start. The transport does not itself provide an ALSA/SOF audio device. |
| Orion HiFi5 memory ownership | `90219-arm64-add-orion-o6-hifi5-ownership-policy.patch`, `90220-arm64-quarantine-orion-o6-legacy-hifi5-memory.patch`, `90221-arm64-preserve-orion-hifi5-aperture-compatibly.patch` | 6.18.68 and 7.3.9 | Verify the firmware reservation or legacy EFI claim before admitting HiFi5 consumers. A conflicting handoff disables affected DSP facilities while Linux continues booting. See the [memory ownership guidance](ACPI_TABLE_UPGRADE.md#orion-hifi5-memory-ownership). |
| HiFi5 SOF processing path | `0021-sound-soc-cix-sky1-add-audited-sof-support.patch`<br>`0023-sound-sof-clean-up-debugfs-lifetime.patch` | 7.2 and 7.3 | Provides a separate ACPI-native SOF IPC3 owner with transactional clocks, resets, mailbox channels, SRAM, and fixed coherent-pool ownership. The ALSA, SOF core, codec-free machine and CIX platform components may all be modules; only the small early-reservation and coherent-pool broker remains built in. XAF and SOF remain compile-time alternatives because both target `CIXH6000` and the same DSP aperture; packaging the selected stack as modules does not make runtime switching safe. The firmware ebuild's `sof` USE flag installs CIX's [official SOF image and passthrough topology](https://archive.cixtech.com/debian/pool/main/c/cix-audio-sof/cix-audio-sof_2.0.0_arm64.deb) and derives a codec-free topology using the matching [SOF 2.11.2 topology sources](https://github.com/thesofproject/sof/tree/v2.11.2/tools/topology/topology1). It also builds a duplex `HiFi5 Loopback` PCM which sends host playback through a SOF volume component and returns the processed samples through host capture without depending on the unwired ALC1019/ALC5682 codecs. The kernel support includes the CIX I2SSC/I2SMC topology ABI, the vendor-selected compressed-offload surface, the protocol's fixed 4 KiB host-page encoding on large-page kernels, and safe SOF debugfs lifetime. Physical codec routing and system suspend are separate boundaries. The driver checks the effective ACPI doorbell descriptions and memory ownership before SOF binds. |
| MVX VPU | `70990-media-cix-import-and-integrate-mvx-vpu-driver.patch`<br>`71050-cix-mvx-enable-jpeg-mjpeg-devices.patch`<br>`71060-cix-mvx-port-sky1p-reset-sequencing.patch`<br>`71070-cix-mvx-set-scmi-perf-state-for-devfreq.patch`<br>`71080-cix-mvx-uplift-selected-2026q2-fixes.patch`<br>`71090-cix-mvx-uplift-p1-7.0-v1.0.2-core-fixes.patch`<br>`71100-cix-mvx-uplift-p1-7.0-v1.0.2-session-api.patch`<br>`71110-cix-mvx-fix-source-quality.patch`<br>`71120-cix-mvx-harden-dma-firmware-lifetime-and-devfreq.patch`<br>`71130-cix-mvx-remove-unsafe-kernel-buffer-dump.patch`<br>`71150-cix-mvx-fix-single-planar-dmabuf-capture.patch`<br>`71160-cix-mvx-harden-fault-and-lifecycle-recovery.patch` | Core, JPEG/reset, `71070`, and hardening files: all; `71080`, `71090`, and `71100`: 7.2 and 7.3 | Provides video encode/decode and JPEG/MJPEG nodes, reset and devfreq integration, [newer public CIX fixes](https://github.com/cixtech/cix_opensource__vpu_driver/tree/p1_7.0_v1.0.2), and DMA, firmware, PM, and lifetime hardening. Devfreq changes the VPU SCMI performance domain and reports the provider-confirmed state instead of the runtime-gated APB clock. Policy selected while the VPU is runtime-suspended is queued through genpd and applied before the device resumes. A modular VPU requests its modular SCMI performance provider first, while provider-owned attachment references make unload ordering safe. Clock/reset probe deferral is preserved and reported at the appropriate level rather than as a permanent device error. `71150` preserves the descriptor and compacts firmware output that starts at a non-zero offset so the single-planar DMA-BUF encoder ABI can return a usable bitstream. `71160` rejects malformed host and firmware buffer ranges and guarantees cleanup of partial streams, asynchronous firmware failures and failed MMU allocations. The retained `71140` RRC-DQP artifact is not applied because the matched [official CIX Multimedia SDK](https://developer.cixtech.com/) exposes no consumer for its private ABI. |
| MVX firmware text mapping | `71175-cix-mvx-map-only-firmware-text-pages.patch` | 6.18.68 | Map only the declared 4 KiB firmware text pages. On 64 KiB hosts this leaves the following BSS pages available for their own mappings. Linux 7.3 already includes this bound. |
| ArmChina NPU | `71500-misc-armchina-npu-import-sky1-driver.patch`<br>`71510-misc-armchina-npu-harden-raw-register-io.patch`<br>`71520-misc-armchina-npu-restrict-to-cix-sky1-v3.patch`<br>`71530-misc-armchina-npu-harden-ownership-and-domains.patch`<br>`71540-misc-armchina-npu-add-scmi-opp-devfreq.patch`<br>`71550-misc-armchina-npu-balance-runtime-pm.patch`<br>`71560-misc-armchina-npu-harden-userspace-abi-and-dma.patch`<br>`71570-misc-armchina-npu-harden-fault-teardown-and-source-quality.patch`<br>`71580-misc-armchina-npu-link-devfreq-providers.patch`<br>`71590-misc-armchina-npu-use-scmi-performance-states.patch`<br>`71600-misc-armchina-npu-add-version-matched-r2p0-backend.patch`<br>`71610-misc-armchina-npu-harden-descriptor-and-global-controls.patch`<br>`71620-misc-armchina-npu-fix-noncoherent-acpi-dma.patch`<br>`71630-misc-armchina-npu-limit-support-to-sky1-v3.patch`<br>`71640-misc-armchina-npu-restore-v3-iova-arenas.patch`<br>`71650-misc-armchina-npu-bind-owned-dma-bufs.patch`<br>`71660-misc-armchina-npu-bound-v3-coredump-lifecycle.patch`<br>`71670-misc-armchina-npu-bind-page-backed-dma-bufs.patch`<br>`71680-misc-armchina-npu-import-fragmented-dma-bufs.patch`<br>`71690-misc-armchina-npu-share-client-lifetime.patch`<br>`71695-misc-armchina-npu-annotate-locking-guards.patch` | Core series: all; `71695`: 7.2 and 7.3 | Provides two separately selectable modules for the O6/O6N Sky1 V3 NPU, based on CIX's public [R2P1/P1](https://github.com/cixtech/cix_opensource__npu_driver/tree/p1_v2.0.0) and [R2P0](https://github.com/cixtech/cix_opensource__npu_driver/commit/3423c0463886d32bf3e0c55bf8528adcc9589c96) sources: the default R2P1 backend (`armchina_npu`) and an explicit-load, version-matched R2P0 backend (`armchina_npu_r2p0`). Both expose `/dev/aipu`. Follow [Switching NPU drivers](#switching-npu-drivers) before loading the alternate module. The series adds devfreq plus ownership, DMA, PM, fault and teardown hardening; validates the documented V3 descriptor envelope; and supports manager-5/V3 allocation modes 1--3, transactional REBIND, BIND for driver-owned and page-backed System-RAM exporters, fragmented imported DMA-BUFs through an owned device-visible IOVA, and bounded coredump recovery. The 7.2 annotation patch documents the shared lock guard for compiler context analysis without changing the runtime locking contract. DMA-only and peer-to-peer exporters remain unsupported for BIND. The retired numeric mode 4 has no O6/O6N consumer and is not implemented. The four-ASID allocator is enabled by default; the read-only `v3_asid_arenas=N` module parameter selects the safe single-ASID path at load time for recovery or diagnosis. |
| DDR low-power platform policy, ISP, and camera | `72000-media-cix-import-armcb-isp-driver.patch`<br>`72010-media-cix-harden-armcb-isp-platform-subdevices.patch`<br>`72015-media-cix-harden-armcb-isp-v4l2-streaming.patch`<br>`72020-media-cix-harden-armcb-isp-dma-legacy-abi.patch`<br>`72022-media-cix-handle-subdevice-probe-deferral.patch`<br>`72025-media-cix-coordinate-ddr-low-power-with-isp.patch` | Core series: all; `72022`: 7.2 and 7.3 | `72025` provides a general Sky1 DDR low-power policy service, independently of whether the ISP is enabled. It exposes `firmware` and `performance` policies through `/sys/firmware/cix/ddr_low_power/policy`; the read-only `effective_policy` shows when a platform consumer temporarily requires performance. The board configuration helper selects the service as an O6/O6N platform driver and follows the requested built-in or module preference. The remaining files import the [public CIX ISP/camera driver](https://github.com/cixtech/cix_opensource__isp_driver/tree/p1_v2.0.0) and add platform, sensor/actuator, streaming, DMA, compatibility, PM, ownership, and teardown corrections. Ordinary sensor and actuator probe deferral is tracked without vendor error-level noise. The V4L2 configuration device waits for the ISP-Mem resource provider instead of registering a partial camera interface while its clocks, resets, or reserved memory are unavailable. Concurrent camera streams hold balanced performance inhibitors, and the final stream restores the selected DDR policy. Merely loading either driver does not change DDR state, and firmware without the optional SiP service retains the camera path. |
| PCI network register access | `80021-rtw89-use-only-mmio.patch`<br>`80036-r8126-use-only-mmio.patch`<br>`80037-r8169-use-only-mmio.patch` | 6.18, 7.3 | Wi-Fi (rtw89) and both Ethernet choices (r8126 and r8169) use memory registers and can operate without a PCI I/O window. rtw89 and r8126 claim BAR 2. r8169 uses the first memory BAR. |
| Wi-Fi, Bluetooth, and Ethernet | `80000-pci-rtl8126-disable-unreadable-vpd-quietly.patch`<br>`80010-rtw89-disable-hw-rfkill-polling-on-orion-o6.patch`<br>`80015-bluetooth-btrtl-return-register-read-error.patch`<br>`80020-rtw89-check-acpi-dsm-before-evaluating.patch`<br>`80025-cadence-macb-add-sky1-firmware-matches.patch`<br>`80030-net-realtek-import-r8126-driver.patch`<br>`80031-net-realtek-r8126-prefer-performance-core-irqs.patch`<br>`80032-net-realtek-r8126-remove-vendor-engineering-interfaces.patch`<br>`80033-net-realtek-r8126-remove-unused-tail-pointer-reader.patch`<br>`80035-net-realtek-r8126-demote-routine-reset-message.patch` | All | Retains the Realtek RTL8126 5GbE driver used on O6, based on Realtek 10.018.00, with the prior shutdown, S0 magic-packet Wake-on-LAN, RSS, missing-object, DMA-mapping, and compiler-warning corrections folded into one import. R8126 and r8169 are mutually exclusive because both claim the RTL8126 PCI ID. `80032` removes raw register, PCI, PHY and writable-EEPROM controls together with the procfs/sysfs test and cable-test implementation; ordinary networking, RSS, Wake-on-LAN, ethtool, and EEPROM identification/read support remain. `80033` removes the unused tail-pointer register reader left after those engineering callers disappear. `80035` treats the reset worker scheduled during every normal resume as debug output while retaining error-level reporting at the actual transmit-timeout call site. `80031` optionally prefers higher-capacity online CPUs for IRQ affinity and can be omitted without removing the driver. The remaining files suppress unreadable optional RTL8126 VPD only on exact O6/O6N system matches, avoid erroneous O6 Wi-Fi rfkill polling, validate Realtek ACPI calls, preserve Bluetooth errors, and enable Cadence MACB from firmware. O6N uses the in-tree r8169 profile. |
| Fan, watchdog, board profiles, and crash diagnostics | `50060-watchdog-sbsa-gwdt-use-cix-sky1-refresh-value.patch`<br>`90040-hwmon-cix-add-safe-acpi-fan-control.patch`<br>`90050-arm64-cix-add-radxa-orion-board-profiles.patch`<br>`90096-soc-cix-add-firmware-scratch-diagnostics.patch`<br>`90098-pstore-ramoops-parse-firmware-node-properties.patch` | All; `90050` requires the default `radxa-menu` USE flag | Corrects the watchdog period, exposes standard hwmon fan control, supplies O6/O6N configuration profiles, provides opt-in raw firmware diagnostics with explicitly provisional `assumed-*` reset labels, and enables ACPI-described ramoops crash logs. The ACPI profile keeps the Sky1 pinctrl provider built in so a built-in PL011 console does not defer until module loading. |

### Additional maintained patches and version-specific variants

The subsystem summaries above group related changes. These patch files also
form part of the maintained inventory; names below are relative to `files/`.
A patch listed for both kernel lines has independently qualified context where
separate copies exist. The 6.18.68 and 7.3.9 ebuilds use versioned context refreshes where stable updates moved existing hunks.

| Area | Additional patch files | Scope and purpose |
| --- | --- | --- |
| Small shared caches | `10080-sched-fair-expand-sis-util-for-small-llcs.patch` | Linux 7.3.9 backports upstream `c8d7d8951baa`. Wakeup placement can examine more idle CPUs on small systems while retaining the load-dependent scan limit. Drop when included by stable. |
| Shared 6.18 fixes | `0011-6.18.66-drm-panthor-add-sky1-acpi-support.patch`<br>`0071-6.18.66-alsa-hda-realtek-fix-cix-board-verb-order.patch`<br>`10000-6.18.66-arm64-stub-fdt.patch`<br>`10010-6.18.66-arm64-stub-fdt-enable-kexec-file.patch`<br>`30030-6.18.65-scmi-demote-unsupported-fastchannel-fallback.patch`<br>`30125-6.18.65-acpi-table-upgrade-add-disable-and-exclude-options.patch`<br>`80025-6.18.66-cadence-macb-add-sky1-firmware-matches.patch`<br>`80070-6.18.65-pci-disable-aspm-for-sky1-smmu-faulting-endpoints.patch`<br>`90098-6.18.65-pstore-ramoops-parse-firmware-node-properties.patch` | Retained where the current stable kernel still requires the earlier adaptation. |
| 6.18.67 patch contexts | `0003-6.18.67-firmware-arm-scmi-add-audited-acpi-support.patch`<br>`0013-6.18.67-sound-hda-cix-add-audited-sky1-support.patch`<br>`30129-6.18.67-thermal-cix-add-safe-ipa-support.patch`<br>`80010-6.18.67-rtw89-disable-hw-rfkill-polling-on-orion-o6.patch`<br>`linux-6.18.67-cifs-fix-softdep-declarations.patch` | Refreshes source context for 6.18.67. Previous ebuilds select their original replacements. |
| 7.3.8 patch contexts | `0003-7.3.8-firmware-arm-scmi-add-audited-acpi-support.patch`<br>`0008-7.3.8-pmdomain-add-audited-acpi-scmi-support.patch`<br>`0013-7.3.8-sound-hda-cix-add-audited-sky1-support.patch`<br>`0024-7.3.8-phy-cix-add-audited-usbdp-combo-phy.patch`<br>`30129-7.3.8-thermal-cix-add-safe-ipa-support.patch`<br>`80010-7.3.8-rtw89-disable-hw-rfkill-polling-on-orion-o6.patch`<br>`linux-7.3.8-cifs-fix-softdep-declarations.patch` | Refreshes source context for 7.3.8. Previous ebuilds select their original replacements. |
| 6.18.68 patch contexts | `0011-6.18.68-drm-panthor-add-sky1-acpi-support.patch`<br>`0013-6.18.68-sound-hda-cix-add-audited-sky1-support.patch`<br>`0071-6.18.68-alsa-hda-realtek-fix-cix-board-verb-order.patch`<br>`10000-6.18.68-arm64-stub-fdt.patch`<br>`10010-6.18.68-arm64-stub-fdt-enable-kexec-file.patch`<br>`50060-6.18.68-watchdog-sbsa-gwdt-use-cix-sky1-refresh-value.patch`<br>`70200-6.18.68-drm-panthor-declare-scmi-perf-softdep.patch`<br>`73067-6.18.68-dmaengine-retain-unquiesced-sky1-pcm-payloads.patch`<br>`90220-6.18.68-arm64-quarantine-orion-o6-legacy-hifi5-memory.patch`<br>`90221-6.18.68-arm64-preserve-orion-hifi5-aperture-compatibly.patch`<br>`linux-6.18.68-cifs-fix-softdep-declarations.patch` | Rebase for 6.18.68 and scope managed DMA termination to Sky1. |
| 7.3.9 patch contexts | `0011-7.3.9-drm-panthor-add-sky1-acpi-support.patch`<br>`0013-7.3.9-sound-hda-cix-add-audited-sky1-support.patch`<br>`0071-7.3.9-alsa-hda-realtek-split-orapi-6p-amp-verbs.patch`<br>`40093-7.3.9-pci-cix-enable-root-port-io-window-assignment.patch`<br>`50060-7.3.9-watchdog-sbsa-gwdt-use-cix-sky1-refresh-value.patch`<br>`70200-7.3.9-drm-panthor-declare-scmi-perf-softdep.patch`<br>`73067-7.3.9-dmaengine-retain-unquiesced-sky1-pcm-payloads.patch`<br>`90220-7.3.9-arm64-quarantine-orion-o6-legacy-hifi5-memory.patch`<br>`90221-7.3.9-arm64-preserve-orion-hifi5-aperture-compatibly.patch` | Rebase for 7.3.9 and scope managed DMA termination to Sky1. |
| Cortex-A720 AMU errata | `10030-arm64-errata-extend-broken-amu-const-counter-workaround.patch` | Linux 6.18.67 backports the AMEVCNTR01 workaround for affected CPUs. Linux 6.18.68 and 7.3.9 include the workaround upstream. |
| SCMI mailbox timeout | `30202-firmware-arm-scmi-scope-sky1-mailbox-timeout.patch` | Linux 6.18.68 and 7.3.9 give the Sky1 mailbox its 300 ms response budget on ACPI and DT. Other mailboxes use the upstream 30 ms default. The standard firmware timeout override takes precedence. |
| SCMI PERF consumer lifetime | `30203-pmdomain-scmi-retain-perf-consumer-lifetime.patch` | Linux 6.18.68 and 7.3.9 order legacy ACPI PERF suppliers before consumers, retain attached domains through cleanup, and revoke access to firmware before releasing the PERF protocol. The existing ACPI power-domain references and OPP policy are preserved. |
| SCMI mailbox register window | `30220-mailbox-cix-reserve-only-the-SCMI-register-window.patch` | Linux 6.18.68 and 7.3.9 reserve the AP/PM mailbox registers above the 128-byte SCMI shared-memory prefixes for both legacy and split ACPI descriptions. A shifted mailbox exposes fast, doorbell and FIFO channels 0–9. |
| ACPI power-domain indices | `30201-pmdomain-validate-acpi-onecell-references.patch` | Linux 6.18.68 and 7.3.9 validate the one-cell reference and index width before provider lookup. Legacy providers may omit the cell-count property. |
| DisplayPort connection detection | `70203-drm-cix-propagate-dptx-connect-failures.patch` | On 6.18.68 and 7.3.9, Trilin confirms the sink capabilities before reporting a connector or starting MST. Link preparation propagates failed reads to its caller. |
| DisplayPort adapter resources | `70204-drm-cix-bound-display-adapter-register-access.patch` | On 6.18.68 and 7.3.9, Trilin bounds each adapter register access to the firmware MMIO window. Legacy ACPI with the dedicated DP2 resource supplies the missing port implicitly. A short window still permits RGB with one pixel per cycle, and modes requiring unavailable packing are rejected. |
| DisplayPort sink recovery and teardown | `70206-drm-cix-drain-hpd-and-recover-late-sst-sinks.patch` | Recheck the connection after resume and request a new modeset if a late single-stream sink becomes available. Drain hotplug work before releasing audio and AUX. |
| DisplayPort HPD and DRM client resume | `70205-drm-cix-skip-idle-link-maintenance-and-resume-clients.patch` | On 6.18.68 and 7.3.9, HPD attention still reaches MST when no stream is active. Trilin checks stream ownership before and after reading link status so it cannot retrain once the last stream has stopped. When Linlon discards its saved state, it resumes the DRM clients before hotplug. |
| DMA350 status and stop | `30216-dmaengine-arm-dma350-report-submitted-cookies.patch`<br>`30217-dmaengine-arm-dma350-serialize-stop-and-interrupts.patch`<br>`30218-dmaengine-arm-dma350-preserve-terminal-errors.patch`<br>`30219-dmaengine-arm-dma350-recognize-finite-transfer-completion.patch`<br>`30220-dmaengine-arm-dma350-reject-work-on-quarantined-channels.patch`<br>`30221-dmaengine-arm-dma350-arm-interrupts-for-fresh-direct-commands.patch`<br>`30222-dmaengine-arm-dma350-drain-callbacks-after-final-stop.patch` | Linux 6.18.68 and 7.3.9 report submitted and paused transfers, serialize interrupt acknowledgements with descriptor ownership and retain command links on stop failure. The driver captures the error cause before acknowledgement. Documented AXI bus, configuration and trigger-selection errors can confirm termination with the channel disabled. A completed finite transfer can also confirm termination when the channel is idle and its final command has no successor. A quarantined channel rejects new preparation, configuration, pause and resume requests. Each fresh direct copy or fill arms completion and error interrupts on its allocated channel, including after a reset that cleared its mask. Healthy channels remain available. Final release drains already-pending callbacks even when termination fails. On Sky1 the coordinated PCM path below limits which clients can request transfers. |
| Sky1 cyclic audio | `73067-dmaengine-retain-unquiesced-sky1-pcm-payloads.patch`<br>`73068-asoc-cix-check-dma-before-directional-fifo-prepare.patch` | Firmware-routed cyclic PCM owns the original coherent pages through callback drain and confirmed termination. The multichannel driver resets only the selected FIFO at prepare. Uncoordinated copies, fills, UART and shared-buffer transfers are unavailable on these controllers. ACPI requires the AUDSS request range 32–63 in CSRT. This covers the five DisplayPort transmit requests (42, 44, 46, 48 and 50) when firmware enables their I²S devices. HDA uses separate DMA. Direct DMA is required. A controller detached without a confirmed stop remains quarantined, with sleep inhibited. This software containment has no physical double-timeout observation on O6. |
| Sky1 private memory transfers | `73069-dmaengine-own-private-sky1-memory-transfers.patch` | 6.18.68 and 7.3.9 restore copy on FCH and AUDSS with direct DMA, plus fill on channels reporting Wrap. The provider owns both buffers through verification and retains them if a stop fails. Ordinary slave scatter/gather and UART DMA still need cooperating clients. |
| Cadence HPA | `00304-pci-cadence-add-hpa-host-support.patch` | 6.18: retains the vendor HPA backport and stable Cadence probe error handling. |
| SCMI lifetime | `0003-6.18.67-firmware-arm-scmi-add-audited-acpi-support.patch` | 6.18: preserves firmware-node ownership and mailbox transport lifetime fixes introduced with 6.18.57. |
| 7.3.9 Realtek HDA | `0071-alsa-hda-realtek-split-orapi-6p-amp-verbs.patch` | ORAPI 6P programs its amp and stream IDs during PRE_PROBE. The COEF sequence remains on the codec init and resume path. |
| 6.18 audio | `0022-sound-soc-cix-retain-platform-base.patch`<br>`0071-6.18.66-alsa-hda-realtek-fix-cix-board-verb-order.patch` | Retains the audited ASoC base and scopes the Realtek verb ordering change to the ORAPI 6P codec. |
| HDA uplift | `0013-6.18.67-sound-hda-cix-add-audited-sky1-support.patch` | 6.18 Sky1 HDA integration and codec setup. |
| ACPI thermal | `30128-6.18.58-acpi-thermal-retain-downstream-improvements.patch` | 6.18: preserves ACPI thermal sensor labels and safe shared hwmon teardown introduced with 6.18.58. |
| CIFS module dependencies | `linux-cifs-fix-softdep-declarations.patch`<br>`linux-6.18.67-cifs-fix-softdep-declarations.patch` | Separate 6.18 and 7.2 line-specific patches use valid `pre:` soft dependency syntax. The 6.18.61 variant supersedes the 6.18.60 context. |
| USB resume and PHY lifecycle | `60020-usb-cdnsp-fix-resume-order-and-v2-marker.patch`<br>`60020-usb-cdns3-fix-resume-order-and-v2-marker.patch`<br>`60030-usb-cdns3-retain-phy-ownership-on-unwind-failure.patch`<br>`60040-usb-cdns3-propagate-phy-mode-errors.patch` | `60020`: 6.18/7.2 use different Cadence controller paths; restore platform power before inspecting resume state. `60030`: 7.2 retains PHY ownership on failed unwind. `60040`: both lines propagate PHY activation errors and unwind correctly. |
| Cadence USB role switching | `60060-usb-cdns3-publish-role-switch-after-controller-setup.patch`<br>`60061-usb-cdnsp-pci-own-core-per-bind.patch` | Linux 6.18.66 onward and 7.3 publish the switch after controller setup, drain its callbacks before removal, and clear host references when the xHCI child is released. The 6.18 CDNSP PCI driver creates a fresh controller for each bind and releases its interrupts before either function loses its BARs. |
| Cadence USB resume recovery | `60062-usb-cdns3-preserve-role-switch-errors.patch`<br>`60063-usb-cdns3-pass-resume-power-loss-snapshot.patch`<br>`60064-usb-cdns3-avoid-recursive-runtime-resume.patch` | Linux 6.18.68 and 7.3.9 preserve the requested hardware role error when attempting to restore the prior role. Platform and core recovery use the same power-loss marker sample, and the V2 marker is re-armed only after successful recovery. Hardware-selected OTG stays active during runtime PM because creating a host or gadget role can synchronously resume the parent. Fixed-role and externally managed controllers retain runtime PM. |
| Sky1 Cadence USB shutdown | `60065-usb-cdns3-sky1-keep-wrapper-powered-for-bound-child-at-shutdown.patch`<br>`60066-usb-cdns3-sky1-stub-acpi-child-check-for-dt-only-builds.patch` | On Linux 6.18.68 and 7.3.9, the wrapper preserves the controller's power state at shutdown while a child is bound or undergoing a driver change. The DT-only build stub is specific to 7.3. |
| Sky1 Cadence DT ownership | `60067-usb-cdns3-borrow-sky1-dt-wrapper-data.patch` | Only the matching DT child borrows callbacks from the wrapper. The platform core must never free that embedded storage. Generic ACPI xHCI is unchanged. |
| xHCI stream context | `60050-usb-xhci-plat-add-acpi-cadence-stream-context-opt-in.patch` | Both lines: allows an explicit ACPI controller opt-in to an existing Cadence workaround; full ACPI profiles opt in through the supplemental SSDT. |
| Display error handling | `70170-drm-cix-linlon-propagate-aclk-errors.patch`<br>`70180-drm-cix-dptx-propagate-reset-lookup-errors.patch`<br>`70190-drm-cix-dptx-fix-aux-retry-accounting.patch` | Both lines: fail safely on display-clock and reset-provider errors, and count/retry DisplayPort AUX failures correctly. |
| NPU command memory | `71700-misc-armchina-npu-keep-v3-tcbs-in-asid0.patch`<br>`71710-misc-armchina-npu-recover-closing-command-pools.patch` | Both lines: keep V3 task-control blocks in ASID 0 and recover abandoned shared command pools when all competing clients are closing. |
| AUDSS and DMA350 power management | `30210-clk-cix-restore-audss-cru-context.patch`<br>`30215-dmaengine-arm-dma350-handle-reset-failure-on-suspend.patch` | Linux 6.18.65 onward and 7.3 restore the saved AUDSS software reset and AP interrupt gates after the clocks. DMA350 propagates reset failure during runtime suspend and balances its clock at final teardown. |
| Single-channel I2S duplex control | `73066-sound-soc-cix-serialize-single-channel-stream-control.patch` | Linux 6.18.65 onward and 7.3 serialize capture and playback changes to the shared transceiver and keep it enabled during the playback FIFO drain. |
| Display recovery and atomic validation | `70196-drm-cix-wait-for-acpi-dpu-components.patch`<br>`70198-drm-cix-sequence-dpu-clocks-and-recovery.patch`<br>`70199-drm-cix-enforce-trm-display-restrictions.patch`<br>`70201-drm-cix-scope-recovery-to-atomic-commit.patch`<br>`70202-drm-cix-check-gop-flush-before-reset.patch` | Linux 6.18.65 onward and 7.3 wait for ACPI display components, coordinate DPU and transmitter reset across all CRTCs in one atomic commit, and validate output formats, split width and writeback geometry. Transform tables load before an inactive DPU enables its first output. Firmware GOP takeover waits for both configuration updates and keeps recovery pending on timeout. |
| VPU suspend | `71170-cix-mvx-reject-unsafe-suspend-and-pm-faults.patch` | Linux 6.18.65 onward and 7.3 preserve scheduler mappings when busy, skip diagnostics after a failed power acquisition, and keep clock and domain references on a reset failure. |
| Sky1 Device Tree PCI host teardown | `40095-pci-sky1-teardown-root-bus-and-link.patch` | Linux 6.18.65 onward and 7.3 remove the root bus under the PCI rescan lock before stopping the link and releasing ECAM. |
| Audio power management | `73070-alsa-hda-cix-configure-jack-polling.patch` | Both lines: makes CIX HDA jack polling configurable, retaining the 1000 ms default; disabling it can prevent jack-change detection. |
| SMMUv3 ownership | `80080-iommu-arm-smmu-v3-fix-duplicate-stream-cleanup.patch` | Both lines: upstream-derived cleanup avoids erasing never-inserted duplicate Stream ID nodes. It does **not** establish safe PCIe-switch SMMU operation. |
| Platform dependencies | `90045-cix-close-platform-driver-dependencies.patch`<br>`90060-arm64-cix-model-orion-acpi-infrastructure.patch` | Both lines: closes mandatory provider and module dependencies and configures early ACPI mailbox, SCMI, pinctrl and wake infrastructure. |
| 7.3 AUDSS and DMA | `0005b-clk-cix-retain-audited-audss-acpi-support.patch`<br>`0006a-reset-cix-retain-audited-audss-acpi-support.patch`<br>`30210-clk-cix-restore-audss-cru-context.patch`<br>`30215-dmaengine-arm-dma350-handle-reset-failure-on-suspend.patch`<br>`73066-sound-soc-cix-serialize-single-channel-stream-control.patch` | Retain the AUDSS ACPI clock and reset devices, restore CRU context, keep DMA350 supplied on runtime reset failure and serialize single-channel I2S transitions. |
| 7.3 clock and PCIe policy | `30131-clk-scmi-protect-sky1-critical-roots.patch`<br>`40095-pci-sky1-teardown-root-bus-and-link.patch` | Verify the two named SCMI roots before critical registration and stop Sky1 PCIe link training before releasing ECAM. |
| 7.3 display and media | `70141-drm-cix-use-current-panel-orientation-helper.patch`<br>`70196-drm-cix-wait-for-acpi-dpu-components.patch`<br>`70198-drm-cix-sequence-dpu-clocks-and-recovery.patch`<br>`70199-drm-cix-enforce-trm-display-restrictions.patch`<br>`70201-drm-cix-scope-recovery-to-atomic-commit.patch`<br>`70202-drm-cix-check-gop-flush-before-reset.patch`<br>`71170-cix-mvx-reject-unsafe-suspend-and-pm-faults.patch`<br>`72031-media-cix-use-current-rcu-free-head.patch` | Wait for ACPI DPU components, preserve display and VPU recovery ordering, and use current DRM and RCU APIs. |
| 7.3 Sky1 foundation | `0005-clk-cix-add-audited-acpi-clkt-consumer.patch`<br>`0005a-soc-cix-add-audited-acpi-syscon.patch`<br>`0006-reset-cix-add-audited-acpi-system-support.patch`<br>`0022-sound-soc-add-cix-soc-support.patch` | Add the audited ACPI clock, syscon, reset and ASoC paths over the Linux 7.3 provider and audio APIs. Linux 7.3 includes the devm composite clock export. |
| Experimental Kconfig | `10050-experimental-bpf-gate-struct-ops-on-kallsyms.patch`<br>`10070-experimental-kconfig-separate-expert-and-debug-policy.patch` | Linux 7.3 supports `experimental` for the alternate scheduler, with the matching expert/debug and BPF dependency patches. The frozen 7.2 stack shares its default `10050` patch. |
| Orion ACPI camera clocks | `72023-media-cix-link-acpi-camera-clock-supplier.patch` | 6.18.68 and 7.3.9: establish the firmware-described `CIXHA010` dependency before registering each camera I²C client. Hold the mapped `mclk` reference for the lifetime of the physical client’s driver binding. |
| Orion ACPI camera power | `72026-media-cix-reject-unavailable-declared-sensor-supplies.patch` | 6.18.68 and 7.3.9: reject a requested power sequence before its first side effect if a declared combined sensor supply is unavailable. The sensor can still register its media graph. Firmware retains control of the PCIe rails. |
| ISP compatibility | `72030-media-cix-port-isp-to-linux-7.2.patch` | 7.2 and 7.3: updates the CIX ISP description-string helper for current kernel APIs. |
| Quarantined MVX control | `71140-cix-mvx-add-rrc-dqp-session-controls.patch` | 7.2 only, **retained but not applied**: private RRC-DQP controls lack a qualified userspace ABI. |

### Checking DMA memory transfers

For optional diagnostics, build `CONFIG_DMATEST=m` and select the name of an idle
channel from `/sys/class/dma`. Check its controller first. Channel numbering can
differ from hardware numbering. Wildcard tests leave Sky1 channels alone.
Set `iterations`, `timeout` (1–10000 ms), `threads_per_chan=1`, `polled=0` and
`dmatest=0` (copy) or `dmatest=1` (fill) **before** selecting `channel`.
On 64 KiB kernels, an AUDSS test can fail to allocate a small buffer before
any transfer starts. For a verified 4 KiB transfer, set `test_buf_size=131072`
and `transfer_size=4096` before selecting the channel. The two-page buffer
allows the allocator to try the contiguous memory pool.
Then set `run=1`. Use a finite iteration count for a bounded diagnostic.
Review the kernel summary for data errors, then stop the test to release the
channel. An unresolved stop retains its allocation and prevents sleep. Do not
force removal or treat a timeout as proof that the buffers are safe to reuse.

## Switching NPU drivers

Load `armchina_npu` for the Sky1 V3 R2P1 (CIX P1) userspace, or explicitly
load `armchina_npu_r2p0` for version-matched R2P0 userspace. Both expose
`/dev/aipu` and use the same hardware, so switch one module at a time. R2P2
is unsupported because its commands collide with R2P1 ioctl numbers while
using different argument layouts.

1. Stop submitting new work and let outstanding jobs finish, or cancel jobs
   through the application or SDK. Release NPU buffers and exported or
   imported DMA-BUF references, unmap device mappings and close each
   `/dev/aipu` handle. Applications can keep running after releasing their
   NPU resources.
2. Run `sudo modprobe -r armchina_npu` or
   `sudo modprobe -r armchina_npu_r2p0` for the loaded backend. If removal
   reports the module is in use, release the remaining handles, references
   or mappings and retry. `sudo fuser -v /dev/aipu` can help find open
   handles. Use ordinary module removal, without force.
3. Load the required backend with `sudo modprobe armchina_npu` or
   `sudo modprobe armchina_npu_r2p0`, then reopen the device with matching
   userspace. If a kernel was built with a backend compiled in, changing
   that backend requires booting a kernel configured for the other one.

## Known limitations

- On an Orion with a minute-resolution EFI clock, schedule timed wake on a
  whole UTC minute several minutes ahead. Linux can round a shorter alarm
  down to a time already past. Confirm the armed time before suspending and
  keep an independent wake path available.

- CIX's public archive provides a version-matched 4.0.0
  [`cix-noe-umd`](https://archive.cixtech.com/debian/pool/main/c/cix-noe-umd/cix-noe-umd_4.0.0_arm64.deb)
  and
  [`cix-npu-umd`](https://archive.cixtech.com/debian/pool/main/c/cix-npu-umd/cix-npu-umd_4.0.0_arm64.deb)
  pair for R2P1, containing `/usr/share/cix/lib/libaipudrv.so.6.0.0`. Radxa's
  [`cix-npu-onnxruntime 1.2.0`](https://github.com/radxa-pkg/cix-prebuilt/releases/download/26Q2-2607/cix-npu-onnxruntime_1.2.0_arm64.deb)
  package contains an alternative `libaipu_driver.so`, but that object cannot
  be loaded by a 64 KiB-page kernel. Use the matched CIX packages for that
  configuration. R2P0 requires the matching 2.0.2 userspace from Radxa's
  [CIX NPU SDK bundle](https://docs.radxa.com/en/orion/o6n/app-development/artificial-intelligence/env-setup)
  and its `NOE_Engine` 2.0.0 Python wrapper.
  The `/usr/share/cix/lib` pathname identifies the file in CIX's package; it is
  not compiled into the kernel. NOE can load an installation elsewhere by
  setting `AIPU_LIB_PATH` to the exact object, or can find an unversioned
  `libaipudrv.so` through the normal dynamic-loader search path.
- The VPU and ISP/camera paths require matching firmware and userspace from the
  [CIX Multimedia SDK](https://developer.cixtech.com/); these are not bundled.
  Camera operation also requires suitable sensors, calibration, tuning, and
  board data.
- The pre-built packages contain kernel drivers, not the proprietary or
  open-source userspace needed to operate every accelerator.
- Radxa firmware 1.3 does not expose the firmware-1.2 PCIe SMMU topology. A
  kernel option cannot create a missing firmware IORT node.
- Leave PCIe translation and ATS at their kernel defaults. The retired
  `arm-smmu-v3.cix_sky1_pcie_quirks` and
  `arm-smmu-v3.cix_sky1_pcie_ats_override` options have no handler on the
  maintained 6.18 and 7.3 lines. The PCI root uses the IORT mapping and the
  endpoint negotiates ATS through the normal PCI/IOMMU path.
  Stock O6 1.2.4 ACPI lacks PCI I/O windows. The maintained full profile
  restores the five historical bridge windows and their firmware control
  methods. Devices on the stock profile can use their assigned memory BARs.
- Release packages disable the SCMI raw debug interface and its coexistence
  mode. Normal SCMI protocol devices continue to use the kernel drivers.
- Alternative firmware may expose a different ACPI device model. Boot once
  with `acpi_table_upgrade=off` if its compatibility is not already known.
## Recovering and reporting a problem

For an ACPI-related failure, first try a one-off boot with:

```text
acpi_table_upgrade=off
```

With [GNU GRUB](https://www.gnu.org/software/grub/manual/grub/html_node/Menu-entry-editor.html),
highlight the CIX kernel entry, press `e`, append the parameter to the line
beginning with `linux`, then press `Ctrl-x` or `F10` to boot without saving the
edit. Other bootloaders provide an equivalent temporary command-line edit. If
the system still fails, select the previously working kernel instead.

Individual AML files can also be excluded; see the ACPI guide. If the problem
persists without table upgrades, boot the known-good kernel and report:

- board model and RAM size;
- firmware vendor and exact version;
- full kernel package/artifact name;
- `arm64` or `arm64-64k` configuration;
- `uname -a`, `/proc/cmdline`, and the kernel configuration;
- complete `dmesg` from boot through the failure; and
- the device-specific state, such as `lspci -nnk`, media topology, thermal
  zones, or accelerator device nodes.

Do not reduce a report to the last error line: probe ordering and earlier
firmware messages are often the evidence needed to identify the real cause.

## Patch number ranges

The stable number identifies the same logical change across kernel lines even
when the source context differs.

| Range | Area |
| --- | --- |
| `0000`-`0999` | replacements at the corresponding CIX/vendor queue position |
| `10000`-`19999` | architecture, boot, and core diagnostics |
| `20000`-`29999` | CPU, Kconfig, compiler, and section lifetime |
| `30000`-`39999` | ACPI, firmware, SCMI, clocks, reset, and power policy |
| `40000`-`49999` | enumeration, resources, pinctrl, and firmware-model arbitration |
| `50000`-`59999` | focused driver integration and runtime corrections |
| `60000`-`69999` | USB, Type-C, and PHY integration |
| `70000`-`70989` | DRM, GPU, and display |
| `70990`-`71499` | CIX MVX VPU |
| `71500`-`71999` | ArmChina NPU |
| `72000`-`72999` | ISP and camera |
| `73000`-`73999` | HDA and ASoC audio |
| `80000`-`89999` | networking and PCIe policy |
| `90000`-`98999` | CIX SoC, board profiles, diagnostics, and platform hwmon |
| `99000`-`99999` | temporary or explicitly experimental; none are currently retained |

## Further information

- [`ACPI_TABLE_UPGRADE.md`](ACPI_TABLE_UPGRADE.md) explains the firmware table
  profiles, every AML payload, activation, and recovery controls.

The ebuild defines which patches apply and in what order. Use
`create-patched-kernel.sh` to prepare and inspect the matching source tree.
