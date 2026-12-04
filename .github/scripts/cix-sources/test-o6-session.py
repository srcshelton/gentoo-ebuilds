#!/usr/bin/env python3
"""Exercise O6 session gates without opening hardware or invoking sudo."""

import contextlib
import importlib.util
import io
import json
import math
import os
from pathlib import Path
import struct
import sys
import tempfile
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
            data = {"checks": {"image": not self.bad_hash}, "review_lines": [], "boot_id": self.boot_id, "dmesg": self.log.copy()}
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
        mask = os.umask(0o077)
        self.addCleanup(os.umask, mask)
        with patch.object(sys, "argv", cmd), patch.object(session, "Path", side_effect=path), \
             patch.object(session, "run", side_effect=self.run_mock), patch("builtins.input", side_effect=self.respond), \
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

    def test_admission_fail_closed(self):
        self.bad_hash = True
        self.assertEqual(self.run_session("--dp-sink", "--input-hz", "997"), 1)
        self.assertEqual(self.calls, ["collector"])

    def test_missing_fixtures_prevent_suspend(self):
        self.assertEqual(self.run_session("--wait-for-wake"), 1)
        steps = json.loads((self.output / "initial/result.json").read_text())["steps"]
        self.assertEqual(steps["rx"]["status"], "blocked")
        self.assertEqual(steps["tx"]["status"], "blocked")
        self.assertFalse((self.output / "post-wake").exists())

    def test_restart_rejects_post_wake_devices(self):
        self.bad_wake = True
        self.assertEqual(self.run_session("--dp-sink", "--input-hz", "997", "--wait-for-wake"), 1)
        self.assertEqual(self.calls.count("tx"), 1)

    def test_upper_plane_requires_live_mapping(self):
        card = str(self.root / "card")
        Path(card).touch()
        args = type("Args", (), {"release": "full", "upper_plane": [card, "132", "2", "3", "1080p"]})
        topology = b"Connectors:\n3 8 connected HDMI-A-1\nPlanes:\n" + b"".join(
            f"{n} 0 0 0 0 0\n".encode() for n in range(100, 133))
        process = MagicMock()
        process.returncode = 0
        process.poll.return_value = 0
        root = self.root / "sysfs"
        (root / "0:0/device").mkdir(parents=True)
        (root / "0:0/device/driver").symlink_to(root / "linlondp-cluster")
        for live, expected in ((b"132 2 45 0 0\n", "passed"), (b"132 2 0 0 0\n", "failed")):
            with patch.object(session, "Path", side_effect=lambda p: root if p == "/sys/dev/char" else Path(p)), \
                 patch.object(session, "run", side_effect=[(0, topology), (0, live)]), \
                 patch.object(session.shutil, "which", return_value="modetest"), patch.object(session.time, "sleep"), \
                 patch.object(session.subprocess, "Popen") as popen, patch("builtins.input", side_effect=["show", "seen"]), \
                 contextlib.redirect_stdout(io.StringIO()):
                popen.return_value.__enter__.return_value = process
                self.assertEqual(session.upper_plane(args, self.root)["status"], expected)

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


if __name__ == "__main__":
    unittest.main()
