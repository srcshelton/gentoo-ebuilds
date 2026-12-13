# CIX kernels for Radxa Orion O6 and O6N

`sys-kernel/cix-sources` provides downstream Linux kernels for the CIX Sky1
SoC used by the [Radxa Orion O6](https://docs.radxa.com/en/orion/o6) and
[O6N](https://docs.radxa.com/en/orion/o6n). Each kernel combines an upstream
Linux release, a pinned [Gentoo genpatches](https://dev.gentoo.org/~alicef/genpatches/)
set, selected CIX changes, and maintained board-support patches from this
repository.

The package is intended for users and developers who want a current Linux
kernel with integrated O6/O6N platform support. It is not an official Gentoo,
Debian, Ubuntu, Radxa, or CIX kernel.

> **Warning:** Select the package matching the board and firmware family, and
> keep a known-good kernel installed and available in the boot menu.

## Maintained kernels

| Kernel | Gentoo package | Gentoo patch set | CIX source |
| --- | --- | --- | --- |
| [Linux 6.18.67](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tag/?h=v6.18.67) | `cix-sources-6.18.67` | `6.18-76` base and extras | [`cix-linux-main` at `3d5f823`](https://github.com/cixtech/cix-linux-main/commit/3d5f8237c5a84629efb55c2c103806c00f94f161) |
| [Linux 7.3.8](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tag/?h=v7.3.8) | `cix-sources-7.3.8` | `7.3-10` base, extras, and experimental | [`cix-linux-main` at `3d5f823`](https://github.com/cixtech/cix-linux-main/commit/3d5f8237c5a84629efb55c2c103806c00f94f161) |

The `6.18.66-r1` and `7.3.7-r1` ebuilds retain the prior qualification inputs.
Linux 7.2.15 remains a frozen recovery reference. Its ebuild and published
packages retain the original CIX `bc078a3` pin for `patches-7.1`. CIX retired
that directory after its final `c50170a` snapshot. The freshness check reports
the gap against that snapshot, and release CI builds Linux 6.18 and 7.3.

Each ebuild is the authority for its exact patch order. The Linux 6.18-only
PCIe and pinctrl files listed below backport support already present in Linux
7.x; their absence from a 7.x stack does not mean that the feature was removed.

## Choosing a pre-built package

The [CIX kernel Debian package workflow](../../../.github/workflows/cix-kernel-debs.yml)
builds 16 official variants across Linux 6.18 and 7.3. The integration
qualification push adds two O6 firmware 1.2, 64 KiB SSDT-only variants. The
assembled `cix-kernel-debs` artifact contains 36 Debian packages on a
normal build and 40 on the qualification push. Each variant has an image and
flavour-specific headers. Each kernel also has common headers and a
`linux-libc-dev` package. The `cix-kernel-build-*` artifacts are
intermediate inputs to assembly, not the final installation bundle. After a
successful assembled upload on a trusted run, GitHub removes those intermediate
artifacts. They remain available for diagnosis if assembly fails, and on fork
pull requests where the token cannot delete artifacts.

Package filenames follow Debian's `<package>_<version>_<architecture>.deb`
convention, for example:

```text
linux-image-6.18.67-cix-o6-acpi-fw1.2-arm64_6.18.67-1_arm64.deb
linux-headers-6.18.67-cix-o6-acpi-fw1.2-arm64_6.18.67-1_arm64.deb
linux-headers-6.18.67-cix-common_6.18.67-1_arm64.deb
linux-libc-dev_6.18.67-1_arm64.deb
```

Linux 6.18 uses the Ubuntu 6.17 configuration seed. Linux 7.3 uses the
Ubuntu 7.0 seed also retained for Linux 7.2 recovery.

The 64 KiB flavour ends in `arm64-64k`. Gentoo's absent revision or `-r0`
maps to Debian revision `-1`; `-r1` maps to `-2`, and so on. The `acpi`
component signals that these images require an ACPI-configured board.

Per-run Actions artifacts are retained for seven days. A maintainer may also
publish selected outputs through the repository's
[Releases page](https://github.com/srcshelton/gentoo-ebuilds/releases).

Choose every component deliberately:

| Component | Choices | Meaning |
| --- | --- | --- |
| Board | `o6`, `o6n` | Must match the physical board. |
| Firmware | `fw1.2`, `fw1.3` | `fw1.2` targets stock Radxa 1.2.4. `fw1.3` targets stock Radxa 1.3.2. See the ACPI guide for the firmware settings required by full profiles and custom firmware considerations. |
| Configuration | `arm64`, `arm64-64k` | Ubuntu-derived arm64 configuration with 4 KiB or 64 KiB pages, seeded from `generic` and `generic-64k` respectively. Use `arm64` unless a 64 KiB kernel is specifically required. |
| Kernel | `6.18.67`, `7.3.8` | The maintained Linux version. |

GitHub-built images embed the full ACPI upgrade for O6 and O6N firmware
1.2 and O6 firmware 1.3. O6N firmware 1.3 uses SSDT-only. Local builds can
select SSDT-only for any supported stock board and firmware family. See
[`ACPI_TABLE_UPGRADE.md`](ACPI_TABLE_UPGRADE.md) for the firmware-dependent
values in full replacements and recovery options.

These packages are ACPI-only: the packaging step removes board DTBs. They also
do not contain accelerator userspace, model, tuning, or firmware files. The
workflow does not sign the kernel, so firmware enforcing image signatures may
refuse to boot it.

### Installing on Debian or Ubuntu

Use the distribution’s ordinary installation and boot procedure. Review
[Orion HiFi5 memory ownership](ACPI_TABLE_UPGRADE.md#orion-hifi5-memory-ownership)
for the conditions that enable the DSP consumers.

Select one image matching the board, firmware family, page size and kernel
version. This example installs an O6 firmware-1.3 kernel with 4 KiB pages:

```sh
sudo apt install ./linux-image-6.18.67-cix-o6-acpi-fw1.3-arm64_6.18.67-1_arm64.deb
```

For external modules, also install the matching flavour headers and their
common package, whose dependency is pinned to the exact package version:

```sh
sudo apt install ./linux-headers-6.18.67-cix-common_6.18.67-1_arm64.deb \
  ./linux-headers-6.18.67-cix-o6-acpi-fw1.3-arm64_6.18.67-1_arm64.deb
```

Do not use a wildcard that installs every board and firmware variant. The
common package stores identical header files and build tools once; each
flavour retains its configuration, generated headers, module symbol versions,
and `/lib/modules/<kernel-release>/build` link. Assembly verifies that combining
them preserves the original effective headers payload.

The workflow compares the installed userspace-header payloads across all eight
variants of each kernel, ignoring archive timestamps and documentation. It
publishes one `linux-libc-dev` only if they agree. See `package-sharing.json`
in the assembled artifact for the sharing counts.

Do not install a `linux-libc-dev` package from the artifact merely to test the
kernel; it changes the system-wide userspace headers. Keep the distribution
kernel installed, confirm that the bootloader has entries for both kernels,
and select the CIX kernel for the first boot.

After booting, confirm the selected image and ACPI payload:

```sh
uname -a
cat /proc/cmdline
sudo dmesg | grep -Ei 'CIX|Orion|Table Upgrade|ACPI:.*(upgrade|override)'
```

## Building on Gentoo

Keep the installed Gentoo userspace headers provider when changing kernels.
External kernel modules use the configured build tree for the target kernel.
For a userspace program that needs the CIX SOF topology token definitions,
7.3.8 exports the same 16 constants as `cix-headers-7.1-r1`. Use
`make ARCH=arm64 headers_install INSTALL_HDR_PATH=/path/to/private-headers`
in the prepared 7.3.8 tree to obtain them for that build. This keeps the
system-wide headers in place.

The package installs a patched kernel source tree; it does not build or select
a kernel automatically. The default USE flags build all supported ACPI
payloads and make the O6/O6N configuration menus available:

```sh
emerge --ask sys-kernel/cix-sources
eselect kernel list
eselect kernel set <number>
```

With `/usr/src/linux` pointing at the selected source tree, configure and build
the kernel using the normal
[Gentoo process](https://wiki.gentoo.org/wiki/Handbook:ARM64/Installation/Kernel).
For an ACPI board, select the exact O6 or O6N profile and firmware family. The
helper in this repository can update an existing configuration, for example:

```sh
python3 /path/to/gentoo-ebuilds/sys-kernel/cix-sources/files/kconfig_update.py \
  --mode update \
  --kernel-tree /usr/src/linux \
  --board-profile o6-acpi \
  --hardware-profile full \
  --with-npu \
  --firmware 1.2 \
  --cix-patches yes \
  --acpi-table-upgrade dsdt \
  --apply \
  /usr/src/linux/.config
```

The hardware profiles set broad defaults: `server` selects the core headless
platform, storage, network, USB, power and thermal support; `desktop` adds GPU
and display; and `full` also adds VPU and ISP/camera support. Use
`--graphics-profile` to select `none`, display, GPU, desktop, media, or all of
those driver groups independently. Use `--audio-profile` to select none,
analog HDA, display audio, or every audio path supported by the board. Its
default `auto` mode enables supported physical audio paths, omitting display
audio when the resolved graphics profile has no display pipeline. An explicit
display-audio request also enables that pipeline.

The NPU remains an explicit `--with-npu` choice. An internal
eDP panel is separately enabled with `--with-edp`; `--with-touchscreen` adds
that eDP support and the upstream
[Goodix I2C driver](https://github.com/torvalds/linux/blob/v7.1/drivers/input/touchscreen/goodix.c).
The published ACPI kernel packages include the eDP PWM and backlight
drivers. On O6 firmware 1.2 the DP2 device depends on the eDP panel,
which depends on the backlight. These drivers are needed to complete
that probe chain even with an external display.
The current ACPI profiles do not
enumerate the O6 touch controller, and O6N does not expose the same panel
wiring, so this option prepares driver support rather than creating a missing
firmware device. HiFi5 support remains an explicit choice through
`--enable-hifi5-dsp {xaf,sof}`. XAF provides the CIX Audio SDK offload
interface; SOF provides the standard Linux SOF/ALSA interface but is limited on
O6 to a no-codec processing topology. SOF needs compatible firmware (the `sof` USE flag), an owned memory
region, and the `txdb` and `rxdb` doorbell resources. The maintained full
DSDT describes these doorbells. Equivalent native or user-supplied ACPI
can provide them as well.

The ACPI platform profile also makes the upstream GPIO Aggregator available.
It remains inactive until userspace creates an allow-listed virtual gpiochip;
the kernel package does not expose every internal Sky1 GPIO to unprivileged
users. Header pins which overlap enabled I2C, PWM, UART, SPI, audio, camera, or
touchscreen functions must not be included in such an allow-list. The profile
enables the current GPIO character-device ABI used by libgpiod; it does not
enable the deprecated `GPIO_CDEV_V1` compatibility ABI.

Use `o6n-acpi` for O6N. O6N firmware 1.3 supports only
`--acpi-table-upgrade ssdt`. The ACPI guide explains the associated USE flags,
kernel options, installed source lists, and recovery controls.

The helper does not force `CONFIG_MEDIA_SUPPORT_FILTER`. That symbol controls
which media categories Kconfig shows; it does not itself select a driver, but
upstream defaults it on when `EXPERT` is disabled and in turn defaults
`MEDIA_SUBDRV_AUTOSELECT` on. The latter may select ancillary sensor, tuner,
I2C, SPI, or frontend drivers for enabled media devices. The `full` O6/O6N
hardware profile instead selects the CIX media-controller, ISP, camera, and
MVX options it actually requires, while preserving an explicit user choice
for the filter.
It also leaves distribution and userspace policy such as `CONFIG_CGROUPS` and
`CONFIG_MEMCG` to the kernel builder; neither option is a hardware requirement.

## Diagnostic builds

To add lightweight PM, thermal, cpufreq, IOMMU debugfs, event-tracing, and SOF
suspend-safe debugfs-cache facilities for troubleshooting, pass
`--enable-runtime-qualification` to `kconfig_update.py`. This is independent
of the much heavier `--enable-kernel-memory-debug` profile. Without
`--enable-runtime-qualification`, the helper explicitly disables the same
debug and instrumentation symbols to produce a performance-oriented production
configuration; omitting the option is therefore not a preserve-existing-state
operation. Within SOF, the profile enables only the suspend-safe debugfs cache
and firmware trace; verbose IPC, retained DSP context, stress and injection
facilities remain disabled. The SOF diagnostics are effective only when SOF is
selected; the profile opens their upstream developer/debug Kconfig gates but
preserves an end-user's independent `CONFIG_EXPERT` and
`CONFIG_DEBUG_KERNEL` choices when the profile is later disabled. The retained
Kconfig policy makes those choices independent: `CONFIG_EXPERT` still suggests
the historical debug default, but it no longer overrides an explicit
`CONFIG_DEBUG_KERNEL=n` choice.
`--enable-fault-injection` separately enables the kernel's page- and
slab-allocation failure controls. It does not inject a failure by itself; a
maintainer must arm the debugfs controls for a bounded test. Do not use it in a
normal end-user build. `--enable-kernel-memory-debug` follows the same switch
behavior for its larger memory-corruption profile. When diagnostic profiles
are combined, shared requirements remain enabled until every profile that
needs them is omitted. The same Kconfig policy exposes `CONFIG_SLUB_DEBUG`
independently of `CONFIG_EXPERT`, allowing the helper to disable its support
code for a normal production profile. On an unpatched source tree where that
choice remains hidden, the helper preserves Kconfig's default unless expert
controls are already enabled.

## Included changes

The table below names every non-Gentoo patch identity included by the default
maintained configurations. “All” means Linux 6.18.67 and 7.3.8.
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
| 6.18.67 | `1000_linux-6.18.1.patch` through `1066_linux-6.18.67.patch` | `1510_fs-enable-link-security-restrictions-by-default.patch`<br>`1700_sparc-address-warray-bound-warnings.patch`<br>`1710_x86-cpu-amd-avoid-printing-reset-reasons-on-Xen-domU.patch`<br>`1730_parisc-Disable-prctl.patch`<br>`2901_permit-menuconfig-sorting.patch`<br>`2920_sign-file-patch-for-libressl.patch`<br>`2990_libbpf-v2-workaround-Wmaybe-uninitialized-false-pos.patch`<br>`2991_libbpf_add_WERROR_option.patch`<br>`3000_Support-printing-firmware-info.patch`<br>`4567_distro-Gentoo-Kconfig.patch` | Updates Linux 6.18.0 to 6.18.67 and applies the pinned Gentoo defaults and compatibility fixes. The updated Gentoo Kconfig patch makes the former local ARM64 dependency workaround unnecessary. |
| 7.2.15 | `1000_linux-7.2.1.patch` through `1006_linux-7.2.15.patch` | `1510_fs-enable-link-security-restrictions-by-default.patch`<br>`1700_sparc-address-warray-bound-warnings.patch`<br>`1710_x86-tools-vdso2c.patch`<br>`1730_parisc-Disable-prctl.patch`<br>`2000_BT-Check-key-sizes-only-if-Secure-Simple-Pairing-enabled.patch`<br>`2400_mt7921_fix-arr-indx-oob-in-mt7921-load-clc.patch`<br>`2901_permit-menuconfig-sorting.patch`<br>`2902_Replace-CONST-CAST-with-const-cast.patch`<br>`2990_libbpf-v2-workaround-Wmaybe-uninitialized-false-pos.patch`<br>`2991_libbpf_add_WERROR_option.patch`<br>`3000_Support-printing-firmware-info.patch`<br>`4567_distro-Gentoo-Kconfig.patch` | Updates Linux 7.2.0 to 7.2.15 and applies the pinned Gentoo security, build, and configuration fixes. |
| 7.3.8 | `1000_linux-7.3.1.patch` through `1007_linux-7.3.8.patch` | `1510_fs-enable-link-security-restrictions-by-default.patch`<br>`1700_sparc-address-warray-bound-warnings.patch`<br>`1710_x86-tools-vdso2c.patch`<br>`1715_x86-cpu-amd-avoid-printing-reset-reasons-on-Xen-domU.patch`<br>`1730_parisc-Disable-prctl.patch`<br>`2400_mt7921_fix-arr-indx-oob-in-mt7921-load-clc.patch`<br>`2901_permit-menuconfig-sorting.patch`<br>`2902_Replace-CONST-CAST-with-const-cast.patch`<br>`2990_libbpf-v2-workaround-Wmaybe-uninitialized-false-pos.patch`<br>`2991_libbpf_add_WERROR_option.patch`<br>`3000_Support-printing-firmware-info.patch`<br>`4567_distro-Gentoo-Kconfig.patch` | Updates Linux 7.3.0 to 7.3.8 and applies the pinned Gentoo defaults and compatibility fixes. |

| Subsystem | Patch files | Lines | What this provides |
| --- | --- | --- | --- |
| ACPI mailbox and SCMI | `0001-mailbox-cix-add-audited-acpi-support.patch`<br>`0002-acpi-cix-resolve-legacy-graph-references.patch`<br>`0003-firmware-arm-scmi-add-audited-acpi-support.patch`<br>`vendor:0058-firmware-arm_scmi-mailbox-set-max_rx_timeout_ms-to-3.patch`<br>`vendor:2003-firmware-arm_scmi-add-backward-complibility-to-old-f.patch`<br>`vendor:2004-acpi-add-backward-complibility-to-old-firmware-with-.patch`<br>`30030-scmi-demote-unsupported-fastchannel-fallback.patch`<br>`30130-acpi-scope-cix-scmi-sta-quirk.patch`<br>`30195-firmware-arm-scmi-use-rational-perf-frequency-conversion.patch` | All | Makes firmware-managed clocks, sensors, performance domains, and media graph links work through ACPI; confines compatibility for released CIX graph tuples to the ACPI graph path; fixes ownership and errors; retains narrow old-firmware compatibility; and preserves accurate performance/frequency conversion. |
| Clocks and resets | `0004-clk-scmi-add-audited-acpi-publication.patch`<br>`0005-clk-cix-add-audited-sky1-support.patch`<br>`0006-reset-cix-add-audited-sky1-support.patch`<br>`0018-clk-clkdev-increase-clkdev-MAX_CON_ID-from-16-to-32.patch`<br>`0018-clk-clkdev-accept-long-identifiers.patch`<br>`linux-clk-composite-export-devm-pdata-helper.patch` | Core files: all. Composite-helper backport: 6.18 and 7.2. The `0018` variants cover 6.18 and 7.x. | Publishes SCMI clocks to ACPI consumers and supplies the Sky1 clock and reset controllers, including longer firmware clock names. The accepted upstream composite-clock export lets the audio clock controller remain modular. Retryable clock-provider deferral is handled without a false invalid-CLKT error, overlapping reset/syscon resources are matched by exact CIX provider identity rather than address alone, and intentionally overlapping child register windows are mapped without claiming exclusive ownership. |
| CIX mailbox startup | `30216-mailbox-cix-skip-shutdown-after-failed-startup.patch` | 6.18.66 and 6.18.67 | Only a successfully started channel can mask or release its IRQ. |
| Critical Sky1 ACPI clocks | `30131-clk-scmi-protect-sky1-critical-roots.patch` | 6.18.65 onward, 7.2.15 and 7.3 | Takes a provider-owned CCF reference for the matching CPU and PCIe fabric clocks when CCF has no parent to unwind. Firmware ancestry remains unverified. The unused-clock policy covers the full Sky1 ACPI provider and remains the fallback when firmware owns gate control and denies the state query or lacks support for it. |
| ACPI resources and power domains | `0007-soc-cix-harden-acpi-resource-lookup-driver.patch`<br>`0008-pmdomain-add-audited-acpi-scmi-support.patch`<br>`30196-power-opp-accept-acpi-only-configurations.patch`<br>`30200-pmdomain-read-provider-performance-state.patch`<br>`40042-platform-acpi-resolve-named-irq-resources.patch` | All | Lets ACPI devices resolve clock/reset dependencies, named interrupts, and SCMI power/performance domains safely. An attached consumer now holds the modular SCMI performance provider until it detaches, so unloading the provider cannot invalidate live NPU, GPU, VPU, or bus-domain callbacks. ACPI-only OPP consumers no longer report the expected absence of Device Tree interconnect paths as an error; DT-enabled kernels still report real lookup failures. The GPU's current frequency is derived from the performance level actually reported by SCMI firmware and its advertised OPP table, rather than a clock cache which is not updated by performance-domain requests. |
| Bus performance domains | `30200-pmdomain-read-provider-performance-state.patch`<br>`40056-soc-cix-add-safe-bus-performance-domain-driver.patch` | All | Exposes the CI-700 and multimedia-fabric SCMI performance domains supplied by the matching ACPI table-upgrade profile. The driver validates every advertised frequency/SCMI-level pair and provides a standard devfreq interface. Its default userspace governor preserves the firmware-selected state until a frequency is requested; configured performance or powersave governors can select the validated maximum or minimum. The first policy request captures the actual provider state, each asynchronous firmware transition is read back with a bounded wait, and module removal restores the captured state. Automatic load scaling is unavailable because these domains do not expose a utilization counter. |
| ACPI table-upgrade controls | `30125-acpi-table-upgrade-add-disable-and-exclude-options.patch` | All | Adds recovery and diagnostic options to disable all table upgrades or skip individual AML files, and logs ACPI header identities without cosmetic left-padding. |
| Orion full ACPI admission | `30124-acpi-check-orion-native-full-profile-tables.patch` and `30126-acpi-wire-orion-full-upgrade-guard.patch` | 6.18.66 onward and 7.3 | Checks the native table set and EFI ACPI NVS descriptor before the full built-in upgrade on O6 1.2, O6 1.3 and O6N 1.2. A failed check keeps the native ACPI table set. |
| Orion xHCI overlay admission | `30126a-acpi-guard-orion-xhci-overlay.patch` | 6.18.67 and 7.3.8 | Requires the verified built-in full-profile executable AML and its selected replacement DSDT before installing the optional xHCI overlay. |
| Orion firmware ACPI veto | `30126b-acpi-honor-orion-firmware-veto.patch` | 6.18.67 and 7.3.8 | Skips the packaged built-in ACPI tables when firmware publishes the Orion veto GUID. |
| Orion supplemental ACPI admission | `30126c-acpi-check-orion-supplemental-native-namespace.patch` and `30126d-acpi-wire-orion-supplemental-admission.patch` | 6.18.67 and 7.3.8 | Checks the native DSDT, board SSDT and CPU SSDT before automatically loading the packaged supplemental profile. An unrecognized combination keeps native ACPI. |
| ACPI-only arm64 boot | `10000-arm64-stub-fdt.patch`<br>`10010-arm64-stub-fdt-enable-kexec-file.patch` | All | Supports ACPI boot with the minimal EFI flattened-tree handoff while retaining file-based kexec. |
| Build compatibility | `10020-lld-timer-of-table-end-warning.patch`<br>`10050-bpf-gate-struct-ops-on-kallsyms.patch`<br>`10070-kconfig-separate-expert-and-debug-policy.patch` | All | Removes an ACPI-only linker warning, fixes configuration-dependent BPF build failures, and exposes BPF struct-ops providers only when their BTF and kallsyms requirements are present. `10070` lets expert configuration controls, generic kernel debugging, and SLUB debugging be selected independently. Ordinary BPF and non-struct-ops networking remain available without kallsyms. |
| Bridge-netfilter advisory | `50030-net-bridge-warn-for-missing-netfilter-on-first-device.patch` | All | Defers the modular bridge-netfilter advisory until the first bridge netdevice is registered and emits it once only when `br_netfilter` has not registered its hook. Loading `br_netfilter` no longer produces a warning while its required `bridge` dependency is inserted first. |
| CPU frequency and topology | `20050-topology-has-missing-cpufreq-ref.patch`<br>`20060-acpi-processor-clarify-ignore-ppc-module-parameter.patch`<br>`20065-cacheinfo-share-global-firmware-ids-across-levels.patch` | All | Gives the scheduler a valid ACPI/CPPC frequency reference and clarifies the `_PPC` override control. `20065` lets Linux recognise one physical cache from its globally unique ACPI PPTT Cache ID even when heterogeneous CPUs reach it at different relative levels; on Sky1 this makes the 12 MiB Hayden/DSU cache's system-wide sharing visible instead of splitting the A720 and A520 CPU maps. Linux 7.2 also assign that cache a deterministic highest relative level so the MPAM table can reference it without depending on CPU enumeration order. The sharing correction changes cache reporting rather than cache allocation or scheduling policy; allocation changes only when the end user enables arm64 MPAM. |
| MPAM resource control | `20070-resctrl-mpam-expose-proportional-bandwidth.patch` | 7.2 and 7.3 | Adds an explicit `mbw_prop` mount option to Linux's [arm64 MPAM](https://docs.kernel.org/arch/arm64/mpam.html) [resctrl interface](https://docs.kernel.org/filesystems/resctrl.html) for the DSU-120's work-conserving proportional-bandwidth control. The `MB_PROP` schema exposes the hardware's raw stride-minus-one values from 0 to 63; an ordinary resctrl mount remains unchanged. Non-zero values lower a group's relative bandwidth share under contention and produce a one-time warning because their performance effect is workload-dependent. |
| Thermal and cooling | `vendor:0042-thermal-set-thermal_zone-type-from-firmware-in-acpi_.patch`<br>`0060-acpi-thermal-bind-devfreq-cooling-devices-safely.patch`<br>`30090-scmi-hwmon-do-not-use-of-thermal-zones-on-acpi.patch`<br>`30127-acpi-thermal-filter-orion-o6-ectz-zero-readings.patch`<br>`30128-acpi-thermal-retain-downstream-improvements.patch`<br>`30129-thermal-cix-add-safe-ipa-support.patch` | All; `30127` also covers `TZN0` and `TZN1` on 7.2 and 7.3 | Names thermal zones, retains SCMI sensors, rejects bogus EC readings, binds devfreq cooling safely, and supplies corrected CIX power allocation with a bounded standard-ACPI fallback. Linux 7.2 also retries the all-ones `_TMP` failure returned transiently by `TZN0` and `TZN1`, retains a recent valid sample during a short outage, and reports a persistent invalid value as unavailable. Missing optional CIX power metadata is reported at informational level; malformed metadata remains a warning. |
| EFI RTC alarm | `linux-rtc-efi-restore-verified-wakeup-alarm.patch` | All | Restores the standard RTC wake-alarm interface only when firmware both advertises and successfully answers its EFI wakeup-time service. O6/O6N alarms are exposed with the HYM8563's minute resolution while the I2C device remains under firmware ownership. This prepares userspace alarm handling; successful system wake still requires working platform suspend/resume firmware. |
| Wake interrupts, DMA, and GPIO | `0012-irqchip-cix-sky1-pdc-add-audited-wake-domain.patch`<br>`0016-dma-arm-dma350-add-audited-cix-support.patch`<br>`0017-gpio-cadence-add-audited-cix-sky1-support.patch`<br>`40055-gpio-pinctrl-enforce-sky1-pad-ownership.patch` | All | Adds the Sky1 wake controller, DMA350 operation, and ACPI-aware Cadence GPIO needed by board peripherals and suspend/resume. The sparse ACPI GPIO-to-pad map makes GPIO requests participate in pinctrl ownership, restores firmware bypass state on release, and prevents a GPIO consumer from silently stealing a pad claimed by a peripheral. DMA1 accepts the native-firmware compatibility map or the standard table-upgrade `_DMA` range and fails safely rather than transferring through an unspecified address window. |
| Pinctrl | `vendor:00481-pinctrl-cix-Add-pin-controller-support-for-sky1.patch`<br>`vendor:00482-pinctrl-cix-sky1-Provide-pin-control-dummy-states.patch`<br>`vendor:00483-pinctrl-cix-Fix-obscure-dependency.patch`<br>`vendor:00484-pinctrl-cix-sky1-Unexport-sky1_pinctrl_pm_ops.patch`<br>`0048-pinctrl-sky1-add-audited-acpi-support.patch`<br>`40052-pinctrl-sky1-validate-o6-camera-mclk-duplication.patch`<br>`40055-gpio-pinctrl-enforce-sky1-pad-ownership.patch` | `00481`-`00484`: 6.18 only; remainder: all | Provides Sky1 pin multiplexing and ACPI integration, including compatibility with the USB VBUS group names in released stock Radxa tables and strict exclusion between peripheral and GPIO ownership. Corrected table-upgrade profiles publish dedicated VBUS GPIO groups instead. A narrow compatibility patch removes pin 65 from the second camera group only when both groups contain the exact known O6/O6N MCLK tuple; unexpected firmware still fails visibly. The four 6.18 files backport prerequisites already present in 7.x. |
| ACPI pin configuration | `40053-pinctrl-acpi-own-deferred-config-pathnames.patch` | 6.18.67 and 7.3.8 | Keeps the controller pathname available while converting deferred PinConfig and PinGroupConfig resources into pinctrl maps. |
| I2C and SPI | `0019-i2c-cadence-add-audited-acpi-support.patch`<br>`50130-spi-cadence-add-audited-cix-acpi-support.patch` | All | Enables the Cadence I2C and classic SPI controllers from ACPI with validated firmware limits and correct clock/reset deferral. Linux 6.18 also exposes its new Sky1 16- and 32-bit classic-SPI transfers to the ACPI-described controller rather than only to the DT compatible. |
| USB and Type-C | `0024-phy-cix-add-audited-usbdp-combo-phy.patch`<br>`0025-usb-cdns3-add-audited-sky1-platform-support.patch`<br>`0026-usb-typec-rts5453-add-audited-driver.patch`<br>`0027-soc-cix-arbitrate-acpi-usb-models.patch`<br>`0029-usb-cdns3-propagate-role-pm-errors.patch`<br>`60010-usb-cdns3-sky1-declare-phy-dependency.patch` | Core files: all; `0029`: 6.18, with its change included in `0025` on 7.2 and 7.3 | Adds the CIXH2033 USB/DisplayPort combo PHY, Sky1 Cadence USB wrapper, and RTS5453 Type-C controller; gives each of the two O6 port functions of one RTS5453H its own handler on their shared interrupt line; selects safely between duplicate firmware models; and reports role/PM failures. The wrapper selects its required USB/DP PHY and asks the module loader to load that provider first. RTS5453 cable orientation is passed through the Type-C switch to the CIXH2033 PHY; the fixed-host exception only avoids requiring an unused OTG role switch. The unrelated vendor PCIe, USB2, and USB3 PHY implementations remain excluded. Reorientation while the PHY is active is rejected; disconnect and reconnect the cable to change orientation. |
| PWM and backlight | `vendor:0028-pwm-add-pwm-support-for-CIX-SoC.patch`<br>`0044-pwm-sky1-harden-lifecycle-and-state-validation.patch`<br>`0067-backlight-pwm-add-safe-firmware-node-support.patch` | All | Supplies the CIX PWM controller and firmware-described display backlight with corrected clock lifetime and state validation. |
| PCIe and IOMMU | `vendor:00301-PCI-cadence-Add-module-support-for-platform-controll.patch`<br>`vendor:00302-PCI-cadence-Split-PCIe-controller-header-file.patch`<br>`vendor:00303-PCI-cadence-Move-PCIe-RP-common-functions-to-a-separ.patch`<br>`vendor:00304-PCI-cadence-Add-support-for-High-Perf-Architecture-H.patch`<br>`vendor:00305-PCI-sky1-Add-PCIe-host-support-for-CIX-Sky1.patch`<br>`00307-pci-sky1-fix-ecam-cleanup-on-probe-failure.patch`<br>`40046-acpi-demote-cix-sky1-ecam-duplicate-reservations.patch`<br>`40070-soc-cix-arbitrate-acpi-pcie-models.patch`<br>`40093-pci-cix-enable-root-port-io-window-assignment.patch`<br>`80070-pci-disable-aspm-for-sky1-smmu-faulting-endpoints.patch` | Listed `00301`-`00305` and `00307`: 6.18 only; remainder: all | Provides the Sky1 PCIe host where it is not yet upstream, avoids duplicate ACPI roots, enables endpoint I/O windows, and applies narrow endpoint ASPM compatibility where required. `40046` demotes only the exact CIX PNP0C02 ranges after verifying that their conflict is the already-owned PCI ECAM resource; native and replacement DSDTs retain those reservations so the windows remain represented in the ACPI namespace. |
| Linlon display and DisplayPort | `vendor:00100-drm-add-cix-linlon-dp-driver.patch`<br>`00101-drm-linlondp-merge-updates-from-26q2.patch`<br>`vendor:00102-drm-widen-plane-mask-to-64-bits.patch`<br>`vendor:0043-DPTSW-19618-linlon-dp-Set-AFBC-32x8-to-the-highest-p.patch`<br>`vendor:1001-linlondp-fix-build-of-debugfs.patch`<br>`vendor:1002-linlondp-add-missing-headers.patch`<br>`vendor:1003-linlondp-add-api-fix-up-to-6.18.patch`<br>`vendor:1004-linlondp-disable-enable_render-by-default.patch`<br>`vendor:1005-linlondp-set-DRM_FBDEV_DMA_DRIVER_OPS-for-linlondp-kms-driver.patch`<br>`vendor:1006-drm-panel-add-fwnode_drm_find_panel.patch`<br>`vendor:1007-fix-26q2-linlondp-for-mainline.patch`<br>`vendor:1008-linlondp-add-api-fix-up-to-v7.1.patch`<br>`1009-drm-cix-fix-build-warnings.patch`<br>`70020-drm-cix-gate-virtual-encoder-build.patch`<br>`70030-drm-cix-dptx-make-extra-stream-clocks-optional.patch`<br>`70080-drm-cix-remove-unused-dptx-cadence-phy-kconfig.patch`<br>`70105-drm-cix-linlon-dp-tighten-private-include-flags.patch`<br>`70120-drm-cix-demote-internal-tbu-noop-logs.patch`<br>`70130-drm-cix-retain-safe-display-improvements.patch`<br>`70135-drm-cix-remove-unsafe-engineering-interfaces.patch`<br>`70140-drm-cix-fix-gcc15-clang21-w1-findings.patch`<br>`70150-drm-support-up-to-64-planes.patch`<br>`70160-drm-cix-dptx-fix-audio-eld-and-shutdown.patch`<br>`70195-drm-cix-dptx-fix-mst-lock-leaks.patch`<br>`70196-drm-cix-wait-for-acpi-dpu-components.patch` | Core files and `70140`: all. `1008`: 7.2 and 7.3. `1009` has a separate 7.3 variant. | Adds the CIX Linlon display and DP stack, AFBC, panel and fbdev support; adapts it to current kernels and firmware; removes unsafe engineering interfaces; and completes the CIX 64-plane mask conversion. DPTX supplies the sink's ELD to ALSA, programs the selected DisplayPort Audio InfoFrame, and restores it after link reconfiguration; shutdown always disables the audio block even after unplug. MST error paths release the topology lock before returning. ACPI Linlon clusters wait for every present, enabled DPU before registering KMS. Nested ACPI port/endpoint references are resolved by shared patch `0002`, and Linlon fails probe safely if firmware describes no pipeline component. When both the Trilin display and PWM backlight are modular, the display module asks the module loader to load `pwm_bl` first; device links and probe deferral remain the correctness mechanism. |
| Mali/Panthor GPU | `0011-drm-panthor-add-sky1-acpi-support.patch`<br>`70200-drm-panthor-declare-scmi-perf-softdep.patch`<br>`90210-drm-panthor-correct-sky1-acpi-dma-coherency.patch` | ACPI power and SCMI support on all lines. DMA correction on 6.18.66 onward and 7.3. | The Mali GPU uses its firmware-described ACPI PowerResource and SCMI performance provider. On matching CIXH5000 systems, the DMA layer performs CPU cache maintenance while Panthor selects ACE-Lite when the GPU supports it. |
| HDA and ASoC audio | `0013-sound-hda-cix-add-audited-sky1-support.patch`<br>`vendor:0022-sound-soc-add-cix-soc-support.patch`<br>`0071-DPTSW-26459-ALSA-hda-realtek-suppress-auto-mic-on-CI.patch`<br>`73050-sound-soc-cix-harden-audio-paths.patch`<br>`73060-sound-cix-declare-runtime-provider-dependencies.patch` | Core files: all; standalone `0071`: 6.18 only, with its change covered by `0013` on 7.2 and 7.3 | Provides the Sky1 HDA controller and CIX ASoC/HDMI-DP paths, applies the board microphone quirk, and hardens DMA, PM, probe, and teardown. Kconfig closes over the required Sky1 clock, reset and DMA providers, while modular consumers request those providers before loading. The generic sound card continues to rely on firmware-described device links for codec and display suppliers so non-display topologies are not forced to load the display stack. |
| HiFi5 XAF transport | `0009-remoteproc-cix-sky1-add-audited-hifi5-support.patch` | All | Adds an ACPI/DT remoteproc driver for `CIXH6000`, the guarded fixed 16 MiB `/dev/dma_heap/dsp` XAF heap, initialized DSP working memory, and mailbox-backed RPMsg notifications. The firmware ebuild installs CIX's [official XAF firmware package](https://archive.cixtech.com/debian/pool/main/c/cix-audio-dsp/cix-audio-dsp_2.0.0_arm64.deb). Loading the driver registers the remote processor but does not start it. The driver refuses to probe while any part of its fixed 34 MiB aperture remains System RAM. When the DSP support selects it, the built-in ownership hook automatically removes the complete aperture from allocatable RAM when necessary and is an informational no-op when firmware already reserves it; `cix_hifi5_legacy_reserve=0` disables this compatibility correction for diagnosis. On 64 KiB-page builds the general O6/O6N profile retains usable CMA capacity by selecting 128 MiB unless the user already chose a larger value. AP mappings follow CIX's write-combined contract, malformed firmware kicks are deferred safely from interrupt context, and fixed carveouts are recreated for every start. The transport does not itself provide an ALSA/SOF audio device. |
| Orion HiFi5 memory ownership | `90219-arm64-add-orion-o6-hifi5-ownership-policy.patch`, `90220-arm64-quarantine-orion-o6-legacy-hifi5-memory.patch`, `90221-arm64-preserve-orion-hifi5-aperture-compatibly.patch` | 6.18.67 and 7.3.8 | Verify the firmware reservation or legacy EFI claim before admitting HiFi5 consumers. A conflicting handoff disables affected DSP facilities while Linux continues booting. See the [memory ownership guidance](ACPI_TABLE_UPGRADE.md#orion-hifi5-memory-ownership). |
| HiFi5 SOF processing path | `0021-sound-soc-cix-sky1-add-audited-sof-support.patch`<br>`0023-sound-sof-clean-up-debugfs-lifetime.patch` | 7.2 and 7.3 | Provides a separate ACPI-native SOF IPC3 owner with transactional clocks, resets, mailbox channels, SRAM, and fixed coherent-pool ownership. The ALSA, SOF core, codec-free machine and CIX platform components may all be modules; only the small early-reservation and coherent-pool broker remains built in. XAF and SOF remain compile-time alternatives because both target `CIXH6000` and the same DSP aperture; packaging the selected stack as modules does not make runtime switching safe. The firmware ebuild's `sof` USE flag installs CIX's [official SOF image and passthrough topology](https://archive.cixtech.com/debian/pool/main/c/cix-audio-sof/cix-audio-sof_2.0.0_arm64.deb) and derives a codec-free topology using the matching [SOF 2.11.2 topology sources](https://github.com/thesofproject/sof/tree/v2.11.2/tools/topology/topology1). It also builds a duplex `HiFi5 Loopback` PCM which sends host playback through a SOF volume component and returns the processed samples through host capture without depending on the unwired ALC1019/ALC5682 codecs. The kernel support includes the CIX I2SSC/I2SMC topology ABI, the vendor-selected compressed-offload surface, the protocol's fixed 4 KiB host-page encoding on large-page kernels, and safe SOF debugfs lifetime. Physical codec routing and system suspend are separate boundaries. The driver checks the effective ACPI doorbell descriptions and memory ownership before SOF binds. |
| MVX VPU | `70990-media-cix-import-and-integrate-mvx-vpu-driver.patch`<br>`71050-cix-mvx-enable-jpeg-mjpeg-devices.patch`<br>`71060-cix-mvx-port-sky1p-reset-sequencing.patch`<br>`71070-cix-mvx-set-scmi-perf-state-for-devfreq.patch`<br>`71080-cix-mvx-uplift-selected-2026q2-fixes.patch`<br>`71090-cix-mvx-uplift-p1-7.0-v1.0.2-core-fixes.patch`<br>`71100-cix-mvx-uplift-p1-7.0-v1.0.2-session-api.patch`<br>`71110-cix-mvx-fix-source-quality.patch`<br>`71120-cix-mvx-harden-dma-firmware-lifetime-and-devfreq.patch`<br>`71130-cix-mvx-remove-unsafe-kernel-buffer-dump.patch`<br>`71150-cix-mvx-fix-single-planar-dmabuf-capture.patch`<br>`71160-cix-mvx-harden-fault-and-lifecycle-recovery.patch` | Core, JPEG/reset, `71070`, and hardening files: all; `71080`, `71090`, and `71100`: 7.2 and 7.3 | Provides video encode/decode and JPEG/MJPEG nodes, reset and devfreq integration, [newer public CIX fixes](https://github.com/cixtech/cix_opensource__vpu_driver/tree/p1_7.0_v1.0.2), and DMA, firmware, PM, and lifetime hardening. Devfreq changes the VPU SCMI performance domain and reports the provider-confirmed state instead of the runtime-gated APB clock. Policy selected while the VPU is runtime-suspended is queued through genpd and applied before the device resumes. A modular VPU requests its modular SCMI performance provider first, while provider-owned attachment references make unload ordering safe. Clock/reset probe deferral is preserved and reported at the appropriate level rather than as a permanent device error. `71150` preserves the descriptor and compacts firmware output that starts at a non-zero offset so the single-planar DMA-BUF encoder ABI can return a usable bitstream. `71160` rejects malformed host and firmware buffer ranges and guarantees cleanup of partial streams, asynchronous firmware failures and failed MMU allocations. The retained `71140` RRC-DQP artifact is not applied because the matched [official CIX Multimedia SDK](https://developer.cixtech.com/) exposes no consumer for its private ABI. |
| MVX firmware text mapping | `71175-cix-mvx-map-only-firmware-text-pages.patch` | 6.18.67 | Map only the declared 4 KiB firmware text pages. On 64 KiB hosts this leaves the following BSS pages available for their own mappings. Linux 7.3 already includes this bound. |
| ArmChina NPU | `71500-misc-armchina-npu-import-sky1-driver.patch`<br>`71510-misc-armchina-npu-harden-raw-register-io.patch`<br>`71520-misc-armchina-npu-restrict-to-cix-sky1-v3.patch`<br>`71530-misc-armchina-npu-harden-ownership-and-domains.patch`<br>`71540-misc-armchina-npu-add-scmi-opp-devfreq.patch`<br>`71550-misc-armchina-npu-balance-runtime-pm.patch`<br>`71560-misc-armchina-npu-harden-userspace-abi-and-dma.patch`<br>`71570-misc-armchina-npu-harden-fault-teardown-and-source-quality.patch`<br>`71580-misc-armchina-npu-link-devfreq-providers.patch`<br>`71590-misc-armchina-npu-use-scmi-performance-states.patch`<br>`71600-misc-armchina-npu-add-version-matched-r2p0-backend.patch`<br>`71610-misc-armchina-npu-harden-descriptor-and-global-controls.patch`<br>`71620-misc-armchina-npu-fix-noncoherent-acpi-dma.patch`<br>`71630-misc-armchina-npu-limit-support-to-sky1-v3.patch`<br>`71640-misc-armchina-npu-restore-v3-iova-arenas.patch`<br>`71650-misc-armchina-npu-bind-owned-dma-bufs.patch`<br>`71660-misc-armchina-npu-bound-v3-coredump-lifecycle.patch`<br>`71670-misc-armchina-npu-bind-page-backed-dma-bufs.patch`<br>`71680-misc-armchina-npu-import-fragmented-dma-bufs.patch`<br>`71690-misc-armchina-npu-share-client-lifetime.patch`<br>`71695-misc-armchina-npu-annotate-locking-guards.patch` | Core series: all; `71695`: 7.2 and 7.3 | Provides two separately selectable modules for the O6/O6N Sky1 V3 NPU, based on CIX's public [R2P1/P1](https://github.com/cixtech/cix_opensource__npu_driver/tree/p1_v2.0.0) and [R2P0](https://github.com/cixtech/cix_opensource__npu_driver/commit/3423c0463886d32bf3e0c55bf8528adcc9589c96) sources: the default R2P1 backend (`armchina_npu`) and an explicit-load, version-matched R2P0 backend (`armchina_npu_r2p0`). Both expose `/dev/aipu`. Follow [Switching NPU drivers](#switching-npu-drivers) before loading the alternate module. The series adds devfreq plus ownership, DMA, PM, fault and teardown hardening; validates the documented V3 descriptor envelope; and supports manager-5/V3 allocation modes 1--3, transactional REBIND, BIND for driver-owned and page-backed System-RAM exporters, fragmented imported DMA-BUFs through an owned device-visible IOVA, and bounded coredump recovery. The 7.2 annotation patch documents the shared lock guard for compiler context analysis without changing the runtime locking contract. DMA-only and peer-to-peer exporters remain unsupported for BIND. The retired numeric mode 4 has no O6/O6N consumer and is not implemented. The four-ASID allocator is enabled by default; the read-only `v3_asid_arenas=N` module parameter selects the safe single-ASID path at load time for recovery or diagnosis. |
| DDR low-power platform policy, ISP, and camera | `72000-media-cix-import-armcb-isp-driver.patch`<br>`72010-media-cix-harden-armcb-isp-platform-subdevices.patch`<br>`72015-media-cix-harden-armcb-isp-v4l2-streaming.patch`<br>`72020-media-cix-harden-armcb-isp-dma-legacy-abi.patch`<br>`72022-media-cix-handle-subdevice-probe-deferral.patch`<br>`72025-media-cix-coordinate-ddr-low-power-with-isp.patch` | Core series: all; `72022`: 7.2 and 7.3 | `72025` provides a general Sky1 DDR low-power policy service, independently of whether the ISP is enabled. It exposes `firmware` and `performance` policies through `/sys/firmware/cix/ddr_low_power/policy`; the read-only `effective_policy` shows when a platform consumer temporarily requires performance. The board configuration helper selects the service as an O6/O6N platform driver and follows the requested built-in or module preference. The remaining files import the [public CIX ISP/camera driver](https://github.com/cixtech/cix_opensource__isp_driver/tree/p1_v2.0.0) and add platform, sensor/actuator, streaming, DMA, compatibility, PM, ownership, and teardown corrections. Ordinary sensor and actuator probe deferral is tracked without vendor error-level noise. The V4L2 configuration device waits for the ISP-Mem resource provider instead of registering a partial camera interface while its clocks, resets, or reserved memory are unavailable. Concurrent camera streams hold balanced performance inhibitors, and the final stream restores the selected DDR policy. Merely loading either driver does not change DDR state, and firmware without the optional SiP service retains the camera path. |
| Wi-Fi, Bluetooth, and Ethernet | `80000-pci-rtl8126-disable-unreadable-vpd-quietly.patch`<br>`80010-rtw89-disable-hw-rfkill-polling-on-orion-o6.patch`<br>`80015-bluetooth-btrtl-return-register-read-error.patch`<br>`80020-rtw89-check-acpi-dsm-before-evaluating.patch`<br>`80025-cadence-macb-add-sky1-firmware-matches.patch`<br>`80030-net-realtek-import-r8126-driver.patch`<br>`80031-net-realtek-r8126-prefer-performance-core-irqs.patch`<br>`80032-net-realtek-r8126-remove-vendor-engineering-interfaces.patch`<br>`80033-net-realtek-r8126-remove-unused-tail-pointer-reader.patch`<br>`80035-net-realtek-r8126-demote-routine-reset-message.patch` | All | Retains the Realtek RTL8126 5GbE driver used on O6, based on Realtek 10.018.00, with the prior shutdown, S0 magic-packet Wake-on-LAN, RSS, missing-object, DMA-mapping, and compiler-warning corrections folded into one import. R8126 and r8169 are mutually exclusive because both claim the RTL8126 PCI ID. `80032` removes raw register, PCI, PHY and writable-EEPROM controls together with the procfs/sysfs test and cable-test implementation; ordinary networking, RSS, Wake-on-LAN, ethtool, and EEPROM identification/read support remain. `80033` removes the unused tail-pointer register reader left after those engineering callers disappear. `80035` treats the reset worker scheduled during every normal resume as debug output while retaining error-level reporting at the actual transmit-timeout call site. `80031` optionally prefers higher-capacity online CPUs for IRQ affinity and can be omitted without removing the driver. The remaining files suppress unreadable optional RTL8126 VPD only on exact O6/O6N system matches, avoid erroneous O6 Wi-Fi rfkill polling, validate Realtek ACPI calls, preserve Bluetooth errors, and enable Cadence MACB from firmware. O6N uses the in-tree r8169 profile. |
| Fan, watchdog, board profiles, and crash diagnostics | `50060-watchdog-sbsa-gwdt-use-cix-sky1-refresh-value.patch`<br>`90040-hwmon-cix-add-safe-acpi-fan-control.patch`<br>`90050-arm64-cix-add-radxa-orion-board-profiles.patch`<br>`90096-soc-cix-add-firmware-scratch-diagnostics.patch`<br>`90098-pstore-ramoops-parse-firmware-node-properties.patch` | All; `90050` requires the default `radxa-menu` USE flag | Corrects the watchdog period, exposes standard hwmon fan control, supplies O6/O6N configuration profiles, provides opt-in raw firmware diagnostics with explicitly provisional `assumed-*` reset labels, and enables ACPI-described ramoops crash logs. The ACPI profile keeps the Sky1 pinctrl provider built in so a built-in PL011 console does not defer until module loading. |

### Additional maintained patches and version-specific variants

The subsystem summaries above group related changes. These patch files also
form part of the maintained inventory; names below are relative to `files/`.
A patch listed for both kernel lines has independently qualified context where
separate copies exist. The 6.18.67 and 7.3.8 ebuilds use versioned context refreshes where stable updates moved existing hunks.

| Area | Additional patch files | Scope and purpose |
| --- | --- | --- |
| 6.18.65 patch contexts | `0003-6.18.65-firmware-arm-scmi-add-audited-acpi-support.patch`<br>`0011-6.18.65-drm-panthor-add-sky1-acpi-support.patch`<br>`0013-6.18.65-sound-hda-cix-add-audited-sky1-support.patch`<br>`10000-6.18.65-arm64-stub-fdt.patch`<br>`10010-6.18.65-arm64-stub-fdt-enable-kexec-file.patch`<br>`30030-6.18.65-scmi-demote-unsupported-fastchannel-fallback.patch`<br>`30125-6.18.65-acpi-table-upgrade-add-disable-and-exclude-options.patch`<br>`30129-6.18.65-thermal-cix-add-safe-ipa-support.patch`<br>`80070-6.18.65-pci-disable-aspm-for-sky1-smmu-faulting-endpoints.patch`<br>`80080-6.18.65-iommu-arm-smmu-v3-fix-duplicate-stream-cleanup.patch`<br>`90098-6.18.65-pstore-ramoops-parse-firmware-node-properties.patch` | Context refresh for the stable uplift. The Panthor reset locking and SMMUv3 table-publication ordering come from stable. |
| 6.18.66 patch contexts | `0011-6.18.66-drm-panthor-add-sky1-acpi-support.patch`<br>`0013-6.18.66-sound-hda-cix-add-audited-sky1-support.patch`<br>`0071-6.18.66-alsa-hda-realtek-fix-cix-board-verb-order.patch`<br>`10000-6.18.66-arm64-stub-fdt.patch`<br>`10010-6.18.66-arm64-stub-fdt-enable-kexec-file.patch`<br>`80025-6.18.66-cadence-macb-add-sky1-firmware-matches.patch`<br>`linux-6.18.66-cifs-fix-softdep-declarations.patch` | Adapted to the 6.18.66 stable source. The SMMUv3 duplicate-stream cleanup is included upstream. |
| 6.18.67 patch contexts | `0003-6.18.67-firmware-arm-scmi-add-audited-acpi-support.patch`<br>`0013-6.18.67-sound-hda-cix-add-audited-sky1-support.patch`<br>`30129-6.18.67-thermal-cix-add-safe-ipa-support.patch`<br>`80010-6.18.67-rtw89-disable-hw-rfkill-polling-on-orion-o6.patch`<br>`linux-6.18.67-cifs-fix-softdep-declarations.patch` | Refreshes source context for 6.18.67. Previous ebuilds select their original replacements. |
| 7.3.8 patch contexts | `0003-7.3.8-firmware-arm-scmi-add-audited-acpi-support.patch`<br>`0008-7.3.8-pmdomain-add-audited-acpi-scmi-support.patch`<br>`0013-7.3.8-sound-hda-cix-add-audited-sky1-support.patch`<br>`0024-7.3.8-phy-cix-add-audited-usbdp-combo-phy.patch`<br>`30129-7.3.8-thermal-cix-add-safe-ipa-support.patch`<br>`80010-7.3.8-rtw89-disable-hw-rfkill-polling-on-orion-o6.patch`<br>`linux-7.3.8-cifs-fix-softdep-declarations.patch` | Refreshes source context for 7.3.8. Previous ebuilds select their original replacements. |
| Cortex-A720 AMU errata | `10030-arm64-errata-extend-broken-amu-const-counter-workaround.patch` | Linux 6.18.67 backports the AMEVCNTR01 workaround for affected CPUs. Upstream 7.3.8 already includes that match. |
| SCMI mailbox timeout | `30202-firmware-arm-scmi-scope-sky1-mailbox-timeout.patch` | Linux 6.18.67 and 7.3.8 give the Sky1 mailbox its 300 ms response budget on ACPI and DT. Other mailboxes use the upstream 30 ms default. The standard firmware timeout override takes precedence. |
| SCMI PERF consumer lifetime | `30203-pmdomain-scmi-retain-perf-consumer-lifetime.patch` | Linux 6.18.67 and 7.3.8 order legacy ACPI PERF suppliers before consumers, retain attached domains through cleanup, and revoke access to firmware before releasing the PERF protocol. The existing ACPI power-domain references and OPP policy are preserved. |
| SCMI mailbox register window | `30220-mailbox-cix-reserve-only-the-SCMI-register-window.patch` | Linux 6.18.67 and 7.3.8 reserve the AP/PM mailbox registers above the 128-byte SCMI shared-memory prefixes for both legacy and split ACPI descriptions. A shifted mailbox exposes fast, doorbell and FIFO channels 0–9. |
| ACPI power-domain indices | `30201-pmdomain-validate-acpi-onecell-references.patch` | Linux 6.18.67 and 7.3.8 validate the one-cell reference and index width before provider lookup. Legacy providers may omit the cell-count property. |
| DisplayPort connection detection | `70203-drm-cix-propagate-dptx-connect-failures.patch` | On 6.18.67 and 7.3.8, Trilin confirms the sink capabilities before reporting a connector or starting MST. Link preparation propagates failed reads to its caller. |
| DisplayPort adapter resources | `70204-drm-cix-bound-display-adapter-register-access.patch` | On 6.18.67 and 7.3.8, Trilin bounds each adapter register access to the firmware MMIO window. Legacy ACPI with the dedicated DP2 resource supplies the missing port implicitly. A short window still permits RGB with one pixel per cycle, and modes requiring unavailable packing are rejected. |
| DisplayPort HPD and DRM client resume | `70205-drm-cix-skip-idle-link-maintenance-and-resume-clients.patch` | On 6.18.67 and 7.3.8, HPD attention still reaches MST when no stream is active. Trilin checks stream ownership before and after reading link status so it cannot retrain once the last stream has stopped. When Linlon discards its saved state, it resumes the DRM clients before hotplug. |
| DMA350 status and stop | `30216-dmaengine-arm-dma350-report-submitted-cookies.patch`<br>`30217-dmaengine-arm-dma350-serialize-stop-and-interrupts.patch`<br>`30218-dmaengine-arm-dma350-preserve-terminal-errors.patch`<br>`30219-dmaengine-arm-dma350-recognize-finite-transfer-completion.patch`<br>`30220-dmaengine-arm-dma350-reject-work-on-quarantined-channels.patch`<br>`30221-dmaengine-arm-dma350-arm-interrupts-for-fresh-direct-commands.patch`<br>`30222-dmaengine-arm-dma350-drain-callbacks-after-final-stop.patch` | Linux 6.18.67 and 7.3.8 report submitted and paused transfers, serialize interrupt acknowledgements with descriptor ownership and retain command links on stop failure. The driver captures the error cause before acknowledgement. Documented AXI bus, configuration and trigger-selection errors can confirm termination with the channel disabled. A completed finite transfer can also confirm termination when the channel is idle and its final command has no successor. A quarantined channel rejects new preparation, configuration, pause and resume requests. Each fresh direct copy or fill arms completion and error interrupts on its allocated channel, including after a reset that cleared its mask. Healthy channels remain available. Final release drains already-pending callbacks even when termination fails. A channel with no confirmed terminal event can still access its client’s PCM buffer. |
| Cadence HPA | `00304-pci-cadence-add-hpa-host-support.patch` | 6.18.66: retains the vendor HPA backport and stable Cadence probe error handling. |
| SCMI lifetime | `0003-6.18.57-firmware-arm-scmi-add-audited-acpi-support.patch` | 6.18: preserves firmware-node ownership and mailbox transport lifetime fixes introduced with 6.18.57. |
| 7.3.8 Realtek HDA | `0071-alsa-hda-realtek-split-orapi-6p-amp-verbs.patch` | ORAPI 6P programs its amp and stream IDs during PRE_PROBE. The COEF sequence remains on the codec init and resume path. |
| 6.18.66 audio | `0022-sound-soc-cix-retain-platform-base.patch`<br>`0071-alsa-hda-realtek-fix-cix-board-verb-order.patch` | Retains the audited ASoC base and scopes the Realtek verb ordering change to the ORAPI 6P codec. |
| HDA uplift | `0013-6.18.61-sound-hda-cix-add-audited-sky1-support.patch` | 6.18.61 onward: updated Sky1 HDA integration context; the unqualified `0013` filename is retained for 6.18.60. |
| ACPI thermal | `30128-6.18.58-acpi-thermal-retain-downstream-improvements.patch` | 6.18: preserves ACPI thermal sensor labels and safe shared hwmon teardown introduced with 6.18.58. |
| CIFS module dependencies | `linux-cifs-fix-softdep-declarations.patch`<br>`linux-6.18.61-cifs-fix-softdep-declarations.patch` | Separate 6.18 and 7.2 line-specific patches use valid `pre:` soft dependency syntax. The 6.18.61 variant supersedes the 6.18.60 context. |
| USB resume and PHY lifecycle | `60020-usb-cdnsp-fix-resume-order-and-v2-marker.patch`<br>`60020-usb-cdns3-fix-resume-order-and-v2-marker.patch`<br>`60030-usb-cdns3-retain-phy-ownership-on-unwind-failure.patch`<br>`60040-usb-cdns3-propagate-phy-mode-errors.patch` | `60020`: 6.18/7.2 use different Cadence controller paths; restore platform power before inspecting resume state. `60030`: 7.2 retains PHY ownership on failed unwind. `60040`: both lines propagate PHY activation errors and unwind correctly. |
| Cadence USB role switching | `60060-usb-cdns3-publish-role-switch-after-controller-setup.patch`<br>`60061-usb-cdnsp-pci-own-core-per-bind.patch` | Linux 6.18.66 onward and 7.3 publish the switch after controller setup, drain its callbacks before removal, and clear host references when the xHCI child is released. The 6.18 CDNSP PCI driver creates a fresh controller for each bind and releases its interrupts before either function loses its BARs. |
| Cadence USB resume recovery | `60062-usb-cdns3-preserve-role-switch-errors.patch`<br>`60063-usb-cdns3-pass-resume-power-loss-snapshot.patch`<br>`60064-usb-cdns3-avoid-recursive-runtime-resume.patch` | Linux 6.18.67 and 7.3.8 preserve the requested hardware role error when attempting to restore the prior role. Platform and core recovery use the same power-loss marker sample, and the V2 marker is re-armed only after successful recovery. Hardware-selected OTG stays active during runtime PM because creating a host or gadget role can synchronously resume the parent. Fixed-role and externally managed controllers retain runtime PM. |
| Sky1 Cadence USB shutdown | `60065-usb-cdns3-sky1-keep-wrapper-powered-for-bound-child-at-shutdown.patch`<br>`60066-usb-cdns3-sky1-stub-acpi-child-check-for-dt-only-builds.patch` | On Linux 7.3.8, the wrapper preserves the controller's power state at shutdown while a child is bound or undergoing a driver change. The wrapper also builds with DT alone. |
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
| Orion ACPI camera clocks | `72023-media-cix-link-acpi-camera-clock-supplier.patch` | 6.18.67 and 7.3.8: establish the firmware-described `CIXHA010` dependency before registering each camera I²C client. Hold the mapped `mclk` reference for the lifetime of the physical client’s driver binding. |
| Orion ACPI camera power | `72026-media-cix-reject-unavailable-declared-sensor-supplies.patch` | 6.18.67 and 7.3.8: reject a requested power sequence before its first side effect if a declared combined sensor supply is unavailable. The sensor can still register its media graph. Firmware retains control of the PCIe rails. |
| ISP compatibility | `72030-media-cix-port-isp-to-linux-7.2.patch` | 7.2 and 7.3: updates the CIX ISP description-string helper for current kernel APIs. |
| Quarantined MVX control | `71140-cix-mvx-add-rrc-dqp-session-controls.patch` | 7.2 only, **retained but not applied**: private RRC-DQP controls lack a qualified userspace ABI. |

## Switching NPU drivers

Use `armchina_npu` for R2P1 (CIX P1) or `armchina_npu_r2p0` for R2P0 with the
matching userspace. Both modules expose `/dev/aipu`.

1. Let submitted NPU jobs finish or cancel them through the application or SDK.
   Release NPU buffers and DMA-BUF references, unmap device mappings, and close
   `/dev/aipu`. Applications can keep running after releasing these resources.
2. Unload the currently loaded module with `modprobe -r armchina_npu` or
   `modprobe -r armchina_npu_r2p0`. If the module is still in use, identify and
   release the remaining NPU resources before retrying.
3. After a successful unload, load the other module with `modprobe` and use its
   matching userspace for new jobs.

## Known limitations

- The NPU source is intentionally limited to the Sky1 Zhouyi V3 hardware used
  by O6/O6N. Matching R2P0 or R2P1 (CIX P1) userspace is still required. The
  later R2P2 schedule and buffer commands collide numerically with R2P1/P1
  despite having incompatible layouts, so R2P2 cannot be detected reliably and
  is not a supported userspace interface.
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
- On Linux 7.2, the O6/O6N firmware-1.2 full DSDT profile contains an MPAM
  table for DSU cache partitioning. The table is inert
  unless the end user enables `CONFIG_ARM64_MPAM` and `CONFIG_RESCTRL_FS`.
  The default resctrl mount exposes six cache portions. Mounting with
  `-o mbw_prop` additionally exposes the DSU's raw proportional-bandwidth
  stride control. Neither mode provides cache/bandwidth monitoring or
  CI-700/device-DMA partitioning. See the ACPI guide before enabling it.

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

Static CI checks use tracked ebuilds, files and Manifest entries. Explicit
`vendor:` patch references identify external inputs; historical examples can
be enclosed by `<!-- cix-check: historical start: reason -->` and
`<!-- cix-check: historical end -->` on separate lines. Version-qualified
replacements need two-sided ebuild usage or compatibility evidence in
[the boundary records](../../../.github/scripts/cix-patch-boundaries.json).
