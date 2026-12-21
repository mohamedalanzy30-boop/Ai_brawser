#!/usr/bin/env python3
"""Tests of build_packs.py on stand-in files (no Qualcomm AAR, no real models): python3 tools/packs/test_build_packs.py"""
import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "build_packs.py")
LIBS = ["libQnnSystem.so", "libQnnHtpPrepare.so", "libQnnHtpV{v}Stub.so", "libQnnHtp.so", "libQnnHtpV{v}Skel.so"]


def run(*args):
    return subprocess.run([sys.executable, TOOL, *args], capture_output=True, text=True)


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def packs_txt(d):
    return [l.split() for l in open(os.path.join(d, "packs.txt")).read().splitlines() if l.strip()]


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


class BuildPacks(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp()
        self.aar = os.path.join(self.t, "qnn.aar")
        with zipfile.ZipFile(self.aar, "w") as z:
            for v in (68, 79):
                for l in LIBS:
                    z.writestr("jni/arm64-v8a/" + l.format(v=v), b"lib " + l.format(v=v).encode())
        self.models = os.path.join(self.t, "assets")
        write(os.path.join(self.models, "realesr-x4v3-640x360-w8a8qat.onnx"), b"x4v3 360p")
        write(os.path.join(self.models, "realesr-general-x4v3.onnx"), b"not an NPU video model: never packed")
        self.extra = os.path.join(self.t, "students")
        write(os.path.join(self.extra, "lite-854x480-a8w8qat.onnx"), b"lite 480p")
        write(os.path.join(self.extra, "unshuf720-1280x720-a8w8qat.onnx"), b"unshuf720")

    def test_full_packs_carry_libraries_x4v3_and_students(self):
        out = os.path.join(self.t, "out")
        r = run("--aar", self.aar, "--models", self.models, "--extra", self.extra, "--out", out, "--htp", "68,79")
        self.assertEqual(r.returncode, 0, r.stderr)
        lines = packs_txt(out)
        self.assertEqual([l[0] for l in lines], ["68", "79"])
        for v, size, digest, name in lines:
            p = os.path.join(out, name)
            self.assertEqual(int(size), os.path.getsize(p)); self.assertEqual(digest, sha(p))
            names = zipfile.ZipFile(p).namelist()
            self.assertEqual(sorted(n for n in names if n.startswith("lib/")), sorted("lib/" + l.format(v=v) for l in LIBS))
            self.assertEqual(sorted(n for n in names if n.startswith("model/")),
                             ["model/lite-854x480-a8w8qat.onnx", "model/realesr-x4v3-640x360-w8a8qat.onnx", "model/unshuf720-1280x720-a8w8qat.onnx"])

    def test_model_pack_is_one_reproducible_file_for_every_htp(self):
        a, b = os.path.join(self.t, "a"), os.path.join(self.t, "b")
        for d in (a, b):
            r = run("--models-only", "--extra", self.extra, "--out", d, "--htp", "68,69,73,75,79")
            self.assertEqual(r.returncode, 0, r.stderr)
        la, lb = packs_txt(a), packs_txt(b)
        self.assertEqual(la, lb)  # the same students make the same file: same name, size and SHA-256
        self.assertEqual([l[0] for l in la], ["68", "69", "73", "75", "79"])
        self.assertEqual(len({tuple(l[1:]) for l in la}), 1)
        size, digest, name = la[0][1:]
        self.assertEqual(name, f"aib-npu-models-{digest[:12]}.zip")
        p = os.path.join(a, name)
        self.assertEqual(digest, sha(p)); self.assertEqual(int(size), os.path.getsize(p))
        z = zipfile.ZipFile(p)
        self.assertEqual(z.namelist(), ["model/lite-854x480-a8w8qat.onnx", "model/unshuf720-1280x720-a8w8qat.onnx"])  # no lib/, no x4v3
        self.assertEqual(z.read("model/lite-854x480-a8w8qat.onnx"), b"lite 480p")
        self.assertEqual(sorted(os.listdir(a)), sorted([name, "packs.txt"]))  # no temporary file left
        # another student list makes another file
        write(os.path.join(self.extra, "lite-960x540-a8w8qat.onnx"), b"lite 540p")
        c = os.path.join(self.t, "c")
        self.assertEqual(run("--models-only", "--extra", self.extra, "--out", c).returncode, 0)
        self.assertNotEqual(packs_txt(c)[0][3], name)

    def test_refusals(self):
        out = os.path.join(self.t, "out")
        self.assertNotEqual(run("--models-only", "--out", out).returncode, 0)  # nothing to pack
        self.assertNotEqual(run("--models", self.models, "--out", out).returncode, 0)  # full packs need the AAR
        write(os.path.join(self.extra, "realesr-x4v3-640x360-w8a8qat.onnx"), b"another x4v3")
        r = run("--aar", self.aar, "--models", self.models, "--extra", self.extra, "--out", out, "--htp", "79")
        self.assertNotEqual(r.returncode, 0)  # the same file name twice would be one entry hiding the other
        self.assertIn("repeats", r.stderr)


if __name__ == "__main__":
    unittest.main()
