"""The films of PlayerFeaturesTest (ffmpeg 6+; run: python3 make_films.py), 8 s of grey 640x360.
pgs-film.mkv: one picture subtitle (PGS, as Blu-ray rips carry them), a solid white box of 600x100 at (660, 880) on a 1920x1080
plane from the start to 6.5 s. ac3-film.mp4: sound in AC-3 only, which the test phone cannot decode."""
import os
import struct
import subprocess
import tempfile

W, H, X, Y, BW, BH = 1920, 1080, 660, 880, 600, 100


def seg(ms, kind, data=b""):
    return b"PG" + struct.pack(">IIBH", ms * 90, 0, kind, len(data)) + data


def composition(number, start, objects):  # 0x16
    d = struct.pack(">HHBHBBBB", W, H, 0x10, number, 0x80 if start else 0, 0, 0, len(objects))
    return d + b"".join(struct.pack(">HBBHH", 0, 0, 0, x, y) for x, y in objects)


window = struct.pack(">BBHHHH", 1, 0, X, Y, BW, BH)  # 0x17
palette = struct.pack(">BB", 0, 0) + bytes([1, 235, 128, 128, 255])  # 0x14: colour 1 = opaque white (Y, Cr, Cb, alpha)
runs = bytes([0, 0xC0 | (BW >> 8), BW & 0xFF, 1, 0, 0]) * BH  # BW pixels of colour 1, end of line
picture = struct.pack(">HBB", 0, 0, 0xC0) + struct.pack(">I", len(runs) + 4)[1:] + struct.pack(">HH", BW, BH) + runs  # 0x15
sup = seg(500, 0x16, composition(0, True, [(X, Y)])) + seg(500, 0x17, window) + seg(500, 0x14, palette) + seg(500, 0x15, picture) + seg(500, 0x80)
sup += seg(7000, 0x16, composition(1, False, [])) + seg(7000, 0x17, window) + seg(7000, 0x80)

res = os.path.join(os.path.dirname(os.path.abspath(__file__)), "src/test/resources")
ffmpeg = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=0x203040:s=640x360:r=10:d=8"]
video = ["-c:v", "libx264", "-preset", "veryslow", "-tune", "stillimage", "-pix_fmt", "yuv420p", "-g", "20", "-fflags", "+bitexact"]
with tempfile.TemporaryDirectory() as tmp:
    path = os.path.join(tmp, "box.sup")
    with open(path, "wb") as f:
        f.write(sup)
    subprocess.run(ffmpeg + ["-i", path, "-map", "0:v", "-map", "1:s", *video, "-c:s", "copy", "-metadata:s:s:0", "language=ara",
                             os.path.join(res, "pgs-film.mkv")], check=True)
subprocess.run(ffmpeg + ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-shortest", *video, "-c:a", "ac3", "-b:a", "32k",
                         os.path.join(res, "ac3-film.mp4")], check=True)
