"""HTP-sim eval on 64x64 crops of real frames (3 flattest, 3 medium, 3 most textured): amp and PSNR vs float (ORT CPU).
  <qnn venv python> texture_eval.py frames.rgb(640x360 rgb24) float64.onnx q1.onnx [...]   (HTP_ARCH=79|68)"""
import sys, os
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import metrics, htp_sim
fr = np.fromfile(sys.argv[1], np.uint8); fr = fr[: fr.size // (640*360*3) * 640*360*3].reshape(-1, 360, 640, 3)
rng = np.random.default_rng(5); cr = []
for _ in range(400):
    k = rng.integers(len(fr)); y = rng.integers(0, 296); x = rng.integers(0, 576)
    c = fr[k, y:y+64, x:x+64].astype(np.float32) / 255; cr.append((float((c @ [0.299,0.587,0.114]).std()*255), c))
cr.sort(key=lambda t: t[0]); pick = cr[:3] + cr[len(cr)//2:len(cr)//2+3] + cr[-3:]
fs = htp_sim.session(sys.argv[2], htp=False); ref = [htp_sim.run(fs, c) for _, c in pick]
print('std', [round(s, 1) for s, _ in pick])
print('float amp', [round(metrics.pattern_amplitude(r), 2) for r in ref])
for m in sys.argv[3:]:
    s = htp_sim.session(m); out = [htp_sim.run(s, c) for _, c in pick]
    p = [metrics.psnr(o, r) for o, r in zip(out, ref)]
    print(f'{os.path.basename(m):22s} flat/med/tex minPSNR {min(p[:3]):.1f}/{min(p[3:6]):.1f}/{min(p[6:]):.1f} amp', [round(metrics.pattern_amplitude(o), 2) for o in out], 'psnr', [round(metrics.psnr(o, r), 1) for o, r in zip(out, ref)], flush=True)
