"""Phone-like accuracy on the HTP simulator:  <venv>/python htp_eval.py float64.onnx q1.onnx [q2.onnx ...]"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import metrics, testset, htp_sim
inp = testset.synthetic()
fs = htp_sim.session(sys.argv[1], htp=False)
ref = {k: htp_sim.run(fs, v) for k, v in inp.items()}
for m in sys.argv[2:]:
    s = htp_sim.session(m); a = []; p = []
    for k, v in inp.items():
        y = htp_sim.run(s, v); a.append(metrics.pattern_amplitude(y)); p.append(metrics.psnr(y, ref[k]))
    print(f'{os.path.basename(m):30s} max {max(a):.2f} minPSNR {min(p):.2f} | ' + ' '.join(f'{k}:{x:.2f}' for k, x in zip(inp, a)), flush=True)
