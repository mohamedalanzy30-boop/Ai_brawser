"""Quantize fixed-size x4v3 ONNX models for the QNN HTP with one shared set of activation ranges.

  quantize.py --act 8|16 --method MinMax|Percentile|Entropy|Distribution --frames calib.rgb[:WxH] \
              [--calib-model calib.onnx] [--crop N]  model_a.onnx:out_a.onnx [model_b.onnx:out_b.onnx ...]

With --calib-model, ranges are measured once on that model (same tensor names, any input size) and written into every
listed model, so 64x64 measurement models carry the same encodings as the 640x360 model.
Without it, each model is calibrated on a copy of itself with a 640x360 input (same nodes, only the input size differs): a
1174x660 model needs more memory than a CI runner has (~70 tensors of 200 MB per frame), and the value ranges of a
convolutional network do not depend on the picture size.
Per-channel int8 weights (per-tensor ones drifted the colours more), QDQ. The APK's A16W8 model is --act 16, its W8A8
model starts from --act 8 (android.yml).
"""
import argparse, os, tempfile
import numpy as np
import onnx
from onnx import numpy_helper
from onnxruntime.quantization import CalibrationDataReader, CalibrationMethod, QuantType, quantize_static
from onnxruntime.quantization.execution_providers.qnn import get_qnn_qdq_config, qnn_preprocess_model

ap = argparse.ArgumentParser()
ap.add_argument('--act', type=int, choices=[8, 16], required=True)
ap.add_argument('--method', default='MinMax', choices=['MinMax', 'Percentile', 'Entropy', 'Distribution'])
ap.add_argument('--percentile', type=float, default=99.999)
ap.add_argument('--w16', default='', help='16-bit weights for conv indices, e.g. "all" or "0,1,33"')
ap.add_argument('--w16-last', action='store_true', help='16-bit weights for the last conv (48 channels -> the 4x4 slots)')
ap.add_argument('--a16', default='', help='mixed precision: 16-bit activations for some layers of an --act 8 model, e.g. "last:6" '
                '(outputs of the last 6 conv+PReLU blocks and the tail) or "layers:30,31,32" (conv indices 0..33)')
ap.add_argument('--frames', required=True)
ap.add_argument('--crop', type=int, default=0, help='calibrate on N random 64x64 crops per frame (for a 64x64 --calib-model; keeps histogram methods in memory)')
ap.add_argument('--calib-model')
ap.add_argument('pairs', nargs='+')
a = ap.parse_args()

path, _, wh = a.frames.partition(':')
CW, CH = (int(v) for v in (wh or '640x360').split('x'))
raw = np.fromfile(path, dtype=np.uint8)
n = raw.size // (CW * CH * 3)
frames = raw[: n * CW * CH * 3].reshape(n, CH, CW, 3)
if a.crop:
    rng = np.random.default_rng(0)
    frames = np.stack([f[y:y + 64, x:x + 64] for f in frames for y, x in zip(rng.integers(0, CH - 64, a.crop), rng.integers(0, CW - 64, a.crop))])
print('calibration inputs:', len(frames), 'from', n, f'frames {CW}x{CH}')


class Reader(CalibrationDataReader):
    def __init__(self, name, fr):
        self.name, self.it = name, iter(fr)

    def get_next(self):
        f = next(self.it, None)
        return None if f is None else {self.name: (f.astype(np.float32) / 255.0).transpose(2, 0, 1)[None].copy()}


tmp = tempfile.mkdtemp(prefix='srq')
act = QuantType.QUInt16 if a.act == 16 else QuantType.QUInt8
extra = {}
if a.method == 'Percentile':
    extra = {'CalibPercentile': a.percentile}


def pre(p, tag):
    out = os.path.join(tmp, tag + '.pre.onnx')
    return out if qnn_preprocess_model(p, out) else p


def overrides(model_path):
    if not a.a16 and not a.w16_last and not a.w16:
        return None
    g = onnx.load(model_path).graph
    convs = [n for n in g.node if n.op_type == 'Conv']
    ov = {}
    w16 = set(range(len(convs))) if a.w16 == 'all' else {int(v) for v in a.w16.split(',') if v}
    if a.w16_last:
        w16.add(len(convs) - 1)
    for i in w16:
        ov[convs[i].input[1]] = [{'quant_type': QuantType.QInt16, 'symmetric': True}]
    if not a.a16:
        return ov
    kind, _, val = a.a16.partition(':')
    idx = set(range(len(convs) - int(val), len(convs))) if kind == 'last' else {int(v) for v in val.split(',')}
    names = set()
    for i in idx:
        c = convs[i]; names.add(c.output[0])
        names.update(n.output[0] for n in g.node if n.op_type == 'PRelu' and n.input[0] == c.output[0])
    if len(convs) - 1 in idx:  # the tail after the last conv (DepthToSpace, Add with the nearest-upscaled input)
        names.update(n.output[0] for n in g.node if n.op_type in ('DepthToSpace', 'Add'))
    ov.update({n: [{'quant_type': QuantType.QUInt16}] for n in names})
    return ov


def run(model_path, out, reader, cache):
    cfg = get_qnn_qdq_config(model_path, reader, activation_type=act, weight_type=QuantType.QInt8, per_channel=True,
                             calibrate_method=getattr(CalibrationMethod, a.method), init_overrides=overrides(model_path))
    ex = dict(cfg.extra_options or {}); ex.update(extra)
    quantize_static(model_path, out, cfg.calibration_data_reader, calibrate_method=cfg.calibrate_method, quant_format=cfg.quant_format,
                    activation_type=cfg.activation_type, weight_type=cfg.weight_type, op_types_to_quantize=cfg.op_types_to_quantize,
                    nodes_to_quantize=cfg.nodes_to_quantize, nodes_to_exclude=cfg.nodes_to_exclude, per_channel=cfg.per_channel,
                    reduce_range=cfg.reduce_range, use_external_data_format=cfg.use_external_data_format,
                    calibration_providers=cfg.calibration_providers, extra_options=ex, calibration_cache_path=cache)


def exact_resize(src, dst):
    """The quantizer also quantizes Resize's scales ([1,1,4,4]); read back they are a hair off 4, which shifts the nearest-neighbour
    base image the network adds its detail to: colour fringes, a purple cast. The exact float scales go back in."""
    m = onnx.load(dst)
    s = onnx.load(src)
    orig = {nd.output[0]: numpy_helper.to_array(nd.attribute[0].t) for nd in s.graph.node if nd.op_type == 'Constant'}
    orig.update({i.name: numpy_helper.to_array(i) for i in s.graph.initializer})
    for nd in m.graph.node:
        if nd.op_type == 'Resize' and len(nd.input) > 2 and nd.input[2].endswith('_DequantizeLinear_Output'):
            base = nd.input[2][: -len('_DequantizeLinear_Output')]
            if base in orig:
                m.graph.initializer.append(numpy_helper.from_array(orig[base].astype(np.float32), base + '_exact'))
                nd.input[2] = base + '_exact'
    onnx.checker.check_model(m)
    m.ir_version = min(m.ir_version, 9)
    onnx.save(m, dst)


def proxy(src, i):
    from onnx import shape_inference
    p = onnx.load(src)
    for d, v in zip(p.graph.input[0].type.tensor_type.shape.dim, [1, 3, frames.shape[1], frames.shape[2]]):
        d.ClearField('dim_param'); d.dim_value = v
    if not any(t.name == 'fit_sizes' for t in p.graph.initializer):
        for d, v in zip(p.graph.output[0].type.tensor_type.shape.dim, [1, 3, frames.shape[1] * 4, frames.shape[2] * 4]):
            d.dim_value = v
    del p.graph.value_info[:]
    p = shape_inference.infer_shapes(p, strict_mode=True)
    out = os.path.join(tmp, f'proxy{i}.onnx'); onnx.save(p, out)
    return out


shared = None
if a.calib_model:
    name = onnx.load(a.calib_model).graph.input[0].name
    shared = os.path.join(tmp, 'ranges.json')
    run(pre(a.calib_model, 'calib'), os.path.join(tmp, 'calib.q.onnx'), Reader(name, frames), shared)
for i, pr in enumerate(a.pairs):
    src, dst = pr.split(':')
    name = onnx.load(src).graph.input[0].name
    cache = shared
    if cache is None:
        cache = os.path.join(tmp, f'ranges{i}.json')
        run(pre(proxy(src, i), f'p{i}'), os.path.join(tmp, f'p{i}.q.onnx'), Reader(name, frames), cache)
    run(pre(src, f'm{i}'), dst, Reader(name, []), cache)
    exact_resize(src, dst)
    print('wrote', dst)
