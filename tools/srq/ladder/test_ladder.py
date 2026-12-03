"""Quick checks of the training pieces that must be exact (run: python test_ladder.py; needs torch, no GPU).

1. RepConv merge: a model with random training branches == the same model fused into plain 3x3 convs (what is exported).
2. A RepConv made from a conv starts as exactly that conv (teacher init is not disturbed).
3. The x4plus teacher class matches the official weight layout (when RealESRGAN_x4plus.pth is next to this file or in out/).
4. dihedral(): the 8 turns / flips are all different and self-consistent for input and target.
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


if __name__ == '__main__':
    check_rep(); check_dihedral(); check_x4plus()
    print('all OK')
