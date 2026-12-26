# Sky1 X2 R2P1 physical admission — held

Neither the packaged driver through 71730 nor this offline model is cleared
for physical submission. The model has **no hardware drain provider**.
Do not install it, connect its test callback to a real partition, or
substitute a delay, a userspace assertion or a pool bit.

## Evidence and missing contract

* CIX P1 public TRM v1.0 (2026-05-20, PDF pp. 18, 30, 40, 89–91)
  identifies local RCSU 0x14250000, NPU 0x14260000, TBU0/1 interrupts
  and SPI 327. The P1 NPU Development Guide v1.0 (2025-09-30, printed
  pp. 5 and 24) specifies level high, MMhub SID 0x1e and result access
  after successful synchronous NOE inference. That API promise does
  not specify raw command, IRQ, cache, prefetch or fabric semantics.
* Sky1 EDK2 platforms 4d53182669e5, AcpiSocTables/Dsdt-NPU.asl and
  Iort.aslc agree on noncoherent NPU0, MM SMMU and GIC INTID 359.
  Power resource status reads the gate control. SocInitLib.h defines
  top, core and RCSU resets. TF-A 22caafae709f scmi_pd.c controls
  domains 16–19 and tracks state in software. Neither documents a live
  isolation sequence or when transactions beyond the NPU have finished.
  Firmware utilization samples, PM/RAS counters and reset readback cannot
  establish that boundary.
* [CIX V3](https://github.com/cixtech/cix_opensource__npu_driver/blob/25b55cc08ec735093b5808c7cd0723f1a128c645/driver/armchina-npu/zhouyi/v3.c#L138-L178)
  and Compass f35bac0513a7 check TSM command failure bit 31, delay on
  abort and retry failed destroy. The vendor is_idle tests queue fullness.
  The V3 soft reset is controller-wide. Later ISA recovery paths do not
  establish X2 behavior. A [hold link store and CPU readback](https://github.com/cixtech/cix_opensource__npu_driver/blob/25b55cc08ec735093b5808c7cd0723f1a128c645/driver/armchina-npu/aipu_mm.c#L2056-L2072)
  cannot show that an already fetched zero link will be fetched again.
* Historical O6 boot c139c9f1 (7.3.7, 64 KiB, strict translation) passed
  vendor NOE ResNet50 with IRQ count increasing by 117. That result
  covers neither this ADD nor stopping, relinking or reclaiming a pool.
  The independent image requests and polls writeback via control 0x82
  bit 2. Its exception vectors spin. No bus completion guarantee follows.

71730 rejects pool idle bit 6 with error/fault/exception bits 4–2.
The packaged path still assumes a successful stop and idle suffice.
[IRQ synchronization](https://docs.kernel.org/core-api/genericirq.html)
waits for handlers. [DMA ownership transfer](https://docs.kernel.org/core-api/dma-api-howto.html),
[ordering](https://docs.kernel.org/core-api/wrappers/memory-barriers.html)
and strict translation invalidation serve different purposes. None drains
the device. Removing translations can expose a later owner to old traffic.

## Reproduce offline

Use disposable, fully replayed 6.18.71 or 7.4.0 sources from
`create-patched-kernel.sh` at f254f0f61978. Set `src` to that absolute path,
`line` to 6.18 or 7.4, `out` to a separate guest build root. From the overlay root:

```bash
set -eu
scripts=${PWD}/.github/scripts/cix-sources
common=${PWD}/.github/scripts/cix-sources/zhouyi-admission/one-shot.patch
case "$line" in
    6.18) manager=${PWD}/.github/scripts/cix-sources/zhouyi-admission/6.18.patch ;;
    7.4)  manager=${PWD}/.github/scripts/cix-sources/zhouyi-admission/7.4.patch ;;
    *) exit 2 ;;
esac
for p in 4 64; do
    bash "$scripts/test-zhouyi-r2p1.sh" "$src" "$out/standard-$p" "$p"
done
git -C "$src" apply --check "$common" "$manager"
git -C "$src" apply "$common" "$manager"
for p in 4 64; do
    bash "$scripts/test-zhouyi-r2p1.sh" "$src" "$out/lab-$p" "$p"
done
```

The second suite uses real KMD and SMMUv3 mappings with RAM registers,
a modeled CREATE transition, the V3 IRQ decoder and a fake witness.
It logs the saved pre-acknowledgement IRQ fields after the acknowledgement
write. RAM has no W1C behavior. The test supplies the resulting state.
It checks VMA counts and blocked mmap, status rollback, single dispatch,
late signals, wrong tails, abort, deferred close and the removal reference.
It does not run the accelerator, a real interrupt line, platform removal
or a userspace ioctl sequence. Fixture disposal runs only after assertions
and worker cancellation. The lab patches stay outside both ebuilds.

## Gates for one separately approved attempt

1. **Kernel and silicon owners** must establish the revision-specific
   normal stop sequence and implement a bounded, independently reviewed
   witness. Require command acceptance, matching last-task DONE without
   error, safe DESTROY, clean idle and drained IRQs, plus positive proof
   of no future descriptor/hold fetch, completed reads, accelerator cache
   writeback and globally visible writes across both translation paths and
   the fabric. Establish status latching, W1C precedence and any required
   readbacks, including whether a signal-only IRQ can occur (the vendor
   0xf1f mask excludes bit 5). Obtain a silicon contract or equivalent independent bus
   evidence covering those conditions. A correct output alone is insufficient.
   Only then order CPU reads, reacquire mappings, unlink, unpin and report
   completion. Keep failed submissions, timeout, abort, reset and uncertain
   retirement quarantined even on later idle. Releasing those in software
   requires separate proof for the specific stop or isolation mechanism.
2. **Labs** must reserve exclusive ownership and a disposable RAM boot,
   protect persistent storage and approve a change to the recovery procedure.
   Before release, independently arm a non-extendible cutoff. Proposed
   maximum from arm to **sensed rail-off is 10 s**, including actuation
   and discharge, even on success. Prove the bound and latched restart
   inhibition separately on a safe load, including target hang, lost
   management, failed BLE and power restoration. Require independent
   UART2, timing and rail records. ATX telemetry, buttons, BLE commands
   and the present watchdog return to Ubuntu do not meet this gate.
   Inhibit automatic restart, suspend, unbind, domain detach and reboot.
   Require positive isolation and fresh owner approval before any restart.
3. **NPU and kernel coordinators** must pin the board/revision, firmware,
   tables, strict non-bypass domain and stream, page size, KMD, direct
   binary and image hashes. Verify exclusive access, no stale pool/IRQ or
   SMMU/RAS fault, and external capture of publication, dispatch, raw IRQ
   and tail before acknowledgement, stop samples, witness and reacquisition.
   Review the actual client and observation path offline. Use one open,
   private ASID0 buffers, one fresh file-owned GRID ID, no aliases, debug,
   sharing or cache ioctls. Drop **all** VMAs before SCHEDULE. The frozen
   legacy client retains mappings and cannot be used unchanged.
4. **First attempt only after explicit clearance.** Use the retained
   development/qual.cpp single signed ADD, two 64-word inputs, one result,
   INIT + two SEGMMU + four tasks, job 0x51310001. Pin add_text SHA256
   `76145fcff332630a12453e62bac916c3384c126675b043e7f82c1579606b19e5`.
   Keep INIT GRID ID in bits 31:16 at +20 as emitted by Compass and the
   encoder. The kernel does not consume the low member. Allow 2000 ms
   for poll and 8 s process lifetime within the independent deadline.
   Neither timeout stops the NPU. No launch if the remaining window is short.
   Only after proven retirement and successful copyout of the sole matching
   DONE remap the output, compare every word to the CPU reference and check
   all 0xa5 padding. Require a clean trace with no missing events, SMMU
   faults, RAS events or extra completions and the independent off record.
   Any anomaly ends the session. No retry, further buffer access, explicit
   free, reset or warm recovery. Preserve mappings, pins, PM and file/device
   references while quiescence is uncertain. Process exit may defer close
   indefinitely. Missing off confirmation is a Labs emergency, never
   permission to restart.

Review each stage before separate approval. Next use two sequential,
fully retired jobs with fresh IDs. Before live linking, require documented
atomic link visibility, prefetch invalidation/refetch and doorbell ordering,
plus a reviewed multi-job profile. Prove actual overlap with a trace of
the second publication before the first retires. Retain the whole chain
through final drain. Shared data, concurrent owners and negative tests
need separate containment review. Never deliberately stall or fail recovery
under this plan.

Compass is a separate path. In 4.1 the default batch can rewrite the shared
TEXT trailer with a job-specific RO address. Require serialization across
the shared file through matching status delivery, callbacks and output
lifetime. The userspace coordinator reports private d6dd6d102 and eb87593e9
cover serialization and offline checks without ioctls 24/25. This provides
no hardware evidence and grants no Compass admission.
