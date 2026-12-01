"""Phase 4 acceptance on the desktop (a PREDICTION: the phone run in SR Bench is the one that counts).

1. Accuracy of every ladder candidate in the pack (acc/<name>_mm.onnx, acc/<name>_qat.onnx; 64x64 inputs of tools/srq/testset.py):
   4x4 pattern amplitude (tools/srq/metrics.py) and PSNR vs the student's OWN float model. Runs on the HTP simulator
   (onnxruntime-qnn, v79 = S25 Ultra and v68 = SD 888) when --htp-py points to that venv's python, else ORT CPU (= v68 numerics,
   NOT the v79 Conv+PReLU fusion; said so in the table). Gate: max amplitude <= 1.0 and min PSNR >= 37 dB.
2. Side by side vs the app's GPU path: GlPresenter.progDirect (Catmull-Rom + contrast-adaptive sharpening, clamped to the
   4-neighbour min/max) re-implemented in numpy below, the teacher x4v3 with the app's tail (what the app would show if x4v3 were
   fast enough), and the student's W8A8 video model (ORT CPU). An image of at least 2560x1440 is the ground truth: it is
   downscaled (area) to the source size first, and every path gets a PSNR vs the original.

  python eval.py --pack out/pack --images photo1.jpg photo2.png --out out/eval [--htp-py .venv-qnn/bin/python] [--teacher x4v3.pth]
Writes out/eval/report.txt, out/eval/sbs_<image>_<model>.png
"""
import argparse, json, os, subprocess, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SRQ = os.path.dirname(HERE)
sys.path[:0] = [HERE, SRQ]
import metrics, testset  # noqa: E402

OUT_W, OUT_H = 2560, 1440


# ------------------------------------------------------------------ accuracy (runs under the HTP-simulator python too: no torch)
def accuracy(pack, names, photos, backend):
    import onnxruntime as ort
    inputs = testset.synthetic()
    if photos:
        inputs.update({'cam_' + k: v for k, v in testset.crops_from_photos(photos).items()})
    if backend.startswith('htp'):
        os.environ['HTP_ARCH'] = backend[3:]
        import htp_sim
        mk = lambda m: htp_sim.session(m, True, backend[3:])
    else:
        mk = lambda m: ort.InferenceSession(m, providers=['CPUExecutionProvider'])
    cpu = lambda m: ort.InferenceSession(m, providers=['CPUExecutionProvider'])
    run = lambda s, x: s.run(None, {s.get_inputs()[0].name: x.transpose(2, 0, 1)[None].astype(np.float32)})[0]
    res = {}
    for n in names:
        acc = os.path.join(pack, 'acc')
        fs = cpu(os.path.join(acc, f'{n}_float.onnx'))
        ref = {k: run(fs, v) for k, v in inputs.items()}
        res[f'{n}_float'] = {'max_amp': max(metrics.pattern_amplitude(r) for r in ref.values()), 'min_psnr': float('inf'), 'per': {}}
        for kind in ('mm', 'qat'):
            p = os.path.join(acc, f'{n}_{kind}.onnx')
            if not os.path.exists(p):
                continue
            s = mk(p); per = {}
            for k, v in inputs.items():
                y = run(s, v); per[k] = (metrics.pattern_amplitude(y), metrics.psnr(y, ref[k]))
            res[f'{n}_{kind}'] = {'max_amp': max(a for a, _ in per.values()), 'min_psnr': min(p_ for _, p_ in per.values()), 'per': per}
    return res


# ------------------------------------------------------------------ the app's GPU path (GlPresenter.progDirect) in numpy
def _tex(img, u, v):
    """GL_LINEAR + CLAMP_TO_EDGE texture fetch at normalized coords (u, v arrays) of an HxWx3 float image."""
    H, W = img.shape[:2]
    x = u * W - 0.5; y = v * H - 0.5
    x0 = np.floor(x); y0 = np.floor(y); fx = (x - x0)[..., None]; fy = (y - y0)[..., None]
    x0 = x0.astype(np.int64); y0 = y0.astype(np.int64)
    xa, xb = np.clip(x0, 0, W - 1), np.clip(x0 + 1, 0, W - 1)
    ya, yb = np.clip(y0, 0, H - 1), np.clip(y0 + 1, 0, H - 1)
    return (img[ya, xa] * (1 - fx) + img[ya, xb] * fx) * (1 - fy) + (img[yb, xa] * (1 - fx) + img[yb, xb] * fx) * fy


def gpu_path(src, ow=OUT_W, oh=OUT_H):
    """src HxWx3 float 0..1 -> oh x ow x 3: Catmull-Rom (9 bilinear taps) clamped to the 4-neighbour min/max, then CAS."""
    H, W = src.shape[:2]
    tx, ty = 1.0 / W, 1.0 / H
    u, v = np.meshgrid((np.arange(ow) + 0.5) / ow, (np.arange(oh) + 0.5) / oh)
    T = lambda du, dv: _tex(src, u + du, v + dv)
    b = T(0, 0); n = T(0, ty); s = T(0, -ty); e = T(tx, 0); w = T(-tx, 0)
    mn = np.minimum(b, np.minimum(np.minimum(n, s), np.minimum(e, w)))
    mx = np.maximum(b, np.maximum(np.maximum(n, s), np.maximum(e, w)))
    spx, spy = u / tx, v / ty
    t1x, t1y = np.floor(spx - 0.5) + 0.5, np.floor(spy - 0.5) + 0.5
    fx, fy = spx - t1x, spy - t1y

    def wts(f):
        return f * (-0.5 + f * (1.0 - 0.5 * f)), 1.0 + f * f * (-2.5 + 1.5 * f), f * (0.5 + f * (2.0 - 1.5 * f)), f * f * (-0.5 + 0.5 * f)
    w0x, w1x, w2x, w3x = wts(fx); w0y, w1y, w2y, w3y = wts(fy)
    w12x, w12y = w1x + w2x, w1y + w2y
    px = [(t1x - 1) * tx, (t1x + w2x / w12x) * tx, (t1x + 2) * tx]
    py = [(t1y - 1) * ty, (t1y + w2y / w12y) * ty, (t1y + 2) * ty]
    wx = [w0x[..., None], w12x[..., None], w3x[..., None]]; wy = [w0y[..., None], w12y[..., None], w3y[..., None]]
    c = sum(sum(_tex(src, px[i], py[j]) * wx[i] for i in range(3)) * wy[j] for j in range(3))
    c = np.clip(c, mn, mx)
    amp = np.sqrt(np.clip(np.minimum(mn, 2.0 - mx) / np.maximum(mx, 1e-4), 0, 1))
    k = -amp / (0.5 * 8 + 0.5 * 5)  # mix(8., 5., 0.5)
    return np.clip((c + (n + s + e + w) * k) / (1 + 4 * k), 0, 1)


# ------------------------------------------------------------------ models on full frames
def teacher_app(src, pth):
    """x4v3 x4, then the app's tail (tools/fix_model.py): 2x2 average when shrinking below 0.75, bilinear to 2560x1440."""
    import torch
    import torch.nn.functional as F
    import net
    t = net.load(pth)
    torch.set_num_threads(os.cpu_count() or 4)
    with torch.no_grad():
        y = t(torch.from_numpy(src.transpose(2, 0, 1)[None].copy()).float())
        if OUT_H / y.shape[2] < 0.75:
            y = F.avg_pool2d(y, 2)
        if y.shape[2:] != (OUT_H, OUT_W):
            y = F.interpolate(y, size=(OUT_H, OUT_W), mode='bilinear', align_corners=False)
    return np.clip(y[0].numpy().transpose(1, 2, 0), 0, 1)


def onnx_frame(model, src):
    import onnxruntime as ort
    s = ort.InferenceSession(model, providers=['CPUExecutionProvider'])
    y = s.run(None, {s.get_inputs()[0].name: src.transpose(2, 0, 1)[None].astype(np.float32)})[0]
    return np.clip(y[0].transpose(1, 2, 0), 0, 1)


def load_image(path):
    from PIL import Image
    return Image.open(path).convert('RGB')


def cover(im, w, h):
    """Scale + centre-crop a PIL image to exactly w x h (area filter when shrinking)."""
    from PIL import Image
    s = max(w / im.width, h / im.height)
    r = im.resize((max(w, round(im.width * s)), max(h, round(im.height * s))), Image.BOX if s < 1 else Image.BICUBIC)
    x, y = (r.width - w) // 2, (r.height - h) // 2
    return r.crop((x, y, x + w, y + h))


def regions(img, cw, ch):
    """Most detailed (largest mean luma gradient: edges and texture, not just two flat colours) and flattest (lowest luma std)
    cw x ch windows of the output."""
    L = img @ metrics.LUMA
    G = np.zeros_like(L); G[:, 1:] += np.abs(np.diff(L, axis=1)); G[1:] += np.abs(np.diff(L, axis=0))
    best, flat = None, None
    for y in range(0, img.shape[0] - ch + 1, ch // 2):
        for x in range(0, img.shape[1] - cw + 1, cw // 2):
            g, s = G[y:y + ch, x:x + cw].mean(), L[y:y + ch, x:x + cw].std()
            if best is None or g > best[0]: best = (g, y, x)
            if flat is None or s < flat[0]: flat = (s, y, x)
    return [('detail', best[1], best[2]), ('flat', flat[1], flat[2])]


def figure(cols, path, cw=480, ch=270, zoom=2):
    """cols: [(label, HxWx3 float at 2560x1440)] -> PNG grid: one row per region, one column per path, crops zoomed (nearest)."""
    from PIL import Image, ImageDraw
    regs = regions(cols[-1][1], cw, ch)
    tw, th, lab = cw * zoom, ch * zoom, 28
    canvas = Image.new('RGB', (tw * len(cols), (th + lab) * len(regs)), (24, 24, 24))
    d = ImageDraw.Draw(canvas)
    for r, (rn, y, x) in enumerate(regs):
        for c, (name, img) in enumerate(cols):
            tile = Image.fromarray(np.round(img[y:y + ch, x:x + cw] * 255).astype(np.uint8)).resize((tw, th), Image.NEAREST)
            canvas.paste(tile, (c * tw, r * (th + lab) + lab))
            d.text((c * tw + 8, r * (th + lab) + 6), f'{name}  [{rn} {x},{y}]', fill=(255, 255, 255))
    canvas.save(path)
    return regs


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--pack', required=True); ap.add_argument('--names', nargs='*', help='default: all in ladder.json meta')
    ap.add_argument('--photos', nargs='*', default=[], help='camera photos: flattest 64x64 crops join the accuracy inputs')
    ap.add_argument('--images', nargs='*', default=[], help='side-by-side images (>= 2560x1440 = ground truth)')
    ap.add_argument('--teacher', default=os.path.join(HERE, 'out', 'realesr-general-x4v3.pth'))
    ap.add_argument('--htp-py', default='', help='python of a venv with onnxruntime-qnn (HTP simulator); empty = auto (.venv-qnn) / ORT CPU')
    ap.add_argument('--out', required=True)
    ap.add_argument('--acc-only', default='', help=argparse.SUPPRESS)  # internal: backend name, prints JSON
    a = ap.parse_args()
    names = a.names or list(json.load(open(os.path.join(a.pack, 'ladder.json')))['meta'])
    if a.acc_only:
        print('JSON' + json.dumps(accuracy(a.pack, names, a.photos, a.acc_only))); return

    os.makedirs(a.out, exist_ok=True)
    rep = open(os.path.join(a.out, 'report.txt'), 'w')

    def say(s=''):
        print(s, flush=True); rep.write(s + '\n'); rep.flush()

    meta = json.load(open(os.path.join(a.pack, 'ladder.json')))['meta']
    say('== Phase 4 ladder: desktop prediction (SR Bench on the S25 Ultra decides) ==')
    say(f'{"model":12s} {"params":>8s}  NPU ms per size (ESTIMATE: measured x4v3 W8A8 x MACs ratio; 24 fps = 41.7, 30 fps = 33.3)')
    for n in names:
        m = meta[n]
        say(f'{n:12s} {m["params"]:8d}  ' + '  '.join(f'{k}: {v} ms' for k, v in m['est_ms'].items()) + f'   (distil val PSNR vs teacher {m.get("val_psnr_vs_teacher") or 0:.2f} dB, step {m["step"]})')

    htp_py = a.htp_py or (os.path.join(HERE, '.venv-qnn', 'bin', 'python') if os.path.exists(os.path.join(HERE, '.venv-qnn', 'bin', 'python')) else '')
    backends = ['htp79', 'htp68'] if htp_py else ['cpu']
    say('\n== Accuracy (64x64 inputs; gate: max amp <= 1.0 and min PSNR vs own float >= 37 dB) ==')
    if not htp_py:
        say('NOTE: no HTP simulator (pip install onnxruntime-qnn in a venv, --htp-py): ORT CPU = v68 numerics, not the S25 Ultra (v79) fusion')
    for be in backends:
        if be == 'cpu':
            r = accuracy(a.pack, names, a.photos, 'cpu')
        else:
            p = subprocess.run([htp_py, os.path.abspath(__file__), '--pack', a.pack, '--out', a.out, '--acc-only', be, '--names', *names]
                               + (['--photos', *a.photos] if a.photos else []), capture_output=True, text=True)
            line = [l for l in p.stdout.splitlines() if l.startswith('JSON')]
            if not line:
                say(f'{be}: HTP simulator failed: {(p.stderr or p.stdout)[-400:]}'); continue
            r = json.loads(line[0][4:])
        say(f'-- {be} --')
        for k, v in r.items():
            ok = v['max_amp'] <= 1.0 and v['min_psnr'] >= 37 if not k.endswith('_float') else None
            say(f'{k:22s} max amp {v["max_amp"]:5.2f}  min PSNR {v["min_psnr"]:6.2f}  {"" if ok is None else ("PASS" if ok else "fail")}  '
                + ' '.join(f'{i}:{x[0]:.2f}/{x[1]:.1f}' for i, x in v['per'].items()))

    if not a.images:
        return
    say('\n== Side by side vs the app GPU path (output 2560x1440; W8A8 on ORT CPU) ==')
    tdir = os.path.join(a.pack, 'time')
    for ip in a.images:
        im = load_image(ip)
        gt = np.asarray(cover(im, OUT_W, OUT_H), np.float32) / 255 if im.width >= OUT_W and im.height >= OUT_H else None
        for n in names:
            for f in sorted(os.listdir(tdir)):
                if not (f.startswith(n + '-') and f.endswith('-a8w8qat.onnx')):
                    continue
                w, h = map(int, f[len(n) + 1:].split('-')[0].split('x'))
                src = np.asarray(cover(im, w, h), np.float32) / 255
                from PIL import Image
                near = np.asarray(Image.fromarray(np.round(src * 255).astype(np.uint8)).resize((OUT_W, OUT_H), Image.NEAREST), np.float32) / 255
                cols = [('source (nearest)', near),
                        ('GPU path (app today)', gpu_path(src)), ('x4v3 float (teacher)', teacher_app(src, a.teacher)),
                        (f'{n} W8A8 QAT', onnx_frame(os.path.join(tdir, f), src))]
                fl = os.path.join(tdir, f.replace('-a8w8qat.onnx', '-float.onnx'))
                if os.path.exists(fl):
                    cols.insert(3, (f'{n} float', onnx_frame(fl, src)))
                if gt is not None:
                    cols.append(('original (ground truth)', gt))
                tag = f'{os.path.splitext(os.path.basename(ip))[0]}_{n}_{w}x{h}'
                png = os.path.join(a.out, f'sbs_{tag}.png')
                figure(cols, png)
                teach = cols[2][1]
                say(f'{tag}: ' + '  |  '.join(f'{c}: vs teacher {metrics.psnr(x, teach):.2f} dB' + (f', vs original {metrics.psnr(x, gt):.2f} dB' if gt is not None else '')
                                                for c, x in cols[1:] if not c.startswith('original')))
                say(f'   -> {png}')


if __name__ == '__main__':
    main()
