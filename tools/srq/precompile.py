"""Compile a quantized video model for the two phones' NPUs ahead of time (until 0.2.166 the phone did this itself, with libQnnHtpPrepare.so:
39 of the APK's 76 MB and 90 more once installed). Linux x86, no phone needed. The app's own files: tools/srq/models, each with its .sha256.

  python precompile.py MODEL.onnx OUT_DIR [--htp 79,68] [--whole]      -> OUT_DIR/<MODEL>-v79.onnx, OUT_DIR/<MODEL>-v68.onnx
  needs its own venv: pip install onnxruntime==1.29.0 onnxruntime-qnn==2.8.0 onnx numpy

onnxruntime-qnn 2.8.0 carries the same Qualcomm QNN build as the app (qnn-runtime in android/media-engine/build.gradle.kts); a file made
by a newer QNN need not open on an older one, so another version stops here (find the onnxruntime-qnn release with the app's QNN).

The result is one EPContext node with the compiled graph inside, between the float input's QuantizeLinear and (float-output models) the
output's DequantizeLinear, which run on the ordinary processor as in the player. --whole puts those two into the compiled graph as well. The app's ONNX Runtime 1.29 does not know two attributes this newer writer adds. One of them maps the node's
tensor names to the names inside the compiled graph, so the names are written into the file itself and both attributes are dropped
(a precaution: only a phone can show what 1.29 accepts).
The model's metadata (aib.out_scale / aib.out_zero, read by NpuEnhancer) is copied over.
"""
import argparse
import os
import re
import sys

import onnx

HERE = os.path.dirname(os.path.abspath(__file__))
# HTP version -> (Qualcomm SoC number, fast on-chip memory (VTCM) in MB): SM8750 = Snapdragon 8 Elite, SM8350 = Snapdragon 888.
# Without the SoC the compiler plans for 4 MB on every chip (seen in the compiled file: vtcm_size=), half of what the 8 Elite has.
CHIPS = {79: (69, 8), 68: (30, 4)}
# the EPContext attributes ONNX Runtime 1.29 (the app's) reads
KNOWN = {'main_context', 'ep_cache_context', 'embed_mode', 'ep_sdk_version', 'partition_name', 'source', 'max_size', 'notes',
         'hardware_architecture', 'onnx_model_filename'}


def app_qnn():
    """The QNN version the app ships, e.g. 2.52.0."""
    t = open(os.path.join(HERE, '../../android/media-engine/build.gradle.kts')).read()
    return re.search(r'com\.qualcomm\.qti:qnn-runtime:([\d.]+)', t).group(1)


def compile_for(src, dst, htp, whole=False):
    """The compiler's own output for one chip, with the player's options (Npu.qnnOptions) plus the chip."""
    import onnxruntime as ort
    import onnxruntime_qnn as q
    if not any(d.ep_name == q.EP_NAME for d in ort.get_ep_devices()):
        ort.register_execution_provider_library(q.EP_NAME, q.get_library_path())
    soc, vtcm = CHIPS[htp]
    so = ort.SessionOptions()
    so.log_severity_level = 3
    for k, v in (('ep.context_enable', '1'), ('ep.context_file_path', dst), ('ep.context_embed_mode', '1')):
        so.add_session_config_entry(k, v)
    so.add_provider_for_devices([d for d in ort.get_ep_devices() if d.ep_name == q.EP_NAME][:1], {
        'backend_path': q.get_qnn_htp_path(), 'htp_performance_mode': 'burst', 'htp_graph_finalization_optimization_mode': '3',
        'htp_arch': str(htp), 'soc_model': str(soc), 'vtcm_mb': str(vtcm),
        'offload_graph_io_quantization': '0' if whole else '1'})
    if os.path.exists(dst):
        os.remove(dst)  # ONNX Runtime refuses to write over an existing file
    # as bytes: from a path the compiled graph's name is made of that path, and the same model gave another file in every folder
    ort.InferenceSession(open(src, 'rb').read(), sess_options=so)


def for_app(m, src):
    """The compiled model [m] in the form the app's ONNX Runtime reads; fails unless the whole network is inside one compiled graph."""
    g = m.graph
    ctx = [n for n in g.node if n.op_type == 'EPContext']
    rest = [n.op_type for n in g.node if n.op_type not in ('EPContext', 'QuantizeLinear', 'DequantizeLinear')]
    if len(ctx) != 1 or rest:
        sys.exit(f'error: {len(ctx)} compiled graphs, left outside the NPU: {rest}')
    a = {x.name: x for x in ctx[0].attribute}
    sdk = a['ep_sdk_version'].s.decode()
    if not sdk.startswith(f'v{app_qnn()}.'):
        sys.exit(f'error: compiled with QNN {sdk}, the app ships {app_qnn()}: install the onnxruntime-qnn release that carries it')
    # "name in this file=name in the compiled graph;..."
    names = dict(p.split('=') for p in a['io_name_overrides'].s.decode().split(';') if p) if 'io_name_overrides' in a else {}
    taken = set(names.values())
    new = lambda x: names.get(x) or (x + '_app' if x in taken else x)
    for n in g.node:
        n.input[:] = [new(x) for x in n.input]
        n.output[:] = [new(x) for x in n.output]
    for v in [*g.input, *g.output, *g.value_info, *g.initializer]:
        v.name = new(v.name)
    for k in set(a) - KNOWN:
        ctx[0].attribute.remove(a[k])
    del m.metadata_props[:]
    m.metadata_props.extend(src.metadata_props)
    return a['ep_cache_context'].s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('model')
    ap.add_argument('out')
    ap.add_argument('--htp', default='79,68')
    ap.add_argument('--whole', action='store_true')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    src = onnx.load(a.model)
    for htp in map(int, a.htp.split(',')):
        dst = os.path.join(a.out, f'{os.path.splitext(os.path.basename(a.model))[0]}-v{htp}.onnx')
        compile_for(a.model, dst, htp, a.whole)
        m = onnx.load(dst)
        graph = for_app(m, src)
        vtcm = {int(v) >> 20 for v in re.findall(rb'vtcm_size=(\d+)', graph)}
        if vtcm != {CHIPS[htp][1]}:
            sys.exit(f'error: compiled for {vtcm} MB of VTCM, expected {CHIPS[htp][1]}')
        onnx.save(m, dst)
        print(f'{dst}: {os.path.getsize(dst) / 1e6:.2f} MB, HTP v{htp}, {CHIPS[htp][1]} MB VTCM')


if __name__ == '__main__':
    main()
