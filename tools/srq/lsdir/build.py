"""The player's video model, from its public weights to the quantized file (tools/srq/models/lsdir-640x360-w8a8.onnx) that
../precompile.py turns into the two the app ships.

  LSDIR_WORK=<folder with films/> python build.py OUT_DIR [--wide 1] [--steps 500]

4xLSDIRCompactC3 by Philip Hofmann (CC BY 4.0; candidates.py holds the pinned version). What it takes to make its 8-bit picture nearly the
float one, measured on 14 film clips (evaluate.py; LPIPS film / animation, lower is closer to the original):
  as SR Bench makes it                .433 / .488
  sum before the pixels are spread    .325 / .404   candidates.add_first
  + balanced channels, last layer 16  .265 / .354   balance() below
  + tune.py                           .199 / .311   the file the app ships (float: .190 / .297; x4v3 of 0.2.166: .265 / .362)
On the S25 Ultra (SR Bench, 2026-12-29, 24 frames a second) the third one takes 10.9 ms a frame and 2.75 W; x4v3 13.3 ms and 3.97 W. With 16 bits in the
last 5 layers the picture is .203 / .308 before tune.py, for 16.3 ms and 4.12 W. tune.py changes only the numbers, not the work.
Written: lsdir-640x360-w8a8.onnx with its .sha256, and check.onnx, check-float.onnx (64x64) and calib.rgb for npu_check.py.
Needs torch, spandrel, safetensors, onnx, onnxruntime, ffmpeg. The films: evaluate.py says which.
"""
import argparse, hashlib, os, shutil, subprocess, sys, tempfile
import numpy as np
import onnx
import onnxruntime as ort
from onnx import TensorProto, helper, numpy_helper

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..'), os.path.join(HERE, '..', 'ladder')]
import candidates  # noqa: E402
from evaluate import h264, read  # noqa: E402
from export import export_fixed  # noqa: E402
from tune import tune  # noqa: E402

NAME = 'lsdir-640x360-w8a8.onnx'
SIZES = {'check': (64, 64), 'app': (640, 360)}  # the small one measures the ranges, and is what npu_check.py runs
# seconds into each film; no clip of evaluate.py is among them
FRAMES = [('tos', t) for t in (40, 90, 150, 210, 260, 310, 360, 410, 440, 640)] + [('ed', t) for t in (60, 140, 220, 300, 380, 460, 540)] + \
    [('glass', t) for t in (40, 90, 140)] + [('cam2', t) for t in (40, 90)] + [('cam3', t) for t in (40, 90)]


def frames():
    """24 film frames at 640x360 after H.264, as the player gets them: only the ranges of the numbers inside the network come from these."""
    fill = 'scale=640:360:force_original_aspect_ratio=increase:flags=bicubic:in_color_matrix=bt709,crop=640:360'
    return np.concatenate([h264(read(f, t, 1, 640, 360, fill), 18 + i % 3 * 5) for i, (f, t) in enumerate(FRAMES)])


def colours():
    """Four charts of 40 strong colours: films alone leave the ranges too narrow for a cartoon's sky or a title card."""
    r = np.random.default_rng(9)
    chart = lambda: np.repeat(np.repeat(r.uniform(0, 1, (5, 8, 3)), 72, 0), 80, 1)
    return np.stack([(np.clip(c + r.normal(0, 2 / 255, c.shape), 0, 1) * 255).round().astype(np.uint8) for c in (chart() for _ in range(4))])


def session(m):
    return ort.InferenceSession(m if isinstance(m, str) else m.SerializeToString(), providers=['CPUExecutionProvider'])


def scales(path, fr):
    """For each layer but the last, the factor per channel that lets every channel use the whole 8-bit range of its layer.

    One range serves all 64 channels, and most need a small part of it (the widest is up to tens of times the median), so 8 bits left them few steps.
    """
    m = onnx.load(path); convs = [n for n in m.graph.node if n.op_type == 'Conv'][:-1]
    prelu = {n.input[0]: n.output[0] for n in m.graph.node if n.op_type == 'PRelu'}
    pairs = [(c.output[0], prelu[c.output[0]]) for c in convs]; names = [n for p in pairs for n in p]
    m.graph.output.extend([helper.make_tensor_value_info(n, TensorProto.FLOAT, None) for n in names])
    s, r, top = session(m), np.random.default_rng(0), dict.fromkeys(names, 0)
    for f in fr:
        for _ in range(24):
            y, x = r.integers(0, 296), r.integers(0, 576)
            for n, v in zip(names, s.run(names, {'input': (f[y:y + 64, x:x + 64].astype(np.float32) / 255).transpose(2, 0, 1)[None]})):
                top[n] = np.maximum(top[n], np.abs(v).max((0, 2, 3)))
    out = []
    for a, b in pairs:  # before and after the activation: the NPU of the Snapdragon 888 rounds at both (v79 only after it)
        t = np.maximum(np.maximum(top[a], top[b]), 1e-6); out.append((t.max() / np.maximum(t, t.max() * 1e-3)).astype(np.float32))
    return out


def balance(path, s):
    """Multiplies each channel by its factor and divides it out in the next layer. PReLU(k*x) = k*PReLU(x) for k > 0: the same float network."""
    m = onnx.load(path); init = {i.name: i for i in m.graph.initializer}; get = lambda n: numpy_helper.to_array(init[n]).copy()
    for k, c in enumerate(n for n in m.graph.node if n.op_type == 'Conv'):
        w, b = get(c.input[1]), get(c.input[2])
        if k:
            w /= s[k - 1][None, :, None, None]
        if k < len(s):
            w *= s[k][:, None, None, None]; b *= s[k]
        for n, v in ((c.input[1], w), (c.input[2], b)):
            init[n].CopyFrom(numpy_helper.from_array(v, n))
    onnx.save(m, path)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('out'); ap.add_argument('--steps', type=int, default=500, help='of tune.py; 0 = the published weights')
    ap.add_argument('--wide', type=int, default=1, help='how many of the 18 layers, from the end, keep 16-bit activations')
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True); at = lambda n: os.path.join(a.out, n)
    with tempfile.TemporaryDirectory() as tmp:
        fr = frames(); np.concatenate([fr, colours()]).tofile(at('calib.rgb')); net = candidates.network('lsdir', candidates.download('lsdir', tmp))
        fl = {k: export_fixed(net, w, h, os.path.join(tmp, k + '.onnx')) for k, (w, h) in SIZES.items()}
        x = {'input': (fr[3][100:164, 200:264].astype(np.float32) / 255).transpose(2, 0, 1)[None]}
        before, s = session(fl['check']).run(None, x)[0], scales(fl['check'], fr)
        for f in fl.values():
            balance(f, s)
        plain = os.path.join(tmp, 'plain.onnx'); shutil.copy(fl['check'], plain)  # tune.py reads the network as it was exported
        for f in fl.values():
            candidates.add_first(f)
        off = float(np.abs(session(fl['check']).run(None, x)[0] - before).max())
        assert off < 1e-3, f'balancing changed the float network by {off}'
        os.replace(fl['check'], at('check-float.onnx')); fl['check'] = at('check-float.onnx')
        subprocess.run([sys.executable, os.path.join(HERE, '..', 'quantize.py'), '--act', '8', '--a16', f'last:{a.wide}', '--method', 'Percentile', '--percentile', '99.99', '--frames', at('calib.rgb') + ':640x360', '--calib-model', fl['check'],
                        '--crop', '8', f'{fl["app"]}:{at(NAME)}', f'{fl["check"]}:{at("check.onnx")}'], check=True)
        if a.steps:
            tune(plain, [at('check.onnx'), at(NAME)], a.steps)
    for f in (NAME, 'check.onnx'):
        candidates.pixels(at(f)); candidates.bytes_in(at(f))
    with open(at(NAME), 'rb') as f, open(at(NAME + '.sha256'), 'w') as o:
        o.write(f'{hashlib.sha256(f.read()).hexdigest()}  {NAME}\n')


if __name__ == '__main__':
    main()
