# SPDX-License-Identifier: GPL-2.0-only
# The fallback kernel still compiles the unversioned board SSDTs directly.
# Read the complete replacement first, then substitute exactly one device.
NR == FNR { device = device $0 ORS; next }
/^    External \(_SB_\.AMTX,/ { amtx++ }
/^    External \(_SB_\.RMTX,/ { rmtx++ }
/^    External \(_SB_\.I2C3\.MXID,/ {
	if (!amtx)
		print "    External (_SB_.AMTX, MethodObj)"
	mxid++
}
/^    Scope \(_SB\)/ && !rmtx {
	print "    External (_SB_.RMTX, MethodObj)"
	rmtx++
}
/^        Device \(ERTC\)$/ {
	printf "%s", device
	skip = 1
	found++
}
skip {
	if (/^        }$/)
		skip = 0
	next
}
{ print }
END { if (skip || found != 1 || !device || mxid != 1 || rmtx != 1) exit 1 }
