"""Side by side: which super-resolution model gives the best picture from a 640x360 frame (the size the phone's NPU runs).

Test = frames of your own films (data.py: videos / images / folders). Each frame is the ground truth (GT, e.g. 1280x720); the
model input is the GT at half size (640x360), once clean and once JPEG-compressed (web video is compressed). The model makes x4;
that is shrunk back (area) to the GT size and compared with the GT:
  PSNR / SSIM   how close to the original (Y channel for SSIM; PSNR in RGB). Models trained for PSNR score high and look soft.
  detail        mean |Laplacian| of the result / of the GT (1.00 = as sharp as the original; < 0.8 soft; > 1.2 invented texture).
Numbers do not replace looking at out/compare/sbs_*.png (crops at the real output size 2560x1440, one column per model).
GPU ms/frame is the desktop GPU only (NOT the phone's NPU): MACs per frame is the number that carries over.

Models are given as name=weights: x4v3 / LSDIRCompactC3 (SRVGGNetCompact layout, layer count read from the file), EfRLFN (.pt / .ckpt /
.safetensors), x4plus (RRDBNet, heavy reference). A plain bicubic column is always added.

  python compare_models.py --data clips/ --out out/compare \
      --model x4v3=realesr-general-x4v3.pth --model efrlfn=EfRLFN-4x-model.pt --model lsdir=4xLSDIRCompactC3.safetensors
"""
import argparse, json, os, sys, time
import numpy as np
import torch
import torch.nn.functional as F

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..')]
import data, efrlfn, models, net  # noqa: E402

CONDITIONS = ('clean', 'jpeg70')


# ------------------------------------------------------------------ models
def load_model(path):
    """Any of the supported weight files -> (nn.Module, short description)."""
    sd = efrlfn.read_state(path)
    if 'conv_1.weight' in sd or 'block_1.c1_r.weight' in sd:
        m = efrlfn.from_state(sd)
        return m, f'EfRLFN x{m.upscale}'
    if 'conv_first.weight' in sd:
        m = net.RRDBNet(); m.load_state_dict(sd, strict=True)
        return m.eval(), 'RRDBNet (x4plus)'
    if 'body.0.weight' in sd:  # SRVGGNetCompact: body = conv, PReLU, (conv, PReLU) x num_conv, conv
        last = max(int(k.split('.')[1]) for k in sd if k.startswith('body.'))
        feat, nconv = sd['body.0.weight'].shape[0], (last - 2) // 2
        up = int(round((sd[f'body.{last}.weight'].shape[0] / 3) ** 0.5))
        m = net.SRVGGNetCompact(num_feat=feat, num_conv=nconv, upscale=up)
        m.load_state_dict(sd, strict=True)
        return m.eval(), f'SRVGGNetCompact {feat}ch x {nconv} convs x{up}'
    raise SystemExit(f'{path}: unknown weight layout, keys: {sorted(sd)[:6]}')


# ------------------------------------------------------------------ images (float tensors N,3,H,W in 0..1)
def to_t(a):
    return torch.from_numpy(np.ascontiguousarray(a)).permute(2, 0, 1)[None].float() / 255


def jpeg(t, q):
    import io
    from PIL import Image
    a = (t[0].permute(1, 2, 0).clamp(0, 1) * 255 + 0.5).byte().cpu().numpy()
    b = io.BytesIO(); Image.fromarray(a).save(b, 'JPEG', quality=q); b.seek(0)
    return to_t(np.asarray(Image.open(b).convert('RGB'))).to(t.device)


def luma(t):
    return 0.299 * t[:, 0:1] + 0.587 * t[:, 1:2] + 0.114 * t[:, 2:3]


def psnr(a, b):
    mse = F.mse_loss(a, b).item()
    return 99.0 if mse < 1e-10 else -10 * np.log10(mse)


def _gauss():
    g = torch.exp(-((torch.arange(11) - 5) ** 2) / (2 * 1.5 ** 2)); g = g / g.sum()
    return (g[:, None] * g[None, :])[None, None]


def ssim(a, b):
    """Gaussian-window SSIM on luma (11x11, sigma 1.5, the usual constants)."""
    w = _gauss().to(a.device)
    a, b = luma(a), luma(b)
    mu_a, mu_b = F.conv2d(a, w), F.conv2d(b, w)
    saa = F.conv2d(a * a, w) - mu_a ** 2
    sbb = F.conv2d(b * b, w) - mu_b ** 2
    sab = F.conv2d(a * b, w) - mu_a * mu_b
    c1, c2 = 0.01 ** 2, 0.03 ** 2
    return (((2 * mu_a * mu_b + c1) * (2 * sab + c2)) / ((mu_a ** 2 + mu_b ** 2 + c1) * (saa + sbb + c2))).mean().item()


def sharp(t):
    k = torch.tensor([[0., 1, 0], [1, -4, 1], [0, 1, 0]], device=t.device)[None, None]
    return F.conv2d(luma(t), k).abs().mean().item()


def to_gt(out, size):
    return F.interpolate(out, size=size, mode='area') if out.shape[-2:] != size else out


# ------------------------------------------------------------------ run
@torch.no_grad()
def run(models_, frames, dev, n_sbs):
    stats = {(n, c): [] for n in ['bicubic'] + list(models_) for c in CONDITIONS}
    sbs = []
    for i, fr in enumerate(frames):
        h, w = fr.shape[0] // 2 * 2, fr.shape[1] // 2 * 2
        gt = to_t(fr[:h, :w]).to(dev)
        lr0 = F.interpolate(gt, scale_factor=0.5, mode='area')
        for cond in CONDITIONS:
            lr = lr0 if cond == 'clean' else jpeg(lr0, 70)
            outs = {'bicubic': F.interpolate(lr, scale_factor=4, mode='bicubic', align_corners=False).clamp(0, 1)}
            for n, m in models_.items():
                outs[n] = m(lr).clamp(0, 1)
            for n, o in outs.items():
                r = to_gt(o, gt.shape[-2:])
                stats[(n, cond)].append((psnr(r, gt), ssim(r, gt), sharp(r) / max(sharp(gt), 1e-9)))
            if i < n_sbs:
                sbs.append((i, cond, lr, outs, gt))
    return stats, sbs


def timing(models_, dev, w=640, h=360, n=10):
    x = torch.rand(1, 3, h, w, device=dev)
    res = {}
    with torch.no_grad():
        for name, m in models_.items():
            for _ in range(2): m(x)
            if dev.type == 'cuda': torch.cuda.synchronize()
            t = time.time()
            for _ in range(n): m(x)
            if dev.type == 'cuda': torch.cuda.synchronize()
            res[name] = (time.time() - t) / n * 1000
    return res


def side_by_side(items, names, out_dir):
    """Crop with the most detail (4x the LR crop = real output pixels); one column per model, GT 2x bicubic last."""
    from PIL import Image, ImageDraw
    paths = []
    for i, cond, lr, outs, gt in items:
        ch, cw = min(90, lr.shape[-2]), min(160, lr.shape[-1])
        lap = F.avg_pool2d(F.conv2d(luma(lr), torch.tensor([[0., 1, 0], [1, -4, 1], [0, 1, 0]], device=lr.device)[None, None]).abs(),
                           (ch, cw), stride=(max(ch // 2, 1), max(cw // 2, 1)))
        idx = int(lap.flatten().argmax()); gy, gx = divmod(idx, lap.shape[-1])
        y0, x0 = gy * max(ch // 2, 1), gx * max(cw // 2, 1)
        cols = []
        for n in ['bicubic'] + list(names):
            cols.append((n, outs[n][..., y0 * 4:(y0 + ch) * 4, x0 * 4:(x0 + cw) * 4]))
        g = gt[..., y0 * 2:(y0 + ch) * 2, x0 * 2:(x0 + cw) * 2]
        cols.append(('original (720p, x2)', F.interpolate(g, scale_factor=2, mode='bicubic', align_corners=False).clamp(0, 1)))
        tiles = []
        for n, c in cols:
            a = (c[0].permute(1, 2, 0) * 255 + 0.5).byte().cpu().numpy()
            im = Image.fromarray(a); ImageDraw.Draw(im).rectangle((0, 0, 7 * len(n) + 8, 14), fill=(0, 0, 0))
            ImageDraw.Draw(im).text((4, 2), n, fill=(255, 255, 255)); tiles.append(im)
        W = sum(t.width for t in tiles[:3]); rows = [tiles[k:k + 3] for k in range(0, len(tiles), 3)]
        sheet = Image.new('RGB', (W, sum(r[0].height for r in rows)))
        yy = 0
        for r in rows:
            xx = 0
            for t in r: sheet.paste(t, (xx, yy)); xx += t.width
            yy += r[0].height
        p = os.path.join(out_dir, f'sbs_{i:02d}_{cond}.png'); sheet.save(p); paths.append(p)
    return paths


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--data', nargs='+', required=True, help='videos / images / folders (>= 720p sources: the frame is the ground truth)')
    ap.add_argument('--model', action='append', required=True, help='name=weights (repeat)')
    ap.add_argument('--out', default='out/compare')
    ap.add_argument('--height', type=int, default=720, help='ground-truth frame height (input = half of it)')
    ap.add_argument('--every', type=int, default=600, help='every Nth video frame (with --per-video: spread over the whole film)'); ap.add_argument('--per-video', type=int, default=24)
    ap.add_argument('--max-frames', type=int, default=48); ap.add_argument('--sbs', type=int, default=4, help='side-by-side sheets')
    a = ap.parse_args()
    dev = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    os.makedirs(a.out, exist_ok=True)
    mods, info = {}, {}
    for spec in a.model:
        name, _, path = spec.partition('=')
        m, desc = load_model(path)
        mods[name] = m.to(dev).eval()
        info[name] = (desc, models.count_params(m), models.macs(m, 640, 360) / 1e9)
    frames = data.load(a.data, a.height, a.every, a.per_video)
    frames = [f for f in frames if f.shape[0] >= a.height]
    if not frames:
        raise SystemExit(f'no frame is {a.height}p or taller: the half-size input would not be 640x360-like')
    step = max(1, len(frames) // a.max_frames); frames = frames[::step][:a.max_frames]
    print(f'{len(frames)} frames, device {dev}', flush=True)
    stats, sbs = run(mods, frames, dev, a.sbs)
    ms = timing(mods, dev)
    names = ['bicubic'] + list(mods)
    lines = [f'{len(frames)} frames of {a.height}p, input = half size (jpeg70 = JPEG quality 70), result shrunk to {a.height}p; device {dev}',
             f'{"model":10s} {"params":>9s} {"GMAC@640x360":>12s} {"GPU ms":>7s}  ' + '  '.join(f'{c + " PSNR":>11s} {"SSIM":>6s} {"detail":>6s}' for c in CONDITIONS)]
    res = {}
    for n in names:
        row = f'{n:10s} ' + (f'{info[n][1]:9d} {info[n][2]:12.1f} {ms[n]:7.1f}  ' if n in mods else f'{"":9s} {"":12s} {"":7s}  ')
        for c in CONDITIONS:
            v = np.mean(stats[(n, c)], axis=0)
            row += f'{v[0]:11.2f} {v[1]:6.4f} {v[2]:6.2f}  '
            res[f'{n}/{c}'] = dict(psnr=float(v[0]), ssim=float(v[1]), detail=float(v[2]))
        lines.append(row)
    lines += ['', 'models: ' + '; '.join(f'{n} = {info[n][0]}' for n in mods),
              'GPU ms = desktop GPU (or CPU), not the phone; the phone budget is 41.7 ms (24 fps) / 33.3 ms (30 fps) per frame.']
    paths = side_by_side(sbs, list(mods), a.out)
    open(os.path.join(a.out, 'report.txt'), 'w').write('\n'.join(lines) + '\n')
    json.dump(dict(frames=len(frames), results=res, gpu_ms=ms, models={n: info[n][0] for n in mods}), open(os.path.join(a.out, 'report.json'), 'w'), indent=1)
    print('\n'.join(lines)); print('sheets:', len(paths), 'in', a.out)


if __name__ == '__main__':
    main()
