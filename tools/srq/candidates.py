"""The candidate video models for SR Bench's speed and battery test (ModelTestActivity), from Hugging Face to files the NPU runs.

  python candidates.py --today a8w8-640x360.onnx --film film_x2-1280x720-a16w8.onnx --frames calib.rgb --out android/srbench/src/main/assets/models
                       [--only efrlfn,lsdir]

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
today (x4v3): Real-ESRGAN, Copyright (c) 2021 Xintao Wang, BSD 3-Clause, https://github.com/xinntao/Real-ESRGAN
film_x2: trained by the app's owner on Tears of Steel and Sintel ((c) Blender Foundation, CC BY 3.0) and Urban100 (CC BY 4.0)
lsdir*: 4xLSDIRCompactC3 by Philip Hofmann, CC BY 4.0, https://huggingface.co/Phips/4xLSDIRCompactC3
efrlfn*: EfRLFN by Evgeney Bogatyrev, MIT, https://github.com/EvgeneyBogatyrev/EfRLFN
compact2x: 2xNomosUni_compact_multijpg_ldl by Philip Hofmann, CC BY 4.0, https://huggingface.co/Phips/2xNomosUni_compact_multijpg_ldl
All were given a fixed size and 8-bit or 16-bit numbers for the phone's NPU.
'''
OUT_W, OUT_H = 2560, 1440
CROP_W, CROP_H = 640, 360
LSDIR = ('Phips/4xLSDIRCompactC3', '1262beb82b90401e3826912c3d4243c0babe1822', '4xLSDIRCompactC3.safetensors',
         '8828f49814650bf2a3fe3f347b126323e9e2f2b35eaff5d9bdb0a3e6f16fbd18')
EFRLFN = ('mlx-community/EfRLFN-x4', '829c23539b5ceef3c2ad1e40d352e66e95e7b6bb', 'model.safetensors',
          '742940547cd93bfc8b66627056a08081acbff37c0f5d773ab273f8d2f4ee31ad')
COMPACT2X = ('Phips/2xNomosUni_compact_multijpg_ldl', '65a50da3ae0ca7dc89cbea49d913b510405483ee', '2xNomosUni_compact_multijpg_ldl.safetensors',
             'dec25af2672783ce2214c38d6a70caf8c3d8a640d6f4d87b543b264cafd74110')
# name: repository, version, file, SHA-256; input size; activation bits; how it reaches 2560x1440: 'x4', 'x2', or 'fast' (x4 whose
# shrinking is part of the last layer, fold.py). lsdir540, _fast and _1080 are one network with three endings; the last makes 1920x1080,
# which the graphics card would have to enlarge (the player cannot yet).
# x4v3's wdn weights (12.9 ms, the time of x4v3) and 4xNomosUni_span_multijpg (11.1 ms) were here until 2026-12-29: worse pictures
MODELS = {
    'lsdir': (LSDIR, (640, 360), (8, 16), 'x4'),
    'lsdir540': (LSDIR, (960, 540), (8,), 'x4'),
    'lsdir540_fast': (LSDIR, (960, 540), (8,), 'fast'),
    'lsdir540_1080': (LSDIR, (960, 540), (8,), 'fast1080'),
    'efrlfn': (EFRLFN, (640, 360), (8,), 'x4'),
    'efrlfn540_fast': (EFRLFN, (960, 540), (8,), 'fast'),
    'compact2x': (COMPACT2X, (1280, 720), (8,), 'x2'),
}


def download(name, tmp):
    repo, rev, file, sha = MODELS[name][0]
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
    if MODELS[name][0] is EFRLFN:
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
    so = ort.SessionOptions(); so.add_session_config_entry('session.x64quantprecision', '1')  # exact 8-bit sums on a processor without VNNI (CI)
    o = ort.InferenceSession(path, so, providers=['CPUExecutionProvider'])
    i = o.get_inputs()[0]; x = frame if i.type == 'tensor(uint8)' else frame.astype(np.float32) / 255
    y = o.run(None, {i.name: x.transpose(2, 0, 1)[None]})[0][0].transpose(1, 2, 0)
    assert y.shape in ((OUT_H, OUT_W, 3), (1080, 1920, 3)), (path, y.shape)
    meta = o.get_modelmeta().custom_metadata_map  # a W8A8 output is not a pixel yet: u8_output.py wrote how to get there
    scale, zero = float(meta.get('aib.out_scale', 1 / 255)), int(meta.get('aib.out_zero', 0))
    return y, np.clip((y.astype(np.float32) - zero) * scale if y.dtype == np.uint8 else y, 0, 1) * 255


def add_first(path):
    """x4 networks end with DepthToSpace(features) + the input enlarged by repeating pixels. The same sum, made before DepthToSpace."""
    m = onnx.load(path); g = m.graph
    add, d2s = g.node[-1], next(n for n in g.node if n.op_type == 'DepthToSpace')
    big = next(n for n in g.node if n.op_type == 'Resize')
    mode = {x.name: helper.get_attribute_value(x) for x in d2s.attribute}
    assert add.op_type == 'Add' and {*add.input} == {d2s.output[0], big.output[0]} and mode['mode'] == b'CRD', path
    n = mode['blocksize'] ** 2
    g.initializer.append(numpy_helper.from_array(np.repeat(np.arange(3), n), 'each_pixel'))
    for x in (add, d2s, big):
        g.node.remove(x)
    g.node.extend([helper.make_node('Gather', [big.input[0], 'each_pixel'], ['input_repeated'], name='repeat', axis=1),
                   helper.make_node('Add', [d2s.input[0], 'input_repeated'], ['sum'], name='sum'),
                   helper.make_node('DepthToSpace', ['sum'], [g.output[0].name], name='spread', blocksize=mode['blocksize'], mode='CRD')])
    onnx.checker.check_model(m); onnx.save(m, path)


def pixels(path):
    """A16W8 model -> 8-bit output whose numbers are the pixels (scale 1/255, zero 0, cut off at 0 and 255; written where the player reads them).

    The step from 16 to 8 bits comes before the last DepthToSpace. After it, ONNX Runtime's change of layout for the NPU leaves a
    Transpose with 16 bits in and 8 out, which the NPU refuses (seen on the phone, 2026-12-29).
    """
    m = onnx.load(path); g = m.graph; out = g.output[0].name
    at = max(i for i, n in enumerate(g.node) if n.op_type == 'DepthToSpace'); d2s, tail = g.node[at], list(g.node)[at + 1:]
    assert all(n.op_type in ('QuantizeLinear', 'DequantizeLinear') for n in tail), path
    stale = {o for n in tail for o in n.output} | {d2s.output[0]}
    for v in [v for v in g.value_info if v.name in stale]:
        g.value_info.remove(v)
    g.initializer.extend([numpy_helper.from_array(np.array(1 / 255, np.float32), 'px_scale'), numpy_helper.from_array(np.array(0, np.uint8), 'px_zero')])
    if g.output[0].type.tensor_type.elem_type == TensorProto.UINT8:  # it already ends with that step (film x2)
        g.node.remove(tail.pop())
    for n in (d2s, *tail):
        g.node.remove(n)
    tail[0].input[0] = d2s.input[0]; tail[-1].output[0] = 'px16'; d2s.input[0] = 'px'; d2s.output[0] = 'px_spread'
    g.node.extend([*tail, helper.make_node('QuantizeLinear', ['px16', 'px_scale', 'px_zero'], ['px_8bit'], name='to_pixels'),
                   helper.make_node('DequantizeLinear', ['px_8bit', 'px_scale', 'px_zero'], ['px'], name='from_pixels'), d2s,
                   helper.make_node('QuantizeLinear', ['px_spread', 'px_scale', 'px_zero'], [out], name='pixels')])
    g.output[0].type.tensor_type.elem_type = TensorProto.UINT8
    for k, v in (('aib.out_scale', repr(1 / 255)), ('aib.out_zero', '0')):
        m.metadata_props.add(key=k, value=v)
    used = {i for n in g.node for i in n.input}
    for i in [i for i in g.initializer if i.name not in used]:
        g.initializer.remove(i)
    onnx.checker.check_model(m); onnx.save(m, path)


def bytes_in(path):
    """The model takes the frame's own numbers, 0..255 in 8 bits, instead of 0..1.

    ONNX Runtime turned those floats into the same 8 bits on the phone's ordinary processor, 24 times a second: 0.85 W more than with that step
    on the NPU (S25 Ultra, 2026-12-29). Now there is no such step.
    """
    m = onnx.load(path); g = m.graph; name = g.input[0].name; init = {i.name: i for i in g.initializer}
    first, = [n for n in g.node if name in n.input]
    assert first.op_type == 'QuantizeLinear', path
    for i, v in ((1, np.array(1 / 255, np.float32)), (2, np.array(0, np.uint8))):  # measured on films, so already within 0.1 % of it
        was = numpy_helper.to_array(init[first.input[i]])
        assert abs(float(was) - float(v)) <= 1e-5, (path, was)
        init[first.input[i]].CopyFrom(numpy_helper.from_array(v, first.input[i]))
    g.node.remove(first)
    for n in g.node:
        for k, x in enumerate(n.input):
            if x == first.output[0]:
                n.input[k] = name
    for v in [v for v in g.value_info if v.name == first.output[0]]:
        g.value_info.remove(v)
    g.input[0].type.tensor_type.elem_type = TensorProto.UINT8
    onnx.checker.check_model(m); onnx.save(m, path)


def small(src, dst):
    """The same network and tensor names for the frames' 640x360."""
    m = onnx.load(src)
    for v, dims in ((m.graph.input[0], (360, 640)), (m.graph.output[0], (0, 0))):
        for d, n in zip(v.type.tensor_type.shape.dim[2:], dims):
            d.Clear()
            if n:
                d.dim_value = n
    del m.graph.value_info[:]
    onnx.save(onnx.shape_inference.infer_shapes(m, strict_mode=True), dst)
    return dst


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
        x0, y0 = (y.shape[1] - CROP_W) // 2, (y.shape[0] - CROP_H) // 2
        Image.fromarray(y[y0:y0 + CROP_H, x0:x0 + CROP_W]).save(os.path.join(a.out, name + '.png'))
        close = '' if ref is None else f', {-10 * np.log10(max(np.mean((px - run(ref, f)[1]) ** 2), 1e-9) / 65025):.1f} dB from {"the file it came from" if ref == a.film else "its float model"}'
        print(f'{order}-{name}: {w}x{h}, A{bits}W8, {os.path.getsize(dst) / 1e6:.2f} MB{close}', flush=True)

    with open(os.path.join(a.out, 'CREDITS.txt'), 'w') as f:
        f.write(CREDITS)
    today = os.path.join(tmp, 'today.onnx')
    tool(os.path.join(HERE, 'u8_output.py'), a.today, today)
    put('00', 'today', 8, today)
    if a.film:
        film = os.path.join(tmp, 'film.onnx')
        with open(a.film, 'rb') as i, open(film, 'wb') as o:
            o.write(i.read())
        pixels(film)
        put('01', 'film_x2', 16, film, a.film)
    from export import export_fixed, video_float
    from fold import fold
    for name in a.only.split(','):
        _, (w, h), bits, ending = MODELS[name]
        net = network(name, download(name, tmp))
        fl, cal = os.path.join(tmp, name + '.onnx'), []
        if ending == 'x4':  # shrunk to the screen's size on the NPU like the player's x4v3; quantize.py measures on its own 640x360 copy
            video_float(net, w, h, fl)
            if 16 in bits:
                add_first(fl)
        else:  # quantize.py knows only the endings of x4: it gets the 640x360 copy on which the ranges are measured
            export_fixed(net, w, h, fl)
            if ending.startswith('fast'):
                fold(fl, fl, *((1920, 1080) if ending == 'fast1080' else ()))
            cal = ['--calib-model', small(fl, os.path.join(tmp, name + '-cal.onnx'))]
        for b in bits:
            q = os.path.join(tmp, f'{name}-{b}.onnx')
            tool(os.path.join(HERE, 'quantize.py'), '--act', str(b), *cal, '--frames', f'{a.frames}:640x360', f'{fl}:{q}')
            tool(os.path.join(HERE, 'u8_output.py'), q, q) if b == 8 else pixels(q)
            put(f'{10 + list(MODELS).index(name)}', name + ('' if b == 8 else '_16'), b, q, fl)


if __name__ == '__main__':
    main()
