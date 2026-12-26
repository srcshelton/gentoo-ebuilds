#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

# Use the versioned template's keywords and provider restrictions. SLOT 0
# has different keywords and unversioned providers. Leave other slots alone.
template=os-headers-0_p51500.ebuild
tmp=$(mktemp .os-headers.XXXXXX)
trap 'rm -f "${tmp}"' EXIT

for slot in 20631 60000 70000; do
	version="$(( slot / 10000 )).$(( slot / 100 % 100 ))"
	match="sys-kernel/linux-headers-${version}*"
	if (( slot % 100 )); then
		version+=".$(( slot % 100 ))"
		match="~sys-kernel/linux-headers-${version}"
	fi
	target=os-headers-0_p${slot}.ebuild
	sed -e "s/^SLOT=\"51500\"$/SLOT=\"${slot}\"/" \
		-e "s|^# KEYWORDS should match .*|# KEYWORDS should match ${match}|" \
		-e "s/-headers-5\\.15/-headers-${version}/g" \
		"${template}" > "${tmp}"

	grep -qx "SLOT=\"${slot}\"" "${tmp}"
	[[ $(grep -Fc -- "-headers-${version}:0" "${tmp}") == 7 ]]
	if ! cmp -s "${tmp}" "${target}"; then
		install -m 0644 "${tmp}" "${target}"
	fi
done
