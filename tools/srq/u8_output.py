"""Make a W8A8 QDQ model hand back its 8-bit output as it is (plan 2.1).

  python u8_output.py model.onnx [out.onnx]      (no out: the file is changed in place)

The model ends with DequantizeLinear(q, scale, zero) -> 'output' (float, 1x3xHxW). That node is removed: the graph output becomes
the uint8 tensor q (same shape, still named 'output'), and scale / zero point go into the model's metadata (aib.out_scale,
aib.out_zero), where the app reads them (NpuEnhancer). Nothing else changes: the NPU runs the same integers, and
(q - zero) * scale is exactly what the removed node computed. The player's GPU turns q into pixels (GlPresenter), instead of the
CPU converting 11 million floats a frame (the "out" stage: 20.9 of 38.5 ms on the S25 Ultra).
Fails (exit 1) if the model does not end that way, or if q has another use.
"""
import sys
import onnx
from onnx import numpy_helper

src = sys.argv[1]
dst = sys.argv[2] if len(sys.argv) > 2 else src
m = onnx.load(src)
g = m.graph
if len(g.output) != 1:
    sys.exit(f'error: {len(g.output)} graph outputs, expected 1')
out = g.output[0]
last = [n for n in g.node if out.name in n.output]
if len(last) != 1 or last[0].op_type != 'DequantizeLinear':
    sys.exit('error: the output does not come from a DequantizeLinear (' + (last[0].op_type if last else 'nothing') + ')')
dq = last[0]
q_name, s_name, z_name = dq.input
inits = {i.name: i for i in g.initializer}
if s_name not in inits or z_name not in inits:
    sys.exit('error: the output scale / zero point are not constants')
scale = numpy_helper.to_array(inits[s_name])
zero = numpy_helper.to_array(inits[z_name])
if scale.size != 1 or zero.size != 1 or zero.dtype.name != 'uint8':
    sys.exit(f'error: expected one uint8 encoding for the whole output, got scale {scale.shape} zero {zero.dtype} {zero.shape}')
users = [n for n in g.node if q_name in n.input]
if users != [dq] or any(o.name == q_name for o in g.output):
    sys.exit('error: the quantized output is used elsewhere')
producer = [n for n in g.node if q_name in n.output]
if len(producer) != 1 or producer[0].op_type != 'QuantizeLinear':
    sys.exit('error: the quantized output does not come from a QuantizeLinear')
g.node.remove(dq)
for i, o in enumerate(producer[0].output):
    if o == q_name:
        producer[0].output[i] = out.name
out.type.tensor_type.elem_type = onnx.TensorProto.UINT8
for k in ('aib.out_scale', 'aib.out_zero'):
    for p in [p for p in m.metadata_props if p.key == k]:
        m.metadata_props.remove(p)
m.metadata_props.add(key='aib.out_scale', value=repr(float(scale.reshape(-1)[0])))
m.metadata_props.add(key='aib.out_zero', value=str(int(zero.reshape(-1)[0])))
onnx.checker.check_model(m)
onnx.save(m, dst)
print(f'{dst}: uint8 output, scale {float(scale.reshape(-1)[0])!r}, zero {int(zero.reshape(-1)[0])}')
