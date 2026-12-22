"""Untrained timing pack for SR Bench (plan 3.0): how long each ladder network takes on the phone's NPU, before any training.

  python untrained.py --pack out/untrained                       (synthetic calibration frames, nothing downloaded)
  python untrained.py --pack out/untrained --frames calib.rgb:320x180

Only TIME is measured with these models, never quality: the weights are random (seeded, so every run makes the same files).
NPU time depends on the graph and the precision, not on the weight values, as long as the graph is the one a trained model would
have. So nothing is zeroed and every PReLU slope is drawn per channel from uniform(0.05, 0.45): with equal constants the legacy
ONNX exporter may merge them and the graph would no longer be the trained one's.

Writes into the pack (the layout tools/srq/build_bench.sh reads with LADDER_DIR):
  time/<name>-<W>x<H>-a8w8.onnx    W8A8 MinMax video model, output 2560x1440, float output (like SR Bench's history)
  time/<name>-<W>x<H>-a8w8u8.onnx  the same with uint8 output (tools/srq/u8_output.py), as the player runs it
  acc/, meta/                      what export.py writes (build_bench.sh needs acc/*.onnx); no accuracy candidates: random weights
  ladder.json                      timing list: the untrained x4v3 control (x4v3u) first, then small to large
  ladder-pack.zip                  all of the above, for a release or sr-bench.yml
Models: x4v3u at 640x360 (x4v3's layers: compare its phone time with the real x4v3 to see that random weights time the same),
lite and lite_s at 640x360 (SrPolicy tries them before x4v3 there) and their preset sizes, unshuf720 at 1280x720, EfRLFN at
640x360, 854x480, 960x540 and 1174x660. Never named *-a8w8qat.onnx: that name means a trained student to the app (SrPolicy).
"""
import argparse, json, os, subprocess, sys, tempfile, zipfile
import numpy as np
import torch

HERE = os.path.dirname(os.path.abspath(__file__))
SRQ = os.path.dirname(HERE); ROOT = os.path.dirname(os.path.dirname(SRQ))
sys.path[:0] = [HERE, SRQ]
import models, efrlfn  # noqa: E402

# name -> (models.build arch, cfg, input sizes); x4v3u = SRVGGNetCompact 64 ch x 32 convs, exactly x4v3's layers
STUDENTS = {
    'x4v3u': ('litesr', dict(num_feat=64, num_conv=32), [(640, 360)]),
    'lite': ('lite', {}, [(640, 360)] + models.PRESETS['lite'][2]),
    'lite_s': ('lite_s', {}, [(640, 360)] + models.PRESETS['lite_s'][2]),
    'unshuf720': ('unshuf720', {}, models.PRESETS['unshuf720'][2]),
}
CONTROL = 'x4v3u'
EFRLFN_SIZES = [(640, 360), (854, 480), (960, 540), (1174, 660)]
OUT_H, OUT_W = 1440, 2560


def synth(w, h, n, path, seed=0):
    """n rgb24 frames: gradients + flat rectangles + light noise. Small frames keep calibration cheap (full size costs GBs)."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    fr = []
    for _ in range(n):
        img = np.stack([(xx / w) * rng.uniform(50, 255) + (yy / h) * rng.uniform(-50, 50) + rng.uniform(0, 80) for _ in range(3)], -1)
        for _ in range(40):
            x0, y0 = rng.integers(0, w - 8), rng.integers(0, h - 8)
            img[y0:y0 + rng.integers(4, h // 3), x0:x0 + rng.integers(4, w // 3)] = rng.uniform(0, 255, 3)
        img += rng.normal(0, 4, img.shape)
        fr.append(np.clip(img, 0, 255).astype(np.uint8))
    np.stack(fr).tofile(path)
    return f'{path}:{w}x{h}'


def randomize(m):
    """Default conv init (random, biases too) + every PReLU slope per channel from uniform(0.05, 0.45)."""
    with torch.no_grad():
        for mod in m.modules():
            if isinstance(mod, torch.nn.PReLU):
                mod.weight.uniform_(0.05, 0.45)
    return m.eval()


def mac64(m):
    """Conv MACs of a 64x64 input; every conv keeps the frame grid (padding 'same'), so MACs grow exactly with the pixel count."""
    return models.macs(m, 64, 64)


def run(cmd):
    subprocess.run([sys.executable] + cmd, check=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--pack', required=True, help='output folder (must be new or empty)')
    ap.add_argument('--frames', help='calibration frames raw rgb24, path.rgb:WxH (even W and H); default: 4 synthetic 320x180 frames')
    ap.add_argument('--seed', type=int, default=0)
    a = ap.parse_args()
    if os.path.isdir(a.pack) and os.listdir(a.pack):
        sys.exit(f'{a.pack} is not empty: export.py adds to a pack, old files would join the timing list')
    os.makedirs(a.pack, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix='untrained')
    frames = a.frames or synth(320, 180, 4, os.path.join(tmp, 'calib.rgb'), a.seed)
    gmac, meta = {}, {}

    for i, (name, (arch, cfg, sizes)) in enumerate(STUDENTS.items()):
        torch.manual_seed(a.seed * 100 + i)
        m, d, cls = models.build(arch, **cfg)
        randomize(m)
        ck = os.path.join(tmp, name + '.pt')  # export.py's checkpoint format (distill.py), thrown away after the export
        torch.save({'arch': arch, 'cfg': d, 'model': m.state_dict(), 'ema': None, 'step': 0, 'best': None}, ck)
        run([os.path.join(HERE, 'export.py'), '--ckpt', ck, '--name', name, '--pack', a.pack, '--frames', frames,
             '--sizes', ','.join(f'{w}x{h}' for w, h in sizes)])
        for w, h in sizes:
            gmac[f'{name}-{w}x{h}'] = mac64(m) * w * h / 64 / 64 / 1e9

    torch.manual_seed(a.seed * 100 + len(STUDENTS))
    e = efrlfn.EfRLFN().eval()
    for w, h in EFRLFN_SIZES:
        x4 = efrlfn.export_onnx(e, w, h, os.path.join(tmp, f'efrlfn-{w}x{h}.x4.onnx'))
        fl = os.path.join(tmp, f'efrlfn-{w}x{h}-float.onnx')
        run([os.path.join(ROOT, 'tools', 'fix_model.py'), x4, fl, str(h), str(w), str(OUT_H), str(OUT_W)])
        run([os.path.join(SRQ, 'quantize.py'), '--act', '8', '--frames', frames, f'{fl}:' + os.path.join(a.pack, 'time', f'efrlfn-{w}x{h}-a8w8.onnx')])
        gmac[f'efrlfn-{w}x{h}'] = mac64(e) * w * h / 64 / 64 / 1e9
    meta['efrlfn'] = {'arch': 'efrlfn', 'cls': 'EfRLFN', 'params': models.count_params(e), 'sizes': EFRLFN_SIZES}

    tdir = os.path.join(a.pack, 'time')
    for f in sorted(os.listdir(tdir)):
        if f.endswith('-a8w8qat.onnx'):
            sys.exit(f'{f}: *-a8w8qat.onnx means a trained student to the app, not allowed in an untrained pack')
        if f.endswith('-a8w8.onnx'):
            run([os.path.join(SRQ, 'u8_output.py'), os.path.join(tdir, f), os.path.join(tdir, f.replace('-a8w8.onnx', '-a8w8u8.onnx'))])

    for f in sorted(os.listdir(os.path.join(a.pack, 'meta'))):
        meta[f[:-5]] = json.load(open(os.path.join(a.pack, 'meta', f)))
    tim = []
    for key in sorted(gmac, key=lambda k: (not k.startswith(CONTROL + '-'), np.prod([int(v) for v in k.rpartition('-')[2].split('x')]), gmac[k])):
        w, h = (int(v) for v in key.rpartition('-')[2].split('x'))
        for kind in ('a8w8', 'a8w8u8'):
            f = f'{key}-{kind}.onnx'
            assert os.path.exists(os.path.join(tdir, f)), f
            tim.append({'file': f, 'backend': 'htp', 'size': [w, h], 'gmac': round(gmac[key], 1)})
    json.dump({'candidates': [], 'timing': tim, 'meta': meta,
               'untrained': {'seed': a.seed, 'note': 'random weights: NPU time only, quality means nothing'}},
              open(os.path.join(a.pack, 'ladder.json'), 'w'), indent=1)

    zp = os.path.join(a.pack, 'ladder-pack.zip')
    names = [f'{d}/{f}' for d in ('acc', 'time', 'meta') for f in sorted(os.listdir(os.path.join(a.pack, d)))] + ['ladder.json']
    with zipfile.ZipFile(zp, 'w') as z:  # fixed dates: the same seed gives the same zip, byte for byte
        for n in names:
            z.writestr(zipfile.ZipInfo(n, (1980, 1, 1, 0, 0, 0)), open(os.path.join(a.pack, n), 'rb').read(), zipfile.ZIP_DEFLATED)
    print(f'{len(tim)} timing models ({CONTROL} first):')
    for t in tim:
        print(f'  {t["file"]:34s} {t["size"][0]}x{t["size"][1]}  {t["gmac"]:6.1f} GMAC')
    print('wrote', zp, f'{os.path.getsize(zp) / 1e6:.1f} MB')


if __name__ == '__main__':
    main()
