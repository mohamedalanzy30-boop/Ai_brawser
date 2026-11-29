"""SRVGGNetCompact (Real-ESRGAN realesr-general-x4v3) in PyTorch, same layout as xinntao/Real-ESRGAN.

  python net.py realesr-general-x4v3.pth out.onnx H W   -> fixed-size float ONNX (1x3xHxW -> 1x3x4Hx4W)
"""
import sys
import torch
from torch import nn
import torch.nn.functional as F


class SRVGGNetCompact(nn.Module):
    def __init__(self, num_in_ch=3, num_out_ch=3, num_feat=64, num_conv=32, upscale=4):
        super().__init__()
        self.upscale = upscale
        body = [nn.Conv2d(num_in_ch, num_feat, 3, 1, 1), nn.PReLU(num_parameters=num_feat)]
        for _ in range(num_conv):
            body += [nn.Conv2d(num_feat, num_feat, 3, 1, 1), nn.PReLU(num_parameters=num_feat)]
        body.append(nn.Conv2d(num_feat, num_out_ch * upscale * upscale, 3, 1, 1))
        self.body = nn.ModuleList(body)
        self.upsampler = nn.PixelShuffle(upscale)

    def forward(self, x):
        out = x
        for m in self.body:
            out = m(out)
        out = self.upsampler(out)
        return out + F.interpolate(x, scale_factor=self.upscale, mode='nearest')


def load(path):
    net = SRVGGNetCompact()
    sd = torch.load(path, map_location='cpu', weights_only=True)
    sd = sd.get('params_ema', sd.get('params', sd))
    net.load_state_dict(sd, strict=True)
    return net.eval()


if __name__ == '__main__':
    pth, dst, h, w = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    net = load(pth)
    torch.onnx.export(net, torch.zeros(1, 3, h, w), dst, input_names=['input'], output_names=['output'], opset_version=17, dynamo=False)
    print('exported', dst)
