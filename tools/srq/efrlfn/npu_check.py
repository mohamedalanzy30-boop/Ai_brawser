"""What build.sh made, on the HTP simulator (pip: onnxruntime-qnn, onnx, numpy): does the shipped file load whole on this NPU version, how
far is the 8-bit output from the float model, and how strong is the 4x4 pattern (metrics.py; the player's limit is 1.0 of 255).
usage: npu_check.py out/ 79|68"""
import os, sys, time
d, arch = sys.argv[1], sys.argv[2]; os.environ['HTP_ARCH'] = arch
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import numpy as np, onnx, onnxruntime as ort, onnxruntime_qnn as q
import htp_sim, metrics

def whole(path):
    so = ort.SessionOptions(); so.log_severity_level = 3; so.add_session_config_entry('session.disable_cpu_ep_fallback', '1')
    so.add_provider_for_devices(htp_sim._dev, {'backend_path': q.get_qnn_htp_path(), 'htp_arch': arch}); return ort.InferenceSession(path, sess_options=so)

t = time.time(); whole(d + '/efrlfn-640x360-w8a8.onnx'); print(f'HTP v{arch}: the whole 640x360 model loads, {time.time() - t:.0f} s', flush=True)
m = d + '/check-160x90.onnx'; p = {x.key: x.value for x in onnx.load(m).metadata_props}; scale, zero = float(p['aib.out_scale']), int(p['aib.out_zero'])
s, f = whole(m), htp_sim.session(d + '/check-float.onnx', htp=False); rng = np.random.default_rng(0)
noisy = lambda c: (np.round(np.clip(np.broadcast_to(c, (90, 160, 3)) + rng.normal(0, 2 / 255, (90, 160, 3)), 0, 1) * 255) / 255).astype(np.float32)
fr = np.fromfile(d + '/calib.rgb', np.uint8).reshape(-1, 360, 640, 3)[:, 135:225, 240:400] / 255.
T = {f'film {i}': fr[i] for i in (0, 5, 12, 18, 22)}
T.update({'grey 25 %': noisy(.25), 'grey 50 %': noisy(.5), 'grey 75 %': noisy(.75), 'blue': noisy([.1, .2, .4]), 'ramp': noisy(np.linspace(.2, .8, 160)[None, :, None])})
for k, x in T.items():
    a, b = (htp_sim.run(s, x).astype(np.float32) - zero) * scale, htp_sim.run(f, x)
    print(f'{k:10s} PSNR to float {metrics.psnr(a, b):.1f} dB   4x4 pattern {metrics.pattern_amplitude(a):.2f} (float {metrics.pattern_amplitude(b):.2f})', flush=True)
