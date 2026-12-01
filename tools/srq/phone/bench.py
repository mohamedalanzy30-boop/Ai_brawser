"""Runs on the phone (Termux) from termux.sh: every candidate model on the NPU vs the float model on the CPU.

  python bench.py BENCH_DIR SRRUN OUT_DIR [photo ...]

BENCH_DIR holds manifest.json and models/ (built by tools/srq/build_bench.sh in CI). Writes OUT_DIR/report.txt,
OUT_DIR/results.json and OUT_DIR/png/ (8-bit outputs, for LPIPS on the desktop).
"""
import json, os, subprocess, sys, time
import numpy as np
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
import metrics, testset

bench, srrun, out = sys.argv[1], sys.argv[2], sys.argv[3]
photos = sys.argv[4:]
man = json.load(open(os.path.join(bench, 'manifest.json')))
os.makedirs(os.path.join(out, 'io'), exist_ok=True); os.makedirs(os.path.join(out, 'png'), exist_ok=True)
log = open(os.path.join(out, 'report.txt'), 'w')


def say(s=''):
    print(s, flush=True); log.write(s + '\n'); log.flush()


def srun(model, be, inp, outp, runs):
    r = subprocess.run([srrun, model, be, inp, outp, str(runs)], capture_output=True, text=True)
    line = (r.stdout.strip().splitlines() or [''])[-1]
    if not line.startswith('ok'):
        return {'error': (line or r.stderr.strip())[:300]}
    d = dict(kv.split('=') for kv in line.split()[1:])
    d = {k: (v if k == 'out' else float(v)) for k, v in d.items()}
    why = [l for l in r.stderr.splitlines() if l.startswith('npu_only_failed')]
    if why: d['npu_only_failed'] = why[0][len('npu_only_failed: '):][:300]
    return d


def save_png(arr, path):
    from PIL import Image
    Image.fromarray(np.round(metrics.to_hwc255(arr)).astype(np.uint8)).save(path)


say(f'SR 4x4 pattern bench  {time.strftime("%Y-%m-%d %H:%M")}  build {man.get("build", "?")}')
inputs = testset.synthetic()
if photos:
    cam = testset.crops_from_photos(photos)
    say(f'camera photos: {len(photos)}, flat 64x64 crops found: {len(cam)}')
    inputs.update({'cam_' + k: v for k, v in cam.items()})
paths = {}
for k, v in inputs.items():
    p = os.path.join(out, 'io', k + '.in.f32'); v.transpose(2, 0, 1)[None].astype(np.float32).tofile(p); paths[k] = p
    save_png(v, os.path.join(out, 'png', f'input_{k}.png'))

acc = os.path.join(bench, 'models', 'acc')
ref = {}
for k, p in paths.items():
    o = p.replace('.in.f32', '.float.f32')
    r = srun(os.path.join(acc, 'float.onnx'), 'cpu', p, o, 1)
    if 'error' in r: say(f'float reference failed on {k}: {r["error"]}'); sys.exit(1)
    ref[k] = np.fromfile(o, np.float32).reshape(1, 3, 256, 256)
    save_png(ref[k], os.path.join(out, 'png', f'float_{k}.png'))
say('float (CPU fp32) pattern amplitude: ' + ', '.join(f'{k} {metrics.pattern_amplitude(v):.2f}' for k, v in ref.items()))

results = {'accuracy': {}, 'timing': {}}
say('\n== Accuracy on the NPU (64x64 inputs, encodings identical to the video models) ==')
say(f'{"candidate":22s} {"max amp":>8s} {"min PSNR":>9s} {"NPU":>5s}  per input amp/PSNR')
for c in man['candidates']:
    row = {}; fb = 0; err = None
    for k, p in paths.items():
        o = p.replace('.in.f32', f'.{c["id"]}.f32')
        r = srun(os.path.join(acc, c['id'] + '.onnx'), c.get('backend', 'htp'), p, o, 1)
        if 'error' in r: err = r['error']; break
        fb |= int(r['cpu_fallback'])
        ow, oh = c.get('out', [256, 256])  # phase 4 ladder students: own output size and own float reference
        y = np.fromfile(o, np.float32).reshape(1, 3, oh, ow)
        save_png(y, os.path.join(out, 'png', f'{c["id"]}_{k}.png'))
        rf = ref[k]
        if c.get('ref'):
            ro = p.replace('.in.f32', f'.{c["id"]}.ref.f32')
            srun(os.path.join(acc, c['ref']), 'cpu', p, ro, 1); rf = np.fromfile(ro, np.float32).reshape(1, 3, oh, ow)
        row[k] = {'amp': metrics.pattern_amplitude(y), 'psnr': metrics.psnr(y, rf)}
    if err:
        say(f'{c["id"]:22s} FAILED: {err}'); results['accuracy'][c['id']] = {'error': err}; continue
    amax = max(v['amp'] for v in row.values()); pmin = min(v['psnr'] for v in row.values())
    results['accuracy'][c['id']] = {'inputs': row, 'max_amp': amax, 'min_psnr': pmin, 'cpu_fallback': fb, 'desc': c['desc']}
    say(f'{c["id"]:22s} {amax:8.2f} {pmin:9.2f} {"part" if fb else "all":>5s}  ' + ' '.join(f'{k}:{v["amp"]:.2f}/{v["psnr"]:.1f}' for k, v in row.items()))

say('\n== NPU time per frame (video-size models as in the app, output 2560x1440; median of 20 runs after 1 warm-up) ==')
say('budget: 24 fps = 41.7 ms, 30 fps = 33.3 ms for the whole frame; the app also spends time on read/in/out (see its log)')
tim = os.path.join(bench, 'models', 'time')
for t in man['timing']:
    w, h = t['size']
    p = os.path.join(out, 'io', f'time_{w}x{h}.in.f32')
    if not os.path.exists(p):
        rng = np.random.default_rng(1)
        (0.5 + rng.normal(0, 0.1, (1, 3, h, w))).clip(0, 1).astype(np.float32).tofile(p)
    r = srun(os.path.join(tim, t['file']), t['backend'], p, '-', 20)
    results['timing'][t['file']] = r
    if 'error' in r:
        say(f'{t["file"]:30s} FAILED: {r["error"]}')
    else:
        if r.get('npu_only_failed') and not results.get('_why'):
            results['_why'] = 1; say('  not all on the NPU because: ' + r['npu_only_failed'])
        say(f'{t["file"]:30s} median {r["median_ms"]:6.1f} ms  min {r["min_ms"]:6.1f}  first {r["first_ms"]:7.1f}  compile {r["load_ms"]/1000:5.1f} s  NPU {"part" if r["cpu_fallback"] else "all"}')
json.dump(results, open(os.path.join(out, 'results.json'), 'w'), indent=1)
say('\ndone')
