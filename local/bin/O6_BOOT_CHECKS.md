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

Collect the EFI and early Linux memory-map evidence when qualifying HiFi5.
Use the ordinary console and recovery procedure for the tested boot.
[Orion HiFi5 memory ownership](../../sys-kernel/cix-sources/files/ACPI_TABLE_UPGRADE.md#orion-hifi5-memory-ownership)
describes the current kernel checks. Passive collection remains available with
`--collect-only`.

Compare the running kernel and its loaded tables with the exact tested
image and build receipt. The O6 1.2 `-arm64-64k-ssdt` image has twelve
supplemental SSDTs plus PPTT and, on 7.3, MPAM. A production
`-arm64-64k` image also contains DSDT, ORIONO6, IORT and S1XHCSCT.
The checker distinguishes older images by the O6TZSNS table revision.
An identical kernel release string can cover different builds.

The four full profiles check the native DSDT, board and CPU SSDTs,
processor identities, PPTT, IORT and absence of native MPAM. Compare
SCMS=1, ECFM=0 on O6, GNVA=0xfffe0000 and GNVL=0x4d with the
firmware settings. One EFI ACPI NVS descriptor must cover that entire
interval. `Table Upgrade: <profile> full skipped` means Linux retained
the firmware descriptions. O6 1.2.4 has a physical reference. The
other board and firmware combinations have offline comparisons.

To collect another native reference, run `capture-o6-boot.py --native`
with permission to read the boot log, firmware tables and memory map.
For a supplemental boot, use `--previous-boot-id` and `--reference-aml`
with the reference boot UUID and directory containing `DSDT.aml` and
`ORIONO6.aml`. The wrapper accepts the same options. Compare the surviving
firmware DSDT and board SSDT and check all expected upgrades separately.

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
python3 local/bin/check-o6-session.py \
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
  For a timed test, check that no alarm is active and choose an absolute
  whole UTC minute four to five minutes ahead. Verify both Linux and EFI
  alarm readback before requesting `freeze`. Avoid `mem`, which can select
  deep sleep. Do not retry an unresponsive system. Compare the boot ID,
  storage checksums, SMART counters, DMA and available PCM paths on return.
  Add `--headless` when the physical fixtures are unavailable. The receipt marks both PCM directions and upper-plane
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
