#!/usr/bin/env python3
"""Builds the NPU packs of the lean AI Browser build (-Ppacks=true): one zip per Hexagon HTP version.

Each pack = the Qualcomm HTP libraries for that version from the qnn-runtime AAR (the same files the normal APK carries
for V68 / V79) under lib/, plus the x4v3 video models under model/ (chip-independent ONNX; the NPU-compiled copy is
made per chip on the phone, as today). Also writes packs.txt ("htp size sha256 file" per line), which the app build
embeds (-PpacksList=packs.txt) so the app only accepts these exact files.

Zips are reproducible: sorted entries, fixed timestamps, deflate level 9.

usage: build_packs.py --aar qnn-runtime-2.52.0.aar [--models android/app/src/main/assets/model] --out DIR [--htp 68,69,73,75,79]
"""
import argparse
import hashlib
import os
import sys
import zipfile

LIBS = ["libQnnSystem.so", "libQnnHtpPrepare.so", "libQnnHtpV{v}Stub.so", "libQnnHtp.so", "libQnnHtpV{v}Skel.so"]  # = PackCatalog.libsFor
MODEL_PREFIX = "realesr-x4v3-"  # the video models; realesr-general-x4v3.onnx (page engine) stays in the APK
STAMP = (1980, 1, 1, 0, 0, 0)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--aar", required=True)
    ap.add_argument("--models", default="")
    ap.add_argument("--out", required=True)
    ap.add_argument("--htp", default="68,69,73,75,79")
    ap.add_argument("--name", default="aib-npu-pack-v{v}.zip")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    models = sorted(f for f in os.listdir(a.models) if f.startswith(MODEL_PREFIX) and f.endswith(".onnx")) if a.models and os.path.isdir(a.models) else []
    if not models:
        print("warning: no video models found, packs carry the libraries only", file=sys.stderr)
    lines = []
    with zipfile.ZipFile(a.aar) as aar:
        names = set(aar.namelist())
        for v in [int(x) for x in a.htp.split(",") if x.strip()]:
            out = os.path.join(a.out, a.name.format(v=v))
            with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
                for lib in sorted(l.format(v=v) for l in LIBS):
                    src = "jni/arm64-v8a/" + lib
                    if src not in names:
                        sys.exit(f"{lib} missing in {a.aar}")
                    zi = zipfile.ZipInfo("lib/" + lib, STAMP); zi.compress_type = zipfile.ZIP_DEFLATED; zi.external_attr = 0o644 << 16
                    z.writestr(zi, aar.read(src), compresslevel=9)
                for m in models:
                    zi = zipfile.ZipInfo("model/" + m, STAMP); zi.compress_type = zipfile.ZIP_DEFLATED; zi.external_attr = 0o644 << 16
                    with open(os.path.join(a.models, m), "rb") as f:
                        z.writestr(zi, f.read(), compresslevel=9)
            size = os.path.getsize(out)
            lines.append(f"{v} {size} {sha256(out)} {os.path.basename(out)}")
            print(f"V{v}: {size} bytes ({size / 1048576:.1f} MB), {len(models)} models")
    with open(os.path.join(a.out, "packs.txt"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print(open(os.path.join(a.out, "packs.txt")).read())


if __name__ == "__main__":
    main()
