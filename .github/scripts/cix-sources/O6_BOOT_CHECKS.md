# Normal O6 boot qualification

Use a stock Radxa Orion O6 running BIOS 1.2.4 in ACPI mode. Use the CI run,
source commit and SHA-256 of the exact 64 KiB flavour. Match its unpacked
Image, config, modules and any external boot initrd. The two qualification
flavours end in `-cix-o6-acpi-fw1.2-arm64-64k-ssdt`. They embed the eleven
supplemental tables from `o6/1.2/initramfs.list`. The production flavours
end in `-cix-o6-acpi-fw1.2-arm64-64k` and embed the full profile.

The full profile requires matching native SCMI and fan settings and stable
firmware NVS allocation for the intended boots. A stock native reference
boot had SCMS=1, ECFM=0,
GNVA=0xfffe0000 and GNVL=0x4d. A reserved Linux interval covers the 77
bytes. On an already native boot, capture a second sample with
`sudo python3 .github/scripts/cix-sources/capture-o6-boot.py --native`.
Retain the JSON privately, record cold/warm boot and firmware settings,
and review the EFI descriptor type and range if available. The DSDT and
board SSDT hashes allow direct comparison with the independently disassembled
reference. A missing memory-map type or a sample from an overridden boot
leaves that part unresolved.

## First boot and recovery

Verify the known-good Image, matching modules and GRUB entry on the board
against the operator's retained checksums. Select by verified image and title.
Confirm external firmware/GRUB serial
capture and input from before kernel entry, human-controlled power recovery
and access to the board. Historical COM2 was SBSA at 0x040d0000, 115200;
check the candidate's console line and complete boot arguments separately.
Preserve the default, use a one-time manual selection and normal userspace.
On lost console, panic, SError or root/IOMMU failure, retain the transcript
and select the verified fallback using the independent recovery path.

Begin with passive collection, before opening sound or display devices.
Set `RELEASE`, `IMAGE` and `IMAGE_SHA256` from the checked candidate
receipt. `IMAGE` is the uncompressed staged arm64 boot image.
Use a fresh output name for each capture.

```sh
(umask 077; set -C; sudo python3 .github/scripts/cix-sources/capture-o6-boot.py \
    --release "$RELEASE" --image "$IMAGE" --sha256 "$IMAGE_SHA256" \
    > "o6-$RELEASE-$(cat /proc/sys/kernel/random/boot_id)-initial.json")
```

Check the exit status, full kernel log and external transcript. The report
compares built-in and loaded AML, boot messages, release, kernel notes,
page size, root PARTUUID, strict NVMe IOMMU translation and MSI. Compare
installed and runtime config hashes, where exposed, with the package config.
Review new unbound critical devices, SMMU faults, firmware errors, repeated
probe deferrals and DMA/reset timeouts. Record normal root reads, service
startup and continued console/network access. Stop on an unexplained fault.

## Ordinary functions after admission

**PCM.** Identify the current devices with `aplay -l`, `arecord -l` and
`cat /proc/asound/pcm`. Match each card's ID via `/proc/asound/cardN/id`.
The historical DMA350 playback target was the `cix_sky1` card's
`HDMI/DP 0 i2s-hifi-0`, routed through the Cadence MC interface. All five
advertised display links were playback-only. Use a connected display sink
with audio support. Set `TX` to the verified `hw:CARD=<id>,DEV=<n>`.
The onboard `ALC256 Analog` device historically offered playback and
capture on device 0, with `ALC256 Alt Analog` capture on device 2.
Set `RX` to the verified analog input with a known signal and appropriate
mixer route. Obtain recording consent and sound-device access. Use an
idle endpoint free of conflicting audio-server clients.

```sh
timeout -k 2s 8s aplay -D "$TX" -t raw -f S16_LE -r 48000 -c 2 \
    --period-size=1024 --buffer-size=4096 --fatal-errors --duration=1 -v /dev/zero
(umask 077; set -C; timeout -k 2s 8s arecord -D "$RX" -t raw -f S16_LE \
    -r 48000 -c 2 --fatal-errors --duration=1 -v > capture.raw)
wc -c < capture.raw
```

Expect clean close, 192,000 captured bytes and the known input signal.
Silent TX exercises streaming. Use a low-level reference clip and a
listener at the selected sink when verifying audible routing. HDA RX
exercises HDA. DMA350 RX and SC duplex need a separately identified
capture-capable Cadence link. Keep unsupported endpoints unqualified.
Retain before/after interrupt counters and any already available callback
evidence. On builds exposing the ALSA `snd_pcm:hwptr` tracepoint, compare
card/device/direction and interrupt-origin (`in_interrupt=1`) progress.
The historical diagnostic image recorded 47 DONE interrupts and 47
matching period callbacks, with STOP returning 0 on fresh and post-wake
playback. Those counts belong to that single endpoint and workload. Production IRQ counts on a shared line cannot identify a DONE
event or an ALSA period callback by themselves.

**Render readback.** In the display user's ordinary Wayland session,
with Mesa Panthor-compatible userspace and render-node access, run
`glmark2-es2-wayland --off-screen --size 800x600 --validate -b build:use-vbo=true`.
Use the matching X11 ES2 executable in an X11 session. Record the GPU
renderer string and its corresponding Panthor-bound render node. Require
the Mali hardware renderer and `Validation: Success`. The build scene
draws the reference model and compares its centre pixel against a known
colour. [glmark2 reference pixel](https://github.com/glmark2/glmark2/blob/master/src/scene-build.cpp)

Missing session credentials or a software renderer leaves GPU
submission and readback open.

**Upper display plane.** This requires the full-profile Linlon cluster, a
connected display on a compatible CRTC, and exclusive access to the KMS
card on an operator-controlled test seat. Verify the active DPU components,
one Linlon card and the separate Panthor node. The stock O6 1.2.4 native
DSDT has no LNCL/CIXH50C0. After the passive checks, enumerate universal
planes and connector modes with `modetest -a -D "$KMS_CARD" -c -p`.
Use an unleased card and the enumerated plane order. Select a usable
overlay with zero-based index 32 or higher, possible_crtcs covering the
selected CRTC, and advertised XR24 linear support. Record its kernel index
and object ID separately. The first plane in the complete universal plane
list has index 0. The first numeric column is its KMS object ID.
Use the display's current EDID mode and restore the ordinary display
session afterwards. With the actual IDs and mode:

```sh
modetest -a -D "$KMS_CARD" -s "${CONNECTOR}@${CRTC}:${MODE}" \
    -P "${PLANE}@${CRTC}:128x128+32+32@XR24"
```

Require a successful atomic commit, the visible overlay test pattern and
normal display after exit. Capture the committed framebuffer/CRTC mapping
while the pattern is present. A list of planes, TEST_ONLY commit, absent
monitor, leased view or incompatible upper plane leaves scanout open.

**Optional suspend.** Only the operator starts a separately authorised
single suspend after normal boot and functional checks pass, with external
capture, a verified wake source and human recovery available. Close live
streams first. Keep the pre-sleep receipt and capture a separately named
post-wake receipt. Require sleep entry and exit on the same boot, ordinary
TX/RX again on the same endpoints, progressing periods, clean STOP/close,
and continued GPU/display/root operation. Report callback and STOP
internals as unobserved when the firmware/kernel exposes no matching
evidence. On failure retain the last serial and kernel output and recover
manually without retrying.

The stock AML exposes the controller window, GSI 262, the AUDSS reset and
AXI clock. The checked native and upgraded AML contain no
`dma-channel-mask`. The AP interrupt gate and one successful stream do
not identify ownership of other channels. Upstream DMA350 v7 adds
integration clock/reset control. AUDSS v5/6 skips masked per-channel
initialization but still writes the controller-wide nonsecure interrupt
enable. The maintained driver also toggles the whole DMA reset and clock.
Firmware-reserved or co-owned partitions require independent ownership
or firmware arbitration evidence before admission. [DMA350 v7](https://lore.kernel.org/r/20261117094335.1393735-1-Jelly.Jia@cixtech.com) · [AUDSS v5 channel selection](https://lore.kernel.org/r/20261120053529.371923-7-Jelly.Jia@cixtech.com)
