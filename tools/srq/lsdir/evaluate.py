"""How the picture of a 640x360 video model looks, on 14 film clips: the files the app ships, on a computer.

  LSDIR_WORK=<folder> python evaluate.py today=realesr-x4v3-640x360-w8a8qat.onnx new=lsdir-640x360-w8a8.onnx      (about a minute per model)

6 clips of Tears of Steel, 8 of Big Buck Bunny (grey), made four times smaller, through H.264 at crf 23 and enlarged by the model. PSNR and
SSIM on brightness; detail (1 = as sharp as the original, more = noise) and how much of it is the original's; LPIPS-Alex (lower = looks
closer); colour shift of 255. LSDIR_WORK holds what is not in the repository:
  films/{tos,ed,glass,cam2,cam3}.mp4  Tears of Steel, Elephants Dream, Glass Half, Caminandes 2 and 3 (Blender Foundation; build.py)
  val.npz                             the Big Buck Bunny frames, hr_bbb_clip00_0 .. clip07_2 (tools/srq/filmx2 of pull request 48)
  alexnet-torch.onnx, lpips_alex.npz  AlexNet, and the LPIPS weights read by lpips_weights.py
"""
import collections, os, subprocess, sys
import numpy as np
S = os.environ.get('LSDIR_WORK', '.')
TESTS = (481.458, 499.917, 518.458, 540.5, 553.417, 568.583)  # Tears of Steel, seconds


def raw(cmd, inp=None):
    return subprocess.run(cmd, input=inp, stdout=subprocess.PIPE, check=True).stdout


def read(film, t, n, w, h, vf=None):
    """[n] frames of a film from second [t], uint8 n,h,w,3."""
    a = raw(['ffmpeg', '-v', 'error', '-threads', '1', '-ss', f'{t:.3f}', '-i', f'{S}/films/{film}.mp4', '-frames:v', str(n), '-vf',
             (vf or f'scale={w}:{h}:flags=lanczos+accurate_rnd:in_color_matrix=bt709') + ',format=rgb24', '-f', 'rawvideo', '-'])
    return np.frombuffer(a, np.uint8).reshape(-1, h, w, 3)


def h264(rgb, crf):
    """uint8 t,h,w,3 -> the same frames after one H.264 (yuv420p) round trip."""
    t, h, w, _ = rgb.shape
    enc = raw(['ffmpeg', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{w}x{h}', '-r', '24', '-i', '-', '-vf', 'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p',
               '-c:v', 'libx264', '-preset', 'medium', '-crf', str(crf), '-g', '250', '-threads', '1', '-f', 'h264', '-'], rgb.tobytes())
    dec = raw(['ffmpeg', '-v', 'error', '-f', 'h264', '-i', '-', '-vf', 'scale=in_color_matrix=bt709:in_range=tv:flags=bicubic+accurate_rnd,format=rgb24', '-fps_mode', 'passthrough', '-f', 'rawvideo', '-'], enc)
    a = np.frombuffer(dec, np.uint8).reshape(-1, h, w, 3); assert len(a) == t, (len(a), t)
    return a


def main():
    import onnx, onnxruntime as ort, torch, torch.nn.functional as F
    from onnx import numpy_helper
    torch.set_num_threads(2)
    luma = lambda x: (x * torch.tensor([.2126, .7152, .0722]).view(1, 3, 1, 1)).sum(1)[0] * 255  # 0..1 -> h,w 0..255
    g = torch.exp(-((torch.arange(11.) - 5) ** 2) / 4.5); g = g / g.sum(); gauss = (g[:, None] * g[None])[None, None]
    edges = torch.tensor([[0, 1, 0], [1, -4, 1], [0, 1, 0.]])[None, None]

    def ssim(a, b):
        f = lambda x: F.conv2d(x[None, None], gauss); ma, mb = f(a), f(b)
        va, vb, c = f(a * a) - ma ** 2, f(b * b) - mb ** 2, f(a * b) - ma * mb
        return float((((2 * ma * mb + 6.5025) * (2 * c + 58.5225)) / ((ma ** 2 + mb ** 2 + 6.5025) * (va + vb + 58.5225))).mean())

    def detail(a, b):
        p, q = F.conv2d(a[None, None], edges), F.conv2d(b[None, None], edges)
        return float(p.abs().mean() / q.abs().mean()), float((p * q).sum() / (p.norm() * q.norm() + 1e-9))

    w = {i.name: torch.from_numpy(numpy_helper.to_array(i).copy()) for i in onnx.load(S + '/alexnet-torch.onnx').graph.initializer if i.name.startswith('features')}
    layers = [(w[f'features.{i}.weight'], w[f'features.{i}.bias'], st, p, pool) for i, st, p, pool in ((0, 4, 2, 0), (3, 1, 2, 1), (6, 1, 1, 1), (8, 1, 1, 0), (10, 1, 1, 0))]
    z = np.load(S + '/lpips_alex.npz'); lin = [torch.from_numpy(z[k]) for k in sorted(z.files)]

    def features(x):
        x = (x * 2 - 1 - torch.tensor([-.030, -.088, -.188]).view(1, 3, 1, 1)) / torch.tensor([.458, .448, .450]).view(1, 3, 1, 1); r = []
        for k, b, st, p, pool in layers:
            x = F.relu(F.conv2d(F.max_pool2d(x, 3, 2) if pool else x, k, b, st, p)); r.append(x / (x.pow(2).sum(1, keepdim=True).sqrt() + 1e-10))
        return r
    lpips = lambda a, b: float(sum(F.conv2d((x - y) ** 2, k).mean() for x, y, k in zip(features(a), features(b), lin)))

    v = np.load(S + '/val.npz'); clips = [('film', read('tos', t - .02, 3, 1920, 800)[:, :800, 320:1600]) for t in TESTS]
    clips += [('anim', np.repeat(np.stack([v[f'hr_bbb_clip{i:02d}_{j}'][140:940, 320:1600] for j in range(3)])[..., None], 3, -1)) for i in range(8)]
    so = ort.SessionOptions(); so.intra_op_num_threads = 2; so.add_session_config_entry('session.x64quantprecision', '1')
    models = {n: ort.InferenceSession(p, so, providers=['CPUExecutionProvider']) for n, p in (x.split('=', 1) for x in sys.argv[1:])}
    r = collections.defaultdict(list)
    for kind, hr in clips:
        x = F.interpolate(torch.from_numpy(hr.copy()).permute(0, 3, 1, 2).float(), scale_factor=.25, mode='bicubic', antialias=True)
        lr = h264(x.clamp(0, 255).round().byte().permute(0, 2, 3, 1).numpy(), 23)[1]; h, wd = lr.shape[:2]
        big = np.pad(lr, ((0, 360 - h), (0, 640 - wd), (0, 0)), 'symmetric')
        t = torch.from_numpy(hr[1:2].copy()).permute(0, 3, 1, 2).float() / 255; b = luma(t)
        for n, s in models.items():
            i = s.get_inputs()[0]; x = big if i.type == 'tensor(uint8)' else big.astype(np.float32) / 255
            y = s.run(None, {i.name: x.transpose(2, 0, 1)[None]})[0]; meta = s.get_modelmeta().custom_metadata_map
            if y.dtype == np.uint8:
                y = (y.astype(np.float32) - int(meta.get('aib.out_zero', 0))) * float(meta.get('aib.out_scale', 1 / 255))
            y = torch.from_numpy(y[:, :, :4 * h, :4 * wd]).clamp(0, 1); a = luma(y)
            r[kind, n].append((float(10 * torch.log10(65025 / ((a - b) ** 2).mean())), ssim(a, b), *detail(a, b), lpips(y, t), float((y.mean((0, 2, 3)) - t.mean((0, 2, 3))).abs().max()) * 255))
    print('                   PSNR   SSIM detail  same  LPIPS colour')
    for (kind, n), rows in sorted(r.items()):
        m = np.mean(rows, 0); print(f'{kind} {n:12s} {m[0]:6.2f} {m[1]:.4f} {m[2]:5.2f} {m[3]:5.2f} {m[4]:.4f} {m[5]:5.2f}')


if __name__ == '__main__':
    main()
