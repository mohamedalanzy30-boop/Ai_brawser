"""AdaRound (Nagel et al. 2020) for the int8 per-channel weights of x4v3 — step 2, no training of the network, architecture unchanged.

Why: on the HTP (simulator and phone) the 4x4 pattern comes from 8-bit weight rounding, not from activations:
A16W8 1.95, A16W16 0.24, W8A8 2.03 (htp_eval.py, 2026-11-30). AdaRound picks round-up / round-down per weight so each layer's
output matches the float layer, instead of rounding every weight to the nearest grid point.

  python adaround.py float64.onnx calib.rgb[:WxH] float.onnx:out.onnx [more float.onnx:out.onnx ...]

Writes copies of the float models whose conv weights already sit exactly on the int8 grid ORT will use
(per-channel symmetric, scale = max|w| / 127, the max element maps to +-127 so the scale is unchanged).
Quantize them as usual with quantize.py: ORT then reproduces exactly these integers.
"""
import sys
import numpy as np
import onnx
import torch
import torch.nn.functional as F
from onnx import numpy_helper

torch.manual_seed(0)
torch.set_num_threads(4)
f64, frames_arg = sys.argv[1], sys.argv[2]
pairs = sys.argv[3:]
ITERS = int(__import__('os').environ.get('ADAROUND_ITERS', '1500'))
# Optional: a QDQ model (e.g. W8A8 MinMax from quantize.py) whose activation encodings are applied in the loop, so the rounding is
# chosen for the 8-bit activations the NPU really uses (with float activations AdaRound fixed A16W8, 1.95 -> 0.57, not W8A8).
ACT_QDQ = __import__('os').environ.get('ADAROUND_ACT_QDQ', '')

m = onnx.load(f64)
init = {i.name: numpy_helper.to_array(i) for i in m.graph.initializer}
convs = [n for n in m.graph.node if n.op_type == 'Conv']
prelu_of = {n.input[0]: n for n in m.graph.node if n.op_type == 'PRelu'}
layers = []
names = []
for c in convs:
    w = torch.tensor(init[c.input[1]]); b = torch.tensor(init[c.input[2]])
    p = prelu_of.get(c.output[0])
    slope = torch.tensor(init[p.input[1]]).reshape(1, -1, 1, 1) if p is not None else None
    layers.append((c.input[1], w, b, slope))
    names.append((c.input[0], c.output[0], p.output[0] if p is not None else None))
print('convs', len(layers), 'prelu', sum(1 for l in layers if l[3] is not None))

# calibration: 64x64 crops, half of them the flattest (the pattern lives on flat areas), half random
path, _, wh = frames_arg.partition(':')
CW, CH = (int(v) for v in (wh or '640x360').split('x'))
raw = np.fromfile(path, np.uint8)
fr = raw[: raw.size // (CW * CH * 3) * CW * CH * 3].reshape(-1, CH, CW, 3)
rng = np.random.default_rng(0)
cands = []
for fi, f in enumerate(fr):
    L = f.astype(np.float32) @ np.array([0.299, 0.587, 0.114], np.float32)
    for _ in range(100):
        y, x = int(rng.integers(0, CH - 64)), int(rng.integers(0, CW - 64))
        cands.append((float(L[y:y + 64, x:x + 64].std()), fi, y, x))
cands.sort()
pick = cands[:96] + [cands[i] for i in rng.choice(len(cands), 96, replace=False)]
X0 = torch.tensor(np.stack([fr[fi][y:y + 64, x:x + 64] for _, fi, y, x in pick]).astype(np.float32) / 255).permute(0, 3, 1, 2).contiguous()
print('calibration crops', X0.shape[0])


enc = {}
if ACT_QDQ:
    qm = onnx.load(ACT_QDQ)
    qi = {i.name: numpy_helper.to_array(i) for i in qm.graph.initializer}
    for n in qm.graph.node:
        if n.op_type == 'QuantizeLinear' and n.input[1] in qi:
            zp = qi[n.input[2]]
            hi = 65535 if zp.dtype == np.uint16 else 255
            enc[n.input[0]] = (float(qi[n.input[1]]), float(zp), hi)
    print('activation encodings from', ACT_QDQ, len(enc))


def fq(x, name):
    e = enc.get(name)
    if e is None:
        return x
    s, z, hi = e
    q = torch.clamp(x / s + z, 0, hi)
    q = q + (torch.round(q) - q).detach()  # straight-through
    return (q - z) * s


def act(y, slope):
    return y if slope is None else torch.where(y >= 0, y, y * slope)


def grid(w):
    s = w.abs().amax(dim=(1, 2, 3), keepdim=True) / 127.0
    return s


def qforward(x, w, b, slope, nm):
    y = fq(F.conv2d(x, w, b, padding=1), nm[1])
    if slope is not None:
        y = fq(act(y, slope), nm[2])
    return y


def rect_sigmoid(v):
    return torch.clamp(torch.sigmoid(v) * 1.2 - 0.1, 0, 1)


xf = X0.clone(); xq = fq(X0.clone(), names[0][0])
new_w = {}
nearest_err = []; ada_err = []
for li, (wname, w, b, slope) in enumerate(layers):
    with torch.no_grad():
        target = act(F.conv2d(xf, w, b, padding=1), slope)
    s = grid(w)
    wf = torch.floor(w / s)
    rest = w / s - wf
    v = torch.nn.Parameter(-torch.log((1.2 / (rest.clamp(0.01, 0.99) + 0.1)) - 1))  # rect_sigmoid(v) == rest at start
    opt = torch.optim.Adam([v], lr=1e-2)
    for it in range(ITERS):
        idx = torch.randint(0, xq.shape[0], (32,))
        h = rect_sigmoid(v)
        wq = s * torch.clamp(wf + h, -127, 127)
        out = qforward(xq[idx], wq, b, slope, names[li])
        rec = F.mse_loss(out, target[idx])
        beta = 20 - (20 - 2) * max(0.0, (it - 0.2 * ITERS) / (0.8 * ITERS))
        reg = (1 - (2 * h - 1).abs().pow(beta)).sum() if it >= 0.2 * ITERS else torch.zeros(())
        loss = rec + 1e-4 * reg
        opt.zero_grad(); loss.backward(); opt.step()
    with torch.no_grad():
        q = torch.clamp(wf + (rect_sigmoid(v) >= 0.5).float(), -127, 127)
        q_near = torch.clamp(torch.round(w / s), -127, 127)
        wq = s * q
        o_ada = qforward(xq, wq, b, slope, names[li])
        o_near = qforward(xq, s * q_near, b, slope, names[li])
        nearest_err.append(F.mse_loss(o_near, target).item()); ada_err.append(F.mse_loss(o_ada, target).item())
        flips = (q != q_near).float().mean().item()
        print(f'layer {li:2d}: output MSE nearest {nearest_err[-1]:.3e} -> adaround {ada_err[-1]:.3e}  ({flips*100:.1f}% weights flipped)', flush=True)
        new_w[wname] = wq.numpy().astype(np.float32)
        xf = target
        xq = o_ada

for pr in pairs:
    src, dst = pr.split(':')
    mm = onnx.load(src)
    for t in mm.graph.initializer:
        if t.name in new_w:
            t.CopyFrom(numpy_helper.from_array(new_w[t.name], t.name))
    onnx.save(mm, dst)
    print('wrote', dst)
