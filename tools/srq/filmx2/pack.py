"""SR Bench pack of the film x2 models (README.md): time and accuracy on the phone's NPU, in fp16 and in W8A8.

  python pack.py --pack OUT --frames calib.rgb:640x360

Writes the layout tools/srq/build_bench.sh reads with LADDER_DIR:
  acc/film_<set>_float.onnx               64x64 input, float: the NPU in fp16 against the CPU
  acc/film_<set>_mm.onnx                  64x64 input, W8A8 MinMax, same encodings as the video model
  time/film_<set>-1280x720-<kind>.onnx    video models, float (NPU fp16) and a8w8
  ladder.json
Only one full and one eco set are timed: NPU time depends on the graph, and `general` has the graph of `high`.
Stops if a W8A8 model is below the ladder's 37 dB against its own float model (ORT CPU, calibration frames).
"""
import argparse, json, os, subprocess, sys, tempfile
import numpy as np
import onnx
import onnxruntime as ort

HERE = os.path.dirname(os.path.abspath(__file__))
SETS = {'high': 'clean or lightly compressed film', 'general': 'compressed film',
        'eco_high': 'small network, clean film', 'eco_general': 'small network, compressed film'}
TIMED = ('high', 'eco_high')
W, H = 1280, 720
MIN_PSNR = 37.0  # tools/srq/ladder/README.md, acceptance rule 2


def resized(src, w, h, dst):
    """The same network for another input size: only the declared input and output sizes change."""
    m = onnx.load(src)
    for value, dims in ((m.graph.input[0], (1, 3, h, w)), (m.graph.output[0], (1, 3, 2 * h, 2 * w))):
        for d, v in zip(value.type.tensor_type.shape.dim, dims):
            d.dim_value = v
    del m.metadata_props[:]  # ONNX Runtime 1.29's qnn_preprocess_model fails on a model that has any
    onnx.checker.check_model(m, full_check=True)
    onnx.save(m, dst)
    return dst


def run(path, x):
    return ort.InferenceSession(path, providers=['CPUExecutionProvider']).run(None, {'input': x})[0]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--pack', required=True)
    ap.add_argument('--frames', required=True, help='calibration frames, raw rgb24 path.rgb:WxH')
    a = ap.parse_args()
    acc, tim = os.path.join(a.pack, 'acc'), os.path.join(a.pack, 'time')
    os.makedirs(acc, exist_ok=True); os.makedirs(tim, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix='filmx2')
    path, _, size = a.frames.rpartition(':')
    cw, ch = map(int, size.split('x'))
    frames = np.fromfile(path, np.uint8).reshape(-1, ch, cw, 3)
    cands, times = [], []
    for name, desc in SETS.items():
        src, ident = os.path.join(HERE, f'{name}-{W}x{H}.onnx'), f'film_{name}'
        f64 = resized(src, 64, 64, os.path.join(acc, ident + '_float.onnx'))
        mm64 = os.path.join(acc, ident + '_mm.onnx')
        fcal = resized(src, cw, ch, os.path.join(tmp, ident + '_cal.onnx'))
        qcal = os.path.join(tmp, ident + '_cal_mm.onnx')
        pairs = [f'{f64}:{mm64}', f'{fcal}:{qcal}']
        if name in TIMED:
            video = resized(src, W, H, os.path.join(tim, f'{ident}-{W}x{H}-float.onnx'))
            pairs.append(f'{video}:{video.replace("-float", "-a8w8")}')
            times += [{'file': f'{ident}-{W}x{H}-{kind}.onnx', 'backend': backend, 'size': [W, H]}
                      for kind, backend in (('a8w8', 'htp'), ('float', 'htp16'))]
        subprocess.run([sys.executable, os.path.join(HERE, '..', 'quantize.py'), '--act', '8', '--frames', a.frames,
                        '--calib-model', fcal, *pairs], check=True, stdout=subprocess.DEVNULL)
        psnr = []
        for f in frames[::max(1, len(frames) // 4)]:
            x = (f.astype(np.float32) / 255).transpose(2, 0, 1)[None]
            psnr.append(-10 * np.log10(np.mean((run(qcal, x) - run(fcal, x)) ** 2)))
        print(f'{ident:18s} W8A8 vs float: min {min(psnr):.1f} dB, mean {np.mean(psnr):.1f} dB', flush=True)
        assert min(psnr) >= MIN_PSNR, f'{ident}: W8A8 is below {MIN_PSNR} dB'
        ref = {'ref': ident + '_float.onnx', 'out': [128, 128]}
        cands += [{'id': ident + '_float', 'desc': f'film x2 {name} ({desc}), NPU fp16', 'backend': 'htp16', **ref},
                  {'id': ident + '_mm', 'desc': f'film x2 {name} ({desc}), W8A8 MinMax', **ref}]
    for t in times:  # every video model opens and gives the player's picture size
        y = run(os.path.join(tim, t['file']), np.full((1, 3, H, W), 0.5, np.float32))
        assert y.shape == (1, 3, 1440, 2560) and abs(float(y.mean()) - 0.5) < 0.02, (t['file'], y.shape, float(y.mean()))
    with open(os.path.join(a.pack, 'ladder.json'), 'w') as f:
        json.dump({'candidates': cands, 'timing': times}, f, indent=1)
    print(f'{len(cands)} accuracy candidates, {len(times)} timing models')


if __name__ == '__main__':
    main()
