"""Step 4: quantization-aware fine-tuning by self-distillation, exported with the SAME encodings (no re-calibration).

Student = the float weights with fake-quant exactly where the QDQ model (quantize.py output) quantizes: per-channel int8 weights with
their fixed scales, every activation with its fixed scale / zero point. Teacher = the frozen float model.
Loss = L1(student, teacher) + PHASE_W * (spread of the 16 position means of (student - teacher) on flat crops).
Export = the QDQ model with only its integer weights / biases replaced: activation encodings untouched, so the NPU runs exactly
the numerics the student was trained with.

  python qat.py float64.onnx qdq64.onnx calib.rgb[:WxH] out_qdq64.onnx [qdq_video.onnx:out.onnx ...]
env: QAT_STEPS (2000), QAT_LR (5e-5), QAT_PHASE (3.0), QAT_FLAT (0.5 = share of flat synthetic crops per batch),
     QAT_CROP (128), QAT_BATCH (8)
"""
import os, sys
import numpy as np
import onnx
import torch
import torch.nn.functional as F
from onnx import numpy_helper

torch.manual_seed(0); torch.set_num_threads(4)
f64, qdq64, frames_arg, out64 = sys.argv[1:5]
extra = sys.argv[5:]
STEPS = int(os.environ.get('QAT_STEPS', '2000')); LR = float(os.environ.get('QAT_LR', '5e-5'))
PHASE_W = float(os.environ.get('QAT_PHASE', '3.0')); FLAT = float(os.environ.get('QAT_FLAT', '0.5'))
# The HTP fuses Conv+PReLU: the conv output before a PReLU is not requantized (checked 2026-11-30: with this the torch
# fake-quant reproduces the HTP simulator's amplitudes 1.75-1.94 vs 1.71-1.93; without it, ORT CPU's 2.1-3.0).
# HTP v68 (SD 888) does NOT fuse (matches ORT CPU). QAT_FUSE: 1 = v79 only, 0 = v68 only, both (default) = mean loss of the two.
FUSE_MODES = {'1': [True], '0': [False], 'both': [True, False]}[os.environ.get('QAT_FUSE', 'both')]
CROP = int(os.environ.get('QAT_CROP', '128')); BATCH = int(os.environ.get('QAT_BATCH', '8'))

fm = onnx.load(f64)
fi = {i.name: numpy_helper.to_array(i) for i in fm.graph.initializer}
convs = [n for n in fm.graph.node if n.op_type == 'Conv']
prelu_of = {n.input[0]: n for n in fm.graph.node if n.op_type == 'PRelu'}
qm = onnx.load(qdq64)
qi = {i.name: numpy_helper.to_array(i) for i in qm.graph.initializer}
enc = {}
for n in qm.graph.node:
    if n.op_type == 'QuantizeLinear' and n.input[1] in qi:
        zp = qi[n.input[2]]
        enc[n.input[0]] = (float(qi[n.input[1]]), float(zp), 65535.0 if zp.dtype == np.uint16 else 255.0)
in_name = fm.graph.input[0].name
d2s_out = [n.output[0] for n in fm.graph.node if n.op_type == 'DepthToSpace'][0]
out_name = fm.graph.output[0].name


def fq(x, name):
    e = enc.get(name)
    if e is None:
        return x
    s, z, hi = e
    q = torch.clamp(x / s + z, 0, hi)
    return (q + (torch.round(q) - q).detach() - z) * s


W, B, SL, WS, NM = [], [], [], [], []
for c in convs:
    W.append(torch.nn.Parameter(torch.tensor(fi[c.input[1]])))
    B.append(torch.nn.Parameter(torch.tensor(fi[c.input[2]])))
    p = prelu_of.get(c.output[0])
    SL.append(torch.tensor(fi[p.input[1]]).reshape(1, -1, 1, 1) if p is not None else None)
    WS.append(torch.tensor(qi[c.input[1] + '_scale']).reshape(-1, 1, 1, 1))
    NM.append((c.output[0], p.output[0] if p is not None else None))
W0 = [w.detach().clone() for w in W]; B0 = [b.detach().clone() for b in B]


def net(x, quant, fuse=True):
    up = F.interpolate(x, scale_factor=4, mode='nearest')
    h = fq(x, in_name) if quant else x
    for w, b, sl, ws, nm in zip(W if quant else W0, B if quant else B0, SL, WS, NM):
        if quant:
            q = torch.clamp(w / ws, -127, 127)
            w = (q + (torch.round(q) - q).detach()) * ws
        h = F.conv2d(h, w, b, padding=1)
        if quant and not (fuse and sl is not None): h = fq(h, nm[0])
        if sl is not None:
            h = torch.where(h >= 0, h, h * sl)
            if quant: h = fq(h, nm[1])
    h = F.pixel_shuffle(h, 4)
    if quant: h = fq(h, d2s_out)
    y = h + up
    return fq(y, out_name) if quant else y


# data: 128x128 crops of the frames (flips) + flat synthetic crops (random colour, gentle random gradient, noise sigma 2/255)
path, _, wh = frames_arg.partition(':')
CW, CH = (int(v) for v in (wh or '640x360').split('x'))
raw = np.fromfile(path, np.uint8)
fr = torch.tensor(raw[: raw.size // (CW * CH * 3) * CW * CH * 3].reshape(-1, CH, CW, 3)).permute(0, 3, 1, 2).float() / 255
g = torch.Generator().manual_seed(1)


def batch(n=BATCH, S=CROP):
    nf = int(round(n * FLAT)); out = []
    for _ in range(n - nf):
        k = torch.randint(0, fr.shape[0], (1,), generator=g).item()
        y = torch.randint(0, CH - S, (1,), generator=g).item(); x = torch.randint(0, CW - S, (1,), generator=g).item()
        c = fr[k, :, y:y + S, x:x + S]
        if torch.rand(1, generator=g).item() < 0.5: c = c.flip(2)
        out.append(c)
    for _ in range(nf):
        base = torch.rand(3, 1, 1, generator=g) * 0.9 + 0.05
        gy, gx = (torch.rand(2, generator=g) - 0.5) * (0.2 if torch.rand(1, generator=g).item() < 0.4 else float(os.environ.get("QAT_RAMP", "1.6")))  # gentle or steep ramp
        ramp = gy * torch.linspace(-0.5, 0.5, S).view(1, S, 1) + gx * torch.linspace(-0.5, 0.5, S).view(1, 1, S)
        c = base + ramp + torch.randn(3, S, S, generator=g) * 2 / 255
        out.append(torch.round(c.clamp(0, 1) * 255) / 255)
    return torch.stack(out), nf


LUMA = torch.tensor([0.299, 0.587, 0.114]).view(1, 3, 1, 1)


def phase_spread(d):
    """d: N x 3 x H x W (student - teacher, flat crops) -> mean over N of (max - min) of the 16 position means, x255."""
    L = (d * LUMA).sum(1)[:, 16:-16, 16:-16] * 255
    N, H, W_ = L.shape
    ph = L[:, :H // 4 * 4, :W_ // 4 * 4].reshape(N, H // 4, 4, W_ // 4, 4).mean(dim=(1, 3)).reshape(N, 16)
    ph = ph - ph.mean(1, keepdim=True)
    return ph.pow(2).mean(1).sqrt().mean()


opt = torch.optim.Adam(W + B, lr=LR)
for it in range(STEPS + 1):
    x, nf = batch()
    with torch.no_grad():
        t = net(x, False)
    l1 = ps = 0
    for fu in FUSE_MODES:
        s = net(x, True, fu)
        l1 = l1 + (s - t).abs().mean() * 255 / len(FUSE_MODES)
        ps = ps + (phase_spread((s - t)[len(x) - nf:]) if nf else torch.zeros(())) / len(FUSE_MODES)
    loss = l1 + PHASE_W * ps
    opt.zero_grad(); loss.backward(); opt.step()
    if it % 100 == 0:
        print(f'step {it:5d}  L1 {l1.item():.3f} grey  phase rms {ps.item():.3f}', flush=True)


def export(src, dst):
    m = onnx.load(src)
    init = {i.name: i for i in m.graph.initializer}
    for c, w, b in zip(convs, W, B):
        wn, bn = c.input[1], c.input[2]
        ws = numpy_helper.to_array(init[wn + '_scale']).reshape(-1, 1, 1, 1)
        q = np.clip(np.round(w.detach().numpy() / ws), -127, 127).astype(numpy_helper.to_array(init[wn + '_quantized']).dtype)
        init[wn + '_quantized'].CopyFrom(numpy_helper.from_array(q, wn + '_quantized'))
        bs = numpy_helper.to_array(init[bn + '_quantized_scale'])
        qb = np.round(b.detach().numpy() / bs).astype(np.int32)
        init[bn + '_quantized'].CopyFrom(numpy_helper.from_array(qb, bn + '_quantized'))
    onnx.save(m, dst)
    print('wrote', dst)


export(qdq64, out64)
for pr in extra:
    s_, d_ = pr.split(':'); export(s_, d_)
