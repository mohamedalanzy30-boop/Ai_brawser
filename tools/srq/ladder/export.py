"""Export a distilled student (distill.py checkpoint) to the fixed-size ONNX models the phone runs, float + W8A8 QDQ (MinMax).

  python export.py --ckpt out/unshuf720/best.pt --name unshuf720 --data clips/ --pack out/pack
  python export.py --ckpt out/lite/best.pt      --name lite      --frames calib540.rgb:960x540 --pack out/pack

Writes into the pack (the folder that goes to SR Bench, see README.md):
  acc/<name>_float.onnx         64x64 input, float: the CPU reference of this student on the phone (PSNR "vs float")
  acc/<name>_mm.onnx            64x64 input, W8A8 MinMax (encodings shared with the video models below)
  time/<name>-<W>x<H>-a8w8.onnx video model, W8A8 MinMax, output 2560x1440 (1280x720 unshuffle; 854x480 / 960x540 lite)
  time/<name>-<W>x<H>-float.onnx (--float-timing) the same in float (eval.py side by side; HTP fp16 timing in the bench only
                                with LADDER_FLOAT_TIMING=1)
  meta/<name>.json              arch, config, checkpoint step, validation PSNR
  ladder.json                   bench manifest fragment (tools/srq/build_bench.sh merges it), rebuilt from the files present
qat_ladder.py then adds acc/<name>_qat.onnx and time/<name>-<W>x<H>-a8w8qat.onnx with the SAME encodings.
"""
import argparse, json, os, subprocess, sys, tempfile
import numpy as np
import onnx
import torch
from onnx import shape_inference

HERE = os.path.dirname(os.path.abspath(__file__))
SRQ = os.path.dirname(HERE); ROOT = os.path.dirname(os.path.dirname(SRQ))
sys.path[:0] = [HERE, SRQ]
import models, data  # noqa: E402

OUT_W, OUT_H = 2560, 1440


def clean(path):
    """Drop Identity nodes (the exporter leaves some), cap the IR version for ORT on the phone, check."""
    m = onnx.load(path)
    ren = {}
    for n in [n for n in m.graph.node if n.op_type == 'Identity']:
        ren[n.output[0]] = n.input[0]; m.graph.node.remove(n)
    outs = {o.name for o in m.graph.output}
    for n in m.graph.node:
        n.input[:] = [ren.get(i, i) for i in n.input]
    for o, i in ren.items():
        if o in outs:  # keep the graph output name: rename the producer's output instead
            for n in m.graph.node:
                n.output[:] = [o if x == i else x for x in n.output]
                n.input[:] = [o if x == i else x for x in n.input]
    del m.graph.value_info[:]
    m = shape_inference.infer_shapes(m, strict_mode=True)
    onnx.checker.check_model(m)
    m.ir_version = min(m.ir_version, 9)
    onnx.save(m, path)


def export_fixed(model, w, h, path):
    with torch.no_grad():
        torch.onnx.export(model, torch.zeros(1, 3, h, w), path, input_names=['input'], output_names=['output'],
                          opset_version=17, dynamo=False)
    clean(path)
    return path


def io_dims(path):
    m = onnx.load(path)
    d = lambda v: [x.dim_value for x in v.type.tensor_type.shape.dim]
    return d(m.graph.input[0]), d(m.graph.output[0])


def video_float(model, w, h, path):
    """The app's video model: input WxH -> 2560x1440. Unshuffle: native 2x. Lite: x4 + tools/fix_model.py's AvgPool/Resize tail."""
    if isinstance(model, models.UnshuffleSR):
        assert (w * 2, h * 2) == (OUT_W, OUT_H), 'unshuffle model is 2x: input must be 1280x720'
        return export_fixed(model, w, h, path)
    tmp = export_fixed(model, w, h, path + '.x4.onnx')
    subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'fix_model.py'), tmp, path, str(h), str(w), str(OUT_H), str(OUT_W)],
                   check=True, stdout=subprocess.DEVNULL)
    os.remove(tmp)
    return path


def write_index(pack):
    """ladder.json from the files in the pack (candidates = 64x64 accuracy models, timing = video models)."""
    meta = {}
    for f in sorted(os.listdir(os.path.join(pack, 'meta'))) if os.path.isdir(os.path.join(pack, 'meta')) else []:
        meta[f[:-5]] = json.load(open(os.path.join(pack, 'meta', f)))
    kinds = {'mm': 'W8A8 MinMax', 'qat': 'W8A8 QAT (same encodings as _mm)'}
    cands, tim = [], []
    for f in sorted(os.listdir(os.path.join(pack, 'acc'))):
        name, _, kind = f[:-5].rpartition('_')
        if kind not in kinds or name not in meta:
            continue
        _, od = io_dims(os.path.join(pack, 'acc', f))
        md = meta[name]
        cands.append({'id': f[:-5], 'desc': f'ladder {name} ({md["cls"]} {md["cfg"]["num_feat"]}ch x{md["cfg"]["num_conv"]}) {kinds[kind]}',
                      'ref': f'{name}_float.onnx', 'out': [od[3], od[2]]})
    tfiles = sorted(os.listdir(os.path.join(pack, 'time'))) if os.path.isdir(os.path.join(pack, 'time')) else []
    for f in tfiles:
        if f.endswith('-a8w8.onnx') and f.replace('-a8w8.onnx', '-a8w8qat.onnx') in tfiles:
            continue  # same graph and encodings as the QAT one: same NPU time, time only the model the app would ship
        if f.endswith('-float.onnx') and not os.environ.get('LADDER_FLOAT_TIMING'):
            continue  # float video models are for eval.py's side by side; HTP fp16 timing only on request
        idim, _ = io_dims(os.path.join(pack, 'time', f))
        tim.append({'file': f, 'backend': 'htp16' if f.endswith('-float.onnx') else 'htp', 'size': [idim[3], idim[2]]})
    json.dump({'candidates': cands, 'timing': tim, 'meta': meta}, open(os.path.join(pack, 'ladder.json'), 'w'), indent=1)
    print(f'ladder.json: {len(cands)} candidates, {len(tim)} timing models')


def calib_frames(a, height, tmpdir):
    if a.frames:
        return a.frames
    fr = data.load(a.data, height, a.every, a.per_video)
    h, w = fr[0].shape[:2]
    fr = [f for f in fr if f.shape[:2] == (h, w)]
    step = max(1, len(fr) // a.calib_n)
    return data.save_rgb(fr[::step][:a.calib_n], os.path.join(tmpdir, 'calib.rgb'))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--ckpt', required=True); ap.add_argument('--name', required=True, help='short id, e.g. unshuf720 / lite')
    ap.add_argument('--pack', required=True)
    ap.add_argument('--height', type=int, help='calibration frame height (default 720 unshuffle, 540 lite)')
    ap.add_argument('--sizes', help='video input sizes, e.g. 854x480,960x540 (default: the preset sizes)')
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--frames', help='calibration frames raw rgb24, path.rgb:WxH (frame size = what the student sees)')
    g.add_argument('--data', nargs='+', help='videos / images / folders to take calibration frames from')
    ap.add_argument('--calib-n', type=int, default=24); ap.add_argument('--every', type=int, default=30); ap.add_argument('--per-video', type=int, default=24)
    ap.add_argument('--float-timing', action='store_true', help='also pack float video models (HTP fp16 timing)')
    ap.add_argument('--no-quant', action='store_true')
    a = ap.parse_args()

    model, ck = models.from_checkpoint(a.ckpt)
    unshuf = isinstance(model, models.UnshuffleSR)
    sizes = [tuple(map(int, s.split('x'))) for s in a.sizes.split(',')] if a.sizes else \
        (models.PRESETS[ck['arch']][2] if ck['arch'] in models.PRESETS else ([(1280, 720)] if unshuf else [(854, 480), (960, 540)]))
    for d in ('acc', 'time', 'meta'):
        os.makedirs(os.path.join(a.pack, d), exist_ok=True)
    tmp = tempfile.mkdtemp(prefix='ladder')
    f64 = export_fixed(model, 64, 64, os.path.join(a.pack, 'acc', f'{a.name}_float.onnx'))
    vids = []
    for w, h in sizes:
        p = video_float(model, w, h, os.path.join(tmp if not a.float_timing else os.path.join(a.pack, 'time'), f'{a.name}-{w}x{h}-float.onnx'))
        vids.append((w, h, p))
        print('float', os.path.basename(p), io_dims(p))
    json.dump({'arch': ck['arch'], 'cls': type(model).__name__, 'cfg': ck['cfg'], 'step': ck['step'], 'val_psnr_vs_teacher': ck.get('best'),
               'params': models.count_params(model), 'sizes': sizes,
               'est_ms': {f'{w}x{h}': round(models.estimate_ms(model, w, h) or -1, 1) for w, h in sizes}},
              open(os.path.join(a.pack, 'meta', a.name + '.json'), 'w'), indent=1)
    if not a.no_quant:
        spec = calib_frames(a, a.height or (720 if unshuf else 540), tmp)
        cw, ch = map(int, spec.rpartition(':')[2].split('x'))
        assert not unshuf or (cw % 2 == 0 and ch % 2 == 0), 'unshuffle calibration frames need an even width and height'
        fcal = export_fixed(model, cw, ch, os.path.join(tmp, 'fcal.onnx'))
        q = [sys.executable, os.path.join(SRQ, 'quantize.py'), '--act', '8', '--frames', spec]
        mm64 = os.path.join(a.pack, 'acc', a.name + '_mm.onnx')
        vq = [(p, os.path.join(a.pack, 'time', f'{a.name}-{w}x{h}-a8w8.onnx')) for w, h, p in vids]
        if unshuf:
            # no tail: the video model has exactly the 64x64 model's tensors -> one calibration shared by all (like build_bench's a8w8_mm)
            subprocess.run(q + ['--calib-model', fcal, f'{f64}:{mm64}'] + [f'{s_}:{d_}' for s_, d_ in vq], check=True)
        else:
            # lite: like the app's *-w8a8qat models: each video model is calibrated on its own (its AvgPool/Resize tail needs ranges),
            # then tools/srq/transplant.py gives it the 64x64 model's integers + encodings, so the phone's 64x64 numbers hold for it
            subprocess.run(q + ['--calib-model', fcal, f'{f64}:{mm64}'], check=True)
            for s_, d_ in vq:
                subprocess.run(q + [f'{s_}:{d_}'], check=True)
                subprocess.run([sys.executable, os.path.join(SRQ, 'transplant.py'), mm64, d_, d_], check=True)
    write_index(a.pack)


if __name__ == '__main__':
    main()
