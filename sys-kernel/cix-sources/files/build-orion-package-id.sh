#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Match orion_table_digest(): omit checksum and compiler ID/revision.
# DSDTs for different boards and firmware can have the same OEM table ID.
set -euo pipefail
cd "$1"

emit() {
	local hash
	hash=$({
		head -c 9 "$2" &&
		dd if="$2" bs=1 skip=10 count=18 status=none &&
		tail -c +37 "$2"
	} | sha256sum)
	printf '\t.%s = {\n' "$1"
	fold -w16 <<< "${hash%% *}" | sed -E 's/../0x&, /g; s/ $//; s/^/\t\t/'
	printf '\t},\n'
}

base=o6/1.2/initramfs/kernel/firmware/acpi
emit pptt "$base/PPTT.aml"
if [[ -f $base/MPAM.aml ]]; then
	emit mpam "$base/MPAM.aml"
fi
if [[ -d o6/1.2/initramfs-dsdt ]]; then
	emit xhci o6/1.2/initramfs-dsdt/kernel/firmware/acpi/S1XHCSCT.aml
	for board in o6 o6n; do
		for fw in 1.2 1.3; do
			emit "${board}_fw${fw/./}" "$board/$fw/initramfs-dsdt/kernel/firmware/acpi/DSDT.aml"
			if [[ ${2:-} == rtc-v1 ]]; then
				emit "rtc_${board}_fw${fw/./}" "$board/$fw/initramfs-dsdt/kernel/firmware/acpi/ORION${board^^}.aml"
			fi
		done
	done
fi
