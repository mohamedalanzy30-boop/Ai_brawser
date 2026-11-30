"""Empirical bias correction of the last conv (step 2, no training, architecture unchanged).

Each of the 48 channels of the last conv feeds one (colour, position-in-4x4) slot after PixelShuffle(4). Weight/activation
rounding adds a per-channel mean error -> a fixed 4x4 pattern on flat areas. Measure the mean error per slot between the
float and quantized model on the flattest calibration crops, add it to the float bias of the last conv, then re-quantize.

  bias_correct.py float64.onnx quant64.onnx calib.rgb[:WxH] float.onnx:out.onnx [more float.onnx:out.onnx]
writes corrected float models (same graph, new last-conv bias) that are then quantized with quantize.py.
"""
import sys
import numpy as np
import onnx
import onnxruntime as ort
from onnx import numpy_helper

f64, q64, frames_arg = sys.argv[1:4]
pairs = sys.argv[4:]
path, _, wh = frames_arg.partition(':')
CW, CH = (int(v) for v in (wh or '640x360').split('x'))
raw = np.fromfile(path, np.uint8)
fr = raw[: raw.size // (CW * CH * 3) * CW * CH * 3].reshape(-1, CH, CW, 3)

sf, sq = (ort.InferenceSession(p, providers=['CPUExecutionProvider']) for p in (f64, q64))
nf, nq = sf.get_inputs()[0].name, sq.get_inputs()[0].name
rng = np.random.default_rng(0)
# The pattern shows on flat areas, and the per-slot error there differs from the error on texture (measured: correcting with
# the mean over all Big Buck Bunny crops did nothing, 1.89 -> 1.97). So measure it on the flattest crops of the frames.
cands = []
for fi, f in enumerate(fr):
    L = f.astype(np.float32) @ np.array([0.299, 0.587, 0.114], np.float32)
    for _ in range(200):
        y, x = int(rng.integers(0, CH - 64)), int(rng.integers(0, CW - 64))
        cands.append((float(L[y:y + 64, x:x + 64].std()), fi, y, x))
cands.sort()
flat = [c for c in cands if c[0] <= 4.0]
if len(flat) < 40:
    flat = cands[:40]
flat = flat[:300]
print(f'bias correction on {len(flat)} flat crops (luma std <= {flat[-1][0]:.1f} grey levels)')
acc = np.zeros((3, 4, 4)); cnt = 0
for _, fi, y, x in flat:
    inp = (fr[fi][y:y + 64, x:x + 64].astype(np.float32) / 255).transpose(2, 0, 1)[None].copy()
    d = (sf.run(None, {nf: inp})[0] - sq.run(None, {nq: inp})[0])[0, :, 16:-16, 16:-16]  # C x 224 x 224
    acc += d.reshape(3, 56, 4, 56, 4).mean(axis=(1, 3)); cnt += 1
delta = (acc / cnt).reshape(48)  # PixelShuffle: channel c*16 + i*4 + j -> colour c, row i, col j
print('per-slot mean error (x255): min %.2f max %.2f' % (delta.min() * 255, delta.max() * 255))
for pr in pairs:
    src, dst = pr.split(':')
    m = onnx.load(src)
    last = [n for n in m.graph.node if n.op_type == 'Conv'][-1]
    init = {i.name: i for i in m.graph.initializer}
    b = init[last.input[2]]
    nb = numpy_helper.to_array(b) + delta.astype(np.float32)
    b.CopyFrom(numpy_helper.from_array(nb, b.name))
    onnx.save(m, dst)
    print('wrote', dst)
