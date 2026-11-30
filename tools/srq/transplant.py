"""Copy a trained QDQ model's integers and encodings into a QDQ video model of the same network (any input size).

  python transplant.py trained64_qdq.onnx video_qdq_in.onnx video_qdq_out.onnx

Every initializer of the video model whose name and shape also exist in the trained model is replaced: int8 conv weights and their
scales, int32 biases and their scales, and the activation scales / zero points of the shared tensors (input, conv, PReLU, DepthToSpace,
Add). The video model's extra tail (AvgPool / Resize to 2560x1440) keeps its own encodings. Fails if any conv weight is not covered,
so the NPU runs exactly the numbers that were measured on the phone with the 64x64 model.
"""
import sys
import onnx
from onnx import numpy_helper

src, dst, out = sys.argv[1:4]
s = {i.name: i for i in onnx.load(src).graph.initializer}
m = onnx.load(dst)
done, kept = 0, []
for t in m.graph.initializer:
    o = s.get(t.name)
    if o is not None and list(o.dims) == list(t.dims) and o.data_type == t.data_type:
        t.CopyFrom(o); done += 1
    else:
        kept.append(t.name)
w_in_model = [t.name for t in m.graph.initializer if t.name.endswith('_quantized') and t.data_type == onnx.TensorProto.INT8]
w_missing = [n for n in w_in_model if n in kept]
print(f'replaced {done} initializers, kept {len(kept)}; int8 weights not covered: {len(w_missing)}')
if w_missing:
    sys.exit('error: trained model does not cover ' + ', '.join(w_missing[:5]))
print('kept (own encodings):', ', '.join(kept[:12]) + (' ...' if len(kept) > 12 else ''))
onnx.save(m, out)
print('wrote', out)
