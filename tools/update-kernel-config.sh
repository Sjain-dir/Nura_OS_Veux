#!/bin/sh
# SPDX-License-Identifier: MIT
#
# Regenerate the kernel config: Nura's SM6350 kernel config (the closest SoC
# with a maintained config) plus kernel/sm6375.config, then let pmbootstrap
# migrate and check it.
#
#   tools/update-kernel-config.sh
set -eu

repo=$(cd "$(dirname "$0")/.." && pwd)
aports=$(pmbootstrap config aports)
kdir=$aports/device/testing/linux-postmarketos-qcom-sm6375
cfg=$kdir/config-postmarketos-qcom-sm6375.aarch64
base=$aports/device/community/linux-postmarketos-qcom-sm6350/config-postmarketos-qcom-sm6350.aarch64

[ -f "$base" ] || { echo "missing $base" >&2; exit 1; }
cp "$base" "$cfg"

# Each CONFIG_X=... or "# CONFIG_X is not set" line in the fragment replaces
# any existing setting of CONFIG_X
while IFS= read -r line; do
	case "$line" in
	CONFIG_*|"# CONFIG_"*)
		opt=${line#\# }
		opt=${opt%%[= ]*}
		sed -i "/^$opt=/d;/^# $opt is not set/d" "$cfg"
		echo "$line" >> "$cfg"
		;;
	esac
done < "$repo/kernel/sm6375.config"

pmbootstrap checksum linux-postmarketos-qcom-sm6375
yes "" | pmbootstrap kconfig migrate linux-postmarketos-qcom-sm6375
pmbootstrap checksum linux-postmarketos-qcom-sm6375
pmbootstrap kconfig check linux-postmarketos-qcom-sm6375
