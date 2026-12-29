# Orion kernel patches

This guide groups changes by purpose. The ebuilds specify patch order
and USE conditions. The patch headers and source notices identify the
authors, original revisions and licensing for individual changes.

The [current kernels](README.md#maintained-kernels) use upstream Linux and
[Gentoo genpatches](https://dev.gentoo.org/~alicef/genpatches/) for stable
updates, security fixes, build changes and distribution defaults. The Ubuntu configuration seeds for Debian builds are 6.17
for Linux 6.18 and 7.0 for Linux 7.4.

Match the full `gentoo-sources` version, including its revision suffix.
Debian binaries start at revision 1 for each new Linux version. After
publication, record the published revision in `PUBLISHED_DEB_REVISIONS`
in `.github/scripts/cix_repo.py`. CI uses the next revision for that
Linux version, independently of Gentoo. The published `deb-20261228-2`
packages keep revision 2 and their original source snapshot.

The file lists cover local patches relative to the ebuild's `files/`
directory and selected patches taken directly from
[CIX's Linux archive](https://github.com/cixtech/cix-linux-main/commit/99c1300ff6f8a1a457d5055782dc21fd5705c780).
The latter carry a `vendor:` prefix here. Some changes draw on the
[Sky1 Linux project](https://github.com/Sky1-Linux/linux-sky1).
A version in a filename can identify the first kernel needing that
variant. The version column shows where the ebuilds use it. `All` covers all three
source packages. `-experimental` means the flag is off.

## Board configuration and kernel build

The `radxa-menu` USE flag adds the board selection and early ACPI
dependencies (`90050` and `90060`). The clock, mailbox, pin control and
wakeup services must be available before dependent drivers start. Optional
devices can still be modules. The CIFS fixes split module dependencies so
kmod can read them. The linker and BPF fixes cover ACPI-only builds and
configurations without kallsyms or the required BTF support.

On Linux 7.3 the `experimental` USE flag also selects the alternate
scheduler patches from Gentoo and matching Kconfig changes. The default
configuration uses the regular Linux scheduler. In genpatches 7.4-1 the
experimental archive adds two patch files to the source tree without
applying their contents. The Kconfig changes are the same with either
setting on 7.4.

<details>
<summary>Patch files and applicability</summary>

| Version | Patch file | USE condition |
| --- | --- | --- |
| All | `10020-lld-timer-of-table-end-warning.patch` | — |
| 6.18 | `6.18.x/10050-bpf-gate-struct-ops-on-kallsyms.patch` | — |
| 7.3 | `7.3.x/10050-bpf-gate-struct-ops-on-kallsyms.patch` | `-experimental` |
| 7.4 | `7.4.x/10050-bpf-gate-struct-ops-on-kallsyms.patch` | — |
| 7.3 | `7.3.x/10050-experimental-bpf-gate-struct-ops-on-kallsyms.patch` | `experimental` |
| 7.3 | `7.3.x/10070-experimental-kconfig-separate-expert-and-debug-policy.patch` | `experimental` |
| 6.18 | `6.18.x/10070-kconfig-separate-expert-and-debug-policy.patch` | — |
| 7.3 | `7.3.x/10070-kconfig-separate-expert-and-debug-policy.patch` | `-experimental` |
| 7.4 | `7.4.x/10070-kconfig-separate-expert-and-debug-policy.patch` | — |
| 6.18 | `6.18.x/90045-cix-close-platform-driver-dependencies.patch` | — |
| 7.3 | `7.3.x/90045-cix-close-platform-driver-dependencies.patch` | — |
| 7.4 | `7.4.x/90045-cix-close-platform-driver-dependencies.patch` | — |
| 6.18 | `6.18.x/90050-arm64-cix-add-radxa-orion-board-profiles.patch` | `radxa-menu` |
| 7.3 | `7.3.x/90050-arm64-cix-add-radxa-orion-board-profiles.patch` | `radxa-menu` |
| 7.4 | `7.4.x/90050-arm64-cix-add-radxa-orion-board-profiles.patch` | `radxa-menu` |
| 6.18 | `6.18.x/90060-arm64-cix-model-orion-acpi-infrastructure.patch` | `radxa-menu` |
| 7.3 | `7.3.x/90060-arm64-cix-model-orion-acpi-infrastructure.patch` | `radxa-menu` |
| 7.4 | `7.4.x/90060-arm64-cix-model-orion-acpi-infrastructure.patch` | `radxa-menu` |
| 6.18 | `6.18.x/50010-cifs-fix-softdep-declarations.patch` | — |
| 7.3 | `7.3.x/50010-cifs-fix-softdep-declarations.patch` | — |
| 7.4 | `7.4.x/50010-cifs-fix-softdep-declarations.patch` | — |

</details>

## Boot, crash records and power management

The minimal EFI flattened tree supports ACPI-only arm64 boot and file-based
kexec. Kexec Handover (KHO) has separate scratch space requirements. The
sizing backports account for early allocations and permit a range ending
exactly at the low-memory limit. The NUMA correction changes a test only.
With 64 KiB pages KHO can still run out of suitably aligned low memory.

The Sky1 interrupt controller handles wake sources. EFI alarm support
requires a working firmware wake-time service and uses whole minutes on
Orion. Other changes correct the watchdog period and let ramoops read
firmware properties. Firmware scratch values can be stale, so the optional
reset diagnostic marks uncertain reasons with `assumed-`.

On 6.18 and 7.4, the EFI worker shares the firmware's RTC mutex only
when the effective ACPI namespace supplies the versioned whole-operation
contract. This covers all four time services, including callers outside
the RTC driver. See [the RTC pairing rules](ACPI_TABLE_UPGRADE.md#rtc-arbitration).

When Linux resumes, it restores the SBSA watchdog timeout. If firmware
has started the watchdog during sleep, Linux first stops it so an
otherwise inactive timer cannot run unattended. It restarts a watchdog
that Linux was already running before suspend.

<details>
<summary>Patch files and applicability</summary>

| Version | Patch file | USE condition |
| --- | --- | --- |
| 6.18 | `6.18.x/vendor-0012-irqchip-cix-sky1-pdc-add-audited-wake-domain.patch` | — |
| 7.3 | `7.3.x/vendor-0012-irqchip-cix-sky1-pdc-add-audited-wake-domain.patch` | — |
| 7.4 | `7.4.x/vendor-0012-irqchip-cix-sky1-pdc-add-audited-wake-domain.patch` | — |
| 6.18 | `6.18.x/10000-arm64-stub-fdt.patch` | — |
| 7.3 | `7.3.x/10000-arm64-stub-fdt.patch` | — |
| 7.4 | `7.4.x/10000-arm64-stub-fdt.patch` | — |
| 6.18 | `6.18.x/10010-arm64-stub-fdt-enable-kexec-file.patch` | — |
| 7.3 | `7.3.x/10010-arm64-stub-fdt-enable-kexec-file.patch` | — |
| 7.4 | `7.4.x/10010-arm64-stub-fdt-enable-kexec-file.patch` | — |
| 6.18 | `6.18.x/10011-kho-backport-scratch-sizing.patch` | — |
| 7.3 | `7.3.x/10011-kho-backport-scratch-sizing.patch` | — |
| 7.4 | `7.4.x/10011-kho-backport-scratch-sizing.patch` | — |
| 6.18 | `6.18.x/10012-kho-exclusive-lowmem-limit.patch` | — |
| 7.3 | `7.3.x/10012-kho-exclusive-lowmem-limit.patch` | — |
| 7.4 | `7.4.x/10012-kho-exclusive-lowmem-limit.patch` | — |
| 6.18 | `6.18.x/10013-memblock-fix-numa-test-expectations.patch` | — |
| 6.18 | `6.18.x/50060-watchdog-sbsa-gwdt-use-cix-sky1-refresh-value.patch` | — |
| 7.3 | `7.3.x/50060-watchdog-sbsa-gwdt-use-cix-sky1-refresh-value.patch` | — |
| 7.4 | `7.4.x/50060-watchdog-sbsa-gwdt-use-cix-sky1-refresh-value.patch` | — |
| 6.18 | `6.18.x/50065-watchdog-sbsa-stop-unexpectedly-enabled-watchdog-on-resume.patch` | — |
| 7.4 | `7.4.x/50065-watchdog-sbsa-stop-unexpectedly-enabled-watchdog-on-resume.patch` | — |
| 6.18 | `6.18.x/90096-soc-cix-add-firmware-scratch-diagnostics.patch` | — |
| 7.3 | `7.3.x/90096-soc-cix-add-firmware-scratch-diagnostics.patch` | — |
| 7.4 | `7.4.x/90096-soc-cix-add-firmware-scratch-diagnostics.patch` | — |
| 6.18 | `6.18.x/90098-pstore-ramoops-parse-firmware-node-properties.patch` | — |
| 7.3.11, 7.4.0 | `90098-pstore-ramoops-parse-firmware-node-properties.patch` | — |
| 7.3.11, 7.4.0 | `50020-rtc-efi-restore-verified-wakeup-alarm.patch` | — |
| 6.18 | `6.18.x/50020-rtc-efi-restore-verified-wakeup-alarm.patch` | — |
| 6.18 | `6.18.x/90218-efi-orion-arbitrate-rtc-operations.patch` | — |
| 7.4 | `7.4.x/90218-efi-orion-arbitrate-rtc-operations.patch` | — |

</details>

## CPU scheduling, caches and resource control

These changes handle affected Cortex-A720 AMU counters, supply a CPPC
frequency reference and clarify the `_PPC` control. The upstream
[scheduler fix](https://git.kernel.org/tip/c8d7d8951baad1e88a285148ced25a6173a70c00)
allows the wakeup search to examine more CPUs on small systems while
keeping its load-dependent limit.

The A520 and A720 cores reach the same 12 MiB cache at different relative
levels. `20065` recognises it by its globally unique PPTT Cache ID and
keeps a common CPU sharing map. On 7.3 and 7.4, `20070` adds the optional
`mbw_prop` resctrl mount option. [Using MPAM](ACPI_TABLE_UPGRADE.md#using-mpam)
describes the six-bit stride and cache partitions.

<details>
<summary>Patch files and applicability</summary>

| Version | Patch file | USE condition |
| --- | --- | --- |
| 7.3 | `7.3.x/20050-topology-has-missing-cpufreq-ref.patch` | — |
| 7.4 | `7.4.x/20050-topology-has-missing-cpufreq-ref.patch` | — |
| 6.18 | `6.18.x/20050-topology-has-missing-cpufreq-ref.patch` | — |
| All | `20060-acpi-processor-clarify-ignore-ppc-module-parameter.patch` | — |
| 6.18 | `6.18.x/20065-cacheinfo-share-global-firmware-ids-across-levels.patch` | — |
| 7.3 | `7.3.x/20065-cacheinfo-share-global-firmware-ids-across-levels.patch` | — |
| 7.4 | `7.4.x/20065-cacheinfo-share-global-firmware-ids-across-levels.patch` | — |
| 7.3 | `7.3.x/20070-resctrl-mpam-expose-proportional-bandwidth.patch` | — |
| 7.4 | `7.4.x/20070-resctrl-mpam-expose-proportional-bandwidth.patch` | — |

</details>

## ACPI table selection and resource lookup

The loader supports temporary command-line exclusions and checks the
native board, firmware settings and CPU tables before applying automatic
changes. Firmware can veto the whole packaged profile. For the built-in
tables, the loader uses identities derived from the package build. The
xHCI change depends on actual DSDT selection. MPAM depends on the installed
PPTT. See [ACPI compatibility](ACPI_TABLE_UPGRADE.md#automatic-compatibility-checks)
for the differences between full and supplemental upgrades.

Other patches resolve legacy graph endpoints, named interrupts and
clock/reset references used by the platform drivers.

<details>
<summary>Patch files and applicability</summary>

| Version | Patch file | USE condition |
| --- | --- | --- |
| 7.3.11, 7.4.0 | `vendor-0002-acpi-cix-resolve-legacy-graph-references.patch` | — |
| 6.18 | `6.18.x/vendor-0002-acpi-cix-resolve-legacy-graph-references.patch` | — |
| 6.18 | `6.18.x/vendor-0007-soc-cix-harden-acpi-resource-lookup-driver.patch` | — |
| 7.3.11, 7.4.0 | `vendor-0007-soc-cix-harden-acpi-resource-lookup-driver.patch` | — |
| All | `vendor:2004-acpi-add-backward-complibility-to-old-firmware-with-.patch` | — |
| All | `30100-acpi-check-orion-native-full-profile-tables.patch` | — |
| 6.18 | `6.18.x/30105-acpi-table-upgrade-add-disable-and-exclude-options.patch` | — |
| 7.3.11, 7.4.0 | `30105-acpi-table-upgrade-add-disable-and-exclude-options.patch` | — |
| 6.18 | `6.18.x/30110-acpi-wire-orion-full-upgrade-guard.patch` | — |
| 7.3.11, 7.4.0 | `30110-acpi-wire-orion-full-upgrade-guard.patch` | — |
| 6.18 | `6.18.x/30115-acpi-guard-orion-xhci-overlay.patch` | — |
| 7.3.11, 7.4.0 | `30115-acpi-guard-orion-xhci-overlay.patch` | — |
| 6.18 | `6.18.x/30120-acpi-honor-orion-firmware-veto.patch` | — |
| 7.3 | `7.3.x/30120-acpi-honor-orion-firmware-veto.patch` | — |
| 7.4 | `7.4.x/30120-acpi-honor-orion-firmware-veto.patch` | — |
| All | `30125-acpi-check-orion-supplemental-native-namespace.patch` | — |
| 6.18 | `6.18.x/30130-acpi-wire-orion-supplemental-admission.patch` | — |
| 7.3.11, 7.4.0 | `30130-acpi-wire-orion-supplemental-admission.patch` | — |
| All | `30135-acpi-validate-orion-native-cpu-topology.patch` | — |
| 6.18 | `6.18.x/30140-acpi-enforce-orion-topology-selection.patch` | — |
| 7.3.11, 7.4.0 | `30140-acpi-enforce-orion-topology-selection.patch` | — |
| 7.3.11, 7.4.0 | `40042-platform-acpi-resolve-named-irq-resources.patch` | — |
| 6.18 | `6.18.x/40042-platform-acpi-resolve-named-irq-resources.patch` | — |

</details>

## SCMI transport, frequencies and power domains

The mailbox driver keeps register windows separate from SCMI shared
memory and only shuts down channels that started successfully. The
transport recognises older firmware, handles Sky1 timeouts and respects
firmware control of child devices.

ACPI consumers can use both legacy and standard power-domain references.
Each attached consumer holds a reference to its performance provider until
detach. The driver converts SCMI levels to frequencies using the advertised
operating points, including for the GPU and VPU. The CI-700 and multimedia
fabric devfreq controls preserve firmware policy until requested, verify
transitions by readback and restore the saved state on removal. These
domains have no utilisation counter for automatic load scaling.

<details>
<summary>Patch files and applicability</summary>

| Version | Patch file | USE condition |
| --- | --- | --- |
| 6.18 | `6.18.x/vendor-0001-mailbox-cix-add-audited-acpi-support.patch` | — |
| 7.3 | `7.3.x/vendor-0001-mailbox-cix-add-audited-acpi-support.patch` | — |
| 7.4 | `7.4.x/vendor-0001-mailbox-cix-add-audited-acpi-support.patch` | — |
| 6.18 | `6.18.x/vendor-0003-firmware-arm-scmi-add-audited-acpi-support.patch` | — |
| 7.3 | `7.3.x/vendor-0003-firmware-arm-scmi-add-audited-acpi-support.patch` | — |
| 7.4 | `7.4.x/vendor-0003-firmware-arm-scmi-add-audited-acpi-support.patch` | — |
| 7.3 | `7.3.x/vendor-0008-pmdomain-add-audited-acpi-scmi-support.patch` | — |
| 7.4 | `7.4.x/vendor-0008-pmdomain-add-audited-acpi-scmi-support.patch` | — |
| 6.18 | `6.18.x/vendor-0008-pmdomain-add-audited-acpi-scmi-support.patch` | — |
| 6.18 | `vendor:0058-firmware-arm_scmi-mailbox-set-max_rx_timeout_ms-to-3.patch` | — |
| 6.18 | `vendor:2003-firmware-arm_scmi-add-backward-complibility-to-old-f.patch` | — |
| 6.18 | `6.18.x/30030-scmi-demote-unsupported-fastchannel-fallback.patch` | — |
| 7.3 | `7.3.x/30030-scmi-demote-unsupported-fastchannel-fallback.patch` | — |
| 7.4 | `7.4.x/30030-scmi-demote-unsupported-fastchannel-fallback.patch` | — |
| All | `30165-acpi-scope-cix-scmi-sta-quirk.patch` | — |
| 7.3.11, 7.4.0 | `30195-firmware-arm-scmi-use-rational-perf-frequency-conversion.patch` | — |
| 6.18 | `6.18.x/30195-firmware-arm-scmi-use-rational-perf-frequency-conversion.patch` | — |
| 7.3.11, 7.4.0 | `30196-power-opp-accept-acpi-only-configurations.patch` | — |
| 6.18 | `6.18.x/30196-power-opp-accept-acpi-only-configurations.patch` | — |
| 7.3 | `7.3.x/30200-pmdomain-read-provider-performance-state.patch` | — |
| 7.4 | `7.4.x/30200-pmdomain-read-provider-performance-state.patch` | — |
| 6.18 | `6.18.x/30200-pmdomain-read-provider-performance-state.patch` | — |
| 6.18 | `6.18.x/30205-pmdomain-validate-acpi-onecell-references.patch` | — |
| 7.3 | `7.3.x/30205-pmdomain-validate-acpi-onecell-references.patch` | — |
| 7.4 | `7.4.x/30205-pmdomain-validate-acpi-onecell-references.patch` | — |
| 6.18 | `6.18.x/30210-firmware-arm-scmi-scope-sky1-mailbox-timeout.patch` | — |
| 7.3 | `7.3.x/30210-firmware-arm-scmi-scope-sky1-mailbox-timeout.patch` | — |
| 7.4 | `7.4.x/30210-firmware-arm-scmi-scope-sky1-mailbox-timeout.patch` | — |
| 6.18 | `6.18.x/30215-pmdomain-scmi-retain-perf-consumer-lifetime.patch` | — |
| 7.3 | `7.3.x/30215-pmdomain-scmi-retain-perf-consumer-lifetime.patch` | — |
| 7.4 | `7.4.x/30215-pmdomain-scmi-retain-perf-consumer-lifetime.patch` | — |
| 6.18 | `6.18.x/40056-soc-cix-add-safe-bus-performance-domain-driver.patch` | — |
| 7.3.11, 7.4.0 | `40056-soc-cix-add-safe-bus-performance-domain-driver.patch` | — |
| 6.18 | `6.18.x/30270-mailbox-cix-skip-shutdown-after-failed-startup.patch` | — |
| 6.18 | `6.18.x/30275-mailbox-cix-reserve-only-the-SCMI-register-window.patch` | — |
| 7.3 | `7.3.x/30275-mailbox-cix-reserve-only-the-SCMI-register-window.patch` | — |
| 7.4 | `7.4.x/30275-mailbox-cix-reserve-only-the-SCMI-register-window.patch` | — |

</details>

## Clocks, resets and audio power

SCMI clock registration and the Sky1 clock/reset controllers support ACPI
lookups, including longer provider names. Overlapping register windows
require the matching provider identity. The shared clock helper export
enables a modular audio clock controller on LTS.

The Sky1 clock driver protects CPU and PCIe fabric clocks 7 and 170.
The absence of a registered parent permits registration error cleanup.
It does not establish physical clock ancestry. After sleep the audio
subsystem restores its clocks, then active-low reset state and interrupt
gates. Other register fields retain their values.

<details>
<summary>Patch files and applicability</summary>

| Version | Patch file | USE condition |
| --- | --- | --- |
| 6.18 | `6.18.x/vendor-0004-clk-scmi-add-audited-acpi-publication.patch` | — |
| 7.3 | `7.3.x/vendor-0004-clk-scmi-add-audited-acpi-publication.patch` | — |
| 7.4 | `7.4.x/vendor-0004-clk-scmi-add-audited-acpi-publication.patch` | — |
| 7.3 | `7.3.x/vendor-0005-clk-cix-add-audited-acpi-clkt-consumer.patch` | — |
| 7.4 | `7.4.x/vendor-0005-clk-cix-add-audited-acpi-clkt-consumer.patch` | — |
| 6.18 | `6.18.x/vendor-0005-clk-cix-add-audited-sky1-support.patch` | — |
| 7.3 | `7.3.x/vendor-0005-10-soc-cix-add-audited-acpi-syscon.patch` | — |
| 7.4 | `7.4.x/vendor-0005-10-soc-cix-add-audited-acpi-syscon.patch` | — |
| 7.3 | `7.3.x/vendor-0005-20-clk-cix-retain-audited-audss-acpi-support.patch` | — |
| 7.4 | `7.4.x/vendor-0005-20-clk-cix-retain-audited-audss-acpi-support.patch` | — |
| 7.3 | `7.3.x/vendor-0006-reset-cix-add-audited-acpi-system-support.patch` | — |
| 7.4 | `7.4.x/vendor-0006-reset-cix-add-audited-acpi-system-support.patch` | — |
| 6.18 | `6.18.x/vendor-0006-reset-cix-add-audited-sky1-support.patch` | — |
| 7.3 | `7.3.x/vendor-0006-10-reset-cix-retain-audited-audss-acpi-support.patch` | — |
| 7.4 | `7.4.x/vendor-0006-10-reset-cix-retain-audited-audss-acpi-support.patch` | — |
| 7.3.11, 7.4.0 | `vendor-0018-clk-clkdev-accept-long-identifiers.patch` | — |
| 6.18 | `6.18.x/vendor-0018-clk-clkdev-increase-clkdev-MAX_CON_ID-from-16-to-32.patch` | — |
| 6.18 | `6.18.x/30170-clk-scmi-protect-sky1-critical-roots.patch` | — |
| 7.3 | `7.3.x/30170-clk-scmi-protect-sky1-critical-roots.patch` | — |
| 7.4 | `7.4.x/30170-clk-scmi-protect-sky1-critical-roots.patch` | — |
| 6.18.71, 7.3.11 | `30220-clk-cix-restore-audss-cru-context.patch` | — |
| 7.4 | `7.4.x/30220-clk-cix-restore-audss-cru-context.patch` | — |
| 6.18 | `6.18.x/30010-clk-composite-export-devm-pdata-helper.patch` | — |

</details>

## Thermal sensors, cooling and fan control

Firmware labels identify thermal zones in hwmon. The driver skips
unavailable temperature samples before conversion and trip evaluation.
Shared SoC zones make one request per poll. Board sensors and EC zones
have their own retry rules. Power allocation checks CPU-to-SCMI domain
mapping and power units. The fan driver exposes the supported controls
through hwmon and releases shared resources on removal.

<details>
<summary>Patch files and applicability</summary>

| Version | Patch file | USE condition |
| --- | --- | --- |
| All | `vendor:0042-thermal-set-thermal_zone-type-from-firmware-in-acpi_.patch` | — |
| 7.3 | `7.3.x/vendor-0060-acpi-thermal-bind-devfreq-cooling-devices-safely.patch` | — |
| 7.4 | `7.4.x/vendor-0060-acpi-thermal-bind-devfreq-cooling-devices-safely.patch` | — |
| 6.18 | `6.18.x/vendor-0060-acpi-thermal-bind-devfreq-cooling-devices-safely.patch` | — |
| All | `30090-scmi-hwmon-do-not-use-of-thermal-zones-on-acpi.patch` | — |
| 7.3 | `7.3.x/30145-acpi-thermal-filter-orion-o6-ectz-zero-readings.patch` | — |
| 7.4 | `7.4.x/30145-acpi-thermal-filter-orion-o6-ectz-zero-readings.patch` | — |
| 6.18 | `6.18.x/30145-acpi-thermal-filter-orion-o6-ectz-zero-readings.patch` | — |
| 6.18 | `6.18.x/30150-acpi-thermal-retain-downstream-improvements.patch` | — |
| 7.3 | `7.3.x/30150-acpi-thermal-retain-downstream-improvements.patch` | — |
| 7.4 | `7.4.x/30150-acpi-thermal-retain-downstream-improvements.patch` | — |
| 6.18 | `6.18.x/30155-thermal-cix-add-safe-ipa-support.patch` | — |
| 7.3 | `7.3.x/30155-thermal-cix-add-safe-ipa-support.patch` | — |
| 7.4 | `7.4.x/30155-thermal-cix-add-safe-ipa-support.patch` | — |
| 6.18 | `6.18.x/30160-acpi-thermal-reject-sky1-unavailable-sensors.patch` | — |
| 7.3 | `7.3.x/30160-acpi-thermal-reject-sky1-unavailable-sensors.patch` | — |
| 7.4 | `7.4.x/30160-acpi-thermal-reject-sky1-unavailable-sensors.patch` | — |
| 6.18 | `6.18.x/90040-hwmon-cix-add-safe-acpi-fan-control.patch` | — |
| 7.3 | `7.3.x/90040-hwmon-cix-add-safe-acpi-fan-control.patch` | — |
| 7.4 | `7.4.x/90040-hwmon-cix-add-safe-acpi-fan-control.patch` | — |

</details>

## GPIO, pin control and peripheral buses

The pin controller checks pad ownership when firmware refers to a GPIO
and a pin group. The compatibility aliases cover three known USB VBUS
groups. Deferred ACPI pin configuration keeps the controller pathname
alive. The Cadence I²C and SPI adapters validate their clock and reset
resources. PWM and backlight changes cover the display brightness range
and clock lifetime.

<details>
<summary>Patch files and applicability</summary>

| Version | Patch file | USE condition |
| --- | --- | --- |
| 6.18 | `6.18.x/vendor-0017-gpio-cadence-add-audited-cix-sky1-support.patch` | — |
| 7.3 | `7.3.x/vendor-0017-gpio-cadence-add-audited-cix-sky1-support.patch` | — |
| 7.4 | `7.4.x/vendor-0017-gpio-cadence-add-audited-cix-sky1-support.patch` | — |
| 7.3 | `7.3.x/vendor-0019-i2c-cadence-add-audited-acpi-support.patch` | — |
| 7.4 | `7.4.x/vendor-0019-i2c-cadence-add-audited-acpi-support.patch` | — |
| 6.18 | `6.18.x/vendor-0019-i2c-cadence-add-audited-acpi-support.patch` | — |
| All | `vendor:0028-pwm-add-pwm-support-for-CIX-SoC.patch` | — |
| 7.3.11, 7.4.0 | `vendor-0044-pwm-sky1-harden-lifecycle-and-state-validation.patch` | — |
| 6.18 | `6.18.x/vendor-0044-pwm-sky1-harden-lifecycle-and-state-validation.patch` | — |
| 7.3 | `7.3.x/vendor-0048-pinctrl-sky1-add-audited-acpi-support.patch` | — |
| 7.4 | `7.4.x/vendor-0048-pinctrl-sky1-add-audited-acpi-support.patch` | — |
| 6.18 | `6.18.x/vendor-0048-pinctrl-sky1-add-audited-acpi-support.patch` | — |
| 6.18 | `vendor:00481-pinctrl-cix-Add-pin-controller-support-for-sky1.patch` | — |
| 6.18 | `vendor:00482-pinctrl-cix-sky1-Provide-pin-control-dummy-states.patch` | — |
| 6.18 | `vendor:00483-pinctrl-cix-Fix-obscure-dependency.patch` | — |
| 6.18 | `vendor:00484-pinctrl-cix-sky1-Unexport-sky1_pinctrl_pm_ops.patch` | — |
| 6.18.71, 7.3.11 | `vendor-0067-backlight-pwm-add-safe-firmware-node-support.patch` | — |
| 7.4 | `7.4.x/vendor-0067-backlight-pwm-add-safe-firmware-node-support.patch` | — |
| All | `40052-pinctrl-sky1-validate-o6-camera-mclk-duplication.patch` | — |
| All | `40053-pinctrl-acpi-own-deferred-config-pathnames.patch` | — |
| 7.3.11, 7.4.0 | `40055-gpio-pinctrl-enforce-sky1-pad-ownership.patch` | — |
| 6.18 | `6.18.x/40055-gpio-pinctrl-enforce-sky1-pad-ownership.patch` | — |
| 6.18 | `6.18.x/50130-spi-cadence-add-audited-cix-acpi-support.patch` | — |
| 7.3.11, 7.4.0 | `50130-spi-cadence-add-audited-cix-acpi-support.patch` | — |

</details>

## USB and Type-C

The platform selects one USB controller model per device. The RTS5453H
functions share an interrupt on O6 and convey cable orientation to the
USB/DP PHY. An active PHY rejects orientation changes until disconnect.
The generic ACPI xHCI path (PNP0D10) can run a fixed host independently
of PD events. Where that path suppresses the Cadence controller, a
host-only Type-C connector can register without its role switch.

On O6N the full 1.2 and 1.3 tables describe PD10 as host/source, but
its USB endpoint is CUB0, an OTG controller with a role switch. On the
Cadence path a failed initial PD transaction can leave the role unset
[as reported on O6N](https://github.com/cixtech/cix-linux-main/issues/120).
The [pre-OS reads](https://github.com/gonciarz/gentoo-radxa-orion-o6n/tree/8757ad8cdae41d5529d29c704b2cdd54c3961668/tests/usb-c)
failed on I2C5 at 0x51. A response on I2C7 at 0x72 or a cached PHY
mode does not establish attachment, safe VBUS sourcing or orientation.
Keep the initial error and release the port. Do not force host mode
or infer working SuperSpeed, DisplayPort or PD negotiation.

The Cadence wrapper publishes role switching after setup and drains the
callbacks before removal. Recovery preserves the requested role error
and uses one power-loss marker sample. `60065` keeps a bound child's
controller powered during shutdown. The generic ACPI xHCI path has a
separate opt-in for Cadence stream contexts on affected controllers.

<details>
<summary>Patch files and applicability</summary>

| Version | Patch file | USE condition |
| --- | --- | --- |
| 7.3 | `7.3.x/vendor-0024-phy-cix-add-audited-usbdp-combo-phy.patch` | — |
| 7.4 | `7.4.x/vendor-0024-phy-cix-add-audited-usbdp-combo-phy.patch` | — |
| 6.18 | `6.18.x/vendor-0024-phy-cix-add-audited-usbdp-combo-phy.patch` | — |
| 6.18 | `6.18.x/vendor-0025-usb-cdns3-add-audited-sky1-platform-support.patch` | — |
| 7.3 | `7.3.x/vendor-0025-usb-cdns3-add-audited-sky1-platform-support.patch` | — |
| 7.4 | `7.4.x/vendor-0025-usb-cdns3-add-audited-sky1-platform-support.patch` | — |
| 7.3.11, 7.4.0 | `vendor-0026-usb-typec-rts5453-add-audited-driver.patch` | — |
| 6.18 | `6.18.x/vendor-0026-usb-typec-rts5453-add-audited-driver.patch` | — |
| 6.18 | `6.18.x/vendor-0027-soc-cix-arbitrate-acpi-usb-models.patch` | — |
| 7.3.11, 7.4.0 | `vendor-0027-soc-cix-arbitrate-acpi-usb-models.patch` | — |
| 6.18 | `6.18.x/vendor-0029-usb-cdns3-propagate-role-pm-errors.patch` | — |
| 6.18 | `6.18.x/60010-usb-cdns3-sky1-declare-phy-dependency.patch` | — |
| 7.3.11, 7.4.0 | `60010-usb-cdns3-sky1-declare-phy-dependency.patch` | — |
| 7.3 | `7.3.x/60020-usb-cadence-fix-resume-order-and-v2-marker.patch` | — |
| 7.4 | `7.4.x/60020-usb-cadence-fix-resume-order-and-v2-marker.patch` | — |
| 6.18 | `6.18.x/60020-usb-cadence-fix-resume-order-and-v2-marker.patch` | — |
| 7.3.11, 7.4.0 | `60030-usb-cdns3-retain-phy-ownership-on-unwind-failure.patch` | — |
| 6.18 | `6.18.x/60040-usb-cdns3-propagate-phy-mode-errors.patch` | — |
| 7.3 | `7.3.x/60040-usb-cdns3-propagate-phy-mode-errors.patch` | — |
| 7.4 | `7.4.x/60040-usb-cdns3-propagate-phy-mode-errors.patch` | — |
| All | `60050-usb-xhci-plat-add-acpi-cadence-stream-context-opt-in.patch` | — |
| 6.18 | `6.18.x/60060-usb-cdns3-publish-role-switch-after-controller-setup.patch` | — |
| 7.3 | `7.3.x/60060-usb-cdns3-publish-role-switch-after-controller-setup.patch` | — |
| 7.4 | `7.4.x/60060-usb-cdns3-publish-role-switch-after-controller-setup.patch` | — |
| 6.18 | `6.18.x/60061-usb-cdnsp-pci-own-core-per-bind.patch` | — |
| 6.18 | `6.18.x/60062-usb-cdns3-preserve-role-switch-errors.patch` | — |
| 7.3.11, 7.4.0 | `60062-usb-cdns3-preserve-role-switch-errors.patch` | — |
| 6.18 | `6.18.x/60063-usb-cdns3-pass-resume-power-loss-snapshot.patch` | — |
| 7.3 | `7.3.x/60063-usb-cdns3-pass-resume-power-loss-snapshot.patch` | — |
| 7.4 | `7.4.x/60063-usb-cdns3-pass-resume-power-loss-snapshot.patch` | — |
| 6.18 | `6.18.x/60064-usb-cdns3-avoid-recursive-runtime-resume.patch` | — |
| 7.3 | `7.3.x/60064-usb-cdns3-avoid-recursive-runtime-resume.patch` | — |
| 7.4 | `7.4.x/60064-usb-cdns3-avoid-recursive-runtime-resume.patch` | — |
| 6.18 | `6.18.x/60065-usb-cdns3-sky1-keep-wrapper-powered-for-bound-child-at-shutdown.patch` | — |
| 7.3.11, 7.4.0 | `60065-usb-cdns3-sky1-keep-wrapper-powered-for-bound-child-at-shutdown.patch` | — |
| 7.3.11, 7.4.0 | `60066-usb-cdns3-sky1-stub-acpi-child-check-for-dt-only-builds.patch` | — |
| 6.18 | `6.18.x/60067-usb-cdns3-borrow-sky1-dt-wrapper-data.patch` | — |
| 7.3.11, 7.4.0 | `60067-usb-cdns3-borrow-sky1-dt-wrapper-data.patch` | — |
| All | `60068-usb-typec-rts5453-recognise-sky1-fixed-host-c2.patch` | — |

</details>

## PCIe and IOMMU

The 6.18 Cadence host backport and Sky1 Device Tree fixes release ECAM
after stopping the root bus and link. On ACPI, Linux selects the generic
host description and avoids duplicate roots. `40046` recognises only
the exact firmware ECAM reservations already owned by PCI. `40093`
requires a parent I/O aperture before allowing downstream assignment.
Allocation alone cannot prove that port transactions reach a device.

The endpoint ASPM exceptions cover identified devices. SMMUv3 error
cleanup preserves the first owner when inserting a duplicate stream ID
fails. Actual PCIe translation depends on the firmware's IORT mappings.

<details>
<summary>Patch files and applicability</summary>

| Version | Patch file | USE condition |
| --- | --- | --- |
| 6.18 | `vendor:00301-PCI-cadence-Add-module-support-for-platform-controll.patch` | — |
| 6.18 | `vendor:00302-PCI-cadence-Split-PCIe-controller-header-file.patch` | — |
| 6.18 | `vendor:00303-PCI-cadence-Move-PCIe-RP-common-functions-to-a-separ.patch` | — |
| 6.18 | `6.18.x/vendor-00304-pci-cadence-add-hpa-host-support.patch` | — |
| 6.18 | `vendor:00305-PCI-sky1-Add-PCIe-host-support-for-CIX-Sky1.patch` | — |
| 6.18 | `6.18.x/vendor-00307-pci-sky1-fix-ecam-cleanup-on-probe-failure.patch` | — |
| 6.18 | `6.18.x/40046-acpi-demote-cix-sky1-ecam-duplicate-reservations.patch` | — |
| 7.3 | `7.3.x/40046-acpi-demote-cix-sky1-ecam-duplicate-reservations.patch` | — |
| 7.4 | `7.4.x/40046-acpi-demote-cix-sky1-ecam-duplicate-reservations.patch` | — |
| 6.18 | `6.18.x/40070-soc-cix-arbitrate-acpi-pcie-models.patch` | — |
| 7.3.11, 7.4.0 | `40070-soc-cix-arbitrate-acpi-pcie-models.patch` | — |
| 7.3.11, 7.4.0 | `40093-pci-cix-enable-root-port-io-window-assignment.patch` | — |
| 6.18 | `6.18.x/40093-pci-cix-enable-root-port-io-window-assignment.patch` | — |
| 6.18 | `6.18.x/40095-pci-sky1-teardown-root-bus-and-link.patch` | — |
| 7.3.11, 7.4.0 | `40095-pci-sky1-teardown-root-bus-and-link.patch` | — |
| 6.18 | `6.18.x/80070-pci-disable-aspm-for-sky1-smmu-faulting-endpoints.patch` | — |
| 7.3 | `7.3.x/80070-pci-disable-aspm-for-sky1-smmu-faulting-endpoints.patch` | — |
| 7.4 | `7.4.x/80070-pci-disable-aspm-for-sky1-smmu-faulting-endpoints.patch` | — |
| 7.3 | `7.3.x/80080-iommu-arm-smmu-v3-fix-duplicate-stream-cleanup.patch` | — |
| 7.4 | `7.4.x/80080-iommu-arm-smmu-v3-fix-duplicate-stream-cleanup.patch` | — |

</details>

## Networking and Bluetooth

The O6 preset uses Realtek's RTL8126 driver based on release 10.018.00.
O6N uses r8169. Both can recognise RTL8126, so only one can own a device.
The imported driver includes DMA mapping, shutdown, RSS and S0 wake
fixes. It omits raw register writes and factory tests. Its normal
resume worker no longer reports a transmit timeout. The reset worker
restores the saved receive DMA addresses before handing descriptors back
to the controller. An unprocessed RSS completion can overwrite the address
in the descriptor.

Patch 80039 fixes a tally DMA lifecycle defect reproduced in the
driver regression test. Statistics readers could issue a counter dump
before the link worker enabled RX or during a NIC reset. The driver
now closes the gate under the statistics lock before reset and on
shutdown. It releases the lock before polling for reset completion
and permits dumps again after issuing the RX start command.

O6 reproduced strict SMMU translation faults on port 31 at IOVA zero
without an IP address, including on 7.3.9 with firmware networking
omitted. Both 6.18.71 and 7.4.0 reproduced them with the receive reset
fix on 4 KiB pages. The first event preceded link work on both boots.
The DMA producer remains unidentified. No physical evidence links
these faults to tally DMA or establishes that 80039 prevents them.
Keep strict translation enabled. Unrestricted wired operation remains
unqualified.

On the current releases, rtw89 and r8126 use BAR 2 and r8169 uses the
first memory BAR. They can run without a PCI I/O aperture and clear
inherited I/O decoding. The other changes cover unreadable optional VPD,
Wi-Fi rfkill, Realtek ACPI calls, Bluetooth errors and Cadence MACB.
The Linux bridge reports its missing netfilter hook on first use.

<details>
<summary>Patch files and applicability</summary>

| Version | Patch file | USE condition |
| --- | --- | --- |
| 7.3 | `7.3.x/50030-net-bridge-warn-for-missing-netfilter-on-first-device.patch` | — |
| 7.4 | `7.4.x/50030-net-bridge-warn-for-missing-netfilter-on-first-device.patch` | — |
| 6.18 | `6.18.x/50030-net-bridge-warn-for-missing-netfilter-on-first-device.patch` | — |
| All | `80000-pci-rtl8126-disable-unreadable-vpd-quietly.patch` | — |
| 6.18 | `6.18.x/80010-rtw89-disable-hw-rfkill-polling-on-orion-o6.patch` | — |
| 7.3 | `7.3.x/80010-rtw89-disable-hw-rfkill-polling-on-orion-o6.patch` | — |
| 7.4 | `7.4.x/80010-rtw89-disable-hw-rfkill-polling-on-orion-o6.patch` | — |
| 6.18 | `6.18.x/80020-rtw89-check-acpi-dsm-before-evaluating.patch` | — |
| 7.3.11, 7.4.0 | `80020-rtw89-check-acpi-dsm-before-evaluating.patch` | — |
| 6.18 | `6.18.x/80021-rtw89-use-only-mmio.patch` | — |
| 7.3 | `7.3.x/80021-rtw89-use-only-mmio.patch` | — |
| 7.4 | `7.4.x/80021-rtw89-use-only-mmio.patch` | — |
| 6.18 | `6.18.x/80025-cadence-macb-add-sky1-firmware-matches.patch` | — |
| 7.3 | `7.3.x/80025-cadence-macb-add-sky1-firmware-matches.patch` | — |
| 7.4 | `7.4.x/80025-cadence-macb-add-sky1-firmware-matches.patch` | — |
| 6.18 | `6.18.x/80030-net-realtek-import-r8126-driver.patch` | — |
| 7.3.11, 7.4.0 | `80030-net-realtek-import-r8126-driver.patch` | — |
| All | `80031-net-realtek-r8126-prefer-performance-core-irqs.patch` | — |
| All | `80032-net-realtek-r8126-remove-vendor-engineering-interfaces.patch` | — |
| All | `80033-net-realtek-r8126-remove-unused-tail-pointer-reader.patch` | — |
| All | `80035-net-realtek-r8126-demote-routine-reset-message.patch` | — |
| All | `80036-r8126-use-only-mmio.patch` | — |
| 6.18 | `6.18.x/80037-r8169-use-only-mmio.patch` | — |
| 7.3 | `7.3.x/80037-r8169-use-only-mmio.patch` | — |
| 7.4 | `7.4.x/80037-r8169-use-only-mmio.patch` | — |
| All | `80038-r8126-restore-rx-dma-addresses-on-reset.patch` | — |
| All | `80039-r8126-gate-tally-dma-across-nic-reset.patch` | — |

</details>

## Panthor GPU

The Mali GPU uses the ACPI power resource and SCMI performance domain.
Linux 7.4 creates fresh Linlon plane and CRTC state through the DRM
atomic state constructors. DPTX holds the eDP panel reference until DRM
releases the display resources.

On matching Sky1 systems Linux performs CPU cache maintenance for the
CIXH5000 GPU, including with older native firmware. Panthor selects
ACE-Lite signalling separately when the GPU supports it.

On 6.18 and 7.4, heap growth returns the chunk allocated by that request,
GPU fault messages omit physical addresses, and engine time accounting
avoids overflow during conversion to nanoseconds. On Sky1, Panthor
disables system cache allocation before powering up the GPU L2 cache.
This keeps shared buffers accessible to display clients outside the
system cache without changing GPU page attributes. On 7.4 the optional
shader mask can be absent when NVMEM support is disabled. Linux 6.18
now unmaps a GPU address space before reassigning it to another VM,
matching 7.4. A failed disable leaves the previous owner recorded.

Linux 7.4 rejects DMA-BUF export of buffers created with
`DRM_PANTHOR_BO_WB_MMAP`. Use ordinary allocations for shared buffers.
Write-back mappings remain available for private buffers. Linux 6.18
does not expose this flag.

On the Orion O6, Linux 7.4 with 4 KiB pages and Panthor 1.9 passed
headless rendering, NV12 and P010 uploads, Rusticl OpenCL 3.0 numerical
tests and PanVK Vulkan 1.4 compute with Mesa 26.3.2 and the upstream
Mali arch12.8 firmware. These checks did not exercise protected content,
display scanout or direct VPU buffer import. A separate O6 test on
7.4 with 4 KiB pages shared MVX DMA-BUFs with Panthor. Full and cropped
readbacks matched for 12 NV12 and 12 P010 frames, including reused
slots. The trace accounted for all buffer attachments and detachments.

When interpreting GPU clocks on this O6, the ACPI name `gpu_clk_core`
selects SCMI clock 31 (`gpu_top`). Clock 32 (`gpu_core`) is named
`gpu_clk_stacks`. Panthor logs the former at probe. Devfreq instead
uses the nominal frequencies of performance domain 0. In an offline
replay of the tested firmware, levels 72, 216 and 350 all returned
350 MHz for both clocks. Check both clock providers separately when
measuring rates. Devfreq load reflects scheduler busy time.

<details>
<summary>Patch files and applicability</summary>

| Version | Patch file | USE condition |
| --- | --- | --- |
| 6.18 | `6.18.x/vendor-0011-drm-panthor-add-sky1-acpi-support.patch` | — |
| 7.3 | `7.3.x/vendor-0011-drm-panthor-add-sky1-acpi-support.patch` | — |
| 7.4 | `7.4.x/vendor-0011-drm-panthor-add-sky1-acpi-support.patch` | — |
| 6.18 | `6.18.x/70200-drm-panthor-declare-scmi-perf-softdep.patch` | — |
| 7.3 | `7.3.x/70200-drm-panthor-declare-scmi-perf-softdep.patch` | — |
| 7.4 | `7.4.x/70200-drm-panthor-declare-scmi-perf-softdep.patch` | — |
| 6.18 | `6.18.x/90210-drm-panthor-correct-sky1-acpi-dma-coherency.patch` | — |
| 7.3.11, 7.4.0 | `90210-drm-panthor-correct-sky1-acpi-dma-coherency.patch` | — |
| 6.18 | `6.18.x/90211-drm-panthor-return-the-allocated-heap-chunk.patch` | — |
| 7.4 | `7.4.x/90211-drm-panthor-return-the-allocated-heap-chunk.patch` | — |
| 6.18 | `6.18.x/90212-drm-panthor-omit-global-fault-addresses.patch` | — |
| 7.4 | `7.4.x/90212-drm-panthor-omit-global-fault-addresses.patch` | — |
| 6.18 | `6.18.x/90213-drm-panthor-avoid-engine-time-overflow.patch` | — |
| 7.4 | `7.4.x/90213-drm-panthor-avoid-engine-time-overflow.patch` | — |
| 7.4 | `7.4.x/90214-drm-panthor-allow-absent-nvmem-provider.patch` | — |
| 6.18 | `6.18.x/90215-drm-panthor-avoid-sky1-system-cache-allocation.patch` | — |
| 7.4 | `7.4.x/90215-drm-panthor-avoid-sky1-system-cache-allocation.patch` | — |
| 7.4 | `7.4.x/90216-drm-panthor-keep-write-back-mappings-private.patch` | — |
| 6.18 | `6.18.x/90217-drm-panthor-unmap-an-address-space-before-reuse.patch` | — |

</details>

## Display and DisplayPort

The CIX Linlon display and DPTX drivers register a single DRM card once
all enabled display components have bound. The 64-bit DRM plane mask
covers planes above index 31. Atomic validation checks formats, split
width and writeback geometry. Shared display and transmitter resets run
once per atomic operation.

The driver checks adapter register bounds and honours clock, reset and
AUX failures. An idle link need not retrain. The late-sink fixes recover
single-stream displays after resume and drain pending hotplug work
before teardown.

<details>
<summary>Patch files and applicability</summary>

| Version | Patch file | USE condition |
| --- | --- | --- |
| All | `vendor:00100-drm-add-cix-linlon-dp-driver.patch` | — |
| 7.3 | `7.3.x/vendor-00101-drm-linlondp-merge-updates-from-26q2.patch` | — |
| 7.4 | `7.4.x/vendor-00101-drm-linlondp-merge-updates-from-26q2.patch` | — |
| 6.18 | `vendor:00101-drm-linlondp-merge-updates-from-26q2.patch` | — |
| 6.18 | `vendor:00102-drm-widen-plane-mask-to-64-bits.patch` | — |
| All | `vendor:0043-DPTSW-19618-linlon-dp-Set-AFBC-32x8-to-the-highest-p.patch` | — |
| All | `vendor:1001-linlondp-fix-build-of-debugfs.patch` | — |
| All | `vendor:1002-linlondp-add-missing-headers.patch` | — |
| All | `vendor:1003-linlondp-add-api-fix-up-to-6.18.patch` | — |
| All | `vendor:1004-linlondp-disable-enable_render-by-default.patch` | — |
| All | `vendor:1005-linlondp-set-DRM_FBDEV_DMA_DRIVER_OPS-for-linlondp-kms-driver.patch` | — |
| 6.18.71, 7.3.11 | `vendor:1006-drm-panel-add-fwnode_drm_find_panel.patch` | — |
| 7.4 | `7.4.x/vendor-1006-drm-panel-add-fwnode-drm-find-panel.patch` | — |
| 7.4 | `7.4.x/90230-drm-cix-create-plane-and-crtc-state.patch` | — |
| All | `vendor:1007-fix-26q2-linlondp-for-mainline.patch` | — |
| 7.3.11, 7.4.0 | `vendor:1008-linlondp-add-api-fix-up-to-v7.1.patch` | — |
| 7.3.11, 7.4.0 | `vendor-1008-10-drm-cix-fix-build-warnings.patch` | — |
| 6.18 | `vendor:1009-linlondp-fix-WERROR.patch` | — |
| All | `70020-drm-cix-gate-virtual-encoder-build.patch` | — |
| 6.18 | `6.18.x/70030-drm-cix-dptx-make-extra-stream-clocks-optional.patch` | — |
| 7.3.11, 7.4.0 | `70030-drm-cix-dptx-make-extra-stream-clocks-optional.patch` | — |
| All | `70080-drm-cix-remove-unused-dptx-cadence-phy-kconfig.patch` | — |
| All | `70105-drm-cix-linlon-dp-tighten-private-include-flags.patch` | — |
| All | `70120-drm-cix-demote-internal-tbu-noop-logs.patch` | — |
| 6.18 | `6.18.x/70130-drm-cix-retain-safe-display-improvements.patch` | — |
| 7.3.11, 7.4.0 | `70130-drm-cix-retain-safe-display-improvements.patch` | — |
| 6.18 | `6.18.x/70135-drm-cix-remove-unsafe-engineering-interfaces.patch` | — |
| 7.3.11, 7.4.0 | `70135-drm-cix-remove-unsafe-engineering-interfaces.patch` | — |
| 6.18 | `6.18.x/70140-drm-cix-fix-gcc15-clang21-w1-findings.patch` | — |
| 7.3.11, 7.4.0 | `70140-drm-cix-fix-gcc15-clang21-w1-findings.patch` | — |
| 7.3.11, 7.4.0 | `70141-drm-cix-use-current-panel-orientation-helper.patch` | — |
| 7.3 | `7.3.x/70150-drm-support-up-to-64-planes.patch` | — |
| 7.4 | `7.4.x/70150-drm-support-up-to-64-planes.patch` | — |
| All | `70160-drm-cix-dptx-fix-audio-eld-and-shutdown.patch` | — |
| 6.18 | `6.18.x/70170-drm-cix-linlon-propagate-aclk-errors.patch` | — |
| 7.3.11, 7.4.0 | `70170-drm-cix-linlon-propagate-aclk-errors.patch` | — |
| 6.18 | `6.18.x/70180-drm-cix-dptx-propagate-reset-lookup-errors.patch` | — |
| 7.3.11, 7.4.0 | `70180-drm-cix-dptx-propagate-reset-lookup-errors.patch` | — |
| 6.18 | `6.18.x/70190-drm-cix-dptx-fix-aux-retry-accounting.patch` | — |
| 7.3.11, 7.4.0 | `70190-drm-cix-dptx-fix-aux-retry-accounting.patch` | — |
| 6.18 | `6.18.x/70195-drm-cix-dptx-fix-mst-lock-leaks.patch` | — |
| 7.3.11, 7.4.0 | `70195-drm-cix-dptx-fix-mst-lock-leaks.patch` | — |
| 6.18 | `6.18.x/70196-drm-cix-wait-for-acpi-dpu-components.patch` | — |
| 7.3.11, 7.4.0 | `70196-drm-cix-wait-for-acpi-dpu-components.patch` | — |
| 6.18 | `6.18.x/70198-drm-cix-sequence-dpu-clocks-and-recovery.patch` | — |
| 7.3.11, 7.4.0 | `70198-drm-cix-sequence-dpu-clocks-and-recovery.patch` | — |
| 6.18 | `6.18.x/70199-drm-cix-enforce-trm-display-restrictions.patch` | — |
| 7.3.11, 7.4.0 | `70199-drm-cix-enforce-trm-display-restrictions.patch` | — |
| 6.18 | `6.18.x/70201-drm-cix-scope-recovery-to-atomic-commit.patch` | — |
| 7.3.11, 7.4.0 | `70201-drm-cix-scope-recovery-to-atomic-commit.patch` | — |
| 6.18 | `6.18.x/70202-drm-cix-check-gop-flush-before-reset.patch` | — |
| 7.3.11, 7.4.0 | `70202-drm-cix-check-gop-flush-before-reset.patch` | — |
| 6.18 | `6.18.x/70203-drm-cix-propagate-dptx-connect-failures.patch` | — |
| 7.3.11, 7.4.0 | `70203-drm-cix-propagate-dptx-connect-failures.patch` | — |
| 6.18 | `6.18.x/70204-drm-cix-bound-display-adapter-register-access.patch` | — |
| 7.3.11, 7.4.0 | `70204-drm-cix-bound-display-adapter-register-access.patch` | — |
| 6.18 | `6.18.x/70205-drm-cix-skip-idle-link-maintenance-and-resume-clients.patch` | — |
| 7.3.11, 7.4.0 | `70205-drm-cix-skip-idle-link-maintenance-and-resume-clients.patch` | — |
| 6.18 | `6.18.x/70206-drm-cix-drain-hpd-and-recover-late-sst-sinks.patch` | — |
| 7.3.11, 7.4.0 | `70206-drm-cix-drain-hpd-and-recover-late-sst-sinks.patch` | — |

</details>

## DMA350 and PCM buffers

DMA350 tracks submitted and paused transfers and serialises interrupt
acknowledgement with descriptor ownership. A failed suspend reset keeps
the clock on. Normal completion of a finite transfer needs an idle
channel and a final command without a successor. A channel that cannot
confirm a stop keeps its command links and rejects new work. Pending
callbacks drain before release. Healthy channels remain available.

Cyclic PCM retains the coherent pages until termination is confirmed.
Multichannel I²S resets the selected FIFO during preparation after a
successful stop. The ACPI CSRT request range 32–63 covers the five DP
transmit requests 42, 44, 46, 48 and 50. HDA uses its own DMA path.

`73069` supplies private memory copies on FCH and AUDSS using direct
DMA. Fills require Wrap support. DMA350 owns both buffers through
verification and retains them if the stop fails. Slave scatter/gather,
shared payloads and UART DMA remain unavailable on Sky1.

<details>
<summary>Patch files and applicability</summary>

| Version | Patch file | USE condition |
| --- | --- | --- |
| 6.18 | `6.18.x/vendor-0016-dma-arm-dma350-add-audited-cix-support.patch` | — |
| 7.3 | `7.3.x/vendor-0016-dma-arm-dma350-add-audited-cix-support.patch` | — |
| 7.4 | `7.4.x/vendor-0016-dma-arm-dma350-add-audited-cix-support.patch` | — |
| 6.18 | `6.18.x/30230-dmaengine-arm-dma350-handle-reset-failure-on-suspend.patch` | — |
| 7.3.11, 7.4.0 | `30230-dmaengine-arm-dma350-handle-reset-failure-on-suspend.patch` | — |
| All | `30235-dmaengine-arm-dma350-report-submitted-cookies.patch` | — |
| All | `30240-dmaengine-arm-dma350-serialize-stop-and-interrupts.patch` | — |
| All | `30245-dmaengine-arm-dma350-preserve-terminal-errors.patch` | — |
| All | `30250-dmaengine-arm-dma350-recognize-finite-transfer-completion.patch` | — |
| All | `30255-dmaengine-arm-dma350-reject-work-on-quarantined-channels.patch` | — |
| All | `30260-dmaengine-arm-dma350-arm-interrupts-for-fresh-direct-commands.patch` | — |
| All | `30265-dmaengine-arm-dma350-drain-callbacks-after-final-stop.patch` | — |
| 6.18 | `6.18.x/73067-dmaengine-retain-unquiesced-sky1-pcm-payloads.patch` | — |
| 7.3 | `7.3.x/73067-dmaengine-retain-unquiesced-sky1-pcm-payloads.patch` | — |
| 7.4 | `7.4.x/73067-dmaengine-retain-unquiesced-sky1-pcm-payloads.patch` | — |
| All | `73068-asoc-cix-check-dma-before-directional-fifo-prepare.patch` | — |
| 6.18 | `6.18.x/73069-dmaengine-own-private-sky1-memory-transfers.patch` | — |
| 7.3 | `7.3.x/73069-dmaengine-own-private-sky1-memory-transfers.patch` | — |
| 7.4 | `7.4.x/73069-dmaengine-own-private-sky1-memory-transfers.patch` | — |

</details>

## HDA and digital audio

The Sky1 HDA and ASoC changes cover DMA, codec setup, physical jack
detection, power loss and the DisplayPort audio routes. O6 restores
codec coefficients after power loss. Jack polling defaults to 1000 ms.
The ORAPI 6P amplifier and stream verb ordering is specific to that
codec. Single-channel I²S serialises capture and playback changes to
avoid disabling an active peer.

<details>
<summary>Patch files and applicability</summary>

| Version | Patch file | USE condition |
| --- | --- | --- |
| 6.18 | `6.18.x/vendor-0013-sound-hda-cix-add-audited-sky1-support.patch` | — |
| 7.3 | `7.3.x/vendor-0013-sound-hda-cix-add-audited-sky1-support.patch` | — |
| 7.4 | `7.4.x/vendor-0013-sound-hda-cix-add-audited-sky1-support.patch` | — |
| 7.3.11, 7.4.0 | `vendor-0022-sound-soc-add-cix-soc-support.patch` | — |
| 6.18 | `6.18.x/vendor-0022-sound-soc-cix-retain-platform-base.patch` | — |
| 6.18 | `6.18.x/vendor-0071-alsa-hda-realtek-fix-cix-board-verb-order.patch` | — |
| 7.3 | `7.3.x/vendor-0071-alsa-hda-realtek-split-orapi-6p-amp-verbs.patch` | — |
| 7.4 | `7.4.x/vendor-0071-alsa-hda-realtek-split-orapi-6p-amp-verbs.patch` | — |
| 6.18 | `6.18.x/73050-sound-soc-cix-harden-audio-paths.patch` | — |
| 7.3.11, 7.4.0 | `73050-sound-soc-cix-harden-audio-paths.patch` | — |
| 6.18 | `6.18.x/73060-sound-cix-declare-runtime-provider-dependencies.patch` | — |
| 7.3.11, 7.4.0 | `73060-sound-cix-declare-runtime-provider-dependencies.patch` | — |
| All | `73066-sound-soc-cix-serialize-single-channel-stream-control.patch` | — |
| 6.18 | `6.18.x/73070-alsa-hda-cix-configure-jack-polling.patch` | — |
| 7.3.11, 7.4.0 | `73070-alsa-hda-cix-configure-jack-polling.patch` | — |
| All | `90061-soc-cix-describe-sky1-audss-ddr-window.patch` | — |
| 6.18 | `6.18.x/90062-sound-dma-bound-sky1-audss-transfers.patch` | — |
| 7.3 | `7.3.x/90062-sound-dma-bound-sky1-audss-transfers.patch` | — |
| 7.4 | `7.4.x/90062-sound-dma-bound-sky1-audss-transfers.patch` | — |

</details>

## HiFi5 XAF and Sound Open Firmware

The EFI stub and early Linux checks protect the DSP memory. If the
memory is unavailable Linux can continue with the affected DSP services
disabled. See [HiFi5 memory ownership](ACPI_TABLE_UPGRADE.md#orion-hifi5-memory-ownership).

The XAF remote processor supports CIXH6000 and the 16 MiB DSP DMA heap.
Applications explicitly start the DSP using compatible
[XAF firmware](https://archive.cixtech.com/debian/pool/main/c/cix-audio-dsp/cix-audio-dsp_2.0.0_arm64.deb).
The alternative Linux 7.3 and 7.4 SOF IPC3 driver requires compatible doorbells,
SRAM and a coherent pool. It supports the
[CIX SOF firmware](https://archive.cixtech.com/debian/pool/main/c/cix-audio-sof/cix-audio-sof_2.0.0_arm64.deb)
and a codec-free topology derived from
[SOF 2.11.2](https://github.com/thesofproject/sof/tree/v2.11.2/tools/topology/topology1).
The loopback PCM returns processed samples through capture. This tests
DSP processing independently of physical codecs. Host page encoding
stays at 4 KiB even on a large-page kernel.

<details>
<summary>Patch files and applicability</summary>

| Version | Patch file | USE condition |
| --- | --- | --- |
| 6.18 | `6.18.x/vendor-0009-remoteproc-cix-sky1-add-audited-hifi5-support.patch` | — |
| 7.3 | `7.3.x/vendor-0009-remoteproc-cix-sky1-add-audited-hifi5-support.patch` | — |
| 7.4 | `7.4.x/vendor-0009-remoteproc-cix-sky1-add-audited-hifi5-support.patch` | — |
| 7.3 | `7.3.x/vendor-0021-sound-soc-cix-sky1-add-audited-sof-support.patch` | — |
| 7.4 | `7.4.x/vendor-0021-sound-soc-cix-sky1-add-audited-sof-support.patch` | — |
| 7.3 | `7.3.x/vendor-0023-sound-sof-clean-up-debugfs-lifetime.patch` | — |
| 7.4 | `7.4.x/vendor-0023-sound-sof-clean-up-debugfs-lifetime.patch` | — |
| 6.18.71, 7.3.11 | `90219-arm64-add-orion-o6-hifi5-ownership-policy.patch` | — |
| 7.4 | `7.4.x/90219-arm64-add-orion-o6-hifi5-ownership-policy.patch` | — |
| 6.18 | `6.18.x/90220-arm64-quarantine-orion-o6-legacy-hifi5-memory.patch` | — |
| 7.3 | `7.3.x/90220-arm64-quarantine-orion-o6-legacy-hifi5-memory.patch` | — |
| 7.4 | `7.4.x/90220-arm64-quarantine-orion-o6-legacy-hifi5-memory.patch` | — |
| 6.18 | `6.18.x/90221-arm64-preserve-orion-hifi5-aperture-compatibly.patch` | — |
| 7.3 | `7.3.x/90221-arm64-preserve-orion-hifi5-aperture-compatibly.patch` | — |
| 7.4 | `7.4.x/90221-arm64-preserve-orion-hifi5-aperture-compatibly.patch` | — |

</details>

## Linlon MVX video

The [CIX VPU driver](https://github.com/cixtech/cix_opensource__vpu_driver/tree/p1_7.0_v1.0.2)
provides encode, decode and JPEG/MJPEG devices. The SCMI provider
reports VPU frequency even when the APB clock is gated. Pending policy
changes take effect before the VPU resumes.

Buffer checks cover offset bitstreams, failed MMU allocations, partial
streams and asynchronous firmware errors. Busy scheduler mappings
survive a failed suspend. The private RRC-DQP controls remain outside
the supported userspace ABI.

On the maintained lines, full-frame decoder selection keeps all visible
columns, including at widths such as 854. Applications can request extra
pitch in `bytesperline`. A trial format does not change the pitch of an
existing allocation. After a source change, check each returned stride,
plane count and size before reusing buffers. A decoder crop that changes
the layout requires releasing the capture buffers first.

The [O6N tests](https://github.com/matsta10/orion-o6n-linux/tree/6a9ee49d72f7a6886ce245c529e473b019abf9ec/vpu)
and [Robert Gonciarz’s VPU work](https://github.com/gonciarz/gentoo-radxa-orion-o6n/tree/c7437fe5c6631396313e063f81d2eff306e089f0/media-video/cix-vpu-driver/files)
informed these changes. CIX VA-API expects separate luma and chroma
descriptors for NV12. Changing that convention unconditionally breaks
existing clients. Check the negotiated plane count even for P010.

Before the decoder has a stream size, TRY_FMT uses the requested frame
dimensions. Sky1 VP8 decoding advertises up to 4096×4096, with the old
2048×2048 encoder limit. The [VP8 measurements](https://github.com/cixtech/cix_opensource__vpu_driver/issues/5)
and [O6N tests](https://github.com/gonciarz/gentoo-radxa-orion-o6n/tree/f2976e14c0d6bb9fee65fafb293e839ca621c967/docs/vpu-results.md)
are downstream evidence. The decoder limits MMAP pools to leave room
for firmware allocations. If the sequence budget cannot fit the minimum
number of padded frames, MMAP allocation fails with `ENOSPC`. DMA-BUF
import slots retain their own limits.

For NV12, NV21, YUV420 and P010 request zero or one memory plane for a
single buffer. The chroma follows the full luma allocation. Prefer explicit
NV12M, NV21M, YUV420M or the CIX M010 for separate planes. Explicit
two- or three-plane requests with the old CIX FourCCs remain supported.
For legacy NV12 decoder capture, CIX VA-API 2.0.0 supplies two exact
component lengths on one page-rounded DMA-BUF. Both offsets are zero.
The driver checks the shared mapping and places UV after the full Y plane.
This convention does not apply to NV12M.

On 6.18.71 the O6 VA client queued four raw capture buffers before
STOP. The decoder requires eight before videobuf2 starts that queue,
so the trial did not establish whether the packed import works. On
7.4 this startup threshold is zero. The firmware's minimum pool size
still applies.

Check the returned format, pitches, buffer count and sizes after every
source change. If streaming with sufficient compatible buffers, resume
with DEC_CMD_START. Otherwise restart CAPTURE with a new pool.

On 6.18 and 7.4, a short encode can finish submitting frames before the
codec firmware loads. The driver defers an encoder STOP received during
startup until it has submitted the queued frames and capture buffers.
This avoids returning an empty final buffer before encoding starts.

STREAMOFF checks the firmware flush and outstanding buffer count.
A failed flush terminates the session before handing buffers back.
If hardware never acknowledges termination, teardown can remain blocked
to keep the DMA mappings alive. No automatic device reset is attempted.

During an active decoder source change, keep interpreting old CAPTURE
buffers using their original layout through V4L2_BUF_FLAG_LAST. The
marker may be empty. A source-change event can precede old pictures.
Release callbacks may return old slots during the drain. Reconfigure
incompatible layouts with STREAMOFF and a new CAPTURE pool.

On O6, the 6.18.71 tests with 4 KiB pages drained 896×480 H.264 through
an empty LAST before allocating a new 1366×768 pool. Eight 7680×4320
Main10 frames matched software P010 references. The separate 64 KiB
tests covered 848-wide YUV420 and 854-wide M010. Encoder checks covered
STOP before firmware readiness, empty input, restart and delayed
CAPTURE with a preserved picture timestamp.

<details>
<summary>Patch files and applicability</summary>

| Version | Patch file | USE condition |
| --- | --- | --- |
| 6.18 | `6.18.x/70990-media-cix-import-and-integrate-mvx-vpu-driver.patch` | — |
| 7.3.11, 7.4.0 | `70990-media-cix-import-and-integrate-mvx-vpu-driver.patch` | — |
| All | `71050-cix-mvx-enable-jpeg-mjpeg-devices.patch` | — |
| All | `71060-cix-mvx-port-sky1p-reset-sequencing.patch` | — |
| All | `71070-cix-mvx-set-scmi-perf-state-for-devfreq.patch` | — |
| 7.3.11, 7.4.0 | `71080-cix-mvx-uplift-selected-2026q2-fixes.patch` | — |
| 7.3.11, 7.4.0 | `71090-cix-mvx-uplift-p1-7.0-v1.0.2-core-fixes.patch` | — |
| 7.3.11, 7.4.0 | `71100-cix-mvx-uplift-p1-7.0-v1.0.2-session-api.patch` | — |
| 6.18 | `6.18.x/71110-cix-mvx-fix-source-quality.patch` | — |
| 7.3.11, 7.4.0 | `71110-cix-mvx-fix-source-quality.patch` | — |
| 6.18 | `6.18.x/71120-cix-mvx-harden-dma-firmware-lifetime-and-devfreq.patch` | — |
| 7.3.11, 7.4.0 | `71120-cix-mvx-harden-dma-firmware-lifetime-and-devfreq.patch` | — |
| 6.18 | `6.18.x/71130-cix-mvx-remove-unsafe-kernel-buffer-dump.patch` | — |
| 7.3.11, 7.4.0 | `71130-cix-mvx-remove-unsafe-kernel-buffer-dump.patch` | — |
| 6.18 | `6.18.x/71150-cix-mvx-fix-single-planar-dmabuf-capture.patch` | — |
| 7.3.11, 7.4.0 | `71150-cix-mvx-fix-single-planar-dmabuf-capture.patch` | — |
| 6.18 | `6.18.x/71160-cix-mvx-harden-fault-and-lifecycle-recovery.patch` | — |
| 7.3.11, 7.4.0 | `71160-cix-mvx-harden-fault-and-lifecycle-recovery.patch` | — |
| 6.18 | `6.18.x/71170-cix-mvx-reject-unsafe-suspend-and-pm-faults.patch` | — |
| 7.3.11, 7.4.0 | `71170-cix-mvx-reject-unsafe-suspend-and-pm-faults.patch` | — |
| 6.18 | `6.18.x/71175-cix-mvx-map-only-firmware-text-pages.patch` | — |
| 6.18 | `6.18.x/71180-cix-mvx-validate-capture-layout-and-restore-full-crop.patch` | — |
| 7.4 | `7.4.x/71180-cix-mvx-validate-capture-layout-and-restore-full-crop.patch` | — |
| 6.18 | `6.18.x/71185-cix-mvx-negotiate-unknown-size-vp8-and-mmap-limits.patch` | — |
| 7.4 | `7.4.x/71185-cix-mvx-negotiate-unknown-size-vp8-and-mmap-limits.patch` | — |
| 6.18 | `6.18.x/71190-cix-mvx-support-single-buffer-yuv420-and-p010.patch` | — |
| 7.4 | `7.4.x/71190-cix-mvx-support-single-buffer-yuv420-and-p010.patch` | — |
| 6.18 | `6.18.x/71195-cix-mvx-defer-encoder-stop-during-firmware-load.patch` | — |
| 7.4 | `7.4.x/71195-cix-mvx-defer-encoder-stop-during-firmware-load.patch` | — |
| 6.18 | `6.18.x/71200-cix-mvx-fence-firmware-before-returning-buffers.patch` | — |
| 7.4 | `7.4.x/71200-cix-mvx-fence-firmware-before-returning-buffers.patch` | — |
| 6.18 | `6.18.x/71205-cix-mvx-drain-active-decoder-source-changes.patch` | — |
| 7.4 | `7.4.x/71205-cix-mvx-drain-active-decoder-source-changes.patch` | — |
| 6.18 | `6.18.x/71210-cix-mvx-reject-impossible-decoder-mmap-pools.patch` | — |
| 7.4 | `7.4.x/71210-cix-mvx-reject-impossible-decoder-mmap-pools.patch` | — |
| 6.18 | `6.18.x/71215-cix-mvx-validate-shared-nv12-component-imports.patch` | — |
| 7.4 | `7.4.x/71215-cix-mvx-validate-shared-nv12-component-imports.patch` | — |
| 6.18 | `6.18.x/71220-cix-mvx-serialize-firmware-subscription-and-cancellation.patch` | — |
| 7.4 | `7.4.x/71220-cix-mvx-serialize-firmware-subscription-and-cancellation.patch` | — |
| 6.18 | `6.18.x/71225-cix-mvx-complete-encoder-drain-across-queue-startup.patch` | — |
| 7.4 | `7.4.x/71225-cix-mvx-complete-encoder-drain-across-queue-startup.patch` | — |

</details>

## ArmChina NPU

The [R2P1](https://github.com/cixtech/cix_opensource__npu_driver/tree/p1_v2.0.0)
and [R2P0](https://github.com/cixtech/cix_opensource__npu_driver/commit/3423c0463886d32bf3e0c55bf8528adcc9589c96)
drivers expose the same device with different userspace interfaces.
See [switching NPU drivers](README.md#switching-npu-drivers).

The Sky1 V3 allocator supports four ASIDs by default and keeps task
control blocks in ASID 0. The module setting `v3_asid_arenas=N` selects
the single-ASID path at load time. BIND supports driver-owned and
page-backed system RAM. Imported DMA-BUFs may span several fragments
when the driver owns the device address mapping. Peer-to-peer exporters
are unsupported. The changes also protect live jobs and buffers during
errors, close and power transitions.

On 6.18 and 7.4, R2P1 publishes the edited descriptor chain before
dispatch. Prepare shared inputs before submitting overlapping jobs on
one file and wait for the batch before writing, reading or freeing its
buffers. P1 has no per-job payload list. Use DMA-BUF CPU access brackets
and coordinate other devices explicitly. A failed dispatch can leave a
live chain. Stop submitting on errors. Failed pool shutdown retains the
buffers and can delay close or device removal indefinitely. The driver
rejects idle with pending error, fault or exception bits. Clean pool
status alone does not prove that DMA has drained on Sky1. Private streaming
payloads are tracked per open. The driver groups adjacent IOVA ranges
for translation sync and unlink, keeping each TCB separate. Distinct
opens may queue work together. All links stay pinned through pool stop.
An unresolved stop or failed live link wakes affected opens with POLLERR.
Treat this as an error and leave the buffers untouched. A poll error
does not transfer ownership or generate a completion record.

After DESTROY and IRQ synchronization, R2P1 rechecks idle, pool and IRQ
events and command failure before clearing the pool. This includes a
signal without an interrupt level bit. An inconsistent observation keeps
the chain pinned and reports the failed stop to its owners.

On powered resume the R2P1 driver checks each idle pool after restoring
the clusters. It restores the normal core and cluster interrupt mask if
lost and verifies the readback before admitting work. A pending event or
failed readback prevents submission. R2P0 uses its own scheduler.

<details>
<summary>Patch files and applicability</summary>

| Version | Patch file | USE condition |
| --- | --- | --- |
| 6.18 | `6.18.x/71500-misc-armchina-npu-import-sky1-driver.patch` | — |
| 7.3 | `7.3.x/71500-misc-armchina-npu-import-sky1-driver.patch` | — |
| 7.4 | `7.4.x/71500-misc-armchina-npu-import-sky1-driver.patch` | — |
| All | `71510-misc-armchina-npu-harden-raw-register-io.patch` | — |
| All | `71520-misc-armchina-npu-restrict-to-cix-sky1-v3.patch` | — |
| All | `71530-misc-armchina-npu-harden-ownership-and-domains.patch` | — |
| 6.18 | `6.18.x/71540-misc-armchina-npu-add-scmi-opp-devfreq.patch` | — |
| 7.3.11, 7.4.0 | `71540-misc-armchina-npu-add-scmi-opp-devfreq.patch` | — |
| 6.18 | `6.18.x/71550-misc-armchina-npu-balance-runtime-pm.patch` | — |
| 7.3.11, 7.4.0 | `71550-misc-armchina-npu-balance-runtime-pm.patch` | — |
| All | `71560-misc-armchina-npu-harden-userspace-abi-and-dma.patch` | — |
| 6.18 | `6.18.x/71570-misc-armchina-npu-harden-fault-teardown-and-source-quality.patch` | — |
| 7.3.11, 7.4.0 | `71570-misc-armchina-npu-harden-fault-teardown-and-source-quality.patch` | — |
| 6.18 | `6.18.x/71580-misc-armchina-npu-link-devfreq-providers.patch` | — |
| 7.3.11, 7.4.0 | `71580-misc-armchina-npu-link-devfreq-providers.patch` | — |
| 6.18 | `6.18.x/71590-misc-armchina-npu-use-scmi-performance-states.patch` | — |
| 7.3.11, 7.4.0 | `71590-misc-armchina-npu-use-scmi-performance-states.patch` | — |
| 6.18 | `6.18.x/71600-misc-armchina-npu-add-version-matched-r2p0-backend.patch` | — |
| 7.3 | `7.3.x/71600-misc-armchina-npu-add-version-matched-r2p0-backend.patch` | — |
| 7.4 | `7.4.x/71600-misc-armchina-npu-add-version-matched-r2p0-backend.patch` | — |
| All | `71610-misc-armchina-npu-harden-descriptor-and-global-controls.patch` | — |
| All | `71620-misc-armchina-npu-fix-noncoherent-acpi-dma.patch` | — |
| All | `71630-misc-armchina-npu-limit-support-to-sky1-v3.patch` | — |
| All | `71640-misc-armchina-npu-restore-v3-iova-arenas.patch` | — |
| All | `71650-misc-armchina-npu-bind-owned-dma-bufs.patch` | — |
| All | `71660-misc-armchina-npu-bound-v3-coredump-lifecycle.patch` | — |
| All | `71670-misc-armchina-npu-bind-page-backed-dma-bufs.patch` | — |
| All | `71680-misc-armchina-npu-import-fragmented-dma-bufs.patch` | — |
| 6.18 | `6.18.x/71690-misc-armchina-npu-share-client-lifetime.patch` | — |
| 7.3 | `7.3.x/71690-misc-armchina-npu-share-client-lifetime.patch` | — |
| 7.4 | `7.4.x/71690-misc-armchina-npu-share-client-lifetime.patch` | — |
| 7.3.11, 7.4.0 | `71695-misc-armchina-npu-annotate-locking-guards.patch` | — |
| All | `71700-misc-armchina-npu-keep-v3-tcbs-in-asid0.patch` | — |
| 6.18 | `6.18.x/71710-misc-armchina-npu-recover-closing-command-pools.patch` | — |
| 7.3.11, 7.4.0 | `71710-misc-armchina-npu-recover-closing-command-pools.patch` | — |
| 6.18 | `6.18.x/71720-misc-armchina-npu-fence-r2p1-dma-and-command-pools.patch` | — |
| 7.4 | `7.4.x/71720-misc-armchina-npu-fence-r2p1-dma-and-command-pools.patch` | — |
| 6.18.71, 7.4.0 | `71730-misc-armchina-npu-reject-ambiguous-v3-idle.patch` | — |
| 6.18.71, 7.4.0 | `71740-misc-armchina-npu-batch-private-dma-ownership.patch` | — |
| 6.18 | `6.18.x/71750-misc-armchina-npu-streamline-retirement-and-report-held-pools.patch` | — |
| 6.18 | `6.18.x/71760-misc-armchina-npu-restore-v3-interrupts-on-resume.patch` | — |
| 6.18 | `6.18.x/71770-misc-armchina-npu-recheck-retirement-after-irq-drain.patch` | — |
| 7.4 | `7.4.x/71750-misc-armchina-npu-streamline-retirement-and-report-held-pools.patch` | — |
| 7.4 | `7.4.x/71760-misc-armchina-npu-restore-v3-interrupts-on-resume.patch` | — |
| 7.4 | `7.4.x/71770-misc-armchina-npu-recheck-retirement-after-irq-drain.patch` | — |

</details>

## Camera, ISP and DDR power

The [CIX ISP driver](https://github.com/cixtech/cix_opensource__isp_driver/tree/p1_v2.0.0)
waits for clocks, resets and memory before creating the V4L2 interface.
Camera I²C clients hold a reference to the clock supplier during binding.
The sensor checks declared power supplies before changing hardware state.

The separate DDR low-power service accepts `firmware` and `performance`
via `/sys/firmware/cix/ddr_low_power/policy`. The adjacent
`effective_policy` shows temporary performance requests. Concurrent
camera streams hold independent references. The final stream restores
the chosen policy. Loading the driver alone leaves DDR policy unchanged.

<details>
<summary>Patch files and applicability</summary>

| Version | Patch file | USE condition |
| --- | --- | --- |
| All | `72000-media-cix-import-armcb-isp-driver.patch` | — |
| All | `72010-media-cix-harden-armcb-isp-platform-subdevices.patch` | — |
| All | `72015-media-cix-harden-armcb-isp-v4l2-streaming.patch` | — |
| All | `72020-media-cix-harden-armcb-isp-dma-legacy-abi.patch` | — |
| 7.3.11, 7.4.0 | `72022-media-cix-handle-subdevice-probe-deferral.patch` | — |
| 6.18 | `6.18.x/72023-media-cix-link-acpi-camera-clock-supplier.patch` | — |
| 7.3 | `7.3.x/72023-media-cix-link-acpi-camera-clock-supplier.patch` | — |
| 7.4 | `7.4.x/72023-media-cix-link-acpi-camera-clock-supplier.patch` | — |
| 6.18 | `6.18.x/72025-media-cix-coordinate-ddr-low-power-with-isp.patch` | — |
| 7.3 | `7.3.x/72025-media-cix-coordinate-ddr-low-power-with-isp.patch` | — |
| 7.4 | `7.4.x/72025-media-cix-coordinate-ddr-low-power-with-isp.patch` | — |
| All | `72026-media-cix-reject-unavailable-declared-sensor-supplies.patch` | — |
| 7.3.11, 7.4.0 | `72030-media-cix-port-isp-to-linux-7.2.patch` | — |
| 7.3.11, 7.4.0 | `72031-media-cix-use-current-rcu-free-head.patch` | — |

</details>

## Patch numbers

A stable number identifies the same logical change across kernel series.
The ebuild determines the application phase and order. Local numbers use five digits.
Vendor-relative IDs retain their established spelling; they do not determine
application order. A point-release qualifier is the first affected kernel
version, used only while an older variant has a retained consumer. Alphabetic
number suffixes are not used. The 74000-79999 range is reserved for future use.

| Range | Area |
| --- | --- |
| `vendor-` | Vendor-sequence replacements and associated insertions; optional two-digit numeric insertion slot |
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
| `99000`-`99999` | Temporary or explicitly experimental changes |
