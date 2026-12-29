"""Takes the 4x4 pattern out of 4xLSDIRCompactC3 (build.py): the network learns from itself, through its own 8-bit rounding.

On flat colours the published network draws a faint grid that repeats every 4 pixels, up to 4.5 of 255 on strong colours, and the rounding adds
to it (6.6 on a computer; x4v3: 0.9). After this: 0.5 on both NPU simulators, and the picture is closer to the float one too. Film crops must
keep the picture of the published network; flat colours and soft ramps must become its picture without the grid. Only weights and biases change:
the ranges stay those quantize.py wrote.
"""
import math, os, sys, time
from multiprocessing.pool import ThreadPool
import numpy as np
import onnx
import torch
import torch.nn.functional as F

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..'), os.path.join(HERE, '..', 'ladder')]
from evaluate import TESTS, h264, read  # noqa: E402
from qat_core import read_encodings, write_weights  # noqa: E402
from qat_ladder import GraphNet  # noqa: E402

FILMS = {'tos': 730, 'ed': 645, 'glass': 185, 'cam2': 135, 'cam3': 140}  # seconds used
S, FILM, FLAT = 48, 9, 5  # crop size, and how many of each kind per step


def film_crops(n=240, per=12):
    """[per] crops of each of [n] film frames after H.264, none within 20 s of a clip of evaluate.py."""
    r = np.random.default_rng(1); jobs = []
    while len(jobs) < n:
        f = r.choice(list(FILMS), p=np.array(list(FILMS.values())) / sum(FILMS.values())); t = r.uniform(12, FILMS[f] - 12)
        if f != 'tos' or min(abs(t - x) for x in TESTS) > 20:
            jobs.append((f, t, int(r.integers(17, 32)), r.integers(0, (360 - S, 640 - S), (per, 2))))
    fill = 'scale=640:360:force_original_aspect_ratio=increase:flags=bicubic:in_color_matrix=bt709,crop=640:360'

    def one(j):
        x = h264(read(j[0], j[1], 1, 640, 360, fill), j[2])[0]; return [x[a:a + S, b:b + S] for a, b in j[3]]
    with ThreadPool(4) as p:
        return np.stack([c for cs in p.map(one, jobs) for c in cs if cs[0].std() > 1])


def flat_crop(g):
    """One colour with film noise; two of five are soft ramps."""
    slope = 0 if torch.rand(1, generator=g) < .6 else .8; gy, gx = (torch.rand(2, generator=g) - .5) * slope; at = torch.linspace(-.5, .5, S)
    x = torch.rand(3, 1, 1, generator=g) + gy * at.view(1, S, 1) + gx * at.view(1, 1, S) + torch.randn(3, S, S, generator=g) * 2 / 255
    return torch.round(x.clamp(0, 1) * 255) / 255


def pattern(y):
    """How far each of the 16 places of the 4x4 cell is from its surroundings on average (n,3,1,4,1,4). A ramp gives 0."""
    k = torch.ones(9); k[0] = k[8] = .5; k /= 8  # 8 wide and centred: blind to anything that repeats every 4 pixels
    r = (y - F.conv2d(F.pad(y, (4,) * 4, mode='replicate'), (k[:, None] * k).expand(3, 1, 9, 9), groups=3))[..., 16:-16, 16:-16]
    n, c, h, w = r.shape; p = r.reshape(n, c, h // 4, 4, w // 4, 4).mean((2, 4), keepdim=True); return p - p.mean((3, 5), keepdim=True)


def tune(float_path, quantized, steps=500, lr=.05):
    """New integers for the files [quantized]: the network [float_path] at one or more sizes, with the same ranges.
    [lr]: steps of the 8-bit rounding a weight may move per update."""
    torch.manual_seed(0); enc, qi = read_encodings(onnx.load(quantized[0])); net = GraphNet(float_path, enc, qi, 'cpu')
    after = {n.input[0]: n.output[0] for n in net.nodes if n.op_type == 'PRelu'}
    w0, b0 = net.W0, net.B0; dw = [torch.nn.Parameter(torch.zeros_like(w)) for w in w0]; db = [torch.nn.Parameter(torch.zeros_like(b)) for b in b0]
    unit = [e[0] * e[2] / 255 for c in net.convs for e in [enc.get(c.output[0]) or enc[after[c.output[0]]]]]  # 1/255 of the layer's output range

    def weights():
        net.W = [w + d * s for w, d, s in zip(w0, dw, net.WS)]; net.B = [b + d * s for b, d, s in zip(b0, db, unit)]
    crops = film_crops(); r = np.random.default_rng(0); g = torch.Generator().manual_seed(0)
    opt = torch.optim.Adam(dw + db, lr=lr); t0 = time.time(); seen = None
    for it in range(steps + 1):
        for p in opt.param_groups:
            p['lr'] = lr * min(1, (it + 1) / 20) * (.05 + .475 * (1 + math.cos(math.pi * it / steps)))
        film = torch.from_numpy(crops[r.integers(0, len(crops), FILM)].astype(np.float32) / 255).permute(0, 3, 1, 2)
        x = torch.cat([film, torch.stack([flat_crop(g) for _ in range(FLAT)])])
        with torch.no_grad():
            t = net(x, False).clamp(0, 1); n, c, h, w = t[FILM:].shape
            t[FILM:] -= pattern(t[FILM:]).expand(-1, -1, h // 4, -1, w // 4, -1).reshape(n, c, h, w)
        weights(); d = (net(x, True, it % 2 == 0) - t) * 255  # in turn as the v79 rounds (after the activation) and as the v68 (before it too)
        parts = d[:FILM].abs().mean(), d[FILM:].abs().mean(), pattern(d[FILM:]).pow(2).mean((1, 2, 3, 4, 5)).add(1e-6).sqrt().mean()
        opt.zero_grad(); (parts[0] + .5 * parts[1] + 3 * parts[2]).backward(); opt.step()
        v = np.array([p.item() for p in parts]); seen = v if seen is None else seen * .95 + .05 * v
        if it % 50 == 0:
            print('step %d: film %.2f, flat %.2f, pattern %.3f of 255  (%.2f s/step)' % (it, *seen, (time.time() - t0) / (it + 1)), flush=True)
    weights()
    for f in quantized:
        write_weights(f, f, net.convs, net.W, net.B)
