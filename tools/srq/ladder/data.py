"""Training / calibration frames for the ladder: video files, image files, image folders, or raw rgb24 files (path.rgb:WxH).

Frames are kept as uint8 HxWx3 numpy arrays, resized (area) so their height is at most `height` (the source size the student
sees in the app: 720 for the unshuffle model, 540 for the lite one).
"""
import os, subprocess
import numpy as np

VIDEO = ('.mp4', '.mkv', '.mov', '.webm', '.avi', '.m4v', '.ts', '.y4m')
IMAGE = ('.png', '.jpg', '.jpeg', '.webp', '.bmp')


def ffmpeg_exe():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return 'ffmpeg'


def _video_size(path):
    import imageio_ffmpeg
    r = imageio_ffmpeg.read_frames(path)
    meta = next(r); r.close()
    return meta['size']


def video_frames(path, height, every=15, limit=200):
    sw, sh = _video_size(path)
    h = min(height, sh) // 2 * 2
    w = int(round(sw * h / sh / 2)) * 2
    cmd = [ffmpeg_exe(), '-loglevel', 'error', '-i', path, '-vf', f"select='not(mod(n\\,{every}))',scale={w}:{h}:flags=area",
           '-fps_mode', 'vfr', '-frames:v', str(limit), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-']
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    n = len(raw) // (w * h * 3)
    return list(np.frombuffer(raw[: n * w * h * 3], np.uint8).reshape(n, h, w, 3))


def image_frame(path, height):
    from PIL import Image
    im = Image.open(path).convert('RGB')
    if im.height > height:
        im = im.resize((int(round(im.width * height / im.height)), height), Image.BOX)
    return np.asarray(im, np.uint8).copy()


def raw_frames(spec, height):
    path, _, wh = spec.partition(':')
    w, h = (int(v) for v in (wh or '640x360').split('x'))
    raw = np.fromfile(path, np.uint8)
    fr = raw[: raw.size // (w * h * 3) * w * h * 3].reshape(-1, h, w, 3)
    if h > height:
        from PIL import Image
        nw = int(round(w * height / h))
        return [np.asarray(Image.fromarray(f).resize((nw, height), Image.BOX)) for f in fr]
    return list(fr)


def load(sources, height, every=15, per_video=200, verbose=True):
    frames = []
    for s in sources:
        p = s.partition(':')[0]
        if p.lower().endswith('.rgb'):
            got = raw_frames(s, height)
        elif os.path.isdir(s):
            got = []
            for root, _, files in sorted(os.walk(s)):
                for f in sorted(files):
                    fp = os.path.join(root, f)
                    if f.lower().endswith(IMAGE):
                        got.append(image_frame(fp, height))
                    elif f.lower().endswith(VIDEO):
                        got += video_frames(fp, height, every, per_video)
        elif s.lower().endswith(IMAGE):
            got = [image_frame(s, height)]
        else:
            got = video_frames(s, height, every, per_video)
        if verbose:
            print(f'data: {len(got):5d} frames from {s}' + (f' ({got[0].shape[1]}x{got[0].shape[0]})' if got else ''), flush=True)
        frames += got
    if not frames:
        raise SystemExit('no frames found in ' + ', '.join(sources))
    return frames


def save_rgb(frames, path):
    """All frames must have the same size; returns the 'path:WxH' spec quantize.py / qat_ladder.py read."""
    h, w = frames[0].shape[:2]
    np.stack([f for f in frames if f.shape[:2] == (h, w)]).tofile(path)
    return f'{path}:{w}x{h}'


class Crops:
    """Random S x S crops (S even) with flips / 90-degree turns; returns float32 N x 3 x S x S in 0..1."""

    def __init__(self, frames, size, seed=0):
        self.f = [f for f in frames if f.shape[0] >= size and f.shape[1] >= size]
        if not self.f:
            raise SystemExit(f'every frame is smaller than the crop size {size}')
        self.s, self.rng = size, np.random.default_rng(seed)

    def __call__(self, n):
        out = np.empty((n, self.s, self.s, 3), np.uint8)
        for i in range(n):
            f = self.f[self.rng.integers(len(self.f))]
            y = self.rng.integers(0, f.shape[0] - self.s + 1) // 2 * 2
            x = self.rng.integers(0, f.shape[1] - self.s + 1) // 2 * 2
            c = f[y:y + self.s, x:x + self.s]
            if self.rng.random() < 0.5: c = c[:, ::-1]
            if self.rng.random() < 0.5: c = c[::-1]
            if self.rng.random() < 0.5: c = c.transpose(1, 0, 2)
            out[i] = c
        return out.transpose(0, 3, 1, 2).astype(np.float32) / 255
