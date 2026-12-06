#!/usr/bin/env python3
"""Build one payload-pinned EFI launcher for Radxa Orion O6 stock BIOS 1.2.4."""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--grub-prefix", required=True, type=Path, help="output of build-grub.sh")
parser.add_argument("--release", required=True, help="staged release directory on the ESP")
parser.add_argument("--esp-uuid", required=True)
parser.add_argument("--root-partuuid", required=True)
parser.add_argument("--image-sha256", required=True)
parser.add_argument("--initrd-sha256", required=True)
parser.add_argument("--kernel-arg", action="append", default=[], help="one literal kernel argument, repeatable")
parser.add_argument("output", type=Path, help="new EFI file; never overwrites a boot entry")
args = parser.parse_args()
if not re.fullmatch(r"(?:6\.18\.67|7\.3\.8)-cix-o6-acpi-fw1\.2-arm64"
                    r"(?:-64k(?:-ssdt)?)?(?:-dma350-restricted)?", args.release):
    parser.error("expected a 6.18.67 or 7.3.8 O6 firmware 1.2 ACPI release")
if not re.fullmatch(r"[a-fA-F0-9]{4}-[a-fA-F0-9]{4}", args.esp_uuid):
    parser.error("expected a FAT filesystem UUID")
if not re.fullmatch(r"[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}", args.root_partuuid):
    parser.error("expected a GPT root partition UUID")
if not all(re.fullmatch(r"[a-f0-9]{64}", s) for s in (args.image_sha256, args.initrd_sha256)):
    parser.error("expected independently verified SHA-256 digests")
if len(args.kernel_arg) > 63 or any(not re.fullmatch(r"[A-Za-z0-9_.,:/=+@%-]{1,256}", s)
                                     or s.startswith(("root=", "initrd=")) or s == "--"
                                     for s in args.kernel_arg):
    parser.error("use up to 63 literal kernel arguments; root and initrd are supplied separately")
if sum(map(len, args.kernel_arg)) + len(args.kernel_arg) + 52 >= 2048:
    parser.error("kernel command line exceeds the arm64 limit")
prefix = args.grub_prefix.resolve()
directory = prefix / "lib/grub/arm64-efi"
if not (directory / "o6launch.mod").is_file():
    parser.error("matching GRUB installation with the o6launch module required")
modules = "normal part_gpt fat search search_fs_uuid linux hashsum gcry_sha256 o6launch smbios"
image = f"/{args.release}/Image"
initrd = f"/{args.release}/initrd.gz"
with tempfile.TemporaryDirectory(dir=args.output.parent) as scratch:
    work = Path(scratch)
    manifest = work / "payload.sha256"
    manifest.write_text(f"{args.image_sha256}  {image}\n{args.initrd_sha256}  {initrd}\n")
    cfg = work / "grub.cfg"
    cfg.write_text(" ".join(["o6launch", "BOOT-O6", args.esp_uuid, image, initrd,
                             f"root=PARTUUID={args.root_partuuid.lower()}", *args.kernel_arg]) + "\n")
    subprocess.run([prefix / "bin/grub-script-check", cfg], check=True)
    out = work / "launcher.efi"
    subprocess.run([prefix / "bin/grub-mkstandalone", "-O", "arm64-efi", "-d", directory,
                    "--fonts=", "--themes=", "--locales=", "--modules=" + modules,
                    "--install-modules=" + modules, "-o", out,
                    f"boot/grub/grub.cfg={cfg}", f"boot/grub/payload.sha256={manifest}"], check=True)
    args.output.hardlink_to(out)
