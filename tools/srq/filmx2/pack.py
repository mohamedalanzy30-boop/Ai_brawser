"""Quantize the film x2 model (README.md) for the app and for SR Bench: A16W8, 8-bit output.

  python pack.py --frames calib.rgb:640x360 --app android/app/src/main/assets/model   the two files the player opens
  python pack.py --frames calib.rgb:640x360 --pack OUT                                a pack for SR Bench

--app writes film_x2-1280x720-a16w8.onnx (8-bit output) and film_x2-1280x720.onnx (float, for fp16 when A16W8 does not open).
--pack writes the layout tools/srq/build_bench.sh reads with LADDER_DIR: acc/ (64x64: float and A16W8), time/ (the app's own two
files) and ladder.json. Both stop if A16W8 is below MIN_PSNR against the float model (ORT CPU, calibration frames).
W8A8 is not used: 30 dB against the float model with these ranges (CI, 2026-12-28).
"""
import argparse, json, os, subprocess, sys, tempfile
import numpy as np
import onnx
import onnxruntime as ort

HERE = os.path.dirname(os.path.abspath(__file__))
SRQ = os.path.dirname(HERE)
NAME, W, H = 'film_x2', 1280, 720
SRC = os.path.join(HERE, f'{NAME}-{W}x{H}.onnx')
MIN_PSNR = 45.0  # the 8-bit output alone gives 59 dB; the ladder asks for 37


def resized(w, h, dst):
    """The same network for another input size: only the declared input and output sizes change."""
    m = onnx.load(SRC)
    for value, dims in ((m.graph.input[0], (1, 3, h, w)), (m.graph.output[0], (1, 3, 2 * h, 2 * w))):
        for d, v in zip(value.type.tensor_type.shape.dim, dims):
            d.dim_value = v
    del m.metadata_props[:]  # ONNX Runtime 1.29's qnn_preprocess_model fails on a model that has any
    onnx.checker.check_model(m, full_check=True)
    onnx.save(m, dst)
    return dst


def with_extremes(frames, dst):
    """The frames plus one of random black, white and coloured 8x8 blocks: the ranges then cover every picture, not these alone."""
    _, h, w, _ = frames.shape
    blocks = np.random.default_rng(0).integers(0, 2, (h // 8, w // 8, 3), np.uint8) * 255
    np.concatenate([frames, blocks.repeat(8, 0).repeat(8, 1)[None]]).tofile(dst)
    return dst


def run(path, x):
    y = ort.InferenceSession(path, providers=['CPUExecutionProvider']).run(None, {'input': x})[0]
    return y / np.float32(255) if y.dtype == np.uint8 else y


def u8(src, dst):
    subprocess.run([sys.executable, os.path.join(SRQ, 'u8_output.py'), src, dst], check=True)
    return dst


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--frames', required=True, help='calibration frames, raw rgb24 path.rgb:WxH (sides divisible by 8)')
    ap.add_argument('--app', help="the app's model folder")
    ap.add_argument('--pack', help='folder for the SR Bench pack')
    a = ap.parse_args()
    if not a.app and not a.pack:
        ap.error('--app or --pack')
    path, _, size = a.frames.rpartition(':')
    cw, ch = map(int, size.split('x'))
    frames = np.fromfile(path, np.uint8).reshape(-1, ch, cw, 3)
    tmp = tempfile.mkdtemp(prefix='filmx2')
    t = lambda name: os.path.join(tmp, name)
    # ranges measured once, at the size of the frames, and written into every size
    f_cal, f_64, f_app = resized(cw, ch, t('cal.onnx')), resized(64, 64, t('64.onnx')), resized(W, H, t('app.onnx'))
    subprocess.run([sys.executable, os.path.join(SRQ, 'quantize.py'), '--act', '16', '--calib-model', f_cal,
                    '--frames', f'{with_extremes(frames, t("frames.rgb"))}:{cw}x{ch}',
                    *(f'{f}:{f}.q' for f in (f_cal, f_64, f_app))], check=True, stdout=subprocess.DEVNULL)
    q_cal, q_app = u8(f_cal + '.q', t('cal-u8.onnx')), u8(f_app + '.q', t('app-u8.onnx'))

    psnr = []
    for f in frames[::max(1, len(frames) // 4)]:
        x = (f.astype(np.float32) / 255).transpose(2, 0, 1)[None]
        psnr.append(-10 * np.log10(np.mean((run(q_cal, x) - run(f_cal, x)) ** 2)))
    print(f'{NAME} A16W8, 8-bit output, against float: min {min(psnr):.1f} dB, mean {np.mean(psnr):.1f} dB', flush=True)
    if min(psnr) < MIN_PSNR:
        sys.exit(f'error: A16W8 is below {MIN_PSNR} dB')
    for f in (q_app, f_app):  # both open and give the player's picture size
        y = run(f, np.full((1, 3, H, W), 0.5, np.float32))
        assert y.shape == (1, 3, 2 * H, 2 * W) and abs(float(y.mean()) - 0.5) < 0.02, (f, y.shape, float(y.mean()))

    def put(src, *dst):
        os.makedirs(os.path.join(*dst[:-1]), exist_ok=True)
        with open(src, 'rb') as i, open(os.path.join(*dst), 'wb') as o:
            o.write(i.read())

    app_files = ((q_app, f'{NAME}-{W}x{H}-a16w8.onnx', 'htp'), (f_app, f'{NAME}-{W}x{H}.onnx', 'htp16'))
    if a.app:
        for src, name, _ in app_files:
            put(src, a.app, name)
    if a.pack:
        for src, name, _ in app_files:
            put(src, a.pack, 'time', name)
        put(f_64, a.pack, 'acc', NAME + '_float.onnx')
        put(f_64 + '.q', a.pack, 'acc', NAME + '_a16w8.onnx')
        ref = {'ref': NAME + '_float.onnx', 'out': [128, 128]}
        json.dump({'candidates': [{'id': NAME + '_a16w8', 'desc': 'film x2, A16W8 (the app)', **ref},
                                  {'id': NAME + '_float', 'desc': 'film x2, NPU fp16', 'backend': 'htp16', **ref}],
                   'timing': [{'file': name, 'backend': backend, 'size': [W, H]} for _, name, backend in app_files]},
                  open(os.path.join(a.pack, 'ladder.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
