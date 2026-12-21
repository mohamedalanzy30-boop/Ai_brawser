#!/usr/bin/env python3
"""Fail when an APK file holds space that none of its entries uses.

Gradle packages an APK incrementally: building the lean APK (-Ppacks=true) over the normal one in the same build folder
removed the NPU libraries from the file but left their bytes behind, so the lean APK downloaded at 74.6 MB with 19.1 MB
of content (plan 6.4). The phone downloads the whole file, so the unused space is a real cost.

Usage: apk_slack.py <apk> [<apk> ...]   (exit 1 if any file has more than LIMIT bytes no entry uses)
"""
import struct
import sys
import zipfile

LIMIT = 1_000_000  # the APK signing block (certificates, a few KB) also sits outside the entries


def used_bytes(path):
    """Bytes taken by the local headers, entry data, central directory and end record."""
    with zipfile.ZipFile(path) as z, open(path, "rb") as f:
        used = 0
        for i in z.infolist():
            f.seek(i.header_offset)
            head = f.read(30)
            if head[:4] != b"PK\x03\x04":
                raise ValueError(f"{path}: no local header for {i.filename}")
            name_len, extra_len = struct.unpack("<HH", head[26:30])
            used += 30 + name_len + extra_len + i.compress_size
            if i.flag_bits & 0x08:  # data descriptor after the data
                used += 16
        f.seek(0, 2)
        size = f.tell()
        f.seek(max(0, size - 65_557))
        tail = f.read()
        end = tail.rfind(b"PK\x05\x06")
        if end < 0:
            raise ValueError(f"{path}: no end of central directory")
        cd_size, = struct.unpack("<I", tail[end + 12:end + 16])
        comment_len, = struct.unpack("<H", tail[end + 20:end + 22])
        used += cd_size + 22 + comment_len
        return size, used


def main(paths):
    status = 0
    for p in paths:
        size, used = used_bytes(p)
        slack = size - used
        print(f"{p}: {size} bytes, {used} used by entries, {slack} unused")
        if slack > LIMIT:
            print(f"::error::{p} has {slack / 1e6:.1f} MB that no entry uses: build it from a clean output folder")
            status = 1
    return status


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1:]))
