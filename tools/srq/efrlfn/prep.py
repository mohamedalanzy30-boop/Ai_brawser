"""x4 training pairs from the open films: HR 192 px RGB, LR 48 px RGB after downscale and a codec round trip, as in streamed video.
Big Buck Bunny is not used at all, and no clip within 20 s of a Tears of Steel test clip."""
import subprocess, random, json, os
import numpy as np
from multiprocessing import Pool
S = os.environ['EFRLFN_WORK']; D = S + '/data/x4'
FILMS = {'tos': (1920, 800, 730, 300), 'ed': (1920, 1080, 645, 100), 'glass': (1920, 1080, 185, 55), 'cam2': (1920, 1080, 135, 50), 'cam3': (1920, 1080, 140, 55)}
HP, LP, PER = 192, 48, 14

def raw(cmd, inp=None): return subprocess.run(cmd, input=inp, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True).stdout
def read(film, t, n, w, h, vf=None):
    W, H = FILMS[film][:2]
    a = raw(['ffmpeg', '-v', 'error', '-threads', '1', '-ss', f'{t:.3f}', '-i', f'{S}/films/{film}.mp4', '-frames:v', str(n), '-vf', (vf or f'scale={w}:{h}:flags=lanczos+accurate_rnd:in_color_matrix=bt709') + ',format=rgb24', '-f', 'rawvideo', '-'])
    return np.frombuffer(a, np.uint8).reshape(-1, h, w, 3)

def test_times():
    """where the 6 Tears of Steel test clips sit in the film"""
    a = np.frombuffer(raw(['ffmpeg', '-v', 'error', '-i', f'{S}/films/tos.mp4', '-vf', 'scale=96:40:flags=area,format=gray', '-f', 'rawvideo', '-']), np.uint8).reshape(-1, 40, 96).astype(np.float32)
    z = np.load(S + '/data/film-val/film/val.npz'); out = {}
    for k in z.files:
        if k.startswith('hr_tos') and k.endswith('_1'):
            q = z[k][:800].reshape(40, 20, 96, 20).mean((1, 3)); e = ((a - q) ** 2).mean((1, 2)); i = int(e.argmin()); out[k] = (i / 24, float(e[i]))
    return out

def job(a):
    film, i, seed, bad = a; r = random.Random(seed); g = np.random.default_rng(seed); W, H, dur, _ = FILMS[film]
    while True:
        t = r.uniform(12, dur - 12)
        if film != 'tos' or all(abs(t - b) > 20 for b in bad): break
    s = r.choice([1, 1, 1, 2 / 3]); w, h = int(W * s) // 32 * 32, int(H * s) // 32 * 32
    hr = read(film, t, 10, w, h)
    if len(hr) < 10 or hr[0].std() < 6: return None
    lw, lh = w // 4, h // 4; kern = r.choice(['bicubic', 'bicubic', 'lanczos', 'area', 'bilinear'])
    codec = r.choices(['h264', 'vp9', 'av1', 'none'], [.6, .22, .08, .1])[0]
    args = {'h264': ['-c:v', 'libx264', '-preset', 'fast', '-crf', str(r.randint(17, 31))], 'vp9': ['-c:v', 'libvpx-vp9', '-cpu-used', '5', '-b:v', '0', '-crf', str(r.randint(22, 42))],
            'av1': ['-c:v', 'libsvtav1', '-preset', '9', '-crf', str(r.randint(22, 42)), '-svtav1-params', 'lp=1'], 'none': ['-c:v', 'ffv1']}[codec]
    fmt = 'yuv444p' if codec == 'none' else 'yuv420p'
    enc = raw(['ffmpeg', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{w}x{h}', '-r', '24', '-i', '-', '-vf', f'scale={lw}:{lh}:flags={kern}+accurate_rnd+full_chroma_int:out_color_matrix=bt709:out_range=tv,format={fmt}', *args, '-threads', '1', '-f', 'matroska', '-'], hr.tobytes())
    lr = np.frombuffer(raw(['ffmpeg', '-v', 'error', '-threads', '1', '-i', '-', '-vf', 'scale=in_color_matrix=bt709:in_range=tv:flags=bicubic+accurate_rnd+full_chroma_int,format=rgb24', '-f', 'rawvideo', '-'], enc), np.uint8).reshape(-1, lh, lw, 3)
    if len(lr) != 10: return None
    X, Y = [], []
    for f in (0, 4, 9):
        y = hr[f].mean(2); e = np.abs(np.diff(y, axis=0))[:, 1:] + np.abs(np.diff(y, axis=1))[1:]; c = np.zeros((h, w)); c[1:, 1:] = e.cumsum(0).cumsum(1)
        a, b = g.integers(0, lh - LP + 1, 120), g.integers(0, lw - LP + 1, 120); A, B = a * 4, b * 4
        p = c[np.minimum(A + HP, h - 1), np.minimum(B + HP, w - 1)] - c[A, np.minimum(B + HP, w - 1)] - c[np.minimum(A + HP, h - 1), B] + c[A, B]; p = p + p.mean() * .25 + 1e-3
        for q in g.choice(120, PER, replace=False, p=p / p.sum()):
            X.append(lr[f, a[q]:a[q] + LP, b[q]:b[q] + LP]); Y.append(hr[f, A[q]:A[q] + HP, B[q]:B[q] + HP])
    return np.stack(X), np.stack(Y), (film, round(t, 1), w, codec, args[-1], kern)

if __name__ == '__main__':
    os.makedirs(D, exist_ok=True); tt = test_times(); print(tt, flush=True); bad = [v[0] for v in tt.values()]; json.dump(tt, open(D + '/test_times.json', 'w'))
    jobs = [(f, i, hash((n, i)) & 0xffffffff, bad) for n, f in enumerate(FILMS) for i in range(FILMS[f][3])]; random.Random(1).shuffle(jobs)
    N = len(jobs) * 3 * PER; X = np.lib.format.open_memmap(D + '/lr.npy', 'w+', np.uint8, (N, LP, LP, 3)); Y = np.lib.format.open_memmap(D + '/hr.npy', 'w+', np.uint8, (N, HP, HP, 3)); n = 0; log = []
    with Pool(4) as p:
        for k, r in enumerate(p.imap_unordered(job, jobs)):
            if r is None: continue
            X[n:n + len(r[0])], Y[n:n + len(r[0])] = r[0], r[1]; n += len(r[0]); log.append(r[2])
            if k % 60 == 0: print(k, len(jobs), n, flush=True)
    json.dump({'n': n, 'clips': log}, open(D + '/meta.json', 'w')); print('done', n, flush=True)
