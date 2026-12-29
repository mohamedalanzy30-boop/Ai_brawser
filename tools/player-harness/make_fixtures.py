"""The tiny stand-in models of PipelineTest (onnx only; run: python3 make_fixtures.py). They enlarge 640x360 four times without
learning anything, in a few milliseconds on a CPU, with the output kinds the app knows: 8-bit planes and float."""
import os
import onnx
from onnx import TensorProto as T, helper as h

here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "src/test/resources")
one = [h.make_tensor("s", T.FLOAT, [], [1 / 255]), h.make_tensor("z", T.UINT8, [], [0]), h.make_tensor("x4", T.FLOAT, [4], [1, 1, 4, 4])]
for name, kind in (("tiny-u8.onnx", T.UINT8), ("tiny-float.onnx", T.FLOAT)):
    u8 = kind == T.UINT8
    nodes = ([h.make_node("QuantizeLinear", ["input", "s", "z"], ["q"])] if u8 else []) + [
        h.make_node("Resize", ["q" if u8 else "input", "", "x4"], ["output"], mode="nearest", coordinate_transformation_mode="asymmetric", nearest_mode="floor")]
    g = h.make_graph(nodes, name, [h.make_tensor_value_info("input", T.FLOAT, [1, 3, 360, 640])], [h.make_tensor_value_info("output", kind, [1, 3, 1440, 2560])], one if u8 else one[2:])
    m = h.make_model(g, opset_imports=[h.make_opsetid("", 17)], ir_version=8)
    if u8:
        h.set_model_props(m, {"aib.out_scale": repr(1 / 255), "aib.out_zero": "0"})  # as tools/srq/u8_output.py writes them
    onnx.checker.check_model(m)
    onnx.save(m, os.path.join(here, name))
