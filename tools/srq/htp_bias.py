"""Bias correction of the last conv measured on the HTP simulator (not on the CPU QDQ graph, whose 8-bit numerics differ:
W8A8 MinMax gave 3.0 on the CPU, 2.0 on the HTP simulator and 2.2 on the phone).

  <venv>/python htp_bias.py float64.onnx quant64.onnx calib.rgb[:WxH] OUT_DELTA.npy
Writes the per-slot (colour, 4x4 position) mean error, x 1/255 units, measured on the flattest 64x64 crops of the frames.
Then: python bias_apply.py ... (system python) adds it to the float models' last-conv bias before re-quantizing.
"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import htp_sim

f64, q64, frames_arg, out = sys.argv[1:5]
path, _, wh = frames_arg.partition(':')
CW, CH = (int(v) for v in (wh or '640x360').split('x'))
raw = np.fromfile(path, np.uint8)
fr = raw[: raw.size // (CW * CH * 3) * CW * CH * 3].reshape(-1, CH, CW, 3)
rng = np.random.default_rng(0)
cands = []
for fi, f in enumerate(fr):
    L = f.astype(np.float32) @ np.array([0.299, 0.587, 0.114], np.float32)
    for _ in range(200):
        y, x = int(rng.integers(0, CH - 64)), int(rng.integers(0, CW - 64))
        cands.append((float(L[y:y + 64, x:x + 64].std()), fi, y, x))
cands.sort()
flat = [c for c in cands if c[0] <= 4.0]
if len(flat) < 40: flat = cands[:40]
flat = flat[:300]
sf, sq = htp_sim.session(f64, htp=False), htp_sim.session(q64, htp=True)
acc = np.zeros((3, 4, 4))
for _, fi, y, x in flat:
    inp = fr[fi][y:y + 64, x:x + 64].astype(np.float32) / 255
    d = (htp_sim.run(sf, inp) - htp_sim.run(sq, inp))[0, :, 16:-16, 16:-16]
    acc += d.reshape(3, 56, 4, 56, 4).mean(axis=(1, 3))
delta = (acc / len(flat)).reshape(48)
np.save(out, delta)
print(f'{len(flat)} flat crops; per-slot error x255: min {delta.min()*255:.2f} max {delta.max()*255:.2f}')
