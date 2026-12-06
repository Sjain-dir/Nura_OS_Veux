# Release checklist

What is done, what still needs the phone, and what the owner should review
before publishing. Delete this file once everything is ticked.

## Done in this repository

- [x] Fresh repository with no history; only an allow-list of files was copied in
- [x] No passwords, IP addresses of private machines, Wi-Fi names, serial numbers
      or IMEIs (checked with grep; see "Review" below to double-check)
- [x] No Xiaomi firmware, partition dumps, logs or boot images
- [x] Kernel change split into 9 described patches; verified to apply cleanly to
      `linux-7.4-rc4.tar.gz`
- [x] Goodix GTX8 patches credited to their author; others carry an
      `Assisted-by:` trailer
- [x] Patched rmtfs packaged (`rmtfs-xiaomi-veux`), replacing a hand-built binary
      and a hand-made service override
- [x] Firmware extraction tool with model and panel checks
      (`squash_mdt.py` output verified byte-identical to the firmware in use)
- [x] Flash tool that only writes `boot_b`/`vendor_boot_b`
- [x] User guide (INSTALL.md), build guide, porting notes without private details
- [x] GPU clock polling tweak (16 ms) moved into the device package
- [x] Redmi models removed from the device tree and panel driver comments
- [x] Kernel patches, device tree, config and audio profile match kernel r18 /
      device r10, the build tested on the phone (the config is the one built
      into that kernel)
- [x] Headphone work (r19/r20) left out: it broke the sound card. Notes are in
      PORTING-NOTES.md, section 15.5
- [x] Every block in `kernel/sm6375.config` has a comment; options that no longer
      exist in 7.4 (`ANDROID_BINDER_IPC`, `ANDROID_BINDERFS`) removed

## Needs the phone (not done yet)

- [ ] **Touch GPI jam** (README, known issues): find the cause, or keep it
      documented.
- [ ] **Bring-up boot parameters**: test booting without `clk_ignore_unused`,
      `pd_ignore_unused`, `regulator_ignore_unused` and `msm.separate_gpu_kms=1`
      (`device-xiaomi-veux/kernel-cmdline.conf`); remove whichever aren't needed.
- [x] **Build all three packages from this repository** with pmbootstrap: built
      from a clean pmaports checkout plus only these files, checksums verified by
      abuild, `pmbootstrap kconfig check` passed (2026-12-05).
- [x] **Run `tools/extract-firmware.py`** against Android (2026-12-06): model and
      panel detected; the five main firmware files are byte-identical to the
      ones in use.
- [x] **Fresh install test** (2026-12-06): an image built only from this
      repository, written to a card, installed by following INSTALL.md steps 1–5.
      GNOME, GPU, Wi-Fi, Bluetooth, speakers, modem and the GPS bridge all came
      up. Fixes it led to:
  - the device package now depends on `firmware-qcom-adreno-a630-sqe`,
    `linux-firmware-ath10k` and `linux-firmware-qca` (GPU, Wi-Fi and Bluetooth
    were dead without them)
  - INSTALL.md: macOS needs Full Disk Access to write the card with `dd`
  - `flash-veux.sh` looks for the phone twice; it once missed it for a moment
  - `extract-firmware.py`'s last message pointed to a step name that doesn't
    exist
- [ ] **Slot `_b` fallback**: find a way to mark the boot successful (needs UFS),
      or keep it documented as a known issue.
- [ ] **DSI PLL warnings at boot**: investigate, or keep documented.

## Later

- [ ] Headphone jack, earpiece and microphones (WCD937x, PORTING-NOTES.md 15.5).
- [ ] Move to a stable kernel (7.4 final or Nura's current kernel version).
- [x] Prebuilt images for a GitHub release (without firmware), with checksums:
      v0.1-preview built 2026-12-06 from this repository (login `user` / `147147`).
      Not booted itself; it is the same build as the tested fresh install apart
      from the password.
- [ ] Maybe: send the kernel patches upstream (see "Upstreaming candidates" in
      the porting notes). Read the Linux kernel's current rules for AI-assisted
      patches first; every patch here carries an `Assisted-by:` trailer.
- Not possible: Nura's pmaports and wiki. Nura's AI policy doesn't accept
  contributions made with generative AI, so this port stays an unofficial,
  separate project. Don't promote it in Nura's channels either.

## Review before pushing

- [x] Maintainer and patch author set to Saksham Jain <saksham.jain.code@gmail.com>
      in the three APKBUILDs and the patch headers (0001–0002 stay Aelin Reidel's).
- [x] Copyright line in `LICENSE` set.
- [ ] Read AI-ASSISTED.md and adjust the description of who did what.
- [ ] `grep -rniE "password|192\.168|ssh |serialno" .` from the repository
      root should print nothing unexpected (your own @gmail address is now
      intentionally in the APKBUILDs and patches).
