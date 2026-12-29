"""Does the NPU take the whole film x2 model? Run on the HTP simulator (tools/srq/htp_sim.py), with that venv's python:

  <venv>/python htp_check.py PACK      PACK: made by pack.py --pack

Opens the A16W8 model for the S25 Ultra (v79) and the Snapdragon 888 (v68) with the CPU fallback off, so a layer the NPU cannot run
fails here instead of slowing every frame on the phone, and compares its picture with the CPU's. It says nothing about speed.
"""
import os, sys
import numpy as np
import onnxruntime as ort
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import htp_sim, testset

pack = sys.argv[1]
acc, app = os.path.join(pack, 'acc', 'film_x2_a16w8.onnx'), os.path.join(pack, 'time', 'film_x2-1280x720-a16w8.onnx')


def npu_only(model, arch):
    so = ort.SessionOptions(); so.log_severity_level = 3
    so.add_session_config_entry('session.disable_cpu_ep_fallback', '1')
    so.add_provider_for_devices(htp_sim._dev, {'backend_path': htp_sim.q.get_qnn_htp_path(), 'htp_arch': arch,
                                               # the player's options (Npu.qnnOptions, SrPolicy.ModelFile.npuOptions); without the last
                                               # one the 1280x720 model does not compile
                                               'htp_performance_mode': 'burst', 'htp_graph_finalization_optimization_mode': '3',
                                               'offload_graph_io_quantization': '0'})
    return ort.InferenceSession(model, sess_options=so)


pictures = testset.synthetic()
cpu = htp_sim.session(acc, htp=False)
bad = 0
for arch in ('79', '68'):
    npu = npu_only(acc, arch)
    worst = min(-10 * np.log10(np.mean((htp_sim.run(npu, x) - htp_sim.run(cpu, x)) ** 2) + 1e-12) for x in pictures.values())
    npu_only(app, arch)  # the video size compiles too
    print(f'HTP v{arch}: every layer on the NPU, 64x64 and 1280x720; against ORT CPU min {worst:.1f} dB', flush=True)
    bad += worst < 45
sys.exit('error: the NPU picture differs from the CPU picture' if bad else 0)
