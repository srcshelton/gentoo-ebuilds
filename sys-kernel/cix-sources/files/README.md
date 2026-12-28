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

Linux 7.4 is the primary development target and 6.18 is the long-term
support alternative. The 7.3.11 ebuild remains available during the
transition. Earlier 7.3 and 6.18 builds ran on O6 with stock Radxa 1.2.4.
Linux 7.4.0 has also booted on O6 with both 4 KiB and 64 KiB pages.
O6N support is best-effort. Driver availability alone cannot establish
whether a specific sensor, panel or audio route works on your board.

## Maintained kernels

| Kernel | Gentoo package | Gentoo patch set | CIX source |
| --- | --- | --- | --- |
| [Linux 7.4.0](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tag/?h=v7.4) | `cix-sources-7.4.0` | `7.4-1` base, extras, and experimental | [`cix-linux-main` at `99c1300`](https://github.com/cixtech/cix-linux-main/commit/99c1300ff6f8a1a457d5055782dc21fd5705c780) |
| [Linux 6.18.71](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tag/?h=v6.18.71) | `cix-sources-6.18.71` | `6.18-81` base and extras | [`cix-linux-main` at `99c1300`](https://github.com/cixtech/cix-linux-main/commit/99c1300ff6f8a1a457d5055782dc21fd5705c780) |

For the changes to upstream Linux, individual drivers and kernel versions,
see the [patch guide](PATCHES.md).

## Choosing a pre-built package

Download the files for your system from the [published
releases](https://github.com/srcshelton/gentoo-ebuilds/releases). Each image
includes the drivers and ACPI corrections for one combination of board,
firmware family and page size.

| Component | Choices | How to choose |
| --- | --- | --- |
| Board | `o6`, `o6n` | Match the physical board. |
| Firmware | `fw1.2`, `fw1.3` | Match your firmware family. See the [ACPI guide](ACPI_TABLE_UPGRADE.md#available-profiles) for compatible stock releases and custom firmware. |
| Page size | `arm64`, `arm64-64k` | The default `arm64` uses 4 KiB pages. Choose 64 KiB only if your userspace and drivers support it. |
| Kernel | `7.4.0`, `6.18.71` | Choose the primary or LTS kernel. |

O6 images and O6N firmware 1.2 images include full ACPI corrections.
O6N firmware 1.3 images use supplemental corrections. All images use
ACPI and omit device trees. Firmware that requires a signed kernel may
refuse these unsigned images.

### Installing on Debian or Ubuntu

The four O6 firmware 1.2 images checked from [deb-20261217-1](https://github.com/srcshelton/gentoo-ebuilds/releases/tag/deb-20261217-1)
contain kernel files with numeric owner and group 1001. Avoid those
images. The corrected packages use root ownership. If already installed,
verify integrity from a trusted system before relying on those files.

O6 wired operation still needs qualification. The RTL8126 reset fix
restores receive DMA addresses, but the observed SMMU translation faults
also occurred without a confirmed reset. Keep IOMMU translation enabled.

Keep your distribution kernel installed and available in the boot menu.
These examples use [deb-20261228-2](https://github.com/srcshelton/gentoo-ebuilds/releases/tag/deb-20261228-2)
for O6 firmware 1.2 and 4 KiB pages. Run the commands in the directory
containing your downloaded packages.

```sh
sudo apt install ./linux-image-7.4.0-cix-o6-acpi-fw1.2-arm64_7.4.0-2_arm64.deb
```

For external modules, install both the flavour headers and their matching
common package. The flavour headers contain this kernel's configuration
and module symbol versions. The common package provides shared build files.

```sh
sudo apt install ./linux-headers-7.4.0-cix-common_7.4.0-2_arm64.deb \
  ./linux-headers-7.4.0-cix-o6-acpi-fw1.2-arm64_7.4.0-2_arm64.deb
```

Applications normally use the distribution's `linux-libc-dev`. The CIX
version replaces the system-wide userspace headers and is unnecessary
for booting or building modules. For custom configurations, the image
package also supplies `/usr/share/<linux-image-package>/kconfig_update.py`.

After boot, check the kernel and the ACPI tables selected by Linux.

```sh
uname -a
cat /proc/cmdline
sudo dmesg | grep -Ei 'CIX|Orion|Table Upgrade|ACPI:.*(upgrade|override)'
```

## Building on Gentoo

The ebuild version follows `gentoo-sources`, including any Gentoo revision.
If you installed the temporary local `-r1` for 6.18.71 or 7.4.0, Portage
may show a downgrade to the unsuffixed version. The kernel patches are
unchanged. Check version pins and reselect the source tree after switching.

The source package gives you a patched kernel tree, an Orion configuration
helper and, with the default USE flags, compiled ACPI profiles. Build and
install a kernel to use them.

```sh
emerge --ask sys-kernel/cix-sources
eselect kernel list
eselect kernel set NUMBER
```

Replace `NUMBER` with the entry from the list. Check that `/usr/src/linux`
refers to the intended tree. Start with a
configuration that can boot your root filesystem and contains the required
storage, filesystem and initramfs support. For a headless O6 running stock
Radxa 1.2.4, the following command previews a server configuration.

```sh
python3 /usr/src/linux/kconfig_update.py \
  --mode update \
  --kernel-tree /usr/src/linux \
  --board-profile o6-acpi \
  --hardware-profile server \
  --firmware 1.2 \
  --acpi-table-upgrade dsdt \
  /usr/src/linux/.config
```

Repeat with `--apply` to back up the configuration and write the changes.
Run `make -C /usr/src/linux ARCH=arm64 olddefconfig`, review the resolved
configuration, then follow the normal
[Gentoo build and installation process](https://wiki.gentoo.org/wiki/Handbook:ARM64/Installation/Kernel).
Use the matching build directory if you build out of tree. Python 3 is
required to run the helper. `--help` lists its options.

Use `o6n-acpi` on O6N. For O6N with firmware 1.3, select
`--acpi-table-upgrade ssdt` to match the pre-built image. The full
`dsdt` profile is available for explicit selection. Use
`--acpi-table-upgrade off` to build with native ACPI. The
[ACPI guide](ACPI_TABLE_UPGRADE.md) explains how to select a profile,
which corrections it supplies and when Linux retains the firmware tables.

An update applies the selected board requirements and keeps omitted
optional features. An explicit `--hardware-profile` selects a complete set
of graphics, audio and Ethernet defaults. These include r8126 on O6 and
r8169 on O6N. Both drivers support the O6 Ethernet controller. To keep a
working r8169 configuration on O6, omit `--hardware-profile` and `--prune`.
Use `--driver-preference builtin` to build in new drivers where possible.
Existing module and built-in choices are normally preserved unless you
request `--rewrite-existing-driver-states`. Review the diff carefully if
you use `--prune`, which also disables unrelated hardware options.

For a fresh build, `--mode fragment` prints settings to merge into a base
configuration. It defaults to the full hardware profile. ACPI corrections,
NPU and HiFi5 require separate selection. A fragment by itself is
insufficient to boot a particular root filesystem.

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
  Cadence audio uses a dedicated buffer of up to
  2 MiB per direction. Stop paused streams before suspending. Close audio
  applications and release mappings before disconnecting a driver. If a DMA
  stop times out, close and reopen the stream. Its buffer stays reserved until
  the controller confirms a stop. A persistent failure can prevent reuse,
  driver removal or sleep. Do not force removal. HDA uses a separate path.
- **HiFi5 DSP.** Select `--enable-hifi5-dsp xaf` for the CIX Audio SDK
  offload interface, or `sof` on Linux 7.4 for Linux SOF/ALSA processing.
  The O6 SOF configuration supports codec-free processing and needs the
  `sof` firmware, compatible memory ownership and ACPI doorbell resources.
  Use `--enable-hifi5-dsp off` to exclude the DSP paths. See
  [HiFi5 memory ownership](ACPI_TABLE_UPGRADE.md#orion-hifi5-memory-ownership)
  for the firmware and memory requirements.
- **NPU.** Use `--with-npu` for the two Sky1 V3 modules and
  `--without-npu` to disable them. Pre-built kernels include both modules.
  Install userspace matching your NPU ABI before submitting jobs. See
  [NPU drivers and userspace](#switching-npu-drivers).
- **Cache partitioning.** Linux 7.4 packages include the resctrl interface.
  For a custom kernel, use `--mpam on`. Check the running controller and
  filesystem before applying a cache or bandwidth policy. See
  [using MPAM](ACPI_TABLE_UPGRADE.md#using-mpam).
- **Thermal management.** All Orion hardware profiles enable the basic thermal
  stack. The active firmware or upgraded ACPI tables determine which zones
  and labels appear. Check with `sensors` from lm-sensors or inspect
  `/sys/class/thermal/thermal_zone*/type`. O6 supplemental tables add board
  and SoC zones and the EC critical trip. A fan speed reading may be
  unavailable even with working PWM control.

### Userspace headers and general kernel settings

Keep the existing Gentoo userspace headers provider when changing kernels.
External modules use your configured kernel build tree. Applications needing
the CIX SOF topology tokens can use `sys-kernel/cix-headers-7.1`.
You can also export a private copy from the prepared 7.4 tree with
`make ARCH=arm64 headers_install INSTALL_HDR_PATH=/path/to/private-headers`.

The ACPI platform profile also makes the upstream GPIO Aggregator available.
It remains inactive until userspace creates an allow-listed virtual gpiochip.
The kernel package does not expose every internal Sky1 GPIO to unprivileged
users. Header pins which overlap enabled I2C, PWM, UART, SPI, audio, camera, or
touchscreen functions must not be included in such an allow-list. The profile
enables the current GPIO character-device ABI used by libgpiod. It does not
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

### Checking DMA memory transfers

On both maintained kernels the FCH and AUDSS controllers support private
memory transfers on directly mapped channels. Fill needs hardware Wrap
support. For optional diagnostics, build `CONFIG_DMATEST=m` and select
the name of an idle channel from `/sys/class/dma`. Check its controller first. Channel numbering can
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
  The `/usr/share/cix/lib` pathname identifies the file in CIX's package.
  NOE can load an installation elsewhere by
  setting `AIPU_LIB_PATH` to the exact object, or can find an unversioned
  `libaipudrv.so` through the normal dynamic-loader search path.
- Linux 7.4 with 64 KiB pages may lack a suitable contiguous block of low
  memory for Kexec Handover. In that case Linux disables handover for that
  boot. Ordinary kernel startup can continue.
- The 1.3 firmware IORT lacks the PCIe SMMU topology supplied by 1.2.
  A kernel setting cannot provide the missing mappings. Leave PCIe
  translation and ATS at the kernel defaults.
- The O6 1.2 full profile uses memory-mapped PCIe resources. Linux may
  report unassigned port I/O BARs during startup. On both maintained kernels
  the Realtek Wi-Fi and Ethernet drivers work without those BARs.
  Cards that require port I/O need a compatible host bridge and firmware.
- The packages include kernel drivers. The VPU and ISP also need compatible
  firmware and userspace from the [CIX Multimedia SDK](https://developer.cixtech.com/).
  Camera operation depends on matching sensors, calibration and board data.
- The raw SCMI debug interface is off in pre-built images. Normal SCMI
  protocol devices continue to use the kernel drivers.

## Recovering and reporting a problem

On the O6, COM2 is the UART at `0x040d0000` (115200 8N1). Keep the working
`ttyAMA0` recovery entry. If additional UARTs change probe order, check the
device path with `readlink -f /sys/class/tty/ttyAMA0/device` and confirm the
address in the boot log. Linux can select a console by the serial port device
name, for example `console=ARMH0011:02:0.0,115200n8` **only** if that name
belongs to COM2 on the running firmware. Try this on a separate boot entry.
The ACPI instance and firmware UID do not specify a Linux line number.
If the clock provider is missing, changing the console name cannot bring
the UART up. Check the firmware's ACPI SCMI setting on versions that expose it.

For a suspected ACPI problem, try [one boot with native firmware
tables](ACPI_TABLE_UPGRADE.md#boot-time-controls) using
`acpi_table_upgrade=off`. If you still cannot boot, select the previous
working kernel. A useful problem report includes the board model, RAM
size, exact firmware and kernel package, page size, `uname -a`,
`/proc/cmdline` and the kernel configuration. Please include the complete
boot log. An earlier firmware or driver message may explain a later
failure. For a missing device, include its PCI, media or thermal details
where available.

## Acknowledgements

The kernels combine the work of upstream Linux contributors,
[Gentoo genpatches](https://dev.gentoo.org/~alicef/genpatches/),
[CIX](https://github.com/cixtech/cix-linux-main), [Radxa](https://github.com/radxa/edk2-platforms),
[Sky1 Linux](https://github.com/Sky1-Linux/linux-sky1) and the authors of
the Realtek RTL8126 and CIX accelerator drivers. The [patch guide](PATCHES.md)
describes adaptations for the Orion boards and links to the original work.
Individual patch headers and source notices provide detailed credits.
