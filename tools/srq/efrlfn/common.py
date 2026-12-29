"""Shared helpers: models, H.264 round trip, metrics (luma, 0..255). Everything big (films, weights, pairs, results) lives in the folder
EFRLFN_WORK names (README.md says what goes where), never in the repository."""
import os, subprocess, sys
import numpy as np, torch, torch.nn.functional as F
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'ladder'))
import efrlfn as E
S = os.environ['EFRLFN_WORK']

def x4v3():
    import onnx, onnxruntime as ort
    s = ort.InferenceSession(S + '/w/x4v3.onnx', providers=['CPUExecutionProvider']); n = s.get_inputs()[0].name
    return lambda x: torch.from_numpy(np.concatenate([s.run(None, {n: x[i:i+1].numpy()})[0] for i in range(len(x))]))

def efrlfn(path=None):
    from safetensors.torch import load_file
    sd = load_file(path) if path and path.endswith('.safetensors') else load_file(S + '/w/efrlfn.safetensors') if not path else torch.load(path, weights_only=True)
    m = E.from_state(sd).eval()
    def f(x):
        with torch.no_grad(): return m(x)
    return f

def lsdir():
    from spandrel import ModelLoader
    m = ModelLoader().load_from_file(S + '/w/lsdir.safetensors').model.eval()
    def f(x):
        with torch.no_grad(): return m(x)
    return f

def bicubic(x): return F.interpolate(x, scale_factor=4, mode='bicubic', align_corners=False)

def h264(rgb, crf, gop=250, fps=24):
    """uint8 T,H,W,3 -> the same frames after one H.264 (yuv420p) round trip."""
    t, h, w, _ = rgb.shape
    if crf is None: return rgb
    enc = subprocess.run(['ffmpeg', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{w}x{h}', '-r', str(fps), '-i', '-', '-vf', 'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p',
        '-c:v', 'libx264', '-preset', 'medium', '-crf', str(crf), '-g', str(gop), '-threads', '1', '-f', 'h264', '-'], input=rgb.tobytes(), stdout=subprocess.PIPE, check=True).stdout
    dec = subprocess.run(['ffmpeg', '-v', 'error', '-f', 'h264', '-i', '-', '-vf', 'scale=in_color_matrix=bt709:in_range=tv:flags=bicubic+accurate_rnd,format=rgb24', '-fps_mode', 'passthrough', '-f', 'rawvideo', '-'],
        input=enc, stdout=subprocess.PIPE, check=True).stdout
    a = np.frombuffer(dec, np.uint8).reshape(-1, h, w, 3); assert len(a) == t, (len(a), t); return a

def luma(x):  # N,3,H,W 0..1 -> N,H,W 0..255
    return (x.clamp(0, 1) * torch.tensor([.2126, .7152, .0722]).view(1, 3, 1, 1)).sum(1) * 255

def psnr(a, b): return float(10 * torch.log10(65025 / ((a - b) ** 2).mean().clamp_min(1e-9)))

def ssim(a, b):
    g = torch.exp(-((torch.arange(11.) - 5) ** 2) / 4.5); g = g / g.sum(); k = (g[:, None] * g[None])[None, None]
    f = lambda x: F.conv2d(x[None, None], k); a, b = a.float(), b.float()
    ma, mb = f(a), f(b); va, vb, c = f(a * a) - ma ** 2, f(b * b) - mb ** 2, f(a * b) - ma * mb
    return float((((2 * ma * mb + 6.5025) * (2 * c + 58.5225)) / ((ma ** 2 + mb ** 2 + 6.5025) * (va + vb + 58.5225))).mean())

LAP = torch.tensor([[0, 1, 0], [1, -4, 1], [0, 1, 0.]])[None, None]
def hf(x): return F.conv2d(x[None, None].float(), LAP)[0, 0]
def detail(a, b):
    """sharpness against the original (1 = as sharp), and how much of that detail is the original's (correlation)."""
    p, q = hf(a), hf(b); return float(p.abs().mean() / q.abs().mean()), float((p * q).sum() / (p.norm() * q.norm() + 1e-9))
