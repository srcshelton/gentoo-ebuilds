#!/usr/bin/env python3
"""Run normal PCM and graphics checks on the operator's O6 after passive boot admission."""

import argparse
from array import array
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import time
import uuid


def result(status, detail):
    print(f"{status}: {detail}", flush=True)
    return {"status": status, "detail": detail}


def save(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")


def run(argv, folder, name, capture=False, timeout=15):
    with (folder / (name + ".log")).open("wb") as log:
        try:
            p = subprocess.run(argv, stdout=subprocess.PIPE if capture else log, stderr=log,
                               timeout=timeout, check=False, env={**os.environ, "LC_ALL": "C"})
        except (OSError, subprocess.TimeoutExpired) as exc:
            log.write(str(exc).encode())
            return -1, b""
    return p.returncode, p.stdout or b""


def privileged(command, noninteractive=False):
    if os.geteuid() == 0:
        return command
    return ["sudo", "-n", "--", *command] if noninteractive else ["sudo", "--", *command]


def collect_boot(args, folder):
    collector = Path(__file__).with_name("capture-o6-boot.py").resolve()
    cmd = [sys.executable, str(collector), "--release", args.release,
           "--image", str(args.image), "--sha256", args.sha256, "--root-partuuid", args.root_partuuid]
    for option in ("previous_boot_id", "reference_aml", "artifact_receipt", "artifact_receipt_sha256", "config"):
        value = getattr(args, option)
        if value:
            cmd.extend(["--" + option.replace("_", "-"), str(value)])
    cmd = privileged(cmd, noninteractive=args.collect_only)
    rc, raw = run(cmd, folder, "collector", capture=True, timeout=120)
    (folder / "boot.json").write_bytes(raw)
    try:
        boot = json.loads(raw)
        checks = boot["checks"]
        failed = [name for name, passed in checks.items() if passed is not True]
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"no usable collector receipt (exit {rc}); inspect {folder}/collector.log") from exc
    if rc or not checks or failed:
        issues = ", ".join(failed) or f"collector exit {rc} or empty checks"
        root = boot.get("root_evidence") or {}
        if "known_root_partition" in failed:
            issues += f": {root.get('error', 'no root probe result')}"
            if root.get("blkid_stderr"):
                issues += f" ({root['blkid_stderr']})"
        with (folder / "collector.log").open("a") as log:
            print(f"Admission refused: {issues}", file=log)
        raise ValueError(f"boot admission failed ({issues}); inspect {folder}/boot.json and collector.log")
    return boot


def admission(args, folder):
    boot = collect_boot(args, folder)
    if boot.get("hifi5_ownership", {}).get("admitted") is not True:
        raise ValueError(f"device checks blocked: HiFi5 aperture exclusion unverified; see hifi5_ownership in {folder}/boot.json")
    print(f"Review the full boot log and {len(boot['review_lines'])} flagged lines in {folder}/boot.json.")
    if input("With ordinary services, root and console healthy, type 'continue' to run device checks: ").strip() != "continue":
        raise ValueError("operator did not admit the boot")
    return boot


def pcm_devices():
    pcm = Path("/proc/asound/pcm")
    devices = []
    for line in pcm.read_text().splitlines() if pcm.exists() else ():
        match = re.match(r"^(\d+)-(\d+):\s*(.+)", line)
        if match:
            card, dev = map(int, match.groups()[:2])
            card_id = Path(f"/proc/asound/card{card}/id").read_text().strip()
            devices.append((card, dev, card_id, match[3]))
    return devices


def tone_ratio(raw, hz):
    samples = array("h", raw)
    if sys.byteorder != "little":
        samples.byteswap()
    # Check the known tone in a settled 100 ms window of each input channel.
    omega = 2 * math.pi * hz / 48000
    ratios = []
    for channel in (0, 1):
        vals = samples[48000 + channel:57600:2]
        mean = sum(vals) / len(vals)
        vals = [v - mean for v in vals]
        power = sum(v * v for v in vals)
        if power < len(vals) * 4**2:
            continue
        c = sum(v * math.cos(i * omega) for i, v in enumerate(vals))
        s = sum(v * math.sin(i * omega) for i, v in enumerate(vals))
        ratios.append(2 * (c*c + s*s) / (len(vals) * power))
    return max(ratios, default=0)


def irq_snapshot(boot_id):
    path = Path("/proc/sys/kernel/random/boot_id")
    if path.read_text().strip() != boot_id:
        raise ValueError("PCM IRQ baseline belongs to a different boot")
    snapshot = {"boot_id": boot_id, "monotonic_ns": time.monotonic_ns(),
                "interrupts": Path("/proc/interrupts").read_text().splitlines()}
    if path.read_text().strip() != boot_id:
        raise ValueError("boot changed while sampling PCM interrupts")
    return snapshot


def audio(args, folder, direction, devices, boot_id):
    tx = direction == "tx"
    if tx and not args.dp_sink:
        return result("blocked", "display audio requires a connected, selected audio-capable sink")
    if not tx and not args.input_hz:
        return result("blocked", "capture needs operator consent and a known input tone (--input-hz)")
    explicit = args.tx if tx else args.rx
    matches = []
    for card, dev, ident, desc in devices:
        address = f"hw:CARD={ident},DEV={dev}"
        if explicit and address != explicit:
            continue
        if tx:
            if not re.search(r"HDMI/DP \d+ i2s-hifi-\d+", desc) or "playback " not in desc:
                continue
            if not explicit and "HDMI/DP 0 i2s-hifi-0" not in desc:
                continue
        elif "capture " not in desc or "ALC256" not in desc or ("ALC256 Analog" not in desc and not explicit):
            continue
        matches.append((address, Path(f"/dev/snd/pcmC{card}D{dev}{'p' if tx else 'c'}")))
    if len(matches) != 1:
        return result("blocked", f"{direction}: missing or ambiguous advertised PCM ({len(matches)} matches)")
    address, node = matches[0]
    program = "aplay" if tx else "arecord"
    if not shutil.which(program) or not node.exists():
        return result("blocked", f"{program} or PCM node {node} unavailable")
    if not os.access(node, os.R_OK | os.W_OK):
        return result("blocked", f"sound device permission missing for {node}")
    cmd = [program, "-D", address, "-t", "raw", "-f", "S16_LE", "-r", "48000", "-c", "2",
           "--period-size=1024", "--buffer-size=4096", "--fatal-errors", "--duration=1", "-v"]
    save(folder / (direction + "-irqs-before.json"), irq_snapshot(boot_id))
    try:
        rc, raw = run(cmd + (["/dev/zero"] if tx else []), folder, direction, capture=not tx, timeout=8)
    finally:
        save(folder / (direction + "-irqs-after.json"), irq_snapshot(boot_id))
    if rc:
        log = (folder / (direction + ".log")).read_text(errors="replace")
        blocked = re.search(r"Device or resource busy|Permission denied", log, re.I)
        return result("blocked" if blocked else "failed", f"{address}: {program} exit {rc}; see {direction}.log")
    if tx:
        return result("passed", f"{address}: one-second display playback completed and closed")
    ratio = tone_ratio(raw, args.input_hz) if len(raw) == 192000 else 0
    return result("passed" if ratio >= 0.5 else "failed",
                  f"{address}: {len(raw)} bytes, {args.input_hz:g} Hz power fraction {ratio:.3f}, SHA256 {hashlib.sha256(raw).hexdigest()}")


def render(folder):
    if os.environ.get("WAYLAND_DISPLAY"):
        program = "glmark2-es2-wayland"
    elif os.environ.get("DISPLAY"):
        program = "glmark2-es2"
    else:
        return result("blocked", "graphical user session / display credentials unavailable")
    nodes = [Path("/dev/dri") / p.name for p in Path("/sys/class/drm").glob("renderD*")
             if (p / "device/driver").resolve().name == "panthor"]
    if not nodes or not any(os.access(p, os.R_OK | os.W_OK) for p in nodes):
        return result("blocked", "Panthor render node absent or inaccessible")
    if not shutil.which(program):
        return result("blocked", f"{program} unavailable")
    rc, _ = run([program, "--off-screen", "--size", "800x600", "--validate", "-b", "build:use-vbo=true"],
                folder, "render", timeout=30)
    log = (folder / "render.log").read_text(errors="replace")
    renderer = re.search(r"GL_RENDERER:\s*([^\n]+)", log)
    if rc or not renderer:
        credentials = re.search(r"unable to open display|couldn.t open display|failed to connect|not authorized", log, re.I)
        return result("blocked" if credentials else "failed", f"render context/readback unavailable; see render.log (exit {rc})")
    if not re.search(r"Mali|Immortalis", renderer[1], re.I):
        return result("blocked", "hardware renderer mismatch: " + renderer[1])
    return result("passed" if "Validation: Success" in log else "failed", renderer[1] + "; see render.log")


def linlon_cluster_card(sysfs=None):
    sysfs = sysfs or Path("/sys")
    platform = sysfs / "bus/platform"
    devices = platform / "devices"
    try:
        cluster_driver = (platform / "drivers/linlondp-cluster").resolve(strict=True)
        dpu_driver = (platform / "drivers/linlondp").resolve(strict=True)
        masters = [p.resolve(strict=True) for p in devices.glob("CIXH50C0:*")
                   if (p / "driver").is_symlink() and (p / "driver").resolve(strict=True) == cluster_driver]
        if len(masters) != 1:
            return None
        master = masters[0]
        dpus = set()
        # The cluster adds these links while binding. DRM is allocated on
        # its first DPU. The link ends are real devices, not the link itself.
        prefix = "supplier:platform:"
        for original in master.glob(prefix + "CIXH5010:*"):
            dpu = (devices / original.name.removeprefix(prefix)).resolve(strict=True)
            link = original.resolve(strict=True)
            reciprocal = dpu / ("consumer:platform:" + master.name)
            if (dpu in dpus or not all(p.is_symlink() for p in
                                       (original, reciprocal, link / "supplier", link / "consumer", dpu / "driver"))
                    or (link / "consumer").resolve(strict=True) != master
                    or (link / "supplier").resolve(strict=True) != dpu
                    or reciprocal.resolve(strict=True) != link
                    or (dpu / "driver").resolve(strict=True) != dpu_driver):
                return None
            dpus.add(dpu)
        cards = []
        for entry in (sysfs / "class/drm").glob("card*"):
            parent = entry / "device"
            if re.fullmatch(r"card[0-9]+", entry.name) and parent.is_symlink():
                dpu = parent.resolve(strict=True)
                if dpu in dpus:
                    cards.append((master, entry.resolve(strict=True), dpu))
        return cards[0] if len(cards) == 1 else None
    except (OSError, RuntimeError):
        return None


def matches_kms_card(card, cluster, sysfs=None):
    _, drm_card, dpu = cluster
    sysfs = sysfs or Path("/sys")
    try:
        node = os.stat(card)
        if not stat.S_ISCHR(node.st_mode):
            return False
        sysdev = sysfs / "dev/char" / f"{os.major(node.st_rdev)}:{os.minor(node.st_rdev)}"
        parent = sysdev / "device"
        return (sysdev.is_symlink() and sysdev.resolve(strict=True) == drm_card
                and parent.is_symlink() and parent.resolve(strict=True) == dpu)
    except (OSError, RuntimeError):
        return False


def upper_plane(args, folder):
    if args.release.endswith("-ssdt"):
        return result("not_applicable", "native O6 1.2.4 has no Linlon cluster")
    cluster = linlon_cluster_card()
    if cluster is None:
        return result("blocked", "no unique DRM card on a DPU linked to the bound Linlon cluster")
    if args.upper_plane:
        card, plane, crtc, connector, mode = args.upper_plane
    else:
        card = str(Path("/dev/dri") / cluster[1].name)
    if not shutil.which("modetest") or not os.access(card, os.R_OK | os.W_OK):
        return result("blocked", "modetest or access to the chosen KMS card is missing")
    if not matches_kms_card(card, cluster):
        return result("blocked", "selected character device does not resolve to the Linlon cluster DRM card")
    base = ["modetest", "-a", "-D", card]
    rc, raw = run(base + ["-c", "-p"], folder, "kms-query", capture=True)
    (folder / "kms-topology.txt").write_bytes(raw)
    section = raw.decode(errors="replace").partition("Planes:")[2]
    ids = re.findall(r"^(\d+)\s+\d+\s+\d+\s+", section, re.M)
    if rc or not ids:
        return result("blocked", "unavailable universal plane topology")
    if len(ids) <= 32:
        return result("blocked", f"full-profile cluster advertised {len(ids)} planes; upper-plane operation untested")
    connected = re.findall(rb"^(\d+)\s+\d+\s+connected\s+", raw, re.M)
    if not connected:
        return result("blocked", "no connected display on the Linlon KMS card")
    if not args.upper_plane:
        print(raw.decode(errors="replace"))
        selection = input("Enter upper PLANE, CRTC, CONNECTOR and current MODE, or Enter to skip: ").split()
        if len(selection) != 4 or not all(x.isdecimal() for x in selection[:3]):
            return result("blocked", "no compatible upper-plane route selected")
        plane, crtc, connector, mode = selection
    if connector.encode() not in connected:
        return result("blocked", f"connector {connector} is not connected")
    if plane not in ids[32:]:
        return result("blocked", f"plane {plane} is absent or below kernel index 32")
    print(f"Review {folder}/kms-topology.txt. Confirm the unleased Linlon card, connected monitor, "
          f"exclusive test seat, current mode {mode}, compatible CRTC, overlay/XR24 and display recovery.")
    if input("Type 'show' to commit the pattern for five seconds: ").strip() != "show":
        return result("blocked", "upper-plane display test not admitted by operator")
    if linlon_cluster_card() != cluster or not matches_kms_card(card, cluster):
        return result("blocked", "Linlon cluster DRM card identity changed before the modeset")
    cmd = base + ["-s", f"{connector}@{crtc}:{mode}", "-P", f"{plane}@{crtc}:128x128+32+32@XR24"]
    with (folder / "kms-commit.log").open("wb") as log:
        with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=log, stderr=log) as proc:
            try:
                time.sleep(1)
                _, active = run(base + ["-p"], folder, "kms-active", capture=True)
                (folder / "kms-active.txt").write_bytes(active)
                time.sleep(4)
                proc.communicate(input=b"\n", timeout=5)
            finally:
                if proc.poll() is None:
                    proc.kill()
    mapped = re.search(rb"^" + plane.encode() + rb"\s+" + crtc.encode() + rb"\s+[1-9]\d*\s", active, re.M)
    if proc.returncode or not mapped:
        return result("failed", "no committed upper-plane framebuffer/CRTC mapping")
    seen = input("After restoring the ordinary display, type 'seen' if the pattern was visible: ").strip()
    return result("passed" if seen == "seen" else "failed", f"plane index {ids.index(plane)}, object {plane}, CRTC {crtc}")


def new_log(start, end):
    if end[:len(start)] != start:
        raise ValueError("kernel log continuity lost")
    return end[len(start):]


def reject_kernel_fault(lines):
    pattern = (r"SError|kernel panic|Oops:|BUG:|F_TRANSL|IOMMU.*fault|SMMU.*fault|"
               r"DMA.*(?:timed out|timeout|failed to (?:stop|disable))")
    if re.search(pattern, "\n".join(lines), re.I):
        raise ValueError("new kernel fault in qualification interval")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", required=True)
    parser.add_argument("--image", required=True, type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--root-partuuid", required=True, help="known-good root GPT partition UUID")
    parser.add_argument("--output", type=Path, help="new private directory (default: unique current-directory name)")
    parser.add_argument("--previous-boot-id", help="native reference boot UUID for SSDT-only comparison")
    parser.add_argument("--reference-aml", type=Path, help="reference native DSDT.aml and ORIONO6.aml directory")
    parser.add_argument("--artifact-receipt", type=Path, help="independently verified CI package receipt")
    parser.add_argument("--artifact-receipt-sha256", help="independently recorded SHA-256 of that receipt")
    parser.add_argument("--config", type=Path, help="retained config extracted from the exact CI package")
    parser.add_argument("--collect-only", action="store_true", help="capture passive boot evidence without operator prompts or device tests")
    parser.add_argument("--dp-sink", action="store_true", help="selected display link has a connected audio-capable sink")
    parser.add_argument("--input-hz", type=float, help="known continuous analog input tone with recording consent")
    parser.add_argument("--tx", help="specific HDMI/DP hw:CARD=<id>,DEV=<n>")
    parser.add_argument("--rx", help="specific ALC256 capture hw:CARD=<id>,DEV=<n>")
    parser.add_argument("--upper-plane", nargs=5, metavar=("CARD", "PLANE", "CRTC", "CONNECTOR", "MODE"))
    parser.add_argument("--headless", action="store_true",
                        help="qualify rendering without physical audio or scanout fixtures")
    parser.add_argument("--wait-for-wake", action="store_true", help="wait for an independently initiated human suspend/wake after a passing baseline")
    args = parser.parse_args()
    if not re.fullmatch(r"(?:6\.18|7\.3)\.\d+-cix-o6-acpi-fw1\.2-arm64-64k(?:-ssdt)?", args.release):
        parser.error("expected an O6 firmware 1.2 ACPI 64 KiB candidate release")
    if args.input_hz is not None and not 20 <= args.input_hz <= 20000:
        parser.error("input tone must be 20–20000 Hz")
    if args.upper_plane and not all(x.isdecimal() for x in args.upper_plane[1:4]):
        parser.error("plane, CRTC and connector require numeric DRM object IDs")
    if args.collect_only and any((args.dp_sink, args.input_hz, args.tx, args.rx, args.upper_plane, args.wait_for_wake)):
        parser.error("--collect-only cannot be combined with functional or wake options")
    if args.headless and any((args.collect_only, args.dp_sink, args.input_hz, args.tx, args.rx, args.upper_plane)):
        parser.error("--headless needs functional checks and excludes physical fixture options")
    os.umask(0o077)
    out = args.output or Path("o6-session-" + uuid.uuid4().hex)
    try:
        out.mkdir(mode=0o700)
    except OSError as exc:
        parser.exit(1, f"Cannot create a new private receipt directory: {exc}\n")
    print("Private evidence:", out.resolve(), flush=True)
    if args.collect_only:
        folder = out / "initial"
        folder.mkdir(mode=0o700)
        receipt = {"phase": "initial", "mode": "collection", "release": args.release, "passive_admission": False}
        try:
            boot = collect_boot(args, folder)
            receipt.update(boot_id=boot["boot_id"], passive_admission=True)
        except (OSError, ValueError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
            receipt["error"] = str(exc) or type(exc).__name__
            print(receipt["error"], file=sys.stderr)
        save(folder / "result.json", receipt)
        return int(not receipt["passive_admission"])
    before = None
    for phase in (["initial", "post-wake"] if args.wait_for_wake else ["initial"]):
        folder = out / phase
        folder.mkdir(mode=0o700)
        steps = {}
        receipt = {"phase": phase, "release": args.release, "steps": steps, "passed": False}
        try:
            receipt["coverage"] = "headless" if args.headless else "audiovisual"
            boot = admission(args, folder)
            receipt["boot_id"] = boot["boot_id"]
            if before:
                delta = new_log(before["dmesg"], boot["dmesg"])
                pm = [s for s in delta if re.search(r"PM: suspend (entry|exit)", s)]
                if (boot["boot_id"] != before["boot_id"] or len(pm) != 2 or
                        "PM: suspend entry (s2idle)" not in pm[0] or "PM: suspend exit" not in pm[1]):
                    raise ValueError("one completed s2idle and same boot ID not established")
                receipt["sleep_events"] = pm
                (folder / "wake-kernel-delta.log").write_text("\n".join(delta) + "\n")
                reject_kernel_fault(delta)
            if args.headless:
                for name in ("tx", "rx", "upper_plane"):
                    steps[name] = result("untested", "physical fixture unavailable")
                checks = (("render", lambda: render(folder)),)
            else:
                receipt["pcm_evidence"] = {
                    "provider_stop": "not instrumented; userspace completion and close are checked",
                    "period_callbacks": "not instrumented; stream results are recorded per endpoint",
                }
                devices = pcm_devices()
                checks = (("tx", lambda: audio(args, folder, "tx", devices, boot["boot_id"])),
                          ("rx", lambda: audio(args, folder, "rx", devices, boot["boot_id"])),
                          ("render", lambda: render(folder)), ("upper_plane", lambda: upper_plane(args, folder)))
            for name, test in checks:
                steps[name] = test()
                save(folder / "result.json", receipt)
                if steps[name]["status"] == "failed":
                    break
            rc, raw = run(privileged(["dmesg", "--color=never"]), folder, "final-kernel", capture=True)
            (folder / "final-kernel.log").write_bytes(raw)
            if rc:
                raise ValueError("final dmesg unavailable")
            final = raw.decode(errors="replace").splitlines()
            delta = new_log(boot["dmesg"], final)
            (folder / "kernel-delta.log").write_text("\n".join(delta) + "\n")
            reject_kernel_fault(delta)
            if Path("/proc/sys/kernel/random/boot_id").read_text().strip() != boot["boot_id"]:
                raise ValueError("boot ID changed")
            print(f"Review {folder}/kernel-delta.log and the external transcript.")
            passed = all(steps.get(name, {}).get("status") in {"passed", "not_applicable"} for name, _ in checks)
            if args.headless:
                passed = steps.get("render", {}).get("status") == "passed"
            receipt["passed"] = passed and input("Type 'pass' if completed checks and log are clean: ").strip() == "pass"
            before = {"boot_id": boot["boot_id"], "dmesg": final}
        except (EOFError, OSError, ValueError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
            receipt["error"] = str(exc) or type(exc).__name__
            print(receipt["error"], file=sys.stderr)
        save(folder / "result.json", receipt)
        if not receipt["passed"]:
            return 1
        if args.wait_for_wake and phase == "initial":
            print("Baseline passed. Only after separate authorisation, initiate one s2idle and wake manually.")
            if input("After returning on the same boot, type 'awake' to start post-wake checks: ").strip() != "awake":
                return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
