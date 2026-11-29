"""Desktop simulation (ONNX Runtime CPU running the QDQ graph): pattern amplitude and PSNR vs float on the test set.
Only a predictor: the accepted numbers come from the phone (S25 Ultra NPU).

  python sim_eval.py float64.onnx q1.onnx [q2.onnx ...] [--photos dir]
"""
import sys, glob, os
import numpy as np
import onnxruntime as ort
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import metrics, testset

args = [x for x in sys.argv[1:] if not x.startswith('--')]
photos = sys.argv[sys.argv.index('--photos') + 1] if '--photos' in sys.argv else None
if photos: args.remove(photos)
ref, cands = args[0], args[1:]
inputs = testset.synthetic()
if photos:
    inputs.update(testset.crops_from_photos(sorted(glob.glob(photos + '/*'))))


def run(path):
    s = ort.InferenceSession(path, providers=['CPUExecutionProvider'])
    nm = s.get_inputs()[0].name
    return {k: s.run(None, {nm: v.transpose(2, 0, 1)[None].astype(np.float32)})[0] for k, v in inputs.items()}


fo = run(ref)
print(f'{"model":34s} {"input":10s} {"amp":>6s} {"psnr":>6s}')
for k in inputs:
    print(f'{"float":34s} {k:10s} {metrics.pattern_amplitude(fo[k]):6.2f}')
for c in cands:
    qo = run(c)
    amps = []
    for k in inputs:
        amp, p = metrics.pattern_amplitude(qo[k]), metrics.psnr(qo[k], fo[k])
        amps.append(amp)
        print(f'{os.path.basename(c):34s} {k:10s} {amp:6.2f} {p:6.2f}')
    print(f'{os.path.basename(c):34s} {"MAX":10s} {max(amps):6.2f}')
