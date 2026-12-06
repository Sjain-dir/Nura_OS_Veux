# Installing Nura on the POCO X4 Pro 5G

This puts Nura on a **microSD card** and its two boot images on boot slot `_b`.
Android stays on slot `_a`, together with your data, and you can switch back at
any time.

> [!WARNING]
> Read every step before starting. Never **relock** the bootloader while
> anything other than official Xiaomi software is installed, and never flash an
> official ROM older than the one you have (anti-rollback). Both can turn the
> phone into a brick that only an authorized Xiaomi service can recover.

## What you need

- A **POCO X4 Pro 5G**. Not the Redmi Note 11 Pro 5G or 11E Pro.
- An **unlocked bootloader** (Xiaomi's Mi Unlock tool; it can involve a waiting
  period of several days).
- **Root on Android**, with [Magisk](https://github.com/topjohnwu/Magisk) or a
  custom recovery such as OrangeFox that offers an adb root shell. It's needed
  once, to copy firmware and to make backups.
- A **microSD card**, 32 GB or larger, preferably A1/A2 rated. It will be erased.
- A computer with **Android platform-tools** (`adb`, `fastboot`) and **Python 3**.
- The Nura image for this phone: `xiaomi-veux.img`, `boot.img` and
  `vendor_boot.img`, either from this project's releases or built yourself
  (see [docs/BUILDING.md](docs/BUILDING.md)).

**Using a release:** download `xiaomi-veux.img.xz`, `boot.img`,
`vendor_boot.img` and `SHA256SUMS` into one folder, check them with
`sha256sum -c SHA256SUMS` (on macOS: `shasum -a 256 -c SHA256SUMS`), then
unpack the image with `xz -d xiaomi-veux.img.xz`. balenaEtcher can also write
the `.xz` file directly. Release images log in as user **`user`** with
password **`147147`**; change it with `passwd` after the first login.

## 1. Back up the irreplaceable partitions

These hold your IMEI, radio calibration, sensor calibration and Wi-Fi/Bluetooth
addresses. No ROM can restore them. Nura never writes to them, but back them up
anyway before you unlock or flash anything.

With the phone on Android, USB debugging on and Magisk root granted to the shell:

```sh
mkdir veux-backup && cd veux-backup
for p in persist modemst1 modemst2 fsc fsg; do
    adb exec-out "su -c 'cat /dev/block/by-name/$p'" > $p.img
done
ls -l
```

Keep these files somewhere safe and **private**: they identify your phone.

## 2. Copy the firmware from your phone

Still on Android, from this repository's folder:

```sh
python3 tools/extract-firmware.py
```

It checks that the phone is a POCO X4 Pro 5G with the supported display panel,
then writes `veux-firmware.tar.gz`. It contains:
- Xiaomi's signed firmware for the modem, audio DSP, compute DSP, Wi-Fi and the GPU
- the speaker amplifier tuning file
- copies of your modem partitions (with your IMEI), which the modem needs

It reads only; nothing on the phone is changed. **Keep the file private.**

If the script reports another panel, **stop here**: Nura would boot to a black
screen on your phone. Please open an issue with the panel name it printed.

## 3. Write the SD card

Write `xiaomi-veux.img` to the card with any image writer
([balenaEtcher](https://etcher.balena.io/), Raspberry Pi Imager, or `dd` on
Linux), then put the card in the phone.

On macOS, `dd` to `/dev/rdiskN` fails with "Operation not permitted" even with
`sudo` until the terminal app has **Full Disk Access** (System Settings →
Privacy & Security). Image writers like balenaEtcher ask for it themselves.

## 4. Flash slot `_b`

Turn the phone off, then hold **Volume Down + Power** until the FASTBOOT screen
appears. Connect it to the computer and run:

```sh
sh tools/flash-veux.sh boot.img vendor_boot.img
```

The script checks that the phone is a `veux` with an unlocked bootloader, asks
for confirmation, writes only `boot_b` and `vendor_boot_b`, makes slot `_b`
active and reboots.

## 5. First boot and firmware

Nura boots without firmware the first time: the screen and touch work, but
there's no Wi-Fi, sound or GPU acceleration yet. Add the firmware in one of
two ways.

**Over USB (any computer).** The phone shows up as a USB network device. Use
the username and password you chose when building, or `user` / `147147` for a
release image:

```sh
scp veux-firmware.tar.gz user@172.16.42.1:
ssh user@172.16.42.1
sudo tar -C / -xzf veux-firmware.tar.gz && sudo reboot
```

**Or on a Linux computer, before the first boot.** Mount the card's root
partition (the larger one) and extract it there:

```sh
sudo mount /dev/sdX2 /mnt
sudo tar -C /mnt -xzf veux-firmware.tar.gz
sudo umount /mnt
```

Then delete `veux-firmware.tar.gz` from the phone and the computer, or store it
with your backups.

## 6. Use the whole SD card

The root partition is only as big as the image (about 3 GB) and isn't grown
automatically, so it is nearly full after the first boot. Grow it to the end of
the card; this works while Nura is running:

```sh
echo ", +" | sudo sfdisk -N 2 --no-reread --force /dev/mmcblk0
sudo partx -u -n 2 /dev/mmcblk0
sudo resize2fs /dev/mmcblk0p2
df -h /
```

`sfdisk` reports "Re-reading the partition table failed: Resource busy"; that
is expected, and `partx` takes care of it. Partition 1 (`/boot`) is not touched.

## Going back to Android

From fastboot (Volume Down + Power):

```sh
sh tools/flash-veux.sh --android
```

To boot Nura again later: `sh tools/flash-veux.sh --nura`.

## Updating

Nura updates like any Linux system (`sudo apk upgrade`, or the Software app).
After a kernel update, `/boot/boot.img` and `/boot/vendor_boot.img` are
regenerated on the phone. Copy them to your computer and flash them with
`tools/flash-veux.sh`, because the bootloader reads slot `_b`, not the SD card.

## Troubleshooting

**The phone boots Android instead of Nura.** The bootloader gave up on slot
`_b` after a few boots, because nothing marks a Nura boot as successful yet.
Run `sh tools/flash-veux.sh --nura`.

**The phone goes straight back to the FASTBOOT screen.** The bootloader needs
the stock device tree overlay in `dtbo_b`. If slot `_b` was never used, it may
be empty: flash the `dtbo.img` from your Android ROM with
`fastboot flash dtbo_b dtbo.img`.

**Black screen, but the phone shows up over USB.** Your display panel is
probably not supported. Go back to Android and open an issue.

**No Wi-Fi.** Check that the firmware is installed and the modem's data is
being served:
```sh
ls /usr/lib/firmware/qcom/sm6375/Xiaomi/veux/ /var/lib/rmtfs/
systemctl status rmtfs
```

**`apk` reports "DNS transient error".** Some home routers handle DNSSEC badly.
Create `/etc/systemd/resolved.conf.d/50-dns.conf`:
```ini
[Resolve]
DNSSEC=no
DNS=1.1.1.1 9.9.9.9
```
then `sudo systemctl restart systemd-resolved`.

**Waydroid has no internet.** Nura's firewall drops Waydroid's DHCP and DNS.
Create `/etc/nftables.d/52_waydroid.nft`:
```
table inet filter {
	chain input {
		iifname "waydroid0" udp dport { bootps, 53 } accept
		iifname "waydroid0" tcp dport 53 accept
	}
	chain forward {
		iifname "waydroid0" accept
		oifname "waydroid0" ct state established,related accept
	}
}
```
then `sudo systemctl restart nftables && sudo systemctl restart waydroid-container`.

**Maps can't find your location.** Turn on Settings → Privacy → Location. A
first fix outdoors can take a few minutes.
