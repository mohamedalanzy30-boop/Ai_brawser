"""Add a per-slot delta (npy, 48 values) to the last conv bias:  bias_apply.py delta.npy float.onnx:out.onnx [...]"""
import sys
import numpy as np
import onnx
from onnx import numpy_helper
delta = np.load(sys.argv[1]).astype(np.float32)
for pr in sys.argv[2:]:
    src, dst = pr.split(':')
    m = onnx.load(src)
    last = [n for n in m.graph.node if n.op_type == 'Conv'][-1]
    b = {i.name: i for i in m.graph.initializer}[last.input[2]]
    b.CopyFrom(numpy_helper.from_array(numpy_helper.to_array(b) + delta, b.name))
    onnx.save(m, dst)
