"""EfRLFN (Efficient Real-time Super-Resolution, ICLR 2026, MIT; github.com/EvgeneyBogatyrev/EfRLFN) for the model ladder.

Same layer names as the official code, so the official weights (.pt / .ckpt from the authors' Google Drive, or the MLX copy
mlx-community/EfRLFN-x4 on Hugging Face) load with strict=True. 52 channels, 6 ERLFB blocks (3 x 3x3 conv + tanh, 1x1 conv, ECA),
PixelShuffle at the end: 503,894 parameters at x4 (the paper says 503.9K) and ~0.50 M MAC per input pixel, against ~1.17 M for
x4v3 (SRVGGNetCompact 64 ch x 32 convs): 640x360 -> 2560x1440 is ~116 GMAC instead of ~270 GMAC.

Not known yet (nothing here was run on a phone): quality against x4v3 on our clips (compare_models.py + colab/compare.ipynb),
and whether the HTP likes 18 tanh + 6 ECA (global pool -> 1-D conv -> sigmoid -> multiply) per frame in W8A8 (needs an SR Bench run).

  python efrlfn.py table
  python efrlfn.py export --weights EfRLFN-4x-model.pt --size 640x360 --out efrlfn-640x360.onnx
"""
import argparse, os, sys
import torch
from torch import nn

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..')]


class ECA(nn.Module):
    """Efficient channel attention (global mean -> 1-D conv across channels -> sigmoid -> scale), same ops as the official ECABlock."""
    def __init__(self, k=3):
        super().__init__()
        self.avg_pool = nn.AdaptiveAvgPool2d(1)
        self.conv = nn.Conv1d(1, 1, kernel_size=k, padding=(k - 1) // 2, bias=False)
        self.sigmoid = nn.Sigmoid()

    def forward(self, x):
        y = self.avg_pool(x).squeeze(-1).permute(0, 2, 1)      # N,1,C
        y = self.sigmoid(self.conv(y).permute(0, 2, 1).unsqueeze(-1))  # N,C,1,1
        return x * y


class ERLFB(nn.Module):
    def __init__(self, ch):
        super().__init__()
        self.c1_r = nn.Conv2d(ch, ch, 3, padding=1)
        self.c2_r = nn.Conv2d(ch, ch, 3, padding=1)
        self.c3_r = nn.Conv2d(ch, ch, 3, padding=1)
        self.c5 = nn.Conv2d(ch, ch, 1)
        self.eca = ECA()

    def forward(self, x):
        out = torch.tanh(self.c1_r(x))
        out = torch.tanh(self.c2_r(out))
        out = torch.tanh(self.c3_r(out))
        return self.eca(self.c5(out + x))


class EfRLFN(nn.Module):
    """x[0..1] (N,3,H,W) -> (N,3,upscale*H,upscale*W). Layer names = the official repo (conv_1, block_1..block_N, conv_2, upsampler.0)."""
    def __init__(self, in_channels=3, out_channels=3, feature_channels=52, upscale=4, num_blocks=6):
        super().__init__()
        self.upscale, self.num_blocks = upscale, num_blocks
        self.conv_1 = nn.Conv2d(in_channels, feature_channels, 3, padding=1)
        for i in range(1, num_blocks + 1):
            self.add_module(f'block_{i}', ERLFB(feature_channels))
        self.conv_2 = nn.Conv2d(feature_channels, feature_channels, 3, padding=1)
        self.upsampler = nn.Sequential(nn.Conv2d(feature_channels, out_channels * upscale ** 2, 3, padding=1), nn.PixelShuffle(upscale))

    def forward(self, x):
        f = self.conv_1(x)
        o = f
        for i in range(1, self.num_blocks + 1):
            o = getattr(self, f'block_{i}')(o)
        return self.upsampler(self.conv_2(o + f))


# ------------------------------------------------------------------ weights
def _unwrap(sd):
    for k in ('state_dict', 'params_ema', 'params', 'model'):
        if isinstance(sd, dict) and isinstance(sd.get(k), dict):
            sd = sd[k]
    if any(k.startswith('network.') for k in sd):  # lightning .ckpt: the network's tensors only (the official loader does the same)
        sd = {k[len('network.'):]: v for k, v in sd.items() if k.startswith('network.')}
    for pre in ('module.', 'model.'):
        if sd and all(k.startswith(pre) for k in sd):
            sd = {k[len(pre):]: v for k, v in sd.items()}
    return sd


def read_state(path):
    """Tensors of a .pt / .pth / .ckpt / .safetensors file, with wrappers and name prefixes removed (weights only: nothing is unpickled)."""
    if path.lower().endswith('.safetensors'):
        from safetensors.torch import load_file
        sd = load_file(path)
    else:
        sd = torch.load(path, map_location='cpu', weights_only=True)
    return {k: v.float() for k, v in _unwrap(sd).items() if torch.is_tensor(v)}


def pytorch_layout(sd):
    """MLX keeps conv kernels as (out, kh, kw, in) and Conv1d as (out, k, in); PyTorch wants (out, in, kh, kw) / (out, in, k).
    Told apart by block_1.c1_r (52 in -> 52 out, 3x3): the MLX tensor has the 3 in dim 1, PyTorch in dim 3."""
    ref = sd.get('block_1.c1_r.weight')
    if ref is None or not (ref.dim() == 4 and ref.shape[1] == 3 and ref.shape[3] != 3):
        return sd
    out = {}
    for k, v in sd.items():
        if v.dim() == 4:
            v = v.permute(0, 3, 1, 2)
        elif v.dim() == 3:
            v = v.permute(0, 2, 1)
        out[k] = v.contiguous()
    return out


def from_state(sd):
    sd = pytorch_layout(sd)
    sd = {k.replace('upsampler.', 'upsampler.0.') if k in ('upsampler.weight', 'upsampler.bias') else k: v for k, v in sd.items()}  # MLX names
    try:
        ch = sd['conv_1.weight'].shape[0]
        nb = sum(1 for k in sd if k.startswith('block_') and k.endswith('.c1_r.weight'))
        up = int(round((sd['upsampler.0.weight'].shape[0] / 3) ** 0.5))
    except KeyError as e:
        raise SystemExit(f'not an EfRLFN checkpoint (missing {e}); keys start with: {sorted(sd)[:6]}')
    m = EfRLFN(feature_channels=ch, upscale=up, num_blocks=nb)
    m.load_state_dict(sd, strict=True)
    return m.eval()


def load(path):
    return from_state(read_state(path))


# ------------------------------------------------------------------ export / table
def export_onnx(model, w, h, path):
    with torch.no_grad():
        torch.onnx.export(model, torch.zeros(1, 3, h, w), path, input_names=['input'], output_names=['output'],
                          opset_version=17, dynamo=False)
    return path


def table():
    import models
    t = models.SRVGGNetCompact().eval()
    e = EfRLFN().eval()
    for name, m in (('x4v3 (now)', t), ('EfRLFN x4', e)):
        print(f'{name:12s} params {models.count_params(m):8d}   640x360: {models.macs(m, 640, 360) / 1e9:6.1f} GMAC/frame')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('table')
    ex = sub.add_parser('export')
    ex.add_argument('--weights', required=True); ex.add_argument('--size', default='640x360'); ex.add_argument('--out', required=True)
    a = ap.parse_args()
    if a.cmd == 'table':
        table()
    else:
        w, h = (int(v) for v in a.size.split('x'))
        print('exported', export_onnx(load(a.weights), w, h, a.out))
