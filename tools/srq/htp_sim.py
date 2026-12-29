"""HTP simulator helpers (pip onnxruntime-qnn on Linux x86, ORT >= 1.32 plugin EP). Run with that venv's python.
Matches the S25 Ultra NPU within ~0.1 grey level of pattern amplitude (2026-11-30)."""
import numpy as np
import onnxruntime as ort
import onnxruntime_qnn as q

ort.register_execution_provider_library(q.EP_NAME, q.get_library_path())
_dev = [d for d in ort.get_ep_devices() if d.ep_name == q.EP_NAME][:1]


def session(model, htp=True, arch=__import__('os').environ.get('HTP_ARCH', '79')):
    so = ort.SessionOptions(); so.log_severity_level = 3
    if htp:
        so.add_provider_for_devices(_dev, {'backend_path': q.get_qnn_htp_path(), 'htp_arch': arch})
        return ort.InferenceSession(model, sess_options=so)
    return ort.InferenceSession(model, sess_options=so, providers=['CPUExecutionProvider'])


def run(s, x):
    """x: HxWx3 float 0..1 -> 1x3x4Hx4W output."""
    i = s.get_inputs()[0]; x = x.transpose(2, 0, 1)[None]
    return s.run(None, {i.name: np.round(x * 255).astype(np.uint8) if i.type == 'tensor(uint8)' else x.astype(np.float32)})[0]
