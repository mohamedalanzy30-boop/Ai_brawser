#!/usr/bin/env python3
"""Builds the NPU packs of the lean AI Browser build (-Ppacks=true): one zip per Hexagon HTP version.

Each pack = the Qualcomm HTP libraries for that version from the qnn-runtime AAR (the files the normal APK carries for V68 / V79,
and the model compiler it does without) under lib/, plus the LSDIR video models under model/ (chip-independent ONNX; the
NPU-compiled copy is made per chip on the phone). Also writes packs.txt ("htp size sha256 file" per line), which the app build
embeds (-PpacksList=packs.txt) so the app only accepts these exact files.

Zips are reproducible: sorted entries, fixed timestamps, deflate level 9.

usage: build_packs.py --aar qnn-runtime-2.52.0.aar [--models tools/srq/models] [--extra DIR] --out DIR [--htp 68,69,73,75,79]
       build_packs.py --models-only --extra DIR --out DIR [--htp 68,69,73,75,79]

--models: the chip-independent ones in DIR; those compiled for one chip (-v68, -v79: the normal APK's) stay out.
--extra: more video models (every .onnx in DIR: the files of tools/packs/students.txt), added to each pack.
--models-only: the model pack of the NORMAL APK (plan 3.6), which carries the HTP libraries and the 640x360 model itself: one zip of the
  --extra models only (model/, no lib/), the same file for every HTP version, named after its content so an unchanged list makes the
  same file again. That APK has no model compiler: each model must be compiled for its chip (tools/srq/precompile.py), and is refused if not.
"""
import argparse
import hashlib
import os
import re
import sys
import zipfile

LIBS = ["libQnnSystem.so", "libQnnHtpPrepare.so", "libQnnHtpV{v}Stub.so", "libQnnHtp.so", "libQnnHtpV{v}Skel.so"]  # = PackCatalog.libsFor
MODEL_PREFIX = "lsdir-"  # the NPU video models; any other file in the folder is not packed
FOR_ONE_CHIP = re.compile(r"-v\d+\.onnx$")  # the names precompile.py gives, SrPolicy.modelFiles looks for
STAMP = (1980, 1, 1, 0, 0, 0)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def add(z, name, path):
    """One entry, the same bytes for the same input: fixed timestamp and mode (reproducible zips)."""
    zi = zipfile.ZipInfo(name, STAMP); zi.compress_type = zipfile.ZIP_DEFLATED; zi.external_attr = 0o644 << 16
    with open(path, "rb") as f:
        z.writestr(zi, f.read(), compresslevel=9)


def models_only(src, names, htps, out_dir):
    """The normal APK's model pack: model/ only, one file for every HTP version, named after the first 12 hex digits of its SHA-256."""
    tmp = os.path.join(out_dir, "aib-npu-models.zip.tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for m in names:
            add(z, "model/" + m, os.path.join(src, m))
    digest = sha256(tmp)
    out = os.path.join(out_dir, f"aib-npu-models-{digest[:12]}.zip")
    os.replace(tmp, out)
    size = os.path.getsize(out)
    with open(os.path.join(out_dir, "packs.txt"), "w") as f:
        f.write("".join(f"{v} {size} {digest} {os.path.basename(out)}\n" for v in htps))
    print(f"model pack: {os.path.basename(out)}, {size} bytes ({size / 1048576:.1f} MB), {len(names)} models: {', '.join(names)}")
    print(open(os.path.join(out_dir, "packs.txt")).read())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--aar", default="")
    ap.add_argument("--models", default="")
    ap.add_argument("--extra", default="")
    ap.add_argument("--models-only", action="store_true")
    ap.add_argument("--out", required=True)
    ap.add_argument("--htp", default="68,69,73,75,79")
    ap.add_argument("--name", default="aib-npu-pack-v{v}.zip")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    htps = [int(x) for x in a.htp.split(",") if x.strip()]
    extra = sorted(f for f in os.listdir(a.extra) if f.endswith(".onnx")) if a.extra and os.path.isdir(a.extra) else []
    if a.models_only:
        if not extra:
            sys.exit("--models-only needs --extra with at least one .onnx")
        raw = [f for f in extra if not FOR_ONE_CHIP.search(f)]
        if raw:
            sys.exit(f"not compiled for a chip (tools/srq/precompile.py), the normal APK cannot open them: {raw}")
        models_only(a.extra, extra, htps, a.out)
        return
    if not a.aar:
        sys.exit("--aar is needed (except with --models-only)")
    models = sorted(f for f in os.listdir(a.models) if f.startswith(MODEL_PREFIX) and f.endswith(".onnx") and not FOR_ONE_CHIP.search(f)) if a.models and os.path.isdir(a.models) else []
    if not models:
        print("warning: no video models found, packs carry the libraries only", file=sys.stderr)
    clash = set(models) & set(extra)
    if clash:
        sys.exit(f"--extra repeats a model of --models: {sorted(clash)}")
    lines = []
    with zipfile.ZipFile(a.aar) as aar:
        names = set(aar.namelist())
        for v in htps:
            out = os.path.join(a.out, a.name.format(v=v))
            with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
                for lib in sorted(l.format(v=v) for l in LIBS):
                    src = "jni/arm64-v8a/" + lib
                    if src not in names:
                        sys.exit(f"{lib} missing in {a.aar}")
                    zi = zipfile.ZipInfo("lib/" + lib, STAMP); zi.compress_type = zipfile.ZIP_DEFLATED; zi.external_attr = 0o644 << 16
                    z.writestr(zi, aar.read(src), compresslevel=9)
                for d, m in sorted([(a.models, m) for m in models] + [(a.extra, m) for m in extra], key=lambda x: x[1]):
                    add(z, "model/" + m, os.path.join(d, m))
            size = os.path.getsize(out)
            lines.append(f"{v} {size} {sha256(out)} {os.path.basename(out)}")
            print(f"V{v}: {size} bytes ({size / 1048576:.1f} MB), {len(models) + len(extra)} models")
    with open(os.path.join(a.out, "packs.txt"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print(open(os.path.join(a.out, "packs.txt")).read())


if __name__ == "__main__":
    main()
