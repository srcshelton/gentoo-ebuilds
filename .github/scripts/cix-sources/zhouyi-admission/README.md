# Sky1 X2 R2P1 — offline controls

The historical one-shot overlay here predates the owned-hold correction.
Keep it for offline negative tests only. The accepted single-job control
and sequential candidate are separately pinned at 8b99931a230a and
48ba069686a6 respectively, on the 71760 stack. Neither is this package.

The ordinary runner now covers 26 cases including real V3 decoding of
the hold and task in both orders, fresh buffers then reuse, linked and
independent owners, and the public Compass allocation and release order.
It injects late register changes after DESTROY to check the 71770 drain
veto. A dirty sample must retain mappings, block status and signal POLLERR.
A clean sample is only one part of normal retirement. The simulator's
fixture cleanup is outside the physical acceptance contract.

## Historical one-shot scope

**No hardware action is authorized.** This is a candidate for independent
kernel, NPU and Labs review, followed by explicit owner authorization.
Keep patch 71750 and its predecessors in the normal driver. Keep the
one-shot overlay and KUnit fixtures out of the ebuilds. This replaces the
old model-only drain callback for the ordinary success case. Packaged
recovery permits abort-based retirement and is outside this first trial.

## What the evidence supports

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

The V3 import in 71500 (`aipu_job_manager_irq_bottom_half`) unlinks
completed TCBs before deciding whether to destroy the pool, then wakes
waiters. Ordinary inference already depends on completion allowing CPU
access. This is evidence for testing the convention. We have no recorded
case of a late X2 transaction after a clean stop, nor a measurement of
when every write becomes visible.

* **Corrected software defects.** Userspace can flush before the KMD
  edits descriptors. Older completion and failure paths could unlink
  early. 71720 publishes the final chain and fences ownership. 71730
  rejects idle bit 6 with error, fault or exception bits 4–2. Invalid
  reads and timeouts also fail. These are software findings and guest
  regressions. No physical DMA corruption was demonstrated.
* **Linux requirement.** Finish device use before returning streaming
  memory to the CPU or unmapping it. The [DMA guide](https://docs.kernel.org/6.18/core-api/dma-api-howto.html)
  allows drivers to rely on a device's completion IRQ. The driver must
  justify what completion means here. [IOVA sync](https://docs.kernel.org/6.18/core-api/dma-api.html)
  updates translations. DMA barriers order accesses and IRQ synchronization
  waits for handlers. None of them establishes that a device has stopped.
* **Testable normal assumption.** On this revision and workload, a matching
  final DONE, accepted DESTROY, consistent idle and drained IRQs with no
  contradictory event mean no future fetch and completed payload reads,
  writeback and visible writes through both paths. A posted write or a
  cached descriptor could violate that assumption. An observer can falsify
  it. A clean test supports only the conditions exercised. An independent
  bus witness would improve confidence but is optional for this experiment.
  Abort, failed commands, timeouts and reset are outside the assumption.

## Software admission through 71750

Recommend the ordered 71720–71750 changes for shared development review
on 6.18.71 and 7.4.0. Rebuild the common file context and matched engines
together. The UAPI and R2P0 behavior are unchanged. Guest evidence covers
the software contract. Physical qualification, exceptional recovery and
release decisions remain separate. Keep 71720 and 71730 together for
correctness. Review 71740's per-open batching with 71750's pending job
lists and error readiness. Lower DMA call counts and guest overhead
justify evaluating them. Some 7.4 guest submit times also increased.
Avoid a general latency claim before measuring on silicon.

* Each private streaming payload belongs to one open. New allocations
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
* A live link assumes the device observes a coherent aligned 32-bit store
  after publication, even when zero was prefetched. Independent pool
  retirement assumes no remaining access from another pool. Neither
  assumption is needed for the first single job.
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

The second suite exercises the same KMD with the one-shot guard. Its RAM
registers model CREATE and W1C. It runs the real V3 decoder and destroy
operation. Only the positive case returns ownership. Failures include a
rejected destroy, wrong or duplicate tail, late signal, expired budget,
closing owner, failed submission and abort, deferred close and removal.
Only the guest can dispose of the fixture after failure. No test runs
the accelerator, real interrupt line, full ioctl client or platform removal.

## First attempt subject to separate approval

1. **Review and pin the exact pair.** Prefer one 64 KiB 7.4.0 RAM image,
   matching the historical page size. Pin board, firmware, ACPI, kernel,
   profile, client and workload hashes. Include initial probe and its V3
   global soft reset (`zhouyi/v3_priv.c`) in the approval. No reset during
   ordinary retirement or as an improvised recovery. Verify the one-open
   client offline against the profile. The frozen `development/qual.cpp`
   keeps VMAs and uses ioctls 25/24, so cannot be used unchanged.
2. **Labs preflight.** Reserve exclusive control, protected persistent
   storage, known cooling and power, independent COM2/UART2 capture and
   an attended recovery path as below. Verify the actual R2P1 binding,
   partition/cluster capabilities, live IRQ, strict non-bypass domain with
   SID 0x1e, private ASID0 ranges, clean pool and baseline IRQ/SMMU/RAS
   logs. No parallel clients, shared DMA-BUFs, debug tooling or PM changes.
   Never probe the single-open device with a second program.
3. **One dispatch.** Use two 64-word signed inputs, one result, 15 private
   allocations, INIT + two SEGMMU + four tasks, job `0x51310001` and one
   fresh file-owned GRID. Keep INIT GRID in bits 31:16 at +20. Pin
   `add_text` SHA256
   `76145fcff332630a12453e62bac916c3384c126675b043e7f82c1579606b19e5`.
   Prepare all buffers, then drop all user VMAs before SCHEDULE. Keep
   the allocations and device addresses. No cache ioctls 24/25.
   Record final publication, command result, saved IRQ fields before W1C
   (printed after acknowledgement), expected last-task offset, stop
   samples, ownership transition, copied status and result. Retain logs
   externally. Rate limiting can hide repeated events.
4. **Accept only normal completion.** Require one matching final DONE
   without fault, signal, duplicate or exception, no command failure,
   accepted DESTROY, valid clean idle, IRQ synchronization, clean
   pool/interrupt/TSM recheck including signal bit 5 and no pending event.
   The one-shot KMD requires a nonclosing owner and checks elapsed
   time from dispatch entry to the stop decision against two seconds.
   Expiry only vetoes handback. No timer forces reclaim.
   Once accepted, apply DMA read ordering, reacquire the TCB,
   restore the chain and return payload ownership before waking pollers.
   After the sole matching DONE copies out, remap only the result, compare
   all 64 words to the CPU oracle and check every 0xa5 padding byte.
   Require no late anomaly, unexpected reset, SMMU/RAS error or missing
   essential evidence. End the run without another submission.
5. **Stop on any deviation.** Poll once for up to 2000 ms, with error flags
   taking priority over readability. Keep the 8 s process alarm. Neither
   bounds MMIO nor stops the NPU. No retry, result access on ambiguity,
   manual free, detach, suspend or warm recovery. A potentially published
   job without accepted normal retirement stays pinned across ABORT,
   late IRQ, exit and a removal request. Keep translations, hold, TCB,
   payload, PM and file/device references. A known pre-publication
   rollback is safe.
   External diagnostics can arrive after kernel handback. A bad result,
   fault or evidence gap invalidates the run even then. Do not infer that
   the kernel can retroactively quarantine an already returned buffer.

## Recovery and timing

The first hazard is immediate reuse of a page or address while an old
transaction is possible. Protect it at the transition by withholding
ownership. Strict translation limits reach but cannot cancel in-flight
accesses. The next hazard is warm reboot or domain teardown destroying
that protection. Disable and independently check automatic watchdog
return, panic reboot, restart on power restoration and wake paths before
dispatch. Keep the target isolated on any uncertainty.

The previous ten seconds budgeted intervention and discharge. No retained
measurement establishes a ten-second damage threshold or a safe grace
period. A deadline after premature reuse would be too late. For this
attended benign trial require the owner to verify a way to interrupt all
feeds independently of the target, Pi and BLE, keep them disconnected,
and agree on cooling limits, escalation and positive cold-state checks
before restart. Rehearse the recovery procedure without NPU activity under
separate authority. Start intervention immediately on lost supervision,
hang, thermal alarm or uncertain ownership. No retry loop or automatic
return to Ubuntu. If power removal is uncertain, keep restart prohibited.
No forced cutoff on clean success. No fixed autonomous cut is proposed
for this stage. Remote-only operation needs its own assessed controls.

Labs confirms RAM boot, strict translation and COM2 are feasible. Current
Pi/SSH/BLE recovery can take minutes and can automatically restart. Labs
has not accepted this empirical handback or qualified the attended
alternative. Both require independent review.

## Optional observation

Labs `zhouyi27/experiments.md` and `runtime.log` for firmware 5b037032af67,
PM XBIN 513a208528d6, show simulated setup writes consistent with TCU,
TBU0 and TBU1 event 1 / SID 0x1e. No counter reads appeared in the sampled
windows. These may be firmware-owned. No IORT PMCG or verified lossless
Linux export was identified. NI700 QoS labels at 0x0d05a000 and 0x0d05b000
and shared CI700 XP6 are leads only. Do not program or reset monitors.

Use an approved existing read-only export if available. Record idle
baseline, dispatch, stop and post-stop windows with timing uncertainty,
event definition, filter, wrap, competing traffic and loss. Investigate
unexplained activity before advancing. Separate new requests from delayed
responses where possible. A quiet counter, aggregate SID or missing
sample cannot prove retirement, payload visibility or descriptor refetch.

## Progression after independent review of each stage

1. Repeat with fresh disjoint buffers, then reuse A/B/C after clean stop
   and matching status. Use new IDs and changed inputs (result changes by
   `3072 - i` per lane). Check every word, padding, hold reuse, restored
   tail and mapping generations. Repeat on the second line and page size.
2. With a separately reviewed multi-job profile, prebuild 30 disjoint
   allocations on one open. Compare sequential CREATEs with early and late
   publication of the second chain while the first is live. Require the
   ordered link store, notification, both correct jobs without another
   CREATE, and no handback until the whole chain stops. Vary natural timing.
   This tests functional linking. Claim refetch of a prefetched zero only
   with evidence of that zero, the subsequent link value and consumption.
3. Repeat with independent opens, simultaneous producers, reversed orders
   and distinct data. Check exactly-once owner attribution and no unrelated
   sync or release. Distinguish outstanding lifetimes from hardware overlap.
   Test separate pool retirement only on an established isolated topology.
4. Compare depths one and two at fixed workload and clock policy. Capture
   correct jobs/s, latency distributions, CPU and lock time, IRQs, DMA
   calls/bytes, thermal state and starvation. Compare the normal driver
   with instrumented results before extrapolating. Then qualify single
   Compass ADD, followed by a pinned ResNet50 graph, input and reference
   output with a declared comparison rule before batching. Tiled GEMM
   remains separately held.
5. Deliberate stalls, lost interrupts, failed abort/reset and isolation
   experiments require separate containment and authorization. Keep these
   in software until then. Normal success cannot validate failed recovery.

Compass 4.1 writes a job-specific RO address to a shared TEXT trailer.
The userspace coordinator's offline pair uses a private TEXT copy for
the second job, distinct mutable data and prebuilt TCBs. Only immutable
data may be shared. Keep the single-job path free of this copy. Drain
all matching statuses before callbacks or output access. A duplicated
fd still shares an owner. Compare true independent opens separately.
There is no new payload ABI or need for ioctls 24/25.
