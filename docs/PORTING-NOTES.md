# Mainline Linux on the POCO X4 Pro 5G (`veux`): porting notes

These notes describe how Nura (postmarketOS) was brought up on the Xiaomi POCO X4 Pro 5G with a **mainline Linux 7.4 kernel**. For each subsystem they cover what was done, which problems came up, how each was fixed, why that approach was chosen, and the technical background needed to follow it.

Status as of 2026-12-05: booting from a microSD card on A/B slot `_b`. The packages in this repository are the result.

> This is an AI-assisted project; see [AI-ASSISTED.md](../AI-ASSISTED.md). "We" in these notes means the human owner and the AI assistant working together. Package revision numbers (r10, r18 …) refer to the private development history.

---

## Contents

1. [Result at a glance](#1-result-at-a-glance)
2. [The hardware](#2-the-hardware)
3. [Safety first: backups and the test-slot strategy](#3-safety-first-backups-and-the-test-slot-strategy)
4. [Build and flash workflow](#4-build-and-flash-workflow)
5. [Boot chain bring-up](#5-boot-chain-bring-up)
6. [Early boot failures](#6-early-boot-failures)
7. [Display, regulators and the "green lines"](#7-display-regulators-and-the-green-lines)
8. [USB networking](#8-usb-networking)
9. [Battery, charger and clock](#9-battery-charger-and-clock)
10. [Touchscreen](#10-touchscreen)
11. [Remote processors, modem and Wi-Fi/Bluetooth](#11-remote-processors-modem-and-wi-fibluetooth)
12. [GUI: from Sxmo to GNOME Mobile](#12-gui-from-sxmo-to-gnome-mobile)
13. [GPU: Adreno 619](#13-gpu-adreno-619)
14. [The touch-freeze bug (VDDCX votes)](#14-the-touch-freeze-bug-vddcx-votes)
15. [Speakers: ADSP, MI2S and the AW88261 amps](#15-speakers-adsp-mi2s-and-the-aw88261-amps)
16. [Blocked: GPS, SIM and mobile data](#16-blocked-gps-sim-and-mobile-data)
17. [Waydroid and the Rust binder bug (solved)](#17-waydroid-and-the-rust-binder-bug-solved)
17a. [Display: native MDSS/DPU/DSI and the panel driver](#17a-display-native-mdssdpudsi-and-the-panel-driver)
17b. [CPU capacity: the scheduler and the big cores](#17b-cpu-capacity-the-scheduler-and-the-big-cores)
17c. [USB-C: fast charging and dual-role USB](#17c-usb-c-fast-charging-and-dual-role-usb)
17d. [GPS through a QMI LOC bridge](#17d-gps-through-a-qmi-loc-bridge)
18. [Debugging techniques that worked](#18-debugging-techniques-that-worked)
19. [Known limitations](#19-known-limitations)
20. [Upstreaming candidates](#20-upstreaming-candidates)
21. [Where things live](#21-where-things-live)
22. [Glossary](#22-glossary)

---

## 1. Result at a glance

| Area | Status | How |
|---|---|---|
| Boot (ABL → kernel → systemd) | ✅ | Android boot image header v3 + `vendor_boot`, slot `_b`, rootfs on microSD |
| Display | ✅ | Native MDSS/DPU + DSI + new panel driver, 1080×2400 **@ 120 Hz**, vsync, brightness control |
| GPU | ✅ | Adreno 619 via drm/msm + Mesa freedreno (GLES 3.2, GL 4.6), GNOME renders on it |
| Touch | ✅ | Goodix GT9896 via the posted GTX8 driver |
| Wi-Fi | ✅ | WCN3990: ath10k-snoc |
| Bluetooth | ✅ | WCN3990 via hci_qca; `bootmac` gives the controller an address |
| Battery / charging | ✅ | TI bq25890 charger + bq27z561 fuel gauge; **up to 15 W** (5 V/3 A) via USB-C current/PD |
| USB-C | ✅ | RT1711H TCPC + TCPM: PD sink, dual-role USB (host mode/OTG), role switch on DWC3 |
| CPU scheduling | ✅ | Per-core capacity + energy model; Geekbench 6: 734 single / 2202 multi |
| Clock | ✅ | PMK8350 RTC + NTP |
| Speakers | ✅ | ADSP (APR) → Secondary MI2S → 2× Awinic AW88261 |
| Modem | 🟡 | Boots (50+ QMI services) and goes `online` on request; no data path yet |
| GPS | ✅ | Modem QMI LOC → `veux-gnss` bridge → GeoClue NMEA socket → GNOME Maps |
| SIM network / mobile data | ❌ | Needs IPA v4.11 (data path); ModemManager refuses the modem without it |
| Earpiece, microphones, headphone jack | ❌ | Need the WCD937x codec and SoundWire; first attempt in section 15.5 |
| Waydroid | ✅ | Android 13 (LineageOS 20, GAPPS), GPU-accelerated; needed `CONFIG_SCHEDSTATS=y` and a firewall rule |
| Internal storage (UFS), cameras, fingerprint, NFC | ❌ | Not started |
| UI | ✅ | GNOME Mobile (Wayland), Flatpak + Flathub |

---

## 2. The hardware

| Item | Detail |
|---|---|
| Device | POCO X4 Pro 5G, model 2201116PI (India), codename `veux` |
| SoC | Qualcomm **SM6375 / Snapdragon 695**. Internal names "blair" (SoC) and "holi" (platform) |
| PMICs | PM6125, PMK8350, PMR735A, the same set as the Sony Xperia 10 IV |
| Display | Samsung DDIC, panel `k6s_38_0c_0a`, 1080×2400, 120 Hz, DSC 1.1, video mode |
| GPU | Adreno 619 ("holi" variant), chip ID `0x06010901`, with a **GMU wrapper** instead of a real GMU |
| Touch | Goodix GT9896 on I2C8 @ `0x5d` |
| Wi-Fi/BT | WCN3990 |
| Charging | TI bq2589x charger, bq27z561 fuel gauge, LN8000/SC8551 charge pumps |
| Speakers | 2× Awinic AW88261 smart amplifiers on I2C10 @ `0x34`/`0x35` |
| Storage | UFS (internal), microSD slot |

**Why mainline and not a downstream kernel:** Xiaomi's Android kernel (4.19) would give a faster first boot. But it's a dead end: no GPU integration, it doesn't fit with current userspace, and it's discouraged in postmarketOS. Mainline already had a usable SoC description (`sm6375.dtsi`) and one reference board, the **Sony Xperia 10 IV (`pdx225`)**. So this was a *new board on a partly mainlined SoC*, not a SoC bring-up from scratch.

**Where hardware facts came from:** the phone's running device tree (`/sys/firmware/fdt`, dumped while Android was running) and Xiaomi's downstream kernel sources. Every voltage, GPIO, I2C address and memory region in the new DTS was taken from these, not guessed.

---

## 3. Safety first: backups and the test-slot strategy

### 3.1 Backups
Before any flashing, all **76 partitions** were dumped with root on Android and checksum-verified against the device, together with the running DTB and the vendor firmware tree. The irreplaceable ones are:

| Partition | Holds | Why it matters |
|---|---|---|
| `persist` | Sensor calibration, Wi-Fi/BT MAC | No ROM restores it |
| `modemst1`, `modemst2`, `fsg`, `fsc` | Modem EFS: IMEI, RF calibration | Losing them means no network, possibly permanently |

### 3.2 Why slot `_b` is the test slot
- The phone uses A/B ("virtual A/B") partitions. Android (a custom ROM, in our case) lives on slot `_a`.
- **Xiaomi's bootloader disables `fastboot boot`**, so a kernel can't be test-booted from RAM; every test image must be *flashed*.
- To keep Android intact, every Linux image goes to `boot_b` / `vendor_boot_b`, and `_a` is never touched.
- Going back to Android is just `fastboot set_active a`.

### 3.3 A/B fallback caveat
- The bootloader counts boot attempts per slot, and Android normally marks a successful boot.
- Nothing on Linux does that yet. `qbootctl` needs the partition table on UFS, which Linux can't see. So after a few boots, slot `_b` is marked unbootable and the phone falls back to Android.
- **Fix:** `fastboot set_active b`, which resets the counter.

---

## 4. Build and flash workflow

### 4.1 Hosts
- **Build host:** a 4-core x86-64 Linux PC running `pmbootstrap` 3.12.1.
  - pmbootstrap needs Linux (chroots and binfmt).
  - The kernel is cross-compiled natively (x86-64 → aarch64, clang). Only small packages build under QEMU.
- **Flash host:** a separate computer with the phone on USB, running `fastboot`. After boot, the phone appears as a USB network device (phone `172.16.42.1`, computer `172.16.42.2`).

### 4.2 Two build paths, and why both exist

| Path | What | Time | Used for |
|---|---|---|---|
| Full kernel build | Regenerates the kernel patch from a kernel git tree, merges the config fragment onto the SM6350 pmOS config (`tools/update-kernel-config.sh`), runs `pmbootstrap kconfig check`, builds the kernel `.apk` | about 22 min (full build) | Anything touching kernel code or config, and making DTS changes permanent |
| Fast DTB-only path | Recompiles only the DTB and repacks `vendor_boot.img` around the existing initramfs and command line | about 30 s | Iterating on device-tree or command-line changes |

The fast path made DTS experiments cheap, for example the touch-freeze fix and the I2S pin fix. Every experiment that worked was then folded into a proper package, so the final images are **stock `boot-deploy` output**. A later kernel update can't silently drop a fix.

### 4.3 Installing a kernel
- New kernel packages are installed **on the running phone** with `apk add --allow-untrusted`.
- The phone's `boot-deploy` then regenerates `/boot/boot.img` and `/boot/vendor_boot.img`, which are copied off and flashed.
- **Why:** this guarantees the installed modules match the kernel. An early failure (USB gadget modules refusing to load because of a BTF mismatch) came from flashing a kernel whose modules weren't installed.

### 4.4 Kernel configuration
- The kernel config is SM6350's postmarketOS config plus a fragment, `kernel/sm6375.config`.
- SM6350 is the closest SoC with a maintained config; the fragment adds what SM6375 needs (clocks, pinctrl, MPM, USB PHY, audio and so on).
- Each addition is recorded in the fragment with a comment explaining why it's there.

---

## 5. Boot chain bring-up

### 5.1 How this phone boots
1. Qualcomm **ABL** (the bootloader, closed source) loads `boot` (kernel) and `vendor_boot` (DTB, vendor ramdisk, command line) from the active slot. Both use **Android boot image header v3**.
2. ABL picks a DTB by matching `qcom,msm-id` and `qcom,board-id` against the hardware.
3. ABL applies an overlay from the `dtbo` partition on top of the chosen DTB.
4. The kernel boots with the postmarketOS initramfs, which finds the rootfs by partition UUID on the SD card.

### 5.2 Problems and fixes

**Bootloader rejected the image and went straight back to fastboot.**
- *Cause:* An empty `dtbo` was rejected. And Xiaomi's stock overlay references `&soc` through `__fixups__`, so the base DTB needs a `__symbols__` node for the overlay to resolve.
- *Fix:* keep the **stock `dtbo_b`**, and build the DTB with `dtc -@` (`DTC_FLAGS_sm6375-xiaomi-veux := -@` in the qcom Makefile).
- *Why:* writing a custom DTBO buys nothing, since ABL insists on one. Exporting symbols is cheap and keeps the stock overlay harmless.

**ABL didn't pick our DTB.**
- *Fix:* `qcom,msm-id = <QCOM_ID_SM6375 0x10000>` and `qcom,board-id = <0x1000b 0>`, copied from the running Android DTB.

**Wrong load addresses.**
- *Cause:* postmarketOS's `boot-deploy` ignores the `flash_offset_*` variables for header v3 images.
- *Fix:* pass the stock offsets explicitly through `deviceinfo_bootimg_custom_args`: base 0, kernel 0x8000, ramdisk 0x1000000, tags 0x100, DTB 0x1f00000.

**SD image unreadable.**
- *Cause:* `rootfs_image_sector_size=4096` was copied from a UFS device.
- *Fix:* removed it. SD cards use 512-byte sectors; 4096 only makes sense for a future UFS install.

---

## 6. Early boot failures

**Endless `CPUidle psci: failed to create cpu pm domain ret=-517`, eight penguins, no USB.**
- *Cause:* `CONFIG_QCOM_MPM` was missing.
  - MPM (MSM Power Manager) is the parent of the CPU cluster power domain and the wake-up parent of the TLMM pin controller.
  - Without it, TLMM deferred forever, and so did almost everything else.
- *Fix:* enable `QCOM_MPM`.
- *Why it was missed:* the SM6350 base config doesn't need MPM, so it wasn't there.

**Blank screen, then Qualcomm crash-dump mode about 18 s after boot** (USB showed `05c6:900e QUSB_BULK`).
- *Cause:* GPIOs owned by TrustZone were being touched by Linux's TLMM driver. On this phone those are the fingerprint SPI (GPIO 13–16) and NFC eSE SPI (45, 46, 56, 57). Any access from Linux makes the secure world crash the whole SoC.
  - The Sony DTS only reserved 13–16.
- *Fix:* `gpio-reserved-ranges = <13 4>, <45 2>, <56 2>;`, taken from Xiaomi's `pinctrl-holi.c` `holi_reserved_gpios[]`.
- *Why:* only the downstream source knows which pins TZ owns; there's no way to probe it safely.

**Crash dumps weren't readable.**
- ramoops (a RAM log buffer that survives reboots) is set up at `0xd0000000`, using the downstream layout so Android can read it too.
- Forced resets (Volume Down + Power) clear RAM, so ramoops only helps after soft reboots.
- Sahara RAM-dump mode isn't offered by this phone.

---

## 7. Display, regulators and the "green lines"

**Background:**
- The panel driver isn't written yet. Linux uses the framebuffer the bootloader left running, described as `simple-framebuffer` at `0x85200000` and driven by `simpledrm`.
- The panel keeps working only as long as its power rails and clocks stay exactly as the bootloader left them.

**Green flickering horizontal lines about 30 s after login.**
- *Cause:* the kernel's "unused resource" clean-up at late boot switched off regulators and power-domain votes that nobody in Linux had claimed, including the display's.
- *Fix:*
  - `regulator_ignore_unused`, `clk_ignore_unused` and `pd_ignore_unused` on the command line
  - no `deferred_probe_timeout`
  - the framebuffer node claims the panel rails `pm6125_l4`, `l8` and `l13` as supplies
- *Why:* until a real panel driver owns these resources, the safest thing is to never turn off what the bootloader turned on.

**Grey screen with blue vertical lines; the rootfs never mounted.**
- *Cause:* I had pinned `l4`/`l13` to exact voltages (min == max). The regulator core then *changed* them to that value at registration, under the running panel.
- *Fix:* back to voltage *ranges* (the intersection of veux's and pdx225's limits). Any voltage the bootloader set is already inside the range, so the regulator core leaves it alone.

---

## 8. USB networking

**`dwc3: failed to initialize core`, no USB.**
- *Cause:* the USB 2.0 PHY is `qcom,usb-snps-hs-7nm-phy`, which needs `CONFIG_PHY_QCOM_USB_SNPS_FEMTO_V2`.
- *Fix:* enable it, plus `REGULATOR_QCOM_REFGEN`.

**USB gadget configured, but nothing appeared on the bus.**
- *Cause:* a new kernel was booted with old modules. The BTF mismatch made `libcomposite` fail to load.
- *Fix:* the USB gadget stack is now built in (`USB_CONFIGFS=y`, NCM/RNDIS), and kernels are always installed via `apk` (section 4.3).
- *Why built in:* USB networking is the main debugging lifeline, so it shouldn't depend on matching modules.

**macOS couldn't reach the phone (`sendto: No route to host`).**
- *Cause:* macOS's Local Network privacy setting was blocking the terminal app.
- *Fix:* running `ssh` once from Terminal.app granted the permission.

---

## 9. Battery, charger and clock

| Part | DT node | Notes |
|---|---|---|
| Charger | `ti,bq25890` @ I2C10 `0x6a`, IRQ GPIO 99 | 4.45 V, 2 A, 256 mA termination: Xiaomi's values. The `usb-switch` GPIOs are deliberately left alone. The input current limit comes from the USB-C port (section 17c) |
| Fuel gauge | `ti,bq27z561` @ I2C0 `0x55` | Upstream driver, no changes needed |
| RTC | PMK8350 RTC | The stray PM6125 RTC and the channel-less PMK8350 VADC are disabled; both failed to probe |

**Charger couldn't read its chip ID (`-110`); touch failed on the same boot.**
- *Cause:* a **bug in mainline `sm6375.dtsi`**. The I2C10 pins (GPIO 4/5) are muxed as function `qup10`, but the SM6375 TLMM driver calls that function `qup14`. The resulting stuck transfer also wedged GPI DMA engine 1, which the touch bus (I2C8) shares.
- *Fix:* `&qup_i2c10_default { function = "qup14"; };`. This should go upstream.

---

## 10. Touchscreen

- The GT9896 isn't handled by mainline's `goodix` or `goodix_berlin` drivers. A **GTX8 driver series** has been posted upstream (Aelin Reidel, v2, Feb 2026) but not yet merged, so it's applied as a patch.
- **IRQ fired once, then nothing.** Edge triggering missed events, so it's now `IRQ_TYPE_LEVEL_LOW`, as in the binding example.
- **Events arrived, but taps didn't land.** The controller reports in **1/8-pixel units** (downstream `panel-max-x/y = 8640/19200`), so the fix is `touchscreen-size-x/y = <8640>/<19200>`.
- **Supplies:** AVDD and VDDIO are switched by GPIO 51 and 44, described as GPIO-controlled fixed regulators.

The later "touch stops responding" bug was a different problem; see section 14.

---

## 11. Remote processors, modem and Wi-Fi/Bluetooth

### 11.1 Background
On Qualcomm SoCs, Wi-Fi, the modem, audio and sensors run on separate DSPs ("remoteprocs"). Linux loads their signed firmware and talks to them over shared-memory channels: QRTR, QMI, glink and APR. On this SoC, the **Wi-Fi firmware runs inside the modem DSP**, so no modem means no Wi-Fi.

### 11.2 Firmware
- Android stores DSP firmware split into `.mdt` plus `.bNN` files. `tools/squash_mdt.py` reassembles them into single `.mbn` files (`modem`, `adsp`, `cdsp`). `wlanmdsp.mbn` is used as-is.
- They're installed in `/lib/firmware/qcom/sm6375/Xiaomi/veux/`.
- The firmware is signed by Xiaomi and tied to this device, so it can't be redistributed; users have to extract it from their own phone.

### 11.3 Getting the modem to boot

| # | Symptom | Cause | Fix |
|---|---|---|---|
| 1 | Crash loop `rmts_get_buffer api failed [6, 3145728]` | The rmtfs shared-memory region was 2.5 MB; the modem asks for 3 MB | `&rmtfs_mem { reg = <0 0xf3900000 0 0x300000>; }` |
| 2 | Same crash after resizing | `rmtfs` serves the modem's EFS partitions, but those live on **UFS, which Linux can't see** | Serve EFS from **files**: backup copies in `/var/lib/rmtfs/modem_fs{1,2,c,g}`, `rmtfs -s -o /var/lib/rmtfs` |
| 3 | `rmtfs-dir`: `bind: Address in use` | A udev rule auto-starts the partition-based `rmtfs.service` | `systemctl mask rmtfs.service` |
| 4 | `hwkm_initialize.c: Assertion status == HWKM_SUCCESS` | The hardware key manager initialises **once per boot**, so restarting the modem after a crash fails | Always test modem changes with a **full reboot** |
| 5 | Modem "running" with only 2 services, no Wi-Fi | Modem stuck waiting for a reply to rmtfs **request 7**, which open-source rmtfs ignores | See #6 |
| 6 | A bare success reply made it assert: `single sim tag invalid` | Request 7 is a Xiaomi ODM extension, "get single-SIM tag" | Reverse-engineered Xiaomi's `/vendor/bin/rmt_storage`: it replies TLV `0x10` (u8) = **1 if `ro.miui.singlesim=1`, else 2**. Patched rmtfs to answer `2` (veux is dual-SIM). **The modem then booted fully: 50 services, Wi-Fi up** |
| 7 | Wi-Fi service never appeared | The in-kernel **PD mapper** (it tells remoteprocs where services like Wi-Fi run) had no SM6375 table | Added `sm6375_domains`: ADSP audio/root/sensor, CDSP root, MPSS root (gps + pdr) and MPSS wlan_pd, matching the firmware's `modemr.jsn`/`modemuw.jsn` |

**Why serve EFS from files:** it's the only option until UFS works. It also has a safety benefit: Linux can never write to the phone's real modem partitions.

### 11.4 Bluetooth
- `qcom,wcn3990-bt` on `&uart1`, with supplies mapped from downstream (identical to pdx225).
- **`Invalid line -19`:** the UART needs an alias, fixed with `aliases { hsuart0 = &uart1; }`.
- **The Bluetooth switch did nothing.**
  - *Cause:* the chip has no factory address that Linux can read (Android takes it from `persist`). The kernel registers it as *unconfigured*, and BlueZ ignores unconfigured controllers.
  - *Fix:* `bootmac`. A udev rule runs it when `hci0` appears; it sets a stable, locally administered address (`02:00:…`) with `btmgmt public-addr`. It's now a dependency of the device package.
  - *Why not the real address:* finding it in `persist` would mean decoding Xiaomi's format. A stable derived address works just as well for pairing.

---

## 12. GUI: from Sxmo to GNOME Mobile

1. **Rootfs resize:** 874 MB to 115 GB. The GPT backup header was moved to the end of the card, then partition 2 was grown and `resize2fs` ran online.
2. **Internet before Wi-Fi:** a tiny HTTP proxy on the flash host, bound only to the USB-link address, was used by `apk` via `http_proxy`. Nura's sshd refuses reverse port forwards, so this was the simplest route.
3. **Sxmo (X11) first:** it works on a plain framebuffer with only buttons, so it was usable before touch worked.
4. **GNOME Mobile (Wayland):** once touch worked. At first it rendered on the CPU (llvmpipe) and was slow; that was fixed by the GPU work in section 13.
5. **`apk` "DNS transient error", on and off:**
   - *Causes:* systemd-resolved's DNSSEC checking against a home router that handles DNSSEC badly; the router re-announcing its DNS servers every ~40 s; and a wrong clock right after boot (until NTP syncs), which breaks DNSSEC.
   - *Fix:* `/etc/systemd/resolved.conf.d/50-dns.conf` (see INSTALL.md, Troubleshooting) with `DNSSEC=no`, 1.1.1.1/9.9.9.9 as global servers and 8.8.8.8 as fallback. The repositories also point at `mirror.nura.eco` directly, avoiding a redirect on every request.

---

## 13. GPU: Adreno 619

### 13.1 Background
- Upstream Linux has the GPU clock controller (`gpucc`) and the GPU's IOMMU for SM6375, but **no GPU node**.
- The Adreno 619 on "holi" chips has a **GMU wrapper** instead of a real GMU. A real GMU is a small microcontroller that handles GPU power; a wrapper is just a register block, so Linux drives the GPU's power and clocks itself, like on the Adreno 610 (SM6115).

### 13.2 What was added
- `gpu@5900000` (`qcom,adreno-619.1`) and `gmu@596a000` (`qcom,adreno-gmu-wrapper`) in `sm6375.dtsi`, modelled on SM6115.
- Register ranges, IRQ and frequency/voltage pairs come from the downstream `kgsl-3d0` node.
- Only the four OPPs every speed bin supports are listed (266–650 MHz).
- Zap shader: `qcom/sm6375/Xiaomi/veux/a615_zap.mbn`, signed by Xiaomi. Microcode: `a630_sqe.fw` from linux-firmware.
- `msm.separate_gpu_kms=1` on the command line: without a display controller (MDSS), drm/msm otherwise waits forever for one and never registers the GPU.

### 13.3 The silent hard hang
**Symptom:** the first program to use the GPU (`eglinfo`, or GNOME) froze the phone instantly, then it reset. No kernel message at all.

| Step | Method | Learned |
|---|---|---|
| 1 | `dmesg -w` over SSH | Nothing printed |
| 2 | **netconsole**: kernel log streamed as UDP over USB to the flash host | Still nothing, so it's a bus hang that freezes everything instantly |
| 3 | Hid the zap-shader file | Still froze, so it's not TrustZone or zap loading |
| 4 | Forced each power domain on through sysfs (`power/control = on`): CX, GX, SMMU | All fine, so power domains are OK |
| 5 | **Checkpoint kernel**: `pr_emerg()` + a 200 ms delay after every statement of the GPU load/resume/init path | The last checkpoint printed was just before `pm_runtime_get_sync()`. The first checkpoint of `a6xx_pm_resume()` was never reached, yet the GMU's CX domain woke 0.5 ms later |
| 6 | Read the catalog | Found the bug |

**Root cause:** in mainline `drivers/gpu/drm/msm/adreno/a6xx_catalog.c`, the SM6375 entry (and the SM4350 one, the other "holi" chip) uses `.funcs = &a6xx_gpu_funcs`. That's the function table for GPUs **with a real GMU**. On first use, the driver ran `a6xx_gmu_pm_resume()`, touched GMU hardware that doesn't exist, and the SoC bus locked up.

**Fix:** `.funcs = &a6xx_gmuwrapper_funcs` for both entries, as the Adreno 610 already uses (kernel patch 0004). No board upstream has enabled the GPU on these chips yet, which is why nobody hit it.

**Why the checkpoint approach:** a bus hang stops the CPU before printk output can leave the device. A delay after each message gives netconsole time to send it, so the *last line received* names the faulting statement. It took one 22-minute build and pinpointed the cause exactly.

**Result:** Mesa `FD619`, OpenGL ES 3.2 / OpenGL 4.6, and frequency scaling from 266 to 650 MHz. GNOME renders on the GPU, and frames are copied into the framebuffer by the CPU.

---

## 14. The touch-freeze bug (VDDCX votes)

**Symptom:** after a few minutes, touch stopped working completely. The power button still worked, but the screen wouldn't unlock.

**Log:**
```
geni_i2c 4c88000.i2c: GPI transfer failed: -110
gpi 4c00000.dma-controller: cmd: CH STOP completion timeout:0
goodix-gtx8 1-005d: failed to get event head data: -110
```
Once it started it never recovered. It first appeared about 37 s after boot, under load.

**What was ruled out:**
- **The touch chip hanging.** Re-binding the touch driver resets the chip, and the very next transfer still timed out.
- **DMA channel conflict.** Same channel mask (`0x1f`) and the same channel (2) as Android.

Unbinding the I2C controller to reset it **oopses the kernel**, so don't do that.

**Root cause:**
- The power-domain summary showed the SoC's main rail with **no Linux vote at all** (`cx off-0`).
- Mainline `sm6375.dtsi` gives the QUP serial engines (I2C/SPI/UART) no `power-domains`/`required-opps`.
- After boot, the bootloader's votes are dropped. Nothing tells the RPM (the power manager) that these engines need a minimum CX level, so under load they can run below it and stall.

**Fix** (board DTS for now; it belongs in `sm6375.dtsi`):
```dts
power-domains = <&rpmpd SM6375_VDDCX>;
required-opps = <&rpmpd_opp_low_svs>;
```
This is applied to `&i2c0` (fuel gauge), `&i2c8` (touch), `&i2c10` (charger and speaker amps) and `&uart1` (Bluetooth). Each engine votes for LOW_SVS while active and drops the vote when idle. This removed the timeouts that appeared within minutes of boot.

**Why this fix:** it describes the hardware correctly, the same way the SD-card controller on this SoC already does. Masking the symptom (for example retrying transfers) would leave the voltage problem in place.

**Still open: a rarer GPI jam.** With the CX vote in place, the same log lines still show up occasionally: once right after a boot, never in another 19.7-hour run. Once it starts, only a reboot helps; re-binding the touch driver doesn't. Differences from Android that are still suspects:
- The firmware forces the touch bus into GPI DMA mode, and nothing in Linux owns the QUP wrap's core clock.
- Android's I2C node also has `qcom,vote-for-bw` and `qcom,i2c-touch-active`, which mainline doesn't have.

A driver change that releases and re-requests the GPI channels after a timeout was written but not tested on the phone, so it isn't included.

---

## 15. Speakers: ADSP, MI2S and the AW88261 amps

### 15.1 Background: the audio path

```
App → PulseAudio/PipeWire → q6asm (ADSP) → q6adm routing → q6afe port SECONDARY_MI2S_RX
     → LPI pins (I2S2) → 2× AW88261 smart amps → top and bottom speakers
```

- On this SoC, audio is processed by the **ADSP**, using Qualcomm's older **APR/Elite** protocol, the same generation as SM6115.
- **MI2S** is Qualcomm's multi-channel I2S interface. Its pins belong to the **LPASS LPI** pin controller, a separate pin block inside the audio subsystem, not the main TLMM.
- The **AW88261** is a "smart PA": an amplifier with a DSP that needs a tuning file (ACF).

### 15.2 Identifying the parts
- Android's DT lists two possible amplifier vendors: Awinic AW882xx at `0x34`/`0x35`, and FourSemi FS19xx at `0x36`/`0x37`. Xiaomi fits one or the other depending on the batch.
- A read-only I2C probe found chips at **0x34 and 0x35**, with register 0 = `0x2113`, which is the **AW88261**.
- Android's firmware tree has `aw882xx_pid_2113_acf.bin`, the tuning file for exactly that chip ID.

### 15.3 What was added

| Piece | Implementation | Why |
|---|---|---|
| ADSP | `&remoteproc_adsp` enabled with `adsp.mbn` | It had never been enabled; everything in audio depends on it |
| APR services | q6core, q6afe (+ dais, clocks), q6asm (+ dais), q6adm (+ routing), copied from SM6115. ASM IOMMU stream ID `0xa1`, from downstream `msm-audio-ion` | Same audio generation as SM6115, so mainline drivers work unchanged |
| LPI pin controller | Reuses `qcom,sm6115-lpass-lpi-pinctrl` | Same base (`0xa7c0000`), 19 pins and I2S muxing as SM6115, so no new driver needed |
| Amps | 2× `awinic,aw88261`, `audio-channel` 0/1, `sync-flag`, a fixed 1.8 V `dvdd-supply` | The binding requires a DVDD supply; downstream doesn't describe one, so it's a hard-wired rail |
| Tuning file | `aw882xx_pid_2113_acf.bin` installed as `aw88261_acf.bin` | Header ID `0x0a15f908` and `hdr_version` 1 match what the mainline parser accepts |
| Sound card | `qcom,qrb4210-rb2-sndcard` (generic `sm8250` machine driver) | The RB2 board already uses `SECONDARY_MI2S_RX`, so no kernel code changes were needed |
| Kernel config | `PINCTRL_SM6115_LPASS_LPI=m`, `SND_SOC_AW88261=m` | The rest of the Qualcomm audio stack was already enabled |
| UCM profile | `conf.d/sm4250/Xiaomi-POCO-X4-Pro-5G.conf` + `Xiaomi/veux/HiFi.conf` | Tells the sound server how to route and enable the speakers |
| WirePlumber rule | Forces **S16LE @ 48 kHz** on this card | See problem 2 below |

### 15.4 Problems and fixes

**1. The amps reported `check pll lock fail … iis signal check error`.**
- *Cause:* I had configured LPI **I2S1** (GPIO 6–9). On Qualcomm, I2S1 is the *primary* MI2S, and secondary is **I2S2**. Android's `cdc_sec_mi2s_gpios` points to `lpi_i2s2_*`.
- *Fix:* I2S2 on GPIO 10 (clock), 11 (word select) and 12 (data).
- The tell: the amp's PLL had no bit clock to lock onto.

**2. `aplay` was audible, but every app was silent while everything reported "running".**
- *Cause:* PipeWire opened the device as **S24_LE** (24-bit). The machine driver fixes the MI2S bit clock at **1.536 MHz** (16 bits × 2 channels × 48 kHz). 24-bit samples on a 16-bit clock put the data somewhere the amps don't expect.
- *Fix:* a WirePlumber rule forcing S16LE on this card. GNOME Mobile on Nura pulls in PulseAudio instead, which uses S16LE by default, so the rule only matters for UIs that use PipeWire.
- *Why not change the bit clock:* 16-bit at 48 kHz is plenty for phone speakers. A userspace rule is a one-line, low-risk change, while a kernel change would affect the shared machine driver.

**3. Too quiet.**
- The amp's own gain was raised from the default 270 (−22.5 dB) to **320 (−10 dB)**, tuned by ear. It's set in the UCM profile, so it applies on every boot.
- *Why stop below 0 dB:* Android runs speaker protection (impedance calibration, excursion and temperature limiting). Linux doesn't yet, so extra gain risks distorting or damaging the speakers.

### 15.5 Still missing in audio
- The **earpiece, microphones and headphone jack** go through the WCD937x codec over SoundWire, a separate subsystem.
- Speaker protection is also missing.

**First headphone attempt (not included).** The SM6115 (RB2) audio nodes from Linaro were used as a template: the RX/TX/VA macros, two SoundWire masters, the LPASS reset controllers and the WCD937x codec (reset GPIO 83, supplies `l14`/`l9`). Two problems are still open:
1. SM6375's VA macro reports **version 2.2.0**, which `lpass-va-macro` rejects. The whole sound card then defers, speakers included. Mapping it to `LPASS_CODEC_VERSION_2_1` gets past that.
2. SoundWire then **oopses in `qcom_reset_assert`**, at offset `0xc100` of a `0x1000`-byte register map. The SM6115 register sizes or reset offsets for the LPASS clock controllers don't fit SM6375. They need to come from Xiaomi's device tree.

---

## 16. Blocked: GPS, SIM and mobile data

> **Update (2026-12-04): GPS is solved** (section 17d). The modem accepts `--dms-set-operating-mode=online` from `shutting-down`; the earlier `DeviceNotReady` came from the `offline` state before the `modem_pr/so` modules were served. Its PDC already holds 25 carrier configurations from Android, so the `mcfg` files below aren't needed. **Mobile data is still blocked on IPA.** The rest of this section is the history.

**SIM:** QMI shows the card is present (USIM + ISIM in slot 1). But the modem stays in `offline` mode, and asking it to go online fails with `DeviceNotReady`.

**GPS:** the location service accepts a session start, but never sends a single NMEA sentence; even "satellites in view" lines are missing. The GNSS engine isn't running, which points at the same "modem not fully up" state.

**Mobile data:**
- ModemManager finds the modem, then stops with *"Failed to find a net port"*.
- Data needs **IPA**, Qualcomm's hardware packet path between the modem and Linux. This phone has IPA v4.11 (downstream `qcom,ipa-hw-ver = <0x14>`).
- Mainline has an IPA v4.11 driver, but `sm6375.dtsi` has no IPA node.

**Missing modem configuration files:** the modem asks for files over TFTP that Linux wasn't serving.

| Files | Result when provided |
|---|---|
| `modem_pr/so/*.mbn` (dynamically loaded modem modules) | Loads fine; 54 services instead of 50 |
| `modem_pr/mcfg/…` (hardware/carrier configuration profiles) | **The modem's watchdog fires during start-up** (`DOG detects stalled initialization`); kept disabled |

With the modules loaded, the modem reports `shutting-down` instead of `offline`. Restoring clean EFS copies didn't change that.

**Best hypothesis:** the modem needs its MCFG hardware profile activated before the radio side starts, and something about how Linux serves those files makes activation hang.

**Next:** investigate the MCFG stall, then add IPA, then GPS through ModemManager/geoclue.

---

## 17. Waydroid and the Rust binder bug (solved)

**Done so far:** `waydroid` is installed, `waydroid init -s VANILLA` has downloaded LineageOS 20 (about 2.4 GB), and the container service is disabled for now.

**Symptom:** Android's init reboots itself (`reboot,vold-failed`) because `servicemanager` and `vold` die.

**Kernel oops, repeated once per binder open (33 times in one boot):**
```
pc : rust_helper_get_task_struct+0x1c/0x70
lr : rust_binder_open+0x17c/0x4b0
[10abd40f7a8e9538] address between user and kernel address ranges
```

**Analysis:**
1. Disassembly of `rust_binder_open` from the kernel image (located via `/proc/kallsyms` relative to `_text`) shows `ldr x22, [x22, #0x558]`. That's Rust reading `task_struct->group_leader` at **0x558**.
2. The kernel's BTF type information puts `group_leader` at bit 11392 = **0x590**.
3. So the Rust bindings (generated by `bindgen` at build time) see `task_struct` **56 bytes smaller** than the C compiler does before that field. Rust reads a neighbouring field, which happens to hold a PAC-signed pointer (hence the odd high bits), and crashes dereferencing it.

**Why there's no quick fix:** kernel 7.4 has **removed the C binder**. Only `ANDROID_BINDER_IPC_RUST` remains, and Nura's kconfig policy requires it. Since Rust binder works with Waydroid on other Nura devices, the mismatch is most likely specific to this toolchain (rustc 1.100 / LLVM 23 with clang 23) and this release-candidate kernel.

**The cause, confirmed by an upstream report (Rust-for-Linux issue #1269):**
- With **`CONFIG_SCHEDSTATS=n`**, `struct sched_statistics` (inside `task_struct`) is empty but declared `____cacheline_aligned`.
- **bindgen drops the alignment of empty structs**, so every later field moves earlier on the Rust side.
- The kernel builds its bindings with `--no-layout-tests`, so nothing catches this at build time.

Our phone matched exactly: `SCHEDSTATS` not set, and `stats` at byte 960 in BTF, the same as in the report.

**Fix:** `CONFIG_SCHEDSTATS=y` (kernel r13). The structure becomes non-empty and bindgen gets the layout right.
- *Verified after the fix:* Rust now loads `[x22, #0x6d0]`, and BTF puts `group_leader` at 0x6d0.
- *Why this fix:* it's the workaround the upstream reporter confirmed. The proper fix (a kernel patch posted 2026-11-19, and a bindgen fix) isn't in 7.4-rc4 yet. The cost is negligible scheduler bookkeeping.

**Then: no network inside Android.**
- Nura's firewall table `inet filter` has `policy drop` on input and forward.
- Waydroid's own `inet lxc` table accepts the traffic, but in nftables a packet must pass **every** table's base chains, so Nura's drop wins.
- *Fix:* the drop-in `/etc/nftables.d/52_waydroid.nft`, in the style of Nura's other drop-ins: accept DHCP/DNS from `waydroid0`, and forwarding to and from it.
- Restarting nftables flushes Waydroid's tables, so restart `waydroid-container` afterwards.

**Result:**
- Android 13 boots, then the GAPPS image was installed (`waydroid init -s GAPPS -f`)
- GLES via freedreno FD619
- DHCP and internet work

**Still to watch:** Rust binder fails transactions over ~1 MB with `ENOSPC`, a known Rust binder limitation (waydroid issue #2422). It was seen once.

---

## 17a. Display: native MDSS/DPU/DSI and the panel driver

### Background
- Until now, Linux used the bootloader's framebuffer via `simpledrm`. The CPU copied every frame, there was no vsync, the refresh rate was fixed, and there was no brightness control or real screen-off.
- A real display stack needs four things:
  1. the **display clock controller** (`dispcc`)
  2. **MDSS**, the display subsystem wrapper with its own interrupt controller
  3. the **DPU**, which composes layers and runs the display timing
  4. the **DSI controller + DSI PHY**, the serial link to the panel
- On top of those, a **panel driver** sends the panel its power-on commands and describes its modes.
- Mainline already had *drivers* for all SM6375 blocks, but **no device-tree nodes** and **no panel driver**.

### What was built
- **SoC nodes:** dispcc, MDSS, DPU (+ OPP table), DSI0 (+ OPP table, VDDMX), 7 nm PHY. They follow the `qcom,sm6375-mdss` binding example, corrected with values from Android's DT (below). They're inserted by `add_display_dtsi.py`.
- **The panel driver `panel-xiaomi-k6s-38-0c-0a`:**
  - Generated from Android's panel description with `linux-mdss-dsi-panel-driver-generator`. The generator needed fixes for Xiaomi's newer DT: `qcom,sde-kms`, and `pre-off-command` instead of `off-command`.
  - Then rewritten on the current DRM API.
  - **Power-up in Android's order:** vddio 1.8 V (`l13`) → 20 ms → avdd 3.0 V (GPIO 58) → enable (GPIO 47) → reset (PMIC GPIO 2).
  - **Init commands:** Android's, unchanged.
  - **DSC 1.1:** 540×20 slices, 8 bpc, 8 bpp, via `dsi->dsc`.
  - **A standard PPS packed from that config after init.** Xiaomi's own PPS write (register `0x9e`) says slice height 40, but the panel decodes with the last PPS it receives, so this guarantees encoder and decoder match.
  - **Backlight:** DCS brightness 0–2047. **Mode:** 120 Hz.
- **Board wiring:** supplies, reset/enable/TE pins (TE = GPIO 23, `mdp_vsync`), 4 data lanes, DSI vdda `l4` + refgen.

### Problems and fixes

| Symptom | Root cause | Fix |
|---|---|---|
| `disp_cc-sm6375: -EBUSY failed to register clk 'disp_cc_sleep_clk'` → MDSS deferred-probe timeout | The always-on `disp_cc_sleep_clk`/`disp_cc_xo_clk` are critical, parentless and use `BRANCH_HALT`; their halt bit never clears, so registration fails | `BRANCH_HALT_SKIP` for both |
| Grey screen with blue lines, then black | The clock controller's probe reprogrammed the display PLL under the live bootloader scanout | Solved by the next two fixes |
| `wait for video done timed out`, `dsi_err_worker: status=4` (FIFO), panel commands `-110` | The bootloader's pipeline (continuous splash) was still running while Linux reprogrammed DSI | `resets = <&dispcc DISP_CC_MDSS_CORE_BCR>` on MDSS: `msm_mdss_reset()` stops the old pipeline at probe, as on SM6350/SM6115 |
| Commands still `-110`, frame-done and vblank timeouts; **0** interrupts in `/proc/interrupts` (yet DSI PLL at 1099.65 MHz ≈ Android's 1099.8) | **Wrong MDSS interrupt**: the binding example's `GIC_SPI 83`; Android uses **SPI 186** | `interrupts = <GIC_SPI 186 IRQ_TYPE_LEVEL_HIGH>` |

**Result:**
- 120 vblank interrupts per second; DRM mode `"1080x2400": 120`
- no underruns or timeouts
- GNOME on the new display, brightness control working

**Lesson:** binding examples are illustrative. Verify every number (interrupts, IOMMU IDs, registers) against the real hardware description.

**Next:** a 60 Hz mode (same timing, longer VFP), dropping `msm.separate_gpu_kms`, and repeated screen-off/on and suspend testing.

---

## 17b. CPU capacity: the scheduler and the big cores

### Background
- The SD695 has 6× Cortex-A55 (small, efficient) and 2× Cortex-A78 (big, about 2× faster per clock).
- Linux's scheduler places tasks using each core's **capacity**: a number from 0 to 1024, where 1024 is the fastest core.
- It's computed from the DT property `capacity-dmips-mhz` (relative performance per MHz) times each core's maximum frequency.
- `dynamic-power-coefficient` adds an **energy model**, so the scheduler can also keep light work on the small cores.

### Symptom and cause
- Geekbench 6 single-core gave **246**, against about 900 on stock Android. Multi-core (1901) was close to stock.
- `cpu_capacity` read **1024 on all eight cores**: mainline `sm6375.dtsi` has neither property.
- With every core "equally fast", nothing moves a busy single thread to a big core.

### Fix
- Values from `kodiak` (SC7280), which uses the same core pair:
  - A55: `capacity-dmips-mhz = <1024>`, `dynamic-power-coefficient = <100>`
  - A78: `<1946>` / `<520>`
- Tested first with a repacked `vendor_boot` (DTB-only change), then built into kernel r17/r18.

### Result
- Capacities **440 / 1024**, energy model active.
- Geekbench 6.7.1: **734 single / 2202 multi**.
- The remaining single-core gap is most likely the missing DDR bandwidth voting (no interconnect driver) and schedutil's ramp-up.

**Benchmark notes:**
- Geekbench's Linux ARM build needs glibc. Alpine's `gcompat` lacks symbols, so it ran in a rootless podman Debian container (`/etc/subuid` and `/etc/subgid` entries needed).
- Version 6.6.0 couldn't upload results (error 35); 6.7.1 could.

---

## 17c. USB-C: fast charging and dual-role USB

### Background
- On USB-C, power and data roles are negotiated over the **CC pins**.
  - A source advertises Type-C current (default 500/900 mA, 1.5 A, 3 A), or offers voltage/current pairs over **USB Power Delivery (PD)**.
  - The same negotiation decides which side is the USB host.
- A **TCPC** chip handles the CC/PD physical layer. Linux's **TCPM** runs the state machine and exposes a power supply (`tcpm-source-psy-…`) with the negotiated limit.
- Older chargers are identified by **BC1.2**: the charger chip probes the USB data lines (D+/D−).

### Why charging was stuck at ~2.2 W
- The bq25890 reported `VBUS_STAT = 101` ("unknown adapter") and kept its input limit at **500 mA**.
- On this phone, **D+/D− go to the SoC's USB PHY, not to the charger**, so BC1.2 never sees anything.
- Xiaomi's kernel briefly reroutes them with two analog switches (`usb-switch1/2`, GPIO 24/101). Real fast charging on Android comes from the USB-C/PD side anyway.
- A manual `input_current_limit` of 1.5 A confirmed the hardware could do more: battery 0.22 A → 1.0 A, VBUS steady at 4.8 V. But a fixed higher limit is unsafe without knowing the source.

### The controller
- Android's DT names a **Richtek RT1711H** at I2C10 `0x4e`, interrupt GPIO 100 (pull-up).
- Its ID registers read `0x29cf`/`0x1711`.
- Mainline supports it (`tcpci_rt1711h`), so this was configuration plus one charger patch.

### What was added
- **`typec@4e`:**
  - `usb-c-connector`, dual power/data role, `try-power-role = "sink"`
  - sink PDO 5 V/3 A; source PDO 5 V/1 A (the boost's limit)
  - `port@0` to DWC3
- **DWC3:** `dr_mode = "otg"` + `usb-role-switch`.
  - The legacy Qualcomm glue (`dwc3-qcom-legacy`) keeps the VBUS override on in OTG mode, so device mode and USB networking keep working.
- **VBUS for host mode:** the bq25890 boost regulator (`usb-otg-vbus` child node), used as the TCPC's `vbus-supply`.
- **Charger ↔ port:** `supplied-from = "tcpm-source-psy-10-004e"` on the charger, plus an `i2c10` alias so the device name in that string is stable.
- **Config:** `TYPEC_TCPCI=y`, `TYPEC_RT1711H=y`.

### Problems and design decisions

**A phandle link deadlocks.**
- With `power-supplies = <&typec>`, the power-supply core defers the charger's probe until the TCPM supply exists.
- TCPM can't exist until the TCPC gets its `vbus-supply`, which is the charger's regulator.
- The name-based `supplied-from` doesn't defer: the link is resolved whenever either side changes.

**Mainline bq25890 ignores its supplier except on BQ25892** (an x86-tablet path).
- New patch: on other variants, if the supplier reports a Type-C/PD USB type, the input limit comes from its `CURRENT_MAX`, or 500 mA if nothing is advertised.
- It also turns off the chip's BC1.2 auto-detection (`AUTO_DPDM_EN`), which would otherwise reset the limit to 500 mA moments later.

**Kept as is:**
- Charge current stays at Xiaomi's 2 A for this path.
- No 9 V PD request.
- No 67 W direct charging: the LN8000/SC8551 charge pumps have no mainline drivers, and a direct-charging bug can damage the battery.

### Result
- From a laptop's USB-C port: PD contract 5 V/3 A, charger limit 3 A, battery **+1.55 A** (was +0.35 A).
- Wall charger with a C-to-C cable: fast charging confirmed.
- A USB-A to C cable can only signal default current, so it still gets 500 mA, as expected.
- **Dual role:** connecting another Android phone brought up the POCO's xHCI host controller, then a data-role swap made the other phone host. USB networking to the computer is unaffected.

---

## 17d. GPS through a QMI LOC bridge

### Background
- The GNSS receiver is part of the modem.
- Linux reaches it through the QMI **LOC** service: register for events, start a session, then receive NMEA and position-report indications.
- Desktop apps get locations from **GeoClue**. Normally ModemManager feeds it.

### Problems and fixes

| Symptom | Cause | Fix |
|---|---|---|
| Session starts, nothing arrives | Modem DMS mode **`shutting-down`**, GNSS engine off | `--dms-set-operating-mode=online`; the engine then reports state 1 (on) |
| Still no NMEA | The LOC NMEA mask was **`debug` only** | Set GGA/RMC/GSV/GSA/VTG (kept by the modem) |
| ModemManager can't drive it | *"Failed to find a net port"*: it won't create a modem without a data interface (IPA) | A small dedicated bridge |
| `qmicli --loc-start` + `--loc-follow-nmea` silent, even via `qmi-proxy` | A LOC session belongs to one client | Register and start on the same client, in one process |
| The bridge went silent after start; *"client … wasn't released"* | Python freed the only reference to the `QmiDevice` (a local variable), which closed it | Keep it global |
| GeoClue: *"Geolocation disabled for UID 10000"* | GNOME Location Services was off | `org.gnome.system.location enabled true` |

### The bridge (`veux-gnss`)
- Python with libqmi's GObject bindings, run by `veux-gnss.service`, in the device package's `-gnss` subpackage.
- Sets the modem online (retrying while it boots), runs a 1 Hz LOC session, and serves NMEA on `/run/gps-share.sock`.
- GeoClue's `network-nmea` source reads that socket (`/etc/geoclue/conf.d/90-veux-gnss.conf`).
- If the modem sends position reports without NMEA, the bridge builds GGA/RMC itself.
- It answers the modem's **UTC time** and **XTRA** (predicted orbits) requests, to shorten time to first fix. XTRA is downloaded from the modem's own server list and cached for 3 days.

**Why a bridge:** ModemManager needs IPA first. The bridge needs only LOC. Once mobile data works, ModemManager's own location support can replace it.

**Result:** GNOME Maps gets a GPS fix outdoors. Indoors the satellite list is empty, as expected. Until there's a fix, GeoClue uses Wi-Fi/IP location.

---

## 18. Debugging techniques that worked

| Technique | When it helped |
|---|---|
| Verbose command line (no `quiet splash`) + photos of the screen | Early boot problems (sections 5–7) |
| Reading the Nura journal from Android: boot Android, mount the SD rootfs read-only with root, copy `/var/log/journal`, read it with `journalctl -D` | Boots with no USB networking |
| **netconsole** over the USB link to a UDP listener on the flash host | Capturing kernel output right up to a freeze. Note: on macOS the USB interface gets a new MAC address on every phone boot, so re-arm netconsole each time |
| **Checkpoint instrumentation** (`pr_emerg` + delay after every statement) | Silent bus hangs (GPU) |
| Forcing devices on via sysfs (`power/control = on`) | Testing power domains in isolation |
| Read-only I2C probing (`i2cdetect -r`, `i2cget`) | Identifying fitted parts (speaker amps) |
| **BTF + disassembly** (`bpftool btf dump`, `/proc/kallsyms`, `llvm-objdump` on the kernel image) | Proving the Rust binder layout mismatch |
| Downstream DT and sources as ground truth | Every pin, voltage and address |
| QMI from the command line (`qmicli -d qrtr://0`) | Checking SIM, modem mode and GPS without ModemManager |

What didn't work:
- ramoops after a forced reset (RAM is cleared)
- the Sahara RAM-dump protocol (not offered)
- `qbootctl` (needs UFS)
- `/proc/kcore` (not enabled in this kernel)

---

## 19. Known limitations

- **Display:** native at 120 Hz. Still missing: a 60 Hz mode, DDR bandwidth voting (no interconnect driver), and verification of repeated screen-off/on.
- **Charging:** 15 W maximum (5 V/3 A, 2 A charge current). USB-A chargers get 500 mA (no BC1.2). No 67 W direct charging.
- **GPS:** via the `veux-gnss` bridge, not ModemManager.
- **GPU:**
  - only the four OPPs shared by all speed bins are listed, so the GPU tops out at 650 MHz
  - no DDR bandwidth voting, because there's no interconnect driver
  - all GPU clients share one address space; a harmless warning
- **Audio:** speakers only; no speaker protection. With GNOME Mobile the sound server is PulseAudio, so `wpctl status` shows no devices; use `pactl` instead.
- **Touch:** a rare GPI DMA jam on the touch bus needs a reboot (section 14).
- **Storage:** runs from microSD. The modem uses file copies of its EFS. A/B slot marking doesn't work.
- **Modem:** online and serving GPS, but no SIM network or mobile data (needs IPA).
- **Waydroid:** works; watch for Rust binder `ENOSPC` on large transactions.
- **Not started:** cameras, fingerprint, NFC, IR, sensors (behind the ADSP).

---

## 20. Upstreaming candidates

> These would be the targets if the work were submitted. Nura's pmaports and
> wiki are not among them: Nura's AI policy doesn't accept AI-assisted
> contributions. For the kernel and rmtfs, check each project's current rules for
> AI-assisted patches before sending anything.

| Change | Target |
|---|---|
| A619 holi catalog: `a6xx_gmuwrapper_funcs` for SM6375/SM4350 | drm/msm (dri-devel, linux-arm-msm) |
| SM6375 GPU + GMU-wrapper nodes | `sm6375.dtsi` |
| QUP I2C/UART `power-domains`/`required-opps` (VDDCX) | `sm6375.dtsi` |
| I2C10 pinmux `qup10` → `qup14` | `sm6375.dtsi` |
| In-kernel PD-mapper `sm6375_domains` table | `drivers/soc/qcom/qcom_pd_mapper.c` |
| ADSP APR audio services + LPI pinctrl node | `sm6375.dtsi` |
| SM6375 display nodes (MDSS/DPU/DSI/PHY/dispcc), with the real IRQ 186 and the MDSS reset | `sm6375.dtsi` |
| `dispcc-sm6375`: `BRANCH_HALT_SKIP` for the always-on sleep/xo clocks | `drivers/clk/qcom` |
| `panel-xiaomi-k6s-38-0c-0a` driver + DT binding | drm/panel |
| SM6375 CPU `capacity-dmips-mhz` / `dynamic-power-coefficient` | `sm6375.dtsi` |
| bq25890: input limit from a Type-C/PD supplier on non-BQ25892 chips | `drivers/power/supply` |
| RT1711H + USB-C connector + DWC3 role switch | `sm6375-xiaomi-veux.dts` |
| `CONFIG_SCHEDSTATS=n` Rust binder layout bug (track Rust-for-Linux #1269) | — |
| `sm6375-xiaomi-veux.dts` board file | arm64 qcom DTS |
| rmtfs: reply to Xiaomi's request 7 (single-SIM tag) | linux-msm/rmtfs |

---

## 21. Where things live

| Path (in this repository) | Contents |
|---|---|
| `kernel/sm6375-xiaomi-veux.dts` | The board device tree |
| `kernel/sm6375.config` | Kernel config fragment |
| `pmaports/device/testing/linux-postmarketos-qcom-sm6375/` | Kernel package and its patch series |
| `pmaports/device/testing/device-xiaomi-veux/` | Device package: UCM profile, WirePlumber rule, GPS bridge (`veux-gnss.*`) |
| `pmaports/device/testing/rmtfs-xiaomi-veux/` | rmtfs with the request-7 fix, serving EFS from files |
| `tools/` | Firmware extraction, flashing, config regeneration |

---

## 22. Glossary

| Term | Meaning |
|---|---|
| ABL | Qualcomm's Android bootloader; loads `boot`/`vendor_boot`, provides fastboot |
| A/B slots | Two copies of boot partitions (`_a`, `_b`); the bootloader boots the "active" one |
| ADSP / CDSP / MPSS | Audio DSP / compute DSP / modem processor |
| APR | Older Qualcomm audio IPC protocol (q6core, q6afe, q6asm, q6adm) |
| BTF | Kernel type information embedded in the kernel; gives exact struct layouts |
| DTB / DTBO | Device tree blob / device tree overlay |
| EFS | Modem's persistent file system (IMEI, RF calibration) |
| GDSC | A power switch for a hardware block |
| GMU / GMU wrapper | GPU power-management microcontroller / a register-only stand-in for it |
| GPI | Qualcomm's DMA engine used by the serial engines |
| IPA | Hardware packet accelerator between the modem and Linux, used for mobile data |
| LPI / LPASS | Low-power island pins of the audio subsystem |
| MI2S | Qualcomm's multi-channel I2S audio interface |
| OPP | Operating performance point (frequency + required voltage level) |
| PD mapper | Tells remoteprocs which "protection domain" hosts which service |
| QMI / QRTR | Qualcomm's messaging protocol / its transport between processors |
| QUP / GENI | Qualcomm's serial engines (I2C, SPI, UART) |
| RPM / rpmpd | Resource power manager / its power-domain driver for voltage levels |
| rmtfs | Linux service that serves the modem's EFS storage |
| TCPC / TCPM | USB Type-C port controller chip / Linux's Type-C and PD state machine on top of it |
| PD / PDO | USB Power Delivery / a power offer (voltage + current) in a PD negotiation |
| BC1.2 | Older charger detection over the USB data lines |
| LOC | The modem's QMI location (GNSS) service |
| XTRA | Qualcomm's predicted satellite orbit data, which speeds up the first GPS fix |
| TLMM | Main SoC pin controller |
| UCM | ALSA Use Case Manager: config telling the sound server how to use a sound card |
| VDDCX | Main digital logic rail of the SoC |
| Zap shader | Signed GPU firmware that switches the GPU out of secure mode |
