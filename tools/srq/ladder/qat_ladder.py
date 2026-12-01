"""W8A8 QAT of a ladder student (step 4 of the 4x4 work, applied to the phase 4 models), exported with the SAME encodings.

Same method as tools/srq/qat.py (shared code in tools/srq/qat_core.py): the student is the float ONNX run in torch with fake-quant
exactly where the W8A8 QDQ model quantizes (per-channel int8 weights with fixed scales, every activation with its fixed
scale / zero point), teacher = the frozen float student (self-distillation), loss = L1 + PHASE_W x spread of the 16 position
means on flat crops, HTP fusion modelled for v79 (Conv+PReLU fused) and v68 (not fused): --fuse both.
Unlike qat.py the graph is interpreted generically (Conv, PRelu, SpaceToDepth, DepthToSpace, Resize, Add, AveragePool), so the
unshuffle model (SpaceToDepth + bilinear residual) and any LiteSR depth work without code changes.

  python qat_ladder.py --pack out/pack --name unshuf720 --data clips/ [--steps 2000 --device auto]
Reads  acc/<name>_float.onnx, acc/<name>_mm.onnx, time/<name>-*-a8w8.onnx
Writes acc/<name>_qat.onnx, time/<name>-<W>x<H>-a8w8qat.onnx (integers replaced, encodings untouched), ladder.json
"""
import argparse, os, subprocess, sys, time
import numpy as np
import onnx
import torch
import torch.nn.functional as F
from onnx import numpy_helper

HERE = os.path.dirname(os.path.abspath(__file__))
SRQ = os.path.dirname(HERE)
sys.path[:0] = [HERE, SRQ]
import data, export  # noqa: E402
from qat_core import read_encodings, fq, fq_weight, phase_spread, flat_crop, write_weights  # noqa: E402
from distill import pick_device  # noqa: E402


class GraphNet:
    """Runs a float ONNX graph of the ladder's op set in torch, optionally with the QDQ model's fake-quant."""

    def __init__(self, f_onnx, enc, qi, dev):
        m = onnx.load(f_onnx)
        self.g, self.enc, self.dev = m.graph, enc, dev
        init = {i.name: numpy_helper.to_array(i) for i in m.graph.initializer}
        for n in m.graph.node:
            if n.op_type == 'Constant':
                init[n.output[0]] = numpy_helper.to_array(n.attribute[0].t)
        self.const = init
        self.nodes = [n for n in m.graph.node if n.op_type != 'Constant']
        self.convs = [n for n in self.nodes if n.op_type == 'Conv']
        feeds_prelu = {n.input[0] for n in self.nodes if n.op_type == 'PRelu'}
        self.fusable = {c.output[0] for c in self.convs if c.output[0] in feeds_prelu}
        self.W = [torch.nn.Parameter(torch.tensor(init[c.input[1]], device=dev)) for c in self.convs]
        self.B = [torch.nn.Parameter(torch.tensor(init[c.input[2]], device=dev)) for c in self.convs]
        self.W0 = [w.detach().clone() for w in self.W]; self.B0 = [b.detach().clone() for b in self.B]
        self.WS = [torch.tensor(qi[c.input[1] + '_scale'], device=dev).reshape(-1, 1, 1, 1) for c in self.convs]
        self.BS = [torch.tensor(qi[c.input[2] + '_quantized_scale'], device=dev) for c in self.convs]  # int32 bias step
        self.slope = {n.output[0]: torch.tensor(init[n.input[1]], device=dev).reshape(1, -1, 1, 1) for n in self.nodes if n.op_type == 'PRelu'}
        # quantize_static also quantizes the PReLU slopes (8-bit, own scale / zero point): the student uses those DEQUANTIZED
        # values, or it would train against numbers the NPU never sees (qat.py uses the float slopes: measured 4.4 grey mean
        # |torch - ORT QDQ| on x4v3 with float slopes, see the ladder README)
        self.slope_q = {}
        for n in self.nodes:
            if n.op_type == 'PRelu' and n.input[1] + '_quantized' in qi:
                k = n.input[1]
                self.slope_q[n.output[0]] = torch.tensor((qi[k + '_quantized'].astype(np.float32) - qi[k + '_zero_point'].astype(np.float32))
                                                         * qi[k + '_scale'], device=dev).reshape(1, -1, 1, 1)
        self.in_name, self.out_name = m.graph.input[0].name, m.graph.output[0].name
        for o in [o for n in self.nodes for o in n.output if o not in enc and o + '_QuantizeLinear_Input' in enc]:
            enc[o] = enc[o + '_QuantizeLinear_Input']  # graph output: quantize_static renames the producer's output
        missing = [o for n in self.nodes for o in n.output if o not in enc]
        if missing:
            print(f'note: {len(missing)} tensors without an encoding (not fake-quantized): {missing[:4]}')

    @staticmethod
    def attr(n, k, d=None):
        for a in n.attribute:
            if a.name == k:
                return onnx.helper.get_attribute_value(a)
        return d

    def __call__(self, x, quant, fuse=True, trace=None):
        q = (lambda t, name: fq(t, self.enc.get(name))) if quant else (lambda t, name: t)
        env = {self.in_name: q(x, self.in_name)}
        ci = 0
        for n in self.nodes:
            i0 = env.get(n.input[0]) if n.input else None
            o = n.output[0]; op = n.op_type
            if op == 'Conv':
                w, b = (self.W[ci], self.B[ci]) if quant else (self.W0[ci], self.B0[ci])
                if quant:
                    w = fq_weight(w, self.WS[ci])
                    b = b + (torch.round(b / self.BS[ci]) * self.BS[ci] - b).detach()
                pads = self.attr(n, 'pads', [0, 0, 0, 0])
                y = F.conv2d(i0, w, b, stride=self.attr(n, 'strides', [1, 1]), padding=(pads[0], pads[1]),
                             dilation=self.attr(n, 'dilations', [1, 1]), groups=self.attr(n, 'group', 1))
                ci += 1
                env[o] = y if (quant and fuse and o in self.fusable) else q(y, o)
                continue
            if op == 'PRelu':
                y = torch.where(i0 >= 0, i0, i0 * (self.slope_q.get(o, self.slope[o]) if quant else self.slope[o]))
            elif op == 'Add':
                y = env[n.input[0]] + env[n.input[1]]
            elif op == 'DepthToSpace':
                b = self.attr(n, 'blocksize')
                if self.attr(n, 'mode', b'DCR') in (b'CRD', 'CRD'):
                    y = F.pixel_shuffle(i0, b)
                else:
                    N, C, H, W_ = i0.shape
                    y = i0.reshape(N, b, b, C // (b * b), H, W_).permute(0, 3, 4, 1, 5, 2).reshape(N, C // (b * b), H * b, W_ * b)
            elif op == 'SpaceToDepth':
                b = self.attr(n, 'blocksize'); N, C, H, W_ = i0.shape
                y = i0.reshape(N, C, H // b, b, W_ // b, b).permute(0, 3, 5, 1, 2, 4).reshape(N, C * b * b, H // b, W_ // b)
            elif op == 'Resize':
                mode = self.attr(n, 'mode', b'nearest'); mode = mode.decode() if isinstance(mode, bytes) else mode
                sc = self.const.get(n.input[2]) if len(n.input) > 2 and n.input[2] else None
                if sc is not None and sc.size:
                    kw = dict(scale_factor=(float(sc[2]), float(sc[3])))
                else:
                    kw = dict(size=tuple(int(v) for v in self.const[n.input[3]][2:]))
                if mode == 'nearest':
                    y = F.interpolate(i0, mode='nearest', **kw)
                else:
                    ct = self.attr(n, 'coordinate_transformation_mode', b'half_pixel')
                    y = F.interpolate(i0, mode='bilinear', align_corners=ct in (b'align_corners', 'align_corners'), **kw)
            elif op == 'AveragePool':
                k = self.attr(n, 'kernel_shape'); y = F.avg_pool2d(i0, k, self.attr(n, 'strides', k))
            else:
                raise SystemExit(f'qat_ladder: op {op} not supported')
            env[o] = q(y, o)
        if trace is not None: trace.update(env)
        return env[self.out_name]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--pack', required=True); ap.add_argument('--name', required=True)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--frames', nargs='+', help='raw rgb24 path.rgb:WxH (frames at the size the student sees)')
    g.add_argument('--data', nargs='+', help='videos / images / folders')
    ap.add_argument('--height', type=int, help='frame height (default 720 unshuffle, 540 lite)')
    ap.add_argument('--steps', type=int, default=int(os.environ.get('QAT_STEPS', 2000)))
    ap.add_argument('--lr', type=float, default=float(os.environ.get('QAT_LR', 5e-5)))
    ap.add_argument('--phase', type=float, default=float(os.environ.get('QAT_PHASE', 3.0)), help='weight of the 4x4 phase spread')
    ap.add_argument('--flat', type=float, default=float(os.environ.get('QAT_FLAT', 0.5)), help='share of flat synthetic crops')
    ap.add_argument('--crop', type=int, default=int(os.environ.get('QAT_CROP', 128)))
    ap.add_argument('--batch', type=int, default=int(os.environ.get('QAT_BATCH', 8)))
    ap.add_argument('--fuse', default=os.environ.get('QAT_FUSE', 'both'), choices=['1', '0', 'both'], help='1 = v79, 0 = v68, both')
    ap.add_argument('--device', default='auto'); ap.add_argument('--log-every', type=int, default=100)
    a = ap.parse_args()

    torch.manual_seed(0)
    dev = pick_device(a.device)
    acc = os.path.join(a.pack, 'acc')
    f64, q64 = os.path.join(acc, f'{a.name}_float.onnx'), os.path.join(acc, f'{a.name}_mm.onnx')
    enc, qi = read_encodings(onnx.load(q64))
    net = GraphNet(f64, enc, qi, dev)
    unshuf = any(n.op_type == 'SpaceToDepth' for n in net.nodes)
    if unshuf: assert a.crop % 2 == 0
    fuse_modes = {'1': [True], '0': [False], 'both': [True, False]}[a.fuse]
    frames = data.load(a.frames or a.data, a.height or (720 if unshuf else 540))
    crops = data.Crops(frames, a.crop, seed=1)
    gen = torch.Generator().manual_seed(1)

    def batch():
        nf = int(round(a.batch * a.flat))
        real = torch.from_numpy(crops(a.batch - nf)) if a.batch - nf else torch.zeros(0, 3, a.crop, a.crop)
        flat = torch.stack([flat_crop(gen, a.crop) for _ in range(nf)]) if nf else torch.zeros(0, 3, a.crop, a.crop)
        return torch.cat([real, flat]).to(dev), nf

    opt = torch.optim.Adam(net.W + net.B, lr=a.lr)
    print(f'QAT {a.name}: {len(net.convs)} convs, {len(enc)} encodings, fuse {a.fuse}, device {dev}, steps {a.steps}, crop {a.crop} x{a.batch}', flush=True)
    t0 = time.time()
    for it in range(a.steps + 1):
        x, nf = batch()
        with torch.no_grad():
            t = net(x, False)
        l1 = ps = 0
        for fu in fuse_modes:
            s = net(x, True, fu)
            l1 = l1 + (s - t).abs().mean() * 255 / len(fuse_modes)
            ps = ps + (phase_spread((s - t)[len(x) - nf:]) if nf else torch.zeros((), device=dev)) / len(fuse_modes)
        loss = l1 + a.phase * ps
        opt.zero_grad(); loss.backward(); opt.step()
        if it % a.log_every == 0 or it == a.steps:
            print(f'step {it:5d}  L1 {l1.item():.3f} grey  phase rms {ps.item():.3f}  ({(time.time() - t0) / (it + 1):.2f} s/step)', flush=True)

    write_weights(q64, os.path.join(acc, f'{a.name}_qat.onnx'), net.convs, net.W, net.B)
    tdir = os.path.join(a.pack, 'time')
    for f in sorted(os.listdir(tdir)):
        if f.startswith(a.name + '-') and f.endswith('-a8w8.onnx'):
            # the app's recipe for its *-w8a8qat video models: integers + encodings of the 64x64 model, the tail keeps its own
            subprocess.run([sys.executable, os.path.join(SRQ, 'transplant.py'), os.path.join(acc, f'{a.name}_qat.onnx'),
                            os.path.join(tdir, f), os.path.join(tdir, f.replace('-a8w8.onnx', '-a8w8qat.onnx'))], check=True)
    export.write_index(a.pack)


if __name__ == '__main__':
    main()
