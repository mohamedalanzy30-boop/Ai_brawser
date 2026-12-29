"""An x4 network that makes the screen's 2560x1440 picture in one step.

  python fold.py x4_float.onnx out.onnx      (input WxH fixed, output 4Wx4H; e.g. 960x540 -> 3840x2160)

fix_model.py lets the NPU make the whole x4 picture and then shrink it (540p: 3840x2160, averaged to 1920x1080, enlarged to 2560x1440).
On the S25 Ultra that ending took about 23 of the 38 ms (LSDIRCompactC3, 2026-12-29), and it softens the picture. Averaging the x4 picture
down to 2560x1440 is linear, and so is the last convolution, so the two are multiplied into one: g source pixels -> s screen pixels
(540p: 3 -> 8, 720p: 1 -> 2), a convolution with stride g and 3*s*s channels, then DepthToSpace(s). Same numbers as x4 followed by an exact
area average, without any tensor bigger than the screen. Networks: last convolution -> DepthToSpace(4), with or without the input
enlarged by repeating pixels added to it (SRVGGNetCompact, EfRLFN).
"""
import math, sys
import numpy as np
import onnx
from onnx import helper, numpy_helper, shape_inference


def fold(src, dst, out_w=2560, out_h=1440):
    m = onnx.load(src); g = m.graph; const = {i.name: i for i in g.initializer}
    h, w = (d.dim_value for d in g.input[0].type.tensor_type.shape.dim[2:])
    k = math.gcd(out_w, w); grp, s = w // k, out_w // k
    assert h % grp == 0 and h // grp * s == out_h and s < 4 * grp, f'{w}x{h} x4 does not shrink to {out_w}x{out_h} in whole groups'
    d2s = [n for n in g.node if n.op_type == 'DepthToSpace'][-1]
    conv = next(n for n in g.node if d2s.input[0] in n.output)
    at = {a.name: helper.get_attribute_value(a) for a in (*d2s.attribute, *conv.attribute)}
    assert conv.op_type == 'Conv' and at['blocksize'] == 4 and at['mode'] == b'CRD' and at['kernel_shape'] == [3, 3] and at['pads'] == [1] * 4
    after = [n.op_type for n in list(g.node)[list(g.node).index(d2s) + 1:] if n.op_type not in ('Constant', 'Resize')]
    assert after in ([], ['Add']), after
    f = conv.input[0]; W = numpy_helper.to_array(const[conv.input[1]]).astype(np.float64); n_f = W.shape[1]
    W = W.reshape(3, 4, 4, n_f, 3, 3); b = numpy_helper.to_array(const[conv.input[2]]).astype(np.float64).reshape(3, 4, 4)
    # how much of each of the group's 4*grp fine pixels a screen pixel averages: [screen pixel, source pixel, its quarter]
    r = 4 * grp / s
    A = np.array([[max(0, min(r * o + r, y + 1) - max(r * o, y)) / r for y in range(4 * grp)] for o in range(s)]).reshape(s, grp, 4)
    K, B, R = np.zeros((3 * s * s, n_f, grp + 2, grp + 2)), np.zeros(3 * s * s), np.zeros((3 * s * s, 3, grp, grp))
    for y in range(grp):
        for x in range(grp):
            K[:, :, y:y + 3, x:x + 3] += np.einsum('oi,pj,cijfvu->copfvu', A[:, y], A[:, x], W).reshape(-1, n_f, 3, 3)
            B += np.einsum('oi,pj,cij->cop', A[:, y], A[:, x], b).ravel()
            for c in range(3):
                R[c * s * s:(c + 1) * s * s, c, y, x] = np.outer(A[:, y].sum(1), A[:, x].sum(1)).ravel()
    keep = list(g.node)[:list(g.node).index(conv)]
    need = {f}
    for n in reversed(keep):
        need |= set(n.input) if need & set(n.output) else set()
    keep = [n for n in keep if need & set(n.output)]
    del g.node[:]; del g.value_info[:]
    g.node.extend(keep)
    g.initializer.extend(numpy_helper.from_array(v.astype(np.float32), n) for n, v in (('fold_w', K), ('fold_b', B), ('fold_in', R)))
    g.node.append(helper.make_node('Conv', [f, 'fold_w', 'fold_b'], ['fold'], name='fold', kernel_shape=[grp + 2] * 2, strides=[grp] * 2, pads=[1] * 4))
    if after:
        g.node.extend([helper.make_node('Conv', [g.input[0].name, 'fold_in'], ['fold_input'], name='fold_input', kernel_shape=[grp] * 2, strides=[grp] * 2),
                       helper.make_node('Add', ['fold', 'fold_input'], ['fold_sum'], name='fold_sum')])
    g.node.append(helper.make_node('DepthToSpace', ['fold_sum' if after else 'fold'], [g.output[0].name], name='spread', blocksize=s, mode='CRD'))
    used = {i for n in g.node for i in n.input}
    for i in [i for i in g.initializer if i.name not in used]:
        g.initializer.remove(i)
    for d, v in zip(g.output[0].type.tensor_type.shape.dim, (1, 3, out_h, out_w)):
        d.ClearField('dim_param'); d.dim_value = v
    m = shape_inference.infer_shapes(m, strict_mode=True)
    onnx.checker.check_model(m); onnx.save(m, dst)
    return dst


if __name__ == '__main__':
    fold(*sys.argv[1:3])
