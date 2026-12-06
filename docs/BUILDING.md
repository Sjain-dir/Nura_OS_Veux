# Building the images

You need a **Linux** computer (x86-64 or arm64) with
[pmbootstrap](https://wiki.nura.eco/wiki/Pmbootstrap) 3.x, about 30 GB of free
disk space and an internet connection. pmbootstrap uses chroots, so it can't
run on macOS or Windows directly; a Linux VM works.

The kernel is cross-compiled with clang. A full kernel build takes about 20
minutes on a 4-core desktop CPU.

## 1. Add the packages to pmaports

```sh
pmbootstrap init                 # first run: pick any device, this clones pmaports
APORTS=$(pmbootstrap config aports)
cp -r pmaports/device/testing/* "$APORTS/device/testing/"
```

The checksums in the `APKBUILD`s match the files in this repository. If you
change any file, regenerate them:

```sh
pmbootstrap checksum linux-postmarketos-qcom-sm6375
pmbootstrap checksum rmtfs-xiaomi-veux
pmbootstrap checksum device-xiaomi-veux
```

## 2. Configure

```sh
pmbootstrap init
```

- Channel: `edge`
- Vendor: `xiaomi`, device: `veux`
- User interface: `gnome-mobile` (the one that was tested). Others should work
  but weren't tried.
- Choose your username and password.

## 3. Build and export

```sh
pmbootstrap install --password <a password for the image>
pmbootstrap export
```

`pmbootstrap export` links the results into `/tmp/postmarketOS-export/`:

| File | Use |
|---|---|
| `xiaomi-veux.img` | The SD card image |
| `boot.img` | Flash to `boot_b` |
| `vendor_boot.img` | Flash to `vendor_boot_b` |

You can also write straight to a card with
`pmbootstrap install --sdcard=/dev/sdX`.

Then continue with [INSTALL.md](../INSTALL.md), step 1.

## Changing the kernel

- **Patches:** `pmaports/device/testing/linux-postmarketos-qcom-sm6375/`, applied
  in order on top of the Linux tarball named in its `APKBUILD`.
- **Config:** the kernel config is Nura's SM6350 config plus the fragment in
  `kernel/sm6375.config`, where every addition has a comment saying why. After
  editing the fragment, run `tools/update-kernel-config.sh`.
- **Device tree:** `kernel/sm6375-xiaomi-veux.dts` is a readable copy of the board
  file; the real one is created by patch 0009.

Rebuild with `pmbootstrap build --force linux-postmarketos-qcom-sm6375`.

To install a new kernel on a running phone, copy the `.apk` over and run
`sudo apk add --allow-untrusted linux-postmarketos-qcom-sm6375-*.apk`. That
regenerates `/boot/boot.img` and `/boot/vendor_boot.img` on the phone with
matching modules; flash those with `tools/flash-veux.sh`.
