#!/usr/bin/env python3
"""Exercise O6 session gates without opening hardware or invoking sudo."""

import base64
import contextlib
import gzip
import importlib.util
import io
import json
import math
import os
from pathlib import Path
import stat
import struct
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch


spec = importlib.util.spec_from_file_location("session", Path(__file__).with_name("check-o6-session.py"))
session = importlib.util.module_from_spec(spec)
spec.loader.exec_module(session)


collector_spec = importlib.util.spec_from_file_location("collector", Path(__file__).with_name("capture-o6-boot.py"))
collector = importlib.util.module_from_spec(collector_spec)
collector_spec.loader.exec_module(collector)


class SessionTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.output = self.root / "receipt"
        self.boot_id = "mock-boot"
        self.log = ["Linux version fixture"]
        self.calls = []
        self.hifi5_admitted = True
        self.bad_hash = False
        self.bad_wake = False
        self.sysfs = self.root / "board"
        self.write("/proc/interrupts", "CPU0\n44: 1 GICv3 dma1chan0")
        self.write("/proc/asound/pcm", "01-00: HDMI/DP 0 i2s-hifi-0 : playback 1\n00-00: ALC256 Analog : capture 1")
        self.write("/proc/asound/card0/id", "analog")
        self.write("/proc/asound/card1/id", "dp")
        self.write("/dev/snd/pcmC1D0p", "")
        self.write("/dev/snd/pcmC0D0c", "")
        self.write("/dev/dri/renderD128", "")
        driver = self.sysfs / "sys/class/drm/renderD128/device/driver"
        driver.parent.mkdir(parents=True)
        driver.symlink_to(self.sysfs / "panthor")
        self.write("/proc/sys/kernel/random/boot_id", self.boot_id)
        self.tone = b"".join(struct.pack("<hh", int(5000 * math.sin(i * 997 * 2 * math.pi / 48000)), 0)
                             for i in range(48000))

    def write(self, name, data):
        path = self.sysfs / name.lstrip("/")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data)

    def run_mock(self, argv, folder, name, **kwargs):
        self.calls.append(name)
        (folder / (name + ".log")).touch()
        if name == "collector":
            if self.collect_only:
                self.assertEqual(argv[:3], ["sudo", "-n", "--"])
                for opt, expected in (("--artifact-receipt", "receipt.json"), ("--artifact-receipt-sha256", "1"*64),
                                      ("--config", "retained-config")):
                    self.assertEqual(argv[argv.index(opt) + 1], expected)
            data = {"hifi5_ownership": {"admitted": self.hifi5_admitted}, "checks": {"image": not self.bad_hash}, "review_lines": [], "boot_id": self.boot_id, "dmesg": self.log.copy()}
            return int(self.bad_hash), json.dumps(data).encode()
        if name == "tx":
            self.write("/proc/interrupts", "CPU0\n44: 2 GICv3 dma1chan0")
            self.assertIn("hw:CARD=dp,DEV=0", argv)
        if name == "rx":
            self.assertIn("hw:CARD=analog,DEV=0", argv)
            return 0, self.tone
        if name == "render":
            (folder / "render.log").write_text("GL_RENDERER: Mali-G720 (Panfrost)\nValidation: Success\n")
        if name == "final-kernel":
            return 0, "\n".join(self.log).encode()
        return 0, b""

    def respond(self, prompt):
        if "type 'awake'" in prompt:
            self.log += ["PM: suspend entry (s2idle)", "PM: suspend exit"]
            if self.bad_wake:
                self.boot_id = "different-boot"
            return "awake"
        return "continue" if "'continue'" in prompt else "pass"

    def run_session(self, *extra):
        def path(value):
            name = str(value)
            if name.startswith(("/proc/", "/dev/", "/sys/")):
                return self.sysfs / name.lstrip("/")
            return Path(value)
        cmd = ["check", "--image", "Image", "--sha256", "0"*64, "--output", str(self.output),
               "--root-partuuid", "mock-root", "--release", "7.3.7-cix-o6-acpi-fw1.2-arm64-64k-ssdt", *extra]
        self.collect_only = "--collect-only" in extra
        prompt = MagicMock(side_effect=AssertionError("collection requested an operator prompt")) if self.collect_only else self.respond
        mask = os.umask(0o077)
        self.addCleanup(os.umask, mask)
        with patch.object(sys, "argv", cmd), patch.object(session, "Path", side_effect=path), \
             patch.object(session, "run", side_effect=self.run_mock), patch("builtins.input", side_effect=prompt), \
             patch.object(session.os, "geteuid", return_value=1000), \
             patch.object(session.shutil, "which", return_value="/mock/program"), patch.dict(os.environ, {"DISPLAY": ":0"}), \
             contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return session.main()

    def test_two_phases(self):
        self.assertEqual(self.run_session("--dp-sink", "--input-hz", "997", "--wait-for-wake"), 0)
        for phase in ("initial", "post-wake"):
            data = json.loads((self.output / phase / "result.json").read_text())
            self.assertTrue(data["passed"])
            self.assertEqual(data["steps"]["upper_plane"]["status"], "not_applicable")
            self.assertEqual(data["boot_id"], "mock-boot")
        self.assertEqual(self.output.stat().st_mode & 0o777, 0o700)
        self.assertEqual((self.output / "post-wake/result.json").stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.calls.count("tx"), 2)
        for phase in ("initial", "post-wake"):
            for direction in ("tx", "rx"):
                before, after = [json.loads((self.output / phase / f"{direction}-irqs-{when}.json").read_text())
                                 for when in ("before", "after")]
                self.assertEqual(before["boot_id"], after["boot_id"])
                self.assertGreaterEqual(after["monotonic_ns"], before["monotonic_ns"])
                self.assertIn("dma1chan0", after["interrupts"][-1])

    def test_hifi5_blocks_functional_admission(self):
        self.hifi5_admitted = False
        self.assertEqual(self.run_session(), 1)
        self.assertEqual(self.calls, ["collector"])
        receipt = json.loads((self.output / "initial/result.json").read_text())
        self.assertIn("HiFi5", receipt["error"])

    def test_hifi5_memory_witnesses(self):
        log = ("[    0.000000] CIX HiFi5: Orion O6 audio aperture "
               "0xcde00000-0xcfffffff excluded from Linux RAM (early no-map)")
        ram = "a8000000-cddfffff : System RAM\nd0000000-fffdffff : System RAM"
        claim = log.replace("early no-map", "EFI claim")
        for evidence, layout, admitted in (
                (log, ram, False), (log.replace("early no-map", "firmware"), ram, True),
                (claim, ram, False), (log + "\n" + claim, ram, False),
                ("", ram, False), (log, ram + "\ncde00000-cde0ffff : System RAM", False),
                (log, "a8000000-fffdffff : System RAM", False),
                (log, "00000000-00000000 : System RAM", False), (log, None, False)):
            with self.subTest(layout=layout, evidence=evidence):
                self.assertEqual(collector.hifi5_ownership(evidence, layout)["admitted"], admitted)

    def test_hifi5_claim_requires_complete_efi_formatter_slots(self):
        claim = ("[    0.000000] CIX HiFi5: Orion O6 audio aperture "
                 "0xcde00000-0xcfffffff excluded from Linux RAM (EFI claim)")
        ram = "a8000000-cddfffff : System RAM\nd0000000-fffdffff : System RAM"
        # Both kernels print 15 fixed-width attributes into char buf[64].
        # The exact stock line retains the two spaces of the inactive UC slot.
        address = "[    0.000000] efi:   0x0000cde00000-0x0000cfffffff "
        attrs = "[type=2147500888|   |  |  |  |  |  |  |  |  |  |   |WB|WT|WC|  "
        self.assertEqual(len(attrs), 63)
        exact = address + attrs
        before = exact.replace("cde00000-0x0000cfffffff", "a8000000-0x0000cddfffff")
        neighboring = before.replace(attrs, "[Conventional|   |  |  |  |  |  |  |  |  |  |   |WB|WT|WC|  ]")
        early = attrs.split("|")
        runtime = "|".join([early[0], "RUN", *early[2:]])
        special = "|".join([*early[:5], "SP", *early[6:]])
        good = (exact, exact + "]", address + attrs[:-2] + "UC",
                neighboring + "\n" + exact)
        for evidence in good:
            with self.subTest(admitted=True, evidence=evidence):
                report = collector.hifi5_ownership(claim + "\n" + evidence, ram)
                self.assertTrue(report["admitted"])
                self.assertEqual(report["efi_claim_descriptors"][0][:2], (0xcde00000, 0xcfffffff))
                self.assertIn("WB", report["efi_claim_descriptors"][0][2])

        for evidence in (
                address + runtime, address + special, address.rstrip(),
                address + attrs.replace("|WB|", "|  |"), address + attrs.replace("|WB|", "|W |"),
                address + attrs.replace("|   |", "|RU|", 1),
                address + special.replace("|SP|", "|S |"), address + attrs.replace("|WB|", "|ZZ|"),
                address + attrs.replace("WB|WT", "WT|WB"), address + attrs.strip(), exact[:-1],
                exact[:-1] + "]", exact + " ]", exact + "]!", exact + "]]",
                address + "[type=2147500888|attr=0x0000000000000008]",
                address + attrs.replace("2147500888", "2147500889"),
                exact.replace("cfffffff", "cfefffff"), exact.replace("cde00000", "cdd00000"),
                exact + "\n" + exact, exact + "\n" + before,
                exact + "\n" + before.split("|", 1)[0] + " (clipped)",
                exact + "\n" + address + "[Conventional|   |  ",
                exact + "\n" + exact.replace("cfffffff", "cddddddd"),
                exact + "\n" + exact.replace("-0x0000cfffffff", "-0x"),
        ):
            with self.subTest(admitted=False, evidence=evidence):
                self.assertFalse(collector.hifi5_ownership(claim + "\n" + evidence, ram)["admitted"])

        for layout in (ram.splitlines()[0], ram.splitlines()[1], ram + "\ncde00000-cde00fff : System RAM"):
            with self.subTest(layout=layout):
                self.assertFalse(collector.hifi5_ownership(claim + "\n" + exact, layout)["admitted"])
        self.assertFalse(collector.hifi5_ownership(exact, ram)["admitted"])

    def test_admission_fail_closed(self):
        self.bad_hash = True
        self.assertEqual(self.run_session("--dp-sink", "--input-hz", "997"), 1)
        self.assertEqual(self.calls, ["collector"])

    def test_passive_collection_preserves_failed_receipt_without_prompts(self):
        args = ("--collect-only", "--artifact-receipt", "receipt.json", "--artifact-receipt-sha256", "1"*64,
                "--config", "retained-config")
        for rejected in (False, True):
            with self.subTest(rejected=rejected):
                self.bad_hash = rejected
                self.output = self.root / f"collection-{rejected}"
                self.calls.clear()
                self.assertEqual(self.run_session(*args), int(rejected))
                self.assertEqual(self.calls, ["collector"])
                boot = json.loads((self.output / "initial/boot.json").read_text())
                receipt = json.loads((self.output / "initial/result.json").read_text())
                self.assertEqual(boot["checks"]["image"], not rejected)
                self.assertEqual(receipt["passive_admission"], not rejected)
                if rejected:
                    self.assertIn("image", receipt["error"])
                    self.assertIn("Admission refused: image", (self.output / "initial/collector.log").read_text())

    def test_missing_fixtures_prevent_suspend(self):
        self.assertEqual(self.run_session("--wait-for-wake"), 1)
        steps = json.loads((self.output / "initial/result.json").read_text())["steps"]
        self.assertEqual(steps["rx"]["status"], "blocked")
        self.assertEqual(steps["tx"]["status"], "blocked")
        self.assertFalse((self.output / "post-wake").exists())

    def test_attended_headless_wake_preserves_coverage(self):
        self.assertEqual(self.run_session("--headless", "--wait-for-wake"), 0)
        for phase in ("initial", "post-wake"):
            data = json.loads((self.output / phase / "result.json").read_text())
            self.assertTrue(data["passed"])
            self.assertEqual(data["coverage"], "headless")
            self.assertEqual(data["steps"]["render"]["status"], "passed")
            for name in ("tx", "rx", "upper_plane"):
                self.assertEqual(data["steps"][name]["status"], "untested")
        self.assertEqual(self.calls.count("render"), 2)
        self.assertNotIn("tx", self.calls)
        self.assertNotIn("rx", self.calls)

    def test_fault_during_sleep_blocks_post_wake_checks(self):
        respond = self.respond
        def wake_fault(prompt):
            answer = respond(prompt)
            if answer == "awake":
                self.log.append("arm-dma350: channel stop timed out")
            return answer
        self.respond = wake_fault
        self.assertEqual(self.run_session("--headless", "--wait-for-wake"), 1)
        self.assertEqual(self.calls.count("render"), 1)
        data = json.loads((self.output / "post-wake/result.json").read_text())
        self.assertFalse(data["passed"])
        self.assertIn("new kernel fault", data["error"])

    def test_restart_rejects_post_wake_devices(self):
        self.bad_wake = True
        self.assertEqual(self.run_session("--dp-sink", "--input-hz", "997", "--wait-for-wake"), 1)
        self.assertEqual(self.calls.count("tx"), 1)

    def linlon_fixture(self, name="kms"):
        sysfs = self.root / name / "sys"
        platform = sysfs / "bus/platform"
        devices = platform / "devices"
        devices.mkdir(parents=True)
        for driver in ("linlondp", "linlondp-cluster", "panthor", "trilin-dptx"):
            (platform / "drivers" / driver).mkdir(parents=True)

        def device(devname, driver):
            dev = sysfs / "devices/platform" / devname
            dev.mkdir(parents=True)
            (devices / devname).symlink_to(dev)
            (dev / "driver").symlink_to(platform / "drivers" / driver)
            return dev

        master = device("CIXH50C0:00", "linlondp-cluster")
        dpus = [device(f"CIXH5010:{i:02x}", "linlondp") for i in range(5)]
        for supplier in dpus + [device(f"CIXH502F:{i:02x}", "trilin-dptx") for i in range(5)]:
            link = sysfs / "devices/virtual/devlink" / supplier.name
            link.mkdir(parents=True)
            (master / ("supplier:platform:" + supplier.name)).symlink_to(link)
            (supplier / ("consumer:platform:" + master.name)).symlink_to(link)
            (link / "supplier").symlink_to(supplier)
            (link / "consumer").symlink_to(master)
        for index, parent in ((0, device("cix-gpu", "panthor")), (1, dpus[0])):
            self.add_kms_node(sysfs, parent, index)
        return sysfs, master, dpus, dpus[0] / "drm/card1"

    def add_kms_node(self, sysfs, parent, index):
        node = parent / "drm" / f"card{index}"
        node.mkdir(parents=True)
        (node / "device").symlink_to(parent)
        for directory, name in (("class/drm", node.name), ("dev/char", f"226:{index}")):
            target = sysfs / directory
            target.mkdir(parents=True, exist_ok=True)
            (target / name).symlink_to(node)

    def test_linlon_cluster_card_uses_the_exact_dpu_link(self):
        sysfs, master, dpus, card = self.linlon_fixture()
        self.assertEqual(session.linlon_cluster_card(sysfs),
                         (master.resolve(), card.resolve(), dpus[0].resolve()))
        for unwanted in ("individual", "direct-master", "unbound-master", "unbound-dpu", "bad-supplier",
                         "bad-consumer", "link-to-dpu", "one-way-link", "two-cards", "two-masters"):
            with self.subTest(unwanted=unwanted):
                root, parent, slaves, drm = self.linlon_fixture(unwanted)
                edge = parent / "supplier:platform:CIXH5010:00"
                reciprocal = slaves[0] / "consumer:platform:CIXH50C0:00"
                if unwanted in ("individual", "direct-master"):
                    (drm / "device").unlink()
                    target = parent
                    if unwanted == "individual":
                        target = root / "devices/platform/CIXH5010:05"
                        target.mkdir()
                        (target / "driver").symlink_to(root / "bus/platform/drivers/linlondp")
                    (drm / "device").symlink_to(target)
                elif unwanted == "unbound-master":
                    (parent / "driver").unlink()
                elif unwanted == "unbound-dpu":
                    (slaves[0] / "driver").unlink()
                elif unwanted in ("bad-supplier", "bad-consumer"):
                    endpoint = edge / unwanted.removeprefix("bad-")
                    endpoint.unlink()
                    endpoint.symlink_to(slaves[1])
                elif unwanted == "link-to-dpu":
                    edge.unlink()
                    edge.symlink_to(slaves[0])
                elif unwanted == "one-way-link":
                    reciprocal.unlink()
                elif unwanted == "two-cards":
                    self.add_kms_node(root, slaves[1], 2)
                else:
                    second = root / "bus/platform/devices/CIXH50C0:01"
                    second.mkdir()
                    (second / "driver").symlink_to(root / "bus/platform/drivers/linlondp-cluster")
                self.assertIsNone(session.linlon_cluster_card(root))

    def test_linlon_character_device_requires_the_exact_primary_node(self):
        sysfs, _, dpus, _ = self.linlon_fixture()
        cluster = session.linlon_cluster_card(sysfs)
        fake_os = MagicMock(wraps=os)
        for mode, minor, expected in ((stat.S_IFREG, 1, False), (stat.S_IFCHR, 0, False), (stat.S_IFCHR, 1, True)):
            fake_os.stat.return_value = SimpleNamespace(st_mode=mode, st_rdev=os.makedev(226, minor))
            with self.subTest(mode=mode, minor=minor), patch.object(session, "os", fake_os):
                self.assertEqual(session.matches_kms_card("/dev/dri/by-path/selected-card", cluster, sysfs), expected)
        # A different primary node on the same DPU is still the wrong major/minor mapping.
        link = sysfs / "dev/char/226:1"
        link.unlink()
        second = dpus[0] / "drm/card2"
        second.mkdir()
        (second / "device").symlink_to(dpus[0])
        link.symlink_to(second)
        with patch.object(session, "os", fake_os):
            self.assertFalse(session.matches_kms_card("/dev/dri/card1", cluster, sysfs))

    def test_upper_plane_requires_live_mapping(self):
        card = "/dev/dri/card1"
        args = SimpleNamespace(release="full", upper_plane=[card, "132", "2", "3", "1080p"])
        topology = b"Connectors:\n3 8 connected HDMI-A-1\nPlanes:\n" + b"".join(
            f"{n} 0 0 0 0 0\n".encode() for n in range(100, 133))
        process = MagicMock()
        process.returncode = 0
        process.poll.return_value = 0
        root, _, dpus, _ = self.linlon_fixture()
        fake_os = MagicMock(wraps=os)
        fake_os.access.return_value = True
        fake_os.stat.return_value = SimpleNamespace(st_mode=stat.S_IFCHR, st_rdev=os.makedev(226, 1))
        fake_path = lambda p: root if p == "/sys" else Path(p)
        small = topology[:topology.rindex(b"132")]
        with patch.object(session, "Path", side_effect=fake_path), patch.object(session, "os", fake_os), \
             patch.object(session, "run", return_value=(0, small)), \
             patch.object(session.shutil, "which", return_value="modetest"):
            self.assertEqual(session.upper_plane(args, self.root)["status"], "blocked")
        for live, expected in ((b"132 2 45 0 0\n", "passed"), (b"132 2 0 0 0\n", "failed")):
            with patch.object(session, "Path", side_effect=fake_path), patch.object(session, "os", fake_os), \
                 patch.object(session, "run", side_effect=[(0, topology), (0, live)]), \
                 patch.object(session.shutil, "which", return_value="modetest"), patch.object(session.time, "sleep"), \
                 patch.object(session.subprocess, "Popen") as popen, patch("builtins.input", side_effect=["show", "seen"]), \
                 contextlib.redirect_stdout(io.StringIO()):
                popen.return_value.__enter__.return_value = process
                self.assertEqual(session.upper_plane(args, self.root)["status"], expected)

        def approve_after_unbind(prompt):
            if "Enter upper" in prompt:
                return "132 2 3 1080p"
            (dpus[0] / "consumer:platform:CIXH50C0:00").unlink()
            return "show"

        with patch.object(session, "Path", side_effect=fake_path), patch.object(session, "os", fake_os), \
             patch.object(session, "run", return_value=(0, topology)) as query, \
             patch.object(session.shutil, "which", return_value="modetest"), \
             patch.object(session.subprocess, "Popen") as popen, \
             patch("builtins.input", side_effect=approve_after_unbind), contextlib.redirect_stdout(io.StringIO()):
            receipt = session.upper_plane(SimpleNamespace(release="full", upper_plane=None), self.root)
            self.assertEqual(receipt["status"], "blocked")
            self.assertIn("changed before", receipt["detail"])
            self.assertEqual(query.call_args.args[0], ["modetest", "-a", "-D", card, "-c", "-p"])
            popen.assert_not_called()

    def test_cpu_optional_exports(self):
        cpu = self.sysfs / "cpu"
        acpi = self.sysfs / "acpi"
        self.write("/cpu/present", "0-1")
        self.write("/cpu/online", "0")
        self.write("/cpu/cpu0/regs/identification/midr_el1", "0x1234")
        self.write("/cpu/cpufreq/policy0/related_cpus", "0 1")
        self.write("/acpi/ACPI0007:45/uid", "19")
        (acpi / "ACPI0007:45/physical_node").symlink_to(cpu / "cpu0")
        observation = collector.cpu_topology(cpu, acpi)
        self.assertEqual(observation["cpus"][0]["acpi_uid"], "19")
        self.assertEqual(observation["cpus"][0]["midr_el1"], "0x1234")
        self.assertFalse(observation["cpus"][1]["online"])
        self.assertIsNone(observation["cpus"][1]["midr_el1"])
        self.assertIsNone(observation["cpufreq_policies"]["policy0"]["scaling_driver"])
        self.assertIsNone(collector.gicc_mapping(self.root / "missing-APIC"))
        madt = bytearray(124)
        madt[:4] = b"APIC"
        struct.pack_into("<I", madt, 4, len(madt))
        madt[44:46] = bytes((11, 80))
        struct.pack_into("<I", madt, 52, 19)
        struct.pack_into("<Q", madt, 112, 0xb00)
        (self.root / "APIC").write_bytes(madt)
        self.assertEqual(collector.gicc_mapping(self.root / "APIC"), [{"uid": 19, "mpidr": "0xb00"}])

    def test_wrong_tone(self):
        self.assertLess(session.tone_ratio(self.tone, 1800), 0.5)
        self.assertEqual(session.tone_ratio(bytes(len(self.tone)), 997), 0)


class CollectorTest(unittest.TestCase):
    expected = "11111111-2222-4333-8444-555555555555"
    mount = "19 1 259:1 / / rw,relatime - ext4 /dev/nvme0n1p1 rw"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.root_node = self.write("dev/nvme0n1p1", "")
        self.other_node = self.write("dev/nvme1n1p1", "")
        self.device = self.root / "sys/devices/pci0/nvme/nvme0/nvme0n1/nvme0n1p1"
        self.device.mkdir(parents=True)
        (self.device / "dev").write_text("259:1\n")
        (self.device.parent / "dev").write_text("259:0\n")
        (self.device / "partition").write_text("1\n")
        (self.device / "uevent").write_text("MAJOR=259\nMINOR=1\nDEVNAME=nvme0n1p1\nDEVTYPE=partition\n")
        block = self.root / "sys/dev/block"
        block.mkdir(parents=True)
        (block / "259:1").symlink_to(self.device)
        self.tags = {"DEVNAME": str(self.root_node), "TYPE": "ext4", "USAGE": "filesystem",
                     "PART_ENTRY_SCHEME": "gpt", "PART_ENTRY_UUID": self.expected, "PART_ENTRY_NUMBER": "1",
                     "PART_ENTRY_DISK": "259:0", "UUID": "unrelated-filesystem-uuid"}

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content)
        return path

    def probe(self, mounts=None, cmdline=None, status=0, stdout=None, error=None, evidence=None):
        evidence = {} if evidence is None else evidence
        mock_os = SimpleNamespace(stat=lambda _: SimpleNamespace(st_dev=1), major=lambda _: 259, minor=lambda _: 1)
        if mounts is None:
            mounts = [self.mount]
        if cmdline is None:
            cmdline = "quiet root=PARTUUID=" + self.expected
        if stdout is None:
            stdout = "\n".join(f"{key}={value}" for key, value in self.tags.items())
        def block_stat(path, dev):
            self.assertEqual(dev, 1)
            if path.resolve(strict=True) != self.root_node:
                raise ValueError("wrong block node")
        response = subprocess.CompletedProcess([], status, stdout, "")
        with patch.object(collector, "os", mock_os), \
             patch.object(collector, "Path", side_effect=lambda name: self.root / name.lstrip("/")), \
             patch.object(collector, "verify_block_node", side_effect=block_stat), \
             patch.object(collector, "read_run", return_value=response, side_effect=error) as run:
            device = collector.mounted_root(mounts, cmdline, self.expected, evidence)
            run.assert_called_once_with(["blkid", "-p", "-o", "export", "--", str(self.root_node)])
        return device

    def test_root_matches_without_udev_aliases(self):
        evidence = {}
        self.assertEqual(self.probe(evidence=evidence), self.device)
        self.assertEqual(evidence["stat_device"], "259:1")
        self.assertEqual(evidence["aliases"][str(self.root / "dev/disk/by-partuuid" / self.expected)], "absent")
        self.assertEqual(evidence["aliases"][str(self.root / "dev/block/259:1")], "absent")
        self.assertEqual(evidence["blkid"]["PART_ENTRY_UUID"], self.expected)

    def test_root_rejects_stale_or_conflicting_alias(self):
        alias = self.root / "dev/disk/by-partuuid" / self.expected
        alias.parent.mkdir(parents=True)
        alias.symlink_to(self.root_node)
        self.assertEqual(self.probe(), self.device)
        alias.unlink()
        alias.symlink_to(self.other_node)
        with self.assertRaisesRegex(ValueError, "wrong block node"):
            self.probe()
        alias.unlink()
        alias.symlink_to(alias.parent / "missing")
        with self.assertRaises(FileNotFoundError):
            self.probe()

    def test_root_rejects_ambiguous_mounts_or_cmdline(self):
        root_arg = "root=PARTUUID=" + self.expected
        for mounts, cmdline, detail in (
                ([self.mount, self.mount], root_arg, "one root mount"),
                ([self.mount.replace("259:1", "259:2")], root_arg, "match stat"),
                ([self.mount.replace("/ / rw", "/subpath / rw")], root_arg, "filesystem root"),
                ([self.mount.replace("ext4", "btrfs")], root_arg, "ext4"),
                ([self.mount], root_arg + " " + root_arg, "command line"),
                ([self.mount], "root=UUID=" + self.expected, "command line"),
        ):
            with self.subTest(mounts=mounts, cmdline=cmdline), self.assertRaisesRegex(ValueError, detail):
                self.probe(mounts=mounts, cmdline=cmdline)

    def test_root_rejects_probe_errors_or_missing_partition_tags(self):
        with self.assertRaisesRegex(ValueError, "ambiguous signatures"):
            self.probe(status=8)
        with self.assertRaisesRegex(ValueError, "probe failed"):
            self.probe(status=2)
        with self.assertRaises(FileNotFoundError):
            self.probe(error=FileNotFoundError("blkid"))
        with self.assertRaisesRegex(ValueError, "duplicate device property"):
            self.probe(stdout="TYPE=ext4\nTYPE=xfs")
        for key, value in (("PART_ENTRY_UUID", None), ("PART_ENTRY_UUID", "unexpected"),
                           ("PART_ENTRY_DISK", "259:9"), ("TYPE", "ext3"), ("PART_ENTRY_SCHEME", "dos")):
            old = self.tags[key]
            if value is None:
                del self.tags[key]
            else:
                self.tags[key] = value
            with self.subTest(key=key, value=value), self.assertRaisesRegex(ValueError, "ext4 GPT partition"):
                self.probe()
            self.tags[key] = old

    def test_node_must_be_block_special_and_match_device(self):
        for mode, dev in ((stat.S_IFREG, 1), (stat.S_IFBLK, 2), (stat.S_IFBLK, 1)):
            node = MagicMock()
            node.stat.return_value = SimpleNamespace(st_mode=mode, st_rdev=dev)
            if mode == stat.S_IFBLK and dev == 1:
                collector.verify_block_node(node, 1)
            else:
                with self.assertRaisesRegex(ValueError, "mounted root block device"):
                    collector.verify_block_node(node, 1)

    def acpi(self, name, signature, oem, table_id):
        data = bytearray(36)
        data[:4] = signature.encode()
        struct.pack_into("<I", data, 4, len(data))
        data[10:16] = oem.encode().ljust(6)
        data[16:24] = table_id.encode().ljust(8)
        struct.pack_into("<I", data, 24, 1)
        data[9] = (-sum(data)) & 255
        self.write("acpi/" + name, bytes(data))
        return bytes(data)

    def test_sensor_split_preserves_frozen_profile(self):
        for version in ("6.18.68", "7.3.9"):
            for suffix in ("", "-ssdt"):
                profile = collector.PROFILE.fullmatch(f"{version}-cix-o6-acpi-fw1.2-arm64-64k{suffix}")
                for revision in (2, 3):
                    expected = collector.expected_o6_aml(profile, {"O6TZSNS.aml": revision})
                    topology = revision == 3 or not suffix
                    self.assertIn("O6TZSNS.aml", expected)
                    self.assertEqual("S1TZSNS.aml" in expected, revision == 3)
                    self.assertEqual("PPTT.aml" in expected, topology)
                    self.assertEqual("MPAM.aml" in expected, topology and version.startswith("7."))
                    self.assertEqual("DSDT.aml" in expected, not suffix)
                    self.assertEqual("IORT.aml" in expected, not suffix)

    def test_verified_ssdt_retains_firmware_bytes_independently_of_root(self):
        dsdt = self.acpi("DSDT", "DSDT", "CIXTEK", "SKY1EDK2")
        orion = self.acpi("SSDT1", "SSDT", "RADXA", "ORIONO6")
        iort = self.acpi("IORT", "IORT", "CIXTEK", "SKY1EDK2")
        self.acpi("dynamic/SSDT31", "SSDT", "VENDOR", "LATEBOOT")
        self.write("native/DSDT.aml", dsdt)
        self.write("native/ORIONO6.aml", orion)
        notes = b"unique GNU note"
        image = self.write("Image", b"kernel" + notes + b"payload")
        notes_file = self.write("notes", notes)
        release = "6.18.66-cix-o6-acpi-fw1.2-arm64-64k-ssdt"
        args = SimpleNamespace(release=release, image=image, sha256=collector.digest(image.read_bytes()),
                               reference_aml=self.root / "native", previous_boot_id=self.expected)
        logs, overlay = [], {}
        for count, name in enumerate(sorted(collector.SSDT_ONLY), start=2):
            table_id = name.removesuffix(".aml")
            data = self.acpi(f"SSDT{count}", "SSDT", "CIX", table_id)
            overlay[name] = collector.digest(data)
            logs.append(f"Table Upgrade: install [SSDT-CIX-{table_id}]")
        for extra_install in (False, True):
            tables, errors = collector.current_tables(self.root / "acpi")
            self.assertEqual(errors, {})
            report = {"boot_id": "test-boot", "release": release, "pagesize": 65536, "tables": tables}
            checks = {"o6_dmi_identity": True, "boot_log_available": True, "acpi_tables_available": True,
                      "known_root_partition": False}
            log = "\n".join(logs + (["Table Upgrade: install [SSDT-CIX-UNKNOWN]"] if extra_install else []))
            with patch.object(collector, "Path", side_effect=lambda p: notes_file if p == "/sys/kernel/notes" else Path(p)), \
                 patch.object(collector, "embedded_aml", return_value=overlay):
                collector.candidate_profile(args, report, checks, log)
            self.assertFalse(checks["known_root_partition"])
            self.assertEqual(base64.b64decode(tables["DSDT"]["aml_base64"]), dsdt)
            self.assertEqual(base64.b64decode(tables["SSDT1"]["aml_base64"]), orion)
            self.assertEqual(base64.b64decode(tables["IORT"]["aml_base64"]), iort)
            self.assertEqual(tables["dynamic/SSDT31"]["provenance"], "observed, unverified")
            if extra_install:
                self.assertNotIn("firmware_table_evidence", report)
                self.assertEqual(tables["DSDT"]["provenance"], "observed, unverified")
            else:
                evidence = report["firmware_table_evidence"]
                self.assertTrue(evidence["comparisons"]["DSDT_native_reference"])
                self.assertTrue(evidence["comparisons"]["ORIONO6_native_reference"])
                self.assertEqual(tables["IORT"]["provenance"], "firmware")
                self.assertEqual(tables["SSDT2"]["provenance"], "built-in ACPI overlay")

    def test_config_uses_exact_ci_package_when_board_exports_are_absent(self):
        packaged = b"# CONFIG_IKCONFIG is not set\nCONFIG_ARM64_64K_PAGES=y\n"
        config = self.write("config", packaged)
        running, installed = self.root / "proc/config.gz", self.root / "boot-config"
        image_sha, package_sha = "1"*64, "2"*64
        for version in ("6.18.66", "7.3.7"):
            for profile in ("ssdt", "full"):
                release = f"{version}-cix-o6-acpi-fw1.2-arm64-64k" + ("-ssdt" if profile == "ssdt" else "")
                name = f"linux-image-{release}"
                receipt = {"kernel_release": release, "acpi_profile": profile, "image": {"sha256": image_sha},
                           "boot_files": {"config": {"path": f"boot/config-{release}", "bytes": len(packaged),
                                                     "sha256": collector.digest(packaged)}},
                           "package": {"filename": f"{name}_{version}-1_arm64.deb", "sha256": package_sha,
                                       "control": {"Package": name, "Version": f"{version}-1", "Architecture": "arm64"}},
                           "embedded_config_verified": False, "declared_run": {"verified_deb_sha256": package_sha}}
                receipt_file = self.write("receipt.json", json.dumps(receipt))
                receipt_sha = collector.digest(receipt_file.read_bytes())
                args = SimpleNamespace(artifact_receipt=receipt_file, artifact_receipt_sha256=receipt_sha,
                                       config=config, release=release, sha256=image_sha)
                for failure in (None, "linked notes", "receipt digest", "different Image", "config bytes", "running config"):
                    with self.subTest(profile=profile, version=version, failure=failure):
                        config.write_bytes(packaged if failure != "config bytes" else b"other config")
                        args.artifact_receipt_sha256 = "0"*64 if failure == "receipt digest" else receipt_sha
                        args.sha256 = "0"*64 if failure == "different Image" else image_sha
                        if failure == "running config":
                            running.parent.mkdir(exist_ok=True)
                            running.write_bytes(gzip.compress(b"other config"))
                        else:
                            running.unlink(missing_ok=True)
                        checks = {"release": True, "expected_image": True,
                                  "live_kernel_notes_in_image": failure != "linked notes"}
                        report = {}
                        collector.collect_config(report, checks, running, installed, args)
                        evidence = report["config_evidence"]
                        self.assertEqual(evidence["installed"]["status"], "absent")
                        self.assertEqual(checks["config_matches_ci_package"], failure in (None, "running config"))
                        if failure == "running config":
                            self.assertFalse(checks["running_config_matches_ci_package"])
                        else:
                            self.assertEqual(evidence["running"]["status"], "absent")
                            self.assertIsNone(report["running_config_sha256"])
                        if failure is None:
                            ci = evidence["ci_package"]
                            self.assertEqual((ci["sha256"], ci["package_sha256"], ci["image_sha256"]),
                                             (collector.digest(packaged), package_sha, image_sha))
                            self.assertFalse(ci["embedded_config_verified"])
                            self.assertEqual(ci["acpi_profile"], profile)


if __name__ == "__main__":
    unittest.main()
