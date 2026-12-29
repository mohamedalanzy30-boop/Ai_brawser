"""The candidate video models for SR Bench's speed and battery test (ModelTestActivity), from Hugging Face to files the NPU runs.

  python candidates.py --today a8w8-640x360.onnx --film film_x2-1280x720-a16w8.onnx --frames calib.rgb --out android/srbench/src/main/assets/models
                       [--only efrlfn,wdn]

--today is x4v3 as the player runs it at 360p, --film Basil's film x2 (tools/srq/filmx2 of pull request 48), --frames 640x360 rgb24
film frames. Every other model is downloaded at a fixed version (checked by SHA-256), exported at a fixed size with a 2560x1440 picture,
quantized W8A8 (one also A16W8, to see what that costs) and given an 8-bit output, as the player runs its own. No training for 8 bits
(qat.py) here: that changes the picture, not the speed or the battery use.
Written for each: <order>-<name>.<a8w8|a16w8>.onnx and <name>.png, the centre of its picture on ONNX Runtime's CPU; and in-<W>x<H>.png,
the film frame of each input size. Prints how close each quantized model is to its own float model.
Needs torch, spandrel, safetensors, onnx, onnxruntime, pillow.
"""
import argparse, hashlib, os, subprocess, sys, tempfile, time, urllib.request
import numpy as np
import onnx
import onnxruntime as ort
from onnx import TensorProto, helper, numpy_helper
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, 'ladder')]
CREDITS = '''Models in this test app, and where they come from:
today (x4v3), wdn: Real-ESRGAN, Copyright (c) 2021 Xintao Wang, BSD 3-Clause, https://github.com/xinntao/Real-ESRGAN
film_x2: trained by the app's owner on Tears of Steel and Sintel ((c) Blender Foundation, CC BY 3.0) and Urban100 (CC BY 4.0)
lsdir, lsdir540: 4xLSDIRCompactC3 by Philip Hofmann, CC BY 4.0, https://huggingface.co/Phips/4xLSDIRCompactC3
efrlfn: EfRLFN by Evgeney Bogatyrev, MIT, https://github.com/EvgeneyBogatyrev/EfRLFN
span: 4xNomosUni_span_multijpg by Philip Hofmann, CC BY 4.0, https://huggingface.co/Phips/4xNomosUni_span_multijpg
compact2x: 2xNomosUni_compact_multijpg_ldl by Philip Hofmann, CC BY 4.0, https://huggingface.co/Phips/2xNomosUni_compact_multijpg_ldl
All were given a fixed size and 8-bit or 16-bit numbers for the phone's NPU.
'''
OUT_W, OUT_H = 2560, 1440
CROP_W, CROP_H = 640, 360
MODELS = {  # name: repository, version, file, SHA-256, input size, activation bits
    'wdn': ('Mitroshenkov87/meais-mirror-realesr-general-wdn-x4v3', 'bcca186dc4a1f389ac115c33e7d0dfd98e742f49', 'realesr-general-wdn-x4v3.pth',
            '1641f8c4464b9f097c9fdda5589273713f67cf59f3d909e0bd688f0cee269dca', (640, 360), (8,)),
    'lsdir': ('Phips/4xLSDIRCompactC3', '1262beb82b90401e3826912c3d4243c0babe1822', '4xLSDIRCompactC3.safetensors',
              '8828f49814650bf2a3fe3f347b126323e9e2f2b35eaff5d9bdb0a3e6f16fbd18', (640, 360), (8, 16)),
    'lsdir540': ('Phips/4xLSDIRCompactC3', '1262beb82b90401e3826912c3d4243c0babe1822', '4xLSDIRCompactC3.safetensors',
                 '8828f49814650bf2a3fe3f347b126323e9e2f2b35eaff5d9bdb0a3e6f16fbd18', (960, 540), (8,)),
    'efrlfn': ('mlx-community/EfRLFN-x4', '829c23539b5ceef3c2ad1e40d352e66e95e7b6bb', 'model.safetensors',
               '742940547cd93bfc8b66627056a08081acbff37c0f5d773ab273f8d2f4ee31ad', (640, 360), (8,)),
    'span': ('Phips/4xNomosUni_span_multijpg', 'eb7c9845fb088203dcc9b5d94735c2a5f6b6213a', '4xNomosUni_span_multijpg.safetensors',
             '3bedff643a1ba51b12e0174ebca62649a930ae3e7b0868be9706d8659d4d32a2', (640, 360), (8,)),
    'compact2x': ('Phips/2xNomosUni_compact_multijpg_ldl', '65a50da3ae0ca7dc89cbea49d913b510405483ee', '2xNomosUni_compact_multijpg_ldl.safetensors',
                  'dec25af2672783ce2214c38d6a70caf8c3d8a640d6f4d87b543b264cafd74110', (1280, 720), (8,)),
}


def download(name, tmp):
    repo, rev, file, sha, *_ = MODELS[name]
    for left in (2, 1, 0):  # Hugging Face answers 429 when it is busy
        try:
            with urllib.request.urlopen(f'https://huggingface.co/{repo}/resolve/{rev}/{file}', timeout=120) as r:
                data = r.read()
            break
        except OSError:
            if not left:
                raise
            time.sleep(20)
    if hashlib.sha256(data).hexdigest() != sha:
        sys.exit(f'error: {name}: the downloaded file is not the pinned one')
    path = os.path.join(tmp, name + os.path.splitext(file)[1])
    with open(path, 'wb') as f:
        f.write(data)
    return path


def network(name, path):
    if name == 'efrlfn':
        import efrlfn
        return efrlfn.load(path)
    import torch
    from spandrel import ModelLoader
    if path.endswith('.pth'):  # weights only: nothing in the file is run
        sd = torch.load(path, map_location='cpu', weights_only=True)
        return ModelLoader().load_from_state_dict(sd.get('params', sd)).model.eval()
    return ModelLoader().load_from_file(path).model.eval()


def run(path, frame):
    """The model's output as it is (8-bit numbers or float), and the same as pixels 0..255."""
    o = ort.InferenceSession(path, providers=['CPUExecutionProvider'])
    y = o.run(None, {o.get_inputs()[0].name: (frame.astype(np.float32) / 255).transpose(2, 0, 1)[None]})[0][0].transpose(1, 2, 0)
    assert y.shape == (OUT_H, OUT_W, 3), (path, y.shape)
    meta = o.get_modelmeta().custom_metadata_map  # a W8A8 output is not a pixel yet: u8_output.py wrote how to get there
    scale, zero = float(meta.get('aib.out_scale', 1 / 255)), int(meta.get('aib.out_zero', 0))
    return y, np.clip((y.astype(np.float32) - zero) * scale if y.dtype == np.uint8 else y, 0, 1) * 255


def pixels(path):
    """One more QuantizeLinear (scale 1/255, zero 0) after a 16-bit output: q is then the pixel, cut off at 0 and 255."""
    m = onnx.load(path); g = m.graph; out = g.output[0]
    last = next(n for n in g.node if out.name in n.output); last.output[0] = out.name + '_16bit'
    g.initializer.extend([numpy_helper.from_array(np.array(1 / 255, np.float32), 'px_scale'), numpy_helper.from_array(np.array(0, np.uint8), 'px_zero')])
    g.node.append(helper.make_node('QuantizeLinear', [last.output[0], 'px_scale', 'px_zero'], [out.name], name='to_pixels'))
    out.type.tensor_type.elem_type = TensorProto.UINT8
    onnx.checker.check_model(m); onnx.save(m, path)


def in_size(path):
    d = onnx.load(path).graph.input[0].type.tensor_type.shape.dim
    return d[3].dim_value, d[2].dim_value


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--today', required=True); ap.add_argument('--film'); ap.add_argument('--frames', required=True)
    ap.add_argument('--out', required=True); ap.add_argument('--only', default=','.join(MODELS))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix='cand')
    frames = np.fromfile(a.frames, np.uint8).reshape(-1, 360, 640, 3)
    tool = lambda *c: subprocess.run([sys.executable, *c], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def frame(w, h):
        im = Image.fromarray(frames[len(frames) // 2])
        return np.asarray(im if im.size == (w, h) else im.resize((w, h), Image.BICUBIC))

    def put(order, name, bits, src, ref=None):
        w, h = in_size(src); f = frame(w, h); y, px = run(src, f)
        dst = os.path.join(a.out, f'{order}-{name}.a{bits}w8.onnx')
        with open(src, 'rb') as i, open(dst, 'wb') as o:
            o.write(i.read())
        Image.fromarray(f).save(os.path.join(a.out, f'in-{w}x{h}.png'))
        x0, y0 = (OUT_W - CROP_W) // 2, (OUT_H - CROP_H) // 2
        Image.fromarray(y[y0:y0 + CROP_H, x0:x0 + CROP_W]).save(os.path.join(a.out, name + '.png'))
        close = '' if ref is None else f', {-10 * np.log10(max(np.mean((px - run(ref, f)[1]) ** 2), 1e-9) / 65025):.1f} dB from its float model'
        print(f'{order}-{name}: {w}x{h}, A{bits}W8, {os.path.getsize(dst) / 1e6:.2f} MB{close}', flush=True)

    with open(os.path.join(a.out, 'CREDITS.txt'), 'w') as f:
        f.write(CREDITS)
    today = os.path.join(tmp, 'today.onnx')
    tool(os.path.join(HERE, 'u8_output.py'), a.today, today)
    put('00', 'today', 8, today)
    if a.film:
        put('01', 'film_x2', 16, a.film)
    from export import export_fixed, video_float
    for name in a.only.split(','):
        (w, h), bits = MODELS[name][4:]
        net = network(name, download(name, tmp))
        fl, cal = os.path.join(tmp, name + '.onnx'), []
        if (w, h) == (1280, 720):  # x2: the picture is already the screen's size. Ranges are measured on the same tensors at the frames' size
            export_fixed(net, w, h, fl)
            cal = ['--calib-model', export_fixed(net, 640, 360, os.path.join(tmp, name + '-cal.onnx'))]
        else:  # x4, shrunk to the screen's size on the NPU like the player's x4v3; quantize.py measures on its own 640x360 copy
            video_float(net, w, h, fl)
        for b in bits:
            q = os.path.join(tmp, f'{name}-{b}.onnx')
            tool(os.path.join(HERE, 'quantize.py'), '--act', str(b), *cal, '--frames', f'{a.frames}:640x360', f'{fl}:{q}')
            tool(os.path.join(HERE, 'u8_output.py'), q, q) if b == 8 else pixels(q)
            put(f'{10 + list(MODELS).index(name)}', name + ('' if b == 8 else '_16'), b, q, fl)


if __name__ == '__main__':
    main()
