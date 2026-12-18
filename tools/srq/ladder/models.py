"""Phase 4 "model ladder": student networks for real-time SR above 360p (teacher = Real-ESRGAN realesr-general-x4v3).

Both students keep x4v3's building blocks (3x3 conv + per-channel PReLU, last conv -> 48 channels -> PixelShuffle(4), residual of the
upscaled input), because these are exactly the ops already proven on the S25 Ultra HTP (W8A8 QAT, tools/srq) and the same 4x4
pattern metric (tools/srq/metrics.py) applies to their output.

UnshuffleSR (720p source -> 2560x1440 screen):
  1280x720 --SpaceToDepth(2)--> 12 x 640x360 --conv/PReLU body at 640x360--> 48 ch --PixelShuffle(4)--> 2560x1440
  + bilinear 2x of the 1280x720 input.
  Why: the screen is only 2x the 720p source, so x4 of the source (5120x2880, what x4v3 would make) is wasted work. Folding the
  frame 2x2 into channels makes the body run on the 640x360 grid, the size whose W8A8 time is measured (24.7 ms), and every
  input pixel is still seen (12 channels in, nothing thrown away). PixelShuffle(4) of the folded grid = 2x of the source = the
  screen, so no AvgPool/Resize tail is needed. Same 48-channel last conv + PixelShuffle(4) as x4v3 => the checkerboard period is
  still 4x4 output pixels and the bench metric is unchanged. Bilinear (not nearest) residual: at 2x a nearest base would leave
  2x2 blocks that the 8-bit network must cancel exactly; the bilinear base is already smooth, the body only adds detail.
  The fold uses ONNX SpaceToDepth (DCR order: channel = (dy*2+dx)*3 + c), one op on the HTP instead of 6-D Reshape/Transpose.

LiteSR (480p / 540p source): SRVGGNetCompact with fewer convs / channels, x4 + nearest 4x residual, exactly x4v3's graph,
  then tools/fix_model.py appends the app's AvgPool + Resize tail to 2560x1440 (export.py).

Defaults are chosen so the MACs-proportional NPU estimate (`python models.py`) fits 24 fps with margin; channel counts stay
multiples of 32 (the HTP's int8 conv tile depth, so 48 channels would probably cost as much as 64).

  python models.py      -> params, MACs per frame and estimated NPU ms per preset (ESTIMATES, not phone numbers)
"""
import os, sys
import torch
from torch import nn
import torch.nn.functional as F

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from net import SRVGGNetCompact  # noqa: E402  (tools/srq/net.py: the teacher, same layout as xinntao/Real-ESRGAN)


class SpaceToDepth(torch.autograd.Function):
    """ONNX SpaceToDepth(blocksize) semantics (DCR): out[:, (dy*b+dx)*C + c, y, x] = in[:, c, y*b+dy, x*b+dx]."""
    @staticmethod
    def forward(ctx, x, b):
        n, c, h, w = x.shape
        return x.reshape(n, c, h // b, b, w // b, b).permute(0, 3, 5, 1, 2, 4).reshape(n, c * b * b, h // b, w // b)

    @staticmethod
    def backward(ctx, g):  # only used through space_to_depth() below, which is differentiable on its own
        raise NotImplementedError

    @staticmethod
    def symbolic(g, x, b):
        return g.op('SpaceToDepth', x, blocksize_i=b)


def space_to_depth(x, b=2):
    if torch.onnx.is_in_onnx_export():
        return SpaceToDepth.apply(x, b)
    n, c, h, w = x.shape
    return x.reshape(n, c, h // b, b, w // b, b).permute(0, 3, 5, 1, 2, 4).reshape(n, c * b * b, h // b, w // b)


def _body(num_in, num_feat, num_conv, num_out):
    body = [nn.Conv2d(num_in, num_feat, 3, 1, 1), nn.PReLU(num_parameters=num_feat)]
    for _ in range(num_conv):
        body += [nn.Conv2d(num_feat, num_feat, 3, 1, 1), nn.PReLU(num_parameters=num_feat)]
    body.append(nn.Conv2d(num_feat, num_out, 3, 1, 1))
    return nn.ModuleList(body)


class UnshuffleSR(nn.Module):
    """HxW source -> 2Hx2W (1280x720 -> 2560x1440). Body runs at H/2 x W/2."""
    scale = 2

    def __init__(self, num_feat=64, num_conv=24, residual='bilinear'):
        super().__init__()
        self.residual = residual
        self.body = _body(12, num_feat, num_conv, 3 * 16)
        self.upsampler = nn.PixelShuffle(4)

    def forward(self, x):
        h = space_to_depth(x, 2)
        for m in self.body:
            h = m(h)
        base = F.interpolate(x, scale_factor=2, mode=self.residual, **({'align_corners': False} if self.residual == 'bilinear' else {}))
        return self.upsampler(h) + base


class LiteSR(SRVGGNetCompact):
    """x4v3 with fewer convs / channels: HxW -> 4Hx4W (+ app tail to 2560x1440 added at export)."""
    scale = 4

    def __init__(self, num_feat=64, num_conv=12):
        super().__init__(num_in_ch=3, num_out_ch=3, num_feat=num_feat, num_conv=num_conv, upscale=4)


# name -> (class, kwargs, app input sizes (W, H)); the first size is the one the time estimate is checked against
PRESETS = {
    'unshuf720': (UnshuffleSR, dict(num_feat=64, num_conv=24), [(1280, 720)]),
    'lite': (LiteSR, dict(num_feat=64, num_conv=12), [(854, 480), (960, 540), (1174, 660)]),
    'lite_s': (LiteSR, dict(num_feat=32, num_conv=16), [(854, 480), (960, 540), (1174, 660)]),
}


def build(arch, num_feat=None, num_conv=None, **kw):
    """arch: a PRESETS name or 'unshuffle' / 'lite' with explicit num_feat / num_conv."""
    if arch in PRESETS:
        cls, d, _ = PRESETS[arch]
        d = dict(d)
    else:
        cls, d = {'unshuffle': UnshuffleSR, 'litesr': LiteSR}[arch], {}
    if num_feat: d['num_feat'] = num_feat
    if num_conv: d['num_conv'] = num_conv
    d.update(kw)
    return cls(**d), d, cls.__name__


def from_checkpoint(path, map_location='cpu'):
    """Plain (fused) model of a distill.py checkpoint: training-only RepConv branches are merged away."""
    ck = torch.load(path, map_location=map_location, weights_only=False)
    m, _, _ = build(ck['arch'], **ck['cfg'])
    if ck.get('rep'):
        make_rep(m)
    m.load_state_dict(ck['ema'] if ck.get('ema') else ck['model'])
    return fuse(m).eval(), ck


def init_from_teacher(student, teacher):
    """Copy every teacher conv / PReLU whose shape matches, layer by layer from the start (body convs 1..n) and the last conv."""
    n = 0
    sb, tb = list(student.body), list(teacher.body)
    s0, t0 = sb[0], tb[0]
    if s0.in_channels == 4 * t0.in_channels and s0.out_channels == t0.out_channels:
        # unshuffle: first conv sees the 4 sub-pixels of each 2x2 block (DCR order (dy*2+dx)*3 + c); a quarter of the teacher's
        # weights on each = the teacher's first conv on the 2x2-averaged frame, so the student starts as "x4v3 on the 360p
        # downscale" (+ bilinear residual) instead of noise
        with torch.no_grad():
            s0.weight.copy_(t0.weight.repeat(1, 4, 1, 1) / 4); s0.bias.copy_(t0.bias)
        n += 1
    for i, (s, t) in enumerate(zip(sb[:-1], tb[:-1])):
        if type(s) is type(t) and all(a.shape == b.shape for a, b in zip(s.parameters(), t.parameters())):
            s.load_state_dict(t.state_dict()); n += 1
    if len(sb) == len(tb) and all(a.shape == b.shape for a, b in zip(sb[-1].parameters(), tb[-1].parameters())):
        sb[-1].load_state_dict(tb[-1].state_dict()); n += 1
    else:
        # shallower than the teacher: its last conv would read features the cut network never makes (seen: L1 40 grey at
        # step 0). Zero it, so the student starts exactly as its residual base (nearest / bilinear) and only learns detail.
        with torch.no_grad():
            sb[-1].weight.zero_(); sb[-1].bias.zero_()
    return n


class RepConv(nn.Module):
    """Training-time 3x3 conv with extra linear branches (1x1, 1x3, 3x1, and identity when in == out channels) that merge back
    into ONE 3x3 conv at export (fuse()): the phone runs exactly the same graph and speed, the network just trains better
    (over-parameterised linear branches speed up and improve optimisation; ACNet / RepVGG / ECBSR use this for mobile SR).
    The extra branches start at zero, so a RepConv made from a conv computes exactly that conv (teacher init is kept)."""

    def __init__(self, conv):
        super().__init__()
        cin, cout = conv.in_channels, conv.out_channels
        self.conv3 = conv
        self.conv1 = nn.Conv2d(cin, cout, 1, 1, 0, bias=False)
        self.conv13 = nn.Conv2d(cin, cout, (1, 3), 1, (0, 1), bias=False)
        self.conv31 = nn.Conv2d(cin, cout, (3, 1), 1, (1, 0), bias=False)
        for m in (self.conv1, self.conv13, self.conv31):
            nn.init.zeros_(m.weight)
        self.gamma = nn.Parameter(torch.zeros(cout)) if cin == cout else None

    def forward(self, x):
        y = self.conv3(x) + self.conv1(x) + self.conv13(x) + self.conv31(x)
        return y + x * self.gamma.view(1, -1, 1, 1) if self.gamma is not None else y

    @torch.no_grad()
    def fused(self):
        w = self.conv3.weight.detach().clone()
        w[:, :, 1:2, 1:2] += self.conv1.weight
        w[:, :, 1:2, :] += self.conv13.weight
        w[:, :, :, 1:2] += self.conv31.weight
        if self.gamma is not None:
            w[torch.arange(w.shape[0]), torch.arange(w.shape[0]), 1, 1] += self.gamma
        c = nn.Conv2d(self.conv3.in_channels, self.conv3.out_channels, 3, 1, 1)
        c.weight.copy_(w); c.bias.copy_(self.conv3.bias)
        return c


def make_rep(model):
    """Every 3x3 conv of the body -> RepConv (call after init_from_teacher). Returns the model."""
    for i, m in enumerate(model.body):
        if isinstance(m, nn.Conv2d) and m.kernel_size == (3, 3):
            model.body[i] = RepConv(m)
    return model


def fuse(model):
    """RepConv -> plain 3x3 conv (same function): the exported graph is exactly x4v3's layer kinds."""
    for i, m in enumerate(model.body):
        if isinstance(m, RepConv):
            model.body[i] = m.fused()
    return model


def count_params(m):
    return sum(p.numel() for p in m.parameters())


def macs(m, w, h):
    """Multiply-accumulates per frame (convs only; PReLU / shuffle / resize are noise next to them)."""
    tot = 0
    hooks = []

    def hk(mod, inp, out):
        nonlocal tot
        tot += out.numel() * mod.in_channels * mod.kernel_size[0] * mod.kernel_size[1] // mod.groups

    for mod in m.modules():
        if isinstance(mod, nn.Conv2d):
            hooks.append(mod.register_forward_hook(hk))
    with torch.no_grad():
        m(torch.zeros(1, 3, h, w))
    for k in hooks: k.remove()
    return tot


# S25 Ultra, SR Bench, x4v3 W8A8 (any QAT variant: same graph), output 2560x1440, median ms (CLAUDE.md, 2026-11-30 23:19)
X4V3_W8A8_MS = {(640, 360): 24.7, (854, 480): 63.5, (960, 540): 61.5, (1174, 660): 82.4}
BUDGET_24, BUDGET_30 = 1000 / 24, 1000 / 30


def estimate_ms(model, w, h):
    """ESTIMATE: measured x4v3 W8A8 time at the size the body runs at, times the MACs ratio. Ignores that the input Q/DQ on the
    CPU grows with the input size (720p input = 4x the 360p one) and any HTP efficiency change with fewer channels."""
    body = (w // 2, h // 2) if isinstance(model, UnshuffleSR) else (w, h)
    t = SRVGGNetCompact().eval()
    ref = X4V3_W8A8_MS.get(body)
    if ref is None:  # a size nobody measured (426x240, 256x144 ...): scale the 360p measurement by the teacher's MACs (rougher)
        ref = X4V3_W8A8_MS[(640, 360)] * macs(t, *body) / macs(t, 640, 360)
    return ref * macs(model, w, h) / macs(t, *body)


def table():
    t = SRVGGNetCompact().eval()
    rows = [('x4v3 (teacher)', count_params(t), w, h, macs(t, w, h), X4V3_W8A8_MS[(w, h)], 'measured') for (w, h) in X4V3_W8A8_MS]
    for name, (cls, d, sizes) in PRESETS.items():
        m = cls(**d).eval()
        for (w, h) in sizes:
            rows.append((f'{name} {d}', count_params(m), w, h, macs(m, w, h), estimate_ms(m, w, h), 'ESTIMATE'))
    print(f'{"model":44s} {"params":>8s} {"input":>9s} {"GMAC/frame":>10s} {"NPU ms":>7s}  {"":8s} 24fps(41.7) 30fps(33.3)')
    for n, p, w, h, mc, ms, kind in rows:
        print(f'{n:44s} {p:8d} {w:4d}x{h:<4d} {mc / 1e9:10.1f} {ms:7.1f}  {kind:8s} {"yes" if ms <= BUDGET_24 else "NO":>6s} {"yes" if ms <= BUDGET_30 else "NO":>11s}')


if __name__ == '__main__':
    table()
