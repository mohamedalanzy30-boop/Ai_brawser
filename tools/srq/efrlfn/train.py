"""Fine-tune EfRLFN x4 on compressed film frames. stage a: fidelity (Charbonnier + spectrum); stage b: + perceptual + adversarial."""
import time, json, argparse, math
from common import *
from torch import nn
from safetensors.torch import load_file, save_file
P = argparse.ArgumentParser(); P.add_argument('--stage', default='a'); P.add_argument('--init', default=''); P.add_argument('--out', required=True); P.add_argument('--steps', type=int, default=8000)
P.add_argument('--batch', type=int, default=16); P.add_argument('--lr', type=float, default=4e-4); P.add_argument('--every', type=int, default=1000); P.add_argument('--hp', type=int, default=192)
P.add_argument('--vgg', type=float, default=1.0); P.add_argument('--gan', type=float, default=.05); P.add_argument('--pix', type=float, default=1.0); P.add_argument('--minutes', type=float, default=0); a = P.parse_args()
torch.manual_seed(3); g = np.random.default_rng(3); CL = torch.channels_last

def model(path):
    sd = load_file(path or S + '/w/efrlfn.safetensors')
    return E.from_state(sd)

class VGG(nn.Module):
    """features before the activation at conv2_2, conv3_4, conv4_4, conv5_4, ESRGAN's weights"""
    def __init__(self):
        super().__init__(); sd = load_file(S + '/w/vgg19.safetensors'); cfg = [64, 64, 'M', 128, 128, 'M', 256, 256, 256, 256, 'M', 512, 512, 512, 512, 'M', 512, 512, 512, 512]; l, c = [], 3
        for v in cfg:
            if v == 'M': l.append(nn.MaxPool2d(2)); continue
            l += [nn.Conv2d(c, v, 3, padding=1), nn.ReLU()]; c = v
        self.f = nn.Sequential(*l); self.f.load_state_dict({k[9:]: v for k, v in sd.items() if k.startswith('features.')}); self.take = {7: .1, 16: 1., 25: 1., 34: 1.}
        self.register_buffer('m', torch.tensor([.485, .456, .406]).view(1, 3, 1, 1)); self.register_buffer('s', torch.tensor([.229, .224, .225]).view(1, 3, 1, 1)); self.requires_grad_(False)
    def forward(self, x):
        x = (x - self.m) / self.s; r = []
        for i, l in enumerate(self.f):
            x = l(x)
            if i in self.take: r.append((self.take[i], x))
        return r

class Disc(nn.Module):
    def __init__(self, c=32):
        super().__init__(); sn = nn.utils.parametrizations.spectral_norm; L = [nn.Conv2d(3, c, 3, padding=1), nn.LeakyReLU(.2)]
        for i, o in ((c, 2 * c), (2 * c, 4 * c), (4 * c, 4 * c)): L += [sn(nn.Conv2d(i, o, 4, 2, 1, bias=False)), nn.LeakyReLU(.2), sn(nn.Conv2d(o, o, 3, 1, 1, bias=False)), nn.LeakyReLU(.2)]
        self.f = nn.Sequential(*L, nn.Conv2d(4 * c, 1, 3, padding=1))
    def forward(self, x): return self.f(x)

def batches():
    m = json.load(open(S + '/data/x4/meta.json'))['n']; X, Y = np.load(S + '/data/x4/lr.npy', mmap_mode='r'), np.load(S + '/data/x4/hr.npy', mmap_mode='r'); q = a.hp // 4
    while True:
        for i in np.array_split(g.permutation(m), m // a.batch):
            i = np.sort(i[:a.batch]); y0, x0 = g.integers(0, 48 - q + 1, 2); x, y = X[i][:, y0:y0+q, x0:x0+q], Y[i][:, 4*y0:4*(y0+q), 4*x0:4*(x0+q)]
            k = g.integers(8); x, y = np.rot90(x, k & 3, (1, 2)), np.rot90(y, k & 3, (1, 2))
            if k & 4: x, y = x[:, :, ::-1], y[:, :, ::-1]
            yield [torch.from_numpy(v.copy()).permute(0, 3, 1, 2).float().div_(255).to(memory_format=CL) for v in (x, y)]

V = np.load(S + '/data/film-val/film/val.npz'); VK = [k for k in V.files if k.startswith('hr_') and k.endswith('_1')][::2]; VAL = []
for k in VK:
    h = V[k][200:712, 640:1280]; lr = F.interpolate(torch.from_numpy(h.astype(np.float32))[None, None], scale_factor=.25, mode='bicubic', antialias=True).clamp(0, 255).round().byte()[0, 0].numpy()
    VAL.append((torch.from_numpy(h264(np.repeat(lr[None, ..., None], 3, -1), 23).copy()).permute(0, 3, 1, 2).float() / 255, torch.from_numpy(h.astype(np.float32))))
def val(f):
    with torch.no_grad(): r = [(lambda y: (psnr(y, h), ssim(y, h), *detail(y, h)))(luma(f(x))[0]) for x, h in VAL]
    return ' '.join(f'{v:.4f}' if i == 1 else f'{v:.2f}' for i, v in enumerate(np.mean(r, 0)))

G = model(a.init).train().to(memory_format=CL); ema = {k: v.clone() for k, v in G.state_dict().items()}; ev = model(a.init).eval()
print('psnr ssim detail corr | bicubic', val(bicubic), '| start', val(G), flush=True)
og = torch.optim.Adam(G.parameters(), a.lr, betas=(.9, .99)); B = a.stage == 'b'
if B: vgg = VGG().to(memory_format=CL).eval(); D = Disc().to(memory_format=CL); od = torch.optim.Adam(D.parameters(), 2e-4, betas=(.5, .99))
bce = nn.functional.binary_cross_entropy_with_logits; t0 = time.time(); acc = {}
def fft(x, y): return (torch.view_as_real(torch.fft.rfft2(x.float(), norm='ortho') - torch.fft.rfft2(y, norm='ortho'))).abs().mean()
for it, (x, y) in enumerate(batches(), 1):
    p = max(it / a.steps, (time.time() - t0) / 60 / a.minutes if a.minutes else 0)
    for gr in og.param_groups: gr['lr'] = a.lr * min(1, it / 200) * (.01 + .99 * .5 * (1 + math.cos(math.pi * min(p, 1))))
    with torch.autocast('cpu', torch.bfloat16): s = G(x)
    s = s.float(); L = {'pix': a.pix * torch.sqrt((s - y) ** 2 + 1e-6).mean()}; L['fft'] = .05 * a.pix * fft(s, y)
    if B:
        with torch.autocast('cpu', torch.bfloat16):
            with torch.no_grad(): fy = vgg(y)
            L['vgg'] = a.vgg * .1 * sum(w * (u.float() - v.float()).abs().mean() for (w, u), (_, v) in zip(vgg(s), fy))
            D.requires_grad_(False); dg = D(s).float(); L['gan'] = a.gan * bce(dg, torch.ones_like(dg))
    og.zero_grad(set_to_none=True); sum(L.values()).backward(); torch.nn.utils.clip_grad_norm_(G.parameters(), 1.0); og.step()
    if B:
        D.requires_grad_(True)
        with torch.autocast('cpu', torch.bfloat16): r, f = D(y).float(), D(s.detach()).float()
        L['d'] = bce(r, torch.ones_like(r)) + bce(f, torch.zeros_like(f)); od.zero_grad(set_to_none=True); L['d'].backward(); od.step()
    for k, v in G.state_dict().items(): ema[k].lerp_(v, 1 - min(.999, it / (it + 10)))
    for k, v in L.items(): acc[k] = acc.get(k, 0) + float(v)
    if it % a.every == 0 or p >= 1:
        ev.load_state_dict(ema); n = it % a.every or a.every; print(f'{it} {(time.time()-t0)/60:.1f} min', ' '.join(f'{k} {v/n:.4f}' for k, v in acc.items()), '| val', val(ev), flush=True); acc = {}
        save_file({k: v.contiguous() for k, v in ema.items()}, a.out)
    if p >= 1: break
