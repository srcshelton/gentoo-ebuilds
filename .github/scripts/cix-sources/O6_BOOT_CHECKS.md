# O6 normal boot qualification

Use the O6 ACPI 64 KiB image from the verified CI run and source commit on
stock Radxa BIOS 1.2.4. Record the package digest and extract its Image,
config, modules and required boot initrd. Preserve the default boot entry.
At the board, check the known-good Image hash, matching modules, actual
GRUB title, independent serial input and capture from firmware onwards,
and human-controlled recovery. Record the root GPT PARTUUID from the
known-good installation. Confirm the recovery entry by its actual release
and Image hash before selecting a candidate. A menu label can be reused for
another Image.

On stock BIOS 1.2.4, require evidence that the exact candidate protects the
firmware-owned HiFi5 aperture before Linux can allocate from it. Hold any
candidate without that protection, including one that already reached login.
Passive collection remains available with `--collect-only`. Device checks
require the early ownership message and a readable physical resource map with
no System RAM intersecting 0xcde00000 through 0xcfffffff. When the kernel
reports an EFI claim, the boot log must also contain the exact vendor-type
descriptor for that interval. A Linux-only early no-map witness cannot admit
device checks. For packaging and production boot restrictions see the
[HiFi5 boot kit](../../../sys-kernel/cix-sources/files/orion-o6-efi/README.md).

For the protected O6 1.2.4 full-profile qualification, start independent
COM2 capture at 115200 and open a fresh GRUB prompt. Use `chainloader`
with the exact staged `o6-protected-launch.efi` path supplied for the run.
After a successful load, type `boot` to enter that launcher. Confirm
`BOOT-O6-TEST` only when ready for one attempt. The launcher reserves the
aperture before it loads the kernel or initrd, checks both file hashes, and
prints `O6-IMAGE-AND-INITRD-LOADED HIFI5-EFI-CLAIM-CONFIRMED` immediately
before handing control to Linux. A stop or unexpected return requires
operator recovery to the verified fallback.

The earlier SSDT-only `qualify-v2.cfg` checks GRUB staging. Both SSDT-only
Images from the original 6.18.66 and 7.3.7 qualification run leave the
34 MiB aperture exposed and remain held on stock O6 BIOS 1.2.4.

The separately named `-cix-o6-acpi-fw1.2-arm64-64k-ssdt` qualification
images embed eleven supplemental tables from `o6/1.2/initramfs.list`.
Production `-cix-o6-acpi-fw1.2-arm64-64k` images embed full replacements.
For current 6.18 and 7.3 sources, `kconfig_update.py` selects an
exact-match kernel guard for each of the O6 1.2, O6 1.3 and O6N 1.2 full
profiles. The kernel checks the DSDT, board SSDT, CPU SSDT, IORT and PPTT
before applying the built-in ACPI upgrade. Competing executable tables or
a native MPAM table prevent admission. The stock projections use SCMS=1,
ECFM=0 on O6, and GNVA=0xfffe0000 with GNVL=0x4d. One EFI ACPI NVS
descriptor must cover the entire interval. A failed check logs
`Table Upgrade: <profile> full skipped` and keeps native ACPI.
The O6 1.2.4 reference was observed on hardware. The matching O6
1.3.1/1.3.2 and O6N 1.2.4 table sets are projections from the published
firmware, conditional on the observed stock CPU SSDT and PPTT. On O6 1.3
either verified native IORT mapping is accepted. Firmware-generated
topology or setting changes may require booting with the native set.
For a bespoke full build, verify the selected guard in the final `.config`.
Firmware admission still requires the ordinary device and display checks.

To obtain another
sample on an already native stock boot, use `capture-o6-boot.py --native`
with privileges to read the boot log, firmware tables and memory map. For
comparison, pass `--previous-boot-id` and `--reference-aml` with the private
reference UUID and directory containing `DSDT.aml` and `ORIONO6.aml`.
A verified SSDT-only session also retains the surviving firmware DSDT and
ORIONO6 bytes and memory descriptors after matching all eleven embedded
tables and all upgrade messages. The wrapper accepts the same private
reference arguments for that session. Compare those observations separately
when deciding whether to admit a full-profile boot.

Retain the JSON privately, record warm/cold boot and settings, and review
the EFI memory type covering all 77 bytes. A Linux reservation alone
leaves the EFI descriptor type unresolved.

## Run the session

Run the wrapper as the local graphics-session user, from a terminal with
permission to use sudo for passive evidence collection. Set the expected
release, staged uncompressed Image path, independently recorded Image
SHA-256 and known-good root PARTUUID. Connect the audio-capable display
sink. With recording consent, supply a steady known tone to the routed
ALC256 input. This example uses 997 Hz. Supply the actual frequency.

```sh
python3 .github/scripts/cix-sources/check-o6-session.py \
    --release "$RELEASE" --image "$IMAGE" --sha256 "$IMAGE_SHA256" \
    --root-partuuid "$ROOT_PARTUUID" --dp-sink --input-hz 997
```

The wrapper creates a private directory and verifies the running kernel
notes, page size, embedded versus loaded AML and override events, root
partition, strict NVMe DMA translation and MSI. Review the receipt, full
kernel log and external transcript before approving device checks. Confirm
ordinary root reads, service startup and continued console/network access. The receipt includes CPU online/MIDR
and firmware/topology mappings, cpufreq policy CPUs, EFI/serial boot logs,
RTL8126 binding and cached netdev link state. SCMI protocol bindings and
existing clock 7/170 log lines describe software-visible state. The
collector does not sample physical clock gates.
A lost console, panic, SError or storage failure calls for the independent
fallback and manual recovery.

- **Sound.** The wrapper selects the unique advertised HDMI/DP 0 Cadence
  playback and ALC256 Analog capture devices. For another connected
  display link or a routed alternate analog input, pass `--tx` or `--rx`
  with its verified `hw:CARD=<id>,DEV=<n>`. The one-second 48 kHz stereo
  playback checks clean completion and close. It sends silence. The
  capture check counts bytes and verifies the tone in either channel.
  Captured audio stays in memory. HDA analog RX qualifies that HDA path.
  A DMA350 RX or SC duplex claim needs a capture-capable Cadence link.
- **GPU.** The current Wayland or X11 session needs compatible Mesa
  userspace, glmark2 ES2 and Panthor render-node access. The wrapper
  verifies the Mali renderer and successful [reference-pixel readback](https://github.com/glmark2/glmark2/blob/master/src/scene-build.cpp).
- **Display.** On a full-profile Linlon cluster, the wrapper lists available KMS
  resources and prompts for the current plane, CRTC, connector and mode.
  To supply them in advance, use `--upper-plane CARD PLANE CRTC CONNECTOR MODE`. Use an unleased test seat, a connected monitor and a compatible
  XR24 overlay with kernel index 32 or above. The wrapper retains
  universal-plane enumeration, asks before the atomic commit and records
  the live plane-to-framebuffer/CRTC mapping. Confirm the visible pattern
  and restore the ordinary display afterwards. Stock 1.2.4 SSDT-only
  preserves the native DSDT, which lacks LNCL/CIXH50C0.
- **Optional wake comparison.** Add `--wait-for-wake` only for a separately
  authorised one-shot s2idle session with external capture and a verified
  wake/recovery path. After the successful initial session, the wrapper
  waits for the operator to initiate suspend and return. It checks for one
  completed sleep/wake on the same boot and repeats the functional checks.
  In the protected operator kit, add `--headless` when the physical fixtures
  are unavailable. The receipt marks both PCM directions and upper-plane
  scanout untested. The verified NVMe, USB and render readbacks must still
  pass in both phases. Review the wake interval in `wake-kernel-delta.log`.
  The operator retains control of suspend, boot selection and power.

Inspect the result JSON, per-command logs and kernel delta in each phase.
A failed functional test stops the remaining device checks. Missing tools,
permissions, inputs or routes are recorded as blocked. Historical diagnostic
playback recorded 47 matching DONE interrupts and period callbacks and STOP
returning zero on fresh and post-s2idle runs. Ordinary completion/close
and shared IRQ counts provide weaker evidence. Each PCM invocation saves
same-boot interrupt snapshots immediately before and after the stream. Match any separately
available callback trace to the specific PCM and stream.

Neither the sampled stock AML nor the full profile supplies a
`dma-channel-mask`. The AP interrupt route and one successful stream
cannot establish ownership of other channels. The maintained driver
uses a whole-controller DMA reset and AXI clock. Firmware-reserved or
co-owned partitions require independent ownership or firmware arbitration
evidence. [DMA350 v7](https://lore.kernel.org/r/20261117094335.1393735-1-Jelly.Jia@cixtech.com) · [AUDSS v5 channel selection](https://lore.kernel.org/r/20261120053529.371923-7-Jelly.Jia@cixtech.com)
