#!/usr/bin/env python3
"""
ONNX Runtime's Java classes after R8. Its native code (libonnxruntime4j_jni.so) finds classes, fields and methods by name, so one
that R8 renamed or removed fails only when a model is opened, on a phone with an NPU: no emulator can show it (the QNN AAR has no
x86_64 libraries). Every class, field and method of the AAR must be in the release APK's dex under its own name and type.

Usage: release_dex.py <release apk> <onnxruntime aar>      (dexdump from ANDROID_HOME's build-tools, javap from the JDK)
"""
import glob
import io
import os
import re
import subprocess
import sys
import tempfile
import zipfile


def aar_members(aar):
    """{class descriptor: {(name, type), ...}} of the AAR's classes.jar"""
    with zipfile.ZipFile(aar) as z:
        jar = z.read("classes.jar")
    names = [n[:-6].replace("/", ".") for n in zipfile.ZipFile(io.BytesIO(jar)).namelist() if n.endswith(".class")]
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "classes.jar")
        with open(path, "wb") as f:
            f.write(jar)
        text = subprocess.run(["javap", "-p", "-s", "-cp", path, *names], check=True, stdout=subprocess.PIPE, text=True).stdout
    found, cls, member = {}, None, None
    for line in text.splitlines():
        head = re.match(r"(?:\S.*? )?(?:class|interface) ([\w.$]+).*\{$", line)
        if head:
            cls = "L" + head[1].replace(".", "/") + ";"
            found[cls] = set()
        elif line.startswith("    descriptor: "):
            found[cls].add((member, line.split(": ", 1)[1]))
        elif line.startswith("  ") and line.endswith(";"):
            name = re.sub(r"\(.*", "", line.rstrip(";")).split()[-1]
            member = "<clinit>" if line.strip() == "static {};" else "<init>" if cls == "L" + name.replace(".", "/") + ";" else name
    if len(found) != len(names):
        raise SystemExit(f"javap described {len(found)} classes of {len(names)}")
    return found


def dex_members(apk):
    """the same of every dex file of the APK"""
    tools = glob.glob(os.path.join(os.environ["ANDROID_HOME"], "build-tools", "*", "dexdump"))
    tool = max(tools, key=lambda p: [int(x) for x in re.findall(r"\d+", p.split(os.sep)[-2])])
    text = subprocess.run([tool, "-n", apk], check=True, stdout=subprocess.PIPE, text=True, errors="replace").stdout
    found, cls, member = {}, None, None
    for line in text.splitlines():
        m = re.match(r"\s+(Class descriptor|name|type)\s+: '(.*)'$", line)
        if not m:
            continue
        if m[1] == "Class descriptor":
            cls = m[2]
            found[cls] = set()
        elif m[1] == "name":
            member = m[2]
        else:
            found[cls].add((member, m[2]))
    return found


def main():
    want, have = aar_members(sys.argv[2]), dex_members(sys.argv[1])
    lost = []
    for cls, members in sorted(want.items()):
        if cls not in have:
            lost.append(f"class {cls}")
        else:
            lost += [f"{cls} {name} {kind}" for name, kind in sorted(members - have[cls])]
    total = sum(map(len, want.values()))
    print(f"{os.path.basename(sys.argv[2])}: {len(want)} classes, {total} fields and methods; in the release dex: {len(have)} classes; lost by R8: {len(lost)}")
    for x in lost[:40]:
        print(f"  lost: {x}")
    if lost or not total:
        print("::error::R8 renamed or removed parts of ONNX Runtime that its native code finds by name (android/media-engine/consumer-rules.pro)")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
