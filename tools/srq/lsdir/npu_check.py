"""What build.py made, on the HTP simulator (pip: onnxruntime-qnn, onnx, numpy): does the shipped file load whole on this NPU version, how
far is its picture from the float model's, and how strong is the 4x4 pattern (metrics.py; the player's limit is 1.0 of 255).
The pictures are 64x64, through a small copy with the same numbers inside: a 640x360 frame takes the simulator minutes.
usage: npu_check.py OUT_DIR 79|68"""
import os, sys, time
d, arch = sys.argv[1], sys.argv[2]; os.environ['HTP_ARCH'] = arch
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import numpy as np, onnxruntime as ort, onnxruntime_qnn as q
import htp_sim, metrics


def whole(path):
    so = ort.SessionOptions(); so.log_severity_level = 3; so.add_session_config_entry('session.disable_cpu_ep_fallback', '1')
    so.add_provider_for_devices(htp_sim._dev, {'backend_path': q.get_qnn_htp_path(), 'htp_arch': arch}); return ort.InferenceSession(path, sess_options=so)


t = time.time(); whole(d + '/lsdir-640x360-w8a8.onnx'); print(f'HTP v{arch}: the whole 640x360 model loads, {time.time() - t:.0f} s', flush=True)
npu, cpu, fl = whole(d + '/check.onnx'), htp_sim.session(d + '/check.onnx', htp=False), htp_sim.session(d + '/check-float.onnx', htp=False)
rng = np.random.default_rng(0)
noisy = lambda c: (np.round(np.clip(np.broadcast_to(c, (64, 64, 3)) + rng.normal(0, 2 / 255, (64, 64, 3)), 0, 1) * 255) / 255).astype(np.float32)
fr = np.fromfile(d + '/calib.rgb', np.uint8).reshape(-1, 360, 640, 3)[:, 148:212, 288:352] / 255.
T = {f'film {i}': fr[i] for i in (0, 5, 12, 18, 22)}
T.update({'grey 25 %': noisy(.25), 'grey 50 %': noisy(.5), 'grey 75 %': noisy(.75), 'blue': noisy([.1, .2, .4]), 'ramp': noisy(np.linspace(.2, .8, 64)[None, :, None])})
sharp = lambda y: float(np.abs(4 * y[..., 1:-1, 1:-1] - y[..., :-2, 1:-1] - y[..., 2:, 1:-1] - y[..., 1:-1, :-2] - y[..., 1:-1, 2:]).mean())
for k, x in T.items():
    a, c = (htp_sim.run(s, x).astype(np.float32) / 255 for s in (npu, cpu)); b = htp_sim.run(fl, x).clip(0, 1)
    print(f'{k:10s} PSNR to float {metrics.psnr(a, b):.1f} dB (on a computer {metrics.psnr(c, b):.1f}), detail {sharp(a) / sharp(b):.2f} ({sharp(c) / sharp(b):.2f})   '
          f'4x4 pattern {metrics.pattern_amplitude(a):.2f} (float {metrics.pattern_amplitude(b):.2f})', flush=True)
