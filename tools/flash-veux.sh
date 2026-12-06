#!/bin/sh
# SPDX-License-Identifier: MIT
#
# Flash Nura's boot images to slot _b of a POCO X4 Pro 5G and boot it.
# Android on slot _a, your data and every other partition are never touched.
#
#   ./flash-veux.sh boot.img vendor_boot.img   install / update Nura on slot _b
#   ./flash-veux.sh --android                  go back to Android (slot _a)
#   ./flash-veux.sh --nura                     boot Nura again (slot _b)
set -eu

die() { echo "ERROR: $*" >&2; exit 1; }

command -v fastboot >/dev/null || die "fastboot not found. Install Android platform-tools first."

# The bootloader sometimes drops off USB for a moment, so look twice
n=$(fastboot devices | grep -c . || true)
[ "$n" -eq 1 ] || { sleep 2; n=$(fastboot devices | grep -c . || true); }
[ "$n" -eq 1 ] || die "connect exactly one phone in fastboot mode (hold Volume Down + Power)."

# The POCO X4 Pro 5G's bootloader reports "peux" here, not "veux"
product=$(fastboot getvar product 2>&1 | sed -n 's/^product: *//p')
case "$product" in
veux|peux) ;;
*) die "this phone reports product '$product', not a POCO X4 Pro 5G. Stopping." ;;
esac

unlocked=$(fastboot getvar unlocked 2>&1 | sed -n 's/^unlocked: *//p')
[ "$unlocked" = "yes" ] || die "the bootloader is locked. Unlock it first (see INSTALL.md)."

case "${1:-}" in
--android)
	fastboot set_active a
	fastboot reboot
	exit 0
	;;
--nura)
	# Also resets slot _b's boot counter (see "Known issues" in README.md)
	fastboot set_active b
	fastboot reboot
	exit 0
	;;
esac

[ $# -eq 2 ] || { sed -n '4,9p' "$0" | sed 's/^# \{0,1\}//'; exit 1; }
boot=$1
vendor_boot=$2
for f in "$boot" "$vendor_boot"; do
	[ -f "$f" ] || die "$f not found"
	[ "$(head -c 8 "$f")" = "ANDROID!" ] || [ "$(head -c 8 "$f")" = "VNDRBOOT" ] ||
		die "$f is not an Android boot image"
done
[ "$(head -c 8 "$vendor_boot")" = "VNDRBOOT" ] || die "$vendor_boot is not a vendor_boot image"

echo "About to write:"
echo "  $boot -> boot_b"
echo "  $vendor_boot -> vendor_boot_b"
echo "and make slot _b active. Slot _a (Android) is not touched."
printf "Continue? [y/N] "
read -r answer
[ "$answer" = "y" ] || [ "$answer" = "Y" ] || exit 1

fastboot flash boot_b "$boot"
fastboot flash vendor_boot_b "$vendor_boot"
fastboot set_active b
fastboot reboot
echo "Done. To go back to Android at any time: $0 --android"
