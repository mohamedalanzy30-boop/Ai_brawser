"""Colour test on film clips the training never saw: 6 of Tears of Steel (8 frames in a row) and Big Buck Bunny frames.
PSNR/SSIM on luma, detail (1 = as sharp as the original), LPIPS-Alex (lower = looks closer), shimmer (change between frames where the film itself stands still)."""
import json, collections
from common import *
import onnx
from onnx import numpy_helper
from prep import read
class LPIPS:
    def __init__(s):
        w = {i.name: torch.from_numpy(numpy_helper.to_array(i).copy()) for i in onnx.load(S + '/dl/alexnet-torch.onnx').graph.initializer if i.name.startswith('features')}
        s.c = [(w[f'features.{i}.weight'], w[f'features.{i}.bias'], st, p, pool) for i, st, p, pool in ((0, 4, 2, 0), (3, 1, 2, 1), (6, 1, 1, 1), (8, 1, 1, 0), (10, 1, 1, 0))]
        _l = np.load(S + '/w/lpips_alex.npz'); s.l = [torch.from_numpy(_l[k]) for k in sorted(_l.files)]
    def f(s, x):
        x = (x * 2 - 1 - torch.tensor([-.030, -.088, -.188]).view(1, 3, 1, 1)) / torch.tensor([.458, .448, .450]).view(1, 3, 1, 1); r = []
        for w, b, st, p, pool in s.c:
            if pool: x = F.max_pool2d(x, 3, 2)
            x = F.relu(F.conv2d(x, w, b, st, p)); r.append(x / (x.pow(2).sum(1, keepdim=True).sqrt() + 1e-10))
        return r
    def __call__(s, a, b): return float(sum((F.conv2d((x - y) ** 2, l)).mean() for x, y, l in zip(s.f(a), s.f(b), s.l)))
def load():
    out = []; T = json.load(open(S + '/data/x4/test_times.json'))
    for k, (t, _) in sorted(T.items()): out.append(('film', read('tos', t - .02, 3, 1920, 800)[:, :800, 320:1600]))
    z = np.load(S + '/data/film-val/film/val.npz')
    for i in range(8): out.append(('anim', np.repeat(np.stack([z[f'hr_bbb_clip{i:02d}_{j}'][140:940, 320:1600] for j in range(3)])[..., None], 3, -1)))
    return out
def small(hr):
    x = torch.from_numpy(hr.copy()).permute(0, 3, 1, 2).float()
    return F.interpolate(x, scale_factor=.25, mode='bicubic', antialias=True).clamp(0, 255).round().byte().permute(0, 2, 3, 1).numpy()
if __name__ == '__main__':
    M = {'bicubic': bicubic}; args = sys.argv[1:]; crfs = (23,)
    if '--old' in args: args.remove('--old'); M.update(x4v3=x4v3(), lsdir=lsdir(), efrlfn=efrlfn())
    for a in args: n, p = a.split('='); M[n] = efrlfn(p)
    L = LPIPS(); R = collections.defaultdict(list)
    with torch.no_grad():
        for kind, hr in load():
            H = torch.from_numpy(hr.copy()).permute(0, 3, 1, 2).float() / 255; hy = luma(H)
            for crf in crfs:
                x = torch.from_numpy(h264(small(hr), crf).copy()).permute(0, 3, 1, 2).float() / 255
                for n, f in M.items():
                    y = f(x).clamp(0, 1); yy = luma(y); m = len(hr) // 2; st = (hy[1:] - hy[:-1]).abs(); st = F.max_pool2d(st[:, None], 9, 1, 4)[:, 0] < 6
                    R[kind, crf, n].append((psnr(yy[m], hy[m]), ssim(yy[m], hy[m]), *detail(yy[m], hy[m]), L(y[m:m+1], H[m:m+1]), float((yy[1:] - yy[:-1]).abs()[st].mean()) if st.any() else np.nan, float((y.mean((0, 2, 3)) - H.mean((0, 2, 3))).abs().max()) * 255))
    print('                      PSNR   SSIM  detail corr  LPIPS shimmer colour-shift')
    for k in ('film', 'anim'):
        for c in crfs:
            for n in M: v = np.nanmean(R[k, c, n], 0); print(f'{k} crf {c} {n:10s} {v[0]:6.2f} {v[1]:.4f} {v[2]:5.2f} {v[3]:5.2f} {v[4]:.4f} {v[5]:6.3f} {v[6]:5.2f}')
