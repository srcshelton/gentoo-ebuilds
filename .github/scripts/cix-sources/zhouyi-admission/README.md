# Sky1 X2 R2P1 physical admission — held

Neither the packaged driver through 71750 nor this offline model is cleared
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

## Normal path and assumptions under test

71740 and 71750 optimize the existing P1 implementation. The separate
one-shot overlay below is an instrument for reviewing the first attempt.
Never use its fake witness to enable the packaged driver.

* Each private streaming allocation belongs to one open. New allocations
  and CPU reacquisitions enter its CPU list. At dispatch the KMD publishes
  only that list and the pinned, edited TCB. A new live link follows a
  DMA write barrier. Another barrier precedes the doorbell. On failure
  before link publication only this transaction rolls back. An ambiguous
  dispatch retains the whole reachable chain until successful pool stop.
* DMA link performs the cache handoff for each physical extent. Translation
  sync and unlink combine adjacent private IOVAs within a single ASID pool
  and ownership transition. No holes, borrowed aliases, other owners or
  TCBs are swept into the run. Consistent holds retain their allocation.
  The driver still serializes publication and retirement under op_lock.
* The candidate assumes last-task DONE for every member, accepted DESTROY,
  successful idle and IRQ checks imply the end of command fetch and all
  DMA. Separate pools additionally require that stopping one excludes any
  remaining access from another to the retiring owner's memory. Live
  linking requires a coherent aligned 32-bit link store to be observed
  after publication, including when zero was prefetched. None of these
  assumptions has been established on X2. No routine reset is required.
* The client must submit valid, non-aliasing descriptors. Separate opens
  own their allocations within a shared SMMU domain. One pool can link jobs
  from different opens. It retires as a unit. Across pools an open gets
  its opaque payloads back only after its last active job retires. Prepare
  shared-open batches fully and match every status before touching data,
  including when the first job stops before the second is submitted.
* An unsuccessful stop or an ambiguous link with a live foreign owner
  wakes affected opens with POLLERR, including polls registered before
  dispatch. It stays observable while the failed work is active. No
  synthetic status is emitted. A rejected dispatch never returns a late
  job status. A separately successful abort may return exception statuses
  for accepted jobs under the packaged stop assumption. The one-shot
  overlay never releases a failed stop in software. Use finite user waits
  for silent hangs. Poll cannot bound a stuck bus access, IRQ handler,
  close worker, removal or recovery time.

## Reproduce offline

Use disposable, fully replayed 6.18.71 or 7.4.0 sources from
`create-patched-kernel.sh` at the same revision as this suite. Set `src` to that absolute path,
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

For a comparison, use becedc542 with its matching kernel and runner as
the unoptimized control. The first suite counts DMA IOVA link, sync and
unlink calls, and pages. It measures 31 warm guest samples after three
warm-ups per workload with 14 private payloads and one TCB per job.
Submit and link include DMA work. Retire measures the last IRQ through
ownership handoff, excluding status queries. DMA time is included in
those intervals. A separate race binds two submitters to different guest
CPUs and records the span from first entry to final return plus intersecting
call intervals. QEMU scheduling and instrumentation affect all timings.
The two-partition test is synthetic. No result measures NPU throughput.

For the GCC 14.2.0 / QEMU 10.0.13 comparison, boot the standard images
in control, candidate, candidate, control, control, candidate order per
configuration. Compare medians of the three medians. Check sync and unlink
counts separately. Each fell from 15 to 3 for one job, from 30 to 5 for
a shared open and from 30 to 6 for two opens in this allocation layout.
The same 17 or 34 pages changed ownership. For a separate instruction
estimate, replace `-smp 2` with `-smp 1 -accel tcg,thread=single -icount shift=0`
and use `kunit.filter_glob=zhouyi-r2p1.*_cost` on the same images. Require
three passes. In this mode the guest timer reflects virtual instruction
time with timer quantization. Never compare those values as elapsed time.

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

## Directed follow-up cases — separately gated

Require the first attempt and review its external record before any
expansion. Use a reviewed profile for each stage. Retain the retirement
and independent isolation gates for every run.

1. Reuse one allocation set twice after matching DONE, change the inputs
   and use fresh job and GRID IDs. Verify CPU references, padding, restored
   tail and idle hold reuse. Trace one stop per dispatch and no reset.
2. With a proven refetch protocol, prebuild a pair on one open. Capture
   final TCB publication, the aligned hold store, doorbell, descriptor
   fetch and both completions. Require evidence that the first chain
   remained live at publication. Include the prefetched-zero case. Two
   sequential CREATEs or queued ioctls alone do not count as a live link.
3. Repeat with distinct opens and disjoint data, both status orders and
   simultaneous submitters. Check status identity, no intermediate reuse
   in a linked pool and no unrelated DMA maintenance. Test independent
   pool retirement only on an established multi-pool topology.
4. Compare depth one and two with the same verified ADD images, memory
   layout and clock policy, inside a separately approved run budget.
   Capture jobs/s, submit and completion latency distributions, CPU time,
   lock wait, DMA calls/bytes and IRQ/fault deltas. Bound each series
   independently. Reject silent resets, starvation or output divergence.
5. Deliberate hangs, lost IRQs, failed abort/reset and fault injection
   require a further explicit containment and recovery decision. Until
   then exercise these only in the guest. Check bounded error reporting,
   no foreign abort and persistence of pins, mappings, PM and removal
   references across late IRQs and process exit.

Compass 4.1 writes a job-specific RO address to a shared TEXT trailer.
The userspace coordinator's offline pair uses a private TEXT copy for
the second job, distinct mutable data and prebuilt TCBs. Only immutable
data may be shared. Keep the single-job path free of this copy. Drain
all matching statuses before callbacks or output access. A duplicated
fd still shares an owner. Compare true independent opens separately.
There is no new payload ABI or need for ioctls 24/25.
