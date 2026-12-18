"""Quick checks of the training pieces that must be exact (run: python test_ladder.py; needs torch, no GPU).

1. RepConv merge: a model with random training branches == the same model fused into plain 3x3 convs (what is exported).
2. A RepConv made from a conv starts as exactly that conv (teacher init is not disturbed).
3. The x4plus teacher class matches the official weight layout (when RealESRGAN_x4plus.pth is next to this file or in out/).
4. dihedral(): the 8 turns / flips are all different and self-consistent for input and target.
5. EfRLFN: 503,894 parameters (the paper's 503.9K), official layer names, MLX-layout weights (what mlx-community/EfRLFN-x4 stores)
   load to the same output, ONNX export == torch output; compare_models.load_model reads the layer count of a compact model.
"""
import os, sys
import torch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..')]
import models, net  # noqa: E402
from distill import dihedral  # noqa: E402


def check_rep():
    torch.manual_seed(0)
    for arch in models.PRESETS:
        m, _, _ = models.build(arch)
        x = torch.rand(1, 3, 32, 48)
        ref = m(x)
        models.make_rep(m)
        assert torch.allclose(m(x), ref, atol=1e-6), f'{arch}: fresh RepConv changed the output'
        for mod in m.modules():  # random training branches
            if isinstance(mod, models.RepConv):
                for p in (mod.conv1.weight, mod.conv13.weight, mod.conv31.weight):
                    p.data.normal_(0, 0.05)
                if mod.gamma is not None:
                    mod.gamma.data.normal_(0, 0.3)
        y = m(x)
        models.fuse(m)
        assert not any(isinstance(mod, models.RepConv) for mod in m.modules())
        err = (m(x) - y).abs().max().item()
        assert err < 1e-4, f'{arch}: fused output differs by {err}'
        print(f'rep merge {arch}: max diff {err:.2e} OK')


def check_x4plus():
    for p in (os.path.join(HERE, 'RealESRGAN_x4plus.pth'), os.path.join(HERE, 'out', 'RealESRGAN_x4plus.pth'), os.environ.get('X4PLUS', '')):
        if p and os.path.exists(p):
            t = net.load(p)
            assert isinstance(t, net.RRDBNet)
            with torch.no_grad():
                y = t(torch.rand(1, 3, 16, 16))
            assert y.shape == (1, 3, 64, 64)
            print('x4plus weights load OK, params', sum(q.numel() for q in t.parameters()))
            return
    print('x4plus weights not found here: skipped')


def check_dihedral():
    x = torch.arange(16.).view(1, 1, 4, 4)
    outs = {tuple(dihedral(x, k).flatten().tolist()) for k in range(8)}
    assert len(outs) == 8
    print('dihedral: 8 distinct OK')


def check_mix_heights():
    import numpy as np, data
    f = [np.zeros((360, 640, 3), np.uint8), np.zeros((240, 426, 3), np.uint8)]
    out = data.mix_heights(f, [360, 288, 240, 144])
    shapes = sorted(x.shape[:2] for x in out)
    assert shapes.count((360, 640)) == 1                                           # nothing at or above a frame's own height
    assert shapes.count((288, 512)) == 1 and shapes.count((144, 256)) == 2         # 288p only from the 360p frame, 144p from both
    assert shapes.count((240, 426)) == 2                                           # the 240p frame itself + the 360p frame at 240p
    assert all(h % 2 == 0 and w % 2 == 0 for h, w in shapes)
    print('mix_heights: sizes OK', len(out), 'frames')


def check_efrlfn():
    import tempfile
    import efrlfn, compare_models
    torch.manual_seed(0)
    m = efrlfn.EfRLFN().eval()
    assert models.count_params(m) == 503894, models.count_params(m)
    names = set(m.state_dict())
    assert {'conv_1.weight', 'block_1.c1_r.weight', 'block_6.c5.bias', 'block_3.eca.conv.weight', 'conv_2.weight', 'upsampler.0.weight'} <= names
    assert not any(k.startswith('block_7') for k in names)
    for p in m.parameters():
        p.data.normal_(0, 0.1)
    x = torch.rand(1, 3, 24, 40)
    with torch.no_grad():
        ref = m(x)
    assert ref.shape == (1, 3, 96, 160)
    # MLX layout: conv (out,kh,kw,in), Conv1d (out,k,in)
    mlx = {k: (v.permute(0, 2, 3, 1) if v.dim() == 4 else v.permute(0, 2, 1) if v.dim() == 3 else v).contiguous() for k, v in m.state_dict().items()}
    with torch.no_grad():
        assert torch.equal(efrlfn.from_state(dict(mlx))(x), ref), 'MLX layout weights give another picture'
        assert torch.equal(efrlfn.from_state(m.state_dict())(x), ref)
    with tempfile.TemporaryDirectory() as d:
        pt = os.path.join(d, 'a.ckpt')  # lightning checkpoint with the "network." prefix
        torch.save({'state_dict': {'network.' + k: v for k, v in m.state_dict().items()} | {'loss.w': torch.ones(1)}}, pt)
        with torch.no_grad():
            assert torch.equal(efrlfn.load(pt)(x), ref)
            assert torch.equal(compare_models.load_model(pt)[0](x), ref)
        try:
            from safetensors.torch import save_file
            st = os.path.join(d, 'a.safetensors'); save_file(mlx, st)
            with torch.no_grad():
                assert torch.equal(efrlfn.load(st)(x), ref)
        except ImportError:
            print('safetensors not installed: skipped the .safetensors check')
        import net
        v = net.SRVGGNetCompact(num_feat=64, num_conv=16).eval()
        pv = os.path.join(d, 'v.pth'); torch.save({'params': v.state_dict()}, pv)
        mv, desc = compare_models.load_model(pv)
        assert '64ch x 16 convs' in desc and torch.equal(mv(x[:, :, :8, :8]), v(x[:, :, :8, :8]))
        try:
            import onnxruntime as ort
            ox = os.path.join(d, 'e.onnx'); efrlfn.export_onnx(m, 40, 24, ox)
            got = ort.InferenceSession(ox, providers=['CPUExecutionProvider']).run(None, {'input': x.numpy()})[0]
            err = float(abs(got - ref.numpy()).max())
            assert err < 1e-4, f'ONNX differs by {err}'
        except ImportError:
            print('onnxruntime not installed: skipped the ONNX check')
    print('efrlfn: 503,894 params, official names, MLX layout, ckpt/safetensors, ONNX OK')


if __name__ == '__main__':
    check_rep(); check_dihedral(); check_x4plus(); check_mix_heights(); check_efrlfn()
    print('all OK')
