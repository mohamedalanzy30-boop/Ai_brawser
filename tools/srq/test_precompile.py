"""Checks precompile.py on the app's own model at 64x64 (run in the venv precompile.py needs; about 30 s, no phone), and that the compiled
files the app ships (tools/srq/models/*-v68.onnx, *-v79.onnx) are what it makes of that model.

For each phone chip, on Qualcomm's HTP simulator: the precompiled file gives exactly the picture the model gives when it is compiled at
load time, it holds only what the app's ONNX Runtime 1.29 knows, and it keeps the 8-bit output's metadata.
"""
import os
import subprocess
import sys
import tempfile

import numpy as np
import onnx

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import htp_sim  # noqa: E402  (registers the QNN provider)
import precompile  # noqa: E402


def main():
    y, x = np.mgrid[0:64, 0:64]
    img = np.stack([x / 63, y / 63, (x // 8 + y // 8) % 2 * 0.6 + 0.2], -1) + np.random.default_rng(1).normal(0, 0.02, (64, 64, 3))
    img = img.clip(0, 1).astype(np.float32)
    with tempfile.TemporaryDirectory() as d:
        shipped = os.path.join(HERE, 'models/lsdir-640x360-w8a8.onnx')
        subprocess.run([sys.executable, os.path.join(HERE, 'precompile.py'), shipped, d], check=True)
        for htp in precompile.CHIPS:
            name = f'lsdir-640x360-w8a8-v{htp}.onnx'
            assert open(os.path.join(d, name), 'rb').read() == open(os.path.join(HERE, 'models', name), 'rb').read(), f'{name} is not made of this model: run precompile.py again'
        print('the compiled files in models/ are of the model there')
        src = os.path.join(d, 'model.onnx')
        m = onnx.load(shipped)
        for v, size in ((m.graph.input[0], 64), (m.graph.output[0], 256)):  # convolutions only: the same weights take any size
            v.type.tensor_type.shape.dim[2].dim_value = v.type.tensor_type.shape.dim[3].dim_value = size
        del m.graph.value_info[:]
        onnx.save(m, src)
        subprocess.run([sys.executable, os.path.join(HERE, 'precompile.py'), src, d], check=True)
        for htp in precompile.CHIPS:
            out = os.path.join(d, f'model-v{htp}.onnx')
            m = onnx.load(out)
            node = [n for n in m.graph.node if n.op_type == 'EPContext'][0]
            extra = {a.name for a in node.attribute} - precompile.KNOWN
            assert not extra, f'{out}: attributes ONNX Runtime 1.29 does not know: {extra}'
            assert list(m.metadata_props) == list(onnx.load(src).metadata_props), f'{out}: metadata lost'
            a = htp_sim.run(htp_sim.session(src, arch=str(htp)), img)
            b = htp_sim.run(htp_sim.session(out, arch=str(htp)), img)
            assert a.dtype == b.dtype == np.uint8 and a.shape == b.shape == (1, 3, 256, 256), (a.dtype, b.dtype, a.shape, b.shape)
            assert np.ptp(a) > 0 and np.array_equal(a, b), f'{out}: up to {np.abs(a.astype(float) - b).max()} off'
            print(f'{os.path.basename(out)}: same picture as compiling at load time')


if __name__ == '__main__':
    main()
