"""Make a W8A8 or A16W8 QDQ model hand back an 8-bit output (plan 2.1).

  python u8_output.py model.onnx [out.onnx]      (no out: the file is changed in place)

The model ends with DequantizeLinear(q, scale, zero) -> 'output' (float, 1x3xHxW). That node is removed: the graph output becomes
the uint8 tensor q (same shape, still named 'output'), and scale / zero point go into the model's metadata (aib.out_scale,
aib.out_zero), where the app reads them (NpuEnhancer). Nothing else changes: the NPU runs the same integers, and
(q - zero) * scale is exactly what the removed node computed. The player's GPU turns q into pixels (GlPresenter), instead of the
CPU converting 11 million floats a frame (the "out" stage: 20.9 of 38.5 ms on the S25 Ultra).
A 16-bit output (A16W8) is rounded to 8 bits by one more QuantizeLinear, scale 1/255 and zero 0, so q is the pixel itself. Only for a
model whose picture is clamped to 0..1 and ends with DepthToSpace (tools/srq/filmx2).
Fails (exit 1) if the model does not end that way, or if q has another use.
"""
import sys
import numpy as np
import onnx
from onnx import helper, numpy_helper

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
if scale.size != 1 or zero.size != 1 or zero.dtype.name not in ('uint8', 'uint16'):
    sys.exit(f'error: expected one uint8 or uint16 encoding for the whole output, got scale {scale.shape} zero {zero.dtype} {zero.shape}')
users = [n for n in g.node if q_name in n.input]
if users != [dq] or any(o.name == q_name for o in g.output):
    sys.exit('error: the quantized output is used elsewhere')
producer = [n for n in g.node if q_name in n.output]
if len(producer) != 1 or producer[0].op_type != 'QuantizeLinear':
    sys.exit('error: the quantized output does not come from a QuantizeLinear')
if zero.dtype.name == 'uint16':
    top = (65535 - float(zero.reshape(-1)[0])) * float(scale.reshape(-1)[0])
    if int(zero.reshape(-1)[0]) != 0 or not 0.99 < top < 1.01:
        sys.exit(f'error: the 16-bit output does not span 0..1 (zero {int(zero.reshape(-1)[0])}, top {top:.4f})')
    # The step to 8 bits goes before the DepthToSpace that ends the network: the pixels only change places there. After it, ONNX Runtime
    # 1.29's change of layout for the NPU leaves a Transpose with 16 bits in and 8 out, which the NPU refuses (S25 Ultra, 2026-12-29),
    # and the processor then does it for every frame.
    spread = next((n for n in g.node if n.op_type == 'DepthToSpace' and producer[0].input[0] in n.output), None)
    if spread is None or sum(producer[0].input[0] in n.input for n in g.node) != 1:
        sys.exit('error: a 16-bit output must come straight from a DepthToSpace')
    scale, zero = np.array(1 / 255, np.float32), np.array(0, np.uint8)
    s8, z8 = out.name + '_u8_scale', out.name + '_u8_zero'
    g.initializer.extend([numpy_helper.from_array(scale, s8), numpy_helper.from_array(zero, z8)])
    for v in [v for v in g.value_info if v.name in (*spread.output, *producer[0].output, *dq.output)]:
        g.value_info.remove(v)  # their shapes were those after DepthToSpace
    for n in (spread, producer[0], dq):
        g.node.remove(n)
    producer[0].input[0] = spread.input[0]
    dq.output[0] = out.name + '_16bit'
    spread.input[0], spread.output[0] = out.name + '_pixels', out.name + '_spread'
    g.node.extend([producer[0], dq,
                   helper.make_node('QuantizeLinear', [dq.output[0], s8, z8], [out.name + '_8bit'], name='to_u8'),
                   helper.make_node('DequantizeLinear', [out.name + '_8bit', s8, z8], [spread.input[0]], name='from_u8'), spread,
                   helper.make_node('QuantizeLinear', [spread.output[0], s8, z8], [out.name], name='u8_output')])
else:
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
