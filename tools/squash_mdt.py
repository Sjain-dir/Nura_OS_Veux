#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Rebuild a single .mbn from split Qualcomm firmware (.mdt + .bNN).

Android ships remote processor firmware as name.mdt (ELF headers) plus one
name.bNN file per program segment; Linux loads a single .mbn. Segment i
lives in name.bNN (NN = i) and goes at its p_offset in the output.

    squash_mdt.py path/to/modem.mdt modem.mbn
"""
import os
import struct
import sys


def squash(mdt_path):
    mdt = open(mdt_path, "rb").read()
    if mdt[:4] != b"\x7fELF":
        raise ValueError(f"{mdt_path}: not an ELF file")
    is64 = mdt[4] == 2

    if is64:
        e_phoff, = struct.unpack_from("<Q", mdt, 0x20)
        e_phentsize, e_phnum = struct.unpack_from("<HH", mdt, 0x36)
    else:
        e_phoff, = struct.unpack_from("<I", mdt, 0x1C)
        e_phentsize, e_phnum = struct.unpack_from("<HH", mdt, 0x2A)

    segs = []
    for i in range(e_phnum):
        off = e_phoff + i * e_phentsize
        if is64:
            _, _, p_offset, _, _, p_filesz = struct.unpack_from("<IIQQQQ", mdt, off)
        else:
            _, p_offset, _, _, p_filesz = struct.unpack_from("<IIIII", mdt, off)
        segs.append((i, p_offset, p_filesz))

    size = max(o + s for _, o, s in segs)
    out = bytearray(size)
    out[:min(len(mdt), size)] = mdt[:size]
    base = mdt_path[:-4]
    for i, p_offset, p_filesz in segs:
        if p_filesz == 0:
            continue
        seg_file = f"{base}.b{i:02d}"
        if os.path.exists(seg_file):
            data = open(seg_file, "rb").read()
        elif p_offset + p_filesz <= len(mdt):
            data = mdt[p_offset:p_offset + p_filesz]
        else:
            raise FileNotFoundError(f"missing segment {seg_file}")
        out[p_offset:p_offset + len(data)] = data[:p_filesz]
    return bytes(out)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    data = squash(sys.argv[1])
    open(sys.argv[2], "wb").write(data)
    print(f"{sys.argv[2]}: {len(data)} bytes")
