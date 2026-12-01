"""Shared pieces of the W8A8 QAT (tools/srq/qat.py for x4v3, tools/srq/ladder/qat_ladder.py for the phase 4 students).

The fake-quant reproduces the QDQ model the app runs: per-channel int8 weights with their fixed scales, every activation with
its fixed scale / zero point, read from the QDQ ONNX that tools/srq/quantize.py wrote. Export only swaps the integer weights /
biases, so the encodings measured on the phone stay exactly the same.
"""
import os
import numpy as np
import onnx
import torch
from onnx import numpy_helper


def read_encodings(qdq):
    """QDQ ModelProto -> {tensor name: (scale, zero point, max code)} for every QuantizeLinear with constant scale."""
    qi = {i.name: numpy_helper.to_array(i) for i in qdq.graph.initializer}
    enc = {}
    for n in qdq.graph.node:
        if n.op_type == 'QuantizeLinear' and n.input[1] in qi:
            zp = qi[n.input[2]]
            enc[n.input[0]] = (float(qi[n.input[1]]), float(zp), 65535.0 if zp.dtype == np.uint16 else 255.0)
    return enc, qi


def fq(x, e):
    """Fake-quant with a straight-through gradient; e = (scale, zero point, max code) or None (no quantizer there)."""
    if e is None:
        return x
    s, z, hi = e
    q = torch.clamp(x / s + z, 0, hi)
    return (q + (torch.round(q) - q).detach() - z) * s


def fq_weight(w, ws):
    """Per-channel symmetric int8 weight fake-quant (ws: out_ch x 1 x 1 x 1)."""
    q = torch.clamp(w / ws, -127, 127)
    return (q + (torch.round(q) - q).detach()) * ws


LUMA = torch.tensor([0.299, 0.587, 0.114]).view(1, 3, 1, 1)


def phase_spread(d):
    """d: N x 3 x H x W (student - teacher, flat crops) -> mean over N of the RMS of the 16 position means (4x4 cell), x255."""
    L = (d * LUMA.to(d.device)).sum(1)[:, 16:-16, 16:-16] * 255
    N, H, W_ = L.shape
    ph = L[:, :H // 4 * 4, :W_ // 4 * 4].reshape(N, H // 4, 4, W_ // 4, 4).mean(dim=(1, 3)).reshape(N, 16)
    ph = ph - ph.mean(1, keepdim=True)
    return ph.pow(2).mean(1).sqrt().mean()


def flat_crop(g, S):
    """One flat synthetic crop: random colour, gentle (40%) or steep random ramp, noise sigma 2/255, 8-bit. 3 x S x S."""
    base = torch.rand(3, 1, 1, generator=g) * 0.9 + 0.05
    gy, gx = (torch.rand(2, generator=g) - 0.5) * (0.2 if torch.rand(1, generator=g).item() < 0.4 else float(os.environ.get("QAT_RAMP", "1.6")))
    ramp = gy * torch.linspace(-0.5, 0.5, S).view(1, S, 1) + gx * torch.linspace(-0.5, 0.5, S).view(1, 1, S)
    c = base + ramp + torch.randn(3, S, S, generator=g) * 2 / 255
    return torch.round(c.clamp(0, 1) * 255) / 255


def write_weights(src, dst, convs, W, B):
    """Copy trained float weights into a QDQ model as int8 / int32 with the model's OWN (unchanged) scales.
    convs: float-model Conv nodes (input[1] / input[2] = weight / bias names, same names in the QDQ model)."""
    m = onnx.load(src)
    init = {i.name: i for i in m.graph.initializer}
    for c, w, b in zip(convs, W, B):
        wn, bn = c.input[1], c.input[2]
        ws = numpy_helper.to_array(init[wn + '_scale']).reshape(-1, 1, 1, 1)
        q = np.clip(np.round(w.detach().cpu().numpy() / ws), -127, 127).astype(numpy_helper.to_array(init[wn + '_quantized']).dtype)
        init[wn + '_quantized'].CopyFrom(numpy_helper.from_array(q, wn + '_quantized'))
        bs = numpy_helper.to_array(init[bn + '_quantized_scale'])
        qb = np.round(b.detach().cpu().numpy() / bs).astype(np.int32)
        init[bn + '_quantized'].CopyFrom(numpy_helper.from_array(qb, bn + '_quantized'))
    onnx.save(m, dst)
    print('wrote', dst)
