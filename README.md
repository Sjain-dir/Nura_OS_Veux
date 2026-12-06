# Nura (postmarketOS) on the POCO X4 Pro 5G

Mainline Linux and [Nura](https://nura.eco) (the new name of postmarketOS) for the
**Xiaomi POCO X4 Pro 5G** (codename `veux`, Snapdragon 695 / SM6375).

> [!IMPORTANT]
> **This is an AI-assisted project.** Most of the code, device tree, patches and
> documentation were written by an AI assistant (Claude, by Anthropic), directed
> and reviewed by a human who also did all the testing on a real phone. Read
> [AI-ASSISTED.md](AI-ASSISTED.md) for what that means and what it doesn't.

> [!NOTE]
> **Unofficial.** This port is not part of Nura and not affiliated with it. Nura's
> AI policy doesn't accept contributions made with generative AI, so this port
> will not be submitted to Nura, and we respect that. Please **don't report
> problems with this port to Nura's channels or bug tracker**; open an issue here
> instead.

> [!WARNING]
> **Experimental. Use at your own risk.** You need an unlocked bootloader, a
> microSD card and a computer. Android stays installed and you can go back to it
> with one command, but unlocking and flashing always carry some risk. Back up
> first (see [INSTALL.md](INSTALL.md)).

**Only the POCO X4 Pro 5G is supported.** The Redmi Note 11 Pro 5G and Redmi
Note 11E Pro share the codename but were never tested; the install tools refuse
them.

## How it works

- Nura runs **from a microSD card**. Internal storage (UFS) isn't touched and
  Android keeps working.
- The phone has two boot slots. Android stays on slot `_a`; only the two Nura boot
  images are written to slot `_b`. Switching back is `fastboot set_active a`.
- Xiaomi's firmware can't be redistributed, so you copy it from your own phone
  with a script before installing.

## What works

| Area | Status | Notes |
|---|---|---|
| Display | ✅ | 1080×2400 @ 120 Hz, brightness control (one panel model, see below) |
| Touchscreen | ✅ | Goodix GT9896 |
| GPU | ✅ | Adreno 619, OpenGL ES 3.2 / OpenGL 4.6 (Mesa freedreno) |
| Wi-Fi | ✅ | Random MAC address on each boot |
| Bluetooth | ✅ | Stable locally-administered address |
| Speakers | ✅ | Both speakers, no speaker protection (volume capped below 0 dB) |
| Battery and charging | ✅ | Up to 15 W over USB-C (not the 67 W turbo charging) |
| USB-C | ✅ | USB networking, USB host (keyboards, drives) and role swap |
| GPS | ✅ | Through the modem, shown in GNOME Maps |
| Waydroid (Android apps) | ✅ | GPU-accelerated OpenGL ES; no Vulkan |
| Headphone jack, earpiece, microphones | ❌ | Need the WCD937x codec over SoundWire; work started, not working yet |
| SIM, calls, SMS, mobile data | ❌ | Needs the modem's data engine (IPA), not done |
| Cameras, fingerprint, NFC, IR, sensors | ❌ | Not started |
| Suspend | ❓ | Not tested |
| Installing to internal storage | ❌ | Needs UFS support |

## Known issues

- **The phone falls back to Android after a few boots.** The bootloader counts
  boot attempts on slot `_b`, and nothing on Linux marks a boot as successful
  yet (that needs UFS access). Run `tools/flash-veux.sh --nura` (or
  `fastboot set_active b`) to reset it.
- **Touch can stop responding** after many hours, or right after some boots.
  The touchscreen's I2C bus gets stuck in its DMA engine (`GPI transfer failed:
  -110` in `dmesg`). Reboot to fix it. The cause is still being investigated.
- **One display panel only.** Xiaomi fits different panels to the same model.
  Only the `k6s_38_0c_0a` panel has a driver; with another one the screen stays
  black. `tools/extract-firmware.py` checks this before you install.
- **Kernel warnings at boot** about the DSI PLL and DSI clocks. The display
  recovers and works.
- **The kernel is a release candidate** (7.4-rc4), to be moved to a stable release.
- **Boot parameters for bring-up** (`clk_ignore_unused`, `pd_ignore_unused`,
  `regulator_ignore_unused`) are still on, which costs battery life.

## Getting started

1. Read **[INSTALL.md](INSTALL.md)**: backups, firmware, SD card, flashing and
   going back to Android. Prebuilt images are on the **Releases** page (login
   `user` / `147147`; change it after the first login).
2. To build the images yourself, read **[docs/BUILDING.md](docs/BUILDING.md)**.
3. To see how the port was made, problem by problem, read
   **[docs/PORTING-NOTES.md](docs/PORTING-NOTES.md)**.

## What's in this repository

| Path | Contents |
|---|---|
| `pmaports/device/testing/device-xiaomi-veux/` | Device package: deviceinfo, audio profile (UCM), GPS bridge, tweaks |
| `pmaports/device/testing/linux-postmarketos-qcom-sm6375/` | Kernel package: 9 patches on top of Linux 7.4-rc4, plus its config |
| `pmaports/device/testing/rmtfs-xiaomi-veux/` | rmtfs patched for this modem, serving its data from files |
| `kernel/` | The board device tree and the kernel config fragment, for reference |
| `tools/extract-firmware.py` | Copies firmware and modem data from your phone (needs root) |
| `tools/flash-veux.sh` | Flashes slot `_b` only; switches between Nura and Android |
| `tools/squash_mdt.py` | Reassembles split Qualcomm firmware (used by the extractor) |
| `tools/update-kernel-config.sh` | Rebuilds the kernel config from the fragment in `kernel/` |
| `docs/` | Building and porting notes |

## Credits

- The **Linux kernel**, **Nura/postmarketOS** and **linux-msm** communities, whose
  drivers do almost all the work.
- **Konrad Dybcio**: the SM6375 support and the Sony Xperia 10 IV (pdx225) device
  tree this port is based on.
- **Aelin Reidel**: the Goodix GTX8 touchscreen driver (posted upstream, included
  as patches 0001–0002).
- **linux-mdss-dsi-panel-driver-generator**: the starting point of the panel
  driver.

## License

- Kernel patches and the device tree: **GPL-2.0-only**, like the Linux kernel
  (each file carries its own SPDX header).
- `rmtfs-xiaomi-veux` patch: **BSD-3-Clause**, like rmtfs.
- Everything else (packaging, tools, documentation): **MIT**, see [LICENSE](LICENSE).
- **No Xiaomi firmware is included**, and none may be added to this repository.
