#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Copy the firmware and modem EFS that Nura needs from your own POCO X4 Pro 5G.

Run this while the phone is still on Android, with USB debugging on and root
(Magisk), or from a custom recovery with an adb root shell.

    python3 extract-firmware.py            # writes veux-firmware.tar.gz
    python3 extract-firmware.py -o my.tar.gz

The result contains Xiaomi's signed firmware and copies of YOUR modem
partitions (IMEI, RF calibration). It is for your phone only: never share it.

Nothing on the phone is modified. Everything is read with `cat`/`dd`.
"""
import argparse
import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from squash_mdt import squash  # noqa: E402

SUPPORTED_PANEL = "k6s_38_0c_0a"
FW_DIR = "usr/lib/firmware/qcom/sm6375/Xiaomi/veux"
EFS_DIR = "var/lib/rmtfs"

# Split firmware (name.mdt + name.bNN) to reassemble into one .mbn
SPLIT = {
    "modem": "/vendor/firmware_mnt/image/modem",
    "adsp": "/vendor/firmware_mnt/image/adsp",
    "cdsp": "/vendor/firmware_mnt/image/cdsp",
    "a615_zap": "/vendor/firmware/a615_zap",
}
# Single files: phone path -> installed name
SINGLE = {
    "/vendor/firmware_mnt/image/wlanmdsp.mbn": "wlanmdsp.mbn",
    "/vendor/firmware/aw882xx_pid_2113_acf.bin": "aw88261_acf.bin",
}
# Dynamically loaded modem modules (served by tqftpserv)
MODEM_PR_SO = "/vendor/firmware_mnt/image/modem_pr/so"
# Modem EFS partitions -> rmtfs file names
EFS = {
    "modemst1": "modem_fs1",
    "modemst2": "modem_fs2",
    "fsc": "modem_fsc",
    "fsg": "modem_fsg",
}


def die(msg):
    sys.exit(f"\nERROR: {msg}")


class Phone:
    def __init__(self):
        if not shutil.which("adb"):
            die("adb not found. Install Android platform-tools first.")
        devices = [l for l in self.adb("devices").splitlines()[1:] if l.strip()]
        if len(devices) != 1 or not devices[0].endswith("device"):
            die("connect exactly one phone with USB debugging allowed "
                f"(adb devices shows: {devices or 'nothing'})")
        if self.adb("shell", "id -u").strip() == "0":
            self.prefix = ""          # recovery, or adbd running as root
        elif self.adb("shell", "su -c 'id -u'", check=False).strip() == "0":
            self.prefix = "su -c "
        else:
            die("root is needed to read the modem partitions and firmware.\n"
                "Use Magisk (approve the shell root prompt on the phone) or a\n"
                "custom recovery such as OrangeFox with adb enabled.")

    @staticmethod
    def adb(*args, check=True, binary=False):
        r = subprocess.run(["adb", *args], capture_output=True)
        if check and r.returncode:
            die(f"adb {' '.join(args)} failed: {r.stderr.decode(errors='replace')}")
        return r.stdout if binary else r.stdout.decode(errors="replace")

    def sh(self, cmd, check=True):
        return self.adb("shell", f"{self.prefix}'{cmd}'" if self.prefix else cmd,
                        check=check)

    def read(self, path):
        """Read a file or block device as bytes, unmangled (exec-out)."""
        cmd = f"{self.prefix}'cat {path}'" if self.prefix else f"cat {path}"
        data = self.adb("exec-out", cmd, binary=True)
        if not data:
            die(f"could not read {path} (missing, or not mounted in recovery?)")
        return data

    def exists(self, path):
        return self.sh(f"[ -e {path} ] && echo yes", check=False).strip() == "yes"


def check_device(phone):
    device = phone.sh("getprop ro.product.vendor.device", check=False).strip() \
        or phone.sh("getprop ro.product.device", check=False).strip()
    if device != "veux":
        die(f"this is not a veux device (ro.product.device = {device!r})")

    name = " ".join(phone.sh(f"getprop {p}", check=False).strip() for p in (
        "ro.product.vendor.marketname", "ro.product.marketname",
        "ro.product.vendor.model", "ro.product.model"))
    if "redmi" in name.lower():
        die(f"this looks like a Redmi model ({name.strip()}).\n"
            "This port is made and tested for the POCO X4 Pro 5G only.")
    print(f"Device:  veux ({name.strip() or 'model name not reported'})")

    cmdline = phone.sh("cat /proc/cmdline", check=False)
    m = re.search(r"msm_drm\.dsi_display0=(\S+)", cmdline)
    if not m:
        print("Panel:   could not be read. Continue only if you accept the risk\n"
              "         of a black screen (going back to Android still works).")
        if input("Continue? [y/N] ").strip().lower() != "y":
            sys.exit(1)
    elif SUPPORTED_PANEL not in m.group(1):
        die(f"your display panel is {m.group(1)}.\n"
            f"Only the {SUPPORTED_PANEL} panel is supported; with any other\n"
            "panel the screen stays black. Please open an issue with this line.")
    else:
        print(f"Panel:   {SUPPORTED_PANEL} (supported)")


def add(tar, name, data, mode=0o644):
    info = tarfile.TarInfo(name)
    info.size, info.mode, info.uid, info.gid = len(data), mode, 0, 0
    tar.addfile(info, io.BytesIO(data))


def add_dir(tar, name, mode=0o755):
    info = tarfile.TarInfo(name)
    info.type, info.mode, info.uid, info.gid = tarfile.DIRTYPE, mode, 0, 0
    tar.addfile(info)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-o", "--output", default="veux-firmware.tar.gz")
    out = ap.parse_args().output

    phone = Phone()
    check_device(phone)
    manifest = []

    with tempfile.TemporaryDirectory() as tmp, tarfile.open(out, "w:gz") as tar:
        parts = FW_DIR.split("/")
        for i in range(1, len(parts) + 1):
            add_dir(tar, "/".join(parts[:i]))

        for name, base in SPLIT.items():
            mdt = phone.read(base + ".mdt")
            mdt_path = os.path.join(tmp, name + ".mdt")
            open(mdt_path, "wb").write(mdt)
            listing = phone.sh(f"ls {base}.b*", check=False).split()
            for seg in listing:
                seg = seg.strip()
                if re.search(r"\.b\d\d$", seg):
                    open(os.path.join(tmp, os.path.basename(seg)), "wb").write(phone.read(seg))
            data = squash(mdt_path)
            add(tar, f"{FW_DIR}/{name}.mbn", data)
            manifest.append((f"{name}.mbn", data))
            print(f"Firmware: {name}.mbn ({len(data)} bytes)")

        for path, name in SINGLE.items():
            data = phone.read(path)
            add(tar, f"{FW_DIR}/{name}", data)
            manifest.append((name, data))
            print(f"Firmware: {name} ({len(data)} bytes)")

        if phone.exists(MODEM_PR_SO):
            add_dir(tar, f"{FW_DIR}/modem_pr")
            add_dir(tar, f"{FW_DIR}/modem_pr/so")
            files = [f for f in phone.sh(f"ls {MODEM_PR_SO}").split() if f.endswith(".mbn")]
            for f in files:
                add(tar, f"{FW_DIR}/modem_pr/so/{f}", phone.read(f"{MODEM_PR_SO}/{f}"))
            print(f"Firmware: modem_pr/so ({len(files)} modules)")

        add_dir(tar, "var")
        add_dir(tar, "var/lib")
        add_dir(tar, EFS_DIR, 0o700)
        for part, name in EFS.items():
            data = phone.read(f"/dev/block/by-name/{part}")
            add(tar, f"{EFS_DIR}/{name}", data, 0o600)
            print(f"Modem EFS: {part} -> {name} ({len(data)} bytes)")

        version = re.search(rb"QC_IMAGE_VERSION_STRING=([\x20-\x7e]+)",
                            dict(manifest)["modem.mbn"])
        lines = [f"modem version: {version.group(1).decode() if version else 'unknown'}", ""]
        lines += [f"{hashlib.sha256(d).hexdigest()}  {n}" for n, d in manifest]
        add(tar, f"{FW_DIR}/SHA256SUMS", ("\n".join(lines) + "\n").encode())

    print(f"\nDone: {out}")
    print("It holds your phone's modem data (IMEI). Keep it private; never share it.")
    print("Next: INSTALL.md, step 3 (write the SD card).")


if __name__ == "__main__":
    main()
